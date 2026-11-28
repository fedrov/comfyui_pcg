"""
Water detail on top of the ocean (Houdini 21/22's split ocean tools): accumulated foam, and rain on a pond.

━━ Ocean Foam (ocean_foam)
Houdini's Ocean Evaluate makes foam from the surface's Jacobian at one instant (as Ocean here does); real whitecaps
linger after the crest that made them has passed. Ocean Foam evaluates the same spectrum (same parameters and seed
as Ocean = the same waves) at History seconds of earlier times, Step apart, and integrates

    F(t + dt) = F(t)·exp(-dt / Decay) + Generation·fresh(t)·dt        fresh = clip((1 - Threshold - J) / Threshold, 0, 1)

in the rest (undisplaced) space the Jacobian lives in -- the foam rides on the water particles, so displacing the
mesh with Ocean's _disp moves it along with the crests. With History = 0 it is exactly Ocean's instantaneous foam.
Breakup multiplies by a tiling noise (Breakup Scale metres) and re-thresholds, tearing the sheets into streaks.
Layers: out_layer (accumulated foam 0-1), out_layer_fresh (the instant one), out_layer_cusp (J < 0: the crest folds
over itself, where spray starts).

━━ Pond (pond)
Raindrops on still water: the 2D wave equation h_tt = c²∇²h - damping·h_t on a tiling grid Size metres wide, in
physical units (wave speed m/s, time s), each drop a Gaussian dent (Drop Radius, Drop Depth) at a random place and
time (Rain Rate drops per m² per second, Poisson; the same seed = the same drops). Simulated from 0 to Time with a
CFL-safe step, so an animation is the same pond at successive Times. Layers: out_layer (height, metres), out_layer_N
(tangent-space normal, as Ocean's). Combine with Ocean (add the heights) or use the normal on a puddle mask.
"""
from __future__ import annotations

import math

import numpy as np

from .pattern import _base
from .pixel import put
from . import sim as _sim


def tiling_noise(H, W, scale_px, seed):
    """Seamless band-limited noise 0-1 (random phases below 1/scale_px cycles per pixel)."""
    rng = np.random.default_rng(int(seed) + 7919)
    fy = np.fft.fftfreq(H)[:, None]
    fx = np.fft.fftfreq(W)[None, :]
    k = np.hypot(fx, fy)
    k0 = 1.0 / max(float(scale_px), 1.0)
    amp = np.exp(-(k / k0) ** 2)
    amp[0, 0] = 0
    z = amp * np.exp(2j * np.pi * rng.random((H, W)))
    n = np.fft.ifft2(z).real
    n -= n.mean()
    s = n.std()
    n = n / s if s > 0 else n
    return np.clip(0.5 + 0.2 * n, 0, 1)        # ~N(0.5, 0.2)


def ocean_foam(img=None, size=100.0, wind_speed=12.0, wind_direction=0.0, amplitude=8.8e-4, align=2.0,
               small_cut=0.1, time=0.0, choppiness=1.0, seed=0, threshold=0.3, history=4.0, step=0.25, decay=2.0,
               generation=1.0, breakup=0.0, breakup_scale=4.0, out_layer="foam", xres=256, yres=256,
               spectrum="phillips", depth=0.0, gravity=_sim.G):
    out, like = _base(img, xres, yres)
    W, H = out.xres, out.yres
    h0, KX, KY, w = _sim.ocean_spectrum(H, W, size, wind_speed, wind_direction, amplitude, align, small_cut, seed,
                                        depth, gravity, spectrum, 0.0, 100.0, 0.0, "gaussian")
    thr = max(float(threshold), 1e-6)

    def fresh_at(t):
        J = _sim.ocean_fields(h0, KX, KY, w, t, choppiness)["jacobian"]
        return np.clip((1 - thr - J) / thr, 0, 1), J

    fr, J = fresh_at(float(time))
    hist = max(float(history), 0.0)
    if hist <= 0:
        F = fr.copy()
        n = 0
    else:
        dt = max(float(step), 1e-3)
        n = max(int(math.ceil(hist / dt)), 1)
        dt = hist / n
        keep = math.exp(-dt / max(float(decay), 1e-6))
        F = np.zeros((H, W))
        for i in range(n + 1):
            t = float(time) - hist + i * dt
            f_ = fr if i == n else fresh_at(t)[0]
            F = F * keep + float(generation) * f_ * dt
        # normalised so steady full whitecap -> 1: the sum of a constant 1 is dt·Σkeep^i -> dt / (1 - keep)
        F = F * (1 - keep) / dt
        F = np.maximum(np.clip(F, 0, 1), fr)
    b = float(breakup)
    if b > 0:
        nz = tiling_noise(H, W, float(breakup_scale) / float(size) * W, seed)
        F = np.clip((F - b * nz) / max(1 - b * 0.5, 1e-6), 0, 1)
    name = str(out_layer).strip() or "foam"
    put(out, name, F, like)
    put(out, name + "_fresh", fr, like)
    put(out, name + "_cusp", (J < 0).astype(np.float64), like)
    return out, {"steps": n, "coverage": round(float((F > 0.05).mean()), 4),
                 "fresh_coverage": round(float((fr > 0.05).mean()), 4), "cusp": round(float((J < 0).mean()), 5)}


