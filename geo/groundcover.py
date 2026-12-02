"""
Ground cover library: the small things a close view of a meadow or a roadside is made of -- grass clumps of a few
dozen curved blades, dry grass with seed heads, wildflowers, clover, pebbles and twigs -- each kind built at the
origin (y up, base at y = 0) and tagged with a prim attribute `kind`, ready for Copy to Points with Piece Attribute
`kind` (scatter points carry the kind they want).

What the preview renderer (and an engine's foliage shader) needs is on them:
  Cd            a display colour multiplier, dark at a blade's base, light at its tip (multiplied with the
                instance's colour: the scatter gives each clump the meadow's colour)
  N             blades and petals carry the ground's up (0, 1, 0): seen from either side they shade like the ground
                they grow from, as foliage cards do; pebbles and twigs carry their own normals
  translucency  (prim) 0.45 on blades and petals (thin: the sun shines through), 0 on stones and wood
  weather       (point) 0.2 on blades (the renderer's wetness and snow mostly skip them), 1 on stones

Kinds (variants numbered 0..variants-1): grass, grass_tall, grass_dry, clover, flower_white, flower_yellow,
flower_violet, pebble, twig. Sizes are in metres: grass 0.2-0.5 m, tall grass to 0.8 m, pebbles 3-12 cm.
LOD 1 is the grasses alone, thinned for the middle distance. Deterministic for a seed.

style "cards" (appended; "blades" is the geometry above): the grasses and the flowers are crossed cards instead --
three upright quads (two at LOD 1) at 60 degrees, uv 0..1 over each, with the prim attribute material
M_GrassCard (grasses: a tuft texture drawn in white, coloured by Cd -- the instance's colour) or M_GrassMeadow
(flowers: blades and flower heads in their own colours) for Leaf Card Texture's grass / meadow kinds. A card shows
a few dozen blades for two triangles: many times the density for the same memory. Clover, pebbles and twigs stay
geometry.
"""
from __future__ import annotations

import math
import zlib

import numpy as np

from .core import Geometry, POINT, PRIM

KINDS = ("grass", "grass_tall", "grass_dry", "clover", "flower_white", "flower_yellow", "flower_violet",
         "pebble", "twig")


class _Mesh:
    def __init__(self):
        self.P, self.N, self.C, self.W, self.F, self.T = [], [], [], [], [], []

    def add(self, pts, faces, cd, n=None, weather=1.0, trans=0.0):
        o = len(self.P)
        self.P += [tuple(p) for p in pts]
        self.C += [tuple(c) for c in cd]
        self.N += [tuple(v) for v in (n if n is not None else [(0.0, 1.0, 0.0)] * len(pts))]
        self.W += [weather] * len(pts)
        for f in faces:
            self.F.append([o + i for i in f])
            self.T.append(trans)


def _blade(m, rng, base, h, w, lean_dir, lean, segs=3, col0=(0.55, 0.58, 0.5), col1=(1.2, 1.18, 0.92), twist=0.0):
    """A curved, tapering blade: segs quads and a tip, bending out along lean_dir."""
    bx, bz = base
    dx, dz = math.cos(lean_dir), math.sin(lean_dir)
    sx, sz = -dz, dx                                   # across the blade
    pts, cd = [], []
    for s in range(segs + 1):
        t = s / (segs + 1)
        off = lean * t * t                             # bends more toward the tip
        y = h * t * (1 - 0.25 * lean / max(h, 1e-6) * t)
        ww = w * (1 - t) ** 0.7
        a = twist * t
        cx, cz = bx + off * dx, bz + off * dz
        ux, uz = sx * math.cos(a) - dx * math.sin(a) * 0.3, sz * math.cos(a) - dz * math.sin(a) * 0.3
        pts += [(cx - ww * ux, y, cz - ww * uz), (cx + ww * ux, y, cz + ww * uz)]
        f = t ** 0.8
        c = tuple(col0[i] + (col1[i] - col0[i]) * f for i in range(3))
        cd += [c, c]
    off = lean
    pts.append((bx + off * dx, h * (1 - 0.25 * lean / max(h, 1e-6)), bz + off * dz))
    cd.append(col1)
    faces = [[2 * s, 2 * s + 1, 2 * s + 3, 2 * s + 2] for s in range(segs)]
    faces.append([2 * segs, 2 * segs + 1, 2 * segs + 2])
    m.add(pts, faces, cd, weather=0.2, trans=0.45)


