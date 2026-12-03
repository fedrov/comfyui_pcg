"""
Render and output: Geometry Preview, cameras, render passes, export / import of meshes.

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



# ============================================================ image interop
class PCG_HeightfieldFromImage:
    """
    IMAGE -> displaced grid. This is the key node connecting the diffusion side and the geometry side:
    the heightmap can come from the output of any ComfyUI sampler.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "image": ("IMAGE",),
            "size_x": _f(100.0, 0.001), "size_z": _f(100.0, 0.001),
            "height": _f(20.0, -1e5),
            "resolution": _i(129, 2, 2049),
        }}
    RETURN_TYPES = (GEO,); RETURN_NAMES = ("geo",)
    FUNCTION = "run"; CATEGORY = CAT + "/image"

    def run(self, image, size_x, size_z, height, resolution):
        img = image[0].cpu().numpy() if hasattr(image, "cpu") else np.asarray(image)[0]
        lum = img[..., :3].mean(-1).astype(np.float32)

        H, W = lum.shape
        yi = np.linspace(0, H - 1, resolution)
        xi = np.linspace(0, W - 1, resolution)
        y0 = np.clip(np.floor(yi).astype(int), 0, H - 1)
        x0 = np.clip(np.floor(xi).astype(int), 0, W - 1)
        y1 = np.clip(y0 + 1, 0, H - 1); x1 = np.clip(x0 + 1, 0, W - 1)
        fy = (yi - y0)[:, None]; fx = (xi - x0)[None, :]
        h = (lum[np.ix_(y0, x0)] * (1 - fy) * (1 - fx) +
             lum[np.ix_(y0, x1)] * (1 - fy) * fx +
             lum[np.ix_(y1, x0)] * fy * (1 - fx) +
             lum[np.ix_(y1, x1)] * fy * fx)

        g = build.grid(size_x, size_z, resolution, resolution)
        P = g.get_w(POINT, "P")
        P[:, 1] = h.reshape(-1) * height
        g.set(POINT, "P", P, owned=True)
        g.set(POINT, "height", h.reshape(-1), owned=True)
        return (ops.compute_normals(g),)


