"""
Attribute nodes: create, promote, transfer, randomize, wrangle ...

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



class PCG_Normal:
    """
    Mirrors Houdini's Normal SOP.

    point  smooth point normals, one normal per point -- hard edges are impossible
    vertex one normal per corner, grouped by cusp_angle -- the only way to get hard edges
    prim   one normal per face, for computations like copy/align, not for shading
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "add_to": (["point", "vertex", "prim", "detail"],),
            "cusp_angle": _f(60.0, 0.0, 180.0, 1.0),
        }, "optional": {"group": _group(),
                        # pcg98 addition; the first = the area weighting used all along
                        "weighting": (list(ops.NORMAL_WEIGHTS),),
                        # pcg100 addition, default = previous behaviour (see ops.normal_sop)
                        "group_type": (list(ops.NORMAL_GROUP_TYPES),),
                        "normal_name": ("STRING", {"default": "N"}),
                        "compute_normals": ("BOOLEAN", {"default": True}),
                        "keep_zero": ("BOOLEAN", {"default": False}),
                        "make_unit": ("BOOLEAN", {"default": False}),
                        "reverse": ("BOOLEAN", {"default": False})}}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, add_to, cusp_angle, group="", weighting="by_face_area",
            group_type="guess", normal_name="N", compute_normals=True,
            keep_zero=False, make_unit=False, reverse=False):
        return (ops.normal_sop(geo, add_to, cusp_angle, group, weighting,
                               group_type, normal_name, compute_normals,
                               keep_zero, make_unit, reverse),)


class PCG_AttribDelete:
    """
    Mirrors Houdini's Attribute Delete.

    Names accept wildcards: `uv*` matches those starting with uv, `* ^P ^N` means everything except P and N.
    Leaving a field empty = that class is untouched (watch out with invert: empty does not mean "select all").
    Point P is always kept -- without positions it is not geometry.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "point": _names("attrib", "point", hint="e.g. N Cd uv*"),
            "vertex": _names("attrib", "vertex"),
            "prim": _names("attrib", "prim"),
            "detail": _names("attrib", "detail"),
            "delete_non_selected": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, point, vertex, prim, detail, delete_non_selected):
        return (ops.delete_attribs(geo, point, vertex, prim, detail,
                                   delete_non_selected),)


class PCG_AttribPromote:
    """
    Mirrors Houdini's Attribute Promote SOP: moves attributes between point / vertex / prim /
    detail.

    The four classes combine pairwise into 16 directions; internally this is not one branch per direction, but first building a
    **(source element, target element) correspondence table** and then doing a grouped reduction -- in the expanding direction each target maps to exactly one
    source, and a reduction method applied to one element is that element itself, so expansion and reduction share one path.
    Piece Attribute then just means "switch the grouping key from the target element to the piece it belongs to".

    original_name accepts patterns (`uv*` / `* ^P`) to move a batch at once; a `*` in new_name is
    replaced by the original attribute name, which helps with batch renaming.

    Houdini also has Array of All / Unique Values, not done here: they produce **variable-length array attributes**,
    while attributes in this model are always fixed-size (N,C) arrays (see the design notes in geo/core.py).
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "original_name": _names("attrib", "prim", "Cd",
                                    "accepts patterns: uv* / * ^P"),
            "original_class": (["point", "vertex", "prim", "detail"],),
            "new_class": (["prim", "point", "vertex", "detail"],),
            "method": (["average", "maximum", "minimum", "sum", "mode",
                        "median", "sum_of_squares", "root_mean_square",
                        "first_match", "last_match"],),
            "delete_original": ("BOOLEAN", {"default": True}),

            **{k: _sec("Piece Attribute", v, gate=(k == "use_piece"))
               for k, v in {
                   "use_piece": ("BOOLEAN", {"default": False}),
                   "piece_attribute": _names(
                       "attrib", "prim", "name",
                       "read from New Class, must be integer or string; reduces per piece instead of per element"),
               }.items()},

            **{k: _sec("Change New Name", v, gate=(k == "change_new_name"))
               for k, v in {
                   "change_new_name": ("BOOLEAN", {"default": False}),
                   "new_name": ("STRING", {"default": "",
                                           "tooltip": "If it contains *, * is replaced by the original attribute name"}),
               }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, original_name, original_class, new_class, method,
            delete_original, use_piece, piece_attribute,
            change_new_name, new_name):
        return (_prom.promote(
            geo, original_name, original_class, new_class, method,
            piece_attribute if use_piece else "",
            new_name if change_new_name else "",
            delete_original),)


