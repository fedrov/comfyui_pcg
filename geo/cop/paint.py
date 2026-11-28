"""
COP Paint (Houdini 21/22's Copernicus painting): brush strokes kept as data on the node and rasterised when it runs,
so a painted mask or a touched-up texture is part of the graph -- re-runs, resolution changes and the upstream image
changing all re-apply the same strokes.

Strokes: a JSON list, as the node's Paint dialog writes it (and as hand-written or generated text can):

    [{"layer": "mask", "color": [1], "radius": 0.03, "hardness": 0.5, "opacity": 1, "mode": "over",
      "points": [[u, v], [u, v, pressure], ...]}, ...]

  u, v       0-1 over the image, v up (COP's convention: v = 1 is the top row of the picture)
  radius     a share of the image width (resolution-independent); pressure (0-1, default 1) scales it per point
  hardness   0: a soft round falloff to the rim; 1: a hard disc (the falloff is a smoothstep from Hardness·radius)
  color      1-4 values (a grey, RGB, RGBA); a missing layer is created with that many channels
  mode       over (lerp to the colour), add, subtract, multiply, max, min, erase (towards 0)
  opacity    the stroke's strength

Dabs are laid every Spacing·radius along each segment; within one stroke they combine by max (a stroke over itself
does not build up, as a real brush), then the stroke is composited onto its layer with its mode. Strokes apply in
order, on their own layers, so one node can paint a mask and a colour fix together.
"""
from __future__ import annotations

import json
import math

import numpy as np

from .pattern import _base
from .pixel import getn, put

PAINT_MODES = ("over", "add", "subtract", "multiply", "max", "min", "erase")


def parse_strokes(strokes):
    if isinstance(strokes, (list, tuple)):
        data = list(strokes)
    else:
        txt = str(strokes or "").strip()
        if not txt:
            return []
        try:
            data = json.loads(txt)
        except json.JSONDecodeError as e:
            raise ValueError(f"COP Paint: the strokes are not valid JSON ({e.msg} at character {e.pos})") from None
    if isinstance(data, dict):
        data = data.get("strokes", [])
    if not isinstance(data, list):
        raise ValueError("COP Paint: strokes must be a JSON list of stroke objects")
    out = []
    for i, s in enumerate(data):
        if not isinstance(s, dict):
            raise ValueError(f"COP Paint: stroke {i} is not an object")
        mode = str(s.get("mode", "over"))
        if mode not in PAINT_MODES:
            raise ValueError(f"COP Paint: stroke {i} mode '{mode}' is not one of {PAINT_MODES}")
        pts = np.asarray(s.get("points", []), np.float64)
        if pts.size == 0:
            continue
        pts = pts.reshape(len(pts), -1)
        if pts.shape[1] < 2:
            raise ValueError(f"COP Paint: stroke {i} points need u and v")
        if pts.shape[1] == 2:
            pts = np.concatenate([pts, np.ones((len(pts), 1))], 1)
        col = s.get("color", [1.0])
        col = [float(col)] if isinstance(col, (int, float)) else [float(c) for c in col][:4]
        out.append({"layer": str(s.get("layer", "")).strip(), "color": col or [1.0],
                    "radius": float(s.get("radius", 0.02)), "hardness": float(s.get("hardness", 0.5)),
                    "opacity": float(s.get("opacity", 1.0)), "mode": mode, "points": pts[:, :3]})
    return out


def _stroke_mask(H, W, s, spacing):
    """(H,W) 0-1 coverage of one stroke (dabs combined by max)."""
    m = np.zeros((H, W))
    pts = s["points"]
    r0 = max(s["radius"], 1e-6) * W                       # pixels
    hard = min(max(s["hardness"], 0.0), 0.999)
    # dab centres: every spacing·radius along each segment
    cen = [pts[0]]
    for a, b in zip(pts[:-1], pts[1:]):
        dpx = math.hypot((b[0] - a[0]) * W, (b[1] - a[1]) * H)
        step = max(spacing * r0 * min(a[2], b[2], 1.0) if min(a[2], b[2]) > 0 else spacing * r0, 0.5)
        k = max(int(math.ceil(dpx / step)), 1)
        t = np.arange(1, k + 1)[:, None] / k
        cen.extend(list(a[None] * (1 - t) + b[None] * t))
    cen = np.asarray(cen)
    for u, v, pr in cen:
        r = r0 * max(float(pr), 0.0)
        if r <= 0:
            continue
        cx, cy = u * W - 0.5, v * H - 0.5
        x0, x1 = max(int(math.floor(cx - r)), 0), min(int(math.ceil(cx + r)), W - 1)
        y0, y1 = max(int(math.floor(cy - r)), 0), min(int(math.ceil(cy + r)), H - 1)
        if x0 > x1 or y0 > y1:
            continue
        yy, xx = np.mgrid[y0:y1 + 1, x0:x1 + 1]
        d = np.hypot(xx - cx, yy - cy) / r
        t = np.clip((1 - d) / max(1 - hard, 1e-6), 0, 1)
        f = t * t * (3 - 2 * t)
        sub = m[y0:y1 + 1, x0:x1 + 1]
        np.maximum(sub, f, out=sub)
    return m


def paint(img=None, strokes="[]", default_layer="C", spacing=0.25, xres=512, yres=512):
    out, like = _base(img, xres, yres)
    W, H = out.xres, out.yres
    ss = parse_strokes(strokes)
    cache = {}
    touched = []
    for s in ss:
        name = s["layer"] or (str(default_layer).strip() or "C")
        if name not in cache:
            if name in out:
                cache[name] = getn(out, name).copy()
            else:
                cache[name] = np.zeros((H, W, len(s["color"])))
            touched.append(name)
        L = cache[name]
        C = L.shape[2]
        col = np.asarray(s["color"], np.float64)
        col = np.resize(col, C) if len(col) != C and len(col) > 1 else (np.full(C, col[0]) if len(col) == 1 else col)
        a = (_stroke_mask(H, W, s, float(spacing)) * min(max(s["opacity"], 0.0), 1.0))[..., None]
        mode = s["mode"]
        if mode == "over":
            L += a * (col - L)
        elif mode == "add":
            L += a * col
        elif mode == "subtract":
            L -= a * col
        elif mode == "multiply":
            L *= 1 - a + a * col
        elif mode == "max":
            L[:] = np.where(a > 0, np.maximum(L, a * col + (1 - a) * L), L)
        elif mode == "min":
            L[:] = np.where(a > 0, np.minimum(L, a * col + (1 - a) * L), L)
        elif mode == "erase":
            L *= 1 - a
    for name in touched:
        put(out, name, cache[name], like)
    return out, {"strokes": len(ss), "layers": touched}