class PCG_PreviewImage:
    """
    Software-rasterized preview, outputs a standard IMAGE that can go straight into PreviewImage / SaveImage.

    Shading: normal (normal colours) / lambert (grey model) / color (**Cd × lighting**, Cd is recognised on
    point / vertex / prim / detail). Since pcg56 it uses Render Pass's vectorized
    rasterizer, so even terrain meshes with hundreds of thousands of triangles take seconds.

    pcg123 Outdoor look: a perspective environment shot -- the Camera node's view (or an automatic 35 mm camera at
    Elevation / Azimuth), a sky with a sun, sun light with shadows plus sky fill and ground bounce, aerial perspective
    (Haze) and an optional ground plane to the horizon. Textures work as in the studio look; PBR surfaces reflect the sky.

    pcg125: the outdoor look lights like a photograph. The sky is an area light with shadows (Sky Samples directions,
    each with its own depth map: narrow streets are darker than squares, eaves shade walls) and one bounce of light
    off the scene; the sun casts soft shadows that are crisp at contact and widen with distance; the sky's colours
    follow the sun's elevation (a low sun warms the light and the horizon); Clouds adds a cumulus layer that also
    throws soft shadows on the ground; the frame is finished with bloom, a slight vignette and the AgX tone curve.
    Sky Samples 0 falls back to a plain hemisphere fill (fast). pcg126: Compute = auto runs the shadow maps and the
    sky light on CUDA when there is one (the bulk of the render time); the node shows progress and can be cancelled.

    Guide passes (outputs depth / normal, the outdoor look): the same frame's inverse depth (near white, far and sky
    black; scaled between the 5th and 99.5th percentile of the distances and square-rooted, so far ridges keep some
    grey) and camera-space normals (R right, G up,
    B toward the camera; the sky flat), ready for depth and normal ControlNets. Other looks give a black depth and a
    flat normal image.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "width": _i(512, 64, 4096), "height": _i(512, 64, 4096),
            "elevation": _f(25.0, -89, 89, 1.0), "azimuth": _f(35.0, -360, 360, 1.0),
            "shading": (list(convert.SHADINGS),),
        }, "optional": {
            "color_attrib": ("STRING", {"default": "Cd"}),
            # pcg110, appended (defaults = old behaviour): the "studio" look -- smooth shading, shadows, AO, a ground that
            # catches shadows, gradient background, BaseColor textures by material
            "look": (["basic", "studio", "outdoor"],),
            "supersampling": _i(2, 1, 4),
            "textures": ("STRING", {"default": "", "multiline": True,
                                    "tooltip": "Studio look: 'basecolor = path', 'normal = path' (OpenGL +Y), "
                                               "'orm = path' (R AO, G roughness, B metallic; switches to PBR "
                                               "shading) or ao / roughness / metallic alone, relative to ComfyUI's "
                                               "output folder; {material} is replaced by each face's material name; "
                                               "'@layer' reads textures_cop. Missing files leave Cd"}),
            "material_attrib": ("STRING", {"default": "material"}),
            "uv_attrib": ("STRING", {"default": "uv"}),
            "textures_cop": ("COPIMAGE",),
            # pcg123, appended: the outdoor look (perspective, sky, sun, haze); camera optional for it
            "camera": (CAM,),
            "sun_elevation": _f(35.0, -10.0, 90.0, 1.0),
            "sun_azimuth": _f(135.0, -360.0, 360.0, 1.0),
            "haze": _f(1.0, 0.0, 20.0, 0.05),
            "ground_plane": ("BOOLEAN", {"default": True}),
            "ground_color": ("STRING", {"default": "0.32 0.31 0.27"}),
            "exposure": _f(1.0, 0.05, 8.0, 0.05),
            # pcg125, appended: cumulus layer (also shades the ground) and the number of sky-light directions
            "clouds": _f(0.0, 0.0, 1.0, 0.05),
            "cloud_seed": _i(0, 0, 2 ** 31 - 1),
            "sky_samples": _i(32, 0, 128),
            # pcg126, appended: where the outdoor look's shadow maps and sky light are computed
            "compute": (["auto", "cpu", "cuda"], {"tooltip": "auto = CUDA when available, else numpy"}),
            # appended: small tiled detail maps (detail1..4 / detail_normal1..4 = '@layer' read from here; the
            # textures image is terrain-sized, a detail tile is a few hundred pixels)
            "detail_cop": ("COPIMAGE",),
            # appended: the terrain layers' masks and macro map (layer_weights / layer_macro read from here when
            # connected), at their own resolution -- 2 m splat maps beside a 1 m surface
            "splat_cop": ("COPIMAGE",),
            # appended: more geometry drawn with geo (merged just for the render): a per-shot part -- the trees
            # near this camera, impostor cards turned to it -- beside a large shared one, without keeping a merged
            # copy of the large one for every shot
            "extra_geo": ("GEOMETRY", {"tooltip": "Drawn with geo (Outdoor: without merging the two)"}),
            # appended (defaults = off): weather, emitted light, point lights, a camera sequence (Outdoor)
            "snow_line": _f(150.0, -1e5, 1e5, 1.0),
            "snow_amount": _f(0.0, 0.0, 1.0, 0.05),
            "wetness": _f(0.0, 0.0, 1.0, 0.05),
            "emit_attrib": ("STRING", {"default": "emit"}),
            "lights": ("GEOMETRY", {"tooltip": "Points: P, Cd (colour), intensity -- unshadowed point lights"}),
            "light_range": _f(40.0, 0.1, 1e5, 1.0),
            "cameras": (CAMSEQ, {"tooltip": "Outdoor: render every camera of the sequence (a batch of frames)"}),
            "weather_attrib": ("STRING", {"default": "weather"}),
            # appended: thin surfaces (grass, leaf cards) lit from both sides and letting sunlight through (Outdoor)
            "translucency_attrib": ("STRING", {"default": "translucency"}),
            # appended: falling rain and the lights' streaks on wet ground (Outdoor)
            "rain": _f(0.0, 0.0, 1.0, 0.05),
            # appended: colour grade after the tone curve (Outdoor); none = as before
            "grade": (["none", "natural"], {"tooltip": "natural: olive rather than saturated greens, lifted darks, "
                                                       "warm highlights / cool shadows, a touch of contrast"}),
        }}
    # appended outputs: the outdoor look's guide passes (for ControlNet: depth, normal); other looks give flat ones
    RETURN_TYPES = ("IMAGE", "IMAGE", "IMAGE"); RETURN_NAMES = ("image", "depth", "normal")
    FUNCTION = "run"; CATEGORY = CAT + "/output"

    def run(self, geo, width, height, elevation, azimuth, shading,
            color_attrib="Cd", look="basic", supersampling=2, textures="",
            material_attrib="material", uv_attrib="uv", textures_cop=None, camera=None,
            sun_elevation=35.0, sun_azimuth=135.0, haze=1.0, ground_plane=True,
            ground_color="0.32 0.31 0.27", exposure=1.0, clouds=0.0, cloud_seed=0, sky_samples=32,
            compute="auto", detail_cop=None, splat_cop=None, extra_geo=None, snow_line=150.0, snow_amount=0.0,
            wetness=0.0, emit_attrib="emit", lights=None, light_range=40.0, cameras=None, weather_attrib="weather",
            translucency_attrib="translucency", rain=0.0, grade="none"):
        if cameras is not None and len(cameras) and look == "outdoor":
            import torch as _torch
            outs = [self.run(geo, width, height, elevation, azimuth, shading, color_attrib, look, supersampling,
                             textures, material_attrib, uv_attrib, textures_cop, c_, sun_elevation, sun_azimuth, haze,
                             ground_plane, ground_color, exposure, clouds, cloud_seed, sky_samples, compute,
                             detail_cop, splat_cop, extra_geo, snow_line, snow_amount, wetness, emit_attrib, lights,
                             light_range, None, weather_attrib, translucency_attrib, rain, grade) for c_ in cameras]
            outs = [o_["result"] if isinstance(o_, dict) else o_ for o_ in outs]
            return tuple(_torch.cat([o_[i] for o_ in outs], 0) for i in range(3))
        extra_od = None
        if extra_geo is not None and extra_geo.nprims and look == "outdoor" and geo is not None and geo.nprims:
            extra_od, extra_geo = extra_geo, None                # drawn beside geo, no merged copy of the scene
        if extra_geo is not None and extra_geo.nprims:
            from .geo.ops import merge as _merge
            # only what the render reads is merged (the merge copies; a terrain's other attributes and groups would
            # be copied for nothing, and filled in for the extra geometry): shallow copies without the rest
            keep = {"P", "N", "Alpha", "shadow_only", str(color_attrib), str(uv_attrib), str(material_attrib),
                    str(emit_attrib), str(weather_attrib), str(translucency_attrib)}

            def _slim(g_):
                s_ = g_.copy()
                for c_ in (POINT, VERTEX, PRIM, DETAIL):
                    for k_ in list(s_.attribs[c_]):
                        if k_ not in keep:
                            s_.remove(c_, k_)
                s_.groups = {c_: {} for c_ in s_.groups}
                s_.edge_groups = {}
                return s_
            geo = _merge(_slim(geo), _slim(extra_geo)) if geo is not None else extra_geo
        # A bare `import torch` leaves only "No module named 'torch'" in the log,
        # which says neither which node needs it nor which python to install it into. Same treatment as other optional dependencies
        torch = convert.need("torch", "Preview Image (to hand the result to ComfyUI)")
        aux = {}
        if look == "outdoor":
            from .geo import outdoor as _od
            try:
                gc = [float(x) for x in str(ground_color).replace(",", " ").split()]
            except ValueError:
                gc = []
            if len(gc) != 3:
                raise ValueError(f"Ground Color: three numbers 0..1 (r g b), got {ground_color!r}")
            img = _od.render_outdoor(geo, width, height, camera, elevation, azimuth, color_attrib,
                                     supersampling, textures, output_dir(), material_attrib, uv_attrib,
                                     sun_elevation, sun_azimuth, haze, ground_plane, gc, exposure,
                                     tex_cop=textures_cop, clouds=clouds, cloud_seed=cloud_seed,
                                     sky_samples=sky_samples, compute=compute, detail_cop=detail_cop,
                                     splat_cop=splat_cop, extra=extra_od, aux=aux, snow_line=snow_line,
                                     snow_amount=snow_amount, wetness=wetness, emit_attrib=emit_attrib,
                                     lights=lights, light_range=light_range, weather_attrib=weather_attrib,
                                     translucency_attrib=translucency_attrib, rain=rain, grade=grade)
            try:                                    # where the time went, in the node's info (middle button)
                from . import cookstats as _cs
                st_ = dict(_od.LAST_STAGES)
                dev_ = st_.pop("device", "cpu")
                ss_ = max(1, min(int(supersampling), 4))
                _cs.note(f"Outdoor {int(width) * ss_} x {int(height) * ss_} on {dev_}: "
                         + ", ".join(f"{k_} {v_:.1f} s" for k_, v_ in st_.items()))
            except Exception:
                pass
        elif look == "studio":
            from .geo import studio as _st
            img = _st.render_studio(geo, width, height, elevation, azimuth, color_attrib,
                                    supersampling, textures, output_dir(), material_attrib, uv_attrib,
                                    tex_cop=textures_cop, detail_cop=detail_cop,
                                    splat_cop=splat_cop)
        else:
            img = convert.render_preview(geo, width, height, elevation, azimuth,
                                         shading, color_attrib)
        import numpy as _np
        dep = aux.get("depth")
        nrm = aux.get("normal")
        if dep is None or dep.shape != img.shape:
            dep = _np.zeros(img.shape, _np.float32)
        if nrm is None or nrm.shape != img.shape:
            nrm = _np.empty(img.shape, _np.float32)
            nrm[...] = (0.5, 0.5, 1.0)
        return tuple(torch.from_numpy(_np.ascontiguousarray(a_, _np.float32))[None, ...] for a_ in (img, dep, nrm))


class PCG_ExportMesh:
    """
    Writes to ComfyUI/output/ and returns the relative path.
    A .glb path can be fed straight to the built-in Preview3D node for interactive viewing.

    Since pcg84 glTF / OBJ are written by our own code (no longer via trimesh): with UVs, normals (vertex N first, for hard edges),
    tangents (same set as COP Bake Textures, so baked normal maps line up) and vertex colours.
    Split Attribute splits into several meshes / nodes by a prim attribute (name = attribute value: LOD and collision
    naming conventions rely on it); File Attribute splits into files by another prim attribute, filename_value.glb
    (writing {name} in the file name substitutes that value).
    glTF follows the spec: Y up, metres, UV origin at the top left (written as v -> 1 − v); Scale multiplies positions
    (give 100 for centimetres).

    pcg84 Textures: one `slot = path` per line (basecolor / normal / orm / emissive; paths are relative to the exported
    file, {material} is replaced by the material slot name), written into the glb as external images, so textures attach directly on import into Blender / engines;
    orm serves as both occlusion and metallicRoughness (glTF's channel convention is R AO, G roughness, B metal);
    for normal use the OpenGL (+Y) one. Texture Materials restricts which material slots they attach to. OBJ also writes a .mtl.

    pcg122 GPU Instancing (glb): packed primitives (Pack / Copy to Points with Pack and Instance) are written as one
    mesh per distinct piece plus one node with EXT_mesh_gpu_instancing holding each instance's translation / rotation /
    scale. Pieces with sheared transforms, OBJ output, or the option off: unpacked into ordinary geometry.

    LOD Manifest (off by default): also writes <filename>.lods.json -- per asset (prim name `<asset>_LOD<k>`, as LOD
    Create names its levels) the LOD nodes, switch distances (lod_distance), triangle counts, bounds and materials,
    with Unreal screen sizes and Unity LODGroup transition heights for a camera of LOD FOV degrees. With File Attribute,
    one manifest beside each file (<file>.lods.json), listing that file's assets.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,), "filename": ("STRING", {"default": "pcg/mesh"}),
            "format": (["glb", "obj"],),
            # pcg84 addition at the end (old workflows' widget indices unchanged)
            "split_attribute": ("STRING", {"default": ""}),
            "file_attribute": ("STRING", {"default": ""}),
            "scale": _f(1.0, 1e-6, 1e6, 0.01),
            # pcg84
            "textures": ("STRING", {"default": "", "multiline": True, "section": "Textures",
                                    "tooltip": "One slot = path per line (relative to the exported file): basecolor / "
                                               "normal / orm / emissive; {material} is replaced by the material slot name"}),
            "texture_materials": ("STRING", {"default": "*", "section": "Textures",
                                             "tooltip": "Only attach textures to material slots whose names match (space-separated wildcards)"}),
            # pcg122: packed primitives -> EXT_mesh_gpu_instancing (glb only; OBJ always unpacks)
            "gpu_instancing": ("BOOLEAN", {"default": True,
                                           "tooltip": "glb: packed primitives become one mesh per piece + per-instance "
                                                      "transforms (EXT_mesh_gpu_instancing); off = unpack everything"}),
            # appended: a LOD manifest beside the file (LOD Create's levels as an engine sets them up)
            "lod_manifest": ("BOOLEAN", {"default": False, "section": "LOD Manifest",
                                         "tooltip": "Also write <filename>.lods.json: per asset its LOD nodes, switch "
                                                    "distances, triangles, bounds, materials, Unreal screen sizes and "
                                                    "Unity LODGroup transitions"}),
            "lod_fov": _f(60.0, 1.0, 179.0, 1.0),
            "lod_cull_screen_size": _f(0.0, 0.0, 1.0, 0.001),
        }}
    RETURN_TYPES = ("STRING",); RETURN_NAMES = ("path",)
    FUNCTION = "run"; CATEGORY = CAT + "/output"
    OUTPUT_NODE = True

    def run(self, geo, filename, format, split_attribute="", file_attribute="",
            scale=1.0, textures="", texture_materials="*", gpu_instancing=True, lod_manifest=False, lod_fov=60.0,
            lod_cull_screen_size=0.0):
        from .geo import meshexport as _mx
        outdir = output_dir()
        paths = _mx.export(geo, os.path.join(outdir, filename), format,
                           split_attribute, file_attribute, scale,
                           textures=textures, texture_materials=texture_materials,
                           gpu_instancing=gpu_instancing)
        if lod_manifest:
            from .geo import lodmanifest as _lm
            fa = str(file_attribute).strip()
            if fa:                                      # one manifest beside each file, for that file's assets
                from .geo.ops import delete_prims
                lab, keys = _mx._split_values(geo, fa)
                mps = []
                for i, p_ in enumerate(paths[:len(keys)]):
                    mp = os.path.splitext(p_)[0] + ".lods.json"
                    _lm.write(delete_prims(geo, lab == i), mp, lod_fov, scale, lod_cull_screen_size)
                    mps.append(mp)
                paths = list(paths) + mps
            else:
                mp = os.path.join(outdir, filename) + ".lods.json"
                _lm.write(geo, mp, lod_fov, scale, lod_cull_screen_size)
                paths = list(paths) + [mp]
        rels = [os.path.relpath(p, outdir).replace("\\", "/") for p in paths]
        rel = rels[0] if len(rels) == 1 else "\n".join(rels)
        # Note: the ui structure Preview3D expects changes between ComfyUI versions;
        # the implementation in your local comfy_extras/nodes_load_3d.py is authoritative.
        return {"ui": {"text": rels}, "result": (rel,)}