class PCG_AttribTransfer:
    """
    Mirrors Houdini's Attribute Transfer.

    "What to blend" and "how much to blend" are two independent quantities: the sample count + kernel decide the blended target value,
    Blend Width decides how it transitions between that value and the original. Blend Width = 0 is a hard switch --
    fully replaced within the threshold, untouched beyond it.

    String attributes and groups cannot be weighted-averaged; they always take the nearest source element.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "dest": (GEO,), "source": (GEO,),
            "dest_group": _group("Points on the target to be painted"),
            "source_group": _group("Points on the source that take part in sampling"),

            **{k: _sec("Attributes", v) for k, v in {
                "point_attributes": _names("attrib", "point", "Cd"),
                "prim_attributes": _names("attrib", "prim", ""),
                "detail_attributes": _names("attrib", "detail", ""),
                "point_groups": ("STRING", {"default": "", "is_group": True}),
                "prim_groups": ("STRING", {"default": "", "is_group": True}),
            }.items()},

            **{k: _sec("Conditions", v) for k, v in {
                "distance_threshold": _f(1.0, 0.0, 1e6, 0.01),
                "blend_width": _f(0.0, 0.0, 1e6, 0.01),
                "max_sample_count": _i(1, 1, 4096),
                "kernel": (list(_xfr.KERNELS),),
                "match_attribute": _names(
                    "attrib", "point", "", "Pair only where this attribute is equal on both sides"),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, dest, source, dest_group, source_group,
            point_attributes, prim_attributes, detail_attributes,
            point_groups, prim_groups, distance_threshold, blend_width,
            max_sample_count, kernel, match_attribute):
        return (_xfr.attribute_transfer(
            dest, source, dest_group, source_group,
            point_attributes, prim_attributes, detail_attributes,
            point_groups, prim_groups, distance_threshold, blend_width,
            max_sample_count, kernel, match_attribute),)


# ============================================================ Wrangle
class PCG_Wrangle:
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "run_over": (["point", "prim", "vertex", "detail"],),
            "code": ("STRING", {"multiline": True, "code_hl": True, "default":
                                "@P.y = sin(length(@P) * 0.5) * 2.0"}),
            "group": _group(),
            "rand_seed": _i(0, 0, 1 << 31),
            # Parameter values for ch("x") in the code, maintained automatically by the frontend after scanning the code.
            # Uses a fixed JSON string instead of adding input sockets to the node dynamically --
            # dynamically added sockets change widget indices, and parameters shift wholesale when the workflow is restored.
            "ch_params": ("STRING", {"default": "{}", "ch_store": True}),
        }, "optional": {
            # Mirrors the four inputs of a Houdini Wrangle. Code accesses them by index, e.g. point(1, "P", i),
            # npoints(2), getbbox_size(3); without an index it is input 0.
            "geo1": (GEO,), "geo2": (GEO,), "geo3": (GEO,),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, run_over, code, group, rand_seed, ch_params="{}",
            geo1=None, geo2=None, geo3=None):
        import json
        try:
            chd = json.loads(ch_params) if ch_params.strip() else {}
        except (ValueError, AttributeError):
            chd = {}
        return (wrangle.run_wrangle(geo, code, run_over, rand_seed,
                                    group=group, ch_params=chd,
                                    inputs=[geo, geo1, geo2, geo3]),)


# ============================================================ image -> geometry
class PCG_AttribFromMap:
    """
    Mirrors Houdini's Attribute from Map. Samples an image by uv and writes it as an attribute.

    **This is the main entry of the "AI -> PCG" half.** Up to the previous batch the chain only went one way: geometry ->
    Render Pass -> Control Image -> diffusion model. For the image a sampler produces to get back onto geometry,
    there used to be only Heightfield from Image, and it could only make heightfields.

    ━━ uv lives on vertices; writing it to points is **ambiguous**
    At a uv seam one point is shared by two uv islands, so it has two uvs. Hence:

        class = vertex   uses that vertex's uv directly, zero ambiguity. **Recommended**
        class = point    takes the uv of the point's first incident vertex
        class = prim     takes the average uv of all the face's vertices

    point takes "the first" rather than the average because averaging u=0 and u=1 on a seam gives 0.5 --
    sampling the middle of the texture, wrong and without an error. The node counts how many points lie on seams and puts it in
    the info output, so the "dirty ring along the seam" symptom at least has a number to check.

    ━━ Remember to turn on srgb_to_linear when using an image as **numeric values**
    A diffusion model's output is meant for the screen; an encoded 0.5 is physically only 0.214. Passing it on as colour
    is fine, but used as displacement height / density / pscale it is off by more than 2x.

    ━━ Bilinear is **exact** inside the image
    Bilinear interpolation reconstructs a+bu+cv+d·uv without error; measured interior error 5e-8 (the precision of the float32 uv attribute
    itself). Half a pixel at the border is the clamp zone and gets flattened there -- that is a boundary condition, not
    an interpolation error.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cop": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "class": (list(_fmp.CLASSES),),
            "name": _names("attrib", "point", "Cd"),
            "channels": ("STRING", {"default": "", "tooltip":
                                    "empty = all channels; \"0\" / \"0,2\" picks the given channels"}),
            "decode": (list(_fmp.DECODES), {"tooltip":
                       "choose srgb_to_linear when using the image as numeric values (displacement/density)"}),
            "filter": (list(_fmp.FILTERS),),
            "border": (list(_fmp.BORDERS),),
            "scale": _f(1.0, -1e6, 1e6, 0.01),
            "offset": _f(0.0, -1e6, 1e6, 0.01),
            "blend": _f(1.0, 0.0, 1.0, 0.01),
            "uv_attrib": _sec("UV", _names("attrib", "vertex", "uv")),
            "uv_from": _sec("UV", (list(_fmp.UV_SOURCES),)),
            "uv_scale_u": _sec("UV", _f(1.0, -1e4, 1e4, 0.1)),
            "uv_scale_v": _sec("UV", _f(1.0, -1e4, 1e4, 0.1)),
            "uv_offset_u": _sec("UV", _f(0.0, -1e4, 1e4, 0.01)),
            "uv_offset_v": _sec("UV", _f(0.0, -1e4, 1e4, 0.01)),
            "group": _group(),
        }}
    RETURN_TYPES = (GEO, "STRING"); RETURN_NAMES = ("geo", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, cop, layer, **kw):
        cls = kw.pop("class")
        g, info = _fmp.attribute_from_map(geo, cop, layer=layer, cls=cls, **kw)
        txt = (f"{info.get('count', 0)} elements, {info.get('components', 0)} components"
               + (f", {info['seam_points']} points on uv seams"
                  if info.get("seam_points") else ""))
        return (g, txt)


