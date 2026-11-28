// Frontend tests for COP Paint's dialog (web/pcg_paint.js). jsdom + stubbed app; the module really runs.
//
// What matters: the strokes it writes are the backend's format, with v up (a stroke drawn at the top of the canvas
// is at the top of the picture -- checked end to end by rasterising the dialog's JSON with geo/cop/paint.py and
// reading the IMAGE back), OK writes the widget and Cancel / Escape does not, Undo / Clear, pen pressure.
import { JSDOM, VirtualConsole } from "jsdom";
import fs from "fs";
import os from "os";
import path from "path";
import { spawnSync } from "child_process";
import { fileURLToPath } from "url";

const _HERE = path.dirname(fileURLToPath(import.meta.url));
function pkgRoot() {
  let d = _HERE;
  for (let i = 0; i < 4; i++) {
    if (fs.existsSync(path.join(d, "comfyui_pcg"))) return d;
    d = path.dirname(d);
  }
  return "/tmp/pcgpkg";
}
const PKG = pkgRoot();
const ROOT = fs.mkdtempSync(path.join(os.tmpdir(), "jstest_"));
process.on("exit", () => fs.rmSync(ROOT, { recursive: true, force: true }));
const EXT = path.join(ROOT, "extensions", "comfyui_pcg");
fs.mkdirSync(path.join(ROOT, "scripts"), { recursive: true });
fs.mkdirSync(EXT, { recursive: true });
fs.writeFileSync(path.join(ROOT, "scripts", "app.js"), "export const app = globalThis.__app;\n");
fs.copyFileSync(path.join(PKG, "comfyui_pcg", "web", "pcg_paint.js"), path.join(EXT, "pcg_paint.js"));

// jsdom has no 2D canvas (the dialog draws nothing then, by design); its "not implemented" notices are dropped
const vc = new VirtualConsole();
vc.on("error", (e) => console.error(e));
const dom = new JSDOM("<!doctype html><html><body></body></html>", { url: "http://localhost/", pretendToBeVisual: true,
                                                                      virtualConsole: vc });
for (const k of ["window", "document", "HTMLElement", "Node", "KeyboardEvent", "Event", "MouseEvent"]) {
  Object.defineProperty(globalThis, k, { value: k === "window" ? dom.window : dom.window[k], writable: true,
                                         configurable: true });
}

const OK = [];
function check(name, cond, extra = "") {
  OK.push(!!cond);
  console.log((cond ? "  PASS  " : "  FAIL  ") + name + (extra === "" ? "" : "   " + extra));
}

let changed = 0;
globalThis.__app = { exts: [], graph: { change() { changed++; }, links: {}, getNodeById() { return null; } },
                     registerExtension(e) { this.exts.push(e); } };
const mod = await import(path.join(EXT, "pcg_paint.js"));
const ext = globalThis.__app.exts[0];
check("pcg.paint extension registered", ext && ext.name === "pcg.paint");

// ── node type: the button is added to COP Paint only ─────────────────
function mkType() {
  function T() {}
  T.prototype.addWidget = function (type, name, value, cb, opts) {
    const w = { type, name, value, callback: cb, options: opts };
    this.widgets.push(w);
    return w;
  };
  return T;
}
const TP = mkType();
await ext.beforeRegisterNodeDef(TP, { name: "PCG_COPPaint" });
const TO = mkType();
await ext.beforeRegisterNodeDef(TO, { name: "PCG_COPBlur" });
const mkNode = (T, strokes = "[]") => {
  const n = new T();
  n.widgets = [{ name: "strokes", value: strokes, calls: 0, callback() { this.calls++; } },
               { name: "default_layer", value: "mask" }, { name: "resolution_x", value: 400 },
               { name: "resolution_y", value: 200 }];
  n.inputs = [{ name: "cop", link: null }];
  n.setDirtyCanvas = () => {};
  return n;
};
const node = mkNode(TP);
node.onNodeCreated();
const btn = node.widgets.find((w) => w.name === "pcg_paint");
check("COP Paint gets a Paint button, not serialised", btn && btn.serialize === false && /Paint/.test(btn.label));
const other = mkNode(TO);
check("  other nodes do not", !other.onNodeCreated);

console.log("── uv convention");
check("canvas top-left -> u 0, v 1 (v up)", JSON.stringify(mod.canvasToUV(0, 0, 400, 200)) === "[0,1]");
check("canvas bottom-right -> u 1, v 0", JSON.stringify(mod.canvasToUV(400, 200, 400, 200)) === "[1,0]");
const [x_, y_] = mod.uvToCanvas(...mod.canvasToUV(123, 45, 400, 200), 400, 200);
check("uvToCanvas inverts canvasToUV", Math.abs(x_ - 123) < 1e-9 && Math.abs(y_ - 45) < 1e-9);
check("hexToRGB", JSON.stringify(mod.hexToRGB("#ff8000")) === "[1,0.502,0]", JSON.stringify(mod.hexToRGB("#ff8000")));
check("parseStrokes: bad JSON is no strokes, not an exception", mod.parseStrokes("{oops").length === 0
      && mod.parseStrokes('{"strokes":[{"a":1}]}').length === 1);