def pond(img=None, size=4.0, time=2.0, rain_rate=4.0, drop_radius=0.02, drop_depth=0.004, wave_speed=0.35,
         damping=0.8, seed=0, out_layer="pond", xres=256, yres=256, drops=None, max_steps=20000):
    """drops: an explicit [(t, u, v), ...] (u, v in 0-1) replaces the random rain (for tests and hand-placed drops)."""
    out, like = _base(img, xres, yres)
    W, H = out.xres, out.yres
    dx = float(size) / W
    c = max(float(wave_speed), 1e-6)
    T = max(float(time), 0.0)
    dt = 0.5 * dx / c                              # CFL: c·dt/dx <= 1/√2
    n = int(math.ceil(T / dt)) if T > 0 else 0
    if n > int(max_steps):
        raise ValueError(f"Pond: {n} steps at this resolution / speed exceed {max_steps}; lower Time or resolution")
    if n:
        dt = T / n
    if drops is None:
        rng = np.random.default_rng(int(seed))
        area = float(size) * float(size) * H / W
        cnt = rng.poisson(max(float(rain_rate), 0.0) * area * T)
        drops = np.stack([rng.random(cnt) * T, rng.random(cnt), rng.random(cnt)], 1) if cnt else np.zeros((0, 3))
    drops = np.asarray(drops, np.float64).reshape(-1, 3)
    order = np.argsort(drops[:, 0], kind="stable")
    drops = drops[order]
    h = np.zeros((H, W))
    v = np.zeros((H, W))
    r = max(float(drop_radius), 0.5 * dx)
    rp = int(math.ceil(3 * r / dx))
    off = np.arange(-rp, rp + 1)
    k2 = (off[None, :] * dx) ** 2 + (off[:, None] * dx) ** 2
    dent = -float(drop_depth) * np.exp(-k2 / (2 * r * r))
    di = 0
    lam = (c * dt / dx) ** 2
    damp = float(damping)

    def add(u, vv):
        cx = int(math.floor(u * W))
        cy = int(math.floor(vv * H))
        ys = (cy + off) % H
        xs = (cx + off) % W
        h[np.ix_(ys, xs)] += dent

    for s in range(n):
        t = s * dt
        while di < len(drops) and drops[di, 0] <= t + dt:
            add(drops[di, 1], drops[di, 2])
            di += 1
        lap = (np.roll(h, 1, 0) + np.roll(h, -1, 0) + np.roll(h, 1, 1) + np.roll(h, -1, 1) - 4 * h)
        v += (lam / dt) * lap - damp * dt * v
        h += dt * v
    while di < len(drops) and drops[di, 0] <= T:
        add(drops[di, 1], drops[di, 2])
        di += 1
    gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) / (2 * dx)
    gy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) / (2 * dx)
    N = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    N /= np.linalg.norm(N, axis=-1, keepdims=True)
    name = str(out_layer).strip() or "pond"
    put(out, name, h, like)
    put(out, name + "_N", N, like)
    return out, {"steps": n, "drops": int(len(drops)), "dt": round(dt, 6), "max_height": float(np.abs(h).max())}