class PCG_AttribFromCamera:
    """
    Projects an image onto geometry **through a camera** -- an attribute + two groups.

    **The control-flow hub of the AI -> procedural direction.** The Attribute from Map family is all in UV space,
    so turning an AI-made mask into a point group used to take
    `UV Backproject -> Attribute from Map -> threshold grouping`, three nodes, and it required the geometry
    to **already have UVs**. This node needs a single wire and does not go through UV space -- freshly imported AI
    meshes usually have no UVs.

        Render Pass -> diffusion model -> Attrib from Camera -> mask_group
        → Blast / Voronoi Fracture / PolyExtrude / Scatter

    The AI only decides "where"; everything after it is deterministic procedural operators.

    ━━ Difference from "using the camera as a UV projection": **visibility**
    Planar/camera projection knows nothing about occlusion; paint the front of a sphere red and the back gets painted red too, discovered only after turning around.
    Here it is a four-level ladder:

        all       no test (for when you want it to go through)
        frustum   inside the frame + in front of the camera
        front     plus facing
        full      plus occlusion (default)

    The occlusion criterion is **element id or depth**: rasterization gives the visible triangle id per pixel for free;
    if the triangle at the pixel is exactly the one containing the point, it is on the visible surface, no bias needed; only on a mismatch
    does it fall back to depth comparison. Measured (convex sphere, 256² frame, guard=0): depth-only at facing_min=0.1
    still misjudges 4 front-facing points, element+depth 0.

    ━━ facing_min defaults to 0.1, not 0
    Lowering it further, the remaining misjudgements come from "the point's pixel was never covered" -- a polygonal sphere's silhouette is an inscribed
    polygon, smaller than the true sphere, so the outermost ring of points falls outside the rasterized area anyway. And samples at grazing angles
    should not be trusted anyway.

    ━━ depth_bias is a fraction **relative to the bounding-sphere radius**
    Unlike UV Backproject's world units (that one defaults to 0.02, tuned for objects normalized to 1).
    Imported AI meshes have no predictable scale at all; the same absolute value on models of radius 0.001 and 1000
    would judge everything visible on one and nothing visible on the other.

    ━━ The two groups are the point
    `visible_group` = the part this camera can see (multi-camera coverage check).
    `mask_group` = the part whose sampled value passes the threshold; **wherever the AI paints, this moves**. The threshold tests the value written to the
    attribute (after scale / offset), so the number you see in the panel is the one being tested.

    ━━ missing: what to do with elements that cannot be seen
    `keep` keeps the original value (what multi-camera accumulation needs: the second camera should not erase what the first painted),
    `zero` writes 0, `value` writes the given value.

    ━━ Occlusion is always computed with **the whole geometry**, not limited by group
    group limits "what gets written", not "who blocks whom". Something physically blocking you does not vanish because you did not
    select it.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cam": (CAM,),
            "cop": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "class": (list(_cpj.CLASSES),),
            "name": _names("attrib", "point", "Cd"),
            "channels": ("STRING", {"default": "", "tooltip":
                                    "empty = all channels; \"0\" / \"0,2\" picks the given channels"}),
            "decode": (list(_fmp.DECODES), {"tooltip":
                       "choose srgb_to_linear when using the image as numeric values (displacement/density)"}),
            "filter": (list(_fmp.FILTERS),),
            "border": (list(_fmp.BORDERS),),
            "scale": _f(1.0, -1e6, 1e6, 0.01),
            "offset": _f(0.0, -1e6, 1e6, 0.01),
            "blend": _f(1.0, 0.0, 1.0, 0.01),

            "visibility": _sec("Visibility", (list(_cpj.VISIBILITY),)),
            "occlusion": _sec("Visibility", (list(_cpj.OCCLUSION),)),
            "facing_min": _sec("Visibility",
                               _f(_cpj.FACING_MIN, -1.0, 1.0, 0.01)),
            "depth_bias": _sec("Visibility",
                               _f(_cpj.DEPTH_BIAS, 0.0, 10.0, 0.001)),
            "silhouette_guard": _sec("Visibility", _i(1, 0, 64)),
            "border_margin": _sec("Visibility", _f(0.0, 0.0, 0.49, 0.01)),
            "normal_attrib": _sec("Visibility",
                                  _names("attrib", "point", "N")),

            "missing": _sec("Missing", (list(_cpj.MISSING),)),
            "missing_value": _sec("Missing", _f(0.0, -1e6, 1e6, 0.01)),

            "visible_group": _sec("Groups", ("STRING", {"default": ""})),
            "mask_group": _sec("Groups", ("STRING", {"default": ""})),
            "threshold": _sec("Groups", _f(0.5, -1e6, 1e6, 0.01)),
            "threshold_channel": _sec("Groups", _i(0, 0, 63)),
            "uv_name": _sec("Groups", ("STRING", {"default": "", "tooltip":
                            "if non-empty, the projected screen uv is also written as an attribute"})),
            "group": _group(),
        }}
    RETURN_TYPES = (GEO, "INT", "FLOAT", "STRING")
    RETURN_NAMES = ("geo", "visible", "coverage", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, cam, cop, layer, **kw):
        cls = kw.pop("class")
        g, info = _cpj.project_attribute(geo, cam, cop, layer=layer, cls=cls,
                                         **kw)
        txt = (f"{info['visible']}/{info['total']} visible "
               f"({info.get('coverage', 0.0) * 100:.1f}%)  "
               f"out of frame {info.get('out_frame', 0)}  "
               f"back-facing {info.get('back_facing', 0)}  "
               f"occluded {info.get('occluded', 0)}")
        return (g, int(info["visible"]), float(info.get("coverage", 0.0)), txt)


class PCG_ExtractCentroid:
    """
    Mirrors Houdini's Extract Centroid SOP: condenses each piece of geometry into one point.

    Pieces use the same implementation as For-Each Begin (geo/pieces.py), so the two nodes always agree
    on "how many pieces there are".

    Center of Mass is **area-weighted**: a point average is biased by mesh density -- for the same box,
    with one face subdivided into 100 segments and the other five a single quad each, the point average leans noticeably toward the subdivided face.
    (Houdini computes the volume centroid for closed pieces; here it is always the surface area centroid; on symmetric parts the two
    coincide; asymmetric solid pieces will differ.)
    """

    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "run_over": (["pieces", "primitives", "points", "connectivity",
                          "detail"],),
            "piece_attribute": _names("attrib", "prim", "name"),
            "piece_elements": (["primitives", "points"],),
            "method": (["center_of_mass", "bounding_box", "average_position"],),
            "output": (["points", "attribute"],),
            "group": _group("Only split within these elements; empty = all"),

            **{k: _sec("Attribute Output", v, gate=(k == "use_attrib_out"))
               for k, v in {
                   "use_attrib_out": ("BOOLEAN", {"default": True}),
                   "attribute_name": ("STRING", {"default": "centroid"}),
               }.items()},

            **{k: _sec("Transfer", v, gate=(k == "use_transfer")) for k, v in {
                "use_transfer": ("BOOLEAN", {"default": False}),
                "transfer_attributes": _names("attrib", "prim", "",
                                              "carry these attributes onto the output points"),
                "transfer_groups": _names("group", "prim", ""),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, run_over, piece_attribute, piece_elements, method,
            output, group, use_attrib_out, attribute_name,
            use_transfer, transfer_attributes, transfer_groups):
        return (centroid.extract_centroid(
            geo, run_over, piece_attribute, piece_elements, method, output,
            attribute_name if use_attrib_out else None,
            transfer_attributes if use_transfer else "",
            transfer_groups if use_transfer else "", group),)


class PCG_AttribNoise:
    """
    Mirrors Houdini's Attribute Noise. Comes with a vectorized noise library.

    The noise is **a function of position**: the random values at lattice points come from a hash of integer lattice coordinates, with no state and no
    pre-generated permutation table. So the same world coordinate always samples the same value, and two pieces of geometry match at the seam.

    Noise Along Vector on + push along N, and a Grid becomes terrain -- that is how "mountains" are made.
    The three Fractal modes differ in "where detail is added": standard (fBm) is equally rough everywhere; terrain and
    hybrid_terrain **multiply** the octaves, so high places get ever more rugged and valley floors get flattened, more like eroded terrain.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "attribute_class": (list(_an.CLASSES),),
            "attribute_names": _names("attrib", "point", "P"),
            "use_x": ("BOOLEAN", {"default": True}),
            "use_y": ("BOOLEAN", {"default": True}),
            "use_z": ("BOOLEAN", {"default": True}),
            "noise_along_vector": ("BOOLEAN", {"default": False}),
            "vector_attribute": _names("attrib", "point", "N"),
            "blend": _f(1.0, 0.0, 1.0, 0.01),

            **{k: _sec("Noise Value", v) for k, v in {
                "operation": (list(_an.OPERATIONS),),
                "range_values": (list(_an.RANGES),),
                "amplitude": _f(0.25, -1e6, 1e6, 0.01),
            }.items()},

            **{k: _sec("Value Correction", v,
                       gate=(k == "use_value_correction")) for k, v in {
                "use_value_correction": ("BOOLEAN", {"default": False}),
                "bias": _f(0.5, 0.001, 0.999, 0.01),
                "gain": _f(0.5, 0.001, 0.999, 0.01),
            }.items()},
            **{k: _sec("Value Correction", v,
                       gate=(k == "use_remap_ramp")) for k, v in {
                "use_remap_ramp": ("BOOLEAN", {"default": False}),
                "remap_ramp": ("STRING", {"default": "0:0  0.5:0.25  1:1"}),
                "ramp_mode": (list(_an.RAMP_MODES),),
            }.items()},
            **{k: _sec("Value Correction", v) for k, v in {
                "use_clamp_min": ("BOOLEAN", {"default": False}),
                "clamp_min": _f(0.0),
                "use_clamp_max": ("BOOLEAN", {"default": False}),
                "clamp_max": _f(1.0),
            }.items()},

            **{k: _sec("Noise Pattern", v) for k, v in {
                # pcg100 s6: Manhattan / Chebyshev Cellular appended at the end of the menu (NOISE_TYPES_X)
                "noise_type": (list(_an.NOISE_TYPES_X),),
                "location_attribute": _names("attrib", "point", "P"),
                "element_size_x": _f(1.0, 1e-6, 1e6, 0.01),
                "element_size_y": _f(1.0, 1e-6, 1e6, 0.01),
                "element_size_z": _f(1.0, 1e-6, 1e6, 0.01),
                "offset_x": _f(0.0), "offset_y": _f(0.0), "offset_z": _f(0.0),
                "rand_seed": _i(0, 0, 1 << 31),
            }.items()},
            **{k: _sec("Noise Pattern", v, gate=(k == "use_vexpression"))
               for k, v in {
                "use_vexpression": ("BOOLEAN", {"default": False}),
                "vexpression": ("STRING", {
                    "default": "set(0, @P.y * 0.1, 0)", "code_hl": True,
                    "tooltip": "Compute one vector per element and add it to Offset"}),
            }.items()},

            **{k: _sec("Animation", v, gate=(k == "use_animation"))
               for k, v in {
                "use_animation": ("BOOLEAN", {"default": False}),
                "noise_time": _f(0.0, -1e6, 1e6, 0.01),
                "time_element_size": _f(1.0, 1e-6, 1e6, 0.01),
            }.items()},

            **{k: _sec("Fractal", v) for k, v in {
                "fractal": (list(_an.FRACTALS),),
                "octaves": _i(3, 1, 16),
                "lacunarity": _f(2.0, 1.0, 16.0, 0.01),
                "roughness": _f(0.5, 0.0, 1.0, 0.01),
                "fractal_offset": _f(0.7, -4.0, 4.0, 0.01),
            }.items()},

            **{k: _sec("Warping", v) for k, v in {
                "warp": _f(0.0, -1e6, 1e6, 0.01),
                "warp_element_size": _f(1.0, 1e-6, 1e6, 0.01),
                "warp_octaves": _i(1, 1, 8),
            }.items()},

            **{k: _sec("Post-Process", v) for k, v in {
                "post_absolute": ("BOOLEAN", {"default": False}),
                "post_invert": ("BOOLEAN", {"default": False}),
                "use_normalize": ("BOOLEAN", {"default": False}),
                "normalize_min": _f(0.0),
                "normalize_max": _f(1.0),
            }.items()},
        }, "optional": {
            # ── pcg100 s6 addition (Houdini Attribute Noise), default = previous behaviour
            "blend_attribute": _names("attrib", "point", ""),
            "attribute_type": (list(_an.ATTRIB_TYPES),),
            "min_value": _f(0.0), "max_value": _f(1.0),
            "middle_value": _f(0.0), "range_length": _f(1.0),
            "gamma": _f(1.0, 0.001, 100.0, 0.01),
            "contrast": _f(1.0, 0.0, 100.0, 0.01),
            "make_unit_length": ("BOOLEAN", {"default": False}),
            "recompute_normals": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, group, attribute_class, attribute_names, use_x, use_y,
            use_z, noise_along_vector, vector_attribute, blend, operation,
            range_values, amplitude, use_value_correction, bias, gain,
            use_remap_ramp, remap_ramp, ramp_mode, use_clamp_min, clamp_min,
            use_clamp_max, clamp_max, noise_type, location_attribute,
            element_size_x, element_size_y, element_size_z, offset_x,
            offset_y, offset_z, rand_seed, use_vexpression, vexpression,
            use_animation, noise_time, time_element_size, fractal, octaves,
            lacunarity, roughness, fractal_offset, warp, warp_element_size,
            warp_octaves, post_absolute, post_invert, use_normalize,
            normalize_min, normalize_max,
            blend_attribute="", attribute_type="auto", min_value=0.0,
            max_value=1.0, middle_value=0.0, range_length=1.0, gamma=1.0,
            contrast=1.0, make_unit_length=False, recompute_normals=False):
        return (_an.attribute_noise(
            geo, group, attribute_class, attribute_names, use_x, use_y, use_z,
            noise_along_vector, vector_attribute, operation, range_values,
            amplitude, noise_type, location_attribute,
            (element_size_x, element_size_y, element_size_z),
            (offset_x, offset_y, offset_z),
            vexpression if use_vexpression else "",
            use_animation, noise_time, time_element_size,
            fractal, octaves, lacunarity, roughness, fractal_offset,
            warp, warp_element_size, warp_octaves,
            rand_seed, blend, use_value_correction, bias, gain,
            use_remap_ramp, remap_ramp, ramp_mode,
            post_absolute, post_invert, use_normalize, normalize_min,
            normalize_max, use_clamp_min, clamp_min, use_clamp_max,
            clamp_max, blend_attribute, min_value, max_value, middle_value,
            range_length, gamma, contrast, attribute_type, make_unit_length,
            recompute_normals),)


