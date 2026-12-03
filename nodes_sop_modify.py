"""
Geometry modifiers: transform, merge, blast, extrude, boolean, smooth, subdivide ...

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



# ============================================================ modifiers
class PCG_Transform:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "tx": _f(), "ty": _f(), "tz": _f(),
            "rx": _f(0, -3600, 3600, 1.0), "ry": _f(0, -3600, 3600, 1.0),
            "rz": _f(0, -3600, 3600, 1.0),
            "sx": _f(1.0), "sy": _f(1.0), "sz": _f(1.0),
            "group": _group(),
            # pcg85 addition (appended last so old workflows' indices are unchanged). Default xyz = Houdini's Rx Ry Rz;
            # choose zyx to reproduce pre-pcg85 results
            "rotate_order": (list(ops.ROTATE_ORDERS), {
                "tooltip": "Rotation order: xyz = X first, then Y, then Z (Houdini default)"}),
            # pcg98 addition (default = previous behaviour: SRT, no shear, pivot at origin)
            "xform_order": (list(ops.XFORM_ORDERS),),
            "shear_xy": _f(), "shear_xz": _f(), "shear_yz": _f(),
            "uniform_scale": _f(1.0),
            "px": _f(), "py": _f(), "pz": _f(),
            "prx": _f(0, -3600, 3600, 1.0), "pry": _f(0, -3600, 3600, 1.0),
            "prz": _f(0, -3600, 3600, 1.0),
            "invert": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, tx, ty, tz, rx, ry, rz, sx, sy, sz, group="",
            rotate_order="xyz", xform_order="srt", shear_xy=0.0, shear_xz=0.0,
            shear_yz=0.0, uniform_scale=1.0, px=0.0, py=0.0, pz=0.0,
            prx=0.0, pry=0.0, prz=0.0, invert=False):
        return (ops.transform(geo, (tx, ty, tz), (rx, ry, rz), (sx, sy, sz),
                              pivot=(px, py, pz), group=group, rotate_order=rotate_order,
                              xform_order=xform_order, shear=(shear_xy, shear_xz, shear_yz),
                              uniform_scale=uniform_scale, pivot_rotate=(prx, pry, prz),
                              invert=invert),)


class PCG_Merge:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"geo1": (GEO,)},
                "optional": {f"geo{i}": (GEO,) for i in range(2, 7)}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo1, **kw):
        return (ops.merge(geo1, *[kw.get(f"geo{i}") for i in range(2, 7)]),)


class PCG_PolyBevel:
    """
    Mirrors Houdini's PolyBevel (edge bevel).

    The construction is "inset each face along its bevelled edges, then bridge the gaps": face -> inset polygon,
    edge -> bridge strip, vertex -> n-gon around the point. New points must leave the original edge and fall inside their own faces;
    placing them on the original edge would cut the vertex instead of the edge.

    Bevelled edges = interior manifold edges with selected faces on both sides. So group selects faces, not edges --
    this data model has no edge group.
    (The sentence above is the early description: now Group Type = edges can take an edge group directly.)
    Added in pcg100 against Houdini: Shape gains None (only insets faces, grows no bevel faces); Ignore Flat Edges +
    Maximum Normal Angle; Distance Scaling = Scale by Attribute (point attribute, default pscale);
    Convexity (how much Round bulges, 1 = the previous arc); Offset Group (output edge group).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Edge group name / primitive group / @expression; empty = all"),
            "group_type": (["guess", "edges", "prims", "points"],),
            "distance": _f(0.1, 0.0),
            "limit_distance": ("BOOLEAN", {"default": True}),

            **{k: _sec("Fillet", v, gate=(k == "use_fillet")) for k, v in {
                "use_fillet": ("BOOLEAN", {"default": True}),
                "shape": (list(ops.BEVEL_SHAPES),),
                "divisions": _i(1, 1, 64),
            }.items()},

            **{k: _sec("Output Groups", v, gate=(k == "use_out_groups"))
               for k, v in {
                   "use_out_groups": ("BOOLEAN", {"default": True}),
                   "edge_fillet_group": ("STRING", {"default": "edgefilletpolys"}),
                   "point_fillet_group": ("STRING", {"default": "pointfilletpolys"}),
               }.items()},
            # pcg100 addition (default = previous behaviour)
            "ignore_flat": ("BOOLEAN", {"default": False}),
            "max_normal_angle": _f(2.0, 0.0, 180.0, 0.5),
            "distance_scaling": (list(ops.BEVEL_SCALING),),
            "scale_attribute": _names("attrib", "point", "pscale"),
            "convexity": _f(1.0, -1.0, 1.0, 0.05),
            "offset_group": ("STRING", {"default": ""}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, group_type, distance, limit_distance,
            use_fillet, shape, divisions, use_out_groups,
            edge_fillet_group, point_fillet_group, ignore_flat=False,
            max_normal_angle=2.0, distance_scaling="none",
            scale_attribute="pscale", convexity=1.0, offset_group=""):
        return (ops.polybevel(
            geo, group, distance,
            divisions if use_fillet else 1,
            shape if use_fillet else "chamfer",
            edge_fillet_group if use_out_groups else "",
            point_fillet_group if use_out_groups else "",
            group_type, limit_distance, ignore_flat, max_normal_angle,
            distance_scaling, scale_attribute,
            convexity if use_fillet else 1.0,
            offset_group if use_out_groups else ""),)


class PCG_PolyExtrude:
    """
    Mirrors Houdini's PolyExtrude SOP.

    The two Divide Into modes are unified through "region ids": side walls grow only where the two sides of an edge have different region ids.
    inset uses an angle-bisector miter scaled by 1/sin(half angle), so every edge moves in by the same perpendicular distance.
    limit_inset clamps inset before edges flip.
    spine follows a rotation-minimizing frame and is initialized **per region** with the face's own axis -- starting from an arbitrary up
    would add a spurious twist between the face orientation and the spine's normal plane.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "divide_into": (["connected", "individual"],),
            "distance": _f(1.0, -1e5),
            "inset": _f(0.0, -1e5),
            "twist": _f(0.0, -3600, 3600, 1.0),
            "divisions": _i(1, 1, 512),

            **{k: _sec("Direction", v, gate=(k == "use_direction")) for k, v in {
                "use_direction": ("BOOLEAN", {"default": False}),
                "dir_x": _f(0.0), "dir_y": _f(1.0), "dir_z": _f(0.0),
            }.items()},

            **{k: _sec("Spine", v, gate=(k == "use_spine")) for k, v in {
                "use_spine": ("BOOLEAN", {"default": False}),
                "up_x": _f(0.0), "up_y": _f(1.0), "up_z": _f(0.0),
            }.items()},

            **{k: _sec("Local Control", v, gate=(k == "use_local")) for k, v in {
                "use_local": ("BOOLEAN", {"default": False}),
                "distance_attrib": ("STRING", {"default": ""}),
                "inset_attrib": ("STRING", {"default": ""}),
            }.items()},

            **{k: _sec("Insetting", v, gate=(k == "limit_insetting")) for k, v in {
                "limit_insetting": ("BOOLEAN", {"default": False}),
                "use_common_limit": ("BOOLEAN", {"default": True}),
            }.items()},

            **{k: _sec("Front Transform", v, gate=(k == "transform_front"))
               for k, v in {
                   "transform_front": ("BOOLEAN", {"default": False}),
                   "front_tx": _f(0.0), "front_ty": _f(0.0), "front_tz": _f(0.0),
                   "front_rotate": _f(0.0, -3600, 3600, 1.0),
                   "front_scale": _f(1.0, 0.0),
               }.items()},

            **{k: _sec("Output", v, gate=(k == "use_output")) for k, v in {
                "use_output": ("BOOLEAN", {"default": True}),
                "output_front": ("BOOLEAN", {"default": True}),
                "output_back": ("BOOLEAN", {"default": False}),
                "output_side": ("BOOLEAN", {"default": True}),
                "front_group": ("STRING", {"default": "extrudeFront"}),
                "back_group": ("STRING", {"default": "extrudeBack"}),
                "side_group": ("STRING", {"default": "extrudeSide"}),
                "front_seam_group": ("STRING", {"default": ""}),
                "back_seam_group": ("STRING", {"default": ""}),
                "preserve_groups": ("BOOLEAN", {"default": True}),
            }.items()},

            **{k: _sec("Normals", v, gate=(k == "add_vertex_normals"))
               for k, v in {
                   "add_vertex_normals": ("BOOLEAN", {"default": False}),
                   "cusp_angle": _f(60.0, 0.0, 180.0, 1.0),
               }.items()},

            **{k: _sec("Texture", v, gate=(k == "side_uv")) for k, v in {
                "side_uv": ("BOOLEAN", {"default": False}),
                "uv_style": (["proportional", "uniform"],),
            }.items()},
            # pcg98 addition
            "extrusion_mode": (list(ops.EXTRUSION_MODES),),
        }, "optional": {"spine": (GEO,)}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, divide_into, distance, inset, twist, divisions,
            use_direction, dir_x, dir_y, dir_z,
            use_spine, up_x, up_y, up_z,
            use_local, distance_attrib, inset_attrib,
            limit_insetting, use_common_limit,
            transform_front, front_tx, front_ty, front_tz,
            front_rotate, front_scale,
            use_output, output_front, output_back, output_side,
            front_group, back_group, side_group,
            front_seam_group, back_seam_group, preserve_groups,
            add_vertex_normals, cusp_angle,
            side_uv, uv_style, extrusion_mode="prim_edge_normal", spine=None):
        if not use_output:
            d = _sec_defaults(PCG_PolyExtrude, "use_output")
            (output_front, output_back, output_side, front_group, back_group,
             side_group, front_seam_group, back_seam_group, preserve_groups) = (
                d[k] for k in ("output_front", "output_back", "output_side",
                               "front_group", "back_group", "side_group",
                               "front_seam_group", "back_seam_group",
                               "preserve_groups"))
        sp = None
        if use_spine and spine is not None and spine.nprims:
            sp = spine.get("point", "P")[spine.prim_points(0)]
        return (ops.polyextrude(
            geo, group, distance, inset, twist, divisions, divide_into,
            (dir_x, dir_y, dir_z) if use_direction else None,
            output_front, output_back, output_side,
            front_group, back_group, side_group,
            sp, (up_x, up_y, up_z),
            distance_attrib if use_local else "",
            inset_attrib if use_local else "",
            limit_insetting, use_common_limit,
            (front_tx, front_ty, front_tz), front_rotate, front_scale,
            transform_front, side_uv, uv_style,
            add_vertex_normals, cusp_angle,
            front_seam_group, back_seam_group, preserve_groups,
            extrusion_mode),)


class PCG_Carve:
    """
    Mirrors Houdini's Carve SOP: cuts or extracts curves at parametric positions.

    NURBS / Bezier are cut by **knot insertion**, and stay curves of the same type afterwards -- subdividing into a polyline would also
    cut, but the type would be lost, and downstream could no longer change the order or carve again.
    Polygons and polylines interpolate linearly by vertex parameter; end points land exactly at the parametric positions.

    U/V carving of surfaces is not done yet: it needs knot insertion row by row and column by column on the (nu,nv) control grid,
    a separate piece of work, to be added once surface workflows are really in use.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "mode": (["cut", "extract"],),
            "relative_arc_length": ("BOOLEAN", {"default": False}),

            **{k: _sec("U", v, gate=(k == "use_first_u")) for k, v in {
                "use_first_u": ("BOOLEAN", {"default": True}),
                "first_u": _f(0.25, 0.0, 1.0, 0.001),
            }.items()},
            **{k: _sec("Second U", v, gate=(k == "use_second_u")) for k, v in {
                "use_second_u": ("BOOLEAN", {"default": False}),
                "second_u": _f(0.75, 0.0, 1.0, 0.001),
            }.items()},

            **{k: _sec("Keep", v, gate=(k == "use_keep")) for k, v in {
                "use_keep": ("BOOLEAN", {"default": True}),
                "keep_inside": ("BOOLEAN", {"default": True}),
                "keep_outside": ("BOOLEAN", {"default": False}),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, mode, relative_arc_length,
            use_first_u, first_u, use_second_u, second_u,
            use_keep, keep_inside, keep_outside):
        if not use_keep:
            d = _sec_defaults(PCG_Carve, "use_keep")
            keep_inside, keep_outside = d["keep_inside"], d["keep_outside"]
        return (ops.carve(geo, group, first_u, second_u,
                          use_first_u, use_second_u,
                          relative_arc=relative_arc_length, mode=mode,
                          keep_inside=keep_inside, keep_outside=keep_outside),)


class PCG_Boolean:
    """
    Mirrors Houdini's Boolean. The backend is manifold3d, not a home-grown implementation -- robust mesh booleans
    need exact predicates, coplanar handling, retriangulation along intersection lines and winding-number classification; a few hundred lines of our own might still not be stable,
    and crashes would happen on the user's models, which are hard to debug.

    Inputs must be **closed manifold meshes**. If not closed, a clear reason and troubleshooting direction is given.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "a": (GEO,), "b": (GEO,),
            "operation": (["subtract", "union", "intersect", "shatter",
                           "seam"],),
            "direction": (["a-b", "b-a", "both"],),
            "treat_a": (["solid", "surface"],),
            "treat_b": (["solid", "surface"],),

            **{k: _sec("Surface", v, gate=(k == "use_surface_opts"))
               for k, v in {
                   "use_surface_opts": ("BOOLEAN", {"default": False}),
                   "shell_thickness": _f(0.01, 1e-5),
               }.items()},

            **{k: _sec("Detriangulate", v, gate=(k == "detriangulate"))
               for k, v in {
                   "detriangulate": ("BOOLEAN", {"default": True}),
                   "coplanar_tolerance": _f(0.5, 0.0, 90.0, 0.1),
               }.items()},

            **{k: _sec("Output Groups", v, gate=(k == "use_out_groups"))
               for k, v in {
                   "use_out_groups": ("BOOLEAN", {"default": False}),
                   "a_inside_b": ("STRING", {"default": "ainsideb"}),
                   "a_outside_b": ("STRING", {"default": "aoutsideb"}),
                   "b_polys": ("STRING", {"default": "bpolys"}),
                   "seam_group": ("STRING", {"default": "abseams"}),
                   # pcg85 addition (appended last so old workflows' indices are unchanged)
                   "b_inside_a": ("STRING", {"default": "binsidea"}),
                   "b_outside_a": ("STRING", {"default": "boutsidea"}),
               }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, a, b, operation, direction, treat_a, treat_b,
            use_surface_opts, shell_thickness, detriangulate,
            coplanar_tolerance, use_out_groups, a_inside_b, a_outside_b,
            b_polys, seam_group, b_inside_a="binsidea", b_outside_a="boutsidea"):
        # Primitive groups are assigned per face following Houdini's definition (see geo/boolean.py). Before pcg85 Shatter
        # wrote the groups regardless of the toggles and split by whole blocks -- blocks are now told apart by connectivity like in Houdini
        on = use_out_groups
        return (_bool.boolean(
            a, b, operation, direction,
            "quads" if detriangulate else "none", coplanar_tolerance,
            a_inside_b if on else "", a_outside_b if on else "",
            b_polys if on else "",
            treat_a, treat_b,
            shell_thickness if use_surface_opts else 0.01,
            seam_group if on else "",
            b_inside_a if on else "", b_outside_a if on else ""),)


class PCG_Resample:
    """
    Mirrors Houdini's Resample: resamples curves by equal length or equal count.

    NURBS / Bezier curves are first evaluated on the **curve itself** and then sampled, rather than measuring the control polygon.
    The control polygon is far from the curve; dividing it equally gives points that are not on the curve at all.

    Closed polygons are sampled around the whole loop (including the closing edge), and the output stays closed.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "method": (["max_segment_length", "segment_count"],),
            "length": _f(0.1, 1e-6),
            "segments": _i(10, 1, 100000),
            "even_last_segment": ("BOOLEAN", {"default": True}),
            "create_only_points": ("BOOLEAN", {"default": False}),

            **{k: _sec("Spline", v, gate=(k == "use_spline_opts")) for k, v in {
                "use_spline_opts": ("BOOLEAN", {"default": False}),
                "spline_samples": _i(16, 2, 512),
            }.items()},

            **{k: _sec("Output Attributes", v, gate=(k == "use_out_attribs"))
               for k, v in {
                   "use_out_attribs": ("BOOLEAN", {"default": False}),
                   "distance_attrib": ("STRING", {"default": "ptdist"}),
                   "tangent_attrib": ("STRING", {"default": "tangentu"}),
                   "curveu_attrib": ("STRING", {"default": "curveu"}),
                   "curvenum_attrib": ("STRING", {"default": "curvenum"}),
               }.items()},
            # pcg98 addition
            "treat_polygons_as": (list(ops.RESAMPLE_TREAT),),
            "use_max_segments": ("BOOLEAN", {"default": False}),
            "max_segments": _i(10, 1, 100000),
            # pcg100 addition (against Houdini Resample; default = previous behaviour)
            # measure_method is Houdini's "Method" (which length to measure); our old method is really
            # the combination of the two toggles Maximum Segment Length / Maximum Segments, and the name was already taken
            "measure_method": (list(ops.RESAMPLE_METHODS),),
            "measure": (list(ops.RESAMPLE_MEASURES),),
            "maintain_prim_order": ("BOOLEAN", {"default": False}),
            "resample_by_edge": ("BOOLEAN", {"default": False}),
            "attrib_override": ("BOOLEAN", {"default": False}),
            "maintain_last_vertex": ("BOOLEAN", {"default": True}),
            "randomize_first": ("BOOLEAN", {"default": False}),
            "subdivide_later": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, method, length, segments, even_last_segment,
            create_only_points, use_spline_opts, spline_samples,
            use_out_attribs, distance_attrib, tangent_attrib,
            curveu_attrib, curvenum_attrib, treat_polygons_as="straight_edges",
            use_max_segments=False, max_segments=10,
            measure_method="even_length", measure="along_arc",
            maintain_prim_order=False, resample_by_edge=False,
            attrib_override=False, maintain_last_vertex=True,
            randomize_first=False, subdivide_later=False):
        on = use_out_attribs
        return (ops.resample(
            geo, group, method == "max_segment_length", length, segments,
            even_last_segment, create_only_points,
            spline_samples if use_spline_opts else 16,
            distance_attrib if on else "", tangent_attrib if on else "",
            curveu_attrib if on else "", curvenum_attrib if on else "",
            treat_as=treat_polygons_as,
            max_segments=max_segments if use_max_segments else 0,
            measure_method=measure_method, measure=measure,
            maintain_prim_order=maintain_prim_order, by_edge=resample_by_edge,
            attrib_override=attrib_override, maintain_last=maintain_last_vertex,
            randomize_first=randomize_first, subdivide_later=subdivide_later),)


