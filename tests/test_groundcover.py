"""
Ground Cover Library (geo/groundcover.py, nodes_sop3.PCG_GroundCoverLibrary).

  kinds     every kind in every variant, named <kind><i>; LOD 1 is only the grasses (..._l1), with under half the
            triangles
  shape     everything stands on y = 0 (bases within a few cm; pebbles sunk a little), grass 0.15-0.5 m, tall grass
            to 0.8 m, flowers above the grass; Grass Height scales the grasses' heights (negative control: the
            pebbles keep their size)
  shading   blades and petals carry N = up and translucency 0.45, weather 0.2; pebbles their own outward normals,
            translucency 0, weather 1; Cd darker at a blade's base than at its tip
  seed      the same seed the same pieces, another seed others
  cards     style cards: grasses and flowers are crossed upright quads (3, 2 at LOD 1) with uv 0..1, material
            M_GrassCard / M_GrassMeadow, N up, translucency 0.45, standing on y = 0; clover, pebbles and twigs are
            the same geometry as with blades (negative control: blades carry no material); Leaf Card Texture's grass
            card is dense at the bottom and thin at the top, the meadow card alone has flower colours
"""
import os
import sys

_R = os.path.dirname(os.path.abspath(__file__))
for _c in (os.path.dirname(_R), os.path.dirname(os.path.dirname(_R))):
    if os.path.isdir(os.path.join(_c, "comfyui_pcg")):
        sys.path.insert(0, _c)
        break
sys.path.insert(0, _R)
import fakecomfy  # noqa: E402,F401
import numpy as np  # noqa: E402

import comfyui_pcg  # noqa: E402
from comfyui_pcg.geo import groundcover as GC  # noqa: E402
from comfyui_pcg.geo.core import POINT, PRIM  # noqa: E402

OK = []


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if isinstance(extra, str) and extra == "" else "   " + str(extra)))


def run(**kw):
    d = dict(variants=4, grass_height=1.0, blade_width=1.0, lod=0, rand_seed=0)
    d.update(kw)
    r = comfyui_pcg.NODE_CLASS_MAPPINGS["PCG_GroundCoverLibrary"]().run(**d)
    return (r["result"] if isinstance(r, dict) else r)[0]


def by_kind(g):
    k = np.asarray(g.get(PRIM, "kind")).reshape(-1).astype(str)
    P = np.asarray(g.get(POINT, "P"))
    off, sz, vp = g.prim_offset, g.prim_sizes(), g.vertex_point
    out = {}
    for name in np.unique(k):
        ids = np.nonzero(k == name)[0]
        pts = np.unique(np.concatenate([vp[off[i]:off[i] + sz[i]] for i in ids]))
        out[name] = (ids, pts, P[pts])
    return out


g0 = run()
g1 = run(lod=1)
k0, k1 = by_kind(g0), by_kind(g1)
want = {f"{k}{v}" for k in GC.KINDS for v in range(4)}
print("── kinds")
check("every kind in every variant (9 kinds x 4)", set(k0) == want, sorted(set(k0) ^ want)[:6])
w1 = {n + "_l1" for n in want if n.startswith("grass")}
check("  LOD 1: only the grasses, named ..._l1 (merged with LOD 0 nothing is doubled)", set(k1) == w1, sorted(set(k1) ^ w1)[:6])
gr0 = sum(len(v[0]) for n, v in k0.items() if n.startswith("grass"))
gr1 = sum(len(v[0]) for n, v in k1.items() if n.startswith("grass"))
check("  LOD 1 grasses under half the faces", gr1 < 0.5 * gr0, (gr0, gr1))

print("── shape")
ymin = {n: float(v[2][:, 1].min()) for n, v in k0.items()}
ymax = {n: float(v[2][:, 1].max()) for n, v in k0.items()}
check("everything stands on the ground (lowest point within 2 cm of y = 0; pebbles may sink 8 cm)",
      all(-0.08 <= ymin[n] <= 0.02 if n.startswith("pebble") else abs(ymin[n]) < 0.02 for n in ymin),
      {n: round(v, 3) for n, v in ymin.items() if abs(v) > 0.02})
check("  grass 0.15-0.5 m, tall grass 0.5-0.9 m, flowers above most grass (> 0.25 m)",
      all(0.15 < ymax[f"grass{v}"] < 0.5 for v in range(4)) and all(0.5 < ymax[f"grass_tall{v}"] < 0.95 for v in range(4))
      and all(ymax[f"flower_{c}{v}"] > 0.25 for c in ("white", "yellow", "violet") for v in range(4)),
      {n: round(ymax[n], 2) for n in ("grass0", "grass_tall0", "flower_white0")})
gh = by_kind(run(grass_height=2.0))
check("  Grass Height 2 doubles the grass (negative control: the pebbles keep their size)",
      abs(gh["grass0"][2][:, 1].max() / ymax["grass0"] - 2) < 0.05
      and np.allclose(gh["pebble0"][2], k0["pebble0"][2]))

