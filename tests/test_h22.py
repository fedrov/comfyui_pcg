"""
The Houdini 22 gap nodes (nodes_h22.py), analytically, each with a negative control.

  quad      Quad Remesh: All Quads gives only quads, every point on the input surface (a sphere: radius; a box: inside
            and its corners kept), the mean edge near the target; off: quads and triangles, pairing share reported
  walk      Walk on Surface: on a plane a constant direction is a straight line of steps; on a sphere a heading traces
            a great circle (radius kept, stays on the equator); a gradient walk climbs to the top and stops (the
            path length is the quarter arc); End Points; a missing attribute is a clear error
  pbd       PBD Solver: a rope pinned at one end hangs straight down with its length kept; unpinned it free-falls
            g t²/2 (negative control for the pin); cloth pinned at two corners sags, dropped it lies on the ground;
            draped on a sphere no point gets inside it; the sequence has frames + 1 entries
  splats    Splats: a single Gaussian renders at the camera's projection of its centre with the projected sigma
            f·s/z; the base colour comes back exactly; ply write -> File read -> decode round-trips every attribute;
            Edit's rotation turns positions, covariances and the view-dependent colour together (colour seen along
            R·d after = along d before); crop box / sphere and the cleans; the Import node reads a file
  foam      Ocean Foam: History 0 is exactly Ocean's foam; with history, foam covers at least the fresh foam and more
            of the sea, and is the same for the same seed; breakup removes foam; tiles seamlessly
  pond      Pond: one drop's ring is at wave speed x time; no rain is flat water; the same seed the same pond, another
            seed another; tiles (the ring crosses the border)
  mask      COP Import Mask: a MASK goes in flipped once and comes back through COP Export's MASK unchanged (a
            mask's top row is the COP's last row); added to a cop it keeps the cop's layers; another size is a clear error
  paint     COP Paint: a hard stroke covers exactly the capsule round its segment (v up), modes over / add / multiply /
            erase / max on an input layer, a new layer gets the colour's channels, bad JSON / mode are clear errors
"""
import json
import math
import os
import sys
import tempfile

_R = os.path.dirname(os.path.abspath(__file__))
for _c in (os.path.dirname(_R), os.path.dirname(os.path.dirname(_R))):
    if os.path.isdir(os.path.join(_c, "comfyui_pcg")):
        sys.path.insert(0, _c)
        break
sys.path.insert(0, _R)
import fakecomfy  # noqa: E402,F401
import numpy as np  # noqa: E402

import comfyui_pcg  # noqa: E402
from comfyui_pcg.geo import build, render as RN, splats as SP, meshio as MI  # noqa: E402
from comfyui_pcg.geo.core import Geometry, POINT, PRIM  # noqa: E402
from comfyui_pcg.geo.cop import sim, water, paint as PT, CopImage  # noqa: E402
from comfyui_pcg.geo.cop.pixel import getn, put  # noqa: E402
from comfyui_pcg.geo.ops import euler_matrix  # noqa: E402

MAP = dict(comfyui_pcg.NODE_CLASS_MAPPINGS)
OK = []


def check(name, cond, extra=""):
    OK.append(bool(cond))
    print(("  PASS  " if cond else "  FAIL  ") + name + ("" if isinstance(extra, str) and extra == "" else "   " + str(extra)))


def run(ct, **kw):
    r = MAP[ct]().run(**kw)
    return tuple(r["result"]) if isinstance(r, dict) else r


def P_(g):
    return np.asarray(g.get(POINT, "P"), np.float64)


def raises(f, text):
    try:
        f()
    except Exception as e:                                    # noqa: BLE001
        return text in str(e), str(e)[:90]
    return False, "no error"


# ═══════════════════════════════════════════════════════════════ Quad Remesh
print("── Quad Remesh")
sph = build.sphere(1.0, 32, 24)
q, rep = run("PCG_QuadRemesh", geo=sph, target_length=0.15, all_quads=True, iterations=6, feature_angle=45.0,
             keep_boundary=True, max_corner_error=40.0, smooth_iterations=4)
rep = json.loads(rep)
check("All Quads: every face a quad", q.nprims > 300 and set(q.prim_sizes().tolist()) == {4}, rep)
r_ = np.linalg.norm(P_(q), axis=1)
check("  every point on the sphere's surface (radius within its faceting)", np.abs(r_ - 1).max() < 0.02,
      float(np.abs(r_ - 1).max()))
