"""
Gaussian splats (Houdini 21/22's GSplat SOPs: import / export, transform and crop, a viewport-style render).

The .ply that 3D Gaussian Splatting trainers write stores every property raw: scale as log, opacity as a logit,
rotation as a (w, x, y, z) quaternion, colour as spherical-harmonic coefficients (f_dc_0..2 the degree-0 band,
f_rest_* the higher bands, channel-major: all of red's, then green's, then blue's). File (and Import Mesh) reads them
as they are; decode() turns them into the attributes the rest of the plugin uses, the ones Rasterize GSplats reads:

    P, scale (3, standard deviations, exp), orient (quaternion x y z w, Houdini's order, normalised),
    opacity (0-1, sigmoid), Cd (C0·f_dc + 0.5), sh_rest (float array: the f_rest_* coefficients, channel-major)

encode() / write_ply() is the inverse, so a decoded cloud exports to a file any splat viewer opens (binary little
endian, the trainers' layout, normals zero).

edit(): Transform (translate, rotate, uniform scale about a pivot: P, orient = R·q, scale × s, and the higher SH
bands rotated so the view-dependent colour turns with the splat -- each band's rotation fitted exactly by least
squares on sample directions, the band being closed under rotation), Crop (box / sphere, keep inside or outside),
Min Opacity and Max Scale culling (the floaters and the huge background blobs).

render(): EWA splatting through a PCG camera (perspective or orthographic): each Gaussian's covariance
Σ = R·S²·Rᵀ projected with the perspective Jacobian, a 0.3 px² low-pass, depth-sorted front-to-back alpha
compositing, the colour from the spherical harmonics in the view direction (up to SH Degree). Vectorised in
batches of splats (fragments sorted by pixel, the transmittance of each fragment by a cumulative sum of
log(1 - alpha) within its pixel), so a few hundred thousand splats render in seconds. Layers: C (RGB), C_alpha,
C_depth (alpha-weighted camera depth).
"""
from __future__ import annotations

import math
import struct

import numpy as np

from .core import Geometry, POINT

SH_C0 = 0.28209479177387814
SH_C1 = 0.4886025119029199
SH_C2 = (1.0925484305920792, -1.0925484305920792, 0.31539156525252005, -1.0925484305920792, 0.5462742152960396)
SH_C3 = (-0.5900435899266435, 2.890611442640554, -0.4570457994644658, 0.3731763325901154, -0.4570457994644658,
         1.445305721320277, -0.5900435899266435)
CROP_MODES = ("none", "box", "sphere")


# ─────────────────────────────────────────────────────────── spherical harmonics (3DGS's real basis)
def sh_basis(d, degree):
    """(n,3) unit directions -> (n, (degree+1)²-1) basis values of bands 1..degree (band 0 is the constant C0)."""
    d = np.asarray(d, np.float64)
    x, y, z = d[:, 0], d[:, 1], d[:, 2]
    cols = []
    if degree >= 1:
        cols += [-SH_C1 * y, SH_C1 * z, -SH_C1 * x]
    if degree >= 2:
        xx, yy, zz = x * x, y * y, z * z
        cols += [SH_C2[0] * x * y, SH_C2[1] * y * z, SH_C2[2] * (2 * zz - xx - yy), SH_C2[3] * x * z,
                 SH_C2[4] * (xx - yy)]
    if degree >= 3:
        cols += [SH_C3[0] * y * (3 * xx - yy), SH_C3[1] * x * y * z, SH_C3[2] * y * (4 * zz - xx - yy),
                 SH_C3[3] * z * (2 * zz - 3 * xx - 3 * yy), SH_C3[4] * x * (4 * zz - xx - yy),
                 SH_C3[5] * z * (xx - yy), SH_C3[6] * x * (xx - 3 * yy)]
    return np.stack(cols, 1) if cols else np.zeros((len(d), 0))