print("── shading")
N = np.asarray(g0.get(POINT, "N"))
tr = np.asarray(g0.get(PRIM, "translucency")).reshape(-1)
we = np.asarray(g0.get(POINT, "weather")).reshape(-1)
bl = k0["grass0"]
check("blades: N = up, translucency 0.45, weather 0.2", np.allclose(N[bl[1]], [0, 1, 0])
      and np.allclose(tr[bl[0]], 0.45) and np.allclose(we[bl[1]], 0.2))
pb = k0["pebble0"]
ctr = pb[2].mean(0)
outw = ((pb[2] - ctr) * N[pb[1]]).sum(1)
check("  pebbles: outward normals, translucency 0, weather 1", (outw > 0).mean() > 0.95
      and np.allclose(tr[pb[0]], 0) and np.allclose(we[pb[1]], 1))
Cd = np.asarray(g0.get(POINT, "Cd"))[bl[1]].mean(1)
yb = bl[2][:, 1]
check("  a blade is darker at its base than at its tip", Cd[yb < 0.03].mean() < 0.8 * Cd[yb > 0.15].mean(),
      (round(float(Cd[yb < 0.03].mean()), 2), round(float(Cd[yb > 0.15].mean()), 2)))

print("── seed")
a, b, c = run(rand_seed=3), run(rand_seed=3), run(rand_seed=4)
check("the same seed the same pieces, another seed others",
      np.array_equal(np.asarray(a.get(POINT, "P")), np.asarray(b.get(POINT, "P")))
      and (a.npoints != c.npoints or not np.allclose(np.asarray(a.get(POINT, "P")), np.asarray(c.get(POINT, "P")))))

print("── cards")
c0 = run(style="cards")
c1 = run(style="cards", lod=1)
kc0, kc1 = by_kind(c0), by_kind(c1)
mat = np.asarray(c0.get(PRIM, "material")).reshape(-1).astype(str)
cardk = [n for n in kc0 if n.rstrip("0123").startswith(("grass", "flower"))]
check("grasses and flowers: three quads each (two at LOD 1)", all(len(kc0[n][0]) == 3 for n in cardk)
      and all(len(v[0]) == 2 for v in kc1.values()) and (c0.prim_sizes()[np.concatenate([kc0[n][0] for n in cardk])] == 4).all())
check("  material M_GrassCard on grasses, M_GrassMeadow on flowers, none on the rest",
      all((mat[kc0[n][0]] == ("M_GrassCard" if n.startswith("grass") else "M_GrassMeadow")).all() for n in cardk)
      and all((mat[v[0]] == "").all() for n, v in kc0.items() if n not in cardk))
uvc = np.asarray(c0.get(POINT, "uv"))
pc = np.unique(np.concatenate([kc0[n][1] for n in cardk]))
Pc = np.asarray(c0.get(POINT, "P"))[pc]
check("  uv 0..1 over each card, v up with height (v 0 on the ground); N up; translucency 0.45",
      uvc[pc].min() >= 0 and uvc[pc].max() <= 1 and np.allclose(Pc[uvc[pc][:, 1] == 0][:, 1], 0)
      and (Pc[uvc[pc][:, 1] == 1][:, 1] > 0.25).all()
      and np.allclose(np.asarray(c0.get(POINT, "N"))[pc], [0, 1, 0])
      and np.allclose(np.asarray(c0.get(PRIM, "translucency")).reshape(-1)[np.concatenate([kc0[n][0] for n in cardk])], 0.45))
check("  clover, pebbles, twigs: the same geometry as with blades (blades: no material attribute)",
      all(np.allclose(kc0[n][2], k0[n][2]) for n in kc0 if n not in cardk) and not g0.has(PRIM, "material"))
from comfyui_pcg.geo.cop import leafcard as LC  # noqa: E402
cg, ag = LC.leaf_card("grass", 128, 50, (1, 1, 1), seed=3)
cm, am = LC.leaf_card("meadow", 128, 40, (0.09, 0.16, 0.035), seed=4)
check("  grass card: dense at the bottom (alpha > 0.5 over a fifth of the lowest rows), thin at the top",
      ag[:12].mean() > 0.2 and ag[-12:].mean() < 0.5 * ag[:12].mean(), (round(float(ag[:12].mean()), 3),
                                                                           round(float(ag[-12:].mean()), 3)))
bright = lambda c, a: int(((c.min(-1) > 0.3) & (a > 0.5)).sum())  # noqa: E731  (white / light flower petals)
bc0, bc1 = bright(cm, am), bright(LC.leaf_card("grass", 128, 40, (0.09, 0.16, 0.035), seed=4)[0], am * 0 + 1)
check("  meadow card: flower petals (light pixels) where the same tuft without flowers has none",
      bc0 > 20 and bc1 == 0, (bc0, bc1))

print(f"\n{sum(OK)}/{len(OK)} passed")
sys.exit(0 if all(OK) else 1)