# ============================================================ camera / back-projection
class PCG_Camera:
    """
    A camera shared by Render Pass and UV Backproject.

    **Why it is its own node.** Back-projection requires the camera it projects back through to be **exactly the same** as the camera
    that rendered the image. If the two nodes each had their own parameters, changing one and forgetting the other gives
    a texture that is offset as a whole -- and the offset is smooth, looking like "the AI drew it crooked", so it is very hard
    to suspect the camera. As a single wire it cannot get out of sync.

    Multiple views are multiple Camera nodes (or one Camera + different azim), each with a
    Render -> diffusion -> Backproject branch, chained through the accumulator.

    With mode=frame the distance / orthographic size is set automatically from the input geometry's **bounding sphere**. This mode needs geo wired.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "projection": (list(_rnd.PROJECTIONS),),
            "mode": (["frame", "orbit", "look_at"],),
            "resolution_x": _i(512, 8, _cop.MAX_RES),
            "resolution_y": _i(512, 8, _cop.MAX_RES),
            "fov": _f(45.0, 1.0, 179.0, 1.0),
            "ortho_size": _f(2.0, 1e-4, 1e6, 0.1),
            "elev": _f(25.0, -89.9, 89.9, 1.0),
            "azim": _f(35.0, -3600.0, 3600.0, 1.0),
            "distance": _f(5.0, 1e-4, 1e6, 0.1),
            "margin": _f(1.15, 0.5, 10.0, 0.01),
            "target_x": _sec("Look At", _f(0.0, -1e6, 1e6, 0.1)),
            "target_y": _sec("Look At", _f(0.0, -1e6, 1e6, 0.1)),
            "target_z": _sec("Look At", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_x": _sec("Look At", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_y": _sec("Look At", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_z": _sec("Look At", _f(5.0, -1e6, 1e6, 0.1)),
            "up_x": _sec("Look At", _f(0.0, -1.0, 1.0, 0.1)),
            "up_y": _sec("Look At", _f(1.0, -1.0, 1.0, 0.1)),
            "up_z": _sec("Look At", _f(0.0, -1.0, 1.0, 0.1)),
            "near": _sec("Clipping", _f(0.01, 1e-6, 1e6, 0.01)),
            "far": _sec("Clipping", _f(0.0, 0.0, 1e6, 0.1)),
            # appended: the eye this high over the ground under it (0 = off, as before)
            "eye_above_ground": _sec("Look At", _f(0.0, 0.0, 1e5, 0.1)),
        }, "optional": {"geo": (GEO,), "ground": (GEO,)}}
    RETURN_TYPES = (CAM, "STRING"); RETURN_NAMES = ("cam", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, projection, mode, resolution_x, resolution_y, fov,
            ortho_size, elev, azim, distance, margin, target_x, target_y,
            target_z, eye_x, eye_y, eye_z, up_x, up_y, up_z, near, far,
            eye_above_ground=0.0, geo=None, ground=None):
        # a camera at eye height over terrain: placed on the ground actually made, not on a height typed for one
        # run of it (a terrain computed slightly differently -- another GPU, other erosion -- buried a fixed eye)
        snapped = None
        if ground is not None and float(eye_above_ground) > 0 and mode == "look_at":
            gh = _rnd.ground_height(ground, eye_x, eye_z)
            if gh is not None:
                snapped = gh
                eye_y = gh + float(eye_above_ground)
        cam = _rnd.camera(
            geo, projection=projection, eye=(eye_x, eye_y, eye_z),
            target=(target_x, target_y, target_z), up=(up_x, up_y, up_z),
            fov=fov, ortho_size=ortho_size, xres=resolution_x,
            yres=resolution_y, near=near, far=far, orbit=(mode == "orbit"),
            elev=elev, azim=azim, distance=distance,
            frame_geometry=(mode == "frame"), margin=margin)
        e, t = cam["eye"], cam["target"]
        info = (f"{cam['projection']} {cam['xres']}x{cam['yres']} "
                f"eye=({e[0]:.3f},{e[1]:.3f},{e[2]:.3f}) "
                f"target=({t[0]:.3f},{t[1]:.3f},{t[2]:.3f}) "
                f"dist={cam['distance']:.3f} r={cam['radius']:.3f}"
                + (f" ground={snapped:.3f}" if snapped is not None else ""))
        return (cam, info)


class PCG_TextureRender:
    """
    Renders a uv texture to the screen. The **forward** half of the loop.

    It has two uses: one is checking right away whether a back-projected texture renders correctly (without exporting
    to an engine to look); two, it is the only honest criterion for back-projection -- known texture -> render -> back-project ->
    should recover the original texture. The two sides take completely different code paths (this side screen rasterization + sampling by uv,
    that side uv rasterization + sampling by screen), so the round trip tests something real, not the same
    bug cancelling itself out at both ends.

    Measured round-trip error (6 views, 2-pixel guard): cube max **0**, planar grid 5e-7.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cam": (CAM,),
            "texture": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "filter": (list(_fmp.FILTERS),),
            "border": (list(_fmp.BORDERS),),
            "background": _f(0.0, -1e6, 1e6, 0.01),
            "uv_attrib": _names("attrib", "vertex", "uv"),
            "group": _group(),
            "device": _dev("numpy"),
        }}
    RETURN_TYPES = (COP,); RETURN_NAMES = ("cop",)
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, geo, cam, texture, layer, filter, border, background,
            uv_attrib, group, device):
        return (_bpj.project_texture(
            geo, cam, texture, group=group, uv_attrib=uv_attrib, layer=layer,
            border=border, filter=filter, background=background,
            device=device),)


