"""
Houdini 22 gap nodes: Quad Remesh, Walk on Surface, Ocean Foam, Pond, COP Paint, Gaussian splats (import / export /
edit / render), a PBD cloth / rope solver, and COP Import Mask (the bridge from segmentation nodes). Each node's work is in its geo module; this file is the ComfyUI side.
"""
from __future__ import annotations

import json
import os

import numpy as np

from .nodes_common import GEO, COP, CAM, GEOSEQ, CAT, _f, _i, _sec, _group, _names  # noqa: F401
from .geo.cop import MAX_RES as _MAX_RES

_CATC = CAT + "/cop"


def _s(default="", multiline=False):
    o = {"default": default}
    if multiline:
        o["multiline"] = True
    return ("STRING", o)


def _b(default=False):
    return ("BOOLEAN", {"default": default})


def _rep(r):
    return json.dumps(r, ensure_ascii=False, default=str)


def _res():
    return {"resolution_x": _i(512, 1, _MAX_RES), "resolution_y": _i(512, 1, _MAX_RES)}


def _node(cat, returns):
    def deco(cls):
        cls.FUNCTION = "run"
        cls.CATEGORY = cat
        cls.RETURN_TYPES = tuple(t for t, _ in returns)
        cls.RETURN_NAMES = tuple(n for _, n in returns)
        return cls
    return deco


_GEO_REP = ((GEO, "geo"), ("STRING", "report"))
_COP_REP = ((COP, "cop"), ("STRING", "report"))


# ══════════════════════════════════════════════════════════════ geometry
@_node(CAT + "/topology", _GEO_REP)
class PCG_QuadRemesh:
    """
    Maps to: Quad Remesh. A quad mesh of even edges over any surface: an isotropic remesh, triangles paired into quads
    (the most rectangular pairs first), and with All Quads one split of every face into quads, relaxed on the original
    surface. Hard edges above Feature Angle and the boundary are kept. Only P is carried over.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "target_length": _f(0.0, 0.0, 1e6, 0.01),
            "all_quads": _b(True),
            "iterations": _i(6, 0, 100),
            "feature_angle": _f(45.0, 0.0, 180.0, 1.0),
            "keep_boundary": _b(True),
            "max_corner_error": _f(40.0, 0.0, 90.0, 1.0),
            "smooth_iterations": _i(4, 0, 100),
        }}

    def run(self, geo, target_length, all_quads, iterations, feature_angle, keep_boundary, max_corner_error,
            smooth_iterations):
        from .geo import quadremesh as _qr
        g, r = _qr.quad_remesh(geo, target_length, iterations, feature_angle, keep_boundary, all_quads,
                               max_corner_error, smooth_iterations)
        return (g, _rep(r))


WALK_MODES = ("direction", "attribute", "gradient", "start")


@_node(CAT + "/modify", _GEO_REP)
class PCG_WalkOnSurface:
    """
    Maps to: Walk on Surface. Points walk across a surface, each step in its tangent plane and projected back onto it:
    along a direction, a vector field on the surface, the gradient of a float attribute (uphill, or downhill with
    Descend), or each start point's own heading. Output: one trail per walker, or where the walkers ended.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "surface": (GEO,), "starts": (GEO,),
            "mode": (list(WALK_MODES),),
            "dir_x": _f(1.0, -1e6, 1e6, 0.1), "dir_y": _f(0.0, -1e6, 1e6, 0.1), "dir_z": _f(0.0, -1e6, 1e6, 0.1),
            "attribute": _names("attrib", "point", "", "The field (attribute), the height (gradient) or the start "
                                "points' heading (start)"),
            "step": _f(0.1, 1e-6, 1e6, 0.01),
            "steps": _i(50, 1, 100000),
            "descend": _b(False),
            "output": (["trails", "points"],),
        }}

    def run(self, surface, starts, mode, dir_x, dir_y, dir_z, attribute, step, steps, descend, output):
        from .geo import walksurf as _ws
        g = _ws.walk_on_surface(surface, starts, mode, (dir_x, dir_y, dir_z), attribute, step, steps, descend, output)
        return (g, _rep({"walkers": starts.npoints if starts is not None else 0, "points": g.npoints,
                         "prims": g.nprims}))