class PCG_Measure:
    """
    Mirrors Houdini's Measure: measures area / perimeter / volume / curvature.

    Area uses the Newell area vector, not a fan triangulation summing absolute values -- the latter double-counts the folded
    parts of concave polygons and comes out too large. Volume uses the same formula: a cone from any point,
    V = (1/3)(area vector · v0); summed over a closed mesh it is exactly the enclosed volume, independent of the reference point.

    Visualized Range defaults to **median ± MAD**, not min/max: one distorted face can squash the
    min/max colour scale into a single flat colour, while MAD is insensitive to outliers; most elements fall into distinguishable
    colour bands and the outliers hit the two ends -- exactly the picture you want when hunting for them.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "element_type": (list(_ms.ELEMENTS),),
            "measurement": (list(_ms.MEASURES),),
            "accumulate": (list(_ms.ACCUMULATE),),
            "position_attribute": _names("attrib", "point", "P"),

            **{k: _sec("Visualized Range", v) for k, v in {
                "use_min": ("BOOLEAN", {"default": False}),
                "min_value": _f(-1.0),
                "use_max": ("BOOLEAN", {"default": False}),
                "max_value": _f(1.0),
                "use_width": ("BOOLEAN", {"default": True}),
                "width": _f(6.0, 0.0, 1e6, 0.1),
                "width_mode": (list(_ms.WIDTH_MODES),),
                "center": (list(_ms.CENTERS),),
                "color_ramp": (list(_ms.RAMPS),),
                "custom_ramp": ("STRING", {
                    "default": "0:0,0,0.5  0.5:0.9,0.9,0.9  1:0.8,0,0",
                    "tooltip": "Used when color_ramp is custom. position:r,g,b"}),
                "ramp_mode": (list(_ms.RAMP_MODES),),
                "color_attribute": ("STRING", {"default": ""}),
            }.items()},

            **{k: _sec("Output", v) for k, v in {
                "attribute_name": ("STRING", {"default": "area"}),
                "total_attribute": ("STRING", {"default": ""}),
                "range_group": ("STRING", {"default": ""}),
                "bake_range": ("BOOLEAN", {"default": False}),
                "remap_min": _f(0.0),
                "remap_max": _f(1.0),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, group, element_type, measurement, accumulate,
            position_attribute, use_min, min_value, use_max, max_value,
            use_width, width, width_mode, center, color_ramp, custom_ramp,
            ramp_mode, color_attribute, attribute_name, total_attribute,
            range_group, bake_range, remap_min, remap_max):
        return (_ms.measure(
            geo, group, element_type, measurement, accumulate,
            position_attribute, attribute_name, total_attribute, range_group,
            use_min, min_value, use_max, max_value, use_width, width,
            width_mode, center, color_ramp, custom_ramp, ramp_mode,
            color_attribute, bake_range, remap_min, remap_max),)



# ============================================================ attribute basics
class PCG_AttribCreate:
    """
    Mirrors Houdini's Attribute Create: creates an attribute and writes a value.

    With a non-empty group it **only writes the selected elements** and the rest keep their values -- the most common way of "tagging part
    of the elements". With Use Expression on, the value comes from a one-line wrangle expression (`@P.y`, `@ptnum % 3`),
    evaluated per element.

    The point of this node is that **the graph shows what was done**: with five Wrangles mixed into a chain of nodes,
    coming back two weeks later you have to open each one and read the code; a named node is documentation.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only write these elements"),
            "attribute_class": (list(_ao.CLASSES),),
            "name": _names("attrib", "point", "attrib", "several can be given, space-separated"),
            "attribute_type": (list(_ao.TYPES),),
            "size": _i(1, 1, 4),
            "value_x": _f(0.0), "value_y": _f(0.0),
            "value_z": _f(0.0), "value_w": _f(0.0),
            "string_value": ("STRING", {"default": ""}),
            "use_expression": ("BOOLEAN", {"default": False}),
            "expression": ("STRING", {"default": "@P.y", "code_hl": True}),
            "only_if_missing": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, group, attribute_class, name, attribute_type, size,
            value_x, value_y, value_z, value_w, string_value, use_expression,
            expression, only_if_missing):
        return (_ao.create(geo, name, attribute_class, attribute_type, size,
                           (value_x, value_y, value_z, value_w), string_value,
                           expression if use_expression else "", group,
                           only_if_missing),)


