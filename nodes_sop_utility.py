"""
Groups, scattering, conversion, loops, UVs, deformers and topology.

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

from .geo import grouppromote as _gpr


class PCG_GroupCreate:
    """
    Mirrors Houdini's Group Create SOP: several filter sections stacked in one node, each with its own toggle.

    base is the starting set (empty = select all); accepts group names / indices / ranges / @expressions.
    The bbox / normal / edges / random sections are each intersected (edges can be switched to union),
    and the result is finally merged with an existing group of the same name according to the merge mode.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "name": ("STRING", {"default": "group1"}),
            "cls": (["point", "prim", "vertex"],),
            "merge": (["replace", "union", "intersect", "subtract"],),
            "base": _group("Starting set; empty = select all"),

            **{k: _sec("Bounding Region", v, gate=(k == "use_bbox"))
               for k, v in {
                   "use_bbox": ("BOOLEAN", {"default": False}),
                   "cx": _f(), "cy": _f(), "cz": _f(),
                   "sx": _f(1.0, 0.0), "sy": _f(1.0, 0.0), "sz": _f(1.0, 0.0),
                   "bbox_partial": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Normals", v, gate=(k == "use_normal"))
               for k, v in {
                   "use_normal": ("BOOLEAN", {"default": False}),
                   "dir_x": _f(0.0), "dir_y": _f(0.0), "dir_z": _f(1.0),
                   "spread": _f(180.0, 0.0, 180.0, 1.0),
                   "both_dirs": ("BOOLEAN", {"default": False}),
               }.items()},

            **{k: _sec("Edges", v, gate=(k == "use_edges"))
               for k, v in {
                   "use_edges": ("BOOLEAN", {"default": False}),
                   # include first = default (this page in Houdini is Include); old workflows
                   # store strings, so reordering does not affect them
                   "edge_combine": (["include", "keep"],),
                   "unshared": ("BOOLEAN", {"default": False}),
                   "min_angle": _f(20.0, 0.0, 180.0, 1.0),
                   "max_angle": _f(180.0, 0.0, 180.0, 1.0),
               }.items()},

            **{k: _sec("Random", v, gate=(k == "use_random"))
               for k, v in {
                   "use_random": ("BOOLEAN", {"default": False}),
                   "rand_seed": _i(0, 0, 1 << 31),
                   "percent": _f(50.0, 0.0, 100.0, 1.0),
               }.items()},
            # pcg85 addition (appended last so old workflows' indices are unchanged): the angle rule's own toggle,
            # selected independently from Unshared and unioned
            "use_angle": _sec("Edges", ("BOOLEAN", {"default": True})),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, name, cls, merge, base,
            use_bbox, cx, cy, cz, sx, sy, sz, bbox_partial,
            use_normal, dir_x, dir_y, dir_z, spread, both_dirs,
            use_edges, edge_combine, unshared, min_angle, max_angle,
            use_random, rand_seed, percent, use_angle=True):
        return (groups.create(
            geo, cls, name.strip() or "group1", base,
            use_bbox, (cx, cy, cz), (sx, sy, sz), bbox_partial,
            use_normal, (dir_x, dir_y, dir_z), spread, both_dirs,
            use_edges, min_angle, max_angle, unshared, edge_combine,
            use_random, rand_seed, percent, merge, use_angle),)


class PCG_GroupEdges:
    """
    Builds edge groups. Mirrors the Edges section of Houdini's Group Create, but outputs a real edge group.

    Edge groups store **point pairs**, not edge indices -- edge indices are derived from topology, and after delete / merge / fuse
    the whole numbering changes, so a group storing indices would silently point at other edges.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "name": ("STRING", {"default": "edges1"}),
            "merge": (["replace", "union", "intersect", "subtract"],),
            "base": _group("Starting edge group; empty = all edges"),

            **{k: _sec("Angle", v, gate=(k == "use_angle")) for k, v in {
                "use_angle": ("BOOLEAN", {"default": True}),
                "min_angle": _f(20.0, 0.0, 180.0, 1.0),
                "max_angle": _f(180.0, 0.0, 180.0, 1.0),
            }.items()},
            **{k: _sec("Length", v, gate=(k == "use_length")) for k, v in {
                "use_length": ("BOOLEAN", {"default": False}),
                "min_length": _f(0.0, 0.0),
                "max_length": _f(1e6, 0.0),
            }.items()},
            **{k: _sec("Boundary", v, gate=(k == "unshared")) for k, v in {
                "unshared": ("BOOLEAN", {"default": False}),
            }.items()},
            **{k: _sec("Random", v, gate=(k == "use_random")) for k, v in {
                "use_random": ("BOOLEAN", {"default": False}),
                "rand_seed": _i(0, 0, 1 << 31),
                "percent": _f(50.0, 0.0, 100.0, 1.0),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, name, merge, base, use_angle, min_angle, max_angle,
            use_length, min_length, max_length, unshared,
            use_random, rand_seed, percent):
        return (groups.create_edges(
            geo, name.strip() or "edges1", base,
            use_angle, min_angle, max_angle, unshared,
            use_length, min_length, max_length,
            use_random, rand_seed, percent, merge),)


class PCG_EdgeGroupPromote:
    """Convert edge groups <-> point groups / primitive groups."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "source": ("STRING", {"default": ""}),
            "target": ("STRING", {"default": ""}),
            "direction": (["edge->point", "edge->prim",
                           "point->edge", "prim->edge"],),
            "interior_only": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, source, target, direction, interior_only):
        g = geo.copy()
        tgt = target.strip() or source.strip() or "promoted"
        if direction == "edge->point":
            g.set_group(POINT, tgt, groups.edges_to_points(
                geo, groups.resolve_edges(geo, source)))
        elif direction == "edge->prim":
            g.set_group(PRIM, tgt, groups.edges_to_prims(
                geo, groups.resolve_edges(geo, source)))
        elif direction == "point->edge":
            g.set_edge_group(tgt, groups.points_to_edges(
                geo, groups.resolve(geo, POINT, source)))
        else:
            g.set_edge_group(tgt, groups.prims_to_edges(
                geo, groups.resolve(geo, PRIM, source), interior_only))
        return (g,)


class PCG_GroupPromote:
    """
    Mirrors Houdini's Group Promote: converts groups between point / prim / edge / vertex.

    Houdini has two combos, Convert From / To; here there is **one** Conversion combo (before pcg100
    only the first two entries existed; workflows store values by token, and splitting into two combos would break old graphs). The rules for each direction are in
    geo/grouppromote.py.

    Two defaults are the opposite of Houdini, to keep old graphs unchanged: Keep Original Group defaults to on (this node
    never deleted the original group before); Include Only Elements Entirely Contained defaults to on (point -> primitive used to
    always be "only when all points are in").
    """
    DIRECTIONS = ("point_to_prim", "prim_to_point",
                  # pcg100 addition; token = <from>_to_<to>
                  "point_to_edge", "point_to_vertex", "prim_to_edge", "prim_to_vertex",
                  "edge_to_point", "edge_to_prim", "edge_to_vertex",
                  "vertex_to_point", "vertex_to_prim", "vertex_to_edge",
                  # Same class to same class only makes sense with Boundary: primitive group -> the ring of faces in the group next to its outline
                  "prim_to_prim")

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "name": ("STRING", {"default": "group1"}),
            "direction": (list(cls.DIRECTIONS),),
            "new_name": ("STRING", {"default": ""}),
        }, "optional": {
            # pcg100 addition, default = previous behaviour
            "keep_original": ("BOOLEAN", {"default": True}),
            "only_full": ("BOOLEAN", {"default": True}),
            "share_edge": ("BOOLEAN", {"default": False}),
            "only_boundary": ("BOOLEAN", {"default": False}),
            "include_unshared": ("BOOLEAN", {"default": True}),
            "include_curve_unshared": ("BOOLEAN", {"default": False}),
            "as_attribute": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, name, direction, new_name, keep_original=True,
            only_full=True, share_edge=False, only_boundary=False,
            include_unshared=True, include_curve_unshared=False,
            as_attribute=False):
        if direction not in self.DIRECTIONS:
            raise ValueError(f"Conversion must be one of {self.DIRECTIONS}")
        src, dst = direction.split("_to_")
        return (_gpr.promote(geo, name, src, dst, new_name, keep_original,
                             only_full, share_edge, only_boundary,
                             include_unshared, include_curve_unshared,
                             as_attribute),)


class PCG_Connectivity:
    """Connected component numbering. Mirrors Houdini's Connectivity SOP."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "cls": (["point", "prim"],),
            "attribute": ("STRING", {"default": "class"}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/topology"

    def run(self, geo, cls, attribute):
        return (topology.connectivity(geo, cls, attribute.strip() or "class"),)


class PCG_GroupDelete:
    """
    Mirrors Houdini's Group Delete.

    Names accept wildcards: `extrude*` matches those starting with extrude, `* ^keep` means everything except keep.
    Leaving a field empty = that class is untouched (with invert, empty does not mean "select all").
    Edge groups are handled as well.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "point": _names("group", "point", hint="e.g. top extrude*"),
            "vertex": _names("group", "vertex"),
            "prim": _names("group", "prim"),
            "edge": _names("group", "edge"),
            "delete_non_selected": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, point, vertex, prim, edge, delete_non_selected):
        return (ops.delete_groups(geo, point, vertex, prim, edge,
                                  delete_non_selected),)


