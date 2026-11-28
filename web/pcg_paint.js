// comfyui_pcg/web/pcg_paint.js
//
// The Paint dialog of COP Paint (PCG). The node keeps its strokes as JSON in the `strokes` widget (the backend,
// geo/cop/paint.py, rasterises them when the graph runs); this dialog is a canvas to draw those strokes on.
//
// What it writes is exactly the backend's stroke format:
//   {"layer", "color": [r, g, b] or [v], "radius" (share of the image width), "hardness", "opacity", "mode",
//    "points": [[u, v, pressure], ...]}       u, v in 0-1, **v up** (COP's convention)
// The canvas has y down, so v = 1 - y / height -- the one conversion that must be right (a flipped mask is the
// classic bug: it looks plausible and is wrong). canvasToUV / uvToCanvas are exported and tested both ways.
//
// Background: the preview of the COP wired into the node (pcg_cop_preview.js's rendered canvas, already flipped
// to picture orientation), else the node's own last preview, else a checker -- strokes are drawn over it as
// previews only; nothing here touches pixels the backend computes.
//
// Pointer events with pressure (pen tablets give it; a mouse is 0.5 while down, mapped to 1). OK writes the
// widget and marks the graph changed; Cancel / Escape leaves the node as it was. Undo (Ctrl+Z / the button)
// and Clear work on the dialog's copy.

import { app } from "../../scripts/app.js";

const NODE_TYPE = "PCG_COPPaint";
export const MODES = ["over", "add", "subtract", "multiply", "max", "min", "erase"];

export function canvasToUV(x, y, w, h) {
  return [x / w, 1 - y / h];
}

export function uvToCanvas(u, v, w, h) {
  return [u * w, (1 - v) * h];
}

export function parseStrokes(text) {
  if (!text || !String(text).trim()) return [];
  try {
    const d = JSON.parse(text);
    if (Array.isArray(d)) return d;
    if (d && Array.isArray(d.strokes)) return d.strokes;
  } catch (e) { /* fall through: keep nothing rather than throw in the UI */ }
  return [];
}

export function hexToRGB(hex) {
  const m = /^#?([0-9a-f]{6})$/i.exec(String(hex || ""));
  if (!m) return [1, 1, 1];
  const n = parseInt(m[1], 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255].map((v) => Math.round(v * 1000) / 1000);
}

// Round to 4 decimals: a long stroke of float noise would bloat the workflow JSON for nothing
const r4 = (v) => Math.round(v * 10000) / 10000;

export function makeStroke(brush, pts) {
  const color = brush.channels === 1 ? [brush.value] : hexToRGB(brush.color);
  return {
    layer: brush.layer, color, radius: r4(brush.radius), hardness: r4(brush.hardness),
    opacity: r4(brush.opacity), mode: brush.mode,
    points: pts.map((p) => [r4(p[0]), r4(p[1]), r4(p[2] ?? 1)]),
  };
}

function strokesWidget(node) {
  return (node.widgets || []).find((w) => w.name === "strokes");
}

function widgetVal(node, name, dflt) {
  const w = (node.widgets || []).find((x) => x.name === name);
  return w ? w.value : dflt;
}

function backgroundCanvas(node) {
  const inp = (node.inputs || []).find((i) => i.name === "cop");
  const g = node.graph || app.graph;
  if (inp && inp.link != null && g) {
    const l = g.links?.[inp.link] ?? g.links?.get?.(inp.link);
    const src = l && g.getNodeById?.(l.origin_id);
    if (src?.__pcgCop?.cache) return src.__pcgCop.cache;
  }
  return node.__pcgCop?.cache || null;
}