class PCG_Sort:
    """
    Mirrors Houdini's Sort. It changes **numbering**; the geometry shape stays the same.

    circular is an angular sort around an axis -- it is what lets a scattered ring of points be connected into a correct polygon loop;
    sorting by X/Y/Z only gives a zigzag. Angles are measured around the axis by the right-hand rule.

    Sorting changes point and primitive numbers, so everything that references numbers must follow: vertex table, all kinds of groups,
    edge groups (stored as point pairs), per-prim side channels. Missing one is silent corruption.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "point_sort": (["none", "x", "y", "z", "reverse", "random", "shift",
                     "proximity", "along_vector", "attribute",
                     "expression", "spatial_locality", "circular"],),
            "prim_sort": (["none", "x", "y", "z", "reverse", "random", "shift",
                     "proximity", "along_vector", "attribute",
                     "expression", "spatial_locality", "circular"],),
            "reverse_point_sort": ("BOOLEAN", {"default": False}),
            "reverse_prim_sort": ("BOOLEAN", {"default": False}),
            "points_by_vertex_order": ("BOOLEAN", {"default": False}),

            **{k: _sec("Axis / Center", v, gate=(k == "use_axis")) for k, v in {
                "use_axis": ("BOOLEAN", {"default": True}),
                "axis_x": _f(0.0), "axis_y": _f(1.0), "axis_z": _f(0.0),
                "use_center": ("BOOLEAN", {"default": False}),
                "center_x": _f(0.0), "center_y": _f(0.0), "center_z": _f(0.0),
            }.items()},

            **{k: _sec("Proximity", v, gate=(k == "use_target")) for k, v in {
                "use_target": ("BOOLEAN", {"default": True}),
                "target_x": _f(0.0), "target_y": _f(0.0), "target_z": _f(0.0),
            }.items()},

            **{k: _sec("Attribute / Expression", v, gate=(k == "use_key"))
               for k, v in {
                   "use_key": ("BOOLEAN", {"default": True}),
                   "point_attrib": _names("attrib", "point"),
                   "prim_attrib": _names("attrib", "prim"),
                   "component": _i(0, 0, 15),
                   "point_expr": ("STRING", {"default": "", "code_hl": True}),
                   "prim_expr": ("STRING", {"default": "", "code_hl": True}),
               }.items()},

            **{k: _sec("Random / Shift", v, gate=(k == "use_rs")) for k, v in {
                "use_rs": ("BOOLEAN", {"default": True}),
                "rand_seed": _i(0, 0, 1 << 31),
                "offset": _i(0, -1 << 20, 1 << 20),
            }.items()},

            # ── pcg90: primitive sort has its own set (Houdini's Primitive Sort has its own Seed / Offset /
            # Vector / Point / Component). Appended last, so old workflows' widget indices are unchanged.
            # Put in sections with the same names as the point set, so the section toggles (off in old workflows) govern them too
            **{k: _sec("Random / Shift", v) for k, v in {
                "prim_rand_seed": _i(0, 0, 1 << 31),
                "prim_offset": _i(0, -1 << 20, 1 << 20),
            }.items()},
            **{k: _sec("Axis / Center", v) for k, v in {
                "prim_axis_x": _f(0.0), "prim_axis_y": _f(1.0), "prim_axis_z": _f(0.0),
                "prim_use_center": ("BOOLEAN", {"default": False}),
                "prim_center_x": _f(0.0), "prim_center_y": _f(0.0),
                "prim_center_z": _f(0.0),
            }.items()},
            **{k: _sec("Proximity", v) for k, v in {
                "prim_target_x": _f(0.0), "prim_target_y": _f(0.0),
                "prim_target_z": _f(0.0),
            }.items()},
            "prim_component": _sec("Attribute / Expression", _i(0, 0, 15)),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    # Houdini has none of the four section toggles (whether a parameter is used depends only on the sort method). From pcg90 they default to on and are hidden in the panel;
    # old workflows that have them off still follow "section toggle off = this section uses defaults", and the toggle is shown so it can be turned on
    def run(self, geo, point_sort, prim_sort, reverse_point_sort,
            reverse_prim_sort, points_by_vertex_order,
            use_axis, axis_x, axis_y, axis_z,
            use_center, center_x, center_y, center_z,
            use_target, target_x, target_y, target_z,
            use_key, point_attrib, prim_attrib, component,
            point_expr, prim_expr, use_rs, rand_seed, offset,
            prim_rand_seed=0, prim_offset=0,
            prim_axis_x=0.0, prim_axis_y=1.0, prim_axis_z=0.0,
            prim_use_center=False,
            prim_center_x=0.0, prim_center_y=0.0, prim_center_z=0.0,
            prim_target_x=0.0, prim_target_y=0.0, prim_target_z=0.0,
            prim_component=0):
        off = {}                                  # sections that are off: use defaults
        for gate, on in (("use_axis", use_axis), ("use_target", use_target),
                         ("use_key", use_key), ("use_rs", use_rs)):
            if not on:
                off.update(_sec_defaults(PCG_Sort, gate))
        v = lambda name, val: off.get(name, val)  # noqa: E731
        prim = {"seed": v("prim_rand_seed", prim_rand_seed),
                "offset": v("prim_offset", prim_offset),
                "axis": (v("prim_axis_x", prim_axis_x), v("prim_axis_y", prim_axis_y),
                         v("prim_axis_z", prim_axis_z)),
                "use_center": v("prim_use_center", prim_use_center),
                "center": (v("prim_center_x", prim_center_x),
                           v("prim_center_y", prim_center_y),
                           v("prim_center_z", prim_center_z)),
                "target": (v("prim_target_x", prim_target_x),
                           v("prim_target_y", prim_target_y),
                           v("prim_target_z", prim_target_z)),
                "component": v("prim_component", prim_component)}
        return (ops.sort_geo(
            geo, point_sort, prim_sort, reverse_point_sort, reverse_prim_sort,
            v("rand_seed", rand_seed), v("offset", offset),
            (v("axis_x", axis_x), v("axis_y", axis_y), v("axis_z", axis_z)),
            v("use_center", use_center),
            (v("center_x", center_x), v("center_y", center_y), v("center_z", center_z)),
            (v("target_x", target_x), v("target_y", target_y), v("target_z", target_z)),
            v("point_attrib", point_attrib), v("prim_attrib", prim_attrib),
            v("component", component), v("point_expr", point_expr),
            v("prim_expr", prim_expr), points_by_vertex_order, prim=prim),)


class PCG_Reverse:
    """
    Mirrors Houdini's Reverse: reorders the vertices of prims.

    The whole operator comes down to computing a corner permutation per prim, then reordering vertex_point, all
    vertex attributes and vertex groups together -- plain reversal and the U/V transforms of surfaces share the same path,
    so no kind of data gets missed.

    reverse_v / swap_uv only make sense for NURBS/Bezier surfaces; polygons have no V direction.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "mode": (["reverse", "none", "reverse_u", "reverse_v",
                      "swap_uv", "shift"],),

            **{k: _sec("Shift", v, gate=(k == "use_shift")) for k, v in {
                # Houdini has no such toggle (choosing Shift moves by Offset). From pcg90 it defaults to on and is hidden in the panel;
                # old workflows that have it off still = Offset uses the default 0, and the toggle is shown
                "use_shift": ("BOOLEAN", {"default": True}),
                "u_offset": _i(0, -4096, 4096),
                "v_offset": _i(0, -4096, 4096),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, mode, use_shift, u_offset, v_offset):
        return (ops.reverse_prims(geo, group, mode,
                                  u_offset if use_shift else 0,
                                  v_offset if use_shift else 0),)


class PCG_Convert:
    """
    Prim type conversion, mirrors Houdini's Convert SOP.

    The scope of the NURBS implementation needs stating: the knot vector is always **uniform clamped**; arbitrary non-uniform
    knots are not supported. The reason is that attributes in this model are fixed-size (N,C) arrays and a variable-length knot vector does not fit --
    supporting it would first need a per-prim variable-length side channel on Geometry. Uniform clamped covers
    every case Convert SOP actually produces.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "convert_to": (["triangles", "polygons", "polylines", "points",
                            "nurbs_curve", "nurbs_surface",
                            "bezier_curve", "bezier_surface",
                            "volume_sdf", "volume_fog"],),
            "group": _group("Prims to convert; empty = all"),

            **{k: _sec("NURBS", v, gate=(k == "use_nurbs_opts")) for k, v in {
                "use_nurbs_opts": ("BOOLEAN", {"default": True}),
                "u_order": _i(4, 2, 11),
                "v_order": _i(4, 2, 11),
                "interpolate_through_hulls": ("BOOLEAN", {"default": False}),
            }.items()},

            **{k: _sec("Tessellation", v, gate=(k == "use_tessellation"))
               for k, v in {
                   "use_tessellation": ("BOOLEAN", {"default": True}),
                   "u_divs": _i(16, 2, 512),
                   "v_divs": _i(16, 2, 512),
               }.items()},

            **{k: _sec("Volume", v, gate=(k == "use_volume")) for k, v in {
                "use_volume": ("BOOLEAN", {"default": True}),
                "vol_res_x": _i(48, 2, 512),
                "vol_res_y": _i(48, 2, 512),
                "vol_res_z": _i(48, 2, 512),
                "vol_radius": _f(0.0, 0.0, 1e4, 0.01),
                "vol_pad": _f(0.15, 0.0, 2.0, 0.01),
                "iso": _f(0.0, -1e6, 1e6, 0.01),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, convert_to, group, use_nurbs_opts, u_order, v_order,
            interpolate_through_hulls, use_tessellation, u_divs, v_divs,
            use_volume, vol_res_x, vol_res_y, vol_res_z, vol_radius, vol_pad, iso):
        if not use_nurbs_opts:
            d = _sec_defaults(PCG_Convert, "use_nurbs_opts")
            u_order, v_order = d["u_order"], d["v_order"]
            interpolate_through_hulls = d["interpolate_through_hulls"]
        if not use_tessellation:
            d = _sec_defaults(PCG_Convert, "use_tessellation")
            u_divs, v_divs = d["u_divs"], d["v_divs"]
        if not use_volume:
            d = _sec_defaults(PCG_Convert, "use_volume")
            vol_res_x, vol_res_y, vol_res_z = (d["vol_res_x"], d["vol_res_y"],
                                               d["vol_res_z"])
            vol_radius, vol_pad, iso = d["vol_radius"], d["vol_pad"], d["iso"]
        res = (vol_res_x, vol_res_y, vol_res_z)
        if convert_to == "volume_fog":
            return (volume.points_to_volume(geo, res, vol_radius, vol_pad,
                                            group=group),)
        if convert_to == "volume_sdf":
            return (volume.mesh_to_volume(geo, res, vol_pad, group),)
        # Volume to polygons goes through isosurface extraction, not an ordinary prim type conversion
        geo = volume.volume_to_polygons(geo, iso, group)
        if convert_to in ("nurbs_curve", "nurbs_surface",
                          "bezier_curve", "bezier_surface"):
            basis, _, shape = convert_to.partition("_")
            return (ops.to_spline(geo, shape, basis, group,
                                  u_order, v_order, interpolate_through_hulls),)
        # When converting to polygons, subdivide the splines first, then do the ordinary polygon conversion
        had_spline = bool(geo.nprims) and bool(np.isin(geo.prim_type,
                                                       (4, 5, 6, 7)).any())
        g = ops.spline_to_polygons(geo, group, u_divs, v_divs)
        if convert_to == "polygons" and had_spline:
            return (g,)
        return (ops.convert_prims(g, convert_to, group),)


class PCG_Smooth:
    """Laplacian smoothing. Boundaries are pinned by default, otherwise open meshes shrink inward every iteration."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "strength": _f(0.5, 0.0, 1.0, 0.01),
            "iterations": _i(5, 0, 500),
            "pin_boundary": ("BOOLEAN", {"default": True}),
            "group": _group(),
            # pcg100: added against Smooth 2.0 (default = old behaviour)
            "method": (["uniform", "scale_dominant", "curvature_dominant"],),
            "pin_group_boundary": ("BOOLEAN", {"default": False}),
            "constrained_points": _names("group", "point", hint="Extra points to pin; group name / indices / @expression"),
            "attributes": _names("attrib", "point", default="P",
                                 hint="Float point / vertex attributes to smooth, space-separated, wildcards allowed (e.g. P uv)"),
            "use_weight_attribute": ("BOOLEAN", {"default": False}),
            "weight_attribute": _names("attrib", "point", default="weight"),
            "recompute_normals": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, strength, iterations, pin_boundary, group, method="uniform",
            pin_group_boundary=False, constrained_points="", attributes="P",
            use_weight_attribute=False, weight_attribute="weight", recompute_normals=False):
        return (topology.smooth(geo, strength, iterations, group, pin_boundary,
                                method=method, pin_group_boundary=pin_group_boundary,
                                constrained_points=constrained_points, attributes=attributes,
                                weight_attribute=weight_attribute if use_weight_attribute else "",
                                recompute_normals=recompute_normals),)