# ============================================================ scatter / copy
class PCG_Scatter:
    """
    Mirrors Houdini's Scatter SOP.

    Triangulation uses Divide's ear clipping, not a fan -- a fan on a concave ngon grows triangles that stick outside
    the shape, so points get scattered outside the face, and this kind of error takes a long stare at the preview to spot.

    Relax really does project back onto the surface: after each push-apart iteration the points are reprojected onto the nearest triangle
    (grid hash for candidates + exact point-triangle closest point), so points can migrate across triangles,
    dense areas can be pushed out, and they do not drift off the surface. The relax radius is estimated from the target density:
    r = sqrt(total area / (N*pi)), i.e. the radius of N non-overlapping disks filling that area.

    Per-Prim Seed gives every face its own random stream -- changing one face does not reshuffle the points on all the others.
    The cost is per-face sampling (a Python loop), but in a procedural flow "change one spot, the rest stays put" is worth it.
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only scatter on these faces; empty = all"),
            "force_total_count": ("BOOLEAN", {"default": True}),
            "count": _i(1000, 0, 1 << 22),
            "density_scale": _f(10.0, 0.0, 1e6, 0.1),
            "rand_seed": _i(0, 0, 1 << 31),
            "randomize_order": ("BOOLEAN", {"default": True}),

            **{k: _sec("Density Attributes", v, gate=(k == "use_density"))
               for k, v in {
                   "use_density": ("BOOLEAN", {"default": False}),
                   "density_attribute": _names("attrib", "point", "density"),
                   "area_attribute": _names("attrib", "prim", "",
                                            "used in place of the prim's geometric area"),
               }.items()},

            **{k: _sec("Max Point Limit", v, gate=(k == "use_max_points"))
               for k, v in {
                   "use_max_points": ("BOOLEAN", {"default": True}),
                   "max_points": _i(1000000, 0, 1 << 24),
               }.items()},

            **{k: _sec("Per-Prim Seed", v, gate=(k == "use_prim_seed"))
               for k, v in {
                   "use_prim_seed": ("BOOLEAN", {"default": False}),
                   "prim_seed_attribute": _names("attrib", "prim", "name"),
               }.items()},

            **{k: _sec("Relax", v, gate=(k == "use_relax")) for k, v in {
                "use_relax": ("BOOLEAN", {"default": False}),
                "relax_iterations": _i(10, 0, 200),
                "scale_radii_by": _f(1.0, 0.0, 100.0, 0.01),
                "use_max_relax_radius": ("BOOLEAN", {"default": True}),
                "max_relax_radius": _f(10.0, 0.0),
                "use_geometric_normals": ("BOOLEAN", {"default": False}),
            }.items()},

            **{k: _sec("Output Attributes", v, gate=(k == "use_out_attribs"))
               for k, v in {
                   "use_out_attribs": ("BOOLEAN", {"default": True}),
                   "normal_attribute": ("STRING", {"default": "N"}),
                   "sourceprim_attribute": ("STRING", {"default": "sourceprim"}),
                   "uv_attribute": ("STRING", {"default": "sourceprimuv"}),
                   "interpolate_attributes": ("BOOLEAN", {"default": True}),
               }.items()},

            # ── pcg100 addition (Houdini Scatter 2.0's Generate / output attributes / Attributes page)
            "generate": (list(_scat.GENERATES),),
            "count_per_prim_attribute": ("STRING", {
                "default": "1", "tooltip": "An integer, or the name of an integer prim attribute (Count per Primitive)"}),
            "texture_uv_attribute": _names("attrib", "vertex", "uv",
                                           "uv used by Density Texture / In Texture Space"),
            "use_out_density": ("BOOLEAN", {"default": False}),
            "out_density_name": ("STRING", {"default": "density"}),
            "use_out_radius": ("BOOLEAN", {"default": False}),
            "out_radius_name": ("STRING", {"default": "pscale"}),
            "use_out_id": ("BOOLEAN", {"default": False}),
            "out_id_name": ("STRING", {"default": "id"}),
            "out_texture_space": ("BOOLEAN", {"default": False}),
            "point_attributes": _names("attrib", "point", "*"),
            "vertex_attributes": _names("attrib", "vertex", "*"),
            "primitive_attributes": _names("attrib", "prim", ""),
            "detail_attributes": _names("attrib", "detail", ""),
            "detail_as_detail": _names("attrib", "detail", ""),
        }, "optional": {
            "density_texture": (COP,),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("points",)
    FUNCTION = "run"; CATEGORY = CAT + "/scatter"

    def run(self, geo, group, force_total_count, count, density_scale,
            rand_seed, randomize_order,
            use_density, density_attribute, area_attribute,
            use_max_points, max_points,
            use_prim_seed, prim_seed_attribute,
            use_relax, relax_iterations, scale_radii_by,
            use_max_relax_radius, max_relax_radius, use_geometric_normals,
            use_out_attribs, normal_attribute, sourceprim_attribute,
            uv_attribute, interpolate_attributes,
            generate="by_density", count_per_prim_attribute="1",
            texture_uv_attribute="uv",
            use_out_density=False, out_density_name="density",
            use_out_radius=False, out_radius_name="pscale",
            use_out_id=False, out_id_name="id", out_texture_space=False,
            point_attributes="*", vertex_attributes="*",
            primitive_attributes="", detail_attributes="",
            detail_as_detail="", density_texture=None):
        on = use_out_attribs
        return (_scat.scatter(
            geo, group, force_total_count, count, density_scale,
            density_attribute if use_density else "",
            area_attribute if use_density else "",
            use_max_points, max_points,
            rand_seed, prim_seed_attribute if use_prim_seed else "",
            randomize_order,
            relax_iterations if use_relax else 0,
            use_geometric_normals,
            scale_radii_by, use_max_relax_radius, max_relax_radius,
            normal_attribute if on else "",
            sourceprim_attribute if on else "",
            uv_attribute if on else "",
            interpolate_attributes and on,
            # Interpolation of vertex attributes has never been controlled by the Interpolate toggle (old behaviour, kept);
            # to turn it off you can now clear Vertex Attributes
            generate=generate, count_per_prim=count_per_prim_attribute,
            density_texture=density_texture,
            texture_uv_attrib=texture_uv_attribute,
            out_density=out_density_name if use_out_density else "",
            out_radius=out_radius_name if use_out_radius else "",
            out_id=out_id_name if use_out_id else "",
            out_texture_space=out_texture_space,
            point_attribs=point_attributes, vertex_attribs=vertex_attributes,
            prim_attribs=primitive_attributes,
            detail_attribs=detail_attributes,
            detail_as_detail=detail_as_detail),)


class PCG_CopyToPoints:
    """
    Mirrors Houdini's Copy to Points.

    Transforms follow Houdini's instance attributes convention exactly: on target points
    orient / N+up / rot / scale / pscale / pivot / trans / transform are all recognised,
    composed in the order P + trans + orient·(rot·(scale·(p - pivot))). The N output by scatter nodes
    and randomized pscale work as soon as they are wired in.

    With name (or variant) in Piece Attribute, the source is split into pieces by this attribute, and target points pick pieces by the attribute
    of the same name -- five kinds of trees scattered in one go, without five branches each with its own Copy.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "source": (GEO,), "points": (GEO,),
            "source_group": _group("Primitive group on the source (point group for a point cloud)"),
            "target_group": _group("**Point** group on the target"),
            "transform_using_orientations": ("BOOLEAN", {"default": True}),
            "up_x": _f(0.0), "up_y": _f(1.0), "up_z": _f(0.0),
            "piece_attribute": _names(
                "attrib", "prim", "", "Distribute by piece. Both the source and the target points need this attribute"),

            **{k: _sec("Attributes", v) for k, v in {
                "target_point_attributes": _names(
                    "attrib", "point", "*", "Which target point attributes are passed to the copies' points"),
                "target_prim_attributes": _names(
                    "attrib", "point", "", "Which target point attributes are passed to the copies' primitives"),
                "multiply_attributes": _names(
                    "attrib", "point", "", "These names are multiplied instead of overwritten"),
                "rotate_attributes": _names(
                    "attrib", "point", "N v up", "Direction-like attributes that rotate along"),
            }.items()},
            # pcg121: one packed primitive per copy (drawn as GPU instances; Unpack gives the same geometry as off)
            "pack_and_instance": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/scatter"

    def run(self, source, points, source_group, target_group,
            transform_using_orientations, up_x, up_y, up_z, piece_attribute,
            target_point_attributes, target_prim_attributes,
            multiply_attributes, rotate_attributes, pack_and_instance=False):
        from .geo import packed as _pk
        if _pk.is_packed(source):
            source = _pk.unpack(source)[0]
        if _pk.is_packed(points):          # packed targets: their points are the targets (Houdini does the same)
            points = ops.delete_prims(points, np.zeros(points.nprims, bool), keep_points=True)
        return (_cpt.copy_to_points(
            source, points, source_group, target_group,
            transform_using_orientations, (up_x, up_y, up_z),
            piece_attribute, target_point_attributes, target_prim_attributes,
            multiply_attributes, rotate_attributes, pack=bool(pack_and_instance)),)


