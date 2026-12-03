"""
Geometry generators: primitives, curves, lines, grids, text, from JSON / images.

(Split out of nodes.py by category; nodes.py imports every class back, so `nodes.PCG_...` and the
node registry are unchanged.)
"""
from __future__ import annotations

from .nodes_common import *  # noqa: F401,F403
from .nodes_common import (  # noqa: F401
    _aa, _ablr, _an, _ao, _arn, _bnd, _bool, _bpj, _can, _cbk, _cbrg, _ccmp,
    _cctl, _cdc, _cero, _compute, _cflt, _cflw, _cgen, _chm, _chn, _chyd,
    _clev, _clift, _clip, _clu, _cmrp, _cop, _cpj, _cpt, _creg, _csdf, _cspl,
    _ctr, _ctrn, _cvl, _del, _dev, _dfm, _dsv, _edv, _end, _ex, _exp, _f, _fdt,
    _fmp, _gcache, _gex, _group, _hul, _i, _ins, _jn, _mio, _mir, _ms, _mtr,
    _names, _pex, _pfl, _pj, _pk, _prd, _prom, _ray, _ref, _rmp, _rnd, _scat,
    _sec, _sec_defaults, _seq, _stx, _sub, _t2d, _tmo, _trc, _uvf, _uvl, _uvp, _uvs, _v2d,
    _vor, _vsc, _xfr,
)

from .geo import curvedraw as _cd


# ============================================================ generators
class PCG_Grid:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "size_x": _f(10.0, 0.001), "size_z": _f(10.0, 0.001),
            "cols": _i(21, 2, 4096), "rows": _i(21, 2, 4096),
            "plane": (["zx", "xy", "yz"],),
            # pcg98 addition (appended last so old workflows' indices are unchanged; default = previous behaviour)
            "center_x": _f(), "center_y": _f(), "center_z": _f(),
            "rx": _f(0, -3600, 3600, 1.0), "ry": _f(0, -3600, 3600, 1.0),
            "rz": _f(0, -3600, 3600, 1.0),
            "connectivity": (list(build.CONNECTIVITY),),
        }}
    RETURN_TYPES = (GEO,)
    RETURN_NAMES = ("geo",)
    FUNCTION = "run"
    CATEGORY = CAT + "/generate"

    def run(self, size_x, size_z, cols, rows, plane, center_x=0.0, center_y=0.0,
            center_z=0.0, rx=0.0, ry=0.0, rz=0.0, connectivity="quadrilaterals"):
        return (build.grid(size_x, size_z, cols, rows, (center_x, center_y, center_z),
                           plane, (rx, ry, rz), connectivity),)


class PCG_Box:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "size_x": _f(1.0, 0.0), "size_y": _f(1.0, 0.0), "size_z": _f(1.0, 0.0),
            "uniform_scale": _f(1.0, 0.0),
            "cx": _f(), "cy": _f(), "cz": _f(),
            "div_x": _i(2, 2, 512), "div_y": _i(2, 2, 512), "div_z": _i(2, 2, 512),
            # pcg98 addition
            "rx": _f(0, -3600, 3600, 1.0), "ry": _f(0, -3600, 3600, 1.0),
            "rz": _f(0, -3600, 3600, 1.0),
            "prim_type": (["polygon", "points"],),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, size_x, size_y, size_z, uniform_scale, cx, cy, cz,
            div_x, div_y, div_z, rx=0.0, ry=0.0, rz=0.0, prim_type="polygon"):
        return (build.box((size_x, size_y, size_z), (cx, cy, cz),
                          (div_x, div_y, div_z), uniform_scale, (rx, ry, rz),
                          prim_type == "points"),)