class PCG_Blast:
    """Delete the given group. With keep=True it does the opposite and keeps only that group (equivalent to Houdini's Delete Non-Selected)."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "group": _group("Elements to delete; group name / indices / @expression"),
            "cls": (["point", "prim"],),
            "keep_selected": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, cls, keep_selected):
        if not group.strip():
            return (geo.copy(),)                   # empty = delete nothing
        m = groups.resolve(geo, cls, group)
        keep = m if keep_selected else ~m
        return (ops.delete_prims(geo, keep) if cls == "prim"
                else ops.delete_points(geo, keep),)


class PCG_Switch:
    """
    Mirrors Houdini's Switch SOP: picks one input by index and passes it on.

    **The inputs not selected are not executed.** The branch inputs are declared lazy, and check_lazy_status
    only requests the selected one -- so ComfyUI never runs the other branches, the same as unselected branches
    not cooking in Houdini. That is the real value of this node: otherwise it would just be a prop that
    "computes a pile and throws most of it away".

    **select_input accepts expressions**, like in Houdini:

        2                                    an index directly
        detail(-1, "type", 0)                read a detail attribute on ctrl
        1 if detail("kind") == "drawer" else 0
        nprims() > 100                       take different branches by condition
        ninputs() - 1                        always pick the last one

    The `ctrl` input is Houdini's **Spare Input**, and `-1` refers to it.
    Expressions **can only read from ctrl**, not from branch inputs -- the branches are lazy, and reading one would
    run the unselected ones too, defeating the node. So the data used for the decision needs its own wire;
    Houdini does it the same way (the Spare Input in the screenshot points at attribpromote1).

    Numbering only counts **wired** branches (like Houdini), so with input0/input2 wired and
    input1 empty, index 1 refers to input2. Out-of-range values are clamped to the ends by default; turn on wrap to wrap around
    (negative values count from the end).
    """
    MAX_INPUTS = 8

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "select_input": ("STRING", {
                    "default": "0", "code_hl": True,
                    "tooltip": 'Index or expression, e.g. detail(-1, "type", 0)'}),
                "wrap": ("BOOLEAN", {"default": False}),
            },
            "optional": {
                # ctrl is not lazy: the expression reads it, so it must be computed first
                "ctrl": (GEO,),
                **{f"input{i}": (GEO, {"lazy": True})
                   for i in range(cls.MAX_INPUTS)},
            },
        }
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    @staticmethod
    def _pick(select_input, wrap, kw):
        # kw only holds **wired** inputs (unwired ones do not even appear as keys), which is exactly the table of valid indices
        names = sorted((k for k in kw if k.startswith("input")),
                       key=lambda s: int(s[5:]))
        if not names:
            return None, names
        i = _ex.eval_select(select_input, kw.get("ctrl"), len(names))
        i = i % len(names) if wrap else max(0, min(i, len(names) - 1))
        return names[i], names

    def check_lazy_status(self, select_input, wrap, **kw):
        pick, _ = self._pick(select_input, wrap, kw)
        return [pick] if pick else []

    def run(self, select_input, wrap, **kw):
        pick, names = self._pick(select_input, wrap, kw)
        if pick is None:
            raise ValueError("Switch has no branch input wired at all.")
        g = kw.get(pick)
        if g is None:
            raise ValueError(
                f"The input {pick} selected by Switch produced no geometry -- its upstream may be bypassed.")
        return (g.copy(),)


class PCG_Ray:
    """
    Mirrors Houdini's Ray SOP. Drop scattered points onto terrain, or shrink-wrap a shell onto a model.

    Project Rays finds intersections along a direction (or the point normal); Minimum Distance finds the closest surface point.
    Points that miss **stay where they were** -- combined with Hit Group, downstream decides whether to delete or keep them.

    Max Distance is not only a filter: it also pins the search range, which greatly cuts the cost of closest-point queries.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "collision": (GEO,),
            "group": _group("Only process these points"),
            "method": (list(_ray.METHODS),),
            "direction_x": _f(0.0), "direction_y": _f(-1.0),
            "direction_z": _f(0.0),
            "use_point_normals": ("BOOLEAN", {"default": False}),
            "reverse": ("BOOLEAN", {"default": False}),
            "both_directions": ("BOOLEAN", {"default": False}),
            "intersect_farthest": ("BOOLEAN", {"default": False}),
            "max_distance": _f(0.0, 0.0, 1e9, 0.1),

            **{k: _sec("Transform", v, gate=(k == "transform_points"))
               for k, v in {
                   "transform_points": ("BOOLEAN", {"default": True}),
                   "scale": _f(1.0, -1e6, 1e6, 0.01),
                   "lift": _f(0.0, -1e6, 1e6, 0.01),
               }.items()},

            **{k: _sec("Output", v) for k, v in {
                "hit_group": ("STRING", {"default": ""}),
                "distance_attribute": ("STRING", {"default": ""}),
                "hitprim_attribute": ("STRING", {"default": ""}),
                "hituv_attribute": ("STRING", {"default": ""}),
                "hitpos_attribute": ("STRING", {"default": ""}),
                "normal_attribute": ("STRING", {"default": ""}),
                "transfer_attributes": _names(
                    "attrib", "point", "", "Taken from the collision surface by barycentric interpolation"),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, collision, group, method, direction_x, direction_y,
            direction_z, use_point_normals, reverse, both_directions,
            intersect_farthest, max_distance, transform_points, scale, lift,
            hit_group, distance_attribute, hitprim_attribute,
            hituv_attribute, hitpos_attribute, normal_attribute,
            transfer_attributes):
        return (_ray.ray(
            geo, collision, group, method,
            (direction_x, direction_y, direction_z), use_point_normals,
            reverse, both_directions, intersect_farthest, max_distance,
            transform_points, scale, lift, hit_group, distance_attribute,
            hitprim_attribute, hituv_attribute, hitpos_attribute,
            normal_attribute, transfer_attributes),)


class PCG_Facet:
    """
    Mirrors Houdini's Facet SOP: a series of topology-cleanup toggles in a fixed order

        unique -> consolidate -> orient -> cusp -> inline -> degenerate -> normals

    The order is Houdini's, and each step takes the previous step's result. The easiest pit to fall into:
    **orient must come before cusp**. With inconsistent winding, adjacent face normals point opposite ways, the angle is always 180°,
    and the whole geometry gets treated as all hard edges and split apart.

    cusp and the vertex mode of Normal (PCG) are two different things: Normal just stores one normal per corner,
    and the geometry itself is unchanged; Facet's cusp **really splits the points**, and after that any point normal you compute
    is hard. For exporting to an engine, making UV seams, or letting downstream operators see hard edges, use this.

    group is a prim group: faces outside it are always kept as is -- no rewinding, no point splitting, no corner deletion.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Prim group; empty = all; faces outside the group are untouched"),

            **{k: _sec("Unique Points", v, gate=(k == "unique_points"))
               for k, v in {
                   "unique_points": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Consolidate Points", v,
                       gate=(k == "consolidate_points")) for k, v in {
                   "consolidate_points": ("BOOLEAN", {"default": False}),
                   "consolidate_distance": _f(0.001, 0.0, 1e5, 0.0001),
               }.items()},

            **{k: _sec("Orient Polygons", v, gate=(k == "orient_polygons"))
               for k, v in {
                   "orient_polygons": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Cusp Polygons", v, gate=(k == "cusp_polygons"))
               for k, v in {
                   "cusp_polygons": ("BOOLEAN", {"default": False}),
                   "cusp_angle": _f(60.0, 0.0, 180.0, 1.0),
               }.items()},

            **{k: _sec("Remove Inline Points", v, gate=(k == "remove_inline"))
               for k, v in {
                   "remove_inline": ("BOOLEAN", {"default": False}),
                   "inline_distance": _f(0.001, 0.0, 1e5, 0.0001),
               }.items()},

            **{k: _sec("Remove Degenerate", v,
                       gate=(k == "remove_degenerate")) for k, v in {
                   "remove_degenerate": ("BOOLEAN", {"default": False}),
                   "degenerate_distance": _f(0.0001, 0.0, 1e5, 0.0001),
                   "remove_bad_prims": ("BOOLEAN", {"default": True}),
               }.items()},

            **{k: _sec("Normals", v, gate=(k == "post_normals")) for k, v in {
                "post_normals": ("BOOLEAN", {"default": False}),
                "unit_normals": ("BOOLEAN", {"default": False}),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, unique_points, consolidate_points,
            consolidate_distance, orient_polygons, cusp_polygons, cusp_angle,
            remove_inline, inline_distance, remove_degenerate,
            degenerate_distance, remove_bad_prims, post_normals, unit_normals):
        return (facet.facet(
            geo, group, unique_points, consolidate_points, consolidate_distance,
            orient_polygons, cusp_polygons, cusp_angle,
            remove_inline, inline_distance,
            remove_degenerate, degenerate_distance, remove_bad_prims,
            post_normals, unit_normals),)


class PCG_Divide:
    """
    Mirrors Houdini's Divide SOP: cuts faces smaller, or conversely merges them / takes the dual.

    Triangulation is **done properly** here: convex faces use a fan (O(n); the vast majority of faces are convex),
    concave ones use ear clipping. Convert (PCG)'s triangles is a pure fan, and concave ngons grow triangles that stick outside
    the shape -- and concave ngons are everywhere in the output of Boolean / PolyBevel / Carve.
    For correct triangles, use this node.

    With Maximum Edges > 3 it ear-clips first and then greedily merges back into convex N-gons, merging only across diagonals, and the result
    must still be convex, so the covered area matches the original face.

    Bricker Polygons cuts faces into bricks with three sets of parallel planes by Brick Size (commonly used to cut floors / window panes
    on buildings). Smooth Polygons is not done -- that is subdivision; use the Subdivide node.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Faces to process; empty = all"),

            **{k: _sec("Convex Polygons", v, gate=(k == "convex_polygons"))
               for k, v in {
                   "convex_polygons": ("BOOLEAN", {"default": True}),
                   "max_edges": _i(3, 3, 4096),
                   "avoid_slivers": ("BOOLEAN", {"default": False}),
                   "avoid_small_angles": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Triangulate Non-Planar", v,
                       gate=(k == "triangulate_nonplanar")) for k, v in {
                   "triangulate_nonplanar": ("BOOLEAN", {"default": True}),
                   "planar_tolerance": _f(0.0001, 0.0, 1e5, 0.0001),
               }.items()},

            **{k: _sec("Bricker Polygons", v, gate=(k == "brick_polygons"))
               for k, v in {
                   "brick_polygons": ("BOOLEAN", {"default": False}),
                   "brick_size_x": _f(1.0, 0.0), "brick_size_y": _f(1.0, 0.0),
                   "brick_size_z": _f(1.0, 0.0),
                   "brick_offset_x": _f(0.0), "brick_offset_y": _f(0.0),
                   "brick_offset_z": _f(0.0),
                   "brick_angle_x": _f(0.0, -3600, 3600, 1.0),
                   "brick_angle_y": _f(0.0, -3600, 3600, 1.0),
                   "brick_angle_z": _f(0.0, -3600, 3600, 1.0),
                   "brick_shared_edges": ("BOOLEAN", {"default": True}),
               }.items()},

            **{k: _sec("Remove Shared Edges", v,
                       gate=(k == "remove_shared_edges")) for k, v in {
                   "remove_shared_edges": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Compute Dual", v, gate=(k == "compute_dual"))
               for k, v in {
                   "compute_dual": ("BOOLEAN", {"default": False}),
                   "attributes_to_swap": _names(
                       "attrib", "point", "* ^P",
                       "matched prim attributes become new point attributes, point attributes become new primitive attributes"),
               }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, convex_polygons, max_edges, avoid_slivers,
            avoid_small_angles, triangulate_nonplanar, planar_tolerance,
            brick_polygons, brick_size_x, brick_size_y, brick_size_z,
            brick_offset_x, brick_offset_y, brick_offset_z,
            brick_angle_x, brick_angle_y, brick_angle_z, brick_shared_edges,
            remove_shared_edges, compute_dual, attributes_to_swap):
        return (divide.divide(
            geo, group, convex_polygons, max_edges,
            triangulate_nonplanar, planar_tolerance,
            avoid_slivers, avoid_small_angles,
            brick_polygons,
            (brick_size_x, brick_size_y, brick_size_z),
            (brick_offset_x, brick_offset_y, brick_offset_z),
            (brick_angle_x, brick_angle_y, brick_angle_z),
            brick_shared_edges,
            remove_shared_edges, compute_dual, attributes_to_swap),)


class PCG_Fuse:
    """
    Mirrors Houdini's Fuse SOP. Three sections: Snap decides which points count as the same point and where they snap to,
    Fuse decides whether to really weld the topology, Output handles groups and normals.

    Difference from the old Fuse (PCG) node: the old one quantized to a grid, so points 0.6d apart but on either side of a cell boundary
    could not merge, while points 1.7d apart in the same cell were merged. This one does a real within-radius neighbour search
    (uniform grid hash, no scipy), then takes the transitive closure of the pairs.

    With the second input target wired, points in the group snap to points on target -- the two geometries are not merged
    into one; the second input only supplies "where to snap to". modify_target is the reverse and outputs the modified target.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "geo": (GEO,),
                "group": _group("Points that take part in snapping; empty = all"),
                "position_attribute": _names(
                    "attrib", "point", "P",
                    "which coordinates to judge distance by. Storing a rest copy and fusing by rest is a common usage"),
                "snap_to": (["near_points", "grid", "none"],),
                "using": (["least_point_number", "closest",
                           "greatest_point_number"],),
                "output_positions": (["average", "target", "keep"],),

                **{k: _sec("Snap Distance", v,
                           gate=(k == "use_snap_distance")) for k, v in {
                       "use_snap_distance": ("BOOLEAN", {"default": True}),
                       "snap_distance": _f(0.001, 0.0, 1e5, 0.0001),
                   }.items()},

                **{k: _sec("Grid", v, gate=(k == "use_grid")) for k, v in {
                    "use_grid": ("BOOLEAN", {"default": False}),
                    "grid_x": _f(0.1, 0.0), "grid_y": _f(0.1, 0.0),
                    "grid_z": _f(0.1, 0.0),
                    "grid_off_x": _f(0.0), "grid_off_y": _f(0.0),
                    "grid_off_z": _f(0.0),
                }.items()},

                **{k: _sec("Radius", v, gate=(k == "use_radius")) for k, v in {
                    "use_radius": ("BOOLEAN", {"default": False}),
                    "radius_attribute": _names("attrib", "point", "pscale"),
                }.items()},

                **{k: _sec("Match Attribute", v, gate=(k == "use_match"))
                   for k, v in {
                       "use_match": ("BOOLEAN", {"default": False}),
                       "match_attribute": _names("attrib", "point", "name"),
                       "match_condition": (["equal", "unequal"],),
                       "match_tolerance": _f(0.0, 0.0, 1e5, 0.0001),
                   }.items()},

                **{k: _sec("Target", v, gate=(k == "use_target")) for k, v in {
                    "use_target": ("BOOLEAN", {"default": False}),
                    "target_group": _group("Target points in the second input; empty = all"),
                    "modify_target": ("BOOLEAN", {"default": False}),
                }.items()},

                **{k: _sec("Fuse", v, gate=(k == "fuse_snapped_points"))
                   for k, v in {
                       "fuse_snapped_points": ("BOOLEAN", {"default": True}),
                       "keep_fused_points": ("BOOLEAN", {"default": False}),
                       "remove_repeated": ("BOOLEAN", {"default": True}),
                       "remove_degenerate_unused": ("BOOLEAN", {"default": True}),
                       "remove_all_unused": ("BOOLEAN", {"default": False}),
                   }.items()},

                **{k: _sec("Output", v, gate=(k == "use_output")) for k, v in {
                    "use_output": ("BOOLEAN", {"default": True}),
                    "recompute_normals": ("BOOLEAN", {"default": True}),
                    "snapped_points_group": ("STRING", {"default": ""}),
                    "snapped_to_group": ("STRING", {"default": ""}),
                    "attributes_to_snap": _names(
                        "attrib", "point", "",
                        "these point attributes are averaged along too, e.g. N uv"),
                }.items()},
            },
            "optional": {"target": (GEO,)},
        }
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, position_attribute, snap_to, using,
            output_positions, use_snap_distance, snap_distance,
            use_grid, grid_x, grid_y, grid_z, grid_off_x, grid_off_y,
            grid_off_z, use_radius, radius_attribute,
            use_match, match_attribute, match_condition, match_tolerance,
            use_target, target_group, modify_target,
            fuse_snapped_points, keep_fused_points, remove_repeated,
            remove_degenerate_unused, remove_all_unused,
            use_output, recompute_normals, snapped_points_group,
            snapped_to_group, attributes_to_snap, target=None):
        on = use_output
        return (fusesop.fuse(
            geo, target if use_target else None,
            group, target_group if use_target else "",
            modify_target if use_target else False,
            snap_to, using, use_snap_distance, snap_distance,
            output_positions,
            radius_attribute if use_radius else "",
            match_attribute if use_match else "",
            match_condition, match_tolerance,
            (grid_x, grid_y, grid_z) if use_grid else (0.1, 0.1, 0.1),
            (grid_off_x, grid_off_y, grid_off_z) if use_grid else (0, 0, 0),
            fuse_snapped_points,
            keep_fused_points and fuse_snapped_points,
            remove_repeated and fuse_snapped_points,
            remove_degenerate_unused and fuse_snapped_points,
            remove_all_unused and fuse_snapped_points,
            recompute_normals and on,
            snapped_points_group if on else "",
            snapped_to_group if on else "",
            attributes_to_snap if on else "",
            position_attribute),)


class PCG_Clip:
    """
    Mirrors Houdini's Clip SOP: cuts geometry with a plane.

    Plane = the one through origin + distance*direction with normal direction.
    With keep=both both halves are kept, just split along the plane -- follow with Connectivity or a For-Each
    looping over connected pieces, and that is the most direct "cut, then process each separately".

    Cut points create new points, and **every attribute on a new point is interpolated from both ends** -- position, normal,
    UV, point groups, edge groups, nothing is missed. This interpolation mechanism is a separate layer in geo/clip.py;
    Bricker sits directly on top of it, and Boolean's retriangulation can hook into it later.

    Concave faces are ear-clipped into triangles before cutting (Sutherland-Hodgman produces self-intersecting results on concave polygons),
    so a cut concave face becomes a pile of triangles. To get large faces back, add Divide's Remove Shared Edges downstream.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only cut these faces; empty = all; faces outside the group are kept as is"),
            "keep": (["below", "above", "both"],),
            "dir_x": _f(0.0), "dir_y": _f(1.0), "dir_z": _f(0.0),
            "distance": _f(0.0),

            **{k: _sec("Origin", v, gate=(k == "use_origin")) for k, v in {
                "use_origin": ("BOOLEAN", {"default": False}),
                "origin_x": _f(0.0), "origin_y": _f(0.0), "origin_z": _f(0.0),
            }.items()},

            **{k: _sec("Output Groups", v, gate=(k == "use_out_groups"))
               for k, v in {
                   "use_out_groups": ("BOOLEAN", {"default": False}),
                   "above_group": ("STRING", {"default": "above"}),
                   "below_group": ("STRING", {"default": "below"}),
                   "seam_group": ("STRING", {"default": "clipseam"}),
               }.items()},
        }, "optional": {
            # ── pcg100 addition (default = previous behaviour; see clip in geo/clip.py) ──
            "orient": (list(_clip.ORIENTS),),
            "translate_x": _f(0.0), "translate_y": _f(0.0), "translate_z": _f(0.0),
            "rotate_x": _f(0.0), "rotate_y": _f(0.0), "rotate_z": _f(0.0),
            "snap_tolerance": _f(0.0, 0.0, 1e6, 0.0001),
            "fill": ("BOOLEAN", {"default": False}),
            "split_connectivity": ("BOOLEAN", {"default": False}),
            "clip_attribute": _names("attrib", "point", "P"),
            # These two groups, like the three above, are governed by the Create Groups toggle; empty by default = not created
            "clipped_group": ("STRING", {"default": ""}),
            "fill_group": ("STRING", {"default": ""}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, keep, dir_x, dir_y, dir_z, distance,
            use_origin, origin_x, origin_y, origin_z,
            use_out_groups, above_group, below_group, seam_group,
            orient="direction", translate_x=0.0, translate_y=0.0, translate_z=0.0,
            rotate_x=0.0, rotate_y=0.0, rotate_z=0.0, snap_tolerance=0.0,
            fill=False, split_connectivity=False, clip_attribute="P",
            clipped_group="", fill_group=""):
        on = use_out_groups
        return (_clip.clip(
            geo, group, (dir_x, dir_y, dir_z), distance,
            (origin_x, origin_y, origin_z) if use_origin else (0.0, 0.0, 0.0),
            keep,
            above_group if on else "", below_group if on else "",
            seam_group if on else "",
            orient, (translate_x, translate_y, translate_z),
            (rotate_x, rotate_y, rotate_z), snap_tolerance, fill,
            split_connectivity, clip_attribute,
            clipped_group if on else "", fill_group if on else ""),)


class PCG_Split:
    """
    Mirrors Houdini's Split SOP: splits geometry into two outputs by group.

    The only difference from Blast is that Blast throws away one half while Split gives you both -- in a loop body,
    structures like "do A on the selected, B on the rest, then merge back" save a Blast with it.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Elements that go to inside; empty = everything goes to inside"),
            "cls": (["prim", "point"],),
        }}
    RETURN_TYPES = (GEO, GEO); RETURN_NAMES = ("inside", "outside")
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, cls):
        m = groups.resolve(geo, cls, group)
        cut = ops.delete_prims if cls == "prim" else ops.delete_points
        return (cut(geo, m), cut(geo, ~m))


class PCG_ConvexHull:
    """
    3D convex hull. Mirrors Houdini's Convex Hull SOP.

    More useful than it looks: collision proxies, turning a cloud of scattered points into one solid, the exact answer to "how much room
    does this pile of points take up", and the oriented mode of Bound (PCG).

    The algorithm is quickhull: each round picks the **farthest** outside point as the new vertex (the farthest point is always on the final hull,
    and it removes a big patch of faces at once), deletes the faces visible from it, and connects the horizon to it with a ring of new faces.

    **The visible faces are found by flood fill along adjacency from the current face, not by scanning the whole table.** A visible set from a full scan is not guaranteed
    connected -- floating-point noise makes some nearly coplanar face far away also report "visible", the horizon becomes two loops,
    and the resulting shell is broken. Measured: a 32×24 sphere got cut into 9940 faces with 2442 boundary edges.
    After flood fill: 1408 faces (= 2V−4), 0 boundary edges, and 25 times faster.

    **Tolerance defaults to 1e-6, not 1e-9.** Geometry P is float32; coordinates at unit scale already have an error
    of 6e-8; using 1e-9 as the "outside the face" threshold treats quantization noise as real protrusion,
    and a ring of points that should be coplanar grows a pile of zero-area slivers.

    Merge Coplanar Faces merges coplanar triangles into polygons -- the hull of a cube is 6 quads
    rather than 12 triangles. Collision proxies usually want pure triangles; turn it off then.

    Degenerate input does not raise an error; it **outputs one dimension lower**: coplanar points give a polygon, collinear ones a segment, coincident ones
    a point. Houdini simply gives empty geometry here; one dimension lower is more useful -- collapsing a set of coplanar scattered points into one
    polygon is exactly what you want when drawing plot outlines.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "merge_coplanar_faces": ("BOOLEAN", {"default": True}),
            "tolerance": _f(1e-6, 1e-12, 1.0, 1e-7),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, merge_coplanar_faces, tolerance):
        return (_hul.convex_hull(geo, group, tolerance,
                                 merge_coplanar_faces),)


class PCG_Bound:
    """
    Bounding box / bounding sphere / minimum-volume oriented bounding box. Mirrors Houdini's Bound SOP.

        box       axis-aligned bounding box. Fastest and most common, but absurdly bloated as soon as the object is tilted
        sphere    bounding sphere. Rotation-invariant, the easiest for coarse culling
        oriented  minimum-volume oriented bounding box (OBB). Tight, at the cost of computing a convex hull first

    For a thin rod tilted at 45°, the measured volume of the axis-aligned box is 11 times the OBB -- using it as a collision proxy
    counts a big chunk of surrounding air as solid.

    The OBB does not need to sweep all orientations: O'Rourke's result is that the optimal box **always has a face flush with some face of the hull**
    (the 2D version is more familiar -- "the minimum-area rectangle always has an edge flush with some edge of the hull", which is what
    the rotating calipers in UV Layout use). So only the hull face normals are enumerated, with one more 2D rotating-calipers pass in the plane.
    Only hull vertices take part: the hull of a 50k-point cloud may have just a few dozen vertices.

    The bounding sphere starts with Ritter + tightens by "move 1/k toward the farthest point", and finally a safety pass grows the radius to cover
    all points -- the iteration converges asymptotically, and without the safety pass one point might be missed by floating-point error.

    Outputs detail attributes `bound_center` / `bound_size` / `bound_rot` (3×3 row-major)
    / `bound_volume`. With bound_rot you can straighten the object, or align other things to it.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "mode": (list(_bnd.MODES),),
            "group": _group(),
            "uniform_padding": _f(0.0, -1e6, 1e6, 0.01),
            "padding_x": _sec("Padding", _f(0.0, -1e6, 1e6, 0.01)),
            "padding_y": _sec("Padding", _f(0.0, -1e6, 1e6, 0.01)),
            "padding_z": _sec("Padding", _f(0.0, -1e6, 1e6, 0.01)),
            "divisions_x": _sec("Divisions", _i(2, 2, 1 << 12)),
            "divisions_y": _sec("Divisions", _i(2, 2, 1 << 12)),
            "divisions_z": _sec("Divisions", _i(2, 2, 1 << 12)),
            "sphere_cols": _sec("Sphere", _i(24, 3, 1 << 12)),
            "sphere_rows": _sec("Sphere", _i(16, 2, 1 << 12)),
            "max_normals": _sec("Oriented", _i(256, 1, 1 << 16)),
            "tolerance": _sec("Oriented", _f(1e-6, 1e-12, 1.0, 1e-7)),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, mode, group, uniform_padding, padding_x, padding_y,
            padding_z, divisions_x, divisions_y, divisions_z, sphere_cols,
            sphere_rows, max_normals, tolerance):
        return (_bnd.bound(geo, mode, group,
                           (padding_x, padding_y, padding_z), uniform_padding,
                           (divisions_x, divisions_y, divisions_z),
                           sphere_cols, sphere_rows, tolerance, max_normals),)


class PCG_ConvexDecompose:
    """
    Splits a concave solid into several convex pieces (approximate convex decomposition). Mirrors V-HACD / Houdini's
    Convex Decomposition.

    A convex hull gives "the outermost skin", and for an L shape, a bowl or a chair, what the hull smears over is exactly what
    makes them that shape. Convex collision in physics engines is fast, concave is slow or unsupported, so the industry
    practice is splitting into a pile of convex pieces.

    **Concavity is measured by volume**: `1 − solid volume / hull volume`; it is exactly 0 when convex, and it is
    the relative amount of "how much air gets included by using the hull for this piece". Another common definition is "distance from the most concave point to the hull",
    but a thin spike of negligible volume could then make the whole object count as highly concave, and the algorithm would hack away at that spike.

    **Where to cut: directly minimize the sum of the two sub-pieces' hull volumes.** The scoring function is the very quantity
    we ultimately optimize, with no need to design proxy metrics for symmetry / balance. Candidates are three axes × Resolution−1
    positions; each candidate really cuts and really computes two hulls.

    **The three axes are the OBB's axes, not the world axes.** World axes give almost no good cut for a tilted L shape --
    every cut goes through both legs. Measured on the same U shape rotated at random: OBB axes 3 pieces, world axes 6 pieces.
    It also makes the whole algorithm rotation-covariant (rotate, then decompose: same piece count, total hull volume within 1%).

    **Max Pieces is a global budget, not a depth limit.** Internally a heap ordered by "absolute concave volume" is kept,
    and each time the worst piece is cut -- however many pieces you allow are spent where they matter most, not on "hacking the first leg all the way down".

    After each cut, split by connectivity: a cut across the opening of a U produces a "piece" that is really two separate
    lumps; without splitting, its hull would include the whole air gap in the middle.

    Mode:
        hull    each piece replaced by its own convex hull -- this is what collision proxies want. Total volume ≥ original volume
        exact   keeps the cut solids. Total volume **exactly equals** the original volume

    exact's volume conservation is a handy self-check: if the union is contained in the original and the volumes add up to the original,
    it can only be **no overlaps and no gaps**.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "mode": (list(_cdc.MODES),),
            "max_concavity": _f(0.05, 0.0, 1.0, 0.005),
            "max_pieces": _i(32, 1, 4096),
            "resolution": _sec("Search", _i(8, 2, 64)),
            "split_axes": _sec("Search", (list(_cdc.AXES),)),
            "min_fraction": _sec("Search", _f(0.02, 0.0, 0.5, 0.005)),
            "cap_mode": _sec("Search", (["ngon", "fan", "triangles"],)),
            "tolerance": _sec("Search", _f(1e-5, 1e-9, 1.0, 1e-6)),
            "piece_attribute": _names("attrib", "prim", "piece"),
            "name_attribute": _names("attrib", "prim", "name"),
            "name_prefix": ("STRING", {"default": "convex"}),
            # pcg111, appended (0 = no limit, the old behaviour): vertex budget per hull for engine collision
            "max_hull_points": _i(0, 0, 4096),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, mode, max_concavity, max_pieces, resolution,
            split_axes, min_fraction, cap_mode, tolerance, piece_attribute,
            name_attribute, name_prefix, max_hull_points=0):
        return (_cdc.decompose(geo, mode, max_concavity, max_pieces,
                               resolution, split_axes, min_fraction, cap_mode,
                               tolerance, name_attribute, piece_attribute,
                               name_prefix, max_hull_points),)


