# Material showcase

Four tileable materials at **2048 x 2048**, built for close-up views, and shown the two ways a game engine shows them: on spheres in a studio, and laid on a patch of ground as terrain layers seen from a person's eye height.

![The four materials on spheres](images/pcg_prod_material_showcase.webp)

![Eye height along the cobbled path, low sun](images/pcg_prod_material_showcase_path.webp)

## Load it

Drag `example_workflows/pcg_prod_material_showcase.json` onto the ComfyUI canvas and press **Queue**. Only comfyui_pcg nodes plus ComfyUI's Preview Image are used. It takes a few minutes; the materials take most of it.

| Material | Tile | Content |
|---|---|---|
| `Rock` | 4 m (512 px/m) | Granite cliff: facets about 1.3 m across (a plane per cell), a second set of fractures, ridged detail down to a few millimetres, dark open joints, hairline cracks, feldspar / quartz / mica grain, lichen colonies (pale and orange crusts, dark patches), water streaks and iron stains. |
| `Forest` | 2 m (1024 px/m) | Forest floor: dark soil with pebbles, four layers of leaves (each with its shape, midrib, veins, curl and age), pine needles, twigs, moss cushions, damp hollows that are darker and smoother. |
| `Cobble` | 2 m | River cobbles in sand and soil: domed stones in four rock types, worn smoother crowns, a dark contact line at the rim, moss and damp in the joints. |
| `Wall` | 3 m | Ashlar limestone: seven courses of four or five blocks, tooled faces, a pitched bulge, chipped arrises, mortar 1.5 cm back with efflorescence and moss, streaks and mould. |

Each material writes four maps to `output/pcg/showcase/`, named `T_<material>_<map>.png`: `BaseColor` (sRGB), `Normal_GL` (+Y), `ORM` (AO, roughness, metallic) and `Height` (16-bit, 0..1 over the material's relief).

## Step by step

1. **Canvas and wear.** A blank 2048 x 2048 **[COP Noise (PCG)](../reference/cop-generate.md#pcg-copnoise)** (one tile) and four grunge maps (streaks, rust, mould, layered noise) that the recipes use for weathering.
2. **The four recipes.** One **[COP Wrangle (PCG)](../reference/cop-utility.md#pcg-copwrangle)** draws all four, *Rows per Pass* 256 to keep memory down. Each builds its relief **in metres** first, big forms to small (rock facets, then fractures, then grain), and derives the colour and roughness from the same masks. Every noise is periodic over the tile (`pnoise` / `pworley` with whole-number periods), so all four are seamless.
3. **Normal and AO.** **[COP Height to Normal (PCG)](../reference/cop-terrain.md#pcg-copheighttonormal)** and **[COP Height to AO (PCG)](../reference/cop-terrain.md#pcg-copheighttoao)** per material, *World Size* = the tile, *Tile* on.
4. **Finish.** A second Wrangle (the whole image at once, since it needs each height's range) makes the linear base colour, the 0..1 height, and the layer colour with the AO in it; a third Height to Normal makes the **detail normal**, 0.5 m of fine grit.
5. **Spheres.** Four 1 m spheres, spherical UVs at about one tile around, each with its material, in **[Geometry Preview (PCG)](../reference/output.md#pcg-previewimage)**'s *Studio* look with `orm` (PBR shading).
6. **The ground.** A 24 m patch from a 512² height field (a cobbled path winding to a wall, two rock outcrops, forest floor between) and a 9 m wall. The *Outdoor* look shades them as an engine's landscape material: `layer1..4` are the four materials, projected in world space from three axes; `layer_weights` reads the patch's RGBA weights; `layer_blend = 0.25` blends by height (cobbles and rock edges show through at a seam); `layer_antitile = 0.3` breaks up the repeat; `layer_macro` multiplies a broad colour variation; `detail_normal1` with `detail_triplanar = 0.5` adds the grit everywhere; `layer_parallax = 0.08` reads each map where the view ray meets its height, so at a grazing view the stones stand up instead of lying painted on.

Three views: eye height along the path at a low sun, the same with parallax off (to compare), and a three-quarter view from above.

![The same view without parallax](images/pcg_prod_material_showcase_flat.webp)

![Three-quarter view](images/pcg_prod_material_showcase_overview.webp)

## Worth tweaking

| Node | Parameter | Effect |
|---|---|---|
| Canvas | `resolution_x / y` | 2048 is close-up quality; 1024 runs about four times faster. |
| Rock / forest floor / cobbles / wall | `code` | Each recipe's palette, sizes and wear. Keep the periods whole numbers. |
| The three ground views | `textures` | `layer_parallax` (0 = off), `layer_blend`, `layer_antitile`, the `layerN_size` of each material. |
| Ground: height, layer weights, macro | `code` | Where the path and the outcrops lie; the macro variation's strength. |

## See also

- [Material library](pcg_prod_material_library.md): fourteen 1 m building and street materials.
- [World tiles](pcg_prod_world_tiles.md): the same terrain layer shading over a 4 km island.
- [Images (COP)](../concepts/images.md) and [Expressions](../concepts/expressions.md).
- [Example index](README.md).