class PCG_UVBackproject:
    """
    **Projects a screen image back into uv space**, weighted by visibility + facing. The step that closes the loop.

    Before this the whole chain was one-way: geometry -> Render Pass -> Control Image -> diffusion model,
    and then the image just stayed there -- it is laid out by **screen pixels**, while an asset needs a texture laid out
    by **uv**. This node does that conversion.

    ━━ Multiple views are chained through an **accumulator**
    The output is an accumulator (`Csum` / `Wsum` / `views`), not a texture. The second view takes the first one's
    accumulator and adds its own contribution; finally a `UV Resolve` produces the texture. If merged into one
    "output the texture directly" node, the second view could not know how much weight the first used on each texel,
    and overlaps could only be hard-overwritten -- which is a visible seam.

    ━━ Visibility: **triangle id or depth**
    The bias of a pure depth criterion fails both ways: too small gives self-occlusion (patches of black spots on the texture, the same
    disease as shadow acne), too large lets occluded areas leak in. uv rasterization already knows which triangle each texel belongs to,
    and screen rasterization knows which one is visible at each pixel; if they match it counts as visible directly, without looking at depth.

    Measured (sphere + blocker, ground-truth occlusion computed analytically): at bias 0.001 pure depth misjudges 39.5% of visible
    texels, with the triangle criterion added it drops to 5.5%; at bias 0.02 both are 0. Triangles alone do not work either
    -- 15.2% misjudged, because one pixel can hold several texels.

    `depth_bias` is in **fractions of the bounding-sphere radius**, not world units, so changing scale needs no retuning.

    ━━ Silhouette guard
    The ring of pixels on the silhouette is partially covered, with background mixed into the colour; AI-made images are also least
    trustworthy at object edges. Shrinking inward by 1-2 pixels: the cube's round-trip bad points drop from 5.01% to 0.08% / **0**,
    at the cost of single-view coverage 1.000 -> 0.969 -> 0.954. With multiple views this cost is basically not paid.

    ━━ Blending in **linear** space
    Encoded values 0.2 and 0.8, half each: averaging then decoding gives 0.2140, decoding then averaging gives 0.3185
    -- 1.49x apart, and only biased in the overlap band, which looks exactly like a seam. So decoding is the default.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cam": (CAM,),
            "cop": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "resolution_x": _i(1024, 8, _cop.MAX_RES),
            "resolution_y": _i(1024, 8, _cop.MAX_RES),
            "decode": (list(_fmp.DECODES), {"tooltip":
                       "AI-made images are sRGB-encoded and must be decoded before blending"}),
            "facing_power": _f(2.0, 0.0, 16.0, 0.1),
            "facing_min": _f(0.2, 0.0, 1.0, 0.01),
            "border_fade": _f(0.05, 0.0, 0.5, 0.01),
            "visibility": (list(_bpj.VISIBILITY),),
            "depth_bias": _f(0.02, 0.0, 10.0, 0.001),
            "silhouette_guard": _i(1, 0, 64),
            "weight_scale": _sec("Advanced", _f(1.0, 0.0, 1e4, 0.01)),
            "conservative": _sec("Advanced", _f(0.5, 0.0, 4.0, 0.1)),
            "filter": _sec("Advanced", (list(_fmp.FILTERS),)),
            "uv_attrib": _sec("Advanced",
                              _names("attrib", "vertex", "uv")),
            "normal_attrib": _sec("Advanced",
                                  _names("attrib", "point", "N")),
            "group": _group(),
        }, "optional": {"accum": (COP,)}}
    RETURN_TYPES = (COP, "FLOAT", "STRING")
    RETURN_NAMES = ("accum", "coverage", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, geo, cam, cop, layer, resolution_x, resolution_y,
            accum=None, **kw):
        a = _bpj.backproject(geo, cam, cop, accum=accum, xres=resolution_x,
                             yres=resolution_y, layer=layer, **kw)
        cv = _bpj.coverage(a)
        v = np.asarray(a.get(_bpj.COUNT_LAYER))
        info = (f"coverage {cv*100:.2f}%  seen by at most {int(v.max())} views"
                f"  texture {resolution_x}x{resolution_y}")
        return (a, float(cv), info)


class PCG_UVResolve:
    """
    Accumulator -> texture. Divide by weight -> dilate (gutter) -> fill holes.

    ━━ Dilation and hole filling are two different things
    Dilation writes a few extra rings **outside** the uv islands: without it bilinear sampling picks up the background colour at island edges,
    more visibly at low mips. 4 texels by default.

    Hole filling handles places **no view saw** (back faces, fully occluded areas, large empty areas between islands).
    It uses push-pull: the "weighted image" is downsampled level by level into a pyramid and upsampled back level by level; places with weight
    keep their original values, places without are filled from the level above -- O(n), fills holes of any size in one go, and smoothly.
    Iterative dilation needs as many rounds as the hole radius, and on large holes it is slow and leaves concentric rings.

    The output `mask` layer marks texels that were **really seen**; those from dilation and hole filling do not count --
    look at it to know "where another view is still needed". The `views` layer is how many views saw each texel,
    for diagnosing "is only one view holding this patch up".
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "accum": (COP,),
            "layer": ("STRING", {"default": "C"}),
            "encode": (["none", "srgb", "linear"], {"tooltip":
                       "accumulation is done in linear space; choose srgb to send it back to ComfyUI for viewing as an image"}),
            "dilate": _i(4, 0, 256),
            "fill_holes": ("BOOLEAN", {"default": True}),
            "background": _f(0.5, -1e6, 1e6, 0.01),
            "device": _dev("numpy"),
        }}
    RETURN_TYPES = (COP, "FLOAT"); RETURN_NAMES = ("texture", "coverage")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, accum, layer, encode, dilate, fill_holes, background,
            device):
        t = _bpj.resolve(accum, layer=layer, encode=encode, dilate=dilate,
                         fill_holes=fill_holes, background=background,
                         device=device)
        return (t, float(_bpj.coverage(accum)))