class PCG_FractureDetail:
    """
    Adds noise to the **cut faces** of fractured pieces. Fills the gap Voronoi Fracture leaves: the cut faces it produces are perfectly flat,
    obviously fake at a glance.

    The hard part is not the noise, but that the pieces must still fit back together seamlessly and the outer shell's silhouette must not change at all.

    **The displacement must be a pure function of world coordinates, not a push along the normal.** The first instinct is "push a scalar
    noise along the normal", as displacement maps do -- here that is wrong. Pieces A and B share a wall, and at the same position on the wall
    each piece stores its own point, with the same coordinates but **opposite normals**. Pushing the same scalar along the normal sends the two points in opposite
    world directions: either a crack opens or they interpenetrate. Using **vector noise** instead, the displacement depends only on world
    coordinates, the two points get bit-identical displacement, and the wall is still that wall, just bent.

    The corollary is strong: **the sum of all piece volumes is exactly unchanged** (measured: 60 pieces pushed at amplitude 0.1, off by 2e-8).
    The shell does not move, inner walls deform in sync in pairs, and the pieces still tile the original solid with no overlaps or gaps.

    **The falloff must be a pure function too.** The rim (the ring where cut faces meet the original surface) must be pinned, otherwise the silhouette changes.
    The first version wanted graph distance along the surface, which "hugs the geometry" more -- but the graph distance from a point in A to A's rim
    and from its twin in B to B's rim are not necessarily equal (the two pieces' other inner walls are laid out differently, so shortest paths
    route differently), and shared walls still got torn apart. Changed to Euclidean distance to the **global rim point cloud**.

    **Divisions does a linear subdivision first.** A cut face is usually one big n-gon; pushing points directly just
    bends the plane askew and shows no roughness. Linear subdivision does not change the shape, it only cuts the face up. The whole piece is subdivided --
    subdividing only the cut faces would leave T-junction vertices at the border, and the topology would not be closed.

    **Triangulate Interior is on by default.** Once a wall is pushed non-planar, "fan out from corner 0" picks
    different diagonals on the two sides, the surfaces the two faces represent no longer coincide, and a very thin crack opens
    (measured volume-sum difference 5.1e-3). Picking the fan centre by **lexicographic order of vertex coordinates** guarantees both sides pick the same
    vertex. A pure-function displacement is not enough; even the triangulation has to be one.

    Bevelling is not in this node: the cut faces are already a prim group, so plug in PolyBevel (PCG) directly.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _names("group", "prim", "interior"),
            "divisions": _i(2, 0, 6),
            "amount": _f(0.02, 0.0, 1e6, 0.002),
            "frequency": _f(8.0, 0.0, 1e6, 0.1),
            "relative_to_size": ("BOOLEAN", {"default": True}),
            "falloff": _f(0.1, 0.0, 1e6, 0.01),
            "falloff_mode": (list(_fdt.FALLOFFS),),
            "triangulate_interior": ("BOOLEAN", {"default": True}),
            "noise_type": _sec("Noise", (list(_fdt.NOISE_TYPES),)),
            "fractal": _sec("Noise", (list(_fdt.FRACTALS),)),
            "octaves": _sec("Noise", _i(3, 1, 16)),
            "lacunarity": _sec("Noise", _f(2.0, 0.0, 16.0, 0.05)),
            "roughness": _sec("Noise", _f(0.5, 0.0, 1.0, 0.01)),
            "rand_seed": _i(0, 0, 1 << 31),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, divisions, amount, frequency, relative_to_size,
            falloff, falloff_mode, triangulate_interior, noise_type, fractal,
            octaves, lacunarity, roughness, rand_seed):
        return (_fdt.detail(geo, group, divisions, amount, frequency,
                            noise_type, fractal, octaves, lacunarity,
                            roughness, rand_seed, falloff, falloff_mode,
                            relative_to_size, triangulate_interior),)


class PCG_Ends:
    """
    Open / close / unroll / roll curves. Mirrors Houdini's Ends SOP.

    `prim_closed` is a boolean flag deciding whether there is a closing edge between the last point and the first.
    A bunch of downstream nodes (Resample / Carve / Sweep / PolyExpand2D) treat open and closed curves
    completely differently, and the flag coming from upstream is often not the one you want.

    Four ops; the difference is **whether the geometry changes**:

        close    only flips the flag, **one more** closing edge, the shape changes
        open     only flips the flag, **one fewer** edge, the shape changes
        unroll   closed -> open, and the first point is attached again at the end. Same edge count,
                 **the shape does not change at all** -- the only one of the four that "only changes representation"
        roll     the inverse of unroll: open curve with coincident ends -> remove the duplicate point, then close

    `unroll` is the most used: feeding a closed loop straight into Resample, the resampler does not know where to start (a closed curve
    has no start point); after unroll it is an ordinary open curve that looks exactly the same, and you roll it back afterwards.
    `unroll -> roll` is a **bit-exact** topological identity.

    Two-point prims are not closed -- that would give two coincident edges (a zero-area degenerate face) with nan normals,
    zero area, and it **looks the same as before**, so it would get mixed in far downstream before blowing up. Skipped directly, no error.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only process these prims"),
            "op": (list(_end.OPS),),
            "tolerance": _f(0.0, 0.0, 1e6, 0.001),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, op, tolerance):
        return (_end.ends(geo, group, op, tolerance),)


