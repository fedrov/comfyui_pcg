# Houdini 22 additions

A tour of the nodes added to match Houdini 22, with one column per topic: an all-quad remesh, walkers running downhill on a surface, cloth draped by the PBD solver, a Gaussian splat cloud edited and rendered, accumulated ocean foam, rain on a pond, brush strokes on an image, and the bridge that brings masks and images from other node packs (segmentation, depth) into the COP chain.

![Quad Remesh, Walk on Surface and the PBD cloth in the studio preview](images/pcg_h22_new_nodes.webp)

| Splats Render, Ocean Foam, Pond, COP Paint, image x mask |
|---|
| ![The image previews](images/pcg_h22_new_nodes_maps.webp) |

## Load it

Drag `example_workflows/pcg_h22_new_nodes.json` onto the ComfyUI canvas and press **Queue**. Only comfyui_pcg nodes plus ComfyUI's Load Image and Preview Image are used; no model files. It runs on the CPU in about a minute (the splat render, the PBD solve and the walkers take most of it). The bridge column opens on whatever Load Image shows: pick a picture with an alpha channel (its MASK output is the alpha) to see the mask at work.

## Step by step

**1. Quad Remesh (first column)**

1. A **[Torus (PCG)](../reference/generate.md#pcg-torus)** (radius 1, section 0.4) is rebuilt by **[Quad Remesh (PCG)](../reference/topology.md#pcg-quadremesh)** at a target edge length of 0.12 with *All Quads* on: about 1900 faces, every one a quad. Its report gives the quad share (1.0) and how far the result is from the original surface.

**2. Walk on Surface (second column)**

2. A **[Sphere (PCG)](../reference/generate.md#pcg-sphere)** gets a height attribute in a **[Wrangle (PCG)](../reference/attribute.md#pcg-wrangle)**: `@h = sin(3 * @P.x) * cos(2 * @P.z) + @P.y`.
3. **[Scatter (PCG)](../reference/scatter.md#pcg-scatter)** puts 60 start points on it. **[Walk on Surface (PCG)](../reference/modify.md#pcg-walkonsurface)** with *Direction* `Attribute Gradient`, attribute `h` and *Descend* on walks each one downhill in steps of 0.03, at most 120 steps, stopping where nothing lower is left: the trails gather in the valleys of `h` like rivers.
4. **[PolyWire (PCG)](../reference/generate.md#pcg-polywire)** turns the trails into tubes; they are coloured, merged with the sphere and moved beside the torus.

**3. PBD Solver (third column)**

5. A 2 x 2 m **[Grid (PCG)](../reference/generate.md#pcg-grid)** at y = 1.2 is the cloth, a sphere of radius 0.5 the collider. **[PBD Solver (PCG)](../reference/deform.md#pcg-pbdsolver)** runs 48 frames (2 s at 24 fps, 20 substeps each): the cloth falls, drapes over the ball and spreads on the ground. The `frames` output carries every frame for the sequence nodes. Everything is merged into one scene for the **[Geometry Preview (PCG)](../reference/output.md#pcg-previewimage)**.

**4. Gaussian splats (fourth column)**

6. 20 000 points are scattered on a torus. A Wrangle gives each one the splat attributes the splat nodes read: `scale` (flat ellipses, 0.6 to 1.4 x 3.5 cm across, 6 mm thick), `orient` (a quaternion turning +z onto the surface normal, so the splats lie on the surface), `opacity` and `Cd` (colour bands round the ring).
7. **[Splats Edit (PCG)](../reference/modify.md#pcg-splatsedit)** tilts the cloud 35 degrees about X (orientations turn with it) and crops a bite out of it (*Crop* `Sphere` at x = 1, radius 0.45, *Keep Outside*).
8. A **[Camera (PCG)](../reference/render.md#pcg-camera)** framing the cloud drives **[Splats Render (PCG)](../reference/render.md#pcg-splatsrender)**: each splat's covariance is projected, the splats are depth-sorted and blended front to back. **[Splats Export (PCG)](../reference/output.md#pcg-splatsexport)** writes the cloud to `pcg/h22_splats.ply` in the output folder, which any 3DGS viewer opens and **[Splats Import (PCG)](../reference/convert.md#pcg-splatsimport)** reads back.

**5. COP water (fifth column)**

9. **[COP Ocean Foam (PCG)](../reference/cop-sim.md#pcg-copoceanfoam)** evaluates a 60 m ocean (chop 2, seed 3) over the last 6 s and integrates the breaking crests with a 2.5 s decay; *Breakup* 0.3 tears the sheets. Same parameters and seed as an Ocean node give the same waves, so the foam lines up with its displacement.
10. **[COP Pond (PCG)](../reference/cop-sim.md#pcg-coppond)** drops rain (6 drops per m² per second) on a 3 m pond for 2 s; the height is exported with mode `normalize` so the rings show.

**6. COP Paint and the bridge (sixth column)**

11. **[COP Paint (PCG)](../reference/cop-composite.md#pcg-coppaint)** paints four strokes over a noise: an orange wave whose pen pressure falls along it (the stroke thins), a blue stroke in `add` mode, a vertical `erase` stroke and a soft dab into a new layer `mask`. Open the node's **Paint…** button to change or add strokes on the canvas.
12. **Load Image** gives an IMAGE and a MASK. The IMAGE goes through **[COP Import (PCG)](../reference/cop-utility.md#pcg-copimport)**, the MASK through **[COP Import Mask (PCG)](../reference/cop-utility.md#pcg-copimportmask)** into the layer `seg` of the same image. A **[COP Wrangle (PCG)](../reference/cop-utility.md#pcg-copwrangle)** dims everything outside the mask (`@C = @C * (0.25 + 0.75 * @seg)`), which shows the two line up.

## Using AI nodes from other packs

Depth and segmentation models are better left to the node packs that maintain them; their outputs are plain IMAGE and MASK, which come into COP through the two import nodes:

- **Segmentation (SAM 2)**: install [ComfyUI-segment-anything-2](https://github.com/kijai/ComfyUI-segment-anything-2) and wire its mask output into *COP Import Mask* instead of Load Image's MASK. The mask then drives anything that reads a layer: compositing, Paint, the terrain masks, Splat Map.
- **Depth**: the [Image to terrain](pcg_image_to_terrain.md) example lifts a photo with Depth Anything V2 (comfyui_controlnet_aux) into a height field; any depth node's IMAGE output can replace it.

Both import nodes flip the image once (ComfyUI's row 0 is the top of the picture, a COP's the bottom), so a mask and the image it was made from stay aligned.

## Worth tweaking

| Node | Parameter | Effect |
|---|---|---|
| Quad Remesh (all quads) | `target_length`, `all_quads` | Finer or coarser quads; off leaves paired quads and some triangles. |
| Walk downhill | `mode`, `descend`, `steps` | Uphill instead of down, a constant direction, or longer trails. |
| PBD Solver (cloth) | `frames`, `bend_stiffness`, `friction`, `substeps` | How far it falls, how stiff it is, how much it slides; more substeps for less stretch. |
| Tilt, crop a bite | `crop`, `radius`, `min_opacity` | Box or sphere crops, cleaning faint splats. |
| Splats Render | `sh_degree`, `scale_mult`, `opacity_mult` | View-dependent colour (for clouds that carry it), bigger or fainter splats. |
| Ocean Foam (6 s) | `history`, `decay`, `breakup` | How long whitecaps linger and how torn they are. |
| Pond (rain) | `rain_rate`, `wave_speed`, `damping`, `time` | Heavier rain, faster or longer-lived rings; animate `time`. |
