"""
Quad Remesh (Houdini's Quad Remesh, done the classic quad-dominant way): an isotropic triangle remesh, triangles
paired into quads, and (All Quads) one split of every face into quads, relaxed on the surface.

  1. Remesh (Botsch & Kobbelt) at the pairing length: twice the target with All Quads (the split halves the edges),
     the target otherwise; hard edges above Feature Angle and the boundary are kept.
  2. Pairing: every edge between two triangles is scored by the quad the pair would make -- the worst of its four
     corners' distance from 90 degrees, and the fold between the two triangles; the best edges are dissolved first,
     each triangle in one quad at most, up to Max Corner Error degrees. What is left stays a triangle.
  3. All Quads: each n-gon becomes n quads round its centroid (a point on every edge, shared by both faces), so the
     whole mesh is quads; the new points are then relaxed (Smooth Iterations, Laplacian, the boundary and the hard
     edges' points kept) and projected back onto the original surface.

Returns (geometry, report: faces, quads, triangles, quad share, pairing share, mean edge length, max distance from
the original surface). Attributes are not carried over (only P); unwrap or transfer afterwards.
"""
from __future__ import annotations

import numpy as np

from .core import Geometry, POINT
from . import remesh as _rm
from .spatial import tri_soup, closest_surface


def _tri_mesh(geo):
    """(P float64, tri (T,3)) of a triangle mesh."""
    tri, _, _ = tri_soup(geo, "")
    return np.asarray(geo.get(POINT, "P"), np.float64), np.asarray(tri, np.int64)