class PCG_Peak:
    """
    Pushes points along point normals. Mirrors Houdini's Peak SOP.

    **"Push d along point normals" is not "offset the surface by d".** A cube's corner normal is (1,1,1)/√3; pushing d along it
    moves that corner only 0.577d along each face's normal. As a result the faces are no longer flat, the offset
    does not match the number you typed, and the cube is no longer a cube. Houdini's Peak behaves the same way.

    **Miter Corners** multiplies the displacement by `1 / (n_point · n_face)` (taking the smallest dot product among adjacent
    faces) -- that is exactly a "miter": the corner is pushed to the **intersection** of its offset adjacent faces. A cube corner
    gets √3, it is still a cube after pushing, and the edge length grows by exactly 2d (measured: edge 2 pushed by 0.5 -> volume exactly 27).

    At nearly tangent folds this factor explodes, so Max Miter caps it -- every place that does mitering
    (bevel, outlining, extrusion) needs this parameter.

    If N exists it is used as is (upstream may already have tuned the cusp angle or perturbed it); otherwise one is computed on the fly
    **but not written back**. Distance Attribute gives each point its own factor, for use with Attribute Fade /
    Attribute Noise.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "distance": _f(0.1, -1e6, 1e6, 0.01),
            "group": _group(),
            "miter_corners": ("BOOLEAN", {"default": False}),
            "max_miter": _f(8.0, 1.0, 1e4, 0.1),
            "distance_attribute": _names("attrib", "point", ""),
            "normal_attribute": _names("attrib", "point", "N"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, distance, group, miter_corners, max_miter,
            distance_attribute, normal_attribute):
        return (_pk.peak(geo, distance, group, miter_corners, max_miter,
                         distance_attribute, normal_attribute),)


class PCG_Mirror:
    """
    Mirrors about a plane. Mirrors Houdini's Mirror SOP. Three things are wrong if not done, and wrong in
    a very inconspicuous way.

    **1. Mirroring flips orientation, so face winding must be reversed.** The reflection matrix has determinant −1. Reflecting only positions
    and copying the winding makes every face normal in the mirrored half point inward -- it renders black, vanishes with backface culling,
    and volume comes out **negative** (measured +4 becomes −4). In a solid preview it is only visible from some angles.

    **2. Vector attributes must be reflected, not copied.** **Direction** quantities like N / v / up / tangent must be
    reflected after mirroring, while Cd / uv are correctly copied. No type system can tell them apart automatically, so a default list is given,
    and it can be extended.

    **3. append mode must fuse on the plane.** Without fusing, the row of points sitting on the plane is duplicated,
    and the seam is a ring of doubled boundary edges (measured 8), the topology is not closed, and every later node that requires closure
    (Scatter in Volume, Convex Decompose, volumes) errors out or computes wrong.

    Before fusing, points **lying on the plane** are projected exactly onto it: floating-point error puts points that should be at x=0
    at ±1e-8, slightly off on both sides; without projection the tolerance would have to be raised enough to drown real features. Snap Tolerance is
    normalized by the longest side of the bounding box.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "mode": (list(_mir.MODES),),
            "origin_x": _f(0.0, -1e6, 1e6, 0.01),
            "origin_y": _f(0.0, -1e6, 1e6, 0.01),
            "origin_z": _f(0.0, -1e6, 1e6, 0.01),
            "normal_x": _f(1.0, -1e6, 1e6, 0.01),
            "normal_y": _f(0.0, -1e6, 1e6, 0.01),
            "normal_z": _f(0.0, -1e6, 1e6, 0.01),
            "snap_tolerance": _f(1e-4, 0.0, 1.0, 1e-5),
            "fuse_result": ("BOOLEAN", {"default": True}),
            "original_group": _names("group", "prim", ""),
            "mirror_group": _names("group", "prim", ""),
            "vector_attributes": ("STRING", {
                "default": " ".join(_mir.VECTOR_ATTRIBS),
                "tooltip": "Three-component direction attributes to reflect when mirroring, space-separated"}),
        }, "optional": {
            # ── pcg100 addition (default = previous behaviour; see mirror in geo/mirror.py) ──
            "group": _group("Only mirror these faces; empty = all"),
            "operation": (list(_mir.OPERATIONS),),
            "orient": (list(_mir.ORIENTS),),
            "translate_x": _f(0.0), "translate_y": _f(0.0), "translate_z": _f(0.0),
            "rotate_x": _f(0.0), "rotate_y": _f(0.0), "rotate_z": _f(0.0),
            "distance": _f(0.0),
            "reverse_normals": ("BOOLEAN", {"default": True}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, mode, origin_x, origin_y, origin_z, normal_x,
            normal_y, normal_z, snap_tolerance, fuse_result, original_group,
            mirror_group, vector_attributes, group="", operation="mirror_all",
            orient="direction", translate_x=0.0, translate_y=0.0, translate_z=0.0,
            rotate_x=0.0, rotate_y=0.0, rotate_z=0.0, distance=0.0,
            reverse_normals=True):
        return (_mir.mirror(geo, mode, (origin_x, origin_y, origin_z),
                            (normal_x, normal_y, normal_z), snap_tolerance,
                            fuse_result, original_group, mirror_group,
                            tuple(str(vector_attributes).split()),
                            group, operation, orient,
                            (translate_x, translate_y, translate_z),
                            (rotate_x, rotate_y, rotate_z), distance,
                            reverse_normals),)


class PCG_ExplodedView:
    """
    Pushes fractured pieces apart for viewing. Mirrors Houdini's Exploded View SOP.

    The outputs of Voronoi Fracture / Voronoi Cluster / Convex Decompose are pieces that fit together
    seamlessly -- in other words they **look as if nothing was cut**. To confirm the cut is right, they have to be pushed apart.

    **Every piece must move rigidly.** The laziest implementation scales the whole geometry by k about the centre; the pieces do
    separate, but each piece is also scaled by k and its volume becomes k³ times -- impressive in a picture, wrong for any measurement.
    Here it is **per-piece translation**, which gives a very clean criterion: every piece's volume is unchanged **piece by piece**.

    **The centroid is area-weighted, not a point average.** A point average is biased by mesh density -- a Voronoi piece's
    cut face is one whole n-gon (few points), while the shell side inherits the original model's subdivision (many points), so the averaged
    "centroid" leans noticeably toward the shell. Face centroids × area weighting does not have this problem, and comes for free.

    Mode: uniform moves every piece the same distance (for inspecting thin-shell layering), proportional moves each in proportion to its distance from the centre
    (for an explosion feel). Shrink also shrinks each piece slightly about **its own centroid**, leaving gaps between cut faces --
    this is an obvious deformation with its own toggle; the default 1.0 leaves it alone.

    Pieces come from a prim attribute (name / piece / cluster, which the upstream nodes all write) or from connected components.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "mode": (list(_exp.MODES),),
            "distance": _f(0.25, -1e6, 1e6, 0.01),
            "shrink": _f(1.0, 0.0, 1.0, 0.01),
            "relative_to_size": ("BOOLEAN", {"default": True}),
            "piece_from": (list(_exp.PIECE_FROM),),
            "piece_attribute": _names("attrib", "prim", "name"),
            "center": (list(_exp.CENTERS),),
            "center_x": _sec("Center Point", _f(0.0, -1e6, 1e6, 0.01)),
            "center_y": _sec("Center Point", _f(0.0, -1e6, 1e6, 0.01)),
            "center_z": _sec("Center Point", _f(0.0, -1e6, 1e6, 0.01)),
            "up_bias": _f(0.0, -1e6, 1e6, 0.01),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, mode, distance, shrink, relative_to_size, piece_from,
            piece_attribute, center, center_x, center_y, center_z, up_bias):
        return (_exp.explode(geo, mode, distance, shrink, piece_from,
                             piece_attribute, center,
                             (center_x, center_y, center_z),
                             relative_to_size, up_bias),)


class PCG_MatchSize:
    """
    Mirrors Houdini's Match Size SOP.

    Its real use is not "changing size" but **establishing a restorable canonical space**: match a model from any source
    to the unit box -> work in canonical space (cut, scatter, compute UVs) -> then send it back with the stashed
    transform. So the Stash / Restore fields matter as much as alignment.

    With the second input wired it aligns to its bounding box; unwired (or justify_with set to target_values)
    it uses Target Position / Size below.

    When restore_attribute has a name and the geometry really has that detail attribute, it **only restores** --
    it reads the stored 4x4, applies its inverse, and ignores all other parameters. Same as Houdini:
    Restore and alignment are two mutually exclusive things.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "geo": (GEO,),
                "justify_with": (["input_if_wired", "target_values"],),
                "target_px": _f(), "target_py": _f(), "target_pz": _f(),
                "target_sx": _f(1.0, 0.0), "target_sy": _f(1.0, 0.0),
                "target_sz": _f(1.0, 0.0),
                "translate": ("BOOLEAN", {"default": True}),
                "justify_x": (["center", "min", "max", "none"],),
                "justify_y": (["center", "min", "max", "none"],),
                "justify_z": (["center", "min", "max", "none"],),

                **{k: _sec("Justify To", v, gate=(k == "use_justify_to"))
                   for k, v in {
                       "use_justify_to": ("BOOLEAN", {"default": False}),
                       "to_x": (["same", "min", "center", "max"],),
                       "to_y": (["same", "min", "center", "max"],),
                       "to_z": (["same", "min", "center", "max"],),
                       "offset_x": _f(), "offset_y": _f(), "offset_z": _f(),
                   }.items()},

                **{k: _sec("Scale to Fit", v, gate=(k == "scale_to_fit"))
                   for k, v in {
                       "scale_to_fit": ("BOOLEAN", {"default": False}),
                       "uniform_scale": ("BOOLEAN", {"default": True}),
                   }.items()},

                **{k: _sec("Bounds Group", v, gate=(k == "use_group_bounds"))
                   for k, v in {
                       "use_group_bounds": ("BOOLEAN", {"default": False}),
                       "group": _group("Only use these elements to compute the bounding box"),
                       "group_type": (["prim", "point"],),
                   }.items()},

                **{k: _sec("Transform Attribute", v, gate=(k == "use_xform"))
                   for k, v in {
                       "use_xform": ("BOOLEAN", {"default": False}),
                       "stash_attribute": ("STRING", {"default": "xform"}),
                       "restore_attribute": ("STRING", {"default": ""}),
                   }.items()},
            },
            "optional": {"target": (GEO,)},
        }
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, justify_with, target_px, target_py, target_pz,
            target_sx, target_sy, target_sz, translate,
            justify_x, justify_y, justify_z,
            use_justify_to, to_x, to_y, to_z, offset_x, offset_y, offset_z,
            scale_to_fit, uniform_scale,
            use_group_bounds, group, group_type,
            use_xform, stash_attribute, restore_attribute, target=None):
        return (matchsize.match_size(
            geo, target,
            group if use_group_bounds else "", group_type, justify_with,
            (target_px, target_py, target_pz),
            (target_sx, target_sy, target_sz),
            use_group_bounds, translate,
            (justify_x, justify_y, justify_z),
            (to_x, to_y, to_z) if use_justify_to else ("same",) * 3,
            (offset_x, offset_y, offset_z) if use_justify_to else (0, 0, 0),
            scale_to_fit, uniform_scale,
            stash_attribute if use_xform else "",
            restore_attribute if use_xform else ""),)