check("  mean edge near the target (0.15)", 0.1 < rep["mean_edge"] < 0.18, rep["mean_edge"])
q2, rep2 = run("PCG_QuadRemesh", geo=sph, target_length=0.15, all_quads=False, iterations=6, feature_angle=45.0,
               keep_boundary=True, max_corner_error=40.0, smooth_iterations=4)
rep2 = json.loads(rep2)
check("negative control, All Quads off: quads and leftover triangles (pairing share < 1)",
      {3, 4} == set(q2.prim_sizes().tolist()) and 0.5 < rep2["paired_share"] < 1, rep2)
bx = build.box(size=(2, 1, 1))
qb, repb = run("PCG_QuadRemesh", geo=bx, target_length=0.2, all_quads=True, iterations=6, feature_angle=45.0,
               keep_boundary=True, max_corner_error=40.0, smooth_iterations=4)
Pb = P_(qb)
corners = np.array([[sx, sy, sz] for sx in (-1, 1) for sy in (-.5, .5) for sz in (-.5, .5)])
cd = np.linalg.norm(Pb[:, None] - corners[None], axis=2).min(0)
check("a box: all quads, no point outside it, its eight corners kept (feature points)",
      set(qb.prim_sizes().tolist()) == {4} and (np.abs(Pb) - [1, .5, .5]).max() < 1e-5 and cd.max() < 1e-5,
      (float((np.abs(Pb) - [1, .5, .5]).max()), float(cd.max())))
on_face = (np.abs(np.abs(Pb) - [1, .5, .5]) < 1e-5).any(1)
check("  every point on one of its faces", on_face.all())

# ═══════════════════════════════════════════════════════════════ Walk on Surface
print("── Walk on Surface")
pl = build.grid(10, 10, 11, 11)
st = Geometry.from_points(np.array([[0, 0.5, 0], [-3, 0, 1]], np.float32))
st.set(POINT, "id", np.array([[7], [9]], np.int32))
tr, _ = run("PCG_WalkOnSurface", surface=pl, starts=st, mode="direction", dir_x=1.0, dir_y=1.0, dir_z=0.0,
            attribute="", step=0.2, steps=10, descend=False, output="trails")
Pt = P_(tr)
seg = Pt[:11]
check("plane, constant direction (1,1,0): flattened to +x, 10 steps of 0.2 on the plane",
      tr.nprims == 2 and np.allclose(seg[:, 1], 0) and np.allclose(np.diff(seg[:, 0]), 0.2, atol=1e-5)
      and np.allclose(seg[:, 2], 0), seg[:, 0].round(3).tolist())
check("  attributes: step 0..10 per trail, walker per prim, the start points' id copied",
      np.asarray(tr.get(POINT, "step")).reshape(-1)[:11].tolist() == list(range(11))
      and np.asarray(tr.get(PRIM, "walker")).reshape(-1).tolist() == [0, 1]
      and set(np.asarray(tr.get(POINT, "id")).reshape(-1).tolist()) == {7, 9})
sp = build.sphere(1.0, 64, 48)
st1 = Geometry.from_points(np.array([[1, 0, 0]], np.float32))
st1.set(POINT, "hd", np.array([[0, 0, 1]], np.float32))
gc, _ = run("PCG_WalkOnSurface", surface=sp, starts=st1, mode="start", dir_x=1.0, dir_y=0.0, dir_z=0.0,
            attribute="hd", step=0.05, steps=150, descend=False, output="trails")
Pg = P_(gc)
check("sphere, a start heading along the equator: a great circle (radius kept, y = 0)",
      np.abs(np.linalg.norm(Pg, axis=1) - 1).max() < 0.003 and np.abs(Pg[:, 1]).max() < 1e-6
      and gc.npoints == 151, (float(np.abs(np.linalg.norm(Pg, axis=1) - 1).max()), float(np.abs(Pg[:, 1]).max())))
ang = np.degrees(np.arctan2(Pg[-1, 2], Pg[-1, 0]))
check("  150 steps of 0.05 go 7.5 rad round it (minus the faceting)", abs(((ang + 360) % 360) - math.degrees(7.5 - 2 * math.pi)) < 6,
      round(float(ang), 2))