def _pairing(P, tri, max_corner_deg, max_fold_deg):
    """Greedy pairing of triangles across shared edges -> (quads (Q,4), leftover triangles (R,3))."""
    T = len(tri)
    e = np.concatenate([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
    fid = np.tile(np.arange(T), 3)
    opp = np.concatenate([tri[:, 2], tri[:, 0], tri[:, 1]])           # the corner across each edge
    key = np.sort(e, 1)
    order = np.lexsort((key[:, 1], key[:, 0]))
    ks = key[order]
    same = np.all(ks[1:] == ks[:-1], 1)
    i0 = order[:-1][same]
    i1 = order[1:][same]
    # (an edge shared by more than two faces: only its first pair is considered)
    if not len(i0):
        return np.zeros((0, 4), np.int64), tri
    a, b = e[i0, 0], e[i0, 1]                 # the edge, oriented as in face 0
    c0, c1 = opp[i0], opp[i1]
    f0, f1 = fid[i0], fid[i1]
    ok = f0 != f1
    a, b, c0, c1, f0, f1 = a[ok], b[ok], c0[ok], c1[ok], f0[ok], f1[ok]
    quad = np.stack([a, c1, b, c0], 1)        # face 0 is (a, b, c0): the quad runs a -> c1 -> b -> c0
    Q = P[quad]
    worst = np.zeros(len(quad))
    for k in range(4):
        u = Q[:, (k + 1) % 4] - Q[:, k]
        v = Q[:, (k - 1) % 4] - Q[:, k]
        cosang = np.einsum("ij,ij->i", u, v) / np.maximum(np.linalg.norm(u, axis=1) * np.linalg.norm(v, axis=1), 1e-12)
        ang = np.degrees(np.arccos(np.clip(cosang, -1, 1)))
        worst = np.maximum(worst, np.abs(ang - 90.0))
    n0 = np.cross(P[b] - P[a], P[c0] - P[a])
    n1 = np.cross(P[c1] - P[a], P[b] - P[a])
    cf = np.einsum("ij,ij->i", n0, n1) / np.maximum(np.linalg.norm(n0, axis=1) * np.linalg.norm(n1, axis=1), 1e-12)
    fold = np.degrees(np.arccos(np.clip(cf, -1, 1)))
    good = (worst <= max_corner_deg) & (fold <= max_fold_deg)
    idx = np.nonzero(good)[0]
    idx = idx[np.argsort(worst[idx] + 0.5 * fold[idx], kind="stable")]
    used = np.zeros(T, bool)
    keep = []
    for j in idx:
        if not used[f0[j]] and not used[f1[j]]:
            used[f0[j]] = used[f1[j]] = True
            keep.append(j)
    quads = quad[np.asarray(keep, np.int64)] if keep else np.zeros((0, 4), np.int64)
    return quads, tri[~used]


def _split_quads(P, faces):
    """Every n-gon -> n quads round its centroid (edge points shared). -> (P2, quads (Q,4), n_orig_points)."""
    n0 = len(P)
    edges = {}
    newp = []

    def ep(i, j):
        k = (i, j) if i < j else (j, i)
        v = edges.get(k)
        if v is None:
            v = n0 + len(newp)
            newp.append((P[i] + P[j]) * 0.5)
            edges[k] = v
        return v
    quads = []
    for f in faces:
        f = [int(x) for x in f]
        n = len(f)
        c = n0 + len(newp)
        newp.append(P[f].mean(0))
        mids = [ep(f[k], f[(k + 1) % n]) for k in range(n)]
        for k in range(n):
            quads.append((c, mids[k - 1], f[k], mids[k]))
    P2 = np.concatenate([P, np.asarray(newp).reshape(-1, 3)]) if newp else P
    return P2, np.asarray(quads, np.int64).reshape(-1, 4), n0


def _boundary_points(faces, npts):
    cnt = {}
    for f in faces:
        n = len(f)
        for k in range(n):
            a, b = int(f[k]), int(f[(k + 1) % n])
            key = (a, b) if a < b else (b, a)
            cnt[key] = cnt.get(key, 0) + 1
    bnd = np.zeros(npts, bool)
    for (a, b), c in cnt.items():
        if c == 1:
            bnd[a] = bnd[b] = True
    return bnd


def quad_remesh(geo, target_length=0.0, iterations=6, feature_angle=45.0, keep_boundary=True, all_quads=True,
                max_corner_error=40.0, smooth_iterations=4):
    from .core import PRIM  # noqa: F401
    if geo is None or geo.nprims == 0:
        return (geo.copy() if geo is not None else Geometry(0)), {"faces": 0}
    P0, T0 = _tri_mesh(geo)
    if not len(T0):
        return geo.copy(), {"faces": 0}
    if float(target_length) <= 0:
        el = np.concatenate([np.linalg.norm(P0[T0[:, i]] - P0[T0[:, (i + 1) % 3]], axis=1) for i in range(3)])
        target = float(el.mean())
    else:
        target = float(target_length)
    pair_len = target * (2.0 if all_quads else 1.0)
    tg, _ = _rm.remesh(geo, pair_len, int(iterations), float(feature_angle), bool(keep_boundary), 0.5, False)
    P, T = _tri_mesh(tg)
    quads, tris = _pairing(P, T, float(max_corner_error), 45.0)
    paired = 2 * len(quads) / max(len(T), 1)
    if all_quads:
        faces = list(quads) + list(tris)
        P2, Q, n0 = _split_quads(P, faces)
        fixed = np.zeros(len(P2), bool)
        fixed[:n0] = False
        bnd = _boundary_points(Q, len(P2))
        if keep_boundary:
            fixed |= bnd
        # hard (feature) points: the original remesh's points on sharp edges stay where they are
        if float(feature_angle) < 180:
            fixed[:n0] |= _feature_points(P, T, float(feature_angle))
            # an edge point between two fixed feature points stays on the feature line
            for (i, j), v in _edge_mids(Q, n0).items():
                if fixed[i] and fixed[j]:
                    fixed[v] = True
        nbr_i, nbr_j = _quad_edges(Q)
        Pq = P2.copy()
        for _ in range(int(smooth_iterations)):
            acc = np.zeros_like(Pq)
            cnt = np.zeros(len(Pq))
            np.add.at(acc, nbr_i, Pq[nbr_j])
            np.add.at(cnt, nbr_i, 1)
            lap = acc / np.maximum(cnt, 1)[:, None]
            Pn = np.where(fixed[:, None], Pq, Pq + 0.5 * (lap - Pq))
            _, _, pos, _ = closest_surface(Pn, P0, T0)
            Pq = np.where(fixed[:, None], Pq, pos)
        out = Geometry.from_mesh(Pq.astype(np.float32), Q)
        nq, nt = len(Q), 0
        Pf, F = Pq, Q
    else:
        F = list(quads) + list(tris)
        out = Geometry.from_mesh(P.astype(np.float32), F)
        nq, nt = len(quads), len(tris)
        Pf = P
    _, d, _, _ = closest_surface(Pf, P0, T0)
    el = []
    for f in (F if not all_quads else Q):
        f = np.asarray(f)
        el.append(np.linalg.norm(Pf[f] - Pf[np.roll(f, -1)], axis=1))
    el = np.concatenate(el) if el else np.zeros(1)
    rep = {"faces": int(nq + nt), "quads": int(nq), "triangles": int(nt),
           "quad_share": round(nq / max(nq + nt, 1), 4), "paired_share": round(float(paired), 4),
           "target_length": round(target, 5), "mean_edge": round(float(el.mean()), 5),
           "max_surface_distance": round(float(d.max()), 6)}
    return out, rep


def _feature_points(P, T, angle):
    """Points on edges whose dihedral angle exceeds angle (and on open borders)."""
    e = np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]])
    fid = np.tile(np.arange(len(T)), 3)
    n = np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    key = np.sort(e, 1)
    order = np.lexsort((key[:, 1], key[:, 0]))
    ks = key[order]
    same = np.all(ks[1:] == ks[:-1], 1)
    out = np.zeros(len(P), bool)
    i0, i1 = order[:-1][same], order[1:][same]
    c = np.einsum("ij,ij->i", n[fid[i0]], n[fid[i1]])
    sharp = np.degrees(np.arccos(np.clip(c, -1, 1))) > angle
    out[key[i0[sharp]].ravel()] = True
    # open border edges
    starts = np.r_[True, ~same]
    ends = np.r_[~same, True]
    single = starts & ends
    out[ks[single].ravel()] = True
    return out


def _edge_mids(Q, n0):
    """{(orig a, orig b): the edge point between them} from the split quads (c, m_prev, v, m_next)."""
    res = {}
    for q in Q:
        c, mp, v, mn = (int(x) for x in q)
        # a quad's corner v is an original point, its two neighbours mp / mn edge points
        res.setdefault(("v", v, mp), None)
    # rebuild: an edge point is adjacent to exactly two original points
    adj = {}
    for q in Q:
        c, mp, v, mn = (int(x) for x in q)
        for m in (mp, mn):
            adj.setdefault(m, set()).add(v)
    out = {}
    for m, vs in adj.items():
        if m >= n0 and len(vs) == 2:
            i, j = sorted(vs)
            out[(i, j)] = m
    return out


def _quad_edges(Q):
    a = np.concatenate([Q[:, 0], Q[:, 1], Q[:, 2], Q[:, 3]])
    b = np.concatenate([Q[:, 1], Q[:, 2], Q[:, 3], Q[:, 0]])
    return np.concatenate([a, b]), np.concatenate([b, a])