# ============================================================ curves / planar
class PCG_PolyExpand2D:
    """
    Mirrors Houdini's PolyExpand2D: equidistant offsetting of a planar curve network.

    The approach is not "push every edge and be done" -- that makes concave corners cross into small loops and narrow parts flip over whole.
    Here a self-intersecting mitered offset is generated first, then everything that overshot is trimmed off by **distance from midpoint to input ≥ offset**,
    and what remains is exactly the straight-skeleton offset. The criterion only depends on point-to-segment distances;
    there is no event queue, so none of the degenerate event ordering problems that are the nastiest part of straight-skeleton implementations.

    Inside / outside come from the input's own faces: the input is treated as a planar graph (points fused, split at intersections, traversed in angular order);
    bounded faces offset inward give inside, and offsetting the unbounded face inward means expanding outward, giving outside.
    A tree-shaped road network has no bounded face, so there is only outside -- one ring enclosing the whole network.

    The ends of open curves get **square caps** (going another offset along the tangent), not flat caps connecting the two sides directly:
    a flat cap's midpoint sits right on the curve end point at distance 0 and would be trimmed off, breaking the loop. With Omit End Caps on,
    the three segments of the square cap are removed together, and the two remaining lines exactly cover the edges of the original curve.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only offset these faces/curves"),
            "positions_2d": (list(_pex.PLANE_MODES),),
            "plane_origin_x": _f(0.0), "plane_origin_y": _f(0.0),
            "plane_origin_z": _f(0.0),
            "plane_distance": _f(0.0),
            "plane_normal_x": _f(0.0), "plane_normal_y": _f(1.0),
            "plane_normal_z": _f(0.0),
            "output": (list(_pex.OUTPUTS),),
            "offset": _f(0.1, -1e6, 1e6, 0.01),
            "divisions": _i(1, 1, 256),
            "side_determination": (list(_pex.SIDE_MODES),),
            "output_inside": ("BOOLEAN", {"default": True}),
            "output_outside": ("BOOLEAN", {"default": True}),
            "keep_input_geometry": ("BOOLEAN", {"default": False}),
            "split_offset_curves_to_omit_end_caps": ("BOOLEAN",
                                                     {"default": False}),

            **{k: _sec("Local Attributes", v,
                       gate=(k == "create_output_groups")) for k, v in {
                "create_output_groups": ("BOOLEAN", {"default": False}),
                "inside_group": ("STRING", {"default": "inside"}),
                "outside_group": ("STRING", {"default": "outside"}),
            }.items()},
            **{k: _sec("Local Attributes", v) for k, v in {
                "edge_distance_attribute": _names(
                    "attrib", "point", "", "write this ring's offset distance on the output points"),
                "edge_speed_attribute": _names(
                    "attrib", "prim", "", "per-edge offset multiplier (prim or point attribute)"),
                "coincidence_tolerance": _f(0.003, 0.0, 1e3, 0.001),
                "parallelism_tolerance": _f(0.01, 0.0, 1.0, 0.001),
                "on_failure": (list(_pex.FAILURE),),
                "recompute_point_normals": ("BOOLEAN", {"default": True}),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, positions_2d, plane_origin_x, plane_origin_y,
            plane_origin_z, plane_distance, plane_normal_x, plane_normal_y,
            plane_normal_z, output, offset, divisions, side_determination,
            output_inside, output_outside, keep_input_geometry,
            split_offset_curves_to_omit_end_caps, create_output_groups,
            inside_group, outside_group, edge_distance_attribute,
            edge_speed_attribute, coincidence_tolerance,
            parallelism_tolerance, on_failure, recompute_point_normals):
        g = _pex.polyexpand2d(
            geo, group, positions_2d,
            (plane_origin_x, plane_origin_y, plane_origin_z), plane_distance,
            (plane_normal_x, plane_normal_y, plane_normal_z), output,
            offset, divisions, side_determination, output_inside,
            output_outside, keep_input_geometry,
            split_offset_curves_to_omit_end_caps, create_output_groups,
            inside_group, outside_group, edge_distance_attribute,
            edge_speed_attribute, coincidence_tolerance,
            parallelism_tolerance, on_failure)
        # Offset Curves produces curves, which have no normals themselves; only with Offset Surfaces' faces, or
        # when Keep Input Geometry merges back an input with faces, does this option have anything to do (only if the input has N)
        if recompute_point_normals and g.nprims and g.prim_closed.any() \
                and g.has(POINT, "N"):
            g = ops.compute_normals(g, add_to="point")
        return (g,)


class PCG_Refine:
    """
    Mirrors Houdini's Refine: adds / removes points or subdivides at parametric positions on curves.

    Division of labour with Resample: Resample resamples the whole curve and drops all original points; Refine only
    **inserts**, leaving the original points, attributes and numbering untouched -- new points are always appended at the end, so the vertex lists
    of unselected faces need no change at all, and points shared on a mesh are not split apart.

    Spacing decides how u is measured: uniform_domain divides evenly by vertex index, uniform_arc by arc length.
    On curves with uneven point density the two differ a lot.

    The V direction is not done: that field corresponds to the second parametric direction of a parametric surface, and polygon meshes have no global
    (u,v) parameterization. Knot insertion on spline prims is not done either; it raises an error asking you to Convert first.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only process these curves"),
            "mode": (list(_ref.MODES),),
            "use_first_u": ("BOOLEAN", {"default": True}),
            "first_u": _f(0.25, 0.0, 1.0, 0.01),
            "use_second_u": ("BOOLEAN", {"default": False}),
            "second_u": _f(0.75, 0.0, 1.0, 0.01),
            "u_divisions": _i(2, 1, 4096),
            "nurb_count_u": _i(1, 1, 64),
            "spacing": (list(_ref.SPACING),),
            "tolerance": _f(0.01, 0.0, 1e6, 0.001),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, mode, use_first_u, first_u, use_second_u,
            second_u, u_divisions, nurb_count_u, spacing, tolerance):
        return (_ref.refine(geo, group, mode, use_first_u, first_u,
                            use_second_u, second_u, u_divisions, nurb_count_u,
                            spacing, tolerance),)


class PCG_PointJitter:
    """
    Mirrors Houdini's Point Jitter: adds random perturbation to points.

    The random stream is taken by **id attribute** (if a name is given), not by point number -- delete a point upstream, Sort,
    or Fuse two points, and point numbers shift wholesale, so jitter taken by point number would all change.

    The displacement is **uniform within a sphere**, not within a cube: taking [-1,1] on each of the three axes makes the diagonal direction
    1.73 times longer than the axes, and on grid-like input the directionality is visible at a glance. For directionality use Axis Scales.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only jitter these points"),
            "mask": _f(1.0, 0.0, 1.0, 0.01),
            "mask_mode": (list(_pj.MASK_MODES),),
            "mask_attribute": _names("attrib", "point", "", "multiplied onto Mask"),
            "id_attribute": _names(
                "attrib", "point", "", "take the random stream by it; empty = by point number"),
            "scale": _f(1.0, 0.0, 1e6, 0.01),
            "axis_scale_x": _f(1.0), "axis_scale_y": _f(1.0),
            "axis_scale_z": _f(1.0),
            "rand_seed": _i(1, 0, 1 << 31),
            "use_point_scale": ("BOOLEAN", {"default": False}),
            "update_normals": ("BOOLEAN", {"default": True}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, mask, mask_mode, mask_attribute, id_attribute,
            scale, axis_scale_x, axis_scale_y, axis_scale_z, rand_seed,
            use_point_scale, update_normals):
        return (_pj.point_jitter(
            geo, group, mask, mask_mode, mask_attribute, id_attribute, scale,
            (axis_scale_x, axis_scale_y, axis_scale_z), rand_seed,
            use_point_scale, update_normals),)


class PCG_PolyPath:
    """
    Chains polylines whose end points touch into curves as long as possible. **Never creates an edge out of nothing.**

    Why it is needed: Resample / Carve / Sweep / PolyExpand2D all work **per prim**;
    a curve has to be one prim for them to know what "walking along the curve" means. What upstream gives is often
    a pile -- Clip cuts a line into several segments, Convert Line emits a pile of two-point segments by default (a 5x5
    grid gives 40), several Merged branches have coincident end points that are not the same point. Then
    `Resample segments=10` does not give you 10 segments, it gives **every fragment** 10 segments; Sweep is worse,
    sweeping a tube along every fragment, with interpenetration at all the joints.

    **The boundary with Join is "does it create edges out of nothing".** PolyPath only connects end points that already touch;
    the geometric shape does not change at all, only "which points belong to which prim"; Join **forcibly** connects in order, and when end points
    do not coincide it adds a straight segment across. Both needs are real and mutually exclusive, so they are two nodes --
    if mixed into one and switched by a toggle, the user could never be sure whether their graph had edges quietly added.

    **It connects whole prims rather than breaking them into edges and re-walking.** Houdini's PolyPath breaks the input into edges and
    re-chains them, with the consequence that a long polyline that was perfectly fine gets split in two wherever one of its points
    **happens** to be crossed by another line -- the user asked for nothing, and the input comes out more fragmented. Here every input polyline
    is an atomic unit, and only its **two end points** take part in connection, so a long line passing through the middle of others is kept as is.
    The price is that it will not split a badly written polyline for you; that is Dissolve / Blast's job.

    **Junction -- what to do when three or more meet at one end point.** A 5x5 grid wireframe (40 edges),
    measured:

        split        36 (most still two-point). Houdini PolyPath's behaviour, the most conservative
        straightest  7: 6 interior rows/columns + 1 closed outer loop of 16 edges
        any          6, of varying length (3/5/7/9/11/11)

    Road networks want straightest. **Max Angle only applies at junctions** -- where the degree is 2 there is
    no second choice at all, so it always connects, otherwise PolyPath would not be PolyPath (that is how the grid's four corners
    get connected into the outer loop: 90° turns, but there is no other road there).

    **Match Attribute**: two lines whose values of this prim attribute differ may not be connected. Split a road network by road class,
    and main roads will not turn into alleys at junctions.

    **Tolerance does not average.** When two end points are within tolerance but not the same point, the **one that came first**
    is kept. Taking the midpoint would move the end points of both lines, and "PolyPath does not change the geometric shape" would no longer hold --
    and that is exactly its boundary with Join. Deviations within tolerance are numerical noise anyway. If you really want both sides to
    give a little, put a Fuse first; that node is made for this.

    Faces and already closed prims do not take part and **pass through as is** (they are not dropped).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only process these prims"),
            "tolerance": _f(0.0, 0.0, 1e6, 0.001),
            "junction": (list(_jn.JUNCTIONS),),
            "max_angle": _f(60.0, 0.0, 180.0, 1.0),
            "close_loops": ("BOOLEAN", {"default": True}),
            "match_attribute": _names(
                "attrib", "prim", "", "empty = no restriction; if set, only connect where this attribute is equal"),
            "prim_attribs": (list(_jn.PRIM_ATTRIBS),),
            "remove_unused_points": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, tolerance, junction, max_angle, close_loops,
            match_attribute, prim_attribs, remove_unused_points):
        return (_jn.polypath(geo, group, tolerance, junction, max_angle,
                             match_attribute, close_loops, prim_attribs,
                             remove_unused_points),)