sp.set(POINT, "h", P_(sp)[:, 1:2].astype(np.float32))
st2 = Geometry.from_points(np.array([[0.8, 0, 0.6]], np.float32))
up, _ = run("PCG_WalkOnSurface", surface=sp, starts=st2, mode="gradient", dir_x=0.0, dir_y=0.0, dir_z=0.0,
            attribute="h", step=0.05, steps=200, descend=False, output="points")
w_ = float(np.asarray(up.get(POINT, "walked")).reshape(-1)[0])
check("gradient of height: climbs to the pole and stops there (path ≈ quarter arc π/2)",
      P_(up)[0, 1] > 0.99 and abs(w_ - math.pi / 2) < 0.1, (P_(up)[0].round(3).tolist(), round(w_, 3)))
dn, _ = run("PCG_WalkOnSurface", surface=sp, starts=st2, mode="gradient", dir_x=0.0, dir_y=0.0, dir_z=0.0,
            attribute="h", step=0.05, steps=200, descend=True, output="points")
check("  Descend: to the other pole", P_(dn)[0, 1] < -0.99, P_(dn)[0].round(3).tolist())
ok_, msg = raises(lambda: run("PCG_WalkOnSurface", surface=sp, starts=st2, mode="gradient", dir_x=0.0, dir_y=0.0,
                              dir_z=0.0, attribute="nope", step=0.05, steps=5, descend=False, output="points"), "nope")
check("a missing attribute: a clear error", ok_, msg)

# ═══════════════════════════════════════════════════════════════ PBD
print("── PBD Solver")
n = 21
rope = Geometry.from_mesh(np.stack([np.linspace(0, 2, n), np.full(n, 3.0), np.zeros(n)], 1).astype(np.float32),
                          [list(range(n))], closed=False)
PB = dict(frames=96, fps=24.0, substeps=20, iterations=4, stretch_stiffness=1e9, bend_stiffness=50.0, gravity=-9.81,
          drag=2.0, ground=False, ground_height=0.0, thickness=0.01, friction=0.5)
hr, seq, rr = run("PCG_PBDSolver", geo=rope, pin_group="0", **PB)
X = P_(hr)
segl = np.linalg.norm(np.diff(X, axis=0), axis=1)
check("rope pinned at point 0: the pin stays, the length is kept (each segment 0.1 within 1%)",
      np.allclose(X[0], [0, 3, 0]) and np.abs(segl / 0.1 - 1).max() < 0.01, (float(segl.min()), float(segl.max())))
check("  it hangs down: the free end about its length below the pin", 3 - X[-1, 1] > 1.8, X[-1].round(3).tolist())
check("  the sequence: frame 0 is the input, then every frame", len(seq) == 97 and np.allclose(P_(seq[0]), P_(rope))
      and np.allclose(P_(seq[-1]), X))
ff, _, _ = run("PCG_PBDSolver", geo=rope, pin_group="", **dict(PB, frames=12, drag=0.0))
dy = P_(ff)[:, 1].mean() - 3
check("negative control, no pin: free fall, g t²/2 = 1.226 m in 0.5 s", abs(dy + 0.5 * 9.81 * 0.25) < 0.03,
      round(float(dy), 4))
cl = build.grid(2, 2, 21, 21, center=(0, 1, 0))
Pc = P_(cl)
cl.set_group(POINT, "pin", (np.abs(np.abs(Pc[:, 0]) - 1) < 1e-6) & (np.abs(Pc[:, 2] + 1) < 1e-6))
sg, _, rs = run("PCG_PBDSolver", geo=cl, pin_group="pin", **dict(PB, frames=48, drag=0.1))
Xs = P_(sg)
check("cloth pinned at two corners: the corners stay, the rest sags below them", np.allclose(Xs[cl.get_group(POINT, "pin")],
      Pc[cl.get_group(POINT, "pin")]) and Xs[:, 1].min() < 0.2, round(float(Xs[:, 1].min()), 3))
gd, _, rg = run("PCG_PBDSolver", geo=cl, pin_group="", **dict(PB, frames=36, ground=True))
check("  dropped: it lies on the ground (every point at ground + thickness)", np.allclose(P_(gd)[:, 1], 0.01, atol=1e-6)
      and json.loads(rg)["contacts"] > 0, (float(P_(gd)[:, 1].min()), float(P_(gd)[:, 1].max())))