class PCG_AttribCopy:
    """
    Mirrors Houdini's Attribute Copy: copies attributes from another geometry by **element index**.

    Division of labour with Attribute Transfer: Copy requires the elements on both sides to **already correspond** (the same geometry
    split into two branches, each computing something, then merged back), one to one by index; once the topology has changed the indices no longer match,
    and then either attach an id and match by id, or use Transfer to match by distance.

    Elements whose index is beyond the source range **keep their values** rather than getting 0 -- filling 0 would make an error like "the two sides have different element counts"
    look like the data itself has a patch of zeros, which is very hard to track down.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "dest": (GEO,), "source": (GEO,),
            "group": _group("Only write these elements of the target"),
            "attribute_class": (list(_ao.CLASSES),),
            "attributes": _names("attrib", "point", "Cd"),
            "groups": ("STRING", {"default": "", "is_group": True}),
            "use_match_attribute": ("BOOLEAN", {"default": False}),
            "match_attribute": _names("attrib", "point", "id"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, dest, source, group, attribute_class, attributes, groups,
            use_match_attribute, match_attribute):
        return (_ao.copy(dest, source, attributes, attribute_class,
                         match_attribute if use_match_attribute else "",
                         group, groups),)


class PCG_AttribRename:
    """
    Mirrors Houdini's Attribute Rename. Write `old:new`, several pairs separated by spaces.

    Wildcards are supported: `uv*:tex*` turns uv1 -> tex1 and uvSet -> texSet; the part matched by `*`
    is carried as is onto the `*` of the new name. With Rename Groups on it renames groups instead of attributes --
    the operation is identical, and splitting it into two nodes would only mean remembering two places.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "attribute_class": (list(_ao.CLASSES),),
            "rename": ("STRING", {"default": "old:new",
                                  "tooltip": "old:new, several pairs separated by spaces"}),
            "rename_groups": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, attribute_class, rename, rename_groups):
        return (_ao.rename(geo, rename, attribute_class, rename_groups),)


