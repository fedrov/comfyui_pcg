"""
"Outdoor" look for Geometry Preview (pcg123): an environment shot instead of an object on a studio floor.

The studio look (geo/studio.py) frames one object with an orthographic camera in a grey cyclorama -- right for an
asset turnaround, wrong for a street or a valley, where the picture is about scale and depth. This look adds:

  - a **perspective camera**: the Camera node's (any fov / eye / target, so a street can be shot at eye level), or,
    without one, an automatic camera at Elevation / Azimuth that frames the geometry with a 35° lens
  - a **sky**: zenith-to-horizon gradient, a sun disc and its glow; what is not geometry is sky
  - **sun + sky light**: a warm sun (direction from Sun Elevation / Azimuth, world space, so the light stays put when the
    camera moves) with shadows, a blue sky dome as fill (dimmed by ambient occlusion), warm bounce from the ground
  - **aerial perspective**: distant surfaces fade toward the horizon colour (Haze), which is what makes a 2 km terrain
    read as 2 km and not as a table model
  - optionally a **ground plane** to the horizon at the bottom of the geometry (Ground Color), so a city block sits in
    a landscape instead of floating
  - PBR (orm / roughness / metallic textures) reflects the sky instead of a softbox: glass shows the sky, wet roofs the sun

Everything is linear light, then the same filmic curve and sRGB as the studio look. Pure numpy, reuses the studio
rasterizer, shadow map, AO and texture code.
"""
from __future__ import annotations

import os

import numpy as np

from .core import POINT
from . import studio as S
from . import skylight as K

GROUND_DEFAULT = (0.32, 0.31, 0.27)


HAZE_METRES = 12000.0        # Haze 1: light falls to 1/e over 12 km (a clear, slightly hazy day)


def sun_dir(elev, azim):
    e, a = np.radians(float(elev)), np.radians(float(azim))
    return np.array([np.cos(e) * np.sin(a), np.sin(e), np.cos(e) * np.cos(a)])


def sky_radiance(D, L, sun=True):
    """D (n, 3) unit view rays -> (n, 3) linear sky radiance (clear sky; skylight.sky)."""
    return K.sky(D, L, sun=sun)


def _env(L):
    """Environment for PBR reflections: the sky, blurred toward the dome average with roughness, plus the sun lobe."""
    dd = K.dome_dirs(16)
    dome_avg = (K.sky(dd, L, sun=False) * dd[:, 1:2]).sum(0) / dd[:, 1].sum()
    sunc = K.sun_light(L) / 3.4

    def env(R, rough, Ldir, V=None):
        sharp = sky_radiance(R, L, sun=False)
        y = np.clip(R[:, 1:2], -1, 1)
        avg = np.where(y > 0, dome_avg[None], np.array(GROUND_DEFAULT)[None] * 0.6)
        r = np.clip(rough, 0, 1)[:, None]
        base = sharp * (1 - r) + avg * r
        w0, w = 0.0015, 0.0015 + 0.6 * np.clip(rough, 0, 1) ** 2
        lobe = np.exp((R @ L - 1.0) / w) * (w0 / w)
        return base + (60.0 * lobe)[:, None] * sunc[None]
    return env


def auto_camera(geo, W, H, elev, azim, fov=35.0, margin=1.04):
    """Perspective camera looking from elev / azim at the bounding box centre, as close as the projected box allows."""
    from . import render as R
    P = np.asarray(geo.get(POINT, "P"), np.float64)
    lo, hi = P.min(0), P.max(0)
    ctr = (lo + hi) / 2
    _, r, u, f = R.look_at(R.orbit_eye(ctr, 1.0, elev, azim), ctr)
    sub = P[:: max(1, len(P) // 20000)] - ctr
    corners = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])]) - ctr
    Q = np.concatenate([sub, corners])
    th = np.tan(np.radians(fov / 2)) / margin
    ta = th * W / float(H)
    x, y, z = Q @ r, Q @ u, Q @ f
    d = float(max((np.abs(x) / ta - z).max(), (np.abs(y) / th - z).max(), 1e-3))
    return R.camera(None, "perspective", eye=ctr - f * d, target=ctr, fov=fov, xres=W, yres=H,
                    near=d * 1e-3, far=0.0)


def _trim():
    """Hand the freed heap back to the system between the render's phases: each one frees hundreds of MB of
    temporaries that glibc otherwise keeps, and the next phase's peak lands on top of them."""
    try:
        from ..memtrim import trim
        trim()
    except ImportError:
        pass



# the last renders' surfaces, least recently used first: key -> (weak references to the inputs' arrays, the buffers).
# PCG_OUTDOOR_CACHE_SLOTS of them (2: two cameras' shots interleaved -- street, air, street at dusk, air under snow
# -- all reuse; each holds a supersampled frame's buffers, several hundred MB)
from collections import OrderedDict as _OD
_SURF = _OD()


def _slots():
    try:
        return max(1, int(os.environ.get("PCG_OUTDOOR_CACHE_SLOTS", "2")))
    except ValueError:
        return 2


def _arrays_of(o):
    """(labels, arrays) of a Geometry or COP image: everything its content is made of. Arrays are read-only in this
    plugin (a node that changes one makes a new one), so the same live arrays mean the same content."""
    from .core import Geometry as _G
    from .cop.core import CopImage as _C
    out = []
    if isinstance(o, _G):
        for c_, d_ in o.attribs.items():
            out += [(("a", c_, n_), d_[n_]) for n_ in sorted(d_)]
        for c_, d_ in o.groups.items():
            out += [(("g", c_, n_), d_[n_]) for n_ in sorted(d_)]
        out += [(("t", n_), getattr(o, n_)) for n_ in ("vertex_point", "prim_offset", "prim_closed", "prim_type")]
        out += [(("d", repr(sorted(o.prim_data))), None)]
    elif isinstance(o, _C):
        out += [(("l", n_), o._layers[n_]) for n_ in sorted(o._layers)]
        out += [(("r", o.xres, o.yres), None)]
    else:
        return None
    return out


def _surf_key(geo, extra, tex_cop, detail_cop, splat_cop, cam, W, H, k, *rest):
    """(key, weak references) of a render's surfaces, or (None, None) when an input cannot be tracked."""
    import weakref
    key, refs = [], []
    for o in (geo, extra, tex_cop, detail_cop, splat_cop):
        if o is None:
            key.append(None)
            continue
        items = _arrays_of(o)
        if items is None:
            return None, None
        part = []
        for lab, a in items:
            if a is None:
                part.append(lab)
                continue
            try:
                refs.append(weakref.ref(a))
            except TypeError:
                return None, None
            part.append((lab, id(a)))
        key.append(tuple(part))
    cv = tuple((n_, tuple(np.asarray(cam[n_], np.float64).reshape(-1).round(9)))
               for n_ in ("eye", "forward", "right", "up", "fov", "near") if n_ in cam)
    key += [cv, int(W), int(H), int(k), tuple(repr(r_) for r_ in rest)]
    return tuple(key), refs


def clear_surface_cache():
    """Drop the reused surfaces (memory: a supersampled frame's buffers, several hundred MB)."""
    _SURF.clear()