# ============================================================ timeline
class PCG_CameraPath:
    """
    A camera path -> a list of cameras. The entry on the video side.

    **With loop=True the last frame does not repeat the first**: azim sweeping 0 to 360 over 24 frames, frame 23
    stops at 345° rather than 360°. Otherwise one frame in the loop is a duplicate, and playback "hitches"
    -- a one-frame hitch is visible to the eye, but almost nobody would suspect the sampling interval.
    One-off dolly moves need a closed interval; turn loop off.

    The output is a list, wired into Render Sequence. To use a single frame, wire in Sequence
    Pick.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "frames": _i(24, 1, 1 << 14),
            "mode": (list(_seq.PATHS),),
            "projection": (list(_rnd.PROJECTIONS),),
            "resolution_x": _i(512, 8, _cop.MAX_RES),
            "resolution_y": _i(512, 8, _cop.MAX_RES),
            "fov": _f(45.0, 1.0, 179.0, 1.0),
            "ortho_size": _f(2.0, 1e-4, 1e6, 0.1),
            "frame_geometry": ("BOOLEAN", {"default": True}),
            "loop": ("BOOLEAN", {"default": True}),
            "elev": _sec("Orbit", _f(25.0, -89.9, 89.9, 1.0)),
            "elev_end": _sec("Orbit", _f(25.0, -89.9, 89.9, 1.0)),
            "azim": _sec("Orbit", _f(0.0, -3600.0, 3600.0, 1.0)),
            "azim_end": _sec("Orbit", _f(360.0, -3600.0, 3600.0, 1.0)),
            "distance": _sec("Orbit", _f(5.0, 1e-4, 1e6, 0.1)),
            "distance_end": _sec("Orbit", _f(5.0, 1e-4, 1e6, 0.1)),
            "margin": _sec("Orbit", _f(1.15, 0.5, 10.0, 0.01)),
            "target_x": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "target_y": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "target_z": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_x": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_y": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_z": _sec("Interpolate", _f(5.0, -1e6, 1e6, 0.1)),
            "eye_end_x": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_end_y": _sec("Interpolate", _f(0.0, -1e6, 1e6, 0.1)),
            "eye_end_z": _sec("Interpolate", _f(5.0, -1e6, 1e6, 0.1)),
            "near": _sec("Clipping", _f(0.01, 1e-6, 1e6, 0.01)),
            "far": _sec("Clipping", _f(0.0, 0.0, 1e6, 0.1)),
        }, "optional": {"geo": (GEO,)}}
    RETURN_TYPES = (CAMSEQ, "INT", "STRING")
    RETURN_NAMES = ("cams", "frames", "info")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, frames, mode, projection, resolution_x, resolution_y, fov,
            ortho_size, frame_geometry, loop, elev, elev_end, azim, azim_end,
            distance, distance_end, margin, target_x, target_y, target_z,
            eye_x, eye_y, eye_z, eye_end_x, eye_end_y, eye_end_z, near, far,
            geo=None):
        cams = _seq.camera_path(
            geo, frames=frames, mode=mode, projection=projection,
            xres=resolution_x, yres=resolution_y, fov=fov,
            ortho_size=ortho_size, elev=elev, elev_end=elev_end, azim=azim,
            azim_end=azim_end, distance=distance, distance_end=distance_end,
            margin=margin, target=(target_x, target_y, target_z),
            eye=(eye_x, eye_y, eye_z),
            eye_end=(eye_end_x, eye_end_y, eye_end_z),
            frame_geometry=frame_geometry, near=near, far=far, loop=loop)
        info = (f"{len(cams)} frames {mode} {resolution_x}x{resolution_y}"
                f"  {'loop (last frame does not repeat the first)' if loop else 'one-off (closed interval)'}")
        return (cams, len(cams), info)


class PCG_RenderSequence:
    """
    A list of cameras -> a list of COPs. **The B dimension of IMAGE is video**, and this fills it.

    With motion=True each frame gets three extra layers, motion / motion_bwd / disocclusion, computed from
    this frame to the next. The last frame has no next frame: with loop=True it wraps to frame 0, otherwise it gives all zeros +
    an all-1 disocclusion -- zeros rather than copying the previous frame, because "the last frame's motion is
    undefined" should be visible downstream; quietly copying would add a stretch of fake motion at the end of the exported video.

    This node runs all frames **serially**, unrelated to ComfyUI batching: geometry is a Python
    object and cannot go into a tensor batch. Measured 3.9 s for 24 frames of a 512² sphere (9.6 s with motion vectors).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cams": (CAMSEQ,),
            "pass_depth": ("BOOLEAN", {"default": True}),
            "pass_mask": ("BOOLEAN", {"default": True}),
            "pass_normal": ("BOOLEAN", {"default": True}),
            "pass_shade": ("BOOLEAN", {"default": False}),
            "pass_position": _sec("More Passes",
                                  ("BOOLEAN", {"default": False})),
            "pass_uv": _sec("More Passes", ("BOOLEAN", {"default": False})),
            "pass_id": _sec("More Passes", ("BOOLEAN", {"default": False})),
            "pass_facing": _sec("More Passes",
                                ("BOOLEAN", {"default": False})),
            "motion": ("BOOLEAN", {"default": False}),
            "motion_units": (list(_seq.UNITS),),
            "loop": ("BOOLEAN", {"default": True}),
            "normal_space": _sec("Attributes",
                                 (list(_rnd.NORMAL_SPACES),)),
            "normal_source": _sec("Attributes",
                                  (list(_rnd.NORMAL_SOURCES),)),
            "id_attribute": _sec("Attributes",
                                 _names("attrib", "prim", "name")),
            "uv_attribute": _sec("Attributes",
                                 _names("attrib", "vertex", "uv")),
            "cull": _sec("Attributes", (["none", "back", "front"],)),
            "group": _group(),
            "device": _dev("numpy"),
        }}
    RETURN_TYPES = (COPSEQ, "INT"); RETURN_NAMES = ("seq", "frames")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, geo, cams, pass_depth, pass_mask, pass_normal, pass_shade,
            pass_position, pass_uv, pass_id, pass_facing, motion,
            motion_units, loop, normal_space, normal_source, id_attribute,
            uv_attribute, cull, group, device):
        want = [n for n, on in (("depth", pass_depth), ("mask", pass_mask),
                                ("normal", pass_normal),
                                ("position", pass_position),
                                ("uv", pass_uv), ("id", pass_id),
                                ("facing", pass_facing),
                                ("shade", pass_shade)) if on] or ["mask"]
        seq = _seq.render_sequence(
            geo, cams, group, tuple(want), normal_space, normal_source,
            id_attribute, uv_attribute, cull, motion, motion_units, loop,
            device)
        return (seq, len(seq))