class PCG_AttribCast:
    """
    Mirrors Houdini's Attribute Cast: changes an attribute's storage type.

    float64 is more precise but doubles memory, int32 halves it, string is handy for tagging. Float to integer
    **rounds** rather than truncates: 2.9 becomes 3, not 2 -- truncation makes it easier to think upstream computed it wrong.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "attribute_class": (list(_ao.CLASSES),),
            "attributes": _names("attrib", "point", "*"),
            "to_type": (list(_ao.CAST_TYPES),),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, attribute_class, attributes, to_type):
        return (_ao.cast(geo, attributes, attribute_class, to_type),)


class PCG_AttribRandomize:
    """
    Mirrors Houdini's Attribute Randomize. Add variation to pscale / orient after scattering,
    otherwise a field of copies looks like a military parade.

    **direction is not "randomize each of the three components, then normalize"**: that gives directions denser at the corners
    of the cube, and a field of orientations shows a diagonal bias. Uniform on the sphere has to be uniform in cos (Archimedes' projection),
    and the same inside a cone. Fully random orient uses Shoemake's method of building a quaternion directly from three uniform numbers, strictly uniform
    on SO(3); three random Euler angles are not uniform and pile up near the poles.

    The random stream is taken by id attribute (if a name is given), so upstream additions, deletions and sorting do not affect it.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "attribute_class": (list(_ao.CLASSES),),
            "name": _names("attrib", "point", "pscale"),
            "mode": (list(_arn.MODES),),
            "combine": (list(_arn.COMBINE),),
            "rand_seed": _i(0, 0, 1 << 31),
            "id_attribute": _names("attrib", "point", "",
                                   "take the random stream by it; empty = by element number"),

            **{k: _sec("Value", v) for k, v in {
                "distribution": (list(_arn.DISTRIBUTIONS),),
                "dimensions": _i(1, 1, 4),
                "min_x": _f(0.0), "min_y": _f(0.0),
                "min_z": _f(0.0), "min_w": _f(0.0),
                "max_x": _f(1.0), "max_y": _f(1.0),
                "max_z": _f(1.0), "max_w": _f(1.0),
                "mean": _f(0.5), "stddev": _f(0.25, 0.0),
                "exponent": _f(2.0, 0.01, 100.0, 0.01),
            }.items()},

            **{k: _sec("Direction / Orient", v) for k, v in {
                "shape": (list(_arn.SHAPES),),
                "axis_x": _f(0.0), "axis_y": _f(1.0), "axis_z": _f(0.0),
                "cone_angle": _f(45.0, 0.0, 180.0, 1.0),
                "angle_min": _f(0.0, -3600.0, 3600.0, 1.0),
                "angle_max": _f(360.0, -3600.0, 3600.0, 1.0),
                "length_min": _f(1.0), "length_max": _f(1.0),
            }.items()},
        }, "optional": {
            # ── pcg100 s6 addition (Houdini's Two Values / Uniform (Discrete) /
            #    Custom Discrete / Global Scale), default = previous behaviour
            "prob_b": _sec("Value", _f(0.5, 0.0, 1.0, 0.01)),
            "step_size": _sec("Value", _f(1.0, 0.0, 1e6, 0.01)),
            "value_list": _sec("Value", ("STRING", {
                "default": "0\n1", "multiline": True,
                "tooltip": "Custom Discrete: one set of values per line (min-max:step expands), w=weight at the end of the line"})),
            "global_scale": _f(1.0),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, group, attribute_class, name, mode, combine, rand_seed,
            id_attribute, distribution, dimensions, min_x, min_y, min_z,
            min_w, max_x, max_y, max_z, max_w, mean, stddev, exponent, shape,
            axis_x, axis_y, axis_z, cone_angle, angle_min, angle_max,
            length_min, length_max, prob_b=0.5, step_size=1.0,
            value_list="0\n1", global_scale=1.0):
        return (_arn.randomize(
            geo, name, attribute_class, mode, distribution, dimensions,
            (min_x, min_y, min_z, min_w), (max_x, max_y, max_z, max_w),
            mean, stddev, exponent, shape, (axis_x, axis_y, axis_z),
            cone_angle, angle_min, angle_max, length_min, length_max,
            combine, rand_seed, id_attribute, group,
            prob_b, step_size, global_scale, value_list),)


