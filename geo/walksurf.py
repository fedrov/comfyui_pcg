"""
Walk on Surface (Houdini's Walk on Surface / guided curve growth): points stepping across a surface, every step
taken in the surface's tangent plane and the result projected back onto it, so the walk never leaves the surface.

The direction of each step:
  direction  a constant vector (Direction), flattened into the tangent plane at each step
  attribute  a vector attribute on the surface (point attributes interpolated barycentrically, prim attributes per
             face), flattened into the tangent plane -- a flow / comb field
  gradient   the surface gradient of a float point attribute (exact per triangle); Descend walks downhill
  start      a vector attribute on the start points (each walker keeps its own heading, re-flattened every step:
             on a sphere a constant heading traces a great circle)

A walker stops when its step direction vanishes (a zero field), when a gradient step no longer climbs (descends) --
it has reached the top -- or after Steps steps.
Output: Trails (one polyline per walker, its start point first; point attribute `step`, prim attribute `walker`)
or Points (where each walker ended, with `walked` = path length). The start points are projected onto the surface
first; their point attributes are carried onto the output.
"""
from __future__ import annotations

import numpy as np

from .core import Geometry, POINT, PRIM
from .spatial import tri_soup, closest_surface


def _vec(geo, cls, name):
    if not name or not geo.has(cls, name):
        return None
    a = np.asarray(geo.get(cls, name), np.float64)
    return a.reshape(len(a), -1)