class PCG_ImportMesh:
    """
    Reads a mesh / point cloud file. OBJ / PLY / STL / GLB (gltf), **pure python,
    zero dependencies**.

    This is the biggest piece in the AI -> procedural direction: the image-to-3D generation of models
    (Hunyuan3D / Trellis / TripoSR and the like) spits out "**right shape, rotten topology**" --
    triangle soup, duplicate points, no UVs, runaway face counts. And this plugin is itself the toolset for fixing topology:

        Import Mesh -> Fuse -> Facet (recompute normals) -> PolyReduce -> UV AutoSeams
        → UV Flatten → UV Layout → Export Mesh

    **No triangulation** on the way in: OBJ ngons are kept as is (PolyReduce's quad preservation and
    Dissolve's coplanar merging both need the original face structure).

    ━━ Some parameters are not decoration; getting them wrong fails **silently**
    · **weld=auto welds points for STL.** STL is triangle soup: every triangle carries its own three points,
      shared with nothing. Without welding there are three times the points and zero connectivity, so Subdivide /
      PolyReduce / Connectivity / Normal's cusp all quietly stop working --
      no error, just "why are there still cracks after subdividing". The tolerance is **relative to the bounding box**.
    · **up_axis is not guessed.** The glTF spec is Y-up (same as the viewport); OBJ / PLY / STL
      have no convention, and Blender exports are often Z-up. It is an explicit parameter rather than a heuristic:
      guessing right nine times and wrong the tenth is worse than choosing yourself every time.
    · **format=auto looks at magic numbers, not extensions** (renamed extensions are common in AI pipelines).
      Binary STL is detected by the length criterion `84 + 50×triangle count` -- its header often
      literally says "solid", and judging by the start would read it as ascii and produce an empty mesh.

    ━━ uv lands on vertex
    OBJ's `vt` is a **per-corner** index (the same point can have different uvs on different faces; that is the definition
    of a seam); writing it to point would silently erase seams. glTF's per-point uv is also expanded to vertex --
    the default class of every UV node in this package is VERTEX, and mixing them would make it "invisible" downstream.

    ━━ 3DGS .ply files can be read directly
    A PLY without faces is a point cloud; every property goes into point attributes as is (`opacity` /
    `scale_*` / `rot_*` / `f_dc_*` are all there). With `splat_color` on, the spherical-harmonics degree-0
    coefficients are converted to `Cd` (`C = 0.282095 × f_dc + 0.5`), so dragging it into the viewport gives
    a coloured point cloud.

    ━━ mesh port
    In-memory meshes (`MESH` type) from other 3D plugins plug in here, **duck-typed**:
    it recognises `.vertices/.faces`, `{"vertices":..,"faces":..}`, and lists of those;
    torch tensors are converted to numpy automatically. When it is wired, filename is ignored.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "filename": ("STRING", {"default": "mesh.glb"}),
            "format": (list(_mio.FORMATS),),
            "weld": (list(_mio.WELD_MODES),),
            "weld_rel": _f(_mio.WELD_REL, 0.0, 0.1, 1e-6),
            "up_axis": (list(_mio.UP_AXES),),
            "scale": _f(1.0, -1e6, 1e6, 0.01),
            "flip_winding": ("BOOLEAN", {"default": False}),
            "merge_parts": ("BOOLEAN", {"default": True}),
            "splat_color": ("BOOLEAN", {"default": True}),
            "keep_extra_attribs": ("BOOLEAN", {"default": True}),
        }, "optional": {"mesh": ("MESH",)}}
    RETURN_TYPES = (GEO, "INT", "INT", "STRING")
    RETURN_NAMES = ("geo", "points", "prims", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/convert"

    @classmethod
    def IS_CHANGED(cls, filename="", **kw):
        """
        **When the file contents change it must recompute.** ComfyUI's cache is keyed by input hashes, and the file name
        does not change -- so after "the AI regenerated mesh.glb" this node would serve the previous geometry
        without any error. mtime + size serve as the fingerprint (far cheaper than hashing the whole file, and
        sufficient: the generation flow rewrites the file every time).

        When the file cannot be read, return the file name itself, **do not raise** -- IS_CHANGED is called before
        execution, and raising here would keep the whole graph from even being queued, with an odd error location.
        """
        try:
            st = os.stat(_mio.resolve(filename))
            return f"{st.st_mtime_ns}:{st.st_size}"
        except Exception:
            return str(filename)

    def run(self, filename, format, weld, weld_rel, up_axis, scale,
            flip_winding, merge_parts, splat_color, keep_extra_attribs,
            mesh=None):
        if mesh is not None:
            g = _mio.from_object(mesh, weld=("on" if weld == "on" else "off"),
                                 weld_rel=weld_rel, up_axis=up_axis,
                                 scale=scale, flip_winding=flip_winding)
            info = f"MESH port  points {g.npoints}  prims {g.nprims}"
        else:
            g, info = _mio.load(
                _mio.resolve(filename), fmt=format, weld=weld,
                weld_rel=weld_rel, up_axis=up_axis, scale=scale,
                flip_winding=flip_winding, merge=merge_parts,
                splat_color=splat_color, keep_extra=keep_extra_attribs)
        return (g, g.npoints, g.nprims, info)


class PCG_Deform:
    """
    Twist / Bend / Taper / Squash / Shear. Mirrors Houdini's Twist SOP.

    A pure per-point position function that touches neither topology nor attributes, so it can be chained freely.

    **Outside the capture range it extends rigidly rather than clamping t.** Each point first gets a normalized parameter t
    along the main axis, and the deformation amount follows t. Outside the range (t<0 or t>1) is the easiest place to get wrong: a plain `clip(t,0,1)` is right for
    twist / taper / shear (those deformations only rotate or scale each slice around the axis; the axial
    coordinate is not involved), but **wrong for bend** -- the axial coordinate gets clamped too, and the part outside the range
    collapses onto the end face, looking like a squashed layer. Here the excess length is **carried out rigidly**
    along the end tangent, so that part stays straight and keeps its length.

    **Bend is stable at tiny angles too.** Radius R = L/θ; as θ->0, R becomes astronomical, and the textbook
    form `R − R·cos φ` subtracts two huge numbers -- catastrophic cancellation. At θ=1e-6° its relative
    error is **15%** (symptom: the model starts to jitter when the angle is set very small). Here it is rewritten in sinc form;
    from θ = 180° down to 1e-6° the precision stays at float32 storage precision throughout, and **θ=0 is a bit-exact
    identity**, with no special case needed.

    **Squash conserves volume**: within the range, axial is multiplied by Amount and lateral always by 1/√Amount (lateral deliberately
    does not ramp with t -- a ramped version measured 26%~47% volume difference). Measured relative volume change ≤ 3.7e-08.

    **Normals are fixed with a finite-difference Jacobian** (`J⁻ᵀ n`), not recomputed: curves and point clouds can be fixed too,
    hard edges are not smoothed away, and it is the only correct way under anisotropic deformation -- for the same taper, `J·n`
    is off by 9.9°, a "looks right" kind of wrong. Measured difference from recomputed normals: twist 0.0022°,
    taper 0.0000°, bend 0.1489°.

    Up decides the **secondary direction** (which way bend curls, which way shear pushes); when parallel to Axis another one is picked automatically,
    so it never gives nan. Identity parameters (Angle=0 / Amount=1 / Shear=0) are **bit-exact** identities.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "op": (list(_dfm.OPS),),
            "group": _group("Only deform these points"),
            "axis": (list(_dfm.AXES),),
            "angle": _f(45.0, -36000.0, 36000.0, 1.0),
            "amount": _f(0.5, 0.0001, 1e4, 0.01),
            "shear_b": _f(0.0, -1e4, 1e4, 0.05),
            "shear_c": _f(0.0, -1e4, 1e4, 0.05),
            "normals": (list(_dfm.NORMAL_MODES),),
            "up_x": _sec("Up", _f(0.0)),
            "up_y": _sec("Up", _f(1.0)),
            "up_z": _sec("Up", _f(0.0)),
            "use_range": _sec("Capture", ("BOOLEAN", {"default": False}),
                              gate=True),
            "range_start": _sec("Capture", _f(0.0, -1e6, 1e6, 0.1)),
            "range_end": _sec("Capture", _f(1.0, -1e6, 1e6, 0.1)),
            # pcg100: Houdini's Pivot (default origin = old behaviour)
            "pivot_x": _f(0.0), "pivot_y": _f(0.0), "pivot_z": _f(0.0),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/deform"

    def run(self, geo, op, group, axis, angle, amount, shear_b, shear_c,
            normals, up_x, up_y, up_z, use_range, range_start, range_end,
            pivot_x=0.0, pivot_y=0.0, pivot_z=0.0):
        return (_dfm.deform(geo, op, group, axis, angle, amount,
                            shear_b, shear_c, (up_x, up_y, up_z),
                            use_range, range_start, range_end, normals,
                            (pivot_x, pivot_y, pivot_z)),)


class PCG_SoftTransform:
    """
    A transform with falloff -- Houdini's soft-selection drag, turned into a reproducible node.

    Group is the "handle": weight 1 inside the group, falling off with distance to 0 at Radius.

    **It interpolates the parameters, not the result.** The easiest form `P' = lerp(P, M·P, w)` is wrong for rotation:
    linearly interpolating the positions before and after rotation puts the point on the **chord**, closer to the rotation centre --
    the radius gets eaten, worst on the ring at weight 0.5. Here every point computes its own matrix on the spot from `angle × w`, `translate × w`,
    `scale lerp(1, s, w)`, so the rotation radius is preserved exactly (measured max relative change
    4.8e-08; in the same example the lerp form **shrank the radius by 29.3%** around w≈0.5).

    **Metric**: `euclidean` is straight-line distance and also works on point clouds, but it **leaks across gaps** (the piece on the other
    side of a gap gets dragged too); `distance` / `steps` walk along edges and only spread over the connected part,
    which is more correct geometrically but needs topology.

    Pivot defaults to the centroid of the handle group (the intuition of dragging by hand). With a name in Falloff Attribute the
    weight is also written as a point attribute, so downstream can keep using it.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Handle: these points have weight 1; empty = all points"),
            "tx": _f(), "ty": _f(), "tz": _f(),
            "rx": _f(0, -3600, 3600, 1.0), "ry": _f(0, -3600, 3600, 1.0),
            "rz": _f(0, -3600, 3600, 1.0),
            "sx": _f(1.0), "sy": _f(1.0), "sz": _f(1.0),
            "radius": _f(1.0, 0.0, 1e6, 0.05),
            "metric": (list(_dfm.METRICS),),
            "falloff_ramp": ("STRING", {"default": "0:0  1:1"}),
            "ramp_mode": (list(_rmp.MODES),),
            "normals": (list(_dfm.SOFT_NORMAL_MODES),),
            "use_group_center": _sec("Pivot",
                                     ("BOOLEAN", {"default": True}),
                                     gate=True),
            "pivot_x": _sec("Pivot", _f(0.0)),
            "pivot_y": _sec("Pivot", _f(0.0)),
            "pivot_z": _sec("Pivot", _f(0.0)),
            "falloff_attribute": ("STRING", {"default": ""}),
            # pcg100: added against the Soft Transform docs (default = old behaviour: SRT, Rx Ry Rz, no shear)
            "xform_order": (list(ops.XFORM_ORDERS),),
            "rotate_order": (list(ops.ROTATE_ORDERS),),
            "shear_xy": _f(), "shear_xz": _f(), "shear_yz": _f(),
            "prx": _f(0, -3600, 3600, 1.0), "pry": _f(0, -3600, 3600, 1.0),
            "prz": _f(0, -3600, 3600, 1.0),
            "soft_type": (list(_dfm.SOFT_TYPES),),
            "tangent_far": _f(0.0, -89.0, 89.0, 1.0),
            "tangent_near": _f(0.0, -89.0, 89.0, 1.0),
            "kernel": (list(_dfm.KERNELS),),
            "distance_attribute": ("STRING", {"default": "dist"}),
            "apply_rolloff": ("BOOLEAN", {"default": True}),
            "preserve_normal_length": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/deform"

    def run(self, geo, group, tx, ty, tz, rx, ry, rz, sx, sy, sz,
            radius, metric, falloff_ramp, ramp_mode, normals,
            use_group_center, pivot_x, pivot_y, pivot_z, falloff_attribute,
            xform_order="srt", rotate_order="xyz", shear_xy=0.0, shear_xz=0.0, shear_yz=0.0,
            prx=0.0, pry=0.0, prz=0.0, soft_type="ramp", tangent_far=0.0, tangent_near=0.0,
            kernel="links", distance_attribute="dist", apply_rolloff=True,
            preserve_normal_length=False):
        return (_dfm.soft_transform(
            geo, group, (tx, ty, tz), (rx, ry, rz), (sx, sy, sz),
            (pivot_x, pivot_y, pivot_z), use_group_center, radius, metric,
            falloff_ramp, ramp_mode, normals, falloff_attribute,
            xform_order, rotate_order, (shear_xy, shear_xz, shear_yz), (prx, pry, prz),
            soft_type, (tangent_far, tangent_near), kernel, distance_attribute,
            apply_rolloff, preserve_normal_length),)


class PCG_Spherify:
    """
    Pushes the selected points onto a sphere: `P' = lerp(P, C + normalize(P−C)·R, Amount)`.

    Radius left at 0 = the **mean** distance from the selected points to the centre. Spherifying should not scale as a side effect,
    and the mean radius changes volume the least. The centre defaults to the centroid of the selected points.

    Amount=0 is a **bit-exact** identity; at Amount=1 all points land exactly on the sphere (measured radius
    standard deviation 3.0e-08). Its real use is together with Group: spherify just one patch, and with a soft-selection
    weight it becomes a "local bulge".
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "amount": _f(1.0, -10.0, 10.0, 0.01),
            "radius": _f(0.0, 0.0, 1e6, 0.05),
            "normals": (list(_dfm.NORMAL_MODES),),
            "use_center": _sec("Center", ("BOOLEAN", {"default": False}),
                               gate=True),
            "center_x": _sec("Center", _f(0.0)),
            "center_y": _sec("Center", _f(0.0)),
            "center_z": _sec("Center", _f(0.0)),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/deform"

    def run(self, geo, group, amount, radius, normals, use_center,
            center_x, center_y, center_z):
        return (_dfm.spherify(geo, group, amount, radius,
                              (center_x, center_y, center_z), use_center,
                              normals),)