class PCG_AttribBlur:
    """
    Mirrors Houdini's Attribute Blur: spreads attributes along the topology.

    **Not a spatial blur, it propagates along edges** -- however close two pieces of geometry are, if they are not connected they do not affect each other
    (the masks on the two sides of a wall should not bleed into each other).

    Each iteration does `v += step · mask · (neighbour average - v)`, an explicit heat diffusion. step above 1 diverges,
    so it is clamped to [0,1]; to blur further, add iterations rather than step size. There is no "radius" parameter because
    on a mesh with uneven edge lengths the same radius is one step in sparse areas and ten steps in dense ones; that number would lie.

    Elements outside group are **frozen but still take part in averaging**, otherwise the boundary would be held up by its own values and blur into a bright rim.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group("Only blur these elements (those outside still take part in averaging)"),
            "attribute_class": (["point", "prim"],),
            "attributes": _names("attrib", "point", "Cd"),
            "iterations": _i(5, 0, 1000),
            "step": _f(0.5, 0.0, 1.0, 0.01),
            "mode": (list(_ablr.MODES),),
            "mask_attribute": _names("attrib", "point", ""),
            "invert_mask": ("BOOLEAN", {"default": False}),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, group, attribute_class, attributes, iterations, step,
            mode, mask_attribute, invert_mask):
        return (_ablr.blur(geo, attributes, attribute_class, iterations, step,
                           mode, mask_attribute, invert_mask, group),)


class PCG_AttribInterpolate:
    """
    Mirrors Houdini's Attribute Interpolate: interpolates source geometry attributes onto points by sourceprim.

    By default it **derives barycentric coordinates back from the point's own position** instead of trusting uv. Because (u,v) is ambiguous for polygons:
    cut a quad into two triangles, and the same (u,v) is valid in both triangles -- and scattering on a
    quad mesh is exactly the most common use. Measured: a linear attribute on a quad mesh via uv has errors up to 0.97,
    derived from position it is 1e-6; with the source triangulated first, both routes are exact.

    To use Houdini's approach, turn on Use UV Attribute.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "source": (GEO,),
            "group": _group(),
            "attribute_class": (["point", "vertex"],),
            "attributes": _names("attrib", "point", "*"),
            "prim_attribute": _names("attrib", "point", "sourceprim"),
            "use_uv_attribute": ("BOOLEAN", {"default": False}),
            "uv_attribute": _names("attrib", "point", "sourceprimuv"),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, source, group, attribute_class, attributes,
            prim_attribute, use_uv_attribute, uv_attribute):
        return (_ao.interpolate(geo, source, attributes, attribute_class,
                                prim_attribute, uv_attribute,
                                use_uv_attribute, group),)