class PCG_MotionVectors:
    """
    **Exact** screen-space displacement between two frames. The most valuable node on the video side of the whole plugin.

    ━━ Why not optical flow
    Temporal-consistency schemes (optical flow warp, token merge, FreeNoise) all need to know "where this pixel was in the
    previous frame". The image side can only **estimate** -- RAFT / neural optical flow fails on weak texture, large displacement, mirrors and
    transparency, and fails without an error. Procedural generation **knows** where every vertex was in the previous frame, so
    the displacement here is analytic: same triangle, same barycentric weights, project the vertex positions of both frames once each,
    and subtract. No search, no smoothness term. Measured error under pure translation 1e-13.

    ━━ Forward and backward are images on two different grids, not one with a sign flip
        motion       on frame t's grid, "where I go in the next frame"
        motion_bwd   on frame t+1's grid, "where I came from in the previous frame"
    warp needs the backward one. Negating forward to get backward is only right when displacement is zero; once objects move, even the sets
    of covered pixels differ between the two images. So each is rasterized separately.

    ━━ disocclusion is the area that must be redrawn
    Anything warped from a place the previous frame could not see at all is bound to be wrong. The criterion uses triangle ids (the same trick as UV back-projection)
    plus a silhouette guard. Measured (sphere rotating 10°/frame, 256², warp reconstruction criterion):
    without the guard the p99 of valid-pixel error is 0.0714; a 1-pixel guard brings it down to **0.0024**.

    If the geometry does not move, wire only cam_next (camera motion); if the camera does not move, wire only geo_next (object motion).
    The **topology of the two frames must match** -- barycentric weights need correspondence.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "cam": (CAM,),
            "units": (list(_seq.UNITS),),
            "depth_bias": _f(0.02, 0.0, 10.0, 0.001),
            "silhouette_guard": _i(1, 0, 64),
            "group": _group(),
            "device": _dev("numpy"),
        }, "optional": {"geo_next": (GEO,), "cam_next": (CAM,)}}
    RETURN_TYPES = (COP,); RETURN_NAMES = ("cop",)
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, geo, cam, units, depth_bias, silhouette_guard, group,
            device, geo_next=None, cam_next=None):
        return (_seq.motion_vectors(geo, cam, geo_next, cam_next, group,
                                    units, depth_bias, silhouette_guard,
                                    device),)


class PCG_CameraPick:
    """Pick one camera from a camera sequence. The index wraps, for the same reason as Sequence Pick."""
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "cams": (CAMSEQ,),
            "index": _i(0, 0, 1 << 20),
        }}
    RETURN_TYPES = (CAM, "INT"); RETURN_NAMES = ("cam", "frames")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, cams, index):
        if not cams:
            raise ValueError("The camera sequence is empty")
        return (cams[int(index) % len(cams)], len(cams))


class PCG_GeoMetrics:
    """
    Measures how **good** this geometry is -- hard criteria for automatic selection, also usable as QA.

    Face count / closedness / non-manifold edges / normal orientation consistency / degenerate faces / duplicate points / connected pieces /
    triangle quality / UV utilization and overlap / Euler characteristic and genus. These all **have definite answers**:
    a box's Euler characteristic is 2, not "about 2".

    ━━ The three most worth looking at
    · `closed` / `boundary_edges`: open meshes are no good for booleans or volumes
    · `flipped_edges`: adjacent faces with opposite winding = one normal in, one out. In shading it is a patch of
      black faces, in booleans the result is completely wrong, while the geometry itself "looks fine"
    · `genus`: (2−χ)/2 on a closed manifold. Sphere 0, torus 1. Whether a generated thing gained or lost
      a hole is obvious at a glance from this number

    `volume` is **signed**: on a closed mesh it is the true volume, and negative if the whole orientation is flipped --
    `flipped_edges` cannot catch that (all flipped is as "consistent" as none flipped), so the two criteria must be read together.

    ━━ Written to detail
    With `write_detail` on, all metrics are written as detail attributes, readable downstream by Wrangle / expressions with
    `detail("prims")`; Select Best reads them that way too. On name clashes, fill in `prefix`.

    ━━ Self-intersection is not done
    The correct approach is pairwise triangle intersection (with a BVH). An approximation like "shoot a few rays and see" would
    **quietly give a high score when it misses** -- in automatic selection a criterion that can miss is worse than none:
    without one people know to look for themselves; with one, they stop looking.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geo": (GEO,),
            "pick": ("STRING", {"default": "prims", "tooltip":
                     "which metric goes to the value output"}),
            "compute_uv": ("BOOLEAN", {"default": True}),
            "compute_quality": ("BOOLEAN", {"default": True}),
            "uv_attrib": _names("attrib", "vertex", "uv"),
            "uv_res": _i(_mtr.DEFAULT_UV_RES, 8, 2048),
            "write_detail": ("BOOLEAN", {"default": True}),
            "prefix": ("STRING", {"default": ""}),
            "indent": _i(1, 0, 8),
        }}
    RETURN_TYPES = (GEO, "STRING", "FLOAT", "INT")
    RETURN_NAMES = ("geo", "json", "value", "int")
    FUNCTION = "run"; CATEGORY = CAT + "/output"

    def run(self, geo, pick, compute_uv, compute_quality, uv_attrib, uv_res,
            write_detail, prefix, indent):
        m = _mtr.metrics(geo, uv=compute_uv, quality=compute_quality,
                         uv_attrib=uv_attrib, res=uv_res)
        out = _mtr.write_detail(geo, m, prefix) if write_detail else geo
        key = str(pick).strip()
        if key and key not in m:
            raise KeyError(f"No metric '{key}'. Available: {sorted(m)}")
        v = float(m[key]) if key else 0.0
        return (out, json.dumps(m, ensure_ascii=False, sort_keys=True,
                                indent=(int(indent) or None)),
                v, int(round(v)))