class PCG_Join:
    """
    Joins the selected polylines into one, **in order**. When end points do not coincide it adds a straight segment across -- that is its
    only difference from PolyPath, and the reason it exists.

    The order is prim number. The use is "joining several separately made trajectories into one complete path": the end points
    are not supposed to coincide, and those connecting segments are exactly what is wanted.

    **Reverse To Fit (on by default).** Before attaching each line it checks which end is closer to the current tail, and puts that end
    first. Houdini's Join does not do this, and without it, if the upstream prim orientations are slightly messy,
    the result is a zigzag folding back and forth -- this is almost bound to happen on Clip / Boolean output,
    because those operators do not guarantee consistent segment orientation. Turning it off gives a strict "tail of the previous to head of the next".

    **Tolerance here is not a "weld radius" but "how close counts as already connected".** Gaps smaller than it count as
    the same point (no segment added and no zero-length edge left); only larger ones really get a connecting segment.

    **Loop**: connects the last segment back to the start of the first, outputting a closed prim.

    **Partition Attribute**: groups by a prim attribute and joins each group separately. "One trajectory per name" in
    fracture animation is this.

    Prim attributes are taken from the **first** line in the chain (Houdini's Join follows the same rule). Vertex attributes follow
    their corners; when a line is reversed, its uv / width are reversed too -- otherwise the texture flow would flip at
    the joint, and it would be the "shape looks fine" kind of error.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only join these prims"),
            "loop": ("BOOLEAN", {"default": False}),
            "tolerance": _f(0.0, 0.0, 1e6, 0.001),
            "reverse_to_fit": ("BOOLEAN", {"default": True}),
            "partition_attribute": _names(
                "attrib", "prim", "", "empty = join everything into one; if set, group by it"),
            "prim_attribs": (list(_jn.PRIM_ATTRIBS),),
            "remove_unused_points": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, loop, tolerance, reverse_to_fit,
            partition_attribute, prim_attribs, remove_unused_points):
        return (_jn.join(geo, group, loop, tolerance, reverse_to_fit,
                         partition_attribute, prim_attribs,
                         remove_unused_points),)


class PCG_Delete:
    """
    Mirrors Houdini's Delete SOP. Blast deletes by group; this one adds **conditions group specifiers cannot
    express**: delete every Nth, delete what is outside a bounding box, delete faces facing away from a direction.

    The four filters are **intersected**: `group ∩ number ∩ bounding volume ∩ normal ∩ expression`; a filter that is off
    selects everything. Intersection reads naturally -- first circle a patch with group, then delete every 3rd within it;
    union would make "turning on a filter" delete more, so adding a condition would loosen it.

    When no filter is on and group is empty too, it **does nothing**: treating an empty group as "select all" here
    would delete the whole geometry, which hardly seems like what anyone wants.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "entity": (list(_del.ENTITIES),),
            "operation": (list(_del.OPERATIONS),),
            "group": _group(),
            "keep_points": ("BOOLEAN", {
                "default": False,
                "tooltip": "When deleting faces, do not delete their points along with them (for keeping a point cloud to scatter trees on)"}),

            **{k: _sec("Number", v, gate=(k == "use_number")) for k, v in {
                "use_number": ("BOOLEAN", {"default": False}),
                "number_mode": (list(_del.NUMBER_MODES),),
                "number_start": _i(0, 0, 1 << 24),
                "number_end": ("INT", {"default": -1, "min": -1,
                                       "max": 1 << 24,
                                       "tooltip": "-1 = to the end"}),
                "number_step": _i(2, 1, 1 << 16),
            }.items()},

            **{k: _sec("Bounding Volume", v, gate=(k == "use_volume"))
               for k, v in {
                "use_volume": ("BOOLEAN", {"default": False}),
                "volume_type": (list(_del.VOLUME_TYPES),),
                "center_x": _f(0.0), "center_y": _f(0.0), "center_z": _f(0.0),
                "size_x": _f(1.0), "size_y": _f(1.0), "size_z": _f(1.0),
                "radius": _f(1.0, 0.0, 1e6, 0.01),
                "volume_invert": ("BOOLEAN", {"default": False}),
            }.items()},

            **{k: _sec("Normal", v, gate=(k == "use_normal")) for k, v in {
                "use_normal": ("BOOLEAN", {"default": False}),
                "direction_x": _f(0.0), "direction_y": _f(1.0),
                "direction_z": _f(0.0),
                "spread_angle": _f(45.0, 0.0, 180.0, 0.5),
                "normal_attribute": _names("attrib", "prim", ""),
                "normal_invert": ("BOOLEAN", {"default": False}),
            }.items()},

            **{k: _sec("Expression", v, gate=(k == "use_expression"))
               for k, v in {
                "use_expression": ("BOOLEAN", {"default": False}),
                "expression": ("STRING", {
                    "default": "@P.y > 0", "code_hl": True,
                    "tooltip": "Boolean expression, same syntax as group expressions"}),
            }.items()},
        }, "optional": {
            # ── pcg100 addition (default = previous behaviour) ──
            # Number page: Pattern, plus Delete by Range's "Select _ of _"
            "number_pattern": _sec("Number", ("STRING", {
                "default": "!*",
                "tooltip": "Number pattern: 0 5 12 / 0-20 / 0-20:3 / !3-5 / *"})),
            "select_num": _sec("Number", _i(1, 1, 1 << 16)),
            "select_of": _sec("Number", _i(1, 1, 1 << 16)),
            **{k: _sec("Degenerate", v, gate=(k == "use_degenerate"))
               for k, v in {
                "use_degenerate": ("BOOLEAN", {"default": False}),
                "degenerate": ("BOOLEAN", {"default": True}),
                "zero_area": ("BOOLEAN", {"default": False}),
                "open_faces": ("BOOLEAN", {"default": False}),
                "degenerate_tolerance": _f(0.001, 0.0, 1e6, 0.0001),
            }.items()},
            **{k: _sec("Random", v, gate=(k == "use_random")) for k, v in {
                "use_random": ("BOOLEAN", {"default": False}),
                "rand_seed": _i(0, 0, 1 << 30),
                "use_seed_attribute": ("BOOLEAN", {"default": False}),
                "seed_attribute": _names("attrib", "point", "id"),
                "percent": _f(50.0, 0.0, 100.0, 0.1),
            }.items()},
            "delete_unused_groups": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, entity, operation, group, keep_points, use_number,
            number_mode, number_start, number_end, number_step, use_volume,
            volume_type, center_x, center_y, center_z, size_x, size_y, size_z,
            radius, volume_invert, use_normal, direction_x, direction_y,
            direction_z, spread_angle, normal_attribute, normal_invert,
            use_expression, expression,
            number_pattern="!*", select_num=1, select_of=1,
            use_degenerate=False, degenerate=True, zero_area=False,
            open_faces=False, degenerate_tolerance=0.001,
            use_random=False, rand_seed=0, use_seed_attribute=False,
            seed_attribute="id", percent=50.0, delete_unused_groups=False):
        return (_del.delete(
            geo, entity, operation, group,
            use_number, number_mode, number_start, number_end, number_step,
            use_volume, volume_type, (center_x, center_y, center_z),
            (size_x, size_y, size_z), radius, volume_invert,
            use_normal, (direction_x, direction_y, direction_z),
            spread_angle, normal_attribute, normal_invert,
            use_expression, expression, keep_points,
            number_pattern, select_num, select_of,
            use_degenerate, degenerate, zero_area, open_faces,
            degenerate_tolerance,
            use_random, rand_seed, percent,
            seed_attribute if use_seed_attribute else "",
            delete_unused_groups),)


class PCG_Subdivide:
    """
    Mirrors Houdini's Subdivide. Three algorithms:

      * `catmull_clark` -- any number of sides -> one quad per corner; the limit surface is a B-spline.
        The default choice for hard-surface fillets and building high-poly from low-poly
      * `loop` -- triangles only, one into four. Better than CC on triangle meshes (CC cuts a triangle into
        three skewed quads)
      * `linear` -- cuts only, no smoothing. Adds density but **does not change the shape**, for cases that displace by themselves, like
        "subdivide, then add noise to make terrain"

    Boundary matches OpenSubdiv's three modes: `edge_corner` (default, the boundary is a crease curve and
    the four corners stay put), `edge_only` (corners follow the curve and get worn away), `smooth`
    (the boundary is not a crease, and the whole surface shrinks inward).

    Creases: edge groups and auto angle are infinitely sharp; since pcg79 the **fractional** weights of the vertex attribute creaseweight
    are also recognised (written by the Crease node; OpenSubdiv's semi-sharp creases: s ≥ 1 is sharp this round, 0..1 blends, and each round
    subtracts 1). Crease Attribute empty = not read.

    Attributes: point attributes use the same stencil as P (Cd gets smoothed along, which is correct); vertex attributes
    are interpolated linearly (just right for uv); prim attributes are inherited by new faces from their source faces.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only subdivide these faces; empty = all"),
            "algorithm": (list(_sub.ALGORITHMS),),
            "depth": _i(1, 0, 6),
            "boundary": (list(_sub.BOUNDARY),),
            **{k: _sec("Creases", v) for k, v in {
                "crease_group": _names("group", "edge", "",
                                       "edge group: these edges stay sharp"),
                "auto_crease_angle": ("FLOAT", {
                    "default": -1.0, "min": -1.0, "max": 180.0, "step": 1.0,
                    "tooltip": "Edges with a dihedral angle above this many degrees become creases automatically; -1 = off"}),
                "output_crease_group": _names("group", "edge", "",
                                              "write the final crease edges as an edge group"),
                "crease_attribute": _names("attrib", "vertex", "creaseweight",
                                           "fractional crease weights (written by the Crease node); empty = not read"),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, algorithm, depth, boundary, crease_group,
            auto_crease_angle, output_crease_group,
            crease_attribute="creaseweight"):
        return (_sub.subdivide(geo, depth, algorithm, group, crease_group,
                               auto_crease_angle, boundary,
                               output_crease_group, crease_attribute),)


class PCG_Dissolve:
    """
    Mirrors Houdini's Dissolve. Deletes the selected edges and merges the faces on both sides into one.

    It is the same machinery as Divide's Remove Shared Edges, at a **different granularity**: that one works by primitive group
    (all interior edges between the selected faces are merged away), this one by edge group (only the edges you pick get merged).

    When the selected edges form a connected patch, it is merged into one whole piece at once rather than edge by edge -- merging one by one would
    rebuild topology at every step, and the intermediate states might not be valid polygons. Patches that do not form a **single** boundary loop (with holes)
    are left as is rather than forced together: a prim has only one vertex loop and cannot store a face with a hole.

    **Remove Inline Points is on by default**; this is the most overlooked half of Dissolve: after merging,
    the end points of the removed edge usually have only two edges passing through, with three points collinear; keeping them, the face count drops but the vertex count
    does not, and later subdivision / UVs carry these redundant points along. The criterion is an angle rather than "exactly collinear" --
    edges computed in floating point are rarely exactly collinear.

    **Boundary edges** with only one face are skipped (there are no "faces on both sides" to merge); the number skipped is written to the detail
    attribute `dissolve_skipped`.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "edge_group": _names("group", "edge", "",
                                 "edges to delete; empty = do nothing"),
            "remove_inline_points": ("BOOLEAN", {"default": True}),
            "inline_tolerance": _f(0.1, 0.0, 90.0, 0.01),
            "delete_lone_points": ("BOOLEAN", {"default": False}),
            "output_boundary_group": _names("group", "edge", "",
                                            "write the outer rim of the merged large faces as an edge group"),
        }, "optional": {
            # pcg100 addition; first item / default = previous behaviour (see BRIDGE in geo/dissolve.py)
            "operation": (list(_dsv.OPERATIONS),),
            "bridge": (list(_dsv.BRIDGE),),
            "recompute_normals": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, edge_group, remove_inline_points, inline_tolerance,
            delete_lone_points, output_boundary_group, operation="selected",
            bridge="leave", recompute_normals=False):
        return (_dsv.dissolve(geo, edge_group, remove_inline_points,
                              inline_tolerance, delete_lone_points,
                              output_boundary_group, operation, bridge,
                              recompute_normals),)


class PCG_EdgeDivide:
    """
    Mirrors Houdini's Edge Divide. Inserts points on the selected edges and connects the new points to cut the faces.

    **"Inserting points" and "connecting" are two different things.** Inserting points is safe on any face; connecting only has a unique answer when
    "exactly two edges of this face are cut" -- with points on one edge, where should they connect to? With three edges there is no non-arbitrary answer.
    So:

        0 edges cut on the face          left as is
        2 edges cut on the face + Connect   cut into cuts+1 pieces
        otherwise                    only insert points; the face becomes an ngon with more sides

    With three or more Houdini connects in a fan toward the face centre; that is one choice, not the unique answer, and it introduces a new point
    that is on no edge. Not done here; better to let people add a Divide and decide how to cut.

    Cut Positions can take custom parametric positions (`0.2 0.5 0.9`); empty divides evenly by Cuts.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "edge_group": _names("group", "edge", "", "Edges to cut"),
            "cuts": _i(1, 1, 64),
            "cut_positions": ("STRING", {
                "default": "",
                "tooltip": "Custom parametric positions, e.g. 0.25 0.5 0.75; empty = divide evenly by Cuts"}),
            "connect": ("BOOLEAN", {"default": True}),
            "output_edge_group": _names("group", "edge", "",
                                        "newly inserted cut edges"),
            "output_point_group": _names("group", "point", "", "Newly inserted points"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, edge_group, cuts, cut_positions, connect,
            output_edge_group, output_point_group):
        return (_edv.edge_divide(geo, edge_group, cuts, cut_positions,
                                 connect, output_edge_group,
                                 output_point_group),)


class PCG_LoopCut:
    """
    Adds a whole edge loop -- mirrors the loop mode of Houdini's PolySplit (called Loop Cut /
    Insert Edge Loop in other software).

    Starting from the seed edge, it steps into the adjacent **quad**, takes "the opposite edge" (two steps away on the vertex loop),
    and crosses into the next quad -- until it gets back to the start or hits a boundary / non-quad. The collected edges
    are handed to Edge Divide's connect, giving a whole loop.

    **A non-quad ends the loop**, and this is not laziness: a triangle has no "opposite edge", a pentagon has two,
    so the loop is naturally broken there. Blender / Maya behave the same way.

    One seed edge is enough; giving several on the same loop does not cut it twice.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "edge_group": _names("group", "edge", "", "Seed edges: the loop starts walking here"),
            "cuts": _i(1, 1, 64),
            "cut_positions": ("STRING", {
                "default": "",
                "tooltip": "Custom parametric positions; empty = divide evenly by Cuts"}),
            "output_edge_group": _names("group", "edge", "", "Newly inserted edge loop"),
            "output_point_group": _names("group", "point", "", "Newly inserted points"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, edge_group, cuts, cut_positions, output_edge_group,
            output_point_group):
        return (_edv.loop_cut(geo, edge_group, cuts, cut_positions,
                              output_edge_group, output_point_group),)