class PCG_DisplaceFromMap:
    """
    Samples a scalar by uv and pushes points along normals. The standard use of heightmaps / displacement maps.

    midpoint is the value that "does not move": displacement = (sampled value − midpoint) × amount. For a heightmap whose lowest point is 0,
    use 0; for a displacement map where "0.5 is flat", use 0.5.

    **The normals are stale after pushing** -- this node does not recompute N (that needs the new adjacency, which is
    Facet's job). For correct shading / further displacement, add a Facet downstream to recompute normals.

    Same as Attribute from Map: values are used here, so remember to turn on srgb_to_linear.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cop": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "channel": _i(0, 0, 63),
            "amount": _f(0.1, -1e6, 1e6, 0.01),
            "midpoint": _f(0.0, -1e6, 1e6, 0.01),
            "decode": (list(_fmp.DECODES),),
            "direction": (["normal", "vector"],),
            "dir_x": _sec("Direction", _f(0.0, -1e6, 1e6, 0.1)),
            "dir_y": _sec("Direction", _f(1.0, -1e6, 1e6, 0.1)),
            "dir_z": _sec("Direction", _f(0.0, -1e6, 1e6, 0.1)),
            "normal_attrib": _sec("Direction",
                                  _names("attrib", "point", "N")),
            "filter": (list(_fmp.FILTERS),),
            "border": (list(_fmp.BORDERS),),
            "uv_attrib": _sec("UV", _names("attrib", "vertex", "uv")),
            "uv_from": _sec("UV", (list(_fmp.UV_SOURCES),)),
            "uv_scale_u": _sec("UV", _f(1.0, -1e4, 1e4, 0.1)),
            "uv_scale_v": _sec("UV", _f(1.0, -1e4, 1e4, 0.1)),
            "uv_offset_u": _sec("UV", _f(0.0, -1e4, 1e4, 0.01)),
            "uv_offset_v": _sec("UV", _f(0.0, -1e4, 1e4, 0.01)),
            "group": _group(),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/deform"

    def run(self, geo, cop, layer, **kw):
        return (_fmp.displace_from_map(geo, cop, layer=layer, **kw),)


class PCG_ScatterFromMap:
    """
    Scatters points using an image as a density field. "Plant grass / place rocks by an AI-made mask" is this node.

    ━━ Why not Attribute from Map -> Scatter's Density Attribute
    Both nodes for that route exist and it can be built in one line, but the density precision is capped by the **mesh resolution**:
    Scatter's density attribute averages the three vertices of a triangle, so a 2×2 grid facing a 1024²
    mask leaves only 4 numbers for the whole image.

    This uses **rejection sampling**: first scatter oversample times the points uniformly, each point looks up the image at **its own uv**,
    and is kept with probability density/max. Density precision is limited only by the image resolution, regardless of how fine
    the mesh is. The cost is an inexact point count -- hence several rounds, scattering more at the previous round's acceptance rate when short.

    ━━ The probability upper bound is **the maximum of the whole image**
    If the image has an isolated bright spot, the acceptance rate everywhere else is pushed down by it, showing up as needing several rounds.
    This is the inherent cost of rejection sampling: put a COP Blur first or compress the highlights.

    density_floor gives a minimum, so fully black areas do not end up with no points at all.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cop": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "channel": _i(0, 0, 63),
            "count": _i(1000, 0, 1 << 22),
            "density_scale": _f(1.0, 0.0, 1e4, 0.01),
            "density_floor": _f(0.0, 0.0, 1.0, 0.01),
            "invert": ("BOOLEAN", {"default": False}),
            "decode": (list(_fmp.DECODES),),
            "rand_seed": _i(0, 0, 1 << 30),
            "oversample": _sec("Sampling", _f(4.0, 1.0, 64.0, 0.5)),
            "max_rounds": _sec("Sampling", _i(6, 1, 32)),
            "filter": _sec("Sampling", (list(_fmp.FILTERS),)),
            "border": _sec("Sampling", (list(_fmp.BORDERS),)),
            "out_density": _sec("Sampling",
                                _names("attrib", "point", "density")),
            "uv_attrib": _sec("UV", _names("attrib", "vertex", "uv")),
            "uv_scale_u": _sec("UV", _f(1.0, -1e4, 1e4, 0.1)),
            "uv_scale_v": _sec("UV", _f(1.0, -1e4, 1e4, 0.1)),
            "uv_offset_u": _sec("UV", _f(0.0, -1e4, 1e4, 0.01)),
            "uv_offset_v": _sec("UV", _f(0.0, -1e4, 1e4, 0.01)),
            "group": _group(),
            # ── pcg100 addition (Houdini HeightField Scatter's Scatter Method / Variability /
            #    orientation / Max Points / Quantization / Tag Name), default = old behaviour
            "scatter_method": (list(_fmp.SFM_METHODS),),
            "density": _f(1.0, 0.0, 1e9, 0.1),
            "coverage": _f(0.5, 0.0, 100.0, 0.01),
            "outer_radius": _f(1.0, 0.0, 1e6, 0.01),
            "variability": (list(_fmp.SFM_VARIABILITY),),
            "range_min": _f(0.5, 0.0, 1e6, 0.01),
            "range_max": _f(1.5, 0.0, 1e6, 0.01),
            "spread": _f(0.25, 0.0, 1e6, 0.01),
            "exact_scale": _f(1.0, 0.0, 1e6, 0.01),
            "randomize_orients": ("BOOLEAN", {"default": False}),
            "match_normals": ("BOOLEAN", {"default": True}),
            "randomize_up": _f(0.0, 0.0, 180.0, 1.0),
            "randomize_yaw": _f(180.0, 0.0, 180.0, 1.0),
            "max_points": _i(0, 0, 1 << 26),
            "quantization": _f(0.0, 0.0, 1e6, 0.01),
            "tag_name": ("STRING", {"default": ""}),
        }}
    RETURN_TYPES = (GEO, "INT"); RETURN_NAMES = ("points", "count")
    FUNCTION = "run"; CATEGORY = CAT + "/scatter"

    def run(self, geo, cop, layer, rand_seed, **kw):
        g = _fmp.scatter_from_map(geo, cop, layer=layer, seed=rand_seed, **kw)
        return (g, int(g.npoints))


class PCG_FromJSON:
    """
    Turns a piece of **JSON text** into geometry -- points / boxes / curves, with attributes and groups.

    **AI plans, procedural executes.** Up to the previous batch all AI could give this plugin was pixels
    (control images, textures) and shapes (Import Mesh); but what LLMs / VLMs are best at outputting
    is really **structure** -- layouts, bboxes, labels, classes. This node is the entry to that road:

        LLM / VLM (outputs JSON) -> From JSON -> points / faces / lines + attributes + groups
        -> Copy to Points / PolyExtrude / group by name / Switch routing

    ━━ Parsing is tolerant, but what was repaired is written to info
    What models spit out is almost never clean JSON: wrapped in a ```json fence, a "Here is..." sentence in front,
    a trailing comma at the end. Four steps: parse directly -> strip the fence -> extract the first balanced
    `[...]`/`{...}` -> strip trailing commas. **Which step did the repair is written to info** -- silent repairs are
    the hardest kind to debug: it runs today, and tomorrow the model changes format and you think your own graph broke.

    ━━ Three forms
        points  one point per record (`pos` / `P` / `position` are all recognised)
        boxes   one rectangle (bbox, 4 numbers) or box (6 numbers) per record.
                VLM detection boxes, LLM room layouts: box -> face -> PolyExtrude gives walls
        curves  one polyline per record (`points` / `path`): paths / roads / outlines

    ━━ Key names are **aligned automatically**
    `pos` / `position` / `translate` all land on `P`, `color` / `Cd` land on `Cd`
    (`"#ff8800"` is recognised), `label` / `type` / `tag` land on `name`. This is not a nicety, it is
    **necessary**: models use different key names every time, and without alignment the graph would need changing with every prompt change.
    Keys that do not match come in as is: number -> float attribute, fixed-length array -> vector, string -> string.

    ━━ group_by is the key
    Give an attribute name (usually `name`) and one group is created per value -- **the classes the AI assigned directly become
    usable groups**, ready for Blast / Switch / Copy to Points. It pairs with the previous batch's Attrib from
    Camera mask_group: that one handles "where", this one handles "what, how many, what it is called".

    ━━ Coordinates (same rules for all three forms, see structured._to_world)
    2D coordinates: with `normalized` on, 0..1 maps onto a patch of size `size` (`plane` decides which
    plane it lands on, default the xz ground); off, they are world units on that plane; both are offset by `center`.
    `flip_v` is for image space (where y points down). 3D coordinates are always world coordinates + `center`.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "json_text": ("STRING", {"multiline": True, "default":
                          '[{"name": "a", "pos": [0.25, 0.25]},\n'
                          ' {"name": "b", "pos": [0.75, 0.6]}]'}),
            "mode": (list(_stx.MODES),),
            "path": ("STRING", {"default": "auto", "tooltip":
                     "when the top level is an object, points at the record list, e.g. items; auto finds it automatically"}),
            "plane": (list(_stx.PLANES),),
            "size_u": _f(10.0, -1e6, 1e6, 0.1),
            "size_v": _f(10.0, -1e6, 1e6, 0.1),
            "center_x": _f(), "center_y": _f(), "center_z": _f(),
            "normalized": ("BOOLEAN", {"default": True}),
            "flip_v": ("BOOLEAN", {"default": False}),
            "height": _f(0.0, -1e6, 1e6, 0.1),
            "group_by": ("STRING", {"default": "name"}),
            "color_hex": ("BOOLEAN", {"default": True}),
        }}
    RETURN_TYPES = (GEO, "INT", "STRING")
    RETURN_NAMES = ("geo", "records", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/convert"

    def run(self, json_text, mode, path, plane, size_u, size_v, center_x,
            center_y, center_z, normalized, flip_v, height, group_by,
            color_hex):
        g, info = _stx.from_json(
            json_text, mode=mode, path=path, plane=plane,
            size=(size_u, size_v), center=(center_x, center_y, center_z),
            flip_v=flip_v, normalized=normalized, height=height,
            group_by=group_by, color_hex=color_hex)
        txt = (f"{info['records']} records -> {info['points']} points / "
               f"{info['prims']} prims  parse: {info['parse']}"
               + (f"  attributes {','.join(info['attribs'])}"
                  if info["attribs"] else "")
               + (f"  groups {info['groups']}" if info["groups"] else "")
               + (f"  filled {info['filled']} missing values" if info["filled"] else ""))
        return (g, int(info["records"]), txt)


class PCG_GeoToJSON:
    """
    Geometry -> JSON. **For showing the model the current layout.**

    The premise of "letting the AI plan" is that it can see the current state: export the attributes of scattered points / pieces / rooms as JSON
    and feed it into the prompt, and only then can the model give a next step that matches up. It pairs with From JSON; both sides use
    the same key-name convention, so `geometry -> JSON -> model edits it -> From JSON` is a closed loop.

    **Only attributes are exported, not topology.** This is for the model to read; ten thousand vertex indices do not help it
    at all and would only eat up the context. For complete geometry use Export Mesh / File Cache.

    `limit` truncates to the first N records and states `truncated` and the total in the output -- truncation has to be said
    out loud, otherwise the model thinks that is everything and then gives a layout that does not match up.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "class": (["point", "prim", "detail"],),
            "attribs": ("STRING", {"default": "", "tooltip":
                        "empty = all; separated by spaces or commas"}),
            "limit": _i(0, 0, 1 << 20),
            "precision": _i(6, 0, 15),
            "indent": _i(0, 0, 8),
        }}
    RETURN_TYPES = ("STRING", "INT"); RETURN_NAMES = ("json", "count")
    FUNCTION = "run"; CATEGORY = CAT + "/convert"

    def run(self, geo, attribs, limit, precision, indent, **kw):
        cls = kw.pop("class")
        txt = _stx.dumps(geo, cls=cls, attribs=attribs, limit=limit,
                         precision=precision, indent=indent)
        return (txt, int(geo.count(cls)))