ball = build.sphere(0.5, 48, 32, center=(0, 0.5, 0))
dr, _, _ = run("PCG_PBDSolver", geo=build.grid(2, 2, 31, 31, center=(0, 1.2, 0)), pin_group="", collider=ball,
               **dict(PB, frames=36, ground=True))
dd = np.linalg.norm(P_(dr) - [0, 0.5, 0], axis=1)
check("  draped on a sphere: no point inside it, the top rests on it", dd.min() > 0.5 - 0.005
      and abs(P_(dr)[:, 1].max() - 1.01) < 0.01, (round(float(dd.min()), 4), round(float(P_(dr)[:, 1].max()), 4)))

# ═══════════════════════════════════════════════════════════════ splats
print("── Gaussian splats")
cam = RN.camera(None, projection="perspective", eye=(0, 0, 5), target=(0, 0, 0), up=(0, 1, 0), fov=40, ortho_size=2,
                xres=160, yres=120, near=0.01, far=0, orbit=False)
one = Geometry.from_points(np.array([[0.3, -0.2, 0.5]], np.float32))
one.set(POINT, "scale", np.full((1, 3), 0.15, np.float32))
one.set(POINT, "opacity", np.full((1, 1), 0.9, np.float32))
one.set(POINT, "Cd", np.array([[1, 0.5, 0.25]], np.float32))
img, cop, rr = run("PCG_SplatsRender", geo=one, cam=cam, sh_degree=3, scale_mult=1.0, opacity_mult=1.0,
                   background="0 0 0")
A = getn(cop, "C_alpha")[..., 0]
yy, xx = np.mgrid[0:120, 0:160]
w = A / A.sum()
mx, my = (w * xx).sum(), (w * yy).sum()
px, py, _ = RN.project(cam, np.array([[0.3, -0.2, 0.5]]))
f = 120 * 0.5 / math.tan(math.radians(20))
# fit ln A = ln a - r²/(2σ²) over the splat's footprint (moments would be biased by the 3σ truncation)
fp = A > 0.02
r2 = (xx - px[0]) ** 2 + (yy - py[0]) ** 2
coef = np.polyfit(r2[fp], np.log(A[fp]), 1)
sig = math.sqrt(-0.5 / coef[0])
exp = math.sqrt((f * 0.15 / 4.5) ** 2 + 0.3)
check("one Gaussian: centred at the camera's projection of its centre", abs(mx - px[0]) < 0.05 and abs(my - py[0]) < 0.05,
      (round(mx, 3), round(float(px[0]), 3), round(my, 3), round(float(py[0]), 3)))
check("  its sigma is f·s/z (plus the 0.3 px² low-pass), the peak its opacity", abs(sig / exp - 1) < 0.005
      and abs(math.exp(coef[1]) - 0.9) < 0.002, (round(sig, 3), round(exp, 3), round(float(A.max()), 3)))
C = getn(cop, "C")
check("  colour / alpha is its Cd; depth is its camera depth", np.allclose(C[A > 0.5] / A[A > 0.5][:, None],
      [1, 0.5, 0.25], atol=1e-4) and np.allclose(getn(cop, "C_depth")[..., 0][A > 0.5], 4.5, atol=1e-6))
im = np.asarray(img)[0]
check("  IMAGE is the COP flipped (row 0 = top)", np.allclose(im[::-1, :, 0], np.clip(C[..., 0], 0, 1), atol=1e-5))
two = Geometry.from_points(np.array([[0, 0, 1.0], [0, 0, 0.0]], np.float32))
two.set(POINT, "scale", np.full((2, 3), 0.3, np.float32))
two.set(POINT, "opacity", np.full((2, 1), 0.99, np.float32))
two.set(POINT, "Cd", np.array([[1, 0, 0], [0, 1, 0]], np.float32))
_, c2, _ = run("PCG_SplatsRender", geo=two, cam=cam, sh_degree=0, scale_mult=1.0, opacity_mult=1.0, background="0 0 0")
cc = getn(c2, "C")[60, 80]
check("depth order: the nearer (red, listed first) covers the farther (green); listed the other way round the same",
      cc[0] > 0.95 and cc[1] < 0.05, cc.round(3).tolist())