class PCG_Sphere:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"radius": _f(1.0, 0.0),
                             "cols": _i(24, 3, 1024), "rows": _i(16, 3, 1024),
                             # pcg98 addition. radius has always been a uniform scale (Houdini's Uniform Scale);
                             # the new radius_x/y/z are Houdini's Radius (a radius per axis)
                             "prim_type": (list(build.SPHERE_TYPES),),
                             "frequency": _i(2, 1, 64),
                             "radius_x": _f(1.0, 0.0), "radius_y": _f(1.0, 0.0),
                             "radius_z": _f(1.0, 0.0),
                             "center_x": _f(), "center_y": _f(), "center_z": _f(),
                             "rx": _f(0, -3600, 3600, 1.0), "ry": _f(0, -3600, 3600, 1.0),
                             "rz": _f(0, -3600, 3600, 1.0),
                             "orientation": (list(build.AXES),)}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, radius, cols, rows, prim_type="polygon_mesh", frequency=2,
            radius_x=1.0, radius_y=1.0, radius_z=1.0, center_x=0.0, center_y=0.0,
            center_z=0.0, rx=0.0, ry=0.0, rz=0.0, orientation="y"):
        return (build.sphere(radius, cols, rows, (center_x, center_y, center_z), prim_type,
                             frequency, (radius_x, radius_y, radius_z), (rx, ry, rz),
                             orientation),)


class PCG_Tube:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "radius1": _f(1.0, 0.0), "radius2": _f(1.0, 0.0),
            "height": _f(2.0, 0.0), "cols": _i(16, 3, 1024), "rows": _i(2, 2, 1024),
            "caps": ("BOOLEAN", {"default": True}),
            # pcg98 addition
            "orientation": (list(build.AXES),),
            "center_x": _f(), "center_y": _f(), "center_z": _f(),
            "rx": _f(0, -3600, 3600, 1.0), "ry": _f(0, -3600, 3600, 1.0),
            "rz": _f(0, -3600, 3600, 1.0),
            "radius_scale": _f(1.0, 0.0),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, radius1, radius2, height, cols, rows, caps, orientation="y",
            center_x=0.0, center_y=0.0, center_z=0.0, rx=0.0, ry=0.0, rz=0.0,
            radius_scale=1.0):
        return (build.tube(radius1, radius2, height, cols, rows,
                           (center_x, center_y, center_z), caps, (rx, ry, rz),
                           orientation, radius_scale),)


class PCG_Line:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"dx": _f(0.0), "dy": _f(1.0), "dz": _f(0.0),
                             "length": _f(1.0, 0.0), "points": _i(2, 2, 100000),
                             # pcg98 addition
                             "origin_x": _f(), "origin_y": _f(), "origin_z": _f()}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, dx, dy, dz, length, points, origin_x=0.0, origin_y=0.0, origin_z=0.0):
        return (build.line((origin_x, origin_y, origin_z), (dx, dy, dz), length, points),)


class PCG_Curve:
    """
    Corresponds to: Curve. A curve clicked out in the viewport (pcg103). With this node selected, the viewport enters draw mode:
    left-click on empty space adds a point (hitting geometry puts it on the surface, otherwise on the construction plane), drag a point to move it,
    Ctrl + click a segment inserts a point, Delete while hovering a point removes it, clicking the first point closes the curve; Alt + left button orbits as usual.
    Points are stored in the Points text box, one x, y, z per line, and can be edited by hand (see geo/curvedraw.py).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "points": ("STRING", {"default": "", "multiline": True,
                                  "tooltip": "One point x, y, z per line; written automatically when drawing in the viewport"}),
            "prim_type": (list(_cd.PRIM_TYPES),),
            "closed": ("BOOLEAN", {"default": False}),
            "order": _i(4, 2, 11),
            "reverse": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, points, prim_type="polygon", closed=False, order=4, reverse=False):
        return (_cd.curve(points, prim_type, closed, order, reverse),)


class PCG_Torus:
    """
    Torus. Rows = segments around the **cross-section**, Cols = segments around the **main circle**.

    Both directions are periodic, so neither side gets duplicate end points -- an extra ring of coincident points would create
    zero-area quads on the seam, with nan normals there, visible only with the seam facing the camera. This is also
    where its Rows/Cols differ from Grid / Tube: those two are **end-point counts**, here they are segment counts.

    Has periodic uv. Measured convergence to the analytic values: at cols=512, surface area 11.84304 (analytic 4π²Rr =
    11.84353), volume 1.77631 (analytic 2π²Rr² = 1.77653).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "radius": _f(1.0, 0.0), "section_radius": _f(0.3, 0.0),
            "rows": _i(12, 3, 1024), "cols": _i(24, 3, 1024),
            "plane": (["zx", "xy", "yz"],),
            "center_x": _sec("Center", _f(0.0)),
            "center_y": _sec("Center", _f(0.0)),
            "center_z": _sec("Center", _f(0.0)),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, radius, section_radius, rows, cols, plane,
            center_x, center_y, center_z):
        return (build.torus(radius, section_radius, rows, cols,
                            (center_x, center_y, center_z), plane),)