@_node(CAT + "/deform", ((GEO, "geo"), (GEOSEQ, "frames"), ("STRING", "report")))
class PCG_PBDSolver:
    """
    Maps to: Vellum Solver (cloth / hair, the basics). Position-based dynamics: every edge a distance constraint
    (polylines are ropes, polygons cloth), bending across shared edges, gravity, drag, the ground plane and a static
    collider. Pin Group holds points still. Outputs the last frame and every frame as a sequence.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "pin_group": _group("Points that do not move (a point group or expression)"),
            "frames": _i(48, 0, 100000), "fps": _f(24.0, 0.01, 1000.0, 1.0),
            "substeps": _i(20, 1, 1000), "iterations": _i(4, 1, 1000),
            "stretch_stiffness": _f(1e9, 1e-6, 1e15, 1.0),
            "bend_stiffness": _f(50.0, 0.0, 1e15, 1.0),
            "gravity": _f(-9.81, -1000.0, 1000.0, 0.1),
            "drag": _f(0.1, 0.0, 100.0, 0.01),
            "ground": _b(True), "ground_height": _f(0.0, -1e6, 1e6, 0.1),
            "thickness": _f(0.01, 0.0, 100.0, 0.001),
            "friction": _f(0.5, 0.0, 1.0, 0.05),
        }, "optional": {"collider": (GEO,)}}

    def run(self, geo, pin_group, frames, fps, substeps, iterations, stretch_stiffness, bend_stiffness, gravity,
            drag, ground, ground_height, thickness, friction, collider=None):
        from .geo import pbd as _pbd
        g, seq, r = _pbd.pbd(geo, collider, frames, fps, substeps, (0.0, float(gravity), 0.0), stretch_stiffness,
                             bend_stiffness, pin_group, drag, ground, ground_height, thickness, friction,
                             iterations=iterations)
        return (g, seq, _rep(r))


# ══════════════════════════════════════════════════════════════ Gaussian splats
@_node(CAT + "/convert", ((GEO, "geo"), ("STRING", "report")))
class PCG_SplatsImport:
    """
    Maps to: GSplat Import. Reads a 3D Gaussian Splatting .ply (or decodes the raw points of one read elsewhere) into
    scale / orient / opacity / Cd / sh_rest, the attributes Rasterize GSplats and Splats Render use. Rotate and Scale
    turn the whole cloud splat-correctly (trainers' clouds are often upside down: Rotate X 180).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "filename": _s("splats.ply"),
            "rotate_x": _f(0.0, -360, 360, 1.0), "rotate_y": _f(0.0, -360, 360, 1.0),
            "rotate_z": _f(0.0, -360, 360, 1.0),
            "scale": _f(1.0, 1e-6, 1e6, 0.01),
        }, "optional": {"geo": (GEO,)}}

    @classmethod
    def IS_CHANGED(cls, filename="", **kw):
        try:
            from .geo import meshio as _mio
            st = os.stat(_mio.resolve(filename))
            return f"{st.st_mtime_ns}:{st.st_size}"
        except Exception:
            return str(filename)

    def run(self, filename, rotate_x, rotate_y, rotate_z, scale, geo=None):
        from .geo import meshio as _mio, splats as _sp
        if geo is None:
            geo, _ = _mio.load(_mio.resolve(filename), fmt="ply", weld="off", splat_color=False, keep_extra=True)
        if _sp.is_raw(geo):
            g, r = _sp.decode(geo)
        else:
            g, r = geo.copy(), {"splats": geo.npoints, "note": "already decoded"}
        if rotate_x or rotate_y or rotate_z or scale != 1.0:
            g, _ = _sp.edit(g, rotate=(rotate_x, rotate_y, rotate_z), uniform_scale=scale)
        return (g, _rep(r))