class PCG_SequenceMotion:
    """
    Geometry sequence + camera sequence -> **motion vector sequence**. The moving-geometry case.

    `Render Sequence`'s motion vectors can only capture camera motion (the geometry is one static copy). This node
    takes the geometry sequence from `For-Each Frame End`, so motion vectors of deformation, growth and fracturing can all
    be computed -- and that is exactly the one thing on the video side nobody else can compute: optical flow can only estimate; here it is analytic.

    Geometry and cameras must be equal in number, or only 1 camera is given (fixed camera). The symptom of being one frame off is motion
    vectors shifted by one step as a whole, and warping gives double images, so a mismatch raises an error directly.

    The last frame has no next frame: with loop=True it wraps to frame 0, otherwise it gives all zeros + an all-1
    disocclusion.
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "geoseq": (GEOSEQ,),
            "cams": (CAMSEQ,),
            "units": (list(_seq.UNITS),),
            "depth_bias": _f(0.02, 0.0, 10.0, 0.001),
            "silhouette_guard": _i(1, 0, 64),
            "loop": ("BOOLEAN", {"default": True}),
            "group": _group(),
            "device": _dev("numpy"),
        }}
    RETURN_TYPES = (COPSEQ, "INT"); RETURN_NAMES = ("seq", "frames")
    FUNCTION = "run"; CATEGORY = CAT + "/render"

    def run(self, geoseq, cams, units, depth_bias, silhouette_guard, loop,
            group, device):
        seq = _seq.motion_sequence(geoseq, cams, group, units, depth_bias,
                                   silhouette_guard, loop, device)
        return (seq, len(seq))


class PCG_FileCache:
    """
    Geometry disk cache -- mirrors Houdini's File Cache SOP.

    Geometry is an object living in the Python process and **can't go into the workflow json**.
    So after closing and reopening ComfyUI, the whole chain has to be recomputed from scratch. With a long chain (booleans, decimation,
    UV unwrapping, things that are slow to begin with) every session start means waiting several minutes, though most of it hasn't changed.
    Compute once and write to disk, read from disk afterwards.

    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    When reading from disk **upstream really is not executed** -- thanks to lazy inputs
    ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    This is the whole reason the node saves time, and the easiest place to get it wrong. ComfyUI only drives evaluation
    from output nodes; a node "deciding to read from disk" does not stop its upstream from being computed -- in which case
    the cache would be useless, just writing an extra file for nothing.

    So the `geo` input is declared `{"lazy": True}` and `check_lazy_status` is implemented:
    in the read-from-disk case it returns an empty list, and ComfyUI **doesn't touch upstream at all**.
    (`PCG_Switch` skips unselected branches with the same mechanism.)

    Mode:
        auto    read if the file exists, otherwise compute once and write it out -- use this day to day
        write   always recompute and overwrite. Use it to refresh the cache after changing upstream
        read    always read from disk. Errors if the file doesn't exist, and **never** computes upstream

    In the path, `$F` / `$F4` are replaced by the frame number (`$F4` zero-pads to 4 digits, otherwise file names sort wrongly),
    `$V` by the version number. Use with For-Each Frame Block for per-frame caches.

    The format is npz + a JSON manifest, **no pickle** -- cache files travel with the project
    and get copied around, and `allow_pickle` is equivalent to executing arbitrary code from the file; a geometry cache shouldn't
    have that much power. The cost is that prim_data only accepts numpy arrays (measured: the whole repo has only the voxels /
    knots uses, all arrays).
    """
    @classmethod
    def INPUT_TYPES(cls):
        return {"required": {
            "mode": (list(_gcache.MODES),),
            "file": ("STRING", {
                "default": "pcg_cache/geo_$F4.npz",
                "tooltip": "Relative to ComfyUI's output directory; $F/$F4 frame number, $V version"}),
            "frame": _i(0, -1000000, 1000000),
            "version": _i(1, 0, 100000),
            "compress": ("BOOLEAN", {"default": True}),
            "reload": ("INT", {
                "default": 0, "min": 0, "max": 0xffffffff,
                "tooltip": "Change this number to force one re-read / re-write"}),
        }, "optional": {
            # lazy is the core of this node: when reading from disk it **doesn't touch upstream at all**. See the class docstring.
            "geo": (GEO, {"lazy": True}),
        }}
    RETURN_TYPES = (GEO, "STRING"); RETURN_NAMES = ("geo", "path")
    FUNCTION = "run"; CATEGORY = CAT + "/output"

    def check_lazy_status(self, mode, file, frame, version, compress,
                          reload, geo=None):
        # Reading from disk -> request no upstream inputs at all, so ComfyUI never computes them
        return [] if _gcache.will_read(mode, file, frame, version) else ["geo"]

    def run(self, mode, file, frame, version, compress, reload, geo=None):
        return _gcache.run_cache(mode, file, frame, version, compress, geo)