class PCG_Trace:
    """
    Mirrors Houdini's Trace. Image contours -> **curve geometry**.

    This is the only step on the "image -> geometry" road that brings **topology** back: Attribute from Map
    can only give values, while Trace produces polylines that can be extruded, swept and used as cutting curves. AI-made line art,
    silhouettes and masks only really become editable assets at this step.

    The algorithm is Marching Squares. Both places everyone gets wrong are handled here:

    ━━ **Saddle points are ambiguous**. When two diagonal corners are above the threshold, the two segments can connect or stay apart --
       picking wrong is not "slightly off", it is a topology error (things that should be apart stick together, or one loop splits in two).
       Decided by the cell centre value (average of the four corners), which is exact for a bilinear field.

    ━━ **Orientation must be consistent**. The convention is "the side above the threshold is on the left", so outer contours run counter-clockwise
       (positive signed area) and holes clockwise (negative). Downstream PolyFill / PolyExtrude depend entirely on
       this; with random orientation extrusions come out inside-out. Measured: the two loops of an annulus are +πR² / −πr²,
       1e-5 off the analytic values.

    simplify is in **pixels**, not world units -- it means "how far it may deviate from the original image",
    and that intent should not change with the output size. RDP on a closed loop first takes the farthest pair of points as anchors, otherwise
    the area near the start point could never be simplified, and a perfect circle would keep a spike.

    Outputs prim attributes perimeter / area (signed) and the point attribute uv (traced points still know
    where on the image they came from, so Attribute from Map can be added to pick up colours).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "cop": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "channel": _i(0, 0, 63),
            "threshold": _f(0.5, -1e6, 1e6, 0.01),
            "invert": ("BOOLEAN", {"default": False}),
            "simplify": _f(0.5, 0.0, 256.0, 0.05),
            "min_points": _i(3, 2, 1 << 20),
            "min_length": _f(0.0, 0.0, 1e6, 0.01),
            "close_open": ("BOOLEAN", {"default": False}),
            "plane": (list(_trc.PLANES),),
            "size": _f(2.0, 1e-4, 1e6, 0.1),
            "keep_aspect": ("BOOLEAN", {"default": True}),
            "height": _sec("Placement", _f(0.0, -1e6, 1e6, 0.1)),
            "center_x": _sec("Placement", _f(0.0, -1e6, 1e6, 0.1)),
            "center_y": _sec("Placement", _f(0.0, -1e6, 1e6, 0.1)),
            "center_z": _sec("Placement", _f(0.0, -1e6, 1e6, 0.1)),
            "add_uv": _sec("Placement", ("BOOLEAN", {"default": True})),
            "uv_attrib": _sec("Placement", _names("attrib", "point", "uv")),
            # ── pcg100 s7 addition (default = old behaviour)
            "channel_mode": (list(_trc.CHANNEL_MODES),),
            "boundary": (list(_trc.BOUNDARIES),),
            "boundary_value": _f(0.0, -1e6, 1e6, 0.01),
            "resample": ("BOOLEAN", {"default": False}),
            "step_size": _f(0.1, 1e-6, 1e6, 0.01),
            "rotate_x": _f(0.0, -360.0, 360.0, 1.0),
            "rotate_y": _f(0.0, -360.0, 360.0, 1.0),
            "rotate_z": _f(0.0, -360.0, 360.0, 1.0),
            "scale_x": _f(1.0, -1e6, 1e6, 0.01),
            "scale_y": _f(1.0, -1e6, 1e6, 0.01),
            "scale_z": _f(1.0, -1e6, 1e6, 0.01),
        }}
    RETURN_TYPES = (GEO, "INT"); RETURN_NAMES = ("curves", "count")
    FUNCTION = "run"; CATEGORY = CAT + "/convert"

    def run(self, cop, rotate_x=0.0, rotate_y=0.0, rotate_z=0.0, scale_x=1.0,
            scale_y=1.0, scale_z=1.0, **kw):
        g = _trc.trace(cop, rotate=(rotate_x, rotate_y, rotate_z),
                       scale=(scale_x, scale_y, scale_z), **kw)
        return (g, int(g.nprims))


class PCG_GeoSequencePick:
    """
    Picks one frame from a geometry sequence. The index **wraps** instead of raising -- going out of range while scrubbing index to look at the preview is normal,
    and raising would break the whole chain.

    The most common use is checking: take the sequence from For-Each Frame End, pick frame 0 and frame 5, wire each into
    a Viewport, and see at a glance whether the animation is right.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {"geoseq": (GEOSEQ,), "index": _i(0, 0, 1 << 20)}}
    RETURN_TYPES = (GEO, "INT"); RETURN_NAMES = ("geo", "frames")
    FUNCTION = "run"; CATEGORY = CAT + "/loop"

    def run(self, geoseq, index):
        if not geoseq:
            raise ValueError("The geometry sequence is empty")
        return (geoseq[int(index) % len(geoseq)], len(geoseq))


class PCG_SelectBest:
    """
    **Picks the best by expression** from a list of variants. The missing half of the loop.

    Up to the previous batch the whole chain was one-way: procedural -> control image -> diffusion -> back to geometry. Run ten
    variants, and picking one was still done by eye -- and picking by eye is the ceiling of "automation": ten per round
    is fine, two hundred per round is impossible.

        For-Each (N seeds) -> ... -> For-Each End (geometry sequence)
        -> Select Best -> the best one + the sorted top K + a report

    ━━ What can be used in the expression
    · all metrics: `prims` / `closed` / `flipped_edges` / `uv_overlap` / `genus`...
    · `i` / `n`: which one, and how many in total
    · functions that read geometry: `detail("score")` / `npoints()` / `prim("area", 0, 0)`
      -- the same function library as Wrangle / Switch, so expressions can be copied over as is

    **Aesthetic scores come in through detail attributes.** CLIP / aesthetic / human preference belong to the image side;
    this node does not and should not do them; write that score as a detail attribute of the geometry inside the loop
    (the detail mode of Attribute Create), and here it can be weighted together with structural criteria in one expression:

        detail("score") * 2 - nonmanifold_edges * 0.1 - degenerate_prims

    Going through detail rather than a separate "score sequence" wire is because the score **travels with the geometry**:
    two parallel lists drift apart sooner or later, and once they do, the one picked is some other variant, which still looks reasonable.

    ━━ Ties go to the smaller index
    Otherwise two runs of the same input might pick different variants, and "the random numbers did not change but the result did"
    is the hardest kind to debug.

    `report` is every variant's score + key metrics, sorted -- to show people, or to put back into
    the prompt and have the model explain "why number 3 won".
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geoseq": (GEOSEQ,),
            "score": ("STRING", {"multiline": True,
                      "default": "closed * 10 - nonmanifold_edges"
                                 " - degenerate_prims"}),
            "mode": (list(_mtr.MODES),),
            "top_k": _i(1, 1, 4096),
            "compute_uv": ("BOOLEAN", {"default": False}),
            "compute_quality": ("BOOLEAN", {"default": True}),
            "uv_attrib": _names("attrib", "vertex", "uv"),
            "uv_res": _i(_mtr.DEFAULT_UV_RES, 8, 2048),
            "report_metrics": ("STRING", {"default":
                               "prims points closed flipped_edges"}),
        }}
    RETURN_TYPES = (GEO, GEOSEQ, "INT", "FLOAT", "STRING")
    RETURN_NAMES = ("best", "top_k", "index", "score", "report")
    FUNCTION = "run"; CATEGORY = CAT + "/loop"

    def run(self, geoseq, score, mode, top_k, compute_uv, compute_quality,
            uv_attrib, uv_res, report_metrics):
        best, top, idx, sc, rows, order = _mtr.select(
            geoseq, score, mode, top_k, uv=compute_uv,
            quality=compute_quality, uv_attrib=uv_attrib, res=uv_res)
        want = [w for w in str(report_metrics).replace(",", " ").split() if w]
        rep = []
        for rank, i in enumerate(order):
            r = {"rank": rank, "index": rows[i]["index"],
                 "score": round(rows[i]["score"], 6)}
            for w in want:
                if w in rows[i]["metrics"]:
                    v = rows[i]["metrics"][w]
                    r[w] = round(v, 6) if isinstance(v, float) else v
            rep.append(r)
        return (best, top, int(idx), float(sc),
                json.dumps(rep, ensure_ascii=False))


class PCG_TimeBlend:
    """
    Mirrors Houdini's Time Blend SOP: interpolates **between two frames** and returns one frame of geometry.

    The two most common uses: rendering a 24 fps sequence at 48 fps; and slow motion -- wire a
    Channel into frame whose curve advances slower than 1 frame per frame, and you get variable-speed slow motion.

    `interp=blend` requires the whole sequence to have **the same topology** (point i of every frame is the same point);
    otherwise it raises an error, naming which frame is wrong. Sequences whose topology changes, like fracturing / growth, can only
    use `hold` (takes the nearest integer frame, no interpolation).

    Integer / string attributes (id, class, name) are not interpolated; they take the nearer frame -- 0.5 of a
    class is not anything. For the reasons and the cost see the module docs of geo/timeops.py.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geoseq": (GEOSEQ,),
            "frame": _f(0.0, -1e6, 1e6, 0.1),
            "interp": (list(_tmo.RETIME_INTERP),),
            "loop": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO, "INT"); RETURN_NAMES = ("geo", "frames")
    FUNCTION = "run"; CATEGORY = CAT + "/loop"

    def run(self, geoseq, frame, interp, loop):
        return (_tmo.timeblend(geoseq, frame, loop, interp), len(geoseq))