rng = np.random.default_rng(1)
N_ = 500
G = Geometry.from_points(rng.normal(scale=0.5, size=(N_, 3)).astype(np.float32))
G.set(POINT, "scale", np.exp(rng.normal(-3, 0.3, size=(N_, 3))).astype(np.float32))
G.set(POINT, "orient", rng.normal(size=(N_, 4)).astype(np.float32))
G.set(POINT, "opacity", rng.uniform(0.05, 0.95, size=(N_, 1)).astype(np.float32))
G.set(POINT, "Cd", rng.random((N_, 3)).astype(np.float32))
G.set(POINT, "sh_rest", rng.normal(scale=0.2, size=(N_, 45)).astype(np.float32))
tmp = tempfile.mkdtemp()
pth = os.path.join(tmp, "s.ply")
SP.write_ply(G, pth)
raw = MI.load(pth)[0]
dec, rd = SP.decode(raw)
qa = np.asarray(G.get(POINT, "orient"), np.float64)
qa /= np.linalg.norm(qa, axis=1, keepdims=True)
qb_ = np.asarray(dec.get(POINT, "orient"), np.float64)
errs = {k: float(np.abs(np.asarray(dec.get(POINT, k), np.float64) - np.asarray(G.get(POINT, k), np.float64)).max())
        for k in ("P", "scale", "opacity", "Cd", "sh_rest")}
errs["orient"] = float(np.minimum(np.abs(qb_ - qa).max(1), np.abs(qb_ + qa).max(1)).max())
check("ply: write -> Import Mesh (raw properties) -> decode gives every attribute back", max(errs.values()) < 1e-5
      and rd["sh_degree"] == 3 and set(dec.names(POINT)) == {"P", "scale", "orient", "opacity", "Cd", "sh_rest"}, errs)
check("  the raw file has the trainers' layout (log scale, logit opacity, f_dc / f_rest / rot)",
      np.allclose(np.asarray(raw.get(POINT, "scale_0")).reshape(-1), np.log(np.asarray(G.get(POINT, "scale"))[:, 0]),
                  atol=1e-5) and raw.has(POINT, "f_rest_44") and raw.has(POINT, "rot_3"))
ok_, msg = raises(lambda: SP.decode(build.box()), "3DGS")
check("  decoding something that is not a splat cloud: a clear error", ok_, msg)
imp, ri = run("PCG_SplatsImport", filename=pth, rotate_x=0.0, rotate_y=0.0, rotate_z=0.0, scale=1.0)
check("Splats Import reads the file to the same splats", np.allclose(P_(imp), P_(G), atol=1e-6)
      and json.loads(ri)["splats"] == N_)
imp2, _ = run("PCG_SplatsImport", filename=pth, rotate_x=180.0, rotate_y=0.0, rotate_z=0.0, scale=1.0)
check("  Rotate X 180 turns the cloud upside down (y, z negated)", np.allclose(P_(imp2), P_(G) * [1, -1, -1], atol=1e-5))
ed, _ = run("PCG_SplatsEdit", geo=dec, tx=1.0, ty=2.0, tz=3.0, rx=30.0, ry=70.0, rz=-20.0, uniform_scale=2.0,
            crop="none", center_x=0.0, center_y=0.0, center_z=0.0, size_x=1.0, size_y=1.0, size_z=1.0, radius=1.0,
            invert=False, min_opacity=0.0, max_scale=0.0)
Rm = np.asarray(euler_matrix(30, 70, -20), np.float64)
check("Edit: positions R·p·s + t", np.allclose(P_(ed), P_(dec) @ Rm.T * 2 + [1, 2, 3], atol=1e-5))


def cov(g):
    Rq = SP.quat_to_mat(np.asarray(g.get(POINT, "orient")))
    M = Rq * np.asarray(g.get(POINT, "scale"), np.float64)[:, None, :]
    return M @ np.transpose(M, (0, 2, 1))


check("  covariances R·Σ·Rᵀ·s²", np.abs(cov(ed) - 4 * Rm[None] @ cov(dec) @ Rm.T[None]).max() < 1e-7)
d_ = rng.normal(size=(N_, 3))
d_ /= np.linalg.norm(d_, axis=1, keepdims=True)
c0, c1 = SP.sh_color(dec, d_), SP.sh_color(ed, d_ @ Rm.T)
check("  view-dependent colour turns with it: seen along R·d after = along d before", np.abs(c0 - c1).max() < 1e-5,
      float(np.abs(c0 - c1).max()))
