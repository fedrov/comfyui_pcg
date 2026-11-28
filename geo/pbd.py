"""
PBD Solver (a light Vellum: cloth and ropes by extended position-based dynamics, Macklin et al. 2016 / 2019 "small
steps").

Every edge of the input is a distance constraint (polylines are ropes, polygons cloth); bending is a distance
constraint too -- across every edge two faces share (the corners beside each end on either side) on cloth, between a point and the point
after next along a rope -- so one rule serves both. Per substep: velocities integrate gravity (and Drag), positions
are predicted, each constraint is projected once in XPBD form

    Δλ = (-C - α̃·λ) / (w_i + w_j + α̃),   α̃ = 1 / (Stiffness·dt²)

Iterations times per substep, batch by batch (the edges coloured so that no two in a batch share a point: Gauss-Seidel order, vectorised), then
the collisions (the ground plane, a static collider mesh: points pushed out to Thickness along the surface normal,
their tangential motion cut by Friction), and velocities are the change in position. A large Stiffness is
inextensible (the default stretch); bending is soft by default.

Pin Group: those points do not move (weight 0; a point attribute `mass` sets the others' masses, 1 by default).
Frames at FPS with Substeps per frame; the output is the last frame (with `v`) and the sequence of every frame
(frame 0 is the input), for Geometry Sequence nodes and the animation exports.
"""
from __future__ import annotations

import numpy as np

from .core import Geometry, POINT


def _edges(geo):
    """Unique edges (E,2) of every prim (open polylines without their closing edge)."""
    sizes = geo.prim_sizes()
    off = np.asarray(geo.prim_offset, np.int64)
    vp = np.asarray(geo.vertex_point, np.int64)
    closed = np.asarray(geo.prim_closed, bool)
    a, b = [], []
    for i in range(geo.nprims):
        n = int(sizes[i])
        if n < 2:
            continue
        pts = vp[off[i]:off[i] + n]
        m = n if (closed[i] and n > 2) else n - 1
        a.append(pts[:m])
        b.append(np.roll(pts, -1)[:m])
    if not a:
        return np.zeros((0, 2), np.int64)
    e = np.sort(np.stack([np.concatenate(a), np.concatenate(b)], 1), 1)
    e = e[e[:, 0] != e[:, 1]]
    return np.unique(e, axis=0)


def _bend_pairs(geo):
    """Bending pairs: cloth -- across every edge two faces share, the corners next to each end on either side (a
    straight line through that end on quads, the two opposite corners on triangles); rope -- point and point after next."""
    sizes = geo.prim_sizes()
    off = np.asarray(geo.prim_offset, np.int64)
    vp = np.asarray(geo.vertex_point, np.int64)
    closed = np.asarray(geo.prim_closed, bool)
    pairs = []
    owner = {}
    for i in range(geo.nprims):
        n = int(sizes[i])
        pts = vp[off[i]:off[i] + n]
        if not closed[i] or n < 3:
            for k in range(n - 2):
                pairs.append((pts[k], pts[k + 2]))
            continue
        for k in range(n):
            a_, b_ = int(pts[k]), int(pts[(k + 1) % n])
            # the corners next to each end of this edge, inside this face (a triangle: both the opposite corner)
            side = {a_: int(pts[k - 1]), b_: int(pts[(k + 2) % n])}
            key = (a_, b_) if a_ < b_ else (b_, a_)
            if key in owner:
                o = owner[key]
                for p_ in (a_, b_):
                    if o[p_] != side[p_]:
                        pairs.append((o[p_], side[p_]))
            else:
                owner[key] = side
    if not pairs:
        return np.zeros((0, 2), np.int64)
    e = np.sort(np.asarray(pairs, np.int64), 1)
    e = e[e[:, 0] != e[:, 1]]
    return np.unique(e, axis=0)


def _color(e, npts):
    """Greedy edge colouring -> list of index arrays, no two edges in one sharing a point."""
    if not len(e):
        return []
    col = np.full(len(e), -1, np.int64)
    used = [set() for _ in range(npts)]
    for k, (a, b) in enumerate(e):
        c = 0
        ua, ub = used[a], used[b]
        while c in ua or c in ub:
            c += 1
        col[k] = c
        ua.add(c)
        ub.add(c)
    return [np.nonzero(col == c)[0] for c in range(int(col.max()) + 1)]


def _project(x, w, e, rest, alpha_t, batches):
    for idx in batches:
        i, j = e[idx, 0], e[idx, 1]
        d = x[i] - x[j]
        L = np.linalg.norm(d, axis=1)
        n = d / np.maximum(L, 1e-12)[:, None]
        C = L - rest[idx]
        ws = w[i] + w[j]
        dl = -C / np.maximum(ws + alpha_t, 1e-12)
        dl = np.where(ws > 0, dl, 0.0)
        x[i] += (w[i] * dl)[:, None] * n
        x[j] -= (w[j] * dl)[:, None] * n