def walk_on_surface(surface, starts, mode="direction", direction=(1.0, 0.0, 0.0), attribute="", step=0.1, steps=50,
                    descend=False, output="trails", min_speed=1e-6):
    if surface is None or starts is None or starts.npoints == 0 or surface.nprims == 0:
        return Geometry(0)
    tri, src, corner = tri_soup(surface, "")
    if not len(tri):
        return Geometry(0)
    SP = np.asarray(surface.get(POINT, "P"), np.float64)
    tri = np.asarray(tri, np.int64)
    A, B, C = SP[tri[:, 0]], SP[tri[:, 1]], SP[tri[:, 2]]
    N = np.cross(B - A, C - A)
    area2 = np.linalg.norm(N, axis=1)
    N = N / np.maximum(area2, 1e-15)[:, None]

    field_pt = field_pr = grad = f = None
    if mode == "attribute":
        field_pt = _vec(surface, POINT, attribute)
        if field_pt is None:
            field_pr = _vec(surface, PRIM, attribute)
        if field_pt is None and field_pr is None:
            raise ValueError(f"Walk on Surface: the surface has no attribute '{attribute}'")
    elif mode == "gradient":
        f = _vec(surface, POINT, attribute)
        if f is None:
            raise ValueError(f"Walk on Surface: the surface has no point attribute '{attribute}'")
        f = f[:, 0]
        fa, fb, fc = f[tri[:, 0]], f[tri[:, 1]], f[tri[:, 2]]
        # grad f = ((fb-fa) (N x (A-C)) + (fc-fa) (N x (B-A))) / (2 area); with N unit, |cross| = 2 area
        grad = ((fb - fa)[:, None] * np.cross(N, A - C) + (fc - fa)[:, None] * np.cross(N, B - A)) \
            / np.maximum(area2, 1e-15)[:, None]
        if descend:
            grad = -grad
    own = None
    if mode == "start":
        own = _vec(starts, POINT, attribute)
        if own is None:
            raise ValueError(f"Walk on Surface: the start points have no attribute '{attribute}'")
        own = own[:, :3]
    dvec = np.asarray(direction, np.float64).reshape(3)

    Q0 = np.asarray(starts.get(POINT, "P"), np.float64)
    ti, _, pos, bary = closest_surface(Q0, SP, tri)
    n = len(Q0)
    path = [pos.copy()]
    alive = np.ones(n, bool)
    walked = np.zeros(n)
    stepn = np.zeros(n, np.int64)
    cur, cti, cb = pos.copy(), ti.copy(), bary.copy()
    for _s in range(int(steps)):
        t = np.clip(cti, 0, len(tri) - 1)
        nn = N[t]
        if mode == "direction":
            v = np.broadcast_to(dvec, cur.shape).copy()
        elif mode == "start":
            v = own.copy()
        elif mode == "gradient":
            v = grad[t].copy()
        elif field_pt is not None:
            u, w = cb[:, 0], cb[:, 1]
            fpt = field_pt[:, :3]
            v = (1 - u - w)[:, None] * fpt[tri[t, 0]] + u[:, None] * fpt[tri[t, 1]] + w[:, None] * fpt[tri[t, 2]]
        else:
            v = field_pr[np.asarray(src)[t], :3].copy()
        v = v - np.einsum("ij,ij->i", v, nn)[:, None] * nn
        L = np.linalg.norm(v, axis=1)
        alive &= L > float(min_speed)
        if not alive.any():
            break
        d = v / np.maximum(L, 1e-15)[:, None]
        nxt = cur + float(step) * d
        ti2, _, p2, b2 = closest_surface(nxt, SP, tri)
        moved = np.linalg.norm(p2 - cur, axis=1)
        if f is not None:
            # a gradient walk stops at the top (bottom): no step that does not climb (descend)
            t2 = np.clip(ti2, 0, len(tri) - 1)
            f0 = (1 - cb[:, 0] - cb[:, 1]) * f[tri[t, 0]] + cb[:, 0] * f[tri[t, 1]] + cb[:, 1] * f[tri[t, 2]]
            f1 = (1 - b2[:, 0] - b2[:, 1]) * f[tri[t2, 0]] + b2[:, 0] * f[tri[t2, 1]] + b2[:, 1] * f[tri[t2, 2]]
            alive &= (f0 - f1 if descend else f1 - f0) > 0
        alive &= moved > 1e-9 * max(float(step), 1e-9)
        upd = alive
        if own is not None:
            # carry the heading along: flattened into the new tangent plane, its length kept
            n2 = N[np.clip(ti2, 0, len(tri) - 1)]
            h = own - np.einsum("ij,ij->i", own, n2)[:, None] * n2
            own = np.where(upd[:, None], h / np.maximum(np.linalg.norm(h, axis=1), 1e-15)[:, None]
                           * np.linalg.norm(own, axis=1, keepdims=True), own)
        walked = walked + np.where(upd, moved, 0.0)
        stepn = stepn + upd
        cur = np.where(upd[:, None], p2, cur)
        cti = np.where(upd, ti2, cti)
        cb = np.where(upd[:, None], b2, cb)
        path.append(cur.copy())

    pattr = [k for k in starts.names(POINT) if k != "P"]
    if output == "points":
        out = Geometry(n)
        out.set(POINT, "P", cur.astype(np.float32))
        out.set(POINT, "walked", walked.astype(np.float32).reshape(-1, 1))
        for k in pattr:
            out.set(POINT, k, np.asarray(starts.get(POINT, k)).copy())
        return out
    Pth = np.stack(path, 1)                        # (n, S+1, 3)
    pts, prims, steps_a, owner = [], [], [], []
    base = 0
    for i in range(n):
        m = int(stepn[i]) + 1
        pts.append(Pth[i, :m])
        prims.append(list(range(base, base + m)))
        steps_a.append(np.arange(m))
        owner.append(np.full(m, i))
        base += m
    out = Geometry.from_mesh(np.concatenate(pts).astype(np.float32), prims, closed=False)
    out.set(POINT, "step", np.concatenate(steps_a).astype(np.int32).reshape(-1, 1))
    out.set(PRIM, "walker", np.arange(n, dtype=np.int32).reshape(-1, 1))
    out.set(PRIM, "walked", walked.astype(np.float32).reshape(-1, 1))
    own_idx = np.concatenate(owner)
    for k in pattr:
        a = np.asarray(starts.get(POINT, k))
        out.set(POINT, k, a[own_idx])
    return out

