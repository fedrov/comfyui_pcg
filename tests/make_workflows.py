"""
Generates the example workflows in example_workflows/ (ComfyUI UI format, drag them in and they work).

Why generate them with a script instead of wiring them up in the UI and exporting: in the UI format widgets_values is a
**positional** array; add one input to a node or change the order, and a hand-saved workflow silently shifts (values land on other
parameters, no error). The script reads the order from the **live** INPUT_TYPES, so after changing the plugin just run it again;
test_aiterrain.py then converts the generated files to API format and actually runs the PCG nodes.

The input order of the core nodes (checkpoint, sampler, ControlNet, MoGe, Depth Anything) is copied from
ComfyUI 0.30's /object_info (measured on a ComfyUI 0.30 install) and written into CORE.

Usage: python make_workflows.py [output dir]
"""
from __future__ import annotations

import json
import math
import os
import sys

_R = os.path.dirname(os.path.abspath(__file__))
for _c in (_R, os.path.dirname(_R), os.path.dirname(os.path.dirname(_R)),
           "/tmp/pcgpkg"):
    if os.path.isdir(os.path.join(_c, "comfyui_pcg")):
        sys.path.insert(0, _c)
        _PKG = os.path.join(_c, "comfyui_pcg")
        break

WIDGET_TYPES = ("INT", "FLOAT", "STRING", "BOOLEAN", "COMBO")

# Core nodes: (inputs [(name, type or list of options, default)], outputs [(name, type)])
# A list type means a combo box; upper-case ones like "IMAGE" are sockets
CORE = {
    "CheckpointLoaderSimple": (
        [("ckpt_name", ["SDXL\\RealVisXL_V4.0.safetensors"], None)],
        [("MODEL", "MODEL"), ("CLIP", "CLIP"), ("VAE", "VAE")]),
    "CLIPTextEncode": (
        [("text", "STRING", ""), ("clip", "CLIP", None)],
        [("CONDITIONING", "CONDITIONING")]),
    "ControlNetLoader": (
        [("control_net_name",
          ["SDXL\\controlnet-union-sdxl-1_promax.safetensors"], None)],
        [("CONTROL_NET", "CONTROL_NET")]),
    "SetUnionControlNetType": (
        [("control_net", "CONTROL_NET", None),
         ("type", ["auto", "openpose", "depth", "hed/pidi/scribble/ted",
                   "canny/lineart/anime_lineart/mlsd", "normal", "segment",
                   "tile", "repaint"], "depth")],
        [("CONTROL_NET", "CONTROL_NET")]),
    "ControlNetApplyAdvanced": (
        [("positive", "CONDITIONING", None), ("negative", "CONDITIONING", None),
         ("control_net", "CONTROL_NET", None), ("image", "IMAGE", None),
         ("strength", "FLOAT", 1.0), ("start_percent", "FLOAT", 0.0),
         ("end_percent", "FLOAT", 1.0), ("vae", "VAE", None)],
        [("positive", "CONDITIONING"), ("negative", "CONDITIONING")]),
    "EmptyLatentImage": (
        [("width", "INT", 1024), ("height", "INT", 1024),
         ("batch_size", "INT", 1)],
        [("LATENT", "LATENT")]),
    "KSampler": (
        [("model", "MODEL", None), ("seed", "SEED", 0), ("steps", "INT", 28),
         ("cfg", "FLOAT", 5.0),
         ("sampler_name", ["euler", "dpmpp_2m", "dpmpp_2m_sde"], "dpmpp_2m"),
         ("scheduler", ["simple", "karras", "normal"], "karras"),
         ("positive", "CONDITIONING", None), ("negative", "CONDITIONING", None),
         ("latent_image", "LATENT", None), ("denoise", "FLOAT", 1.0)],
        [("LATENT", "LATENT")]),
    "VAEDecode": (
        [("samples", "LATENT", None), ("vae", "VAE", None)],
        [("IMAGE", "IMAGE")]),
    "VAEEncode": (
        [("pixels", "IMAGE", None), ("vae", "VAE", None)],
        [("LATENT", "LATENT")]),
    "ImageScale": (
        [("image", "IMAGE", None),
         ("upscale_method", ["nearest-exact", "bilinear", "area", "bicubic", "lanczos"], "nearest-exact"),
         ("width", "INT", 512), ("height", "INT", 512), ("crop", ["disabled", "center"], "disabled")],
        [("IMAGE", "IMAGE")]),
    "SaveImage": (
        [("images", "IMAGE", None), ("filename_prefix", "STRING", "pcg/ai")],
        []),
    "SaveAnimatedWEBP": (
        [("images", "IMAGE", None), ("filename_prefix", "STRING", "ComfyUI"), ("fps", "FLOAT", 6.0),
         ("lossless", "BOOLEAN", False), ("quality", "INT", 80), ("method", ["default", "fastest", "slowest"],
                                                                     "default")],
        []),
    "PreviewImage": ([("images", "IMAGE", None)], []),
    "LoadImage": (
        [("image", ["example.png"], "example.png"), ("upload", "UPLOAD",
                                                      "image")],
        [("IMAGE", "IMAGE"), ("MASK", "MASK")]),
    "DepthAnythingV2Preprocessor": (
        [("image", "IMAGE", None),
         ("ckpt_name", ["depth_anything_v2_vitl.pth", "depth_anything_v2_vitb.pth",
                        "depth_anything_v2_vits.pth"],
          "depth_anything_v2_vitl.pth"),
         ("resolution", "INT", 768)],
        [("IMAGE", "IMAGE")]),
    "LoadMoGeModel": (
        [("model_name", ["moge_2_vitl_normal.safetensors"], None)],
        [("MOGE_MODEL", "MOGE_MODEL")]),
    "MoGeInference": (
        [("moge_model", "MOGE_MODEL", None), ("image", "IMAGE", None),
         ("resolution_level", "INT", 9), ("fov_x_degrees", "FLOAT", 0.0),
         ("batch_size", "INT", 4), ("force_projection", "BOOLEAN", True),
         ("apply_mask", "BOOLEAN", True)],
        [("moge_geometry", "MOGE_GEOMETRY")]),
}


def _pcg_spec(cls):
    it = cls.INPUT_TYPES()
    ins = []
    for sect in ("required", "optional"):
        for name, spec in (it.get(sect) or {}).items():
            t = spec[0]
            opt = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) \
                else {}
            if isinstance(t, (list, tuple)):
                ins.append((name, list(t), opt.get("default", t[0])))
            else:
                ins.append((name, t, opt.get("default")))
    outs = list(zip(getattr(cls, "RETURN_NAMES", None)
                    or cls.RETURN_TYPES, cls.RETURN_TYPES))
    return ins, outs


def spec_of(ntype):
    if ntype in CORE:
        return CORE[ntype]
    from comfyui_pcg import NODE_CLASS_MAPPINGS as M
    return _pcg_spec(M[ntype])


def is_widget(t):
    return isinstance(t, list) or t in WIDGET_TYPES or t in ("SEED",
                                                              "UPLOAD")


COLLAPSE_ABOVE = 300
KEEP_OPEN = {"PreviewImage", "SaveImage", "LoadImage", "PCG_Viewport", "Note"}


class Graph:
    def __init__(self):
        self.nodes = []
        self.links = []

    def add(self, ntype, pos, title=None, node_mode=0, size=None, **values):
        if "size_" in values:                         # a node input called size (COP Text): size is the UI box here
            values["size"] = values.pop("size_")
        ins, outs = spec_of(ntype)
        names = [n for n, _, _ in ins]
        if ntype == "PCG_COPWrangle":
            # the example workflows run their COP Wrangles on CUDA when there is one (the node's own default stays
            # numpy, so workflows saved before that option keep their numbers)
            values.setdefault("compute", "auto")
        for k in values:
            if k not in names:
                raise KeyError(f"{ntype} has no input {k} (has {names})")
        # node_mode is the node's mute state (0 normal / 2 muted / 4 bypassed), not called mode:
        # several nodes have an input called mode themselves (Composite, HeightField from
        # Depth); the first version swallowed it here and Composite silently used the default over
        n = {"id": len(self.nodes) + 1, "type": ntype, "pos": list(pos),
             "mode": node_mode, "title": title, "values": values, "ins": ins,
             "outs": outs, "in_links": {}, "out_links": {},
             "size": size, "props": {}}
        self.nodes.append(n)
        return n

    def note(self, pos, text, size=(420, 200), title="Note"):
        n = {"id": len(self.nodes) + 1, "type": "Note", "pos": list(pos),
             "mode": 0, "title": title, "text": text, "size": list(size)}
        self.nodes.append(n)
        return n

    def link(self, a, out, b, inp):
        onames = [o for o, _ in a["outs"]]
        if out not in onames:
            raise KeyError(f"{a['type']} has no output {out} (has {onames})")
        slot = onames.index(out)
        otype = a["outs"][slot][1]
        itype = dict((n, t) for n, t, _ in b["ins"]).get(inp)
        if itype is None:
            raise KeyError(f"{b['type']} has no input {inp}")
        want = "FLOAT" if itype == "FLOAT" else itype
        if not isinstance(want, list) and want != otype and want != "*":
            raise TypeError(f"{a['type']}.{out} ({otype}) cannot connect to "
                            f"{b['type']}.{inp} ({itype})")
        lid = len(self.links) + 1
        self.links.append([lid, a["id"], slot, b["id"], inp, otype])
        b["in_links"][inp] = lid
        a["out_links"].setdefault(slot, []).append(lid)
        return lid

    # ────────────────────────────────────────────────────── UI format
    def to_ui(self):
        nodes = []
        links = []
        for L in self.links:
            lid, src, slot, dst, inp, t = L
            dn = self.nodes[dst - 1]
            socket_names = [n for n, ty, _ in dn["ins"]
                            if not is_widget(ty) or n in dn["in_links"]]
            links.append([lid, src, slot, dst, socket_names.index(inp), t])
        order = self._order()
        for n in self.nodes:
            if n["type"] == "Note":
                nodes.append({"id": n["id"], "type": "Note", "pos": n["pos"],
                              "size": n["size"], "flags": {},
                              "order": order[n["id"]], "mode": 0,
                              "title": n["title"],
                              "properties": {"text": ""},
                              "widgets_values": [n["text"]],
                              "color": "#432", "bgcolor": "#653"})
                continue
            inputs = []
            wv = []
            for name, t, d in n["ins"]:
                if is_widget(t):
                    v = n["values"].get(name, d)
                    if isinstance(t, list) and v is None:
                        v = t[0]
                    if t == "SEED":
                        wv += [v, "fixed"]
                    else:
                        wv.append(v)
                    if name in n["in_links"]:
                        inputs.append({"name": name, "type": "FLOAT"
                                       if t == "FLOAT" else t,
                                       "link": n["in_links"][name],
                                       "widget": {"name": name}})
                else:
                    inputs.append({"name": name, "type": t,
                                   "link": n["in_links"].get(name)})
            outputs = []
            for k, (oname, otype) in enumerate(n["outs"]):
                outputs.append({"name": oname, "type": otype,
                                "links": n["out_links"].get(k, []),
                                "slot_index": k})
            nw = sum(1 for _, t, _ in n["ins"] if is_widget(t))
            size = n["size"] or [340, 46 + 24 * (nw + max(
                len(outputs), len(inputs) - sum(
                    1 for i in inputs if "widget" in i)))]
            # big graphs (the open world, the modular city: hundreds of nodes) open with the working nodes collapsed:
            # their titles say what they do, and the canvas does not carry hundreds of widgets (a code box is a DOM
            # element the frontend repositions on every frame). Previews, viewports and notes stay open
            collapse = len(self.nodes) > COLLAPSE_ABOVE and n["type"] not in KEEP_OPEN
            d = {"id": n["id"], "type": n["type"], "pos": n["pos"],
                 "size": size, "flags": {"collapsed": True} if collapse else {}, "order": order[n["id"]],
                 "mode": n["mode"], "inputs": inputs, "outputs": outputs,
                 "properties": {"Node name for S&R": n["type"], **n["props"]},
                 "widgets_values": wv}
            if n["title"]:
                d["title"] = n["title"]
            nodes.append(d)
        return {"last_node_id": len(self.nodes),
                "last_link_id": len(self.links), "nodes": nodes,
                "links": links, "groups": [], "config": {},
                "extra": {"ds": {"scale": 0.55, "offset": [40, 60]}},
                "version": 0.4}

    def _order(self):
        deps = {n["id"]: set() for n in self.nodes}
        for _, src, _, dst, _, _ in self.links:
            deps[dst].add(src)
        order, done = {}, set()
        k = 0
        while len(done) < len(deps):
            ready = sorted(i for i, d in deps.items()
                           if i not in done and d <= done)
            for i in ready:
                order[i] = k
                k += 1
                done.add(i)
        return order


# ═══════════════════════════════════════════════════ Workflow 1: terrain -> AI texture
def terrain_to_ai():
    g = Graph()
    X = [0, 380, 760, 1140, 1520, 1900, 2280]
    # Stack down in columns (height estimated from how tall the frontend actually draws it, see Col); node add order unchanged, ids unchanged
    C0, C1, C2, C3, C4, C5, C6 = (Col(g, x, width=340) for x in X)
    g.note((X[0], -330), size=(740, 290), title="Terrain -> AI texture (read me first)",
           text=(
               "A complete procedural terrain -> diffusion model -> back onto the mesh chain.\n\n"
               "1) The two left columns are the terrain: noise -> stream power erosion (cuts river valleys) -> erosion filter -> "
               "thermal erosion -> hydraulic erosion (gullies + sediment, accumulated into debris) -> flow accumulation (rivers, lakes) "
               "-> Splat Map (grass / sediment / rock / snow / water, "
               "the five layers sum to 1 everywhere).\n"
               "2) Regional Prompt writes prompts per splat-layer region (one per line, later lines "
               "take priority); Control Image's height mode outputs a top-down depth map (high = white).\n"
               "3) SDXL + union ControlNet (depth) produces a top-down texture aligned pixel for pixel "
               "with the height field.\n"
               "4) COP Import reads the texture back into COP, Composite puts it into the terrain's albedo layer, "
               "HeightField to Mesh outputs a mesh with Cd=albedo, Geometry Preview's "
               "color mode shows the colours directly, Export Mesh writes a glb.\n\n"
               "Models: swap the checkpoint and ControlNet for your own (an SDXL union / depth "
               "one works). The erosion runs at 512² and is upsampled to 1024² (with a fine relief on top), the generation size, so the "
               "masks, the control image and the texture line up pixel for pixel."))
    noise = C0("PCG_COPNoise", resolution_x=512,
                  resolution_y=512, noise_type="simplex", fractal="standard",
                  frequency=3.0, octaves=6, roughness=0.5, amplitude=0.06,
                  rand_seed=7)
    sp = C0("PCG_COPStreamPower", iterations=60,
               routing="rho8", erodibility=0.03, uplift=0.0, diffusion=0.02,
               rand_seed=7)
    g.link(noise, "cop", sp, "cop")
    ero = C1("PCG_COPErosion", amplitude=0.003,
                wavelength=40.0, rand_seed=7)
    g.link(sp, "cop", ero, "cop")
    th = C1("PCG_COPThermalErosion", talus_angle=38.0,
               iterations=12)
    g.link(ero, "cop", th, "cop")
    hy = C0("PCG_COPHydraulicErosion", rand_seed=7)
    g.link(th, "cop", hy, "cop")
    upr = C0("PCG_COPResize", title="Upsample to 1024² (the generation size)", resolution_x=1024,
             resolution_y=1024)
    g.link(hy, "cop", upr, "cop")
    fin = C0("PCG_COPWrangle", title="Fine relief", code=(
        "n = noise(set(@u * 140, @v * 140, 3.3)) - 0.5 + 0.5 * (noise(set(@u * 300, @v * 300, 8.1)) - 0.5)\n"
        "@C = @C + 0.0012 * n"))
    g.link(upr, "cop", fin, "cop")
    fa = C1("PCG_COPFlowAccumulation", method="d8",
               river_area=0.004, river_softness=0.4)
    g.link(fin, "cop", fa, "cop")
    spl = C2("PCG_COPSplatMap", rock_angle=42.0,
                snow_line=0.78, lake_min=0.003)
    g.link(fa, "cop", spl, "cop")
    ci = C2("PCG_ControlImage", kind="height", mask_layer="")
    g.link(spl, "cop", ci, "cop")
    pv_c = C2("PreviewImage", title="Control image: height (high = white)")
    g.link(ci, "image", pv_c, "images")

    ck = C3("CheckpointLoaderSimple")
    rp = C3("PCG_RegionalPrompt")
    g.link(ck, "CLIP", rp, "clip")
    g.link(spl, "cop", rp, "cop")
    pv_r = C3("PreviewImage", title="Region preview")
    g.link(rp, "preview", pv_r, "images")
    neg = C3("CLIPTextEncode", title="Negative",
                text="perspective, horizon, sky, clouds, text, watermark, "
                     "people, buildings, blurry, lowres")
    g.link(ck, "CLIP", neg, "clip")

    cn = C4("ControlNetLoader")
    ut = C4("SetUnionControlNetType", type="depth")
    g.link(cn, "CONTROL_NET", ut, "control_net")
    ap = C4("ControlNetApplyAdvanced", strength=0.85,
               end_percent=0.85)
    g.link(rp, "conditioning", ap, "positive")
    g.link(neg, "CONDITIONING", ap, "negative")
    g.link(ut, "CONTROL_NET", ap, "control_net")
    g.link(ci, "image", ap, "image")
    g.link(ck, "VAE", ap, "vae")
    lat = C4("EmptyLatentImage")
    ks = C4("KSampler", seed=7)
    g.link(ck, "MODEL", ks, "model")
    g.link(ap, "positive", ks, "positive")
    g.link(ap, "negative", ks, "negative")
    g.link(lat, "LATENT", ks, "latent_image")
    dec = C4("VAEDecode")
    g.link(ks, "LATENT", dec, "samples")
    g.link(ck, "VAE", dec, "vae")
    sv = C5("SaveImage", filename_prefix="pcg/terrain_albedo",
               size=[340, 400])
    g.link(dec, "IMAGE", sv, "images")

    imp = C5("PCG_COPImport", layer="albedo")
    g.link(dec, "IMAGE", imp, "image")
    cmp_ = C5("PCG_COPComposite", mode="replace", layer="C",
                 foreground_layer="albedo", output_layer="albedo")
    g.link(spl, "cop", cmp_, "background")
    g.link(imp, "cop", cmp_, "foreground")
    msh = C6("PCG_COPHeightfieldToMesh", step=2,
                attribs="Cd=albedo")
    g.link(cmp_, "cop", msh, "cop")
    prv = C6("PCG_PreviewImage", width=1600, height=1200,
                elevation=35.0, azimuth=20.0, shading="color", look="studio")
    g.link(msh, "geo", prv, "geo")
    pvm = C6("PreviewImage", title="Textured terrain mesh",
                size=[420, 460])
    g.link(prv, "image", pvm, "images")
    ex = C6("PCG_ExportMesh", filename="pcg/terrain_ai")
    g.link(msh, "geo", ex, "geo")
    return g


# ═══════════════════════════════════════════════════ Workflow 2: an image -> terrain
def image_to_terrain():
    g = Graph()
    X = [0, 380, 760, 1140, 1520]
    C0, C1, C2, C3, C4 = (Col(g, x, width=340) for x in X)
    g.note((X[0], -360), size=(760, 320), title="An image -> terrain (read me first)",
           text=(
               "Lifts a landscape image (a photo or an AI-painted perspective view) into a top-down height field, then feeds the terrain chain.\n\n"
               "**Pick your own landscape in Load Image first**: it opens on ComfyUI's example.png, a cartoon figure against a flat sky - "
               "lifted, the sky turns into a wall at the back and the figure into a spike. Wanted: ground running into the distance, a "
               "camera looking slightly down, a real horizon.\n\n"
               "By default it uses Depth Anything V2 (comfyui_controlnet_aux, the first run "
               "downloads the weights automatically): it outputs **relative inverse depth**, determined only up to scale and shift; "
               "Shift and FOV X are guesses - guess wrong and the terrain gets bent, not uniformly scaled.\n\n"
               "The more accurate route is MoGe (built into ComfyUI core): camera-space points, metric scale "
               "and a sky mask are all provided. Put the MoGe model into models/geometry_estimation/, "
               "select the two greyed-out MoGe nodes below and press Ctrl+M to unmute them - the wires are already "
               "connected: while muted, the frontend drops inputs connected to muted nodes entirely, "
               "so HeightField from Depth uses depth; after unmuting, moge_geometry "
               "takes priority.\n\n"
               "HeightField from Depth's mask layer marks which cells were actually measured; places behind the mountains "
               "that can't be seen are filled by push-pull, i.e. guessed. The world_size output is already wired "
               "downstream, so the scale matches automatically."))
    li = C0("LoadImage")
    da = C1("DepthAnythingV2Preprocessor", resolution=1024)
    g.link(li, "IMAGE", da, "image")
    pvd = C1("PreviewImage", title="Depth (near = white)")
    g.link(da, "IMAGE", pvd, "images")
    lm = C0("LoadMoGeModel", node_mode=2)
    mi = C1("MoGeInference", node_mode=2)
    g.link(lm, "MOGE_MODEL", mi, "moge_model")
    g.link(li, "IMAGE", mi, "image")
    lf = C2("PCG_COPHeightfieldFromDepth", mode="perspective",
               resolution=640, depth_kind="disparity", fov_x=60.0)
    g.link(da, "IMAGE", lf, "depth")
    g.link(mi, "moge_geometry", lf, "moge_geometry")
    g.link(li, "IMAGE", lf, "image")
    sp = C2("PCG_COPStreamPower", iterations=30,
               erodibility=0.02, diffusion=0.01)
    g.link(lf, "cop", sp, "cop")
    g.link(lf, "world_size", sp, "world_size")
    msh = C3("PCG_COPHeightfieldToMesh", step=1,
                attribs="Cd=albedo mask")
    g.link(sp, "cop", msh, "cop")
    g.link(lf, "world_size", msh, "world_size")
    prv = C3("PCG_PreviewImage", width=1600, height=1200,
                elevation=30.0, azimuth=0.0, shading="color", look="studio")
    g.link(msh, "geo", prv, "geo")
    pvm = C4("PreviewImage", title="Lifted terrain",
                size=[420, 460])
    g.link(prv, "image", pvm, "images")
    ex = C3("PCG_ExportMesh", filename="pcg/terrain_from_image")
    g.link(msh, "geo", ex, "geo")
    return g


# ═══════════════════════════════════════════════════ Layout
# The first two workflows have hand-placed coordinates; the later ones have more nodes, so they stack down in columns, with height estimated
# from "how tall the frontend actually draws it": sections whose toggle is off are collapsed (the web/pcg_sections.js rule: the last gate in a section
# decides), and COP nodes have a thumbnail underneath as wide as the node (pcg_cop_preview.js).
# An inaccurate estimate only makes the gaps between nodes uneven; nodes never overlap.
def _sections(ntype):
    if ntype in CORE:
        return {}
    from comfyui_pcg import NODE_CLASS_MAPPINGS as M
    it = M[ntype].INPUT_TYPES()
    out = {}
    for sect in ("required", "optional"):
        for name, spec in (it.get(sect) or {}).items():
            o = spec[1] if len(spec) > 1 and isinstance(spec[1], dict) else {}
            if isinstance(o.get("section"), str):
                out[name] = (o["section"], bool(o.get("section_gate")))
    return out


def est_height(n, width):
    """
    How tall a node is. PCG nodes are replaced by a parameter panel in the frontend (web/pcg_panel.js): use panel.py's estimate
    (computed from the panel's tabs / collapsible sections / hidewhen at the current parameter values; coefficients measured in the real frontend, error within 3%);
    other nodes are counted one native widget row at a time.
    """
    if n["type"].startswith("PCG_"):
        from comfyui_pcg import NODE_CLASS_MAPPINGS as M
        from comfyui_pcg.panel import panel_applies, estimate_node_height
        cls = M[n["type"]]
        it = cls.INPUT_TYPES()
        if panel_applies(n["type"], it):
            linked = [name for name, t, _ in n["ins"]
                      if is_widget(t) and name in n["in_links"]]
            # (+40 on image nodes: frontend 1.47 draws the image preview area about 35 px taller than measured before)
            return estimate_node_height(
                n["type"], it, len(n["outs"]), n["values"], max(width, 340), linked,
                any(t == "COPIMAGE" for _, t in n["outs"])) + (40 if any(t == "COPIMAGE" for _, t in n["outs"]) else 0)
    meta = _sections(n["type"])
    gates, members, cur = {}, [], None
    vis = 0
    for name, t, d in n["ins"]:
        if not is_widget(t) or name in n["in_links"]:
            continue
        info = meta.get(name)
        if info:
            cur = info[0]
        if info and info[1]:
            gates[cur] = n["values"].get(name, d)
            vis += 1
        elif cur is not None and (info or cur in gates):
            members.append(cur)
        else:
            vis += 1
    vis += sum(1 for sec in members if gates.get(sec, True) is not False)
    socks = sum(1 for name, t, _ in n["ins"]
                if not is_widget(t) or name in n["in_links"])
    h = 34 + 22 * max(socks, len(n["outs"])) + 25 * vis
    if any(t == "COPIMAGE" for _, t in n["outs"]):
        h += width + 50
    if n["type"] in ("PCG_COPWrangle", "PCG_Wrangle", "PCG_VolumeWrangle"):
        # the frontend sizes a code box by its text (a long one is up to ~60 px taller than the estimate above)
        h += 70
    return h


class Col:
    """A column of nodes, stacked top to bottom."""

    def __init__(self, g, x, y=0, width=340, gap=44):
        self.g, self.x, self.y, self.w, self.gap = g, x, y, width, gap

    def __call__(self, ntype, title=None, size=None, node_mode=0, **values):
        if size is None and ntype in ("PreviewImage", "SaveImage", "LoadImage"):
            size = [self.w, self.w + 60]              # image previews need a square area
        n = self.g.add(ntype, (self.x, self.y), title=title,
                       node_mode=node_mode, size=size, **values)
        if size is None:
            n["size"] = [max(self.w, 340) if ntype.startswith("PCG_") else self.w,
                         est_height(n, self.w)]
        self.y += n["size"][1] + self.gap
        return n

    def note(self, text, h=220, title="Note", w=None):
        n = self.g.note((self.x, self.y), text, size=(w or self.w, h),
                        title=title)
        self.y += h + self.gap
        return n


# ═══════════════════════════════════════════════════ Workflow 3: rock garden (pure SOP)
def rock_garden():
    g = Graph()
    W = 360
    A, B, C, D = (Col(g, x, width=W) for x in (0, 420, 840, 1260))
    E = Col(g, 1680, width=560)
    A.note(size_note := (
        "Purely procedural modelling, no model files at all.\n\n"
        "① Left column: a rock library. For-Each (count mode) runs 8 times; each pass fills a small volume with a "
        "rock's signed distance field (the rock asset pipeline's: big broken faces with crisp arrises, chips, a "
        "flat bottom; rand_seed wired to iteration picks the shape, and seed % 4 the kind -- boulder, bedded slab, "
        "split shard, weathered block) and turns it into polygons. Match Size puts each rock's bottom on y = 0, "
        "Connectivity numbers each piece (class). Poly Reduce makes a low-poly set at 10% for the pebbles (LOD).\n\n"
        "② Second column: the ground as a height field (COP): a hybrid terrain fractal, a stream dug along a sine "
        "curve, then HeightField Erode -- rills down the slopes, scree at their feet, silt and gravel where the water "
        "slows -- and its masks colour the ground (soil on steep ground, scree on the debris, gravel along the stream, "
        "grass lush where water runs and dry on the spurs) and place the rocks: boulders on the scree and the gentle "
        "ground, pebbles on the stream banks. Height Field to Mesh turns it into a mesh with those as point "
        "attributes; Attribute Promote makes the weights face groups (the group field just says @boulder > 0.5).\n\n"
        "③ Third column: Scatter and Align scatters the big rocks (Avoid Overlap pushes them apart with Point Relax, "
        "Tilt keeps them from all sitting upright), a Wrangle picks a random class for each point, "
        "Copy to Points with Piece Attribute = class picks rocks by number - one node places all 8 kinds. "
        "Pebbles work the same way, using the low-poly library, no avoidance, more tilt.\n\n"
        "④ Rocks get a stone colour per kind and moss on the faces that point up, are merged with the terrain, and "
        "output a preview image, a 3D viewport and a glb."),
        h=600, title="Rock garden (read me first)", w=W)
    del size_note

    # ① Rock library: the rock asset pipeline's SDF at 7 cm voxels (a garden needs many, so lighter than an asset)
    vol = A("PCG_Volume", title="Sampling volume (2.8 × 2.5 × 2.6 m, 7 cm voxels)", res_x=40, res_y=36, res_z=37,
            size_x=2.8, size_y=2.5, size_z=2.6, value=1.0)
    fb = A("PCG_ForEachBegin", title="Each rock (count × 8)", method="fetch_input",
           iterate_over="count", iterations=8)
    g.link(vol, "geo", fb, "geo")
    sdf = A("PCG_VolumeWrangle", title="Rock SDF (seed = which rock)", code=ROCK_SDF)
    g.link(fb, "geo", sdf, "geo")
    g.link(fb, "iteration", sdf, "rand_seed")
    cvt = A("PCG_Convert", title="Voxels → polygons", convert_to="polygons")
    g.link(sdf, "geo", cvt, "geo")
    nm = A("PCG_Normal", cusp_angle=180.0)
    g.link(cvt, "geo", nm, "geo")
    ms = B("PCG_MatchSize", title="Bottom on the ground (sunk 0.15 more)", justify_y="min",
           use_justify_to=True, offset_y=-0.15)
    g.link(nm, "geo", ms, "geo")
    fe = B("PCG_ForEachEnd", gather="merge")
    g.link(ms, "geo", fe, "geo")
    g.link(fb, "loop", fe, "loop")
    cn = B("PCG_Connectivity", title="Number each piece → prim class", cls="prim",
           attribute="class")
    g.link(fe, "geo", cn, "geo")
    lib = B("PCG_Normal", title="Rock library (8 pieces)", cusp_angle=180.0)
    g.link(cn, "geo", lib, "geo")
    low = B("PCG_PolyReduce", title="Low-poly library (for pebbles)", keep_percent=10.0)
    g.link(lib, "geo", low, "geo")

    # ② Terrain: a height field (metres; 40 m over 256², 16 cm cells), eroded, its masks as colour and weights
    tz = C("PCG_COPNoise", title="Ground relief (40 m, 256²)", resolution_x=256, resolution_y=256,
           noise_type="simplex", fractal="hybrid_terrain", frequency=2.0, octaves=7, roughness=0.55,
           amplitude=8.0, rand_seed=3)
    ts = C("PCG_COPWrangle", title="Dig a stream", code=(
        "# world x, z of the pixel (the mesh: x right, v toward -z); the distance to a sine curve, a trench along it\n"
        "x = (@u - 0.5) * 40\n"
        "z = (0.5 - @v) * 40\n"
        "@dstream = abs(z - 5 * sin(x * 0.16) - 2)\n"
        "@C = @C - 1.4 * (1 - smoothstep(0.0, 3.0, @dstream))"))
    g.link(tz, "cop", ts, "cop")
    te = C("PCG_COPHeightfieldErode", title="Erode: rills, scree, silt (masks flow / debris / sediment)",
           strength=1.0, world_size=40.0, iterations=200, rain=0.02, capacity=4.0, erode_rate=0.25,
           deposit_rate=0.2, talus_angle=38.0, thermal_rate=0.1, bed_change_limit=0.03)
    g.link(ts, "cop", te, "cop")
    # rills and spurs finer than the solver carves at 16 cm cells: the erosion filter (a gully pattern that follows
    # the slope), about 25 cm deep at a 2.5 m spacing (16 pixels)
    tr = C("PCG_COPErosion", title="Rills (erosion filter)", strength=1.0, world_size=40.0, amplitude=0.25,
           wavelength=16.0, octaves=3, steepness=2.0, out_layer="C", mask_layer="")
    g.link(te, "cop", tr, "cop")
    tnm = C("PCG_COPHeightToNormal", title="Slope (normal)", strength=1.0, world_size=40.0, out_layer="N")
    g.link(tr, "cop", tnm, "cop")
    tw = C("PCG_COPWrangle", title="Colour + scatter weights (from the masks)", code=(
        "d = @dstream\n"
        "steep = smoothstep(0.25, 0.5, 1 - @N.z)\n"
        "sed = smoothstep(0.08, 0.4, @sediment)\n"
        "deb = smoothstep(0.02, 0.12, @debris)\n"
        "flw = smoothstep(0.55, 0.9, @flow)\n"
        "# grass: lush where water runs, dry on the spurs, in broad patches with a fine mottle\n"
        "x = @u * 40\n"
        "y = @v * 40\n"
        "dry = clamp(smoothstep(0.35, 0.65, noise(set(x * 0.12, y * 0.12, 7.7))) * 0.7 + 0.3 * noise(set(x * 1.3, y * 1.3, 2.1)) - 0.6 * flw, 0, 1)\n"
        "c = lerp(set(0.21, 0.27, 0.12), set(0.38, 0.36, 0.21), dry)\n"
        "# darker, damper along the rills\n"
        "c = c * (1 - 0.25 * flw) * (0.88 + 0.24 * noise(set(x * 2.2, y * 2.2, 4.4)))\n"
        "# bare soil on the steep ground, grey scree where slopes slumped, pale silt and gravel where water dropped it\n"
        "c = lerp(c, set(0.40, 0.31, 0.22), steep)\n"
        "c = lerp(c, set(0.47, 0.45, 0.41) * (0.85 + 0.3 * noise(set(x * 3, y * 3, 5.5))), deb * 0.85)\n"
        "c = lerp(c, set(0.46, 0.42, 0.34), sed * 0.5)\n"
        "# the stream: a gravel bank, then water\n"
        "c = lerp(set(0.50, 0.46, 0.40), c, smoothstep(1.2, 2.2, d))\n"
        "@Cd = lerp(set(0.10, 0.22, 0.30), c, smoothstep(0.7, 1.0, d))\n"
        "# big rocks: where slopes shed scree and on gentle ground in noise patches, away from the stream (clusters)\n"
        "@boulder = clamp(max(deb * 1.4, (1 - steep) * smoothstep(0.5, 0.6, noise(set(x * 0.09, y * 0.09, 3.1)))), 0, 1)"
        " * smoothstep(3.0, 4.5, d)\n"
        "# pebbles: the stream banks, and the silt the water left\n"
        "@bank = clamp(smoothstep(0.7, 1.2, d) * (1 - smoothstep(1.8, 3.2, d)) + 0.5 * sed * (1 - smoothstep(3.0, 3.8, d)), 0, 1)"))
    g.link(tnm, "cop", tw, "cop")
    tm = C("PCG_COPHeightfieldToMesh", title="Terrain mesh (colour + scatter weights as point attributes)",
           strength=1.0, world_size=40.0, step=1, attribs="Cd boulder bank dstream")
    g.link(tw, "cop", tm, "cop")
    tp = C("PCG_AttribPromote", title="Weights → primitives (scatter groups need primitives)",
           original_name="boulder bank", original_class="point",
           new_class="prim", method="average", delete_original=False)
    g.link(tm, "geo", tp, "geo")

    # ③ Scatter + copy
    sa = D("PCG_ScatterAlign", title="Big rocks", group="@boulder > 0.5",
           mode="count", count=230, scale_min=0.3, scale_max=1.3,
           rotate_random=360.0, tilt=18.0, avoid_overlap=True,
           overlap_scale=1.1, relax_iterations=20, rand_seed=1)
    g.link(tp, "geo", sa, "geo")
    pk = D("PCG_Wrangle", title="Pick a random piece", code=(
        "i@class = floor(rand(@ptnum + 0.5) * 8)"))
    g.link(sa, "geo", pk, "geo")
    cp = D("PCG_CopyToPoints", title="Place rocks by class", piece_attribute="class")
    g.link(lib, "geo", cp, "source")
    g.link(pk, "geo", cp, "points")
    sb = D("PCG_ScatterAlign", title="Stream-bank pebbles", group="@bank > 0.3",
           mode="count", count=2600, scale_min=0.05, scale_max=0.2, tilt=40.0,
           rand_seed=2)
    g.link(tp, "geo", sb, "geo")
    pk2 = D("PCG_Wrangle", title="Pick a random piece", code=(
        "i@class = floor(rand(@ptnum + 0.25) * 8)"))
    g.link(sb, "geo", pk2, "geo")
    cp2 = D("PCG_CopyToPoints", title="Place pebbles (low-poly)", piece_attribute="class")
    g.link(low, "geo", cp2, "source")
    g.link(pk2, "geo", cp2, "points")
    rk = D("PCG_Merge", title="All rocks")
    g.link(cp, "geo", rk, "geo1")
    g.link(cp2, "geo", rk, "geo2")
    moss = D("PCG_Wrangle", title="Rock colour + moss", code=(
        "# the stone of each kind (class % 4, as the SDF's seed % 4): grey-brown boulder, buff slab, dark shard,\n"
        "# weathered grey block; mottled at the metre scale\n"
        "k = @class - 4 * floor(@class / 4)\n"
        "rock = where(k < 0.5, set(0.40, 0.37, 0.33), where(k < 1.5, set(0.52, 0.45, 0.35),"
        " where(k < 2.5, set(0.28, 0.28, 0.27), set(0.43, 0.42, 0.40))))\n"
        "rock = rock * (0.8 + 0.4 * noise(@P * 1.1)) * (0.9 + 0.2 * noise(@P * 6.0))\n"
        "# upward-facing faces × noise patches → moss\n"
        "m = smoothstep(0.55, 0.85, @N.y) * smoothstep(0.45, 0.62, noise(@P * 1.5))\n"
        "@Cd = lerp(rock, set(0.22, 0.27, 0.12), m)"))
    g.link(rk, "geo", moss, "geo")

    # ④ Output
    mg = E("PCG_Merge", title="Terrain + rocks")
    g.link(tp, "geo", mg, "geo1")
    g.link(moss, "geo", mg, "geo2")
    vp = E("PCG_Viewport", size=[560, 560])
    g.link(mg, "geo", vp, "geo")
    pr = E("PCG_PreviewImage", width=1600, height=1066, elevation=32.0,
           azimuth=30.0, shading="color", look="studio")
    g.link(mg, "geo", pr, "geo")
    pv = E("PreviewImage", title="Rock garden", size=[560, 460])
    g.link(pr, "image", pv, "images")
    ex = E("PCG_ExportMesh", filename="pcg/rock_garden")
    g.link(mg, "geo", ex, "geo")
    return g


# ═══════════════════════════════════════════════════ Workflow 4: city block (pure SOP)
def city_block():
    g = Graph()
    W = 360
    A, B, C, D = (Col(g, x, width=W) for x in (0, 420, 840, 1260))
    E = Col(g, 1680, width=560)
    A.note((
        "A whole city district, all primitive operations + groups, not a single hand-placed point.\n\n"
        "① Lots: a 9×9 grid of 12 m cells; Poly Extrude only insets without extruding (distance 0) to leave room for streets, "
        "Blast keeps the inset faces = 81 lots; a Wrangle computes heights on the primitives (taller towards the centre, "
        "rand by @primnum, in prim context @P is the face centre), crown heights and numbers; another inset ring "
        "separates the sidewalks.\n\n"
        "② Buildings: extrude by the prim attribute height (Local Control's Distance Attribute); "
        "Group Create's base says @height > 28 to select the tall buildings, Group Combine intersects them with the top faces, "
        "first inset to make a setback terrace, then extrude the tower by crown.\n\n"
        "③ Facades: Divide's Bricker cuts the walls into 1.6 m × 3.2 m window cells (floor lines align automatically), "
        "the ground floor is selected with a bounding box and made into recessed shopfronts, every other cell is inset + pushed in = window frame and glass; "
        "roofs are inset and sunk to make parapets.\n\n"
        "④ Details: AC units scattered on the roofs, street trees scattered on the sidewalks (pushed apart with Point Relax), "
        "each building picks a colour scheme by its number, 12% of windows are lit. All colours are written on prims (Color's Class is also set to "
        "prim): when merging, every part's Cd is on the same class, so you don't get half point colours and half primitive colours."),
        h=560, title="City block (read me first)", w=W)

    # ① Lots
    grd = A("PCG_Grid", title="Street grid (9 × 9 lots of 12 m)", size_x=108.0,
            size_z=108.0, cols=10, rows=10)
    st = A("PCG_PolyExtrude", title="Make room for streets (inset only)",
           divide_into="individual", distance=0.0, inset=1.4,
           output_side=False)
    g.link(grd, "geo", st, "geo")
    lots = A("PCG_Blast", title="Keep the lots", group="extrudeFront", cls="prim",
             keep_selected=True)
    g.link(st, "geo", lots, "geo")
    lw = A("PCG_Wrangle", title="Per lot: height / crown / number", run_over="prim",
           code=(
               "# in prim context @P is the face centre\n"
               "center = 1 - smoothstep(10, 46, length(@P))\n"
               "r = rand(@primnum + 0.37)\n"
               "@height = 6 + 40 * pow(r, 2.2) * (0.35 + 0.65 * center) + 18 * center\n"
               "@crown = 0.35 * @height\n"
               "i@lot = @primnum"))
    g.link(lots, "geo", lw, "geo")
    sw = A("PCG_PolyExtrude", title="Sidewalk ring (inset again)",
           divide_into="individual", distance=0.0, inset=0.9,
           front_group="footprint", side_group="sidewalk")
    g.link(lw, "geo", sw, "geo")

    # ② Buildings
    bd = B("PCG_PolyExtrude", title="Extrude by height", group="footprint",
           divide_into="individual", distance=1.0, use_local=True,
           distance_attrib="height", front_group="roof", side_group="walls")
    g.link(sw, "geo", bd, "geo")
    tall = B("PCG_GroupCreate", title="Tall buildings", name="tall", cls="prim",
             base="@height > 28")
    g.link(bd, "geo", tall, "geo")
    sbk = B("PCG_GroupCombine", title="Top faces of tall buildings", group_type="prim",
            expression="tall & roof", output_group="setback")
    g.link(tall, "geo", sbk, "geo")
    ter = B("PCG_PolyExtrude", title="Setback terrace (inset)", group="setback",
            divide_into="individual", distance=0.0, inset=1.4,
            front_group="setbase", side_group="terrace")
    g.link(sbk, "geo", ter, "geo")
    tw = B("PCG_PolyExtrude", title="Tower (extrude by crown)", group="setbase",
           divide_into="individual", distance=1.0, use_local=True,
           distance_attrib="crown", front_group="roof2", side_group="walls2")
    g.link(ter, "geo", tw, "geo")
    gw = B("PCG_GroupCombine", title="All walls", group_type="prim",
           expression="walls | walls2", output_group="walls")
    g.link(tw, "geo", gw, "geo")
    gr = B("PCG_GroupCombine", title="All roofs", group_type="prim",
           expression="(roof - setback) | roof2", output_group="roof")
    g.link(gw, "geo", gr, "geo")

    # ③ Facades
    br = C("PCG_Divide", title="Cut window cells (1.6 m × 3.2 m)", group="walls",
           convex_polygons=False, brick_polygons=True, brick_size_x=1.6,
           brick_size_y=3.2, brick_size_z=1.6)
    g.link(gr, "geo", br, "geo")
    gnd = C("PCG_GroupCreate", title="Ground floor (bounding box y < 3.3)", name="ground",
            cls="prim", base="walls", use_bbox=True, cy=1.6, sx=500.0,
            sy=3.3, sz=500.0)
    g.link(br, "geo", gnd, "geo")
    up = C("PCG_GroupCombine", title="Upper-floor window cells", group_type="prim",
           expression="walls - ground", output_group="upper")
    g.link(gnd, "geo", up, "geo")
    shop = C("PCG_PolyExtrude", title="Shopfronts (recessed)", group="ground",
             divide_into="individual", inset=0.25, distance=-0.5,
             limit_insetting=True,
             front_group="shop", side_group="shopside")
    g.link(up, "geo", shop, "geo")
    # Limit Insetting: the top row of window cells may be only a few centimetres tall, and an inset of 0.45 would push points
    # outside the cell (window frames poking through the roof). With it on, each cell is clamped to its own size
    win = C("PCG_PolyExtrude", title="Window frame + glass", group="upper",
            divide_into="individual", inset=0.3, distance=-0.2,
            limit_insetting=True,
            front_group="glass", side_group="frame")
    g.link(shop, "geo", win, "geo")
    par = C("PCG_PolyExtrude", title="Parapet (roof inset and sunk)", group="roof",
            divide_into="individual", inset=0.35, distance=-0.8,
            front_group="roofin", side_group="parapet")
    g.link(win, "geo", par, "geo")

    # ④ Colour + details
    cw = D("PCG_Wrangle", title="One colour scheme per building", run_over="prim", code=(
        "r = rand(@lot + 0.1)\n"
        "base = where(r < 0.33, set(0.78, 0.74, 0.66),\n"
        "             where(r < 0.66, set(0.62, 0.66, 0.72), set(0.66, 0.42, 0.34)))\n"
        "@Cd = base * (0.85 + 0.25 * rand(@lot + 0.7))"))
    g.link(par, "geo", cw, "geo")
    cg = D("PCG_Wrangle", title="Glass: 12% lit", run_over="prim", group="glass",
           code=("@Cd = where(rand(@primnum * 0.37 + @lot) > 0.88,\n"
                 "            set(0.95, 0.78, 0.46), set(0.10, 0.14, 0.20))"))
    g.link(cw, "geo", cg, "geo")
    cs = D("PCG_Wrangle", title="Shopfront / roof / sidewalk", run_over="prim",
           group="shop roofin terrace sidewalk", code=(
               "@Cd = set(0.36, 0.36, 0.38)"))
    g.link(cg, "geo", cs, "geo")
    cs2 = D("PCG_Color", title="Warm shopfront light", attribute_class="prim", group="shop",
            mode="constant", r=0.95, g=0.72, b=0.38)
    g.link(cs, "geo", cs2, "geo")
    cs3 = D("PCG_Color", title="Sidewalk", attribute_class="prim",
            group="sidewalk", mode="constant", r=0.62, g=0.61, b=0.58)
    g.link(cs2, "geo", cs3, "geo")

    # Rooftop equipment
    ac = D("PCG_Box", title="AC unit", size_x=1.6, size_y=0.9, size_z=1.2)
    acm = D("PCG_MatchSize", title="Bottom on y = 0", justify_y="min")
    g.link(ac, "geo", acm, "geo")
    acp = D("PCG_Scatter", title="Scatter on roofs", group="roofin", count=300,
            rand_seed=4, use_out_attribs=False)
    g.link(par, "geo", acp, "geo")
    acc = D("PCG_CopyToPoints", title="Place them", transform_using_orientations=False)
    g.link(acm, "geo", acc, "source")
    g.link(acp, "points", acc, "points")
    acc2 = D("PCG_Color", title="Metal grey", attribute_class="prim",
             mode="constant", r=0.55, g=0.57, b=0.6)
    g.link(acc, "geo", acc2, "geo")

    # Street trees
    E2 = Col(g, 2300, width=W)
    trunk = E2("PCG_Tube", title="Trunk", radius1=0.12, radius2=0.08,
               height=2.0, cols=8, rows=2)
    tk = E2("PCG_MatchSize", title="Trunk bottom on the ground", justify_y="min")
    g.link(trunk, "geo", tk, "geo")
    tkc = E2("PCG_Color", attribute_class="prim", mode="constant", r=0.35,
             g=0.25, b=0.18)
    g.link(tk, "geo", tkc, "geo")
    crown = E2("PCG_Sphere", title="Crown", radius=0.9, cols=12, rows=8)
    cr2 = E2("PCG_Transform", ty=2.6, sy=1.2)
    g.link(crown, "geo", cr2, "geo")
    crc = E2("PCG_Color", attribute_class="prim", mode="constant", r=0.22,
             g=0.42, b=0.18)
    g.link(cr2, "geo", crc, "geo")
    tree = E2("PCG_Merge", title="One tree")
    g.link(tkc, "geo", tree, "geo1")
    g.link(crc, "geo", tree, "geo2")
    tp = E2("PCG_Scatter", title="Scatter on sidewalks (pushed apart)", group="sidewalk",
            count=520, rand_seed=9, use_relax=True, relax_iterations=10,
            use_out_attribs=False)
    g.link(cs3, "geo", tp, "geo")
    ts = E2("PCG_AttribRandomize", title="Varying sizes", name="pscale",
            min_x=0.75, max_x=1.3, rand_seed=3)
    g.link(tp, "points", ts, "geo")
    tc = E2("PCG_CopyToPoints", title="Plant trees", transform_using_orientations=False)
    g.link(tree, "geo", tc, "source")
    g.link(ts, "geo", tc, "points")

    # Output
    road = E("PCG_Grid", title="Road surface", size_x=112.0, size_z=112.0, cols=2,
             rows=2)
    rd = E("PCG_Transform", ty=-0.05)
    g.link(road, "geo", rd, "geo")
    rdc = E("PCG_Color", title="Asphalt", attribute_class="prim", mode="constant",
            r=0.16, g=0.16, b=0.17)
    g.link(rd, "geo", rdc, "geo")
    mg = E("PCG_Merge", title="Everything")
    g.link(cs3, "geo", mg, "geo1")
    g.link(acc2, "geo", mg, "geo2")
    g.link(tc, "geo", mg, "geo3")
    g.link(rdc, "geo", mg, "geo4")
    vp = E("PCG_Viewport", size=[560, 560])
    g.link(mg, "geo", vp, "geo")
    pr = E("PCG_PreviewImage", width=1600, height=1066, elevation=32.0,
           azimuth=35.0, shading="color", look="studio")
    g.link(mg, "geo", pr, "geo")
    pv = E("PreviewImage", title="City block", size=[560, 460])
    g.link(pr, "image", pv, "images")
    ex = E("PCG_ExportMesh", filename="pcg/city_block")
    g.link(mg, "geo", ex, "geo")
    return g


# ═══════════════════════════════════════════════════ Workflow 5: brick wall PBR (pure COP)
def brick_material():
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=W)
    E = Col(g, 1680, width=520)
    A.note((
        "A complete set of tileable brick wall textures using only COP nodes. 2048², seamless on all sides.\n\n"
        "① Noise: a Perlin fractal for brick surface relief and dirt (detail), Crystal Noise for cracks "
        "(pits); both are periodic only in u, so Retile's seamless mode cross-fades them to seamless in both directions.\n\n"
        "② Tile Pattern makes the bricks (4 × 10, offset 0.5) and brings a set of helper layers: a per-brick random number "
        "pattern_rand, pixel distance to the brick edge pattern_edge, bevel height pattern_height. "
        "A COP Wrangle combines them into height: brick-edge distance plus noise perturbation, then thresholded = chipped edges and corners.\n\n"
        "③ Height → normal / AO / curvature (all with Tile on, sampling periodically at the borders, so no discontinuity at the seams). "
        "The second Wrangle picks a brick colour by each brick's random number (10% dark over-fired bricks), brightens worn convex edges, multiplies by AO, "
        "and outputs roughness along the way.\n\n"
        "④ Light lights it with normal + height (with shadows) to check the look, Tile 2×2 checks it is seamless. "
        "On the right each map is saved separately; the normal is exported in signed mode (-1..1 → 0..1)."),
        h=560, title="Brick wall PBR (read me first)", w=W)

    nz = A("PCG_COPNoise", title="Brick relief / dirt", resolution_x=2048,
           resolution_y=2048, noise_type="perlin", fractal="standard",
           frequency=8.0, octaves=6, layer="detail", rand_seed=1)
    ck = A("PCG_COPNoiseExtra", title="Cracks", kind="crystal", frequency=48.0,
           out_layer="pits", rand_seed=3)
    g.link(nz, "cop", ck, "cop")
    sm = B("PCG_COPRetile", title="Make seamless both ways", layers="detail pits",
           mode="seamless")
    g.link(ck, "cop", sm, "cop")
    pt = B("PCG_COPPattern", title="Bricks (4 × 10, offset)", kind="tile",
           counts="4 10", offset=0.5, gap=0.018, bevel=0.12, jitter=1.0,
           rand_seed=5)
    g.link(sm, "cop", pt, "cop")
    ht = C("PCG_COPWrangle", title="Height + chipped edges", code=(
        "d = @detail - 0.5\n"
        "# pixel distance to the brick edge plus noise perturbation; below the threshold counts as chipped off\n"
        "chip = smoothstep(3.0, 12.0, @pattern_edge + d * 36)\n"
        "@brick = chip\n"
        "# Crystal Noise cell borders = cracks (pits is close to 0 on the borders), only on about a third of the bricks\n"
        "# and fading out across each of those, so cracked bricks read as weathered rather than tiled\n"
        "cracked = smoothstep(0.5, 0.7, frac(@pattern_rand * 7.31)) * smoothstep(0.3, 0.5, @detail)\n"
        "face = @pattern_height * (0.85 + 0.15 * @pattern_rand) + d * 0.12 - (1 - @pits) * 0.03 * cracked\n"
        "mortar = 0.08 + d * 0.05\n"
        "@height = lerp(mortar, face, chip)"))
    g.link(pt, "cop", ht, "cop")
    nm = C("PCG_COPHeightToNormal", layer="height", strength=0.03, tile=True,
           out_layer="N")
    g.link(ht, "cop", nm, "cop")
    ao = C("PCG_COPHeightToAO", layer="height", strength=0.03, radius=24.0,
           tile=True, out_layer="ao")
    g.link(nm, "cop", ao, "cop")
    cv = D("PCG_COPCurvature", layer="height", strength=0.03, tile=True,
           scale=0.002, out_layer="curvature")
    g.link(ao, "cop", cv, "cop")
    al = D("PCG_COPWrangle", title="Albedo + roughness", code=(
        "r = @pattern_rand\n"
        "d = @detail - 0.5\n"
        "brick = lerp(set(0.50, 0.20, 0.13), set(0.70, 0.36, 0.22), r)\n"
        "brick = where(r > 0.88, set(0.28, 0.14, 0.10), brick)   # 10% over-fired bricks\n"
        "brick = brick * (0.9 + d * 0.5)\n"
        "brick = brick + set(0.12, 0.10, 0.08) * clamp(@curvature, 0, 1)   # brighten worn convex edges\n"
        "mortar = set(0.60, 0.58, 0.54) * (0.9 + d * 0.4)\n"
        "@albedo = lerp(mortar, brick, @brick) * lerp(0.55, 1.0, @ao)\n"
        "@roughness = lerp(0.95, 0.72 + d * 0.3, @brick)"))
    g.link(cv, "cop", al, "cop")
    lt = D("PCG_COPLight", title="Light to check the look", normal_layer="N",
           albedo_layer="albedo", height_layer="height", azimuth=135.0,
           elevation=58.0, shadows=True, strength=0.03, ambient=0.3,
           specular=0.15, out_layer="lit")
    g.link(al, "cop", lt, "cop")
    tl = D("PCG_COPTile", title="2×2 seamless check", tiles_x=2, tiles_y=2)
    g.link(lt, "cop", tl, "cop")

    hs = D("PCG_COPResize", title="2×2 at half size (2048²)", resolution_x=2048, resolution_y=2048)
    g.link(tl, "cop", hs, "cop")
    ex = E("PCG_COPExport", title="Tiled preview", layer="lit")
    g.link(hs, "cop", ex, "cop")
    pv = E("PreviewImage", title="Lit 2×2", size=[520, 540])
    g.link(ex, "image", pv, "images")
    for layer, mode, name in (("albedo", "clamp", "albedo"),
                              ("N", "signed", "normal"),
                              ("roughness", "clamp", "roughness"),
                              ("height", "clamp", "height"),
                              ("ao", "clamp", "ao")):
        e = E("PCG_COPExport", title=f"Export {name}", layer=layer, mode=mode)
        g.link(lt, "cop", e, "cop")
        sv = E("SaveImage", title=name, filename_prefix=f"pcg/brick_{name}",
               size=[520, 520])
        g.link(e, "image", sv, "images")
    return g


# ═══════════════════════════════════════════════════ Workflow 6: full terrain map set (pure COP)
def terrain_maps():
    g = Graph()
    W = 360
    A, B, C, D = (Col(g, x, width=W) for x in (0, 420, 840, 1260))
    E = Col(g, 1680, width=520)
    F = Col(g, 2240, width=520)
    A.note((
        "From noise to a complete set of terrain maps, all in COP, no AI, no mesh. Erosion is simulated at 512², the maps come out at 1024².\n\n"
        "① Shape: a hybrid terrain fractal + a Wrangle raises the middle into a mountain mass; Stream Power "
        "cuts dendritic river valleys, Strata makes rock-layer terraces, thermal erosion slumps into talus piles (debris), "
        "hydraulic erosion carves gullies and accumulates sediment into debris (this step is the slowest, over ten seconds on numpy; "
        "with CUDA it runs on the GPU automatically).\n\n"
        "② Water: Flow Accumulation computes the drainage area → river network river, filled depressions lake.\n\n"
        "③ Materials: Splat Map splits into five layers grass / sediment / rock / snow / water (summing to 1 everywhere), "
        "and also outputs splat_rgba (for the engine's terrain layers).\n\n"
        "④ Shading: normal, AO, shadows; a Wrangle mixes colours from the five layers (rock gets bands by height, "
        "wet areas are darkened), Light lights it with shadows. Also outputs a contour map.\n\n"
        "The right column is all Save Image: height, normal, splat, albedo, final image."),
        h=560, title="Full terrain map set (read me first)", w=W)

    nz = A("PCG_COPNoise", title="Base relief (simulated at 512²)", resolution_x=512,
           resolution_y=512, noise_type="simplex", fractal="hybrid_terrain",
           frequency=2.5, octaves=7, roughness=0.5, amplitude=0.08,
           rand_seed=11)
    up = A("PCG_COPWrangle", title="Raise the middle into a mountain", code=(
        "r = length(set(@u - 0.5, @v - 0.5))\n"
        "@C = @C + 0.05 * (1 - smoothstep(0.1, 0.55, r)) - 0.02"))
    g.link(nz, "cop", up, "cop")
    sp = B("PCG_COPStreamPower", title="River valleys (Stream Power)", iterations=60,
           erodibility=0.03, diffusion=0.02, rand_seed=11)
    g.link(up, "cop", sp, "cop")
    stt = B("PCG_COPStrata", title="Rock-layer terraces", spacing=0.012, strength=0.5,
            sharpness=0.7, noise_amount=0.3, rand_seed=2)
    g.link(sp, "cop", stt, "cop")
    th = B("PCG_COPThermalErosion", title="Talus (thermal erosion)",
           talus_angle=38.0, iterations=15)
    g.link(stt, "cop", th, "cop")
    hy = C("PCG_COPHydraulicErosion", title="Gullies + sediment (hydraulic erosion)",
           rand_seed=11)
    g.link(th, "cop", hy, "cop")
    # The erosion stack is tuned per pixel (and the droplet solver is the slow part), so it runs at 512²; the result is
    # upsampled and gets a fine relief the coarse grid cannot hold before rivers, splat and lighting run at 1024²
    upr = C("PCG_COPResize", title="Upsample to 1024²", resolution_x=1024, resolution_y=1024)
    g.link(hy, "cop", upr, "cop")
    fin = C("PCG_COPWrangle", title="Fine relief", code=(
        "n = noise(set(@u * 140, @v * 140, 3.3)) - 0.5 + 0.5 * (noise(set(@u * 300, @v * 300, 8.1)) - 0.5)\n"
        "@C = @C + 0.0012 * n"))
    g.link(upr, "cop", fin, "cop")
    fa = C("PCG_COPFlowAccumulation", title="Rivers / lakes", method="d8",
           river_area=0.004, river_softness=0.4)
    g.link(fin, "cop", fa, "cop")
    spl = C("PCG_COPSplatMap", title="Five material layers", rock_angle=40.0,
            snow_line=0.8, lake_min=0.003)
    g.link(fa, "cop", spl, "cop")
    nm = D("PCG_COPHeightToNormal", strength=2.0, out_layer="N")
    g.link(spl, "cop", nm, "cop")
    ao = D("PCG_COPHeightToAO", strength=2.0, radius=20.0, out_layer="ao")
    g.link(nm, "cop", ao, "cop")
    al = D("PCG_COPWrangle", title="Mix colours from five layers", code=(
        "d = @C.x\n"
        "grass = set(0.28, 0.38, 0.14) * (1 - 0.35 * clamp(@wetness, 0, 1))\n"
        "sed = set(0.55, 0.48, 0.36)\n"
        "# rock gets bands by height (sedimentary bedding)\n"
        "band = 0.5 + 0.5 * sin(d * 520)\n"
        "rock = lerp(set(0.42, 0.36, 0.31), set(0.58, 0.52, 0.45), band)\n"
        "snow = set(0.92, 0.93, 0.96)\n"
        "water = set(0.10, 0.22, 0.30)\n"
        "c = grass * @splat_grass + sed * @splat_sediment + rock * @splat_rock"
        " + snow * @splat_snow + water * @splat_water\n"
        "@albedo = c * lerp(0.6, 1.0, @ao)"))
    g.link(ao, "cop", al, "cop")
    lt = D("PCG_COPLight", title="Lighting (with shadows)", normal_layer="N",
           albedo_layer="albedo", height_layer="C", azimuth=135.0,
           elevation=40.0, shadows=True, strength=2.0, ambient=0.4,
           out_layer="lit")
    g.link(al, "cop", lt, "cop")
    vis = D("PCG_COPVisualize", title="Contour map", mode="height_ramp",
            ramp="terrain", contour_interval=0.005, hillshade=0.6,
            out_layer="vis")
    g.link(lt, "cop", vis, "cop")

    for col, layer, mode, name, title in (
            (E, "lit", "clamp", "lit", "Final image"),
            (E, "vis", "clamp", "topo", "Contour map"),
            (E, "albedo", "clamp", "albedo", "Albedo"),
            (F, "C", "normalize", "height", "Height (normalized to this image)"),
            (F, "N", "signed", "normal", "Normal"),
            (F, "splat_rgba", "clamp", "splat", "splat: rock / snow / sediment / water")):
        e = col("PCG_COPExport", title=f"Export {name}", layer=layer, mode=mode)
        g.link(vis, "cop", e, "cop")
        sv = col("SaveImage", title=title,
                 filename_prefix=f"pcg/terrain_{name}", size=[520, 520])
        g.link(e, "image", sv, "images")
    return g




# ═══════════════════════════════════════════════════ Production 1: rock asset pipeline
ROCK_SDF = """# signed distance field of the rock (positive outside, negative inside). seed comes in via rand_seed = which rock
s = seed * 17.31 + 3.7
# smooth max (intersection) with blend radius k: hard edges become small rounded bevels, like weathered stone
def smax(a, b, k):
    h = clamp(0.5 + 0.5 * (b - a) / k, 0, 1)
    return lerp(a, b, h) + k * h * (1 - h)
# ① four kinds, one per rock in turn: a chunky boulder, a bedded slab with stepped ledges, a tall split shard, a
#    weathered block with rounded arrises. Each sets its proportions, how many big faces, and how soft their edges are
kind = seed % 4
if kind == 0:
    sc = set(1.0 + 0.2 * rand(s + 1), 0.85 + 0.2 * rand(s + 2), 0.9 + 0.2 * rand(s + 3))
    nf, bev, up = 13, 0.015, 0.3
elif kind == 1:
    sc = set(1.25 + 0.15 * rand(s + 1), 0.5 + 0.1 * rand(s + 2), 1.05 + 0.15 * rand(s + 3))
    nf, bev, up = 9, 0.012, 0.15
elif kind == 2:
    sc = set(0.7 + 0.1 * rand(s + 1), 1.25 + 0.1 * rand(s + 2), 0.72 + 0.12 * rand(s + 3))
    nf, bev, up = 11, 0.012, 0.5
else:
    sc = set(1.05 + 0.2 * rand(s + 1), 0.75 + 0.15 * rand(s + 2), 0.95 + 0.2 * rand(s + 3))
    nf, bev, up = 8, 0.07, 0.3
Q = @P / sc
# ② the big faces: random half-spaces (a slab's mostly steep, so its top and bottom stay the bedding planes), meeting
#    in crisp arrises -- what makes it read as broken stone and not as a pebble
d = -1e9
for k in range(nf):
    n = normalize(set(rand(s + 10 * k) - 0.5, (rand(s + 10 * k + 1) - up) * (0.5 if kind == 1 else 1.2),
                      rand(s + 10 * k + 2) - 0.5))
    d = smax(d, dot(Q, n) - (0.62 + 0.3 * rand(s + 10 * k + 3)), bev)
if kind == 1:
    # bedding planes: a flat top, and two ledges where the upper beds broke back (steps of 12-18 cm)
    d = smax(d, Q.y - 0.55, 0.01)
    for k in range(2):
        a = 6.2832 * rand(s + 400 + k)
        cut = set(cos(a), 0 * Q.x, sin(a))
        d = smax(d, min(Q.y - (0.3 - 0.28 * k), 0.12 + 0.2 * rand(s + 410 + k) - dot(Q, cut)), 0.01)
else:
    # one deep split face: a whole side sheared off along a joint plane (on the shard, a near-vertical one)
    n = normalize(set(rand(s + 300) - 0.5, (rand(s + 301) * 0.6) * (0.3 if kind == 2 else 1.0), rand(s + 302) - 0.5))
    d = smax(d, dot(Q, n) - (0.42 + 0.2 * rand(s + 303)), 0.01)
# ③ fracture chips: planes that only shave off an edge or a corner (offset just inside the faces), sharper bevel
for k in range(4 if kind != 3 else 2):
    n = normalize(set(rand(s + 7 * k + 200) - 0.5, rand(s + 7 * k + 201) - 0.2, rand(s + 7 * k + 202) - 0.5))
    d = smax(d, dot(Q, n) - (0.66 + 0.14 * rand(s + 7 * k + 203)), 0.012)
# ④ keep it compact: a soft intersection with a sphere trims only the far corners (the faces stay flat)
d = smax(d, length(Q) - 1.25, 0.06)
# back to metres (the stretch makes distances up to 1/min scale too long; the min keeps it a lower bound)
d = d * min(min(sc.x, sc.y), sc.z)
# ⑤ broad undulation and shallow weathering hollows only (deeper on the weathered block) -- grooves, cracks and
#    grain are added per texel after the bake (see "Texture-space detail"): at 2.2 cm voxels they would come out as
#    stair-stepped dashes
wa = 2.0 if kind == 3 else 1.0
d = d + 0.035 * wa * (noise(@P * 1.7 + s) - 0.5) + 0.012 * wa * (1 - abs(2 * noise(@P * 5.3 + s + 7) - 1))
# ⑥ flat bottom (sits on the ground without wobbling), and never touch the sampling volume's walls (an open
#    surface there frays the mesh)
d = max(d, -@P.y - 0.5)
b = abs(@P) - set(1.25, 1.1, 1.15)
d = max(d, max(max(b.x, b.y), b.z))
@value = d
"""


# Per-texel detail of the rock atlas (pcg110). Runs on COP Bake Textures' layers: position (high-poly hit point),
# worldnormal, tangent / bitangent (the frame of normal_ts), normal_ts, displacement, high_curv.
TEXEL_DETAIL = (
    "# which rock: the atlas cell; the bake had rock N moved by N * 3.5 m in x -- undo it so the detail is the rock's own\n"
    "idx = floor(@u * 4)\n"
    "s = idx * 17.31 + 3.7\n"
    "P = @position - set(3.5, 0, 0) * idx\n"
    "T = normalize(@tangent)\n"
    "B = normalize(@bitangent)\n"
    "tilt = normalize(set(rand(s + 91) - 0.5, 2.0, rand(s + 92) - 0.5))\n"
    "\n"
    "# Detail height in metres (negative = into the rock). The low-frequency parts (layer warp, where grooves and cracks\n"
    "# fade) are evaluated once; only the sharp parts are re-evaluated 3 mm along T and B for the slope.\n"
    "warp = 0.8 * noise(P * 1.1 + s) + 0.25 * noise(P * 3.7 + s + 5)\n"
    "gfade = smoothstep(0.45, 0.7, noise(P * 2.2 + s + 17))\n"
    "cfade = smoothstep(0.45, 0.7, noise(P * 0.8 + s + 60))\n"
    "def sharp(Q):\n"
    "    band = frac(dot(Q, tilt) * 5.5 + warp)\n"
    "    # only every so often a layer joint opens into a groove (not every band), so they don't read as ruled lines\n"
    "    open_ = smoothstep(0.62, 0.8, noise(set(floor(dot(Q, tilt) * 5.5 + warp), s + 0 * band, 3.3 + 0 * band)))\n"
    "    groove = smoothstep(0.86, 0.95, band) * (1 - smoothstep(0.95, 1.0, band)) * gfade * open_\n"
    "    # cracks: thin where they start, wider in their middle, broken into runs (not one unbroken line)\n"
    "    cw = 0.004 + 0.01 * noise(Q * 3.1 + s + 51)\n"
    "    ct = clamp(abs(noise(Q * 1.4 + s + 40) - 0.5) / cw, 0, 1)\n"
    "    crack = (1 - ct * ct * (3 - 2 * ct)) * cfade * smoothstep(0.35, 0.55, noise(Q * 4.2 + s + 57))\n"
    "    grain = 0.6 * (noise(Q * 14 + s + 11) - 0.5) + 0.4 * (noise(Q * 45 + s + 23) - 0.5)\n"
    "    # weathering: hand-sized lumps and hollows, and pits where softer grains fell out\n"
    "    lump = noise(Q * 4.5 + s + 7) - 0.5\n"
    "    pit = smoothstep(0.72, 0.8, noise(Q * 10 + s + 29)) * smoothstep(0.5, 0.7, noise(Q * 1.1 + s + 83))\n"
    "    return -0.005 * groove - 0.014 * crack + 0.005 * grain + 0.012 * lump - 0.004 * pit, groove, crack + 0.15 * pit\n"
    "\n"
    "h, groove, crack = sharp(P)\n"
    "e = 0.003\n"
    "dT = (sharp(P + T * e)[0] - h) / e\n"
    "dB = (sharp(P + B * e)[0] - h) / e\n"
    "del T, B\n"
    "b = @normal_ts\n"
    "# tilt the baked high-poly normal by the detail slope (TS x along tangent, y along bitangent)\n"
    "@normal_ts = normalize(set(b.x - dT, b.y - dB, b.z)) * @mask + set(0, 0, 1) * (1 - @mask)\n"
    "del b, dT, dB\n"
    "@displacement = @displacement + h * @mask\n"
    "@crevice = clamp(groove * 0.6 + crack, 0, 1)\n"
    "\n"
    "# colour per texel: strata on the same warped layers as the grooves (low contrast), mottling, fine speckle, pale\n"
    "# worn edges, dark cavities and crevices, olive moss on the flatter tops\n"
    "cav = clamp(-@high_curv / 20, 0, 1)\n"
    "edge = clamp(@high_curv / 25, 0, 1)\n"
    "# each rock its own stone (by its kind, the SDF's seed % 4): a grey-brown boulder, a buff sandstone slab, a dark\n"
    "# speckled shard, a weathered grey block; strata faint and broken, colour patches at the metre scale\n"
    "kind = idx - 4 * floor(idx / 4)\n"
    "lo_ = where(kind < 0.5, set(0.30, 0.28, 0.25), where(kind < 1.5, set(0.42, 0.36, 0.28), where(kind < 2.5, set(0.20, 0.20, 0.20), set(0.33, 0.33, 0.31))))\n"
    "hi_ = where(kind < 0.5, set(0.43, 0.40, 0.35), where(kind < 1.5, set(0.56, 0.49, 0.38), where(kind < 2.5, set(0.33, 0.32, 0.31), set(0.46, 0.45, 0.42))))\n"
    "st_amp = where(kind < 0.5, 0.35, where(kind < 1.5, 0.8, where(kind < 2.5, 0.15, 0.25)))\n"
    "strata = 0.5 + 0.5 * sin((dot(P, tilt) * 5.5 + warp) * 6.2832) * st_amp * smoothstep(0.3, 0.7, noise(P * 0.9 + s + 71))\n"
    "patch = noise(P * 0.9 + s + 1.7)\n"
    "base = lerp(lo_, hi_, clamp(0.35 * strata + 0.65 * patch, 0, 1))\n"
    "base = base * (0.82 + 0.3 * noise(P * 4.0 + s + 1.9) + 0.2 * (noise(P * 22 + s + 5) - 0.5))\n"
    "# the shard: granite-like speckle (dark and pale grains)\n"
    "spk = where(kind > 1.5, 1.0, 0.0) * where(kind < 2.5, 1.0, 0.0)\n"
    "gr_ = noise(P * 90 + s + 61)\n"
    "base = base * (1 + spk * (0.55 * smoothstep(0.68, 0.74, gr_) - 0.35 * (1 - smoothstep(0.26, 0.32, gr_))))\n"
    "stain = smoothstep(0.52, 0.72, noise(P * 1.6 + s + 44)) * (0.5 + 0.5 * noise(P * 7 + s + 13))\n"
    "base = lerp(base, set(0.46, 0.33, 0.21), 0.38 * stain)\n"
    "base = lerp(base, base * 1.35 + 0.04, edge * 0.5)\n"
    "base = lerp(base, set(0.13, 0.12, 0.10), clamp(cav * 0.6 + @crevice * 0.3, 0, 1))\n"
    "Nw = normalize(@worldnormal)\n"
    "moss = smoothstep(0.6, 0.9, Nw.y) * smoothstep(0.5, 0.66, noise(P * 1.8 + s + 9) + 0.35 * (noise(P * 12 + s) - 0.5) + 0.15 * cav)\n"
    "mc = lerp(set(0.15, 0.18, 0.09), set(0.29, 0.31, 0.16), noise(P * 9 + s + 3))\n"
    "# lichen: small pale crusts in loose clusters, on any face that is not overhanging\n"
    "lichen = smoothstep(0.68, 0.72, noise(P * 14 + s + 31)) * smoothstep(0.45, 0.7, noise(P * 1.3 + s + 77))"
    " * smoothstep(-0.3, 0.2, Nw.y)\n"
    "base = lerp(base, set(0.56, 0.56, 0.48), 0.45 * lichen)\n"
    "@moss = moss * @mask\n"
    "# the colours above are picked as display (sRGB) values; the layer is linear -- Write File encodes it to sRGB\n"
    "@basecolor = clamp(lerp(base, mc, moss), 0, 1) ** 2.2\n")


def rock_assets():
    g = Graph()
    W = 360
    A, B, C, D, E = (Col(g, x, width=W) for x in (0, 420, 840, 1260, 1680))
    F = Col(g, 2100, width=W)
    G = Col(g, 2520, width=520)
    A.note((
        "Produces 4 engine-ready rock assets in one go, purely procedural, no source files at all. Each rock:\n"
        "  · high-poly (~35k faces, SDF → voxels → surface nets)\n"
        "  · LOD0 ~4500 triangles (the same SDF lightly blurred and re-extracted at 9 cm voxels, uniform quads), "
        "auto seams + LSCM/ARAP flattening + shape-interlocking packing\n"
        "  · LOD1 / LOD2 reduced from LOD0 (Preserve UVs: half-edge collapse, seams locked, **share textures with LOD0**)\n"
        "  · convex-decomposition collision (UCX_ prefix, one convex hull per piece, ≤ 32 points / 60 triangles each)\n"
        "  · textures: BaseColor (sRGB) / Normal (tangent space, OpenGL +Y) / ORM (AO, roughness, "
        "metallic packed) / Height (16-bit, range in the .json next to it)\n\n"
        "① For-Each runs 4 times, rand_seed wired to iteration: seed % 4 picks the kind (boulder, bedded slab, split shard, "
        "weathered block); in the SDF an intersection of random half-spaces (the rock's big faces, crisp 1.5 cm arrises) + a deep "
        "split face (ledges on the slab) + edge chips + a soft trim by a sphere + noise + flattened bottom, a different rock each pass.\n"
        "② The high-poly is coloured by curvature / bedding / upward-facing amount (dirt build-up, moss, weathered edges); this colour is later baked into "
        "BaseColor.\n"
        "③ The 4 LOD0s each take one cell of a 4096×1024 atlas that is baked in one go (uv_atlas); when writing files "
        "it is cut by cell - the same idea as UDIM. The baked tangents and the exported TANGENT are the same set, "
        "so if the engine import uses the tangents from the file, the normal map matches pixel for pixel.\n"
        "④ Export: one glb per rock (SM_Rock_0N.glb), containing one "
        "node each for LOD0 / LOD1 / LOD2 / UCX, all four sharing one material slot Rock_0N; the glb already references BaseColor / Normal / "
        "ORM by relative path (T_Rock_0N_*.png, same folder output/pcg/assets/rocks/), so dragged into Blender "
        "or an engine it comes in textured. The pivot is at the ground line: the flat bottom is at y = −0.5, so placing it on the ground buries it half a metre, "
        "and on slopes no floating bottom shows (this is how the open-world pipeline's instance table places them).\n\n"
        "Takes about two to three minutes on a real machine (reduction and baking are the bulk). To make more rocks change iterations, and change three places together: the atlas width "
        "(COP Bake's X resolution), the 4 in uv_atlas, and the file writers' Tiles X."),
        h=760, title="Rock asset pipeline (read me first)", w=W)

    # ① Variant loop: high-poly
    vol = A("PCG_Volume", title="Sampling volume (2.8 × 2.5 × 2.6 m)", res_x=128,
            res_y=114, res_z=120, size_x=2.8, size_y=2.5, size_z=2.6, value=1.0)
    fb = A("PCG_ForEachBegin", title="Each rock (count × 4)", method="fetch_input",
           iterate_over="count", iterations=4)
    g.link(vol, "geo", fb, "geo")
    sdf = B("PCG_VolumeWrangle", title="Rock SDF (seed = which rock)", code=ROCK_SDF)
    g.link(fb, "geo", sdf, "geo")
    g.link(fb, "iteration", sdf, "rand_seed")
    hi = B("PCG_Convert", title="Voxels → high-poly", convert_to="polygons")
    g.link(sdf, "geo", hi, "geo")
    hn = B("PCG_Normal", cusp_angle=180.0)
    g.link(hi, "geo", hn, "geo")
    cu = B("PCG_Measure", title="Curvature (concave < 0 < convex)", element_type="points",
           measurement="curvature", attribute_name="curv")
    g.link(hn, "geo", cu, "geo")
    hc = B("PCG_Wrangle", title="Colour the high-poly (baked into BaseColor)", code=(
        "# curvature (1/m): concave areas collect dirt and darken, convex edges weather and whiten; a bit of bedding colour variation by height; moss on upward-facing areas\n"
        "cav = clamp(-@curv / 20, 0, 1)\n"
        "edge = clamp(@curv / 25, 0, 1)\n"
        "band = 0.5 + 0.5 * sin(@P.y * 11 + 4 * noise(@P * 1.3))\n"
        "base = lerp(set(0.40, 0.37, 0.33), set(0.45, 0.42, 0.37), band)\n"
        "base = base * (0.85 + 0.3 * noise(@P * 4.0 + 1.7))\n"
        "base = lerp(base, set(0.66, 0.64, 0.60), edge * 0.6)\n"
        "base = lerp(base, set(0.14, 0.12, 0.10), cav * 0.7)\n"
        "moss = smoothstep(0.55, 0.9, @N.y) * smoothstep(0.45, 0.65, noise(@P * 1.8 + 9))\n"
        "@Cd = lerp(base, set(0.30, 0.33, 0.16), moss)"))
    g.link(cu, "geo", hc, "geo")
    ht = B("PCG_Wrangle", title="High-poly: tag", run_over="prim", code=(
        's@part = "high"\n'
        's@asset = "SM_Rock_%02d" % seed\n'
        "s@name = @asset"))
    g.link(hc, "geo", ht, "geo")
    g.link(fb, "iteration", ht, "rand_seed")

    # ② Low-poly + UV + LOD + collision
    # LOD0 comes straight from the same SDF: blur away high frequencies → resample at 12 cm voxels → surface nets.
    # All uniform quads, none of the long thin triangles a reduction leaves (those make UV flattening flip and packing overlap)
    vb = C("PCG_VolumeBlur", title="Remove high frequencies from SDF", radius=0.04)
    g.link(sdf, "geo", vb, "geo")
    vr = C("PCG_VolumeResample", title="9 cm voxels", mode="voxel_size",
           voxel_size=0.09)
    g.link(vb, "geo", vr, "geo")
    lo = C("PCG_Convert", title="LOD0 (~4500 triangles, uniform quads)",
           convert_to="polygons")
    g.link(vr, "geo", lo, "geo")
    ln = C("PCG_Normal", title="Smooth normals (detail left to the normal map)")
    g.link(lo, "geo", ln, "geo")
    sm = C("PCG_UVAutoSeams", title="Auto seams", mode="charts", cone_angle=150.0)
    g.link(ln, "geo", sm, "geo")
    fl = C("PCG_UVFlatten", title="LSCM + ARAP flatten (uniform texel density)",
           seam_group="seams", arap_iterations=10)
    g.link(sm, "geo", fl, "geo")
    lay = C("PCG_UVLayout", title="Shape-interlocking packing", padding=0.006, method="raster",
            pack_resolution=256)
    g.link(fl, "geo", lay, "geo")
    at = C("PCG_Wrangle", title="uv_atlas: rock N moves to cell N", run_over="vertex",
           code=("# the 4 rocks are packed into one 4096×1024 atlas and baked together; uv itself stays (used for export)\n"
                 "@uv_atlas = set((@uv.x + seed) / 4.0, @uv.y)"))
    g.link(lay, "geo", at, "geo")
    g.link(fb, "iteration", at, "rand_seed")
    l0 = C("PCG_Wrangle", title="LOD0: tag", run_over="prim", code=(
        's@part = "LOD0"\n'
        's@asset = "SM_Rock_%02d" % seed\n'
        '# material slot: the LODs / collision of one rock share one, textures are looked up by its name (T_Rock_00_*)\n'
        's@material = "Rock_%02d" % seed\n'
        's@name = @asset + "_LOD0"'))
    g.link(at, "geo", l0, "geo")
    g.link(fb, "iteration", l0, "rand_seed")
    r1 = D("PCG_PolyReduce", title="LOD1 (50%, shared UVs)", keep_percent=50.0,
           preserve_uvs=True)
    g.link(at, "geo", r1, "geo")
    l1 = D("PCG_Wrangle", title="LOD1: tag", run_over="prim", code=(
        's@part = "LOD1"\n'
        's@asset = "SM_Rock_%02d" % seed\n'
        '# material slot: the LODs / collision of one rock share one, textures are looked up by its name (T_Rock_00_*)\n'
        's@material = "Rock_%02d" % seed\n'
        's@name = @asset + "_LOD1"'))
    g.link(r1, "geo", l1, "geo")
    g.link(fb, "iteration", l1, "rand_seed")
    r2 = D("PCG_PolyReduce", title="LOD2 (20%, shared UVs)", keep_percent=20.0,
           preserve_uvs=True)
    g.link(at, "geo", r2, "geo")
    l2 = D("PCG_Wrangle", title="LOD2: tag", run_over="prim", code=(
        's@part = "LOD2"\n'
        's@asset = "SM_Rock_%02d" % seed\n'
        '# material slot: the LODs / collision of one rock share one, textures are looked up by its name (T_Rock_00_*)\n'
        's@material = "Rock_%02d" % seed\n'
        's@name = @asset + "_LOD2"'))
    g.link(r2, "geo", l2, "geo")
    g.link(fb, "iteration", l2, "rand_seed")
    cx = D("PCG_ConvexDecompose", title="Collision: ≤ 4 convex pieces, ≤ 32 points each", mode="hull",
           max_pieces=4, name_attribute="", max_hull_points=32)
    g.link(r2, "geo", cx, "geo")
    uc = D("PCG_Wrangle", title="Collision: UCX_ naming", run_over="prim", code=(
        's@part = "UCX"\n'
        's@asset = "SM_Rock_%02d" % seed\n'
        's@material = "Rock_%02d" % seed\n'
        "# one name per convex piece: UCX_assetname_00, _01 ... (the common engine collision naming convention)\n"
        's@name = sprintf("UCX_%s_%02d", @asset, @piece)'))
    g.link(cx, "geo", uc, "geo")
    g.link(fb, "iteration", uc, "rand_seed")
    mg = E("PCG_Merge", title="Everything for this rock")
    for i, n in enumerate((ht, l0, l1, l2, uc)):
        g.link(n, "geo", mg, f"geo{i + 1}")
    off = E("PCG_Wrangle", title="Spread out (so bake rays don't hit other rocks)", code=(
        "i@variant = seed\n"
        "@P.x += seed * 3.5"))
    g.link(mg, "geo", off, "geo")
    g.link(fb, "iteration", off, "rand_seed")
    fe = E("PCG_ForEachEnd", gather="merge")
    g.link(off, "geo", fe, "geo")
    g.link(fb, "loop", fe, "loop")

    # ③ Bake
    bh = E("PCG_Blast", title="High-poly", group='@part == "high"', cls="prim",
           keep_selected=True)
    g.link(fe, "geo", bh, "geo")
    bl = E("PCG_Blast", title="LOD0 (for baking)", group='@part == "LOD0"', cls="prim",
           keep_selected=True)
    g.link(fe, "geo", bl, "geo")
    bk = F("PCG_COPBakeTextures", title="Bake atlas 4096×1024", resolution_x=4096,
           resolution_y=1024, uv_attrib="uv_atlas", high_attribs="curv",
           max_distance=0.25, dilate=8, world_normal=True, position=True)
    g.link(bl, "geo", bk, "low")
    g.link(bh, "geo", bk, "high")
    # Texture-space detail (pcg110): everything finer than the high-poly's 2.2 cm voxels is computed per texel from
    # the baked surface position, so the 1024 px per rock carry real detail instead of interpolated vertex colours
    td = F("PCG_COPWrangle", title="Texture-space detail: grooves, cracks, grain, colour", code=TEXEL_DETAIL,
           rows_per_pass=128)
    g.link(bk, "cop", td, "cop")
    ao = F("PCG_COPHeightToAO", title="AO (height difference along normal)", layer="displacement",
           strength=1.0, world_size=4 * 1.8, radius=10.0, out_layer="ao_disp")
    g.link(td, "cop", ao, "cop")
    mx = F("PCG_COPWrangle", title="BaseColor / ORM", code=(
        "# curvature cavities, grooves and cracks also count as occlusion; take the min with the height-difference AO\n"
        "cav = clamp(-@high_curv / 20, 0, 1)\n"
        "@ao = min(@ao_disp, 1 - 0.55 * cav) * (1 - 0.4 * @crevice) * @mask + (1 - @mask)\n"
        "@basecolor = @basecolor * lerp(0.7, 1.0, @ao)\n"
        "lum = dot(@basecolor, set(0.3, 0.59, 0.11))\n"
        "# worn convex edges are smoother, moss and crevices rougher\n"
        "@roughness = clamp(0.88 - 0.3 * clamp(@high_curv / 30, 0, 1) - 0.1 * lum + 0.08 * @moss + 0.06 * @crevice, 0.4, 1)\n"
        "@metallic = 0"))
    g.link(ao, "cop", mx, "cop")
    lt = F("PCG_COPLight", title="Light to check the normal map", normal_layer="normal_ts",
           albedo_layer="basecolor", azimuth=135.0, elevation=40.0,
           ambient=0.3, out_layer="lit")
    g.link(mx, "cop", lt, "cop")
    for layer, mode, fmt, bits, enc, name in (
            ("basecolor", "clamp", "png", "8", "srgb", "BaseColor"),
            ("normal_ts", "signed", "png", "8", "linear", "Normal"),
            ("ao roughness metallic", "clamp", "png", "8", "linear", "ORM"),
            ("displacement", "normalize", "png", "16", "linear", "Height")):
        w = G("PCG_COPWriteFile", title=f"Write {name} (cut into 4 by cell)",
              filename=f"pcg/assets/rocks/T_Rock_{{tx:02}}_{name}", channels=layer,
              format=fmt, bit_depth=bits, encode=enc, remap=mode, tiles_x=4)
        g.link(lt, "cop", w, "cop")
    # basecolor is linear (Write File encodes it); the lit check image needs the same sRGB encode to look right
    ld = G("PCG_COPWrangle", title="Lit preview to sRGB", code="@lit = clamp(@lit, 0, 1) ** (1 / 2.2)")
    g.link(lt, "cop", ld, "cop")
    pa = G("PCG_COPExport", title="Atlas preview (lit)", layer="lit")
    g.link(ld, "cop", pa, "cop")
    pvt = G("PreviewImage", title="Textures of the 4 rocks (lit)", size=[520, 200])
    g.link(pa, "image", pvt, "images")

    # Final preview: LOD0 with the baked atlas (BaseColor + tangent-space normal map) straight from the COP chain,
    # i.e. how it looks in the engine - low-poly silhouette, high-poly and texel detail
    fp = G("PCG_PreviewImage", title="LOD0 + baked textures (studio)", width=1600, height=420,
           elevation=16.0, azimuth=12.0, shading="color", look="studio", uv_attrib="uv_atlas",
           textures="basecolor = @basecolor\nnormal = @normal_ts\norm = @ao roughness metallic")
    g.link(bl, "geo", fp, "geo")
    g.link(mx, "cop", fp, "textures_cop")
    sv = G("SaveImage", title="LOD0 + baked textures", filename_prefix="pcg/assets/rocks/preview",
           size=[520, 240])
    g.link(fp, "image", sv, "images")

    # ④ Export + preview
    ex_ = F("PCG_Blast", title="Remove high-poly", group='@part == "high"', cls="prim",
            keep_selected=False)
    g.link(fe, "geo", ex_, "geo")
    back = F("PCG_Wrangle", title="Move back to origin", code="@P.x -= @variant * 3.5")
    g.link(ex_, "geo", back, "geo")
    em = F("PCG_ExportMesh", title="Export: one glb per rock (textures attached)",
           filename="pcg/assets/rocks/{name}",
           format="glb", split_attribute="name", file_attribute="asset",
           textures=("basecolor = T_{material}_BaseColor.png\n"
                     "normal = T_{material}_Normal.png\n"
                     "orm = T_{material}_ORM.png"))
    g.link(back, "geo", em, "geo")
    ph = G("PCG_PreviewImage", title="High-poly (with bake colour)", width=1024, height=384,
           elevation=20.0, azimuth=0.0, shading="color", look="studio")
    g.link(bh, "geo", ph, "geo")
    pv1 = G("PreviewImage", title="High-poly", size=[520, 260])
    g.link(ph, "image", pv1, "images")
    lb = G("PCG_Blast", title="LODs only", group='@part == "LOD0" | @part == "LOD1" | @part == "LOD2"',
           cls="prim", keep_selected=True)
    g.link(fe, "geo", lb, "geo")
    t1 = G("PCG_Transform", title="Move LOD1 back one row", tz=3.2, group='@part == "LOD1"')
    g.link(lb, "geo", t1, "geo")
    t2 = G("PCG_Transform", title="Move LOD2 back another row", tz=6.4, group='@part == "LOD2"')
    g.link(t1, "geo", t2, "geo")
    pl = G("PCG_PreviewImage", title="LOD0 / 1 / 2 with the baked textures", width=1024, height=768,
           elevation=35.0, azimuth=0.0, shading="color", look="studio", uv_attrib="uv_atlas",
           textures="basecolor = @basecolor\nnormal = @normal_ts\norm = @ao roughness metallic")
    g.link(t2, "geo", pl, "geo")
    g.link(mx, "cop", pl, "textures_cop")
    pv2 = G("PreviewImage", title="LOD", size=[520, 420])
    g.link(pl, "image", pv2, "images")
    vp = G("PCG_Viewport", size=[520, 520])
    g.link(back, "geo", vp, "geo")
    return g


# ═══════════════════════════════════════════════════ Production 2: open-world terrain tiles
# ── the terrain layer library (an engine landscape material's layers): thirteen tileable materials, each a colour,
# a height (its normal map; 0..1 for blending by height) and a roughness, built from cells (periodic Worley:
# pworley / pworley_dir) and periodic noise; (name, metres per tile). Splat maps 0..2 hold their weights, four
# per RGBA map, in this order
# the fields round the towns: a hand-drawn sample of parcels (one pixel = one 32 m cell), grown over the map by
# Wave Function Collapse. m: the margins between parcels (grass tracks and hedges; they stay grass), w: wheat,
# g: green crop, p: pasture, s: ploughed soil. Colours are display values
FIELD_SAMPLE = (
    "mmmmmmmmmmmmmmmmmmmmmmmm", "mwwwwwwwmggggggmpppppppp", "mwwwwwwwmggggggmpppppppp", "mwwwwwwwmggggggmpppppppp",
    "mwwwwwwwmggggggmpppppppp", "mwwwwwwwmggggggmpppppppp", "mmmmmmmmmggggggmpppppppp", "msssssssmggggggmpppppppp",
    "msssssssmmmmmmmmmmmmmmmm", "msssssssmwwwwwwwwwmggggg", "msssssssmwwwwwwwwwmggggg", "msssssssmwwwwwwwwwmggggg",
    "mmmmmmmmmwwwwwwwwwmggggg", "mppppppppmmmmmmmmmmggggg", "mppppppppmssssssssmggggg", "mppppppppmssssssssmmmmmm",
    "mppppppppmssssssssmwwwww", "mppppppppmssssssssmwwwww", "mmmmmmmmmmssssssssmwwwww", "mggggggggmssssssssmwwwww",
    "mggggggggmmmmmmmmmmwwwww", "mggggggggmppppppppmwwwww", "mggggggggmppppppppmwwwww", "mggggggggmppppppppmwwwww")
FIELD_COLOURS = {"m": (0.30, 0.38, 0.17), "w": (0.62, 0.55, 0.30), "g": (0.32, 0.44, 0.15),
                 "p": (0.38, 0.45, 0.21), "s": (0.42, 0.33, 0.23)}
# towns: each town's ground is a square cut into lots; a lot is built on if it lies in the town's disc, off the road
# corridor, out of the river beds and the sea, with at most TOWN_FALL metres of fall across it (it is levelled)
TOWN_FALL = 8.0
TOWN_CORNER = 0.08              # a street beside a lot (the soft street mask 12 m out to its side) makes it a corner lot
TOWN_PLOT = (14.0, 56.0)        # a plot along a road: width along it, depth away from it (cut into four lots)
TOWN_SETBACK = 26.0             # the plots start this far from the road's centre line (outside the 28 m corridor)
TOWN_LODS = "0 400 1200"        # the buildings' LOD switch distances: full / massing / reduced massing
# the buildings' parts -> the material library's materials (run pcg_prod_material_library for the textures)
TOWN_FACADES = ("M_Stucco", "M_BrickBuff", "M_Wall")


def town_material_code():
    """Prim Wrangle: the material library's material for each building part, a facade material per building."""
    return ("r = rand(@building * 7.31 + 0.5)\n"
            f'fm = where(r < 0.45, "{TOWN_FACADES[0]}", where(r < 0.8, "{TOWN_FACADES[1]}", "{TOWN_FACADES[2]}"))\n'
            'm = where((@part == "wall") | (@part == "parapet") | (@part == "yardwall"), fm, "M_Trim")\n'
            'm = where(@part == "glass", "M_Glass", m)\n'
            'm = where(@part == "railing", "M_Metal", m)\n'
            'm = where(@part == "chimney", "M_BrickBuff", m)\n'
            'm = where(@part == "door", "M_Door", m)\n'
            'm = where(@part == "roof", where((@rf == "flat") | (@rf == "parapet"), "M_RoofFlat", "M_Roof"), m)\n'
            "s@material = m")


def field_sample_code():
    """COP Wrangle (on a 24² canvas) that draws FIELD_SAMPLE; row 0 of the strings is the top of the image."""
    keys = "mwgps"
    ids = [[keys.index(c) for c in r] for r in FIELD_SAMPLE]
    pal = [list(FIELD_COLOURS[k]) for k in keys]
    n = len(FIELD_SAMPLE)
    return (f"T = np.array({ids})\nPAL = np.array({pal})\n"
            f"k = T[{n - 1} - floor(@v * {n}).astype(int), floor(@u * {n}).astype(int)]\n@C = PAL[k]\n")


# wear on top: Grunge maps on the same canvas (one tile each, so they tile with the layers): (layer, node, widgets)
GRUNGE = (("gr_streaks", "PCG_COPGrungeLeakingStreaks", dict(element_size=0.5, rand_seed=3)),
          ("gr_rust", "PCG_COPGrungeRust", dict(element_size=0.25, rand_seed=5, coverage=0.4)),
          ("gr_moist", "PCG_COPGrungeMoisture", dict(element_size=0.5, rand_seed=7)),
          ("gr_mold", "PCG_COPGrungeMoldSpots", dict(element_size=0.25, rand_seed=11, cluster=0.8)),
          ("gr_layers", "PCG_COPGrungeLayeredNoise", dict(element_size=0.5, rand_seed=13)),
          ("gr_sheets", "PCG_COPGrungeSheets", dict(element_size=0.5, rand_seed=17, layers=3)))
LAYER_RES = 1024                        # the layer library's tiles (2-16 m each: 64-340 px a metre)
LAYERS = (("GrassLush", 3.0), ("GrassDry", 3.0), ("Moss", 2.0), ("ForestFloor", 2.5),
          ("Soil", 3.0), ("Mud", 4.0), ("Gravel", 3.0), ("Sand", 4.0),
          ("RockCliff", 12.0), ("RockStrata", 16.0), ("RockSlab", 9.0), ("Road", 4.0),
          ("Crops", 4.0),                       # the fields round the towns: rows of plants (Splat3's red channel)
          ("Setts", 3.0), ("Track", 4.0))       # the town streets' granite setts and the lanes' dirt track (Splat3 g, b)


def _grass(n, soil, g0, g1, dryc, dryp, seed, scales=(11, 17, 27, 41), blade=28.0):
    out = [f"# {n}: clumps of blades, each turned its own way, over soil (strong value contrast: lit tips, dark gaps,",
           "# a few dead straw blades -- what reads as grass from a few metres)",
           f"{n}_acc = set(0.0, 0.0, 0.0) + 0 * x", f"{n}_h = 0 * x", f"{n}_cov = 0 * x"]
    for i, sc in enumerate(scales):
        z = seed + 1.3 * i
        out += [f"wc = pworley(set(x * {sc}, y * {sc}, {z:.2f}), {sc})",
                f"dv = pworley_dir(set(x * {sc}, y * {sc}, {z:.2f}), {sc})",
                "a = rand(wc.z * 7.3) * 2 * PI",
                "lx = dv.x * cos(a) + dv.y * sin(a)",
                "ly = 0 - dv.x * sin(a) + dv.y * cos(a)",
                f"bl = smoothstep(0.48, 0.8, noise(set(lx * {blade}, ly * 2.2, wc.z * 97)))",
                "b = bl * (1 - smoothstep(0.25, 0.85, wc.x))",
                "tip = 0.6 + 0.85 * smoothstep(0.0, 0.8, 0 - ly)",
                f"bc = where(rand(wc.z * 3.1) < {dryp}, set{dryc}, lerp(set{g0}, set{g1}, rand(wc.z * 1.7))) * tip",
                f"{n}_acc = lerp({n}_acc, bc, b)",
                f"{n}_h = max({n}_h, 0.04 * b)",
                f"{n}_cov = max({n}_cov, b)"]
    out += [f"sn = pnoise(set(x * 40, y * 40, {seed + 8.8:.2f}), 40)",
            f"# dead straw: thin pale strands lying across the blades",
            f"st = smoothstep(0.82, 0.95, noise(set(x * 9 + 3 * y, y * 90 - 20 * x, {seed + 4.4:.2f})))"
            f" * smoothstep(0.45, 0.7, pnoise(set(x * 6, y * 6, {seed + 5.5:.2f}), 6))",
            f"c = lerp(set{soil} * (0.6 + 0.4 * sn), {n}_acc / max({n}_cov, 1e-3), {n}_cov)",
            "# the gaps between clumps in shadow",
            f"c = c * (0.55 + 0.45 * {n}_cov)",
            f"c = lerp(c, set{dryc} * 1.25, 0.7 * st)",
            f"hv = pnoise(set(x * 3, y * 3, {seed + 9.4:.2f}), 3)",
            f"c = c * (0.8 + 0.4 * hv) * set(1 + 0.12 * (hv - 0.5), 1, 1 - 0.2 * (hv - 0.5))",
            f"@lay_{n} = c", f"@layh_{n} = {n}_h + 0.003 * sn + 0.01 * st", f"@layr_{n} = 0.95 - 0.05 * {n}_cov"]
    return out


def _stones(n, dirt, stones, frac, cells, seed, rough=0.85, grit=True):
    """Round stones in Worley cells (warped), pebbles, grit, packed dirt with a contact shadow."""
    k1, k2 = cells
    out = [f"# {n}: round stones in packed ground",
           f"wx = 0.35 * (pnoise(set(x * 20, y * 20, {seed + 0.1:.2f}), 20) - 0.5)",
           f"wy = 0.35 * (pnoise(set(x * 20, y * 20, {seed + 0.9:.2f}), 20) - 0.5)",
           f"w1 = pworley(set(x * {k1} + wx, y * {k1} + wy, {seed + 0.3:.2f}), {k1})",
           "rr1 = 0.32 + 0.2 * rand(w1.z * 313.0)",
           "d1 = w1.x / rr1",
           f"on1 = rand(w1.z * 991.0) < {frac}",
           "st1 = where(on1, sqrt(clamp(1 - d1 * d1, 0, 1)), 0 * d1)",
           f"w2 = pworley(set(x * {k2} + 2 * wy, y * {k2} + 2 * wx, {seed + 1.7:.2f}), {k2})",
           "d2 = w2.x / (0.3 + 0.15 * rand(w2.z * 41.0))",
           f"st2 = where(rand(w2.z * 77.0) < {frac}, sqrt(clamp(1 - d2 * d2, 0, 1)), 0 * d2)",
           f"fine = pnoise(set(x * 320, y * 320, {seed + 2.1:.2f}), 320)",
           f"dn = pnoise(set(x * 12, y * 12, {seed + 3.3:.2f}), 12)",
           "k = rand(w1.z * 17.0)"]
    s0, s1, s2 = stones
    out += [f"stc = where(k < 0.45, set{s0}, where(k < 0.8, set{s1}, set{s2})) * (0.85 + 0.3 * rand(w1.z * 5.0)) * (0.85 + 0.2 * st1)",
            f"pbc = lerp(set{s0}, set{s1}, rand(w2.z * 19.0)) * (0.85 + 0.3 * rand(w2.z * 3.0))",
            f"c = set{dirt} * (0.85 + 0.3 * dn) * (0.9 + 0.2 * fine)",
            "c = lerp(c, pbc, smoothstep(0.0, 0.25, st2))",
            "c = lerp(c, stc, smoothstep(0.0, 0.2, st1))",
            "c = c * (1 - 0.3 * smoothstep(0.95, 1.25, d1) * (1 - smoothstep(1.25, 1.6, d1)) * on1)",
            f"@lay_{n} = c",
            f"@layh_{n} = max(0.022 * st1 * (rr1 / 0.4), 0.01 * st2) + 0.001 * fine",
            f"@layr_{n} = {rough} - 0.1 * st1"]
    return out


def layer_library_code():
    L = ["x = @u", "y = @v"]
    L += _grass("GrassLush", (0.30, 0.24, 0.16), (0.24, 0.36, 0.11), (0.33, 0.44, 0.15), (0.50, 0.46, 0.27), 0.08, 0.0)
    L += _grass("GrassDry", (0.40, 0.33, 0.22), (0.52, 0.48, 0.26), (0.60, 0.54, 0.32), (0.36, 0.42, 0.18), 0.25, 20.0)
    L += _grass("Moss", (0.20, 0.17, 0.12), (0.17, 0.25, 0.09), (0.28, 0.35, 0.13), (0.40, 0.34, 0.20), 0.1, 40.0,
                scales=(23, 37, 53), blade=12.0)
    L += ["# ForestFloor: three layers of overlapping leaves, twigs, dark soil",
          "c = set(0.24, 0.19, 0.14) * (0.8 + 0.4 * pnoise(set(x * 30, y * 30, 1.1), 30))",
          "hl = 0 * x"]
    for sc, z, lift in ((30, 0.4, 0.003), (42, 1.8, 0.006), (55, 3.2, 0.009)):
        L += [f"wc = pworley(set(x * {sc}, y * {sc}, {z}), {sc})", f"dv = pworley_dir(set(x * {sc}, y * {sc}, {z}), {sc})",
              "a = rand(wc.z * 5.1) * 2 * PI", "lx = dv.x * cos(a) + dv.y * sin(a)", "ly = 0 - dv.x * sin(a) + dv.y * cos(a)",
              "s = 0.75 + 0.4 * rand(wc.z * 2.3)", "r = sqrt(pow(lx / (0.62 * s), 2) + pow(ly / (0.32 * s), 2))",
              "leaf = where(rand(wc.z * 3.7) > 0.15, 1 - smoothstep(0.85, 1.0, r), 0 * r)", "k = rand(wc.z * 9.9)",
              "lc = where(k < 0.35, set(0.45, 0.30, 0.18), where(k < 0.6, set(0.56, 0.36, 0.17), where(k < 0.8, set(0.28, 0.21, 0.14), set(0.58, 0.48, 0.25))))",
              "lc = lc * (1 - 0.25 * (1 - smoothstep(0.0, 0.03, abs(ly)))) * (0.9 + 0.1 * (1 - r))",
              "c = lerp(c, lc, leaf)", f"hl = max(hl, leaf * ({lift} + 0.003 * (1 - r)))"]
    L += ["tw = pworley(set(x * 6, y * 6, 4.4), 6)",
          "twig = (1 - smoothstep(0.0, 0.012, tw.y - tw.x)) * smoothstep(0.62, 0.7, pnoise(set(x * 8, y * 8, 4.9), 8))",
          "@lay_ForestFloor = lerp(c, set(0.26, 0.19, 0.12), twig)",
          "@layh_ForestFloor = max(hl, 0.01 * twig) + 0.002 * pnoise(set(x * 150, y * 150, 5.5), 150)",
          "@layr_ForestFloor = 0.88 + 0 * x",
          "# ForestFloor wear: pale fungus in colonies",
          "@lay_ForestFloor = lerp(@lay_ForestFloor, set(0.62, 0.58, 0.46), 0.35 * @gr_mold)"]
    L += _stones("Soil", (0.38, 0.30, 0.21), ((0.45, 0.40, 0.34), (0.52, 0.47, 0.40), (0.33, 0.29, 0.25)), 0.25,
                 (30, 80), 60.0, rough=0.92)
    L += ["# Soil: dry cracks",
          "wk = pworley(set(x * 9 + wx, y * 9 + wy, 66.0), 9)",
          "ck = (1 - smoothstep(0.0, 0.03, wk.y - wk.x)) * smoothstep(0.4, 0.6, pnoise(set(x * 4, y * 4, 66.6), 4))",
          "@lay_Soil = @lay_Soil * (1 - 0.35 * ck)",
          "@layh_Soil = @layh_Soil - 0.008 * ck",
          "# Soil wear: damp patches (darker, smoother), tonal breakup",
          "@lay_Soil = @lay_Soil * (1 - 0.2 * @gr_moist) * (0.92 + 0.16 * @gr_layers)",
          "@layr_Soil = @layr_Soil - 0.25 * @gr_moist"]
    L += ["# Mud: wet, smooth, dark, with slick puddles (low roughness)",
          "m1 = pnoise(set(x * 6, y * 6, 70.1), 6)",
          "m2 = pnoise(set(x * 24, y * 24, 70.7), 24)",
          "m3 = pnoise(set(x * 90, y * 90, 71.3), 90)",
          "pud = smoothstep(0.58, 0.66, m1 + 0.2 * (m2 - 0.5))",
          "@lay_Mud = set(0.24, 0.19, 0.14) * (0.8 + 0.3 * m2 + 0.15 * m3) * (1 - 0.25 * pud)",
          "@layh_Mud = 0.012 * m2 + 0.003 * m3 - 0.01 * pud",
          "@layr_Mud = 0.55 - 0.4 * pud + 0.1 * m3 - 0.12 * @gr_moist",
          "# Mud wear: drying crusts (paler, where the moisture map is low)",
          "@lay_Mud = @lay_Mud * (1.12 - 0.24 * @gr_layers)"]
    L += _stones("Gravel", (0.42, 0.38, 0.33), ((0.56, 0.55, 0.53), (0.62, 0.57, 0.49), (0.44, 0.43, 0.42)), 0.78,
                 (24, 64), 80.0, rough=0.8)
    L += ["# Gravel wear: moss between the stones, in colonies",
          "@lay_Gravel = lerp(@lay_Gravel, set(0.22, 0.28, 0.12), 0.6 * @gr_mold * (1 - smoothstep(0.0, 0.3, st1)))"]
    L += ["# Sand: wind ripples (warped), fine grain, a few shells and pebbles",
          "wv = 0.08 * (pnoise(set(x * 5, y * 5, 90.2), 5) - 0.5) + 0.03 * (pnoise(set(x * 13, y * 13, 90.6), 13) - 0.5)",
          "rip = 0.5 + 0.5 * sin(2 * PI * (y * 22 + x * 3 + wv * 22))",
          "gr_ = pnoise(set(x * 400, y * 400, 91.1), 400)",
          "pb = pworley(set(x * 50, y * 50, 92.0), 50)",
          "peb = where(rand(pb.z * 3.0) < 0.06, sqrt(clamp(1 - pow(pb.x / 0.3, 2), 0, 1)), 0 * pb.x)",
          "@lay_Sand = set(0.66, 0.60, 0.47) * (0.9 + 0.1 * rip + 0.12 * (gr_ - 0.5)) * (1 - 0.25 * peb)",
          "@layh_Sand = 0.006 * rip + 0.001 * gr_ + 0.008 * peb",
          "@layr_Sand = 0.95 + 0 * x",
          "# Sand wear: damp, darker drifts",
          "@lay_Sand = @lay_Sand * (0.86 + 0.26 * @gr_layers)"]
    L += ["# RockCliff: angular blocks (a facet plane per Worley cell), dark joints, cracks that fade in and out",
          "wx = 0.5 * (pnoise(set(x * 4, y * 4, 100.2), 4) - 0.5)",
          "wy = 0.5 * (pnoise(set(x * 4, y * 4, 100.8), 4) - 0.5)",
          "cb = pworley(set(x * 3 + wx, y * 3 + wy, 101.0), 3)",
          "cd = pworley_dir(set(x * 3 + wx, y * 3 + wy, 101.0), 3)",
          "ca = rand(cb.z * 13.1) * 2 * PI",
          "fac = (cd.x * cos(ca) + cd.y * sin(ca)) * (0.25 + 0.3 * rand(cb.z * 7.7))",
          "jn = 1 - smoothstep(0.0, 0.05, cb.y - cb.x)",
          "cb2 = pworley(set(x * 9 + 2 * wy, y * 9 + 2 * wx, 102.0), 9)",
          "cd2 = pworley_dir(set(x * 9 + 2 * wy, y * 9 + 2 * wx, 102.0), 9)",
          "ca2 = rand(cb2.z * 5.3) * 2 * PI",
          "fac2 = (cd2.x * cos(ca2) + cd2.y * sin(ca2)) * 0.3",
          "jn2 = (1 - smoothstep(0.0, 0.06, cb2.y - cb2.x)) * smoothstep(0.4, 0.6, pnoise(set(x * 6, y * 6, 102.5), 6))",
          "rg = 0 * x", "amp = 0.5"]
    for fq, z in ((16, 103.1), (32, 103.7), (64, 104.3), (128, 104.9)):
        L += [f"rg = rg + amp * (1 - abs(2 * pnoise(set(x * {fq} + wx, y * {fq} + wy, {z}), {fq}) - 1))", "amp = amp * 0.5"]
    L += ["gn = pnoise(set(x * 300, y * 300, 105.5), 300)",
          "c = set(0.38, 0.37, 0.35) * (0.8 + 0.4 * rand(cb.z * 3.3)) * (0.9 + 0.2 * rand(cb2.z * 2.1)) * (0.8 + 0.35 * rg) * (0.94 + 0.12 * gn)",
          "c = c * (1 - 0.3 * jn) * (1 - 0.25 * jn2)",
          "lch = smoothstep(0.62, 0.7, pnoise(set(x * 20, y * 20, 106.1), 20)) * smoothstep(0.5, 0.6, pnoise(set(x * 80, y * 80, 106.7), 80))",
          "@lay_RockCliff = lerp(c, set(0.60, 0.60, 0.50), 0.5 * lch)",
          "@layh_RockCliff = 0.9 * fac + 0.25 * fac2 - 0.06 * jn - 0.025 * jn2 + 0.03 * rg + 0.002 * gn",
          "@layr_RockCliff = 0.8 + 0.1 * jn + 0 * x",
          "# RockCliff wear: water streaks down the face (dark, smoother), iron stains, lichen colonies",
          "@lay_RockCliff = @lay_RockCliff * (1 - 0.3 * @gr_streaks)",
          "@lay_RockCliff = lerp(@lay_RockCliff, set(0.46, 0.33, 0.22), 0.3 * @gr_rust)",
          "@lay_RockCliff = lerp(@lay_RockCliff, set(0.64, 0.64, 0.52), 0.45 * @gr_mold * (1 - @gr_streaks))",
          "@layr_RockCliff = @layr_RockCliff - 0.2 * @gr_streaks"]
    L += ["# RockStrata: beds of varying thickness (along v: on a cliff, the world's up), each its own shade, soft beds",
          "# weathered back, hard ones standing out, vertical joints",
          "wv = 0.04 * (pnoise(set(x * 3, y * 3, 110.1), 3) - 0.5) + 0.01 * (pnoise(set(x * 12, y * 12, 110.5), 12) - 0.5)",
          "yy = y + wv",
          "bq = yy * 9 + 0.6 * pnoise(set(x * 2, yy * 9, 110.9), set(2, 9, 0))",
          "bi = floor(bq)",
          "bf = bq - bi",
          "bi = bi - 9 * floor(bi / 9)                    # nine beds per tile: the bed below the top edge is bed 0",
          "hard = rand(bi * 7.7 + 1.0)",
          "prof = where(hard > 0.5, smoothstep(0.0, 0.12, bf) * (1 - smoothstep(0.88, 1.0, bf)), 0.6 * sin(PI * bf))",
          "# vertical joints: only in the hard beds, each bed with its own spacing offset",
          "vj = abs(x * 6 + 3 * rand(bi * 2.9) + 0.25 * pnoise(set(x * 6, yy * 9, 111.0), set(6, 9, 0)))",
          "vjn = smoothstep(0.46, 0.49, abs(vj - floor(vj) - 0.5)) * (hard > 0.7)",
          "gn = pnoise(set(x * 200, y * 200, 112.2), 200)",
          "bc = lerp(set(0.48, 0.44, 0.38), set(0.60, 0.55, 0.47), rand(bi * 3.1 + 2.0)) * (0.9 + 0.2 * prof)",
          "bc = lerp(bc, set(0.42, 0.33, 0.25), 0.4 * smoothstep(0.7, 0.9, rand(bi * 5.3)))",
          "@lay_RockStrata = bc * (1 - 0.4 * vjn) * (0.93 + 0.14 * gn)",
          "@layh_RockStrata = 0.35 * prof * (0.5 + 0.5 * hard) - 0.05 * vjn + 0.004 * gn",
          "@layr_RockStrata = 0.85 - 0.15 * @gr_streaks",
          "# RockStrata wear: iron stains bleeding out of the beds, water streaks",
          "@lay_RockStrata = lerp(@lay_RockStrata, set(0.50, 0.35, 0.22), 0.35 * @gr_rust)",
          "@lay_RockStrata = @lay_RockStrata * (1 - 0.3 * @gr_streaks)"]
    L += ["# RockSlab: smoother weathered rock, rounded knobs, crusts of lichen (pale and dark)",
          "r1 = pnoise(set(x * 4, y * 4, 120.3), 4)",
          "r2 = 1 - abs(2 * pnoise(set(x * 10, y * 10, 120.9), 10) - 1)",
          "r3 = pnoise(set(x * 60, y * 60, 121.5), 60)",
          "gn = pnoise(set(x * 260, y * 260, 122.1), 260)",
          "c = set(0.50, 0.48, 0.44) * (0.85 + 0.3 * r1) * (0.9 + 0.15 * r2) * (0.95 + 0.1 * gn)",
          "l1 = smoothstep(0.58, 0.66, pnoise(set(x * 14, y * 14, 123.1), 14)) * smoothstep(0.45, 0.6, r3)",
          "l2 = smoothstep(0.62, 0.7, pnoise(set(x * 22, y * 22, 123.7), 22)) * smoothstep(0.5, 0.6, pnoise(set(x * 90, y * 90, 124.3), 90))",
          "c = lerp(c, set(0.70, 0.68, 0.52), 0.7 * l1)",
          "@lay_RockSlab = lerp(c, set(0.26, 0.28, 0.24), 0.6 * l2)",
          "@layh_RockSlab = 0.12 * r1 + 0.04 * r2 * r2 + 0.003 * r3 + 0.001 * gn + 0.002 * l1",
          "@layr_RockSlab = 0.75 + 0.15 * l1 - 0.2 * @gr_moist",
          "# RockSlab wear: exfoliation sheets (steps in the height, each its own tone), damp patches, lichen colonies",
          "@lay_RockSlab = @lay_RockSlab * (0.88 + 0.24 * @gr_sheets) * (1 - 0.18 * @gr_moist)",
          "@lay_RockSlab = lerp(@lay_RockSlab, set(0.70, 0.68, 0.52), 0.4 * @gr_mold)",
          "@layh_RockSlab = @layh_RockSlab + 0.03 * @gr_sheets"]
    L += _stones("Road", (0.50, 0.43, 0.33), ((0.56, 0.54, 0.50), (0.60, 0.55, 0.46), (0.46, 0.44, 0.41)), 0.45,
                 (34, 90), 130.0, rough=0.8)
    L += ["# Road: packed by wheels (stones flattened, dust in between)",
          "@layh_Road = @layh_Road * 0.5",
          "# Road wear: damp patches in the ruts, dust",
          "@lay_Road = @lay_Road * (1 - 0.15 * @gr_moist) * (0.92 + 0.16 * @gr_layers)",
          "@layr_Road = @layr_Road - 0.15 * @gr_moist"]
    L += ["# Crops: rows of plants along x (0.67 m apart) over furrowed soil; neutral in colour -- the macro map",
          "# brings each field's crop (wheat, green crop, pasture, soil) from the WFC patchwork",
          "rq = y * 6 + 0.03 * (pnoise(set(x * 12, y * 12, 140.1), 12) - 0.5)",
          "row = 0.5 + 0.5 * cos(2 * PI * rq)",
          "pl = pnoise(set(x * 48, y * 24, 140.7), set(48, 24, 0))",
          "plant = smoothstep(0.35, 0.8, row * (0.6 + 0.6 * pl))",
          "sn = pnoise(set(x * 90, y * 90, 141.3), 90)",
          "soilc = set(0.45, 0.37, 0.27) * (0.85 + 0.3 * sn)",
          "leafc = lerp(set(0.42, 0.50, 0.22), set(0.58, 0.56, 0.30), pnoise(set(x * 6, y * 6, 141.9), 6))",
          "@lay_Crops = lerp(soilc, leafc * (0.8 + 0.4 * pl), plant)",
          "@layh_Crops = 0.05 * row + 0.03 * plant * pl + 0.002 * sn",
          "@layr_Crops = 0.9 - 0.15 * plant + 0 * x"]
    L += ["# Setts: granite setts in courses (14 x 24 a tile, each course shifted its own way), sand in the joints,",
          "# worn, rounded tops; each sett its own grey, some warmer, some cooler, a few dark",
          "ry = y * 24",
          "ri = floor(ry)",
          "rf = ry - ri",
          "rx = x * 14 + rand(ri * 1.37 + 0.21)",
          "ci = floor(rx)",
          "cf = rx - ci",
          "ci = ci - 14 * floor(ci / 14)",
          "jn = 0.035 * (pnoise(set(x * 60, y * 60, 151.7), 60) - 0.5)",
          "e = min(min(cf, 1 - cf) * 0.58, min(rf, 1 - rf)) + jn",
          "st = smoothstep(0.02, 0.1, e)",
          "k = rand(ri * 37.0 + ci * 3.1 + 0.7)",
          "k2 = rand(ri * 13.1 + ci * 7.9 + 0.3)",
          "sn = pnoise(set(x * 120, y * 120, 150.3), 120)",
          "c = lerp(set(0.42, 0.41, 0.39), set(0.62, 0.59, 0.55), k) * (0.9 + 0.2 * sn)",
          "c = c * lerp(set(1.07, 1.01, 0.93), set(0.96, 0.99, 1.03), k2)",
          "c = where(rand(ri * 5.3 + ci * 11.7) > 0.94, c * 0.78, c)",
          "crown = 1 - pow(1 - clamp(e * 5, 0, 1), 2)",
          "@lay_Setts = lerp(set(0.36, 0.33, 0.28), c * (0.88 + 0.12 * crown), st)",
          "@layh_Setts = 0.018 * st * crown * (0.8 + 0.4 * k) + 0.001 * sn",
          "@layr_Setts = 0.72 - 0.2 * st * crown * k + 0 * x",
          "# Setts wear: damp joints, tonal breakup",
          "@lay_Setts = @lay_Setts * (1 - 0.15 * @gr_moist * (1 - st)) * (0.94 + 0.12 * @gr_layers)"]
    L += _stones("Track", (0.40, 0.33, 0.24), ((0.50, 0.47, 0.42), (0.55, 0.50, 0.42), (0.40, 0.38, 0.35)), 0.18,
                 (26, 72), 160.0, rough=0.9)
    L += ["# Track: a dirt lane, grass tufts in patches where the wheels do not go",
          "tg = smoothstep(0.55, 0.7, pnoise(set(x * 5, y * 5, 161.3), 5) + 0.25 * (pnoise(set(x * 30, y * 30, 161.9), 30) - 0.5))",
          "gc_ = lerp(set(0.30, 0.38, 0.14), set(0.42, 0.46, 0.20), pnoise(set(x * 60, y * 60, 162.5), 60))",
          "@lay_Track = lerp(@lay_Track, gc_, 0.85 * tg) * (1 - 0.12 * @gr_moist)",
          "@layh_Track = @layh_Track * 0.6 + 0.012 * tg",
          "@layr_Track = @layr_Track - 0.2 * @gr_moist"]
    L += ["# heights 0..1 per layer, for blending by height (the higher material wins at a seam)"]
    for n, _ in LAYERS:
        L += [f"@layb_{n} = (@layh_{n} - @layh_{n}.min()) / max(@layh_{n}.max() - @layh_{n}.min(), 1e-6)"]
    L += ["# the colours above are display values: the maps are linear"]
    for n, _ in LAYERS:
        t = LAYER_TINT[n]
        L += [f"@lay_{n} = pow(clamp(@lay_{n}, 0, 1), 2.2) * set({t[0]}, {t[1]}, {t[2]})"]
    return "\n".join(L) + "\n"


# per-layer tints (linear): the library's colours brought to the island's palette -- the median 1 m colour where
# each layer lies -- so the layers read right without the macro map too, and the macro stays near 1 (rescaled
# when the wear was added, so the layers' means below did not move)
LAYER_TINT = {
    "GrassLush": (0.594, 1.164, 0.463),
    "GrassDry": (0.507, 0.871, 0.410),
    "Moss": (0.916, 1.493, 0.647),
    "ForestFloor": (0.153, 0.378, 0.264),
    "Soil": (1.247, 1.766, 1.141),
    "Mud": (3.113, 4.163, 4.897),
    "Gravel": (1.208, 1.251, 1.247),
    "Sand": (1.093, 1.133, 1.135),
    "RockCliff": (0.452, 0.461, 0.462),
    "RockStrata": (0.239, 0.266, 0.289),
    "RockSlab": (0.712, 0.638, 0.520),
    "Road": (0.826, 0.851, 0.672),
    "Crops": (0.830, 0.994, 0.671),
    "Setts": (0.62, 0.62, 0.62),
    "Track": (0.80, 0.83, 0.68),
}
# the layers' mean colours (linear, tinted), for the macro map: the 1 m colour over the mean of the layers under it
LAYER_MEAN = {
    "GrassLush": (0.0412, 0.0732, 0.0075),
    "GrassDry": (0.0802, 0.1011, 0.0166),
    "Moss": (0.0278, 0.0418, 0.0057),
    "ForestFloor": (0.0227, 0.0288, 0.0062),
    "Soil": (0.1136, 0.1010, 0.0333),
    "Mud": (0.1344, 0.1075, 0.0646),
    "Gravel": (0.2002, 0.1807, 0.1374),
    "Sand": (0.3702, 0.3113, 0.1822),
    "RockCliff": (0.0554, 0.0510, 0.0420),
    "RockStrata": (0.0561, 0.0494, 0.0371),
    "RockSlab": (0.1423, 0.1174, 0.0742),
    "Road": (0.1433, 0.1123, 0.0554),
    "Crops": (0.1602, 0.1668, 0.0368),          # the fields' mean colour (the WFC palette, linear)
    "Setts": (0.1022, 0.0965, 0.0858),
    "Track": (0.0920, 0.0880, 0.0420),
}



def _macro_code():
    """The macro map: the mean colour of the layers under each pixel, and the (linear) colour over it."""
    names = [n for n, _ in LAYERS]
    terms = []
    for i, n in enumerate(names):
        w = f"@terrain_w{i // 4}" + "." + "xyzw"[i % 4]
        m = LAYER_MEAN[n]
        terms.append(f"{w} * set({m[0]}, {m[1]}, {m[2]})")
    lines = ["ref = " + " + ".join(terms[:4])] + ["ref = ref + " + " + ".join(terms[k:k + 4])
                                                  for k in range(4, len(terms), 4)]
    lines += ["lw = " + " + ".join(f"@terrain_w{i // 4}.{'xyzw'[i % 4]}" for i in range(len(names))),
             "mac = clamp(@terrain_albedo * max(lw, 1e-4) / max(ref, 1e-4), 0.25, 4.0)",
             "@terrain_macro = lerp(set(1.0, 1.0, 1.0) + 0 * mac, mac, smoothstep(0.02, 0.2, lw))"]
    return "".join(ln + "\n" for ln in lines)



# the fifteen layer weights from the surface's masks (the same thresholds as the surface Wrangle's materials), at 2 m
SPLAT_CODE = (
    "x = @u * 4100\n"
    "y = @v * 4100\n"
    "hm = @Ce * 2048\n"
    "ero = (@Ce - @C) * 2048\n"
    "n4 = noise(set(x / 4, y / 4, 1.3))\n"
    "n15 = noise(set(x / 15, y / 15, 2.9))\n"
    "n50 = noise(set(x / 50, y / 50, 4.1))\n"
    "land = 1 - @Water\n"
    "rk = smoothstep(0.42, 0.58, @Rock + 0.55 * (n15 - 0.5) + 0.3 * (n4 - 0.5) + 0.06 * ero) * land\n"
    "# the fine pass's masks, as the surface uses them: rock where the water wore the slope, scree and gravel where\n"
    "# it dropped material\n"
    "wearm = smoothstep(0.3, 1.5, @wear) * smoothstep(0.12, 0.3, 1 - @upb)\n"
    "depm = smoothstep(0.15, 1.2, @sedf * 2048) * (1 - smoothstep(0.25, 0.45, 1 - @upb))\n"
    "debm = smoothstep(0.1, 0.8, @debf * 2048)\n"
    "rk = max(rk, 0.85 * wearm * land * (1 - @Water))\n"
    "k = where(land - @Rock > 1e-4, (land - rk) / max(land - @Rock, 1e-4), 0 * rk)\n"
    "sd = @Sand * k\n"
    "sc = @Sediment * k\n"
    "ff = @ForestFloor * k\n"
    "gr = @Grass * k\n"
    "dm_ = clamp(0.6 * depm + 0.8 * debm, 0, 1) * (1 - rk)\n"
    "sc = sc + (gr + ff) * dm_\n"
    "gr = gr * (1 - dm_)\n"
    "ff = ff * (1 - dm_)\n"
    "slope = 1 - @N.z\n"
    "cliffw = smoothstep(0.36, 0.56, slope + 0.12 * (n15 - 0.5))\n"
    "hard = smoothstep(0.35, 0.65, noise(set(x / 140, y / 140, hm / 60)))\n"
    "# moss on the flatter rock, in patches; in the grass where water collects\n"
    "moss = smoothstep(0.72, 0.86, @N.z + 0.2 * (n15 - 0.5)) * smoothstep(0.4, 0.6, n4 + 0.3 * (n50 - 0.5))\n"
    "bare = smoothstep(0.62, 0.75, n15 + 0.35 * smoothstep(0.1, 0.3, 1 - @N.z) + 0.12 * ero) * (1 - @wet)\n"
    "verge = clamp(@rdv - @rd, 0, 1) * land\n"
    "# the roads by class: the town streets (setts), the lanes (a dirt track), the main roads (the rest)\n"
    "rdw_ = clamp(@rd, 0, 1) * land\n"
    "st_ = min(clamp(@rds, 0, 1) * land, rdw_)\n"
    "ln_ = min(clamp(@rdl, 0, 1) * land, rdw_ - st_)\n"
    "mn_ = clamp(rdw_ - st_ - ln_, 0, 1)\n"
    "keep = 1 - rdw_\n"
    "# grass: dry on sunny spurs and steep ground, lush where water collects, moss in the wettest hollows\n"
    "dryg = smoothstep(0.42, 0.68, 0.55 * n50 + 0.25 * n15 + 0.35 * smoothstep(0.3, 2.0, ero) + 0.6 * slope - 0.7 * @wet)\n"
    "mossg = 0.7 * smoothstep(0.35, 0.75, @wet)\n"
    "grs = gr * (1 - bare)\n"
    "vg = 0.6 * verge\n"
    "w_lush = grs * (1 - dryg) * (1 - mossg) * (1 - vg)\n"
    "w_dry = grs * dryg * (1 - mossg) * (1 - vg)\n"
    "mossr = rk * moss * 0.8\n"
    "w_moss = grs * mossg + mossr\n"
    "w_soil = gr * bare + grs * (1 - mossg) * vg\n"
    "# crops where the fields are (the ecology's field weight): they take that share of the soft ground (grass,\n"
    "# moss, forest floor, soil, sediment), so the weights still sum as before\n"
    "crop = clamp(@fieldw, 0, 1)\n"
    "w_crop = crop * (w_lush + w_dry + grs * mossg + ff + w_soil + sc)\n"
    "w_lush = w_lush * (1 - crop)\n"
    "w_dry = w_dry * (1 - crop)\n"
    "w_moss = grs * mossg * (1 - crop) + mossr\n"
    "ff = ff * (1 - crop)\n"
    "w_soil = w_soil * (1 - crop)\n"
    "sc = sc * (1 - crop)\n"
    "# mud at the waterline and in the river beds; the rest of the sand stays sand\n"
    "w_mud = min(sd * (1 - smoothstep(0.0, 1.2, hm)) + 0.5 * sd * @bed, sd)\n"
    "# rock: cliff on the steepest, strata in patches of hard rock, slab on the rest\n"
    "rk2 = rk - mossr\n"
    "strat = smoothstep(0.52, 0.66, noise(set(x / 180, y / 180, 12.7))) * (0.4 + 0.6 * hard)\n"
    "@terrain_w0 = set(w_lush, w_dry, w_moss, ff) * keep\n"
    "@terrain_w1 = set(w_soil, w_mud, sc, sd - w_mud) * keep\n"
    "@terrain_w2 = set(rk2 * cliffw * (1 - strat), rk2 * cliffw * strat, rk2 * (1 - cliffw), mn_ + 0 * x)\n"
    "@terrain_w3 = set(w_crop * keep, st_ + 0 * x, ln_ + 0 * x, 0 * x)\n")


def _terrain_textures():
    lines = ["basecolor = @{material}_albedo", "normal = @{material}_nrm", "roughness = @{material}_rough"]
    for k, (n, size) in enumerate(LAYERS, 1):
        lines += [f"layer{k} = @lay_{n}", f"layer{k}_normal = @layn_{n}", f"layer{k}_rough = @layr_{n}",
                  f"layer{k}_height = @layb_{n}", f"layer{k}_size = {size:g}"]
    lines += ["layer_weights = " + " ".join(f"@{{material}}_w{k}" for k in range((len(LAYERS) + 3) // 4)),
              "layer_blend = 0.2", "layer_antitile = 0.4", "layer_parallax = 0.05",
              "layer_macro = @{material}_macro"]
    return "\n".join(lines)


TERRAIN_TEXTURES = _terrain_textures()
# the world preview's: the terrain's layers, the impostor atlases and the buildings' materials (both merged into the
# layer library: the material library's maps are made in the same workflow, at 512² a metre), or the material
# library's files when they are there; the first of each 'a | b' found is used. alpha cuts the impostor cards out
WORLD_TEXTURES = (TERRAIN_TEXTURES
                  .replace("basecolor = @{material}_albedo",
                           "basecolor = @{material}_albedo | @{material}_C | pcg/materials/T_{material}_BaseColor.png")
                  .replace("normal = @{material}_nrm",
                           "normal = @{material}_nrm | pcg/materials/T_{material}_Normal_GL.png")
                  .replace("| @{material}_C |", "| @{material}_C | @{material}_basecolor |")
                  .replace("normal = @{material}_nrm |", "normal = @{material}_nrm | @{material}_N |")
                  + "\norm = @{material}_ao {material}_roughness {material}_metallic | pcg/materials/T_{material}_ORM.png"
                  + "\nalpha = @{material}_alpha"
                  # the cut-out edges of leaves, fronds and cards dithered over the supersampled pixels: soft, and
                  # steady from frame to frame (the flyby), instead of stair-stepped
                  + "\nalpha_coverage = 0.5"
                  # the sea and the rivers and lakes: the sky mirrored over ripples, the sun's glint
                  + "\nwater = sea water"
                  # the impostor cards: the atlas tinted per tree, the four frames round the view direction blended
                  + "\nbasecolor_tint = imp_* M_Leaf M_Needle M_GrassCard\nuv_blend = uv uv2 uv3 uv4\nuv_blend_weights = fw"
                  # the trees' leaf cards shade the ground and each other, whole (the impostor cards have blobs)
                  + "\nalpha_shadow = M_Leaf M_Needle"
                  # the grass cards shade the ground blade by blade (through their cutout), not as whole quads
                  + "\nalpha_shadow_cutout = M_GrassCard M_GrassMeadow")
# a tree's leaf cards: Leaf Card Texture's colour (tinted by the card's Cd) and cutout
LEAF_TEXTURES = "basecolor = @{material}_C\nalpha = @{material}_alpha\nbasecolor_tint = M_Leaf M_Needle"

# the close-range terrain window (x0, x1, z0, z1, metres; on the full map's 4 m grid): the road view's valley,
# town and main peak
DETAIL_WINDOW = (-480.0, 1100.0, -800.0, 848.0)
CAM2 = (-1150.0, 230.0, 250.0, 296.0, 150.0, -1080.0)
CAM3 = (553.5, 9.8, 406.6, 196.9, 162.3, -51.2)    # on the south-east road, 1.8 m above it, along it toward the main peak
# the road view's ground cover: the camera's heading on the ground, and the density by distance (relative to the 18
# clumps of crossed grass cards per m² at the camera): three cards a clump within 12 m, two beyond, falling to 5 per
# m² at 45 m and 3.6 beyond, gone at 140 m
_gf = (CAM3[3] - CAM3[0], CAM3[5] - CAM3[2])
GC_FWD = (_gf[0] / math.hypot(*_gf), _gf[1] / math.hypot(*_gf))
GC_PEAK = 18                                         # clumps per m² at the camera
GC_DENS = ("max(where(r < 12, 1.0, pow(12 / max(r, 1e-3), 1.2)), where(r < 45, 0.28, 0.2))"
           " * (1 - smoothstep(115, 140, r))")



# what World.json adds to what it reads from the files: the road classes (each its own polylines, width, splat layer,
# lamp asset and spacing), the water (its glb, the flow in the vertex colour, its normal map), the concept passes
WORLD_EXTRA = {
    "road_classes": {
        "main": {"polylines": "roads/Roads_Main", "mesh": "roads/Roads_Mesh.glb", "mesh_nodes": ["Road_Main",
                                                                                              "Road_Shoulder_Main"],
                 "width_m": 6.5, "splat_layer": "Road", "material": "M_Road_Main",
                 "surface": "packed gravel with wheel ruts and a grass crown", "lamp": "SM_RoadLamp",
                 "lamp_spacing_m": 70, "lamps_where": "approaching a town (one side)"},
        "street": {"polylines": "roads/Streets", "mesh": "roads/Roads_Mesh.glb", "mesh_nodes": ["Road_Street",
                                                                                               "Pavement_Street"],
                   "width_m": 8.0, "splat_layer": "Setts", "material": "M_Road_Street",
                   "surface": "granite setts", "lamp": "SM_StreetLamp", "lamp_spacing_m": 28,
                   "lamps_where": "inside the towns (alternating sides)"},
        "lane": {"polylines": "roads/Lanes", "mesh": "roads/Roads_Mesh.glb", "mesh_nodes": ["Road_Lane"],
                 "width_m": 4.0, "splat_layer": "Track", "material": "M_Road_Lane",
                 "surface": "dirt track with grass", "lamp": "SM_LaneLamp", "lamp_spacing_m": 40,
                 "lamps_where": "along the lanes (one side)"},
    },
    "water": {"mesh": "water/Water.glb", "nodes": "Water_x{i}_y{j}, one per tile", "material": "water",
              "normal_map": "water/T_Water_Normal.png", "normal_map_size_m": 4.0, "uv": "metres / 4 (u east, v north)",
              "flow": "vertex colour: r = 0.5 + 0.5 flow.x, g = 0.5 + 0.5 flow.z (downstream, scaled by speed), "
                      "b = speed 0..1; lakes are still (0.5, 0.5, 0)",
              "rivers": "about 0.7 m over their bed, flat across the channel", "lakes": "flat at their level"},
    "splat_layers": [{"name": n, "size_m": sz} for n, sz in LAYERS],
    "map": {"image": "Map.png", "size_px": 2048, "metres_per_px": 4100 / 2048, "north": "up"},
    "variants": {"dusk": "variants/Dusk_*.png", "rain": "variants/Rain_*.png", "snow": "variants/Snow_*.png"},
    "city": {"instances_facade_column": "facade", "wall_material": "M_Wall",
             "facade_materials": {"0": "M_Wall", "1": "M_BrickBuff", "2": "M_Stucco", "3": "M_Trim"},   # CITY_FACADE_MAT
             # (city_facade_textures(), written out: this table is built before the city's constants)
             "facade_textures": {m: {"basecolor": f"pcg/materials/T_{m}_BaseColor.png",
                                     "normal": f"pcg/materials/T_{m}_Normal_GL.png",
                                     "orm": f"pcg/materials/T_{m}_ORM.png"} for m in ("M_BrickBuff", "M_Stucco", "M_Trim")},
             "kit": "assets/SM_Kit_*.glb (LOD0, LOD1, UCX), one modular city block in the middle of each town",
             "note": "Walls of a facade variant swap M_Wall for that material (a material override per instance)."},
    "concept": {"render": "concept/Road_render_*.png", "depth": "concept/Road_depth_*.png (inverse depth, near white)",
                "normal": "concept/Road_normal_*.png (camera space: r right, g up, b toward the camera)"},
}


def world_city(g, towns, cut, quick=False):
    """
    The modular city in the open world: the kit exported with the world's assets (pcg/world/assets/SM_Kit_*.glb),
    and in the middle of each town a block (CITY_GRID round the town point, turned to the road nearest it: towns
    carry tang, the turn in radians) laid out by the city's rules in Layout 2:
    the map's road mask (cut's rdw) is its streets, nothing built outside the town or on water, each town its own
    seed (the for-each iteration). Returns {"inst": the kit's instance points (name = the glb name, on the block's
    pad), "pads": the blocks' built cells at their pad height (for the levelling), "mass": the blocks as massing
    for the previews (levels 1 and 2: within 400 m of a camera the previews place the kit itself), "kit": the kit's
    LOD chains and hulls as exported, "street": the blocks' street furniture (SM_Crosswalk, SM_CityLamp,
    Tree_Broadleaf_A, SM_Car points on the town's roads through them)}.
    """
    x0 = 6260
    KW = [Col(g, x0 + 380 * i, width=340) for i in range(5)]
    CB, CC, CD, CE = (Col(g, x0 + 1900 + 380 * i, width=340) for i in range(4))
    KW[0].note(("The modular city in the towns: the kit of pcg_prod_modular_city (exported here with the world's "
                "assets, LOD0 / LOD1 / UCX each), and in the middle of each town one block of it, laid out by the "
                "city's rules in Layout 2 -- the map's roads are its streets, nothing is built outside the town or on "
                "water, each town its own seed. The blocks' cells are levelled into the ground as pads, the town's "
                "lots keep out of them, the pieces go into the world's instance tables (with their facade variant) "
                "and the previews show the blocks as massing."), h=260, title="City blocks in the towns", w=340)
    _kc, kall = city_kit(g, *KW[:4], KW[4], "pcg/world/assets")
    merge_all = _kit_helpers(g)[3]
    cfb = CB("PCG_ForEachBegin", title="City block: each town", method="fetch_piece", iterate_over="points")
    g.link(towns, "geo", cfb, "geo")
    cgr = CB("PCG_Grid", title="City block: the 4 m grid (local)", **CITY_GRID)
    cuv = CB("PCG_Wrangle", title="City block: its cells' place on the map (uv), round the town", code=(
        'c = point(1, "P", 0)\nth = point(1, "tang", 0)\nct = cos(th)\nsn = sin(th)\n'
        "# the block turned to the town's road: world = centre + R(local)\n"
        "wx = @P.x * ct - @P.z * sn + c.x\nwz = @P.x * sn + @P.z * ct + c.z\n"
        "@uv = set(wx / 4100 + 0.5, 0.5 - wz / 4100, 0 * @P.x)"))
    g.link(cgr, "geo", cuv, "geo")
    g.link(cfb, "geo", cuv, "geo1")
    prev = cuv
    for lay_, nm_ in (("rdw", "rw"), ("town", "tw"), ("bed", "bd"), ("sea", "se"), ("C", "hgt")):
        n_ = CB("PCG_AttribFromMap", title=f"City block: sample {lay_}", layer=lay_, name=nm_, uv_from="point",
                **{"class": "point"})
        g.link(prev, "geo", n_, "geo")
        g.link(cut, "cop", n_, "cop")
        prev = n_
    for nm_, meth_, new_ in (("rw", "maximum", "rw_max"), ("tw", "minimum", "tw_min"), ("bd", "maximum", "bd_max"),
                             ("se", "maximum", "se_max"), ("hgt", "average", "h_avg")):
        n_ = CB("PCG_AttribPromote", title=f"City block: {new_}", original_name=nm_, original_class="point",
                new_class="prim", method=meth_, delete_original=False, change_new_name=True, new_name=new_)
        g.link(prev, "geo", n_, "geo")
        prev = n_
    cex = CB("PCG_Wrangle", title="City block: the map's roads are its streets; outside the town or wet: not built",
             run_over="prim", code=(
                 "i@ext_road = where(@rw_max > 0.2, 1, 0)\n"
                 "# and nothing where the ground (the road beds cut in) is more than 2 m off the block's middle height:\n"
                 "# the pad would be blended into a steep edge there (a road bed far below, a slope)\n"
                 "h = np.asarray(@h_avg, np.float64).reshape(-1) * 2048\n"
                 "ok_ = (np.asarray(@tw_min).reshape(-1) >= 0.5) & (np.asarray(@rw_max).reshape(-1) <= 0.2)\n"
                 "med = np.median(h[ok_]) if ok_.any() else 0.0\n"
                 "steep = np.abs(h - med) > 2.0\n"
                 "i@ext_off = where((@tw_min < 0.5) | (@bd_max > 0.05) | (@se_max > 0.01) | steep, 1, 0)"))
    g.link(prev, "geo", cex, "geo")
    # the block itself: City Block (the city's generator as one node) in Layout Town on this grid, the town's
    # iteration as its seed, with the kit built above
    cbn = CC("PCG_CityBlock", title="City block: the city's generator (Layout Town, the town's seed)", layout="town",
             min_floors=2, max_floors=7)
    g.link(cex, "geo", cbn, "grid")
    g.link(_kc, "geo", cbn, "kit")
    g.link(cfb, "iteration", cbn, "rand_seed")
    cb_ = {"sbk": (cbn, "cells"), "an": (cbn, "pieces")}
    # the pad: the block's built cells and lanes levelled at their mean height
    cpd = CE("PCG_Wrangle", title="City block: the pad (its built cells, lanes, and a ring of the cells beside them "
             "that are no road) and its height (the mean ground under the built cells)", run_over="prim", code=(
                 city_cell_code()
                 + "bl = np.asarray(@bld).reshape(-1)\n"
                 + "rd = np.asarray(@road).reshape(-1)\n"
                 + "built = (bl >= 0) | (rd == 4)\n"
                 + "h = np.asarray(@h_avg, np.float64).reshape(-1)\n"
                 + "f@pad_h = (h[bl >= 0].mean() if (bl >= 0).any() else h.mean()) * 2048 + 0 * @primnum\n"
                 + "# the projection's soft edge falls on the ring, not on the buildings' outer cells\n"
                 + "ring = 0 * h > 1\n"
                 + "for dx, dz in ((4, 0), (-4, 0), (0, 4), (0, -4), (4, 4), (-4, 4), (4, -4), (-4, -4)):\n"
                 + "    ring = ring | (cell(@P.x + dx, @P.z + dz, \"bld\") >= 0)\n"
                 + "i@built = where(built | (ring & (rd == 0)), 1, 0)"))
    g.link(cb_["sbk"][0], cb_["sbk"][1], cpd, "geo")
    g.link(cb_["sbk"][0], cb_["sbk"][1], cpd, "geo1")
    cpk = CE("PCG_Blast", title="City block: its built cells", cls="prim", group="@built == 0")
    g.link(cpd, "geo", cpk, "geo")
    cpw = CE("PCG_Wrangle", title="City block: pad cells in the world, at the pad height (tag 1)", code=(
        'c = point(1, "P", 0)\nth = point(1, "tang", 0)\nct = cos(th)\nsn = sin(th)\n'
        "@P = set(@P.x * ct - @P.z * sn + c.x, 0 * @P.x + prim(2, \"pad_h\", 0), @P.x * sn + @P.z * ct + c.z)\n"
        "i@ctag = 1 + 0 * @ptnum"))
    g.link(cpk, "geo", cpw, "geo")
    g.link(cfb, "geo", cpw, "geo1")
    g.link(cpd, "geo", cpw, "geo2")
    ciw = CE("PCG_Wrangle", title="City block: the pieces in the world, on the pad (tag 0)", code=(
        'c = point(1, "P", 0)\nth = point(1, "tang", 0)\nct = cos(th)\nsn = sin(th)\n'
        "@P = set(@P.x * ct - @P.z * sn + c.x, @P.y + prim(2, \"pad_h\", 0), @P.x * sn + @P.z * ct + c.z)\n"
        "@N = set(@N.x * ct - @N.z * sn, @N.y, @N.x * sn + @N.z * ct)\n"
        "s@name = @asset\n@scale = set(1, 1, 1) + 0 * @P\n@pscale = 1 + 0 * @P.x\ni@ctag = 0 + 0 * @ptnum"))
    g.link(cb_["an"][0], cb_["an"][1], ciw, "geo")
    g.link(cfb, "geo", ciw, "geo1")
    g.link(cpd, "geo", ciw, "geo2")
    cad = CE("PCG_Add", title="City block: instance points only", keep_points=True)
    g.link(ciw, "geo", cad, "geo")
    # the block's streets furnished (the town's roads through it): zebra crossings across the carriageway where
    # about half of the lanes reach it, and along its kerbs a street lamp every fourth cell, a tree on the verge
    # between, cars parked in half of the rest
    srd = CE("PCG_Blast", title="City block: its road cells (the town's roads)", cls="prim", group="@road != 1")
    g.link(cpd, "geo", srd, "geo")
    scn = CE("PCG_ExtractCentroid", title="City block: a point per road cell", run_over="primitives", output="points",
             use_transfer=True, transfer_attributes="h_avg")
    g.link(srd, "geo", scn, "geo")
    gx_, gz_ = CITY_GRID["size_x"] / 2, CITY_GRID["size_z"] / 2
    sfw = CE("PCG_Wrangle", title="City block: street furniture -- crossings, lamps, trees, parked cars", code=(
        city_cell_code()
        + "x = np.asarray(@P.x, np.float64).reshape(-1)\n"
        + "z = np.asarray(@P.z, np.float64).reshape(-1)\n"
        + "nb = ((4, 0), (-4, 0), (0, 4), (0, -4))\n"
        + "# the carriageway: the road cells where the map's road weight is full (the rest of the band is verge);\n"
        + "# its edge cells (a neighbour off it) face outward, toward the verge\n"
        + "def carw(px, pz):\n"
        + "    return (cell(px, pz, \"road\") == 1) & (cell(px, pz, \"rw_max\") >= 0.85)\n"
        + "side = np.zeros(len(x), bool)\n"
        + "sx = np.zeros(len(x))\n"
        + "sz = np.zeros(len(x))\n"
        + "c0 = carw(x, z)\n"
        + "for dx, dz in nb:\n"
        + "    hb = c0 & ~carw(x + dx, z + dz) & ~side\n"
        + "    sx = np.where(hb, dx / 4.0, sx)\n"
        + "    sz = np.where(hb, dz / 4.0, sz)\n"
        + "    side = side | hb\n"
        + "# zebra crossings: where a lane reaches the road (within five cells of the carriageway's edge), straight\n"
        + "# across the carriageway from that edge (while it lasts, up to five cells; at about half the lanes); the\n"
        + "# stripes lie along the road\n"
        + "cross = np.zeros(len(x), bool)\n"
        + "dx_ = np.zeros(len(x))\n"
        + "dz_ = np.zeros(len(x))\n"
        + "for dx, dz in nb:\n"
        + "    run = np.ones(len(x), bool)\n"
        + "    for k_ in range(5):\n"
        + "        qx, qz = x - dx * k_, z - dz * k_\n"
        + "        run = run & carw(qx, qz)\n"
        + "        lane = np.zeros(len(x), bool)\n"
        + "        clear = np.ones(len(x), bool)\n"
        + "        for m_ in (1, 2, 3, 4, 5):\n"
        + "            lane = lane | (clear & (cell(qx - dx * m_, qz - dz * m_, \"road\") == 4))\n"
        + "            clear = clear & (cell(qx - dx * m_, qz - dz * m_, \"bld\") < 0)\n"
        + "        mouth = ~carw(qx - dx, qz - dz) & lane & (np.asarray(rand(np.floor(qx) * 0.37 + np.floor(qz) * 1.91 + 0.5)).reshape(-1) < 0.5)\n"
        + "        hit = run & mouth & ~cross\n"
        + "        dx_ = np.where(hit, -dz / 4.0, dx_)\n"
        + "        dz_ = np.where(hit, dx / 4.0, dz_)\n"
        + "        cross = cross | hit\n"
        + f"k = (np.floor((x + {gx_:g}) / 4) + np.floor((z + {gz_:g}) / 4)) % 4\n"
        + "free = side & ~cross\n"
        + "lamp = free & (k == 0)\n"
        + "tree = free & (k == 2)\n"
        + "car = free & ((k == 1) | (k == 3)) & (np.asarray(rand(@ptnum * 3.17 + 0.7)).reshape(-1) < 0.5)\n"
        + 's@name = np.where(cross, "SM_Crosswalk", np.where(lamp, "SM_CityLamp", np.where(tree, "Tree_Broadleaf_A",'
        + ' np.where(car, "SM_Car", ""))))\n'
        + "# lamps at the kerb (the carriageway's edge, 2.4 m out from the edge cell's middle), trees on the verge\n"
        + "# beyond (3.6 m out), cars parked along the kerb (0.9 m out); a lamp's arm (+z) over the road; a crossing's\n"
        + "# stripes (+z) along the road\n"
        + "off = np.where(lamp, 2.4, np.where(tree, 3.6, np.where(car, 0.9, 0.0)))\n"
        + "@P = set(x + sx * off, 0 * x, z + sz * off)\n"
        + "@N = set(np.where(cross, dx_, np.where(tree, 0.0, -sx)), 0 * x, np.where(cross, dz_, np.where(tree, 1.0, -sz)))\n"
        + "@scale = set(np.where(tree, 0.8, 1.0), np.where(tree, 0.8, 1.0), np.where(tree, 0.8, 1.0))"))
    g.link(scn, "geo", sfw, "geo")
    g.link(cpd, "geo", sfw, "geo1")
    sfk = CE("PCG_Blast", title="City block: the furnished cells only", cls="point", group='@name == ""')
    g.link(sfw, "geo", sfk, "geo")
    sfm = CE("PCG_Wrangle", title="City block: street furniture in the world (tag 3)", code=(
        'c = point(1, "P", 0)\nth = point(1, "tang", 0)\nct = cos(th)\nsn = sin(th)\n'
        "@P = set(@P.x * ct - @P.z * sn + c.x, 0 * @P.x, @P.x * sn + @P.z * ct + c.z)\n"
        "@N = set(@N.x * ct - @N.z * sn, @N.y, @N.x * sn + @N.z * ct)\n"
        "@up = set(0, 1, 0) + 0 * @P\n@pscale = 1 + 0 * @P.x\ni@ctag = 3 + 0 * @ptnum"))
    g.link(sfk, "geo", sfm, "geo")
    g.link(cfb, "geo", sfm, "geo1")
    sfu = CE("PCG_Wrangle", title="City block: street furniture, its place on the map (uv)",
             code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0 * @P.x)")
    g.link(sfm, "geo", sfu, "geo")
    sfh = CE("PCG_AttribFromMap", title="City block: street furniture, the ground under it", layer="C", name="gy",
             uv_from="point", **{"class": "point"})
    g.link(sfu, "geo", sfh, "geo")
    g.link(cut, "cop", sfh, "cop")
    sfy = CE("PCG_Wrangle", title="City block: street furniture on the ground", code="@P.y = @gy * 2048")
    g.link(sfh, "geo", sfy, "geo")
    sfa = CE("PCG_Add", title="City block: street furniture points only", keep_points=True)
    g.link(sfy, "geo", sfa, "geo")
    # massing for the previews: the buildings' cells extruded to their height, the whole-bay facade texture
    cms = CE("PCG_Blast", title="City block: building cells", cls="prim", group="@bld < 0")
    g.link(cpd, "geo", cms, "geo")
    cmh = CE("PCG_Wrangle", title="City block: massing height, materials", run_over="prim",
             code='@h = @floors * 3.5 + 0.6\ns@material = "M_FacadeFar"\n@Cd = set(0.85, 0.80, 0.72) + 0 * @P')
    g.link(cms, "geo", cmh, "geo")
    cmx = CE("PCG_PolyExtrude", title="City block: massing (extrude by h)", divide_into="individual", distance=1.0,
             use_local=True, distance_attrib="h", output_front=True)
    g.link(cmh, "geo", cmx, "geo")
    cmu = CE("PCG_UVProject", title="City block: massing UVs (one 4 m x 3.5 m bay per image)", mode="box",
             fit_to_01=False, scale_u=0.25, scale_v=1 / 3.5)
    g.link(cmx, "geo", cmu, "geo")
    cmw = CE("PCG_Wrangle", title="City block: massing in the world (tag 2)", code=(
        'c = point(1, "P", 0)\nth = point(1, "tang", 0)\nct = cos(th)\nsn = sin(th)\n'
        "@P = set(@P.x * ct - @P.z * sn + c.x, @P.y + prim(2, \"pad_h\", 0), @P.x * sn + @P.z * ct + c.z)\n"
        "i@ctag = 2 + 0 * @ptnum"))
    g.link(cmu, "geo", cmw, "geo")
    g.link(cfb, "geo", cmw, "geo1")
    g.link(cpd, "geo", cmw, "geo2")
    cpt = CE("PCG_AttribPromote", title="City block: tags to the faces", original_name="ctag", original_class="point",
             new_class="prim", method="maximum", delete_original=False)
    cmm = merge_all(CE, "City block: pieces, pad, massing, street furniture", [cad, cpw, cmw, sfa])
    g.link(cmm, "geo", cpt, "geo")
    cfe = CE("PCG_ForEachEnd", title="City blocks: all towns", gather="merge")
    g.link(cpt, "geo", cfe, "geo")
    g.link(cfb, "loop", cfe, "loop")
    oi = CE("PCG_Blast", title="City blocks: the pieces", cls="point", group="@ctag != 0")
    g.link(cfe, "geo", oi, "geo")
    oi2 = CE("PCG_Add", title="City blocks: the pieces as points", keep_points=True)
    g.link(oi, "geo", oi2, "geo")
    op = CE("PCG_Blast", title="City blocks: the pads", cls="prim", group="@ctag != 1")
    g.link(cfe, "geo", op, "geo")
    osf = CE("PCG_Blast", title="City blocks: the street furniture", cls="point", group="@ctag != 3")
    g.link(cfe, "geo", osf, "geo")
    osf2 = CE("PCG_Add", title="City blocks: the street furniture as points", keep_points=True)
    g.link(osf, "geo", osf2, "geo")
    om = CE("PCG_Blast", title="City blocks: massing", cls="prim", group="@ctag != 2")
    g.link(cfe, "geo", om, "geo")
    # only what the towns' preview path reads (the loop's merge left the pieces' attributes on every point)
    omc = CE("PCG_AttribDelete", title="City blocks: massing keeps P, uv, Cd, the material", point="* ^P",
             vertex="* ^uv", prim="* ^material ^Cd")
    g.link(om, "geo", omc, "geo")
    om = omc
    oml = []
    for lv_ in (1, 2):                                  # (near the camera the kit itself, see far_view)
        n_ = CE("PCG_Wrangle", title=f"City blocks: massing at level {lv_}", run_over="prim",
                code=f'i@lod = {lv_}\ns@name = "City_Massing_LOD{lv_}"\n@lcx = @P.x\n@lcz = @P.z')
        g.link(om, "geo", n_, "geo")
        oml.append(n_)
    return {"inst": oi2, "pads": op, "mass": merge_all(CE, "City blocks: massing, all levels", oml), "kit": kall,
            "street": osf2}


def world_tiles(quick=False):
    """quick: the same world for a first look in a few minutes -- 2 m surface textures instead of 1 m, the previews at
    800 x 450 without supersampling and with fewer sky directions, the dusk / rain / snow variants muted."""
    g = Graph()
    SR = 2048 if quick else 4096                 # the surface textures' resolution (1 m texels at 4096)
    RW, RH = (800, 450) if quick else (1600, 900)
    RQ = dict(supersampling=1, sky_samples=8) if quick else {}
    W = 360
    A, B, C, D, E = (Col(g, x, width=W) for x in (0, 420, 840, 1260, 1680))
    F = Col(g, 2100, width=W)
    G = Col(g, 2520, width=520)

    def merge_n(col, title, nodes):
        if len(nodes) > 6:                      # Merge takes six: the rest in a merge of their own
            nodes = list(nodes[:5]) + [merge_n(col, title + " (more)", nodes[5:])]
        m = col("PCG_Merge", title=title)
        for k, n_ in enumerate(nodes):
            g.link(n_, "geo", m, f"geo{k + 1}")
        return m

    A.note((
        "A 4 km × 4 km island for an open world, delivered as 4 × 4 tiles, engine-agnostic:\n"
        "  · Height: 2049² samples, 2 m per cell (a fine erosion pass at 2 m); each tile a 513² 16-bit PNG, **neighbouring tiles share the row of "
        "pixels on their common edge** (heights at the seams are bit-identical when stitched); metres = minimum + value × range, the range is in "
        "Height.json's range_scaled (one range for the whole map, the same for all tiles; the sea floor is negative). A full-map .r16 is included too.\n"
        "  · Weight maps: seven layers Grass / ForestFloor / Sediment / Rock / Sand / Water / Road, one "
        "8-bit greyscale PNG per tile per layer, **summing to 1 everywhere** (usable directly as the engine's terrain layers).\n"
        "  · Instances: trees (3 pine and 2 broadleaf kinds, split by altitude), bushes, rocks (asset names match the "
        "SM_Rock_0N exported by the rock pipeline), written as CSV in 1024 m tiles, plus Instances_index.json listing each tile.\n"
        "  · Roads in three classes: main roads between the towns (packed gravel, tall lamps as they near a town), town "
        "streets (granite setts, street lamps 28 m apart) and lanes (a dirt track, low lamps), each its own OBJ polylines "
        "and splat layer; 1 m terrain textures (BaseColor + normal) in 1024² tiles.\n"
        "  · Water: the rivers and a dammed lake as a mesh of their own (flow in the vertex colour, uv in metres), one "
        "node per tile; the preview shows them reflecting the sky.\n"
        "  · World.json (World Manifest): every file above, the coordinate convention and one manifest per tile for "
        "streaming; engine/unreal and engine/unity in the plugin read it.\n"
        "  · AI: the road view's render with its depth and normal passes saved under concept/; the muted Concept "
        "group (select it, Ctrl+M) turns them into concept art with SDXL and a union ControlNet.\n"
        "  · Towns: the buildings (Lot Subdivision → levelled pads → Building Generator) as one glb, a node per town.\n"
        "  · Far view: the tree proxies as LOD chains ending in impostor cards (LOD Create) and their impostor atlases "
        "(Impostor Textures).\n"
        "  · Trees: Tree Generator grows the conifer and the broadleaf (and a coarse variant of each for LOD1); the "
        "roads are swept into surface meshes (Roads_Mesh.glb, shoulders and pavements), the bridge has an arch.\n"
        "  · Map.png: a stylized map with the town names, road classes, tiles, legend and scale bar.\n"
        "  · Variants: the road view at dusk (lamps and windows lit), in the rain and under snow (variants/).\n"
        "  · Flyby (muted: select the Flyby nodes, Ctrl+M): 240 frames along a path, saved as an animated WEBP.\n\n"
        "Coordinate convention (written into every .json): origin at the north-west corner = top left of the height map, x east, z south (matching image "
        "row order), y up, units in metres. Instance transforms are read the same way as Copy to Points, so what the preview places "
        "is what the table says.\n\n"
        "① Terrain, grown by its rivers: an island outline, a ridged uplift map (the main range) and a rock-hardness map → "
        "Stream Power at 513² with the sea as base level: the whole island rises while rivers cut it, hard rock stands as "
        "crags → HeightField Erode at 8 m (branching valleys, sediment on their floors) → resize to 1025² → buttresses and couloirs down the steep faces, gully pattern (erosion filter) → "
        "HeightField Erode → distort → erode again (Houdini's recipe; writes the flow, sediment and debris masks) → "
        "flow accumulation → river beds cut 1.5-5 m into the valley floors → town sites on flat low ground, a road "
        "network between them at a 10% grade (switchbacks on the hills), cut into the ground; each town's ground cut "
        "into lots, the lots levelled into pads, a building on each; a modular city block in the middle of each "
        "town (the city's kit and rules, its streets the town's roads); farmland round the towns, its fields a Wave Function "
        "Collapse patchwork; then a fine HeightField Erode pass at 2 m (rills, small gullies, fans; roads, lots and beds "
        "kept) whose masks colour the surface. About five minutes on numpy, much less with CUDA.\n"
        "② Ecology and colour from the erosion masks: cliffs above 55°, scree below them, sand on the beach and in the "
        "river beds, water in the sea and the trunk rivers, woodland in the valleys, grass that is lush where water "
        "collects, dry on the ridges and heath-coloured on the high ground, darker along every gully; the forest thins "
        "out over a soft edge with a belt of shrubs, ferns grow under the trees, and up high the trees are fewer and "
        "smaller.\n"
        "③ Distribution: each of the three instance kinds scatters by its density map, samples height, picks an asset and sets orientation (trees upright with random rotation, "
        "rocks tilted a bit towards the slope).\n"
        "④ Write files + preview: the full-map mesh with instance proxies, the buildings and a sea to the horizon, shot from the air "
        "in the Outdoor look (afternoon sun, clouds, haze)."),
        h=1100, title="Open-world terrain tiles (read me first)", w=W)

    # ① Terrain: grown by Stream Power at 513² (8 m cells) over the whole island, detailed and eroded at 1025²
    nz = A("PCG_COPNoise", title="Base noise (513²)", resolution_x=513, resolution_y=513,
           noise_type="simplex", fractal="standard", frequency=3.0, octaves=6, roughness=0.5,
           amplitude=0.5, bias=0.5, rand_seed=21)
    mt = A("PCG_COPWrangle", title="Island outline + uplift map", code=(
        "# island outline: distance from the centre, pushed in and out by two scales of noise (bays, headlands)\n"
        "dx = @u - 0.5\n"
        "dy = @v - 0.5\n"
        "r = sqrt(dx * dx + dy * dy) * 2\n"
        "coast = 0.78 + 0.45 * (noise(set(@u * 2.3, @v * 2.3, 1.7)) - 0.5) + 0.16 * (noise(set(@u * 7, @v * 7, 5.2)) - 0.5)\n"
        "land = smoothstep(0.0, 0.10, coast - r)\n"
        "# the sea is the rivers' base level (Stream Power's Outlet Layer)\n"
        "@sea = 1 - smoothstep(0.0, 0.004, coast - r)\n"
        "# uplift: a ridged spine (the main range) with spurs, massifs on it, low toward the coast\n"
        "w1 = 0.6 * (noise(set(@u * 2.0, @v * 2.0, 7.7)) - 0.5)\n"
        "rn = 1 - abs(2 * noise(set(@u * 2.2 + w1, @v * 2.2 - w1, 3.1)) - 1)\n"
        "rn2 = 1 - abs(2 * noise(set(@u * 5.5 + w1, @v * 5.5, 8.8)) - 1)\n"
        "pk = noise(set(@u * 3.1, @v * 3.1, 9.4))\n"
        "@up = land * (0.15 + 0.9 * rn ** 3 + 0.25 * rn2 ** 2 + 0.6 * smoothstep(0.45, 0.8, pk)) * smoothstep(0.0, 0.5, coast - r + 0.15)\n"
        "# rock (Stream Power's Erodibility Layer): hard cores and dykes stand as crags and cliffs (K x 0.6), soft basins\n"
        "# wear into broad low valleys (K x 1.5)\n"
        "hard = smoothstep(0.58, 0.68, noise(set(@u * 5, @v * 5, 2.2)))\n"
        "dyke = smoothstep(0.93, 0.97, 1 - abs(2 * noise(set(@u * 4 + 0.5 * w1, @v * 9, 6.6)) - 1))\n"
        "soft = smoothstep(0.55, 0.68, noise(set(@u * 3.3, @v * 3.3, 4.4)))\n"
        "@kk = lerp(lerp(1.0, 1.5, soft), 0.6, max(hard, dyke))\n"
        "@land = land\n"
        "@C = lerp(-0.012, 0.004 + 0.01 * @C, land)"))
    g.link(nz, "cop", mt, "cop")
    # Uplift against erosion until they balance: relief ~ Uplift / Erodibility, and per pixel by the rock (hard ground
    # stands higher and steeper). Diffusion rounds the ridges: 0.03 keeps them sharp (0.12 made rounded domes)
    sp = A("PCG_COPStreamPower", title="Grow the island (uplift + rivers to the sea)", strength=2048.0,
           world_size=4100.0, iterations=500, erodibility=0.05, uplift=0.9, uplift_layer="up", diffusion=0.03,
           base_layer="sea", routing="rho8", rand_seed=21, erodibility_layer="kk")
    g.link(mt, "cop", sp, "cop")
    bl = B("PCG_COPBlur", title="Soften the one-cell river cuts", sigma_pixels=0.5, border="clamp", layers="C")
    g.link(sp, "cop", bl, "cop")
    # the large-scale pass, as Gaea's and Houdini's terrain workflows start: HeightField Erode (water flowing over the
    # whole map, carrying and dropping material) at 8 m cells joins the steady-state gullies into branching valleys
    # and lays sediment on the valley floors; the slopes are left steep (talus 62 degrees: a lower one slumps the
    # 8 m cells of a mountainside into aprons)
    mac = B("PCG_COPHeightfieldErode", title="Erode at 8 m: branching valleys, sediment on their floors",
            strength=2048.0, world_size=4100.0, iterations=150, rain=0.04, capacity=4.0, deposit_rate=0.3,
            talus_angle=62.0, thermal_rate=0.05, bed_change_limit=0.03, flow_layer="flowM",
            sediment_layer="sedM", debris_layer="debM", water_layer="waterM")
    g.link(bl, "cop", mac, "cop")
    r2 = B("PCG_COPResize", title="Upres to 1025²", resolution_x=1025, resolution_y=1025)
    g.link(mac, "cop", r2, "cop")
    nd = B("PCG_COPHeightToNormal", title="Slope direction (for the buttresses)", strength=2048.0, world_size=4100.0,
           out_layer="Nd")
    g.link(r2, "cop", nd, "cop")
    dt = B("PCG_COPWrangle", title="Buttresses and rock roughness", code=(
        "# buttresses and couloirs down the steep faces: sharp ridged noise across the slope (120 m and 45 m apart),\n"
        "# stretched down it, up to ~25 m deep -- a steady-state slope is otherwise one smooth plane\n"
        "x = @u * 4100\n"
        "y = @v * 4100\n"
        "hm = @C * 2048\n"
        "gl = sqrt(@Nd.x * @Nd.x + @Nd.y * @Nd.y) + 1e-4\n"
        "s = (x * (0 - @Nd.y) + y * @Nd.x) / gl\n"
        "rib = 1 - abs(2 * noise(set(s / 120, hm / 260, 3.7)) - 1)\n"
        "rib2 = 1 - abs(2 * noise(set(s / 45, hm / 110, 8.1)) - 1)\n"
        "face = smoothstep(0.12, 0.35, 1 - @Nd.z) * @land\n"
        "@C = @C + (25 * (rib * rib - 0.4) + 10 * (rib2 * rib2 - 0.4)) / 2048 * face\n"
        "# hollows (60-150 m), rock roughness (10-50 m), on the land only; and a copy of the height for the mask blend\n"
        "n1 = noise(set(@u * 34, @v * 34, 1.1)) - 0.5\n"
        "n2 = noise(set(@u * 90, @v * 90, 2.3)) - 0.5\n"
        "n3 = noise(set(@u * 220, @v * 220, 4.7)) - 0.5\n"
        "@C = @C + (0.006 * n1 + 0.0025 * n2 + 0.001 * n3) * @land\n"
        "# the same rock for the water as for the rivers: HeightField Erode's hardness (0-1) from Stream Power's K\n"
        "@hard = clamp((1.5 - @kk) * 0.65, 0, 0.6)\n"
        "@pre = @C"))
    g.link(nd, "cop", dt, "cop")
    ef = B("PCG_COPErosion", title="Gully pattern (erosion filter)", strength=2048.0, world_size=4100.0,
           amplitude=5.0, wavelength=36.0, octaves=5, steepness=3.0, mask_layer="")
    g.link(dt, "cop", ef, "cop")
    em = B("PCG_COPWrangle", title="Gullies on the land only", code="@C = lerp(@pre, @C, @land)")
    g.link(ef, "cop", em, "cop")
    hy = B("PCG_COPHeightfieldErode", title="Erode 1025² (gullies, scree, sediment)", strength=2048.0,
           world_size=4100.0, iterations=160, rain=0.03, capacity=4.0, talus_angle=40.0, thermal_rate=0.1,
           bed_change_limit=0.03, hardness_layer="hard")
    g.link(em, "cop", hy, "cop")
    # Houdini's terrain recipe: erode, distort a little (re-seed: new obstacles for the water), erode again. The
    # second, shorter pass breaks the first one's channels into finer, less regular ones
    dn = B("PCG_COPNoise", title="Re-seed: a 2-D noise field (~120 m)", resolution_x=1025, resolution_y=1025,
           noise_type="simplex", fractal="standard", frequency=34.0, octaves=3, amplitude=1.0, bias=0.0, channels=2,
           layer="dist", rand_seed=8)
    dd = B("PCG_COPDistort", title="Distort the height (up to ~6 m sideways)", amount=1.5, field_layer="dist",
           units="pixels", layers="C")
    g.link(hy, "cop", dd, "cop")
    g.link(dn, "cop", dd, "field")
    hy2 = B("PCG_COPHeightfieldErode", title="Erode again (finer channels)", strength=2048.0, world_size=4100.0,
            iterations=60, rain=0.02, capacity=2.0, talus_angle=40.0, thermal_rate=0.1, bed_change_limit=0.03,
            hardness_layer="hard", flow_layer="flow2", sediment_layer="sediment2", debris_layer="debris2")
    g.link(dd, "cop", hy2, "cop")
    mk = B("PCG_COPWrangle", title="Masks of both passes", code=(
        "@flow = max(@flow, @flow2)\n"
        "@sediment = @sediment + @sediment2\n"
        "@debris = @debris + @debris2"))
    g.link(hy2, "cop", mk, "cop")
    fa = B("PCG_COPFlowAccumulation", title="Rivers (draining to the sea)", method="rho8", river_area=0.0015,
           river_softness=0.4, flow_layer="catchment", base_layer="sea", rand_seed=21)
    g.link(mk, "cop", fa, "cop")
    rb = C("PCG_COPBlur", title="Rivers: from a 1-cell line to a channel", sigma_pixels=1.4, border="clamp",
           layers="river")
    g.link(fa, "cop", rb, "cop")
    cv = C("PCG_COPWrangle", title="Cut the river beds", code=(
        "# river beds: cut 1.5-5 m into the valley floor, deeper and wider for larger catchments, with soft banks\n"
        "big = smoothstep(0.003, 0.05, @catchment)\n"
        "bed = smoothstep(0.05, 0.3, @river + 0.12 * big * @river / (@river + 0.02))\n"
        "@bed = bed * @land\n"
        "@C = @C - (1.5 + 3.5 * big) / 2048 * @bed"))
    g.link(rb, "cop", cv, "cop")

    # ①b Roads: town sites on flat low ground near the coast, joined by a network that keeps to a 10% grade
    # (switchbacks on the hills), avoids the river beds and stays off the sea; then cut into the ground
    nr = C("PCG_COPHeightToNormal", title="Slopes (for the town sites)", strength=2048.0, world_size=4100.0,
           out_layer="Nr")
    # lakes: up to three where a large river crosses a valley floor between 12 and 200 m. Each floods what lies
    # below its level inside a wobbly outline (the river bed + 10 m), deepened toward the middle, with a dam where
    # the ground round the outline is lower; the lake counts as a bed (roads and towns keep off)
    lks = C("PCG_COPWrangle", title="Lake sites: trunk rivers on valley floors", code=(
        "hm = @C * 2048\n"
        "big = smoothstep(0.003, 0.05, @catchment)\n"
        "@d_lake = smoothstep(0.5, 0.8, @bed) * smoothstep(0.03, 0.3, big) * smoothstep(12, 30, hm)"
        " * (1 - smoothstep(150, 220, hm)) * @land\n"
        "# the lakes' layers start empty (with no site there is nothing to draw)\n"
        "@lk = 0 * @C\n"
        "@lkl = 0 * @C\n"
        "@lkl_lk_h = 0 * @C"))
    g.link(cv, "cop", lks, "cop")
    lkp = C("PCG_COPLayerToPoints", title="Lake candidates", mode="scatter", count=400, density_layer="d_lake",
            height_layer="C", height_scale=2048.0, attribs="d_lake", plane="xz", world_size=4100.0, rand_seed=9)
    g.link(lks, "cop", lkp, "cop")
    lkr = C("PCG_AdaptivePrune", title="Lakes at least 900 m apart (best sites first)", radius=900.0,
            priority="attribute", priority_attribute="d_lake", mode="delete")
    g.link(lkp, "geo", lkr, "geo")
    lko = C("PCG_Sort", title="Lakes: best sites first", point_sort="attribute", point_attrib="d_lake",
            reverse_point_sort=True)
    g.link(lkr, "geo", lko, "geo")
    lkb = C("PCG_Blast", title="Lakes: the best three", cls="point", group="@ptnum >= 3")
    g.link(lko, "geo", lkb, "geo")
    lkw = C("PCG_Wrangle", title="Lakes: level 10 m above the bed, size", code=(
        "@lk_h = @P.y + 10.0\n@pscale = 0.85 + 0.4 * rand(@ptnum + 3.7)"))
    g.link(lkb, "geo", lkw, "geo")
    lkc0 = C("PCG_Circle", title="Lake outline (140 m)", prim_type="polygon", orientation="zx", radius_x=140.0,
             radius_y=140.0, divisions=40)
    lkc1 = C("PCG_Wrangle", title="Lake outline: wobbly", code=(
        "a = atan2(@P.z, @P.x)\n"
        "@P = @P * (1 + 0.22 * sin(3 * a + 1.0) + 0.1 * sin(5 * a + 2.3) + 0.05 * sin(9 * a + 0.4))"))
    g.link(lkc0, "geo", lkc1, "geo")
    lkcp = C("PCG_CopyToPoints", title="An outline at each lake", transform_using_orientations=False,
             target_point_attributes="lk_h")
    g.link(lkc1, "geo", lkcp, "source")
    g.link(lkw, "geo", lkcp, "points")
    lkra = C("PCG_COPRasterizeCurves", title="Lakes: outline + level", width=1.0, fill=True, attrib="lk_h",
             plane="xz", mapping="world", world_size=4100.0, out_layer="lk")
    g.link(lkcp, "geo", lkra, "geo")
    g.link(lks, "cop", lkra, "cop")
    # the level all round each lake (a 520 m stroke on a short line at its centre: the outline's attribute is only
    # drawn along the line itself)
    lkl0 = C("PCG_Line", title="Lake level: a 1 m line", dx=1.0, dy=0.0, dz=0.0, length=1.0, points=2,
             origin_x=-0.5, origin_y=0.0, origin_z=0.0)
    lklc = C("PCG_CopyToPoints", title="Lake level: at each lake", transform_using_orientations=False,
             target_point_attributes="lk_h")
    g.link(lkl0, "geo", lklc, "source")
    g.link(lkw, "geo", lklc, "points")
    lklr = C("PCG_COPRasterizeCurves", title="Lake level: round each lake (520 m)", width=130.0, attrib="lk_h",
             plane="xz", mapping="world", world_size=4100.0, out_layer="lkl")
    g.link(lklc, "geo", lklr, "geo")
    g.link(lkra, "cop", lklr, "cop")
    lkro = C("PCG_COPLayerEdit", title="Lakes: a copy of the outline (for the dam)", op="copy", spec="lk=lakeo")
    g.link(lklr, "cop", lkro, "cop")
    lkrb = C("PCG_COPBlur", title="Lakes: the outline spread 12 m (the dam's ring)", sigma_pixels=3.0,
             border="clamp", layers="lakeo")
    g.link(lkro, "cop", lkrb, "cop")
    lkcv = C("PCG_COPWrangle", title="Lakes: flood, deepen, dam", code=(
        "L = @lkl_lk_h / 2048\n"
        "m = smoothstep(0.3, 0.7, @lk)\n"
        "# the dam: round the outline, where the ground is below the level\n"
        "ring = smoothstep(0.02, 0.15, @lakeo) * (1 - m)\n"
        "@C = lerp(@C, max(@C, L + 0.8 / 2048), ring * where(@lkl > 0.5, 1.0, 0.0))\n"
        "# the lake bed: what lies below the level inside the outline, up to 5 m deeper away from the shore\n"
        "under = where(@C < L, 1.0, 0.0) * m\n"
        "@C = @C - 5.0 / 2048 * smoothstep(0.0, 3.0 / 2048, L - @C) * under\n"
        "@lakew = smoothstep(0.0, 0.3 / 2048, L - @C) * m\n"
        "@bed = max(@bed, @lakew)"))
    g.link(lkrb, "cop", lkcv, "cop")
    g.link(lkcv, "cop", nr, "cop")
    ts = C("PCG_COPWrangle", title="Town sites: flat, low, dry", code=(
        "hm = @C * 2048\n"
        "flat = 1 - smoothstep(0.015, 0.06, 1 - @Nr.z)\n"
        "low = smoothstep(4, 12, hm) * (1 - smoothstep(60, 150, hm))\n"
        "@d_town = flat * low * @land * (1 - smoothstep(0.05, 0.3, @bed))\n"
        "# no road below 2 m: the beach and the sea\n"
        "@noroad = max(@sea, 1 - smoothstep(1.0, 2.5, hm))"))
    g.link(nr, "cop", ts, "cop")
    tp = C("PCG_COPLayerToPoints", title="Town candidates", mode="scatter", count=150, density_layer="d_town",
           height_layer="C", height_scale=2048.0, attribs="d_town", plane="xz", world_size=4100.0, rand_seed=4)
    g.link(ts, "cop", tp, "cop")
    towns = C("PCG_AdaptivePrune", title="Towns at least 500 m apart (flattest first)", radius=500.0,
           priority="attribute", priority_attribute="d_town", mode="delete")
    g.link(tp, "geo", towns, "geo")
    rn = C("PCG_COPRoadNetwork", title="Road network (10% grade, off the river beds)", strength=2048.0,
           world_size=4100.0, step=2, max_grade=0.10, grade_weight=4.0, avoid_layer="bed", avoid_cost=6.0,
           block_layer="noroad", reuse=0.4, smooth=2, spacing=4.0, profile=80.0)
    g.link(ts, "cop", rn, "cop")
    g.link(towns, "geo", rn, "points")
    rw = C("PCG_COPRasterizeCurves", title="Road corridor + bed height (28 m)", width=7.0, attrib="road_h",
           plane="xz", mapping="world", world_size=4100.0, out_layer="rdw")
    g.link(rn, "geo", rw, "geo")
    g.link(ts, "cop", rw, "cop")
    rc = C("PCG_COPRasterizeCurves", title="Road surface (6.5 m)", width=1.6, plane="xz", mapping="world",
           world_size=4100.0, out_layer="road")
    g.link(rn, "geo", rc, "geo")
    g.link(rw, "cop", rc, "cop")
    # the towns (160 m discs): their buildings, kept clear of trees, and the farmland round them
    tci = C("PCG_Circle", title="Town extent (160 m)", prim_type="polygon", orientation="zx", radius_x=160.0,
            radius_y=160.0, divisions=24)
    tid = C("PCG_Wrangle", title="Towns: numbered (and where their centre is)",
            code="i@tid = @ptnum\n@tcx = @P.x\n@tcz = @P.z")
    g.link(towns, "geo", tid, "geo")
    tcp = C("PCG_CopyToPoints", title="A disc at each town", transform_using_orientations=False)
    g.link(tci, "geo", tcp, "source")
    g.link(tid, "geo", tcp, "points")
    rt = C("PCG_COPRasterizeCurves", title="Towns", width=1.0, fill=True,
           plane="xz", mapping="world", world_size=4100.0, out_layer="town")
    g.link(tcp, "geo", rt, "geo")
    g.link(rc, "cop", rt, "cop")
    # the road classes: the town streets (inside the town discs) and the main roads between the towns; the lanes are
    # the third class. Each class is its own polyline file, splat layer and lamp spacing (World.json lists them)
    rsp = C("PCG_Resample", title="Road classes: a point every 4 m", method="max_segment_length", length=4.0,
            use_out_attribs=True)
    g.link(rn, "geo", rsp, "geo")
    rsu = C("PCG_Wrangle", title="Road classes: their place on the map",
            code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)")
    g.link(rsp, "geo", rsu, "geo")
    rst = C("PCG_AttribFromMap", title="Road classes: in a town?", layer="town", name="tw", uv_from="point",
            **{"class": "point"})
    g.link(rsu, "geo", rst, "geo")
    g.link(rt, "cop", rst, "cop")
    rcs = C("PCG_PolyCut", title="Streets: the roads inside the towns", mode="threshold", attribute="tw",
            threshold=0.5, keep="above")
    g.link(rst, "geo", rcs, "geo")
    rcm = C("PCG_PolyCut", title="Main roads: the roads between the towns", mode="threshold", attribute="tw",
            threshold=0.5, keep="below")
    g.link(rst, "geo", rcm, "geo")
    # the town core: the discs blurred, 1 in the middle falling to 1/2 at the edge (the taller buildings go there)
    rtc = C("PCG_COPLayerEdit", title="Town core: a copy of the discs", op="copy", spec="town=tcore")
    g.link(rt, "cop", rtc, "cop")
    rtb = C("PCG_COPBlur", title="Town core: blurred (60 m)", sigma_pixels=15.0, border="clamp", layers="tcore")
    g.link(rtc, "cop", rtb, "cop")
    # the ring round each town (the discs blurred wide): orchards go there, and no pines
    rtr = C("PCG_COPLayerEdit", title="Town ring: a copy of the discs", op="copy", spec="town=tring")
    g.link(rtb, "cop", rtr, "cop")
    rtrb = C("PCG_COPBlur", title="Town ring: blurred (100 m)", sigma_pixels=25.0, border="clamp", layers="tring")
    g.link(rtr, "cop", rtrb, "cop")
    # side streets: from a few points of the roads in each town (at least 140 m apart), a lane runs out 150 m on
    # both sides, square to the road (painted on the ground, not cut: lanes follow it); a paved square (22 m) at
    # every town's centre, where its roads meet
    lrs = C("PCG_Resample", title="Lanes: road points every 16 m (with the tangent)", method="max_segment_length",
            length=16.0, create_only_points=True, use_out_attribs=True)
    g.link(rn, "geo", lrs, "geo")
    lru = C("PCG_Wrangle", title="Lanes: road points' place on the map (uv)",
            code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)")
    g.link(lrs, "geo", lru, "geo")
    lrt = C("PCG_AttribFromMap", title="Lanes: in a town?", layer="town", name="tw", uv_from="point",
            **{"class": "point"})
    g.link(lru, "geo", lrt, "geo")
    g.link(rtrb, "cop", lrt, "cop")
    lrk = C("PCG_Blast", title="Lanes: road points well inside the towns", cls="point", group="@tw < 0.9")
    g.link(lrt, "geo", lrk, "geo")
    lor = C("PCG_AdaptivePrune", title="Lane origins (at least 140 m apart)", radius=140.0, priority="random",
            rand_seed=11, mode="delete")
    g.link(lrk, "geo", lor, "geo")
    lln = C("PCG_Line", title="A lane (150 m along +z)", dx=0.0, dy=0.0, dz=1.0, length=150.0, points=2)
    lanes_ = []
    for side_, nm_ in ((1, "left"), (-1, "right")):
        lo_ = C("PCG_Wrangle", title=f"Lane origins: the {nm_} side", code=(
            "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
            f"@N = set(t.z, 0 * @P.x, 0 - t.x) * {side_}\n@up = set(0, 1, 0) + 0 * t\n@ln = 1 + 0 * @P.x\n"
            "# where the lane leaves the road: the road's height there, and the point\n"
            "@rh = @P.y\n@lo = @P"))
        g.link(lor, "geo", lo_, "geo")
        lc_ = C("PCG_CopyToPoints", title=f"Lanes: the {nm_} side", target_point_attributes="rh lo")
        g.link(lln, "geo", lc_, "source")
        g.link(lo_, "geo", lc_, "points")
        lanes_.append(lc_)
    lraw = merge_n(C, "Lanes: all", lanes_)
    lgr = C("PCG_Resample", title="Lanes: a point every 8 m", method="max_segment_length", length=8.0)
    g.link(lraw, "geo", lgr, "geo")
    lgu = C("PCG_Wrangle", title="Lanes: their place on the map",
            code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)")
    g.link(lgr, "geo", lgu, "geo")
    lgs = C("PCG_AttribFromMap", title="Lanes: the ground under them", layer="C", name="lh", uv_from="point",
            **{"class": "point"})
    g.link(lgu, "geo", lgs, "geo")
    g.link(ts, "cop", lgs, "cop")
    lgm = C("PCG_AttribPromote", title="Lanes: their lowest ground", original_name="lh", original_class="point",
            new_class="prim", method="minimum", delete_original=False, change_new_name=True, new_name="lmin")
    g.link(lgs, "geo", lgm, "geo")
    lgx = C("PCG_AttribPromote", title="Lanes: their highest ground", original_name="lh", original_class="point",
            new_class="prim", method="maximum", delete_original=False, change_new_name=True, new_name="lmax")
    g.link(lgm, "geo", lgx, "geo")
    # none into the sea, none up a hillside (more than 30 m of rise along the 150 m)
    lanes = C("PCG_Blast", title="Lanes", cls="prim", group="(@lmin * 2048 < 1.5) | ((@lmax - @lmin) * 2048 > 30)")
    g.link(lgx, "geo", lanes, "geo")
    sqc = C("PCG_Circle", title="Town square (22 m)", prim_type="polygon", orientation="zx", radius_x=22.0,
            radius_y=22.0, divisions=16)
    sqp = C("PCG_CopyToPoints", title="A square at each town centre", transform_using_orientations=False,
            target_point_attributes="")
    g.link(sqc, "geo", sqp, "source")
    g.link(towns, "geo", sqp, "points")
    lsq = merge_n(C, "Lanes and squares", [lanes, sqp])
    rlq = C("PCG_COPRasterizeCurves", title="Lanes (4 m) and squares", width=1.0, fill=True, plane="xz",
            mapping="world", world_size=4100.0, out_layer="lane")
    g.link(lsq, "geo", rlq, "geo")
    g.link(rtrb, "cop", rlq, "cop")
    # the lanes graded like the roads, only gentler: a bed along each lane (the ground every 8 m, smoothed along
    # it), cut in over 10 m (where a road's bed is there, the road's wins)
    lgb = C("PCG_AttribBlur", title="Lanes: the ground smoothed along them (the bed)", attribute_class="point",
            attributes="lh", iterations=12)
    g.link(lanes, "geo", lgb, "geo")
    lgh = C("PCG_Wrangle", title="Lanes: on their bed (from the road's height where they leave it)", code=(
        "d = length(set(@P.x - @lo.x, 0 * @P.x, @P.z - @lo.z))\n"
        "@lane_h = lerp(@rh, @lh * 2048, smoothstep(10, 34, d))\n@P.y = @lane_h"))
    g.link(lgb, "geo", lgh, "geo")
    rlb = C("PCG_COPRasterizeCurves", title="Lane bed (10 m)", width=2.5, attrib="lane_h", plane="xz",
            mapping="world", world_size=4100.0, out_layer="lnw")
    g.link(lgh, "geo", rlb, "geo")
    g.link(rlq, "cop", rlb, "cop")
    # the streets beside a lot (roads, lanes and squares, soft): a corner lot finds its second street in it
    rlc = C("PCG_COPLayerEdit", title="Streets: a copy of the lanes", op="copy", spec="lane=lnb")
    g.link(rlb, "cop", rlc, "cop")
    rlbb = C("PCG_COPBlur", title="Streets: lanes softened (8 m)", sigma_pixels=2.0, border="clamp", layers="lnb")
    g.link(rlc, "cop", rlbb, "cop")
    rbw = C("PCG_COPBlur", title="Soft cut and fill slopes", sigma_pixels=1.5, border="clamp", layers="rdw lnw")
    g.link(rlbb, "cop", rbw, "cop")
    cut = C("PCG_COPWrangle", title="Cut the roads into the ground", code=(
        "# the road bed (the ground smoothed along the road) replaces the ground in the corridor, blending out over\n"
        "# the cut and fill slopes; the sea is left alone\n"
        "m = smoothstep(0.2, 0.85, @rdw) * @land\n"
        "ml = smoothstep(0.1, 0.45, @lnw) * (1 - m) * @land\n"
        "@C = lerp(@C, @rdw_road_h / 2048, m)\n"
        "@C = lerp(@C, @lnw_lane_h / 2048, ml)\n"
        "@st = max(@rdw, @lnb)\n"
        "# the lanes and squares are paved too (the Road weight), on the ground as it is\n"
        "@road = max(@road, 0.9 * @lane) * @land"))
    g.link(rbw, "cop", cut, "cop")

    # ①c Towns: plots along the roads through each town (a point every 16 m on both sides, 26 m out from the centre
    # line, past the road's cut and fill slopes, facing the road), each 14 m wide and 56 m deep, cut into four lots
    # by Lot Subdivision; a lot is kept if it lies in the town's disc, off the road's slopes, out of the river beds
    # and the sea, with at most 8 m of fall across it, and 12% are left as yards. Every lot is levelled (a pad at
    # its mid height, projected into the height map by HeightField Project); Building Generator puts a building on
    # it, set back 2 m from the lot lines, its door and ground floor toward the road (Front Pattern), taller toward
    # the town core, gable roofs (hip on the taller ones), on a 3 m plinth. LOD Create turns each town into a
    # chain: the buildings, their massing (the same generator without openings, ledges or corners: reducing the
    # facades would tear them), and the massing reduced; the parts get the material library's materials
    T = Col(g, 3520, width=W)
    rsm = T("PCG_Resample", title="Roads: a point every 16 m (with the tangent)", method="max_segment_length",
            length=16.0, create_only_points=True, use_out_attribs=True)
    g.link(rn, "geo", rsm, "geo")
    # each town's city block is turned to the road nearest its centre (within a quarter turn: the block's main
    # street then runs along that road)
    tat = T("PCG_AttribTransfer", title="Towns: the direction of the nearest road", point_attributes="tangentu",
            prim_attributes="", detail_attributes="", max_sample_count=1, distance_threshold=100000.0)
    g.link(tid, "geo", tat, "dest")
    g.link(rsm, "geo", tat, "source")
    tang = T("PCG_Wrangle", title="Towns: the city block's turn (the road's direction, within ± 45°)", code=(
        "a = atan2(@tangentu.z, @tangentu.x)\n@tang = a - floor(a / 1.5707963 + 0.5) * 1.5707963"))
    g.link(tat, "geo", tang, "geo")
    rsu = T("PCG_Wrangle", title="Road points: their place on the map (uv)",
            code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)")
    g.link(rsm, "geo", rsu, "geo")
    rst = T("PCG_AttribFromMap", title="Road points: in a town?", layer="town", name="tw", uv_from="point",
            **{"class": "point"})
    g.link(rsu, "geo", rst, "geo")
    g.link(cut, "cop", rst, "cop")
    rsk0 = T("PCG_Blast", title="Road points in the towns", cls="point", group="@tw < 0.5")
    g.link(rst, "geo", rsk0, "geo")
    # no plots where a lane leaves the road (12 m either side of it)
    rln = T("PCG_Wrangle", title="Road points: not by a lane (yet)", code="@ln = 0 * @P.x")
    g.link(rsk0, "geo", rln, "geo")
    lo1 = T("PCG_Wrangle", title="Lane origins: marked", code="@ln = 1 + 0 * @P.x")
    g.link(lor, "geo", lo1, "geo")
    rlt = T("PCG_AttribTransfer", title="Road points by a lane (within 12 m)", point_attributes="ln",
            prim_attributes="", detail_attributes="", max_sample_count=1, distance_threshold=12.0)
    g.link(rln, "geo", rlt, "dest")
    g.link(lo1, "geo", rlt, "source")
    rsk = T("PCG_Blast", title="Road points: not where a lane leaves", cls="point", group="@ln > 0.5")
    g.link(rlt, "geo", rsk, "geo")
    # plots along the lanes too: from 90 m out (behind the road's plots) to the lane's end, 6 m from its centre
    lnr = T("PCG_Resample", title="Lanes: a point every 16 m", method="max_segment_length", length=16.0,
            create_only_points=True, use_out_attribs=True)
    g.link(lanes, "geo", lnr, "geo")
    lnk = T("PCG_Blast", title="Lane points past the road's plots", cls="point", group="(@ptdist < 90) | (@ptdist > 140)")
    g.link(lnr, "geo", lnk, "geo")
    sides = []
    for side_, nm_ in ((1, "left"), (-1, "right")):
        n_ = T("PCG_Wrangle", title=f"Lane plots: the {nm_} side, facing the lane", code=(
            "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
            f"s = set(t.z, 0 * @P.x, 0 - t.x) * {side_}\n"
            "# the street point the plot is made from (the buildings' own street, kept on their faces)\n"
            "@street = @P\n"
            f"@P = @P + s * {6.0 + TOWN_PLOT[1] / 2}\n"
            "@N = s\n@up = set(0, 1, 0) + 0 * s\n@front = 0 - s\n@onlane = 1 + 0 * s.x"))
        g.link(lnk, "geo", n_, "geo")
        sides.append(n_)
    for side_, nm_ in ((1, "left"), (-1, "right")):
        n_ = T("PCG_Wrangle", title=f"Plots: the {nm_} side, facing the road", code=(
            "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
            f"s = set(t.z, 0 * @P.x, 0 - t.x) * {side_}\n"
            "# the street point the plot is made from (the buildings' own street, kept on their faces)\n"
            "@street = @P\n"
            f"@P = @P + s * {TOWN_SETBACK + TOWN_PLOT[1] / 2}\n"
            "@N = s\n@up = set(0, 1, 0) + 0 * s\n@front = 0 - s\n@onlane = 0 * s.x"))
        g.link(rsk, "geo", n_, "geo")
        sides.append(n_)
    psd = merge_n(T, "Plots: both sides of the roads and the lanes", sides)
    ppr = T("PCG_AdaptivePrune", title="Plots at least 15 m apart (no overlaps at bends and crossings)", radius=15.0,
            priority="random", rand_seed=3, mode="delete")
    g.link(psd, "geo", ppr, "geo")
    pgr = T("PCG_Grid", title=f"Plot ({TOWN_PLOT[0]:.0f} m along the road x {TOWN_PLOT[1]:.0f} m deep)",
            size_x=TOWN_PLOT[0], size_z=TOWN_PLOT[1], cols=2, rows=2)
    pcp = T("PCG_CopyToPoints", title="A plot at each point", target_point_attributes="front onlane street")
    g.link(pgr, "geo", pcp, "source")
    g.link(ppr, "geo", pcp, "points")
    pfr = T("PCG_AttribPromote", title="Plots: the front (toward the road) to the face", original_name="front",
            original_class="point", new_class="prim", method="first_match", delete_original=True)
    g.link(pcp, "geo", pfr, "geo")
    pfl = T("PCG_AttribPromote", title="Plots: road or lane to the face", original_name="onlane",
            original_class="point", new_class="prim", method="maximum", delete_original=True)
    g.link(pfr, "geo", pfl, "geo")
    pfs = T("PCG_AttribPromote", title="Plots: their street point to the face", original_name="street",
            original_class="point", new_class="prim", method="first_match", delete_original=True)
    g.link(pfl, "geo", pfs, "geo")
    lots = T("PCG_LotSubdivision", title="Lots: four deep (Lot Subdivision)", alignment="longest_edge",
             iterations=2, rand_seed=5, irregularity=0.3)
    g.link(pfs, "geo", lots, "geo")
    luv = T("PCG_Wrangle", title="Lots: their place on the map (uv)", code=(
        "@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)"))
    g.link(lots, "geo", luv, "geo")
    prev = luv
    for lay_, nm_ in (("town", "tw"), ("rdw", "rw"), ("bed", "bd"), ("sea", "se"), ("C", "hgt"), ("tcore", "tc")):
        n_ = T("PCG_AttribFromMap", title=f"Lots: sample {lay_}", layer=lay_, name=nm_, uv_from="point",
               **{"class": "point"})
        g.link(prev, "geo", n_, "geo")
        g.link(cut, "cop", n_, "cop")
        prev = n_
    ltt = T("PCG_AttribTransfer", title="Lots: which town (the nearest town point)", point_attributes="tid tcx tcz tang",
            prim_attributes="", detail_attributes="", max_sample_count=1, distance_threshold=100000.0)
    g.link(prev, "geo", ltt, "dest")
    g.link(tang, "geo", ltt, "source")
    prev = ltt
    for nm_, meth_, new_ in (("tw", "minimum", "tw_min"), ("rw", "maximum", "rw_max"), ("bd", "maximum", "bd_max"),
                             ("se", "maximum", "se_max"), ("hgt", "minimum", "h_min"), ("hgt", "maximum", "h_max"),
                             ("tc", "average", "tc_avg"), ("tid", "maximum", "ti_max"), ("tcx", "average", "tcx_a"),
                             ("tcz", "average", "tcz_a"), ("tang", "average", "tang_a")):
        n_ = T("PCG_AttribPromote", title=f"Lots: {new_}", original_name=nm_, original_class="point",
               new_class="prim", method=meth_, delete_original=False, change_new_name=True, new_name=new_)
        g.link(prev, "geo", n_, "geo")
        prev = n_
    lyd = T("PCG_Wrangle", title="Lots: yards, pad, town, floors, roof", run_over="prim", code=(
        "@yard = rand(@primnum + 3.3)\n"
        "@pad_h = (@h_min + @h_max) * 0.5 * 2048\n"
        's@name = sprintf("Town_%02d", floor(@ti_max + 0.5).astype(int) + 1)\n'
        "# taller toward the core of the town\n"
        "i@floors = clamp(floor(1.0 + 3.2 * smoothstep(0.6, 1.0, @tc_avg) + 1.0 * rand(@primnum + 9.1)), 1, 5)\n"
        "fl = clamp(floor(1.0 + 3.2 * smoothstep(0.6, 1.0, @tc_avg) + 1.0 * rand(@primnum + 9.1)), 1, 5)\n"
        "# the core: shopfronts on the street, some buildings L-shaped (a cross gable)\n"
        "inner = (@tc_avg > 0.82) & (fl >= 3)\n"
        's@fp = where(inner, "shopfront door shopfront", "")\n'
        "nch = where(inner & (rand(@primnum + 4.4) < 0.5), 0.45, 0.0)\n"
        "@nch = nch\n"
        's@rf = where(fl >= 4, "hip", "gable")\n'
        "# the lot's centre: the buildings' LOD is picked by its distance to the camera\n"
        "@lcx = @P.x\n@lcz = @P.z\n"
        "# the town's middle is a modular city block (CITY_GRID round the town point): no lots there\n"
        "dx = @P.x - @tcx_a\ndz = @P.z - @tcz_a\n"
        "lx = dx * cos(@tang_a) + dz * sin(@tang_a)\nlz = dz * cos(@tang_a) - dx * sin(@tang_a)\n"
        f"@incity = (abs(lx) < {CITY_GRID['size_x'] / 2 + 2:g}) * (abs(lz) < {CITY_GRID['size_z'] / 2 + 2:g}) * 1.0"))
    g.link(prev, "geo", lyd, "geo")
    lkp = T("PCG_Blast", title="Lots to build on: in town, off the road, dry, above the sea, gentle", cls="prim", group=(
        f"(@tw_min < 0.5) | (@rw_max > 0.2) | (@bd_max > 0.05) | (@se_max > 0.01) | "
        f"((@h_max - @h_min) * 2048 > {TOWN_FALL}) | (@h_min * 2048 < 1.5) | (@yard < 0.12) | (@incity > 0.5)"))
    g.link(lyd, "geo", lkp, "geo")
    # where plots of two roads, or of a road and a lane, cross (or a road bends), their lots overlap: of lots whose
    # centres are less than 12.5 m apart only one is kept (a road's before a lane's). A lot is 14 m square, so
    # neighbours in one plot (14 m) and along a straight road (15 m) all stay; at 10 m, lots overlapping by a third
    # stayed and their buildings could touch
    lid = T("PCG_Wrangle", title="Lots: numbered, roads first", run_over="prim",
            code="i@lid = @primnum\n@lpri = 1 - @onlane + 0.5 * rand(@primnum + 0.7)")
    g.link(lkp, "geo", lid, "geo")
    lce = T("PCG_ExtractCentroid", title="Lots: their centres", run_over="primitives", output="points",
            use_transfer=True, transfer_attributes="lid lpri front")
    g.link(lid, "geo", lce, "geo")
    lcf = T("PCG_Wrangle", title="Lots: centres flat (the distance on the map)", code="@P.y = 0 * @P.y")
    g.link(lce, "geo", lcf, "geo")
    lcp = T("PCG_AdaptivePrune", title="Lots: no two centres within 12.5 m", radius=12.5, priority="attribute",
            priority_attribute="lpri", mode="delete")
    g.link(lcf, "geo", lcp, "geo")
    # corner lots: a street beside the lot (12 m out to either side of its front direction) is its second street
    lp1 = T("PCG_Wrangle", title="Corner lots: probe to the right", code=(
        "f = normalize(set(@front.x, 0 * @P.x, @front.z))\n"
        "@sd = set(f.z, 0 * @P.x, 0 - f.x)\n"
        "q = @P + @sd * 12\n@uv = set(q.x / 4100 + 0.5, 0.5 - q.z / 4100, 0)"))
    g.link(lcp, "geo", lp1, "geo")
    ls1 = T("PCG_AttribFromMap", title="Corner lots: a street to the right?", layer="st", name="s1", uv_from="point",
            **{"class": "point"})
    g.link(lp1, "geo", ls1, "geo")
    g.link(cut, "cop", ls1, "cop")
    lp2 = T("PCG_Wrangle", title="Corner lots: probe to the left",
            code="q = @P - @sd * 12\n@uv = set(q.x / 4100 + 0.5, 0.5 - q.z / 4100, 0)")
    g.link(ls1, "geo", lp2, "geo")
    ls2 = T("PCG_AttribFromMap", title="Corner lots: a street to the left?", layer="st", name="s2", uv_from="point",
            **{"class": "point"})
    g.link(lp2, "geo", ls2, "geo")
    g.link(cut, "cop", ls2, "cop")
    lck = T("PCG_Wrangle", title="Lots: the ones to keep, and a corner lot's second street", code=(
        "@keep = 1 + 0 * @P.x\n"
        f"a = (@s1 > {TOWN_CORNER}) * (@s1 >= @s2) * 1.0\n"
        f"b = (@s2 > {TOWN_CORNER}) * (1 - a)\n"
        "@side = @sd * a - @sd * b"))
    g.link(ls2, "geo", lck, "geo")
    lfc = T("PCG_Facet", title="Lots: points of their own (each carries its pad)", unique_points=True)
    g.link(lid, "geo", lfc, "geo")
    lip = T("PCG_AttribPromote", title="Lots: their number to the points", original_name="lid", original_class="prim",
            new_class="point", method="first_match", delete_original=False)
    g.link(lfc, "geo", lip, "geo")
    lk0 = T("PCG_Wrangle", title="Lots: not kept (yet)", code="@keep = 0 * @P.x")
    g.link(lip, "geo", lk0, "geo")
    lk0s = T("PCG_Wrangle", title="Lots: no second street (yet)", code="@side = set(0, 0, 0) + 0 * @P")
    g.link(lk0, "geo", lk0s, "geo")
    lkc = T("PCG_AttribCopy", title="Lots: kept, by number", attribute_class="point", attributes="keep side",
            use_match_attribute=True, match_attribute="lid")
    g.link(lk0s, "geo", lkc, "dest")
    g.link(lck, "geo", lkc, "source")
    lkpp = T("PCG_AttribPromote", title="Lots: kept to the face", original_name="keep", original_class="point",
             new_class="prim", method="maximum", delete_original=True)
    g.link(lkc, "geo", lkpp, "geo")
    lksp = T("PCG_AttribPromote", title="Lots: the second street to the face", original_name="side",
             original_class="point", new_class="prim", method="first_match", delete_original=True)
    g.link(lkpp, "geo", lksp, "geo")
    lkb = T("PCG_Blast", title="Lots: drop the overlapping ones", cls="prim", group="@keep < 0.5")
    g.link(lksp, "geo", lkb, "geo")
    lfc_ = lkb
    lpp = T("PCG_AttribPromote", title="Pad height to the points", original_name="pad_h", original_class="prim",
            new_class="point", method="first_match", delete_original=False)
    g.link(lfc_, "geo", lpp, "geo")
    lph = T("PCG_Wrangle", title="Lots at their pad height", code="@P.y = @pad_h")
    g.link(lpp, "geo", lph, "geo")
    city_ = world_city(g, tang, cut, quick)
    lph = merge_n(T, "Lots + the city blocks' pads", [lph, city_["pads"]])
    prj = T("PCG_COPHFProject", title="Level the pads into the ground (HeightField Project)", mode="blend",
            strength=2048.0, world_size=4100.0, hitmask_layer="pad")
    g.link(cut, "cop", prj, "cop")
    g.link(lph, "geo", prj, "geo")
    pcut = T("PCG_COPBlur", title="Pads: soft edges (for the colour)", sigma_pixels=0.8, border="clamp", layers="pad")
    g.link(prj, "cop", pcut, "cop")
    # the lanes stay on their bed where a lot's pad's soft edge blended over them (the pads keep their middle)
    plb = T("PCG_COPWrangle", title="Lanes over the pads' edges", code=(
        "m = smoothstep(0.2, 0.85, @rdw) * @land\n"
        "ml = smoothstep(0.1, 0.45, @lnw) * (1 - m) * @land * (1 - smoothstep(0.15, 0.5, @pad))\n"
        "@C = lerp(@C, @lnw_lane_h / 2048, ml)"))
    g.link(pcut, "cop", plb, "cop")
    bfp = T("PCG_Wrangle", title="Footprints on their pads (0.2 m into the ground)", code="@P.y = @pad_h - 0.2")
    g.link(lpp, "geo", bfp, "geo")
    common_ = dict(floor_height=3.1, floors_attribute="floors", rand_seed=8, module_width=3.2, footprint_inset=2.0,
                   foundation_depth=3.0, roof="gable", roof_attribute="rf", roof_pitch=32.0, roof_overhang=0.35,
                   yard_wall_height=1.6, yard_wall_thickness=0.3, notch_attribute="nch")
    bld = T("PCG_BuildingGenerator", title="Buildings (Building Generator)",
            facade_pattern="window balcony|window window", front_pattern="window door window",
            front_pattern_attribute="fp", side_front_attribute="side", chimney_chance=0.5, window_width=0.42,
            window_height=0.48, window_sill=0.32, inset=0.12, corner_width=0.35, top_ledge_height=0.22,
            ledge_depth=0.12, floor_overrides="0: height=3.4 pattern=window window|wall window", **common_)
    g.link(bfp, "geo", bld, "geo")
    bms = T("PCG_BuildingGenerator", title="Massing (the same buildings: no openings, ledges or corners)",
            facade_pattern="wall", corners=False, top_ledge=False, floor_overrides="0: height=3.4", **common_)
    g.link(bfp, "geo", bms, "geo")
    bmt = T("PCG_Wrangle", title="Buildings: the material library's materials", run_over="prim",
            code=town_material_code())
    g.link(bld, "geo", bmt, "geo")
    mmt = T("PCG_Wrangle", title="Massing: materials, level 1", run_over="prim",
            code=town_material_code() + "\ni@lod = 1")
    g.link(bms, "geo", mmt, "geo")
    mfu = T("PCG_Fuse", title="Massing: welded (for the reduction)")
    g.link(mmt, "geo", mfu, "geo")
    ml2 = T("PCG_Wrangle", title="Massing: level 2 too (reduced)", run_over="prim", code="i@lod = 2")
    g.link(mfu, "geo", ml2, "geo")
    mcu = merge_n(T, "Massing: levels 1 and 2", [mfu, ml2])
    blod = T("PCG_LODCreate", title="Towns: LOD chains (LOD Create, massing as custom levels)", percents="100 100 35",
             distances=TOWN_LODS, preserve_uvs=True, recalculate_normals=True, cusp_angle=30.0)
    g.link(bmt, "geo", blod, "geo")
    g.link(mcu, "geo", blod, "custom")
    bco = T("PCG_Transform", title="Buildings: origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(blod, "geo", bco, "geo")
    # for the previews, the city blocks as massing beside the towns' LOD chains (at every level)
    blodp = merge_n(T, "Towns + the city blocks' massing (previews)", [blod, city_["mass"]])
    bex = T("PCG_ExportMesh", title="Buildings: one glb, a node per town and level", filename="pcg/world/buildings/Towns",
            format="glb", split_attribute="name", lod_manifest=True, lod_fov=60.0,
            textures=("basecolor = ../../materials/T_{material}_BaseColor.png\n"
                      "normal = ../../materials/T_{material}_Normal_GL.png\n"
                      "orm = ../../materials/T_{material}_ORM.png"), texture_materials="M_*")
    g.link(bco, "geo", bex, "geo")
    # ①d Farmland round the towns (650 m), the fields a Wave Function Collapse patchwork grown from a small drawing
    fci = T("PCG_Circle", title="Farmland extent (650 m)", prim_type="polygon", orientation="zx", radius_x=650.0,
            radius_y=650.0, divisions=32)
    fcp = T("PCG_CopyToPoints", title="Farmland round each town", transform_using_orientations=False)
    g.link(fci, "geo", fcp, "source")
    g.link(towns, "geo", fcp, "points")
    frs = T("PCG_COPRasterizeCurves", title="Farmland", width=1.0, fill=True, plane="xz", mapping="world",
            world_size=4100.0, out_layer="farm")
    g.link(fcp, "geo", frs, "geo")
    g.link(plb, "cop", frs, "cop")
    fbl = T("PCG_COPBlur", title="Farmland: fading out (80 m)", sigma_pixels=20.0, border="clamp", layers="farm")
    g.link(frs, "cop", fbl, "cop")
    fs0 = T("PCG_COPNoise", title="Field sample canvas (24²)", resolution_x=24, resolution_y=24, amplitude=0.0,
            bias=0.0)
    fs1 = T("PCG_COPWrangle", title="Field sample: parcels and margins (one pixel = 32 m)", code=field_sample_code())
    g.link(fs0, "cop", fs1, "cop")
    wfc = T("PCG_COPWFC", title="Fields: WFC over the map (128² cells, tileable)", pattern_size=2, wrap_input=True,
            grid_x=128, grid_y=128, tileable=True, cell_pixels=8, out_layer="field", rand_seed=1)
    g.link(fs1, "cop", wfc, "sample")
    fmg = T("PCG_COPLayerMerge", title="+ the fields", layers="field field_id")
    g.link(fbl, "cop", fmg, "a")
    g.link(wfc, "cop", fmg, "b")
    # the slope at the scale of a mountainside (the height blurred over ~20 m): the steady-state flanks are fluted by
    # first-order gullies a few cells apart, and classing rock / grass / snow by the 4 m slope alone drew them as
    # stripes. The materials read both, mostly this one
    cbw = C("PCG_COPWrangle", title="Height copy for the broad slope", code="@Cb = @C")
    g.link(fmg, "cop", cbw, "cop")
    cbb = C("PCG_COPBlur", title="Broad slope: the height blurred (~20 m)", sigma_pixels=5.0, border="clamp",
            layers="Cb")
    g.link(cbw, "cop", cbb, "cop")
    cbn = C("PCG_COPHeightToNormal", title="Broad slope: its normal", layer="Cb", strength=2048.0,
            world_size=4100.0, out_layer="Nb")
    g.link(cbb, "cop", cbn, "cop")
    nm = C("PCG_COPHeightToNormal", title="Normal (slopes, aligning rocks)", strength=2048.0,
           world_size=4100.0, out_layer="N")
    g.link(cbn, "cop", nm, "cop")
    cu = C("PCG_COPCurvature", title="Curvature (ridges +, hollows -, 1/m)", kind="mean", strength=2048.0,
           world_size=4100.0, out_layer="curv")
    g.link(nm, "cop", cu, "cop")
    bio = C("PCG_COPWrangle", title="Ecology: seven weight layers + scatter densities", code=(
        'hm = @C * 2048\n'
        'tn = normalize(set(@N.x, @N.z, -@N.y))\n'
        '@tn = tn\n'
        '# the up-ness the materials read: mostly the broad slope (Nb), a little of the 4 m one\n'
        '@upb = lerp(@N.z, @Nb.z, 0.7)\n'
        '# (the broad slope is gentler than the 4 m one: the thresholds below match the old shares of rock and soil)\n'
        'steep = 1 - @upb\n'
        'wet = clamp(@flow, 0, 1) * @land\n'
        'hn = clamp(hm / (@C.max() * 2048), 0, 1)\n'
        '@hn = hn\n'
        '# water: the sea (below 0 m), and the trunk rivers (largest catchments) inside their beds\n'
        'sea = 1 - smoothstep(-0.6, 0.3, hm)\n'
        'big = smoothstep(0.003, 0.05, @catchment)\n'
        'riv = max(@bed * smoothstep(0.25, 0.7, big), @lakew)\n'
        'water = clamp(max(sea, riv), 0, 1)\n'
        '# the fields: crops round the towns where the ground is gentle (the margins, field_id 0, stay grass)\n'
        'fieldw = @farm * (1 - @town) * (1 - smoothstep(0.02, 0.06, steep)) * (1 - water) * clamp(@field_id, 0, 1)\n'
        'pad = smoothstep(0.35, 0.9, @pad)\n'
        '# cliffs: above ~55 degrees everywhere; from ~45 degrees on in patches (bare outcrops in the grass)\n'
        'cliff = max(smoothstep(0.23, 0.34, steep), smoothstep(0.13, 0.2, steep)'
        ' * smoothstep(0.5, 0.65, noise(set(@u * 40, @v * 40, 2.2)) + 0.2 * (noise(set(@u * 140, @v * 140, 5.5)) - 0.5)))\n'
        '# sand: the beach (0-4 m above the sea, gentle), dry river beds and gravel bars\n'
        'beach = (1 - smoothstep(2.5, 6.0, hm + 2.0 * (noise(set(@u * 25, @v * 25, 7.1)) - 0.5))) * (1 - smoothstep(0.065, 0.1, steep))\n'
        'sand = clamp(max(beach, @bed * (1 - smoothstep(0.25, 0.7, big))), 0, 1)\n'
        '# scree: what slumped (debris), below the cliffs\n'
        'scree = smoothstep(0.0006, 0.003, @debris) * (1 - cliff)\n'
        '# woodland: valleys and lower slopes where water collects, in clumps; not on cliffs, sand or scree\n'
        'soil = (1 - cliff) * (1 - sand) * (1 - scree) * (1 - smoothstep(0.16, 0.27, steep))\n'
        'cl_ = 0.55 * noise(set(@u * 6, @v * 6, 1.7)) + 0.25 * noise(set(@u * 26, @v * 26, 4.2)) + 0.45 * wet - 0.35 * hn + 0.06\n'
        'clump = smoothstep(0.5, 0.62, cl_)\n'
        '# the same clumps with a wide, soft edge: the band where the forest thins out into the open\n'
        'woodsoft = smoothstep(0.36, 0.72, cl_)\n'
        '# the fields are cleared of woodland (their margins keep it: hedgerows and copses)\n'
        'wood = clamp(soil * clump, 0, 1) * (1 - fieldw)\n'
        '# layer the seven weights: each takes its share of what the ones above left; the road first (fords and\n'
        '# bridges cross the rivers), then water\n'
        'road = clamp(@road, 0, 1)\n'
        '@Road = road\n'
        'rem = 1 - road\n'
        '@Water = rem * water\n'
        'rem = rem * (1 - water)\n'
        '@Sand = rem * sand\n'
        'rem = rem * (1 - sand)\n'
        '@Rock = rem * cliff\n'
        'rem = rem * (1 - cliff)\n'
        '@Sediment = rem * scree\n'
        'rem = rem * (1 - scree)\n'
        '@ForestFloor = rem * wood\n'
        '@Grass = rem * (1 - wood)\n'
        '# the verges are kept clear (the cut and fill corridor)\n'
        '# ... and so are the fields and the building lots\n'
        'clear = (1 - smoothstep(0.05, 0.4, @rdw)) * (1 - 0.85 * @town) * (1 - fieldw) * (1 - pad) * (1 - @lane)\n'
        '# orchards in the ring round each town (gentle, dry ground that is not a field or a lot), planted in rows\n'
        'orch = smoothstep(0.12, 0.3, @tring) * (1 - smoothstep(0.3, 0.6, @town)) * (1 - smoothstep(0.03, 0.08, steep))'
        ' * (1 - water) * (1 - fieldw) * clear\n'
        '@d_orchard = orch\n'
        '# hedgerows along the field margins\n'
        '@d_hedge = @farm * (1 - @town) * (1 - clamp(@field_id, 0, 1)) * (1 - smoothstep(0.02, 0.06, steep))'
        ' * (1 - water) * (1 - orch) * clear\n'
        '# the forest edge is feathered, not a cut: trees thin out over the soft band, broken up by noise; and the\n'
        '# tree line: fewer trees up high (they are also smaller there, see the trees Wrangle)\n'
        'feather = soil * woodsoft * (1 - fieldw) * (1 - water) * smoothstep(0.25, 0.75, noise(set(@u * 90, @v * 90, 8.8)) + 0.5 * woodsoft - 0.25)\n'
        'treeline = 1 - 0.85 * smoothstep(0.3, 0.65, hn)\n'
        '@treeline = treeline\n'
        '@d_tree = (max(@ForestFloor, 0.55 * feather) + 0.03 * @Grass * (1 - smoothstep(0.5, 0.7, hn))) * clear * (1 - orch) * treeline\n'
        'edge_ = wood * (1 - wood) * 4\n'
        '# shrubs in a belt round the woodland (the soft band\'s middle): the edge from forest to meadow\n'
        'belt = woodsoft * (1 - woodsoft) * 4 * soil * (1 - water) * (1 - fieldw)\n'
        '@belt = belt\n'
        '# understory: ferns and low shrubs under the trees, in patches\n'
        '@d_under = @ForestFloor * clear * (1 - orch) * smoothstep(0.3, 0.6, noise(set(@u * 60, @v * 60, 9.4))) * treeline\n'
        '@d_bush = @Grass * (0.3 * edge_ + 0.3 * wet + 0.35 * smoothstep(0.55, 0.8, hn) + 0.6 * @farm * (1 - @town) * (1 - clamp(@field_id, 0, 1))) * smoothstep(0.35, 0.65, noise(set(@u * 23, @v * 23, 5.3))) * clear\n'
        '@d_bush = @d_bush + 0.8 * belt * clear * (1 - orch)\n'
        '@d_rock = (0.5 * @Sediment + 0.25 * @Rock * (1 - 0.6 * @Rock) + 0.1 * @Sand * @bed) * clear\n'
        '@wet = wet\n'
        '# colour (display values, made linear at the end)\n'
        'rv = noise(set(@u * 9, @v * 9, 2.6))\n'
        '# bedding on a tilted plane (as on the 1 m surface), faint: level bands would ring every peak\n'
        'bedd = 0.5 + 0.5 * sin((hm + 820 * @u - 450 * @v) / 7 + 9 * noise(set(@u * 3, @v * 3, 6.1)))\n'
        'rock = lerp(set(0.30, 0.29, 0.26), set(0.52, 0.51, 0.48), rv) * (0.88 + 0.14 * bedd)\n'
        'rock = lerp(rock, rock * set(1.06, 0.98, 0.88), smoothstep(0.55, 0.8, noise(set(@u * 4, hm / 40, 3.3))))\n'
        'rock = rock * (1 - 0.45 * smoothstep(0.3, 0.9, wet))\n'
        '# a colour map out of the erosion masks (as in Project Pegasus): ridges and edges lighter, hollows darker\n'
        'conv = smoothstep(-0.06, 0.06, @curv)\n'
        'rock = rock * (0.78 + 0.4 * conv)\n'
        'screec = set(0.58, 0.55, 0.50) * (0.88 + 0.24 * noise(set(@u * 80, @v * 80, 3.9)))\n'
        'sandc = lerp(set(0.66, 0.60, 0.47), set(0.50, 0.46, 0.38), @bed) * (0.92 + 0.16 * noise(set(@u * 50, @v * 50, 8.1)))\n'
        'sandc = lerp(sandc, sandc * 0.72, 1 - smoothstep(0.0, 1.2, hm))\n'
        '# grass: lush in the valleys, dry yellow-green on sunny ridges, olive heath on the high ground\n'
        'dry = clamp(0.6 * smoothstep(0.4, 0.8, noise(set(@u * 7, @v * 7, 4.4))) + 0.4 * steep * 4 - 0.9 * wet, 0, 1)\n'
        'grass = lerp(set(0.17, 0.29, 0.09), set(0.36, 0.40, 0.17), dry)\n'
        'grass = lerp(grass, set(0.33, 0.36, 0.20), smoothstep(0.55, 0.85, hn + 0.15 * (noise(set(@u * 12, @v * 12, 9.9)) - 0.5)))\n'
        'grass = grass * (0.86 + 0.28 * noise(set(@u * 45, @v * 45, 7.7)))\n'
        '# darker in the gullies (damp soil, shade-loving plants): the drainage pattern reads in the colour too\n'
        'grass = grass * (1 - 0.28 * smoothstep(0.35, 0.9, wet))\n'
        '# spurs dry and pale, hollows damp and dark; fresh sediment (the fans the water laid down) a pale silt-green\n'
        'grass = lerp(grass * set(0.86, 0.92, 0.86), grass * set(1.12, 1.08, 0.9), conv)\n'
        'grass = lerp(grass, set(0.46, 0.45, 0.30), 0.55 * smoothstep(0.003, 0.012, @sediment))\n'
        '# the crops (a little mottled), and trodden ground on the building lots\n'
        'grass = lerp(grass, @field * (0.9 + 0.2 * noise(set(@u * 200, @v * 200, 3.7))), 0.85 * fieldw)\n'
        'grass = lerp(grass, set(0.46, 0.41, 0.33), 0.7 * pad)\n'
        'woodc = set(0.15, 0.21, 0.09) * (0.85 + 0.3 * noise(set(@u * 60, @v * 60, 1.3)))\n'
        'deep = smoothstep(0.0, -14.0, hm)\n'
        'waterc = lerp(set(0.16, 0.36, 0.38), set(0.03, 0.10, 0.17), deep)\n'
        'waterc = lerp(waterc, set(0.10, 0.19, 0.21), riv)\n'
        'roadc = set(0.60, 0.53, 0.41) * (0.9 + 0.2 * noise(set(@u * 300, @v * 300, 6.4)))\n'
        'c = grass * @Grass + woodc * @ForestFloor + screec * @Sediment + rock * @Rock + sandc * @Sand + waterc * @Water + roadc * @Road\n'
        '@albedo = (c * (0.95 + 0.1 * noise(set(@u * 150, @v * 150, 2.2)))) ** 2.2\n'
        '# the grass and rock colours on their own, for the 1 m surface textures\n'
        '@grass_c = grass\n'
        '@fieldw = fieldw\n'
        '@rock_c = rock\n'))
    g.link(cu, "cop", bio, "cop")
    # ③a The fine pass, at 2 m: the finished terrain (towns, roads and rivers cut) upsampled to 2049² and eroded once
    # more -- rills, small gullies, little fans -- with the roads, lanes, lots, river beds, lakes and the sea kept as
    # they are. Its height is the exported one (513² tiles) and the 1 m surface's base; its masks (where water ran,
    # where it dropped material, where slopes slumped, how much it wore away) colour the surface. The 4 m layers the
    # rest of the chain uses get its change (dlt) back, so meshes and instances stand on the same ground
    F2 = Col(g, 2100, 4400, width=W)
    fp0 = F2("PCG_COPWrangle", title="Fine pass: what it must not touch (roads, lots, beds, lakes, sea)", code=(
        "p = max(max(clamp(@road * 2, 0, 1), @lane), max(max(@pad, @bed), max(@lakew, 1 - @land)))\n"
        "@prot = clamp(p, 0, 1)\n"
        "@hardf = clamp(max(@hard, @prot), 0, 1)"))
    g.link(bio, "cop", fp0, "cop")
    fk = F2("PCG_COPLayerEdit", title="Fine pass: the height and the masks", op="keep", spec="C prot hardf")
    g.link(fp0, "cop", fk, "cop")
    fpb = F2("PCG_COPBlur", title="Fine pass: the kept ground's edge softened (6 m, outward)", sigma_pixels=1.5,
             border="clamp", layers="prot")
    g.link(fk, "cop", fpb, "cop")
    fr2 = F2("PCG_COPResize", title="Fine pass: 2049² (2 m)", resolution_x=2049, resolution_y=2049,
             align="corners")
    g.link(fpb, "cop", fr2, "cop")
    # the blur halves the mask on its edge: doubled, the kept ground is whole up to its edge and fades outside it
    fc0 = F2("PCG_COPWrangle", title="Fine pass: the start kept; the kept ground whole to its edge",
             code="@C0 = @C\n@prot = clamp(2 * @prot, 0, 1)")
    g.link(fr2, "cop", fc0, "cop")
    fe2 = F2("PCG_COPHeightfieldErode", title="Erode at 2 m: rills, small gullies, little fans", strength=2048.0,
             world_size=4100.0, iterations=60, rain=0.03, capacity=6.0, erode_rate=0.25, deposit_rate=0.2,
             talus_angle=48.0, thermal_rate=0.08, bed_change_limit=0.03, hardness_layer="hardf", flow_layer="flowf",
             sediment_layer="sedf", debris_layer="debf", water_layer="waterf")
    g.link(fc0, "cop", fe2, "cop")
    fin = F2("PCG_COPWrangle", title="Fine pass: the kept ground back; the change and the wear (m)", code=(
        "@C = lerp(@C, @C0, @prot)\n"
        "@dlt = @C - @C0\n"
        "@wear = clamp(0 - @dlt, 0, 1) * 2048\n"
        "@sedf = @sedf * (1 - @prot)\n"
        "@debf = @debf * (1 - @prot)\n"
        "@flowf = @flowf * (1 - @prot)"))
    g.link(fe2, "cop", fin, "cop")
    fdn = F2("PCG_COPLayerEdit", title="Fine pass: its change alone", op="keep", spec="dlt")
    g.link(fin, "cop", fdn, "cop")
    fd4 = F2("PCG_COPResize", title="Fine pass: the change at 4 m", resolution_x=1025, resolution_y=1025,
             align="corners")
    g.link(fdn, "cop", fd4, "cop")
    bm2 = F2("PCG_COPLayerMerge", title="The 4 m set + the fine pass's change", layers="dlt", overwrite=True)
    g.link(bio, "cop", bm2, "a")
    g.link(fd4, "cop", bm2, "b")
    bio2 = F2("PCG_COPWrangle", title="The 4 m height with the fine pass's change", code="@C = @C + @dlt")
    g.link(bm2, "cop", bio2, "cop")

    # ③b The 1 m surface textures: the ecology upsampled to 4096², sharpened and detailed (outcrops with strata,
    # joints and streaks; rills; mottled grass, gravel, wet sand), a detail height -> normal map. The preview reads them
    # by material ('@{material}_albedo' etc.) and they are written as 4 × 4 tiles for the engine
    S = Col(g, 3100, width=W)
    sk = S("PCG_COPLayerEdit", title="Keep what the surface needs", op="keep",
           spec="C N upb Grass ForestFloor Sediment Rock Sand Water wet bed grass_c rock_c fieldw")
    g.link(bio2, "cop", sk, "cop")
    # the height alone goes to 4096² first: the erosion filter's working memory then sits next to one layer, not all
    # of them; the rest join after it (Layer Merge resamples them to the 4096² image, bilinear like Resize)
    sh_ = S("PCG_COPLayerEdit", title="Height only (the fine pass's, 2 m)", op="keep", spec="C")
    g.link(fin, "cop", sh_, "cop")
    su = S("PCG_COPResize", title=f"Upsample to {SR}² ({4096 // SR} m texels)", resolution_x=SR, resolution_y=SR)
    g.link(sh_, "cop", su, "cop")
    se = S("PCG_COPErosion", title="Rills at 1 m (erosion filter, to Ce)", strength=2048.0, world_size=4100.0,
           amplitude=1.2, wavelength=10.0, octaves=3, steepness=3.0, out_layer="Ce", mask_layer="")
    g.link(su, "cop", se, "cop")
    sw = S("PCG_COPNoise", title="Joints / stones (Worley cell edges, ~7 m)", resolution_x=SR, resolution_y=SR,
           noise_type="worley_f2f1", fractal="standard", frequency=600.0, octaves=1, layer="cr", rand_seed=5)
    sm = S("PCG_COPLayerMerge", title="+ joints", layers="cr")
    g.link(se, "cop", sm, "a")
    g.link(sw, "cop", sm, "b")
    sl = S("PCG_COPLayerMerge", title="+ the ecology layers (resampled to 4096²)",
           layers="N upb Grass ForestFloor Sediment Rock Sand Water wet bed grass_c rock_c fieldw", overwrite=False)
    g.link(sm, "cop", sl, "a")
    g.link(sk, "cop", sl, "b")
    sr = S("PCG_COPRasterizeCurves", title="Roads at 1 m (6 m wide)", width=6.0, plane="xz", mapping="world",
           world_size=4100.0, out_layer="rd")
    g.link(rn, "geo", sr, "geo")
    g.link(sl, "cop", sr, "cop")
    srl = S("PCG_COPRasterizeCurves", title="Lanes at 1 m (4 m)", width=4.0, plane="xz",
            mapping="world", world_size=4100.0, out_layer="rdl")
    g.link(lanes, "geo", srl, "geo")
    g.link(sr, "cop", srl, "cop")
    sqs = S("PCG_Merge", title="Streets and squares")
    g.link(rcs, "geo", sqs, "geo1")
    g.link(sqp, "geo", sqs, "geo2")
    srs = S("PCG_COPRasterizeCurves", title="Streets (8 m) and squares at 1 m", width=8.0, fill=True, plane="xz",
            mapping="world", world_size=4100.0, out_layer="rds")
    g.link(sqs, "geo", srs, "geo")
    g.link(srl, "cop", srs, "cop")
    srm = S("PCG_COPWrangle", title="Lanes, streets and squares join the road surface; the class in one layer",
            code="@rd = max(max(@rd, 0.85 * @rdl), @rds)\n# streets positive, lanes negative\n@rdk = @rds - @rdl * (1 - @rds)")
    g.link(srs, "cop", srm, "cop")
    srd = S("PCG_COPLayerEdit", title="Road classes: drop the separate layers (4096² each)", op="delete",
            spec="rds rdl")
    g.link(srm, "cop", srd, "cop")
    sv = S("PCG_COPRasterizeCurves", title="Verges (11 m)", width=11.0, plane="xz", mapping="world",
           world_size=4100.0, out_layer="rdv")
    g.link(rn, "geo", sv, "geo")
    g.link(srd, "cop", sv, "cop")
    # wheel ruts 1.1 m either side of the centre (the road's road_t gives the side), a grassy crown between them
    rul = S("PCG_Wrangle", title="Rut: left", code="@P = @P + 1.1 * set(0 - @road_t.z, 0 * @road_t.x, @road_t.x)")
    g.link(rn, "geo", rul, "geo")
    rur = S("PCG_Wrangle", title="Rut: right", code="@P = @P - 1.1 * set(0 - @road_t.z, 0 * @road_t.x, @road_t.x)")
    g.link(rn, "geo", rur, "geo")
    rum = S("PCG_Merge", title="Both ruts")
    g.link(rul, "geo", rum, "geo1")
    g.link(rur, "geo", rum, "geo2")
    sru = S("PCG_COPRasterizeCurves", title="Ruts (1 m)", width=1.0, plane="xz", mapping="world",
            world_size=4100.0, out_layer="ruts")
    g.link(rum, "geo", sru, "geo")
    g.link(sv, "cop", sru, "cop")
    scw = S("PCG_COPRasterizeCurves", title="Crown (1.2 m)", width=1.2, plane="xz", mapping="world",
            world_size=4100.0, out_layer="crown")
    g.link(rn, "geo", scw, "geo")
    g.link(sru, "cop", scw, "cop")
    sf = S("PCG_COPWrangle", title="Surface: albedo, roughness, detail height", rows_per_pass=32, code=(
        '# the 1 m surface: crisp material edges, rock strata and joints, rills, mottled grass; a detail height for the normal map\n'
        'x = @u * 4100\n'
        'y = @v * 4100\n'
        'hm = @Ce * 2048\n'
        "# the erosion filter's rills and spurs (metres): what it cut or left above the 4 m surface\n"
        'ero = (@Ce - @C) * 2048\n'
        'n4 = noise(set(x / 4, y / 4, 1.3))\n'
        'n15 = noise(set(x / 15, y / 15, 2.9))\n'
        'n50 = noise(set(x / 50, y / 50, 4.1))\n'
        '# joint cracks (cell edges of a Worley pattern), only in patches\n'
        'crk = (1 - smoothstep(0.0, 0.12, (@cr + 1) * 0.5)) * smoothstep(0.45, 0.6, n15)\n'
        '# streaks and ribs down the faces: noise stretched along six fixed directions, each pixel taking the ones nearest\n'
        '# its downhill direction (a per-pixel frame degenerates round a cone-shaped peak: the streaks became rings)\n'
        'th = atan2(@N.y, @N.x)\n'
        'st = 0 * x\n'
        'rib = 0 * x\n'
        'ws = 0 * x + 1e-6\n'
        'for k, a in enumerate((0.0, 0.5236, 1.0472, 1.5708, 2.0944, 2.618)):\n'
        '    w = pow(clamp(1 - abs(sin(th - a)) / 0.5, 0, 1), 2)\n'
        '    sg = x * cos(a) + y * sin(a)\n'
        '    sc = y * cos(a) - x * sin(a)\n'
        '    st = st + w * noise(set(sc / 4, sg / 14, 5.5 + k))\n'
        '    rib = rib + w * (1 - abs(2 * noise(set(sc / 9, sg / 28, 7.3 + k)) - 1))\n'
        '    ws = ws + w\n'
        'st = st / ws\n'
        'rib = rib / ws\n'
        '# crisp outcrops: the rock weight pushed past a ragged threshold; spurs (ero > 0) shed their soil first\n'
        'land = 1 - @Water\n'
        'rk = smoothstep(0.42, 0.58, @Rock + 0.55 * (n15 - 0.5) + 0.3 * (n4 - 0.5) + 0.06 * ero) * land\n'
        '# the fine pass (2 m), as Gaea colours by its erosion masks: rock bared where the water wore the slope down,\n'
        '# scree where slopes slumped, gravel and silt where the water dropped material, damper grass along its flow\n'
        'wearm = smoothstep(0.3, 1.5, @wear) * smoothstep(0.12, 0.3, 1 - @upb)\n'
        'depm = smoothstep(0.15, 1.2, @sedf * 2048) * (1 - smoothstep(0.25, 0.45, 1 - @upb))\n'
        'debm = smoothstep(0.1, 0.8, @debf * 2048)\n'
        'rk = max(rk, 0.85 * wearm * land * (1 - @Water))\n'
        'k = where(land - @Rock > 1e-4, (land - rk) / max(land - @Rock, 1e-4), 0 * rk)\n'
        'sd = @Sand * k\n'
        'sc = @Sediment * k\n'
        'ff = @ForestFloor * k\n'
        'gr = @Grass * k\n'
        'dm_ = clamp(0.6 * depm + 0.8 * debm, 0, 1) * (1 - rk)\n'
        'sc = sc + (gr + ff) * dm_\n'
        'gr = gr * (1 - dm_)\n'
        'ff = ff * (1 - dm_)\n'

        '# rock: beds of two thicknesses (5 m and 13 m, warped, terraced where the faces are hard), joint cracks, rough;\n'
        '# colour banded by bed, lichen on the tops, dark streaks down the faces\n'
        '# the beds lie on a tilted plane (dipping about 13 degrees), not on the contours: level beds drew rings round every\n'
        '# peak like the grain of a sawn log\n'
        'bedz = hm + 0.2 * x - 0.11 * y\n'
        'sp = (bedz + 18 * (n50 - 0.5) + 5 * (n15 - 0.5)) / 5\n'
        'band = sp - floor(sp)\n'
        'sp2 = (bedz + 30 * (n50 - 0.5)) / 13 + 0.37\n'
        'band2 = sp2 - floor(sp2)\n'
        'hard = smoothstep(0.35, 0.65, noise(set(x / 140, y / 140, hm / 60)))\n'
        'terr = (5 * (smoothstep(0.1, 0.9, band) - band) * (0.3 + 0.7 * hard) + 9 * (smoothstep(0.2, 0.8, band2) - band2) * (1 - 0.6 * hard)) * 0.6\n'
        '# (the terraces stay in the colour only: in the relief they crossed the rills in zigzags on every face)\n'
        '# rock in four layers, as a terrain material is built: cliff faces (the steepest: cool and dark, with couloirs),\n'
        '# slabs (less steep: warm and lighter), moss on the flatter rock and the ledge tops, and stains hanging under the\n'
        '# ledges. One layer with streaks everywhere read as brushed metal\n'
        'slope = 1 - @upb\n'
        'cliffw = smoothstep(0.21, 0.43, slope + 0.12 * (n15 - 0.5))\n'
        '# couloirs in patches, not on every face\n'
        'patch = smoothstep(0.38, 0.62, n50 + 0.4 * (noise(set(x / 30, y / 30, 2.2)) - 0.5))\n'
        '# ledges: each 9 m bed crops out as a ledge over stretches of some 40-120 m (a noise of its own per bed), so the\n'
        '# beds break the faces up without ringing the peak\n'
        'bz = (bedz + 6 * (n50 - 0.5) + 2 * (n15 - 0.5)) / 9\n'
        'lb = bz - floor(bz)\n'
        'lat = smoothstep(0.5, 0.62, noise(set(x / 70, y / 70, floor(bz) * 2.3))) * (0.3 + 0.7 * hard)\n'
        'shelf = lb - smoothstep(0.84, 0.98, lb)\n'
        'lip = lat * smoothstep(0.86, 0.97, lb)\n'
        'under = lat * smoothstep(0.35, 0.75, lb) * (1 - smoothstep(0.8, 0.88, lb))\n'
        '# crags: angular blocks, each a Worley cell with a facet plane of its own, dark joints between them, at 8 m and\n'
        '# 2.7 m -- the sharp-edged relief that keeps a face crisp from afar (smooth noise there reads as clay)\n'
        'cq = set(x / 8 + 0.6 * (n15 - 0.5), y / 8 + 0.6 * (n4 - 0.5))\n'
        'cw = worley(cq)\n'
        'cdv = worley_dir(cq)\n'
        'ca = rand(cw.z * 13.1) * 2 * PI\n'
        'facet = (cdv.x * cos(ca) + cdv.y * sin(ca)) * (0.25 + 0.3 * rand(cw.z * 7.7))\n'
        'joint = 1 - smoothstep(0.0, 0.07, cw.y - cw.x)\n'
        'cq2 = set(x / 2.7 + 0.4 * (n4 - 0.5), y / 2.7)\n'
        'cw2 = worley(cq2)\n'
        'cdv2 = worley_dir(cq2)\n'
        'ca2 = rand(cw2.z * 5.3) * 2 * PI\n'
        'facet2 = (cdv2.x * cos(ca2) + cdv2.y * sin(ca2)) * 0.3\n'
        'joint2 = 1 - smoothstep(0.0, 0.08, cw2.y - cw2.x)\n'
        'cragw = (0.45 + 0.55 * hard) * (0.5 + 0.5 * cliffw)\n'
        'crag = (4.5 * facet + 2.0 * facet2 - 0.5 * joint - 0.2 * joint2) * cragw\n'
        'dr = (0 * terr - 0.8 * crk + 0.3 * (n4 - 0.5) + 0.6 * (n15 - 0.5) + crag\n'
        '      + (2.2 * rib * rib * patch + 0.5 * (st - 0.5)) * (0.35 + 0.65 * cliffw) + 3.5 * lat * shelf)\n'
        'bedc = 0.94 + 0.12 * noise(set(floor(sp) * 1.7, x / 300, 6.6))\n'
        'base = @rock_c * bedc * (0.9 + 0.2 * n4) * (1 - 0.3 * crk)\n'
        '# large zones of warmer and cooler rock (100-300 m)\n'
        'zone = noise(set(x / 260, y / 260, 3.9))\n'
        'base = lerp(base * set(0.93, 0.95, 1.02), base * set(1.08, 1.02, 0.9), smoothstep(0.35, 0.65, zone))\n'
        'base = base * (0.84 + 0.32 * rand(cw.z * 3.3)) * (0.93 + 0.14 * rand(cw2.z * 2.1)) * (1 - 0.35 * joint * cragw)\n'
        'cliffc = base * set(0.8, 0.82, 0.86) * (0.78 + 0.44 * rib * patch)\n'
        'slabc = base * set(1.12, 1.06, 0.96) * (0.9 + 0.2 * n15)\n'
        'rock = lerp(slabc, cliffc, cliffw)\n'
        '# stains under the ledges, streaked down the face; the lips light\n'
        'rock = lerp(rock, rock * set(0.62, 0.6, 0.58), 0.4 * under * smoothstep(0.4, 0.65, st))\n'
        'rock = rock * (1 + 0.18 * lip)\n'
        '# moss and lichen on the flatter rock and the ledge tops, in patches\n'
        'moss = clamp(smoothstep(0.86, 0.92, @upb + 0.1 * (n15 - 0.5)) + 0.8 * lip, 0, 1) * smoothstep(0.4, 0.6, n4 + 0.3 * (n50 - 0.5))\n'
        'rock = lerp(rock, lerp(base, set(0.30, 0.36, 0.20), 0.7), 0.75 * moss)\n'
        'lich = smoothstep(0.62, 0.72, n4 + 0.4 * (n15 - 0.5)) * (1 - cliffw)\n'
        'rock = lerp(rock, set(0.62, 0.62, 0.52), 0.35 * lich)\n'
        'varn = under\n'
        '# grass: mottled at 4 / 15 / 50 m, greener and darker in the rills, dry on the spurs, bare soil where the rill walls are steep\n'
        'g = @grass_c * (0.72 + 0.4 * n15 + 0.2 * n4)\n'
        'g = lerp(g, g * set(0.78, 0.9, 0.78), 0.5 * smoothstep(0.55, 0.95, @flowf))\n'

        '# patches of a cooler, darker green (fern, scrub) and of a warmer one, at 50 m\n'
        'g = lerp(g, g * set(0.75, 0.92, 0.85), smoothstep(0.55, 0.7, n50))\n'
        'g = lerp(g, g * set(1.1, 1.0, 0.8), smoothstep(0.55, 0.7, 1 - n50) * 0.6)\n'
        'g = lerp(g, g * set(1.06, 1.04, 0.9), smoothstep(0.5, 2.0, ero) * 0.3)\n'
        'g = lerp(g, g * set(0.82, 0.92, 0.8), smoothstep(-0.5, -2.0, ero) * 0.4)\n'
        'soilc = set(0.42, 0.35, 0.26) * (0.85 + 0.3 * n4)\n'
        'bare = smoothstep(0.62, 0.75, n15 + 0.35 * smoothstep(0.07, 0.16, 1 - @upb) + 0.12 * ero) * (1 - @wet)\n'
        'g = lerp(g, soilc, 0.85 * bare)\n'
        'dg = 0.25 * (n4 - 0.5) + 0.15 * (n15 - 0.5)\n'
        '# forest floor, scree (stones and gaps), sand (wet at the waterline), water\n'
        'wood = set(0.14, 0.17, 0.08) * (0.75 + 0.5 * n4)\n'
        'stn = (@cr + 1) * 0.5\n'
        'scr = set(0.56, 0.53, 0.48) * (0.7 + 0.45 * smoothstep(0.0, 0.25, stn)) * (0.85 + 0.3 * n15)\n'
        'dsc = 0.35 * smoothstep(0.0, 0.3, stn)\n'
        'sand = lerp(set(0.68, 0.62, 0.49), set(0.40, 0.37, 0.31), @bed) * (0.92 + 0.12 * n4 + 0.08 * n15)\n'
        'sand = lerp(sand, sand * 0.68, 1 - smoothstep(0.0, 1.5, hm))\n'
        'deep = smoothstep(0.0, -14.0, hm)\n'
        'wat = lerp(set(0.16, 0.36, 0.38), set(0.03, 0.10, 0.17), deep)\n'
        'c = rock * rk + g * gr + wood * ff + scr * sc + sand * sd + wat * @Water\n'
        '# the detail height (metres) for the normal map: rills strongest on soil, ledges and joints on rock\n'
        'em = 0.2 + 0.4 * smoothstep(0.3, 0.7, n50)\n'
        'dh = (em * ero * (1 - rk) * land + dr * rk + dg * gr + dsc * sc)\n'
        '# the relief of the fine pass between the 4 m mesh vertices (the meshes carry the rest)\n'
        'dh = dh + (@C - @C4) * 2048\n'
        '# rills a little darker than the spurs between them\n'
        'c = c * (1 + 0.04 * clamp(ero, -2, 2) * land)\n'
        '# the roads, drawn at 1 m (the Road weight at 4 m is only a blur here): the other layers fill the rest,\n'
        '# a worn verge, then packed dirt with gravel; flat in the normal map\n'
        'wsum = rk + gr + ff + sc + sd + @Water\n'
        'c = c / max(wsum, 0.05)\n'
        'verge = clamp(@rdv - @rd, 0, 1) * land\n'
        'c = lerp(c, c * set(0.9, 0.86, 0.78) + set(0.05, 0.04, 0.03), 0.6 * verge)\n'
        'roadc = set(0.60, 0.53, 0.41) * (0.82 + 0.22 * n4 + 0.12 * (crk - 0.3)) * (1 - 0.15 * @wet)\n'
        'c = lerp(c, roadc, @rd * land)\n'
        '# the town streets are paved with setts (no ruts, no crown); the lanes are a darker dirt track\n'
        'pave = clamp(@rdk, 0, 1) * land\n'
        'trk = clamp(0 - @rdk, 0, 1) * land\n'
        'c = lerp(c, set(0.40, 0.37, 0.30) * (0.85 + 0.2 * n4) * (1 - 0.15 * @wet), 0.8 * trk)\n'
        'c = lerp(c, set(0.50, 0.49, 0.46) * (0.88 + 0.16 * n4 + 0.1 * (crk - 0.3)), pave)\n'
        'ruts = @ruts * @rd * land * (1 - pave)\n'
        'c = lerp(c, c * set(0.6, 0.56, 0.5), 0.9 * ruts)\n'
        'crown = @crown * @rd * land * (1 - ruts) * (1 - pave)\n'
        'c = lerp(c, set(0.36, 0.40, 0.20) * (0.8 + 0.3 * n4), 0.75 * crown)\n'
        'dh = dh * (1 - @rdv * land) - 0.08 * ruts + 0.03 * crown\n'
        '# the shore: a wet, darker band where the land meets the water, and surf streaks along the sea line\n'
        'wetb = smoothstep(0.02, 0.3, @Water) * (1 - smoothstep(0.55, 0.85, @Water))\n'
        'c = c * (1 - 0.35 * wetb)\n'
        'foam = (1 - smoothstep(0.0, 0.55, abs(hm - 0.1))) * smoothstep(0.45, 0.75, noise(set(x / 3, y / 1.2, 8.8))'
        ' + 0.35 * (noise(set(x / 11, y / 11, 9.9)) - 0.5))\n'
        'c = lerp(c, set(0.86, 0.89, 0.89), 0.75 * foam)\n'
        '@terrain_albedo = clamp(c, 0, 1) ** 2.2\n'
        '@dh = dh\n'
        '@terrain_rough = lerp(lerp(lerp(0.92 - 0.15 * @wet * rk, 0.35, 0.7 * wetb), 0.05, @Water), 0.85, @rd * land)\n'
))
    # the fine pass's masks join only here (resampled to 4096²), so the chain above and the splat branch do not
    # carry five more 4096² layers
    smk = S("PCG_COPLayerEdit", title="The fine pass's masks", op="keep", spec="wear sedf debf flowf")
    g.link(fin, "cop", smk, "cop")
    smm = S("PCG_COPLayerMerge", title="+ the fine pass's masks (resampled to 4096²)",
            layers="wear sedf debf flowf")
    g.link(scw, "cop", smm, "a")
    g.link(smk, "cop", smm, "b")
    # the 4 m height the meshes are built from, so the detail height carries only what the 2 m pass adds between
    # their vertices
    sc4 = S("PCG_COPWrangle", title="The meshes' 4 m height (C4)", code="@C4 = @C")
    g.link(bio2, "cop", sc4, "cop")
    sc4k = S("PCG_COPLayerEdit", title="C4 only", op="keep", spec="C4")
    g.link(sc4, "cop", sc4k, "cop")
    smm4 = S("PCG_COPLayerMerge", title="+ C4 (resampled to 4096²)", layers="C4")
    g.link(smm, "cop", smm4, "a")
    g.link(sc4k, "cop", smm4, "b")
    g.link(smm4, "cop", sf, "cop")
    sn = S("PCG_COPHeightToNormal", title="Detail height -> normal map", layer="dh", strength=1.0,
           world_size=4100.0, out_layer="terrain_nrm")
    g.link(sf, "cop", sn, "cop")
    surf = S("PCG_COPLayerEdit", title="The texture set", op="keep",
             spec="terrain_albedo terrain_nrm terrain_rough")
    g.link(sn, "cop", surf, "cop")
    # (made here, next to the surface it crops: the 40-channel 4096² surface can go once the texture set, this
    # crop and the splat's colour have read it, before the splat weights)
    # preview grass for the road camera (an engine draws grass itself, from the grass weight): a 280 m window of the
    # 1 m surface around the camera, one tuft per sample of a density that is the grass weight (and a little on the
    # forest floor), 40 per m² at the camera falling as 1 / distance² to 2 per m² (far tufts are under a pixel; the
    # textures carry the grass there) and to none at 140 m
    gt = 4100.0 / SR
    gcj = round((CAM3[0] + 2050.0) / gt - 0.5)
    gci = round((2050.0 - CAM3[2]) / gt - 0.5)
    GN = 280 * SR // 4096
    gcr = S("PCG_COPCrop", title="Grass: the 280 m around the road camera", x=gcj - GN // 2, y=gci - GN // 2,
            resolution_x=GN, resolution_y=GN, border="clamp", mode="discard_reframe")
    g.link(sn, "cop", gcr, "cop")
    gcd = S("PCG_COPWrangle", title="Ground cover density (in the road camera's view)", code=(
        f"ox = (@u - 0.5) * {GN * gt:.1f}\n"
        f"oz = (0.5 - @v) * {GN * gt:.1f}\n"
        "r = length(set(ox, oz, 0 * ox))\n"
        "# the camera's view (106 degrees across, its 85 and a margin) and a few metres round its feet\n"
        f"cs = (ox * {GC_FWD[0]:.4f} + oz * {GC_FWD[1]:.4f}) / max(r, 1e-3)\n"
        "sec = where((cs > 0.6) | (r < 4), 1.0, 0.0)\n"
        "# grass on the grass weight (a little on the forest floor), none on the roads and the water; pebbles\n"
        "# and grit on the road verges\n"
        "g = clamp(1.3 * (@Grass + 0.35 * @ForestFloor) * (1 - clamp(2.5 * @rd, 0, 1)) * (1 - @Water), 0, 1)\n"
        "pv = 0.25 * smoothstep(0.02, 0.15, @rd) * (1 - smoothstep(0.3, 0.5, @rd)) * where(r < 30, 1.0, 0.0)\n"
        "# clumps per m² (Layer To Points reads it per area)\n"
        f"@gd = {GC_PEAK} * max(g, pv) * sec * {GC_DENS}\n"
        "# on the close-range ground: the meshes' 4 m height with the detail relief\n"
        "@Cdh = @C4 + @dh / 2048"))
    g.link(gcr, "cop", gcd, "cop")
    # close-range terrain for the previews: a 2 m mesh over the road view (the valley, the town, the main peak),
    # displaced by the 1 m surface's detail height -- crags, ribs, ledges and rills as real relief that casts
    # shadows and breaks the silhouettes, where the 4 m full-map mesh is a smooth, soft surface. Its border lies on
    # the full map's 4 m grid and the detail fades out toward it, so the two meet without a crack
    x0_, x1_, z0_, z1_ = DETAIL_WINDOW
    dgr = S("PCG_Grid", title="Close range: 2 m grid over the road view", size_x=x1_ - x0_, size_z=z1_ - z0_,
            cols=int((x1_ - x0_) / 2) + 1, rows=int((z1_ - z0_) / 2) + 1, center_x=(x0_ + x1_) / 2,
            center_z=(z0_ + z1_) / 2)
    duv = S("PCG_Wrangle", title="Close range: the full map's uv", code=(
        "@uv = set((@P.x + 2050) / 4100, (2050 - @P.z) / 4100)"))
    g.link(dgr, "geo", duv, "geo")
    dfm = duv
    # (the height from the 4 m map itself, bilinear: along the border that is exactly the full-map mesh's edges)
    for src_, lay_, nm_ in ((bio2, "C", "hC"), (sn, "dh", "hd"), (sn, "terrain_albedo", "Cd")):
        a_ = S("PCG_AttribFromMap", title=f"Close range: {nm_} from the surface", layer=lay_, name=nm_,
               filter="bilinear", border="clamp")
        g.link(dfm, "geo", a_, "geo")
        g.link(src_, "cop", a_, "cop")
        dfm = a_
    dpw = S("PCG_Wrangle", title="Close range: height + detail, faded to the border", code=(
        f"d = min(min(@P.x - ({x0_}), {x1_} - @P.x), min(@P.z - ({z0_}), {z1_} - @P.z))\n"
        "fade = smoothstep(4, 40, d)\n"
        "@P.y = max(@hC * 2048 + @hd * fade, -0.3)\n"
        "@Cd = pow(clamp(@Cd, 0, 1), 1 / 2.2)"))
    g.link(dfm, "geo", dpw, "geo")
    dnm = S("PCG_Normal", title="Close range: smooth normals", add_to="point")
    g.link(dpw, "geo", dnm, "geo")
    dmt = S("PCG_Wrangle", title="Close range: material terrain", run_over="prim", code='s@material = "terrain"')
    g.link(dnm, "geo", dmt, "geo")
    # the splat maps at 2 m (2048²; an engine's landscape weightmaps are 1-2 m) and the macro map: the 1 m colour
    # over the mean colour of the layers under it -- the layers bring the texture, the macro keeps the painted
    # variation (wet hollows, bleached spurs, stains, ruts); 1 where no layer lies
    spk = S("PCG_COPLayerEdit", title="Splat: the colour", op="keep", spec="terrain_albedo")
    g.link(sn, "cop", spk, "cop")
    spr = S("PCG_COPResize", title="Splat: colour at 2 m (2048²)", resolution_x=2048, resolution_y=2048)
    g.link(spk, "cop", spr, "cop")
    # the weights are worked out at 2 m from the surface's inputs (the same masks as the surface Wrangle): at 1 m
    # twelve more channels in that Wrangle were a gigabyte more at its peak
    swi = S("PCG_COPLayerEdit", title="Splat: the masks' inputs", op="keep",
            spec="C Ce N upb Rock Grass ForestFloor Sediment Sand Water wet bed rd rdv fieldw")
    g.link(scw, "cop", swi, "cop")
    swr = S("PCG_COPResize", title="Splat: inputs at 2 m", resolution_x=2048, resolution_y=2048)
    g.link(swi, "cop", swr, "cop")
    # the road classes drawn again at 2 m (cheaper than carrying the 1 m ones through the 4096² Layer Edit)
    sws = S("PCG_COPRasterizeCurves", title="Splat: streets (8 m) and squares at 2 m", width=4.0, fill=True,
            plane="xz", mapping="world", world_size=4100.0, out_layer="rds")
    g.link(sqs, "geo", sws, "geo")
    g.link(swr, "cop", sws, "cop")
    swl = S("PCG_COPRasterizeCurves", title="Splat: lanes (4 m) at 2 m", width=2.0, plane="xz", mapping="world",
            world_size=4100.0, out_layer="rdl")
    g.link(lanes, "geo", swl, "geo")
    g.link(sws, "cop", swl, "cop")
    swfm = S("PCG_COPLayerMerge", title="Splat: + the fine pass's masks", layers="wear sedf debf")
    g.link(swl, "cop", swfm, "a")
    g.link(smk, "cop", swfm, "b")
    sww = S("PCG_COPWrangle", title="Splat weights: fifteen layers", code=SPLAT_CODE, rows_per_pass=128)
    g.link(swfm, "cop", sww, "cop")
    swm = S("PCG_COPLayerMerge", title="+ the weights", layers="terrain_w0 terrain_w1 terrain_w2 terrain_w3")
    g.link(spr, "cop", swm, "a")
    g.link(sww, "cop", swm, "b")
    spm = S("PCG_COPWrangle", title="Macro map", code=_macro_code(), rows_per_pass=256)
    g.link(swm, "cop", spm, "cop")
    splat = S("PCG_COPLayerEdit", title="The splat set", op="keep",
              spec="terrain_w0 terrain_w1 terrain_w2 terrain_w3 terrain_macro")
    g.link(spm, "cop", splat, "cop")
    tb = S("PCG_COPWriteFile", title="BaseColor: 4×4 tiles of 1024² (sRGB)",
           filename="pcg/world/texture/T_Terrain_BaseColor_x{tx}_y{ty}", channels="terrain_albedo",
           format="png", bit_depth="8", encode="srgb", tiles_x=4, tiles_y=4)
    g.link(surf, "cop", tb, "cop")
    tn = S("PCG_COPWriteFile", title="Normal (OpenGL): 4×4 tiles of 1024²",
           filename="pcg/world/texture/T_Terrain_Normal_GL_x{tx}_y{ty}", channels="terrain_nrm",
           format="png", bit_depth="8", remap="signed", tiles_x=4, tiles_y=4)
    g.link(surf, "cop", tn, "cop")
    # splat maps (four RGBA, four layers each, in LAYERS order: the fourth holds Crops alone) and the macro map,
    # 4 x 4 tiles like the colour
    for k_ in range((len(LAYERS) + 3) // 4):
        wsp = S("PCG_COPWriteFile", title=f"Splat map {k_} (RGBA: {', '.join(n for n, _ in LAYERS[4 * k_:4 * k_ + 4])})",
                filename=f"pcg/world/texture/T_Terrain_Splat{k_}_x{{tx}}_y{{ty}}", channels=f"terrain_w{k_}",
                format="png", bit_depth="8", tiles_x=4, tiles_y=4)
        g.link(splat, "cop", wsp, "cop")
    wmc = S("PCG_COPWriteFile", title="Macro map (colour multiplier, 0.5 = 1x)",
            filename="pcg/world/texture/T_Terrain_Macro_x{tx}_y{ty}", channels="terrain_macro", format="png",
            bit_depth="8", remap="range", in_min=0.0, in_max=2.0, tiles_x=4, tiles_y=4)
    g.link(splat, "cop", wmc, "cop")
    # the layer library: fifteen tileable materials (1024², one tile = layerN_size metres), as an engine's landscape
    # material samples them under the splat maps: colour (linear; written sRGB), height (its normal map; 0..1 for
    # blending by height), roughness
    dc0 = S("PCG_COPNoise", title=f"Layer canvas ({LAYER_RES}², one tile)", resolution_x=LAYER_RES, resolution_y=LAYER_RES,
            amplitude=0.0, bias=0.0)
    prev = dc0
    for ln_, node_, kw_ in GRUNGE:                      # wear maps for the library (dropped again by The layer library)
        gn_ = S(node_, title=f"Wear: {ln_[3:]}", out_layer=ln_, **kw_)
        g.link(prev, "cop", gn_, "cop")
        prev = gn_
    dcw = S("PCG_COPWrangle", title="Terrain layers: fifteen materials", code=layer_library_code())
    g.link(prev, "cop", dcw, "cop")
    prev = dcw
    for n_, size_ in LAYERS:
        hn_ = S("PCG_COPHeightToNormal", title=f"Layer normal: {n_}", layer=f"layh_{n_}", strength=1.0,
                world_size=size_, tile=True, out_layer=f"layn_{n_}")
        g.link(prev, "cop", hn_, "cop")
        prev = hn_
    dset = S("PCG_COPLayerEdit", title="The layer library", op="keep",
             spec=" ".join(f"lay_{n} layn_{n} layr_{n} layb_{n}" for n, _ in LAYERS))
    g.link(prev, "cop", dset, "cop")
    for n_, _ in LAYERS:
        for chn, suf, kw in ((f"lay_{n_}", "Color", dict(encode="srgb")), (f"layn_{n_}", "Normal_GL", dict(remap="signed")),
                             (f"layb_{n_}", "Height", {}), (f"layr_{n_}", "Roughness", {})):
            wl_ = S("PCG_COPWriteFile", title=f"Layer {n_}: {suf}", filename=f"pcg/world/texture/layers/T_Layer_{n_}_{suf}",
                    channels=chn, format="png", bit_depth="8", **kw)
            g.link(dset, "cop", wl_, "cop")

    # ③ Distribution
    def scatter(col, title, count, dens, seed, extra=""):
        n = col("PCG_COPLayerToPoints", title=title, mode="scatter", count=count,
                density_layer=dens, height_layer="C", height_scale=2048.0,
                attribs="hn tn wet " + dens + extra, plane="xz", world_size=4100.0, rand_seed=seed)
        g.link(bio, "cop", n, "cop")
        return n
    trees = scatter(D, "Trees: scatter by woodland density", 30000, "d_tree", 1, " tring")
    tw = D("PCG_Wrangle", title="Trees: asset / orientation / size", code=(
        "r = rand(@ptnum + 0.5)\n"
        'pine = np.array(["Tree_Pine_A", "Tree_Pine_B", "Tree_Pine_C"])\n'
        'broad = np.array(["Tree_Broadleaf_A", "Tree_Broadleaf_B"])\n'
        "# pines up high, broadleaf down low, a mixed band in between (by altitude + random); round the towns\n"
        "# broadleaf only\n"
        "high = (@hn.x + 0.12 * (rand(@ptnum + 7.1) - 0.5) > 0.42) & (@tring.x < 0.08)\n"
        "s@name = where(high, pine[(r * 3).astype(int)], broad[(r * 2).astype(int)])\n"
        "a = rand(@ptnum + 1.3) * 2 * PI\n"
        "@N = set(sin(a), 0 * a, cos(a))\n"
        "@up = set(0, 1, 0)\n"
        "# big trees deep in the forest and where water collects, smaller at the edges and up toward the tree line\n"
        "d = clamp(@d_tree.x, 0, 1)\n"
        "@pscale = (0.75 + 0.5 * d + 0.4 * @wet.x) * (1 - 0.5 * smoothstep(0.2, 0.6, @hn.x))"
        " * (0.7 + 0.6 * rand(@ptnum + 2.9))"))
    g.link(trees, "geo", tw, "geo")
    bush = scatter(D, "Bushes: woodland edges, wet ground, heath", 14000, "d_bush", 2)
    bw = D("PCG_Wrangle", title="Bushes", code=(
        'names = np.array(["Bush_A", "Bush_B"])\n'
        "s@name = names[(rand(@ptnum + 0.3) * 2).astype(int)]\n"
        "a = rand(@ptnum + 1.7) * 2 * PI\n"
        "@N = set(sin(a), 0 * a, cos(a))\n"
        "@up = normalize(lerp(set(0, 1, 0), @tn, 0.4))\n"
        "@pscale = 0.9 + 1.2 * rand(@ptnum + 4.1)"))
    g.link(bush, "geo", bw, "geo")
    under = scatter(D, "Understory: ferns and low shrubs under the trees", 12000, "d_under", 7)
    uw = D("PCG_Wrangle", title="Understory", code=(
        'names = np.array(["Fern_A", "Shrub_Low_A"])\n'
        "s@name = names[(rand(@ptnum + 0.7) < 0.35).astype(int)]\n"
        "a = rand(@ptnum + 2.1) * 2 * PI\n"
        "@N = set(sin(a), 0 * a, cos(a))\n"
        "@up = normalize(lerp(set(0, 1, 0), @tn, 0.6))\n"
        "@pscale = 0.7 + 0.6 * rand(@ptnum + 4.9)"))
    g.link(under, "geo", uw, "geo")
    rocks = scatter(E, "Rocks: scree, cliff feet, river beds", 4000, "d_rock", 3)
    rw = E("PCG_Wrangle", title="Rocks (using the 4 from the rock pipeline)", code=(
        "s@name = sprintf(\"SM_Rock_%02d\", (rand(@ptnum + 0.9) * 4).astype(int))\n"
        "# follow the slope (up tilted 70% towards the terrain normal), sunk in a bit\n"
        "@up = normalize(lerp(set(0, 1, 0), @tn, 0.7))\n"
        "a = rand(@ptnum + 3.3) * 2 * PI\n"
        "@N = normalize(cross(@up, set(sin(a), 0 * a, cos(a))))\n"
        "@pscale = 0.8 + 3.0 * pow(rand(@ptnum + 5.5), 2)\n"
        "@P.y -= 0.25 * @pscale"))
    g.link(rocks, "geo", rw, "geo")
    # hedgerows along the field margins, orchards in rows round the towns (every other 4 m cell: 8 m apart)
    hedge = scatter(D, "Hedges: field margins", 60000, "d_hedge", 6)
    hw = D("PCG_Wrangle", title="Hedges", code=(
        's@name = "Hedge_A"\n'
        "a = rand(@ptnum + 2.3) * 2 * PI\n"
        "@N = set(sin(a), 0 * a, cos(a))\n"
        "@up = set(0, 1, 0) + 0 * @N\n"
        "@pscale = 0.8 + 0.5 * rand(@ptnum + 6.6)"))
    g.link(hedge, "geo", hw, "geo")
    orch = D("PCG_COPLayerToPoints", title="Orchards: a tree every 8 m in rows", mode="pixels", mask_layer="d_orchard",
             threshold=0.5, stride=2, height_layer="C", height_scale=2048.0, attribs="d_orchard", plane="xz",
             world_size=4100.0)
    g.link(bio, "cop", orch, "cop")
    ow = D("PCG_Wrangle", title="Orchard trees", code=(
        's@name = "Tree_Fruit_A"\n'
        "a = rand(@ptnum + 8.1) * 2 * PI\n"
        "@N = set(sin(a), 0 * a, cos(a))\n"
        "@up = set(0, 1, 0) + 0 * @N\n"
        "@pscale = 0.85 + 0.3 * rand(@ptnum + 1.9)"))
    g.link(orch, "geo", ow, "geo")
    # road furniture: bridges where a road crosses a river, street lamps in the towns, guard rails where the ground
    # falls away beside a mountain road
    R4 = Col(g, 1680, 9000, width=W)
    rr4 = R4("PCG_Resample", title="Roads: a point every 4 m (with the tangent)", method="max_segment_length",
             length=4.0, create_only_points=True, use_out_attribs=True)
    g.link(rn, "geo", rr4, "geo")
    ru4 = R4("PCG_Wrangle", title="Road points: their place on the map",
             code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)")
    g.link(rr4, "geo", ru4, "geo")
    prev = ru4
    for lay_, nm_ in (("bed", "bd"), ("catchment", "ca"), ("town", "tw")):
        n_ = R4("PCG_AttribFromMap", title=f"Road points: sample {lay_}", layer=lay_, name=nm_, uv_from="point",
                **{"class": "point"})
        g.link(prev, "geo", n_, "geo")
        g.link(cut, "cop", n_, "cop")
        prev = n_
    rsa = prev
    brk = R4("PCG_Blast", title="Bridges: road points over a river", cls="point",
             group="(@bd < 0.4) | (@ca < 0.003)")
    g.link(rsa, "geo", brk, "geo")
    brp = R4("PCG_AdaptivePrune", title="Bridges: one per crossing (40 m apart)", radius=40.0, priority="random",
             rand_seed=2, mode="delete")
    g.link(brk, "geo", brp, "geo")
    # how wide each river is where the road crosses it: a 120 m line of probes along the road (every 4 m) at each
    # crossing; the probes over the bed give the bridge's span and centre, and its piers (every 12 m, on the bed)
    brt = R4("PCG_Wrangle", title="Bridges: numbered, the road's direction", code=(
        "i@bid = @ptnum\n@tdir = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n@N = @tdir\n"
        "@up = set(0, 1, 0) + 0 * @N"))
    g.link(brp, "geo", brt, "geo")
    bpl = R4("PCG_Line", title="Bridge probes: 88 m along the road, every 4 m", dx=0.0, dy=0.0, dz=1.0, length=88.0,
             points=23, origin_x=0.0, origin_y=0.0, origin_z=-44.0)
    bpc = R4("PCG_CopyToPoints", title="Bridge probes at each crossing", target_point_attributes="bid tdir")
    g.link(bpl, "geo", bpc, "source")
    g.link(brt, "geo", bpc, "points")
    bpu = R4("PCG_Wrangle", title="Bridge probes: their place on the map",
             code="@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)")
    g.link(bpc, "geo", bpu, "geo")
    prev = bpu
    for lay_, nm_ in (("bed", "bd"), ("C", "gh")):
        n_ = R4("PCG_AttribFromMap", title=f"Bridge probes: sample {lay_}", layer=lay_, name=nm_, uv_from="point",
                **{"class": "point"})
        g.link(prev, "geo", n_, "geo")
        g.link(cut, "cop", n_, "cop")
        prev = n_
    bpw = R4("PCG_Wrangle", title="Bridge probes: over the bed (the stretch the road crosses)", code=(
        "# 23 probes per crossing, in order along the road: only the stretch of bed nearest the crossing counts\n"
        "# (where the line also reaches a second channel or a bend, its centre would fall between them, on dry land)\n"
        "b = np.asarray(@bd).reshape(-1, 23) > 0.4\n"
        "k = np.arange(23)\n"
        "s = np.argmin(np.where(b, np.abs(k - 11), 99), 1)\n"
        "st = b & ~np.concatenate([np.zeros((len(b), 1), bool), b[:, :-1]], 1)\n"
        "lab = np.cumsum(st, 1) * b\n"
        "run = b & (lab == lab[np.arange(len(b)), s][:, None])\n"
        "@w = run.reshape(-1) * 1.0\n@pw = @P * @w"))
    g.link(prev, "geo", bpw, "geo")
    prev = bpw
    for nm_, meth_ in (("w", "sum"), ("pw", "sum")):
        n_ = R4("PCG_AttribPromote", title=f"Bridge probes: {nm_} per crossing", original_name=nm_,
                original_class="point", new_class="prim", method=meth_, delete_original=False,
                change_new_name=True, new_name="c" + nm_)
        g.link(prev, "geo", n_, "geo")
        prev = n_
    for nm_ in ("cw", "cpw"):
        n_ = R4("PCG_AttribPromote", title=f"Bridge probes: {nm_} back to every probe", original_name=nm_,
                original_class="prim", new_class="point", method="first_match", delete_original=False)
        g.link(prev, "geo", n_, "geo")
        prev = n_
    bpd = R4("PCG_Wrangle", title="Bridge probes: the span, and the banks' height", code=(
        "c = @cpw / max(@cw, 1)\n"
        "d = length(set(@P.x - c.x, 0 * @P.x, @P.z - c.z))\n"
        "span = max(16.0, @cw * 4 + 8)\n"
        "# the deck lies at the higher bank (the ground just beyond the bed), at least at the road\n"
        "@bank = where((@w < 0.5) & (d <= span / 2 + 6), @gh * 2048, @P.y)\n"
        "@inspan = (d <= span / 2 - 2) * 1.0"))
    g.link(prev, "geo", bpd, "geo")
    prev = bpd
    for nm_, meth_, new_ in (("bank", "maximum", "deck"), ("bid", "first_match", "bid"),
                             ("tdir", "first_match", "tdir")):
        n_ = R4("PCG_AttribPromote", title=f"Bridge probes: {new_} per crossing", original_name=nm_,
                original_class="point", new_class="prim", method=meth_, delete_original=False,
                change_new_name=(new_ != nm_), new_name=new_)
        g.link(prev, "geo", n_, "geo")
        prev = n_
    bdk = R4("PCG_AttribPromote", title="Bridge probes: the deck back to every probe", original_name="deck",
             original_class="prim", new_class="point", method="first_match", delete_original=False,
             change_new_name=True, new_name="deckp")
    g.link(prev, "geo", bdk, "geo")
    bce = R4("PCG_ExtractCentroid", title="Bridges: one per crossing", run_over="primitives", output="points",
             use_transfer=True, transfer_attributes="cw cpw deck bid tdir")
    g.link(prev, "geo", bce, "geo")
    brw = R4("PCG_Wrangle", title="Bridges: over the middle of the bed, as long as it is wide (+8 m), at the banks", code=(
        "c = @cpw / max(@cw, 1)\n"
        "@P = set(c.x, max(@deck, @P.y), c.z)\n"
        's@name = "SM_Bridge"\n'
        "@span = max(16.0, @cw * 4 + 8)\n"
        "@N = @tdir\n@up = set(0, 1, 0) + 0 * @N\n@pscale = 1 + 0 * @P.x\n"
        "# the deck proxy is 30 m long: stretched along the road to the span\n"
        "@scale = set(1 + 0 * @P.x, 1 + 0 * @P.x, @span / 30)"))
    g.link(bce, "geo", brw, "geo")
    bpk0 = R4("PCG_Blast", title="Piers: probes over the bed, under the deck", cls="point",
              group="(@w < 0.5) | (@inspan < 0.5)")
    g.link(bdk, "geo", bpk0, "geo")
    bpk = R4("PCG_AdaptivePrune", title="Piers: about 12 m apart", radius=11.0, priority="index", mode="delete")
    g.link(bpk0, "geo", bpk, "geo")
    bpr = R4("PCG_Wrangle", title="Piers: from the bed up to the deck", code=(
        "gy = @gh * 2048\n"
        "dk = max(@deckp, @P.y)\n"
        "hgt = max(dk - gy, 0.5)\n"
        "# its top at the deck always: where the deck lies on the bed the 0.5 m stub sinks into it\n"
        "@P.y = dk - hgt\n"
        's@name = "SM_BridgePier"\n'
        "@N = @tdir\n@up = set(0, 1, 0) + 0 * @N\n@pscale = 1 + 0 * @P.x\n"
        "@scale = set(1 + 0 * @P.x, hgt, 1 + 0 * @P.x)"))
    g.link(bpk, "geo", bpr, "geo")
    # three classes of lamp: tall road lamps on the main roads as they near a town (70 m apart, one side), street
    # lamps on the town streets (28 m, alternating sides), low lane lamps along the lanes (40 m, one side)
    rtr = R4("PCG_AttribFromMap", title="Road points: near a town (the ring)", layer="tring", name="tr",
             uv_from="point", **{"class": "point"})
    g.link(rsa, "geo", rtr, "geo")
    g.link(cut, "cop", rtr, "cop")
    rlk = R4("PCG_Blast", title="Road lamps: main road points near a town", cls="point",
             group="(@tw > 0.45) | (@tr < 0.15) | (@bd > 0.3)")
    g.link(rtr, "geo", rlk, "geo")
    rlp = R4("PCG_AdaptivePrune", title="Road lamps: 70 m apart", radius=70.0, priority="random", rand_seed=6,
             mode="delete")
    g.link(rlk, "geo", rlp, "geo")
    rlw = R4("PCG_Wrangle", title="Road lamps: one side, 6 m out, the arm over the road", code=(
        "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
        "s = set(t.z, 0 * @P.x, 0 - t.x)\n"
        "@P = @P + s * 6\n"
        's@name = "SM_RoadLamp"\n'
        "@N = 0 - s\n@up = set(0, 1, 0) + 0 * s\n@pscale = 1 + 0 * @P.x"))
    g.link(rlp, "geo", rlw, "geo")
    llr = R4("PCG_Resample", title="Lane lamps: lane points every 4 m (with the tangent)",
             method="max_segment_length", length=4.0, create_only_points=True, use_out_attribs=True)
    g.link(lanes, "geo", llr, "geo")
    llp = R4("PCG_AdaptivePrune", title="Lane lamps: 40 m apart", radius=40.0, priority="random", rand_seed=8,
             mode="delete")
    g.link(llr, "geo", llp, "geo")
    llo = R4("PCG_Wrangle", title="Lane lamps: one side, 3.5 m out", code=(
        "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
        "s = set(t.z, 0 * @P.x, 0 - t.x)\n"
        "@P = @P + s * 3.5\n"
        "@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)\n"
        "@N = 0 - s\n@up = set(0, 1, 0) + 0 * s"))
    g.link(llp, "geo", llo, "geo")
    llg = R4("PCG_AttribFromMap", title="Lane lamps: the final ground there", layer="C", name="gl", uv_from="point",
             **{"class": "point"})
    g.link(llo, "geo", llg, "geo")
    g.link(bio, "cop", llg, "cop")
    llw = R4("PCG_Wrangle", title="Lane lamps: on it", code=(
        '@P.y = @gl * 2048\ns@name = "SM_LaneLamp"\n@pscale = 1 + 0 * @P.x'))
    g.link(llg, "geo", llw, "geo")
    lmk = R4("PCG_Blast", title="Lamps: road points in the towns", cls="point", group="@tw < 0.5")
    g.link(rsa, "geo", lmk, "geo")
    lmp = R4("PCG_AdaptivePrune", title="Lamps: 28 m apart", radius=28.0, priority="random", rand_seed=4,
             mode="delete")
    g.link(lmk, "geo", lmp, "geo")
    lmw = R4("PCG_Wrangle", title="Lamps: alternating sides, 6 m out, the arm over the road", code=(
        "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
        "sd = where(@ptnum % 2 == 0, 1.0, -1.0)\n"
        "s = set(t.z, 0 * @P.x, 0 - t.x) * sd\n"
        "@P = @P + s * 6\n"
        's@name = "SM_StreetLamp"\n'
        "@N = 0 - s\n@up = set(0, 1, 0) + 0 * s\n@pscale = 1 + 0 * @P.x"))
    g.link(lmp, "geo", lmw, "geo")
    rails = []
    for side_, nm_ in ((1, "left"), (-1, "right")):
        o12 = R4("PCG_Wrangle", title=f"Rails ({nm_}): the ground 12 m out", code=(
            "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
            f"q = @P + set(t.z, 0 * @P.x, 0 - t.x) * {12 * side_}\n"
            "@uv = set(q.x / 4100 + 0.5, 0.5 - q.z / 4100, 0)"))
        g.link(rsa, "geo", o12, "geo")
        s12 = R4("PCG_AttribFromMap", title=f"Rails ({nm_}): sample it", layer="C", name="g12", uv_from="point",
                 **{"class": "point"})
        g.link(o12, "geo", s12, "geo")
        g.link(cut, "cop", s12, "cop")
        o55 = R4("PCG_Wrangle", title=f"Rails ({nm_}): at the road's edge (5.5 m)", code=(
            "t = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n"
            "@drop = @P.y - @g12 * 2048\n"
            f"@P = @P + set(t.z, 0 * @P.x, 0 - t.x) * {5.5 * side_}\n"
            "@uv = set(@P.x / 4100 + 0.5, 0.5 - @P.z / 4100, 0)"))
        g.link(s12, "geo", o55, "geo")
        s55 = R4("PCG_AttribFromMap", title=f"Rails ({nm_}): the ground there", layer="C", name="g55",
                 uv_from="point", **{"class": "point"})
        g.link(o55, "geo", s55, "geo")
        g.link(cut, "cop", s55, "cop")
        rk_ = R4("PCG_Blast", title=f"Rails ({nm_}): where it falls more than 4 m, outside the towns", cls="point",
                 group="(@drop < 4) | (@tw > 0.3) | (@bd > 0.3)")
        g.link(s55, "geo", rk_, "geo")
        rw_ = R4("PCG_Wrangle", title=f"Rails ({nm_}): along the road, on the ground", code=(
            "@P.y = @g55 * 2048\n"
            's@name = "SM_GuardRail"\n'
            "@N = normalize(set(@tangentu.x, 0 * @P.x, @tangentu.z))\n@up = set(0, 1, 0) + 0 * @N\n"
            "@pscale = 1 + 0 * @P.x"))
        g.link(rk_, "geo", rw_, "geo")
        rails.append(rw_)
    furn = merge_n(R4, "Road furniture", [brw, bpr, lmw, rlw, llw] + rails)
    allp = E("PCG_Merge", title="All instances")
    g.link(tw, "geo", allp, "geo1")
    g.link(merge_n(E, "Bushes and understory", [bw, uw]), "geo", allp, "geo2")
    g.link(rw, "geo", allp, "geo3")
    g.link(hw, "geo", allp, "geo4")
    g.link(ow, "geo", allp, "geo5")
    g.link(furn, "geo", allp, "geo6")
    # only the road furniture carries a scale: the rest get 1 (a merge fills a missing attribute with 0)
    alls = E("PCG_Wrangle", title="Instances: scale 1 where none was given",
             code="@scale = where(length(@scale) < 1e-9, set(1, 1, 1) + 0 * @scale, @scale)")
    g.link(allp, "geo", alls, "geo")
    # standing on the exported (fine pass) ground: each instance moved by the fine pass's change under it (none on the
    # roads, lots and beds it kept)
    alls = merge_n(E, "Instances + the city blocks' kit pieces and street furniture", [alls, city_["inst"], city_["street"]])
    iuv = E("PCG_Wrangle", title="Instances: their place on the map (uv)",
            code="@uv = set((@P.x + 2049) / 4098, (2049 - @P.z) / 4098, 0 * @P.x)")
    g.link(alls, "geo", iuv, "geo")
    idl = E("PCG_AttribFromMap", title="Instances: the fine pass's change under them", layer="dlt", name="dlt",
            uv_from="point", **{"class": "point"})
    g.link(iuv, "geo", idl, "geo")
    g.link(fin, "cop", idl, "cop")
    ihf = E("PCG_AttribFromMap", title="Instances: the exported ground under them", layer="C", name="hf",
            uv_from="point", **{"class": "point"})
    g.link(idl, "geo", ihf, "geo")
    g.link(fin, "cop", ihf, "cop")
    iup = E("PCG_Wrangle", title="Instances: on the fine pass's ground (pier tops kept at the deck)", code=(
        "d = np.asarray(@dlt).reshape(-1) * 2048\n"
        "nm = np.asarray(@name).reshape(-1).astype(str)\n"
        "pier = nm == \"SM_BridgePier\"\n"
        "brg = nm == \"SM_Bridge\"\n"
        "y = np.asarray(@P.y).reshape(-1)\n"
        "# a deck at least 0.3 m over the exported ground at its middle (the fine pass can raise a shallow bed's floor\n"
        "# above the deck it measured), its piers lifted with it (each by its nearest bridge)\n"
        "lift = np.where(brg, np.maximum(np.asarray(@hf).reshape(-1) * 2048 + 0.3 - (y + d), 0.0), 0.0)\n"
        "px, pz = np.asarray(@P.x).reshape(-1), np.asarray(@P.z).reshape(-1)\n"
        "bi = np.nonzero(brg)[0]\n"
        "pi = np.nonzero(pier)[0]\n"
        "if len(bi) and len(pi):\n"
        "    k = np.argmin((px[pi, None] - px[bi]) ** 2 + (pz[pi, None] - pz[bi]) ** 2, 1)\n"
        "    lift[pi] = lift[bi[k]]\n"
        "sy = np.asarray(@scale.y).reshape(-1)\n"
        "top = y + sy + lift\n"
        "psy = np.maximum(top - (y + d), 0.5)\n"
        "@P.y = np.where(pier, top - psy, y + d + lift)\n"
        "@scale = set(@scale.x, np.where(pier, psy, sy), @scale.z)"))
    g.link(ihf, "geo", iup, "geo")
    corner = E("PCG_Transform", title="Move origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(iup, "geo", corner, "geo")
    # Scatter works by pixel area (each sample covers 4 m square), so the outermost ring scatters half a cell beyond the terrain border -
    # those points land at places like x = −2 / 4098, and tiling then produces extra empty tiles like x−1, y4
    inb = E("PCG_Blast", title="Remove points in the half cell outside the border", cls="point",
            group="(@P.x < 0) | (@P.x >= 4096) | (@P.z < 0) | (@P.z >= 4096)")
    g.link(corner, "geo", inb, "geo")
    ei = E("PCG_ExportInstances", title="Instance table: 1024 m tiles",
           filename="pcg/world/instances/Instances_x{tx}_y{ty}", format="csv",
           asset_attribute="name", tile_size=1024.0, extra_attributes="facade floor")
    g.link(inb, "geo", ei, "points")
    # the road centre lines (on the cut road bed, the same north-west origin) as OBJ polylines for the engine's splines
    rco = E("PCG_Transform", title="Main roads: origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(rcm, "geo", rco, "geo")
    rex = E("PCG_ExportMesh", title="Main road centre lines (OBJ polylines)", filename="pcg/world/roads/Roads_Main",
            format="obj")
    g.link(rco, "geo", rex, "geo")
    sco = E("PCG_Transform", title="Streets: origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(rcs, "geo", sco, "geo")
    sex = E("PCG_ExportMesh", title="Street centre lines (OBJ polylines)", filename="pcg/world/roads/Streets",
            format="obj")
    g.link(sco, "geo", sex, "geo")
    leu = E("PCG_AttribFromMap", title="Lanes: the final ground under them (their bed, or a road's where it wins)",
            layer="C", name="lf", uv_from="point", **{"class": "point"})
    g.link(lgh, "geo", leu, "geo")
    g.link(bio, "cop", leu, "cop")
    ley = E("PCG_Wrangle", title="Lanes: on it", code="@P.y = @lf * 2048")
    g.link(leu, "geo", ley, "geo")
    lco = E("PCG_Transform", title="Lanes: origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(ley, "geo", lco, "geo")
    lex = E("PCG_ExportMesh", title="Lane centre lines (OBJ polylines, on their bed)", filename="pcg/world/roads/Lanes",
            format="obj")
    g.link(lco, "geo", lex, "geo")
    # the road surfaces as meshes: a ribbon swept along each class's centre lines (kept level across: Keep Square to
    # Up Vector, +Y; the rotation-minimizing frame would tilt it on a road that turns while it climbs) on
    # their bed, raised a little over the ground, and under it a wider one -- the main roads' gravel shoulders, the
    # streets' pavements (below the street surface, so only their sides show: raised above it, the pavement ribbon
    # covered the whole street); uv in world metres over the layer's tile size, as the terrain projects its layers
    RM = Col(g, 1260, 4100, width=W)
    rmesh = []
    msize = {m_: dict(LAYERS)[l_] for m_, l_ in (("M_Road_Main", "Road"), ("M_Road_Street", "Setts"),
                                                 ("M_Road_Lane", "Track"), ("M_Road_Shoulder", "Gravel"),
                                                 ("M_Pavement", "RockSlab"))}
    for src_, cls_, mat_, w_, dy_, sh_, shm_, shdy_, size_ in (
            (rcm, "Main", "M_Road_Main", 6.5, 0.12, 1.0, "M_Road_Shoulder", 0.04, 4.0),
            (rcs, "Street", "M_Road_Street", 8.0, 0.10, 1.6, "M_Pavement", 0.06, 3.0),
            (ley, "Lane", "M_Road_Lane", 4.0, 0.08, 0.0, "", 0.0, 4.0)):
        for wid_, mm_, dd_, nm_ in ((w_, mat_, dy_, f"Road_{cls_}"),) + (((w_ + 2 * sh_, shm_, shdy_,
                                                                          f"{shm_[2:]}_{cls_}"),) if sh_ else ()):
            sw_ = RM("PCG_Sweep", title=f"{nm_}: a {wid_:g} m ribbon along the centre lines", shape="ribbon",
                     radius=wid_ / 2, use_rotation=True, up_x=0.0, up_y=1.0, up_z=0.0,
                     fixed_up=True)          # level across as the road climbs and turns
            g.link(src_, "geo", sw_, "backbone")
            wr_ = RM("PCG_Wrangle", title=f"{nm_}: raised {dd_:g} m, uv, facing up", code=(
                f"@P.y = @P.y + {dd_}\n"
                f"@uv = set(@P.x / {msize[mm_]}, 0 - @P.z / {msize[mm_]}, 0)\n"
                "@N = set(0, 1, 0) + 0 * @P\n"
                "@Cd = set(1, 1, 1) + 0 * @P"))
            g.link(sw_, "geo", wr_, "geo")
            mt_ = RM("PCG_Wrangle", title=f"{nm_}: material {mm_}", run_over="prim",
                     code=f's@material = "{mm_}"\ns@name = "{nm_}"')
            g.link(wr_, "geo", mt_, "geo")
            rmesh.append(mt_)
    rmm = merge_n(RM, "Road surfaces", rmesh)
    rmo = RM("PCG_Transform", title="Road surfaces: origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(rmm, "geo", rmo, "geo")
    rmx = RM("PCG_ExportMesh", title="Road surfaces: one glb, a node per class and part",
             filename="pcg/world/roads/Roads_Mesh", format="glb", split_attribute="name")
    g.link(rmo, "geo", rmx, "geo")

    # ④ Write files
    wh = F("PCG_COPWriteFile", title="Height: 16-bit, 4×4 tiles with shared edges",
           filename="pcg/world/height/Height_x{tx}_y{ty}", channels="C",
           format="png", bit_depth="16", remap="normalize", tiles_x=4, tiles_y=4,
           shared_edge=True, value_scale=2048.0)
    g.link(fin, "cop", wh, "cop")
    wr = F("PCG_COPWriteFile", title="Height: full-map r16", filename="pcg/world/height/Height_full",
           channels="C", format="raw", bit_depth="16", remap="normalize",
           value_scale=2048.0)
    g.link(fin, "cop", wr, "cop")
    for layer in ("Grass", "ForestFloor", "Sediment", "Rock", "Sand", "Water", "Road"):
        w = F("PCG_COPWriteFile", title=f"Weight: {layer}",
              filename=f"pcg/world/weight/{layer}_x{{tx}}_y{{ty}}", channels=layer,
              format="png", bit_depth="8", tiles_x=4, tiles_y=4, shared_edge=True)
        g.link(bio, "cop", w, "cop")

    # Preview
    lit = G("PCG_COPLight", title="Minimap (with shadows)", normal_layer="N",
            albedo_layer="albedo", height_layer="C", azimuth=135.0, elevation=35.0,
            shadows=True, strength=2048.0, world_size=4100.0, ambient=0.35,
            out_layer="lit")
    g.link(bio, "cop", lit, "cop")
    grid = G("PCG_COPWrangle", title="Draw tile lines", code=(
        "e = min(min(abs(frac(@u * 4 + 0.5) - 0.5), abs(frac(@v * 4 + 0.5) - 0.5)) * 1025, 1.5) / 1.5\n"
        "@lit = lerp(set(1, 0.85, 0.2), @lit, e)"))
    g.link(lit, "cop", grid, "cop")
    wm = G("PCG_COPWriteFile", title="Minimap PNG", filename="pcg/world/Overview",
           channels="lit", format="png", bit_depth="8", encode="srgb")
    g.link(grid, "cop", wm, "cop")
    pv0 = G("PreviewImage", title="Minimap (yellow lines = tiles)", size=[520, 580])
    g.link(wm, "preview", pv0, "images")
    # a map for the game: parchment, hillshade, 25 m contours (every 100 m bolder), forest, water with a coast line,
    # the towns, the road classes in their colours, the tile grid, town names, a legend, a scale bar and a title
    MP = Col(g, 5620, width=W)
    mk_ = MP("PCG_COPLayerEdit", title="Map: the layers it reads", op="keep",
             spec="C N Water ForestFloor Rock town bed catchment")
    g.link(bio, "cop", mk_, "cop")
    mr_ = MP("PCG_COPResize", title="Map: 2048² (2 m a pixel, crisp lines and text)", resolution_x=2048,
             resolution_y=2048)
    g.link(mk_, "cop", mr_, "cop")
    prev_ = mr_
    for src_, w_, nm_ in ((rcm, 3.2, "mmain"), (rcs, 2.6, "mstr"), (lanes, 1.6, "mlane")):
        rr_ = MP("PCG_COPRasterizeCurves", title=f"Map: {nm_[1:]} roads", width=w_, plane="xz", mapping="world",
                 world_size=4100.0, out_layer=nm_)
        g.link(src_, "geo", rr_, "geo")
        g.link(prev_, "cop", rr_, "cop")
        prev_ = rr_
    mw_ = MP("PCG_COPWrangle", title="Map: colours, hillshade, contours, roads, grid, legend boxes", rows_per_pass=256,
             code=(
                 "hm = @C * 2048\n"
                 "nw = normalize(set(@N.x, @N.z, 0 - @N.y))\n"
                 "sh = clamp(dot(nw, normalize(set(-1, 1.4, -1))), 0, 1)\n"
                 "# land by height: lowland green-grey, upland tan, rock grey; forest green over it\n"
                 "t = clamp(hm / 300, 0, 1)\n"
                 "c = lerp(set(0.84, 0.86, 0.72), set(0.88, 0.80, 0.64), t)\n"
                 "c = lerp(c, set(0.80, 0.78, 0.74), 0.7 * clamp(@Rock, 0, 1))\n"
                 "c = lerp(c, set(0.60, 0.72, 0.50), 0.8 * clamp(@ForestFloor, 0, 1))\n"
                 "c = c * (0.72 + 0.4 * sh)\n"
                 "# contours every 25 m, bolder every 100 m (in pixels from the line, by the height's slope)\n"
                 "g_ = max(1e-3, (1 - nw.y) * 4.0 + 0.05)\n"
                 "d25 = abs(frac(hm / 25 + 0.5) - 0.5) * 25 / g_\n"
                 "d100 = abs(frac(hm / 100 + 0.5) - 0.5) * 100 / g_\n"
                 "land = where(hm > 0.3, 1.0, 0.0)\n"
                 "c = lerp(c, set(0.55, 0.42, 0.30), 0.35 * (1 - smoothstep(0.3, 0.9, d25)) * land)\n"
                 "c = lerp(c, set(0.45, 0.33, 0.22), 0.55 * (1 - smoothstep(0.5, 1.3, d100)) * land)\n"
                 "# water: the sea, the lake and the trunk rivers, the streams as lines; a coast line\n"
                 "riv = @bed * smoothstep(0.003, 0.05, @catchment)\n"
                 "wat = max(1 - land, max(clamp(@Water, 0, 1), smoothstep(0.15, 0.4, riv)))\n"
                 "c = lerp(c, set(0.62, 0.76, 0.86), wat)\n"
                 "coast = 1 - smoothstep(0.0, 1.2, abs(hm - 0.3))\n"
                 "c = lerp(c, set(0.25, 0.40, 0.55), 0.8 * coast)\n"
                 "# the towns, the roads (lanes thin, streets dark, main roads red with a dark edge)\n"
                 "c = lerp(c, set(0.86, 0.72, 0.62), 0.6 * clamp(@town, 0, 1))\n"
                 "c = lerp(c, set(0.50, 0.42, 0.36), clamp(@mlane, 0, 1))\n"
                 "c = lerp(c, set(0.30, 0.26, 0.24), clamp(@mstr, 0, 1))\n"
                 "c = lerp(c, set(0.30, 0.10, 0.06), clamp(@mmain * 1.6, 0, 1))\n"
                 "c = lerp(c, set(0.80, 0.30, 0.18), clamp(@mmain * 1.6 - 0.6, 0, 1))\n"
                 "# the tile grid (1024 m)\n"
                 "e = min(abs(frac(@u * 4 + 0.5) - 0.5), abs(frac(@v * 4 + 0.5) - 0.5)) * 2048\n"
                 "c = lerp(c, set(0.45, 0.45, 0.50), 0.45 * (1 - smoothstep(0.5, 1.5, e)))\n"
                 "# the legend box (bottom left) with its swatches, and the scale bar (bottom right, 1 km)\n"
                 "inb = where((@u > 0.025) & (@u < 0.29) & (@v > 0.025) & (@v < 0.235), 1.0, 0.0)\n"
                 "c = lerp(c, set(0.96, 0.94, 0.88), 0.92 * inb)\n"
                 "edge = where((abs(@u - 0.025) < 0.0012) | (abs(@u - 0.29) < 0.0012) | (abs(@v - 0.025) < 0.0012)"
                 " | (abs(@v - 0.235) < 0.0012), 1.0, 0.0) * where((@u > 0.024) & (@u < 0.291) & (@v > 0.024)"
                 " & (@v < 0.236), 1.0, 0.0)\n"
                 "c = lerp(c, set(0.30, 0.26, 0.22), edge)\n"
                 "sw = where((@u > 0.04) & (@u < 0.075), 1.0, 0.0)\n"
                 "for k, col in enumerate(((0.80, 0.30, 0.18), (0.30, 0.26, 0.24), (0.50, 0.42, 0.36),"
                 " (0.60, 0.72, 0.50), (0.62, 0.76, 0.86), (0.86, 0.72, 0.62))):\n"
                 "    vv = 0.205 - 0.03 * k\n"
                 "    m = sw * where(abs(@v - vv) < 0.007, 1.0, 0.0)\n"
                 "    c = lerp(c, set(col[0], col[1], col[2]), m)\n"
                 "bar = where((@u > 0.70) & (@u < 0.70 + 1000 / 4100) & (abs(@v - 0.05) < 0.004), 1.0, 0.0)\n"
                 "q = floor((@u - 0.70) / (250 / 4100))\n"
                 "c = lerp(c, where(q - 2 * floor(q / 2) < 0.5, set(0.15, 0.13, 0.12), set(0.97, 0.96, 0.92)), bar)\n"
                 "@map = clamp(c, 0, 1)"))
    g.link(prev_, "cop", mw_, "cop")
    tnm = MP("PCG_Wrangle", title="Map: the towns' names", code=(
        'names = np.array(["Ashford", "Brightwater", "Calder", "Dunmore", "Eastholm", "Fernhill", "Glenrock", '
        '"Harrowgate", "Ivybridge", "Kestrel", "Larkspur", "Millbrook", "Northwick", "Oakmere", "Pinecrest", '
        '"Redcliff"])\n'
        "s@name = names[@tid % 16]"))
    g.link(tid, "geo", tnm, "geo")
    mt1 = MP("PCG_COPText", title="Map: town names", text="Town", size_=30, position="0 0.03", align="center",
             valign="bottom", color="0.18 0.12 0.10", composite_layer="map", out_layer="ttxt", world_size=4100.0)
    g.link(mw_, "cop", mt1, "cop")
    g.link(tnm, "geo", mt1, "points")
    tgp = MP("PCG_Add", title="Map: the tile labels' places", points="\n".join(
        f"{(i + 0.04) / 4:.3f} 0 {(4 - j - 0.06) / 4:.3f}" for j in range(4) for i in range(4)))
    tgn = MP("PCG_Wrangle", title="Map: the tile labels", code=(
        "i = @ptnum % 4\nj = floor(@ptnum / 4)\n"
        's@name = np.char.add(np.char.add("x", i.astype(int).astype(str)), np.char.add(" y", j.astype(int).astype(str)))'))
    g.link(tgp, "geo", tgn, "geo")
    mt2 = MP("PCG_COPText", title="Map: tile labels", text="tile", size_=20, position="0 0", align="left",
             valign="top", color="0.40 0.40 0.45", composite_layer="map", out_layer="gtxt")
    g.link(mt1, "cop", mt2, "cop")
    g.link(tgn, "geo", mt2, "points")
    lgp = MP("PCG_Add", title="Map: the legend's places", points="\n".join(
        f"0.085 0 {0.205 - 0.03 * k:.3f}" for k in range(6)) + "\n0.70 0 0.065\n0.944 0 0.065")
    lgn = MP("PCG_Wrangle", title="Map: the legend's words", code=(
        'words = np.array(["Main road", "Street", "Lane", "Forest", "Water", "Town", "0", "1 km"])\n'
        "s@name = words[@ptnum]"))
    g.link(lgp, "geo", lgn, "geo")
    mt3 = MP("PCG_COPText", title="Map: legend", text="", size_=24, position="0 0", align="left", valign="center",
             color="0.20 0.16 0.14", composite_layer="map", out_layer="ltxt")
    g.link(mt2, "cop", mt3, "cop")
    g.link(lgn, "geo", mt3, "points")
    mt4 = MP("PCG_COPText", title="Map: title", text="The Island  -  4 x 4 km", size_=46, position="0.03 0.965",
             align="left", valign="top", color="0.22 0.16 0.12", composite_layer="map", out_layer="htxt")
    g.link(mt3, "cop", mt4, "cop")
    mpw = MP("PCG_COPWriteFile", title="Map PNG (2048², sRGB)", filename="pcg/world/Map", channels="map",
             format="png", bit_depth="8", encode="srgb")
    g.link(mt4, "cop", mpw, "cop")
    mpv = MP("PreviewImage", title="Map", size=[520, 580])
    g.link(mpw, "preview", mpv, "images")
    msh0 = G("PCG_COPHeightfieldToMesh", title="Full-map mesh (one point per sample)",
             strength=2048.0, world_size=4100.0, step=1, attribs="Cd=albedo")
    g.link(bio2, "cop", msh0, "cop")
    # albedo is linear (for the files); Cd is a display colour (the preview decodes it from sRGB). The material name
    # lets the preview texture this mesh from the 1 m surface set ('@{material}_albedo' ...) and leave the proxies alone
    msh1 = G("PCG_Wrangle", title="Cd to display colour; flat sea", code=(
        "@Cd = pow(clamp(@Cd, 0, 1), 1 / 2.2)\n"
        "# the preview shows the sea surface, not the sea floor (the height files keep the floor)\n"
        "uw = @P.y < -0.3\n"
        "@N = where(uw, set(0, 1, 0), @N)\n"
        "@P.y = max(@P.y, -0.3)"))
    g.link(msh0, "geo", msh1, "geo")
    msh_ = G("PCG_Wrangle", title="Material: terrain", run_over="prim", code='s@material = "terrain"')
    g.link(msh1, "geo", msh_, "geo")
    x0_, x1_, z0_, z1_ = DETAIL_WINDOW
    mho = G("PCG_Blast", title="Full-map mesh: a hole for the close-range one", cls="point",
            group=f"(@P.x > {x0_ + 0.5}) & (@P.x < {x1_ - 0.5}) & (@P.z > {z0_ + 0.5}) & (@P.z < {z1_ - 0.5})")
    g.link(msh_, "geo", mho, "geo")
    msh = G("PCG_Merge", title="Terrain: full map + close range")
    g.link(mho, "geo", msh, "geo1")
    g.link(dmt, "geo", msh, "geo2")

    # Preview proxies: stacked-cone pines, clustered broadleaf crowns, bushes and lumpy rocks, so a low camera reads
    # as a landscape; the engine places its real assets from the table. Their colour is a point attribute like the
    # terrain's, darker toward the bottom of the crown (less sky reaches it), and every instance multiplies it by its
    # own tint (Copy to Points, Multiply Attributes = Cd) so a forest is not one flat green
    def tube(col, title, r1, r2, h, y, rgb, cols=6):
        t = col("PCG_Tube", title=title, radius1=r1, radius2=r2, height=h, cols=cols, rows=2, caps=False, center_y=y)
        c = col("PCG_Color", title=title + " colour", attribute_class="point", r=rgb[0], g=rgb[1], b=rgb[2])
        g.link(t, "geo", c, "geo")
        return c

    def named(col, node, name, top=0.0):
        code = f's@kind = "{name}"'
        n_ = col("PCG_Wrangle", title=f"Proxy: {name}", run_over="prim", code=code)
        g.link(node, "geo", n_, "geo")
        if top <= 0:
            return n_
        # foliage normals: out from the middle of the crown and tilted up (the crown shades as one soft volume
        # under the sky, not as a cluster of facets)
        sh_ = col("PCG_Wrangle", title=f"{name}: darker low in the crown, soft crown normals",
                  code=(f"@Cd = @Cd * (0.5 + 0.65 * smoothstep(0.15, 1.0, @P.y / {top}))\n"
                        f"@N = normalize(normalize(@P - set(0, {0.6 * top:.2f}, 0)) + set(0, 0.6, 0))"))
        g.link(n_, "geo", sh_, "geo")
        return sh_
    trunk = (0.20, 0.15, 0.11)
    # the trees: Tree Generator -- a conifer and a broadleaf as game assets (bark tubes, leaf cards), and a coarse
    # variant of each (the same seed: one branch level, fewer and larger leaves, three sides) for the middle distance
    # and as LOD1; the cards beyond that come from Impostor Textures
    # The leaf cards are cut out by Leaf Card Texture (a twig of leaves, a needle spray), so a crown reads as leaves;
    # Leaf Color is white (the card's Cd is the shading -- darker inside the crown -- and tints the texture)
    tgen = {}
    for kind_, nm_, kw_ in (("conifer", "pine", dict(height=12.0, crown_base=0.18, crown_width=5.5, branch_levels=1,
                                                     branches=9, leaves=1400, leaf_size=1.0, rand_seed=4,
                                                     leaf_color="1 1 1", leaf_material="M_Needle")),
                            ("broadleaf", "broad", dict(height=9.5, crown_width=6.5, branch_levels=3, branches=4,
                                                        leaves=1100, leaf_size=1.25, rand_seed=3,
                                                        leaf_color="1 1 1", leaf_material="M_Leaf"))):
        full_ = G("PCG_TreeGenerator", title=f"Tree: {kind_} (Tree Generator)", kind=kind_, **kw_)
        # (more and smaller cards than one per branch: from 60 m out the crown still reads as leaves, not as blobs)
        ckw_ = dict(kw_, leaves=150 if kind_ == "conifer" else 130, leaf_size=2.6 if kind_ == "conifer" else 3.1,
                    sides=3, branch_levels=1, branches=4 if kind_ == "conifer" else 3, segments=3)
        coarse_ = G("PCG_TreeGenerator", title=f"Tree: {kind_}, coarse (the middle distance, LOD1)", kind=kind_,
                    **ckw_)
        tgen[nm_] = (full_, coarse_)
    def slim_tree(node, kind_, top=0.0, leaves_only=False):
        # the leaf cards are thin: lit from both sides, the sun shining through them (the previews'
        # translucency_attrib)
        t_ = G("PCG_Wrangle", title=f"Tree {kind_}: the leaves translucent", run_over="prim",
               code='@translucency = where(@part.astype(str) == "leaf", 0.5, 0.0)')
        g.link(node, "geo", t_, "geo")
        if leaves_only:                                      # a bush's twigs are hidden in its leaves anyway
            b_ = G("PCG_Blast", title=f"Tree {kind_}: the leaves only", group='@part == "bark"', cls="prim")
            g.link(t_, "geo", b_, "geo")
            t_ = b_
        # the previews copy these thousands of times: only what the render reads (P, N, Cd; the kind for the copy)
        d_ = G("PCG_AttribDelete", title=f"Tree {kind_} for the previews: P, N, Cd, uv, material only",
               point="* ^P ^N ^Cd ^uv", vertex="*", prim="* ^material ^translucency")
        g.link(t_, "geo", d_, "geo")
        return named(G, d_, kind_, top)
    pine, pine1 = slim_tree(tgen["pine"][0], "pine"), slim_tree(tgen["pine"][1], "pine1")
    broad, broad1 = slim_tree(tgen["broad"][0], "broad"), slim_tree(tgen["broad"][1], "broad1")
    # the engine assets (and the impostors) from the full trees with their uv, parts and materials
    pine_a, pine1_a = tgen["pine"]
    broad_a, broad1_a = tgen["broad"]
    # a bush: a low broadleaf of Tree Generator, leaf cards from the ground up (it reads as leaves, not as a lump)
    # (a few large cards close together, each a whole twig: thousands are copied over the island, so a bush stays
    # cheap and still reads as dense)
    bsh = G("PCG_TreeGenerator", title="Bush (Tree Generator: a low broadleaf)", kind="broadleaf", height=0.5,
            trunk_radius=0.04, crown_base=0.05, crown_width=1.3, branch_levels=1, branches=3, leaves=26,
            leaf_size=0.9, leaf_color="1 1 1", leaf_material="M_Leaf", sides=3, segments=2, rand_seed=7)
    bst = G("PCG_Transform", title="Bush: low and wide (1.3 m)", sx=0.95, sy=0.62, sz=0.95, ty=0.2)
    g.link(bsh, "geo", bst, "geo")
    bushp = slim_tree(bst, "bush", leaves_only=True, )
    # a fern: nine fronds arching out of a crown, each a two-segment card cut out by the needle spray (a midrib with
    # leaflets on both sides), lighter and yellower than the conifer's
    import math as _m
    import random as _rnd
    frng = _rnd.Random(5)
    fpts, fpat = [], []
    for b_ in range(9):
        a_ = (b_ + 0.4 * frng.random()) * 2 * _m.pi / 9
        dx, dz = _m.cos(a_), _m.sin(a_)
        sx_, sz_ = -dz, dx
        ln_ = 0.55 + 0.25 * frng.random()
        rise = 0.35 + 0.15 * frng.random()
        w_ = 0.13 * ln_ / 0.65
        o_ = len(fpts)
        for f_, (rr_, yy_, ww_) in enumerate(((0.02, 0.05, 0.25), (0.5 * ln_, rise, 1.0), (ln_, rise * 0.55, 0.55))):
            cx_, cz_ = rr_ * dx, rr_ * dz
            fpts += [(cx_ - ww_ * w_ * sx_, yy_, cz_ - ww_ * w_ * sz_), (cx_ + ww_ * w_ * sx_, yy_, cz_ + ww_ * w_ * sz_)]
        fpat += [f"{o_} {o_ + 1} {o_ + 3} {o_ + 2}", f"{o_ + 2} {o_ + 3} {o_ + 5} {o_ + 4}"]
    fns = G("PCG_Add", title="Fern: nine arching fronds", points="\n".join(
        " ".join(f"{v_:.3f}" for v_ in p_) for p_ in fpts), use_pattern=True, pattern="\n".join(fpat))
    fnc = G("PCG_Wrangle", title="Fern: the frond's uv (v along it), soft normals, a light green tint", code=(
        "k = @ptnum % 6\n"
        "@uv = set(k % 2, floor(k / 2) * 0.5, 0 * k)\n"
        "o = normalize(set(@P.x, 0 * @P.x, @P.z) + set(1e-6, 0, 0))\n"
        "@N = normalize(set(0, 1, 0) + o * 0.5 + 0 * @P)\n"
        "@Cd = set(1.9, 2.0, 1.3) * (0.75 + 0.25 * smoothstep(0, 0.4, @P.y)) + 0 * @P"))
    g.link(fns, "geo", fnc, "geo")
    fnm = G("PCG_Wrangle", title="Fern: the needle-spray material, translucent", run_over="prim", code=(
        's@material = "M_Needle"\n@translucency = 0.5 + 0 * @primnum'))
    g.link(fnc, "geo", fnm, "geo")
    fernp = named(G, fnm, "fern")
    # rocks: the rock assets' four kinds (seed % 4: a boulder, a bedded slab, a split shard, a weathered block) from
    # their SDF on a coarse 7 cm grid, reduced to about 80 faces; hard edges (normals split where faces meet at more
    # than 35 degrees: the big flat faces read as faces, not as a smooth lump), each kind its own stone (grey-brown,
    # buff sandstone, dark, weathered grey), coloured by curvature (dirt in the hollows, pale arrises, moss on top)
    rock_k = []
    for rs_, stone_ in enumerate(("0.44, 0.41, 0.37", "0.58, 0.50, 0.38", "0.32, 0.31, 0.30", "0.52, 0.52, 0.50")):
        rkv = G("PCG_Volume", title=f"Rock {rs_}: sampling volume (7 cm voxels)", res_x=40, res_y=36, res_z=37,
                size_x=2.8, size_y=2.5, size_z=2.6, value=1.0)
        rks = G("PCG_VolumeWrangle", title=f"Rock {rs_}: SDF", code=ROCK_SDF, rand_seed=rs_)
        g.link(rkv, "geo", rks, "geo")
        rkm = G("PCG_Convert", title=f"Rock {rs_}: surface", convert_to="polygons")
        g.link(rks, "geo", rkm, "geo")
        rkr = G("PCG_PolyReduce", title=f"Rock {rs_}: about 80 faces", keep_percent=1.6)
        g.link(rkm, "geo", rkr, "geo")
        rkn = G("PCG_Normal", title=f"Rock {rs_}: hard edges over 35 degrees", add_to="vertex", cusp_angle=35.0)
        g.link(rkr, "geo", rkn, "geo")
        rkk = G("PCG_Measure", title=f"Rock {rs_}: curvature", element_type="points", measurement="curvature",
                attribute_name="curv")
        g.link(rkn, "geo", rkk, "geo")
        rkc = G("PCG_Wrangle", title=f"Rock {rs_}: colour by curvature and up-ness", code=(
            "cav = clamp(-@curv / 6, 0, 1)\n"
            "edge = clamp(@curv / 8, 0, 1)\n"
            f"base = set({stone_}) * (0.85 + 0.3 * noise(@P * 2.5 + 1.7))\n"
            "base = lerp(base, base * 1.45 + 0.06, edge * 0.6)\n"
            "@Cd = lerp(base, base * 0.4, cav * 0.7)"))
        g.link(rkk, "geo", rkc, "geo")
        # each corner its own point (the preview reads point normals; vertex normals on the proxies would become
        # every geometry's in the merged scene), the split normals and the colour moved onto them; moss by the
        # face's up-ness
        rkf = G("PCG_Facet", title=f"Rock {rs_}: a point per corner", unique_points=True)
        g.link(rkc, "geo", rkf, "geo")
        rkp = G("PCG_AttribPromote", title=f"Rock {rs_}: the split normals to the points", original_name="N",
                original_class="vertex", new_class="point", method="first_match", delete_original=True)
        g.link(rkf, "geo", rkp, "geo")
        rkm2 = G("PCG_Wrangle", title=f"Rock {rs_}: moss on the tops", code=(
            "moss = smoothstep(0.6, 0.9, @N.y) * smoothstep(0.45, 0.65, noise(@P * 1.8 + 9))\n"
            "@Cd = lerp(@Cd, set(0.30, 0.34, 0.16), moss)"))
        g.link(rkp, "geo", rkm2, "geo")
        rkd = G("PCG_AttribDelete", title=f"Rock {rs_}: P, N, Cd only", point="* ^P ^N ^Cd", vertex="*", prim="*")
        g.link(rkm2, "geo", rkd, "geo")
        rock_k.append(named(G, rkd, f"rock{rs_}"))
    rockp = merge_n(G, "Rocks: the four kinds", rock_k)
    # orchard tree: a short trunk and a round crown; hedge: a long low lump of green
    frc = G("PCG_TreeGenerator", title="Fruit tree (Tree Generator: a short, round broadleaf)", kind="broadleaf",
            height=3.0, trunk_radius=0.12, crown_base=0.45, crown_width=2.6, branch_levels=1, branches=4, leaves=28,
            leaf_size=1.75, leaf_color="1 1 1", leaf_material="M_Leaf", sides=3, segments=2, rand_seed=11)
    fruit = slim_tree(frc, "fruit")
    # a hedge: a bush of leaf cards squeezed into a 3.2 x 1.7 x 1.1 m row
    hgs = G("PCG_TreeGenerator", title="Hedge (Tree Generator: a bush to squeeze)", kind="broadleaf", height=0.5,
            trunk_radius=0.04, crown_base=0.05, crown_width=1.2, branch_levels=1, branches=4, leaves=24,
            leaf_size=1.1, leaf_color="1 1 1", leaf_material="M_Leaf", sides=3, segments=2, rand_seed=6)
    hgt = G("PCG_Transform", title="Hedge: 3.2 m long, 1.7 m high, 1.1 m thick", sx=1.15, sy=0.77, sz=0.39, ty=0.28)
    g.link(hgs, "geo", hgt, "geo")
    hedgep = slim_tree(hgt, "hedge", leaves_only=True)
    # road furniture: a bridge deck (30 m along the road, with parapets), a street lamp, a 4 m guard rail
    fdeck = G("PCG_Box", title="Bridge deck (30 x 8 m)", size_x=8.0, size_y=0.8, size_z=30.0, cy=-0.3)
    # the bridge: a stone arch bridge -- the deck with parapets, an arch under it
    fpar = [G("PCG_Box", title=f"Bridge parapet {k_}", size_x=0.4, size_y=1.0, size_z=30.0, cx=3.8 * k_, cy=0.5)
            for k_ in (-1, 1)]
    # an arch under the deck: the intrados a parabola from the deck at mid-span down 5 m at the ends (into the
    # banks), stone spandrel walls filling up to the deck on both sides (stretched with the deck to the span)
    fai = G("PCG_Grid", title="Bridge arch: the intrados", size_x=7.6, size_z=30.0, cols=2, rows=17)
    faw = G("PCG_Wrangle", title="Bridge arch: a parabola under the deck", code=(
        "t = @P.z / 15\n@P.y = -0.7 - 5.0 * t * t\n@N = set(0, -1, 0) + 0 * @P"))
    g.link(fai, "geo", faw, "geo")
    fsp = []
    for k_ in (-1, 1):
        fsg = G("PCG_Grid", title=f"Bridge spandrel wall {k_}", size_x=1.0, size_z=30.0, cols=2, rows=17)
        fsw = G("PCG_Wrangle", title=f"Bridge spandrel wall {k_}: from the arch up to the deck", code=(
            "t = @P.z / 15\nv = @P.x + 0.5\n"
            f"@P = set({3.8 * k_} + 0 * t, -0.7 - 5.0 * t * t * (1 - v), @P.z)\n"
            f"@N = set({k_}, 0, 0) + 0 * @P"))
        g.link(fsg, "geo", fsw, "geo")
        fsp.append(fsw)
    fbr = merge_n(G, "Bridge", [fdeck] + fpar + [faw] + fsp)
    fbc = G("PCG_Color", title="Bridge stone", attribute_class="point", r=0.55, g=0.52, b=0.47)
    g.link(fbr, "geo", fbc, "geo")
    bridgep = named(G, fbc, "bridge")
    fpi = G("PCG_Box", title="Bridge pier (1 m high, stretched to the deck)", size_x=1.6, size_y=1.0, size_z=1.2, cy=0.5)
    fpic = G("PCG_Color", title="Pier stone", attribute_class="point", r=0.50, g=0.48, b=0.44)
    g.link(fpi, "geo", fpic, "geo")
    pierp = named(G, fpic, "pier")
    fpole = G("PCG_Box", title="Lamp pole (6 m)", size_x=0.16, size_y=6.0, size_z=0.16, cy=3.0)
    farm_ = G("PCG_Box", title="Lamp arm and head", size_x=0.3, size_y=0.2, size_z=1.4, cy=6.0, cz=0.6)
    def glow(node, rgb=(4.0, 3.0, 1.6)):
        w_ = G("PCG_Wrangle", title=f"{node.get('title') or 'Lamp head'}: emits light (shown when the preview reads emit)",
               code=f"@emit = set({rgb[0]}, {rgb[1]}, {rgb[2]}) + 0 * @P")
        g.link(node, "geo", w_, "geo")
        return w_
    fhd = glow(G("PCG_Box", title="Street lamp head", size_x=0.36, size_y=0.12, size_z=0.36, cy=5.88, cz=1.15))
    flm = merge_n(G, "Street lamp", [fpole, farm_, fhd])
    flc = G("PCG_Color", title="Lamp iron", attribute_class="point", r=0.12, g=0.12, b=0.13)
    g.link(flm, "geo", flc, "geo")
    lampp = named(G, flc, "lamp")
    rpole = G("PCG_Box", title="Road lamp pole (8 m)", size_x=0.2, size_y=8.0, size_z=0.2, cy=4.0)
    rarm = G("PCG_Box", title="Road lamp arm and head (2 m)", size_x=0.35, size_y=0.22, size_z=2.0, cy=8.0, cz=0.9)
    rhd = glow(G("PCG_Box", title="Road lamp head", size_x=0.4, size_y=0.12, size_z=0.5, cy=7.87, cz=1.7))
    rlm = merge_n(G, "Road lamp", [rpole, rarm, rhd])
    rlc = G("PCG_Color", title="Road lamp steel", attribute_class="point", r=0.30, g=0.31, b=0.32)
    g.link(rlm, "geo", rlc, "geo")
    roadlampp = named(G, rlc, "roadlamp")
    lpost = G("PCG_Box", title="Lane lamp post (3 m)", size_x=0.12, size_y=3.0, size_z=0.12, cy=1.5)
    llan = G("PCG_Box", title="Lane lamp lantern", size_x=0.35, size_y=0.45, size_z=0.35, cy=3.2)
    lnm = merge_n(G, "Lane lamp", [lpost, glow(llan, (3.0, 2.2, 1.2))])
    lnc = G("PCG_Color", title="Lane lamp iron", attribute_class="point", r=0.10, g=0.10, b=0.10)
    g.link(lnm, "geo", lnc, "geo")
    lanelampp = named(G, lnc, "lanelamp")
    # the city blocks' street furniture: a parked car (the city's car, a dark grey paint) and a zebra crossing
    # (stripes 0.5 m wide and 3 m long, a metre apart across a 4 m cell)
    carw = G("PCG_Wrangle", title="Car: paint (a dark grey)", run_over="prim",
             code='@Cd = where(@material == "Car_Paint", set(0.22, 0.23, 0.25), @Cd)')
    g.link(car_model(g, G), "geo", carw, "geo")
    carp = named(G, carw, "car")
    zstripes = [G("PCG_Box", title=f"Zebra stripe {k_ + 1}", size_x=0.5, size_y=0.02, size_z=3.0, cx=-1.5 + k_, cy=0.01)
                for k_ in range(4)]
    zbc = G("PCG_Color", title="Zebra paint", attribute_class="point", r=0.85, g=0.85, b=0.82)
    g.link(merge_n(G, "Zebra crossing", zstripes), "geo", zbc, "geo")
    zebrap = named(G, zbc, "crosswalk")
    frl_ = G("PCG_Box", title="Guard rail beam (4 m)", size_x=0.1, size_y=0.32, size_z=4.0, cy=0.6)
    fpo = G("PCG_Box", title="Guard rail post", size_x=0.12, size_y=0.75, size_z=0.12, cy=0.37)
    frr = merge_n(G, "Guard rail", [frl_, fpo])
    frc_ = G("PCG_Color", title="Galvanised steel", attribute_class="point", r=0.62, g=0.63, b=0.64)
    g.link(frr, "geo", frc_, "geo")
    railp = named(G, frc_, "rail")
    plib = merge_n(G, "Proxy library", [pine, broad, bushp, rockp, fruit, hedgep, bridgep, pierp, lampp, railp,
                                         roadlampp, lanelampp, fernp, pine1, broad1, carp, zebrap])
    # ③b The far view: the tree proxies as engine assets, each a LOD chain (LOD Create: LOD0, LOD1 at 40% of the
    # triangles, LOD2 two crossed cards) and an impostor atlas for the cards (Impostor Textures: the upper half of
    # the sphere of views, 8 x 8 frames of 128²: colour, alpha, normal, depth)
    V = Col(g, 3940, width=W)
    # the leaf cards' textures: a broadleaf twig (M_Leaf) and a needle spray (M_Needle), written for the engine too
    lft_ = []
    # (linear colours: the sRGB greens 0.26 0.42 0.13 and 0.15 0.29 0.12 of the old leaf colours, decoded)
    for kind_, mat_, col_, seed_ in (("broadleaf", "M_Leaf", "0.055 0.15 0.016", 3), ("conifer", "M_Needle",
                                                                                      "0.02 0.07 0.013", 4)):
        lf_ = V("PCG_LeafCardTexture", title=f"Leaf card: {kind_} ({mat_})", kind=kind_, resolution=512,
                leaves=9, leaf_color=col_, rand_seed=seed_, prefix=mat_)
        lft_.append(lf_)
        for ch_, suf_, kw_ in ((f"{mat_}_C", "BaseColor", dict(encode="srgb")), (f"{mat_}_alpha", "Alpha", {})):
            lw_ = V("PCG_COPWriteFile", title=f"{mat_}: {suf_}", filename=f"pcg/world/assets/T_{mat_[2:]}_{suf_}",
                    channels=ch_, format="png", bit_depth="8", **kw_)
            g.link(lf_, "cop", lw_, "cop")
    leafcop = V("PCG_COPLayerMerge", title="Leaf cards: both", layers="M_Needle_C M_Needle_alpha", overwrite=True)
    g.link(lft_[0], "cop", leafcop, "a")
    g.link(lft_[1], "cop", leafcop, "b")
    ims_ = {}
    for src_, asset_, crs_ in ((pine_a, "Pine", pine1_a), (broad_a, "Broadleaf", broad1_a)):
        an_ = V("PCG_Wrangle", title=f"{asset_} proxy: asset name", run_over="prim",
                code=f's@name = "SM_Proxy_{asset_}"')
        g.link(src_, "geo", an_, "geo")
        cn_ = V("PCG_Wrangle", title=f"{asset_}: the coarse tree as LOD1", run_over="prim",
                code=f's@name = "SM_Proxy_{asset_}"\ni@lod = 1')
        g.link(crs_, "geo", cn_, "geo")
        lc_ = V("PCG_LODCreate", title=f"{asset_}: LODs (the tree, the coarse tree, impostor cards)",
                percents="100 100 10", distances="0 80 300", last_lod_impostor=True)
        g.link(an_, "geo", lc_, "geo")
        g.link(cn_, "geo", lc_, "custom")
        le_ = V("PCG_ExportMesh", title=f"{asset_}: glb (LOD0 / LOD1 / LOD2)",
                filename=f"pcg/world/assets/SM_Proxy_{asset_}", format="glb", split_attribute="name")
        g.link(lc_, "geo", le_, "geo")
        im_ = V("PCG_ImpostorTextures", title=f"{asset_}: impostor atlas", impostor_type="hemi_octahedron",
                sprite_resolution=128, frames_x=8, frames_y=8, textures=LEAF_TEXTURES)
        g.link(src_, "geo", im_, "geo")
        g.link(leafcop, "cop", im_, "textures_cop")
        ims_[asset_] = im_
        for ch_, suf_, kw_ in (("C", "BaseColor", dict(encode="srgb")), ("alpha", "Alpha", {}),
                               ("N", "Normal", dict(remap="signed")), ("depth", "Depth", {})):
            iw_ = V("PCG_COPWriteFile", title=f"{asset_} impostor: {suf_}",
                    filename=f"pcg/world/assets/T_Impostor_{asset_}_{suf_}", channels=ch_, format="png",
                    bit_depth="8", **kw_)
            g.link(im_, "cop", iw_, "cop")
    # the orchard tree, the hedge and the road furniture as engine assets (one glb, a node each)
    pnm_ = []
    for src_, nm_ in ((fruit, "SM_Proxy_Fruit"), (hedgep, "SM_Proxy_Hedge"), (bridgep, "SM_Bridge"),
                      (pierp, "SM_BridgePier"), (lampp, "SM_StreetLamp"), (railp, "SM_GuardRail"),
                      (roadlampp, "SM_RoadLamp"), (lanelampp, "SM_LaneLamp"), (carp, "SM_Car"),
                      (zebrap, "SM_Crosswalk"), (lampp, "SM_CityLamp")):
        n_ = V("PCG_Wrangle", title=f"{nm_}: asset name", run_over="prim", code=f's@name = "{nm_}"')
        g.link(src_, "geo", n_, "geo")
        pnm_.append(n_)
    pex = V("PCG_ExportMesh", title="Props: one glb, a node per asset", filename="pcg/world/assets/SM_Props",
            format="glb", split_attribute="name")
    g.link(merge_n(V, "Props", pnm_), "geo", pex, "geo")
    # the ground cover round the road camera (an engine draws grass itself, from the grass weight): tufts of grass
    # as crossed cards (a few dozen blades drawn on each, Leaf Card Texture's grass kind, coloured per clump), tall
    # and dry grass, wildflowers in patches (the meadow card), clover, pebbles on the road verges and twigs on the
    # forest floor (Ground Cover Library, Style cards); three cards a clump within 12 m, two beyond. One point per
    # sample of the density above (per m²: Layer To Points' Density per Area), in the camera's view only
    gcl0 = G("PCG_GroundCoverLibrary", title="Ground cover: the library (full detail)", variants=4, lod=0,
             style="cards")
    gcl1 = G("PCG_GroundCoverLibrary", title="Ground cover: the library (thinned, the middle distance)", variants=4,
             lod=1, style="cards")
    gclib = G("PCG_Merge", title="Ground cover: both libraries")
    g.link(gcl0, "geo", gclib, "geo1")
    g.link(gcl1, "geo", gclib, "geo2")
    gsc = G("PCG_COPLayerToPoints", title="Ground cover: one plant per sample", mode="scatter", count=0,
            density_layer="gd", density_per_area=True, height_layer="Cdh", height_scale=2048.0,
            attribs="terrain_albedo Grass ForestFloor rd", plane="xz", world_size=GN * gt, rand_seed=9)
    g.link(gcd, "cop", gsc, "cop")
    gmv = G("PCG_Transform", title="Ground cover: the window back in place", tx=-2050.0 + (gcj - GN // 2 + GN / 2) * gt,
            tz=2050.0 - (gci - GN // 2 + GN / 2) * gt)
    g.link(gsc, "geo", gmv, "geo")
    gpw = G("PCG_Wrangle", title="Ground cover: kinds, turn, size, the meadow's colour", code=(
        f"r = length(set(@P.x - {CAM3[0]}, 0 * @P.x, @P.z - {CAM3[2]}))\n"
        "meadow = noise(set(@P.x / 7, @P.z / 7, 1.3))\n"
        "flw = noise(set(@P.x / 5, @P.z / 5, 7.1))\n"
        "flt = noise(set(@P.x / 19, @P.z / 19, 3.3))\n"
        "u = rand(@ptnum + 0.37)\n"
        "rd = np.asarray(@rd).reshape(-1)\n"
        "ff = np.asarray(@ForestFloor).reshape(-1)\n"
        "# the ground's colour (linear albedo -> display); dry where it is yellow\n"
        "gc = pow(clamp(@terrain_albedo, 0, 1), 1 / 2.2)\n"
        "dry = clamp((gc.x - 0.8 * gc.y) * 6 + 0.35 * (meadow - 0.5), 0, 1)\n"
        'k = where(rand(@ptnum + 1.1) < 0.8 * dry, "grass_dry", where(meadow > 0.6, "grass_tall", "grass"))\n'
        'k = where((u < 0.1) & (meadow < 0.35), "clover", k)\n'
        'fk = where(flt < 0.4, "flower_white", where(flt < 0.75, "flower_yellow", "flower_violet"))\n'
        "k = where((u > 0.9) & (flw > 0.5), fk, k)\n"
        "# pebbles on the verges where the road mask fades (within 30 m); twigs on the forest floor (within 15 m)\n"
        'k = where((rd > 0.02) & (r < 30) & (rand(@ptnum + 2.3) < 0.6), "pebble", k)\n'
        'k = where((ff > 0.4) & (r < 15) & (rand(@ptnum + 4.7) < 0.06), "twig", k)\n'
        "v = floor(rand(@ptnum + 5.9) * 3.999).astype(int).astype(str)\n"
        'lod = where(np.char.startswith(k, "grass") & (r > 12), "_l1", "")\n'
        "s@kind = np.char.add(np.char.add(k, v), lod)\n"
        "a = rand(@ptnum + 0.7) * 2 * PI\n"
        "@N = set(sin(a), 0 * a, cos(a))\n"
        "@up = set(0, 1, 0) + 0 * @N\n"
        "@pscale = (0.75 + 0.5 * rand(@ptnum + 3.1)) * (1 - 0.3 * smoothstep(60, 140, r))\n"
        "# grass: fresh to dry, with a third of the ground's colour under it; flowers their own; stones the ground's\n"
        "gr = lerp(set(0.30, 0.46, 0.13), set(0.62, 0.56, 0.30), dry)\n"
        "c = (0.65 * gr + 0.35 * gc) * (0.85 + 0.3 * rand(@ptnum + 5.3))\n"
        'stone = np.char.startswith(k, "pebble") | (k == "twig")\n'
        "c = where(stone, clamp(gc * 1.3 + 0.08, 0, 1) * (0.7 + 0.4 * rand(@ptnum + 6.1)), c)\n"
        'c = where(np.char.startswith(k, "flower"), set(1, 1, 1) + 0 * c, c)\n'
        "@Cd = c\n"
        "@P.y -= 0.03"))
    g.link(gmv, "geo", gpw, "geo")
    grass = G("PCG_CopyToPoints", title="Ground cover", piece_attribute="kind", target_point_attributes="Cd",
              multiply_attributes="Cd")
    g.link(gclib, "geo", grass, "source")
    g.link(gpw, "geo", grass, "points")
    kt = G("PCG_Wrangle", title="Trees → pine / broad", code='s@kind = where(np.char.startswith(@name.astype(str), "Tree_Pine"), "pine", "broad")')
    g.link(tw, "geo", kt, "geo")
    kb = G("PCG_Wrangle", title="Bushes → bush", code='s@kind = "bush"')
    g.link(bw, "geo", kb, "geo")
    ku = G("PCG_Wrangle", title="Understory → fern / bush (a low one)", code=(
        'f = @name.astype(str) == "Fern_A"\n'
        's@kind = where(f, "fern", "bush")\n'
        "@pscale = where(f, @pscale, 0.45 * @pscale)"))
    g.link(uw, "geo", ku, "geo")
    kr = G("PCG_Wrangle", title="Rocks → one of the four rock kinds", code=(
        's@kind = np.char.add("rock", np.floor(rand(@ptnum + 4.1) * 3.999).astype(int).astype(str))'))
    g.link(rw, "geo", kr, "geo")
    tint_code = ("# brightness 0.75..1.2, and a drift toward yellow-green or blue-green\n"
                 "b = 0.75 + 0.45 * rand(@ptnum + 11.1)\n"
                 "h = rand(@ptnum + 12.7) - 0.5\n"
                 "@Cd = set(b * (1 + 0.5 * h), b, b * (1 - 0.4 * h))")
    kx = G("PCG_Wrangle", title="Hedges, orchards, road furniture → their kinds", code=(
        "n = @name.astype(str)\n"
        's@kind = where(n == "Hedge_A", "hedge", where(n == "Tree_Fruit_A", "fruit", where(n == "SM_Bridge", "bridge",'
        ' where(n == "SM_BridgePier", "pier", where(n == "SM_StreetLamp", "lamp", where(n == "SM_RoadLamp", "roadlamp",'
        ' where(n == "SM_LaneLamp", "lanelamp", where(n == "SM_Car", "car", where(n == "SM_Crosswalk", "crosswalk",'
        ' where(n == "SM_CityLamp", "lamp", where(n == "Tree_Broadleaf_A", "broad1", "rail")))))))))))'))
    g.link(merge_n(G, "Hedges, orchards, furniture, the city blocks' street furniture",
                   [hw, ow, furn, city_["street"]]), "geo", kx, "geo")
    kall0 = merge_n(G, "Proxy points: bushes, understory, rocks, hedges, orchards, furniture", [kb, ku, kr, kx])
    kall = G("PCG_Wrangle", title="Proxy points: scale 1 where none was given",
             code="@scale = where(length(@scale) < 1e-9, set(1, 1, 1) + 0 * @scale, @scale)")
    g.link(kall0, "geo", kall, "geo")
    tint = G("PCG_Wrangle", title="Per-instance tint", code=tint_code)
    g.link(kall, "geo", tint, "geo")
    # trees: the per-instance tint, and stands of a few hundred metres lighter or darker, yellower or bluer (from
    # afar a forest reads as patches of different stands, not one even carpet); higher up a little darker
    ttint = G("PCG_Wrangle", title="Trees: per-instance tint, stands, darker higher up", code=(
        tint_code + "\n"
        "st = noise(@P * 0.004 + 3.1)\n"
        "sh = noise(@P * 0.0025 + 7.7) - 0.5\n"
        "alt = 1 - 0.25 * smoothstep(60, 260, @P.y)\n"
        "@Cd = @Cd * (0.7 + 0.55 * st) * alt * set(1 + 0.35 * sh, 1, 1 - 0.3 * sh)"))
    g.link(kt, "geo", ttint, "geo")
    ct = G("PCG_CopyToPoints", title="Place the bushes and rocks", piece_attribute="kind",
           target_point_attributes="Cd", multiply_attributes="Cd")
    g.link(plib, "geo", ct, "source")
    g.link(tint, "geo", ct, "points")
    # the sea beyond the map: one quad to the horizon, with its own roughness layer ('@sea_rough')
    sq = G("PCG_Grid", title="Sea to the horizon", size_x=60000.0, size_z=60000.0, cols=2, rows=2)
    sqt = G("PCG_Transform", title="Just under the map's sea level", ty=-0.35)
    g.link(sq, "geo", sqt, "geo")
    sqc = G("PCG_Color", title="Deep water", attribute_class="point", r=0.03, g=0.10, b=0.17)
    g.link(sqt, "geo", sqc, "geo")
    sqm = G("PCG_Wrangle", title="Material: sea", run_over="prim", code='s@material = "sea"')
    g.link(sqc, "geo", sqm, "geo")
    # ③d Water: the rivers and lakes as a mesh of their own (for the engine's water shader, and the preview's
    # reflections): the level (rivers about 0.7 m over their bed, lakes flat at theirs) as a height field mesh where water
    # lies; the flow along the smoothed level (downhill; still on the lakes) as the vertex colour (x, z in 0..1 around
    # 0.5, speed) and the attribute flow; uv in metres / 4 along the world; one node per 1024 m tile
    Wt = Col(g, 4780, width=W)
    wsf = Wt("PCG_COPWrangle", title="Water: the river channels and their level", code=(
        "big = smoothstep(0.003, 0.05, @catchment)\n"
        "# the river beds of all but the smallest streams (not the lake)\n"
        "@rivm = smoothstep(0.4, 0.6, @bed * smoothstep(0.01, 0.12, big) * (1 - @lakew))\n"
        "@rivl = (@C + 0.7 / 2048) * @rivm"))
    g.link(bio, "cop", wsf, "cop")
    # a channel is a pixel or two wide: spread it a little, its level the mean over the channel nearby (flat across
    # it, so on the banks the water lies under the ground instead of climbing them)
    wsb = Wt("PCG_COPBlur", title="Water: the channels spread (5 m)", sigma_pixels=1.2, border="clamp",
             layers="rivm rivl")
    g.link(wsf, "cop", wsb, "cop")
    wsl = Wt("PCG_COPWrangle", title="Water: the level and where it lies", code=(
        "lk = @lakew > 0.5\n"
        "rv = @rivm > 0.12\n"
        "@wl = where(lk, @lkl_lk_h / 2048, where(rv, @rivl / max(@rivm, 1e-6), @C + 0.7 / 2048))\n"
        "@wmask = where(lk | rv, 1.0, 0.0) * where(@C * 2048 > -0.5, 1.0, 0.0)"))
    g.link(wsb, "cop", wsl, "cop")
    wcp = Wt("PCG_COPLayerEdit", title="Water: a copy of the level (to smooth, for the flow)", op="copy",
             spec="wl=wls")
    g.link(wsl, "cop", wcp, "cop")
    wbl = Wt("PCG_COPBlur", title="Water: the level smoothed (12 m)", sigma_pixels=3.0, border="clamp", layers="wls")
    g.link(wcp, "cop", wbl, "cop")
    wnm = Wt("PCG_COPHeightToNormal", title="Water: the smoothed level's slope", layer="wls", strength=2048.0,
             world_size=4100.0, out_layer="wn")
    g.link(wbl, "cop", wnm, "cop")
    wfl = Wt("PCG_COPWrangle", title="Water: the flow (downhill along the level, still on the lakes)", code=(
        "fx = @wn.x\n"
        "fz = 0 - @wn.y\n"
        "l = sqrt(fx * fx + fz * fz)\n"
        "sp = clamp(l * 60, 0, 1) * (1 - smoothstep(0.3, 0.7, @lakew))\n"
        "@flowc = set(0.5 + 0.5 * fx / max(l, 1e-6) * sp, 0.5 + 0.5 * fz / max(l, 1e-6) * sp, sp)"))
    g.link(wnm, "cop", wfl, "cop")
    wms = Wt("PCG_COPHeightfieldToMesh", title="Water: a mesh of the level (one point per sample)", layer="wl",
             strength=2048.0, world_size=4100.0, step=1, attribs="wm=wmask Cd=flowc")
    g.link(wfl, "cop", wms, "cop")
    wbk = Wt("PCG_Blast", title="Water: only where it lies", cls="point", group="@wm < 0.5")
    g.link(wms, "geo", wbk, "geo")
    wuv = Wt("PCG_Wrangle", title="Water: uv, the flow, the tile's name", code=(
        "@uv = set(@P.x / 4, 0 - @P.z / 4, 0)\n"
        "@flow = set(@Cd.x * 2 - 1, 0 * @Cd.x, @Cd.y * 2 - 1)\n"
        "i = clamp(floor((@P.x + 2048) / 1024), 0, 3).astype(int)\n"
        "j = clamp(floor((@P.z + 2048) / 1024), 0, 3).astype(int)\n"
        's@name = np.char.add(np.char.add("Water_x", i.astype(str)), np.char.add("_y", j.astype(str)))'))
    g.link(wbk, "geo", wuv, "geo")
    wnp = Wt("PCG_AttribPromote", title="Water: the tile's name to the faces", original_name="name",
             original_class="point", new_class="prim", method="first_match", delete_original=True)
    g.link(wuv, "geo", wnp, "geo")
    wmt = Wt("PCG_Wrangle", title="Water: material water", run_over="prim", code='s@material = "water"')
    g.link(wnp, "geo", wmt, "geo")
    wco = Wt("PCG_Transform", title="Water: origin to the north-west corner", tx=2048.0, tz=2048.0)
    g.link(wmt, "geo", wco, "geo")
    wex = Wt("PCG_ExportMesh", title="Water: one glb, a node per tile", filename="pcg/world/water/Water",
             format="glb", split_attribute="name")
    g.link(wco, "geo", wex, "geo")
    # its material (the preview's, and a normal map for the engine): ripples at three scales over a 4 m tile, dark
    # blue-green, roughness about 0.05
    wc0 = Wt("PCG_COPConstant", title="Water material: 256² canvas (4 m)", resolution_x=256, resolution_y=256,
             layer="base")
    wcw = Wt("PCG_COPWrangle", title="Water material: ripples, colour, roughness", code=(
        "x = @u\ny = @v\n"
        "@height = 0.012 * pnoise(set(x * 6, y * 6, 3.1), 6) + 0.006 * pnoise(set(x * 15, y * 13, 5.7), set(15, 13, 0))"
        " + 0.002 * pnoise(set(x * 40, y * 40, 9.2), 40)\n"
        "@basecolor = set(0.010, 0.024, 0.028) + 0 * x\n"
        "@ao = 1 + 0 * x\n"
        "@roughness = 0.03 + 0.04 * pnoise(set(x * 8, y * 8, 1.4), 8)\n"
        "@metallic = 0 * x\n"
        "# the sea's roughness (the preview's sea quad reads '@sea_rough'; a constant needs no 4096² layer)\n"
        "@rough = 0.05 + 0 * x"))
    g.link(wc0, "cop", wcw, "cop")
    wcn = Wt("PCG_COPHeightToNormal", title="Water material: ripple normals", layer="height", strength=1.0,
             world_size=4.0, tile=True, out_layer="N")
    g.link(wcw, "cop", wcn, "cop")
    wnf = Wt("PCG_COPWriteFile", title="Water: normal map (OpenGL, 4 m a tile)", filename="pcg/world/water/T_Water_Normal",
             channels="N", format="png", bit_depth="8", remap="signed")
    g.link(wcn, "cop", wnf, "cop")
    mg = G("PCG_Merge", title="Terrain + bushes and rocks + sea + water")
    g.link(msh, "geo", mg, "geo1")
    g.link(ct, "geo", mg, "geo2")
    g.link(sqm, "geo", mg, "geo3")
    # for the preview only what it reads (a string attribute merged onto the terrain's millions of faces would take
    # the longest one's width on every one of them)
    wpv = G("PCG_AttribDelete", title="Water for the preview: P, N, uv, Cd and the material", point="* ^P ^N ^uv ^Cd",
            vertex="*", prim="* ^material")
    g.link(wmt, "geo", wpv, "geo")
    g.link(wpv, "geo", mg, "geo4")
    rpv = G("PCG_AttribDelete", title="Road surfaces for the preview: P, N, uv, Cd and the material",
            point="* ^P ^N ^uv ^Cd", vertex="*", prim="* ^material")
    g.link(rmm, "geo", rpv, "geo")
    g.link(rpv, "geo", mg, "geo5")
    # the construction attributes off the merged scene the previews share (it stays in memory through all of them:
    # the heights the mesh was built from, copy numbers, the plant kinds -- a string on every one of millions of
    # faces), about 150 MB less beside every render
    mgc = G("PCG_AttribDelete", title="Preview scene: without the construction attributes", point="hC hd height copynum",
            vertex="", prim="copynum kind")
    g.link(mg, "geo", mgc, "geo")
    # and the rest in float32 (the merges promote them to float64: twice the memory, the renders read float32 anyway)
    mgf = G("PCG_AttribCast", title="Preview scene: point uv, N, Cd, emit in float32", attribute_class="point",
            attributes="uv N Cd emit", to_type="float32")
    g.link(mgc, "geo", mgf, "geo")
    mgp = G("PCG_AttribCast", title="Preview scene: prim Cd, translucency in float32", attribute_class="prim",
            attributes="Cd translucency", to_type="float32")
    g.link(mgf, "geo", mgp, "geo")
    mg = mgp
    # ③c What each camera sees beyond the terrain (Preview Image's extra_geo): the trees near it as proxies and the
    # far ones as impostor cards (a quad turned about the up axis to the camera, its uv on the atlas frame of the
    # direction it is seen from; the atlas' alpha cuts the crown out) over a blob that only casts the shadow, and
    # the towns at the LOD of each lot's distance (as an engine would switch them)
    H = Col(g, 4360, width=W)
    cardl = []
    blobl = []
    for asset_, kind_, (rx_, ry_, cy_) in (("Pine", "pine", (2.4, 5.2, 7.0)), ("Broadleaf", "broad", (3.0, 2.6, 6.2))):
        cpu = H("PCG_AttribPromote", title=f"{asset_} card: uv to the points", original_name="uv",
                original_class="vertex", new_class="point", method="first_match", delete_original=True)
        g.link(ims_[asset_], "card", cpu, "geo")
        # (darker toward the bottom: the lower crown is in its own shade, which a card lit as one flat face lost --
        # far forests read as bright, flat puffs)
        cw = H("PCG_Wrangle", title=f"{asset_} card: white over dark below, its normal toward the camera and up", code=(
            "y = np.asarray(@P.y).reshape(-1)\n"
            "t = (y - y.min()) / max(float(np.ptp(y)), 1e-6)\n"
            "@Cd = set(1, 1, 1) * (0.5 + 0.5 * pow(t, 0.7)) + 0 * @P\n@N = normalize(set(0, 0.6, 1) + 0 * @P)"))
        g.link(cpu, "geo", cw, "geo")
        cm = H("PCG_Wrangle", title=f"{asset_} card: the impostor material", run_over="prim",
               code=f's@material = "imp_{kind_}"\ns@kind = "{kind_}"\n@translucency = 0.35 + 0 * @primnum')
        g.link(cw, "geo", cm, "geo")
        cardl.append(cm)
        bs = H("PCG_Sphere", title=f"{asset_} shadow blob", radius=1.0, cols=6, rows=4)
        bt = H("PCG_Transform", title=f"{asset_} blob: the crown's size", sx=rx_, sy=ry_, sz=rx_, ty=cy_)
        g.link(bs, "geo", bt, "geo")
        bk = H("PCG_Wrangle", title=f"{asset_} blob: shadow only", run_over="prim",
               code=f'i@shadow_only = 1\ns@kind = "{kind_}"')
        g.link(bt, "geo", bk, "geo")
        blobl.append(bk)
    cardlib = merge_n(H, "Impostor cards", cardl)
    bloblib = merge_n(H, "Shadow blobs", blobl)
    # the atlases join the layer library (as imp_pine_C / _alpha ...; 512²: 64² a frame, plenty far away; short
    # material names: a string attribute merged onto the terrain's millions of faces takes the longest one's width)
    pdset = dset
    # the buildings' materials, made here at the library's size (1024² a metre) from the material library's recipes,
    # join it too
    # (M_Stucco_basecolor, _N, _ao, _roughness, _metallic ...): the towns are textured in the same run
    for mn_ in TOWN_FACADES + ("M_Trim", "M_Glass", "M_Door", "M_Roof", "M_RoofFlat", "M_Metal"):
        mm_ = material_maps(g, H, H, mn_, res=LAYER_RES)
        ml_ = H("PCG_COPLayerMerge", title=f"Layer library + {mn_}", layers="basecolor N ao roughness metallic",
                prefix=f"{mn_}_", overwrite=True)
        g.link(pdset, "cop", ml_, "a")
        g.link(mm_, "cop", ml_, "b")
        pdset = ml_
    wlm = H("PCG_COPLayerMerge", title="Layer library + the water material", layers="basecolor N ao roughness metallic",
            prefix="water_", overwrite=True)
    g.link(pdset, "cop", wlm, "a")
    g.link(wcn, "cop", wlm, "b")
    pdset = wlm
    slm = H("PCG_COPLayerMerge", title="Layer library + the sea's roughness", layers="rough", prefix="sea_",
            overwrite=True)
    g.link(pdset, "cop", slm, "a")
    g.link(wcn, "cop", slm, "b")
    pdset = slm
    # the road surfaces' materials: the terrain layers under the names their meshes carry
    ral = H("PCG_COPLayerEdit", title="Layer library: the road surfaces' materials (the terrain layers renamed)",
            op="copy", spec=" ".join(f"lay_{l_}={m_}_basecolor layn_{l_}={m_}_N layr_{l_}={m_}_rough"
                                     for m_, l_ in (("M_Road_Main", "Road"), ("M_Road_Street", "Setts"),
                                                    ("M_Road_Lane", "Track"), ("M_Road_Shoulder", "Gravel"),
                                                    ("M_Pavement", "RockSlab"))))
    g.link(pdset, "cop", ral, "cop")
    pdset = ral
    for asset_, kind_ in (("Pine", "pine"), ("Broadleaf", "broad")):
        lm_ = H("PCG_COPLayerMerge", title=f"Layer library + the {asset_.lower()} atlas", layers="C alpha",
                prefix=f"imp_{kind_}_", overwrite=True)
        g.link(pdset, "cop", lm_, "a")
        g.link(ims_[asset_], "cop", lm_, "b")
        pdset = lm_
    lfm = H("PCG_COPLayerMerge", title="Layer library + the leaf cards",
            layers="M_Leaf_C M_Leaf_alpha M_Needle_C M_Needle_alpha", overwrite=True)
    g.link(pdset, "cop", lfm, "a")
    g.link(leafcop, "cop", lfm, "b")
    pdset = lfm
    # the cards' textures: a grass tuft drawn in white (each clump's colour tints it) and a meadow tuft with flowers
    gct_ = H("PCG_LeafCardTexture", title="Ground cover: the grass card (M_GrassCard, white: tinted per clump)",
             kind="grass", resolution=512, leaves=50, leaf_color="1 1 1", rand_seed=3, prefix="M_GrassCard")
    gmt_ = H("PCG_LeafCardTexture", title="Ground cover: the meadow card (M_GrassMeadow, with flowers)", kind="meadow",
             resolution=512, leaves=40, leaf_color="0.09 0.16 0.035", rand_seed=4, prefix="M_GrassMeadow")
    gcards = H("PCG_COPLayerMerge", title="Ground cover: both cards", layers="M_GrassMeadow_C M_GrassMeadow_alpha",
               overwrite=True)
    g.link(gct_, "cop", gcards, "a")
    g.link(gmt_, "cop", gcards, "b")
    gcm = H("PCG_COPLayerMerge", title="Layer library + the ground cover cards",
            layers="M_GrassCard_C M_GrassCard_alpha M_GrassMeadow_C M_GrassMeadow_alpha", overwrite=True)
    g.link(pdset, "cop", gcm, "a")
    g.link(gcards, "cop", gcm, "b")
    pdset = gcm

    # the city blocks' kit for the previews: each piece's LOD1 (the stripped piece), keyed by its glb name
    ck1 = H("PCG_Wrangle", title="City kit: LOD1 of each piece (for the previews)", run_over="prim", code=(
        "nm = np.asarray(@name).reshape(-1).astype(str)\n"
        "i@k1 = np.char.endswith(nm, \"_LOD1\").astype(int)\n"
        "s@name = @asset"))
    g.link(city_["kit"], "geo", ck1, "geo")
    ck2 = H("PCG_Blast", title="City kit: LOD1 only", cls="prim", group="@k1 == 0")
    g.link(ck1, "geo", ck2, "geo")
    # ... and LOD0 (the full piece: frames, mullions, rails, sills) for the blocks close to a camera
    ck0a = H("PCG_Wrangle", title="City kit: LOD0 of each piece (for the previews, close up)", run_over="prim", code=(
        "nm = np.asarray(@name).reshape(-1).astype(str)\n"
        "i@k0 = np.char.endswith(nm, \"_LOD0\").astype(int)\n"
        "s@name = @asset"))
    g.link(city_["kit"], "geo", ck0a, "geo")
    ck0 = H("PCG_Blast", title="City kit: LOD0 only", cls="prim", group="@k0 == 0")
    g.link(ck0a, "geo", ck0, "geo")

    def far_view(cam_, near_r, tag, mute=False):
        """The trees and the towns as seen from cam_ (x, y, z): proxies within near_r, cards beyond (mute: its nodes
        muted, for a muted group)."""
        HH = (lambda *a, **k: H(*a, node_mode=2, **k)) if mute else H
        cx, cy, cz = cam_[:3]
        tf = HH("PCG_Wrangle", title=f"{tag}: trees near or far, the card's frame", code=(
            f"v = set({cx:.1f}, {cy:.1f}, {cz:.1f}) - @P\n"
            f"@far = (length(v) >= {near_r:.1f}) * 1\n"
            "# within 60 m the full tree, beyond it the coarse one (kind pine1 / broad1)\n"
            's@kind = np.char.add(@kind.astype(str), where((length(v) >= 60.0) & (@far < 0.5), "1", ""))\n'
            "# the hemi-octahedral frames round the direction to this camera (the atlas' 8 x 8 grid): the cell it\n"
            "# falls in, and where in it (the four frames at its corners are blended by that)\n"
            "d = normalize(set(v.x, clamp(v.y, 0, 1e9), v.z))\n"
            "s = abs(d.x) + abs(d.y) + abs(d.z)\n"
            "gx = ((d.x + d.z) / s + 1) * 3.5\n"
            "gy = ((d.x - d.z) / s + 1) * 3.5\n"
            "@fi = clamp(floor(gx), 0, 6)\n"
            "@fj = clamp(floor(gy), 0, 6)\n"
            "@ftx = clamp(gx - @fi, 0, 1)\n"
            "@fty = clamp(gy - @fj, 0, 1)\n"
            "# the card faces the camera, tilted up or down to it too (from the air a card is not seen edge-on)\n"
            "@cn = normalize(v)"))
        g.link(ttint, "geo", tf, "geo")
        nb = HH("PCG_Blast", title=f"{tag}: near trees", cls="point", group="@far > 0.5")
        g.link(tf, "geo", nb, "geo")
        np_ = HH("PCG_CopyToPoints", title=f"{tag}: near trees as proxies", piece_attribute="kind",
                target_point_attributes="Cd", multiply_attributes="Cd")
        g.link(plib, "geo", np_, "source")
        g.link(nb, "geo", np_, "points")
        fb = HH("PCG_Blast", title=f"{tag}: far trees", cls="point", group="@far < 0.5")
        g.link(tf, "geo", fb, "geo")
        fo = HH("PCG_Wrangle", title=f"{tag}: far trees face the camera", code="@N = @cn\n@up = set(0, 1, 0) + 0 * @cn")
        g.link(fb, "geo", fo, "geo")
        fc = HH("PCG_CopyToPoints", title=f"{tag}: impostor cards", piece_attribute="kind",
               target_point_attributes="fi fj ftx fty Cd", multiply_attributes="Cd")
        g.link(cardlib, "geo", fc, "source")
        g.link(fo, "geo", fc, "points")
        fu = HH("PCG_Wrangle", title=f"{tag}: cards' uv on their frame", code=(
            "u = @uv.x\nw = @uv.y\nz = 0 * @fi\n"
            "@uv = set((@fi + u) / 8, (@fj + w) / 8, z)\n"
            "@uv2 = set((@fi + 1 + u) / 8, (@fj + w) / 8, z)\n"
            "@uv3 = set((@fi + u) / 8, (@fj + 1 + w) / 8, z)\n"
            "@uv4 = set((@fi + 1 + u) / 8, (@fj + 1 + w) / 8, z)\n"
            "@fw = set((1 - @ftx) * (1 - @fty), @ftx * (1 - @fty), (1 - @ftx) * @fty, @ftx * @fty)"))
        g.link(fc, "geo", fu, "geo")
        fs = HH("PCG_CopyToPoints", title=f"{tag}: the cards' shadows", piece_attribute="kind",
               target_point_attributes="")
        g.link(bloblib, "geo", fs, "source")
        g.link(fb, "geo", fs, "points")
        bw_ = HH("PCG_Wrangle", title=f"{tag}: each lot's LOD by its distance", run_over="prim", code=(
            f"d = length(set(@lcx - {cx:.1f}, 0 * @lcx, @lcz - {cz:.1f}))\n"
            "@want = (d >= 400) * 1 + (d >= 1200) * 1"))
        g.link(blodp, "geo", bw_, "geo")
        bb_ = HH("PCG_Blast", title=f"{tag}: the towns at that LOD", cls="prim", group="@lod != @want")
        g.link(bw_, "geo", bb_, "geo")
        # the city blocks within 400 m (the towns' first switch): the kit itself (LOD1) on their pieces, the
        # wall slot swapped per facade variant; beyond it their massing (levels 1 and 2)
        kp_ = HH("PCG_Wrangle", title=f"{tag}: city pieces near the camera", code=(
            f"d = length(set(@P.x - {cx:.1f}, 0 * @P.x, @P.z - {cz:.1f}))\n"
            "i@far = where(d >= 400.0, 1, 0)\n"
            "# within 150 m the full piece (LOD0), as an engine's LOD switch would show it\n"
            "i@close = where(d < 150.0, 1, 0)"))
        g.link(city_["inst"], "geo", kp_, "geo")
        kb_ = HH("PCG_Blast", title=f"{tag}: city pieces 150-400 m", cls="point", group="(@far == 1) | (@close == 1)")
        g.link(kp_, "geo", kb_, "geo")
        kc1_ = HH("PCG_CopyToPoints", title=f"{tag}: city blocks: the kit (LOD1)", piece_attribute="name",
                  target_prim_attributes="facade")
        g.link(ck2, "geo", kc1_, "source")
        g.link(kb_, "geo", kc1_, "points")
        kn_ = HH("PCG_Blast", title=f"{tag}: city pieces within 150 m", cls="point", group="@close == 0")
        g.link(kp_, "geo", kn_, "geo")
        kc0_ = HH("PCG_CopyToPoints", title=f"{tag}: city blocks: the kit (LOD0)", piece_attribute="name",
                  target_prim_attributes="facade")
        g.link(ck0, "geo", kc0_, "source")
        g.link(kn_, "geo", kc0_, "points")
        kc_ = merge_n(HH, f"{tag}: city blocks: the kit, both levels", [kc1_, kc0_])
        kf_ = HH("PCG_Wrangle", title=f"{tag}: city blocks: facade materials, only what the towns carry", run_over="prim",
                 code=("w = @material == \"M_Wall\"\n"
                       f"s@material = where(w & (@facade == 1), \"{CITY_FACADE_MAT[1]}\", where(w & (@facade == 2),"
                       f" \"{CITY_FACADE_MAT[2]}\", where(w & (@facade == 3), \"{CITY_FACADE_MAT[3]}\", @material)))\n"
                       "i@lod = 0 + 0 * @primnum\ns@name = \"City_Kit\""))
        g.link(kc_, "geo", kf_, "geo")
        kd_ = HH("PCG_AttribDelete", title=f"{tag}: city blocks: P, N, uv, Cd, the material", point="* ^P",
                 vertex="* ^uv ^N", prim="* ^material ^Cd ^lod ^name")
        g.link(kf_, "geo", kd_, "geo")
        bb_ = merge_n(HH, f"{tag}: towns + the city blocks' kit", [bb_, kd_])
        # lit windows (more than half of them, warm, each its own brightness): shown where the preview reads emit
        be_ = HH("PCG_Wrangle", title=f"{tag}: towns: lit windows (emit)", run_over="prim", code=(
            'gl = @material.astype(str) == "M_Glass"\n'
            "r = rand(@primnum * 1.37 + 0.5)\n"
            "on = where(gl.reshape(r.shape) & (r < 0.6), 1.0, 0.0) * (0.5 + rand(@primnum * 2.71))\n"
            "@emit = set(1.7, 1.15, 0.6) * on\n"
            # curtains and blinds behind two windows in five: a matte cloth colour (no glass texture of their own,
            # so the preview shades Cd) instead of the dark glass -- a facade of only black panes reads as holes
            "cur = gl.reshape(r.shape) & (rand(@primnum * 5.13 + 0.2) < 0.4)\n"
            "t = rand(@primnum * 3.31 + 0.7)\n"
            "cc = lerp(set(0.50, 0.44, 0.34), set(0.36, 0.40, 0.46), t) * (0.75 + 0.5 * rand(@primnum * 7.7))\n"
            "@Cd = where(cur, cc, @Cd)\n"
            's@material = where(cur, "M_Curtain", @material)'))
        g.link(bb_, "geo", be_, "geo")
        bb_ = be_
        # for the preview the buildings carry P, Cd, uv and N on their points and only the material on their faces:
        # their prim attributes would be filled in for the terrain's millions of faces, and their vertex uv would
        # hide the terrain's point uv
        bf_ = HH("PCG_Facet", title=f"{tag}: towns: points of their own", unique_points=True)
        g.link(bb_, "geo", bf_, "geo")
        prev_ = bf_
        for nm_, cls_ in (("Cd", "prim"), ("emit", "prim"), ("uv", "vertex"), ("N", "vertex")):
            n_ = HH("PCG_AttribPromote", title=f"{tag}: towns: {nm_} to the points", original_name=nm_,
                   original_class=cls_, new_class="point", method="first_match", delete_original=True)
            g.link(prev_, "geo", n_, "geo")
            prev_ = n_
        bd_ = HH("PCG_AttribDelete", title=f"{tag}: towns: only the material on the faces", vertex="*",
                prim="* ^material")
        g.link(prev_, "geo", bd_, "geo")
        bg_ = HH("PCG_GroupDelete", title=f"{tag}: towns: no groups", prim="*")
        g.link(bd_, "geo", bg_, "geo")
        return merge_n(HH, f"{tag}: trees, cards, shadows, towns", [np_, fu, fs, bg_])

    eye1 = (-2300.0, 1250.0, 2600.0)
    cam = G("PCG_Camera", title="Camera: from the air, south-west of the island", projection="perspective",
            mode="look_at", resolution_x=RW, resolution_y=RH, fov=30.0, eye_x=eye1[0], eye_y=eye1[1],
            eye_z=eye1[2], target_x=0.0, target_y=40.0, target_z=120.0)
    pr = G("PCG_PreviewImage", width=RW, height=RH, elevation=38.0, azimuth=25.0, shading="color",
           look="outdoor", textures=WORLD_TEXTURES, sun_elevation=28.0, sun_azimuth=47.0, haze=0.5,
           ground_plane=False, clouds=0.3, cloud_seed=3, emit_attrib="", **RQ)
    g.link(mg, "geo", pr, "geo")
    g.link(far_view(eye1, 0.0, "Air"), "geo", pr, "extra_geo")
    g.link(surf, "cop", pr, "textures_cop")
    g.link(pdset, "cop", pr, "detail_cop")
    g.link(splat, "cop", pr, "splat_cop")
    g.link(cam, "cam", pr, "camera")
    pv = G("PreviewImage", title="Whole world", size=[520, 400])
    g.link(pr, "image", pv, "images")
    cam2 = G("PCG_Camera", title="Camera: low, up a valley toward the peaks", projection="perspective",
             mode="look_at", resolution_x=RW, resolution_y=RH, fov=45.0, eye_x=CAM2[0], eye_y=CAM2[1],
             eye_z=CAM2[2], target_x=CAM2[3], target_y=CAM2[4], target_z=CAM2[5])
    pr2 = G("PCG_PreviewImage", title="Valley: the preview", width=RW, height=RH, elevation=10.0, azimuth=0.0, shading="color",
            look="outdoor", textures=WORLD_TEXTURES, sun_elevation=20.0, sun_azimuth=26.0, haze=1.0,
            ground_plane=False, clouds=0.45, cloud_seed=3, emit_attrib="", **RQ)
    g.link(mg, "geo", pr2, "geo")
    xg_valley = far_view(CAM2, 500.0, "Valley")
    g.link(xg_valley, "geo", pr2, "extra_geo")
    g.link(surf, "cop", pr2, "textures_cop")
    g.link(pdset, "cop", pr2, "detail_cop")
    g.link(splat, "cop", pr2, "splat_cop")
    g.link(cam2, "cam", pr2, "camera")
    pv2 = G("PreviewImage", title="In the valley", size=[520, 400])
    g.link(pr2, "image", pv2, "images")
    # on a road at eye height, toward the main peak: the close view that the 1 m textures, the detail maps, the ruts
    # and the houses are for
    cam3 = G("PCG_Camera", title="Camera: on the road, toward the peak", projection="perspective",
             mode="look_at", resolution_x=RW, resolution_y=RH, fov=55.0, eye_x=CAM3[0], eye_y=CAM3[1],
             eye_z=CAM3[2], target_x=CAM3[3], target_y=CAM3[4], target_z=CAM3[5],
             eye_above_ground=round(CAM3[1] - 8.0, 2))
    # the eye 1.8 m over the terrain made (its height there differs a little from run to run, GPU to CPU: a fixed
    # eye was buried under it, and the frame showed the terrain from below)
    g.link(msh, "geo", cam3, "ground")
    pr3 = G("PCG_PreviewImage", title="Road: the preview", width=RW, height=RH, elevation=10.0, azimuth=0.0, shading="color",
            look="outdoor", textures=WORLD_TEXTURES, sun_elevation=18.0, sun_azimuth=55.0, haze=1.0,
            ground_plane=False, clouds=0.45, cloud_seed=3, emit_attrib="", exposure=1.3, grade="natural", **RQ)
    mg3 = G("PCG_Merge", title="+ grass around the road camera")
    g.link(far_view(CAM3, 350.0, "Road"), "geo", mg3, "geo1")
    g.link(grass, "geo", mg3, "geo2")
    g.link(mg, "geo", pr3, "geo")
    g.link(mg3, "geo", pr3, "extra_geo")
    g.link(surf, "cop", pr3, "textures_cop")
    g.link(pdset, "cop", pr3, "detail_cop")
    g.link(splat, "cop", pr3, "splat_cop")
    g.link(cam3, "cam", pr3, "camera")
    pv3 = G("PreviewImage", title="On the road", size=[520, 400])
    g.link(pr3, "image", pv3, "images")
    # ④b The same world at dusk, in the rain and under snow (the renderer's weather, emitted light and point lights)
    V5c = Col(g, 4780, max(9000, Wt.y + 120), width=520)      # below the water column
    V5 = (lambda *a, **k: V5c(*a, **{"node_mode": 2, **k})) if quick else V5c      # quick: the variants muted
    lsel = V5("PCG_Wrangle", title="Lamps: their lights (the head's place, colour, intensity)", code=(
        "n = @name.astype(str)\n"
        '@isl = where((n == "SM_StreetLamp") | (n == "SM_RoadLamp") | (n == "SM_LaneLamp") | (n == "SM_CityLamp"), 1, 0)\n'
        'h = where(n == "SM_RoadLamp", 7.8, where(n == "SM_LaneLamp", 3.2, 5.8))\n'
        'arm = where(n == "SM_RoadLamp", 1.7, where(n == "SM_LaneLamp", 0.0, 1.15))\n'
        "@P = @P + set(0, 1, 0) * h + normalize(set(@N.x, 0 * @N.x, @N.z)) * arm\n"
        "@Cd = set(1.0, 0.72, 0.42) + 0 * @P\n"
        '@intensity = where(n == "SM_RoadLamp", 90.0, where(n == "SM_LaneLamp", 25.0, 60.0))'))
    g.link(merge_n(V5, "Lamps: the road furniture and the city blocks' street lamps", [furn, city_["street"]]), "geo",
           lsel, "geo")
    lbl = V5("PCG_Blast", title="Lamps: only the lamps", cls="point", group="@isl < 0.5")
    g.link(lsel, "geo", lbl, "geo")
    variants = (
        ("Dusk", cam3, mg3, dict(sun_elevation=-4.0, sun_azimuth=55.0, haze=1.6, clouds=0.35, exposure=2.0,
                                 emit_attrib="emit", light_range=35.0), True),
        ("Rain", cam3, mg3, dict(sun_elevation=22.0, sun_azimuth=55.0, haze=5.0, clouds=0.95, exposure=1.15,
                                 wetness=1.0, emit_attrib="", rain=0.5), False),
        ("Snow", cam2, xg_valley, dict(sun_elevation=18.0, sun_azimuth=26.0, haze=1.4, clouds=0.5,
                                       snow_line=60.0, snow_amount=1.0, emit_attrib=""), False))
    for nm_, cam_, xg_, kw_, lit_ in variants:
        # at the day shots' size, from their cameras and with their geometry: the surfaces are reused (rendered
        # once per camera; only the light, the weather and the tone are done again)
        pw_ = V5("PCG_PreviewImage", title=f"{nm_}: the preview", width=RW, height=RH, elevation=10.0, azimuth=0.0,
                 shading="color", look="outdoor", textures=WORLD_TEXTURES, ground_plane=False, cloud_seed=3, **kw_)
        g.link(mg, "geo", pw_, "geo")
        g.link(xg_, "geo", pw_, "extra_geo")
        g.link(surf, "cop", pw_, "textures_cop")
        g.link(pdset, "cop", pw_, "detail_cop")
        g.link(splat, "cop", pw_, "splat_cop")
        g.link(cam_, "cam", pw_, "camera")
        if lit_:
            g.link(lbl, "geo", pw_, "lights")
        out_ = (pw_, "image")
        if nm_ == "Rain":
            # rain streaks over the frame: long thin noise, slanted, light, sparse
            ri_ = V5("PCG_COPImport", title="Rain: the frame into COP", layer="C")
            g.link(pw_, "image", ri_, "image")
            rw_ = V5("PCG_COPWrangle", title="Rain: streaks", code=(
                "x = @u * 160 + @v * 18\n"
                "y = @v * 9\n"
                "s = smoothstep(0.78, 0.95, noise(set(x, y, 3.3))) * smoothstep(0.3, 0.7, noise(set(@u * 7, @v * 3, 1.1)))\n"
                "@C = lerp(@C, set(0.80, 0.82, 0.85), 0.22 * s)"))
            g.link(ri_, "cop", rw_, "cop")
            re_ = V5("PCG_COPExport", title="Rain: back to an image", layer="C")
            g.link(rw_, "cop", re_, "cop")
            out_ = (re_, "image")
        sv_ = V5("SaveImage", title=f"{nm_}", filename_prefix=f"pcg/world/variants/{nm_}", size=[520, 340])
        g.link(out_[0], out_[1], sv_, "images")
    # ④c A flyby (muted: select the Flyby nodes, Ctrl+M; 240 frames at 1280 x 720, a GPU job): in from the sea over
    # the south-west coast, along the valley past the town, up over the main range; trees as cards turned to the
    # middle of the path
    fm_ = dict(node_mode=2)
    fpt = V5("PCG_Add", title="Flyby: the path's control points", use_pattern=True, pattern="0 1 2 3 4 5 6 7",
             pattern_closed=False, points=("-3000 420 3000\n-2000 340 2000\n-1100 270 1200\n-300 240 700\n"
                                           "400 270 300\n800 390 -300\n500 530 -900\n-200 620 -1500"), **fm_)
    frs = V5("PCG_Resample", title="Flyby: a point every 20 m", method="max_segment_length", length=20.0, **fm_)
    g.link(fpt, "geo", frs, "geo")
    fsm = V5("PCG_Smooth", title="Flyby: smoothed", iterations=40, **fm_)
    g.link(frs, "geo", fsm, "geo")
    fcm = V5("PCG_CameraFromPoints", title="Flyby: 240 cameras along it (looking 150 m ahead)", orientation="path",
             frames=240, look_ahead=150.0, resolution_x=1280, resolution_y=720, fov=55.0, **fm_)
    g.link(fsm, "geo", fcm, "geo")
    fpv = V5("PCG_PreviewImage", title="Flyby: the frames", width=1280, height=720, elevation=10.0, azimuth=0.0,
             shading="color", look="outdoor", supersampling=1, textures=WORLD_TEXTURES, sun_elevation=24.0,
             sun_azimuth=40.0, haze=0.8, ground_plane=False, clouds=0.3, cloud_seed=3, sky_samples=16,
             emit_attrib="", **fm_)
    g.link(mg, "geo", fpv, "geo")
    g.link(far_view((100.0, 380.0, 600.0), 0.0, "Flyby", mute=True), "geo", fpv, "extra_geo")
    g.link(surf, "cop", fpv, "textures_cop")
    g.link(pdset, "cop", fpv, "detail_cop")
    g.link(splat, "cop", fpv, "splat_cop")
    g.link(fcm, "cams", fpv, "cameras")
    fsv = V5("SaveAnimatedWEBP", title="Flyby: save (24 fps)", filename_prefix="pcg/world/flyby/Flyby", fps=24.0,
             quality=85, **fm_)
    g.link(fpv, "image", fsv, "images")
    # ⑤ AI: the road view's render with its depth and normal passes, saved for any image model; and (muted: select
    # the Concept nodes and press Ctrl+M) SDXL with a union ControlNet turning them into concept art -- depth holds
    # the town and the peaks in place, normal the facades and slopes, and the render itself is the starting image
    # (denoise 0.7: its light and palette carry over)
    A5 = Col(g, 5200, width=W)
    for out_, nm_ in (("image", "Road_render"), ("depth", "Road_depth"), ("normal", "Road_normal")):
        sv_ = A5("SaveImage", title=f"Save: {nm_}", filename_prefix=f"pcg/world/concept/{nm_}")
        g.link(pr3, out_, sv_, "images")
    cm_ = dict(node_mode=2)
    ck = A5("CheckpointLoaderSimple", title="Concept: checkpoint (SDXL)", **cm_)
    pos = A5("CLIPTextEncode", title="Concept: prompt", text=(
        "concept art of a small mountain town of stone houses with tiled roofs on a green valley floor, a winding gravel "
        "road, forests and meadows, granite peaks behind, late afternoon light, matte painting, highly detailed"), **cm_)
    g.link(ck, "CLIP", pos, "clip")
    neg = A5("CLIPTextEncode", title="Concept: negative", text=(
        "text, watermark, logo, blurry, lowres, deformed, people, cars, modern buildings, power lines"), **cm_)
    g.link(ck, "CLIP", neg, "clip")
    cnl = A5("ControlNetLoader", title="Concept: union ControlNet (SDXL)", **cm_)
    cnd = A5("SetUnionControlNetType", title="Concept: as depth", type="depth", **cm_)
    g.link(cnl, "CONTROL_NET", cnd, "control_net")
    cnn = A5("SetUnionControlNetType", title="Concept: as normal", type="normal", **cm_)
    g.link(cnl, "CONTROL_NET", cnn, "control_net")
    scl = {}
    for out_ in ("image", "depth", "normal"):
        sc_ = A5("ImageScale", title=f"Concept: {out_} to 1344 x 768", upscale_method="area", width=1344,
                 height=768, crop="center", **cm_)
        g.link(pr3, out_, sc_, "image")
        scl[out_] = sc_
    ap1 = A5("ControlNetApplyAdvanced", title="Concept: depth (0.65, to 80%)", strength=0.65, end_percent=0.8, **cm_)
    g.link(pos, "CONDITIONING", ap1, "positive")
    g.link(neg, "CONDITIONING", ap1, "negative")
    g.link(cnd, "CONTROL_NET", ap1, "control_net")
    g.link(scl["depth"], "IMAGE", ap1, "image")
    g.link(ck, "VAE", ap1, "vae")
    ap2 = A5("ControlNetApplyAdvanced", title="Concept: normal (0.35, to 60%)", strength=0.35, end_percent=0.6, **cm_)
    g.link(ap1, "positive", ap2, "positive")
    g.link(ap1, "negative", ap2, "negative")
    g.link(cnn, "CONTROL_NET", ap2, "control_net")
    g.link(scl["normal"], "IMAGE", ap2, "image")
    g.link(ck, "VAE", ap2, "vae")
    enc = A5("VAEEncode", title="Concept: the render as the starting image", **cm_)
    g.link(scl["image"], "IMAGE", enc, "pixels")
    g.link(ck, "VAE", enc, "vae")
    ks = A5("KSampler", title="Concept: sample (denoise 0.7)", seed=7, steps=30, cfg=5.5, sampler_name="dpmpp_2m",
            scheduler="karras", denoise=0.7, **cm_)
    g.link(ck, "MODEL", ks, "model")
    g.link(ap2, "positive", ks, "positive")
    g.link(ap2, "negative", ks, "negative")
    g.link(enc, "LATENT", ks, "latent_image")
    dec = A5("VAEDecode", title="Concept: decode", **cm_)
    g.link(ks, "LATENT", dec, "samples")
    g.link(ck, "VAE", dec, "vae")
    svc = A5("SaveImage", title="Concept: save", filename_prefix="pcg/world/concept/Concept_Road", **cm_)
    g.link(dec, "IMAGE", svc, "images")
    # ⑥ World.json: everything above read back from the files, with the coordinate convention, and a manifest per
    # tile for streaming. The main exports and the last render are linked so they run first (ComfyUI runs a file
    # writer as soon as its input is ready, so everything that render read has been written by then)
    man = A5("PCG_WorldManifest", title="World Manifest: World.json + a manifest per tile", folder="pcg/world",
             world_size=4096.0, tile_size=1024.0, origin="north_west_corner",
             extra_json=json.dumps(WORLD_EXTRA, indent=1))
    for k_, (src_, out_) in enumerate(((ei, "report"), (bex, "path"), (wex, "path"), (rex, "path"), (sex, "path"),
                                       (lex, "path"), (wnf, "report"), (pr3, "image")), 1):
        g.link(src_, out_, man, f"after{k_}")
    return g


# ═══════════════════════════════════════════════════ Production 3: modular building assembly
CITY_KIT = ["Wall_Plain", "Wall_Window", "Wall_WindowPair", "Wall_Door", "Wall_Balcony", "Wall_Shopfront",
            "Wall_Curtain", "Wall_Arcade", "Corner_Pillar", "Corner_Bay", "Roof_Cornice", "Roof_Flat", "Roof_Unit",
            "Roof_Tank", "Roof_Penthouse", "Roof_Gable", "Roof_GableEnd", "Roof_Dormer", "Roof_Deck", "Roof_Antenna",
            "Prop_ACUnit", "Corner_BayShop", "Prop_FlowerBox", "Wall_BalconyGlass", "Roof_Garden", "Prop_FireEscape"]
# Studio preview of the kit / block with the material library's textures (run that workflow first; a material whose files
# are missing keeps its Cd)
CITY_TEXTURES = ("basecolor = pcg/materials/T_{material}_BaseColor.png\n"
                 "normal = pcg/materials/T_{material}_Normal_GL.png\n"
                 "orm = pcg/materials/T_{material}_ORM.png")
# The street previews (Outdoor): the trees' leaf cards from the leaf card image on textures_cop (cut out, dithered
# edges, casting shadows whole, translucent through their attribute), and the walls and the glass tinted by the
# buildings' corner colours (weathering, curtains)
CITY_PREVIEW_TEXTURES = (CITY_TEXTURES.replace("basecolor = pcg/materials/T_{material}_BaseColor.png",
                                               "basecolor = pcg/materials/T_{material}_BaseColor.png | @{material}_C")
                         + "\nalpha = @{material}_alpha\nalpha_coverage = 0.5\nalpha_shadow = M_Leaf"
                         + "\nbasecolor_tint = M_Leaf M_Wall M_BrickBuff M_Stucco M_Glass M_Trim M_FacadeFar M_FacadeFarBrick M_Metal M_Sign"
                         # the far trees' impostor cards: the four atlas frames round the view direction, blended
                         + "\nuv_blend = uv uv2 uv3 uv4\nuv_blend_weights = fw")


# Modular city layout (pcg118): 4 m cells on a 104 m x 88 m grid, two crossing 16 m streets (|x| < 8 and |z| < 8),
# twelve buildings in the four quarters. (building, x0, x1, z0, z1, floors): cell centres in that range belong to the
# building; a building may take several rectangles (L shapes). Outlines stay simple polygons (no courtyards: a hole
# would not survive Divide's shared-edge removal as one polygon).
# test_prod_workflows recomputes the footprint from this table.
CITY_GRID = {"size_x": 104.0, "size_z": 88.0, "cols": 27, "rows": 23}
CITY_STREET = 8.0
CITY_LOTS = [
    (0, -46, -34, -38, -10, 5), (0, -34, -30, -18, -10, 5),        # L along the west edge
    (1, -22, -10, -22, -10, 8),                                     # corner block at the crossing
    (2, -22, -10, -38, -30, 4),
    (3, 10, 18, -38, -10, 14),                                      # tower
    (4, 26, 46, -18, -10, 6),                                       # slab along the main street
    (5, 30, 46, -38, -30, 3),
    (6, -46, -30, 10, 22, 7),
    (7, -22, -10, 10, 18, 3),
    (8, -46, -38, 30, 38, 4),
    (9, -22, -10, 26, 38, 10),
    (10, 10, 30, 10, 18, 5), (10, 10, 18, 22, 30, 5),               # L round the corner
    (11, 38, 46, 10, 38, 9),
]
CITY_MAX_FLOORS = max(f for _, _, _, _, _, f in CITY_LOTS)
# Facade variant per building (pcg123): 0 = red brick, 1 = buff brick (arcades on the main street), 2 = painted render
# (with paired windows), 3 = modern (curtain walls over a concrete base)
CITY_FACADE = {0: 1, 1: 0, 2: 2, 3: 1, 4: 2, 5: 0, 6: 0, 7: 2, 8: 1, 9: 3, 10: 1, 11: 0}
CITY_FACADE_MAT = ("M_Wall", "M_BrickBuff", "M_Stucco", "M_Trim")


def city_facade_textures():
    """World.json's city key: each facade material's textures in the material library (relative to ComfyUI's output
    folder, as every path in World.json), so an importer can make the material when the project has none."""
    return {m: {"basecolor": f"pcg/materials/T_{m}_BaseColor.png", "normal": f"pcg/materials/T_{m}_Normal_GL.png",
                "orm": f"pcg/materials/T_{m}_ORM.png"} for m in CITY_FACADE_MAT[1:]}


def city_rules_code():
    """
    Wrangle (over prims) that writes i@bld, i@floors and i@facade: from CITY_LOTS (Layout 0, the default), or a
    generated block (Layout 1): each quarter cut into lots along both streets -- 3 to 5 cells (12-20 m) of frontage,
    3 or 4 deep, the last cell of each a 4 m lane (so no two buildings share a wall) --, a lot built with the
    probability Density, taller toward the crossing (Max Floors there, Min Floors at the edge, give or take two), a
    facade variant each; three quarters of the quarters get a secondary street across them (two cells wide), the lots
    beyond it fronting it. Every cell gets i@road: 0 none, 1 the main street, 2 the side street, 3 a secondary street, 4
    a lane. Seed picks another block. The settings are the node's spare parameters (ch()).
    """
    lines = ["x = @P.x", "z = @P.z", "b = 0 * x - 1", "f = 0 * x"]
    for b, x0, x1, z0, z1, fl in CITY_LOTS:
        cond = f"(x >= {x0}) & (x <= {x1}) & (z >= {z0}) & (z <= {z1})"
        lines.append(f"b = where({cond}, {b}, b)")
        lines.append(f"f = where({cond}, {fl}, f)")
    lines.append("fa = 0 * x")
    for b, v in CITY_FACADE.items():
        if v:
            lines.append(f"fa = where(b == {b}, {v}, fa)")
    lines += [
        "# ── a generated block (Layout 1)",
        'layout = chi("layout", 0)',
        'sd = chi("seed", 1) + seed * 17          # (seed: the node\'s rand_seed, e.g. a for-each iteration)',
        'dens = ch("density", 0.85)',
        'fmin = max(1, chi("min_floors", 3))',
        f'fmax = min({CITY_MAX_FLOORS}, max(fmin, chi("max_floors", 12)))',
        "def hh(a):",
        "    v = np.sin(np.asarray(a, np.float64) * 12.9898 + sd * 78.233 + 0.5) * 43758.5453",
        "    return v - np.floor(v)",
        "ax = np.abs(np.asarray(x))",
        "az = np.abs(np.asarray(z))",
        "q = (np.asarray(x) > 0) * 1 + (np.asarray(z) > 0) * 2",
        "# Layout 2 (a block in a town of the open world): no streets of its own -- the roads are the cells the map's",
        "# road mask covers (ext_road), and nothing is built where ext_off says (outside the town, water)",
        "L2 = layout == 2",
        "er = np.asarray(prim(0, \"ext_road\", @primnum), np.float64) + 0 * ax",
        "eo = np.asarray(prim(0, \"ext_off\", @primnum), np.float64) + 0 * ax",
        f"so = 0 if L2 else {CITY_STREET:g}",
        "u = np.floor((ax - so) / 4)              # cells out from the street along x",
        "v = np.floor((az - so) / 4)              # and along z",
        "lot = np.full(ax.shape, -1.0)",
        "dl = np.zeros(ax.shape)",
        "lane = np.zeros(ax.shape, bool)",
        "sroad = np.zeros(ax.shape, bool)",
        "for qq in range(4):",
        "    m = q == qq",
        "    # a secondary street across the quarter (three quarters of them): two cells wide, k cells out from the",
        "    # main street; the lots beyond it front it",
        "    has = (hh(qq * 37 + 5) < 0.75) and not L2",
        "    k = 4 + int(hh(qq * 53 + 1) * 3)",
        "    vv = v[m]",
        "    sr = has & (vv >= k) & (vv < k + 2)",
        "    beyond = has & (vv >= k + 2)",
        "    v2 = np.where(beyond, vv - (k + 2), vv)",
        "    off = np.where(beyond, k + 2, 0)",
        "    wu = [3 + int(hh(qq * 101 + k_ * 7.3) * 3) for k_ in range(12)]      # frontages: 3-5 cells",
        "    cu = np.cumsum(wu)",
        "    iu = np.searchsorted(cu, u[m], side='right')",
        "    iv = np.zeros(vv.shape, np.int64)",
        "    lv = np.zeros(vv.shape, bool)",
        "    sv = np.zeros(vv.shape)",
        "    for r_ in (0, 1):",
        "        wv = [3 + int(hh(qq * 211 + r_ * 97 + k_ * 5.1) * 2) for k_ in range(12)]   # depths: 3-4 cells",
        "        cv = np.cumsum(wv)",
        "        mr = beyond == (r_ == 1)",
        "        ivr = np.searchsorted(cv, v2[mr], side='right')",
        "        iv[mr] = ivr + r_ * 100",
        "        lv[mr] = v2[mr] == cv[ivr] - 1",
        "        sv[mr] = np.concatenate([[0], cv])[ivr]",
        "    lot[m] = qq * 1000 + iu * 200 + iv",
        "    lane[m] = ((u[m] == cu[iu] - 1) | lv) & ~sr       # the last cell of a lot: a lane",
        "    sroad[m] = sr",
        "    su = np.concatenate([[0], cu])[iu]",
        f"    dl[m] = np.sqrt(({CITY_STREET:g} + 4 * su + 8) ** 2 + ({CITY_STREET:g} + 4 * (sv + off) + 8) ** 2)",
        "# Layout 2 has no crossing between the quarters: a lane along the positive side of each axis keeps them apart",
        "lane = lane | (L2 & (((np.asarray(x) > 0) & (ax < 4)) | ((np.asarray(z) > 0) & (az < 4))))",
        f"on = ((ax > so) & (az > so) | L2) & ~lane & ~sroad & (er < 0.5) & (eo < 0.5) & (hh(lot * 0.37 + 0.11) < dens)",
        "# a town block with nowhere to build (all of it road, steep or wet) keeps one small building at its",
        "# middle, so what follows always has a building to work on",
        "if L2 and not on.any():",
        "    on = np.zeros(ax.shape, bool)",
        "    on[int(np.argmin(dl + 1e6 * (er >= 0.5) + 1e3 * (eo >= 0.5)))] = True",
        "near = 1 - np.clip((dl - 14) / 46, 0, 1)",
        "gf = np.clip(np.round(fmin + (fmax - fmin) * near * near * (3 - 2 * near) + (hh(lot * 1.7) - 0.5) * 4), fmin, fmax)",
        "gfa = np.floor(hh(lot * 2.3 + 0.9) * 4)",
        "ids = np.unique(lot[on])",
        "gb = np.where(on, np.searchsorted(ids, lot), -1)",
        "b = where(layout >= 1, gb, b)",
        "f = where(layout >= 1, np.where(on, gf, 0), f)",
        "fa = where(layout >= 1, np.where(on, gfa, 0), fa)",
        "# the road each cell is (0 none; 1 the main street, 2 the side street; Layout 1: 3 a secondary street, 4 a lane)",
        f"rd = np.where(np.asarray(az) < {CITY_STREET:g}, 1, np.where(np.asarray(ax) < {CITY_STREET:g}, 2, 0))",
        "rd = np.where((layout == 1) & (rd == 0) & sroad, 3, np.where((layout == 1) & (rd == 0) & lane, 4, rd))",
        "rd = np.where(L2, np.where(er >= 0.5, 1, np.where(lane & (eo < 0.5), 4, 0)), rd)",
        "i@road = rd",
        "i@bld = where(b < 0, -1, b)",
        "i@floors = where(b < 0, 0, f)",
        "i@facade = fa",
    ]
    return "\n".join(lines)


def city_cell_code():
    """Wrangle code: cell(x, z, name) -- the value of a prim attribute of the 4 m rules grid (the second input) in
    the cell under (x, z), -1 outside the grid. The grid's prims run along x, then z."""
    nx, nz = CITY_GRID["cols"] - 1, CITY_GRID["rows"] - 1
    gx, gz = CITY_GRID["size_x"] / 2, CITY_GRID["size_z"] / 2
    return (
        "def cell(x, z, name):\n"
        f"    i = np.floor((np.asarray(x, np.float64) + {gx:g}) / 4)\n"
        f"    j = np.floor((np.asarray(z, np.float64) + {gz:g}) / 4)\n"
        f"    ok = (i >= 0) & (i < {nx}) & (j >= 0) & (j < {nz})\n"
        f"    v = np.asarray(prim(1, name, np.where(ok, j * {nx} + i, 0).astype(np.int64)), np.float64).reshape(ok.shape)\n"
        "    return np.where(ok, v, -1.0)\n")


KIT_TEXTURES = ("basecolor = ../../materials/T_{material}_BaseColor.png\n"
                "normal = ../../materials/T_{material}_Normal_GL.png\n"
                "orm = ../../materials/T_{material}_ORM.png")


def _kit_helpers(g):
    """The kit's building blocks (boxes, cuts, material tags, merges, named pieces) on graph g."""
    def box(col, title, sx, sy, sz, cx, cy, cz, rx=0.0):
        return col("PCG_Box", title=title, size_x=sx, size_y=sy, size_z=sz,
                   cx=cx, cy=cy, cz=cz, rx=rx)

    def cut(col, title, a, b):
        n = col("PCG_Boolean", title=title, operation="subtract")
        g.link(a, "geo", n, "a")
        g.link(b, "geo", n, "b")
        return n

    def tag(col, node, mat):
        n = col("PCG_Wrangle", title=f"→ {mat}", run_over="prim",
                code=f's@material = "{mat}"')
        g.link(node, "geo", n, "geo")
        return n

    def merge_all(col, title, nodes):
        """Merge any number of inputs (Merge takes 6: chain them)."""
        cur, rest = None, list(nodes)
        if len(rest) == 1:
            return rest[0]
        while rest:
            m = col("PCG_Merge", title=title)
            k = 1
            if cur is not None:
                g.link(cur, "geo", m, "geo1")
                k = 2
            take, rest = rest[:7 - k], rest[7 - k:]
            for i, p_ in enumerate(take):
                g.link(p_, "geo", m, f"geo{k + i}")
            cur = m
        return cur

    def boxes(col, title, mat, specs):
        """Several boxes (sx, sy, sz, cx, cy, cz[, rx]) as one part with one material."""
        bs = [box(col, f"{title} {i + 1}" if len(specs) > 1 else title, *sp) for i, sp in enumerate(specs)]
        return tag(col, merge_all(col, title, bs), mat)

    def repeat(col, title, mat, size, pts):
        """One small box copied onto a row of points (balusters, dentils)."""
        b_ = box(col, title + ": one", *size, 0.0, 0.0, 0.0)
        ad = col("PCG_Add", title=title + ": positions", points="\n".join(f"{x:.3f} {y:.3f} {z:.3f}" for x, y, z in pts))
        cp = col("PCG_CopyToPoints", title=title)
        g.link(b_, "geo", cp, "source")
        g.link(ad, "geo", cp, "points")
        return tag(col, cp, mat)

    def piece(col, name, parts):
        m = merge_all(col, name, parts)
        n = col("PCG_Wrangle", title=f"Name {name}", run_over="prim",
                code=f's@name = "{name}"')
        g.link(m, "geo", n, "geo")
        return n

    return box, cut, tag, merge_all, boxes, repeat, piece


def city_kit(g, K1, K2, K3, K4, A, folder="pcg/assets/kit"):
    """
    The modular building kit (CITY_KIT), built in columns K1..K4, with its LODs and UCX collision (column A),
    exported as one glb per piece into folder. Returns (kc: the kit library with preview colours, kall: the
    pieces' LOD chains and hulls as exported).
    """
    box, cut, tag, merge_all, boxes, repeat, piece = _kit_helpers(g)
    # ── Shared parts. Convention: the facade face is z = 0, the wall goes back to z = -0.3; glass and door leaves sit
    #    in the reveal at z = -0.2, so the openings have 20 cm deep reveals
    wall = box(K1, "Wall panel 4 × 3.5 × 0.3", 4.0, 3.5, 0.3, 0.0, 1.75, -0.15)
    band = tag(K1, box(K1, "Floor band", 4.0, 0.22, 0.1, 0.0, 3.39, 0.05), "M_Trim")
    plain = piece(K1, "Wall_Plain", [tag(K1, wall, "M_Wall"), band])
    # Window: 1.6 × 1.9 opening, stone surround, lintel with keystone, sill; a painted frame with a mullion and transom
    wh = box(K1, "Window opening", 1.6, 1.9, 1.0, 0.0, 1.95, -0.15)
    w1 = tag(K1, cut(K1, "Wall − window opening", wall, wh), "M_Wall")
    fr = cut(K2, "Window surround", box(K2, "Window surround outer", 1.8, 2.1, 0.16, 0.0, 1.95, -0.08),
             box(K2, "Window surround inner", 1.6, 1.9, 1.0, 0.0, 1.95, 0.0))
    frt = tag(K2, fr, "M_Trim")
    gl = tag(K2, box(K2, "Glass", 1.6, 1.9, 0.02, 0.0, 1.95, -0.2), "M_Glass")
    sill = tag(K2, box(K2, "Sill", 1.9, 0.08, 0.24, 0.0, 0.97, 0.06), "M_Trim")
    lint = boxes(K2, "Lintel + keystone", "M_Trim", [(2.0, 0.2, 0.08, 0.0, 3.1, 0.04),
                                                      (0.24, 0.26, 0.1, 0.0, 3.08, 0.05)])
    wfr = boxes(K2, "Window frame, mullion, transom (painted)", "M_Trim", [
        (1.6, 0.07, 0.08, 0.0, 2.865, -0.19), (1.6, 0.07, 0.08, 0.0, 1.035, -0.19),
        (0.07, 1.9, 0.08, -0.765, 1.95, -0.19), (0.07, 1.9, 0.08, 0.765, 1.95, -0.19),
        (0.06, 1.76, 0.07, 0.0, 1.95, -0.19), (1.46, 0.06, 0.07, 0.0, 2.35, -0.19)])
    window = piece(K2, "Wall_Window", [w1, band, frt, gl, sill, lint, wfr])
    # Door / balcony door (same 1.4 × 2.6 opening)
    dh = box(K2, "Door opening", 1.4, 2.6, 1.0, 0.0, 1.3, -0.15)
    w2 = tag(K2, cut(K2, "Wall − door opening", wall, dh), "M_Wall")
    leaf = tag(K3, box(K3, "Door leaf", 1.36, 2.56, 0.06, 0.0, 1.28, -0.22), "M_Door")
    panels = boxes(K3, "Door panels (raised 3 cm)", "M_Door", [
        (0.5, 0.9, 0.03, -0.3, 0.75, -0.175), (0.5, 0.9, 0.03, 0.3, 0.75, -0.175),
        (0.5, 1.1, 0.03, -0.3, 1.9, -0.175), (0.5, 1.1, 0.03, 0.3, 1.9, -0.175)])
    casing = boxes(K3, "Door casing", "M_Trim", [
        (0.14, 2.67, 0.08, -0.77, 1.335, 0.04), (0.14, 2.67, 0.08, 0.77, 1.335, 0.04),
        (1.68, 0.14, 0.08, 0.0, 2.67, 0.04)])
    # canopy on two diagonal brackets (wall at y 2.3 → canopy underside 0.65 m out)
    canopy = boxes(K3, "Canopy + brackets", "M_Metal", [
        (2.0, 0.12, 0.8, 0.0, 2.9, 0.4), (0.06, 0.06, 0.82, -0.85, 2.57, 0.32, 40.0),
        (0.06, 0.06, 0.82, 0.85, 2.57, 0.32, 40.0), (0.04, 0.04, 0.16, 0.5, 1.1, -0.11)])
    door = piece(K3, "Wall_Door", [w2, band, leaf, panels, casing, canopy])
    bgl = tag(K3, box(K3, "Balcony door glass", 1.4, 2.6, 0.02, 0.0, 1.3, -0.2), "M_Glass")
    bfr = boxes(K3, "Balcony door frame", "M_Metal", [
        (0.07, 2.6, 0.08, -0.665, 1.3, -0.19), (0.07, 2.6, 0.08, 0.665, 1.3, -0.19),
        (1.4, 0.07, 0.08, 0.0, 2.565, -0.19), (0.06, 2.5, 0.07, 0.0, 1.3, -0.19),
        (1.3, 0.08, 0.07, 0.0, 0.9, -0.19)])
    slab = tag(K3, box(K3, "Balcony slab", 3.0, 0.16, 1.2, 0.0, 0.08, 0.6), "M_Trim")
    # railing 1 m above the slab: rails and corner posts, 12 cm balusters on the front and both sides
    rails = boxes(K3, "Railing: rails and posts", "M_Metal", [
        (3.0, 0.05, 0.06, 0.0, 1.14, 1.15), (3.0, 0.04, 0.04, 0.0, 0.22, 1.15),
        (0.06, 0.05, 1.12, -1.47, 1.14, 0.6), (0.06, 0.05, 1.12, 1.47, 1.14, 0.6),
        (0.04, 0.04, 1.12, -1.47, 0.22, 0.6), (0.04, 0.04, 1.12, 1.47, 0.22, 0.6),
        (0.06, 1.0, 0.06, -1.47, 0.66, 1.15), (0.06, 1.0, 0.06, 1.47, 0.66, 1.15)])
    bal = repeat(K3, "Balusters", "M_Metal", (0.02, 0.9, 0.02),
                 [(-1.38 + 0.12 * i, 0.69, 1.15) for i in range(24)]
                 + [(sx_, 0.69, 0.12 * i + 0.06) for sx_ in (-1.47, 1.47) for i in range(9)])
    balcony = piece(K3, "Wall_Balcony", [w2, band, bgl, bfr, slab, rails, bal])
    # Shopfront: 3.4 × 2.8 opening, stall riser, metal frame in three bays with a transom, sloping awning, sign
    sh = box(K4, "Shopfront opening", 3.4, 2.8, 1.0, 0.0, 1.5, -0.15)
    w3 = tag(K4, cut(K4, "Wall − shopfront opening", wall, sh), "M_Wall")
    sgl = tag(K4, box(K4, "Shop window", 3.4, 2.8, 0.02, 0.0, 1.5, -0.2), "M_Glass")
    riser = tag(K4, box(K4, "Stall riser", 3.4, 0.5, 0.2, 0.0, 0.35, -0.15), "M_Trim")
    sfr = boxes(K4, "Shopfront frame, mullions, transom", "M_Metal", [
        (0.08, 2.8, 0.1, -1.66, 1.5, -0.2), (0.08, 2.8, 0.1, 1.66, 1.5, -0.2),
        (3.4, 0.08, 0.1, 0.0, 2.86, -0.2), (3.4, 0.06, 0.1, 0.0, 0.63, -0.2),
        (0.06, 2.2, 0.08, -0.567, 1.73, -0.2), (0.06, 2.2, 0.08, 0.567, 1.73, -0.2),
        (3.24, 0.06, 0.08, 0.0, 2.3, -0.2)])
    # the awning in its own slot (no texture: a canvas colour per shop in the preview, a material in the engine)
    awn = tag(K4, box(K4, "Awning (20° slope)", 3.4, 0.03, 0.9, 0.0, 2.72, 0.42, 20.0), "Awning")
    sign = tag(K4, box(K4, "Sign", 3.2, 0.35, 0.12, 0.0, 3.1, 0.06), "M_Sign")
    # the sign's lettering: SHOP in a 3 x 5 block font, 5.5 cm pixels raised 1.5 cm off the panel (its own slot, no
    # texture: a colour per shop in the preview)
    font_ = {"S": ("###", "#..", "###", "..#", "###"), "H": ("#.#", "#.#", "###", "#.#", "#.#"),
             "O": ("###", "#.#", "#.#", "#.#", "###"), "P": ("###", "#.#", "###", "#..", "#..")}
    px_, word_ = 0.055, "SHOP"
    x0_ = -(len(word_) * 4 - 1) * px_ / 2 + px_ / 2
    lpts_ = [(x0_ + (4 * li_ + c_) * px_, 3.1 + (2 - r_) * px_, 0.127)
             for li_, ch_ in enumerate(word_) for r_, row_ in enumerate(font_[ch_]) for c_, v_ in enumerate(row_)
             if v_ == "#"]
    letters = repeat(K4, "Sign lettering (SHOP)", "Lettering", (px_, px_, 0.015), lpts_)
    shop = piece(K4, "Wall_Shopfront", [w3, band, sgl, riser, sfr, awn, sign, letters])
    # Pillar with a plinth and a capital; cornice as fascia + bed moulding + dentils + bevelled crown; roof
    pil = piece(K4, "Corner_Pillar", [boxes(K4, "Corner pillar, plinth, capital", "M_Trim", [
        (0.6, 3.5, 0.6, 0.0, 1.75, 0.0), (0.7, 0.45, 0.7, 0.0, 0.225, 0.0), (0.72, 0.16, 0.72, 0.0, 3.42, 0.0)])])
    crown = K4("PCG_PolyBevel", title="Cornice crown bevel", distance=0.03)
    g.link(box(K4, "Cornice crown", 4.0, 0.12, 0.5, 0.0, 0.44, 0.03), "geo", crown, "geo")
    cor_b = boxes(K4, "Cornice fascia + bed moulding", "M_Trim", [(4.0, 0.3, 0.3, 0.0, 0.15, -0.05),
                                                                  (4.0, 0.08, 0.38, 0.0, 0.34, -0.01)])
    dent = repeat(K4, "Dentils", "M_Trim", (0.08, 0.08, 0.08), [(-1.92 + 0.16 * i, 0.26, 0.14) for i in range(25)])
    cornice = piece(K4, "Roof_Cornice", [tag(K4, crown, "M_Trim"), cor_b, dent])
    roof = piece(K4, "Roof_Flat", [tag(K4, box(K4, "Roof panel", 4.0, 0.3, 4.0, 0.0, -0.15, 0.0),
                                       "M_RoofFlat")])
    # pcg123 ── Paired windows (render facades): two 0.9 × 1.9 openings, plain reveals, one long sill, a head band
    wph = merge_all(K1, "Two window openings", [box(K1, "Window opening L", 0.9, 1.9, 1.0, -0.95, 1.95, -0.15),
                                                box(K1, "Window opening R", 0.9, 1.9, 1.0, 0.95, 1.95, -0.15)])
    wp1 = tag(K1, cut(K1, "Wall − two openings", wall, wph), "M_Wall")
    wpg = boxes(K1, "Paired glass", "M_Glass", [(0.9, 1.9, 0.02, -0.95, 1.95, -0.2),
                                                 (0.9, 1.9, 0.02, 0.95, 1.95, -0.2)])
    wpt = boxes(K1, "Paired sill, head band, jambs", "M_Trim", [
        (3.0, 0.08, 0.22, 0.0, 0.96, 0.05), (3.1, 0.14, 0.06, 0.0, 3.0, 0.03),
        (0.09, 1.9, 0.06, -1.445, 1.95, 0.03), (0.09, 1.9, 0.06, 1.445, 1.95, 0.03),
        (0.14, 1.9, 0.06, 0.0, 1.95, 0.03)])
    wpf = boxes(K1, "Paired frames (painted)", "M_Metal", [
        (0.05, 1.9, 0.06, -0.95, 1.95, -0.19), (0.05, 1.9, 0.06, 0.95, 1.95, -0.19),
        (0.9, 0.05, 0.06, -0.95, 2.4, -0.19), (0.9, 0.05, 0.06, 0.95, 2.4, -0.19)])
    pair = piece(K1, "Wall_WindowPair", [wp1, band, wpg, wpt, wpf])
    # Rooftop plant (pivot on the roof surface): a condenser unit with two fans, and a water tank on legs
    unit = piece(K4, "Roof_Unit", [
        boxes(K4, "Unit casing + base frame", "M_Trim", [(1.7, 0.8, 1.0, 0.0, 0.52, 0.0),
                                                       (1.9, 0.12, 1.15, 0.0, 0.06, 0.0)]),
        boxes(K4, "Fan rings + duct", "M_Metal", [(0.62, 0.06, 0.62, -0.42, 0.95, 0.0),
                                                  (0.62, 0.06, 0.62, 0.42, 0.95, 0.0),
                                                  (0.3, 0.3, 0.9, 0.7, 0.3, -0.85)])])
    tk_b = K4("PCG_Tube", title="Tank body", radius1=0.8, radius2=0.8, height=1.8, cols=20, rows=2, caps=True,
              center_y=1.6)
    tk_t = K4("PCG_Tube", title="Tank lid (cone)", radius1=0.85, radius2=0.08, height=0.45, cols=20, rows=2,
              caps=True, center_y=2.72)
    tank = piece(K4, "Roof_Tank", [tag(K4, merge_all(K4, "Tank", [tk_b, tk_t]), "M_Roof"),
                                   boxes(K4, "Tank legs + ring", "M_Metal", [
                                       (0.1, 0.75, 0.1, 0.5, 0.375, 0.5), (0.1, 0.75, 0.1, -0.5, 0.375, 0.5),
                                       (0.1, 0.75, 0.1, 0.5, 0.375, -0.5), (0.1, 0.75, 0.1, -0.5, 0.375, -0.5),
                                       (1.2, 0.08, 1.2, 0.0, 0.72, 0.0)])])
    # Stair / lift core on the roofs of tall buildings (pivot on the roof surface): rendered walls, a door, an
    # overhanging slab with a parapet coping, a vent
    ph_w = box(K4, "Core walls 3.6 × 3.0 × 3.6", 3.6, 3.0, 3.6, 0.0, 1.5, 0.0)
    ph_d = box(K4, "Core door opening", 1.1, 2.2, 0.6, 0.0, 1.1, 1.8)
    ph_c = tag(K4, cut(K4, "Core walls − door", ph_w, ph_d), "M_Wall")
    ph_l = tag(K4, box(K4, "Core door leaf", 1.1, 2.2, 0.04, 0.0, 1.1, 1.62), "M_Door")
    ph_s = boxes(K4, "Core roof slab + coping", "M_Trim", [(3.9, 0.2, 3.9, 0.0, 3.1, 0.0),
                                                          (1.4, 0.12, 0.5, 0.0, 2.3, 1.95)])
    ph_v = boxes(K4, "Core vent", "M_Metal", [(0.5, 0.6, 0.5, 0.9, 3.5, -0.9)])
    pent = piece(K4, "Roof_Penthouse", [ph_c, ph_l, ph_s, ph_v])
    # Round corner bay for the corners on the crossing (pivot at the corner, at the floor; +Z out of the corner): a
    # rendered drum through each storey with a window, a sill and the floor band round it
    cb_d = K4("PCG_Tube", title="Bay drum", radius1=1.25, radius2=1.25, height=3.5, cols=24, rows=2, caps=True,
              center_y=1.75)
    cb_w = tag(K4, cut(K4, "Bay drum − window", cb_d, box(K4, "Bay window opening", 1.0, 1.9, 1.2, 0.0, 1.95, 1.2)),
               "M_Wall")
    cb_g = tag(K4, box(K4, "Bay glass", 1.0, 1.9, 0.02, 0.0, 1.95, 1.0), "M_Glass")
    cb_b = K4("PCG_Tube", title="Bay floor band", radius1=1.32, radius2=1.32, height=0.22, cols=24, rows=2,
              caps=True, center_y=3.39)
    cb_t = tag(K4, merge_all(K4, "Bay band + sill", [cb_b, box(K4, "Bay sill", 1.1, 0.08, 0.3, 0.0, 0.97, 1.25)]),
               "M_Trim")
    bay = piece(K4, "Corner_Bay", [cb_w, cb_g, cb_t])
    # The bay's ground floor as a corner shop: the drum opened by a glazed door on the diagonal, a sign band round it
    cs_w = tag(K4, cut(K4, "Bay drum − shop door", cb_d, box(K4, "Corner shop door opening", 1.3, 2.5, 1.2, 0.0, 1.25,
                                                              1.2)), "M_Wall")
    cs_g = tag(K4, box(K4, "Corner shop door glass", 1.3, 2.5, 0.02, 0.0, 1.25, 1.0), "M_Glass")
    cs_s = K4("PCG_Tube", title="Corner shop sign band", radius1=1.3, radius2=1.3, height=0.4, cols=24, rows=2,
              caps=True, center_y=2.9)
    cs_t = tag(K4, cs_s, "M_Sign")
    cs_f = boxes(K4, "Corner shop door frame", "M_Metal", [(1.4, 0.08, 0.1, 0.0, 2.52, 1.06),
                                                           (0.08, 2.5, 0.1, -0.68, 1.25, 1.06),
                                                           (0.08, 2.5, 0.1, 0.68, 1.25, 1.06)])
    bayshop = piece(K4, "Corner_BayShop", [cs_w, cs_g, cs_t, cs_f, tag(K4, cb_b, "M_Trim")])
    # Window box for the street windows (pivot on the facade at the sill; it hangs out in +Z): a painted trough
    # with planting (its own slot, no texture: a green per box in the preview)
    fbx = piece(K3, "Prop_FlowerBox", [
        boxes(K3, "Window box trough", "M_Trim", [(1.5, 0.26, 0.3, 0.0, 0.13, 0.17)]),
        boxes(K3, "Window box planting", "Planting", [(1.4, 0.22, 0.24, 0.0, 0.37, 0.17)])])
    # Curtain wall (the modern facade variant): a storey of glazing over a metal spandrel, four bays of mullions
    # standing proud, a transom at the top; the 30 cm wall depth is the spandrel's
    cw_s = boxes(K1, "Curtain spandrel + head", "M_Metal", [(4.0, 0.6, 0.3, 0.0, 0.3, -0.15),
                                                            (4.0, 0.1, 0.3, 0.0, 3.45, -0.15)])
    cw_g = tag(K1, box(K1, "Curtain glass", 4.0, 2.8, 0.04, 0.0, 2.0, -0.06), "M_Glass")
    cw_m = boxes(K1, "Curtain mullions + transom", "M_Metal", [
        (0.08, 3.5, 0.14, x_, 1.75, 0.03) for x_ in (-1.96, -0.65, 0.65, 1.96)] + [(4.0, 0.08, 0.12, 0.0, 2.45, 0.02)])
    curtain = piece(K1, "Wall_Curtain", [cw_s, cw_g, cw_m])
    # Arcade (ground floor of the buff-brick buildings on the main street): a round-arched front 1.5 m out from
    # the facade on its own piers, a vaulted-over walk under a slab, the shop window in the wall behind
    ar_f = box(K2, "Arcade front", 4.0, 3.5, 0.35, 0.0, 1.75, 1.325)
    ar_o = merge_all(K2, "Arch opening", [K2("PCG_Tube", title="Arch round", radius1=1.45, radius2=1.45, height=1.0,
                                             cols=24, rows=2, caps=True, orientation="z", center_y=1.9, center_z=1.3),
                                          box(K2, "Arch jambs", 2.9, 1.95, 1.0, 0.0, 0.95, 1.3)])
    ar_a = tag(K2, cut(K2, "Arcade front − arch", ar_f, ar_o), "M_Wall")
    ar_w = tag(K2, cut(K2, "Back wall − shop window", wall, box(K2, "Shop window opening", 3.0, 2.5, 1.0, 0.0, 1.45,
                                                                -0.15)), "M_Wall")
    ar_g = tag(K2, box(K2, "Arcade shop glass", 3.0, 2.5, 0.02, 0.0, 1.45, -0.2), "M_Glass")
    ar_t = boxes(K2, "Arcade slab + imposts", "M_Trim", [(4.0, 0.2, 1.15, 0.0, 3.4, 0.575),
                                                         (0.6, 0.15, 0.45, -1.7, 1.95, 1.325),
                                                         (0.6, 0.15, 0.45, 1.7, 1.95, 1.325)])
    ar_m = boxes(K2, "Shop window frame", "M_Metal", [(3.0, 0.06, 0.08, 0.0, 2.67, -0.19),
                                                     (0.06, 2.5, 0.08, 0.0, 1.45, -0.19)])
    arcade = piece(K2, "Wall_Arcade", [ar_a, ar_w, ar_g, ar_t, ar_m])
    # Air-conditioning unit for the back walls (pivot on the facade at the unit's foot; it hangs out in +Z on two
    # brackets)
    acu = piece(K3, "Prop_ACUnit", [
        boxes(K3, "AC casing", "M_Trim", [(0.9, 0.6, 0.32, 0.0, 0.36, 0.22)]),
        boxes(K3, "AC grille + brackets", "M_Metal", [(0.5, 0.44, 0.02, -0.12, 0.36, 0.385),
                                                      (0.05, 0.05, 0.4, -0.35, 0.025, 0.2),
                                                      (0.05, 0.05, 0.4, 0.35, 0.025, 0.2)])])
    # Pitched roofs for the low buildings (pivot at the eaves' middle; the ridge runs along X): one 4 m length of a
    # gable roof (tiles on a 1.6 m ridge, an 8 cm ridge cap), the brick gable end under it, a dormer
    gbx = box(K3, "Gable roof block", 4.0, 1.6, 4.4, 0.0, 0.8, 0.0)
    gbr = K3("PCG_Wrangle", title="Gable: draw the top to the ridge", code="@P.z = where(@P.y > 0.8, @P.z * 0.02, @P.z)")
    g.link(gbx, "geo", gbr, "geo")
    gable = piece(K3, "Roof_Gable", [tag(K3, gbr, "M_Roof")])
    gex = box(K3, "Gable end block", 4.0, 1.6, 0.3, 0.0, 0.8, -0.12)
    ger = K3("PCG_Wrangle", title="Gable end: draw the top to the ridge", code="@P.x = where(@P.y > 0.8, @P.x * 0.02, @P.x)")
    g.link(gex, "geo", ger, "geo")
    gable_end = piece(K3, "Roof_GableEnd", [tag(K3, ger, "M_Wall")])
    dm_b = tag(K3, cut(K3, "Dormer − window", box(K3, "Dormer cheeks", 1.3, 1.2, 1.4, 0.0, 0.6, 0.0),
                       box(K3, "Dormer window opening", 0.8, 0.8, 0.6, 0.0, 0.62, 0.7)), "M_Trim")
    dm_g = tag(K3, box(K3, "Dormer glass", 0.8, 0.8, 0.02, 0.0, 0.62, 0.55), "M_Glass")
    dm_r = tag(K3, box(K3, "Dormer roof", 1.5, 0.12, 1.6, 0.0, 1.26, 0.05), "M_Roof")
    dormer = piece(K3, "Roof_Dormer", [dm_b, dm_g, dm_r])
    # Roof terrace: timber decking over the cell, planters along two edges; an antenna mast with a dish
    deck = piece(K3, "Roof_Deck", [
        tag(K3, box(K3, "Decking", 3.8, 0.1, 3.8, 0.0, 0.05, 0.0), "M_Door"),
        boxes(K3, "Planters", "M_Trim", [(3.8, 0.5, 0.5, 0.0, 0.35, -1.65), (0.5, 0.5, 2.9, -1.65, 0.35, 0.3)])])
    ant = piece(K3, "Roof_Antenna", [boxes(K3, "Mast, crossbars, dish", "M_Metal", [
        (0.08, 3.2, 0.08, 0.0, 1.6, 0.0), (1.2, 0.04, 0.04, 0.0, 2.6, 0.0), (0.8, 0.04, 0.04, 0.0, 3.0, 0.0),
        (0.6, 0.6, 0.06, 0.0, 1.8, 0.25), (0.5, 0.3, 0.5, 0.0, 0.15, 0.0)])])
    # Balcony with a glass balustrade (the second balcony style): the same door and slab, a frameless frosted glass
    # panel on three sides under a slim metal handrail (the panels in their own slot: Glass_Frosted)
    gbal = piece(K3, "Wall_BalconyGlass", [w2, band, bgl, bfr, slab,
                                            boxes(K3, "Glass balustrade (frosted, its own slot)", "Glass_Frosted", [
                                                (3.0, 1.0, 0.02, 0.0, 0.66, 1.17), (0.02, 1.0, 1.1, -1.49, 0.66, 0.6),
                                                (0.02, 1.0, 1.1, 1.49, 0.66, 0.6)]),
                                            boxes(K3, "Handrail", "M_Metal", [
                                                (3.04, 0.04, 0.06, 0.0, 1.18, 1.17), (0.06, 0.04, 1.12, -1.49, 1.18, 0.6),
                                                (0.06, 0.04, 1.12, 1.49, 1.18, 0.6)])])
    # Roof garden: a lawn bed and shrubs in planters over the cell, a bench and a path of pavers
    rgd = piece(K3, "Roof_Garden", [
        boxes(K3, "Garden beds (kerbs)", "M_Trim", [(3.6, 0.35, 0.2, 0.0, 0.175, -1.7), (3.6, 0.35, 0.2, 0.0, 0.175, 1.7),
                                                    (0.2, 0.35, 3.2, -1.7, 0.175, 0.0)]),
        boxes(K3, "Garden lawn and shrubs", "Planting", [(3.2, 0.3, 1.4, -0.1, 0.15, -0.85),
                                                          (0.9, 0.7, 0.9, -1.1, 0.5, 1.0), (0.7, 0.6, 0.7, 0.4, 0.45, 1.1)]),
        boxes(K3, "Path pavers", "M_Trim", [(1.2, 0.06, 3.2, 1.2, 0.03, 0.0)]),
        boxes(K3, "Bench", "M_Door", [(1.2, 0.06, 0.45, 1.2, 0.45, 1.2), (1.2, 0.45, 0.06, 1.2, 0.7, 1.42)])])
    # Fire escape (one storey of it, stacked up the back of a building): a grated landing at the storey's floor, its
    # railing, hangers to the wall above it, and the stair up to the next landing along its outer half
    fes = piece(K3, "Prop_FireEscape", [
        boxes(K3, "Fire escape landing", "M_Metal", [(3.6, 0.06, 1.1, 0.0, 0.03, 0.62)]),
        boxes(K3, "Fire escape hangers", "M_Metal", [(0.05, 1.6, 0.05, x_, 0.8, 0.05) for x_ in (-1.7, 1.7)]
              + [(0.05, 0.05, 1.1, x_, 1.58, 0.6) for x_ in (-1.7, 1.7)]),
        boxes(K3, "Fire escape railing", "M_Metal", [
            (3.6, 0.04, 0.04, 0.0, 1.0, 1.16), (0.04, 0.04, 1.1, -1.78, 1.0, 0.62), (0.04, 0.04, 1.1, 1.78, 1.0, 0.62)]
            + [(0.02, 1.0, 0.02, -1.7 + 0.2 * i, 0.5, 1.16) for i in range(18)]),
        boxes(K3, "Fire escape stair (up to the next landing)", "M_Metal",
              [(0.24, 0.03, 0.5, -1.4 + 0.28 * i, 0.32 * (i + 1), 0.85) for i in range(11)]
              + [(0.04, 3.5, 0.04, x_, 1.75, 1.12) for x_ in (-1.6, 1.6)])])
    lib = A("PCG_Merge", title="Kit library (26 pieces)")
    for i, p in enumerate((plain, window, door, balcony, shop, pil)):
        g.link(p, "geo", lib, f"geo{i + 1}")
    lib2 = A("PCG_Merge", title="Kit library (cont.)")
    g.link(lib, "geo", lib2, "geo1")
    g.link(cornice, "geo", lib2, "geo2")
    g.link(roof, "geo", lib2, "geo3")
    g.link(pair, "geo", lib2, "geo4")
    g.link(unit, "geo", lib2, "geo5")
    g.link(tank, "geo", lib2, "geo6")
    lib3 = A("PCG_Merge", title="Kit library (cont.)")
    g.link(lib2, "geo", lib3, "geo1")
    g.link(pent, "geo", lib3, "geo2")
    g.link(bay, "geo", lib3, "geo3")
    g.link(curtain, "geo", lib3, "geo4")
    g.link(arcade, "geo", lib3, "geo5")
    g.link(acu, "geo", lib3, "geo6")
    lib4 = A("PCG_Merge", title="Kit library (cont.)")
    g.link(lib3, "geo", lib4, "geo1")
    for i, p in enumerate((gable, gable_end, dormer, deck, ant)):
        g.link(p, "geo", lib4, f"geo{i + 2}")
    lib5 = A("PCG_Merge", title="Kit library (cont.)")
    g.link(lib4, "geo", lib5, "geo1")
    g.link(bayshop, "geo", lib5, "geo2")
    g.link(fbx, "geo", lib5, "geo3")
    g.link(gbal, "geo", lib5, "geo4")
    g.link(rgd, "geo", lib5, "geo5")
    g.link(fes, "geo", lib5, "geo6")
    lib3 = lib5
    uvp = A("PCG_UVProject", title="World-scale box projection (1 UV = 1 m, same density as the material library)",
            mode="box", fit_to_01=False, scale_u=1.0, scale_v=1.0)
    g.link(lib3, "geo", uvp, "geo")
    kc = A("PCG_Wrangle", title="Preview colour (by material)", run_over="prim", code=(
        'm = @material\n'
        '@Cd = where(m == "M_Wall", set(0.66, 0.46, 0.36),'
        ' where(m == "M_Glass", set(0.16, 0.24, 0.32),'
        ' where(m == "M_Door", set(0.30, 0.20, 0.14),'
        ' where(m == "M_Metal", set(0.22, 0.23, 0.25),'
        ' where(m == "M_Roof", set(0.32, 0.32, 0.34),'
        ' where(m == "M_RoofFlat", set(0.36, 0.36, 0.35),'
        ' where(m == "M_Sign", set(0.80, 0.55, 0.20), where(m == "Awning", set(0.55, 0.12, 0.10),'
        ' where(m == "Planting", set(0.20, 0.42, 0.14), where(m == "Lettering", set(0.95, 0.92, 0.82),'
        ' where(m == "Glass_Frosted", set(0.62, 0.70, 0.72), set(0.86, 0.84, 0.79))))))))))))'))
    g.link(uvp, "geo", kc, "geo")
    # pcg: LODs and collision. Every glb holds SM_Kit_<piece>_LOD0 (the piece), _LOD1 (the same without the small
    # parts -- frames, mullions, rails, dentils: faces under 0.1 m²; the outline, openings and glass stay, so the
    # silhouette and the textures match at a distance) and UCX_SM_Kit_<piece>_00 (one convex hull, the common engine
    # collision naming); a .lods.json beside each lists the switch distances
    kas = A("PCG_Wrangle", title="Asset = glb name (SM_Kit_<piece>)", run_over="prim", code=(
        's@asset = sprintf("SM_Kit_%s", @name)\n'
        "s@name = @asset"))
    g.link(kc, "geo", kas, "geo")
    kms = A("PCG_Measure", title="Face areas", measurement="area")
    g.link(kas, "geo", kms, "geo")
    kl1 = A("PCG_Blast", title="LOD1: without the small parts (faces < 0.1 m²)", group="@area < 0.1", cls="prim")
    g.link(kms, "geo", kl1, "geo")
    kl1t = A("PCG_Wrangle", title="LOD1: level 1", run_over="prim", code="i@lod = 1")
    g.link(kl1, "geo", kl1t, "geo")
    klod = A("PCG_LODCreate", title="LOD Create: LOD0 the piece, LOD1 the stripped piece (switch at 40 m)",
             percents="100 100", distances="0 40", preserve_uvs=True, recalculate_normals=True, cusp_angle=30.0)
    g.link(kas, "geo", klod, "geo")
    g.link(kl1t, "geo", klod, "custom")
    kfb = A("PCG_ForEachBegin", title="Each kit piece (by name)", method="fetch_piece", iterate_over="pieces",
            piece_attribute="name")
    g.link(kas, "geo", kfb, "geo")
    kcx = A("PCG_ConvexHull", title="Collision: the piece's convex hull", merge_coplanar_faces=True)
    g.link(kfb, "geo", kcx, "geo")
    kuc = A("PCG_Wrangle", title="Collision: UCX_ naming, the piece's main material", run_over="prim", code=(
        'a = detail(1, "value")                # the piece this iteration (Block Begin\'s value)\n'
        "s@asset = a\n"
        's@name = sprintf("UCX_%s_00", a)\n'
        "# a slot the piece already has (engines ignore the collision's material; the glb keeps its slot set)\n"
        's@material = sprintf("%s", prim(1, "material", 0 * @primnum))'))
    g.link(kcx, "geo", kuc, "geo")
    g.link(kfb, "geo", kuc, "geo1")
    kfe = A("PCG_ForEachEnd", title="All collision hulls", gather="merge")
    g.link(kuc, "geo", kfe, "geo")
    g.link(kfb, "loop", kfe, "loop")
    kall = A("PCG_Merge", title="LODs + collision")
    g.link(klod, "geo", kall, "geo1")
    g.link(kfe, "geo", kall, "geo2")
    kx = A("PCG_ExportMesh", title="Export: one glb per kit piece (LOD0, LOD1, UCX; textures point to the material library)",
           filename=folder + "/{name}", format="glb",
           split_attribute="name", file_attribute="asset", textures=KIT_TEXTURES,
           texture_materials="M_*", lod_manifest=True)
    g.link(kall, "geo", kx, "geo")
    return kc, kall


def modular_block(g, B, C, D, rule):
    """
    The modular city's assembly from a rules grid (rule: the 4 m grid with bld / floors / facade / road per
    cell): setbacks, outlines, slots, the piece rules, pillars and bays, roofs, AC units -- in columns B, C, D.
    Returns a dict of nodes: sbk (the grid after the setbacks), rl (the wall slots), inst (all instance points),
    an (the same with asset = the glb name).
    """
    merge_all = _kit_helpers(g)[3]
    # setbacks: a tall building's street-front row of cells stops a few floors lower than the rest (the tower steps
    # back above it); i@height keeps the building's full height for the rules that go by it
    sbk = B("PCG_Wrangle", title="Setbacks: the street-front row of tall buildings, lower", run_over="prim", code=(
        city_cell_code()
        + 'sb = chi("setback_floors", 3)          # how many floors lower the front row stops (0 = no setbacks)\n'
        + 'smin = chi("setback_min", 9)           # from how many floors a building steps back\n'
        + "x = @P.x\n"
        + "z = @P.z\n"
        + "b = @bld\n"
        + "f = @floors\n"
        + "# the first row of cells along a street (a street cell beside it), the building going on behind it (so it\n"
        + "# has a back part to rise)\n"
        + "fr = 0 * x > 1\n"
        + "for dx, dz in ((4, 0), (-4, 0), (0, 4), (0, -4)):\n"
        + "    r_ = cell(x + dx, z + dz, \"road\")\n"
        + "    fr = fr | (((r_ >= 1) & (r_ <= 3)) & (cell(x - dx, z - dz, \"bld\") == b))\n"
        + "ring = (b >= 0) & (f >= smin) & (sb > 0) & fr\n"
        + "i@height = f\n"
        + "i@setback = where(ring, 1, 0)\n"
        + "i@floors = where(ring, f - sb, f)"))
    g.link(rule, "geo", sbk, "geo")
    g.link(rule, "geo", sbk, "geo1")
    cells = B("PCG_Blast", title="Footprint cells", group="@bld < 0", cls="prim")
    g.link(sbk, "geo", cells, "geo")
    fp0 = B("PCG_Divide", title="Merge into outlines (the full-height part)", group="@setback == 0",
            convex_polygons=False, remove_shared_edges=True)
    g.link(cells, "geo", fp0, "geo")
    fp = B("PCG_Divide", title="Merge into outlines (the set-back front rows)", group="@setback == 1",
           convex_polygons=False, remove_shared_edges=True)
    g.link(fp0, "geo", fp, "geo")
    # ② Extrude → slots
    ms = B("PCG_PolyExtrude", title="Extrude to the max floor count, one division per floor", divide_into="individual",
           distance=CITY_MAX_FLOORS * 3.5, divisions=CITY_MAX_FLOORS, output_front=False, side_group="slot")
    g.link(fp, "geo", ms, "geo")
    ab = B("PCG_Wrangle", title="Mark what exceeds the floor count", run_over="prim",
           code="i@above = @P.y > @floors * 3.5")
    g.link(ms, "geo", ab, "geo")
    mass = B("PCG_Blast", title="Mass", group="@above == 1", cls="prim")
    g.link(ab, "geo", mass, "geo")
    mn = B("PCG_Normal", title="Primitive normal = outward normal", add_to="prim")
    g.link(mass, "geo", mn, "geo")
    slots = C("PCG_ExtractCentroid", title="One point per slot", run_over="primitives",
              method="average_position", output="points", use_transfer=True,
              transfer_attributes="N floors bld facade height")
    g.link(mn, "geo", slots, "geo")
    rl = C("PCG_Wrangle", title="Rules: which piece goes in each slot", code=(
        city_cell_code() +
        "fl = floor(@P.y / 3.5)\n"
        "i@floor = fl\n"
        "@P.y = fl * 3.5                      # pivot at the midpoint of the bottom edge\n"
        "t = normalize(cross(set(0, 1, 0), @N))\n"
        "col = floor(dot(@P, t) / 4 + 0.5)    # which column on the facade (aligned vertically)\n"
        "face = floor(dot(@N, set(1.3, 0, 2.9)) * 10 + 0.5)\n"
        "h = rand(col * 7.31 + @bld * 13.7 + face * 0.37)\n"
        "ox = @P.x + 2 * @N.x                 # 2 m in front of the facade\n"
        "oz = @P.z + 2 * @N.z\n"
        "# the street a facade faces: the road class of the cell in front (1 the main street -- or, in a town of the\n"
        "# open world, any road --, 2 the side street, 3 a secondary street)\n"
        "rf_ = cell(ox, oz, \"road\")\n"
        "main = rf_ == 1\n"
        "side = rf_ == 2\n"
        "sec = rf_ == 3\n"
        "street = main | side | sec\n"
        "# shops: all along the main street; on the side street only near the crossing (within 24 m of it)\n"
        "shop = main | (side & (abs(@P.z) < 24))\n"
        "modern = @facade == 3\n"
        "# render facades: paired windows; modern ones: curtain walls\n"
        "win = where(@facade == 2, \"Wall_WindowPair\", where(modern, \"Wall_Curtain\", \"Wall_Window\"))\n"
        "# one balcony style per building: 0 none, 1 scattered on even floors, 2 bands (every street column, every third floor)\n"
        "bs = floor(rand(@bld * 5.31 + 1.7) * 3)\n"
        "bal = street & ~modern & (fl >= 1) & (((bs == 1) & (h > 0.55) & (fl % 2 == 0)) | ((bs == 2) & (fl % 3 == 2)))\n"
        "# towers (9+ floors) stand on a two-storey podium: the first floor is shopfront too where the ground floor is\n"
        "podium = (@height >= 9) & (fl == 1) & shop\n"
        "# the balconies' railing: iron balusters, or on two buildings in five a glass balustrade\n"
        "balk = where(rand(@bld * 2.71 + 0.3) < 0.4, \"Wall_BalconyGlass\", \"Wall_Balcony\")\n"
        "up_ = where(podium, \"Wall_Shopfront\", where(bal, balk,\n"
        "            where((h < 0.12) & (bs != 2) & ~modern, \"Wall_Plain\", win)))\n"
        "# ground floor: shops (behind an arcade on the main street, for the buff-brick buildings); the rest of the\n"
        "# streets get entrances and windows; the backs doors and plain walls\n"
        "shopk = where(main & (@facade == 1), \"Wall_Arcade\", \"Wall_Shopfront\")\n"
        "ground = where(shop, shopk, where(street, where(h > 0.6, \"Wall_Door\", win),\n"
        "               where(h > 0.78, \"Wall_Door\", \"Wall_Plain\")))\n"
        "# a slot whose front cell is this building and still standing at this floor is inside (where the set-back\n"
        "# front row meets the rest): no wall\n"
        "inside = (cell(ox, oz, \"bld\") == @bld) & (fl < cell(ox, oz, \"floors\"))\n"
        "s@name = where(inside, \"\", where(fl == 0, ground, up_))\n"
        "i@back = where(street, 0, 1)\n"
        "@up = set(0, 1, 0)"))
    g.link(slots, "geo", rl, "geo")
    g.link(sbk, "geo", rl, "geo1")
    rlk = C("PCG_Blast", title="Drop the inside slots", group='@name == ""', cls="point")
    g.link(rl, "geo", rlk, "geo")
    rl = rlk
    top = C("PCG_Blast", title="Top-floor slots", group="@floor != @floors - 1",
            cls="point")
    g.link(rl, "geo", top, "geo")
    cn = C("PCG_Wrangle", title="→ Cornice (above the top floor)", code=(
        's@name = "Roof_Cornice"\n'
        "@P.y += 3.5"))
    g.link(top, "geo", cn, "geo")
    # Corner pillars: points on edges of the extruded mass whose two side normals differ by > 30° (one per floor), without the top ring
    cg = C("PCG_GroupCreate", title="Points on sharp edges", name="corner", cls="point",
           use_edges=True, min_angle=30.0)
    g.link(mass, "geo", cg, "geo")
    pf = C("PCG_AttribPromote", title="Floor count → points", original_name="floors",
           original_class="prim", new_class="point", method="maximum",
           delete_original=False)
    g.link(cg, "geo", pf, "geo")
    cpt = D("PCG_Blast", title="Keep only corner points", group="corner", cls="point",
            keep_selected=True)
    g.link(pf, "geo", cpt, "geo")
    cp2 = D("PCG_Add", title="→ Point cloud (points only)", keep_points=True)
    g.link(cpt, "geo", cp2, "geo")
    cp3 = D("PCG_Blast", title="Remove the top ring", group="@P.y > @floors * 3.5 - 0.1",
            cls="point")
    g.link(cp2, "geo", cp3, "geo")
    cpn = D("PCG_Wrangle", title="→ Corner_Pillar where the building turns a corner; Corner_Bay at the crossing", code=(
        city_cell_code()
        + "# the four cells round this grid point, standing at this storey (built, and tall enough)\n"
        + "y = @P.y + 0.1\n"
        + "def up_(dx, dz):\n"
        + "    return (cell(@P.x + dx, @P.z + dz, \"bld\") >= 0) & (cell(@P.x + dx, @P.z + dz, \"floors\") * 3.5 > y)\n"
        + "a = up_(-2, -2)\nb = up_(2, -2)\nc = up_(-2, 2)\nd = up_(2, 2)\n"
        + "n = a * 1 + b * 1 + c * 1 + d * 1\n"
        + "# a corner: one cell (outside corner) or three (inside corner); two side by side are a flat wall\n"
        + "turn = (n == 1) | (n == 3) | ((n == 2) & (a == d))\n"
        + "# one pillar per point (where the set-back front rows meet the rest two masses share a corner)\n"
        + "key = np.round(np.asarray(@P.x) * 10) * 1e7 + np.round(np.asarray(@P.y) * 10) * 1e3 + np.round(np.asarray(@P.z) * 10)\n"
        + "first = np.zeros(len(key), bool)\n"
        + "first[np.unique(key, return_index=True)[1]] = True\n"
        + "i@keep = where(turn & first, 1, 0)\n"
        + "# an outside corner with a street on both its outer sides (the corners on the crossing): a round corner bay\n"
        + "sx_ = where(a | c, -2.0, 2.0)          # the standing cell's side of the point\n"
        + "sz_ = where(a | b, -2.0, 2.0)\n"
        + "def street(dx, dz):\n"
        + "    r_ = cell(@P.x + dx, @P.z + dz, \"road\")\n"
        + "    return (r_ >= 1) & (r_ <= 3)\n"
        + "cross = (n == 1) & street(-sx_, sz_) & street(sx_, -sz_) & street(-sx_, -sz_)\n"
        + 's@name = where(cross & (@P.y < 0.5), "Corner_BayShop", where(cross, "Corner_Bay", "Corner_Pillar"))\n'
        + "# the building it belongs to (one of the standing cells): its number and facade variant (the bay is rendered)\n"
        + "def pick(name):\n"
        + "    v = [cell(@P.x + dx, @P.z + dz, name) for dx, dz in ((-2, -2), (2, -2), (-2, 2), (2, 2))]\n"
        + "    return where(a, v[0], where(b, v[1], where(c, v[2], v[3])))\n"
        + 'i@bld = pick("bld")\n'
        + 'i@facade = pick("facade")\n'
        + "# the bay faces out of the corner (diagonally into the crossing)\n"
        + "@N = where(cross, normalize(set(-sx_, 0, -sz_)), set(0, 0, 1))\n"
        + "@up = set(0, 1, 0)"))
    g.link(cp3, "geo", cpn, "geo")
    g.link(sbk, "geo", cpn, "geo1")
    cpk_ = D("PCG_Blast", title="Keep the corners", group="@keep == 0", cls="point")
    g.link(cpn, "geo", cpk_, "geo")
    cpn = cpk_
    # Roofs: centres of the footprint cells, raised to the floor height
    rc = D("PCG_ExtractCentroid", title="Roof cell centres", run_over="primitives",
           method="average_position", output="points", use_transfer=True,
           transfer_attributes="floors bld facade height")
    g.link(cells, "geo", rc, "geo")
    rf = D("PCG_Wrangle", title="→ Roof_Flat; Roof_Gable (pitched) on buildings of up to 4 floors", code=(
        "# the building's long axis (from its cells' extent): the ridge runs along it\n"
        "b = np.asarray(@bld).reshape(-1).astype(int) + 1\n"
        "px = np.asarray(@P.x).reshape(-1)\n"
        "pz = np.asarray(@P.z).reshape(-1)\n"
        "n_ = b.max() + 1\n"
        "x0 = np.full(n_, 1e9)\nx1 = np.full(n_, -1e9)\nz0 = np.full(n_, 1e9)\nz1 = np.full(n_, -1e9)\n"
        "np.minimum.at(x0, b, px)\nnp.maximum.at(x1, b, px)\nnp.minimum.at(z0, b, pz)\nnp.maximum.at(z1, b, pz)\n"
        "i@axx = where((x1 - x0)[b] >= (z1 - z0)[b], 1, 0)\n"
        "pitched = @height <= 4\n"
        's@name = where(pitched, "Roof_Gable", "Roof_Flat")\n'
        "@P.y = @floors * 3.5\n"
        "# the gable piece's ridge is its local X: across the building's axis the piece faces along the other one\n"
        "@N = where(pitched & (@axx == 0), set(1, 0, 0), set(0, 0, 1))\n"
        "@up = set(0, 1, 0)"))
    g.link(rc, "geo", rf, "geo")
    rp = D("PCG_Wrangle", title="→ Rooftop plant (some roof cells), a stair core on 8+ floors", code=(
        "h = rand(@ptnum * 3.17 + 0.5)\n"
        "big = @floors >= 5\n"
        "# the stair / lift core: on buildings of 8+ floors, the roof cell nearest the building's middle\n"
        "b = np.asarray(@bld).reshape(-1).astype(int) + 1\n"
        "px = np.asarray(@P.x).reshape(-1)\n"
        "pz = np.asarray(@P.z).reshape(-1)\n"
        "n_ = np.bincount(b, minlength=b.max() + 1).astype(float)\n"
        "mx = np.bincount(b, px, b.max() + 1) / np.maximum(n_, 1)\n"
        "mz = np.bincount(b, pz, b.max() + 1) / np.maximum(n_, 1)\n"
        "d = (px - mx[b]) ** 2 + (pz - mz[b]) ** 2 + np.asarray(rand(@ptnum * 0.73)).reshape(-1) * 1e-3\n"
        "dm = np.full(b.max() + 1, 1e9)\n"
        "np.minimum.at(dm, b, d)\n"
        "stair = (d == dm[b]) & (np.asarray(@height).reshape(-1) >= 8)\n"
        "flat = np.asarray(@name).reshape(-1) == \"Roof_Flat\"\n"
        "# a roof terrace (decking, planters) over every cell of about half the 5-7 floor buildings; a few antennas\n"
        "deck = flat & (@height >= 5) & (@height <= 7) & (rand(b * 2.93 + 0.4) < 0.5)\n"
        "# a roof garden (beds, shrubs, a bench) over every cell of a quarter of the other 3-6 floor flat roofs\n"
        "garden = flat & ~deck & (@height >= 3) & (@height <= 6) & (rand(b * 7.13 + 0.2) < 0.25)\n"
        "ant = (h >= 0.14) & (h < 0.20)\n"
        's@name = where(~flat, "", where(stair, "Roof_Penthouse", where(deck, "Roof_Deck", where(garden, "Roof_Garden",'
        ' where(big & (h < 0.035), "Roof_Tank", where(h < 0.14, "Roof_Unit", where(ant, "Roof_Antenna", "")))))))\n'
        "# random quarter turns, and (plant only) a little slack inside the 4 m cell\n"
        "a = floor(rand(@ptnum * 1.91) * 4) * 1.5708\n"
        "@N = set(sin(a), 0, cos(a))\n"
        "k = where(stair | deck | garden | ant, 0.0, 1.2)\n"
        "@P.x += (rand(@ptnum * 2.3) - 0.5) * k\n"
        "@P.z += (rand(@ptnum * 4.1) - 0.5) * k"))
    g.link(rf, "geo", rp, "geo")
    rpk = D("PCG_Blast", title="Keep the cells that got plant", group='@name == ""', cls="point")
    g.link(rp, "geo", rpk, "geo")
    # air-conditioning units under a third of the back windows above the ground floor
    # a fire escape up the back of some buildings of 4+ floors: one column of back windows, every floor from the
    # first up (the same column key on every floor)
    FIRE_COL = ("nm = np.asarray(@name).reshape(-1)\n"
                'wb_ = (nm == "Wall_Window") | (nm == "Wall_WindowPair") | (nm == "Wall_Plain")\n'
                "col = rand(floor(@P.x * 4 + 0.5) * 0.731 + floor(@P.z * 4 + 0.5) * 1.917 + @bld * 3.3)\n"
                "fire = wb_ & (@back == 1) & (@floor >= 1) & (@height >= 4) & (col < 0.035)\n")
    acw = D("PCG_Wrangle", title="→ Prop_ACUnit under some back windows", code=(
        FIRE_COL
        + 'w_ = (nm == "Wall_Window") | (nm == "Wall_WindowPair")\n'
        "i@keep = where(w_ & ~fire & (@back == 1) & (@floor >= 1) & (rand(@ptnum * 5.77 + 0.21) < 0.33), 1, 0)\n"
        's@name = "Prop_ACUnit"\n'
        "@P.y += 0.25"))
    g.link(rl, "geo", acw, "geo")
    ack = D("PCG_Blast", title="Keep those", group="@keep == 0", cls="point")
    g.link(acw, "geo", ack, "geo")
    # window boxes under a fifth of the street windows above the ground floor (not on the modern facade)
    fbw = D("PCG_Wrangle", title="→ Prop_FlowerBox under some street windows", code=(
        'nm = np.asarray(@name).reshape(-1)\n'
        'w_ = (nm == "Wall_Window") | (nm == "Wall_WindowPair")\n'
        "i@keep = where(w_ & (@back == 0) & (@floor >= 1) & (@facade != 3) & (rand(@ptnum * 2.17 + 0.83) < 0.22), 1, 0)\n"
        's@name = "Prop_FlowerBox"\n'
        "@P.y += 0.92"))
    g.link(rl, "geo", fbw, "geo")
    fbk = D("PCG_Blast", title="Keep those", group="@keep == 0", cls="point")
    g.link(fbw, "geo", fbk, "geo")
    few = D("PCG_Wrangle", title="→ Prop_FireEscape up a back column", code=(
        FIRE_COL + 'i@keep = where(fire, 1, 0)\ns@name = "Prop_FireEscape"'))
    g.link(rl, "geo", few, "geo")
    fek = D("PCG_Blast", title="Keep those", group="@keep == 0", cls="point")
    g.link(few, "geo", fek, "geo")
    # gable ends where a pitched roof's row ends, along its ridge (both ways); dormers on the slope toward the street
    gends = []
    for sgn_ in (1, -1):
        ge_ = D("PCG_Wrangle", title=f"→ Roof_GableEnd ({'+' if sgn_ > 0 else '−'} along the ridge)", code=(
            city_cell_code()
            + f"d = set(@axx, 0, 1 - @axx) * {sgn_}\n"
            + "nb = cell(@P.x + 4 * d.x, @P.z + 4 * d.z, \"bld\")\n"
            + "nf = cell(@P.x + 4 * d.x, @P.z + 4 * d.z, \"floors\")\n"
            + 'i@keep = where((np.asarray(@name).reshape(-1) == "Roof_Gable") & ((nb != @bld) | (nf != @floors)), 1, 0)\n'
            + 's@name = "Roof_GableEnd"\n'
            + "@P = @P + d * 2\n"
            + "@N = d"))
        g.link(rf, "geo", ge_, "geo")
        g.link(sbk, "geo", ge_, "geo1")
        gk_ = D("PCG_Blast", title="Keep the row ends", group="@keep == 0", cls="point")
        g.link(ge_, "geo", gk_, "geo")
        gends.append(gk_)
    dmw = D("PCG_Wrangle", title="→ Roof_Dormer on some pitched cells, on the slope toward the street", code=(
        "# across the ridge, toward the nearer street axis\n"
        "d = where(@axx == 1, set(0, 0, -np.sign(@P.z)), set(-np.sign(@P.x), 0, 0))\n"
        'i@keep = where((np.asarray(@name).reshape(-1) == "Roof_Gable") & (rand(@ptnum * 3.91 + 0.6) < 0.45), 1, 0)\n'
        's@name = "Roof_Dormer"\n'
        "@P = @P + d * 1.0 + set(0, 0.35, 0)\n"
        "@N = d"))
    g.link(rf, "geo", dmw, "geo")
    dmk = D("PCG_Blast", title="Keep the dormers", group="@keep == 0", cls="point")
    g.link(dmw, "geo", dmk, "geo")
    inst = merge_all(D, "All instance points", [rl, cn, cpn, rf, rpk, ack, fbk, fek] + gends + [dmk])
    an = D("PCG_Wrangle", title="Asset name = glb file name", code=(
        "# the table's asset column is exactly the kit's exported file name (SM_Kit_Wall_Window.glb without the extension)\n"
        's@asset = sprintf("SM_Kit_%s", @name)'))
    g.link(inst, "geo", an, "geo")
    return {"sbk": sbk, "rl": rl, "inst": inst, "an": an}


def car_model(g, E):
    """A car of boxes in column E (4.4 m long along x, on the ground at y = 0): a body with rounded shoulders, a cabin
    tapered to a raked windscreen and rear window (glass sides, painted roof), lights, four wheels. Materials
    Car_Paint (the body: tint it per car), M_Glass, Car_Light, Tyre. Returns the merged car."""
    box, cut, tag, merge_all, boxes, repeat, piece = _kit_helpers(g)
    # Parked car: a body with rounded shoulders, a cabin tapered to a raked windscreen and rear window (glass sides,
    # painted roof), lights, four wheels; the body takes a paint colour per car
    cbt = E("PCG_Wrangle", title="Body: narrower at the shoulders", code=(
        "top = @P.y > 0.8\n"
        "@P.z = where(top, @P.z * 0.94, @P.z)\n"
        "@P.x = where(top, @P.x * 0.97, @P.x)"))
    g.link(box(E, "Car body box", 4.4, 0.66, 1.8, 0.0, 0.6, 0.0), "geo", cbt, "geo")
    cbody = E("PCG_PolyBevel", title="Car body (bevelled)", distance=0.2)
    g.link(cbt, "geo", cbody, "geo")
    cct = E("PCG_Wrangle", title="Cabin: raked screens, tumblehome", code=(
        "top = @P.y > 1.4\n"
        "@P.x = where(top, @P.x * 0.6 - 0.2, @P.x)\n"
        "@P.z = where(top, @P.z * 0.86, @P.z)"))
    g.link(box(E, "Cabin box", 2.7, 0.6, 1.62, -0.15, 1.22, 0.0), "geo", cct, "geo")
    ccab = E("PCG_PolyBevel", title="Cabin (bevelled)", distance=0.1)
    g.link(cct, "geo", ccab, "geo")
    ccn = E("PCG_Normal", title="Cabin normals", add_to="prim")
    g.link(ccab, "geo", ccn, "geo")
    cbm = E("PCG_Wrangle", title="Body paint", run_over="prim", code='s@material = "Car_Paint"')
    g.link(cbody, "geo", cbm, "geo")
    ccm = E("PCG_Wrangle", title="Cabin: glass, painted roof", run_over="prim",
            code='s@material = where(@N.y > 0.8, "Car_Paint", "M_Glass")')
    g.link(ccn, "geo", ccm, "geo")
    clt = E("PCG_Wrangle", title="Lights", run_over="prim",
            code='s@material = "Car_Light"\n@Cd = where(@P.x > 0, set(0.95, 0.93, 0.85), set(0.7, 0.05, 0.04))')
    g.link(merge_all(E, "Head + tail lights", [
        box(E, "Headlight L", 0.06, 0.12, 0.34, 2.18, 0.68, 0.55), box(E, "Headlight R", 0.06, 0.12, 0.34, 2.18, 0.68, -0.55),
        box(E, "Tail light L", 0.06, 0.14, 0.3, -2.18, 0.7, 0.57), box(E, "Tail light R", 0.06, 0.14, 0.3, -2.18, 0.7, -0.57)]),
        "geo", clt, "geo")
    whl = [E("PCG_Tube", title=f"Wheel {i + 1}", radius1=0.34, radius2=0.34, height=0.26, cols=16, rows=2,
             caps=True, rx=90.0, center_x=x, center_y=0.34, center_z=z)
           for i, (x, z) in enumerate(((1.4, 0.78), (1.4, -0.78), (-1.4, 0.78), (-1.4, -0.78)))]
    wm = E("PCG_Wrangle", title="Tyres", run_over="prim", code='s@material = "Tyre"\n@Cd = set(0.06, 0.06, 0.06)')
    g.link(merge_all(E, "Wheels", whl), "geo", wm, "geo")
    # the wheels' rims: a light disc on each outer face (a black tyre alone reads as a hole in the body)
    rims = [E("PCG_Tube", title=f"Rim {i + 1}", radius1=0.21, radius2=0.21, height=0.03, cols=16, rows=2, caps=True,
              rx=90.0, center_x=x, center_y=0.34, center_z=z)
            for i, (x, z) in enumerate(((1.4, 0.905), (1.4, -0.905), (-1.4, 0.905), (-1.4, -0.905)))]
    rm = E("PCG_Wrangle", title="Rims", run_over="prim", code='s@material = "Rim"\n@Cd = set(0.55, 0.56, 0.58)')
    g.link(merge_all(E, "Rims", rims), "geo", rm, "geo")
    return merge_all(E, "Car", [cbm, ccm, clt, wm, rm])


def person_model(g, E, walk=False):
    """A pedestrian in column E (1.75 m, feet on y = 0, facing +z): tapered legs, a torso wider at the shoulders and
    flattened front to back, sleeves hanging a little out from the body, hands, neck, an oval head with hair over the
    back and top, shoes. Materials Trousers, Clothes (the top), Skin, Hair, Shoe (the instance colours them: paint
    the top, paint2 the trousers, hair the hair). walk: mid-stride -- the right leg forward 18 degrees from the hip,
    the left back 14, the arms swinging the other way (each limb turned about its hip or shoulder, the hand and the
    shoe at its end). Returns the merged figure."""
    box, cut, tag, merge_all, boxes, repeat, piece = _kit_helpers(g)
    pre = "Person (walking)" if walk else "Person"

    def tube(title, r1, r2, h, cx, cy, cz, rz=0.0, rx=0.0, cols=10):
        return E("PCG_Tube", title=title, radius1=r1, radius2=r2, height=h, cols=cols, rows=3, caps=True,
                 center_x=cx, center_y=cy, center_z=cz, rz=rz, rx=rx)

    def ball(title, r, sx, sy, sz, cx, cy, cz):
        return E("PCG_Sphere", title=title, radius=r, cols=16, rows=10, radius_x=sx, radius_y=sy, radius_z=sz,
                 center_x=cx, center_y=cy, center_z=cz)

    def swing(a, pivot, half):
        """A limb hanging from pivot (y) turned a degrees forward at its end: (its centre y, z; the tube's rx)."""
        r_ = math.radians(a)
        return pivot - half * math.cos(r_), half * math.sin(r_), -a

    lg = {"L": -14.0, "R": 18.0} if walk else {"L": 0.0, "R": 0.0}       # legs: + = the foot forward
    ar = {"L": 15.0, "R": -15.0} if walk else {"L": 0.0, "R": 0.0}       # arms: + = the hand forward
    legs_ = []
    for sd, x_ in (("L", -0.095), ("R", 0.095)):
        cy_, cz_, rx_ = swing(lg[sd], 0.90, 0.42)
        legs_.append(tube(f"{pre}: leg {sd}", 0.052, 0.085, 0.84, x_, cy_, cz_, rx=rx_))
    legs = tag(E, merge_all(E, f"{pre}: legs", legs_ + [tube(f"{pre}: hips", 0.16, 0.17, 0.16, 0.0, 0.94, 0.0,
                                                               cols=14)]), "Trousers")
    trs = E("PCG_Transform", title=f"{pre}: torso flattened front to back", sz=0.62)
    g.link(tube(f"{pre}: torso", 0.165, 0.205, 0.52, 0.0, 1.27, 0.0, cols=14), "geo", trs, "geo")
    sl_, hd_ = [], []
    for sd, x_, rz_ in (("L", -0.235, -6.0), ("R", 0.235, 6.0)):
        cy_, cz_, rx_ = swing(ar[sd], 1.50, 0.30)
        sl_.append(tube(f"{pre}: sleeve {sd}", 0.048, 0.058, 0.6, x_, cy_, cz_, rz=rz_, rx=rx_))
        hy_, hz_, _ = swing(ar[sd], 1.50, 0.64)
        hd_.append(ball(f"{pre}: hand {sd}", 0.045, 0.8, 1.2, 1.0, x_ * 1.13, hy_, hz_))
    top = tag(E, merge_all(E, f"{pre}: top", [trs, ball(f"{pre}: shoulders", 0.2, 1.0, 0.45, 0.62, 0.0, 1.5, 0.0)]
                           + sl_), "Clothes")
    skin = tag(E, merge_all(E, f"{pre}: skin", [
        tube(f"{pre}: neck", 0.05, 0.05, 0.1, 0.0, 1.58, 0.0),
        ball(f"{pre}: head", 0.11, 0.9, 1.12, 1.0, 0.0, 1.71, 0.01)] + hd_), "Skin")
    hair = tag(E, ball(f"{pre}: hair (over the top and the back)", 0.118, 0.92, 1.0, 1.0, 0.0, 1.745, -0.022), "Hair")
    sh_ = []
    for sd, x_ in (("L", -0.095), ("R", 0.095)):
        fy_, fz_, _ = swing(lg[sd], 0.90, 0.88)
        sh_.append((0.1, 0.07, 0.25, x_, max(fy_, 0.0) + 0.035, fz_ + 0.04))
    shoes = boxes(E, f"{pre}: shoes", "Shoe", sh_)
    return merge_all(E, "Pedestrian (walking)" if walk else "Pedestrian", [legs, top, skin, hair, shoes])


def city_facade_code():
    """Wrangle (over prims) after Copy to Points of the kit: the facade variant swaps the wall material, the painted
    metal gets a colour per building, the awnings, signs and window boxes one each (needs prim facade, bld)."""
    return (
        "w = @material == \"M_Wall\"\n"
        f"m = where(w & (@facade == 1), \"{CITY_FACADE_MAT[1]}\",\n"
        f"          where(w & (@facade == 2), \"{CITY_FACADE_MAT[2]}\",\n"
        f"          where(w & (@facade == 3), \"{CITY_FACADE_MAT[3]}\", @material)))\n"
        "s@material = m\n"
        "@Cd = where(m == \"M_BrickBuff\", set(0.70, 0.62, 0.46), where(m == \"M_Stucco\", set(0.84, 0.77, 0.63), @Cd))\n"
        "# details that vary: the painted metal (window frames, railings, shop frames) one colour per building; the\n"
        "# awnings, signs and window boxes one each\n"
        "def pick(r, cols):\n"
        "    k = np.minimum((np.asarray(r).reshape(-1) * len(cols)).astype(int), len(cols) - 1)\n"
        "    return np.asarray(cols, np.float32)[k]\n"
        "rb = rand(@bld * 4.13 + 0.27)\n"
        "rc = rand(@copynum * 1.71 + 0.13)\n"
        "metal = pick(rb, [(0.30, 0.55, 0.38), (0.35, 0.35, 0.36), (2.2, 2.1, 1.9), (0.95, 0.30, 0.25), (0.35, 0.45, 0.85)])\n"
        "awn = pick(rc, [(0.62, 0.12, 0.09), (0.12, 0.38, 0.18), (0.13, 0.22, 0.48), (0.78, 0.64, 0.36), (0.16, 0.16, 0.17),"
        " (0.70, 0.40, 0.12)])\n"
        "sign = pick(rand(@copynum * 3.37 + 0.61), [(1.2, 1.0, 0.6), (0.9, 0.3, 0.25), (0.35, 0.7, 1.0), (1.3, 1.3, 1.3),"
        " (0.5, 0.9, 0.5)])\n"
        "plant = pick(rand(@copynum * 5.11 + 0.37), [(0.18, 0.40, 0.12), (0.25, 0.48, 0.16), (0.55, 0.20, 0.35),"
        " (0.75, 0.62, 0.20), (0.62, 0.15, 0.12)])\n"
        "# the signs' lettering: cream, white, gold or black, one per shop\n"
        "lett = pick(rand(@copynum * 7.03 + 0.11), [(0.95, 0.91, 0.78), (1.0, 1.0, 1.0), (0.85, 0.65, 0.22),"
        " (0.05, 0.05, 0.05)])\n"
        "mm = np.asarray(m).reshape(-1)\n"
        "@Cd = np.where((mm == \"M_Metal\")[:, None], metal, np.where((mm == \"Awning\")[:, None], awn,"
        " np.where((mm == \"M_Sign\")[:, None], sign, np.where((mm == \"Planting\")[:, None], plant,"
        " np.where((mm == \"Lettering\")[:, None], lett, @Cd)))))")


def city_block_prompt():
    """
    The modular city's generator as one API prompt for the City Block node (nodes_sop3.PCG_CityBlock), which expands
    it into the graph when it runs: the kit (or the node's kit input), the rules grid, modular_block, Copy to Points
    and the facade variants -- only what the two results need (no exports, no previews). Returns the dict written to
    data/city_block.json: {"prompt": api, "refs": {kit, grid, rules, setbacks, buildings, pieces}}.
    """
    g = Graph()
    K1, K2, K3, K4, A, B, C, D, E = (Col(g, 400 * i, width=340) for i in range(9))
    kc, _ = city_kit(g, K1, K2, K3, K4, A, "pcg/assets/kit")
    grd = B("PCG_Grid", title="4 m grid", **CITY_GRID)
    rule = B("PCG_Wrangle", title="Rules", run_over="prim", code=city_rules_code())
    g.link(grd, "geo", rule, "geo")
    cb_ = modular_block(g, B, C, D, rule)
    cp = E("PCG_CopyToPoints", title="Copy to Points (pick piece by name)", piece_attribute="name",
           target_prim_attributes="facade bld")
    g.link(kc, "geo", cp, "source")
    g.link(cb_["inst"], "geo", cp, "points")
    fv = E("PCG_Wrangle", title="Facade variants", run_over="prim", code=city_facade_code())
    g.link(cp, "geo", fv, "geo")
    api = ui_to_api(g.to_ui())
    refs = {"kit": str(kc["id"]), "grid": str(grd["id"]), "rules": str(rule["id"]), "setbacks": str(cb_["sbk"]["id"]),
            "buildings": str(fv["id"]), "pieces": str(cb_["an"]["id"])}
    # only what the results need (an output node in an expansion would run too)
    keep, todo = set(), [refs["buildings"], refs["pieces"], refs["setbacks"]]
    while todo:
        n = todo.pop()
        if n in keep:
            continue
        keep.add(n)
        todo += [v[0] for v in api[n]["inputs"].values() if isinstance(v, list) and len(v) == 2]
    return {"prompt": {k: v for k, v in api.items() if k in keep}, "refs": refs}


def modular_city():
    g = Graph()
    W = 340
    K1, K2, K3, K4 = (Col(g, x, width=W) for x in (0, 380, 760, 1140))
    A, B, C, D = (Col(g, x, width=W) for x in (1560, 1940, 2320, 2700))
    E = Col(g, 3080, width=520)
    K1.note((
        "Modular buildings: first build a kit (each piece 4 m wide, one storey 3.5 m tall), then place the kit by rules onto "
        "every building's facades - the deliverable is **the kit meshes + an instance table**, not a lump of merged buildings.\n\n"
        "Kit (the four left columns): Wall_Plain / Wall_Window / Wall_WindowPair / Wall_Door / Wall_Shopfront / "
        "Wall_Balcony / Corner_Pillar / Corner_Bay / Roof_Cornice / Roof_Flat / Roof_Unit / Roof_Tank / Roof_Penthouse (a stair core). Convention: pivot at the midpoint of the bottom edge "
        "(rooftop plant: on the roof surface), outer facade facing +Z, wall thickness towards −Z; each piece's primitives have a material "
        "attribute (M_Wall / M_Trim / M_Glass / M_Door / M_Metal / M_Roof / M_RoofFlat / M_Sign), exported as glTF material slots; "
        "the facade column of the table swaps M_Wall for M_BrickBuff or M_Stucco per building (a material override); UVs are a world-scale "
        "box projection (1 UV = 1 m), the same density as the material library (pcg_prod_material_library, one image = 1 m); "
        "all seven slots point to the material library's images by relative path in the glb - "
        "run the material library first and the kit opens textured.\n\n"
        "Assembly (right side):\n"
        "① On a 4 m grid, rules mark out the footprints of 12 buildings in the four quarters of two crossing 16 m streets (L shapes, "
        "slabs, a 14-storey tower, small houses), merged into outlines, each with its own number of floors. The rules wrangle's "
        "spare parameters: Layout 1 generates the block instead (lots of 12-20 m frontage with lanes between, Density, "
        "Min / Max Floors -- taller toward the crossing --, Seed for another block); Layout 0 is the table above. "
        "Buildings of 9+ floors step back: their front row along a street stops 3 floors lower (the Setbacks "
        "wrangle's Setback Floors / Setback Min). Layout 1 also lays secondary streets across most quarters (three levels "
        "of road: the main streets, secondary streets, lanes).\n"
        "② The outlines are extruded floor by floor, each side face is a 4 m × 3.5 m slot; slot centre → point (with outward normal).\n"
        "③ Rules: shopfronts on the main street's ground floors, on the side street only near the crossing (further on, "
        "entrances and windows); towers of 9+ floors stand on a two-storey podium (the first floor shopfront too); upper "
        "floors take a random piece per \"column\" (lined up vertically); one balcony style per building (none, scattered on "
        "even floors, or bands on every third floor); a cornice ring above the top floor, roofs tiled per cell, rooftop plant, "
        "and a stair core on buildings of 8+ floors; pillars where the building turns a corner, round bays on the "
        "corners of the crossing; no walls where a set-back row meets the rest. Facade variants: red brick, buff brick "
        "(arcades on the main street), painted render (paired windows), modern (curtain walls). AC units on a third of "
        "the back windows; pitched roofs (gables, gable ends, dormers) on buildings of up to 4 floors, roof terraces on "
        "half the 5-7 floor ones, antennas.\n"
        "④ Instance table (CSV, with bld / floor / facade columns) + one glb per kit piece (SM_Kit_*.glb) holding LOD0, "
        "LOD1 (the small parts stripped, at 40 m) and a convex UCX collision hull, with a .lods.json beside it.\n"
        "⑤ Preview (right column): Copy to Points by name places the kit back, weathered per building (tint, grime at the "
        "foot, curtains, dark and lit windows); the streets get curbs, paving, road paint, manholes, lamps, benches, bins, "
        "bus shelters, traffic lights, lane and park trees (Tree Generator with leaf cards) and parked cars; context "
        "blocks (whole-bay facade texture, tinted per district, rooftop clutter) and a linear park fill the distance; "
        "back yards walled along the streets with sheds and bins; the far trees are impostor cards per camera; an aerial, an "
        "eye-level shot, and the aerial again at dusk (the windows and lamps lit).\n"
        "⑥ The block again under pcg/city as a world: the kit glbs in assets/, a 1024 m tile's instance table, and a "
        "World.json (World Manifest) that engine/unreal and engine/unity import; its city key names the facade "
        "materials (the importers place the pieces, the facade swap is left to the project)."),
        h=1000, title="Modular building assembly (read me first)", w=W)

    box, cut, tag, merge_all, boxes, repeat, piece = _kit_helpers(g)
    kc, kall = city_kit(g, K1, K2, K3, K4, A, "pcg/assets/kit")


    # ① Footprints
    grd = B("PCG_Grid", title="4 m grid (104 m × 88 m)", **CITY_GRID)
    rule = B("PCG_Wrangle", title="Rules: which cells belong to which building, how many floors", run_over="prim",
             code=city_rules_code())
    g.link(grd, "geo", rule, "geo")
    cb_ = modular_block(g, B, C, D, rule)
    sbk, rl, inst, an = cb_["sbk"], cb_["rl"], cb_["inst"], cb_["an"]
    ex = D("PCG_ExportInstances", title="Instance table", filename="pcg/assets/kit/Block_Instances",
           format="csv", asset_attribute="asset", extra_attributes="bld floor facade")
    g.link(an, "geo", ex, "points")
    # ⑥ The same block as a world for the engine importers (engine/unreal, engine/unity read World.json): the kit glbs
    # (in assets/, where the importers look an instance's asset up: its <asset>_LOD0 node) and the instance table
    # again under pcg/city, the block moved into the middle of one 1024 m tile whose origin is
    # its north-west corner; World.json names the kit meshes, the tile's table, and (Extra JSON) which wall material
    # each facade variant means -- the importers place the pieces, the facade swap is left to the project
    cmv = D("PCG_Transform", title="City: into the middle of a 1024 m tile (origin at its north-west corner)",
            tx=512.0, tz=512.0)
    g.link(an, "geo", cmv, "geo")
    cei = D("PCG_ExportInstances", title="City: instance table per 1024 m tile",
            filename="pcg/city/instances/Instances_x{tx}_y{ty}", format="csv", asset_attribute="asset",
            extra_attributes="bld floor facade", tile_size=1024.0)
    g.link(cmv, "geo", cei, "points")
    ckx = D("PCG_ExportMesh", title="City: the kit glbs (LOD0, LOD1, UCX) as the asset library", filename="pcg/city/assets/{name}",
            format="glb", split_attribute="name", file_attribute="asset", textures=KIT_TEXTURES,
            texture_materials="M_*", lod_manifest=True)
    g.link(kall, "geo", ckx, "geo")
    cman = D("PCG_WorldManifest", title="City: World Manifest (World.json for the engine importers)", folder="pcg/city",
             world_size=1024.0, tile_size=1024.0, origin="north_west_corner",
             extra_json=json.dumps({"city": {
                 "instances_facade_column": "facade",
                 "wall_material": "M_Wall",
                 "facade_materials": {str(k): v for k, v in enumerate(CITY_FACADE_MAT)},
                 "facade_textures": city_facade_textures(),
                 "note": "Walls of a facade variant swap M_Wall for that material (a material override per instance); "
                         "an importer makes the material from facade_textures where the project has none."}},
                 indent=1))
    g.link(cei, "report", cman, "after1")
    g.link(ckx, "path", cman, "after2")

    # Preview: place the kit back by name; the facade variant swaps the wall material per building (an engine does
    # the same with a material override from the table's facade column)
    cp = E("PCG_CopyToPoints", title="Copy to Points (pick piece by name)",
           piece_attribute="name", target_prim_attributes="facade bld")
    g.link(kc, "geo", cp, "source")
    g.link(inst, "geo", cp, "points")
    fv = E("PCG_Wrangle", title="Facade variant → wall material", run_over="prim", code=city_facade_code())
    g.link(cp, "geo", fv, "geo")
    # Weathering, per building and per window, on the corners (vertex colour: a wall piece's faces are 3.5 m tall,
    # a face colour would step floor by floor). The preview multiplies the wall and glass textures by it
    # (basecolor_tint): every building its own shade, darker at the foot (splash and street dirt) and over the lower
    # floors; the glass of each window lighter (curtains), darker (an empty room) or as it is; at dusk about a third
    # of the windows lit (emit). The texture is shifted by a random offset per building, so neighbouring buildings
    # do not show the same bricks in the same places
    wk_ = E("PCG_Wrangle", title="Weathering: what each face is (wall, glass), a number per window", run_over="prim",
            code=(
                "m = @material\n"
                '@wk = where((m == "M_Wall") | (m == "M_BrickBuff") | (m == "M_Stucco"), 1, where(m == "M_Glass", 2,'
                ' where(m == "M_Sign", 3, 0)))\n'
                "@gk = rand(@copynum * 1.37 + 0.5)"))
    g.link(fv, "geo", wk_, "geo")
    hy_ = E("PCG_Wrangle", title="Weathering: each point's height", code="@hy = @P.y")
    g.link(wk_, "geo", hy_, "geo")
    prev_ = hy_
    for nm_, cls_ in (("wk", "prim"), ("gk", "prim"), ("Cd", "prim"), ("bld", "point"), ("floors", "point"),
                      ("hy", "point")):
        pm_ = E("PCG_AttribPromote", title=f"Weathering: {nm_} to the corners", original_name=nm_,
                original_class=cls_, new_class="vertex", method="first_match", delete_original=False)
        g.link(prev_, "geo", pm_, "geo")
        prev_ = pm_
    wv_ = E("PCG_Wrangle", title="Weathering: shade per building, dirt at the foot, curtains, lit windows, offset",
            run_over="vertex", code=(
                "b = @bld\n"
                "# every building its own shade (brighter or darker, warmer or cooler)\n"
                "br = 0.88 + 0.24 * rand(b * 3.7 + 0.1)\n"
                "hh = rand(b * 5.1 + 0.3) - 0.5\n"
                "tint = set(br * (1 + 0.10 * hh), br, br * (1 - 0.10 * hh))\n"
                "# dirt: splashed up the foot of the wall, and a little over the lower floors\n"
                "grime = (1 - 0.30 * (1 - smoothstep(0.0, 1.6, @hy))) * (0.90 + 0.10 * smoothstep(0.0, 14.0, @hy))\n"
                "gk = @gk\n"
                "glass = where(gk < 0.22, set(1.30, 1.15, 0.98), where(gk < 0.40, set(0.55, 0.56, 0.60), set(1, 1, 1)))\n"
                "@Cd = where(@wk == 1, tint * grime, where(@wk == 2, glass * sqrt(grime), @Cd))\n"
                "# about a third of the windows lit at dusk, warm, each its own brightness\n"
                "lit = (@wk == 2) & (gk > 0.45) & (gk < 0.80)\n"
                "# the shops (ground floor glass) nearly all lit and brighter, the signs glowing\n"
                "shopl = (@wk == 2) & (@hy < 3.3) & (gk > 0.15)\n"
                "@emit = set(1.6, 1.05, 0.55) * where(lit, 0.6 + rand(gk * 91.3), 0.0) + set(1.7, 1.3, 0.8) * where(shopl, 1.4, 0.0)"
                " + set(1.6, 1.2, 0.7) * where(@wk == 3, 1.1, 0.0)\n"
                "# the texture shifted per building\n"
                "@uv = @uv + set(floor(rand(b * 2.3 + 0.7) * 8), floor(rand(b * 7.1 + 0.2) * 8) + rand(b * 1.9))"))
    g.link(prev_, "geo", wv_, "geo")
    bpv = E("PCG_AttribDelete", title="Buildings for the preview: what it reads", point="* ^P ^uv",
            vertex="* ^uv ^Cd ^emit", prim="* ^material")
    g.link(wv_, "geo", bpv, "geo")
    hx, hz = CITY_GRID["size_x"] / 2, CITY_GRID["size_z"] / 2
    cw = 5.0                    # curb: 5 m from the street axis (10 m carriageway), 3 m sidewalks behind it
    reach = 300.0               # the two streets run on past the block, between the context buildings
    # Streets: asphalt, 15 cm below the sidewalks, continuing out to the horizon
    road = boxes(E, "Carriageways (both streets, to the horizon)",
                 "Ground_Asphalt", [(2 * reach, 0.1, 2 * cw, 0.0, -0.2, 0.0), (2 * cw, 0.1, 2 * reach, 0.0, -0.2, 0.0)])
    gt = E("PCG_UVProject", title="Road UVs (1 UV = 1 m)", mode="box", fit_to_01=False, scale_u=1.0, scale_v=1.0)
    g.link(road, "geo", gt, "geo")
    yard = boxes(E, "Paved quarters (one slab each)", "Ground_Cobble", [
        (hx - cw, 0.15, hz - cw, sx * (cw + hx) / 2, -0.075, sz * (cw + hz) / 2)
        for sx in (-1, 1) for sz in (-1, 1)])
    # 3 m concrete sidewalks along the curbs, 2 cm proud of the paving; outside the block they follow the streets
    walk = boxes(E, "Sidewalk strips along the curbs", "M_Trim", [
        sp for sx in (-1, 1) for sz in (-1, 1) for sp in (
            (reach - cw, 0.17, 3.0, sx * (cw + reach) / 2, -0.065, sz * (cw + 1.5)),
            (3.0, 0.17, reach - cw, sx * (cw + 1.5), -0.065, sz * (cw + reach) / 2))])
    # granite curbs: 25 cm wide, standing 17 cm above the asphalt along every sidewalk's street edge
    curb = boxes(E, "Curbs along the sidewalks", "Curb", [
        sp for sx in (-1, 1) for sz in (-1, 1) for sp in (
            (reach - cw, 0.22, 0.25, sx * (cw + reach) / 2, -0.09, sz * (cw + 0.125)),
            (0.25, 0.22, reach - cw, sx * (cw + 0.125), -0.09, sz * (cw + reach) / 2))])
    crbc = E("PCG_Color", title="Curbs: granite grey", attribute_class="prim", r=0.52, g=0.52, b=0.50)
    g.link(curb, "geo", crbc, "geo")
    # the ground the context blocks stand on: one slab of concrete paving (their forecourts and the lanes between
    # them), the sidewalks' texture tinted darker so the distance does not glare
    slab = E("PCG_Wrangle", title="Context ground: marked", run_over="prim", code="i@slab = 1")
    g.link(boxes(E, "Context ground", "M_Trim", [(640.0, 0.1, 640.0, 0.0, -0.21, 0.0)]), "geo", slab, "geo")
    swk = merge_all(E, "Paving + sidewalks", [yard, walk, slab])
    swu = E("PCG_UVProject", title="Sidewalk UVs (1 UV = 1 m)", mode="box", fit_to_01=False, scale_u=1.0,
            scale_v=1.0)
    g.link(swk, "geo", swu, "geo")
    swc = E("PCG_Wrangle", title="Sidewalk and paving colours (sidewalks: a tint on their concrete texture)",
            run_over="prim", code=(
                '@Cd = where(@slab == 1, set(0.38, 0.38, 0.37), set(0.78, 0.77, 0.74))'))
    g.link(swu, "geo", swc, "geo")
    swc = merge_all(E, "Paving + sidewalks + curbs", [swc, crbc])
    # Road paint: dashed centre lines, zebra crossings on the four arms of the crossing, stop lines
    paint = []
    for d in range(12, int(reach), 9):
        for sgn in (-1, 1):
            paint += [(3.0, 0.02, 0.14, sgn * (d + 1.5), -0.14, 0.0), (0.14, 0.02, 3.0, 0.0, -0.14, sgn * (d + 1.5))]
    for sgn in (-1, 1):
        for k in range(9):
            o = -4.0 + k
            paint += [(2.8, 0.02, 0.5, sgn * 10.4, -0.14, o), (0.5, 0.02, 2.8, o, -0.14, sgn * 10.4)]
        paint += [(0.35, 0.02, cw - 0.3, sgn * 12.3, -0.14, -sgn * (cw - 0.3) / 2),
                  (cw - 0.3, 0.02, 0.35, sgn * (cw - 0.3) / 2, -0.14, sgn * 12.3)]
    rpaint = E("PCG_Add", title="Road paint positions", points="\n".join(
        f"{cx:g} {cy:g} {cz:g}" for _, _, _, cx, cy, cz in paint))
    rpw = E("PCG_Wrangle", title="Road paint sizes", code=(
        "# one table row per stripe: (size x, size z), in the order of the points\n"
        "sx = np.array([" + ", ".join(f"{a:g}" for a, _, _, _, _, _ in paint) + "])\n"
        "sz = np.array([" + ", ".join(f"{c:g}" for _, _, c, _, _, _ in paint) + "])\n"
        "v@scale = set(sx[@ptnum], 0.02, sz[@ptnum])"))
    g.link(rpaint, "geo", rpw, "geo")
    rpb = E("PCG_Box", title="Unit stripe", size_x=1.0, size_y=1.0, size_z=1.0)
    rpc = E("PCG_CopyToPoints", title="Road paint")
    g.link(rpb, "geo", rpc, "source")
    g.link(rpw, "geo", rpc, "points")
    rpm = E("PCG_Wrangle", title="Paint: white, no texture", run_over="prim",
            code='s@material = "Road_Paint"\n@Cd = set(0.86, 0.86, 0.82)')
    g.link(rpc, "geo", rpm, "geo")
    # manhole covers and gully grates down the streets (dark iron discs and bars flush with the asphalt)
    mhp = E("PCG_Add", title="Manholes: positions", points="\n".join(
        f"{a:g} -0.145 {b:g}" for d in range(18, int(reach * 0.6), 24) for sg in (-1, 1)
        for a, b in ((sg * d, 1.6 * sg), (2.0 * sg, sg * d))))
    mhd = E("PCG_Tube", title="Manhole cover", radius1=0.34, radius2=0.34, height=0.012, cols=16, rows=2, caps=True)
    mhc = E("PCG_CopyToPoints", title="Manholes")
    g.link(mhd, "geo", mhc, "source")
    g.link(mhp, "geo", mhc, "points")
    mhm = E("PCG_Wrangle", title="Manholes: iron", run_over="prim", code='s@material = "Iron"\n@Cd = set(0.16, 0.16, 0.17)')
    g.link(mhc, "geo", mhm, "geo")
    rpm = merge_all(E, "Road paint + manholes", [rpm, mhm])
    # Street furniture on the sidewalks, 1.2 m from the curb: lamps and trees alternating every 6 m
    lamp = merge_all(E, "Street lamp", [
        box(E, "Lamp pole", 0.14, 5.0, 0.14, 0.0, 2.5, 0.0), box(E, "Lamp base", 0.3, 0.5, 0.3, 0.0, 0.25, 0.0),
        box(E, "Lamp arm", 0.08, 0.08, 1.3, 0.0, 4.92, 0.62), box(E, "Lamp head", 0.32, 0.14, 0.6, 0.0, 4.85, 1.2)])
    lampn = E("PCG_Wrangle", title="Lamp: metal, name", run_over="prim",
              code='s@material = "M_Metal"\ns@name = "lamp"')
    g.link(lamp, "geo", lampn, "geo")
    # Street tree: Tree Generator's broadleaf (a trunk, two branch levels, leaf cards cut out by Leaf Card Texture's
    # twig), as in the world tiles: the cards are thin (lit from both sides, glowing against the sun); the preview's
    # texture slots read the twig from the leaf card image on textures_cop
    lfc = E("PCG_LeafCardTexture", title="Leaf card: broadleaf twig (M_Leaf)", kind="broadleaf", resolution=512,
            leaves=9, leaf_color="0.055 0.15 0.016", rand_seed=3, prefix="M_Leaf")
    tgn = E("PCG_TreeGenerator", title="Street tree (Tree Generator: a broadleaf, leaf cards)", kind="broadleaf",
            height=7.0, trunk_radius=0.16, crown_base=0.45, crown_width=4.6, branch_levels=2, branches=5, leaves=700,
            leaf_size=0.7, leaf_color="1 1 1", leaf_material="M_Leaf", sides=5, segments=4, rand_seed=5)
    # the street furniture is merged with lamps and cars that have face colours only: the tree's shading goes onto
    # its faces too (a merge fills a missing point colour with black)
    tgc = E("PCG_AttribPromote", title="Tree: colour to the faces", original_name="Cd", original_class="point",
            new_class="prim", method="average", delete_original=True)
    g.link(tgn, "geo", tgc, "geo")
    treen = E("PCG_Wrangle", title="Tree: name, the leaves translucent", run_over="prim", code=(
        's@name = "tree"\n'
        'leaf = @part.astype(str) == "leaf"\n'
        "@translucency = where(leaf, 0.5, 0.0)\n"
        "@Cd = where(leaf, @Cd, set(0.45, 0.39, 0.32))"))
    g.link(tgc, "geo", treen, "geo")
    # the street's UVs are on vertices (UV Project): merged with them, a point uv would lose to a zero vertex uv and
    # the leaf cards would sample the empty corner of their image -- so the tree's go to the vertices too
    tuv = E("PCG_AttribPromote", title="Tree: uv to the vertices", original_name="uv", original_class="point",
            new_class="vertex", method="average", delete_original=True)
    g.link(treen, "geo", tuv, "geo")
    treen = tuv
    car = car_model(g, E)
    carn = E("PCG_Wrangle", title="Car: name", run_over="prim", code='s@name = "car"')
    g.link(car, "geo", carn, "geo")
    # a pedestrian: tapered legs, a torso wider at the shoulders, sleeves, hands, an oval head with hair, shoes; the
    # top, the trousers and the hair coloured per person
    ped = person_model(g, E)
    pedn = E("PCG_Wrangle", title="Pedestrian: name, skin, shoes", run_over="prim",
             code='s@name = "person"\n@Cd = where(@material == "Skin", set(0.78, 0.60, 0.48), where(@material == "Shoe",'
                  ' set(0.08, 0.07, 0.07), set(0.4, 0.4, 0.4)))')
    g.link(ped, "geo", pedn, "geo")
    # the same pedestrian mid-stride: the people walking along the streets take this one mostly
    pedw = person_model(g, E, walk=True)
    pedwn = E("PCG_Wrangle", title="Pedestrian (walking): name, skin, shoes", run_over="prim",
              code='s@name = "person_walk"\n@Cd = where(@material == "Skin", set(0.78, 0.60, 0.48), where(@material == '
                   '"Shoe", set(0.08, 0.07, 0.07), set(0.4, 0.4, 0.4)))')
    g.link(pedw, "geo", pedwn, "geo")
    # benches, litter bins, a bus shelter and traffic lights (the sidewalk's own life between the lamps and trees)
    bench = merge_all(E, "Bench", [
        boxes(E, "Bench seat + back", "Wood", [(1.8, 0.06, 0.42, 0.0, 0.45, 0.0), (1.8, 0.4, 0.05, 0.0, 0.72, -0.2)]),
        boxes(E, "Bench legs", "M_Metal", [(0.06, 0.45, 0.42, -0.75, 0.22, 0.0), (0.06, 0.45, 0.42, 0.75, 0.22, 0.0)])])
    benchn = E("PCG_Wrangle", title="Bench: name, wood colour", run_over="prim",
               code='s@name = "bench"\n@Cd = where(@material == "Wood", set(0.45, 0.30, 0.18), set(0.2, 0.2, 0.2))')
    g.link(bench, "geo", benchn, "geo")
    binb = E("PCG_Tube", title="Litter bin", radius1=0.26, radius2=0.3, height=0.9, cols=12, rows=2, caps=True,
             center_y=0.45)
    binn = E("PCG_Wrangle", title="Bin: name, green", run_over="prim",
             code='s@name = "bin"\ns@material = "Bin"\n@Cd = set(0.12, 0.22, 0.15)')
    g.link(binb, "geo", binn, "geo")
    shel = merge_all(E, "Bus shelter", [
        boxes(E, "Shelter roof + posts", "M_Metal", [(4.0, 0.1, 1.6, 0.0, 2.5, 0.0), (0.08, 2.5, 0.08, -1.95, 1.25, -0.75),
                                                     (0.08, 2.5, 0.08, 1.95, 1.25, -0.75), (0.08, 2.5, 0.08, -1.95, 1.25, 0.75),
                                                     (0.08, 2.5, 0.08, 1.95, 1.25, 0.75)]),
        boxes(E, "Shelter glass", "M_Glass", [(3.9, 2.1, 0.03, 0.0, 1.25, -0.75), (0.03, 2.1, 1.4, -1.95, 1.25, 0.0)]),
        boxes(E, "Shelter bench", "Wood", [(2.4, 0.05, 0.35, 0.0, 0.48, -0.5)])])
    sheln = E("PCG_Wrangle", title="Shelter: name", run_over="prim",
              code='s@name = "shelter"\n@Cd = where(@material == "Wood", set(0.45, 0.30, 0.18), set(1, 1, 1))')
    g.link(shel, "geo", sheln, "geo")
    tl = merge_all(E, "Traffic light", [
        boxes(E, "Signal pole", "M_Metal", [(0.12, 3.2, 0.12, 0.0, 1.6, 0.0)]),
        boxes(E, "Signal head", "Signal", [(0.32, 0.95, 0.25, 0.0, 3.4, 0.1)])])
    tln = E("PCG_Wrangle", title="Traffic light: name, dark head", run_over="prim",
            code='s@name = "signal"\n@Cd = where(@material == "Signal", set(0.08, 0.08, 0.08), set(1, 1, 1))')
    g.link(tl, "geo", tln, "geo")
    # the back yards: a brick wall along a yard's street side, timber sheds
    ywall = E("PCG_Wrangle", title="Yard wall: brick, name", run_over="prim",
              code='s@name = "yardwall"\ns@material = "M_Wall"\n@Cd = set(0.85, 0.82, 0.80) + 0 * @P')
    g.link(box(E, "Yard wall (4 m, 1.8 m high)", 4.0, 1.8, 0.25, 0.0, 0.9, -0.125), "geo", ywall, "geo")
    shed = merge_all(E, "Shed", [boxes(E, "Shed walls", "M_Door", [(2.4, 2.1, 2.0, 0.0, 1.05, 0.0)]),
                                 boxes(E, "Shed roof", "M_Roof", [(2.7, 0.12, 2.3, 0.0, 2.2, 0.0, 8.0)])])
    shedn = E("PCG_Wrangle", title="Shed: name", run_over="prim", code='s@name = "shed"\n@Cd = set(0.8, 0.8, 0.8) + 0 * @P')
    g.link(shed, "geo", shedn, "geo")
    props = merge_all(E, "Street furniture library", [lampn, treen, carn, benchn, binn, sheln, tln, ywall, shedn, pedn,
                                                                pedwn])
    off = cw + 1.2
    fpts = ([(sx * off, 0.0, sz * z) for sx in (-1, 1) for sz in (-1, 1) for z in range(10, int(reach * 0.5), 6)]
            + [(sx * x, 0.0, sz * off) for sx in (-1, 1) for sz in (-1, 1) for x in range(10, int(reach * 0.5), 6)])
    fp_ = E("PCG_Add", title="Furniture points along the curbs",
            points="\n".join(f"{x:g} {y:g} {z:g}" for x, y, z in fpts))
    fpn = E("PCG_Wrangle", title="Face the road; lamp / tree alternating; trees vary", code=(
        "along_z = abs(@P.x) < abs(@P.z)       # on a curb that runs along z\n"
        "k = floor(abs(where(along_z, @P.z, @P.x)) / 6)\n"
        's@name = where(k % 2 == 0, "lamp", "tree")\n'
        "tree = k % 2 == 1\n"
        "a = rand(@ptnum * 5.3) * 6.2832\n"
        "face = where(along_z, set(-np.sign(@P.x), 0, 0), set(0, 0, -np.sign(@P.z)))\n"
        "@N = where(tree, set(sin(a), 0, cos(a)), face)\n"
        "@up = set(0, 1, 0)\n"
        "@pscale = where(tree, 0.8 + 0.45 * rand(@ptnum * 1.7), 1.0)"))
    g.link(fp_, "geo", fpn, "geo")
    # benches between every other lamp and tree, a bin beside every third lamp, set back from the curb; a bus shelter
    # on each street near the crossing; traffic lights on the four corners, facing the oncoming traffic
    xtra = []
    for sx in (-1, 1):
        for sz in (-1, 1):
            for k, z in enumerate(range(13, int(reach * 0.5), 6)):
                if k % 4 == 0 and not 26 <= z <= 34:
                    xtra.append(("bench", sx * (cw + 1.1), sz * z, -sx, 0))
                    xtra.append(("bench", sz * z, sx * (cw + 1.1), 0, -sx))
                if k % 6 == 3:
                    xtra.append(("bin", sx * (cw + 0.8), sz * (z + 1.0), -sx, 0))
                    xtra.append(("bin", sz * (z + 1.0), sx * (cw + 0.8), 0, -sx))
            xtra.append(("signal", sx * (cw + 0.5), sz * 12.0, 0, -sz))
    xtra += [("shelter", cw + 2.0, 30.0, -1, 0), ("shelter", -30.0, cw + 2.0, 0, -1)]
    xpt = E("PCG_Add", title="Benches, bins, shelters, signals: positions",
            points="\n".join(f"{x:g} 0 {z:g}" for _, x, z, _, _ in xtra))
    xpw = E("PCG_Wrangle", title="Benches, bins, shelters, signals: which, facing", code=(
        "names = np.array([" + ", ".join(f'"{n}"' for n, *_ in xtra) + "])\n"
        "fx = np.array([" + ", ".join(f"{a:g}" for *_, a, _ in xtra) + "])\n"
        "fz = np.array([" + ", ".join(f"{b:g}" for *_, b in xtra) + "])\n"
        "s@name = names[@ptnum]\n"
        "@N = set(fx[@ptnum], 0 * @P.x, fz[@ptnum])\n"
        "@up = set(0, 1, 0)\n"
        "@pscale = 1.0 + 0 * @P.x"))
    g.link(xpt, "geo", xpw, "geo")
    fpn = merge_all(E, "Lamps, trees and the rest of the furniture", [fpn, xpw])
    # parked cars in the 2 m parking lane beside each curb, about two in three slots taken
    cpos = ([(sx * (cw - 1.0), 0.0, sz * z) for sx in (-1, 1) for sz in (-1, 1) for z in range(14, int(reach * 0.6), 6)]
            + [(sx * x, 0.0, sz * (cw - 1.0)) for sx in (-1, 1) for sz in (-1, 1) for x in range(14, int(reach * 0.6), 6)])
    cpa = E("PCG_Add", title="Parking slots", points="\n".join(f"{x:g} {y:g} {z:g}" for x, y, z in cpos))
    cpr = E("PCG_Wrangle", title="Cars: which slots, heading, paint", code=(
        "along_z = abs(@P.x) < abs(@P.z)\n"
        "h = rand(@ptnum * 2.71 + 0.3)\n"
        "@keep = h < 0.62\n"
        "# drive on the right: the car heads along the traffic on its side of the street\n"
        "d = where(along_z, -np.sign(@P.x), np.sign(@P.z))\n"
        "@N = where(along_z, set(0, 0, 1) * d, set(1, 0, 0) * d)\n"
        "@N = set(@N.z, 0, -@N.x)   # the car model is long in x: turn it to face along N\n"
        "@up = set(0, 1, 0)\n"
        "@P += @N * (rand(@ptnum * 9.1) - 0.5) * 0.6\n"
        's@name = "car"\n'
        "@pscale = 1\n"
        "c = rand(@ptnum * 6.13)\n"
        "v@paint = where(c < 0.25, set(0.80, 0.80, 0.78), where(c < 0.45, set(0.06, 0.06, 0.07),"
        " where(c < 0.6, set(0.42, 0.44, 0.46), where(c < 0.72, set(0.55, 0.08, 0.06),"
        " where(c < 0.84, set(0.10, 0.18, 0.38), set(0.25, 0.30, 0.20))))))"))
    g.link(cpa, "geo", cpr, "geo")
    cpk = E("PCG_Blast", title="Taken slots", group="@keep == 0", cls="point")
    g.link(cpr, "geo", cpk, "geo")
    # A green belt west and east of the plot, between it and the first context blocks: lawn with scattered trees
    import random as _rnd
    rr = _rnd.Random(7)
    x0, x1 = hx + 1.0, hx + 24.0
    # ... and north and south of it too (that strip was bare paving, a bright empty plain in the aerial): a linear
    # park between the plot and the context blocks, from the street to the west and east belts
    z0, z1 = hz + 1.0, hz + 13.0
    lawn = boxes(E, "Lawn (green belt)", "Lawn", [
        (x1 - x0, 0.2, hz + 14.0 - cw - 4.0, sx * (x0 + x1) / 2, -0.06, sz * (cw + 4.0 + hz + 14.0) / 2)
        for sx in (-1, 1) for sz in (-1, 1)] + [
        (x0 - cw - 4.0, 0.2, z1 - z0, sx * (cw + 4.0 + x0) / 2, -0.06, sz * (z0 + z1) / 2)
        for sx in (-1, 1) for sz in (-1, 1)])
    lawnc = E("PCG_Color", title="Lawn colour", attribute_class="prim", r=0.30, g=0.40, b=0.17)
    g.link(lawn, "geo", lawnc, "geo")
    ppts = []
    while len(ppts) < 110:
        x, z = rr.uniform(x0 + 2, x1 - 2) * rr.choice((-1, 1)), rr.uniform(cw + 7, hz + 12) * rr.choice((-1, 1))
        if all((x - a) ** 2 + (z - b) ** 2 > 20 for a, _, b in ppts):
            ppts.append((x, 0.0, z))
    # the north and south strips: two loose rows of trees
    for sz in (-1, 1):
        for row in (z0 + 3.5, z1 - 3.5):
            for x in range(int(cw + 7), int(x0), 8):
                for sx in (-1, 1):
                    ppts.append((sx * (x + rr.uniform(-1.5, 1.5)), 0.0, sz * (row + rr.uniform(-1.2, 1.2))))
    # trees along the lanes between the nearer context blocks (the paved ground between them was a bare expanse)
    for e_ in range(-320, 321, 32):
        for t_ in range(-150, 151, 12):
            for x, z in ((e_ + rr.uniform(-0.8, 0.8), t_ + rr.uniform(-2, 2)), (t_ + rr.uniform(-2, 2), e_ + rr.uniform(-0.8, 0.8))):
                if abs(x) > 150 or abs(z) > 150 or abs(x) < 20 or abs(z) < 20:
                    continue
                if abs(x) < hx + 26 and abs(z) < hz + 16:
                    continue
                if (x * x + z * z) ** 0.5 < 150 and rr.random() < 0.55:
                    ppts.append((x, 0.0, z))
    pk = E("PCG_Add", title="Park and lane trees", points="\n".join(f"{x:.2f} {y:g} {z:.2f}" for x, y, z in ppts))
    pkw = E("PCG_Wrangle", title="Park trees: size, turn", code=(
        's@name = "tree"\n'
        "a = rand(@ptnum * 3.7 + 0.2) * 6.2832\n"
        "@N = set(sin(a), 0, cos(a))\n"
        "@up = set(0, 1, 0)\n"
        "@pscale = 0.9 + 0.8 * rand(@ptnum * 2.3 + 0.7)"))
    g.link(pk, "geo", pkw, "geo")
    # back yards (the plot's cells that are neither building nor road): a wall on each side that meets a street
    # (one Wrangle per direction), a shed in some, a bin in others
    ymk = E("PCG_Wrangle", title="Yard cells: marked", run_over="prim", code=(
        f"i@yard = where((@bld < 0) & ((@road == 0) | (@road == 4)) & (abs(@P.x) > {CITY_STREET:g})"
        f" & (abs(@P.z) > {CITY_STREET:g}), 1, 0)"))
    g.link(sbk, "geo", ymk, "geo")
    ycl = E("PCG_Blast", title="Yard cells", cls="prim", keep_selected=True, group="@yard == 1")
    g.link(ymk, "geo", ycl, "geo")
    ycp = E("PCG_ExtractCentroid", title="Yard cell centres", run_over="primitives", method="average_position",
            output="points", use_transfer=False)
    g.link(ycl, "geo", ycp, "geo")
    yparts = []
    for dx_, dz_ in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        yw_ = E("PCG_Wrangle", title=f"Yard wall toward ({dx_}, {dz_}) where a street is", code=(
            city_cell_code()
            + f"r = cell(@P.x + {4 * dx_}, @P.z + {4 * dz_}, \"road\")\n"
            + "i@keep = where((r >= 1) & (r <= 3), 1, 0)\n"
            + 's@name = "yardwall"\n'
            + f"@P = @P + set({2 * dx_}, 0, {2 * dz_})\n"
            + f"@N = set({dx_}, 0, {dz_}) + 0 * @P\n@up = set(0, 1, 0) + 0 * @P\n@pscale = 1 + 0 * @P.x"))
        g.link(ycp, "geo", yw_, "geo")
        g.link(sbk, "geo", yw_, "geo1")
        yk_ = E("PCG_Blast", title="Keep the street sides", group="@keep == 0", cls="point")
        g.link(yw_, "geo", yk_, "geo")
        yparts.append(yk_)
    ysh = E("PCG_Wrangle", title="Sheds and bins in some yards", code=(
        "h = rand(@ptnum * 4.37 + 0.9)\n"
        's@name = where(h < 0.18, "shed", "bin")\n'
        "i@keep = where(h < 0.32, 1, 0)\n"
        "a = floor(rand(@ptnum * 2.1) * 4) * 1.5708\n"
        "@N = set(sin(a), 0, cos(a))\n@up = set(0, 1, 0) + 0 * @P\n@pscale = 1 + 0 * @P.x\n"
        "@P = @P + set(rand(@ptnum * 1.3) - 0.5, 0, rand(@ptnum * 2.9) - 0.5)"))
    g.link(ycp, "geo", ysh, "geo")
    ysk = E("PCG_Blast", title="Keep those", group="@keep == 0", cls="point")
    g.link(ysh, "geo", ysk, "geo")
    yall = merge_all(E, "Yard walls, sheds, bins", yparts + [ysk])
    # traffic: cars driving in both lanes of both streets (on the right, every 20-40 m, their lights on at dusk),
    # and people on the sidewalks, walking along them (a few standing about)
    import random as _rnd2
    rt = _rnd2.Random(11)
    traffic, people = [], []
    for ax_ in ("x", "z"):
        for d_ in (1, -1):
            t_ = -reach * 0.6 + rt.uniform(0, 20)
            while t_ < reach * 0.6:
                lane_ = -1.6 * d_ if ax_ == "z" else 1.6 * d_     # drive on the right
                # (none in the street camera's own lane ahead of it: a car a few metres in front would fill the shot)
                if abs(t_) > 12 and not (ax_ == "z" and lane_ < 0 and 16 < t_ < 64):
                    traffic.append((lane_, t_, 0.0, d_) if ax_ == "z" else (t_, lane_, d_, 0.0))
                t_ += rt.uniform(20, 40)
    for ax_ in ("x", "z"):
        for sd_ in (1, -1):
            t_ = -120 + rt.uniform(0, 6)
            while t_ < 120:
                off_ = sd_ * (cw + rt.uniform(0.6, 2.6))
                if abs(t_) > 7:
                    dirn = rt.choice((1, -1))
                    people.append((off_, t_, 0.0, dirn) if ax_ == "z" else (t_, off_, dirn, 0.0))
                t_ += rt.uniform(3, 11) * (1 if abs(t_) < 50 else 2.2)
    trp = E("PCG_Add", title="Driving cars: positions", points="\n".join(f"{x:.2f} 0 {z:.2f}" for x, z, _, _ in traffic))
    trw = E("PCG_Wrangle", title="Driving cars: heading, paint, lights on", code=(
        "fx = np.array([" + ", ".join(f"{a:g}" for _, _, a, _ in traffic) + "])\n"
        "fz = np.array([" + ", ".join(f"{b:g}" for _, _, _, b in traffic) + "])\n"
        "d = set(fx[@ptnum], 0 * @P.x, fz[@ptnum])\n"
        "@N = set(d.z, 0, -d.x)        # the car model is long in x\n"
        "@up = set(0, 1, 0) + 0 * @P\n@pscale = 1 + 0 * @P.x\n"
        's@name = "car"\ni@moving = 1 + 0 * @ptnum\n@speed = 8.0 + 3.0 * rand(@ptnum * 1.7 + 0.3)\n'
        "c = rand(@ptnum * 4.77 + 0.2)\n"
        "v@paint = where(c < 0.3, set(0.80, 0.80, 0.78), where(c < 0.5, set(0.06, 0.06, 0.07), where(c < 0.65,"
        " set(0.42, 0.44, 0.46), where(c < 0.8, set(0.55, 0.08, 0.06), set(0.10, 0.18, 0.38)))))"))
    g.link(trp, "geo", trw, "geo")
    pep = E("PCG_Add", title="People on the sidewalks: positions", points="\n".join(f"{x:.2f} 0 {z:.2f}" for x, z, _, _ in people))
    pew = E("PCG_Wrangle", title="People: walking along the street, clothes, a little height", code=(
        "fx = np.array([" + ", ".join(f"{a:g}" for _, _, a, _ in people) + "])\n"
        "fz = np.array([" + ", ".join(f"{b:g}" for _, _, _, b in people) + "])\n"
        "st = rand(@ptnum * 6.1 + 0.4) < 0.15           # standing about: any way round\n"
        "a = rand(@ptnum * 2.9) * 6.2832\n"
        "@N = where(st, set(sin(a), 0, cos(a)), set(fx[@ptnum], 0 * @P.x, fz[@ptnum]))\n"
        "@up = set(0, 1, 0) + 0 * @P\n"
        "@pscale = 0.9 + 0.2 * rand(@ptnum * 1.3 + 0.7)\n"
        "# the walkers mostly mid-stride (seven in ten), the rest and those standing about at rest\n"
        's@name = where(st | (rand(@ptnum * 8.3 + 0.9) > 0.7), "person", "person_walk")\n'
        "c = rand(@ptnum * 3.3 + 0.1)\n"
        "v@paint = where(c < 0.25, set(0.10, 0.10, 0.12), where(c < 0.45, set(0.25, 0.28, 0.40), where(c < 0.6,"
        " set(0.50, 0.38, 0.25), where(c < 0.72, set(0.60, 0.12, 0.10), where(c < 0.85, set(0.75, 0.72, 0.65),"
        " set(0.20, 0.35, 0.22))))))\n"
        "c2 = rand(@ptnum * 5.7 + 0.3)\n"
        "v@paint2 = where(c2 < 0.35, set(0.12, 0.14, 0.22), where(c2 < 0.6, set(0.09, 0.09, 0.10), where(c2 < 0.8,"
        " set(0.42, 0.38, 0.30), set(0.30, 0.32, 0.36))))\n"
        "c3 = rand(@ptnum * 9.1 + 0.6)\n"
        "v@hair = where(c3 < 0.4, set(0.06, 0.05, 0.04), where(c3 < 0.7, set(0.22, 0.14, 0.08), where(c3 < 0.85,"
        " set(0.55, 0.42, 0.25), set(0.62, 0.60, 0.58))))\n"
        "i@moving = where(st, 0, 1)\n"
        "@speed = 1.35 * @pscale"))
    g.link(pep, "geo", pew, "geo")
    fall0 = merge_all(E, "Furniture + cars + trees + yards + traffic + people", [fpn, cpk, pkw, yall, trw, pew])
    # the trees are placed per camera (near: the tree, far: impostor cards), the rest here
    fall = E("PCG_Blast", title="Furniture + cars (without the trees)", group='@name == "tree"', cls="point")
    g.link(fall0, "geo", fall, "geo")
    tpts = E("PCG_Blast", title="All tree points (street, park, lanes)", group='@name == "tree"', cls="point",
             keep_selected=True)
    g.link(fall0, "geo", tpts, "geo")
    fcp = E("PCG_CopyToPoints", title="Place the street furniture", piece_attribute="name",
            target_prim_attributes="paint paint2 hair moving")
    g.link(props, "geo", fcp, "source")
    g.link(fall, "geo", fcp, "points")
    FCC_CODE = (
                '@Cd = where((@material == "Car_Paint") | (@material == "Clothes"), @paint, @Cd)\n'
                '@Cd = where(@material == "Trousers", @paint2, where(@material == "Hair", @hair, @Cd))\n'
                "# at dusk: the lamp heads glow; a third of the cars have their lights on (white ahead, red behind)\n"
                'm = np.asarray(@material).reshape(-1)\n'
                'nm = np.asarray(@name).reshape(-1)\n'
                "on = (rand(@copynum * 7.13 + 0.4) < 0.33) | (@moving > 0)      # the driving cars all\n"
                'light = (m == "Car_Light") & on\n'
                "head = (nm == \"lamp\") & (@P.y > 4.75) & (@P.y < 4.9)\n"
                "@emit = where(light, @Cd * 3.0, set(0, 0, 0)) + set(2.2, 1.7, 1.1) * where(head, 1.0, 0.0)")
    fcc = E("PCG_Wrangle", title="Car paint → body colour", run_over="prim", code=FCC_CODE)
    g.link(fcp, "geo", fcc, "geo")
    # Context: low-detail city blocks around the plot -- extruded footprints with a whole-bay facade texture (one
    # 4 m × 3.5 m bay per image), the way a game fills the distance behind a hero area
    ctx = E("PCG_Grid", title="Context: 32 m blocks (640 m)", size_x=640.0, size_z=640.0, cols=21, rows=21)
    ctw = E("PCG_Wrangle", title="Context: which blocks, how tall", run_over="prim", code=(
        "x = @P.x\n"
        "z = @P.z\n"
        f"inside = (abs(x) < {hx + 14:g}) & (abs(z) < {hz + 14:g})\n"
        "street = (abs(x) < 20) | (abs(z) < 20)\n"
        "i@drop = inside | street\n"
        "d = sqrt(x * x + z * z)\n"
        "# low around the plot so the hero buildings read, taller toward the horizon\n"
        "f = floor(3 + 4 * rand(@primnum * 1.37) + 7 * smoothstep(110, 280, d) * rand(@primnum * 2.9))\n"
        "@h = f * 3.5\n"
        "i@far = where(rand(@primnum * 4.4) < 0.5, 0, 1)\n"
        "i@blk = @primnum"))
    g.link(ctx, "geo", ctw, "geo")
    ctb = E("PCG_Blast", title="Context: keep blocks", group="@drop == 1", cls="prim")
    g.link(ctw, "geo", ctb, "geo")
    cts = E("PCG_Primitive", title="Context: 27 m footprints (lanes between)", uniform_scale=0.88,
            unshare_points=True)
    g.link(ctb, "geo", cts, "geo")
    cte = E("PCG_PolyExtrude", title="Context: extrude by h", distance=1.0, use_local=True, distance_attrib="h",
            output_front=True)
    g.link(cts, "geo", cte, "geo")
    ctn = E("PCG_Normal", title="Context: face normals", add_to="prim")
    g.link(cte, "geo", ctn, "geo")
    ctu = E("PCG_UVProject", title="Context UVs: u = x / 4, v = y / 3.5 (one bay per image)", mode="box",
            fit_to_01=False, scale_u=0.25, scale_v=1.0 / 3.5)
    g.link(ctn, "geo", ctu, "geo")
    ctm = E("PCG_Wrangle", title="Context materials; blocks shaded by stands and each its own", run_over="prim", code=(
        "top = @N.y > 0.5\n"
        's@material = where(top, "M_RoofFlat", where(@far == 0, "M_FacadeFar", "M_FacadeFarBrick"))\n'
        "# the facade image is tinted (basecolor_tint): districts a few hundred metres across lighter or darker,\n"
        "# warmer or cooler, and each block a little different -- the distance no longer repeats one building\n"
        "st = noise(@P * 0.006 + 1.3)\n"
        "hu = noise(@P * 0.004 + 8.1) - 0.5\n"
        "br = (0.72 + 0.5 * st) * (0.9 + 0.2 * rand(@blk * 2.9 + 0.4))\n"
        "@Cd = where(top, set(0.36, 0.36, 0.36), set(br * (1 + 0.25 * hu), br, br * (1 - 0.25 * hu)))"))
    g.link(ctu, "geo", ctm, "geo")
    # rooftop clutter on the context blocks: a plant room and a smaller box per roof, each block its own size and turn
    crc_ = E("PCG_ExtractCentroid", title="Context: a point on each roof", run_over="primitives",
             method="average_position", output="points", use_transfer=True, transfer_attributes="h blk")
    g.link(cts, "geo", crc_, "geo")
    crw_ = E("PCG_Wrangle", title="Context roofs: height, turn, size", code=(
        "@P.y = @h\n"
        "a = floor(rand(@ptnum * 1.7) * 4) * 1.5708\n"
        "@N = set(sin(a), 0, cos(a))\n"
        "@up = set(0, 1, 0)\n"
        "@pscale = 0.7 + 0.7 * rand(@ptnum * 3.3)"))
    g.link(crc_, "geo", crw_, "geo")
    crb_ = boxes(E, "Context roof clutter", "M_RoofFlat", [(7.0, 3.0, 5.0, -3.0, 1.5, 2.0), (3.0, 1.6, 3.0, 6.0, 0.8, -5.0)])
    crk_ = E("PCG_Color", title="Context roof clutter: grey", attribute_class="prim", r=0.42, g=0.42, b=0.41)
    g.link(crb_, "geo", crk_, "geo")
    crp_ = E("PCG_CopyToPoints", title="Context roof clutter on the roofs")
    g.link(crk_, "geo", crp_, "source")
    g.link(crw_, "geo", crp_, "points")
    # secondary streets (Layout 1): their cells of the rules grid, asphalt just above the paving
    srd = E("PCG_Blast", title="Secondary street cells", cls="prim", keep_selected=True, group="@road == 3")
    g.link(sbk, "geo", srd, "geo")
    srm = E("PCG_Wrangle", title="Secondary streets: asphalt, a hair above the paving", run_over="prim",
            code='s@material = "Ground_Asphalt"\n@Cd = set(0.9, 0.9, 0.9) + 0 * @P')
    g.link(srd, "geo", srm, "geo")
    sru = E("PCG_Transform", title="Secondary streets: up 1 cm", ty=0.01)
    g.link(srm, "geo", sru, "geo")
    srv = E("PCG_UVProject", title="Secondary street UVs (1 UV = 1 m)", mode="box", fit_to_01=False, scale_u=1.0,
            scale_v=1.0)
    g.link(sru, "geo", srv, "geo")
    mg = E("PCG_Merge", title="Street, furniture, context (the buildings are drawn beside it)")
    g.link(gt, "geo", mg, "geo1")
    g.link(srv, "geo", mg, "geo2")
    g.link(swc, "geo", mg, "geo3")
    g.link(fcc, "geo", mg, "geo4")
    g.link(rpm, "geo", mg, "geo5")
    g.link(merge_all(E, "Context blocks + roof clutter", [ctm, crp_]), "geo", mg, "geo6")
    mg0 = mg
    mg = E("PCG_Merge", title="Block + green belt")
    g.link(mg0, "geo", mg, "geo1")
    g.link(lawnc, "geo", mg, "geo2")
    vp = E("PCG_Viewport", size=[520, 520])
    g.link(fv, "geo", vp, "geo")
    # The trees as each camera sees them: the tree itself within near_r, beyond it an impostor card (a quad facing
    # the camera, its uv on the atlas frame of the direction it is seen from, the four frames round it blended)
    # over a blob that only casts the shadow -- as the world tiles do, and an engine would. The atlas: Impostor
    # Textures of the street tree from the upper half of the sphere (8 × 8 frames of 128²)
    imt = E("PCG_ImpostorTextures", title="Street tree: impostor atlas (hemi-octahedral, 8 × 8 frames)",
            impostor_type="hemi_octahedron", sprite_resolution=128, frames_x=8, frames_y=8, textures=LEAF_TEXTURES)
    g.link(treen, "geo", imt, "geo")
    g.link(lfc, "cop", imt, "textures_cop")
    ilib = E("PCG_COPLayerMerge", title="Leaf card + impostor atlas (imp_tree_C / imp_tree_alpha)",
             layers="C alpha", prefix="imp_tree_", overwrite=True)
    g.link(lfc, "cop", ilib, "a")
    g.link(imt, "cop", ilib, "b")
    icu = E("PCG_AttribPromote", title="Card: uv to the points", original_name="uv", original_class="vertex",
            new_class="point", method="first_match", delete_original=True)
    g.link(imt, "card", icu, "geo")
    icm = E("PCG_Wrangle", title="Card: the impostor material, white, translucent", run_over="prim", code=(
        's@material = "imp_tree"\ns@name = "tree"\n@Cd = set(1, 1, 1) + 0 * @P\n@translucency = 0.35 + 0 * @primnum'))
    g.link(icu, "geo", icm, "geo")
    icn = E("PCG_Wrangle", title="Card: its normal toward the camera and up", code="@N = normalize(set(0, 0.6, 1) + 0 * @P)")
    g.link(icm, "geo", icn, "geo")
    ibs = E("PCG_Sphere", title="Tree shadow blob", radius=1.0, cols=6, rows=4)
    ibt = E("PCG_Transform", title="Blob: the crown's size", sx=2.3, sy=2.0, sz=2.3, ty=5.0)
    g.link(ibs, "geo", ibt, "geo")
    ibk = E("PCG_Wrangle", title="Blob: shadow only", run_over="prim", code='i@shadow_only = 1\ns@name = "tree"')
    g.link(ibt, "geo", ibk, "geo")

    def far_view(cam_, near_r, tag):
        cx, cy, cz = cam_
        tf = E("PCG_Wrangle", title=f"{tag}: trees near or far, the card's frame", code=(
            f"v = set({cx:.1f}, {cy:.1f}, {cz:.1f}) - @P\n"
            f"@far = (length(v) >= {near_r:.1f}) * 1\n"
            "# the hemi-octahedral frames round the direction to this camera (the atlas' 8 x 8 grid): the cell it\n"
            "# falls in, and where in it (the four frames at its corners are blended by that)\n"
            "d = normalize(set(v.x, clamp(v.y, 0, 1e9), v.z))\n"
            "s = abs(d.x) + abs(d.y) + abs(d.z)\n"
            "gx = ((d.x + d.z) / s + 1) * 3.5\n"
            "gy = ((d.x - d.z) / s + 1) * 3.5\n"
            "@fi = clamp(floor(gx), 0, 6)\n"
            "@fj = clamp(floor(gy), 0, 6)\n"
            "@ftx = clamp(gx - @fi, 0, 1)\n"
            "@fty = clamp(gy - @fj, 0, 1)\n"
            "@cn = normalize(v)"))
        g.link(tpts, "geo", tf, "geo")
        nb = E("PCG_Blast", title=f"{tag}: near trees", cls="point", group="@far > 0.5")
        g.link(tf, "geo", nb, "geo")
        nt = E("PCG_CopyToPoints", title=f"{tag}: near trees (the tree)", piece_attribute="name")
        g.link(props, "geo", nt, "source")
        g.link(nb, "geo", nt, "points")
        fb = E("PCG_Blast", title=f"{tag}: far trees", cls="point", group="@far < 0.5")
        g.link(tf, "geo", fb, "geo")
        fo = E("PCG_Wrangle", title=f"{tag}: far trees face the camera", code="@N = @cn\n@up = set(0, 1, 0) + 0 * @cn")
        g.link(fb, "geo", fo, "geo")
        fc = E("PCG_CopyToPoints", title=f"{tag}: impostor cards", piece_attribute="name",
               target_point_attributes="fi fj ftx fty")
        g.link(icn, "geo", fc, "source")
        g.link(fo, "geo", fc, "points")
        fu = E("PCG_Wrangle", title=f"{tag}: cards' uv on their frame", code=(
            "u = @uv.x\nw = @uv.y\nz = 0 * @fi\n"
            "@uv = set((@fi + u) / 8, (@fj + w) / 8, z)\n"
            "@uv2 = set((@fi + 1 + u) / 8, (@fj + w) / 8, z)\n"
            "@uv3 = set((@fi + u) / 8, (@fj + 1 + w) / 8, z)\n"
            "@uv4 = set((@fi + 1 + u) / 8, (@fj + 1 + w) / 8, z)\n"
            "@fw = set((1 - @ftx) * (1 - @fty), @ftx * (1 - @fty), (1 - @ftx) * @fty, @ftx * @fty)"))
        g.link(fc, "geo", fu, "geo")
        # the street's uv is on its vertices: the cards' first uv goes there too (the blend reads it there)
        fv_ = E("PCG_AttribPromote", title=f"{tag}: cards' uv to the vertices", original_name="uv",
                original_class="point", new_class="vertex", method="average", delete_original=True)
        g.link(fu, "geo", fv_, "geo")
        fs = E("PCG_CopyToPoints", title=f"{tag}: the cards' shadow blobs", piece_attribute="name")
        g.link(ibk, "geo", fs, "source")
        g.link(fb, "geo", fs, "points")
        m_ = E("PCG_Merge", title=f"{tag}: block + green belt + trees")
        g.link(mg, "geo", m_, "geo1")
        g.link(nt, "geo", m_, "geo2")
        g.link(fv_, "geo", m_, "geo3")
        g.link(fs, "geo", m_, "geo4")
        return m_

    mg_c1 = far_view((-104.0, 34.0, 66.0), 95.0, "Aerial")
    mg_c2 = far_view((-2.2, 1.7, 56.0), 70.0, "Street")
    # Hero shots: a low aerial over the crossing toward the tower, and one from the sidewalk at eye level
    cam1 = E("PCG_Camera", title="Camera: low aerial over the crossing", projection="perspective", mode="look_at",
             resolution_x=1600, resolution_y=900, fov=38.0, eye_x=-104.0, eye_y=34.0, eye_z=66.0,
             target_x=6.0, target_y=13.0, target_z=-10.0)
    pr = E("PCG_PreviewImage", width=1600, height=900, elevation=32.0, azimuth=30.0, shading="color",
           look="outdoor", textures=CITY_PREVIEW_TEXTURES, sun_elevation=30.0, sun_azimuth=250.0, haze=2.5,
           ground_color="0.40 0.39 0.36", clouds=0.35, cloud_seed=5, emit_attrib="")
    g.link(mg_c1, "geo", pr, "geo")
    g.link(bpv, "geo", pr, "extra_geo")
    g.link(ilib, "cop", pr, "textures_cop")
    g.link(cam1, "cam", pr, "camera")
    pv = E("PreviewImage", title="Assembled block", size=[520, 400])
    g.link(pr, "image", pv, "images")
    cam2 = E("PCG_Camera", title="Camera: eye level in the street", projection="perspective", mode="look_at",
             resolution_x=1600, resolution_y=900, fov=55.0, eye_x=-2.2, eye_y=1.7, eye_z=56.0,
             target_x=-0.5, target_y=8.0, target_z=-20.0)
    pr2 = E("PCG_PreviewImage", width=1600, height=900, elevation=10.0, azimuth=0.0, shading="color",
            look="outdoor", textures=CITY_PREVIEW_TEXTURES, sun_elevation=40.0, sun_azimuth=35.0, haze=2.5,
            ground_color="0.40 0.39 0.36", clouds=0.35, cloud_seed=5, emit_attrib="")
    g.link(mg_c2, "geo", pr2, "geo")
    g.link(bpv, "geo", pr2, "extra_geo")
    g.link(ilib, "cop", pr2, "textures_cop")
    g.link(cam2, "cam", pr2, "camera")
    pv2 = E("PreviewImage", title="Street level", size=[520, 400])
    g.link(pr2, "image", pv2, "images")
    # Dusk over the crossing: the sun 4 degrees under the horizon, a third of the windows lit (the buildings' emit),
    # every street lamp a point light at its head
    llp = E("PCG_Blast", title="Dusk: the lamps", group='@name != "lamp"', cls="point")
    g.link(fpn, "geo", llp, "geo")
    llw = E("PCG_Wrangle", title="Dusk: a light at each lamp head (warm)", code=(
        "@P = @P + set(0, 4.8, 0) + @N * 1.2\n"
        "@Cd = set(1.0, 0.74, 0.45) + 0 * @P\n"
        "@intensity = 55.0 + 0 * @P.y"))
    g.link(llp, "geo", llw, "geo")
    # the shop windows throw pools of light on the sidewalk: a weaker warm light before half of them
    slp = E("PCG_Wrangle", title="Dusk: a light before half the shop windows", code=(
        'nm = np.asarray(@name).reshape(-1)\n'
        'i@keep = where(((nm == "Wall_Shopfront") | (nm == "Wall_Arcade")) & (@floor == 0)'
        ' & (rand(@ptnum * 3.3 + 0.7) < 0.5), 1, 0)\n'
        "@P = @P + @N * 1.2 + set(0, 2.6, 0)\n"
        "@Cd = set(1.0, 0.80, 0.55) + 0 * @P\n"
        "@intensity = 16.0 + 0 * @P.y"))
    g.link(rl, "geo", slp, "geo")
    slk = E("PCG_Blast", title="Dusk: those shop lights", group="@keep == 0", cls="point")
    g.link(slp, "geo", slk, "geo")
    llw = merge_all(E, "Dusk: lamp and shop lights", [llw, slk])
    pr3 = E("PCG_PreviewImage", title="Dusk: the preview", width=1600, height=900, elevation=10.0, azimuth=0.0,
            shading="color", look="outdoor", textures=CITY_PREVIEW_TEXTURES, sun_elevation=-4.0, sun_azimuth=250.0,
            haze=2.0, ground_color="0.40 0.39 0.36", clouds=0.3, cloud_seed=5, exposure=2.2, emit_attrib="emit",
            light_range=30.0)
    g.link(mg_c1, "geo", pr3, "geo")
    g.link(bpv, "geo", pr3, "extra_geo")
    g.link(ilib, "cop", pr3, "textures_cop")
    g.link(llw, "geo", pr3, "lights")
    g.link(cam1, "cam", pr3, "camera")
    pv3 = E("PreviewImage", title="At dusk", size=[520, 400])
    g.link(pr3, "image", pv3, "images")
    # Weather: the street in the rain (overcast, the ground and roofs wet, puddles mirroring the sky, the shops lit), and the
    # block from the air under snow
    pr4 = E("PCG_PreviewImage", title="Rain: the preview", width=1600, height=900, elevation=10.0, azimuth=0.0,
            shading="color", look="outdoor", textures=CITY_PREVIEW_TEXTURES, sun_elevation=22.0, sun_azimuth=35.0,
            haze=7.0, ground_color="0.30 0.30 0.29", clouds=1.0, cloud_seed=7, exposure=1.3, emit_attrib="emit",
            light_range=30.0, wetness=1.0, rain=0.7)
    g.link(mg_c2, "geo", pr4, "geo")
    g.link(bpv, "geo", pr4, "extra_geo")
    g.link(ilib, "cop", pr4, "textures_cop")
    g.link(llw, "geo", pr4, "lights")
    g.link(cam2, "cam", pr4, "camera")
    pv4 = E("PreviewImage", title="In the rain", size=[520, 400])
    g.link(pr4, "image", pv4, "images")
    pr5 = E("PCG_PreviewImage", title="Snow: the preview", width=1600, height=900, elevation=10.0, azimuth=0.0,
            shading="color", look="outdoor", textures=CITY_PREVIEW_TEXTURES, sun_elevation=18.0, sun_azimuth=220.0,
            haze=3.0, ground_color="0.80 0.80 0.82", clouds=0.6, cloud_seed=4, exposure=1.0, emit_attrib="",
            snow_line=-60.0, snow_amount=1.0)
    g.link(mg_c1, "geo", pr5, "geo")
    g.link(bpv, "geo", pr5, "extra_geo")
    g.link(ilib, "cop", pr5, "textures_cop")
    g.link(cam1, "cam", pr5, "camera")
    pv5 = E("PreviewImage", title="Under snow", size=[520, 400])
    g.link(pr5, "image", pv5, "images")
    kpts = E("PCG_Add", title=f"{len(CITY_KIT)} points in rows (5 m apart)",
             points="\n".join(f"{5 * (i % 6)} 0 {-6 * (i // 6)}" for i in range(len(CITY_KIT))))
    kn = E("PCG_Wrangle", title="One piece per point", code=(
        "order = np.array([" + ", ".join(f'"{n_}"' for n_ in CITY_KIT) + "])\n"
        "s@name = order[@ptnum]\n"
        "@N = set(0, 0, 1)\n"
        "@up = set(0, 1, 0)"))
    g.link(kpts, "geo", kn, "geo")
    kcp = E("PCG_CopyToPoints", title="Kit laid out in a row", piece_attribute="name")
    g.link(kc, "geo", kcp, "source")
    g.link(kn, "geo", kcp, "points")
    kpr = E("PCG_PreviewImage", width=1600, height=1000, elevation=28.0,
            azimuth=-35.0, shading="color", look="studio", textures=CITY_TEXTURES)
    g.link(kcp, "geo", kpr, "geo")
    kpv = E("PreviewImage", title="kit", size=[520, 360])
    g.link(kpr, "image", kpv, "images")
    # ⑦ The same generator as one node: City Block holds this network (rules, setbacks, piece rules, roofs, Copy to
    # Points, facade variants) and expands it when it runs -- a generated block from its settings, with this kit
    F = Col(g, 3700, width=W)
    F.note((
        "⑦ **City Block (PCG)**: everything above from the rules grid to the facade variants as one node -- Layout "
        "(the table or a generated block), Seed, Density, Min / Max Floors, Setback Floors / Min. It holds the network "
        "and expands it into the graph when it runs (as the loop blocks do), so each node inside caches as usual. With "
        "nothing on Kit it builds the kit itself; here the kit above is linked in. buildings: the kit placed and "
        "coloured; pieces: the instance points (name, asset, bld, floor, facade) for Export Instances."),
        h=300, title="City Block: the generator as one node")
    cbn = F("PCG_CityBlock", title="City Block (a generated block, seed 7)", layout="generated", rand_seed=7,
            max_floors=10)
    g.link(kc, "geo", cbn, "kit")
    cbr = F("PCG_PreviewImage", title="City Block: the preview", width=1200, height=800, elevation=38.0,
            azimuth=-30.0, shading="color", look="studio", textures=CITY_TEXTURES)
    g.link(cbn, "buildings", cbr, "geo")
    cbv = F("PreviewImage", title="City Block", size=[W, 300])
    g.link(cbr, "image", cbv, "images")
    # ⑧ The traffic in time: the driving cars (8-11 m/s) and the walking people (about 1.35 m/s) move along their
    # lane or sidewalk, wrapping round at the ends of their run; their tracks over 10 s at 24 fps go into a table (an
    # engine plays them back), and a short street animation renders them (muted: select its nodes, Ctrl+M)
    F.note((
        "⑧ **The traffic in time.** The driving cars and the walking people move along their lane or sidewalk (each "
        "at its own speed, wrapping round at the end of its run). Their tracks -- 240 frames, 10 s at 24 fps -- go to "
        "`pcg/city/traffic/Traffic.csv` (frame, actor, position, rotation: an engine plays them back). The group "
        "below it renders 48 frames of the street with them moving (muted, a few minutes: select its nodes, Ctrl+M)."),
        h=260, title="Traffic in time")
    tra = merge_all(F, "Traffic: the driving cars and the people", [trw, pew])
    trm = F("PCG_Blast", title="Traffic: only those moving", cls="point", group="@moving == 0")
    g.link(tra, "geo", trm, "geo")

    def track_code(t_expr):
        """Wrangle: each mover t_expr seconds on along its heading, wrapping round its run (cars over the streets'
        reach, people over 240 m of sidewalk)."""
        return ("# the heading: a person faces it (N); the car model is long in x, so its N is the heading turned a\n"
                "# quarter right\n"
                'car_ = @name == "car"\n'
                "d = normalize(set(where(car_, 0 - @N.z, @N.x), 0 * @N.x, where(car_, @N.x, @N.z)))\n"
                "s = @P.x * d.x + @P.z * d.z\n"
                f'R = where(@name == "car", {reach * 0.6:.1f}, 120.0)\n'
                f"s2 = (s + @speed * ({t_expr}) + R) % (2 * R) - R\n"
                "@P = @P + d * (s2 - s)")
    trc = F("PCG_CopyAndTransform", title="Traffic: a copy per frame (240)", copies=240, copy_attribute="frame")
    g.link(trm, "geo", trc, "geo")
    trt = F("PCG_Wrangle", title="Traffic: each frame's place (24 fps), the actor's number", code=(
        "n_ = len(np.asarray(@ptnum).reshape(-1)) // 240\n"
        "i@actor = @ptnum % max(n_, 1)\n" + track_code("@frame / 24.0")))
    g.link(trc, "geo", trt, "geo")
    trx = F("PCG_ExportInstances", title="Traffic: the tracks (frame, actor, transform)",
            filename="pcg/city/traffic/Traffic", format="csv", asset_attribute="name", extra_attributes="frame actor")
    g.link(trt, "geo", trx, "points")
    M_ = (lambda *a, **k: F(*a, node_mode=2, **k))
    tfb = M_("PCG_ForEachFrameBegin", title="Traffic animation: each frame (48 at 24 fps)", frames=48, fps=24.0)
    g.link(trm, "geo", tfb, "geo")
    tfw = M_("PCG_Wrangle", title="Traffic animation: the movers this frame", code=track_code("seed / 24.0"))
    g.link(tfb, "geo", tfw, "geo")
    g.link(tfb, "frame", tfw, "rand_seed")
    tfc = M_("PCG_CopyToPoints", title="Traffic animation: cars and people placed", piece_attribute="name",
             target_prim_attributes="paint paint2 hair moving")
    g.link(props, "geo", tfc, "source")
    g.link(tfw, "geo", tfc, "points")
    tfp = M_("PCG_Wrangle", title="Traffic animation: paint, lights", run_over="prim", code=FCC_CODE)
    g.link(tfc, "geo", tfp, "geo")
    tst = M_("PCG_Blast", title="Traffic animation: the street without its movers", cls="prim", group="@moving == 1")
    g.link(mg_c2, "geo", tst, "geo")
    tmg = M_("PCG_Merge", title="Traffic animation: street + movers")
    g.link(tst, "geo", tmg, "geo1")
    g.link(tfp, "geo", tmg, "geo2")
    tpr = M_("PCG_PreviewImage", title="Traffic animation: the frame", width=640, height=360, elevation=10.0,
             azimuth=0.0, shading="color", look="outdoor", textures=CITY_PREVIEW_TEXTURES, sun_elevation=40.0,
             sun_azimuth=35.0, haze=2.5, ground_color="0.40 0.39 0.36", clouds=0.35, cloud_seed=5, emit_attrib="",
             supersampling=1)
    g.link(tmg, "geo", tpr, "geo")
    g.link(bpv, "geo", tpr, "extra_geo")
    g.link(ilib, "cop", tpr, "textures_cop")
    g.link(cam2, "cam", tpr, "camera")
    tci = M_("PCG_COPImport", title="Traffic animation: the frame as a COP", layer="C")
    g.link(tpr, "image", tci, "image")
    tfe = M_("PCG_ForEachFrameEnd", title="Traffic animation: all frames")
    g.link(tfb, "loop", tfe, "loop")
    g.link(tci, "cop", tfe, "cop")
    tse = M_("PCG_SequenceExport", title="Traffic animation: the frames as images", layer="C")
    g.link(tfe, "seq", tse, "seq")
    tsv = M_("SaveAnimatedWEBP", title="Traffic animation: save (24 fps)", filename_prefix="pcg/city/traffic/Street",
             fps=24.0)
    g.link(tse, "images", tsv, "images")
    return g


# ═══════════════════════════════════════════════════ Production 4: material library
# Shared by every material wrangle below: seamless fractal noise. pnoise() wraps the lattice with period = frequency, so
# with integer frequencies per metre every octave tiles on all four sides (noise() would leave a seam at the border).
MAT_FBM = (
    "# fbm(fx, fy, s, o): seamless fractal noise with fx × fy cells per metre (integers; unequal = stretched), seed s,\n"
    "# o octaves; normalized to roughly unit variance (about -2.5..2.5), so thresholds read the same at any octave count\n"
    "def fbm(fx, fy, s, o=4):\n"
    "    t = 0\n"
    "    a = 1.0\n"
    "    n = 0\n"
    "    for i in range(o):\n"
    "        t = t + a * (pnoise(set(@u * fx, @v * fy, s + i * 7.13), set(fx, fy, 0)) - 0.5)\n"
    "        n = n + a * a\n"
    "        fx = fx * 2\n"
    "        fy = fy * 2\n"
    "        a = a * 0.5\n"
    "    return t / (0.135 * sqrt(n))\n\n")

MAT_SRGB = ("# the colours above are picked as display (sRGB) values; the layer is linear -- Write File encodes it to sRGB\n"
            "@basecolor = clamp(c, 0, 1) ** 2.2\n")

# ── M_Wall: brick, 240 × 67 mm with 10 mm recessed joints (Pattern tile 4 × 13 per metre, gap 0.13 of 77 mm)
WALL_HEIGHT = MAT_FBM + (
    "# Height in metres (1024 px = 1 m; Height to Normal / AO use Strength 1, World Size 1, so the relief is real size)\n"
    "e = @pattern_edge / 1024\n"
    "r2 = rand(@pattern_id + 0.37)\n"
    "# chipped, irregular arrises: the brick outline is eaten back 0.5-3 mm by coarse noise, more on some bricks\n"
    "ee = e - clamp(0.0006 + 0.0010 * r2 + 0.0008 * fbm(48, 48, 3.1, 3), 0, 0.004)\n"
    "@brick = smoothstep(-0.0004, 0.0006, ee)\n"
    "# brick face: 3 mm rounded arris (quarter circle), a slight random tilt per brick, undulation, sand-struck pits\n"
    "t = clamp(ee / 0.003, 0, 1)\n"
    "arris = -0.003 * (1 - sqrt(1 - (1 - t) ** 2))\n"
    "tilt = 0.0015 * ((@pattern_uv.x - 0.5) * (rand(@pattern_id + 0.11) - 0.5)"
    " + (@pattern_uv.y - 0.5) * (rand(@pattern_id + 0.23) - 0.5))\n"
    "pits = -0.0012 * smoothstep(2.0, 2.6, fbm(192, 192, 5.5, 2))\n"
    "face = arris + tilt + 0.0005 * fbm(8, 8, 1.7, 4) + 0.00012 * fbm(256, 256, 2.9, 2) + pits\n"
    "@pits = smoothstep(2.0, 2.6, fbm(192, 192, 5.5, 2))\n"
    "# joint: struck 7 mm back from the face, sandy\n"
    "mortar = -0.007 + 0.0003 * fbm(160, 160, 9.1, 3)\n"
    "@height = lerp(mortar, face, @brick)\n")

WALL_COLOR = MAT_FBM + (
    "r = @pattern_rand\n"
    "r2 = rand(@pattern_id + 0.37)\n"
    "r3 = rand(@pattern_id + 0.71)\n"
    "# brick bodies: a spread of reds and oranges, ~12 % dark over-fired (clinker), a few pale buff ones\n"
    "body = lerp(set(0.50, 0.22, 0.14), set(0.68, 0.36, 0.22), r)\n"
    "body = where(r2 > 0.88, lerp(set(0.30, 0.15, 0.11), set(0.40, 0.21, 0.15), r3), body)\n"
    "body = where(r2 < 0.05, set(0.70, 0.52, 0.36), body)\n"
    "# inside each brick: mottling, a darker fire flash towards one end, dark iron specks\n"
    "m = fbm(16, 16, 2.3, 4)\n"
    "body = body * (1 + 0.07 * m)\n"
    "end = where(r3 > 0.5, @pattern_uv.x, 1 - @pattern_uv.x)\n"
    "body = body * (1 - 0.30 * smoothstep(0.55, 1.0, end) * smoothstep(0.4, 0.9, r))\n"
    "body = lerp(body, set(0.16, 0.09, 0.07), 0.7 * smoothstep(2.1, 2.6, fbm(320, 320, 7.7, 2)))\n"
    "body = lerp(body, body * 0.75, @pits)\n"
    "# mortar: lime-grey, sand grains\n"
    "mortar = set(0.60, 0.58, 0.54) * (1 + 0.06 * fbm(96, 96, 8.8, 3))\n"
    "c = lerp(mortar, body, @brick)\n"
    "# efflorescence (pale salt bloom) in large soft patches, and grime that collects in the cavities\n"
    "c = lerp(c, set(0.80, 0.78, 0.74), 0.35 * smoothstep(0.9, 2.0, fbm(3, 3, 4.4, 3)) * smoothstep(0.0, 1.2, fbm(64, 64, 2.2, 3)))\n"
    "c = c * lerp(0.72, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(lerp(0.95, 0.84 + 0.04 * m, @brick) + 0.08 * @pits, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── Ground_Cobble: rounded field cobbles ~12 cm (Voronoi 8 × 8), sand / soil joints, moss
COBBLE_HEIGHT = MAT_FBM + (
    "e = @pattern_edge / 1024\n"
    "r2 = rand(@pattern_id + 0.5)\n"
    "# joint: 8 mm either side of the cell edge, wobbly; stone foot sits 2 cm down in the bedding sand\n"
    "jw = 0.008 + 0.0018 * fbm(24, 24, 1.3, 3)\n"
    "@stone = smoothstep(0.0, 0.0015, e - jw)\n"
    "t = clamp((e - jw) / 0.008, 0, 1)\n"
    "@shoulder = t\n"
    "# the stone's form is a dome from the distance to the cell centre (round, smooth everywhere); the distance to the\n"
    "# joint only gives a narrow 8 mm rounded lip -- a wide ramp on it would show the Voronoi corners as pyramid facets\n"
    "shoulder = sqrt(1 - (1 - t) ** 2)\n"
    "dome = 1 - clamp(@pattern_dist / 0.75, 0, 1.2) ** 2\n"
    "top = 0.008 + 0.026 * clamp(dome, -0.3, 1) + 0.006 * (r2 - 0.5)\n"
    "stone = -0.02 + shoulder * (top + 0.0012 * fbm(24, 24, 4.2, 3))"
    " + 0.00015 * fbm(256, 256, 6.1, 2) - 0.0008 * smoothstep(1.7, 2.4, fbm(96, 96, 7.3, 2))\n"
    "joint = -0.02 + 0.0018 * fbm(64, 64, 2.6, 3)\n"
    "@height = lerp(joint, stone, @stone)\n")

COBBLE_COLOR = MAT_FBM + (
    "r = @pattern_rand\n"
    "r2 = rand(@pattern_id + 0.5)\n"
    "r3 = rand(@pattern_id + 0.9)\n"
    "# one stone type per cobble: grey granite, warm sandstone, blue-grey basalt, pink granite\n"
    "c = where(r < 0.4, set(0.55, 0.54, 0.52), where(r < 0.65, set(0.58, 0.52, 0.44),"
    " where(r < 0.88, set(0.40, 0.41, 0.42), set(0.58, 0.50, 0.47))))\n"
    "c = c * (0.82 + 0.3 * r2)\n"
    "# granite-like grain (light and dark crystals) and mottling\n"
    "g = fbm(256, 256, 3.7 + r3 * 40, 2)\n"
    "c = c * (1 + 0.10 * g + 0.06 * fbm(24, 24, 5.9 + r3 * 40, 3))\n"
    "c = lerp(c, set(0.12, 0.12, 0.12), 0.6 * smoothstep(1.6, 2.2, g))\n"
    "c = lerp(c, set(0.85, 0.84, 0.80), 0.5 * smoothstep(1.7, 2.3, -g))\n"
    "# dirt collects round each stone's foot\n"
    "soil = lerp(set(0.27, 0.23, 0.18), set(0.44, 0.39, 0.32), smoothstep(-1.2, 1.2, fbm(16, 16, 8.2, 3)))\n"
    "c = lerp(c, soil * 0.9, 0.5 * (1 - smoothstep(0.0, 0.9, @shoulder)) + 0.25 * smoothstep(0.3, 1.0, @pattern_dist / 0.75))\n"
    "c = lerp(soil, c, @stone)\n"
    "# moss in the joints (and creeping onto the stone feet) in large patches\n"
    "mz = smoothstep(0.2, 1.2, fbm(4, 4, 1.9, 3)) * smoothstep(-0.6, 0.8, fbm(80, 80, 2.4, 2))\n"
    "mz = mz * (1 - smoothstep(0.1, 0.4, @shoulder) * @stone)\n"
    "c = lerp(c, lerp(set(0.24, 0.30, 0.11), set(0.36, 0.42, 0.17), smoothstep(-1, 1, fbm(60, 60, 4.8, 2))), mz)\n"
    "c = c * lerp(0.7, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "# worn stone tops are smoother than the sides; joints and moss are fully rough\n"
    "@roughness = clamp(lerp(1.0, 0.72 - 0.18 * @shoulder, @stone) + 0.3 * mz, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_Door: vertical tongue-and-groove planks, 12.5 cm wide, a butt joint per metre at a different height per plank
DOOR_HEIGHT = MAT_FBM + (
    "N = 8\n"
    "x = @u * N\n"
    "col = floor(x)\n"
    "pu = x - col\n"
    "cr = rand(col + 0.13)\n"
    "pv = frac(@v + rand(col + 0.57))\n"
    "e = min(min(pu, 1 - pu) / N, min(pv, 1 - pv))\n"
    "@plank = smoothstep(0.0015, 0.0027, e)\n"
    "@pu = pu\n"
    "@cr = cr\n"
    "# grain: flat-sawn growth rings running along the plank, warped by noise stretched along it; knots deflect it\n"
    "has = where(rand(col + 0.9) > 0.45, 1.0, 0.0)\n"
    "du = (pu - 0.25 - 0.5 * rand(col + 0.21)) / N\n"
    "dv = frac(@v - rand(col + 0.33) + 0.5) - 0.5\n"
    "dk = sqrt(du * du + (dv * 0.35) ** 2)\n"
    "@knot = has * (1 - smoothstep(0.007, 0.012, dk))\n"
    "phase = pu * 3.0 + 0.5 * fbm(32, 2, 3.3 + cr * 50, 4) + cr * 7 + has * 2.5 * exp(-dk / 0.015)\n"
    "ring = frac(phase * 2.2)\n"
    "late = smoothstep(0.62, 0.86, ring) * (1 - smoothstep(0.90, 1.0, ring))\n"
    "@late = late\n"
    "@pores = smoothstep(0.8, 2.0, fbm(256, 8, 6.6 + cr * 50, 2))\n"
    "# nails: two battens per metre, one nail per plank on each, 9 mm heads\n"
    "nv = min(abs(frac(@v) - 0.15), abs(frac(@v) - 0.65))\n"
    "nu = (pu - 0.5) / N\n"
    "dn = sqrt(nu * nu + nv * nv)\n"
    "@dn = dn\n"
    "@nail = 1 - smoothstep(0.0040, 0.0050, dn)\n"
    "# relief: weathered grain (soft earlywood worn back), slight cupping, 1.2 mm rounded plank edges, V joints 4 mm deep\n"
    "t = clamp((e - 0.0015) / 0.0012, 0, 1)\n"
    "face = -0.0006 * (2 * pu - 1) ** 2 + 0.00035 * late - 0.00015 * @pores + 0.0004 * @knot"
    " - 0.0012 * (1 - sqrt(1 - (1 - t) ** 2))\n"
    "@height = lerp(-0.004, face, @plank) + @nail * 0.0012 * sqrt(clamp(1 - (dn / 0.005) ** 2, 0, 1))\n")

DOOR_COLOR = MAT_FBM + (
    "cr = @cr\n"
    "# stained softwood, one tone per plank; darker latewood lines, pores, knots\n"
    "wood = lerp(set(0.44, 0.29, 0.17), set(0.58, 0.40, 0.25), cr)\n"
    "wood = wood * (1 - 0.30 * @late) * (1 - 0.12 * @pores) * (1 + 0.05 * fbm(8, 2, 1.1 + cr * 50, 3))\n"
    "wood = lerp(wood, set(0.24, 0.14, 0.08), @knot * 0.85)\n"
    "# weathering: sun-greyed patches, darker grime in the joints\n"
    "wood = lerp(wood, set(0.52, 0.49, 0.44), 0.35 * smoothstep(0.3, 1.8, fbm(3, 2, 7.4, 3)))\n"
    "wood = lerp(set(0.10, 0.07, 0.05), wood, @plank)\n"
    "# nails: dark steel heads, a rust halo, and a rust run below each nail\n"
    "nu = (@pu - 0.5) / 8\n"
    "nvb = where(abs(frac(@v) - 0.15) < abs(frac(@v) - 0.65), frac(@v) - 0.15, frac(@v) - 0.65)\n"
    "run = (1 - smoothstep(0.002, 0.005, abs(nu))) * smoothstep(-0.07, -0.004, nvb) * where(nvb < 0, 1.0, 0.0)\n"
    "halo = 1 - smoothstep(0.005, 0.011, @dn)\n"
    "rust = clamp(halo * 0.7 + run * 0.45 * (0.6 + 0.4 * fbm(16, 64, 9.3, 2)), 0, 1)\n"
    "c = lerp(wood, set(0.38, 0.19, 0.08), rust)\n"
    "c = lerp(c, set(0.22, 0.22, 0.23), @nail)\n"
    "c = c * lerp(0.75, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(lerp(0.95, 0.72 - 0.06 * @late, @plank) + 0.15 * rust, 0, 1) * (1 - @nail) + 0.45 * @nail\n"
    "@metallic = @nail * 0.9\n") + MAT_SRGB

# ── M_Roof: standing-seam metal, pans 50 cm wide, painted, chipping to galvanized steel, rust runs
ROOF_HEIGHT = MAT_FBM + (
    "S = 2\n"
    "# seams at u = 0.25 / 0.75, so the tile border falls mid-pan (x = 0 / 1 is the seam centre)\n"
    "x = frac(@u * S + 0.5)\n"
    "dx = min(x, 1 - x) / S\n"
    "# standing seam: 25 mm tall, 20 mm wide, rounded cap; two shallow stiffening ribs in each pan; oil-canning waviness\n"
    "@seam = 1 - smoothstep(0.008, 0.011, dx)\n"
    "cap = sqrt(clamp(1 - (dx / 0.011) ** 2, 0, 1))\n"
    "dr = min(abs(x - 1 / 3), abs(x - 2 / 3)) / S\n"
    "rib = 0.0015 * (1 - smoothstep(0.002, 0.007, dr))\n"
    "oil = 0.0008 * fbm(2, 3, 1.1, 3) * smoothstep(0.02, 0.08, dx)\n"
    "@height = 0.025 * cap ** 0.35 * @seam + rib + oil + 0.00003 * fbm(256, 256, 4.4, 2)\n")

ROOF_COLOR = MAT_FBM + (
    "# chips: sharp-edged flakes, far more likely on the seam caps; a pale primer rim round each\n"
    "chn = fbm(24, 24, 7.7, 4) + 1.4 * @seam + 0.5 * fbm(4, 4, 3.0, 2)\n"
    "chip = smoothstep(1.85, 1.95, chn)\n"
    "rim = smoothstep(1.6, 1.85, chn) * (1 - chip)\n"
    "# paint: dark slate green, chalky sun-fading in big patches, dirt streaks running down the fall line\n"
    "paint = set(0.24, 0.33, 0.31) * (1 + 0.04 * fbm(32, 32, 2.2, 3))\n"
    "paint = lerp(paint, set(0.44, 0.49, 0.47), 0.45 * smoothstep(-0.5, 1.8, fbm(2, 3, 5.1, 3)))\n"
    "st = smoothstep(0.2, 1.8, fbm(64, 2, 5.5, 3))\n"
    "paint = paint * (1 - 0.16 * st)\n"
    "metal = set(0.62, 0.63, 0.64) * (1 + 0.05 * fbm(48, 48, 6.3, 2))\n"
    "c = lerp(lerp(paint, set(0.58, 0.58, 0.55), rim), metal, chip)\n"
    "# rust: on part of the bare metal, plus thin rust runs in the streak lines of rustier regions\n"
    "rr = smoothstep(0.0, 1.2, fbm(40, 40, 3.3, 3))\n"
    "runs = smoothstep(1.1, 2.0, fbm(48, 3, 9.9, 3)) * smoothstep(0.3, 1.5, fbm(3, 3, 2.2, 2))\n"
    "rust = clamp(chip * rr + 0.6 * runs * (1 - chip), 0, 1)\n"
    "c = lerp(c, lerp(set(0.36, 0.17, 0.07), set(0.52, 0.28, 0.12), smoothstep(-1, 1, fbm(96, 96, 1.4, 2))), rust)\n"
    "c = c * lerp(0.8, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@metallic = chip * (1 - rust)\n"
    "@roughness = clamp(lerp(0.52 + 0.15 * st, 0.32, chip) + 0.5 * rust, 0, 1)\n") + MAT_SRGB

# ── M_Trim: painted precast concrete / stucco (bands, sills, frames, cornices): any orientation, any size
TRIM_HEIGHT = MAT_FBM + (
    "@pores = smoothstep(1.7, 2.3, fbm(180, 180, 5.2, 2))\n"
    "@height = 0.0003 * fbm(16, 16, 1.2, 4) + 0.0001 * fbm(256, 256, 3.4, 2) - 0.0007 * @pores\n")

TRIM_COLOR = MAT_FBM + (
    "c = set(0.80, 0.78, 0.72) * (1 + 0.035 * fbm(6, 6, 2.5, 4) + 0.02 * fbm(128, 128, 7.1, 2))\n"
    "c = lerp(c, c * 0.55, @pores)\n"
    "# rain-washed grime in vertical runs, heavier in a few places\n"
    "grime = smoothstep(0.3, 2.2, fbm(12, 2, 8.6, 4)) * smoothstep(-0.8, 1.2, fbm(2, 2, 3.9, 2))\n"
    "c = lerp(c, set(0.50, 0.48, 0.44), 0.3 * grime)\n"
    "c = c * lerp(0.8, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(0.82 + 0.06 * fbm(32, 32, 1.8, 2) + 0.1 * @pores, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_Glass: window glass (opaque PBR: dark tint, very smooth), with a dirt film, drips and smudges
GLASS_HEIGHT = MAT_FBM + (
    "# float glass is almost flat: 0.1 mm long waves just break up reflections\n"
    "@height = 0.0001 * fbm(2, 3, 1.5, 3)\n")

GLASS_COLOR = MAT_FBM + (
    "film = smoothstep(0.2, 1.8, fbm(4, 4, 6.2, 4))\n"
    "drip = smoothstep(1.2, 2.1, fbm(80, 3, 2.8, 3))\n"
    "smudge = smoothstep(0.8, 2.0, fbm(20, 20, 9.4, 3))\n"
    "dirt = clamp(0.5 * film + 0.6 * drip, 0, 1)\n"
    "c = lerp(set(0.10, 0.13, 0.14), set(0.32, 0.30, 0.27), 0.4 * dirt)\n"
    "@ao = 1\n"
    "@roughness = clamp(0.04 + 0.35 * dirt + 0.12 * smudge, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_Metal: powder-coated dark steel (railings, canopies) with scratches to bare steel, scuffs, rust pinholes
METAL_HEIGHT = MAT_FBM + (
    "# scratches: thin lines along a few directions. Directions use integer (a, b), so the rotated coordinates stay\n"
    "# periodic over the 1 m tile; each line is cut into short pieces by noise along it\n"
    "sc = 0\n"
    "for k, (a, b, K) in enumerate(((1, 0, 23), (0, 1, 17), (1, 1, 19), (1, -1, 29), (2, 1, 13), (1, -2, 11))):\n"
    "    along = a * @u + b * @v\n"
    "    across = -b * @u + a * @v\n"
    "    q = across * K + 0.2 * (pnoise(set(along * 8, across * K, k * 3.1), set(8, K, 0)) - 0.5)\n"
    "    line = 1 - smoothstep(0.0, 0.0004 * K * sqrt(a * a + b * b), abs(frac(q) - 0.5))\n"
    "    seg = smoothstep(0.62, 0.70, pnoise(set(along * 24, across * K, k * 5.7 + 2), set(24, K, 0)))\n"
    "    sc = max(sc, line * seg)\n"
    "@scratch = sc\n"
    "@height = 0.00004 * fbm(220, 220, 3.3, 2) - 0.00008 * sc\n")

METAL_COLOR = MAT_FBM + (
    "coat = set(0.18, 0.19, 0.20) * (1 + 0.05 * fbm(12, 12, 1.6, 3))\n"
    "scuff = smoothstep(0.6, 2.0, fbm(8, 8, 4.1, 4))\n"
    "coat = lerp(coat, set(0.27, 0.28, 0.29), 0.6 * scuff)\n"
    "rust = smoothstep(2.0, 2.4, fbm(40, 40, 6.6, 3))\n"
    "c = lerp(coat, set(0.56, 0.57, 0.58), @scratch)\n"
    "c = lerp(c, set(0.38, 0.19, 0.09), rust)\n"
    "@ao = @ao_h\n"
    "@metallic = @scratch * (1 - rust)\n"
    "@roughness = clamp(lerp(lerp(0.45, 0.33, scuff), 0.3, @scratch) + 0.5 * rust, 0, 1)\n") + MAT_SRGB

# ── M_Sign: enamel-painted sign panel, sun-faded, craquelure (Voronoi 28 × 28) and flaking to grey primer
SIGN_HEIGHT = MAT_FBM + (
    "gate = smoothstep(-0.2, 1.0, fbm(4, 4, 2.7, 3))\n"
    "@crack = (1 - smoothstep(0.3, 1.4, @pattern_edge)) * gate * smoothstep(-0.5, 0.8, fbm(32, 32, 4.4, 2))\n"
    "@flake = smoothstep(1.55, 1.65, fbm(12, 12, 8.1, 4) + 0.7 * gate)\n"
    "# brush marks run along the panel (u); paint is 0.25 mm thick where it flaked off\n"
    "@height = 0.00006 * fbm(4, 96, 5.3, 3) - 0.0002 * @crack - 0.00025 * @flake\n")

SIGN_COLOR = MAT_FBM + (
    "paint = set(0.74, 0.55, 0.24) * (1 + 0.04 * fbm(4, 96, 5.3, 3))\n"
    "paint = lerp(paint, set(0.80, 0.72, 0.56), 0.5 * smoothstep(-0.4, 1.8, fbm(2, 2, 6.8, 3)))\n"
    "c = lerp(paint, set(0.22, 0.18, 0.13), 0.75 * @crack)\n"
    "primer = set(0.52, 0.52, 0.50) * (1 + 0.06 * fbm(64, 64, 1.9, 2))\n"
    "c = lerp(c, primer, @flake)\n"
    "c = c * lerp(0.8, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(0.5 + 0.2 * smoothstep(-0.4, 1.8, fbm(2, 2, 6.8, 3)) + 0.3 * @flake + 0.2 * @crack, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_BrickBuff: the same bricks in a buff / grey-yellow clay (London stock look), sooty in patches (pcg123)
BUFF_COLOR = MAT_FBM + (
    "r = @pattern_rand\n"
    "r2 = rand(@pattern_id + 0.37)\n"
    "r3 = rand(@pattern_id + 0.71)\n"
    "# yellow-grey stock bricks, a few purple-brown and orange ones mixed in\n"
    "body = lerp(set(0.62, 0.53, 0.38), set(0.76, 0.67, 0.50), r)\n"
    "body = where(r2 > 0.965, lerp(set(0.46, 0.36, 0.30), set(0.55, 0.42, 0.33), r3), body)\n"
    "body = where(r2 < 0.03, set(0.72, 0.50, 0.33), body)\n"
    "m = fbm(16, 16, 2.3, 4)\n"
    "body = body * (1 + 0.08 * m)\n"
    "body = lerp(body, set(0.20, 0.17, 0.14), 0.6 * smoothstep(2.0, 2.6, fbm(320, 320, 7.7, 2)))\n"
    "body = lerp(body, body * 0.75, @pits)\n"
    "mortar = set(0.66, 0.64, 0.60) * (1 + 0.06 * fbm(96, 96, 8.8, 3))\n"
    "c = lerp(mortar, body, @brick)\n"
    "# city soot: broad dark patches, heavier on some bricks\n"
    "soot = smoothstep(0.4, 2.0, fbm(3, 3, 6.1, 3)) * (0.6 + 0.4 * r3)\n"
    "c = lerp(c, c * 0.45, 0.55 * soot)\n"
    "c = c * lerp(0.72, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(lerp(0.95, 0.86 + 0.04 * m, @brick) + 0.08 * @pits, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_Stucco: painted lime render over masonry: trowel undulation, hairline cracks (Voronoi 6 × 6), patches where the
#    paint and render fell off showing brick-coloured base, rain streaks and a dirty plinth zone (pcg123)
STUCCO_HEIGHT = MAT_FBM + (
    "gate = smoothstep(0.9, 1.8, fbm(3, 3, 5.5, 3))\n"
    "@crack = (1 - smoothstep(0.2, 1.2, @pattern_edge)) * gate * smoothstep(-0.4, 0.9, fbm(24, 24, 1.1, 2))\n"
    "@spall = smoothstep(2.05, 2.2, fbm(3, 3, 3.3, 5) + 0.35 * fbm(24, 24, 6.2, 2))\n"
    "trowel = 0.0008 * fbm(4, 4, 2.2, 3) + 0.00025 * fbm(32, 32, 7.4, 3) + 0.00006 * fbm(256, 256, 9.9, 2)\n"
    "@height = trowel - 0.0004 * @crack - 0.006 * @spall\n")

STUCCO_COLOR = MAT_FBM + (
    "paint = set(0.84, 0.77, 0.63) * (1 + 0.04 * fbm(3, 3, 4.6, 3) + 0.015 * fbm(64, 64, 2.7, 2))\n"
    "# old coats of paint showing through where the top coat weathered thin\n"
    "paint = lerp(paint, set(0.80, 0.70, 0.62), 0.45 * smoothstep(0.6, 2.0, fbm(6, 6, 8.3, 4)))\n"
    "base = set(0.58, 0.54, 0.47) * (1 + 0.12 * fbm(48, 48, 1.5, 3))   # the grey lime render under the paint\n"
    "c = lerp(paint, set(0.60, 0.56, 0.50), 0.12 * @crack)\n"
    "c = lerp(c, base, @spall)\n"
    "streak = smoothstep(0.2, 2.0, fbm(16, 1, 6.9, 4)) * smoothstep(-0.6, 1.0, fbm(2, 2, 1.7, 2))\n"
    "c = lerp(c, set(0.42, 0.40, 0.36), 0.35 * streak)\n"
    "c = c * lerp(0.78, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(0.88 + 0.06 * fbm(16, 16, 3.1, 2) + 0.06 * @spall, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── Ground_Asphalt: road asphalt, aggregate up to 8 mm, polished wheel tracks, tar-sealed cracks, oil stains (pcg123)
ASPHALT_HEIGHT = MAT_FBM + (
    "agg = fbm(160, 160, 2.1, 2)\n"
    "@stone = smoothstep(0.9, 1.8, agg)\n"
    "@seal = (1 - smoothstep(0.5, 3.0, @pattern_edge)) * smoothstep(0.3, 1.2, fbm(3, 3, 4.2, 3))\n"
    "@height = 0.0015 * @stone + 0.0004 * fbm(48, 48, 6.6, 2) - 0.001 * smoothstep(1.6, 2.2, -agg)"
    " + 0.0004 * @seal\n")

ASPHALT_COLOR = MAT_FBM + (
    "c = set(0.25, 0.25, 0.245) * (1 + 0.08 * fbm(8, 8, 1.4, 3))\n"
    "# aggregate: light and dark stones, some worn to their colour on top\n"
    "c = lerp(c, set(0.37, 0.36, 0.35), 0.5 * @stone * smoothstep(-0.5, 1.5, fbm(320, 320, 8.8, 2)))\n"
    "c = lerp(c, set(0.08, 0.08, 0.08), 0.6 * smoothstep(1.7, 2.3, fbm(220, 220, 3.9, 2)))\n"
    "# sun-bleached surface in big soft patches, oil drips, black tar on the sealed cracks\n"
    "c = lerp(c, set(0.36, 0.36, 0.35), 0.4 * smoothstep(-0.5, 1.8, fbm(2, 2, 7.2, 3)))\n"
    "oil = smoothstep(1.6, 2.3, fbm(6, 6, 9.4, 3))\n"
    "c = lerp(c, set(0.10, 0.10, 0.11), 0.5 * oil)\n"
    "c = lerp(c, set(0.04, 0.04, 0.04), 0.9 * @seal)\n"
    "c = c * lerp(0.75, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(0.9 - 0.25 * @stone * 0.5 - 0.35 * oil - 0.3 * @seal, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_RoofFlat: flat-roof bitumen membrane with mineral grit (lighter than road asphalt), ponding stains (pcg123)
ROOFFLAT_COLOR = MAT_FBM + (
    "c = set(0.36, 0.36, 0.35) * (1 + 0.07 * fbm(8, 8, 2.4, 3))\n"
    "c = lerp(c, set(0.52, 0.51, 0.49), 0.5 * @stone)\n"
    "pond = smoothstep(0.6, 2.0, fbm(2, 2, 5.1, 3))\n"
    "c = lerp(c, set(0.24, 0.24, 0.23), 0.45 * pond)\n"
    "c = lerp(c, set(0.16, 0.16, 0.16), 0.9 * @seal)\n"
    "c = c * lerp(0.75, 1.0, @ao_h)\n"
    "@ao = @ao_h\n"
    "@roughness = clamp(0.92 - 0.2 * pond, 0, 1)\n"
    "@metallic = 0\n") + MAT_SRGB

# ── M_FacadeFar*: one whole facade bay (4 m × 3.5 m: wall, window with frame and sill, floor band) in a 1024² image,
#    for the low-detail context buildings around the city block. UVs there are box projections at u = x / 4,
#    v = y / 3.5, so bays line up with corners and floors (pcg123)
def _far_height():
    return MAT_FBM + (
        "x = @u\n"
        "y = @v\n"
        "win = smoothstep(0.0, 0.004, min(min(x - 0.31, 0.69 - x), min(y - 0.26, 0.84 - y)))\n"
        "frame = smoothstep(0.0, 0.004, min(min(x - 0.29, 0.71 - x), min(y - 0.24, 0.86 - y))) * (1 - win)\n"
        "mull = (1 - smoothstep(0.004, 0.008, abs(x - 0.5))) * win\n"
        "band = smoothstep(0.0, 0.004, y - 0.955)\n"
        "sill = smoothstep(0.0, 0.003, min(min(x - 0.28, 0.72 - x), min(y - 0.215, 0.24 - y)))\n"
        "@win = win * (1 - mull)\n"
        "@frame = clamp(frame + mull, 0, 1)\n"
        "@band = band\n"
        "# metres: window glass 15 cm back, frame 10 cm back, sill and band 4 cm proud\n"
        "@height = -0.15 * @win - 0.1 * @frame + 0.04 * clamp(band + sill, 0, 1) + 0.0006 * fbm(8, 7, 2.2, 3)\n")


def _far_color(wall):
    return MAT_FBM + (
        f"wall = set({wall})\n"
        "c = wall * (1 + 0.05 * fbm(8, 7, 4.4, 3))\n"
        "c = lerp(c, set(0.82, 0.80, 0.75), @band)\n"
        "# glass: dark with a lighter sky reflection toward the top, some windows lit warm or with curtains\n"
        "glass = lerp(set(0.07, 0.09, 0.11), set(0.20, 0.24, 0.28), smoothstep(0.3, 0.85, @v))\n"
        "c = lerp(c, set(0.86, 0.85, 0.82), @frame)\n"
        "c = lerp(c, glass, @win)\n"
        "c = c * lerp(0.7, 1.0, @ao_h)\n"
        "@ao = @ao_h\n"
        "@roughness = clamp(0.85 - 0.75 * @win - 0.2 * @frame, 0, 1)\n"
        "@metallic = 0\n") + MAT_SRGB


# name, title, source ("tile"/"cell" Pattern kwargs or None = blank image), height code, colour code, one-line summary
MATERIALS = (
    ("M_Wall", "brick wall", dict(kind="tile", counts="4 13", offset=0.5, gap=0.13, bevel=0.08,
                                  jitter=1.0, rand_seed=5), WALL_HEIGHT, WALL_COLOR,
     "240 × 67 mm bricks, 10 mm joints struck 7 mm back, chipped arrises, per-brick colour (reds, clinker, buff), "
     "fire flash, iron specks, salt bloom"),
    ("Ground_Cobble", "cobblestones", dict(kind="cell", counts="8 8", jitter=0.85, gap=0.0, rand_seed=4),
     COBBLE_HEIGHT, COBBLE_COLOR,
     "~12 cm domed field stones in sand, four stone types (granite, sandstone, basalt, pink granite) with grain, "
     "soil round the feet, moss in the joints"),
    ("M_Door", "wooden planks", None, DOOR_HEIGHT, DOOR_COLOR,
     "vertical 12.5 cm planks, V joints, staggered butt joints, growth rings deflected by knots, nails with rust runs"),
    ("M_Roof", "standing-seam roof", None, ROOF_HEIGHT, ROOF_COLOR,
     "25 mm seams every 50 cm, stiffening ribs, oil canning; paint chipping to galvanized steel (metallic), "
     "fall-line dirt, rust"),
    ("M_Trim", "painted concrete trim", None, TRIM_HEIGHT, TRIM_COLOR,
     "smooth painted precast / stucco with pores and rain-washed grime -- reads right on bands, sills and cornices"),
    ("M_Glass", "window glass", None, GLASS_HEIGHT, GLASS_COLOR,
     "dark tinted, roughness 0.04 when clean; dirt film, drips and smudges raise the roughness"),
    ("M_Metal", "powder-coated steel", None, METAL_HEIGHT, METAL_COLOR,
     "dark coat, scratches in six directions to bare steel (metallic), burnished scuffs, rust pinholes"),
    ("M_Sign", "painted sign panel", dict(kind="cell", counts="28 28", jitter=1.0, gap=0.0, rand_seed=12),
     SIGN_HEIGHT, SIGN_COLOR,
     "mustard enamel with brush marks, sun fading, craquelure in patches, flakes down to grey primer"),
    # pcg123: facade variants for the city and a road surface
    ("M_BrickBuff", "buff brick wall", dict(kind="tile", counts="4 13", offset=0.5, gap=0.13, bevel=0.08,
                                            jitter=1.0, rand_seed=9), WALL_HEIGHT, BUFF_COLOR,
     "the same bricks in yellow-grey stock clay with purple and orange strays, soot patches"),
    ("M_Stucco", "painted render", dict(kind="cell", counts="6 6", jitter=1.0, gap=0.0, rand_seed=21),
     STUCCO_HEIGHT, STUCCO_COLOR,
     "cream lime render: trowel undulation, hairline cracks, old coats showing, spalled patches down to the base, "
     "rain streaks"),
    ("Ground_Asphalt", "asphalt", dict(kind="cell", counts="3 3", jitter=1.0, gap=0.0, rand_seed=33),
     ASPHALT_HEIGHT, ASPHALT_COLOR,
     "dark asphalt with exposed aggregate, sun bleaching, oil drips, tar-sealed cracks"),
    ("M_RoofFlat", "bitumen roofing", dict(kind="cell", counts="2 2", jitter=1.0, gap=0.0, rand_seed=41),
     ASPHALT_HEIGHT, ROOFFLAT_COLOR,
     "flat-roof bitumen membrane with mineral grit, ponding stains and patched seams"),
    ("M_FacadeFar", "facade bay, render", None, _far_height(), _far_color("0.66, 0.60, 0.51"),
     "a whole 4 m × 3.5 m facade bay (window, frame, sill, floor band) for low-detail context buildings"),
    ("M_FacadeFarBrick", "facade bay, brick", None, _far_height(), _far_color("0.52, 0.30, 0.22"),
     "the same bay in a brick colour"),
)


def material_maps(g, A, B, name, res=1024):
    """One material of MATERIALS as nodes (canvas / pattern -> height wrangle -> normal -> AO -> colour wrangle in
    columns A and B) -> the colour wrangle, whose image holds basecolor, N, ao, roughness, metallic and height.
    res: the canvas size for one metre (1024 in the library; less for a preview)."""
    _, label, src, hcode, ccode, _ = next(m for m in MATERIALS if m[0] == name)
    if src is None:
        s = A("PCG_COPConstant", title=f"{name}: {res}² canvas (1 m)", resolution_x=res, resolution_y=res,
              layer="base")
    else:
        s = A("PCG_COPPattern", title=f"{name}: {src['kind']} pattern {src['counts']}", resolution_x=res,
              resolution_y=res, **src)
    h = A("PCG_COPWrangle", title=f"{name}: height (metres) + masks", code=hcode, rows_per_pass=256)
    g.link(s, "cop", h, "cop")
    nm = A("PCG_COPHeightToNormal", layer="height", strength=1.0, tile=True, out_layer="N")
    g.link(h, "cop", nm, "cop")
    ao = A("PCG_COPHeightToAO", layer="height", strength=1.0, radius=12.0 * res / 1024, tile=True, out_layer="ao_h")
    g.link(nm, "cop", ao, "cop")
    c = B("PCG_COPWrangle", title=f"{name}: {label} -- colour / ORM", code=ccode, rows_per_pass=256)
    g.link(ao, "cop", c, "cop")
    return c


def material_library(only=None):
    g = Graph()
    W = 340
    mats = [m for m in MATERIALS if only is None or m[0] in only]
    notes = Col(g, 0, width=W + 60)
    notes.note((
        "A set of 14 tileable PBR materials (1024², seamless on all four sides, **one image = 1 m × 1 m**, 1024 px/m; the "
        "modular building kit's UVs are also 1 UV = 1 m, so bricks and planks come out real size), 5 maps each:\n"
        "  BaseColor (sRGB) / Normal_GL (+Y) / Normal_DX (−Y, DirectX convention) / "
        "ORM (R = AO, G = roughness, B = metallic) / Height (16-bit, range in the .json)\n"
        "Written to output/pcg/materials/, file names T_material_map.png.\n\n"
        + "".join(f"  {n:<14} {s}\n" for n, _, _, _, _, s in mats) +
        "\nThe names are the modular building kit's material slots (M_Wall / M_Trim / M_Glass / M_Door / M_Metal / "
        "M_Roof / M_Sign): the kit's glb files already point to these images by relative path, so run this workflow "
        "first and the kit opens textured.\n\n"
        "**One pair of wrangles per material.** The first writes @height **in metres** (Height to Normal / AO run at "
        "Strength 1, World Size 1 m, so a 7 mm joint is 7 mm), plus masks the second one needs; the second writes "
        "basecolor / ao / roughness / metallic. Colours are typed as display (sRGB) values and turned linear with "
        "** 2.2 at the end, because Write File encodes BaseColor to sRGB.\n\n"
        "**How seamlessness is guaranteed**: all noise is pnoise() with period = frequency (integer cells per metre), "
        "Pattern counts are integers, stripes are periodic functions of u / v, and the scratch directions use integer "
        "(a, b) so rotated lines wrap too. noise() is not periodic -- don't use it in a tileable texture.\n\n"
        "Right of each pair: a studio preview of the material on a 2 m wall slab and a sphere (the slab shows a 2 × 2 "
        "repeat, so any seam would show)."),
        h=900, title="Material library (read me first)", w=W + 60)
    # Swatch: a 2 × 2 m slab standing on the ground and a 1 m sphere in front, box-projected UVs at 1 UV = 1 m
    sl = notes("PCG_Box", title="Swatch: 2 m slab", size_x=2.0, size_y=2.0, size_z=0.3, cy=1.0, cz=-0.4)
    sp = notes("PCG_Sphere", title="Swatch: 1 m sphere", radius=0.5, cols=48, rows=32, center_x=0.55,
               center_y=0.5, center_z=0.45)
    mg = notes("PCG_Merge", title="Swatch")
    g.link(sl, "geo", mg, "geo1")
    g.link(sp, "geo", mg, "geo2")
    swatch = notes("PCG_UVProject", title="Box projection, 1 UV = 1 m", mode="box", fit_to_01=False,
                   scale_u=1.0, scale_v=1.0)
    g.link(mg, "geo", swatch, "geo")

    y0, bottom = 0, 0
    for k, (name, label, src, hcode, ccode, _) in enumerate(mats):
        # (columns 440 apart: the frontend widens a node with a code box to 400 px)
        x0 = 460 + (k % 4) * 1360
        if k and k % 4 == 0:                    # second row starts below the tallest column of the first
            y0 = bottom + 120
        A = Col(g, x0, y0, width=W)
        B = Col(g, x0 + 440, y0, width=W)
        C = Col(g, x0 + 880, y0, width=W)
        c = material_maps(g, A, B, name)
        for layer, mode, bits, enc, ny, suffix in (
                ("basecolor", "clamp", "8", "srgb", "+y", "BaseColor"),
                ("N", "signed", "8", "linear", "+y", "Normal_GL"),
                ("N", "signed", "8", "linear", "-y", "Normal_DX"),
                ("ao roughness metallic", "clamp", "8", "linear", "+y", "ORM"),
                ("height", "normalize", "16", "linear", "+y", "Height")):
            w = B("PCG_COPWriteFile", title=f"Write {suffix}",
                  filename=f"pcg/materials/T_{name}_{suffix}", channels=layer,
                  format="png", bit_depth=bits, encode=enc, remap=mode,
                  normal_y=ny)
            g.link(c, "cop", w, "cop")
        pr = C("PCG_PreviewImage", title=f"{name}: studio preview", width=800, height=800, elevation=18.0,
               azimuth=30.0, shading="color", look="studio",
               # orm switches the studio look to PBR shading: glass and metal read only through roughness / metallic
               textures="basecolor = @basecolor\nnormal = @N\norm = @ao roughness metallic")
        g.link(swatch, "geo", pr, "geo")
        g.link(c, "cop", pr, "textures_cop")
        pv = C("PreviewImage", title=name, size=[W, W + 60])
        g.link(pr, "image", pv, "images")
        bottom = max(bottom, A.y, B.y, C.y)
    return g


# ═══════════════════════════════════════════════════ Material showcase: 2K ground / rock / wall materials
# Four tileable materials at 2048² (512-1024 px a metre), each with its relief in metres (normal, AO and a 0..1 height
# for blending and parallax), shown as a game engine shows them: on spheres in a studio, and laid on a patch of ground
# as terrain layers -- blended by height, varied by a macro map, with detail normals and parallax -- seen from a
# person's eye at a grazing angle
SHOWCASE = (("Rock", 4.0, "granite cliff: facets, fractures, mineral grain, lichen"),
            ("Forest", 2.0, "forest floor: leaf litter, needles, twigs, moss, pebbles"),
            ("Cobble", 2.0, "river cobbles in sand and soil, moss and damp in the joints"),
            ("Wall", 3.0, "ashlar limestone wall: tooled blocks, recessed mortar, stains"))
SHOWCASE_RES = 2048
SHOWCASE_PARALLAX = 0.08                # metres: the layers' 0..1 heights span this much at a grazing view


def showcase_code():
    """COP Wrangle (one 2048² tile each) -> per material n: @n_C (display colour), @n_h (relief, metres), @n_r
    (roughness), @n_m (metalness 0). Every noise is periodic over the tile (pnoise / pworley with integer periods)."""
    L = ["x = @u", "y = @v"]
    # ── Rock: 4 m. Big facets (a plane per Worley cell, 1.3 m), a second set of fractures, ridged fBm down to 4 mm,
    # dark open joints, hairline cracks, granite grain (feldspar / quartz / mica), lichen colonies, water streaks
    L += ["# ── Rock (4 m tile)",
          "wx = 0.45 * (pnoise(set(x * 4, y * 4, 1.1), 4) - 0.5) + 0.12 * (pnoise(set(x * 16, y * 16, 1.7), 16) - 0.5)",
          "wy = 0.45 * (pnoise(set(x * 4, y * 4, 2.3), 4) - 0.5) + 0.12 * (pnoise(set(x * 16, y * 16, 2.9), 16) - 0.5)",
          "cb = pworley(set(x * 3 + wx, y * 3 + wy, 3.0), 3)",
          "cd = pworley_dir(set(x * 3 + wx, y * 3 + wy, 3.0), 3)",
          "ca = rand(cb.z * 13.1) * 2 * PI",
          "fac = (cd.x * cos(ca) + cd.y * sin(ca)) * (0.10 + 0.14 * rand(cb.z * 7.7))",
          "jn = 1 - smoothstep(0.0, 0.035, cb.y - cb.x)",
          "cb2 = pworley(set(x * 8 + 2 * wy, y * 8 + 2 * wx, 4.0), 8)",
          "cd2 = pworley_dir(set(x * 8 + 2 * wy, y * 8 + 2 * wx, 4.0), 8)",
          "ca2 = rand(cb2.z * 5.3) * 2 * PI",
          "fac2 = (cd2.x * cos(ca2) + cd2.y * sin(ca2)) * 0.035",
          "jm = smoothstep(0.35, 0.6, pnoise(set(x * 6, y * 6, 4.5), 6))",
          "jn2 = (1 - smoothstep(0.0, 0.05, cb2.y - cb2.x)) * jm",
          "cb3 = pworley(set(x * 28 + 6 * wx, y * 28 + 6 * wy, 5.0), 28)",
          "hair = (1 - smoothstep(0.0, 0.02, cb3.y - cb3.x)) * smoothstep(0.55, 0.7, pnoise(set(x * 10, y * 10, 5.5), 10))",
          "rg = 0 * x", "amp = 0.03"]
    for fq, z in ((8, 6.1), (16, 6.7), (32, 7.3), (64, 7.9), (128, 8.5), (256, 9.1), (512, 9.7)):
        L += [f"rg = rg + amp * (1 - abs(2 * pnoise(set(x * {fq} + wx, y * {fq} + wy, {z}), {fq}) - 1))",
              "amp = amp * 0.5"]
    L += ["gw = pworley(set(x * 420, y * 420, 10.3), 420)",
          "gk = rand(gw.z * 3.3)",
          "grain = where(gk < 0.45, set(0.98, 0.95, 0.92), where(gk < 0.7, set(1.12, 1.0, 0.92), where(gk < 0.9, set(0.9, 0.92, 0.95), set(0.45, 0.43, 0.42))))",
          "tone = (0.82 + 0.3 * rand(cb.z * 3.3)) * (0.92 + 0.16 * rand(cb2.z * 2.1))",
          "c = set(0.50, 0.48, 0.45) * tone * grain * (0.78 + 6.0 * rg)",
          "c = c * (1 - 0.55 * jn) * (1 - 0.35 * jn2) * (1 - 0.3 * hair)",
          "# lichen: pale crusts in colonies, a few orange ones, dark patches away from them",
          "lc = pworley(set(x * 14, y * 14, 11.1), 14)",
          "lm = smoothstep(0.55, 0.7, pnoise(set(x * 5, y * 5, 11.7), 5)) * (1 - smoothstep(0.25, 0.45, lc.x)) * (1 - jn)",
          "lr = smoothstep(0.35, 0.65, pnoise(set(x * 160, y * 160, 12.3), 160))",
          "lich = lm * lr",
          "lcol = where(rand(lc.z * 9.1) < 0.2, set(0.78, 0.55, 0.25), set(0.74, 0.73, 0.60))",
          "dk = smoothstep(0.6, 0.72, pnoise(set(x * 7, y * 7, 12.9), 7)) * (1 - lm) * smoothstep(0.4, 0.6, pnoise(set(x * 90, y * 90, 13.5), 90))",
          "c = lerp(c, lcol, 0.85 * lich)",
          "c = lerp(c, set(0.17, 0.18, 0.16), 0.55 * dk)",
          "c = c * (1 - 0.3 * @gr_streaks) * (0.92 + 0.16 * @gr_layers)",
          "c = lerp(c, set(0.50, 0.36, 0.24), 0.25 * @gr_rust)",
          "@Rock_C = c",
          "@Rock_h = fac + fac2 - 0.05 * jn - 0.012 * jn2 - 0.003 * hair + rg + 0.0015 * lich",
          "@Rock_r = clamp(0.70 + 0.12 * jn + 0.12 * lich - 0.18 * @gr_streaks - 0.06 * (gk > 0.45) * (gk < 0.7), 0.3, 1)",
          "@Rock_m = 0 * x"]
    # ── Forest floor: 2 m. Soil with pebbles, four layers of leaves (shape, midrib, veins, curl), pine needles,
    # twigs, moss cushions, dark damp hollows
    L += ["# ── Forest floor (2 m tile)",
          "sn = pnoise(set(x * 24, y * 24, 20.1), 24)",
          "sf = pnoise(set(x * 300, y * 300, 20.7), 300)",
          "c = set(0.21, 0.16, 0.12) * (0.75 + 0.4 * sn) * (0.9 + 0.2 * sf)",
          "h = 0.006 * sn + 0.001 * sf",
          "pw = pworley(set(x * 44, y * 44, 21.3), 44)",
          "pd = pw.x / (0.25 + 0.15 * rand(pw.z * 4.1))",
          "peb = where(rand(pw.z * 7.7) < 0.12, sqrt(clamp(1 - pd * pd, 0, 1)), 0 * pd)",
          "c = lerp(c, set(0.46, 0.44, 0.40) * (0.8 + 0.4 * rand(pw.z * 2.9)), smoothstep(0.0, 0.2, peb))",
          "h = max(h, 0.008 * peb)"]
    for i, (sc, z, lift, age) in enumerate(((14, 22.1, 0.004, 0.5), (19, 23.3, 0.007, 0.62), (26, 24.5, 0.010, 0.76),
                                             (34, 25.7, 0.013, 0.9))):
        L += [f"wc = pworley(set(x * {sc}, y * {sc}, {z}), {sc})",
              f"dv = pworley_dir(set(x * {sc}, y * {sc}, {z}), {sc})",
              "a = rand(wc.z * 5.1) * 2 * PI",
              "lx = dv.x * cos(a) + dv.y * sin(a)",
              "ly = 0 - dv.x * sin(a) + dv.y * cos(a)",
              "s = 0.7 + 0.45 * rand(wc.z * 2.3)",
              "ex = lx / (0.62 * s)",
              "wd = 0.34 * s * (1 - 0.55 * ex * ex) * (1 + 0.25 * ex)",
              "r = sqrt(ex * ex + pow(ly / max(wd, 0.02), 2) * 0.35)",
              "on = (rand(wc.z * 3.7) > 0.12) * (1 - smoothstep(0.9, 1.0, max(abs(ex), abs(ly) / max(wd, 0.02))))",
              "rib = 1 - smoothstep(0.0, 0.025, abs(ly))",
              "vein = (1 - smoothstep(0.0, 0.03, abs(frac((lx * 2.2 - abs(ly) * 2.6) * 3.0) - 0.5) - 0.44)) * (1 - rib)",
              "k = rand(wc.z * 9.9)",
              "lc = where(k < 0.3, set(0.46, 0.32, 0.20), where(k < 0.5, set(0.54, 0.40, 0.22), where(k < 0.75, set(0.34, 0.25, 0.17), where(k < 0.88, set(0.58, 0.50, 0.33), set(0.24, 0.19, 0.14)))))",
              "spot = smoothstep(0.6, 0.75, pnoise(set(x * 160, y * 160, wc.z * 0 + %.1f), 160))" % (z + 0.5),
              f"lc = lc * (1 - 0.3 * rib) * (1 - 0.12 * vein) * (1 - 0.35 * spot) * {age}",
              "curl = 0.004 * ex * ex + 0.003 * abs(ly) / max(wd, 0.02)",
              "c = lerp(c, lc, on)",
              f"h = lerp(h, {lift} + curl + 0.0008 * rib, on)"]
    L += ["# pine needles: thin, long, in all directions, on top",
          "nw = pworley(set(x * 30, y * 30, 27.1), 30)",
          "nd = pworley_dir(set(x * 30, y * 30, 27.1), 30)",
          "na = rand(nw.z * 6.1) * 2 * PI",
          "nx = nd.x * cos(na) + nd.y * sin(na)",
          "ny = 0 - nd.x * sin(na) + nd.y * cos(na)",
          "ndl = (rand(nw.z * 2.2) < 0.45) * (1 - smoothstep(0.5, 0.95, abs(nx))) * (1 - smoothstep(0.012, 0.03, abs(ny)))",
          "c = lerp(c, set(0.52, 0.36, 0.20) * (0.8 + 0.4 * rand(nw.z * 8.3)), ndl)",
          "h = max(h, 0.016 * ndl)",
          "# twigs: the edges of a coarse cell network where a mask lets them through",
          "tw = pworley(set(x * 5 + 0.3 * sn, y * 5 + 0.3 * sn, 28.3), 5)",
          "twig = (1 - smoothstep(0.0, 0.010, tw.y - tw.x)) * smoothstep(0.55, 0.65, pnoise(set(x * 6, y * 6, 28.9), 6))",
          "c = lerp(c, set(0.30, 0.22, 0.15) * (0.85 + 0.3 * sf), twig)",
          "h = max(h, 0.02 * twig)",
          "# moss cushions: fine bumpy green, in patches",
          "mm = smoothstep(0.66, 0.74, pnoise(set(x * 7, y * 7, 29.5), 7) + 0.2 * (pnoise(set(x * 24, y * 24, 30.1), 24) - 0.5))",
          "mf = pnoise(set(x * 400, y * 400, 30.7), 400)",
          "mcol = lerp(set(0.22, 0.28, 0.10), set(0.36, 0.40, 0.15), pnoise(set(x * 30, y * 30, 31.3), 30)) * (0.75 + 0.5 * mf)",
          "c = lerp(c, mcol, mm)",
          "h = lerp(h, 0.022 + 0.004 * mf + 0.006 * sn, mm)",
          "# damp hollows: darker, smoother",
          "wet = 1 - smoothstep(0.003, 0.009, h)",
          "@Forest_C = c * (1 - 0.3 * wet)",
          "@Forest_h = h",
          "@Forest_r = clamp(0.88 - 0.3 * wet + 0.05 * mm, 0.3, 1)",
          "@Forest_m = 0 * x"]
    # ── Cobbles: 2 m. Rounded stones in warped cells, three rock types, polished crowns, chipped rims, sand and soil
    # in the joints with moss and damp
    L += ["# ── Cobbles (2 m tile)",
          "wx = 0.25 * (pnoise(set(x * 22, y * 22, 40.1), 22) - 0.5)",
          "wy = 0.25 * (pnoise(set(x * 22, y * 22, 40.7), 22) - 0.5)",
          "cw = pworley(set(x * 11 + wx, y * 11 + wy, 41.3), 11)",
          "e = cw.y - cw.x + 0.06 * (pnoise(set(x * 90, y * 90, 41.9), 90) - 0.5)",
          "st = smoothstep(0.05, 0.12, e)",
          "dome = sqrt(clamp(e * 2.6, 0, 1))",
          "k = rand(cw.z * 17.0)",
          "k2 = rand(cw.z * 5.3)",
          "sg = pnoise(set(x * 600, y * 600, 42.5), 600)",
          "sm = pnoise(set(x * 60, y * 60, 43.1), 60)",
          "scol = where(k < 0.45, set(0.55, 0.54, 0.52), where(k < 0.75, set(0.60, 0.52, 0.42), where(k < 0.9, set(0.36, 0.36, 0.37), set(0.66, 0.63, 0.58))))",
          "scol = scol * (0.85 + 0.3 * k2) * (0.9 + 0.12 * sg) * (0.92 + 0.16 * sm)",
          "# speckled grain on the granite ones",
          "sp = pworley(set(x * 380, y * 380, 44.3), 380)",
          "scol = scol * where(k < 0.45, where(rand(sp.z) < 0.15, 0.55, 1.05), 1.0)",
          "crown = smoothstep(0.45, 0.9, dome)",
          "scol = scol * (0.9 + 0.18 * crown)",
          "jc = lerp(set(0.48, 0.42, 0.32), set(0.26, 0.21, 0.15), smoothstep(0.3, 0.7, pnoise(set(x * 16, y * 16, 45.1), 16)))",
          "jc = jc * (0.8 + 0.4 * pnoise(set(x * 500, y * 500, 45.7), 500))",
          "moss = (1 - st) * smoothstep(0.5, 0.65, pnoise(set(x * 9, y * 9, 46.3), 9) + 0.2 * (pnoise(set(x * 120, y * 120, 46.9), 120) - 0.5))",
          "jc = lerp(jc, set(0.28, 0.36, 0.11) * (0.8 + 0.4 * sg), moss)",
          "c = lerp(jc, scol, st)",
          "# rims: a thin dark contact line, a few chips",
          "rim = smoothstep(0.03, 0.07, e) * (1 - smoothstep(0.07, 0.11, e))",
          "c = c * (1 - 0.35 * rim)",
          "damp = smoothstep(0.55, 0.7, pnoise(set(x * 5, y * 5, 47.5), 5))",
          "c = c * (1 - 0.35 * damp * (1 - 0.6 * st))",
          "@Cobble_C = c",
          "@Cobble_h = st * (0.022 + 0.03 * dome * (0.75 + 0.5 * k2)) + 0.004 * sm * st + 0.002 * (1 - st) * sg + 0.004 * moss",
          "@Cobble_r = clamp(lerp(0.95 - 0.1 * moss, 0.74 - 0.16 * crown, st) - 0.2 * damp, 0.35, 1)",
          "@Cobble_m = 0 * x"]
    # ── Wall: 3 m. Seven courses of limestone ashlar (4 or 5 blocks a course), tooled faces, a pitched bulge,
    # chipped arrises, mortar 1.5 cm back; stains, efflorescence on the mortar, moss on some joints
    L += ["# ── Wall (3 m tile)",
          "ry = y * 7",
          "ri = floor(ry)",
          "rf = ry - ri",
          "nb = where(rand(ri * 3.7 + 0.4) < 0.5, 4, 5)",
          "rx = x * nb + rand(ri * 1.37 + 0.21)",
          "ci = floor(rx)",
          "cf = rx - ci",
          "ci = ci - nb * floor(ci / nb)",
          "bid = ri * 11.0 + ci",
          "ed = min(min(cf, 1 - cf) * 3.0 / nb, min(rf, 1 - rf) * 3.0 / 7) + 0.006 * (pnoise(set(x * 120, y * 120, 60.1), 120) - 0.5)",
          "blk = smoothstep(0.006, 0.010, ed)",
          "chip = smoothstep(0.35, 0.65, pnoise(set(x * 45, y * 45, 60.7), 45))",
          "arr = clamp((ed - 0.006) / (0.02 + 0.02 * chip), 0, 1)",
          "arr = arr * arr * (3 - 2 * arr)",
          "bul = sqrt(clamp(ed / 0.12, 0, 1))",
          "ta = rand(bid * 2.9) * PI",
          "tool = 0.5 + 0.5 * sin(2 * PI * ((cf * 3.0 / nb) * cos(ta) + (rf * 3.0 / 7) * sin(ta)) * 90)",
          "tex_ = pnoise(set(x * 240, y * 240, 61.3), 240)",
          "tf = pnoise(set(x * 700, y * 700, 61.9), 700)",
          "kb = rand(bid * 7.1)",
          "bc = lerp(set(0.70, 0.66, 0.58), set(0.80, 0.76, 0.66), kb) * (0.9 + 0.15 * tex_) * (0.95 + 0.08 * tf)",
          "bc = where(rand(bid * 4.3) > 0.88, bc * set(0.96, 0.91, 0.84), bc)",
          "bc = bc * (0.96 + 0.06 * tool) * (0.85 + 0.15 * arr)",
          "mc = set(0.62, 0.60, 0.55) * (0.85 + 0.3 * pnoise(set(x * 300, y * 300, 62.5), 300))",
          "eff = smoothstep(0.6, 0.75, pnoise(set(x * 12, y * 12, 63.1), 12))",
          "mc = lerp(mc, set(0.86, 0.85, 0.82), 0.6 * eff)",
          "mos = (1 - blk) * smoothstep(0.6, 0.72, pnoise(set(x * 8, y * 8, 63.7), 8))",
          "mc = lerp(mc, set(0.25, 0.32, 0.10), mos)",
          "c = lerp(mc, bc, blk)",
          "c = c * (1 - 0.35 * @gr_streaks) * (0.9 + 0.2 * @gr_layers)",
          "c = lerp(c, set(0.30, 0.30, 0.24), 0.35 * @gr_mold * blk)",
          "@Wall_C = c",
          "@Wall_h = blk * (0.015 + 0.01 * arr + 0.008 * bul + 0.0006 * tool + 0.0015 * tex_) + (1 - blk) * (0.001 * tf + 0.002 * mos)",
          "@Wall_r = clamp(lerp(0.92, 0.78 - 0.08 * kb, blk) - 0.2 * @gr_streaks, 0.3, 1)",
          "@Wall_m = 0 * x"]
    return "\n".join(L) + "\n"


def showcase_finish_code():
    """Second wrangle (the whole image at once: the height ranges are global): the linear base colour, the 0..1
    height for blending and parallax, and the colour with the ambient occlusion in for the terrain layers."""
    L = []
    for n, _, _ in SHOWCASE:
        L += [f"@{n}_basecolor = pow(clamp(@{n}_C, 0, 1), 2.2)",
              f"@{n}_b = (@{n}_h - @{n}_h.min()) / max(@{n}_h.max() - @{n}_h.min(), 1e-6)",
              f"@{n}_lay = @{n}_basecolor * (0.45 + 0.55 * @{n}_ao)",
              f"@{n}_roughness = @{n}_r",
              f"@{n}_metallic = @{n}_m"]
    L += ["# the detail normal's relief: a 0.5 m tile of fine grit (512 repeats of it would not show)",
          "@micro_h = 0.0006 * pnoise(set(@u * 64, @v * 64, 70.1), 64) + 0.0003 * pnoise(set(@u * 256, @v * 256, 70.7), 256)"]
    return "\n".join(L) + "\n"


def showcase_textures():
    lines = ["basecolor = @{material}_base"]
    for k, (n, size, _) in enumerate(SHOWCASE, 1):
        lines += [f"layer{k} = @{n}_lay", f"layer{k}_normal = @{n}_N", f"layer{k}_rough = @{n}_roughness",
                  f"layer{k}_height = @{n}_b", f"layer{k}_size = {size:g}"]
    lines += ["layer_weights = @{material}_w", "layer_blend = 0.25", "layer_antitile = 0.3",
              "layer_macro = @{material}_macro", f"layer_parallax = {SHOWCASE_PARALLAX:g}",
              "detail_normal1 = @micro_N", "detail_weights = @{material}_dw", "detail_triplanar = 0.5"]
    return "\n".join(lines)


SHOWCASE_GROUND = (
    "# the 24 m patch: x east, v north (world z = -v); a cobbled path winding north to the wall, two rock outcrops,\n"
    "# forest floor between\n"
    "X = (@u - 0.5) * 24\n"
    "Z = (0.5 - @v) * 24\n"
    "n1 = pnoise(set(@u * 3, @v * 3, 1.1), 3)\n"
    "n2 = pnoise(set(@u * 12, @v * 12, 2.3), 12)\n"
    "n3 = pnoise(set(@u * 40, @v * 40, 3.7), 40)\n"
    "pc = X - 0.9 * sin(Z * 0.28)\n"
    "path = 1 - smoothstep(1.1, 1.6, abs(pc) + 0.3 * (n3 - 0.5) + 0.3 * (n2 - 0.5))\n"
    "r1 = sqrt(pow(X - 5.0, 2) + pow(Z + 2.0, 2)) / 3.2\n"
    "r2 = sqrt(pow(X + 6.0, 2) + pow(Z + 6.5, 2)) / 3.8\n"
    "rk = 1 - smoothstep(0.6, 1.0, min(r1, r2) + 0.45 * (n2 - 0.5) + 0.15 * (n3 - 0.5))\n"
    "rk = rk * (1 - path)\n"
    "hill = 0.5 * n1 + 0.12 * n2 + 0.03 * n3\n"
    "out = 1.6 * pow(clamp(1 - min(r1, r2), 0, 1), 0.7) * (0.8 + 0.4 * n2)\n"
    "@C = lerp(hill + out * rk, 0.25 + 0.3 * n1, path * 0.9)\n"
    "# the layer weights: rock, forest floor, cobbles (the wall's channel unused on the ground)\n"
    "@ground_w = set(rk, (1 - rk) * (1 - path), path, 0 * X)\n"
    "@wall_w = set(0 * X, 0 * X, 0 * X, 1 + 0 * X)\n"
    "# macro variation (mean 1): broad warm / cool and light / dark drifts, the ground damper along the path\n"
    "m1 = pnoise(set(@u * 2, @v * 2, 5.1), 2)\n"
    "m2 = pnoise(set(@u * 6, @v * 6, 5.9), 6)\n"
    "damp = smoothstep(1.4, 2.4, abs(pc)) * (1 - smoothstep(2.4, 3.8, abs(pc)))\n"
    "@ground_macro = (0.86 + 0.28 * m1) * set(1 + 0.08 * (m2 - 0.5), 1, 1 - 0.1 * (m2 - 0.5)) * (1 - 0.15 * damp)\n"
    "@wall_macro = (0.9 + 0.2 * m2) + 0 * set(X, X, X)\n"
    "@ground_base = set(0.1, 0.08, 0.06) + 0 * X\n"
    "@wall_base = @ground_base\n"
    "@ground_dw = set(1 + 0 * X, 0 * X, 0 * X, 0 * X)\n"
    "@wall_dw = @ground_dw\n")


def material_showcase():
    g = Graph()
    W = 360
    A, B, C, D, E = (Col(g, x, width=W) for x in (0, 440, 880, 1320, 1760))
    F = Col(g, 2200, width=560)
    A.note((
        "Four tileable materials at **2048²** (the Rock tile is 4 m, 512 px a metre; Forest floor and Cobbles 2 m, "
        "1024 px a metre; the Wall 3 m), built the way a material artist layers one in Substance: big forms, then "
        "medium, then fine (fractures, leaves, chisel marks, mineral grain), relief **in metres** first and colour "
        "from it.\n\n" + "".join(f"  {n:<7} {s:g} m  {t}\n" for n, s, t in SHOWCASE) +
        "\n① One wrangle draws the four (each rows_per_pass at a time); Height to Normal / AO with World Size = the "
        "tile; the second wrangle makes the linear base colour, the 0..1 height and the AO-darkened layer colour.\n\n"
        "② Spheres: the four in a studio, PBR (ORM) shading. The UVs are 1 UV = one tile.\n\n"
        "③ The ground: a 24 m patch (a cobbled path, two rock outcrops, forest floor) and a wall, shaded as an "
        "engine's landscape material: the maps world-projected from three axes, **blended by height** (cobbles and "
        "rock edges show through at a seam), the repeat broken up (antitile), a **macro** map, a **detail normal** "
        "(0.5 m of fine grit over everything) and **parallax** "
        f"({SHOWCASE_PARALLAX * 100:g} cm): at a grazing view the stones stand up instead of lying painted on.\n\n"
        "Three views: eye height along the path at a low sun, the same without parallax (to compare), and a "
        "three-quarter view from above. Written: output/pcg/showcase/T_<material>_<map>.png"),
        h=760, title="Material showcase (read me first)", w=W)

    # ① the materials
    cv = B("PCG_COPNoise", title=f"Canvas ({SHOWCASE_RES}², one tile)", resolution_x=SHOWCASE_RES,
           resolution_y=SHOWCASE_RES, amplitude=0.0, bias=0.0)
    prev = cv
    for ln_, node_, kw_ in GRUNGE:
        if ln_ in ("gr_streaks", "gr_rust", "gr_mold", "gr_layers"):
            gn_ = B(node_, title=f"Wear: {ln_[3:]}", out_layer=ln_, **kw_)
            g.link(prev, "cop", gn_, "cop")
            prev = gn_
    mw = B("PCG_COPWrangle", title="Rock / forest floor / cobbles / wall", code=showcase_code(), rows_per_pass=256)
    g.link(prev, "cop", mw, "cop")
    prev = mw
    for n, size, _ in SHOWCASE:
        hn = C("PCG_COPHeightToNormal", title=f"{n}: normal", layer=f"{n}_h", strength=1.0, world_size=size,
               tile=True, out_layer=f"{n}_N")
        g.link(prev, "cop", hn, "cop")
        ao = C("PCG_COPHeightToAO", title=f"{n}: AO", layer=f"{n}_h", strength=1.0, world_size=size,
               radius=20.0, tile=True, out_layer=f"{n}_ao")
        g.link(hn, "cop", ao, "cop")
        prev = ao
    fw = C("PCG_COPWrangle", title="Base colour (linear), 0..1 height, layer colour", code=showcase_finish_code())
    g.link(prev, "cop", fw, "cop")
    mn = C("PCG_COPHeightToNormal", title="Detail normal (0.5 m of grit)", layer="micro_h", strength=1.0,
           world_size=0.5, tile=True, out_layer="micro_N")
    g.link(fw, "cop", mn, "cop")
    keep = " ".join(f"{n}_{s}" for n, _, _ in SHOWCASE for s in ("basecolor", "lay", "N", "ao", "roughness",
                                                                  "metallic", "b"))
    lib = C("PCG_COPLayerEdit", title="The materials", op="keep", spec=keep + " micro_N")
    g.link(mn, "cop", lib, "cop")
    for n, _, _ in SHOWCASE:
        for chn, suf, kw in ((f"{n}_basecolor", "BaseColor", dict(encode="srgb")),
                             (f"{n}_N", "Normal_GL", dict(remap="signed")),
                             (f"{n}_ao {n}_roughness {n}_metallic", "ORM", {}),
                             (f"{n}_b", "Height", dict(bit_depth="16"))):
            wf_ = D("PCG_COPWriteFile", title=f"{n}: {suf}", filename=f"pcg/showcase/T_{n}_{suf}", channels=chn,
                    format="png", **{"bit_depth": "8", **kw})
            g.link(lib, "cop", wf_, "cop")

    # ② spheres in a studio
    parts = []
    for i, (n, size, _) in enumerate(SHOWCASE):
        sp = E("PCG_Sphere", title=f"Sphere: {n}", radius=0.5, cols=96, rows=64, center_x=-1.8 + 1.2 * i,
               center_y=0.5)
        uvp = E("PCG_UVProject", title=f"{n}: spherical, about 1 UV = {size:g} m", mode="spherical", fit_to_01=True,
                scale_u=float(max(round(math.pi / size), 1)),
                scale_v=float(max(round(math.pi / size), 1)) / 2)
        g.link(sp, "geo", uvp, "geo")
        mt = E("PCG_Wrangle", title=f"Material: {n}", run_over="prim", code=f's@material = "{n}"')
        g.link(uvp, "geo", mt, "geo")
        parts.append(mt)
    sph = E("PCG_Merge", title="Four spheres")
    for i, p in enumerate(parts):
        g.link(p, "geo", sph, f"geo{i + 1}")
    ps = F("PCG_PreviewImage", title="Spheres: studio, PBR", width=1600, height=520, elevation=8.0, azimuth=0.0,
           shading="color", look="studio",
           textures="basecolor = @{material}_basecolor\nnormal = @{material}_N\n"
                    "orm = @{material}_ao {material}_roughness {material}_metallic")
    g.link(sph, "geo", ps, "geo")
    g.link(lib, "cop", ps, "textures_cop")
    pvs = F("PreviewImage", title="The four on spheres", size=[560, 240])
    g.link(ps, "image", pvs, "images")

    # ③ the ground patch and the wall
    gc_ = D("PCG_COPNoise", title="Ground canvas (512², 24 m)", resolution_x=512, resolution_y=512, amplitude=0.0,
            bias=0.0)
    gw = D("PCG_COPWrangle", title="Ground: height, layer weights, macro", code=SHOWCASE_GROUND)
    g.link(gc_, "cop", gw, "cop")
    gm = D("PCG_COPHeightfieldToMesh", title="Ground mesh (24 m, 5 cm a quad)", world_size=24.0, step=1)
    g.link(gw, "cop", gm, "cop")
    gmt = D("PCG_Wrangle", title="Material: ground", run_over="prim", code='s@material = "ground"')
    g.link(gm, "geo", gmt, "geo")
    wb = E("PCG_Box", title="Wall: 9 × 3.2 × 0.6 m", size_x=9.0, size_y=3.6, size_z=0.6, cx=0.0, cy=1.2, cz=-9.5,
           div_x=8, div_y=4, div_z=2)
    wmt = E("PCG_Wrangle", title="Material: wall", run_over="prim", code='s@material = "wall"')
    g.link(wb, "geo", wmt, "geo")
    scn = E("PCG_Merge", title="Ground + wall")
    g.link(gmt, "geo", scn, "geo1")
    g.link(wmt, "geo", scn, "geo2")
    tx = showcase_textures()
    views = (("Eye height, along the path", (0.6, 1.6, 8.5, -0.4, -0.6, -9.0), 50.0, tx),
             ("Same, parallax off", (0.6, 1.6, 8.5, -0.4, -0.6, -9.0), 50.0,
              tx.replace(f"layer_parallax = {SHOWCASE_PARALLAX:g}", "layer_parallax = 0")),
             ("Three-quarter, from above", (9.0, 7.5, 9.0, 0.0, 0.4, -2.0), 45.0, tx))
    for title, (ex, ey, ez, tx_, ty_, tz_), fov, tex in views:
        cam = F("PCG_Camera", title=f"Camera: {title.lower()}", projection="perspective", mode="look_at",
                resolution_x=1600, resolution_y=900, fov=fov, eye_x=ex, eye_y=ey, eye_z=ez, target_x=tx_,
                target_y=ty_, target_z=tz_)
        pr = F("PCG_PreviewImage", title=title, width=1600, height=900, shading="color", look="outdoor",
               textures=tex, sun_elevation=18.0, sun_azimuth=300.0, haze=0.4, clouds=0.2, cloud_seed=2,
               ground_plane=False, emit_attrib="", exposure=1.2, grade="natural")
        g.link(scn, "geo", pr, "geo")
        g.link(gw, "cop", pr, "textures_cop")
        g.link(lib, "cop", pr, "detail_cop")
        g.link(cam, "cam", pr, "camera")
        pv = F("PreviewImage", title=f"View: {title.lower()}", size=[560, 340])
        g.link(pr, "image", pv, "images")
    return g


# ═══════════════════════════════════════════════════ English tutorials
# Small, focused workflows (6-15 nodes each) for docs/examples/. Pure PCG nodes plus
# ComfyUI's PreviewImage / SaveImage: no model files. All titles and notes in English.
def _bind(node, **refs):
    """
    Bind widgets of `node` to Parameters (PCG) entries by name, the same way the
    front end stores it (node.properties.pcg_bind = {widget: param name}).
    Bindings are materialized by the front end; the value already written into
    the widget must equal the panel value, so the caller passes it explicitly
    and test_workflows.py checks that both agree.
    """
    node["props"].setdefault("pcg_bind", {}).update(refs)
    return node


def tut_first_geometry():
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=520)
    A.note((
        "Your first procedural model: a tapered tower built from one box.\n\n"
        "1) Box makes a 2 x 1 x 2 block; Transform turns it 15 degrees around Y.\n"
        "2) Group Create puts the faces whose normal points up (Y, within 10 "
        "degrees) into the group 'top'. PolyExtrude #1 takes only that face, "
        "insets it and pushes it up. The new top face lands in the group "
        "'extrudeFront'.\n"
        "3) PolyExtrude #2 does the same again on 'extrudeFront': a second, "
        "narrower storey.\n"
        "4) PolyBevel rounds every edge; Color paints the result.\n"
        "5) Preview Image (PCG) renders a picture (shown by ComfyUI's Preview "
        "Image); 3D Viewport shows the mesh interactively.\n\n"
        "Tweak: the extrude Distance / Inset, the bevel Distance and Divisions, "
        "or switch Preview shading to 'normal' or 'lambert'."),
        h=420, title="First geometry (read me)", w=W)
    box = A("PCG_Box", size_x=2.0, size_y=1.0, size_z=2.0)
    xf = A("PCG_Transform", title="Turn 15 degrees", ry=15.0)
    g.link(box, "geo", xf, "geo")
    top = A("PCG_GroupCreate", title="Group 'top' (faces facing up)", name="top",
            cls="prim", use_normal=True, dir_x=0.0, dir_y=1.0, dir_z=0.0,
            spread=10.0)
    g.link(xf, "geo", top, "geo")
    e1 = B("PCG_PolyExtrude", title="Extrude the top face", group="top",
           distance=0.8, inset=0.3)
    g.link(top, "geo", e1, "geo")
    e2 = B("PCG_PolyExtrude", title="Extrude it again", group="extrudeFront",
           distance=0.6, inset=0.25)
    g.link(e1, "geo", e2, "geo")
    bv = C("PCG_PolyBevel", title="Round all edges", distance=0.05, divisions=3)
    g.link(e2, "geo", bv, "geo")
    col = C("PCG_Color", title="Paint", r=0.85, g=0.62, b=0.42)
    g.link(bv, "geo", col, "geo")
    pr = D("PCG_PreviewImage", width=1024, height=1024, elevation=28.0,
           azimuth=35.0, shading="color", look="studio")
    g.link(col, "geo", pr, "geo")
    pv = D("PreviewImage", title="Tapered tower", size=[520, 560])
    g.link(pr, "image", pv, "images")
    vp = D("PCG_Viewport", size=[520, 520])
    g.link(col, "geo", vp, "geo")
    return g


def tut_scatter_copy():
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=520)
    A.note((
        "Scatter points on a surface and copy a model onto every point.\n\n"
        "1) Grid + Attribute Noise (terrain fractal, Y only) make rolling ground.\n"
        "2) Scatter puts 250 random points on it.\n"
        "3) Attribute Randomize writes two point attributes that Copy to Points "
        "reads: pscale (uniform size, 0.15 to 0.6) and orient (a random rotation "
        "quaternion).\n"
        "4) The 'rock' is a coarse sphere roughened by Point Jitter.\n"
        "5) Copy to Points places one rock per point, scaled by pscale and "
        "rotated by orient. Merge adds the ground back for the preview.\n\n"
        "Tweak: Scatter Count and Seed, the pscale Min / Max, the jitter Scale, "
        "or swap the sphere for any other geometry."),
        h=420, title="Scatter and copy (read me)", w=W)
    grd = A("PCG_Grid", size_x=16.0, size_z=16.0, cols=120, rows=120)
    ter = A("PCG_AttribNoise", title="Rolling ground", use_x=False, use_z=False,
            amplitude=1.2, noise_type="perlin", fractal="terrain", octaves=4,
            element_size_x=7.0, element_size_y=7.0, element_size_z=7.0,
            rand_seed=4)
    g.link(grd, "geo", ter, "geo")
    gc = A("PCG_Color", title="Ground colour", r=0.36, g=0.45, b=0.24)
    g.link(ter, "geo", gc, "geo")
    sc = B("PCG_Scatter", count=250, rand_seed=7)
    g.link(ter, "geo", sc, "geo")
    ps = B("PCG_AttribRandomize", title="Random size (pscale)", name="pscale",
           min_x=0.15, max_x=0.6, rand_seed=1)
    g.link(sc, "points", ps, "geo")
    ori = B("PCG_AttribRandomize", title="Random rotation (orient)", name="orient",
            mode="orient", rand_seed=2)
    g.link(ps, "geo", ori, "geo")
    sph = C("PCG_Sphere", title="Rock base shape", radius=1.0, cols=10, rows=7)
    jit = C("PCG_PointJitter", title="Roughen", scale=0.35, rand_seed=3)
    g.link(sph, "geo", jit, "geo")
    rc = C("PCG_Color", title="Rock colour", r=0.55, g=0.52, b=0.48)
    g.link(jit, "geo", rc, "geo")
    cp = C("PCG_CopyToPoints")
    g.link(rc, "geo", cp, "source")
    g.link(ori, "geo", cp, "points")
    mg = D("PCG_Merge", title="Ground + rocks")
    g.link(gc, "geo", mg, "geo1")
    g.link(cp, "geo", mg, "geo2")
    pr = D("PCG_PreviewImage", width=1024, height=1024, elevation=35.0,
           azimuth=30.0, shading="color", look="studio")
    g.link(mg, "geo", pr, "geo")
    pv = D("PreviewImage", title="Scattered rocks", size=[520, 560])
    g.link(pr, "image", pv, "images")
    vp = D("PCG_Viewport", size=[520, 520])
    g.link(mg, "geo", vp, "geo")
    return g


def tut_attributes_wrangle():
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=520)
    A.note((
        "Attributes are named values stored on points or faces. This graph "
        "creates some, edits them with an expression, colours by one and builds "
        "a group from it.\n\n"
        "1) Attribute Create writes 'dist' = distance from the origin "
        "(expression length(@P)).\n"
        "2) Attribute Noise writes a second attribute, 'height' (0 to 1), "
        "instead of moving P.\n"
        "3) Wrangle edits it with Python-like code: heights fade out towards the "
        "edge using @dist.\n"
        "4) Attribute Promote copies 'height' from points to faces, because the "
        "next two nodes work on faces.\n"
        "5) Group Create puts every face with @height > 0.35 into the group "
        "'tall'; PolyExtrude raises only those faces, each by its own height "
        "(Local Attributes on, Distance Scale = height).\n"
        "6) Color 'Ramp from Attribute' maps height to a blue-to-red ramp.\n\n"
        "Tweak: the group threshold, the noise Element Size and Seed, the "
        "extrude Distance, or the Wrangle code."),
        h=520, title="Attributes and wrangle (read me)", w=W)
    grd = A("PCG_Grid", size_x=12.0, size_z=12.0, cols=61, rows=61)
    dist = A("PCG_AttribCreate", title="dist = length(@P)", name="dist",
             use_expression=True, expression="length(@P)")
    g.link(grd, "geo", dist, "geo")
    hn = B("PCG_AttribNoise", title="height = noise", attribute_names="height",
           attribute_type="float", range_values="zero_to_one", amplitude=1.0,
           noise_type="perlin", fractal="standard", octaves=3,
           element_size_x=4.0, element_size_y=4.0, element_size_z=4.0,
           rand_seed=5)
    g.link(dist, "geo", hn, "geo")
    wr = B("PCG_Wrangle", title="Fade towards the edge", code=(
        "# @dist and @height are point attributes; this runs on all points at once\n"
        "@height = @height * (1 - smoothstep(3.0, 6.0, @dist))"))
    g.link(hn, "geo", wr, "geo")
    pm = B("PCG_AttribPromote", title="height: points to faces",
           original_name="height", original_class="point", new_class="prim",
           method="average")
    g.link(wr, "geo", pm, "geo")
    gr = C("PCG_GroupCreate", title="Group 'tall'", name="tall", cls="prim",
           base="@height > 0.35")
    g.link(pm, "geo", gr, "geo")
    ex = C("PCG_PolyExtrude", title="Raise 'tall' by its height", group="tall",
           divide_into="individual", distance=3.0, use_local=True,
           distance_attrib="height")
    g.link(gr, "geo", ex, "geo")
    co = C("PCG_Color", title="Colour by height", attribute_class="prim",
           mode="ramp_by_attribute", attribute="height")
    g.link(ex, "geo", co, "geo")
    pr = D("PCG_PreviewImage", width=1024, height=1024, elevation=40.0,
           azimuth=30.0, shading="color", look="studio")
    g.link(co, "geo", pr, "geo")
    pv = D("PreviewImage", title="Coloured by height", size=[520, 560])
    g.link(pr, "image", pv, "images")
    vp = D("PCG_Viewport", size=[520, 520])
    g.link(co, "geo", vp, "geo")
    return g


def tut_foreach_variations():
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=520)
    A.note((
        "One chain, six different results: a For-Each loop in Count mode.\n\n"
        "For-Each Begin (Iterate over: Count, 6 iterations, Fetch Input) hands the "
        "same squashed sphere to the loop body six times. Its 'iteration' output (0 to 5) "
        "is wired into the Seed of Point Jitter and Attribute Noise, so every pass "
        "gets different random numbers and a different stone.\n\n"
        "The sphere is the icosphere kind (evenly spread points, no poles: a UV "
        "sphere's poles pinch into spikes when jittered). Match Size sets each stone "
        "on the ground, sunk a little.\n\n"
        "The Wrangle also gets the iteration on its Seed input; inside the code it "
        "is the variable 'seed'. It moves each stone along X and picks a colour. "
        "For-Each End (Gather: Merge) collects all six.\n\n"
        "Tweak: Iterations on For-Each Begin, the jitter Scale, the noise Amplitude, "
        "or what the Wrangle does with 'seed'."),
        h=500, title="For-Each variations (read me)", w=W)
    sph = A("PCG_Sphere", title="Icosphere, squashed", radius=1.0, prim_type="polygon", frequency=2,
            radius_x=1.0, radius_y=0.72, radius_z=0.9)
    fb = A("PCG_ForEachBegin", title="Each stone (count x 6)", method="fetch_input",
           iterate_over="count", iterations=6)
    g.link(sph, "geo", fb, "geo")
    jit = B("PCG_PointJitter", scale=0.28)
    g.link(fb, "geo", jit, "geo")
    g.link(fb, "iteration", jit, "rand_seed")
    sd = B("PCG_Subdivide", depth=3)
    g.link(jit, "geo", sd, "geo")
    nm = B("PCG_Normal", cusp_angle=180.0)
    g.link(sd, "geo", nm, "geo")
    ns = B("PCG_AttribNoise", title="Pits along the normal",
           noise_along_vector=True, amplitude=0.035, noise_type="worley_f2f1",
           fractal="standard", octaves=2, element_size_x=0.6,
           element_size_y=0.6, element_size_z=0.6)
    g.link(nm, "geo", ns, "geo")
    g.link(fb, "iteration", ns, "rand_seed")
    ms = C("PCG_MatchSize", title="On the ground (sunk 0.1)", justify_y="min", use_justify_to=True,
           offset_y=-0.1)
    g.link(ns, "geo", ms, "geo")
    wr = C("PCG_Wrangle", title="Place and colour (seed = iteration)", code=(
        "# 'seed' is the value wired into the Seed input: the loop iteration\n"
        "@P.x += (seed - 2.5) * 2.3\n"
        "# a stone colour per pass (grey-brown to buff), mottled, darker low down where soil splashes up\n"
        "base = lerp(set(0.30, 0.29, 0.28), set(0.48, 0.44, 0.37), rand(seed + 0.5))\n"
        "@Cd = base * (0.85 + 0.3 * noise(@P * 2.5 + seed)) * (0.8 + 0.2 * smoothstep(0.0, 0.5, @P.y))"))
    g.link(ms, "geo", wr, "geo")
    g.link(fb, "iteration", wr, "rand_seed")
    fe = C("PCG_ForEachEnd", gather="merge")
    g.link(wr, "geo", fe, "geo")
    g.link(fb, "loop", fe, "loop")
    pr = D("PCG_PreviewImage", width=1600, height=800, elevation=20.0,
           azimuth=0.0, shading="color", look="studio")
    g.link(fe, "geo", pr, "geo")
    pv = D("PreviewImage", title="Six stones", size=[520, 320])
    g.link(pr, "image", pv, "images")
    vp = D("PCG_Viewport", size=[520, 520])
    g.link(fe, "geo", vp, "geo")
    return g


def tut_cop_texture():
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=520)
    A.note((
        "A small stone-tile texture made with COP (image) nodes. A COP image is a "
        "stack of named layers; most nodes read one layer and write another.\n\n"
        "1) COP Noise writes a Perlin noise into layer C; COP Levels raises its "
        "contrast.\n"
        "2) COP Pattern (Tile Pattern, 4 x 4) adds the layers tile (mask), "
        "tile_height (bevelled tiles) and tile_rand (one random value per tile).\n"
        "3) COP Composite multiplies tile_height by the noise into a new layer "
        "'height' (Opacity 0.35 keeps it subtle).\n"
        "4) COP Remap turns tile_rand into a colour per tile (a ramp with r,g,b "
        "stops).\n"
        "5) COP Height to Normal makes a normal map N from 'height'; COP Light "
        "shades the colour with it.\n"
        "6) COP Export turns a layer into a ComfyUI IMAGE for Preview / Save "
        "(normals with mode 'signed').\n\n"
        "Tweak: Tile Count, Gap and Bevel, the Levels range, the Remap ramp, the "
        "normal Strength and the light direction."),
        h=560, title="COP texture (read me)", w=W)
    nz = A("PCG_COPNoise", title="Noise (layer C)", resolution_x=1024,
           resolution_y=1024, noise_type="perlin", fractal="standard",
           frequency=6.0, octaves=5, rand_seed=3)
    lv = A("PCG_COPLevels", title="More contrast", in_black=0.25, in_white=0.75,
           layers="C")
    g.link(nz, "cop", lv, "cop")
    pt = B("PCG_COPPattern", title="Tiles 4 x 4", kind="tile", counts="4 4",
           offset=0.0, gap=0.04, bevel=0.15, rand_seed=2, out_layer="tile",
           resolution_x=1024, resolution_y=1024)
    cm = B("PCG_COPComposite", title="height = tile_height x noise",
           mode="multiply", opacity=0.35, layer="tile_height",
           foreground_layer="C", output_layer="height")
    g.link(pt, "cop", cm, "background")
    g.link(lv, "cop", cm, "foreground")
    rm = C("PCG_COPRemap", title="Colour per tile", layers="tile_rand",
           ramp="0:0.42,0.40,0.37  0.5:0.62,0.55,0.46  1:0.50,0.36,0.28")
    g.link(cm, "cop", rm, "cop")
    nm = C("PCG_COPHeightToNormal", layer="height", strength=0.04, out_layer="N")
    g.link(rm, "cop", nm, "cop")
    lt = C("PCG_COPLight", normal_layer="N", albedo_layer="tile_rand",
           azimuth=135.0, elevation=40.0, ambient=0.3, out_layer="lit")
    g.link(nm, "cop", lt, "cop")
    ex = D("PCG_COPExport", title="Export lit", layer="lit")
    g.link(lt, "cop", ex, "cop")
    pv = D("PreviewImage", title="Shaded tiles", size=[520, 560])
    g.link(ex, "image", pv, "images")
    en = D("PCG_COPExport", title="Export normal", layer="N", mode="signed")
    g.link(lt, "cop", en, "cop")
    sn = D("SaveImage", title="normal", filename_prefix="pcg/tutorial_tiles_normal",
           size=[520, 520])
    g.link(en, "image", sn, "images")
    eh = D("PCG_COPExport", title="Export height", layer="height", mode="normalize")
    g.link(lt, "cop", eh, "cop")
    sh = D("SaveImage", title="height", filename_prefix="pcg/tutorial_tiles_height",
           size=[520, 520])
    g.link(eh, "image", sh, "images")
    return g


TUT_CONTROLS = ("float ring_radius = 4 : 1 12  # Ring radius\n"
                "int pillars = 12 : 3 48  # Pillar count\n"
                "float pillar_height = 3 : 0.5 10  # Pillar height\n")


def tut_controller():
    from comfyui_pcg.params import parse as _pparse, merge as _pmerge
    P = _pmerge(_pparse(TUT_CONTROLS), {})
    g = Graph()
    W = 360
    A, B, C = (Col(g, x, width=W) for x in (0, 420, 840))
    D = Col(g, 1260, width=520)
    A.note((
        "One control panel drives several nodes, like spare parameters on a "
        "Houdini null with relative references.\n\n"
        "Parameters (PCG) declares three values: ring_radius, pillars and "
        "pillar_height. They are bound (from the target node's right-click menu, "
        "PCG bind-parameter entry) to:\n"
        "  - Circle: Radius X / Y <- ring_radius, Divisions <- pillars\n"
        "  - Tube (the pillar): Height <- pillar_height\n"
        "  - Torus (the top ring): Radius <- ring_radius\n"
        "  - Transform (lifts the ring): Translate Y <- pillar_height\n"
        "A bound widget shows its reference in its label. Change a value on the "
        "panel and every bound widget follows; only the nodes that use it re-run.\n\n"
        "The chain itself: Circle points -> Copy to Points with a Tube whose base "
        "sits at y = 0 (Match Size) -> merge with the lifted Torus.\n\n"
        "Note: bindings are evaluated by the ComfyUI front end. Run through the "
        "API, the workflow uses the values last written into the widgets."),
        h=520, title="Controller panel (read me)", w=W)
    ctl = A("PCG_Parameters", title="Controls", declare=TUT_CONTROLS,
            # as the front end writes it back (JSON.stringify: compact, whole numbers without .0)
            values=json.dumps({k: int(v) if isinstance(v, float) and v.is_integer() else v for k, v in P.items()},
                              sort_keys=True, separators=(",", ":")))
    cir = B("PCG_Circle", title="Pillar positions", orientation="zx",
            radius_x=P["ring_radius"], radius_y=P["ring_radius"],
            divisions=P["pillars"])
    _bind(cir, radius_x="ring_radius", radius_y="ring_radius", divisions="pillars")
    tb = B("PCG_Tube", title="Pillar", radius1=0.25, radius2=0.2,
           height=P["pillar_height"], cols=32)
    _bind(tb, height="pillar_height")
    ms = B("PCG_MatchSize", title="Base at y = 0", justify_y="min")
    g.link(tb, "geo", ms, "geo")
    cp = B("PCG_CopyToPoints", title="Pillars on the circle",
           transform_using_orientations=False)
    g.link(ms, "geo", cp, "source")
    g.link(cir, "geo", cp, "points")
    tor = C("PCG_Torus", title="Top ring", radius=P["ring_radius"],
            section_radius=0.2, rows=16, cols=96)
    _bind(tor, radius="ring_radius")
    up = C("PCG_Transform", title="Lift to the pillar tops", ty=P["pillar_height"])
    _bind(up, ty="pillar_height")
    g.link(tor, "geo", up, "geo")
    mg = C("PCG_Merge", title="Pillars + ring")
    g.link(cp, "geo", mg, "geo1")
    g.link(up, "geo", mg, "geo2")
    co = C("PCG_Color", r=0.80, g=0.76, b=0.68)
    g.link(mg, "geo", co, "geo")
    pr = D("PCG_PreviewImage", width=1024, height=1024, elevation=30.0,
           azimuth=30.0, shading="lambert", look="studio")
    g.link(co, "geo", pr, "geo")
    pv = D("PreviewImage", title="Pillar ring", size=[520, 560])
    g.link(pr, "image", pv, "images")
    vp = D("PCG_Viewport", size=[520, 520])
    g.link(co, "geo", vp, "geo")
    return g


# ═══════════════════════════════════════════════════ Houdini 22 additions (nodes_h22.py)
H22_SPLAT_CODE = (
    "# splats from scattered points: flat ellipses lying on the surface\n"
    "r = rand(@ptnum + 0.13)\n"
    "v@scale = set(0.035, 0.035, 0.006) * (0.6 + 0.8 * r)\n"
    "n = @N / np.linalg.norm(@N, axis=1, keepdims=True)\n"
    "q = np.stack([-n[:, 1], n[:, 0], 0 * n[:, 0], 1 + n[:, 2]], 1)   # turns +z onto N\n"
    "p@orient = q / np.maximum(np.linalg.norm(q, axis=1, keepdims=True), 1e-9)\n"
    "f@opacity = 0.55 + 0.4 * rand(@ptnum + 0.71)\n"
    "a = np.arctan2(@P.z, @P.x)\n"
    "@Cd = lerp(set(0.95, 0.45, 0.15), set(0.15, 0.55, 0.95), 0.5 + 0.5 * np.sin(3 * a))")

H22_PAINT = json.dumps([
    {"layer": "C", "color": [0.95, 0.42, 0.12], "radius": 0.035, "hardness": 0.3, "mode": "over",
     "points": [[round(0.12 + 0.76 * t, 3), round(0.5 + 0.25 * math.sin(6.2832 * t), 3), round(1 - 0.6 * t, 3)]
                for t in [i / 24 for i in range(25)]]},
    {"layer": "C", "color": [0.2, 0.55, 1.0], "radius": 0.07, "hardness": 0.9, "opacity": 0.6, "mode": "add",
     "points": [[0.28, 0.25], [0.72, 0.78]]},
    {"layer": "C", "color": [1], "radius": 0.04, "hardness": 0.8, "mode": "erase", "points": [[0.5, 0.08], [0.5, 0.92]]},
    {"layer": "mask", "color": [1], "radius": 0.18, "hardness": 0.2, "mode": "over", "points": [[0.5, 0.5]]}],
    separators=(",", ":"))


def h22_new_nodes():
    g = Graph()
    W = 360
    A, B, C, D, E, F = (Col(g, x, width=W) for x in (0, 420, 840, 1260, 1680, 2100))
    P = Col(g, 2520, width=520)
    A.note((
        "The Houdini 22 additions in one place, one column per topic, each ending in a preview on the right.\n\n"
        "1) Quad Remesh: a torus rebuilt as an all-quad mesh of even edges.\n"
        "2) Walk on Surface: walkers scattered on a bumpy sphere run downhill along the gradient of a height "
        "attribute; their trails become tubes (PolyWire).\n"
        "3) PBD Solver: a cloth dropped onto a sphere and the ground; the frames output is the whole simulation.\n"
        "4) Gaussian splats: points scattered on a torus get scale / orient / opacity / Cd in a Wrangle, Splats "
        "Edit turns and crops them, Splats Render draws them through a Camera, Splats Export writes a .ply.\n"
        "5) COP water: Ocean Foam (whitecaps lingering over 6 s) and Pond (rain rings).\n"
        "6) COP Paint: strokes stored on the node; open them with the node's Paint button.\n"
        "7) AI bridge: Load Image's IMAGE through COP Import and its MASK through COP Import Mask. Swap in the "
        "MASK of a segmentation node (SAM 2: kijai/ComfyUI-segment-anything-2) or the IMAGE of a depth node "
        "(the Image -> terrain example uses Depth Anything V2).\n\n"
        "All of it runs on the CPU in under a minute; no model files are needed."),
        h=600, title="Houdini 22 additions (read me)", w=W)
    # ── 1 Quad Remesh
    tor = A("PCG_Torus", title="Torus", radius=1.0, section_radius=0.4, rows=24, cols=48)
    qr = A("PCG_QuadRemesh", title="Quad Remesh (all quads)", target_length=0.12)
    g.link(tor, "geo", qr, "geo")
    qc = A("PCG_Color", title="Remesh colour", r=0.56, g=0.72, b=0.88)
    g.link(qr, "geo", qc, "geo")
    # ── 2 Walk on Surface
    sph = B("PCG_Sphere", title="Sphere", cols=64, rows=48)
    hw = B("PCG_Wrangle", title="Height h", code="@h = sin(3 * @P.x) * cos(2 * @P.z) + @P.y")
    g.link(sph, "geo", hw, "geo")
    st = B("PCG_Scatter", title="60 walkers", count=60, rand_seed=2)
    g.link(hw, "geo", st, "geo")
    wk = B("PCG_WalkOnSurface", title="Walk downhill", mode="gradient", attribute="h", step=0.03, steps=120,
           descend=True)
    g.link(hw, "geo", wk, "surface")
    g.link(st, "points", wk, "starts")
    pw = B("PCG_PolyWire", title="Trails as tubes", radius=0.012, divisions=6)
    g.link(wk, "geo", pw, "geo")
    tc = B("PCG_Color", title="Trail colour", r=0.45, g=0.8, b=1.0)
    g.link(pw, "geo", tc, "geo")
    sc = B("PCG_Color", title="Sphere colour", r=0.3, g=0.3, b=0.32)
    g.link(hw, "geo", sc, "geo")
    wm = B("PCG_Merge", title="Sphere + trails")
    g.link(sc, "geo", wm, "geo1")
    g.link(tc, "geo", wm, "geo2")
    wt = B("PCG_Transform", title="Beside the torus", tx=3.0, ty=1.0)
    g.link(wm, "geo", wt, "geo")
    # ── 3 PBD
    cl = C("PCG_Grid", title="Cloth 2 x 2 m", size_x=2.0, size_z=2.0, cols=41, rows=41, center_y=1.2)
    ball = C("PCG_Sphere", title="Collider", radius=0.5, cols=48, rows=32, center_y=0.5)
    pbd = C("PCG_PBDSolver", title="PBD Solver (cloth)", frames=48)
    g.link(cl, "geo", pbd, "geo")
    g.link(ball, "geo", pbd, "collider")
    cc = C("PCG_Color", title="Cloth colour", r=0.88, g=0.59, b=0.37)
    g.link(pbd, "geo", cc, "geo")
    bc = C("PCG_Color", title="Ball colour", r=0.35, g=0.35, b=0.38)
    g.link(ball, "geo", bc, "geo")
    pm = C("PCG_Merge", title="Cloth + ball")
    g.link(cc, "geo", pm, "geo1")
    g.link(bc, "geo", pm, "geo2")
    pt = C("PCG_Transform", title="Behind", tx=-3.0)
    g.link(pm, "geo", pt, "geo")
    am = C("PCG_Merge", title="Scene")
    g.link(qc, "geo", am, "geo1")
    g.link(wt, "geo", am, "geo2")
    g.link(pt, "geo", am, "geo3")
    # ── 4 splats
    st2 = D("PCG_Torus", title="Splat surface", radius=1.0, section_radius=0.35, rows=32, cols=64)
    sp = D("PCG_Scatter", title="20000 points", count=20000, rand_seed=4)
    g.link(st2, "geo", sp, "geo")
    sw = D("PCG_Wrangle", title="Splat attributes", code=H22_SPLAT_CODE)
    g.link(sp, "points", sw, "geo")
    se = D("PCG_SplatsEdit", title="Tilt, crop a bite", rx=35.0, crop="sphere", center_x=1.0, radius=0.45,
           invert=True)
    g.link(sw, "geo", se, "geo")
    cam = D("PCG_Camera", title="Splat camera", resolution_x=768, resolution_y=576, fov=40.0, elev=20.0,
            azim=30.0)
    g.link(se, "geo", cam, "geo")
    sr = D("PCG_SplatsRender", title="Splats Render", background="0.08 0.08 0.1")
    g.link(se, "geo", sr, "geo")
    g.link(cam, "cam", sr, "cam")
    sx = D("PCG_SplatsExport", title="Write .ply", filename="pcg/h22_splats")
    g.link(se, "geo", sx, "geo")
    # ── 5 COP water
    of = E("PCG_COPOceanFoam", title="Ocean Foam (6 s)", size_=60.0, choppiness=2.0, rand_seed=3, history=6.0,
           decay=2.5, breakup=0.3, resolution_x=512, resolution_y=512)
    ofx = E("PCG_COPExport", title="Foam", layer="foam")
    g.link(of, "cop", ofx, "cop")
    pd = E("PCG_COPPond", title="Pond (rain)", size_=3.0, time=2.0, rain_rate=6.0, rand_seed=1, resolution_x=384,
           resolution_y=384)
    pdx = E("PCG_COPExport", title="Pond height", layer="pond", mode="normalize")
    g.link(pd, "cop", pdx, "cop")
    # ── 6 COP Paint
    nz = F("PCG_COPNoise", title="Canvas", resolution_x=512, resolution_y=512, noise_type="perlin",
           frequency=3.0, channels=3, amplitude=0.25, bias=0.35)
    pa = F("PCG_COPPaint", title="COP Paint (strokes)", strokes=H22_PAINT)
    g.link(nz, "cop", pa, "cop")
    pax = F("PCG_COPExport", title="Painted", layer="C")
    g.link(pa, "cop", pax, "cop")
    # ── 7 AI bridge
    li = F("LoadImage", title="Load Image (IMAGE + MASK)")
    ci = F("PCG_COPImport", title="IMAGE -> COP")
    g.link(li, "IMAGE", ci, "image")
    cm = F("PCG_COPImportMask", title="MASK -> COP layer (swap in SAM 2's mask)", layer="seg")
    g.link(li, "MASK", cm, "mask")
    g.link(ci, "cop", cm, "cop")
    dim = F("PCG_COPWrangle", title="Dim outside the mask", code="@C = @C * (0.25 + 0.75 * @seg)")
    g.link(cm, "cop", dim, "cop")
    mx = F("PCG_COPExport", title="Image x mask", layer="C")
    g.link(dim, "cop", mx, "cop")
    # ── previews
    pr = P("PCG_PreviewImage", title="Geometry preview", width=1280, height=720, elevation=28.0, azimuth=20.0,
           shading="color", look="studio")
    g.link(am, "geo", pr, "geo")
    P("PreviewImage", title="Quad Remesh, Walk on Surface, PBD", size=[520, 360])
    g.link(pr, "image", g.nodes[-1], "images")
    P("PreviewImage", title="Splats", size=[520, 440])
    g.link(sr, "image", g.nodes[-1], "images")
    P("PreviewImage", title="Ocean foam", size=[520, 560])
    g.link(ofx, "image", g.nodes[-1], "images")
    P("PreviewImage", title="Pond height", size=[520, 560])
    g.link(pdx, "image", g.nodes[-1], "images")
    P("PreviewImage", title="Paint", size=[520, 560])
    g.link(pax, "image", g.nodes[-1], "images")
    P("PreviewImage", title="Image x mask", size=[520, 460])
    g.link(mx, "image", g.nodes[-1], "images")
    return g


TUTORIALS = {"tutorial_01_first_geometry": tut_first_geometry,
             "tutorial_02_scatter_copy": tut_scatter_copy,
             "tutorial_03_attributes_wrangle": tut_attributes_wrangle,
             "tutorial_04_foreach_variations": tut_foreach_variations,
             "tutorial_05_cop_texture": tut_cop_texture,
             "tutorial_06_controller": tut_controller}


# ═══════════════════════════════════════════════════ Self-check tools (for tests)
def _ranges(ntype):
    """(min, max) of a PCG node's INT / FLOAT inputs (core nodes are not checked)."""
    if ntype in CORE:
        return {}
    from comfyui_pcg import NODE_CLASS_MAPPINGS as M
    out = {}
    for sect in ("required", "optional"):
        for name, spec in (M[ntype].INPUT_TYPES().get(sect) or {}).items():
            if spec[0] in ("INT", "FLOAT") and len(spec) > 1 and isinstance(spec[1], dict):
                out[name] = (spec[1].get("min"), spec[1].get("max"))
    return out


def validate_ui(wf):
    """
    UI-format self-check: widget count, combo values, numbers within min / max, output names, link types at both ends and registration.
    Returns a list of problems. The frontend validates numeric ranges on submit ("Input out of range") but the executor (fakecomfy) does not,
    so it has to be checked here - that is how the open-world workflow's "Tree proxy" slipped through with rows = 1 < 2
    """
    probs = []
    ids = {n["id"]: n for n in wf["nodes"]}
    for n in wf["nodes"]:
        if n["type"] == "Note":
            continue
        ins, outs = spec_of(n["type"])
        want = sum(2 if t == "SEED" else 1 for _, t, _ in ins if is_widget(t))
        if len(n["widgets_values"]) != want:
            probs.append(f"{n['type']}: widgets {len(n['widgets_values'])} != {want}")
            continue
        k = 0
        rng = _ranges(n["type"])
        for name, t, _ in ins:
            if not is_widget(t):
                continue
            v = n["widgets_values"][k]
            if isinstance(t, list) and v not in t:
                probs.append(f"{n['type']}.{name} = {v!r} not in the combo")
            lo, hi = rng.get(name, (None, None))
            if t in ("INT", "FLOAT") and isinstance(v, (int, float)):
                if lo is not None and v < lo:
                    probs.append(f"{n.get('title') or n['type']}.{name} = {v} below minimum {lo}")
                if hi is not None and v > hi:
                    probs.append(f"{n.get('title') or n['type']}.{name} = {v} above maximum {hi}")
            k += 2 if t == "SEED" else 1
        if [o["name"] for o in n["outputs"]] != [o for o, _ in outs]:
            probs.append(f"{n['type']}: wrong output names")
    for lid, a, sa, b, sb, t in wf["links"]:
        na, nb = ids[a], ids[b]
        if na["outputs"][sa]["type"] != t or nb["inputs"][sb]["type"] not in (t, "*"):
            probs.append(f"link {lid} type mismatch")
        if nb["inputs"][sb]["link"] != lid or lid not in na["outputs"][sa]["links"]:
            probs.append(f"link {lid} not registered at both ends")
    return probs


def ui_to_api(wf):
    """UI -> API, following the frontend's graphToPrompt rules (muted / bypassed nodes are removed, and so are inputs connected to them)."""
    out = {}
    links = {x[0]: x for x in wf["links"]}
    for n in wf["nodes"]:
        if n["type"] == "Note" or n["mode"] in (2, 4):
            continue
        ins, _ = spec_of(n["type"])
        inputs = {}
        k = 0
        for name, t, _ in ins:
            if is_widget(t):
                v = n["widgets_values"][k]
                k += 2 if t == "SEED" else 1
                if t != "UPLOAD":
                    inputs[name] = v
        for inp in n["inputs"]:
            if inp["link"] is None:
                continue
            lk = links[inp["link"]]
            inputs[inp["name"]] = [str(lk[1]), lk[2]]
        out[str(n["id"])] = {"class_type": n["type"], "inputs": inputs}
    for v in out.values():
        for k2, x in list(v["inputs"].items()):
            if isinstance(x, list) and len(x) == 2 and x[0] not in out:
                del v["inputs"][k2]
    return out


WORKFLOWS = {"pcg_terrain_to_ai_texture": terrain_to_ai,
             "pcg_image_to_terrain": image_to_terrain,
             "pcg_sop_rock_garden": rock_garden,
             "pcg_sop_city_block": city_block,
             "pcg_cop_brick_material": brick_material,
             "pcg_cop_terrain_maps": terrain_maps,
             "pcg_prod_rock_assets": rock_assets,
             "pcg_prod_world_tiles": world_tiles,
             "pcg_prod_world_tiles_quick": lambda: world_tiles(quick=True),
             "pcg_prod_modular_city": modular_city,
             "pcg_prod_material_library": material_library,
             "pcg_prod_material_showcase": material_showcase,
             "pcg_h22_new_nodes": h22_new_nodes,
             **TUTORIALS}


def main(outdir=None):
    outdir = outdir or os.path.join(_PKG, "example_workflows")
    os.makedirs(outdir, exist_ok=True)
    paths = []
    for name, fn in WORKFLOWS.items():
        p = os.path.join(outdir, name + ".json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump(fn().to_ui(), f, ensure_ascii=False, indent=1)
        paths.append(p)
    # the City Block node's generator (it expands this prompt into the graph)
    if outdir == os.path.join(_PKG, "example_workflows"):
        p = os.path.join(_PKG, "data", "city_block.json")
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            json.dump(city_block_prompt(), f, ensure_ascii=False, indent=0, sort_keys=True)
        paths.append(p)
    return paths


if __name__ == "__main__":
    import fakecomfy  # noqa: F401
    for p in main(sys.argv[1] if len(sys.argv) > 1 else None):
        print(p)