def _clump(m, rng, blades, radius, h0, h1, w, lean_k, col0, col1, lod=0):
    if lod:
        blades = max(4, int(round(blades * 0.35)))
        w = w * 1.6                                    # fewer, wider blades: the same coverage
    for _ in range(blades):
        r = radius * math.sqrt(rng.random())
        a = rng.random() * 2 * math.pi
        bx, bz = r * math.cos(a), r * math.sin(a)
        h = h0 + (h1 - h0) * rng.random() ** 1.5
        # blades lean outward from the clump's centre, a little at random
        ld = a + (rng.random() - 0.5) * 1.2 if r > 1e-6 else rng.random() * 2 * math.pi
        lean = h * lean_k * (0.4 + 0.8 * rng.random())
        k = 0.85 + 0.3 * rng.random()
        _blade(m, rng, (bx, bz), h, w * (0.7 + 0.6 * rng.random()), ld, lean, segs=1 if lod else 2,
               col0=tuple(c * k for c in col0), col1=tuple(c * k for c in col1), twist=(rng.random() - 0.5) * 1.5)


def _seed_head(m, rng, h):
    """A thin stem with an oat-like head of a few hanging spikelets."""
    a = rng.random() * 2 * math.pi
    lean = 0.15 * h
    _blade(m, rng, (0.0, 0.0), h, 0.003, a, lean, segs=3, col0=(0.7, 0.68, 0.55), col1=(1.15, 1.08, 0.8))
    tx, tz = lean * math.cos(a), lean * math.sin(a)
    for j in range(5):
        y = h * (0.82 + 0.035 * j)
        b = a + j * 2.4
        ex, ez = 0.025 * math.cos(b), 0.025 * math.sin(b)
        p0 = (tx * 0.9, y, tz * 0.9)
        pts = [p0, (p0[0] + ex + 0.004, y - 0.03, p0[2] + ez), (p0[0] + ex - 0.004, y - 0.03, p0[2] + ez)]
        m.add(pts, [[0, 1, 2]], [(1.25, 1.12, 0.78)] * 3, weather=0.2, trans=0.45)


def _flower(m, rng, petal_col, centre_col, h):
    a = rng.random() * 2 * math.pi
    lean = 0.08 * h
    _blade(m, rng, (0.0, 0.0), h, 0.0035, a, lean, segs=2, col0=(0.45, 0.6, 0.35), col1=(0.8, 1.0, 0.55))
    hx, hz, hy = lean * math.cos(a), lean * math.sin(a), h - 0.02 * lean
    n = 5 + int(rng.random() * 3)
    rr = 0.016 + 0.014 * rng.random()
    for j in range(n):
        b = j * 2 * math.pi / n + rng.random() * 0.3
        c, s = math.cos(b), math.sin(b)
        w = 0.45 * rr
        tip = (hx + rr * c, hy + 0.15 * rr, hz + rr * s)
        p = [(hx, hy, hz), (hx + 0.5 * rr * c - w * s, hy + 0.08 * rr, hz + 0.5 * rr * s + w * c), tip,
             (hx + 0.5 * rr * c + w * s, hy + 0.08 * rr, hz + 0.5 * rr * s - w * c)]
        m.add(p, [[0, 1, 2, 3]], [petal_col] * 4, weather=0.2, trans=0.45)
    cr = 0.3 * rr
    p = [(hx + cr * math.cos(b), hy + 0.2 * rr, hz + cr * math.sin(b)) for b in np.linspace(0, 2 * math.pi, 7)[:-1]]
    m.add(p, [list(range(6))], [centre_col] * 6, weather=0.2, trans=0.2)
    # a few leaves at the foot
    for _ in range(3):
        _blade(m, rng, (0.0, 0.0), 0.08 + 0.06 * rng.random(), 0.012, rng.random() * 2 * math.pi, 0.06, segs=2,
               col0=(0.45, 0.55, 0.38), col1=(0.85, 0.95, 0.6))