@_node(CAT + "/output", (("STRING", "path"),))
class PCG_SplatsExport:
    """
    Maps to: GSplat Export. Writes the splats as a 3DGS .ply (binary, the trainers' layout) to ComfyUI/output/,
    readable by any splat viewer; the inverse of Splats Import.
    """
    OUTPUT_NODE = True

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"geo": (GEO,), "filename": _s("pcg/splats")}}

    def run(self, geo, filename):
        from .geo import splats as _sp
        from .nodes import output_dir
        out = output_dir()
        fn = str(filename).strip() or "pcg/splats"
        if not fn.lower().endswith(".ply"):
            fn += ".ply"
        path = os.path.join(out, fn)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        _sp.write_ply(geo, path)
        rel = os.path.relpath(path, out).replace("\\", "/")
        return {"ui": {"text": [rel]}, "result": (rel,)}


@_node(CAT + "/modify", ((GEO, "geo"), ("STRING", "report")))
class PCG_SplatsEdit:
    """
    Maps to: GSplat Transform / Crop / Clean. Moves, turns and scales splats (positions, orientations, sizes and the
    view-dependent colour together), crops to a box or sphere, and culls faint (Min Opacity) or huge (Max Scale) ones.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "tx": _f(), "ty": _f(), "tz": _f(),
            "rx": _f(0.0, -360, 360, 1.0), "ry": _f(0.0, -360, 360, 1.0), "rz": _f(0.0, -360, 360, 1.0),
            "uniform_scale": _f(1.0, 1e-6, 1e6, 0.01),
            "crop": (["none", "box", "sphere"],),
            "center_x": _sec("Crop", _f()), "center_y": _sec("Crop", _f()), "center_z": _sec("Crop", _f()),
            "size_x": _sec("Crop", _f(1.0, 0.0, 1e6, 0.1)), "size_y": _sec("Crop", _f(1.0, 0.0, 1e6, 0.1)),
            "size_z": _sec("Crop", _f(1.0, 0.0, 1e6, 0.1)),
            "radius": _sec("Crop", _f(1.0, 0.0, 1e6, 0.1)),
            "invert": _sec("Crop", _b(False)),
            "min_opacity": _sec("Clean", _f(0.0, 0.0, 1.0, 0.01)),
            "max_scale": _sec("Clean", _f(0.0, 0.0, 1e6, 0.01)),
        }}

    def run(self, geo, tx, ty, tz, rx, ry, rz, uniform_scale, crop, center_x, center_y, center_z, size_x, size_y,
            size_z, radius, invert, min_opacity, max_scale):
        from .geo import splats as _sp
        g, r = _sp.edit(geo, (tx, ty, tz), (rx, ry, rz), uniform_scale, (0, 0, 0), crop,
                        (center_x, center_y, center_z), (size_x, size_y, size_z), radius, invert, min_opacity,
                        max_scale)
        return (g, _rep(r))


@_node(CAT + "/render", (("IMAGE", "image"), (COP, "cop"), ("STRING", "report")))
class PCG_SplatsRender:
    """
    Maps to: the viewport's GSplat display. EWA splatting through a PCG camera: projected covariances, depth-sorted
    alpha blending, colour from the spherical harmonics in the view direction. IMAGE for previews, COP with C,
    C_alpha and C_depth.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "cam": (CAM,),
            "sh_degree": _i(3, 0, 3),
            "scale_mult": _f(1.0, 0.0, 100.0, 0.05),
            "opacity_mult": _f(1.0, 0.0, 10.0, 0.05),
            "background": _s("0 0 0"),
        }}

    def run(self, geo, cam, sh_degree, scale_mult, opacity_mult, background):
        import time
        from .geo import splats as _sp
        from .geo.cop import CopImage, bridge as _br
        from .geo.cop.pixel import put
        t0 = time.time()
        rgb, a, d = _sp.render(geo, cam, sh_degree, scale_mult, opacity_mult)
        try:
            bg = np.asarray([float(v) for v in str(background).split()][:3] or [0.0], np.float64)
        except ValueError:
            raise ValueError("Splats Render: Background is three numbers, e.g. 0 0 0") from None
        bg = np.resize(bg, 3)
        rgb = rgb + (1 - a)[..., None] * bg
        img = CopImage(int(cam["xres"]), int(cam["yres"]))
        put(img, "C", rgb)
        put(img, "C_alpha", a)
        put(img, "C_depth", d)
        im = _br.to_comfy(img, "C")
        try:
            import torch
            im = torch.from_numpy(np.ascontiguousarray(im))
        except ImportError:
            pass
        return (im, img, _rep({"splats": geo.npoints if geo is not None else 0, "coverage": round(float(a.mean()), 4),
                               "seconds": round(time.time() - t0, 3)}))