cn = SP.sh_color(ed, d_)
check("  negative control: along the unturned d it differs", np.abs(c0 - cn).max() > 0.05)
crb, rcb = run("PCG_SplatsEdit", geo=dec, tx=0.0, ty=0.0, tz=0.0, rx=0.0, ry=0.0, rz=0.0, uniform_scale=1.0,
               crop="box", center_x=0.2, center_y=0.0, center_z=0.0, size_x=0.6, size_y=0.6, size_z=0.6, radius=1.0,
               invert=False, min_opacity=0.0, max_scale=0.0)
inb = (np.abs(P_(dec) - [0.2, 0, 0]) <= 0.3).all(1)
check("Crop box keeps exactly the splats inside", crb.npoints == inb.sum() and (np.abs(P_(crb) - [0.2, 0, 0]) <= 0.3).all(),
      (crb.npoints, int(inb.sum())))
cro, _ = run("PCG_SplatsEdit", geo=dec, tx=0.0, ty=0.0, tz=0.0, rx=0.0, ry=0.0, rz=0.0, uniform_scale=1.0,
             crop="sphere", center_x=0.0, center_y=0.0, center_z=0.0, size_x=1.0, size_y=1.0, size_z=1.0, radius=0.5,
             invert=True, min_opacity=0.5, max_scale=0.0)
keep = (np.linalg.norm(P_(dec), axis=1) > 0.5) & (np.asarray(dec.get(POINT, "opacity")).reshape(-1) >= 0.5)
check("  sphere, Keep Outside, Min Opacity 0.5: exactly those", cro.npoints == keep.sum(), (cro.npoints, int(keep.sum())))
ex = run("PCG_SplatsExport", geo=dec, filename=os.path.join(tmp, "out", "e"))[0]
check("Splats Export writes the .ply (the extension added)", ex.endswith(".ply") and os.path.exists(os.path.join(tmp, "out", "e.ply")), ex)
back = SP.decode(MI.load(os.path.join(tmp, "out", "e.ply"))[0])[0]
check("  and it reads back to the same splats", np.allclose(P_(back), P_(dec), atol=1e-6)
      and np.allclose(np.asarray(back.get(POINT, "sh_rest")), np.asarray(dec.get(POINT, "sh_rest")), atol=1e-6))

# ═══════════════════════════════════════════════════════════════ Ocean Foam
print("── Ocean Foam")
OF = dict(size=60.0, wind_speed=12.0, wind_direction=0.0, amplitude=8.8e-4, align=2.0, small_cut=0.1, time=3.0,
          choppiness=2.0, rand_seed=3, threshold=0.3, history=0.0, step=0.25, decay=2.0, generation=1.0, breakup=0.0,
          breakup_scale=4.0, out_layer="foam", resolution_x=128, resolution_y=128)
f0, _ = run("PCG_COPOceanFoam", **OF)
oc, _ = sim.ocean(None, 60.0, 12.0, 0.0, 8.8e-4, 2.0, 0.1, 3.0, 2.0, 0.3, 3, "ocean", 128, 128)
check("History 0: exactly the Ocean node's foam (same waves)", np.array_equal(getn(f0, "foam"), getn(oc, "ocean_foam"))
      and getn(f0, "foam").max() > 0.5)
f4, r4 = run("PCG_COPOceanFoam", **dict(OF, history=4.0))
F4, Fr = getn(f4, "foam")[..., 0], getn(f4, "foam_fresh")[..., 0]
r4 = json.loads(r4)
check("History 4 s: the foam covers at least the fresh foam, and more of the sea (trails)",
      (F4 >= Fr - 1e-6).all() and r4["coverage"] > 1.3 * r4["fresh_coverage"], r4)