def _clover(m, rng):
    """A low mat of three-lobed leaves, each on its stem."""
    for _ in range(9):
        r = 0.08 * math.sqrt(rng.random())
        a = rng.random() * 2 * math.pi
        cx, cz = r * math.cos(a), r * math.sin(a)
        y = 0.03 + 0.05 * rng.random()
        k = 0.85 + 0.3 * rng.random()
        _blade(m, rng, (cx, cz), y, 0.002, rng.random() * 2 * math.pi, 0.004, segs=1, col0=(0.5, 0.62, 0.4),
               col1=(0.75 * k, 0.95 * k, 0.6 * k))
        for j in range(3):
            b = a + j * 2 * math.pi / 3
            lr = 0.012
            ox, oz = cx + lr * math.cos(b), cz + lr * math.sin(b)
            p = [(ox + lr * math.cos(t), y + 0.004 * math.sin(3 * t), oz + lr * math.sin(t))
                 for t in np.linspace(0, 2 * math.pi, 7)[:-1]]
            m.add(p, [list(range(6))], [(0.75 * k, 0.95 * k, 0.6 * k)] * 6, weather=0.3, trans=0.35)


def _pebble(m, rng, size):
    """A squashed, jittered icosahedron (20 faces: a few centimetres across, smooth normals do the rest)."""
    t = (1 + 5 ** 0.5) / 2
    V = np.array([(-1, t, 0), (1, t, 0), (-1, -t, 0), (1, -t, 0), (0, -1, t), (0, 1, t), (0, -1, -t), (0, 1, -t),
                  (t, 0, -1), (t, 0, 1), (-t, 0, -1), (-t, 0, 1)], float)
    F = [(0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11), (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6),
         (7, 1, 8), (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9), (4, 9, 5), (2, 4, 11), (6, 2, 10),
         (8, 6, 7), (9, 8, 1)]
    V = V / np.linalg.norm(V, axis=1, keepdims=True)
    faces = F
    V *= 1 + 0.18 * np.array([rng.random() - 0.5 for _ in range(len(V))])[:, None]
    sc = np.array([1.0 + 0.4 * rng.random(), 0.45 + 0.25 * rng.random(), 0.8 + 0.4 * rng.random()]) * size
    P = V * sc
    P[:, 1] = P[:, 1] + 0.2 * sc[1]                    # sits a little sunk in
    Nn = V / sc * sc.mean()
    Nn /= np.linalg.norm(Nn, axis=1, keepdims=True)
    g = 0.75 + 0.5 * rng.random()
    tint = np.array([1.0, 0.97 + 0.04 * rng.random(), 0.9 + 0.1 * rng.random()]) * g
    cd = [tuple(tint * (0.75 + 0.35 * max(n[1], 0.0))) for n in Nn]
    m.add(P, [list(f) for f in faces], cd, n=[tuple(n) for n in Nn], weather=1.0, trans=0.0)