console.log("── drawing");
const pe = (type, x, y, extra = {}) => {
  const e = new dom.window.MouseEvent(type, { clientX: x, clientY: y, bubbles: true });
  Object.assign(e, { pointerId: 1, pointerType: "mouse", pressure: 0.5 }, extra);
  for (const [k, v] of Object.entries(extra)) Object.defineProperty(e, k, { value: v });
  return e;
};
let d = btn.callback();
check("the dialog opens (an overlay in the page)", d && document.querySelector(".pcg-paint") === d.overlay);
d.canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: d.canvas.width, height: d.canvas.height });
const CW = d.canvas.width, CH = d.canvas.height;
check("  the canvas has the image's aspect (400 x 200)", Math.abs(CW / CH - 2) < 0.02, `${CW}x${CH}`);
const sel = (n) => d.overlay.querySelector(`[name=${n}]`);
sel("channels").value = "1"; sel("channels").dispatchEvent(new Event("change"));
sel("value").value = "1"; sel("value").dispatchEvent(new Event("change"));
sel("radius").value = "0.05"; sel("radius").dispatchEvent(new Event("change"));
sel("hardness").value = "1"; sel("hardness").dispatchEvent(new Event("change"));
// a stroke along the top-left quarter: canvas (0.1W, 0.2H) -> (0.4W, 0.2H)
d.canvas.dispatchEvent(pe("pointerdown", 0.1 * CW, 0.2 * CH));
d.canvas.dispatchEvent(pe("pointermove", 0.25 * CW, 0.2 * CH));
d.canvas.dispatchEvent(pe("pointermove", 0.4 * CW, 0.2 * CH));
d.canvas.dispatchEvent(pe("pointerup", 0.4 * CW, 0.2 * CH));
check("one stroke recorded", d.strokes.length === 1);
const s0 = d.strokes[0];
check("  on the default layer, value paint, the brush's radius / hardness / mode", s0.layer === "mask"
      && JSON.stringify(s0.color) === "[1]" && s0.radius === 0.05 && s0.hardness === 1 && s0.mode === "over",
      JSON.stringify({ ...s0, points: s0.points.length }));
check("  points in uv, v up: first (0.1, 0.8), last (0.4, 0.8); a mouse is pressure 1",
      JSON.stringify(s0.points[0]) === "[0.1,0.8,1]" && JSON.stringify(s0.points[2]) === "[0.4,0.8,1]",
      JSON.stringify(s0.points));
// a pen stroke with pressure
d.canvas.dispatchEvent(pe("pointerdown", 0.5 * CW, 0.5 * CH, { pointerType: "pen", pressure: 0.3 }));
d.canvas.dispatchEvent(pe("pointerup", 0.5 * CW, 0.5 * CH, { pointerType: "pen", pressure: 0.3 }));
check("a pen's pressure is kept per point", d.strokes.length === 2 && d.strokes[1].points[0][2] === 0.3,
      JSON.stringify(d.strokes[1]?.points));
document.dispatchEvent(new KeyboardEvent("keydown", { key: "z", ctrlKey: true }));
check("Ctrl+Z undoes the last stroke", d.strokes.length === 1);
document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
check("Escape closes without writing the widget", !document.querySelector(".pcg-paint")
      && node.widgets[0].value === "[]" && node.widgets[0].calls === 0);

d = btn.callback();
d.canvas.getBoundingClientRect = () => ({ left: 0, top: 0, width: d.canvas.width, height: d.canvas.height });
const sel2 = (n) => d.overlay.querySelector(`[name=${n}]`);
sel2("channels").value = "1"; sel2("channels").dispatchEvent(new Event("change"));
sel2("radius").value = "0.05"; sel2("radius").dispatchEvent(new Event("change"));
sel2("hardness").value = "1"; sel2("hardness").dispatchEvent(new Event("change"));
for (const [t, x] of [["pointerdown", 0.1], ["pointermove", 0.4], ["pointerup", 0.4]])
  d.canvas.dispatchEvent(pe(t, x * CW, 0.2 * CH));
const okb = [...d.overlay.querySelectorAll("button")].find((b) => b.textContent === "OK");
okb.click();
const written = node.widgets[0].value;
check("OK writes the strokes JSON into the widget, calls its callback, marks the graph changed",
      mod.parseStrokes(written).length === 1 && node.widgets[0].calls === 1 && changed === 1 &&
      !document.querySelector(".pcg-paint"), written.slice(0, 80));
d = btn.callback();
check("reopening starts from the node's strokes", d.strokes.length === 1);
[...d.overlay.querySelectorAll("button")].find((b) => b.textContent === "Clear").click();
check("Clear empties the dialog's copy only", d.strokes.length === 0 && mod.parseStrokes(node.widgets[0].value).length === 1);
[...d.overlay.querySelectorAll("button")].find((b) => b.textContent === "Cancel").click();

console.log("── end to end: the backend rasterises the dialog's strokes where they were drawn");
const py = `
import sys, json; sys.path.insert(0, ${JSON.stringify(PKG)})
import numpy as np
from comfyui_pcg.geo.cop import paint as P, bridge as B
o, _ = P.paint(None, sys.stdin.read(), "mask", 0.25, 400, 200)
im = B.to_comfy(o, "mask")[0][..., 0]          # IMAGE: row 0 is the top of the picture
ys, xs = np.nonzero(im > 0.5)
print(json.dumps([int(ys.min()), int(ys.max()), int(xs.min()), int(xs.max())]))
`;
const r = spawnSync("python3", ["-c", py], { input: written, encoding: "utf8" });
let box = null;
try { box = JSON.parse(r.stdout.trim()); } catch (e) { /* reported below */ }
// drawn at canvas y = 0.2H (40 px of 200 from the top), x 0.1W..0.4W (40..160 px), radius 0.05 W = 20 px
check("painted pixels: rows 20..60 from the top, columns 20..180 (canvas top = picture top)",
      box && Math.abs(box[0] - 20) <= 1 && Math.abs(box[1] - 59) <= 1 && Math.abs(box[2] - 20) <= 1
      && Math.abs(box[3] - 179) <= 1, JSON.stringify(box) + (r.stderr ? " " + r.stderr.slice(-300) : ""));

const pass = OK.filter(Boolean).length;
console.log(`\n${pass}/${OK.length} passed`);
process.exit(pass === OK.length ? 0 : 1);