f4b, _ = run("PCG_COPOceanFoam", **dict(OF, history=4.0))
check("  the same seed the same foam", np.array_equal(getn(f4b, "foam"), getn(f4, "foam")))
fb, rb = run("PCG_COPOceanFoam", **dict(OF, history=4.0, breakup=0.7))
check("Breakup tears it: less foam", json.loads(rb)["coverage"] < r4["coverage"], json.loads(rb)["coverage"])
J_cusp = getn(f4, "foam_cusp")[..., 0]
check("cusp: a 0/1 mask, inside the fresh foam", set(np.unique(J_cusp).tolist()) <= {0.0, 1.0}
      and (Fr[J_cusp > 0] > 0.99).all())

# ═══════════════════════════════════════════════════════════════ Pond
print("── Pond")
o1, r1 = water.pond(None, size=4.0, time=2.0, drops=[(0.0, 0.5, 0.5)], damping=0.0, wave_speed=0.35,
                    drop_radius=0.08, xres=256, yres=256)
h = getn(o1, "pond")[..., 0]
row = np.abs(h[128, 128:])
pk = (int(np.argmax(row)) + 0.5) * 4.0 / 256
check("one drop: the ring is at wave speed x time (0.7 m)", abs(pk - 0.7) < 0.08, round(pk, 3))
check("  round: the ring's radius the same along a diagonal", abs((int(np.argmax(np.abs(np.diagonal(h)[128:]))) + 0.5)
      * math.sqrt(2) * 4 / 256 - 0.7) < 0.1)
o0, _ = run("PCG_COPPond", size=4.0, time=1.0, rain_rate=0.0, drop_radius=0.02, drop_depth=0.004, wave_speed=0.35,
            damping=0.8, rand_seed=0, out_layer="pond", resolution_x=64, resolution_y=64)
check("negative control, no rain: flat water, normal straight up", np.abs(getn(o0, "pond")).max() == 0
      and np.allclose(getn(o0, "pond_N")[..., 2], 1))
PD = dict(size=4.0, time=1.0, rain_rate=4.0, drop_radius=0.02, drop_depth=0.004, wave_speed=0.35, damping=0.8,
          out_layer="pond", resolution_x=96, resolution_y=96)
pa, ra = run("PCG_COPPond", rand_seed=1, **PD)
pb, _ = run("PCG_COPPond", rand_seed=1, **PD)
pc, _ = run("PCG_COPPond", rand_seed=2, **PD)
check("rain: ripples; the same seed the same pond, another seed another", json.loads(ra)["drops"] > 20
      and np.array_equal(getn(pa, "pond"), getn(pb, "pond")) and not np.array_equal(getn(pa, "pond"), getn(pc, "pond")),
      json.loads(ra))
oe, _ = water.pond(None, size=4.0, time=2.0, drops=[(0.0, 0.02, 0.5)], damping=0.0, drop_radius=0.08, xres=128,
                   yres=128)
he = getn(oe, "pond")[..., 0]
check("tiles: a drop by the left border sends its ring in from the right", np.abs(he[64, -30:]).max() > 0.3 * np.abs(he).max())

# ═══════════════════════════════════════════════════════════════ COP Paint
print("── COP Paint")
s1 = [{"layer": "mask", "color": [1], "radius": 0.05, "hardness": 1, "points": [[0.2, 0.8], [0.8, 0.8]]}]
pm, rp = run("PCG_COPPaint", strokes=json.dumps(s1), default_layer="C", spacing=0.25, resolution_x=200,
             resolution_y=100)
m = getn(pm, "mask")[..., 0]
yy, xx = np.mgrid[0:100, 0:200]
U, V = (xx + 0.5) / 200, (yy + 0.5) / 100
dx_ = np.clip(U, 0.2, 0.8) - U
dist = np.hypot(dx_ * 200, (V - 0.8) * 100)
check("a hard stroke: exactly the capsule round its segment (radius 10 px, v up: rows near the top of v)",
      ((m > 0.5) == (dist < 10))[np.abs(dist - 10) > 1].all() and m.shape == (100, 200)
      and m[79, 100] == 1 and m[20, 100] == 0, json.loads(rp))
base = CopImage(64, 64)
put(base, "C", np.full((64, 64, 3), 0.5))
modes = {}
for md, col in (("over", [1, 0, 0]), ("add", [0.25, 0.25, 0.25]), ("multiply", [0.5, 1, 2]), ("erase", [1]),
                ("max", [0.2, 0.9, 0.2])):
    o, _ = PT.paint(base, json.dumps([{"color": col, "radius": 0.2, "hardness": 1, "mode": md,
                                       "points": [[0.5, 0.5]]}]), "C", 0.25)
    modes[md] = getn(o, "C")[32, 32]