def _twig(m, rng):
    L = 0.25 + 0.35 * rng.random()
    a = rng.random() * 2 * math.pi
    d = np.array([math.cos(a), 0.0, math.sin(a)])
    s = np.array([-d[2], 0.0, d[0]])
    r = 0.008 + 0.006 * rng.random()
    pts, cd, nn = [], [], []
    for i in range(4):
        t = i / 3
        c = d * L * (t - 0.5) + np.array([0, r * 0.8 + 0.01 * math.sin(t * 3), 0])
        for k in range(4):
            b = k * math.pi / 2
            n = s * math.cos(b) + np.array([0, 1.0, 0]) * math.sin(b)
            pts.append(tuple(c + r * n))
            nn.append(tuple(n))
            cd.append((0.55, 0.45, 0.35))
    faces = [[4 * i + k, 4 * i + (k + 1) % 4, 4 * (i + 1) + (k + 1) % 4, 4 * (i + 1) + k]
             for i in range(3) for k in range(4)]
    m.add(pts, faces, cd, n=nn, weather=1.0, trans=0.0)


_CARD_SIZE = {"grass": (0.46, 0.36), "grass_tall": (0.5, 0.72), "grass_dry": (0.46, 0.46),
              "flower_white": (0.44, 0.52), "flower_yellow": (0.44, 0.5), "flower_violet": (0.44, 0.55)}


def _cards(rng, kind, gh, lod):
    """Crossed cards for a grass or flower kind: (P, faces, uv)."""
    w0, h0 = _CARD_SIZE[kind]
    w = w0 * (0.85 + 0.3 * rng.random())
    h = h0 * gh * (0.85 + 0.3 * rng.random())
    n = 2 if lod else 3
    a0 = rng.random() * math.pi
    P, F, UV = [], [], []
    for i in range(n):
        a = a0 + i * math.pi / n + 0.2 * (rng.random() - 0.5)
        dx, dz = math.cos(a) * w / 2, math.sin(a) * w / 2
        ox, oz = 0.05 * (rng.random() - 0.5), 0.05 * (rng.random() - 0.5)
        tilt = 0.12 * (rng.random() - 0.5)                    # leaning a little toward one face or the other
        tx, tz = -math.sin(a) * tilt * h, math.cos(a) * tilt * h
        o = len(P)
        P += [(ox - dx, 0.0, oz - dz), (ox + dx, 0.0, oz + dz), (ox + dx + tx, h, oz + dz + tz),
              (ox - dx + tx, h, oz - dz + tz)]
        UV += [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]
        F.append([o, o + 1, o + 2, o + 3])
    return P, F, UV