class PCG_AttribAdjust:
    """
    Mirrors Houdini's Attribute Adjust Float / Integer / Vector -- merged into one node.

    Those three are separate because Houdini's parameter controls are typed (a float slider cannot hold
    three components); here values are always (N, C) float arrays and the component count comes from the attribute itself, so three nodes would only
    mean two more names to remember.

    Four stages in a fixed order: **initialize -> adjustment stack -> remap -> post-process**. The order matters:
    remap needs to see the final distribution to set its range automatically, and rounding must come last (round first, then multiply by 2 to get even numbers).
    Hardcoding it in the node is harder to get wrong than having people chain four nodes themselves.

    Adjustments is a text stack, one step per line (ComfyUI widgets are declared statically; there is no Houdini-style
    multiparm)::

        mul   2.0
        add   @curvature
        mul   rand(0.8, 1.2)
        add   noise(perlin, 2.0, 0.3)
        mix   1.0 mask=@occlusion
        set   (@P.y * 0.1)

    Operations set/add/sub/mul/div/min/max/pow/mix; the source can be a number, a comma-separated vector,
    `@attribute`, `rand(a,b)`, `noise(type,size,amplitude)` or a wrangle expression in parentheses.
    Each line can carry its own `mask=`, controlling how much the step applies.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "group": _group(),
            "attribute_class": (list(_aa.CLASSES),),
            "attribute_name": _names("attrib", "point", "pscale"),
            "create_if_missing": ("BOOLEAN", {"default": True}),
            "size": _i(1, 1, 4),
            "to_int": ("BOOLEAN", {"default": False}),

            **{k: _sec("Initialize", v) for k, v in {
                "initialize": (list(_aa.INIT),),
                "constant_x": _f(1.0), "constant_y": _f(0.0),
                "constant_z": _f(0.0), "constant_w": _f(0.0),
                "source_attribute": _names("attrib", "point", ""),
                "distribution": (list(_aa.DISTRIBUTIONS),),
                "rand_min": _f(0.0), "rand_max": _f(1.0),
                "gaussian_mean": _f(0.5), "gaussian_stddev": _f(0.25),
                "power_exponent": _f(2.0, 0.001, 64.0, 0.01),
                "noise_type": (list(_aa.NOISE_TYPES),),
                "noise_size": _f(1.0, 1e-6, 1e6, 0.01),
                "noise_amplitude": _f(1.0),
                "expression": ("STRING", {"default": "@P.y", "code_hl": True}),
                "rand_seed": _i(0, 0, 1 << 31),
                "id_attribute": _names("attrib", "point", ""),
            }.items()},

            **{k: _sec("Adjustments", v) for k, v in {
                "adjustments": ("STRING", {
                    "default": "", "multiline": True, "code_hl": True,
                    "tooltip": "One step per line: <op> <source> [mask=<source>]"}),
            }.items()},

            **{k: _sec("Remap", v, gate=(k == "use_remap")) for k, v in {
                "use_remap": ("BOOLEAN", {"default": False}),
                "remap_ramp": ("STRING", {"default": "0:0  0.5:0.25  1:1"}),
                "ramp_mode": (list(_aa.RAMP_MODES),),
                "input_range": (list(_aa.RANGE_MODES),),
                "in_min": _f(0.0), "in_max": _f(1.0),
                "out_min": _f(0.0), "out_max": _f(1.0),
                "range_per_component": ("BOOLEAN", {"default": False}),
            }.items()},

            **{k: _sec("Post-Process", v) for k, v in {
                "use_clamp_min": ("BOOLEAN", {"default": False}),
                "clamp_min": _f(0.0),
                "use_clamp_max": ("BOOLEAN", {"default": False}),
                "clamp_max": _f(1.0),
                "normalize": (list(_aa.NORMALIZE),),
                "round_mode": (list(_aa.ROUND),),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, group, attribute_class, attribute_name,
            create_if_missing, size, to_int, initialize, constant_x,
            constant_y, constant_z, constant_w, source_attribute,
            distribution, rand_min, rand_max, gaussian_mean, gaussian_stddev,
            power_exponent, noise_type, noise_size, noise_amplitude,
            expression, rand_seed, id_attribute, adjustments, use_remap,
            remap_ramp, ramp_mode, input_range, in_min, in_max, out_min,
            out_max, range_per_component, use_clamp_min, clamp_min,
            use_clamp_max, clamp_max, normalize, round_mode):
        return (_aa.adjust(
            geo, attribute_name, attribute_class, group, initialize, size,
            create_if_missing,
            (constant_x, constant_y, constant_z, constant_w),
            distribution, rand_min, rand_max, gaussian_mean, gaussian_stddev,
            power_exponent, source_attribute, noise_type, noise_size,
            noise_amplitude, expression, adjustments, use_remap, remap_ramp,
            ramp_mode, input_range, in_min, in_max, out_min, out_max,
            range_per_component, use_clamp_min, clamp_min, use_clamp_max,
            clamp_max, round_mode, normalize, to_int, rand_seed,
            id_attribute),)


class PCG_AttribFade:
    """
    Mirrors Houdini's Attribute Fade. Writes a fade attribute starting from a group.

        inside the group            inside_value (default 1)
        d steps/metres outside      ramp(1 - d/radius)
        beyond the radius           outside_value (default 0)

    The most common use of this attribute is as a mask for Transform / Attribute Adjust / Noise --
    "only lift this patch, with smooth transitions at the edges". So the default ramp is **smooth** rather than linear:
    linear has a first-derivative crease at the group boundary, and pushing with it shows a visible ridge.

    With From Boundary on, it falls off from the group's **boundary** both inward and outward, for a soft selection where "only the centre is 1".
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "attribute_name": _names("attrib", "point", "fade"),
            "cls": (list(_gex.CLASSES),),
            "group": _group("Start from this group"),
            "metric": (list(_gex.METRICS),),
            "radius": _f(3.0, 0.0, 1e6, 0.1),
            "from_boundary": ("BOOLEAN", {"default": False}),
            **{k: _sec("Falloff", v) for k, v in {
                "falloff_ramp": ("STRING", {"default": "0:0  1:1"}),
                "ramp_mode": (list(_gex.RAMP_MODES), {"default": "smooth"}),
                "inside_value": _f(1.0),
                "outside_value": _f(0.0),
                "invert": ("BOOLEAN", {"default": False}),
                "combine": (list(_gex.COMBINE),),
            }.items()},
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/attribute"

    def run(self, geo, attribute_name, cls, group, metric, radius,
            from_boundary, falloff_ramp, ramp_mode, inside_value,
            outside_value, invert, combine):
        return (_gex.fade(geo, attribute_name, cls, group, metric, radius,
                          falloff_ramp, ramp_mode, inside_value,
                          outside_value, invert, combine, from_boundary),)