# ══════════════════════════════════════════════════════════════ COP
@_node(_CATC, _COP_REP)
class PCG_COPOceanFoam:
    """
    Maps to: Ocean Evaluate's foam, accumulated (Houdini 22's split ocean). The same waves as Ocean (same spectrum
    parameters and seed), their Jacobian evaluated over History seconds and integrated with Decay, so whitecaps linger
    behind the crests; Breakup tears the sheets. Layers: foam, foam_fresh, foam_cusp.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "size": _f(100.0, 0.01, 1e6, 1), "wind_speed": _f(12.0, 0.01, 100, 0.1),
            "wind_direction": _f(0.0, -360, 360, 1), "amplitude": _f(8.8e-4, 0, 1, 1e-5),
            "align": _f(2.0, 0, 32, 0.5), "small_cut": _f(0.1, 0, 100, 0.01),
            "time": _f(0.0, -1e6, 1e6, 0.04), "choppiness": _f(1.0, 0, 10, 0.05),
            "rand_seed": _i(0, 0, 2 ** 31 - 1),
            "threshold": _sec("Foam", _f(0.3, 0.001, 2, 0.01)),
            "history": _sec("Foam", _f(4.0, 0.0, 600.0, 0.25)),
            "step": _sec("Foam", _f(0.25, 0.001, 10.0, 0.05)),
            "decay": _sec("Foam", _f(2.0, 0.001, 600.0, 0.1)),
            "generation": _sec("Foam", _f(1.0, 0.0, 100.0, 0.1)),
            "breakup": _sec("Foam", _f(0.0, 0.0, 1.0, 0.05)),
            "breakup_scale": _sec("Foam", _f(4.0, 0.01, 1e5, 0.5)),
            "out_layer": _s("foam"), **_res(),
        }, "optional": {"cop": (COP,)}}

    def run(self, size, wind_speed, wind_direction, amplitude, align, small_cut, time, choppiness, rand_seed,
            threshold, history, step, decay, generation, breakup, breakup_scale, out_layer, resolution_x,
            resolution_y, cop=None):
        from .geo.cop import water as _w
        o, r = _w.ocean_foam(cop, size, wind_speed, wind_direction, amplitude, align, small_cut, time, choppiness,
                             rand_seed, threshold, history, step, decay, generation, breakup, breakup_scale,
                             out_layer, resolution_x, resolution_y)
        return (o, _rep(r))


@_node(_CATC, _COP_REP)
class PCG_COPPond:
    """
    Maps to: Pond (rain on water). Raindrops falling on still water at Rain Rate (drops per m² per second), each
    sending out rings that travel at Wave Speed and fade with Damping; tiles seamlessly. Layers: pond (height, metres)
    and pond_N (normal).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "size": _f(4.0, 0.01, 1e5, 0.1), "time": _f(2.0, 0.0, 1e4, 0.04),
            "rain_rate": _f(4.0, 0.0, 1e5, 0.5),
            "drop_radius": _f(0.02, 1e-4, 100.0, 0.005), "drop_depth": _f(0.004, 0.0, 100.0, 0.001),
            "wave_speed": _f(0.35, 1e-3, 100.0, 0.05), "damping": _f(0.8, 0.0, 100.0, 0.05),
            "rand_seed": _i(0, 0, 2 ** 31 - 1),
            "out_layer": _s("pond"), **_res(),
        }, "optional": {"cop": (COP,)}}

    def run(self, size, time, rain_rate, drop_radius, drop_depth, wave_speed, damping, rand_seed, out_layer,
            resolution_x, resolution_y, cop=None):
        from .geo.cop import water as _w
        o, r = _w.pond(cop, size, time, rain_rate, drop_radius, drop_depth, wave_speed, damping, rand_seed,
                       out_layer, resolution_x, resolution_y)
        return (o, _rep(r))