def _render_outdoor(geo, width=512, height=512, cam=None, elev=25.0, azim=35.0, color_attrib="Cd", ssaa=2,
                   textures="", tex_root=None, material_attrib="material", uv_attrib="uv", sun_elev=35.0,
                   sun_azim=135.0, haze=1.0, ground=True, ground_color=GROUND_DEFAULT, exposure=1.0,
                   report=None, tex_cop=None, clouds=0.0, cloud_seed=0, sky_samples=32, compute="auto",
                   detail_cop=None, splat_cop=None, extra=None, aux=None, snow_line=0.0, snow_amount=0.0,
                   wetness=0.0, emit_attrib="emit", lights=None, light_range=40.0, weather_attrib="weather",
                   translucency_attrib="translucency", rain=0.0, grade="none"):
    """
    (H, W, 3) float32 sRGB 0..1, row 0 = top. cam: a Camera node dict (its projection is forced to perspective).
    extra: a second geometry drawn with geo without merging the two (each is rasterized on its own and the nearer
    surface wins per pixel; shadows and sky light see both): a per-shot addition to a large shared scene costs no
    copy of the scene.
    aux: a dict to receive the frame's guide passes, (H, W, 3) float32 0..1 like the image: 'depth' (inverse depth,
    near white, sky black, as depth ControlNets read it: scaled between the 5th and 99.5th percentile of the
    distances and square-rooted) and 'normal' (camera space: R right, G up, B toward the camera; the sky flat,
    facing the camera).
    Weather and lights (all off by default): snow_amount > 0 lays snow on the upward faces above snow_line (metres,
    a ragged line); wetness 0..1 darkens and smooths the upward faces (not the translucent ones), with puddles on
    the flattest; emit_attrib names a colour attribute added as emitted light (lit windows, lamp heads); lights:
    points (P, Cd colour, intensity) lit as unshadowed point lights within light_range metres (street lamps at
    dusk). weather_attrib names a float attribute 0..1 that scales the snow and the wetness per surface (grass
    blades kept dry: 0); where it is absent, 1. rain 0..1: falling rain -- streaks between the camera and the
    scene (hidden behind what is nearer), and the bright lights (lit windows, lamps, car lights) drawn out as
    vertical streaks of reflection down the wet ground below them (with wetness).
    translucency_attrib names a float attribute 0..1 for thin surfaces (grass blades, leaf cards): they are lit from
    either side (no terminator on the face turned from the sun) and let that much sunlight through, tinted by their
    colour, when the sun is behind them; where it is absent, 0 (opaque, as before).
    """
    try:                                   # start from a trimmed heap: the render needs a few GB of buffers
        from ..memtrim import trim as _trim
        _trim(collect=True)                # arrays held by reference cycles too
    except ImportError:
        pass
    from . import render as R
    from .convert import _attrib_image
    k = max(1, min(int(ssaa), 4))
    W, H = int(width) * k, int(height) * k
    L = sun_dir(sun_elev, sun_azim)
    have = geo is not None and geo.npoints > 0 and geo.nprims > 0
    if cam is not None:
        c = dict(cam)
        c.update(projection="perspective", xres=W, yres=H)
        c["near"] = max(float(c.get("near") or 0.0), 1e-3)
        cam = c
    elif have:
        cam = auto_camera(geo, W, H, elev, azim)
    else:
        cam = R.camera(None, "perspective", eye=(0, 2, 8), target=(0, 1, 0), xres=W, yres=H)
    eye, fwd, rgt, up = (np.asarray(cam[k_], np.float64) for k_ in ("eye", "forward", "right", "up"))
    th = np.tan(np.radians(cam["fov"] * 0.5))
    aspect = W / float(H)
    # view ray per pixel (row 0 = bottom, rasterizer convention)
    def rays(ii, jj):
        """The unit view rays (float32) of the pixels at rows ii, columns jj: the whole frame's are only kept
        until the surfaces are found; the shading makes its chunk's again (a supersampled frame's are 70 MB)."""
        ndx = (np.asarray(jj, np.float32) + 0.5) / W * 2 - 1
        ndy = (np.asarray(ii, np.float32) + 0.5) / H * 2 - 1
        d_ = (fwd + rgt * (ndx * th * aspect)[..., None] + up * (ndy * th)[..., None]).astype(np.float32)
        d_ /= np.linalg.norm(d_, axis=-1, keepdims=True)
        return d_
    D = rays(*np.meshgrid(np.arange(H, dtype=np.float32), np.arange(W, dtype=np.float32), indexing="ij"))
    if not have:
        sk_ = K.clouds(D.reshape(-1, 3), L, sky_radiance(D.reshape(-1, 3), L), clouds, cloud_seed)
        return _develop(sk_.reshape(H, W, 3).astype(np.float32), exposure, k, grade)

    parts = [geo] + ([extra] if extra is not None and extra.npoints > 0 and extra.nprims > 0 else [])
    tex = S.parse_textures(textures)
    if len(parts) > 1:
        # what a merge would have filled in: a material ("") and a uv (0) on the geometry that has none
        from .core import PRIM as _PR, VERTEX as _VX, is_string as _iss
        for j_, g_ in enumerate(parts):
            fix = g_
            ma_ = g_.get(_PR, material_attrib)
            if any("{material}" in v_ for v_ in tex.values()) and (ma_ is None or not _iss(ma_)):
                fix = fix.copy()
                fix.set_string(_PR, material_attrib, np.full(g_.nprims, ""))
            if tex and not g_.has(_VX, uv_attrib) and not g_.has(POINT, uv_attrib):
                fix = fix.copy() if fix is g_ else fix
                fix.set(POINT, uv_attrib, np.zeros((g_.npoints, 3), np.float32))
            parts[j_] = fix
    rep = {"used": [], "missing": []}
    dev = K.torch_device(compute)                   # rasterizing, texture lookups, depth maps and sky light on torch
    import time as _time
    _t = [_time.perf_counter()]
    LAST_STAGES.clear()

    def stage(name):                                         # how long each stage took (Preview Image's info)
        now = _time.perf_counter()
        LAST_STAGES.append((name, now - _t[0]))
        _t[0] = now
    LAST_STAGES.append(("device", "cpu" if dev is None else str(dev)))
    # the surfaces (rasterized, shaded normals, textured albedo and PBR maps) depend on the geometry, the camera and
    # the textures only: shots of one scene from one camera in other light (dusk, rain) reuse them (_SURF)
    ckey, crefs = _surf_key(geo, extra, tex_cop, detail_cop, splat_cop, cam, W, H, k, textures, tex_root,
                            material_attrib, uv_attrib, color_attrib, translucency_attrib, ground, dev)
    ent = _SURF.get(ckey) if ckey is not None else None
    hitc = ent is not None and all(r_() is not None for r_ in ent[0])
    if not hitc:
        _SURF.pop(ckey, None)
        while len(_SURF) > _slots() - 1:                     # the oldest buffers go before this render's are made
            _SURF.popitem(last=False)
        rasts, Ts, cutc, zbeh = [], [], [], []
        wpat = str((tex or {}).get("water", "")).split()
        for g_ in parts:
            ts, T = K.soup(g_)
            ts, T, hid = S.shadow_only_split(g_, ts, T)
            atest, acut = S.alpha_tester(g_, tex, tex_root, material_attrib, uv_attrib, (tex_cop, splat_cop, detail_cop),
                                         rep)
            wf_ = _water_prims(g_, wpat, material_attrib)
            if wf_ is not None and not wf_.all() and _any_in_view(g_, ts, wf_, cam):
                # what lies under the water: the part drawn again without its water faces, at the output's size
                # (the depth is smooth), now -- before the frame's buffers -- since it is the whole terrain again.
                # Shallow water shows its bed and a line of foam at the bank instead of a hard edge
                rb_ = R.rasterize(g_, dict(cam, xres=W // k, yres=H // k), max_pairs=S.raster_pairs(dev), soup=ts,
                                  alpha=S.with_hidden(atest, wf_ if hid is None else (hid | wf_)), device=dev)
                zbeh.append(np.where(rb_["hit"] >= 0, rb_["z"], np.inf).astype(np.float32))
                del rb_
                _trim()
            del wf_
            acut = S.alpha_shadow_cut(g_, tex, acut, material_attrib)
            cc_ = S.alpha_shadow_cutout(g_, tex, acut, material_attrib)
            if cc_ is not None:                                  # ... these cast theirs through the cutout
                # (kept for the shadows: those faces alone, with their own alpha test -- the part's holds the uv
                # sets of every impostor card, a hundred MB or more)
                from .ops import delete_prims as _dp
                gc_ = _dp(g_, cc_)
                at_, _ = S.alpha_tester(gc_, tex, tex_root, material_attrib, uv_attrib,
                                        (tex_cop, splat_cop, detail_cop), None)
                cutc.append((gc_, K.soup(gc_)[0], at_))
                del gc_, at_
            if acut is not None:                                 # cut-out faces cast no sun or sky shadow
                T = (T[0], T[1][~acut[T[2]]])
            Ts.append(T[:2])
            r_ = R.rasterize(g_, cam, max_pairs=S.raster_pairs(dev), soup=ts,
                             alpha=S.with_hidden(atest, hid), device=dev, compact=True)
            # the alpha test holds the geometry's uv sets (four per impostor card, per vertex: a hundred MB or more
            # over a forest): let it go now, not at the end of the render
            del ts, atest, acut, hid
            # the frame buffers at half width (a supersampled frame: a few hundred MB per geometry otherwise)
            r_["bary"] = r_["bary"].astype(np.float32)
            r_["z"] = r_["z"].astype(np.float32)
            r_["hit"] = r_["hit"].astype(np.int32) if len(r_["src"]) < 2 ** 31 else r_["hit"]
            rasts.append(r_)
            del r_
        stage("rasterize")
        if len(parts) > 1:                                       # the nearer of the two surfaces wins each pixel
            za = np.where(rasts[0]["hit"] >= 0, rasts[0]["z"], np.inf)
            zb = np.where(rasts[1]["hit"] >= 0, rasts[1]["z"], np.inf)
            wb = zb < za
            rasts[0]["hit"] = np.where(wb, -1, rasts[0]["hit"])
            rasts[1]["hit"] = np.where(wb, rasts[1]["hit"], -1)
            zall = np.minimum(za, zb)
            del za, zb, wb
            for r_ in rasts:                                     # the depth is in zall from here on
                r_.pop("z", None)
        else:
            zall = rasts[0]["z"]
        _trim()
        masks = [r_["hit"] >= 0 for r_ in rasts]
        m = masks[0] | masks[1] if len(masks) > 1 else masks[0]
        dfw = (D @ fwd.astype(np.float32))                      # cos between ray and forward: z -> distance
        dist = np.where(m, zall / np.maximum(dfw, 1e-6), np.inf).astype(np.float32)
        del zall
        P = (eye[None, None] + D * np.where(m, dist, 0.0)[..., None]).astype(np.float32)
        # face normals once (Newell, length = area): the per-pixel geometric normal, the fallback of the shading normal,
        # and the face size for the shadow normal offset
        from .ops import prim_normals as _pn
        FN = np.zeros((H, W, 3), np.float32)
        off = np.zeros(m.shape, np.float32)                      # face size per pixel, for the shadow normal offset
        for g_, r_, mk in zip(parts, rasts, masks):
            pn = np.asarray(_pn(g_, normalize=False), np.float32)
            ar = np.linalg.norm(pn, axis=1)
            pn /= np.maximum(ar, 1e-20)[:, None]
            pid = r_["src"][r_["hit"][mk]]
            FN[mk] = pn[pid]
            off[mk] = 0.5 * np.sqrt(ar[pid])
            del pn, ar, pid
        N = np.zeros((H, W, 3), np.float32)
        for g_, r_, mk in zip(parts, rasts, masks):
            N[mk] = S._smooth_normals(g_, r_, FN)[mk]
        # a face seen from behind turns its normals to the viewer; an authored normal that already faces the viewer stays
        # (grass and foliage cards carry the ground's up as N, so both sides of a blade shade like the ground)
        # water: the faces whose material the textures' 'water' line names (wildcards) shade as a water surface
        wat = None
        if wpat:
            import fnmatch as _fn
            from .core import PRIM as _PRW
            for g_, r_, mk in zip(parts, rasts, masks):
                ma_ = g_.get(_PRW, material_attrib)
                if ma_ is None:
                    continue
                nm_, pm_ = np.unique(np.asarray(ma_).reshape(g_.nprims, -1)[:, 0].astype(str), return_inverse=True)
                ok_ = np.array([any(_fn.fnmatchcase(n_, p_) for p_ in wpat) for n_ in nm_], bool)
                if not ok_.any():
                    continue
                if wat is None:
                    wat = np.zeros((H, W), bool)
                wat[mk] = ok_[pm_[r_["src"][r_["hit"][mk]]]]
            if wat is not None and not wat.any():
                wat = None
        # the water's depth along each view ray, to what lies under it (drawn above)
        wdep = None
        if wat is not None and zbeh:
            zb_ = np.minimum.reduce(zbeh) if len(zbeh) > 1 else zbeh[0]
            zb_ = np.repeat(np.repeat(zb_, k, 0), k, 1)
            wdep = np.full((H, W), np.inf, np.float32)
            wdep[wat] = np.maximum(zb_[wat] / np.maximum(dfw[wat], 1e-6) - dist[wat], 0.0)
            del zb_
        del zbeh
        trn = None
        if translucency_attrib:
            for g_, r_, mk in zip(parts, rasts, masks):
                if not (g_.has(POINT, translucency_attrib) or any(g_.has(c_, translucency_attrib) for c_ in _CLASSES)):
                    continue
                e_ = _attrib_image(g_, r_, translucency_attrib)
                if e_ is None:
                    continue
                if trn is None:
                    trn = np.zeros((H, W), np.float32)
                trn[mk] = np.clip(e_[..., 0][mk], 0.0, 1.0)
                del e_
            if trn is not None and not (trn > 0).any():
                trn = None
        flip = (FN * D).sum(-1) > 0
        # (a thin surface keeps its authored normal: grass carries the ground's up, which a view from below the
        # blades -- up a slope -- would otherwise turn down, into the dark)
        turn = flip & ((N * D).sum(-1) > 0)
        if trn is not None:
            turn &= ~(trn > 0)
        N[turn] *= -1
        del turn
        FN[flip] *= -1

        _trim()
        bbs = [np.asarray(g_.bbox(), np.float64) for g_ in parts]
        lo, hi = np.min([b_[0] for b_ in bbs], 0), np.max([b_[1] for b_ in bbs], 0)
        center = (lo + hi) / 2
        radius = max(float(np.linalg.norm(hi - lo)) / 2, 1e-6)
        gplane = np.zeros(m.shape, bool)
        if ground:
            gy = lo[1] - 1e-4 * radius
            with np.errstate(divide="ignore", invalid="ignore"):
                tg = ((gy - eye[1]) / D[..., 1]).astype(np.float32)
            gplane = (D[..., 1] < -1e-5) & (tg > 0) & ((~m) | (tg < dist))
            P[gplane] = eye.astype(np.float32)[None] + D[gplane] * tg[gplane][:, None]
            dist[gplane] = tg[gplane]
            N[gplane] = (0.0, 1.0, 0.0)
            FN[gplane] = (0.0, 1.0, 0.0)
            del tg
        surf = m & ~gplane
        valid = surf | gplane

        alb = np.full((H, W, 3), S.srgb_to_linear(np.array([0.72, 0.72, 0.72])), np.float32)
        for g_, r_, mk in zip(parts, rasts, masks):
            cd = _attrib_image(g_, r_, str(color_attrib).strip() or "Cd")
            if cd is not None:
                cd = np.repeat(cd, 3, -1) if cd.shape[2] == 1 else cd[..., :3]
                alb[mk] = S.srgb_to_linear(cd[mk])
            del cd
        pbr = {"ao": np.ones((H, W), np.float32), "roughness": np.full((H, W), 0.8, np.float32),
               "metallic": np.zeros((H, W), np.float32)}
        # the weather reads the surface's own up-ness (the mesh normal) more than the normal map's: snow and water lie
        # where the ground is flat at the scale of metres, not on every up-facing flank of a fine ripple
        ny_mesh = N[..., 1].astype(np.float16)                  # (blurred for the weather, later)
        if tex:
            for g_, r_, mk in zip(parts, rasts, masks):
                S._apply_textures(g_, r_, alb, N, surf & mk, tex, tex_root, material_attrib, uv_attrib, rep, tex_cop, pbr,
                                  cop_detail=detail_cop, P=P, cop_splat=splat_cop, rate=k, eye=eye)
                _trim()
        _trim()
        use_pbr = any(sl in tex for sl in S._PBR_SLOTS)
        if ckey is not None and os.environ.get("PCG_OUTDOOR_CACHE", "1") != "0":
            _SURF[ckey] = (crefs, dict(
                parts=parts, rasts=rasts, masks=masks, m=m, dist=dist, P=P, FN=FN, off=off, N=N, wat=wat, wdep=wdep, trn=trn,
                gplane=gplane, surf=surf, valid=valid, alb=alb, pbr=pbr, rep={k_: list(v_) for k_, v_ in rep.items()},
                use_pbr=use_pbr, Ts=Ts, center=center, radius=radius, ny_mesh=ny_mesh, cutc=cutc))
    else:
        _SURF.move_to_end(ckey)
        v_ = ent[1]
        (parts, rasts, masks, m, dist, P, FN, off, N, wat, wdep, trn, gplane, surf, valid, alb, pbr, use_pbr, Ts,
         center, radius, ny_mesh, cutc) = (v_[n_] for n_ in ("parts", "rasts", "masks", "m", "dist", "P", "FN", "off",
                                                            "N", "wat", "wdep", "trn", "gplane", "surf", "valid",
                                                            "alb", "pbr", "use_pbr", "Ts", "center", "radius",
                                                            "ny_mesh", "cutc"))
        rep = {k_: list(v2_) for k_, v2_ in v_["rep"].items()}
        stage("surfaces (reused from the previous shot)")
    del D
    # the ground plane's colour is the shot's (set on the reused albedo too: every shot writes its own there)
    alb[gplane] = S.srgb_to_linear(np.asarray(ground_color, np.float64))
    if float(snow_amount) > 0 or float(wetness) > 0:
        # the weather changes the albedo, the normals and the PBR maps: on copies (the reused ones stay as they were)
        alb, N = alb.copy(), N.copy()
        pbr = {k_: v2_.copy() for k_, v2_ in pbr.items()}
    ny_geo = None
    if float(snow_amount) > 0 or float(wetness) > 0:
        # ... and at the scale of a slope, not of each gully on it: blurred over the surface (about 1/80 of the frame)
        ny_geo = _blur_masked(ny_mesh.astype(np.float32), m & ~gplane, max(2, W // 160))
    del ny_mesh
    emit = None
    wet_img = None
    if emit_attrib:
        for g_, r_, mk in zip(parts, rasts, masks):
            if not (g_.has(POINT, emit_attrib) or any(g_.has(c_, emit_attrib) for c_ in _CLASSES)):
                continue
            e_ = _attrib_image(g_, r_, emit_attrib)
            if e_ is None:
                continue
            if emit is None:
                emit = np.zeros((H, W, 3), np.float16)
            e_ = np.repeat(e_, 3, -1) if e_.shape[2] == 1 else e_[..., :3]
            emit[mk] = np.maximum(e_[mk], 0.0)
            del e_
    if emit is not None:                          # sparse: lit windows and lamp heads are a few pixels
        on_ = np.nonzero(emit.reshape(-1, 3).max(1) > 0)[0]
        emit = (on_, emit.reshape(-1, 3)[on_].copy()) if len(on_) else None
    if float(snow_amount) > 0 or float(wetness) > 0:
        wm = None
        if weather_attrib:
            for g_, r_, mk in zip(parts, rasts, masks):
                if not (g_.has(POINT, weather_attrib) or any(g_.has(c_, weather_attrib) for c_ in _CLASSES)):
                    continue
                e_ = _attrib_image(g_, r_, weather_attrib)
                if e_ is None:
                    continue
                if wm is None:
                    wm = np.ones((H, W), np.float32)
                wm[mk] = np.clip(e_[..., 0][mk], 0.0, 1.0)
                del e_
        wet_img = np.zeros((H, W), np.float32) if float(rain) > 0 and float(wetness) > 0 else None
        _weather(P, N, alb, pbr, surf, float(snow_line), float(snow_amount), float(wetness), wm, ny_geo,
                 None if trn is None else trn > 0, wet_img)
        ny_geo = None
        # wet ground needs the reflections
        use_pbr = use_pbr or (float(wetness) > 0 and (wm is None or float(wm[surf].max(initial=0.0)) > 0))
        wm = None
    rasts = masks = None
    if report is not None:
        report.update({k_: sorted(set(v)) for k_, v in rep.items()})
    if not hitc:
        stage("surfaces and textures")
    # sun shadows: the shadow map frames the geometry; the ground plane beyond it is lit
    # the shadow map frames what the camera sees (a big scene shot from inside would get coarse texels otherwise)
    # (receivers are what must be inside the map: the visible surfaces, and the visible ground around the geometry
    # where its shadows fall -- casters anywhere along the light direction are in the map's column anyway)
    recv = surf
    if gplane.any():
        near_g = gplane & (np.linalg.norm(P - center.astype(np.float32)[None, None], axis=-1) < radius * 1.6)
        recv = surf | near_g
        del near_g
    vis_p = P[recv][:: max(1, int(recv.sum()) // 200000)].astype(np.float64) if surf.any() else None
    if vis_p is not None and len(vis_p) > 16:
        sc = np.median(vis_p, 0)
        sr = float(np.percentile(np.linalg.norm(vis_p - sc, axis=1), 97)) * 1.1
        sc_, sr_ = (sc, sr) if sr < radius * 1.6 else (center, radius * 1.6)
    else:
        sc_, sr_ = center, radius
    # ── sun: one 4096² depth map of what the camera sees, soft shadows with contact hardening
    off[gplane] = 0.0
    sres = 4096 if k * max(width, height) > 1500 else 2048
    L32 = L.astype(np.float32)
    vi = np.nonzero(valid)
    from .progress import check as _cancel
    _cancel()
    # the shadow casters as one soup, joined only now: during the texturing its copy would sit beside the frame
    # buffers (the parts share their triangles with the rasterizer's soups)
    T = Ts[0] if len(Ts) == 1 else (np.concatenate([Ts[0][0], Ts[1][0]]),
                                    np.concatenate([Ts[0][1], Ts[1][1] + len(Ts[0][0])]))
    del Ts
    # a second, near cascade when the view runs from the camera's feet to a far horizon: the one map over all of it
    # has metre-wide texels, and the shadows on the ground near the camera come out blocky. The near map covers
    # the nearest third of what is seen; its pixels blend into the far map's over the outer fifth of its radius
    casc = [(sc_, sr_)]
    if vis_p is not None and len(vis_p) > 64:
        dv_ = np.linalg.norm(vis_p - eye[None], axis=1)
        nv_ = vis_p[dv_ < np.percentile(dv_, 33)]
        if len(nv_) > 32:
            scn = np.median(nv_, 0)
            srn = float(np.percentile(np.linalg.norm(nv_ - scn, axis=1), 98)) * 1.15
            if 1e-3 < srn < 0.4 * sr_:
                casc.append((scn, srn))

    def _depth(c_, r_):
        if dev is not None:
            d_, m_ = K.depth_map_t(K.to_device(T, dev), L, c_, r_, sres)
            d_ = d_.cpu().numpy()
        else:
            d_, m_ = K.depth_map(T, L, c_, r_, sres)
        for g_, ts_, at_ in cutc:                # alpha_shadow_cutout: the cards' cut-out shapes join the map
            d_ = _cutout_depth(d_, m_, g_, ts_, at_, dev)
        return d_, m_
    sh = np.ones(valid.shape, np.float32)
    step = 1 << 20
    wn = None
    if len(casc) > 1:                        # the near cascade's share per pixel (1 inside, 0 beyond it)
        scn, srn = casc[1]
        wn = np.zeros(valid.shape, np.float32)
        for s0 in range(0, len(vi[0]), step):
            so = (vi[0][s0:s0 + step], vi[1][s0:s0 + step])
            rr_ = np.linalg.norm(P[so].astype(np.float64) - scn[None], axis=1) / srn
            t_ = np.clip((rr_ - 0.75) / 0.2, 0.0, 1.0)
            wn[so] = 1.0 - t_ * t_ * (3 - 2 * t_)
    if wn is not None:
        sh[vi] = 0.0                         # the two cascades' terms are summed (weights 1 - w and w)
    for ci_, (c_, r_) in enumerate(casc):
        dmap, meta = _depth(c_, r_)
        _trim()
        off_c = np.minimum(off, 8.0 * r_ * 2.0 / sres)
        for s0 in range(0, len(vi[0]), step):
            so = (vi[0][s0:s0 + step], vi[1][s0:s0 + step])
            if wn is None:
                sh[so] = K.sun_shadow(dmap, meta, P[so], FN[so], offset=off_c[so])
                continue
            w_ = wn[so]
            need = (w_ < 1.0) if ci_ == 0 else (w_ > 0.0)
            if not need.any():
                continue
            s_ = K.sun_shadow(dmap, meta, P[so][need], FN[so][need], offset=off_c[so][need])
            wt = (1.0 - w_[need]) if ci_ == 0 else w_[need]
            cur = sh[so]
            cur[need] += wt * s_
            sh[so] = cur
        del dmap, off_c
    del wn
    # Faces turned away from the sun are in their own shadow, faces at a grazing angle fade into it (with
    # smooth-normal shading, treating grazing faces as lit lights single triangles along every terminator of a
    # coarse mesh; the normal offset in sun_shadow handles the acne)
    fl_ = FN @ L32
    if trn is not None:                     # thin surfaces: lit from either side (the shading normal decides)
        fl_ = np.where(trn > 0, np.abs(fl_), fl_)
    t_ = np.clip((fl_ + 0.02) / 0.12, 0.0, 1.0)
    sh = sh * (t_ * t_ * (3 - 2 * t_))
    del fl_
    cam_h = max(sr_ * 1.2, 600.0)                           # cloud layer height: by the visible scene, not the bbox
    if clouds > 0:
        for s0 in range(0, len(vi[0]), step):
            so = (vi[0][s0:s0 + step], vi[1][s0:s0 + step])
            sh[so] *= K.cloud_shadow(P[so], eye, L, clouds, cloud_seed, cam_h)

    stage("sun and cloud shadows")
    # ── sky: an area light with shadows and one bounce, at the output resolution (every k-th sample)
    sub = (slice(None, None, k), slice(None, None, k))
    dmed = float(np.median(dist[surf])) if surf.any() else radius
    px_world = dmed * 2 * th / H * k
    Ps, Ns, vs = P[sub], N[sub], valid[sub]
    occ = S._ssao(Ps.astype(np.float32), Ns.astype(np.float32), vs, px_world, max(sr_ * 0.01, px_world * 3))
    occ = occ ** 0.6                                         # contact detail only: the dome carries the large scale
    sun = K.sun_light(L)
    sky_fn = lambda d: K.sky(d, L, sun=False) * (1.0 - 0.25 * float(np.clip(clouds, 0, 1)))  # noqa: E731
    alb_mean = alb[sub][vs].mean(0).astype(np.float64) if vs.any() else np.array([0.3, 0.3, 0.3])
    lit_frac = float(sh[sub][vs].mean()) if vs.any() else 0.5
    Es = np.zeros(vs.shape + (3,), np.float32)
    vis_s = np.ones(vs.shape, np.float32)
    if vs.any() and int(sky_samples) > 0:
        e_, v_ = K.sky_dome(T, Ps[vs], Ns[vs], sc_, sr_, L, sky_fn, alb_mean, k=int(sky_samples),
                            res=512, sun_frac=lit_frac, device=dev)
        Es[vs] = e_
        vis_s[vs] = v_
    elif vs.any():
        dd = K.dome_dirs(16)
        Es[vs] = ((sky_fn(dd) * dd[:, 1:2]).sum(0) / dd[:, 1].sum()).astype(np.float32)[None] \
            * (0.5 + 0.5 * Ns[vs][:, 1:2])
    del T
    _trim()
    Es = np.repeat(np.repeat(Es, k, 0), k, 1)[:H, :W]
    occ = np.repeat(np.repeat(occ, k, 0), k, 1)[:H, :W]
    vis_s = np.repeat(np.repeat(vis_s, k, 0), k, 1)[:H, :W]

    stage("sky light")
    # light from below: the ground, lit by the sun (the share of it not in shadow) and the sky
    dd = K.dome_dirs(16)
    sky_flat = (sky_fn(dd) * dd[:, 1:2]).sum(0) * (2.0 / 16)
    gcol = np.asarray(S.srgb_to_linear(np.asarray(ground_color, np.float64))) if ground else alb_mean
    bounce = gcol * (sun * max(float(L[1]), 0.0) * lit_frac + sky_flat)
    env = _env(L)
    Ept = _point_lights(lights, P, N, valid, eye, fwd, rgt, up, th, aspect, float(light_range)) \
        if lights is not None and lights.npoints else None
    lin_img = np.zeros((H, W, 3), np.float32)
    # shading per chunk of pixels: the PBR and haze terms make a dozen float64 (n, 3) temporaries, which over a whole
    # supersampled frame were the render's memory peak (several gigabytes)
    step = 1 << 19
    for s0 in range(0, len(vi[0]), step):
        so = (vi[0][s0:s0 + step], vi[1][s0:s0 + step])
        n_ = N[so].astype(np.float64)
        down = np.clip(0.5 - 0.5 * n_[:, 1:2], 0.0, 1.0)
        amb = Es[so].astype(np.float64) + bounce[None] * down * (0.35 + 0.65 * vis_s[so][:, None])
        lit = np.clip(n_ @ L, 0.0, 1.0) * sh[so]
        occ_s = occ[so] * pbr["ao"][so]
        Dv = rays(*so).astype(np.float64)
        if use_pbr:
            lin = S._shade_pbr(alb[so], n_, -Dv, L, sun, lit, amb, occ_s,
                               pbr["roughness"][so], pbr["metallic"][so], env=env,
                               spec_occ=occ_s * (0.15 + 0.85 * vis_s[so]))
        else:
            Hh = L[None] - Dv
            Hh /= np.linalg.norm(Hh, axis=1, keepdims=True)
            spec = np.clip((n_ * Hh).sum(1), 0, 1) ** 40 * 0.08
            lin = alb[so] * (sun * lit[:, None] + amb * occ_s[:, None]) + (spec * lit)[:, None] * sun
        # aerial perspective in metres: Haze 1 = light falls to 1/e over HAZE_METRES; the haze glows toward the sun
        # (forward scattering). It used to scale with the bounding box, which a sea quad to the horizon made 60 km wide:
        # the haze then started some 600 km out, and near and far ridges looked the same
        if trn is not None:
            # sunlight through a thin surface when the sun is behind it (FN faces the viewer): tinted by the
            # surface's colour twice (it passes through the pigment), strongest looking toward the sun (only through a
            # surface the sun is behind: lit from the front nothing comes through)
            tr_ = trn[so].astype(np.float64)
            back = np.clip(-(FN[so].astype(np.float64) @ L), 0.0, 1.0)
            fwd_s = np.clip(Dv @ L, 0.0, 1.0) ** 4
            a_ = alb[so].astype(np.float64)
            lin = lin + (a_ * np.minimum(a_ * 3.0, 1.0)) * sun[None] * (tr_ * sh[so] * back * (0.6 + 0.8 * fwd_s))[:, None]
            # and waxy: a small white sheen toward the sun (the sun's lobe only -- a smoother roughness would also
            # mirror the blue sky over whole meadows and grey them)
            hh_ = L[None] - Dv
            hh_ /= np.linalg.norm(hh_, axis=1, keepdims=True)
            sp_ = np.clip((n_ * hh_).sum(1), 0.0, 1.0) ** 16 * 0.25 * tr_ * sh[so] * np.clip(n_ @ L, 0.0, 1.0)
            lin = lin + sp_[:, None] * sun[None]
        if wat is not None:
            w_ = wat[so]
            if w_.any():
                lin[w_] = _water(lin[w_], P[so][w_], N[so][w_].astype(np.float64), Dv[w_], dist[so][w_], L, sun,
                                 sh[so][w_], clouds, cloud_seed, px_world / max(dmed, 1e-6),
                                 depth=None if wdep is None else wdep[so][w_])
        if Ept is not None:
            lin = lin + alb[so].astype(np.float64) * Ept[so].astype(np.float64) * occ[so][:, None]
        if emit is not None:
            fl_ = so[0].astype(np.int64) * W + so[1]
            j_ = np.searchsorted(emit[0], fl_)
            j_ = np.minimum(j_, len(emit[0]) - 1)
            hit_ = emit[0][j_] == fl_
            if hit_.any():
                lin[hit_] += emit[1][j_[hit_]].astype(np.float64)
        ds = dist[so].astype(np.float64)
        f = 1.0 - np.exp(-float(haze) * ds / HAZE_METRES)
        fogc = _haze_colour(Dv, L, sun)
        lin_img[so] = lin * (1 - f[:, None]) + fogc * f[:, None]
    if aux is not None:
        _guides(aux, dist, N, valid, fwd, rgt, up, k)
    sk_all = np.nonzero(~valid)
    for s0 in range(0, len(sk_all[0]), step):
        sk = (sk_all[0][s0:s0 + step], sk_all[1][s0:s0 + step])
        Dk = rays(*sk).astype(np.float64)
        lin_img[sk] = K.clouds(Dk, L, sky_radiance(Dk, L), clouds, cloud_seed)
    stage("shading and sky")
    if float(rain) > 0:
        _rain(lin_img, dist, valid, wet_img, float(rain), k, sky_flat)
        stage("rain")
    out = _develop(lin_img, exposure, k, grade)
    stage("tone and downsample")
    return out



def _rain(lin_img, dist, valid, wet, amount, k, sky):
    """
    Rain on the frame, in place (linear, the supersampled size). Reflections first: the bright pixels (lit windows,
    lamps, car lights: above 1.2) are carried down the frame row by row, fading over a few dozen pixels, and added
    where the ground is wet (wet: its wetness; a vertical streak below each light, the look of a wet street at night).
    Then the falling rain: thin slanted streaks, each at its own distance (1-40 m) and drawn only where the scene is
    further away, as bright as a share of the sky light; their number grows with amount.
    """
    H, W = lin_img.shape[:2]
    if wet is not None and wet.any():
        # row by row (no full-frame temporaries: this runs at the end of a render, when it is largest)
        decay = np.float32(np.exp(-1.0 / (40.0 * k)))
        acc = np.zeros((W, 3), np.float32)
        gain = np.float32(0.55 * min(amount * 2.0, 1.0))
        for y in range(H):
            row = lin_img[y]
            lum = row.mean(-1)
            hot = lum > 1.2
            if hot.any():
                b_ = np.zeros((W, 3), np.float32)
                b_[hot] = np.maximum(row[hot] * (1.0 - 1.2 / lum[hot])[:, None], 0.0)
                acc = np.maximum(acc * decay, b_)
            else:
                acc *= decay
            w_ = wet[y]
            if w_.any():
                row += acc * (w_ * gain)[:, None]
    rng = np.random.default_rng(1234)
    n = int(amount * W * H / (220.0 * k * k))
    if n <= 0:
        return
    x0 = rng.uniform(0, W, n)
    y0 = rng.uniform(-0.1 * H, H, n)
    depth = rng.uniform(1.0, 40.0, n)
    ln = (10.0 + 30.0 * rng.random(n)) * k * np.clip(8.0 / depth, 0.4, 2.5)
    a_ = (0.07 + 0.12 * rng.random(n)) * np.clip(6.0 / depth, 0.25, 1.0)
    m = 24
    t = np.linspace(0.0, 1.0, m)[None]
    ys = (y0[:, None] + ln[:, None] * t).ravel()
    xs = (x0[:, None] + 0.18 * ln[:, None] * t).ravel()
    ok = (ys >= 0) & (ys < H) & (xs >= 0) & (xs < W)
    yi, xi = ys[ok].astype(np.int64), xs[ok].astype(np.int64)
    dd = np.repeat(depth, m)[ok]
    aa = np.repeat(a_, m)[ok]
    scene = np.where(valid[yi, xi], dist[yi, xi], np.inf)
    vis = dd < scene
    layer = np.zeros(H * W, np.float32)
    np.add.at(layer, (yi * W + xi)[vis], aa[vis].astype(np.float32))
    col = np.asarray(sky, np.float64).reshape(-1)[:3] * 1.6 + 0.08
    lin_img += np.minimum(layer.reshape(H, W), 0.6)[..., None] * col.astype(np.float32)[None, None]


LAST_STAGES = []             # the last render's (stage, seconds), and ("device", name): shown in Preview Image's info


def render_outdoor(*args, **kwargs):
    """See _render_outdoor. Compute (auto with CUDA, cuda, torch_cpu) also moves the texture lookups to torch for the
    render."""
    import inspect
    ba = inspect.signature(_render_outdoor).bind(*args, **kwargs)
    ba.apply_defaults()
    S.set_texture_device(K.torch_device(ba.arguments["compute"]))
    try:
        return _render_outdoor(*args, **kwargs)
    finally:
        S.set_texture_device(None)


render_outdoor.__doc__ = _render_outdoor.__doc__

_CLASSES = ("vertex", "prim", "detail")


def _water(body, P, N, D, dist, L, sun, sh, clouds, cloud_seed, px_per_m, depth=None):
    """
    A water surface on its pixels: (n, 3) linear. The sky (with its clouds) mirrored by Fresnel's law (2 % head-on,
    all of it at a grazing angle) over ripples of 3 m and 0.8 m -- each fading out where it would be under a pixel,
    so far water is a calm mirror, not noise --, the sun's glint off them where the sun is not shadowed, and below it
    the surface's own shading (its colour: the water's body) for the light that is not reflected. depth: the water
    along each view ray (metres, inf = deep): where it is shallow the bed shows through (sand, lit by the sun and the
    sky, its red absorbed first), and a broken line of foam runs along the bank.
    """
    x, z = P[:, 0], P[:, 2]
    n = N / np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-12)
    fp = np.asarray(dist, np.float64) * px_per_m                # metres per pixel here
    for sc, amp, sd in ((3.0, 0.10, 1.0), (0.8, 0.06, 2.0)):
        fade = np.clip(1.5 - fp / (0.25 * sc), 0.0, 1.0)        # a ripple under about four pixels fades out
        if not fade.any():
            continue
        e = sc * 0.25
        h0 = _vnoise(x, z, sc, sd)
        gx = (_vnoise(x + e, z, sc, sd) - h0) / e
        gz = (_vnoise(x, z + e, sc, sd) - h0) / e
        n = n + np.stack([-gx, np.zeros_like(gx), -gz], 1) * (amp * sc * fade)[:, None]
    n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
    V = -D
    cv = np.clip((n * V).sum(1), 0.0, 1.0)
    R = D - 2.0 * (D * n).sum(1, keepdims=True) * n
    R[:, 1] = np.abs(R[:, 1])                                  # a ripple tilted past the horizon still sees the sky
    R /= np.linalg.norm(R, axis=1, keepdims=True)
    sky = K.clouds(R, L, K.sky(R, L, sun=False), clouds, cloud_seed)
    F = (0.02 + 0.98 * (1.0 - cv) ** 5)[:, None]
    hh = L[None] - D
    hh /= np.linalg.norm(hh, axis=1, keepdims=True)
    glint = np.clip((n * hh).sum(1), 0.0, 1.0) ** 300 * 6.0 * np.asarray(sh, np.float64) * (L[1] > 0)
    under = body * 0.6
    if depth is not None:
        dep = np.nan_to_num(np.asarray(depth, np.float64), nan=1e3, posinf=1e3)
        light = np.asarray(sun, np.float64)[None] * (max(float(L[1]), 0.0) * np.asarray(sh, np.float64))[:, None] \
            + K.sky(np.array([[0.0, 1.0, 0.0]]), L, sun=False)[0][None] * 1.6
        bed = np.array([0.36, 0.30, 0.20]) * light                         # wet sand under the water
        tr = np.exp(-dep[:, None] * np.array([0.9, 0.35, 0.25]))           # red goes first, then green
        see = np.exp(-dep / 0.9)[:, None]                                  # the bed shows to about a metre
        under = under * (1.0 - see) + bed * tr * see
        fo = (1.0 - np.clip(dep / 0.15, 0.0, 1.0)) ** 2 * np.clip(_vnoise(x, z, 0.6, 3.0) * 1.6 - 0.3, 0.0, 1.0)
        under = under + (0.75 * fo)[:, None] * light
        F = F * (1.0 - 0.7 * fo[:, None])
    return under * (1.0 - F) + sky * F + glint[:, None] * np.asarray(sun)[None] * F


def _vnoise(x, z, scale, seed=0.0):
    """Smooth value noise 0..1 of world x, z at the given scale (metres), float32."""
    x = np.asarray(x, np.float32) / np.float32(scale) + np.float32(seed * 17.3)
    z = np.asarray(z, np.float32) / np.float32(scale) + np.float32(seed * 5.1)
    xi, zi = np.floor(x), np.floor(z)
    fx, fz = x - xi, z - zi
    fx, fz = fx * fx * (3 - 2 * fx), fz * fz * (3 - 2 * fz)

    def h(a, b):
        v = np.sin(a * np.float32(127.1) + b * np.float32(311.7)) * np.float32(43758.5453)
        return v - np.floor(v)
    return (h(xi, zi) * (1 - fx) * (1 - fz) + h(xi + 1, zi) * fx * (1 - fz) + h(xi, zi + 1) * (1 - fx) * fz
            + h(xi + 1, zi + 1) * fx * fz).astype(np.float32)


def _blur_masked(v, mask, r):
    """(H, W) v averaged over a (2r+1)² box, twice (about a Gaussian), over the mask's pixels only."""
    def box(a):
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if k == ax else (0, 0) for k in range(2)]), axis=ax, dtype=np.float64)
            a = (np.take(c, range(2 * r + 1, c.shape[ax]), axis=ax)
                 - np.take(c, range(0, c.shape[ax] - 2 * r - 1), axis=ax)).astype(np.float32)
        return a
    w = mask.astype(np.float32)
    num, den = v.astype(np.float32) * w, w
    for _ in range(2):
        num, den = box(num), box(den)
    return np.where(den > 1e-6, num / np.maximum(den, 1e-6), v).astype(np.float32)


def _weather(P, N, alb, pbr, surf, snow_line, snow_amount, wetness, wm=None, ny_geo=None, dry=None, wet_out=None):
    """Snow and wet ground on the surface pixels, in place (albedo, roughness); wm: (H, W) 0..1 scales both;
    ny_geo: (H, W) the mesh normal's y before the normal maps, blurred to the scale of a slope, weighted 3:1 over
    the mapped normal's; dry: (H, W) bool, pixels that do not get wet (thin translucent surfaces: leaves, grass --
    snow still settles on them); wet_out: (H, W) float32 that gets each flat pixel's wetness (puddles 1)."""
    vi = np.nonzero(surf)
    step = 1 << 20
    for s0 in range(0, len(vi[0]), step):
        so = (vi[0][s0:s0 + step], vi[1][s0:s0 + step])
        p_, ny = P[so], N[so][:, 1]
        ny_w = ny                                 # wetness: the pixel's own normal (the blurred one would mix the
        if ny_geo is not None:                    # walls' and figures' into the ground beside them: a dry ring)
            ny = 0.75 * ny_geo[so] + 0.25 * ny
            ny_w = np.maximum(ny, ny_w)
        a_ = alb[so]
        r_ = pbr["roughness"][so]
        k_ = np.float32(1.0) if wm is None else wm[so]
        if snow_amount > 0:
            n1 = _vnoise(p_[:, 0], p_[:, 2], 60.0, 1.0)
            n2 = _vnoise(p_[:, 0], p_[:, 2], 9.0, 2.0)
            line = snow_line + 45.0 * (n1 - 0.5) + 8.0 * (n2 - 0.5)
            up_ = np.clip((ny - 0.45) / 0.3, 0, 1)
            sw = np.clip((p_[:, 1] - line) / 25.0, 0, 1) * up_ * up_ * (3 - 2 * up_) * np.float32(min(snow_amount, 1.0)) * k_
            snow = np.float32(0.82) * np.array([0.96, 0.98, 1.0], np.float32) * (0.92 + 0.08 * n2[:, None])
            a_ = a_ * (1 - sw[:, None]) + snow * sw[:, None]
            r_ = r_ * (1 - sw) + np.float32(0.55) * sw
        if wetness > 0:
            w_ = np.float32(min(wetness, 1.0)) * np.clip((ny_w - 0.6) / 0.3, 0, 1) * k_
            if dry is not None:
                w_ = w_ * (~dry[so])
            a_ = a_ * (1 - 0.45 * w_[:, None])
            r_ = r_ * (1 - 0.7 * w_)
            pud = np.clip((_vnoise(p_[:, 0], p_[:, 2], 3.0, 4.0) - 0.62) / 0.06, 0, 1) * np.clip((ny_w - 0.985) / 0.01, 0, 1)
            pud = pud * np.float32(min(wetness, 1.0)) * k_
            if dry is not None:
                pud = pud * (~dry[so])
            a_ = a_ * (1 - 0.5 * pud[:, None])
            r_ = r_ * (1 - pud) + np.float32(0.02) * pud
            if wet_out is not None:                  # (the flat wet surfaces mirror: a sloping one smears)
                wet_out[so] = np.maximum(w_ * (ny_w > 0.95), pud)
        alb[so] = a_
        pbr["roughness"][so] = r_


def _any_in_view(geo, soup, prims, cam):
    """Whether any triangle of the given prims (bool per prim) can be on screen: its projected box overlaps the
    frame, or it reaches behind the eye (a sea quad round the camera)."""
    tri = soup[0][prims[soup[1]]]
    if not len(tri):
        return False
    from . import render as R
    from .core import POINT as _PT
    used = np.unique(tri)
    sx, sy, z = R.project(cam, np.asarray(geo.get(_PT, "P"), np.float64)[used])
    at = np.searchsorted(used, tri)
    sx, sy, z = sx[at], sy[at], z[at]
    W, H = cam["xres"], cam["yres"]
    front = (z > 0).all(1)
    on = (sx.max(1) >= 0) & (sx.min(1) <= W) & (sy.max(1) >= 0) & (sy.min(1) <= H)
    return bool(((front & on) | ((z > 0).any(1) & ~front)).any())


def _water_prims(geo, wpat, mattr):
    """bool per prim: the faces whose material the textures' water line names (wildcards), or None."""
    if not wpat or geo is None or geo.nprims == 0:
        return None
    import fnmatch as _fn
    from .core import PRIM as _PRW
    ma_ = geo.get(_PRW, mattr)
    if ma_ is None:
        return None
    nm_, pm_ = np.unique(np.asarray(ma_).reshape(geo.nprims, -1)[:, 0].astype(str), return_inverse=True)
    ok_ = np.array([any(_fn.fnmatchcase(n_, p_) for p_ in wpat) for n_ in nm_], bool)
    return ok_[pm_] if ok_.any() else None


def _cutout_depth(depth, meta, geo, soup, atest, dev=None):
    """The sun's depth map (skylight.depth_map: orthographic along -d, row 0 at the bottom, depth = radius - (p - c).d)
    with the cut-out faces of soup drawn in through their alpha test: the rasterizer, from an orthographic camera
    that sees exactly the map's square (pixel centres on the map's texel centres), set back so nothing in the sphere
    is behind it."""
    from . import render as R
    if not len(soup[0]):
        return depth
    res, rad = int(meta["res"]), float(meta["radius"])
    d = np.asarray(meta["d"], np.float64)
    rr, uu = np.asarray(meta["r"], np.float64), np.asarray(meta["u"], np.float64)
    tx = 2.0 * rad / res                                       # a texel, in world units
    # only the texels the cards cover: the camera frames that rectangle of the map (its frame buffers are its size,
    # not the whole 4096² map's)
    from .core import POINT as _PT
    Q = np.asarray(geo.get(_PT, "P"), np.float64)[np.unique(soup[0])] - np.asarray(meta["c"], np.float64)
    px, py = Q @ rr / tx + res * 0.5, Q @ uu / tx + res * 0.5
    del Q
    x0, x1 = max(int(np.floor(px.min())) - 1, 0), min(int(np.ceil(px.max())) + 1, res)
    y0, y1 = max(int(np.floor(py.min())) - 1, 0), min(int(np.ceil(py.max())) + 1, res)
    if x1 <= x0 or y1 <= y0:
        return depth
    w_ = x1 - x0
    back = 4.0 * rad
    out = None
    band = max(1, (1 << 21) // w_)                             # in bands of rows: a few MB of frame buffers each
    for b0 in range(y0, y1, band):
        h_ = min(band, y1 - b0)
        ctr = (np.asarray(meta["c"], np.float64) + rr * ((x0 + 0.5 * w_ - 0.5 * res) * tx)
               + uu * ((b0 + 0.5 * h_ - 0.5 * res) * tx))
        cam = {"projection": "orthographic", "eye": ctr + d * (rad + back), "right": rr, "up": uu, "forward": -d,
               "fov": 45.0, "ortho_size": h_ * tx, "xres": w_, "yres": h_, "near": 1e-6, "far": 0.0}
        r_ = R.rasterize(geo, cam, max_pairs=S.raster_pairs(dev), soup=soup, alpha=atest, device=dev)
        on = r_["hit"] >= 0
        if on.any():
            if out is None:
                out = np.array(depth, np.float32, copy=True)  # (a cached map is read-only)
            sub = out[b0:b0 + h_, x0:x1]
            sub[on] = np.minimum(sub[on], r_["z"][on].astype(np.float32) - np.float32(back))
        del r_, on
    _trim()
    return depth if out is None else out


def _point_lights(lights, P, N, valid, eye, fwd, rgt, up, th, aspect, rng):
    """Unshadowed point lights (P, Cd, intensity) -> (H, W, 3) irradiance on the surface pixels; each light only
    touches the pixels its range can reach on screen."""
    from .core import POINT as _P
    H, W = valid.shape
    lp = np.asarray(lights.get(_P, "P"), np.float64).reshape(-1, 3)
    cd = lights.get(_P, "Cd")
    cd = np.ones((len(lp), 3)) * (1.0, 0.75, 0.45) if cd is None else np.asarray(cd, np.float64).reshape(len(lp), -1)[:, :3]
    it = lights.get(_P, "intensity")
    it = np.full(len(lp), 10.0) if it is None else np.asarray(it, np.float64).reshape(-1)
    E = np.zeros((H, W, 3), np.float16)
    corners = np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], np.float64) * rng
    r2 = rng * rng
    for k in range(len(lp)):
        c = lp[k] + corners - eye
        zc = c @ fwd
        if (zc <= 0).all():
            continue
        zc = np.maximum(zc, 1e-3)
        sx = (c @ rgt) / (zc * th * aspect)
        sy = (c @ up) / (zc * th)
        if (zc > 1e-3).all():
            j0, j1 = int(np.floor((sx.min() + 1) / 2 * W)), int(np.ceil((sx.max() + 1) / 2 * W))
            i0, i1 = int(np.floor((sy.min() + 1) / 2 * H)), int(np.ceil((sy.max() + 1) / 2 * H))
        else:                                                  # the camera inside the light's box: everything
            j0, j1, i0, i1 = 0, W, 0, H
        j0, j1, i0, i1 = max(j0, 0), min(j1, W), max(i0, 0), min(i1, H)
        if j0 >= j1 or i0 >= i1:
            continue
        for r0 in range(i0, i1, 128):                          # row blocks: a near lamp covers the whole frame
            sl = (slice(r0, min(r0 + 128, i1)), slice(j0, j1))
            d = lp[k].astype(np.float32) - P[sl]
            d2 = (d * d).sum(-1)
            m = valid[sl] & (d2 < r2)
            if not m.any():
                continue
            dl = d[m] / np.sqrt(np.maximum(d2[m], 1e-6))[:, None]
            cos = np.clip((N[sl][m] * dl).sum(-1), 0, 1)
            fall = (1 - d2[m] / r2) ** 2
            e = (it[k] * cos * fall / (d2[m] + 1.0))[:, None] * cd[k][None].astype(np.float32)
            blk = E[sl].astype(np.float32)
            blk[m] += e.astype(np.float32)
            E[sl] = blk.astype(np.float16)
            del d, d2, m, dl, cos, fall, e, blk
    return E