function drawStroke(ctx, s, W, H) {
  if (!ctx || !s.points?.length) return;
  const c = s.color.length === 1 ? [s.color[0], s.color[0], s.color[0]] : s.color;
  const rgb = `rgb(${c.map((v) => Math.round(Math.max(0, Math.min(1, v)) * 255)).join(",")})`;
  ctx.save();
  ctx.globalAlpha = Math.max(0.05, Math.min(1, s.opacity));
  ctx.fillStyle = s.mode === "erase" ? "rgba(0,0,0,1)" : rgb;
  for (const [u, v, p] of s.points) {
    const [x, y] = uvToCanvas(u, v, W, H);
    ctx.beginPath();
    ctx.arc(x, y, Math.max(0.5, s.radius * W * (p ?? 1)), 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.restore();
}

export function openPaintDialog(node) {
  const sw = strokesWidget(node);
  if (!sw) return null;
  const xres = Number(widgetVal(node, "resolution_x", 512)) || 512;
  const yres = Number(widgetVal(node, "resolution_y", 512)) || 512;
  const W = Math.min(720, Math.max(200, xres));
  const H = Math.max(50, Math.round(W * yres / xres));
  const strokes = parseStrokes(sw.value).slice();
  const brush = { layer: String(widgetVal(node, "default_layer", "C") || "C"), color: "#ffffff", value: 1,
                  channels: 3, radius: 0.03, hardness: 0.5, opacity: 1, mode: "over" };

  const ov = document.createElement("div");
  ov.className = "pcg-paint";
  ov.style.cssText = "position:fixed;inset:0;background:rgba(0,0,0,.6);z-index:10000;display:flex;" +
    "align-items:center;justify-content:center;font:12px sans-serif;color:#ddd";
  const box = document.createElement("div");
  box.style.cssText = "background:#2b2b2b;padding:10px;border-radius:6px;display:flex;flex-direction:column;gap:6px";
  ov.appendChild(box);
  const bar = document.createElement("div");
  bar.style.cssText = "display:flex;gap:8px;flex-wrap:wrap;align-items:center";
  box.appendChild(bar);
  const ctl = (label, el) => {
    const l = document.createElement("label");
    l.textContent = label + " ";
    l.appendChild(el);
    bar.appendChild(l);
    return el;
  };
  const inp = (type, val, attrs = {}) => {
    const e = document.createElement("input");
    e.type = type;
    e.value = String(val);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    return e;
  };
  const eLayer = ctl("Layer", inp("text", brush.layer, { size: 6, name: "layer" }));
  const eCh = ctl("Paint", document.createElement("select"));
  eCh.name = "channels";
  for (const [v, t] of [["3", "colour"], ["1", "value"]]) {
    const o = document.createElement("option"); o.value = v; o.textContent = t; eCh.appendChild(o);
  }
  const eColor = ctl("Colour", inp("color", brush.color, { name: "color" }));
  const eValue = ctl("Value", inp("number", brush.value, { step: "0.05", name: "value", style: "width:4em" }));
  const eRad = ctl("Radius", inp("range", brush.radius, { min: "0.002", max: "0.25", step: "0.001", name: "radius" }));
  const eHard = ctl("Hardness", inp("range", brush.hardness, { min: "0", max: "1", step: "0.05", name: "hardness" }));
  const eOp = ctl("Opacity", inp("range", brush.opacity, { min: "0", max: "1", step: "0.05", name: "opacity" }));
  const eMode = ctl("Mode", document.createElement("select"));
  eMode.name = "mode";
  for (const m of MODES) { const o = document.createElement("option"); o.value = m; o.textContent = m; eMode.appendChild(o); }
  const sync = () => {
    brush.layer = eLayer.value.trim() || "C";
    brush.channels = Number(eCh.value) || 3;
    brush.color = eColor.value;
    brush.value = Number(eValue.value);
    brush.radius = Number(eRad.value);
    brush.hardness = Number(eHard.value);
    brush.opacity = Number(eOp.value);
    brush.mode = eMode.value;
  };
  for (const e of [eLayer, eCh, eColor, eValue, eRad, eHard, eOp, eMode]) e.addEventListener("change", sync);
  for (const e of [eRad, eHard, eOp]) e.addEventListener("input", sync);

  const cv = document.createElement("canvas");
  cv.width = W; cv.height = H;
  cv.style.cssText = `width:${W}px;height:${H}px;cursor:crosshair;touch-action:none;background:#555`;
  box.appendChild(cv);
  const ctx = cv.getContext ? cv.getContext("2d") : null;
  const bg = backgroundCanvas(node);

  const redraw = () => {
    if (!ctx) return;
    ctx.clearRect(0, 0, W, H);
    if (bg) ctx.drawImage(bg, 0, 0, W, H);
    else {
      for (let y = 0; y < H; y += 16) for (let x = 0; x < W; x += 16) {
        ctx.fillStyle = ((x + y) / 16) % 2 ? "#4a4a4a" : "#5a5a5a";
        ctx.fillRect(x, y, 16, 16);
      }
    }
    for (const s of strokes) drawStroke(ctx, s, W, H);
  };

  let cur = null;
  const pt = (ev) => {
    const r = cv.getBoundingClientRect();
    const x = (ev.clientX - r.left) * (W / (r.width || W));
    const y = (ev.clientY - r.top) * (H / (r.height || H));
    const [u, v] = canvasToUV(x, y, W, H);
    // a mouse reports 0.5 while a button is down: that means "no pressure", not half
    const p = ev.pointerType === "pen" && ev.pressure > 0 ? ev.pressure : 1;
    return [Math.max(0, Math.min(1, u)), Math.max(0, Math.min(1, v)), p];
  };
  cv.addEventListener("pointerdown", (ev) => {
    sync();
    cur = [pt(ev)];
    cv.setPointerCapture?.(ev.pointerId);
    ev.preventDefault?.();
  });
  cv.addEventListener("pointermove", (ev) => {
    if (!cur) return;
    cur.push(pt(ev));
    if (ctx) drawStroke(ctx, makeStroke(brush, cur.slice(-2)), W, H);
  });
  const end = () => {
    if (!cur) return;
    strokes.push(makeStroke(brush, cur));
    cur = null;
    redraw();
  };
  cv.addEventListener("pointerup", end);
  cv.addEventListener("pointercancel", end);

  const btns = document.createElement("div");
  btns.style.cssText = "display:flex;gap:6px;justify-content:flex-end";
  box.appendChild(btns);
  const btn = (t, f) => {
    const b = document.createElement("button");
    b.textContent = t;
    b.addEventListener("click", f);
    btns.appendChild(b);
    return b;
  };
  const close = () => { document.removeEventListener("keydown", onKey, true); ov.remove(); };
  const undo = () => { strokes.pop(); redraw(); };
  btn("Undo", undo);
  btn("Clear", () => { strokes.length = 0; redraw(); });
  btn("Cancel", close);
  btn("OK", () => {
    const txt = JSON.stringify(strokes);
    sw.value = txt;
    sw.callback?.(txt);
    node.setDirtyCanvas?.(true, true);
    (node.graph || app.graph)?.change?.();
    close();
  });
  function onKey(ev) {
    if (ev.key === "Escape") { ev.stopPropagation(); close(); }
    else if ((ev.ctrlKey || ev.metaKey) && (ev.key === "z" || ev.key === "Z")) { ev.stopPropagation(); ev.preventDefault?.(); undo(); }
  }
  document.addEventListener("keydown", onKey, true);
  document.body.appendChild(ov);
  redraw();
  return { overlay: ov, canvas: cv, strokes, brush, close };
}

app.registerExtension({
  name: "pcg.paint",
  async beforeRegisterNodeDef(nodeType, nodeData) {
    if (nodeData?.name !== NODE_TYPE) return;
    const onCreated = nodeType.prototype.onNodeCreated;
    nodeType.prototype.onNodeCreated = function () {
      const r = onCreated?.apply(this, arguments);
      const node = this;
      const b = this.addWidget?.("button", "pcg_paint", null, () => openPaintDialog(node), { serialize: false });
      if (b) { b.label = "🖌 Paint…"; b.serialize = false; }
      return r;
    };
    const menu = nodeType.prototype.getExtraMenuOptions;
    nodeType.prototype.getExtraMenuOptions = function (canvas, options) {
      options.unshift({ content: "PCG: Paint…", callback: () => openPaintDialog(this) }, null);
      return menu?.apply(this, arguments);
    };
  },
});