@_node(_CATC, _COP_REP)
class PCG_COPPaint:
    """
    Maps to: Copernicus painting. Brush strokes stored on the node (painted in its Paint dialog, or written as JSON)
    and rasterised onto layers when it runs: radius, hardness, colour, opacity and a blend mode per stroke (over, add,
    subtract, multiply, max, min, erase). A missing layer is created.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "strokes": _s("[]", multiline=True),
            "default_layer": _s("C"),
            "spacing": _f(0.25, 0.01, 4.0, 0.05),
            **_res(),
        }, "optional": {"cop": (COP,)}}

    def run(self, strokes, default_layer, spacing, resolution_x, resolution_y, cop=None):
        from .geo.cop import paint as _p
        o, r = _p.paint(cop, strokes, default_layer, spacing, resolution_x, resolution_y)
        return (o, _rep(r))


@_node(_CATC, ((COP, "cop"),))
class PCG_COPImportMask:
    """
    ComfyUI MASK -> a COP layer: the masks segmentation nodes give (SAM / SAM2, background removal, Grounding DINO
    + SAM, the mask editor) into the COP chain. Flips v once, as COP Import does (MASK row 0 is the top); with a cop
    wired the layer is added to it (same resolution, or a clear error: COP Resize first).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"mask": ("MASK",), "layer": _s("mask"), "batch_index": _i(0, 0, 4096)},
                "optional": {"cop": (COP,)}}

    def run(self, mask, layer, batch_index, cop=None):
        from .geo.cop import bridge as _br
        from .geo.cop.pixel import getn, put
        a = _br._to_numpy(mask)
        if a.ndim == 2:
            a = a[None]
        if a.ndim == 4 and a.shape[-1] == 1:
            a = a[..., 0]
        if a.ndim != 3:
            raise ValueError(f"COP Import Mask: MASK should be (B,H,W), got {tuple(a.shape)}")
        name = str(layer).strip() or "mask"
        img = _br.from_comfy(a[..., None], name, batch_index, True)
        if cop is None or not len(cop):
            return (img,)
        if (cop.xres, cop.yres) != (img.xres, img.yres):
            raise ValueError(f"COP Import Mask: the mask is {img.xres}x{img.yres}, the cop {cop.xres}x{cop.yres}; "
                             "resize one of them (COP Resize) first")
        out = cop.copy()
        put(out, name, getn(img, name), cop)
        return (out,)


_NAMES = {
    "PCG_QuadRemesh": "Quad Remesh (PCG)",
    "PCG_WalkOnSurface": "Walk on Surface (PCG)",
    "PCG_PBDSolver": "PBD Solver (PCG)",
    "PCG_SplatsImport": "Splats Import (PCG)",
    "PCG_SplatsExport": "Splats Export (PCG)",
    "PCG_SplatsEdit": "Splats Edit (PCG)",
    "PCG_SplatsRender": "Splats Render (PCG)",
    "PCG_COPOceanFoam": "COP Ocean Foam (PCG)",
    "PCG_COPPond": "COP Pond (PCG)",
    "PCG_COPPaint": "COP Paint (PCG)",
    "PCG_COPImportMask": "COP Import Mask (PCG)",
}

NODE_CLASS_MAPPINGS = {k: globals()[k] for k in _NAMES}
NODE_DISPLAY_NAME_MAPPINGS = dict(_NAMES)