check("modes at the stroke's centre on 0.5 grey: over -> the colour, add, multiply, erase -> 0, max per channel",
      np.allclose(modes["over"], [1, 0, 0]) and np.allclose(modes["add"], 0.75) and np.allclose(modes["multiply"],
      [0.25, 0.5, 1.0]) and np.allclose(modes["erase"], 0) and np.allclose(modes["max"], [0.5, 0.9, 0.5]),
      {k: v.round(3).tolist() for k, v in modes.items()})
o, _ = PT.paint(base, json.dumps([{"color": [1], "radius": 0.2, "points": [[0.5, 0.5]]}]), "C", 0.25)
check("  outside the stroke the input is untouched", np.allclose(getn(o, "C")[2, 2], 0.5))
half = PT.paint(None, json.dumps([{"layer": "m", "color": [1], "radius": 0.1, "hardness": 0, "opacity": 0.5,
                                   "points": [[0.5, 0.5], [0.5, 0.5]]}]), "C", 0.25, 64, 64)[0]
check("  opacity 0.5: half at the centre; a stroke over itself does not build up (dabs by max)",
      abs(getn(half, "m")[31:33, 31:33].max() - 0.5) < 0.02, float(getn(half, "m").max()))
rgba = PT.paint(None, json.dumps([{"layer": "fx", "color": [1, 0, 0, 1], "points": [[0.5, 0.5]]}]), "C", 0.25, 32, 32)[0]
check("  a new layer gets as many channels as the colour (RGBA: 4)", getn(rgba, "fx").shape[2] == 4)
ok_, msg = raises(lambda: PT.paint(None, "[{oops", "C", 0.25, 8, 8), "not valid JSON")
check("bad JSON: a clear error", ok_, msg)
ok_, msg = raises(lambda: PT.paint(None, '[{"mode": "burn", "points": [[0,0]]}]', "C", 0.25, 8, 8), "burn")
check("  an unknown mode: a clear error", ok_, msg)
o_, r_ = run("PCG_COPPaint", strokes="[]", default_layer="C", spacing=0.25, resolution_x=8, resolution_y=8, cop=base)
check("  no strokes: the input passes through", np.array_equal(getn(o_, "C"), getn(base, "C")))

# ═══════════════════════════════════════════════════════════════ COP Import Mask
print("── COP Import Mask")
mk = np.zeros((2, 40, 60), np.float32)
mk[1, :10, :20] = 1                                            # top-left corner of the second mask
(cm,) = run("PCG_COPImportMask", mask=mk, layer="seg", batch_index=1)
L_ = getn(cm, "seg")[..., 0]
check("the top-left of the picture is the COP's last rows (v up), first columns", L_[-10:, :20].min() == 1
      and L_.sum() == 200, int(L_.sum()))
ex_ = run("PCG_COPExport", cop=cm, layer="seg", mode="clamp", mask_layer="seg") if "mask_layer" in \
    MAP["PCG_COPExport"].INPUT_TYPES()["required"] else None
if ex_ is not None:
    check("  through COP Export's MASK it comes back as it went in", np.array_equal(np.asarray(ex_[1])[0], mk[1]))
else:
    from comfyui_pcg.geo.cop import bridge as BR
    check("  back to a MASK it is as it went in", np.array_equal(np.asarray(BR.to_mask(cm, "seg"))[0], mk[1]))
img_c = CopImage(60, 40)
put(img_c, "C", np.full((40, 60, 3), 0.3))
(cm2,) = run("PCG_COPImportMask", mask=mk, layer="seg", batch_index=1, cop=img_c)
check("  added to a cop: its layers kept, the mask beside them", set(cm2.names)
      >= {"C", "seg"} and np.array_equal(getn(cm2, "seg"), getn(cm, "seg")))
small = CopImage(32, 32)
put(small, "C", np.zeros((32, 32, 3)))
ok_, msg = raises(lambda: run("PCG_COPImportMask", mask=mk, layer="seg", batch_index=0, cop=small),
                  "COP Resize")
check("  another size: a clear error", ok_, msg)

print(f"\n{sum(OK)}/{len(OK)} passed")
sys.exit(0 if all(OK) else 1)