def sh_degree_of(K):
    """Coefficients per channel beyond band 0 -> degree (0, 3, 8, 15 -> 0, 1, 2, 3)."""
    for deg in range(4):
        if (deg + 1) ** 2 - 1 == K:
            return deg
    raise ValueError(f"{K} SH coefficients per channel is not a full band set (3, 8 or 15)")


def sh_rotation(R, degree):
    """(K,K) matrix M with Σ c'_k Y_k(d) = Σ c_k Y_k(Rᵀd) for every d (coefficients rotated with R), per band."""
    K = (degree + 1) ** 2 - 1
    M = np.zeros((K, K))
    rng = np.random.default_rng(12345)
    d = rng.normal(size=(64, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    Yd = sh_basis(d, degree)
    Yr = sh_basis(d @ np.asarray(R, np.float64), degree)       # rows: Rᵀ d
    s = 0
    for l in range(1, degree + 1):
        w = 2 * l + 1
        sl = slice(s, s + w)
        M[sl, sl] = np.linalg.lstsq(Yd[:, sl], Yr[:, sl], rcond=None)[0]
        s += w
    return M


def sh_color(geo, dirs, degree=3):
    """View-dependent colour (n,3) of each splat seen along dirs (from the eye to the splat, unit)."""
    n = geo.npoints
    cd = geo.get(POINT, "Cd")
    base = np.asarray(cd, np.float64).reshape(n, -1)[:, :3] if cd is not None else np.ones((n, 3))
    rest = geo.get(POINT, "sh_rest")
    if rest is None or int(degree) <= 0:
        return base
    rest = np.asarray(rest, np.float64).reshape(n, -1)
    K = rest.shape[1] // 3
    deg = min(sh_degree_of(K), int(degree))
    k = (deg + 1) ** 2 - 1
    Y = sh_basis(dirs, deg)                                   # (n, k)
    c = rest.reshape(n, 3, K)[:, :, :k]
    return base + np.einsum("nk,nck->nc", Y, c)


# ─────────────────────────────────────────────────────────── decode / encode
def _sigmoid(x):
    return 1.0 / (1.0 + np.exp(-x))


def quat_to_mat(q):
    """(n,4) quaternion (x, y, z, w) -> (n,3,3)."""
    q = np.asarray(q, np.float64)
    q = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)
    x, y, z, w = q[:, 0], q[:, 1], q[:, 2], q[:, 3]
    return np.stack([
        np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
        np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
        np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], 1)


def mat_to_quat(M):
    """(3,3) rotation -> quaternion (x, y, z, w)."""
    M = np.asarray(M, np.float64)
    t = np.trace(M)
    if t > 0:
        s = math.sqrt(t + 1.0) * 2
        return np.array([(M[2, 1] - M[1, 2]) / s, (M[0, 2] - M[2, 0]) / s, (M[1, 0] - M[0, 1]) / s, 0.25 * s])
    i = int(np.argmax(np.diag(M)))
    j, k = (i + 1) % 3, (i + 2) % 3
    s = math.sqrt(1.0 + M[i, i] - M[j, j] - M[k, k]) * 2
    q = np.zeros(4)
    q[i] = 0.25 * s
    q[j] = (M[j, i] + M[i, j]) / s
    q[k] = (M[k, i] + M[i, k]) / s
    q[3] = (M[k, j] - M[j, k]) / s
    return q


def quat_mul(a, b):
    """Hamilton product a·b of (x, y, z, w) quaternions (broadcasting)."""
    ax, ay, az, aw = np.moveaxis(np.asarray(a, np.float64), -1, 0)
    bx, by, bz, bw = np.moveaxis(np.asarray(b, np.float64), -1, 0)
    return np.stack([aw * bx + ax * bw + ay * bz - az * by,
                     aw * by - ax * bz + ay * bw + az * bx,
                     aw * bz + ax * by - ay * bx + az * bw,
                     aw * bw - ax * bx - ay * by - az * bz], -1)


RAW_PREFIXES = ("scale_", "rot_", "f_dc_", "f_rest_")


def is_raw(geo):
    return geo is not None and all(geo.has(POINT, f"scale_{i}") for i in range(3)) \
        and all(geo.has(POINT, f"rot_{i}") for i in range(4))


def decode(geo, keep_raw=False):
    """Raw 3DGS properties (as File reads a .ply) -> scale / orient / opacity / Cd / sh_rest. Returns (geo, report)."""
    if not is_raw(geo):
        raise ValueError("Splats: no 3DGS properties (scale_0..2, rot_0..3) on the points -- is this a splat .ply?")
    g = geo.copy()
    n = g.npoints

    def col(name):
        return np.asarray(g.get(POINT, name), np.float64).reshape(n)
    sc = np.exp(np.stack([col(f"scale_{i}") for i in range(3)], 1))
    q = np.stack([col("rot_1"), col("rot_2"), col("rot_3"), col("rot_0")], 1)
    q /= np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)
    g.set(POINT, "scale", sc.astype(np.float32))
    g.set(POINT, "orient", q.astype(np.float32))
    if g.has(POINT, "opacity"):
        g.set(POINT, "opacity", _sigmoid(col("opacity")).astype(np.float32).reshape(-1, 1))
    else:
        g.set(POINT, "opacity", np.ones((n, 1), np.float32))
    if all(g.has(POINT, f"f_dc_{i}") for i in range(3)):
        g.set(POINT, "Cd", (np.stack([col(f"f_dc_{i}") for i in range(3)], 1) * SH_C0 + 0.5).astype(np.float32))
    nrest = 0
    while g.has(POINT, f"f_rest_{nrest}"):
        nrest += 1
    deg = 0
    if nrest:
        deg = sh_degree_of(nrest // 3)
        g.set(POINT, "sh_rest", np.stack([col(f"f_rest_{i}") for i in range(nrest)], 1).astype(np.float32))
    if not keep_raw:
        for k in list(g.names(POINT)):
            if k.startswith(RAW_PREFIXES) or k in ("nx", "ny", "nz"):
                g.remove(POINT, k)
        if g.has(POINT, "N") and not np.any(np.asarray(g.get(POINT, "N"))):
            g.remove(POINT, "N")
    return g, {"splats": n, "sh_degree": deg, "mean_opacity": round(float(np.asarray(g.get(POINT, "opacity")).mean()), 4),
               "median_scale": float(np.median(sc)) if n else 0.0}


def encode(geo):
    """Decoded splats -> {property: (n,) float32} in the trainers' order."""
    n = geo.npoints
    P = np.asarray(geo.get(POINT, "P"), np.float64)
    sc = geo.get(POINT, "scale")
    if sc is None:
        ps = geo.get(POINT, "pscale")
        base = np.asarray(ps, np.float64).reshape(n) if ps is not None else np.full(n, 0.01)
        sc = np.repeat(base[:, None], 3, 1)
    sc = np.asarray(sc, np.float64).reshape(n, -1)
    if sc.shape[1] == 1:
        sc = np.repeat(sc, 3, 1)
    ori = geo.get(POINT, "orient")
    q = np.asarray(ori, np.float64).reshape(n, 4) if ori is not None else np.tile([0.0, 0, 0, 1], (n, 1))
    q = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-12)
    op = geo.get(POINT, "opacity")
    a = np.clip(np.asarray(op, np.float64).reshape(n) if op is not None else np.ones(n), 1e-6, 1 - 1e-6)
    cd = geo.get(POINT, "Cd")
    c = np.asarray(cd, np.float64).reshape(n, -1)[:, :3] if cd is not None else np.ones((n, 3))
    out = {"x": P[:, 0], "y": P[:, 1], "z": P[:, 2], "nx": np.zeros(n), "ny": np.zeros(n), "nz": np.zeros(n)}
    for i in range(3):
        out[f"f_dc_{i}"] = (c[:, i] - 0.5) / SH_C0
    rest = geo.get(POINT, "sh_rest")
    if rest is not None:
        rest = np.asarray(rest, np.float64).reshape(n, -1)
        sh_degree_of(rest.shape[1] // 3)
        for i in range(rest.shape[1]):
            out[f"f_rest_{i}"] = rest[:, i]
    out["opacity"] = np.log(a / (1 - a))
    for i in range(3):
        out[f"scale_{i}"] = np.log(np.maximum(sc[:, i], 1e-12))
    out["rot_0"], out["rot_1"], out["rot_2"], out["rot_3"] = q[:, 3], q[:, 0], q[:, 1], q[:, 2]
    return {k: np.asarray(v, np.float32) for k, v in out.items()}


def write_ply(geo, path):
    props = encode(geo)
    n = geo.npoints
    names = list(props)
    head = ["ply", "format binary_little_endian 1.0", f"element vertex {n}"]
    head += [f"property float {k}" for k in names]
    head += ["end_header"]
    rec = np.empty(n, dtype=[(k, "<f4") for k in names])
    for k in names:
        rec[k] = props[k]
    with open(path, "wb") as f:
        f.write(("\n".join(head) + "\n").encode("ascii"))
        f.write(rec.tobytes())
    return {"splats": n, "properties": len(names), "bytes": len(rec.tobytes())}


# ─────────────────────────────────────────────────────────── edit
def edit(geo, translate=(0, 0, 0), rotate=(0, 0, 0), uniform_scale=1.0, pivot=(0, 0, 0), crop="none",
         crop_center=(0, 0, 0), crop_size=(1, 1, 1), crop_radius=1.0, crop_invert=False, min_opacity=0.0,
         max_scale=0.0):
    from .ops import euler_matrix
    g = geo.copy()
    n = g.npoints
    P = np.asarray(g.get(POINT, "P"), np.float64)
    R = np.asarray(euler_matrix(*[float(v) for v in rotate]), np.float64)
    s = float(uniform_scale)
    piv = np.asarray(pivot, np.float64)
    moved = any(float(v) for v in rotate) or s != 1.0 or any(float(v) for v in translate)
    if moved:
        P = (P - piv) @ R.T * s + piv + np.asarray(translate, np.float64)
        g.set(POINT, "P", P.astype(np.float32))
        ori = g.get(POINT, "orient")
        q = np.asarray(ori, np.float64).reshape(n, 4) if ori is not None else np.tile([0.0, 0, 0, 1], (n, 1))
        g.set(POINT, "orient", quat_mul(mat_to_quat(R)[None], q).astype(np.float32))
        sc = g.get(POINT, "scale")
        if sc is not None:
            g.set(POINT, "scale", (np.asarray(sc, np.float64) * s).astype(np.float32))
        elif g.has(POINT, "pscale"):
            g.set(POINT, "pscale", (np.asarray(g.get(POINT, "pscale"), np.float64) * s).astype(np.float32))
        rest = g.get(POINT, "sh_rest")
        if rest is not None and any(float(v) for v in rotate):
            rest = np.asarray(rest, np.float64).reshape(n, -1)
            K = rest.shape[1] // 3
            M = sh_rotation(R, sh_degree_of(K))
            g.set(POINT, "sh_rest", np.einsum("jk,nck->ncj", M, rest.reshape(n, 3, K)).reshape(n, -1)
                  .astype(np.float32))
    keep = np.ones(n, bool)
    if crop == "box":
        d = np.abs(P - np.asarray(crop_center, np.float64)) <= np.asarray(crop_size, np.float64) * 0.5
        inside = d.all(1)
        keep &= ~inside if crop_invert else inside
    elif crop == "sphere":
        inside = np.linalg.norm(P - np.asarray(crop_center, np.float64), axis=1) <= float(crop_radius)
        keep &= ~inside if crop_invert else inside
    elif crop != "none":
        raise ValueError(f"Crop must be one of {CROP_MODES}")
    if float(min_opacity) > 0 and g.has(POINT, "opacity"):
        keep &= np.asarray(g.get(POINT, "opacity"), np.float64).reshape(n) >= float(min_opacity)
    if float(max_scale) > 0 and g.has(POINT, "scale"):
        keep &= np.asarray(g.get(POINT, "scale"), np.float64).reshape(n, -1).max(1) <= float(max_scale)
    if not keep.all():
        from .ops import delete_points
        g = delete_points(g, keep)
    return g, {"splats": int(keep.sum()), "removed": int((~keep).sum())}


# ─────────────────────────────────────────────────────────── render
def render(geo, cam, sh_degree=3, scale_mult=1.0, opacity_mult=1.0, cutoff=3.0, max_radius=512,
           batch_fragments=1 << 22):
    """-> (rgb (H,W,3), alpha (H,W), depth (H,W)); row 0 = the bottom of the frame (COP's convention)."""
    W, H = int(cam["xres"]), int(cam["yres"])
    rgb = np.zeros((H * W, 3))
    T = np.ones(H * W)
    dep = np.zeros(H * W)
    if geo is None or geo.npoints == 0:
        return rgb.reshape(H, W, 3), np.zeros((H, W)), dep.reshape(H, W)
    n = geo.npoints
    P = np.asarray(geo.get(POINT, "P"), np.float64)
    eye = np.asarray(cam["eye"], np.float64)
    Rw = np.stack([np.asarray(cam["right"], np.float64), np.asarray(cam["up"], np.float64),
                   np.asarray(cam["forward"], np.float64)])                  # world -> camera rows
    tc = (P - eye) @ Rw.T
    persp = cam["projection"] == "perspective"
    aspect = W / float(H)
    if persp:
        half = math.tan(math.radians(cam["fov"] * 0.5))
        fy = H * 0.5 / half
        fx = W * 0.5 / (half * aspect)
    else:
        halfo = cam["ortho_size"] * 0.5
        fy = H * 0.5 / halfo
        fx = W * 0.5 / (halfo * aspect)
    near = float(cam.get("near", 0.01) or 0.01)
    vis = tc[:, 2] > near if persp else np.ones(n, bool)
    if float(cam.get("far", 0) or 0) > 0:
        vis &= tc[:, 2] < float(cam["far"])
    sc = geo.get(POINT, "scale")
    if sc is not None:
        sc = np.asarray(sc, np.float64).reshape(n, -1)
        if sc.shape[1] == 1:
            sc = np.repeat(sc, 3, 1)
    else:
        ps = geo.get(POINT, "pscale")
        base = np.asarray(ps, np.float64).reshape(n) if ps is not None else np.full(n, 0.01)
        sc = np.repeat(base[:, None], 3, 1)
    sc = sc * float(scale_mult)
    ori = geo.get(POINT, "orient")
    Rq = quat_to_mat(np.asarray(ori, np.float64).reshape(n, 4)) if ori is not None \
        else np.repeat(np.eye(3)[None], n, 0)
    op = geo.get(POINT, "opacity")
    alpha0 = np.clip((np.asarray(op, np.float64).reshape(n) if op is not None else np.ones(n))
                     * float(opacity_mult), 0, 0.999)
    dirs = P - eye if persp else np.broadcast_to(Rw[2], P.shape)
    dirs = dirs / np.maximum(np.linalg.norm(dirs, axis=1, keepdims=True), 1e-12)
    col = np.clip(sh_color(geo, dirs, sh_degree), 0, None)
    idx = np.nonzero(vis & (alpha0 > 1.0 / 255))[0]
    if not len(idx):
        return rgb.reshape(H, W, 3), np.zeros((H, W)), dep.reshape(H, W)
    # camera-space covariance, then the projection's Jacobian
    M = Rw[None] @ Rq[idx]                                                  # (m,3,3)
    Sc = M * sc[idx][:, None, :]                                            # M·S
    Sig = Sc @ np.transpose(Sc, (0, 2, 1))
    x, y, z = tc[idx, 0], tc[idx, 1], tc[idx, 2]
    m = len(idx)
    J = np.zeros((m, 2, 3))
    if persp:
        J[:, 0, 0] = fx / z
        J[:, 0, 2] = -fx * x / (z * z)
        J[:, 1, 1] = fy / z
        J[:, 1, 2] = -fy * y / (z * z)
        sx = fx * x / z + W * 0.5 - 0.5
        sy = fy * y / z + H * 0.5 - 0.5
    else:
        J[:, 0, 0] = fx
        J[:, 1, 1] = fy
        sx = fx * x + W * 0.5 - 0.5
        sy = fy * y + H * 0.5 - 0.5
    S2 = J @ Sig @ np.transpose(J, (0, 2, 1)) + np.eye(2)[None] * 0.3
    a, b, c = S2[:, 0, 0], S2[:, 0, 1], S2[:, 1, 1]
    det = a * c - b * b
    ok = det > 0
    lam = 0.5 * (a + c) + np.sqrt(np.maximum(0.25 * (a - c) ** 2 + b * b, 0))
    rad = np.ceil(float(cutoff) * np.sqrt(lam)).astype(np.int64)
    ok &= rad <= int(max_radius)
    ok &= (sx + rad >= 0) & (sx - rad <= W - 1) & (sy + rad >= 0) & (sy - rad <= H - 1)
    sel = np.nonzero(ok)[0]
    sel = sel[np.argsort(z[sel], kind="stable")]                            # front to back
    ia, ib, ic = c[sel] / det[sel], -b[sel] / det[sel], a[sel] / det[sel]  # inverse covariance
    cx, cy, rr = sx[sel], sy[sel], rad[sel]
    al, co, zz = alpha0[idx][sel], col[idx][sel], z[sel]
    cnt = (2 * rr + 1) ** 2
    start = 0
    total = len(sel)
    while start < total:
        cum = np.cumsum(cnt[start:])
        end = start + max(int(np.searchsorted(cum, batch_fragments, "right")), 1)
        end = min(end, total)
        sl = slice(start, end)
        k = cnt[sl]
        rep = np.repeat(np.arange(end - start), k)
        first = np.repeat(np.cumsum(k) - k, k)
        local = np.arange(len(rep)) - first
        w = 2 * rr[sl][rep] + 1
        ox = local % w - rr[sl][rep]
        oy = local // w - rr[sl][rep]
        px = np.round(cx[sl]).astype(np.int64)[rep] + ox
        py = np.round(cy[sl]).astype(np.int64)[rep] + oy
        inb = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        dx = px - cx[sl][rep]
        dy = py - cy[sl][rep]
        pw = -0.5 * (ia[sl][rep] * dx * dx + 2 * ib[sl][rep] * dx * dy + ic[sl][rep] * dy * dy)
        fa = np.minimum(al[sl][rep] * np.exp(pw), 0.999)
        keep = inb & (pw > -0.5 * float(cutoff) ** 2) & (fa >= 1.0 / 255)
        rep, fa = rep[keep], fa[keep]
        pix = (py * W + px)[keep]
        order = np.argsort(pix, kind="stable")                             # stable: depth order kept in a pixel
        pix, rep, fa = pix[order], rep[order], fa[order]
        lg = np.log1p(-fa)
        cs = np.cumsum(lg)
        newg = np.r_[True, pix[1:] != pix[:-1]]
        gstart = np.maximum.accumulate(np.where(newg, np.arange(len(pix)), 0))
        before = cs - lg - (cs[gstart] - lg[gstart])                       # Σ log(1-a) of earlier fragments
        wgt = T[pix] * np.exp(before) * fa
        np.add.at(rgb, pix, wgt[:, None] * co[sl][rep])
        np.add.at(dep, pix, wgt * zz[sl][rep])
        upix, ui = np.unique(pix, return_index=True)
        gl = np.add.reduceat(lg, ui)
        T[upix] *= np.exp(gl)
        start = end
    A = 1 - T
    depth = np.where(A > 1e-6, dep / np.maximum(A, 1e-12), 0.0)
    return rgb.reshape(H, W, 3), A.reshape(H, W), depth.reshape(H, W)