class PCG_Trail:
    """
    Mirrors Houdini's Trail SOP: stacks up the previous few frames.

    mode:
        preserve   every frame of the trail is merged as is -- for onion skinning, a reference for motion blur. Also writes a
                   point attribute `trailframe` (0 is the current frame, −1 the previous ...),
                   for downstream fading
        connect    each point's trajectory becomes one **open polyline**, with `trailu` (0 earliest,
                   1 current). Houdini calls this mode Connect as Mesh; on geometry with faces
                   it stitches surface strips; here it only makes polylines, because stitching faces first needs deciding which edge is the outline,
                   and the "look at trajectories" use case does not need that step
        velocity   current-frame geometry + a `v` attribute (unit: **value/frame**). With a previous frame
                   it uses a backward difference; the first frame of the sequence degrades to a forward difference

    length is how many frames to look back, increment is the stride between sampled frames (a strided trail is "sparser",
    and clearer for fast motion). Frame numbers beyond the sequence ends are clamped rather than dropped -- otherwise the trail length
    of the first few frames would change frame by frame, looking like it is "growing out".
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geoseq": (GEOSEQ,),
            "index": _i(0, -(1 << 20), 1 << 20),
            "mode": (list(_tmo.TRAIL_MODES),),
            "length": _i(4, 0, 4096),
            "increment": _i(1, 1, 4096),
            "loop": ("BOOLEAN", {"default": False}),
            "velocity_attrib": ("STRING", {"default": "v"}),
        }}
    RETURN_TYPES = (GEO, "INT"); RETURN_NAMES = ("geo", "frames")
    FUNCTION = "run"; CATEGORY = CAT + "/loop"

    def run(self, geoseq, index, mode, length, increment, loop,
            velocity_attrib):
        g = _tmo.trail(geoseq, index, length, increment, mode, loop,
                       velocity_attrib)
        return (g, len(geoseq))


class PCG_Retime:
    """
    Mirrors Houdini's Retime SOP: sequence -> a new sequence with time remapped.

    Three mappings:
        speed    source frame = start + i × speed. speed=0.5 is half speed, negative plays backwards
        length   spreads the output's frames evenly over the source sequence (changes duration only, not content)
        channel  source frame = the value of a **keyframe channel** at i -- time warping.
                 This is how retiming with a curve is done in Houdini, and the only one of the three that can
                 express "rush in, pause, ease out": `0:0  6:12  14:12  24:23`

    interp=blend interpolates between source frames (requires the same topology); hold only takes the nearest integer frame.

    **The identity mapping is an identity**: with `0:0 n-1:n-1` in channel mode (or speed=1,
    start=0) every output frame is bit-identical to the input, without a single multiply-add -- the tests use this
    as the criterion, because "looks unchanged" and "really unchanged" are two different things.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geoseq": (GEOSEQ,),
            "mode": (list(_tmo.RETIME_MODES),),
            "frames": _i(0, 0, 1 << 16),
            "speed": _f(1.0, -100.0, 100.0, 0.01),
            "start": _f(0.0, -1e6, 1e6, 0.1),
            "keys": ("STRING", {"default": "0:0  23:23"}),
            "interp": (list(_tmo.RETIME_INTERP),),
            "channel_interp": (list(_chn.INTERPS), {"default": "linear"}),
            "extrapolate": (list(_chn.EXTRAPS),),
            "loop": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEOSEQ, "INT", "STRING")
    RETURN_NAMES = ("geoseq", "frames", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/loop"

    def run(self, geoseq, mode, frames, speed, start, keys, interp,
            channel_interp, extrapolate, loop):
        src = _tmo.retime_map(len(geoseq), frames, mode, speed, start, keys,
                              channel_interp, extrapolate)
        out = _tmo.retime(geoseq, frames, mode, speed, start, keys,
                          channel_interp, extrapolate, interp, loop)
        info = (f"{len(geoseq)} -> {len(out)} frames  "
                f"src {src.min():.3g}..{src.max():.3g}  {mode}/{interp}")
        return (out, len(out), info)



class PCG_ConvertLine:
    """
    Mirrors Houdini's Convert Line: breaks faces into lines.

    Shared edges produce only one line -- emitting segments face by face, corner by corner would produce every interior edge twice; the wireframe looks the same,
    but fed to a solver it is two overlapping springs, doubling the stiffness for nothing.

    With Connect Path on, instead of a pile of two-point segments, edges are chained into polylines as long as possible (continuing through points of degree 2,
    breaking at points whose degree is not 2). Only when chained does downstream Resample / Carve / Sweep treat them as curves.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only break these faces"),
            "keep_group_order": ("BOOLEAN", {"default": True}),
            "connect_path": ("BOOLEAN", {"default": False}),
            "make_isolated_loops_closed": ("BOOLEAN", {"default": False}),
            "remove_unused_points": ("BOOLEAN", {"default": False}),
            "compute_length": ("BOOLEAN", {"default": True}),
            "length_attribute": ("STRING", {"default": "restlength"}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/convert"

    def run(self, geo, group, keep_group_order, connect_path,
            make_isolated_loops_closed, remove_unused_points, compute_length,
            length_attribute):
        return (_cvl.convert_line(
            geo, group, keep_group_order, connect_path,
            make_isolated_loops_closed and connect_path, remove_unused_points,
            length_attribute if compute_length else ""),)


class PCG_GroupExpand:
    """
    Mirrors Houdini's Group Expand. Grows or shrinks a group along the topology.

    Two metrics: `steps` counts edges hopped (tied to mesh density -- on a subdivided mesh "grow 3 steps" actually
    covers only half the range); `distance` is the **geodesic distance** summing edge lengths, independent of density.
    **Not Euclidean distance** -- two pieces of geometry touching but not connected are infinitely far apart, so selections on the two sides
    of a wall do not bleed into each other.

    Shrinking = growing the complement, then inverting (erosion in morphology). Note that **the outer boundary of the geometry is not eroded**:
    the complement only contains elements really not in the group, and there is nothing outside the geometry. Same as Houdini, but different from
    erosion in image processing.

    Output Falloff also writes a 0..1 distance falloff attribute, saving an extra Attribute Fade.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cls": (list(_gex.CLASSES),),
            "group": _group("The group to grow/shrink"),
            "output_group": _names("group", "point", "",
                                   "empty = overwrite the group Group refers to in place"),
            "mode": (list(_gex.MODES),),
            "metric": (list(_gex.METRICS),),
            "radius": _f(1.0, 0.0, 1e6, 0.1),
            **{k: _sec("Falloff", v, gate=(k == "output_falloff"))
               for k, v in {
                "output_falloff": ("BOOLEAN", {"default": False}),
                "falloff_attribute": _names("attrib", "point", "falloff"),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, cls, group, output_group, mode, metric, radius,
            output_falloff, falloff_attribute):
        return (_gex.group_expand(geo, cls, group, output_group, mode,
                                  metric, radius, output_falloff,
                                  falloff_attribute),)


class PCG_UVProject:
    """
    Mirrors Houdini's UV Texture. Generates UVs by projection -- until now the whole set had no UV node at all.

    **UVs are written as a vertex attribute by default, not point.** One point can map to several
    places in UV space (both sides of a seam, UV island borders); a point attribute stores one value per point and cannot hold that discontinuity.
    Cylindrical / spherical projection **always** produces a seam; written as point, the u of the column of faces on the seam would
    interpolate from 0.98 all the way back to 0.02, smearing the whole texture sideways.

    Fix Seams checks the u span per face; past half a period it adds 1 to the smaller half -- the seam face's u becomes
    (0.98, 0.99, 1.01, 1.02), continuous. Going outside [0,1] is fine, texture addressing is repeat.
    **Only a vertex attribute can do this.**

    Modes:
      * `planar` / `cylindrical` / `spherical` -- project along the given axis
      * `box` -- six-sided projection, picks the axis by **face normal** (point normals would tear faces apart in UV space),
        naturally splits into 6 islands; follow with UV Layout to pack
      * `face` -- each face gets its own 0..1, for one-image-per-piece uses like bricks/cards
      * `rows_columns` -- rows/columns uv on a structured quad grid, recovered by BFS on the dual graph,
        independent of prim order

    Projector section (pcg100, matches the Transformation tab of Houdini's UV Project): when on, it no longer centres on the
    bounding box + Fit; instead a unit-size projector (plane / cylinder / sphere / torus) is placed in the scene by this TRS, uv is taken from the projector's
    parameterisation, then mapped by U / V Range. box / face / rows_columns are unaffected.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "mode": (list(_uvp.MODES),),
            "axis": (list(_uvp.AXES), {"default": "y"}),
            "attribute_class": (list(_uvp.CLASSES),),
            "attribute_name": _names("attrib", "vertex", "uv"),
            **{k: _sec("Transform", v) for k, v in {
                "fit_to_01": ("BOOLEAN", {"default": True}),
                "keep_aspect": ("BOOLEAN", {"default": True}),
                "fix_seams": ("BOOLEAN", {"default": True}),
                "translate_u": _f(0.0), "translate_v": _f(0.0),
                "rotate": _f(0.0, -360.0, 360.0, 1.0),
                "scale_u": _f(1.0), "scale_v": _f(1.0),
            }.items()},
            # pcg100 addition: Houdini UV Project's projector transform (Transformation tab) + U / V Range
            # + Toroidal Inner Radius. Off (default) = the original "centre on bounding box + Fit"
            **{k: _sec("Projector", v, gate=(k == "use_projector")) for k, v in {
                "use_projector": ("BOOLEAN", {"default": False}),
                "xform_order": (list(ops.XFORM_ORDERS),),
                "rotate_order": (list(ops.ROTATE_ORDERS),),
                "proj_translate_x": _f(0.0), "proj_translate_y": _f(0.0), "proj_translate_z": _f(0.0),
                "proj_rotate_x": _f(0.0, -360.0, 360.0, 1.0),
                "proj_rotate_y": _f(0.0, -360.0, 360.0, 1.0),
                "proj_rotate_z": _f(0.0, -360.0, 360.0, 1.0),
                "proj_scale_x": _f(1.0), "proj_scale_y": _f(1.0), "proj_scale_z": _f(1.0),
                "proj_pivot_x": _f(0.0), "proj_pivot_y": _f(0.0), "proj_pivot_z": _f(0.0),
                "u_range_min": _f(0.0), "u_range_max": _f(1.0),
                "v_range_min": _f(0.0), "v_range_max": _f(1.0),
                "inner_radius": _f(0.25, 0.0, 0.5, 0.01),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/uv"

    def run(self, geo, group, mode, axis, attribute_class, attribute_name,
            fit_to_01, keep_aspect, fix_seams, translate_u, translate_v,
            rotate, scale_u, scale_v, use_projector=False, xform_order="srt",
            rotate_order="xyz", proj_translate_x=0.0, proj_translate_y=0.0,
            proj_translate_z=0.0, proj_rotate_x=0.0, proj_rotate_y=0.0,
            proj_rotate_z=0.0, proj_scale_x=1.0, proj_scale_y=1.0,
            proj_scale_z=1.0, proj_pivot_x=0.0, proj_pivot_y=0.0,
            proj_pivot_z=0.0, u_range_min=0.0, u_range_max=1.0,
            v_range_min=0.0, v_range_max=1.0, inner_radius=0.25):
        proj = None
        if use_projector:
            proj = dict(translate=(proj_translate_x, proj_translate_y, proj_translate_z),
                        rotate=(proj_rotate_x, proj_rotate_y, proj_rotate_z),
                        scale=(proj_scale_x, proj_scale_y, proj_scale_z),
                        pivot=(proj_pivot_x, proj_pivot_y, proj_pivot_z),
                        xform_order=xform_order, rotate_order=rotate_order)
        return (_uvp.project(geo, mode, axis, attribute_class,
                             attribute_name, (translate_u, translate_v),
                             rotate, (scale_u, scale_v), fit_to_01,
                             keep_aspect, fix_seams, group, proj,
                             (u_range_min, u_range_max),
                             (v_range_min, v_range_max), inner_radius),)


class PCG_UVLayout:
    """
    Mirrors Houdini's UV Layout. Finds UV islands and arranges them in [0,1]².

    **"UV islands" are split by UV connectivity, not geometric connectivity.** Two faces sharing an edge geometrically does not mean
    they are connected in UV space -- the very definition of a seam is "connected geometrically but split in UV". The criterion is whether
    the corner uvs on both sides of a shared edge match. Splitting islands by geometric connectivity is a common mistake; the symptom is "after box projection
    the pack is still one lump".

    Packing uses **shelves + an outer binary search on scale**: optimal rectangle packing is NP-hard, but "does it fit at a given scale"
    is a cheap test (one O(n) shelf fill); wrapping it in a binary search for the largest feasible scale gives exactly
    the answer that maximises texel density.

    Rotate to Fit uses **rotating calipers** to find the minimum-area orientation -- the minimum-area bounding rectangle always has one side flush with
    some edge of the convex hull, so trying only hull edges is enough. Measured on a 35° diagonal strip, usage drops from 0.76 to 0.47.

    Method = raster: islands are rasterised into masks and nested by shape (all four 90° orientations tried), so triangle / L-shaped
    islands no longer each take a bounding box -- a decimated rock goes from 40% of the sheet to over 60%. Pack Resolution is the side length of the
    occupancy grid: larger is tighter and slower.

    Scale Mode: `uniform` gives all islands the same scale (relative sizes kept, consistent texel density, what baking
    wants); `individual` normalises each by its own long side before packing (sizes evened out, small islands don't blur).

    pcg100: `fixed` (Houdini's Fixed) scales by Fixed Scale as is without searching for the maximum; islands that don't fit are placed
    outside the target and go into the Nonpacked group; Island Rotation Step tries more orientations; with Pack Into = UDIM Tiles
    it packs into several tiles by Starting UDIM / Columns / Count (with Fixed, tiles are opened onward as needed).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only pack the islands these faces belong to"),
            "attribute_class": (list(_uvl.CLASSES),),
            "attribute_name": _names("attrib", "vertex", "uv"),
            "scale_mode": (list(_uvl.SCALE_MODES),),
            "padding": _f(0.01, 0.0, 0.25, 0.001),
            "rotate_to_fit": ("BOOLEAN", {"default": True}),
            # pcg84 additions at the end (widget indices of old workflows unchanged)
            "method": (list(_uvl.PACK_METHODS),),
            "pack_resolution": _i(256, 32, 2048),
            # pcg100 additions (Houdini UV Layout 3.0): Island Rotation Step, the scale value for Scale = Fixed,
            # Scale Islands to Match Their Surface Areas, Pack into UDIM Tiles, output groups / attributes
            "island_rotation": (list(_uvl.ROTATIONS),),
            "rotation_step": _f(90.0, 1.0, 360.0, 1.0),
            "rotation_divisions": _i(4, 1, 360),
            "fixed_scale": _f(1.0, 1e-6, 1e6, 0.01),
            "match_surface_area": ("BOOLEAN", {"default": False}),
            "pack_into": (list(_uvl.PACK_INTO),),
            "udim_start": _i(1001, 1001, 99999),
            "udim_columns": _i(10, 1, 100),
            "udim_count": _i(1, 1, 1000),
            "nonpacked_group": _names("group", "prim", "", "Empty = not written"),
            "island_attribute": _names("attrib", "prim", "", "Empty = not written"),
            "target_attribute": _names("attrib", "prim", "", "Empty = not written"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/uv"

    def run(self, geo, group, attribute_class, attribute_name, scale_mode,
            padding, rotate_to_fit, method="shelf", pack_resolution=256,
            island_rotation="auto", rotation_step=90.0, rotation_divisions=4,
            fixed_scale=1.0, match_surface_area=False, pack_into="unit_square",
            udim_start=1001, udim_columns=10, udim_count=1, nonpacked_group="",
            island_attribute="", target_attribute=""):
        return (_uvl.layout(geo, attribute_name, attribute_class, scale_mode,
                            padding, rotate_to_fit, group, method,
                            pack_resolution, island_rotation, rotation_step,
                            rotation_divisions, fixed_scale, match_surface_area,
                            pack_into, udim_start, udim_columns, udim_count,
                            nonpacked_group, island_attribute,
                            target_attribute),)


class PCG_UVTransform:
    """
    Mirrors Houdini's UV Transform. Translate / rotate / scale in UV space.

    With Per Island on, each island rotates about **its own centre** -- use it when you want to turn scattered islands by 90 degrees each,
    rather than have them orbit the atlas centre.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "attribute_class": (list(_uvl.CLASSES),),
            "attribute_name": _names("attrib", "vertex", "uv"),
            "translate_u": _f(0.0), "translate_v": _f(0.0),
            "rotate": _f(0.0, -360.0, 360.0, 1.0),
            "scale_u": _f(1.0), "scale_v": _f(1.0),
            "pivot_u": _f(0.5), "pivot_v": _f(0.5),
            "per_island": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/uv"

    def run(self, geo, group, attribute_class, attribute_name, translate_u,
            translate_v, rotate, scale_u, scale_v, pivot_u, pivot_v,
            per_island):
        return (_uvl.transform(geo, attribute_name, attribute_class,
                               (translate_u, translate_v), rotate,
                               (scale_u, scale_v), (pivot_u, pivot_v),
                               per_island, group),)


class PCG_UVFlatten:
    """
    Mirrors Houdini's UV Flatten. LSCM conformal flattening -- the Lévy 2002 method, still
    the default UV unwrapping algorithm everywhere.

    Projection can only handle things that are "roughly a plane/cylinder/sphere". Arbitrary shapes need an optimisation: find a set of
    (u,v) such that each triangle mapped from 3D to 2D is **as close as possible to just rotation + scale, no shear**. The conformal condition is
    the Cauchy-Riemann equations, and they are **linear** -- so the whole thing is a sparse least-squares problem, not an iterative optimisation.

    **Seams don't require actually cutting the geometry.** The unknowns are not "points" but **wedges** (equivalence classes of corners): two corners
    belong to the same wedge iff they are on the same geometric point and the edge between them is not a seam. The two sides of a seam
    are naturally two wedges, each with its own (u,v). Not a single geometric point moves. This is also exactly why uv must be a vertex
    attribute.

    **Closed pieces can't be flattened** -- a sphere has no isometric planar unfolding (Gauss's Theorema Egregium); it's not an implementation problem.
    In that case the node raises an error telling you to select a loop of edges as a seam with Group Edges, instead of handing back a pile of overlapping uvs.

    The solver is a hand-written CGNR + Jacobi preconditioner (no scipy): M is stored as COO, a matrix product is two
    `bincount`s, and the normal equations MᵀM are **never assembled explicitly**. The initial guess is the projection onto the best-fit plane -- for developable
    surfaces (plane, cone, cylinder) that is already near the exact solution, saving more than ten times the time.

    Flattening Method (pcg100): `lscm` the original two-pin least squares; `scp` spectral conformal (Houdini 3.0's
    default, no pins, so the border isn't pulled crooked by pins); `abf` solves angles first then reconstructs (least area distortion, slowest).
    Houdini 3.0's menu only has SCP / ABF; LSCM is our retained original behaviour (default unchanged).

    Distortion Attribute writes a prim attribute: UV area / 3D area, divided by the global median.
    1 = texel density matches most places. Conformal maps preserve angles, not area, so it is never 1 everywhere anyway --
    it is for finding "which part is stretched absurdly".
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "seam_group": _names("group", "edge", "",
                                 "Cut along these edges; empty = only the geometry's own borders"),
            "attribute_name": _names("attrib", "vertex", "uv"),
            "normalize": ("BOOLEAN", {"default": True}),
            **{k: _sec("Pack", v, gate=(k == "pack")) for k, v in {
                "pack": ("BOOLEAN", {"default": False}),
                "padding": _f(0.01, 0.0, 0.25, 0.001),
                "group": _group("When packing, only process the islands these faces belong to"),
            }.items()},
            **{k: _sec("Solver", v) for k, v in {
                "iterations": _i(2000, 1, 1 << 20),
                "tolerance": ("FLOAT", {"default": 1e-8, "min": 1e-14,
                                        "max": 1.0, "step": 1e-9}),
                "distortion_attribute": _names("attrib", "prim", ""),
            }.items()},
            # pcg84 addition at the end: a few ARAP rounds after LSCM (area preserving, even texel density)
            "arap_iterations": _i(0, 0, 200),
            # pcg100 additions (Houdini UV Flatten 3.0): Flattening Method, flatten only the faces in Group,
            # Preserve Seams, Vertex Pins (pinned to existing uv), Output Groups. Default = the original LSCM
            "method": (list(_uvf.METHODS),),
            "flatten_group": _group("Only flatten these faces; other faces keep their uv as is"),
            "preserve_seams": ("BOOLEAN", {"default": False}),
            "pin_group": _names("group", "point", "",
                                "Corners on these points stay pinned to their existing uv"),
            "output_seams": _names("group", "edge", "", "Empty = not written"),
            "output_constrained": _names("group", "prim", "", "Empty = not written"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/uv"

    def run(self, geo, seam_group, attribute_name, normalize, pack, padding,
            group, iterations, tolerance, distortion_attribute,
            arap_iterations=0, method="lscm", flatten_group="",
            preserve_seams=False, pin_group="", output_seams="",
            output_constrained=""):
        return (_uvf.flatten(geo, seam_group, attribute_name, "vertex",
                             iterations, tolerance, normalize, pack, padding,
                             distortion_attribute, group, arap_iterations,
                             method, flatten_group, preserve_seams, pin_group,
                             output_seams, output_constrained),)


class PCG_UVAutoSeams:
    """
    Finds seams automatically and writes them as an edge group, to feed UV Flatten's Seam Group.

    After LSCM last round, UV unwrapping still lacked this step: seams had to be given as an edge group by hand. In Houdini you can
    click edges in the viewport; ComfyUI has no such interaction -- so automatic seams are not a nice-to-have, they are the piece that makes the whole chain
    usable.

    **Seams have to satisfy two completely different properties at once:**

      1. Look good -- cut along creases, separate high-curvature areas, low distortion after flattening (heuristic)
      2. Be flattenable -- after cutting every piece **must be a disk**, otherwise LSCM has no solution at all (hard constraint)

    So the flow is: pick candidate seams first, then complete them with a topological algorithm. With Make Disks on, every piece is **guaranteed** to be a disk;
    the criterion is the Euler characteristic χ = V − E + F == 1 (V counts wedges, seam edges count twice), not "looks like one".

    Completion uses **tree-cotree**: cutting every edge outside the dual spanning tree always yields a disk (the faces form a tree),
    then repeatedly prune branches "connected by only one edge" to give most of them back. On a sphere it gets pruned to nothing -- that's not
    a bug, the sphere really needs one opening: first find the longest path inside, mark its two ends as unprunable,
    and after pruning exactly that path is left, effectively cutting a meridian automatically.

    Mode: `angle` cuts only creases; `charts` splits into charts by normal cone (the Smart UV Project approach) and cuts chart borders;
    `both` does both. Smaller Cone Angle = more charts, lower distortion -- measured on a sphere, the 90th percentile of distortion
    is 9.6 at 80° and drops to 1.8 at 45°.

    pcg100: `existing_islands` added at the end of Mode (Houdini's Splitting = Existing Islands: edges where existing uv
    is split are the starting point); Include / Exclude edges and Island Attribute match Houdini's Enforce / Avoid cuts.
    Houdini's default Curvature Based (grains + merging) is a different algorithm and is not faked.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only look for seams on these faces"),
            "output_group": _names("group", "edge", "seams"),
            "mode": (list(_uvs.MODES), {"default": "both"}),
            "min_angle": _f(45.0, 0.0, 180.0, 1.0),
            "cone_angle": _f(66.0, 1.0, 180.0, 1.0),
            "make_disks": ("BOOLEAN", {"default": True}),
            "output_chart_attribute": _names("attrib", "prim", ""),
            # pcg100 additions (Houdini UV Autoseam): Enforce / Avoid cuts, Splitting = Existing Islands
            "include_edges": _names("group", "edge", "", "These edges are always seams"),
            "exclude_edges": _names("group", "edge", "", "These edges are never seams"),
            "island_attribute": _names("attrib", "prim", "",
                                       "Integer attribute: cut between adjacent faces with different values"),
            "uv_attribute": _names("attrib", "vertex", "uv"),
            "connectivity_tolerance": ("FLOAT", {"default": 1e-6, "min": 0.0,
                                                 "max": 1.0, "step": 1e-6}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/uv"

    def run(self, geo, group, output_group, mode, min_angle, cone_angle,
            make_disks, output_chart_attribute, include_edges="",
            exclude_edges="", island_attribute="", uv_attribute="uv",
            connectivity_tolerance=1e-6):
        return (_uvs.auto_seams(geo, output_group, mode, min_angle,
                                cone_angle, make_disks, group,
                                output_chart_attribute, include_edges,
                                exclude_edges, island_attribute, uv_attribute,
                                connectivity_tolerance),)


class PCG_Voronoi2D:
    """
    Planar Voronoi diagram -- the dual of Delaunay. Scatter points in, get blocks out.

    Division of labour with Voronoi Fracture (PCG): that one is 3D **fracturing** (half-space cuts of a solid,
    producing fragments); this one is 2D **partitioning** (producing cell polygons and their border lines).
    The city-generation chain uses this one: Scatter -> Voronoi 2D (edges) ->
    PolyPath -> PolyExpand2D for road width -> the blocks are what's in between.

    **It does not "connect circumcentres into loops".** The textbook way connects the circumcentres of the triangles around each site in angular order,
    but cells of sites on the convex hull are **unbounded**: you'd need rays to infinity, intersection with the boundary, and handling circumcentres
    outside the boundary -- a pile of degenerate branches. Here half-plane clipping is used instead: the cell of site p = the boundary region
    left after one cut by the perpendicular bisector between p and each of its **Delaunay neighbours**.
    It rests on the theorem that a Voronoi cell is uniquely determined by its Delaunay neighbours, so on average only 6 cuts are needed.
    The benefit is that **unbounded cells never exist**; sites on the hull and inside take the same code path.

    The boundary region **must be convex** -- half-plane clipping only holds for convex polygons. So
    with Boundary = polygon convexity is checked and an error raised, instead of silently giving a self-intersecting result.
    For a concave boundary: compute with bounds first, then clip with Boolean / Clip.

    Output points are Voronoi vertices (new points) with no correspondence to the sites, so point attributes are not carried over;
    each cell gets a `site` prim attribute pointing back to the site's point number. Vertices shared by adjacent cells are fused,
    otherwise the output is a pile of independent polygons that PolyPath / Join can't connect --
    and "connecting into a road network" is exactly its main use.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only use these points as sites"),
            "plane": (list(_t2d.PLANE_MODES),),
            "output": (list(_v2d.OUTPUTS),),
            "boundary": (list(_v2d.BOUNDS),),
            "padding": _f(0.0, 0.0, 1e6, 0.01),
            **{k: _sec("Plane", v) for k, v in {
                "plane_origin_x": _f(0.0), "plane_origin_y": _f(0.0),
                "plane_origin_z": _f(0.0),
                "plane_normal_x": _f(0.0), "plane_normal_y": _f(1.0),
                "plane_normal_z": _f(0.0),
                "plane_distance": _f(0.0),
            }.items()},
            **{k: _sec("Local Attributes", v) for k, v in {
                "site_attribute": _names(
                    "attrib", "prim", "site", "Write the site's point number back onto each cell"),
                "interior_group": _names(
                    "group", "prim", "interior",
                    "With output=edges, the edges shared by two cells"),
                "fuse_tolerance": _f(1e-6, 0.0, 1e3, 1e-6),
                "hull_tolerance": _f(1e-12, 0.0, 1e-3, 1e-12),
                "on_failure": (list(_pex.FAILURE),),
            }.items()},
        }, "optional": {"bounds_geo": (GEO,)}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/scatter"

    def run(self, geo, group, plane, output, boundary, padding,
            plane_origin_x, plane_origin_y, plane_origin_z,
            plane_normal_x, plane_normal_y, plane_normal_z, plane_distance,
            site_attribute, interior_group, fuse_tolerance, hull_tolerance,
            on_failure, bounds_geo=None):
        return (_v2d.voronoi2d(
            geo, group, plane,
            (plane_origin_x, plane_origin_y, plane_origin_z),
            (plane_normal_x, plane_normal_y, plane_normal_z), plane_distance,
            output, boundary, padding, bounds_geo, fuse_tolerance,
            hull_tolerance, site_attribute, interior_group, on_failure),)


class PCG_ScatterVolume:
    """
    Scatters points **inside** closed geometry. Mirrors Houdini's Scatter + Volume.

    Only after finishing Voronoi Fracture last round did we notice the chain was broken: Scatter (PCG) scatters **surface** points,
    and using them as Voronoi seeds puts every cell against the shell, cutting out a pile of shell shards instead of solid chunks.

    `random` scatters in the bounding box and discards points outside the volume (rejection sampling); the distribution is truly random -- some sparse, some dense,
    Voronoi pieces vary widely in size, like natural breakage; `grid` is a jittered regular lattice, pieces are similar in size,
    like man-made cuts.

    Hit rate = volume / bounding box volume, which for a thin slanted rod can be a few percent, so it **estimates while scattering and
    tops up in batches**, rather than scattering count/hit-rate at once -- the hit rate isn't known in advance, and a wrong estimate gives either too few
    or ten times too many.

    With Min Distance > 0, Poisson-disk filtering: grid dart throwing, O(n) not O(n²).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only use the volume enclosed by these faces"),
            "mode": (list(_vsc.MODES),),
            "count": _i(100, 0, 1 << 22),
            "spacing": _f(0.1, 1e-6, 1e6, 0.01),
            "jitter": _f(1.0, 0.0, 1.0, 0.01),
            "min_distance": _f(0.0, 0.0, 1e6, 0.01),
            "rand_seed": _i(0, 0, 1 << 31),
            "ray_directions": _i(3, 1, 3),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("points",)
    FUNCTION = "run"; CATEGORY = CAT + "/scatter"

    def run(self, geo, group, mode, count, spacing, jitter, min_distance,
            rand_seed, ray_directions):
        return (_vsc.scatter_volume(geo, mode, count, spacing, jitter,
                                    min_distance, rand_seed, group,
                                    ray_directions),)


class PCG_GroupInside:
    """
    Builds a group by "inside the second geometry input or not". Mirrors the Bounding Object of Houdini's Group SOP.

    The test is ray parity: shoot a ray from the point in one direction, count how many times it crosses the surface; odd means inside. The implementation reuses
    `spatial.ray_cast` -- it only returns the nearest hit, so **after a hit the origin is moved slightly past the hit point
    and the ray is cast again**, until it misses. No need to build a separate "return all hits" intersection routine.

    **Ray Directions defaults to 3.** When a ray grazes exactly an edge or a vertex, that crossing gets counted as
    0 or 2, flipping the parity; on axis-aligned meshes this is not a rare event. Three uncorrelated
    oblique directions vote, and the chance of all hitting the same degenerate spot is negligible.

    (A pitfall worth recording: those three directions must not have small integer ratios. The first version used (1,1,1)/√3,
    which is exactly a cube's body diagonal; shot from the centre it hits a vertex exactly, bouncing at that corner 64 times
    without getting out.)
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "volume": (GEO,),
            "cls": (["point", "prim"],),
            "group_name": _names("group", "point", "inside"),
            "invert": ("BOOLEAN", {"default": False}),
            "ray_directions": _i(3, 1, 3),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/group"

    def run(self, geo, volume, cls, group_name, invert, ray_directions):
        nm = str(group_name).strip()
        if not nm:
            raise ValueError("Group Name is empty.")
        if geo is None:
            return (Geometry(),)
        Q = (geo.get(POINT, "P") if cls == "point"
             else ops.prim_centers(geo))
        if Q is None or not len(Q):
            g = geo.copy(); g.set_group(cls, nm, np.zeros(geo.count(cls), bool))
            return (g,)
        m = _ins.inside_mesh(Q, volume, "", ray_directions)
        g = geo.copy()
        g.set_group(cls, nm, ~m if invert else m)
        return (g,)