class PCG_PolyReduce:
    """
    Mirrors Houdini's PolyReduce. Quadric error metric (QEM) edge-collapse reduction -- the Garland-Heckbert
    1997 method, still the foundation of every commercial reducer today.

    Every point carries a 4x4 **quadric** `Q = Σ area·ppᵀ` recording "how far from the original surface". When collapsing an
    edge the Q of both ends are simply added, and the new point's error is `vᵀQv` -- the error accumulates along the way, so the 100th
    collapse knows how far it has already drifted and does not keep gnawing at the same spot. That is exactly why it is so much better
    than "pick the shortest edge every time".

    **Boundary Weight is usually the most important parameter.** Looking only at faces, the area near the mesh rim is flat,
    and QEM gnaws the boundary away without hesitation -- measured: a flat Grid reduced to 5%, with weight 0 the area collapses from
    16 to 0.9 (the whole sheet degenerates into a strip along the edge); with 4 it keeps exactly 16. Crease Weight is another entry to the same
    mechanism: it adds a "virtual wall" to crease edges, so dragging them away costs a huge price.

    The input is triangulated first, and **the output is triangles** (Houdini's Preserve Quads is not done).
    pcg100: Target gains two modes counted by points (Percentage of point count / Output point count);
    Hard Edges (edge group, both end points locked), Soft Points + Weight (adds a "how far from the original position" cost for these points).
    Preserve UVs: for LODs -- only half-edge collapses, points on UV seams and hard edges locked, vertex attributes
    rewritten along with the collapses, so the reduced LOD shares the same textures as the original model.
    This node is the only greedy serial one in the whole set -- reduction fundamentally cannot be computed in one batch; for why and measured speeds
    see the README.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only reduce these faces; empty = all"),
            "target": (list(_prd.TARGETS),),
            "keep_percent": _f(50.0, 0.01, 100.0, 0.5),
            "target_count": _i(1000, 1, 1 << 24),
            "position": (list(_prd.POSITIONS),),

            **{k: _sec("Preserve", v) for k, v in {
                "boundary_weight": _f(4.0, 0.0, 1e6, 0.1),
                "crease_group": _names("group", "edge", "",
                                       "keep these edges as much as possible"),
                "crease_weight": _f(4.0, 0.0, 1e6, 0.1),
                "lock_boundary": ("BOOLEAN", {"default": False}),
                "lock_group": _group("Not a single one of these points may move"),
                "max_normal_flip": _f(90.0, 0.0, 180.0, 1.0),
            }.items()},
            # pcg84 addition at the end: LODs share textures -- UVs / hard-edge normals follow as is (half-edge collapse, locked seams)
            "preserve_uvs": ("BOOLEAN", {"default": False}),
            # pcg100 addition: Houdini's Hard Edges, Soft Points + Weight
            "hard_edges": _names("group", "edge", "", "These edges may not move (both end points locked)"),
            "soft_points": _group("These points stay in place as much as possible, but may move"),
            "soft_weight": _f(1.0, 0.0, 1e9, 0.1),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, target, keep_percent, target_count, position,
            boundary_weight, crease_group, crease_weight, lock_boundary,
            lock_group, max_normal_flip, preserve_uvs=False, hard_edges="",
            soft_points="", soft_weight=1.0):
        return (_prd.reduce_mesh(geo, target, keep_percent, target_count,
                                 position, boundary_weight, crease_group,
                                 crease_weight, lock_boundary, lock_group,
                                 max_normal_flip, group, preserve_uvs,
                                 hard_edges, soft_points, soft_weight),)


class PCG_PolyFill:
    """
    Mirrors Houdini's PolyFill. Fills in boundary loops.

    Clip, Blast and Delete all leave openings, and almost every later step wants closed geometry: volume computation
    needs it closed, booleans need it closed, and Voronoi fragments without their openings filled are just a pile of paper sheets.

    **The direction of a boundary loop determines the direction of the fill face, and it is reversed.** Boundary half-edges follow the winding of the existing faces;
    for the fill face to agree with neighbouring normals it has to be strung the other way. Getting this wrong raises no error and the face count is right, only
    the filled patch's normals point inward -- it renders as a black hole and the volume has the opposite sign. So the tests directly check "the volume after filling equals
    the analytic value".

    Three fill methods: `ngon` caps with one polygon (no new points, first choice for planar holes); `fan` adds a point at the hole centre
    and makes a fan (use it for non-planar holes, where ngon would twist); `triangles` ear clipping (no new points, cuts concave holes correctly too).

    With Max Sides > 0, only holes with at most that many edges are filled -- "patch the small holes, don't seal the model's whole opening".
    With Planar Tolerance >= 0, only holes that are flat enough are filled.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "mode": (list(_pfl.MODES),),
            "max_sides": _i(0, 0, 1 << 16),
            "planar_tolerance": ("FLOAT", {"default": -1.0, "min": -1.0,
                                           "max": 1e6, "step": 0.001,
                                           "tooltip": "-1 = ignore flatness"}),
            "output_group": _names("group", "prim", ""),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, mode, max_sides, planar_tolerance, output_group):
        return (_pfl.fill(geo, mode, max_sides, output_group,
                          planar_tolerance),)


class PCG_Triangulate2D:
    """
    Mirrors Houdini's Triangulate 2D: Delaunay / constrained Delaunay triangulation of a planar point set.

    Division of labour with PolyFill: PolyFill "caps the hole", fan or ear clipping, with ugly triangle shapes;
    this one "triangulates **well**" -- Delaunay maximises the minimum angle over all triangulations,
    the kind of mesh finite elements, terrain and cloth initial meshes all want.

    **Delaunay is not hand-written.** It uses parabolic lifting: lift (x,y) to (x,y,x²+y²);
    the lower convex hull's triangles projected back are exactly Delaunay, and "point inside the circumcircle" and "point below the plane"
    after lifting are **the same determinant**. So it directly reuses the already-tested 3D convex hull piece;
    the result is algebraically exact, not approximate -- measured on 400 points with incircle computed against all points,
    the worst value is exactly 0.

    There are two degeneracies on the lifting path that must be blocked; the first version hit both:

    - **Cocircular points**. Coplanar after lifting <=> the original points are cocircular, and squares, rectangles, rhombi, any
      regular polygon and isosceles trapezoids all have four cocircular points; with exactly 3 points it is guaranteed. The hull can't form a tetrahedron,
      so the most basic use, "fill a square with triangles", returned empty geometry outright.
      Now handled separately: any triangulation of a cocircular point set is Delaunay, so just fan it in angular order.
    - **Hull tolerance**. The hull's default tol=1e-6 is a disaster for Delaunay: nearly cocircular points
      are only 1e-8 from that face, get treated as "on the face" and swallowed, **vanishing from the triangulation without an error**.
      Measured: 400 points in two-scale clusters could lose 169. Now pinned to 1e-12.

    Constraint edges (Constrain = Input Polygons) guarantee the input polygons' edges appear in the output;
    concave outlines only fill correctly because of them -- Delaunay triangulates the **convex hull**, it doesn't know your outline.
    Inside/outside uses **region depth parity** (depth +1 across each constraint edge), so holes and multi-level nesting
    are all correct: 4×4 minus 2×2 gives 12, add a 1×1 island inside and it gives 8.

    Max Circumradius / Max Edge Length are alpha pruning, used to get a **concave hull** from a point cloud:
    Delaunay's outer contour is always the convex hull; only deleting "too large" triangles yields a concave shape.
    Both thresholds treat 0 = no pruning -- if 0 meant "delete everything", the default parameters would output empty geometry.

    **Vertex and primitive attributes are not carried over**: the output triangles are newly built and have no correspondence
    with the input vertices/faces; copying by index would only copy wrong values. Point attributes and point groups are kept as is (no point number changes).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only triangulate these points"),
            "plane": (list(_t2d.PLANE_MODES),),
            "constrain": (list(_t2d.CONSTRAIN_MODES),),
            "region": (list(_t2d.REGION_MODES),),
            "max_circumradius": _f(0.0, 0.0, 1e6, 0.01),
            "max_edge_length": _f(0.0, 0.0, 1e6, 0.01),
            "keep_input_geometry": ("BOOLEAN", {"default": False}),

            **{k: _sec("Plane", v) for k, v in {
                "plane_origin_x": _f(0.0), "plane_origin_y": _f(0.0),
                "plane_origin_z": _f(0.0),
                "plane_normal_x": _f(0.0), "plane_normal_y": _f(1.0),
                "plane_normal_z": _f(0.0),
                "plane_distance": _f(0.0),
            }.items()},
            **{k: _sec("Local Attributes", v) for k, v in {
                "constrain_group": _names(
                    "edgegroup", "edge", "",
                    "With Constrain = Edge Group, take constraint edges from this edge group"),
                "border_group": _names(
                    "edgegroup", "edge", "", "Write the output border edges into this edge group"),
                "constrained_group": _names(
                    "edgegroup", "edge", "", "Write the constraint edges into this edge group"),
                "fuse_tolerance": _f(1e-6, 0.0, 1e3, 1e-6),
                "hull_tolerance": _f(1e-12, 0.0, 1e-3, 1e-12),
                "on_failure": (list(_pex.FAILURE),),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, group, plane, constrain, region, max_circumradius,
            max_edge_length, keep_input_geometry, plane_origin_x,
            plane_origin_y, plane_origin_z, plane_normal_x, plane_normal_y,
            plane_normal_z, plane_distance, constrain_group, border_group,
            constrained_group, fuse_tolerance, hull_tolerance, on_failure):
        return (_t2d.triangulate2d(
            geo, group, plane,
            (plane_origin_x, plane_origin_y, plane_origin_z),
            (plane_normal_x, plane_normal_y, plane_normal_z), plane_distance,
            constrain, constrain_group, region, max_circumradius,
            max_edge_length, fuse_tolerance, hull_tolerance,
            keep_input_geometry, border_group, constrained_group,
            on_failure),)


class PCG_VoronoiFracture:
    """
    Mirrors Houdini's Voronoi Fracture. Cuts geometry into fragments by seed points -- the cornerstone of procedural destruction.

    **It doesn't compute a 3D Voronoi diagram.** That (and its dual, the Delaunay tetrahedralisation) has to seriously
    deal with degeneracies, cospherical points and numerical robustness; it's a sizeable project. But the diagram isn't needed here, only the fragments:
    "closer to i than to j" is one half-space -- the side of the perpendicular bisector plane of i, j facing i. So

        cell i = original geometry ∩ (half-spaces for all j)

    and existing Clip can just cut it one slice at a time. **Rephrasing turned a computational geometry problem into
    a chain of existing operations.**

    Pruning is **exact**, not heuristic: cut by j in order of distance, track R, the farthest distance from i on the current fragment;
    once `d_ij / 2 >= R` that plane can't reach it, and later j are only farther, so stop.
    Measured: cutting a sphere with 200 seeds, each cell uses only 13 planes on average (not 199).

    **Openings are filled after every cut**, and only loops lying on that cut's plane are filled -- so closed inputs give
    watertight pieces (volume measured exactly conserved), while open inputs (e.g. a Grid) stay open after cutting and don't get sealed.
    Filled faces go into Interior Group, so the inner surfaces can get their own material directly.

    All fragments are output merged together, distinguished by the name / piece attributes; feed For-Each Begin's
    piece mode to process them piece by piece.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "points": (GEO,),
            **{k: _sec("Interior", v, gate=(k == "cap")) for k, v in {
                "cap": ("BOOLEAN", {"default": True}),
                "cap_mode": (list(_pfl.MODES),),
                "interior_group": _names("group", "prim", "interior"),
                "cap_tolerance": _f(1e-5, 0.0, 1.0, 1e-6),
            }.items()},
            **{k: _sec("Naming", v) for k, v in {
                "name_attribute": _names("attrib", "prim", "name"),
                "piece_attribute": _names("attrib", "prim", "piece"),
                "name_prefix": ("STRING", {"default": "piece"}),
                "max_pieces": _i(4096, 1, 1 << 16),
            }.items()},
            # pcg100 s9 additions (placed last, old workflow indices unchanged; defaults = old behaviour)
            "group": _group("Only cut these faces; faces outside the group are appended as is"),
            "name_mode": (list(_vor.NAME_MODES),),
            "fracture_namespace": ("STRING", {"default": ""}),
            "compute_interior_normals": ("BOOLEAN", {"default": False}),
            "interior_cusp_angle": _f(40.0, 0.0, 180.0, 1.0),
            "exterior_normals": (list(_vor.EXTERIOR_NORMALS),),
            "exterior_cusp_angle": _f(60.0, 0.0, 180.0, 1.0),
            "cell_point_attribute": ("STRING", {"default": ""}),
            "clip_piece_attribute": ("STRING", {"default": ""}),
            "exterior_group": ("STRING", {"default": ""}),
            "merge_groups": ("BOOLEAN", {"default": True}),
            "copy_cell_attributes": ("STRING", {"default": ""}),
            "copy_to_points": ("BOOLEAN", {"default": True}),
            "copy_to_prims": ("BOOLEAN", {"default": False}),
            "cut_plane_offset": _f(0.0, 0.0),
            "connectivity_partition": (list(_vor.PARTITIONS),),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, points, cap, cap_mode, interior_group, cap_tolerance,
            name_attribute, piece_attribute, name_prefix, max_pieces,
            group="", name_mode="overwrite", fracture_namespace="",
            compute_interior_normals=False, interior_cusp_angle=40.0,
            exterior_normals="preserve", exterior_cusp_angle=60.0,
            cell_point_attribute="", clip_piece_attribute="", exterior_group="",
            merge_groups=True, copy_cell_attributes="", copy_to_points=True,
            copy_to_prims=False, cut_plane_offset=0.0, connectivity_partition="none"):
        opts = dict(group=group, name_mode=name_mode, namespace=fracture_namespace,
                    cell_point_attrib=cell_point_attribute,
                    clip_piece_attrib=clip_piece_attribute, exterior_group=exterior_group,
                    merge_groups=merge_groups, partition=connectivity_partition,
                    plane_offset=cut_plane_offset, interior_normals=compute_interior_normals,
                    interior_cusp=interior_cusp_angle, exterior_normals=exterior_normals,
                    exterior_cusp=exterior_cusp_angle, copy_attribs=copy_cell_attributes,
                    copy_to_points=copy_to_points, copy_to_prims=copy_to_prims)
        return (_vor.fracture(geo, points, cap, cap_mode, interior_group,
                              name_attribute, piece_attribute, name_prefix,
                              cap_tolerance, max_pieces, opts),)


class PCG_VoronoiCluster:
    """
    Glues Voronoi fragments into larger chunks. Mirrors the Cluster of Houdini's Voronoi Fracture.

    Pure Voronoi cuts are **too regular**: every piece is convex and similar in size, like crystals rather than broken bricks. Real
    breakage is "big chunks + small chunks + debris", and big chunks have concave outlines. The approach isn't a different cutting method but
    **cut finer, then glue neighbours back together** -- cut 200 pieces, cluster them into 12 groups, and the glued chunks come out naturally concave
    with polyline borders.

    "Glue back" = fuse points + delete pairs of faces with **exactly the same point set** (those are the internal walls of a cluster, two back to back).
    Fusing is the prerequisite: without it the two faces use two different sets of point numbers and the keys don't match. Measured: 60 pieces into
    6 clusters, face count 681 → 417, still watertight, volume exactly conserved.

    The points on the walls remain (becoming extra vertices on the chunk surfaces); follow with Dissolve (PCG)'s
    Remove Inline Points to clean them up -- that node already does it right, no reinventing.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "mode": (list(_clu.MODES),),
            "cluster_count": _i(8, 1, 1 << 16),
            "piece_attribute": _names("attrib", "prim", "piece"),
            "merge_pieces": ("BOOLEAN", {"default": True}),
            "fuse_tolerance": _f(1e-5, 0.0, 1.0, 1e-6),
            "cluster_attribute": _names("attrib", "prim", "cluster"),
            "name_attribute": _names("attrib", "prim", "name"),
            "name_prefix": ("STRING", {"default": "cluster"}),
            "rand_seed": _i(0, 0, 1 << 31),
        }, "optional": {"points": (GEO,)}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/modify"

    def run(self, geo, mode, cluster_count, piece_attribute, merge_pieces,
            fuse_tolerance, cluster_attribute, name_attribute, name_prefix,
            rand_seed, points=None):
        return (_clu.cluster(geo, mode, cluster_count, points,
                             piece_attribute, name_attribute, name_prefix,
                             cluster_attribute, merge_pieces, fuse_tolerance,
                             rand_seed),)