def pbd(geo, collider=None, frames=48, fps=24.0, substeps=20, gravity=(0.0, -9.81, 0.0), stretch_stiffness=1e9,
        bend_stiffness=50.0, pin_group="", drag=0.1, ground=True, ground_height=0.0, thickness=0.01, friction=0.5,
        keep_frames=True, iterations=4):
    from .groups import resolve_points_guess
    from .spatial import tri_soup, closest_surface
    g0 = geo.copy()
    n = g0.npoints
    x = np.asarray(g0.get(POINT, "P"), np.float64).copy()
    v = np.asarray(g0.get(POINT, "v"), np.float64).reshape(n, 3).copy() if g0.has(POINT, "v") \
        and np.asarray(g0.get(POINT, "v")).size == 3 * n else np.zeros((n, 3))
    m = np.asarray(g0.get(POINT, "mass"), np.float64).reshape(n) if g0.has(POINT, "mass") else np.ones(n)
    w = np.where(m > 0, 1.0 / np.maximum(m, 1e-12), 0.0)
    pinned = np.zeros(n, bool)
    if str(pin_group).strip():
        pinned = resolve_points_guess(g0, pin_group)
        w[pinned] = 0.0
    e = _edges(g0)
    rest = np.linalg.norm(x[e[:, 0]] - x[e[:, 1]], axis=1) if len(e) else np.zeros(0)
    be = _bend_pairs(g0) if float(bend_stiffness) > 0 else np.zeros((0, 2), np.int64)
    brest = np.linalg.norm(x[be[:, 0]] - x[be[:, 1]], axis=1) if len(be) else np.zeros(0)
    sb = _color(e, n)
    bb = _color(be, n)
    cP = cT = cN = None
    if collider is not None and collider.nprims:
        cT = np.asarray(tri_soup(collider, "")[0], np.int64)
        cP = np.asarray(collider.get(POINT, "P"), np.float64)
        if len(cT):
            cN = np.cross(cP[cT[:, 1]] - cP[cT[:, 0]], cP[cT[:, 2]] - cP[cT[:, 0]])
            cN /= np.maximum(np.linalg.norm(cN, axis=1, keepdims=True), 1e-15)
        else:
            cT = None
    dt = 1.0 / (max(float(fps), 1e-6) * max(int(substeps), 1))
    a_s = 1.0 / (max(float(stretch_stiffness), 1e-12) * dt * dt)
    a_b = 1.0 / (max(float(bend_stiffness), 1e-12) * dt * dt)
    grav = np.asarray(gravity, np.float64).reshape(3)
    seq = [g0] if keep_frames else []
    free = w > 0
    th = float(thickness)
    contacts = 0
    for _f in range(int(frames)):
        for _s in range(max(int(substeps), 1)):
            v[free] += grav * dt
            v[free] *= max(1.0 - float(drag) * dt, 0.0)
            xp = x.copy()
            x[free] += v[free] * dt
            for _it in range(max(int(iterations), 1)):
                _project(x, w, e, rest, a_s, sb)
                if len(be):
                    _project(x, w, be, brest, a_b, bb)
            if ground:
                lo = float(ground_height) + th
                hit = free & (x[:, 1] < lo)
                if hit.any():
                    contacts += int(hit.sum())
                    x[hit, 1] = lo
                    tng = x[hit] - xp[hit]
                    tng[:, 1] = 0
                    x[hit, 0] -= float(friction) * tng[:, 0]
                    x[hit, 2] -= float(friction) * tng[:, 2]
            if cT is not None:
                ti, d, pos, _ = closest_surface(x, cP, cT, max_dist=max(th * 4, 1e-6) + 10.0)
                okk = (ti >= 0) & free
                if okk.any():
                    nn = cN[np.clip(ti, 0, len(cT) - 1)]
                    side = np.einsum("ij,ij->i", x - pos, nn)
                    hit = okk & (side < th)
                    if hit.any():
                        contacts += int(hit.sum())
                        x[hit] = pos[hit] + th * nn[hit]
                        mv = x[hit] - xp[hit]
                        tn = mv - np.einsum("ij,ij->i", mv, nn[hit])[:, None] * nn[hit]
                        x[hit] -= float(friction) * tn
            v = (x - xp) / dt
            v[~free] = 0
        if keep_frames:
            gf = g0.copy()
            gf.set(POINT, "P", x.astype(np.float32))
            gf.set(POINT, "v", v.astype(np.float32))
            seq.append(gf)
    out = g0.copy()
    out.set(POINT, "P", x.astype(np.float32))
    out.set(POINT, "v", v.astype(np.float32))
    L = np.linalg.norm(x[e[:, 0]] - x[e[:, 1]], axis=1) if len(e) else np.zeros(0)
    strain = float(np.abs(L / np.maximum(rest, 1e-12) - 1).max()) if len(e) else 0.0
    rep = {"points": n, "edges": int(len(e)), "bend_pairs": int(len(be)), "pinned": int(pinned.sum()),
           "frames": int(frames), "substeps": int(substeps), "iterations": int(iterations), "max_strain": round(strain, 6), "contacts": contacts,
           "batches": len(sb) + len(bb)}
    return out, seq, rep