def _guides(aux, dist, N, valid, fwd, rgt, up, k):
    """The depth and normal guide passes of a frame (see render_outdoor's aux), at the output resolution: block means
    of the supersampled frame, computed without a full-size copy of the normals (this runs at the render's peak)."""
    H, W = (dist.shape[0] // k) * k, (dist.shape[1] // k) * k

    def down(a):
        return a[:H, :W].reshape(H // k, k, W // k, k, *a.shape[2:]).mean((1, 3))
    vv = valid & np.isfinite(dist)
    if vv.any():
        # the percentiles from a sample (a full copy of the distances, sorted, would be the render's peak)
        dv = dist[::k, ::k][vv[::k, ::k]]
        near = max(float(np.percentile(dv, 5.0)), 1e-3)
        far = max(float(np.percentile(dv, 99.5)), near * 1.001)
        del dv
        # inverse depth between the 5th and 99.5th percentile, square-rooted: a landscape's far ridges keep some
        # grey instead of all falling to black behind a near foreground (in place, row blocks of float32)
        inv = np.zeros(dist.shape, np.float32)
        a_, b_ = np.float32(1.0 / far), np.float32(1.0 / (1.0 / near - 1.0 / far))
        for r0 in range(0, dist.shape[0], 256):
            dd = dist[r0:r0 + 256]
            m_ = vv[r0:r0 + 256]
            with np.errstate(divide="ignore"):
                t_ = (np.float32(1.0) / np.maximum(dd, np.float32(1e-6)) - a_) * b_
            inv[r0:r0 + 256] = np.where(m_, np.sqrt(np.clip(t_, 0.0, 1.0)), 0.0)
        d_ = down(inv).astype(np.float32)
        del inv
    else:
        d_ = np.zeros((H // k, W // k), np.float32)
    aux["depth"] = np.ascontiguousarray(np.repeat(d_[..., None], 3, -1)[::-1], np.float32)
    nb = down(N).astype(np.float32)
    vb = down(valid).astype(np.float32)
    nc = np.stack([nb @ np.asarray(ax, np.float32) for ax in (rgt, up, -np.asarray(fwd))], -1)
    nc = nc / np.maximum(np.linalg.norm(nc, axis=-1, keepdims=True), 1e-6) * 0.5 + 0.5
    nc[vb < 0.5] = (0.5, 0.5, 1.0)
    aux["normal"] = np.ascontiguousarray(np.clip(nc, 0, 1)[::-1], np.float32)


def _haze_colour(Dv, L, sun):
    """In-scattered light of the haze along view rays Dv (n, 3): the horizon sky, plus a forward-scattering glow
    around the sun (a Henyey-Greenstein-like lobe) and a little sunlight from every direction."""
    base = sky_radiance(_flat(Dv), L, sun=False)
    mu = np.clip(Dv @ L, -1.0, 1.0)[:, None]
    g = 0.76
    hg = (1 - g * g) / (4 * np.pi * np.power(1 + g * g - 2 * g * mu, 1.5))      # 1/(4 pi) .. ~7.7 at mu = 1
    return base * 0.9 + np.asarray(sun)[None] * (0.015 + 0.03 * hg)


GRADES = ("none", "natural")
_LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)


def _foliage(lin, amt=2.0):
    """Linear: green-dominant colours turned a little toward yellow and desaturated (sunlit leaves and grass are an
    olive green, not the saturated green an albedo times a blue-ish sky light gives). Grey, red, blue: unchanged."""
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    gm = np.clip((g - np.maximum(r, b)) / np.maximum(g, np.float32(1e-4)), 0.0, 1.0)
    out = lin.copy()
    out[..., 0] += np.float32(0.35 * amt) * gm * (g - r)
    lum = (lin @ _LUMA)[..., None]
    return lum + (out - lum) * (1.0 - np.float32(0.25 * amt) * gm)[..., None]


def _finish_grade(img):
    """Display-referred 0..1: lift the darks (black stays black), warm highlights / cool shadows, a touch of
    contrast, a little less saturation."""
    img = img + np.float32(0.15) * (1.0 - img) ** 3 * img / (img + np.float32(0.08))
    lum = (img @ _LUMA)[..., None]
    img = img + (lum - 0.5) * np.array([0.04, 0.01, -0.05], np.float32)
    return K.grade(img, contrast=1.05, saturation=0.95).astype(np.float32)


def _develop(lin, exposure, k, grade="none"):
    """Linear HDR frame -> display: bloom, vignette, exposure, AgX tone curve, (grade), supersample down.
    grade "natural": _foliage before the tone curve, _finish_grade after it."""
    lin = K.bloom(lin * np.float32(exposure * 0.8))
    lin = K.vignette(lin)
    img = np.empty_like(lin)
    nat = str(grade) == "natural"
    rows = max(1, (1 << 20) // max(lin.shape[1], 1))
    for r0 in range(0, lin.shape[0], rows):
        c_ = lin[r0:r0 + rows]
        img[r0:r0 + rows] = _finish_grade(K.agx(_foliage(c_))) if nat else K.agx(c_)
    return S._finish(img, k)


def _flat(D):
    """View rays flattened toward the horizon: the colour of the haze a ray runs into."""
    F = np.asarray(D, np.float64).copy()
    F[:, 1] = np.clip(F[:, 1], -0.02, 0.06)
    return F / np.linalg.norm(F, axis=1, keepdims=True)