def library(variants=4, seed=0, grass_height=1.0, blade_width=1.0, lod=0, style="blades"):
    """Every kind x variants as one geometry (prim attribute kind = '<kind><i>'). grass_height / blade_width scale
    the grasses. lod 1: only the grasses, with a third of the blades (wider, one bend each) for the middle distance,
    a tenth of the triangles (the other kinds have one level: merge both libraries and nothing is doubled).
    style "cards": the grasses and flowers as crossed cards (see the module docstring)."""
    import random as _r
    gh, bw = float(grass_height), float(blade_width)
    if style not in ("blades", "cards"):
        raise ValueError(f"Ground Cover Library: Style must be blades or cards, got {style!r}")
    parts = []
    for kind in KINDS:
        if lod and not kind.startswith("grass"):
            continue
        for v in range(int(variants)):
            rng = _r.Random(zlib.crc32(f"{kind}:{v}:{int(seed)}".encode()))
            m = _Mesh()
            if style == "cards" and kind in _CARD_SIZE:
                P_, F_, UV_ = _cards(rng, kind, gh, lod)
                g = Geometry.from_mesh(np.asarray(P_, np.float32), F_)
                g.set(POINT, "Cd", np.ones((len(P_), 3), np.float32))
                g.set(POINT, "N", np.tile(np.array([[0.0, 1.0, 0.0]], np.float32), (len(P_), 1)))
                g.set(POINT, "uv", np.asarray(UV_, np.float32))
                g.set(POINT, "weather", np.full((len(P_), 1), 0.2, np.float32))
                g.set(PRIM, "translucency", np.full((g.nprims, 1), 0.45, np.float32))
                g.set_string(PRIM, "material", np.full(g.nprims, "M_GrassCard" if kind.startswith("grass")
                                                       else "M_GrassMeadow"))
                lsuf = "_l1" if lod and kind.startswith("grass") else ""
                g.set_string(PRIM, "kind", np.full(g.nprims, f"{kind}{v}{lsuf}"))
                parts.append(g)
                continue
            if kind == "grass":
                _clump(m, rng, 22 + int(10 * rng.random()), 0.07, 0.16 * gh, 0.42 * gh, 0.007 * bw, 0.35,
                       (0.5, 0.56, 0.45), (1.15, 1.18, 0.9), lod)
            elif kind == "grass_tall":
                _clump(m, rng, 16 + int(8 * rng.random()), 0.06, 0.35 * gh, 0.75 * gh, 0.006 * bw, 0.3,
                       (0.5, 0.56, 0.45), (1.2, 1.2, 0.9), lod)
                for _ in range(2):
                    _seed_head(m, rng, (0.7 + 0.25 * rng.random()) * gh)
            elif kind == "grass_dry":
                _clump(m, rng, 18 + int(8 * rng.random()), 0.08, 0.2 * gh, 0.5 * gh, 0.006 * bw, 0.5,
                       (0.75, 0.7, 0.55), (1.35, 1.25, 0.88), lod)
                _seed_head(m, rng, (0.55 + 0.2 * rng.random()) * gh)
            elif kind == "clover":
                _clover(m, rng)
            elif kind.startswith("flower_"):
                pc, cc = {"flower_white": ((1.9, 1.9, 1.85), (1.6, 1.3, 0.3)),
                          "flower_yellow": ((1.9, 1.55, 0.3), (1.2, 0.8, 0.2)),
                          "flower_violet": ((1.0, 0.6, 1.6), (1.5, 1.4, 0.5))}[kind]
                for j in range(3):
                    off = (0.06 * (rng.random() - 0.5), 0.06 * (rng.random() - 0.5))
                    m0 = _Mesh()
                    _flower(m0, rng, pc, cc, (0.3 + 0.25 * rng.random()) * gh)
                    P0 = np.array(m0.P)
                    P0[:, 0] += off[0]
                    P0[:, 2] += off[1]
                    o = len(m.P)
                    m.P += [tuple(p) for p in P0]
                    m.N += m0.N
                    m.C += m0.C
                    m.W += m0.W
                    m.F += [[o + i for i in f] for f in m0.F]
                    m.T += m0.T
            elif kind == "pebble":
                for j in range(1 + int(3 * rng.random())):
                    m0 = _Mesh()
                    _pebble(m0, rng, 0.03 + 0.09 * rng.random() ** 2)
                    P0 = np.array(m0.P)
                    P0[:, 0] += 0.15 * (rng.random() - 0.5) * (j > 0)
                    P0[:, 2] += 0.15 * (rng.random() - 0.5) * (j > 0)
                    o = len(m.P)
                    m.P += [tuple(p) for p in P0]
                    m.N += m0.N
                    m.C += m0.C
                    m.W += m0.W
                    m.F += [[o + i for i in f] for f in m0.F]
                    m.T += m0.T
            elif kind == "twig":
                _twig(m, rng)
            g = Geometry.from_mesh(np.asarray(m.P, np.float32), m.F)
            g.set(POINT, "Cd", np.asarray(m.C, np.float32))
            g.set(POINT, "N", np.asarray(m.N, np.float32))
            g.set(POINT, "weather", np.asarray(m.W, np.float32).reshape(-1, 1))
            g.set(PRIM, "translucency", np.asarray(m.T, np.float32).reshape(-1, 1))
            lsuf = "_l1" if lod and kind.startswith("grass") else ""
            g.set_string(PRIM, "kind", np.full(g.nprims, f"{kind}{v}{lsuf}"))
            parts.append(g)
    from .ops import merge
    out = merge(*parts)
    return out