class PCG_Sweep:
    """
    Mirrors Houdini's Sweep: sweeps a cross-section along a backbone curve.

    The frame is a rotation-minimizing frame, so it does not twist at bends. The cross-section's plane is determined by its own principal axes,
    without assuming which plane it was drawn in -- cross-sections coming from circle / carve and other nodes have all kinds of orientations,
    and a hardcoded plane would flatten them.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "backbone": (GEO,),
            "shape": (["round_tube", "square_tube", "ribbon",
                       "second_input"],),
            "surface_type": (list(ops.SWEEP_SURFACES),),
            "cols": _i(8, 3, 512),
            "radius": _f(0.1, 0.0),
            "group": _group("Backbone curves; empty = all"),

            **{k: _sec("Cross Section", v, gate=(k == "use_cross_opts"))
               for k, v in {
                   "use_cross_opts": ("BOOLEAN", {"default": False}),
                   "cross_group": _group("Which cross-section in the second input to use"),
                   "reverse_cross": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Rotation", v, gate=(k == "use_rotation")) for k, v in {
                "use_rotation": ("BOOLEAN", {"default": False}),
                "roll": _f(0.0, -3600, 3600, 1.0),
                "full_twists": _f(0.0, -100, 100, 1.0),
                "partial_twist": _f(0.0, -3600, 3600, 1.0),
                "up_x": _f(0.0), "up_y": _f(1.0), "up_z": _f(0.0),
            }.items()},

            **{k: _sec("Scale", v, gate=(k == "use_scale")) for k, v in {
                "use_scale": ("BOOLEAN", {"default": False}),
                "scale_start": _f(1.0, 0.0),
                "scale_end": _f(1.0, 0.0),
                "use_pscale": ("BOOLEAN", {"default": True}),
            }.items()},

            **{k: _sec("Turns", v, gate=(k == "stretch_around_turns"))
               for k, v in {
                   "stretch_around_turns": ("BOOLEAN", {"default": True}),
                   "max_stretch": _f(10.0, 1.0),
               }.items()},

            **{k: _sec("End Caps", v, gate=(k == "end_caps")) for k, v in {
                "end_caps": ("BOOLEAN", {"default": False}),
                "cap_group": ("STRING", {"default": "endcaps"}),
            }.items()},

            **{k: _sec("UV", v, gate=(k == "use_uv")) for k, v in {
                "use_uv": ("BOOLEAN", {"default": False}),
                "uv_attrib": ("STRING", {"default": "uv"}),
            }.items()},
            # pcg98 addition
            "end_cap_type": _sec("End Caps", (list(ops.SWEEP_CAPS),)),
        }, "optional": {"cross": (GEO,),
                        # appended: frames square to the up vector (a level road) instead of rotation-minimizing
                        "fixed_up": _sec("Rotation", ("BOOLEAN", {"default": False}))}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, backbone, shape, surface_type, cols, radius, group,
            use_cross_opts, cross_group, reverse_cross,
            use_rotation, roll, full_twists, partial_twist, up_x, up_y, up_z,
            use_scale, scale_start, scale_end, use_pscale,
            stretch_around_turns, max_stretch, end_caps, cap_group,
            use_uv, uv_attrib, end_cap_type="single_polygon", cross=None, fixed_up=False):
        rot = use_rotation
        return (ops.sweep(
            backbone, cross, shape, cols, radius, surface_type, group,
            cross_group if use_cross_opts else "",
            reverse_cross if use_cross_opts else False,
            (up_x, up_y, up_z) if rot else (0, 1, 0),
            roll if rot else 0.0, full_twists if rot else 0.0,
            partial_twist if rot else 0.0,
            scale_start if use_scale else 1.0,
            scale_end if use_scale else 1.0,
            use_pscale if use_scale else True,
            stretch_around_turns, max_stretch,
            end_caps, cap_group if end_caps else "",
            uv_attrib if use_uv else "", end_cap_type, bool(fixed_up) and rot),)


class PCG_Skin:
    """
    Mirrors Houdini's Skin: skins between a set of cross-section curves.

    Cross-sections are ordered by prim number, and a layer of faces is laid between each adjacent pair; if the cross-sections themselves are closed, U wraps around too.

    auto_resample is a deviation from Houdini: Houdini requires every cross-section to have the same point count and errors out
    otherwise. Here it auto-aligns by default -- in practice cross-sections often come from different sources, their point counts naturally
    differ, and adding a Resample by hand every time is tedious. Turn it off for the strict behaviour.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Cross-sections to skin; empty = all"),
            "connectivity": (["quads", "triangles"],),
            "output": (["polygons", "nurbs"],),
            "v_wrap": ("BOOLEAN", {"default": False}),
            "keep_primitives": ("BOOLEAN", {"default": False}),

            **{k: _sec("Alignment", v, gate=(k == "auto_resample")) for k, v in {
                "auto_resample": ("BOOLEAN", {"default": True}),
                "resample_to": _i(0, 0, 100000),
            }.items()},

            **{k: _sec("NURBS", v, gate=(k == "use_nurbs_opts")) for k, v in {
                "use_nurbs_opts": ("BOOLEAN", {"default": False}),
                "v_order": _i(4, 2, 11),
            }.items()},

            **{k: _sec("Grouping", v, gate=(k == "use_every_n")) for k, v in {
                "use_every_n": ("BOOLEAN", {"default": False}),
                "every_n": _i(2, 2, 4096),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, geo, group, connectivity, output, v_wrap, keep_primitives,
            auto_resample, resample_to, use_nurbs_opts, v_order,
            use_every_n, every_n):
        return (ops.skin(
            geo, group, connectivity, v_wrap, output,
            v_order if use_nurbs_opts else 4, keep_primitives,
            every_n if use_every_n else 0,
            auto_resample, resample_to if auto_resample else 0),)


class PCG_Add:
    """
    Mirrors Houdini's Add SOP. Three things: create points, connect points into polygons, keep only points and drop the faces.

    The parameter panel differs from Houdini in two places, both forced by ComfyUI:

    * In Houdini, coordinates and polygons are multiparms (parameter blocks you can add and remove). ComfyUI has no
      multiparm, and dynamically adding/removing widgets makes parameters shift wholesale when the workflow is restored
      (the same pit as noted in pcg_sections.js). So they are multi-line text boxes, one entry per line,
      which can be pasted straight from a spreadsheet.
    * Point number strings keep order and repeats (`3 1 2` and `1 2 3` are two faces with different winding), so
      the group field's parsing, which returns a boolean mask, cannot be reused.

    Execution order = Houdini's order: keep only points -> append new points -> connect polygons -> clean up.
    New points come after the existing ones, and all three connection methods can refer to both old and new points.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "points": ("STRING", {
                    "multiline": True, "default": "",
                    "tooltip": "One new point per line: x y z (commas work too); lines starting with # are comments"}),

                **{k: _sec("Delete Geometry", v, gate=(k == "keep_points"))
                   for k, v in {
                       "keep_points": ("BOOLEAN", {"default": False}),
                   }.items()},

                **{k: _sec("Polygons by Pattern", v, gate=(k == "use_pattern"))
                   for k, v in {
                       "use_pattern": ("BOOLEAN", {"default": False}),
                       "pattern": ("STRING", {
                           "multiline": True, "default": "0-3",
                           "tooltip": "One polygon per line: 0-3 / 5 2 7 / 0-20:3; "
                                      "negative numbers count from the end"}),
                       "pattern_closed": ("BOOLEAN", {"default": True}),
                   }.items()},

                **{k: _sec("Polygons by Group", v, gate=(k == "use_group"))
                   for k, v in {
                       "use_group": ("BOOLEAN", {"default": False}),
                       "group": _group("Points to connect; empty = all"),
                       "group_mode": (["all_points", "groups_of_n",
                                       "every_nth", "each_point"],),
                       "group_n": _i(2, 1, 1 << 20),
                       "group_closed": ("BOOLEAN", {"default": False}),
                   }.items()},

                **{k: _sec("Polygons by Attribute", v,
                           gate=(k == "use_attribute")) for k, v in {
                       "use_attribute": ("BOOLEAN", {"default": False}),
                       "attribute": _names("attrib", "point", "class",
                                           "points with the same value are connected into one"),
                       "attribute_closed": ("BOOLEAN", {"default": False}),
                   }.items()},

                **{k: _sec("Remove", v, gate=(k == "use_remove")) for k, v in {
                    "use_remove": ("BOOLEAN", {"default": False}),
                    "remove_repeated": ("BOOLEAN", {"default": True}),
                    "remove_unused": ("BOOLEAN", {"default": False}),
                }.items()},
            },
            # With no input it is a pure generator -- Houdini's Add can also be used unwired
            "optional": {"geo": (GEO,)},
        }
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, points, keep_points, use_pattern, pattern, pattern_closed,
            use_group, group, group_mode, group_n, group_closed,
            use_attribute, attribute, attribute_closed,
            use_remove, remove_repeated, remove_unused, geo=None):
        return (addsop.add(
            geo, points, keep_points,
            use_pattern, pattern, pattern_closed,
            use_group, group, group_mode, group_n, group_closed,
            use_attribute, attribute, attribute_closed,
            use_remove and remove_repeated,
            use_remove and remove_unused),)


class PCG_Circle:
    """
    Mirrors Houdini's Circle SOP.

    radius is two numbers -- a circle is a special case of an ellipse, and giving them separately allows ellipses. orientation decides which
    plane it lies in; rotate is a Euler rotation stacked on afterwards.

    reverse flips the winding. Circles are often used as Sweep cross-sections or PolyExtrude input, and with the wrong orientation
    all normals point inward, so this toggle is needed.

    arc_type: closed full circle / open_arc an open arc / closed_arc an arc closed with a chord /
    sliced_arc an arc with two radii back to the centre (a pie slice).
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "prim_type": (["polygon", "nurbs_curve", "bezier_curve"],),
            "orientation": (["xy", "yz", "zx"],),
            "reverse": ("BOOLEAN", {"default": False}),
            "radius_x": _f(1.0, 0.0), "radius_y": _f(1.0, 0.0),
            "divisions": _i(12, 3, 4096),
            "cx": _f(), "cy": _f(), "cz": _f(),
            "uniform_scale": _f(1.0, 0.0),

            **{k: _sec("Rotate", v, gate=(k == "use_rotate")) for k, v in {
                "use_rotate": ("BOOLEAN", {"default": False}),
                "rx": _f(0.0, -3600, 3600, 1.0), "ry": _f(0.0, -3600, 3600, 1.0),
                "rz": _f(0.0, -3600, 3600, 1.0),
            }.items()},

            **{k: _sec("Arc", v, gate=(k == "use_arc")) for k, v in {
                "use_arc": ("BOOLEAN", {"default": False}),
                "arc_type": (["open_arc", "closed_arc", "sliced_arc"],),
                "arc_start": _f(0.0, -3600, 3600, 1.0),
                "arc_end": _f(360.0, -3600, 3600, 1.0),
            }.items()},

            **{k: _sec("Spline", v, gate=(k == "use_spline")) for k, v in {
                "use_spline": ("BOOLEAN", {"default": False}),
                "order": _i(4, 2, 11),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/generate"

    def run(self, prim_type, orientation, reverse, radius_x, radius_y,
            divisions, cx, cy, cz, uniform_scale,
            use_rotate, rx, ry, rz, use_arc, arc_type, arc_start, arc_end,
            use_spline, order):
        g = build.circle(
            (radius_x, radius_y), (cx, cy, cz),
            (rx, ry, rz) if use_rotate else (0, 0, 0),
            uniform_scale, orientation, reverse, divisions,
            arc_type if use_arc else "closed", (arc_start, arc_end))
        if prim_type != "polygon":
            basis = "nurbs" if prim_type == "nurbs_curve" else "bezier"
            g = ops.to_spline(g, "curve", basis, "",
                              order if use_spline else 4)
        return (g,)
