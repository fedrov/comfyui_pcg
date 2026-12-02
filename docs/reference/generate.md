# Generate

Primitives, curves, terrain and other nodes that create geometry from nothing.

29 nodes.

[Back to the reference index](README.md)

## Contents

- [Add (PCG)](#pcg-add) — Creates points from typed coordinates, connects points into polygons, or strips a mesh down to its points.
- [Ballistic Path (PCG)](#pcg-ballisticpath) — Fires a projectile from each point and outputs its trajectory as a polyline.
- [Box (PCG)](#pcg-box) — Creates a box as polygons or as a lattice of points.
- [Building Generator (PCG)](#pcg-buildinggenerator) — Turns footprint polygons into buildings with floors, facade modules, ledges and a roof.
- [Circle (PCG)](#pcg-circle) — Creates a circle, ellipse or arc as a polygon or a curve.
- [City Block (PCG)](#pcg-cityblock) — The modular city's block generator as one node: rules, setbacks, the kit placed by the piece rules, facade variants.
- [Cross Section Surface (PCG)](#pcg-crosssectionsurface) — Builds a smooth Gordon surface through a net of section and guide curves.
- [Cross Section Surface · Houdini (PCG)](#pcg-crosssectionsurfacehou) — Skins a surface through cross-section curves using their existing points, like Houdini's Cross Section Surface.
- [Curve (PCG)](#pcg-curve) — A curve drawn in the viewport, like Houdini's Curve SOP.
- [Extract Silhouette (PCG)](#pcg-extractsilhouette) — Extracts the silhouette of a mesh as projected outlines or as a contour on the surface.
- [Font (PCG)](#pcg-font) — Creates text geometry from a TrueType or OpenType font as outlines, faces or extruded solids.
- [Grid (PCG)](#pcg-grid) — Creates a flat grid of points, polygons or lines.
- [Ground Cover Library (PCG)](#pcg-groundcoverlibrary) — The small things of a close view: grass clumps, tall and dry grass, wildflowers, clover, pebbles, twigs, ready to scatter.
- [IsoOffset (PCG)](#pcg-isooffset) — Converts geometry to an offset isosurface, an SDF volume or a fog volume.
- [IsoSurface (PCG)](#pcg-isosurface) — Extracts a polygon surface or volume from an implicit function evaluated on a grid.
- [L-System (PCG)](#pcg-lsystem) — Grows a branching structure by rewriting a premise string with rules and drawing it with a 3D turtle.
- [Line (PCG)](#pcg-line) — Creates a straight line with evenly spaced points.
- [Lot Subdivision (PCG)](#pcg-lotsubdivision) — Cuts polygons such as city blocks into lots by repeated straight cuts.
- [Platonic Solids (PCG)](#pcg-platonicsolids) — Creates a Platonic solid or a soccer ball.
- [PolyLoft (PCG)](#pcg-polyloft) — Connects existing curves into a surface or lines using their own points.
- [PolyWire (PCG)](#pcg-polywire) — Builds tubes along every edge of a curve network, with closed joints at branches.
- [Revolve (PCG)](#pcg-revolve) — Spins a profile curve around an axis to create a surface of revolution.
- [Skin (PCG)](#pcg-skin) — Skins a surface across a set of cross-section curves.
- [Sphere (PCG)](#pcg-sphere) — Creates a sphere as a latitude/longitude mesh or a subdivided icosahedron.
- [Sweep (PCG)](#pcg-sweep) — Sweeps a cross section along backbone curves to make tubes, ribbons or custom profiles.
- [Torus (PCG)](#pcg-torus) — Creates a torus.
- [Tree Generator (PCG)](#pcg-treegenerator) — Builds a procedural tree as a game asset: a trunk and branches as tapered tubes, leaves as cards.
- [Tube (PCG)](#pcg-tube) — Creates a tube, cylinder or cone with optional end caps.
- [Volume (PCG)](#pcg-volume) — Creates a constant-value volume.

## Nodes

### Add (PCG)

<a id="pcg-add"></a>

`PCG_Add` · category `PCG/generate` · Houdini: Add (SOP), Point Generate (SOP)

Creates points from typed coordinates, connects points into polygons, or strips a mesh down to its points.

![Add (PCG): input and result](../images/nodes/PCG_Add.png)

Covers the three jobs of Houdini's Add SOP, all of which change point/primitive membership rather than positions: creating points, wiring points into polygons or polylines, and discarding primitives while keeping the points.

Operations run in Houdini's order: *Delete Geometry But Keep the Points*, then append the new points, then build polygons, then the cleanup. New points are appended after the existing ones, so every polygon-building method can reference both input points and new points by number. With no input connected the node is a pure generator.

The panel differs from Houdini in one way: points and polygons are not multiparms. Points are typed into a multiline text box, one per line (`x y z`, separated by spaces, commas or semicolons; lines may contain `#` comments; two numbers imply `z = 0`, a fourth number is ignored). Polygons by pattern are also one per line. Point-number lists keep their order and repeats, because winding matters: `3 1 2` and `1 2 3` are different faces. Out-of-range point numbers raise an error rather than being skipped. Primitives with fewer than three corners are always created open.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` *(optional)* | GEOMETRY | Optional geometry to add to. Leave unconnected to generate geometry from scratch. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The input with the new points and polygons added. |

**Parameters**

*Points*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Delete Geometry But Keep the Points `keep_points` | toggle | off | Deletes all primitives of the input but keeps every point with its point attributes and groups. Vertex and primitive attributes disappear with the primitives. |
| Points `points` | string | *(empty)* | New points, one per line as `x y z`. They are appended after the existing points. |

*Polygons › Polygons by Pattern*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Pattern `use_pattern` | toggle | off | Enables creating polygons from explicit point-number lists. |
| Pattern `pattern` | string | `0-3` | One polygon per line, as a list of point numbers. Supports single numbers, closed ranges (`0-9`), ranges with a step (`0-20:3`) and negative numbers counted from the end. Order and repeats are preserved. Text after `#` is a comment. |
| Closed `pattern_closed` | toggle | on | Makes the polygons from the pattern closed faces. When off they are open polylines. |

*Polygons › Polygons by Group*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Group `use_group` | toggle | off | Enables creating polygons from a point group. |
| Group `group` | string | *(empty)* | Point group pattern. The selected points, in point-number order, are the source of the polygons. |
| Add `group_mode` | menu | All Points | How the selected points are split into polygons. *All Points* makes one polygon from the whole group; *Groups of N Points* cuts the list into consecutive chunks of N; *Skip Every Nth Point* takes points 0, N, 2N... of the group as one polygon; *Each Point Separately* makes one single-point primitive per point. Options: All Points (`all_points`), Groups of N Points (`groups_of_n`), Skip Every Nth Point (`every_nth`), Each Point Separately (`each_point`). |
| N `group_n` | int [1..] | 2 | The N used by *Groups of N Points* and *Skip Every Nth Point*. *Hidden when group_mode = all_points } { group_mode = each_point.* |
| Closed `group_closed` | toggle | off | Makes the polygons from the group closed. When off they are open polylines. |

*Polygons › Polygons by Attribute*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Attribute `use_attribute` | toggle | off | Enables creating polygons from a point attribute. |
| Attribute Name `attribute` | string | `class` | Name of a scalar or string point attribute. Points sharing the same value are connected, in point-number order, into one primitive per distinct value (sorted by value). Vector attributes are rejected. |
| Closed `attribute_closed` | toggle | off | Makes the polygons from the attribute closed. When off they are open polylines. |

*Polygons › Remove*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Remove `use_remove` | toggle | off | Enables the cleanup options below. |
| Remove Repeated Points `remove_repeated` | toggle | on | Removes a vertex when it refers to the same point as the previous vertex of the same primitive (including the wrap-around of closed primitives). |
| Remove Unused Points `remove_unused` | toggle | off | Deletes points that no primitive references. |

**Compared with Houdini**

Points and polygons are entered as multiline text instead of multiparm blocks, because ComfyUI cannot add or remove widgets dynamically without breaking saved workflows.

---

### Ballistic Path (PCG)

<a id="pcg-ballisticpath"></a>

`PCG_BallisticPath` · category `PCG/generate` · Houdini: Ballistic Path (SOP)

Fires a projectile from each point and outputs its trajectory as a polyline.

![Ballistic Path (PCG): input and result](../images/nodes/PCG_BallisticPath.png)

Each selected point becomes the start of a ballistic trajectory under constant gravity with optional linear air drag (an analytic solution, not a simulation). The result is one open polyline per point, sampled at a fixed number of points.

In the *Free* launch method the initial velocity comes from a vector point attribute and the path runs for the given life. The two *Targeted* methods take points from the second input as targets, paired with the launch points by point number, and solve for the initial velocity: either for a given flight time, or for a given launch elevation angle. Launch points whose target is missing or cannot be reached with that angle are skipped and counted in the report.

Optionally the path is cut where it falls below a ground height measured along gravity, or at its first hit on the collision geometry (found by ray casting the path segments and refining the hit within the segment). The output carries the source point attributes on every path point, plus `time` and `v` (velocity) on points and `srcpoint` on primitives. The `report` output counts paths, unreachable targets, ground hits and collision hits.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Launch points. Each selected point starts one path. |
| `targets` *(optional)* | GEOMETRY | Target points for the two Targeted launch methods, paired with the launch points by point number. Not used by the Free method. |
| `collision` *(optional)* | GEOMETRY | Optional geometry that terminates a path at its first hit. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The trajectory polylines. |
| `report` | STRING | Text summary: number of paths, unreachable targets, ground hits and collision hits. |

**Parameters**

*General*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Point group pattern selecting which points launch a projectile. Empty means all points. |
| Launch Method `mode` | menu | Free (Velocity Attribute) | *Free* uses the velocity attribute; *Targeted: Life* solves the initial velocity so the projectile reaches its target after the given flight time; *Targeted: Initial Angle* fixes the launch elevation angle and solves speed and flight time to reach the target (unreachable targets are skipped). Options: Free (Velocity Attribute) (`velocity`), Targeted: Life (`target_time`), Targeted: Initial Angle (`target_angle`). |
| Velocity Attribute `v_attribute` | string | `v` | Name of the vector point attribute holding the initial velocity. *Hidden when mode ≠ velocity.* |
| Life `duration` | float [0.0..] | 2 | Length of the flight in seconds for the Free method (a ground or collision hit can shorten it). *Hidden when mode ≠ velocity.* |
| Life `flight_time` | float [0.0..] | 1 | Time in seconds the projectile takes to reach its target. Must be greater than zero. *Hidden when mode ≠ target_time.* |
| Initial Angle `launch_angle` | float [-89.0..89.0] | 45 | Elevation angle in degrees above the horizontal plane (perpendicular to gravity) used to solve for the launch velocity. *Hidden when mode ≠ target_angle.* |

*Projectile Properties*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Drag `drag` | float [0.0..100.0] | 0 | Linear air drag coefficient. Zero gives a pure parabola. |
| Gravity `gravity_x` `gravity_y` `gravity_z` | float | 0, -9.8, 0 | Gravity acceleration vector. It also defines the horizontal plane and the ground direction, so it must not be zero. |
| Points per Path `samples` | int [2..] | 32 | Number of points on each path. Houdini derives this from FPS times duration; here you set it directly. |

*Basic Collision*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Clip Below Height `ground_height` | float | 0 | Height along the gravity direction below which the path is cut; the end point lands exactly on this height. Only used when Ground is on. |
| Ground `ground` | toggle | off | Cuts each path where it crosses the ground height. |

**Compared with Houdini**

The number of path points is set directly (Points per Path) instead of FPS times life. Air drag is linear and solved analytically.

**Tips**

- With collision connected, the path is cut at the first hit even when Ground is off.

---

### Box (PCG)

<a id="pcg-box"></a>

`PCG_Box` · category `PCG/generate` · Houdini: Box (SOP)

Creates a box as polygons or as a lattice of points.

![Box (PCG): input and result](../images/nodes/PCG_Box.png)

Generates an axis-aligned box of the given size, then applies the rotation and uniform scale around its center. With *Axis Divisions* of 2 on each axis every face is one quad, as in Houdini; larger values add points along that axis.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated box. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Primitive Type `prim_type` | menu | Polygon | *Polygon* builds the faces. *Points* outputs only the lattice points on the shell, with no faces. Options: Polygon (`polygon`), Points (`points`). |
| Size `size_x` `size_y` `size_z` | float [0.0..] | 1, 1, 1 | Box size along X, Y and Z. |
| Center `cx` `cy` `cz` | float | 0, 0, 0 | Center of the box. |
| Rotate `rx` `ry` `rz` | float [-3600..3600] | 0, 0, 0 | Rotation of the box in degrees (X, Y, Z). |
| Uniform Scale `uniform_scale` | float [0.0..] | 1 | Scale applied to the whole box in addition to Size. |
| Axis Divisions `div_x` `div_y` `div_z` | int [2..512] | 2, 2, 2 | Number of points along each axis (X, Y, Z). 2 means one quad per face, matching Houdini. |

---

### Building Generator (PCG)

<a id="pcg-buildinggenerator"></a>

`PCG_BuildingGenerator` · category `PCG/generate` · Houdini: Labs Building Generator (SOP)

Turns footprint polygons into buildings with floors, facade modules, ledges and a roof.

![Building Generator (PCG): input and result](../images/nodes/PCG_BuildingGenerator.png)

Every footprint polygon (taken as seen from above; up is +Y, the base is the footprint's lowest point) becomes one building. Its walls are split into floors of `Full Floor Height`, and each floor of each wall into bays of about `Module Width`; the bays are stretched evenly so they fill the wall exactly. Each bay holds one module.

**Modules and patterns.** `Facade Module Pattern` is a list of module names separated by spaces, repeated along the wall as seen from outside, left to right: `window window door`. Writing `a|b|c` picks one of the alternatives at random per bay. Five modules are built in: `wall` (blank), `window`, `door`, `shopfront` (a wide, low window) and `balcony` (a glazed door with a slab and a railing standing 0.9 m out; parts `balcony` and `railing`); their openings are recessed by `Inset`. If a module library is connected to the `modules` input, a name found there is used instead. A library is ordinary geometry whose prims carry a string attribute `name`; all prims with one name form one module. The module's width (x) and height (y) are fitted to the bay, z = 0 is the wall plane and +z points out of the building, so a balcony can stick out and a window can be recessed. A prim attribute `part` on the library is kept.

**Corners, ledges, roof.** With `Corners` on, a strip at both ends of every wall is a pilaster, or the convex / concave corner module from the library. `Top` and `Bottom` add an extruded band along the top or the foot of every floor, mitred round the corners. The roof is flat, flat inside a parapet, or -- over a four-cornered footprint -- a gable or hip roof: the ridge runs along the longer sides at `Roof Pitch`, the eaves stand out by `Roof Overhang`, and a gable's end triangles are walls. `Roof Attribute` picks the roof per footprint from a string prim attribute.

**Front.** With a `Front Pattern` and a vector prim attribute on the footprint (`Front Attribute`, the direction toward the street), the wall facing that way gets the front pattern on its ground floor: doors and shopfronts face the street, the other walls keep the facade pattern.

**Setback.** `Footprint Inset` moves the walls in from the footprint, so lots that touch each other leave streets and yards between the buildings; a footprint too small for it is left empty.

**Plinth.** `Foundation Depth` extends the walls below the base as a plain band (part `plinth`, floor -2), so a building standing on uneven ground shows no gap underneath.

**Number of floors.** Per footprint: its `Height Attribute` (metres, divided by the floor height) if present, otherwise its `Floors Attribute`, otherwise a random number between `Floors Min` and `Floors Max`.

**Floor overrides.** One line per floor, for example `0: height=4.5 pattern=door shopfront shopfront` for a taller ground floor with shops. `0` is the ground floor, `-1` the top floor; `height` and `pattern` are both optional.

The output carries the prim attributes `building`, `floor` (-1 on the roof, -2 on the plinth), `part` and `material` (wall, glass, frame, door, corner, ledge, roof, parapet, plinth, or the library's parts), `module`, the footprint's own prim attributes (a lot number, a town name), a prim group per part, a colour `Cd`, and vertex `uv` in metres (u along the wall, v up) so tiling textures keep their scale.

**Street fronts, chimneys, yard walls.** `Front Pattern Attribute` names a string prim attribute holding a front pattern per footprint (shopfronts in a town's core, a door elsewhere); empty values use `Front Pattern`. `Chimney Chance` is the probability, seeded per building, of a chimney stack on a gable or hip roof, just off the ridge (part `chimney`). `Yard Wall Height` above 0 builds a wall `Yard Wall Thickness` thick along the footprint's own outline -- the lot line, outside the setback -- on every side but the front one (part `yardwall`, floor -3), so lots read as yards. `Notch Attribute` names a float prim attribute (0..0.8): that fraction of the depth and the width is cut out of the back corner of a four-cornered footprint (opposite the front), making an L-shaped building; with a gable or hip roof it gets two gable wings, a cross gable: the front wing over the full width, the back wing running from the front ridge to its own gable over the back wall, no higher than the front ridge. `Side Front Attribute` names a vector prim attribute holding a corner lot's second street: the wall facing it gets the front's ground floor too (the same front pattern), so a corner building faces both streets.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Footprint polygons, for example the lots of Lot Subdivision (PCG). |
| `modules` *(optional)* | GEOMETRY | Optional module library: geometry with a string prim attribute `name`. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The buildings. |
| `report` | STRING | Number of buildings, floors and faces, and the face count per part. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Footprints to build on. Empty means all. |

*Visualize*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Color Floors `color_floors` | toggle | off | Colours every floor differently, to check the floor layout, instead of colouring by part. |

*Initialize*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Full Floor Height `floor_height` | float [0.1..100.0] | 3 | Height of one floor. |
| Floors Min `floors_min` | int [1..500] | 2 | Smallest random number of floors, used when the footprint has neither attribute. |
| Floors Max `floors_max` | int [1..500] | 6 | Largest random number of floors. |
| Floors Attribute `floors_attribute` | string | `floors` | Prim attribute on the footprints that gives the number of floors. |
| Height Attribute `height_attribute` | string | `height` | Prim attribute on the footprints that gives the building height in metres. Takes precedence over the floors attribute. |
| Seed `rand_seed` | int [0..] | 0 | Seed of the random floor counts, module alternatives and wall tints. |

*Wall Face*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Facade Module Pattern `facade_pattern` | string | `window` | Module names along the wall, separated by spaces and repeated. `a\|b` picks one at random per bay. Built in: `wall`, `window`, `door`, `shopfront`. |
| Module Width `module_width` | float [0.1..100.0] | 3 | Target width of a bay. The number of bays is the wall length divided by this, rounded; the bays then stretch to fit. |
| Window Width `window_width` | float [0.05..0.98] | 0.5 | Width of the built-in window as a fraction of the bay. |
| Window Height `window_height` | float [0.05..0.95] | 0.5 | Height of the built-in window as a fraction of the floor height. |
| Window Sill `window_sill` | float [0.0..0.9] | 0.3 | Height of the wall below the built-in window, as a fraction of the floor height. |
| Inset `inset` | float [0.0..5.0] | 0.15 | Depth by which the built-in openings are recessed. |
| Corners `corners` | toggle | on | Adds a corner strip at both ends of every wall (skipped on walls shorter than 2.5 corner widths). |
| Corner Width `corner_width` | float [0.0..50.0] | 0.4 | Width of the corner strip. *Disabled when corners is off.* |
| Convex Corner Module `convex_corner_module` | string | *(empty)* | Library module for corners that point outwards. Empty gives a plain pilaster. *Disabled when corners is off.* |
| Concave Corner Module `concave_corner_module` | string | *(empty)* | Library module for corners that point inwards. Empty gives a plain pilaster. *Disabled when corners is off.* |

*Ledges*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Top `top_ledge` | toggle | on | Adds a ledge along the top of every floor. |
| Height `top_ledge_height` | float [0.0..10.0] | 0.25 | Height of the top ledge. *Disabled when top_ledge is off.* |
| Bottom `bottom_ledge` | toggle | off | Adds a ledge along the foot of every floor. |
| Height `bottom_ledge_height` | float [0.0..10.0] | 0.4 | Height of the bottom ledge. *Disabled when bottom_ledge is off.* |
| Depth `ledge_depth` | float [0.0..10.0] | 0.15 | How far the ledges stand out from the wall. |

*Roof*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Roof `roof` | menu | Parapet | Flat, flat inside a parapet, gable or hip. Gable and hip need a four-cornered footprint; others get a flat roof. Options: Parapet (`parapet`), Flat (`flat`), Gable (`gable`), Hip (`hip`). |
| Parapet Height `parapet_height` | float [0.0..20.0] | 0.8 | Height of the parapet above the roof. *Disabled when roof ≠ parapet.* |
| Parapet Thickness `parapet_thickness` | float [0.0..10.0] | 0.3 | Thickness of the parapet. *Disabled when roof ≠ parapet.* |

*Customization*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Floor Overrides `floor_overrides` | string | *(empty)* | One line per overridden floor: `index: height=H pattern=...`. Index 0 is the ground floor, -1 the top floor. |

*Initialize*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Footprint Inset `footprint_inset` | float [0.0..100.0] | 0 | Moves the walls in from the footprint by this distance, so lots that touch each other leave streets and yards between the buildings. A footprint too small for the setback gets no building. |
| Foundation Depth `foundation_depth` | float [0.0..100.0] | 0 | Adds a plain band of wall this deep below the base (part `plinth`), so a building on uneven ground shows no gap under its walls. |

*Wall Face*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Front Attribute `front_attribute` | string | `front` | Vector prim attribute on the footprints giving the direction their front faces (toward the street). The wall whose outward normal is nearest to it is the front. |
| Front Pattern `front_pattern` | string | *(empty)* | Ground-floor module pattern of the front wall, so doors and shopfronts face the street. Empty turns it off. A front wall with fewer bays than the pattern shows the pattern's middle (one bay of `window door window` is the door). |

*Roof*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Roof Pitch `roof_pitch` | float [5.0..75.0] | 35 | Slope of gable and hip roofs in degrees. |
| Roof Overhang `roof_overhang` | float [0.0..5.0] | 0.3 | How far the eaves of gable and hip roofs stand out from the walls. |
| Roof Attribute `roof_attribute` | string | *(empty)* | Optional string prim attribute on the footprints that picks the roof per building (`flat`, `parapet`, `gable` or `hip`; empty values use the Roof menu). |

*Wall Face*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Front Pattern Attribute `front_pattern_attribute` | string | *(empty)* | Optional string prim attribute on the footprints: their own front pattern (empty values use Front Pattern). Needs Front Attribute. |

*Roof*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Chimney Chance `chimney_chance` | float [0.0..1.0] | 0 | Probability (0..1, seeded per building) of a chimney on a gable or hip roof. |

*Initialize*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Yard Wall Height `yard_wall_height` | float [0.0..20.0] | 0 | Height of a wall along the footprint outline on every side but the front (0 = no wall). Sits 0.3 m into the ground. |
| Yard Wall Thickness `yard_wall_thickness` | float [0.01..5.0] | 0.25 | Thickness of the yard walls, built inside the footprint outline. *Disabled when yard_wall_height = 0.* |
| Notch Attribute `notch_attribute` | string | *(empty)* | Optional float prim attribute (0..0.8): the share of the depth and the width cut out of the back corner of a four-cornered footprint -- an L-shaped building (two gable wings under a gable or hip roof). |

*Wall Face*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Side Front Attribute `side_front_attribute` | string | *(empty)* | Optional vector prim attribute: the direction of a corner lot's second street (0 0 0 = none). The wall facing it gets the front pattern on the ground floor too. |

**Compared with Houdini**

Corresponds to SideFX Labs Building Generator 4.0: floors, facade module pattern, corner modules, top and bottom ledges and floor overrides. Differences: the input is footprints rather than building volumes; ledges are always the simple extruded kind (Houdini's Simple Ledges); bays stretch to fill the wall, so there is no sideslop module; the built-in modules, the roofs (flat, parapet, gable, hip) and the front pattern are additions, so the node works without a library.

---

### Circle (PCG)

<a id="pcg-circle"></a>

`PCG_Circle` · category `PCG/generate` · Houdini: Circle (SOP)

Creates a circle, ellipse or arc as a polygon or a curve.

![Circle (PCG): input and result](../images/nodes/PCG_Circle.png)

Generates a circle with two radii (so ellipses are possible) lying in the chosen plane, then applies an optional Euler rotation, the uniform scale and the center offset. Circles are often used as Sweep cross sections or PolyExtrude inputs, which is why the output winding can be reversed: with the wrong direction all normals point inward.

The arc options turn the circle into an arc: an open arc, a closed arc (arc plus a chord), or a sliced arc (arc plus two radii back to the center, a pie slice).

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated circle or arc. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Primitive Type `prim_type` | menu | Polygon | Output type: a polygon, a NURBS curve or a Bezier curve. Options: Polygon (`polygon`), NURBS Curve (`nurbs_curve`), Bezier Curve (`bezier_curve`). |
| Orientation `orientation` | menu | XY Plane | The plane the circle lies in before the rotation is applied. Options: XY Plane (`xy`), YZ Plane (`yz`), ZX Plane (`zx`). |
| Reverse Output `reverse` | toggle | off | Reverses the winding direction of the output. |
| Radius `radius_x` `radius_y` | float [0.0..] | 1, 1 | Radii along the two axes of the plane. Different values give an ellipse. |
| Center `cx` `cy` `cz` | float | 0, 0, 0 | Center of the circle. |

*Rotate*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Rotate `use_rotate` | toggle | off | Enables the Rotate parameter. |
| Rotate `rx` `ry` `rz` | float [-3600..3600] | 0, 0, 0 | Euler rotation in degrees applied after the orientation. |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Uniform Scale `uniform_scale` | float [0.0..] | 1 | Uniform scale applied to the whole circle. |
| Divisions `divisions` | int [3..4096] | 12 | Number of points around the circle. Curve output is converted from this polygon. |

*Spline*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Spline `use_spline` | toggle | off | Enables the Order parameter for curve output. When off, curves use order 4. *Hidden when prim_type = polygon.* |
| Order `order` | int [2..11] | 4 | Order of the NURBS or Bezier curve. Used only when Use Spline is on and the primitive type is a curve. *Hidden when prim_type = polygon.* |

*Arc*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Arc `use_arc` | toggle | off | Turns the circle into an arc. |
| Arc Type `arc_type` | menu | Open Arc | *Open Arc* is a plain open curve; *Closed Arc* closes it with a chord; *Sliced Arc* closes it with two radii through the center. Options: Open Arc (`open_arc`), Closed Arc (`closed_arc`), Sliced Arc (`sliced_arc`). |
| Arc Angles `arc_start` `arc_end` | float [-3600..3600] | 0, 360 | Start and end angle of the arc in degrees. |

---

### City Block (PCG)

<a id="pcg-cityblock"></a>

`PCG_CityBlock` · category `PCG/generate`

The modular city's block generator as one node: rules, setbacks, the kit placed by the piece rules, facade variants.

The pcg_modular_city workflow builds a city block from a few hundred nodes: a rules grid that says which cell belongs to which building and how tall it is, setbacks, the outlines cut into 4 m slots, the piece rules (shopfronts, entrances, windows, balconies, corner bays and corner shops, window boxes), roofs and rooftop plant, then Copy to Points of the kit and the facade variants. This node is that network packaged, as a Houdini digital asset packages one: its parameters are the settings that matter, and the network itself is stored with the plugin (`data/city_block.json`, written by the same functions that build the workflow, so the two never drift apart).

When it runs, the node expands the network into the graph, the way the loop blocks do: the nodes inside run and cache like any others, and only those the two results need run (no exports, no previews).

- **Layout**: *Table* is the example's fixed block (twelve buildings around a crossing); *Generated* lays lots along both streets, secondary streets across most quarters and lanes between the lots, from **Seed**.
- *Town* lays the block out on the **grid** input: the 4 m grid (104 m x 88 m, as Grid with the city's settings) with two prim attributes, `ext_road` (1 on the cells that are road: the block's streets follow them) and `ext_off` (1 where nothing is built: outside the town, water, steep ground). Seed then counts as a for-each iteration: link a loop's iteration and every town gets its own block. The open-world example lays a block into each town this way, its roads sampled from the map.
- **Density**, **Min Floors** and **Max Floors** shape a generated block: the share of lots that are built, and the floors at the edge and near the crossing (give or take two).
- **Setback Floors** and **Setback Min**: a building of at least Setback Min floors has its street-front row of cells stop Setback Floors lower (0 turns setbacks off).

With nothing on **Kit** the node builds the 26 kit pieces itself. Link a kit of your own to replace them: prims with a string `name` per piece (Wall_Window, Wall_Shopfront, Corner_Bay, Roof_Flat ...) and the piece's origin at the slot's bottom centre, facade face at z = 0.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `kit` *(optional)* | GEOMETRY | Optional: the kit pieces (prim attribute name per piece). Not connected: the node builds the standard kit. |
| `grid` *(optional)* | GEOMETRY | Optional, needed by Layout Town: the 4 m grid with prim attributes ext_road (1: a road cell) and ext_off (1: not built). |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `buildings` | GEOMETRY | The kit placed on every slot, the wall material swapped per facade variant (M_Wall, M_BrickBuff, M_Stucco, the curtain wall), the painted metal, awnings, signs, their lettering and window boxes coloured. |
| `pieces` | GEOMETRY | One point per placed piece with N and up (its orientation), name, asset (SM_Kit_<name>, the glb name), bld, floor and facade: link it to Export Instances. |
| `cells` | GEOMETRY | The rules grid after the setbacks: per 4 m cell bld (the building, -1 none), floors, height, road (1 main, 2 side, 3 secondary, 4 lane), facade -- for pads, massing or your own rules. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Layout `layout` | menu | Table | Table: the example's fixed block. Generated: a block laid out from Seed. Town: laid out on the grid input's roads and cells. Options: Table (`table`), Generated (`generated`), Town (`town`). |
| Seed `rand_seed` | int [0..] | 1 | Generated: the seed of the lots, the secondary streets, the floors and the pieces; the same seed gives the same block. Town: the iteration (each value its own block). |
| Density `density` | float [0.0..1.0] | 0.85 | Generated: the probability that a lot gets a building. |

*Floors*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Min Floors `min_floors` | int [1..40] | 3 | Generated: floors at the block's edge. |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Max Floors `max_floors` | int [1..40] | 12 | Generated: floors near the crossing (at most 12). |

*Setbacks*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Setback Floors `setback_floors` | int [0..20] | 3 | How many floors lower a tall building's street-front row stops (0: no setbacks). |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Setback Min `setback_min` | int [1..40] | 9 | From how many floors a building steps back. |

**Compared with Houdini**

An HDA wrapping a building-kit network (like SideFX's city-building examples): the parameters on the asset, the network inside. Here the network is stored with the plugin and expanded at run time.

---

### Cross Section Surface (PCG)

<a id="pcg-crosssectionsurface"></a>

`PCG_CrossSectionSurface` · category `PCG/generate`

Builds a smooth Gordon surface through a net of section and guide curves.

![Cross Section Surface (PCG): input and result](../images/nodes/PCG_CrossSectionSurface.png)

Weaves the *sections* curves and the optional *guides* curves into a net and builds a Gordon surface: the two curve families are each lofted, the results are added, and the tensor-product interpolation at the intersections is subtracted. The surface passes exactly through every curve in the net. Without guides it is simply a loft along the sections.

If the curves are closed the surface is closed in that direction. The output is a quad mesh with a point `uv` attribute.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `sections` | GEOMETRY | Curves forming the first family (cross sections). |
| `guides` *(optional)* | GEOMETRY | Optional curves crossing the sections. Without them the node lofts along the sections. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The quad mesh surface. |
| `report` | STRING | Text summary of the operation. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Cross Section Group `group` | string | *(empty)* | Primitive group pattern selecting which curves of the sections input are used. |
| Interpolation `interpolation` | menu | Cubic (Catmull-Rom) | *Cubic (Catmull-Rom)* gives a smooth surface; *Linear* interpolates piecewise linearly. Options: Cubic (Catmull-Rom) (`cubic`), Linear (`linear`). |
| Divisions `divisions_s` `divisions_t` | int [1..1024] | 8, 8 | Subdivisions of the output. The first value is per segment along a section; the second is per segment between sections. |

**Compared with Houdini**

Different from the Houdini node: this one resamples and interpolates a Gordon surface from two curve families. The node 'Cross Section Surface · Houdini' follows Houdini's behaviour of connecting existing points.

---

### Cross Section Surface · Houdini (PCG)

<a id="pcg-crosssectionsurfacehou"></a>

`PCG_CrossSectionSurfaceHou` · category `PCG/generate` · Houdini: Cross Section Surface (SOP)

Skins a surface through cross-section curves using their existing points, like Houdini's Cross Section Surface.

Follows Houdini's behaviour: like a Sweep with only cross sections. Each cross-section curve is one row of the grid and its c-th point is column c. The surface is built from the existing points of the curves, with no resampling or interpolation, so all cross sections must have the same number of points (otherwise the node errors). If the cross sections are closed the result is a tube; with *Close Implicit Backbone Curve* the last section also connects back to the first.

*Surface Type* chooses what is built over the grid: points, rows, columns, both, quads or several triangulations. End caps can be a single polygon, a grid (hemisphere, cone or dish shaped via Scale and Roundness) or, for closed backbones, a side polygon. Single Polygon and Grid caps need closed cross sections and an open backbone; Side Single Polygon needs a closed backbone and open cross sections.

UVs can be computed with the same switches as Houdini (length weighting, normalization, seamless wrapping, flipping, scaling); on polygon output they are stored on vertices. Row/column numbers and the cross-section number can be written to attributes whose names you set; an empty name writes nothing.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Curves to use as cross sections, in primitive order. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The skinned surface, plus end caps if requested. |
| `report` | STRING | Text summary of the operation. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Reverse Cross Sections `reverse_cross_sections` | toggle | off | Reverses the point order of the cross sections, which flips the surface orientation. |
| End Cap Type `end_cap_type` | menu | None | *None* leaves the ends open. *Single Polygon* closes each end with one n-gon. *Grid* fills each end with a grid that can be domed or dished. *Side Single Polygon* caps the open seam of a closed backbone. Options: None (`none`), Single Polygon (`single_polygon`), Grid (`grid`), Side Single Polygon (`side_single_polygon`). |
| Cap Divisions `cap_divisions` | int [1..1000] | 3 | Number of divisions of the grid end caps. *Hidden when end_cap_type ≠ grid.* |
| Triangular Poles `triangular_poles` | toggle | off | Uses triangles at the pole of the grid cap instead of quads. *Hidden when end_cap_type ≠ grid.* |
| End Cap Scale `end_cap_scale` | float | 1 | How far the pole of the cap is lifted out, as a multiple of the bounding-circle radius of the end section. Negative values dish the cap inward. *Hidden when end_cap_type ≠ grid.* |
| End Cap Roundness `end_cap_roundness` | float [-10.0..10.0] | 1 | 0 gives a pointed cone, 1 a round quarter-circle profile; negative values reverse the curvature. *Hidden when end_cap_type ≠ grid.* |
| End Caps Group `end_caps_group` | string | *(empty)* | Name of the primitive group created for the end caps. Empty means no group is made. *Hidden when end_cap_type = none.* |
| Ensure Unique Seam Vertices `unique_seam_vertices` | toggle | off | Gives closed row or column curves an extra vertex at the seam so that u = 0 and u = 1 are separate. Only available for Rows, Columns and Rows and Columns surface types. *Disabled when surface_type ≠ rows surface_type ≠ columns surface_type ≠ rows_and_columns.* |
| Swap Rows and Columns `swap_rows_cols` | toggle | off | Swaps the roles of rows and columns, so the cross sections become columns. |
| Close Implicit Backbone Curve `close_backbone` | toggle | off | Connects the last cross section back to the first, closing the surface along the backbone. |
| Override Any Existing UVs `override_uvs` | toggle | off | When off, an existing point attribute `uv` on open cross sections is carried over for U instead of being recomputed. *Disabled when compute_uvs is off.* |
| Length-Weighted UVs `length_weighted_uvs` | toggle | on | Spaces the computed UVs by curve length instead of evenly by point index. *Disabled when compute_uvs is off.* |
| Normalize Computed Us `normalize_u` | toggle | on | Normalizes the computed U coordinates to 0..1. *Disabled when compute_uvs is off.* |
| Normalize Computed Vs `normalize_v` | toggle | off | Normalizes the computed V coordinates to 0..1. *Disabled when compute_uvs is off.* |
| Make Computed Us Wrap Seamlessly `wrap_u` | toggle | on | Rounds the computed U range so it wraps seamlessly. Unavailable when U is normalized. *Disabled when compute_uvs is off } { normalize_u is on.* |
| Make Computed Vs Wrap Seamlessly `wrap_v` | toggle | on | Rounds the computed V range so it wraps seamlessly. Unavailable when V is normalized. *Disabled when compute_uvs is off } { normalize_v is on.* |
| Use Max Cross Section Length for Proportional Scale `use_max_length` | toggle | off | Uses the longest cross section as the common length for proportional UV scale. Only applies when U is normalized and V is not. *Disabled when compute_uvs is off } { normalize_u is off } { normalize_v is on.* |
| Flip Computed Us `flip_u` | toggle | on | Flips the computed U coordinates. *Disabled when compute_uvs is off.* |
| UV Scale `uv_scale_u` `uv_scale_v` | float | 1, 1 | Scale applied to the computed U and V coordinates. *Disabled when compute_uvs is off.* |
| Point Row Attribute `point_row_attrib` | string | *(empty)* | Name of a point attribute that receives the row number. Empty means not written. |
| Point Col Attribute `point_col_attrib` | string | *(empty)* | Name of a point attribute that receives the column number. Empty means not written. |
| Prim Row Attribute `prim_row_attrib` | string | *(empty)* | Name of a primitive attribute that receives the row number. Empty means not written. |
| Prim Col Attribute `prim_col_attrib` | string | *(empty)* | Name of a primitive attribute that receives the column number. Empty means not written. |
| Cross Section Num Attribute `cross_section_num_attrib` | string | *(empty)* | Name of an attribute that receives the number of the cross section. Empty means not written. |

*Cross Section*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Cross Section Group `group` | string | *(empty)* | Primitive group pattern selecting which curves are used as cross sections. Empty means all. |

*Surface*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Surface Type `surface_type` | menu | Quadrilaterals | What to build over the grid of points: only points, row curves, column curves, both, or a quad or triangle mesh. The triangle options differ in how each quad is split (alternating or reversed diagonals). Options: Points (`points`), Rows (`rows`), Columns (`columns`), Rows and Columns (`rows_and_columns`), Triangles (`triangles`), Quadrilaterals (`quads`), Alternating Triangles (`alt_triangles`), Reverse Triangles (`reverse_triangles`). |

*UV Coordinates*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Compute UVs `compute_uvs` | toggle | off | Computes UV coordinates for the surface. The other UV options apply only when this is on. |

*Attributes*

| Parameter | Type | Default | Description |
|---|---|---|---|
| From Cross Sections `from_cross_sections` | string | `*` | Attribute pattern naming which attributes to copy from the cross sections. Point attributes are taken from the source points; primitive attributes from the cross section of that row. |

**Compared with Houdini**

Matches the Houdini node. The separate node *Cross Section Surface (PCG)* is a different algorithm (Gordon surface with resampling and interpolation).

---

### Curve (PCG)

<a id="pcg-curve"></a>

`PCG_Curve` · category `PCG/generate` · Houdini: Curve (SOP)

A curve drawn in the viewport, like Houdini's Curve SOP.

![Curve (PCG): input and result](../images/nodes/PCG_Curve.png)

Select the node and draw in the viewport: click to add points, drag points to move them, Ctrl + click a segment to insert a point, Delete over a point to remove it, and click the first point to close the curve. Points land on the displayed geometry when the click hits it, otherwise on a construction plane (see [Drawing curves](../concepts/viewing-and-export.md#drawing-curves)).

The points are stored as text in **Points**, one `x, y, z` per line, so the curve is saved with the workflow and can be edited by hand. Houdini's coordinate style `x,y,z x,y,z` on one line and `;` as a separator are also accepted; missing components are 0.

With fewer than two points the output is just the point (or nothing). **Close Curve** needs at least three points.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The curve. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Primitive Type `prim_type` | menu | Polygon | *Polygon*: a polyline, or a closed polygon with Close Curve. *NURBS*: the points are control points of a clamped uniform NURBS curve. *Bezier*: the points are control points of a piecewise Bezier curve; if their number does not fit whole segments they are resampled by chord length, as in Convert. Options: Polygon (`polygon`), NURBS (`nurbs`), Bezier (`bezier`). |
| Close Curve `closed` | toggle | off | Close the curve. For NURBS and Bezier the curve returns to its first point (the knot vector stays clamped, it is not made periodic). |
| Reverse `reverse` | toggle | off | Reverse the point order. |
| Order `order` | int [2..11] | 4 | Order of the NURBS / Bezier curve (4 = cubic), clamped to the number of points. *Hidden when prim_type = polygon.* |
| Points `points` | string | *(empty)* | The curve's points, one `x, y, z` per line. Written by the viewport drawing tool. |

**Compared with Houdini**

Covers Curve SOP's drawing, moving, inserting, deleting and closing, with Polygon, NURBS and Bezier primitive types. Tangent handles, per-point weights, the Bezier sub-modes (corner / smooth) and editing several curves in one node are not implemented. The points are kept as text in a parameter, like the old Curve SOP's Coordinates.

---

### Extract Silhouette (PCG)

<a id="pcg-extractsilhouette"></a>

`PCG_ExtractSilhouette` · category `PCG/generate` · Houdini: Extract Silhouette (SOP)

Extracts the silhouette of a mesh as projected outlines or as a contour on the surface.

![Extract Silhouette (PCG): input and result](../images/nodes/PCG_ExtractSilhouette.png)

*Projected Outline* projects the geometry along Direction onto the plane through Origin and computes the exact boundary of the projected area (candidate silhouette edges are intersected and clipped, and segments are kept based on coverage on both sides). The result is closed polylines, with outer loops counter-clockwise and holes clockwise, carrying the primitive attributes `hole` and `area`.

*Contour on Mesh* finds the boundary of the front-facing region on the mesh itself and leaves it in 3D.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Mesh to take the silhouette of. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The silhouette curves. |
| `report` | STRING | Text summary of the operation. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Primitive group pattern limiting which primitives take part. Empty means all. |
| Mode `mode` | menu | Projected Outline | *Projected Outline* flattens onto a plane; *Contour on Mesh* stays on the surface in 3D. Options: Projected Outline (`outline`), Contour on Mesh (`contour`). |
| Direction `direction_x` `direction_y` `direction_z` | float | 0, -1, 0 | Viewing direction. |
| Origin `origin_x` `origin_y` `origin_z` | float | 0, 0, 0 | A point on the projection plane (Projected Outline only). *Hidden when mode = contour.* |
| Remove Inline Points `simplify` | toggle | on | Removes points lying on a straight line between their neighbors (Projected Outline only). *Hidden when mode = contour.* |
| Include Unshared Edges `include_boundary` | toggle | on | Also includes unshared edges (open mesh borders) in the contour (Contour on Mesh only). *Hidden when mode = outline.* |

---

### Font (PCG)

<a id="pcg-font"></a>

`PCG_Font` · category `PCG/generate` · Houdini: Font (SOP)

Creates text geometry from a TrueType or OpenType font as outlines, faces or extruded solids.

![Font (PCG): input and result](../images/nodes/PCG_Font.png)

Reads vector glyph outlines from a ttf, otf or ttc font file and builds the text in the XY plane facing +Z. *Outline* gives closed contours (with a `hole` primitive attribute), *Faces* fills them with a constrained Delaunay triangulation that keeps holes, and *Extruded* adds a back face and side walls to make a watertight solid. Primitives carry `char`, `char_index` and `line` attributes.

The Font field accepts a path, a file name (e.g. `arial`, `msyh`) or a family name; empty uses arial or DejaVuSans. Characters missing from the main font are looked up in the fallback fonts in order. Size is the em height.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The text geometry. |
| `report` | STRING | Text summary of the operation, including font resolution. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Type `mode` | menu | Faces | *Outline* is closed contours only; *Faces* is a filled flat mesh; *Extruded* is a closed solid with front, back and side walls. Options: Outline (`outline`), Faces (`faces`), Extruded (`extrude`). |
| Font File `font` | string | *(empty)* | Font path, file name or family name. Empty uses arial or DejaVuSans. |
| Text `text` | string | `PCG` | The text to generate. Line breaks start new lines. |
| Horizontal Alignment `halign` | menu | Left | Horizontal alignment of the lines relative to the origin. Options: Left (`left`), Center (`center`), Right (`right`). |
| Vertical Alignment `valign` | menu | Baseline | Vertical alignment relative to the origin: at the baseline of the first line, or the top, center or bottom of the text block. Options: Baseline (`baseline`), Top (`top`), Center (`center`), Bottom (`bottom`). |
| Font Size `size` | float [0.0..] | 1 | Font size, the em height. |
| Tracking `tracking` | float [-1.0..10.0] | 0 | Extra spacing between characters. |
| Line Spacing `line_spacing` | float [0.0..10.0] | 1 | Multiplier for the distance between lines. |
| Curve Segments `curve_segments` | int [1..64] | 6 | Number of line segments each quadratic or cubic Bezier segment of the glyph outline is split into (Houdini's Level of Detail). |
| Extrude Depth `depth` | float [0.0..] | 0.2 | Extrusion depth. Only used in Extruded mode. *Hidden when mode ≠ extrude.* |
| Fallback Fonts `fallback` | string | *(see panel)* | Space-separated font names tried in order for characters the main font lacks. |

---

### Grid (PCG)

<a id="pcg-grid"></a>

`PCG_Grid` · category `PCG/generate` · Houdini: Grid (SOP)

Creates a flat grid of points, polygons or lines.

![Grid (PCG): input and result](../images/nodes/PCG_Grid.png)

Generates a rectangular grid in the chosen plane, then rotates and translates it. *Rows* and *Columns* count points, not cells, as in Houdini, so 21 x 21 gives 20 x 20 quads. Connectivity selects between quads, two triangle layouts, lines along rows and/or columns, or points only.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated grid. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Connectivity `connectivity` | menu | Quadrilaterals | *Rows* and *Columns* make one polyline per row or column; *Alternating Triangles* flips the diagonal from cell to cell; *Points* outputs only points. Options: Quadrilaterals (`quadrilaterals`), Rows (`rows`), Columns (`columns`), Rows and Columns (`rows_and_columns`), Triangles (`triangles`), Alternating Triangles (`alternating_triangles`), Points (`points`). |
| Orientation `plane` | menu | ZX Plane | The plane in which the grid lies before rotation. Options: ZX Plane (`zx`), XY Plane (`xy`), YZ Plane (`yz`). |
| Size `size_x` `size_z` | float [0.001..] | 10, 10 | Grid size. The first value is the column direction and the second the row direction: X / Z on the ZX plane, X / Y on the XY plane, Z / Y on the YZ plane. |
| Center `center_x` `center_y` `center_z` | float | 0, 0, 0 | Center of the grid. |
| Rotate `rx` `ry` `rz` | float [-3600..3600] | 0, 0, 0 | Rotation in degrees (X, Y, Z). |
| Rows `rows` | int [2..4096] | 21 | Number of points in the row direction (not cells). |
| Columns `cols` | int [2..4096] | 21 | Number of points in the column direction (not cells). |

---

### Ground Cover Library (PCG)

<a id="pcg-groundcoverlibrary"></a>

`PCG_GroundCoverLibrary` · category `PCG/generate`

The small things of a close view: grass clumps, tall and dry grass, wildflowers, clover, pebbles, twigs, ready to scatter.

Builds the pieces a meadow or a roadside is made of up close, each kind in **Variants** versions at the origin (y up, base at y = 0) and tagged with the prim attribute `kind` (`grass0`, `grass_tall2`, `flower_white1`, `pebble3` ...):

- *grass*: a clump of 22-32 curved, tapering blades (two bends each), 0.16-0.42 m; *grass_tall* to 0.75 m with seed heads; *grass_dry* straw-coloured, leaning out;
- *clover*: a low mat of three-lobed leaves; *flower_white*, *flower_yellow*, *flower_violet*: three stems with five to seven petals above the grass;
- *pebble*: one to four squashed, jittered stones of 3-12 cm (20 faces each); *twig*: a short stick.

Scatter points that carry the kind they want and **Copy to Points** with *Piece Attribute* `kind` lay them out. With **LOD** 1 the library holds only the grasses, with a third of their blades (wider, one bend each), named `..._l1`: merge both libraries and give the points beyond a dozen metres the `_l1` names, as an engine's LOD switch would.

Blades and petals carry the ground's up as `N` (seen from either side they shade like the ground), `translucency` 0.45 (the sun shines through) and `weather` 0.2 (rain and snow mostly skip them); their `Cd` runs dark at the base to light at the tip, multiplied with the instance's colour.

**Style** *Cards* makes the grasses and flowers crossed cards instead: three upright quads at 60 degrees (two at LOD 1) with uv 0..1 over each and the prim attribute `material` -- `M_GrassCard` on the grasses, `M_GrassMeadow` on the flowers. Give them Leaf Card Texture's *Grass Tuft* (Leaf Color white, Prefix M_GrassCard) and *Meadow Tuft* (Prefix M_GrassMeadow) textures, `alpha = @{material}_alpha` and `basecolor_tint = M_GrassCard`: each clump's colour tints its tuft, and a card shows a few dozen blades for two triangles, many times the density of blades for the same memory. Clover, pebbles and twigs stay geometry.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Every kind in every variant, prim attribute kind. |
| `report` | STRING | Prims, points, kinds, LOD, style. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Variants `variants` | int [1..16] | 4 | Versions of each kind. |
| Grass Height `grass_height` | float [0.1..5.0] | 1 | Scales the grasses and the flower stems. |
| Blade Width `blade_width` | float [0.1..5.0] | 1 | Scales the blades' width. |
| LOD `lod` | int [0..1] | 0 | 0: every kind, full detail; 1: only the grasses, thinned for the middle distance (names end in _l1). |
| Seed `rand_seed` | int [0..] | 0 | Another seed, other variants. |
| Style `style` | menu | Blades | Blades: the grasses and flowers as geometry. Cards: as crossed alpha cards (material M_GrassCard / M_GrassMeadow, uv). Options: Blades (`blades`), Cards (`cards`). |

---

### IsoOffset (PCG)

<a id="pcg-isooffset"></a>

`PCG_IsoOffset` · category `PCG/generate` · Houdini: IsoOffset (SOP)

Converts geometry to an offset isosurface, an SDF volume or a fog volume.

![IsoOffset (PCG): input and result](../images/nodes/PCG_IsoOffset.png)

Samples the distance to the input geometry on a grid and outputs the isosurface at the given offset, or the field as a volume. *Ray Intersect* computes an exact signed distance (sign from pseudo-normals and flood fill, not rays); *Minimum* gives an unsigned distance; the other modes use point clouds or implicit boxes and spheres.

The grid is defined by the sampling options and the bounds, which are the bounding box of the input, the bounding box of the optional bound input, or user values. Note that division counts are grid points; in Houdini they are voxels.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Geometry to offset. |
| `bound` *(optional)* | GEOMETRY | Optional geometry whose bounding box defines the sampling bounds. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The isosurface mesh or the volume. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Output `output` | menu | Iso Surface | *Iso Surface* outputs a polygon surface; *Fog Volume* and *SDF Volume* output a volume. Options: Iso Surface (`iso_surface`), Fog Volume (`fog`), SDF Volume (`sdf`). |
| Mode `mode` | menu | Ray Intersect | How distance is computed. *Ray Intersect*: exact signed distance. *Minimum*: unsigned distance. *Point Cloud*: treats the input as points. *Implicit Box* / *Implicit Sphere*: uses a box or sphere as the implicit shape. Options: Ray Intersect (`ray_intersect`), Minimum (`minimum`), Point Cloud (`point_cloud`), Implicit Box (`implicit_box`), Implicit Sphere (`implicit_sphere`). |
| Name `name` | string | *(empty)* | Name of the output volume. Not used for polygon output. *Hidden when output = iso_surface.* |
| Uniform Sampling `uniform_sampling` | menu | Max Axis+Divs | How the grid resolution is chosen: a number of grid points along the longest or a specific axis, a voxel size, or separate counts for each axis. Options: Max Axis+Divs (`max_axis`), X Axis+Divs (`x_axis`), Y Axis+Divs (`y_axis`), Z Axis+Divs (`z_axis`), By Size (`by_size`), Non Uniform (`non_uniform`). |
| Uniform Sampling Divs `uniform_divs` | int [2..1024] | 30 | Number of grid points along the axis chosen by Uniform Sampling (not voxels). *Hidden when uniform_sampling = by_size } { uniform_sampling = non_uniform.* |
| Sampling Divs `divs_x` `divs_y` `divs_z` | int [2..1024] | 30, 30, 30 | Number of grid points along X, Y and Z for non-uniform sampling. *Hidden when uniform_sampling ≠ non_uniform.* |
| Div Size `div_size` | float [1e-06..] | 0.1 | Voxel edge length for sampling by size. *Hidden when uniform_sampling ≠ by_size.* |
| Override Bounds `override_bounds` | toggle | off | Uses the Minimum and Maximum Bound instead of the bounds of the input. Use the bound input otherwise if connected. |
| Minimum Bound `min_x` `min_y` `min_z` | float | -1, -1, -1 | Lower corner of the overridden bounds. *Disabled when override_bounds is off.* |
| Maximum Bound `max_x` `max_y` `max_z` | float | 1, 1, 1 | Upper corner of the overridden bounds. *Disabled when override_bounds is off.* |
| Pad Bounds `pad_bounds` | toggle | off | Grows the bounds so the offset surface is not clipped. |
| Offset `offset` | float | 0 | Distance of the isosurface from the input; positive grows outward. |
| Invert Sign `invert_sign` | toggle | off | Flips the sign of the field, swapping inside and outside. |

**Compared with Houdini**

Division counts are numbers of grid points rather than voxels. The Convert node's volume SDF and fog modes are unchanged and separate.

---

### IsoSurface (PCG)

<a id="pcg-isosurface"></a>

`PCG_IsoSurface` · category `PCG/generate` · Houdini: IsoSurface (SOP)

Extracts a polygon surface or volume from an implicit function evaluated on a grid.

![IsoSurface (PCG): input and result](../images/nodes/PCG_IsoSurface.png)

Evaluates the implicit function (wrangle syntax: `@P`, `@P.x`; `$X $Y $Z` are also accepted) at the grid points of the bounding box and extracts the surface where the function equals the Iso Value, using surface nets (quads, positive outside and negative inside). *Project to Isosurface* then refines each vertex onto the true isosurface with Newton iterations along the numerical gradient, and *Compute Normals* writes `N` from the gradient. The volume output outputs the sampled field directly.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The extracted surface or volume. |
| `report` | STRING | Text summary of the operation. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Implicit Function `expression` | string | `length(@P) - 1` | The implicit function. Surfaces appear where it equals the Iso Value; positive values are outside. |
| Iso Value `iso` | float | 0 | The value of the function that defines the surface. |
| Min Bound `bound_min_x` `bound_min_y` `bound_min_z` | float | -1.5, -1.5, -1.5 | Lower corner of the box in which the function is evaluated. |
| Max Bound `bound_max_x` `bound_max_y` `bound_max_z` | float | 1.5, 1.5, 1.5 | Upper corner of the evaluation box. |
| Divisions `divisions_x` `divisions_y` `divisions_z` | int [1..1024] | 48, 48, 48 | Number of grid divisions along X, Y and Z. Higher values give more detail and more cost. |
| Output Type `output` | menu | Polygons | *Polygons* extracts a quad mesh; *Volume* outputs the sampled field. Options: Polygons (`polygons`), Volume (`volume`). |
| Project to Isosurface `project` | toggle | on | Moves vertices onto the exact isosurface using Newton iteration on the numerical gradient. *Hidden when output = volume.* |
| Compute Normals `normals` | toggle | on | Writes `N` from the gradient of the function. *Hidden when output = volume.* |

---

### L-System (PCG)

<a id="pcg-lsystem"></a>

`PCG_LSystem` · category `PCG/generate` · Houdini: L-System (SOP)

Grows a branching structure by rewriting a premise string with rules and drawing it with a 3D turtle.

![L-System (PCG): input and result](../images/nodes/PCG_LSystem.png)

The premise is rewritten for the given number of generations using the rules, then the resulting string is interpreted by a 3D turtle to produce lines. Rules are one per line, e.g. `F=F[+F]F[-F]F`. Writing several rules for the same character and prefixing each with a weight in parentheses makes them stochastic.

Turtle symbols: `F` draws a line, `f` moves without drawing, `+` `-` turn left/right, `&` `^` pitch down/up, `\` `/` roll, `|` turns around, `[` `]` open and close a branch, `!` makes the line thinner, `"` makes it shorter, and `J K L M` place leaf points. Leaf points are added to the point group `leaves` and carry `N`, `up`, `orient` and `name`.

Points carry `width`, `generation` (the generation in which the segment appeared) and `depth`. If the rewritten string grows beyond Max Symbols the node raises an error instead of truncating.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The branch curves and leaf points. |
| `report` | STRING | Text summary of the operation. |

**Parameters**

*Geometry*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Generations `generations` | int [0..30] | 4 | How many times the rules are applied to the premise. |
| Step Size `step` | float [0.0..] | 1 | Length of an `F` step. |
| Step Size Scale `step_scale` | float [0.0..10.0] | 0.9 | Factor by which the step length is multiplied by each `"` symbol. |
| Thickness `width` | float [0.0..] | 0.1 | Initial line thickness, written to the `width` attribute. |
| Thickness Scale `width_scale` | float [0.0..10.0] | 0.7 | Factor by which the thickness is multiplied by each `!` symbol. |
| Angle `angle` | float [-360.0..360.0] | 25.7 | Turning angle in degrees used by the turn, pitch and roll symbols. |
| Variance `angle_variance` | float [0.0..180.0] | 0 | Maximum random offset in degrees added to every turn. |
| Gravity `gravity` | float [-10.0..10.0] | 0 | Bends branches downward; larger values make them droop more. |
| Random Seed `rand_seed` | int [0..] | 0 | Seed for stochastic rules and angle variance. |
| Max Symbols `max_symbols` | int [1..] | 2000000 | Upper limit on the rewritten string length; exceeding it is an error. |

*Rules*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Premise `premise` | string | `F` | The starting string. |
| Rules `rules` | string | `F=F[+F]F[-F]F` | One rewrite rule per line in the form `X=replacement`. Several rules for the same character with a leading `(weight)` are chosen randomly in proportion to their weights. |

---

### Line (PCG)

<a id="pcg-line"></a>

`PCG_Line` · category `PCG/generate` · Houdini: Line (SOP)

Creates a straight line with evenly spaced points.

![Line (PCG): input and result](../images/nodes/PCG_Line.png)

Generates a polyline starting at Origin, running along Direction for the given Length, with the given number of points.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated line. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Origin `origin_x` `origin_y` `origin_z` | float | 0, 0, 0 | Start point of the line. |
| Direction `dx` `dy` `dz` | float | 0, 1, 0 | Direction of the line. |
| Length `length` | float [0.0..] | 1 | Length of the line. |
| Points `points` | int [2..] | 2 | Number of points on the line, at least 2. |

---

### Lot Subdivision (PCG)

<a id="pcg-lotsubdivision"></a>

`PCG_LotSubdivision` · category `PCG/generate` · Houdini: Labs Lot Subdivision (SOP)

Cuts polygons such as city blocks into lots by repeated straight cuts.

![Lot Subdivision (PCG): input and result](../images/nodes/PCG_LotSubdivision.png)

Every selected polygon is cut in two by a straight line, each half is cut again, and so on for `Iterations` passes: one pass gives 2 lots, two give 4, three give 8. A lot whose area is below `Minimum Lot Size` is left as it is, so large blocks end up with more lots than small ones.

`Alignment` decides the direction of the cuts. *Bounding Box* cuts across the longer side of the lot's bounding box, so all cuts are parallel to the axes - right for a regular grid of streets. *Longest Edge* cuts perpendicular to the lot's longest edge, so the cuts follow a slanted or irregular block. `Irregularity` moves each cut away from the middle, which gives lots of different sizes.

With `Cluster Lots` on, neighbouring lots of the same block (lots sharing an edge) are joined until `Number of Clusters` remain: the shared edges disappear and the outline stays, giving L-shaped and irregular parcels.

The polygons can be concave, but must be planar and must not intersect themselves. The lots share points along common edges, including where one lot's corner meets the middle of its neighbour's side. Each lot gets the prim attributes `lot` (its number), `block` (the source polygon) and `area`, and the source polygon's own prim attributes. Feed the result to Building Generator (PCG).

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Polygons to cut (blocks). |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | One polygon per lot; polygons outside the group pass through. |
| `report` | STRING | Number of lots and blocks, and the smallest and largest lot area. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Polygons to cut. Empty means all; the others pass through unchanged. |

*Base Settings*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Alignment `alignment` | menu | Bounding Box | Direction of the cuts: Bounding Box (parallel to the axes of the polygon's plane - world X and Z for a horizontal block) or Longest Edge (perpendicular to the lot's longest edge). Options: Bounding Box (`bounding_box`), Longest Edge (`longest_edge`). |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Minimum Lot Size `min_lot_size` | float [0.0..] | 0 | Lots with an area below this are not cut further. |
| Iterations `iterations` | int [0..16] | 3 | Number of cutting passes. Each pass cuts every lot in two. |
| Random Seed `rand_seed` | int [0..] | 0 | Seed of the random cut positions (used when Irregularity is above 0). |

*Shape Settings*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Irregularity `irregularity` | float [0.0..1.0] | 0 | 0 cuts every lot through the middle. Higher values move each cut randomly, up to anywhere in the middle 80% at 1. |
| Cluster Lots `cluster_lots` | toggle | off | Joins neighbouring lots into larger parcels. |
| Number of Clusters `clusters` | int [1..] | 4 | Number of parcels left per block after joining. *Disabled when cluster_lots is off.* |
| Random Seed `cluster_seed` | int [0..] | 0 | Seed of the random choice of which neighbours are joined. *Disabled when cluster_lots is off.* |

**Compared with Houdini**

Corresponds to SideFX Labs Lot Subdivision 2.0 with the same parameters. The exact cut positions and the clustering order are the plugin's own, so the same seed does not give the same lots as Houdini.

---

### Platonic Solids (PCG)

<a id="pcg-platonicsolids"></a>

`PCG_PlatonicSolids` · category `PCG/generate` · Houdini: Platonic Solids (SOP)

Creates a Platonic solid or a soccer ball.

![Platonic Solids (PCG): input and result](../images/nodes/PCG_PlatonicSolids.png)

Generates a tetrahedron, cube, octahedron, dodecahedron, icosahedron or soccer ball (truncated icosahedron) with outward-facing faces and shared points (watertight). Radius is the circumscribed sphere radius. The primitive attribute `sides` stores the number of edges of each face (on the soccer ball, 5 for the black patches and 6 for the white ones). The octahedron and dodecahedron are built as duals, and the soccer ball by truncating the icosahedron at one third of each edge.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated solid. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Solid Type `solid` | menu | Icosahedron | Which solid to create. Options: Tetrahedron (`tetrahedron`), Cube (`cube`), Octahedron (`octahedron`), Dodecahedron (`dodecahedron`), Icosahedron (`icosahedron`), Soccer Ball (`soccer_ball`). |
| Center `center_x` `center_y` `center_z` | float | 0, 0, 0 | Center of the solid. |
| Radius `radius` | float [0.0..] | 1 | Radius of the circumscribed sphere. |

---

### PolyLoft (PCG)

<a id="pcg-polyloft"></a>

`PCG_PolyLoft` · category `PCG/generate` · Houdini: PolyLoft (SOP)

Connects existing curves into a surface or lines using their own points.

![PolyLoft (PCG): input and result](../images/nodes/PCG_PolyLoft.png)

No points are created. *Faces* builds surfaces between adjacent curves: quads when the curves have the same number of points, otherwise triangles zippered by arc length. *Cross Lines* connects the i-th point of each curve into lines across the curves, and *Grid Lines* produces those lines plus the original curves. *Wrap Last to First* also connects the last curve to the first.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Curves to loft between, in primitive order. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The lofted surface or lines. |
| `report` | STRING | Text summary of the operation. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Primitive group pattern selecting the curves to use. Empty means all. |
| Form `form` | menu | Faces | *Faces* creates polygons between the curves; *Cross Lines* creates polylines across them; *Grid Lines* creates a net of cross lines and original curves. Options: Faces (`faces`), Cross Lines (`cross_lines`), Grid Lines (`grid_lines`). |
| Wrap Last to First `wrap` | toggle | off | Connects the last curve back to the first. |
| Keep Original Primitives `keep_original` | toggle | on | Keeps the input curves in the output alongside the new primitives. Not used by Grid Lines, which always includes them. *Hidden when form = grid_lines.* |

---

### PolyWire (PCG)

<a id="pcg-polywire"></a>

`PCG_PolyWire` · category `PCG/generate` · Houdini: PolyWire (SOP), Wireframe (SOP)

Builds tubes along every edge of a curve network, with closed joints at branches.

![PolyWire (PCG): input and result](../images/nodes/PCG_PolyWire.png)

Puts a tube on every edge of the input's polylines and polygons. Unlike Sweep, which works one curve at a time, PolyWire treats the edges as a network: shared points are joined, so branching structures (trees, L-systems, wire frames, road graphs) come out as one connected set of tubes.

The network is cut into chains at ends and junctions; each chain gets a tube with rotation-minimising frames. Junctions and sharp bends get a sphere of the wire radius so branches have no gaps, and open ends get round or flat caps. The radius can come from point attributes (`width` as a diameter, `pscale` as a radius).

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Curves and / or polygons whose edges get wires. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The tubes. |
| `report` | STRING | Chains, joints and the size of the result. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Primitives whose edges get wires. |
| Wire Radius `radius` | float [0.0..] | 0.05 | Tube radius when Radius From is Wire Radius. *Disabled when radius_from ≠ constant.* |
| Radius From `radius_from` | menu | Wire Radius | Constant Wire Radius, or per point from `width` (diameter) or `pscale` (radius). Options: Wire Radius (`constant`), Point width (diameter) (`width`), Point pscale (radius) (`pscale`). |
| Divisions `divisions` | int [3..256] | 8 | Number of sides around each tube. |
| End Caps `end_caps` | menu | Round | How open ends are closed: Round (half sphere), Flat (a polygon) or not at all. Options: Round (`round`), Flat (`flat`), None (`none`). |
| Joint Spheres `joints` | toggle | on | Add spheres at junctions and sharp bends so the tubes meet without gaps. |
| Joint Angle `joint_angle` | float [0.0..180.0] | 45 | Bends sharper than this (in degrees) inside a chain also get a sphere. *Disabled when joints is off.* |
| Carry Point Attributes `carry_attributes` | toggle | on | Copy the curve's point attributes (such as Cd) to the tube points made from each curve point. |

---

### Revolve (PCG)

<a id="pcg-revolve"></a>

`PCG_Revolve` · category `PCG/generate` · Houdini: Revolve (SOP)

Spins a profile curve around an axis to create a surface of revolution.

![Revolve (PCG): input and result](../images/nodes/PCG_Revolve.png)

A full 360 degree revolution does not duplicate the first column of points. Profile points lying on the axis are placed only once, so a half circle becomes a sphere with a single point at each pole and triangles there, with no zero-area faces. A closed profile gives a torus-like surface. For partial revolutions, *End Caps* closes the profile at the ends. A profile drawn from bottom to top on the positive side of the axis produces outward normals; use Reverse Normals otherwise.

When a UV attribute name is given, `uv` is written with u as the fraction of the angle swept and v as the fraction of the profile arc length.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Profile curves to revolve. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The surface of revolution. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Primitive group pattern selecting which curves are revolved. Empty means all. |
| Surface Type `surface` | menu | Quadrilaterals | Builds the surface from quads or from triangles. Options: Quadrilaterals (`quads`), Triangles (`triangles`). |
| Origin `origin_x` `origin_y` `origin_z` | float | 0, 0, 0 | A point on the revolution axis. |
| Direction `axis_x` `axis_y` `axis_z` | float [-1..1] | 0, 1, 0 | Direction of the revolution axis. |
| Start / End Angle `start_angle` `end_angle` | float [-3600..3600] | 0, 360 | Start and end angle of the revolution in degrees. 0 to 360 is a full turn. |
| Divisions `divisions` | int [1..4096] | 16 | Number of divisions around the axis. |
| End Caps `end_caps` | toggle | off | Closes the ends of the surface. Only has an effect when the revolution is less than 360 degrees and the profile is closed. |
| Reverse Normals `reverse` | toggle | off | Flips the surface normals. |
| UV Attribute `uv_attribute` | string | `uv` | Name of the UV attribute to write. Empty means no UVs are written. |

---

### Skin (PCG)

<a id="pcg-skin"></a>

`PCG_Skin` · category `PCG/generate` · Houdini: Skin (SOP)

Skins a surface across a set of cross-section curves.

![Skin (PCG): input and result](../images/nodes/PCG_Skin.png)

Cross sections are sorted by primitive number and a strip of faces is built between each adjacent pair; if the sections themselves are closed the surface also closes around in the U direction. Output can be polygons or a NURBS surface.

Unlike Houdini, which errors when the sections have different point counts, *Auto Resample* (on by default) aligns them automatically, since sections often come from different sources. Turn it off for Houdini's strict behaviour.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | Cross-section curves. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The skinned surface. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Group `group` | string | *(empty)* | Primitive group pattern selecting which curves take part. Empty means all. |
| Output Type `output` | menu | Polygons | Polygon mesh or NURBS surface. Options: Polygons (`polygons`), NURBS Surface (`nurbs`). |
| Connectivity `connectivity` | menu | Quadrilaterals | Builds the polygon surface from quads or triangles. Options: Quadrilaterals (`quads`), Triangles (`triangles`). *Hidden when output = nurbs.* |
| V Wrap `v_wrap` | toggle | off | Connects the last section back to the first. *Hidden when output = nurbs.* |
| Keep Primitives `keep_primitives` | toggle | off | Keeps the input curves in the output. |

*Alignment*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Auto Resample `auto_resample` | toggle | on | Resamples sections with different point counts so they line up. Houdini would raise an error. |
| Resample To `resample_to` | int [0..] | 0 | Point count to resample to. 0 uses the point count of the section that has the most points. |

*NURBS*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use NURBS Opts `use_nurbs_opts` | toggle | off | Enables the V Order parameter for NURBS output. *Hidden when output = polygons.* |
| V Order `v_order` | int [2..11] | 4 | Order of the NURBS surface in the V direction (across sections). *Hidden when output = polygons.* |

*Grouping*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Every N `use_every_n` | toggle | off | Skin only every Nth section instead of all of them. |
| Skin Every N Sections `every_n` | int [2..4096] | 2 | Use every Nth section. |

**Compared with Houdini**

Auto Resample is an addition: Houdini requires all sections to have the same number of points.

---

### Sphere (PCG)

<a id="pcg-sphere"></a>

`PCG_Sphere` · category `PCG/generate` · Houdini: Sphere (SOP)

Creates a sphere as a latitude/longitude mesh or a subdivided icosahedron.

![Sphere (PCG): input and result](../images/nodes/PCG_Sphere.png)

*Polygon Mesh* is a UV sphere with Rows by Columns points and a single point at each pole. *Polygon* is a subdivided icosahedron, whose triangles are uniform in size and which has no poles; each edge is split into Frequency segments for `20 * f^2` triangles. Radii can differ per axis for ellipsoids.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated sphere. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Primitive Type `prim_type` | menu | Polygon Mesh | *Polygon Mesh* is a latitude/longitude sphere; *Polygon* is a subdivided icosahedron. Options: Polygon Mesh (`polygon_mesh`), Polygon (`polygon`). |
| Radius `radius_x` `radius_y` `radius_z` | float [0.0..] | 1, 1, 1 | Radius along X, Y and Z. |
| Center `center_x` `center_y` `center_z` | float | 0, 0, 0 | Center of the sphere. |
| Rotate `rx` `ry` `rz` | float [-3600..3600] | 0, 0, 0 | Rotation in degrees (X, Y, Z). |
| Uniform Scale `radius` | float [0.0..] | 1 | Uniform scale applied to the radii. |
| Orientation `orientation` | menu | Y Axis | The axis the poles point along. Options: Y Axis (`y`), X Axis (`x`), Z Axis (`z`). |
| Frequency `frequency` | int [1..64] | 2 | Number of segments per icosahedron edge, giving `20 * f^2` triangles. *Hidden when prim_type ≠ polygon.* |
| Rows `rows` | int [3..1024] | 16 | Number of points in the latitude direction, including the two poles. *Hidden when prim_type ≠ polygon_mesh.* |
| Columns `cols` | int [3..1024] | 24 | Number of points around the equator. *Hidden when prim_type ≠ polygon_mesh.* |

---

### Sweep (PCG)

<a id="pcg-sweep"></a>

`PCG_Sweep` · category `PCG/generate` · Houdini: Sweep (SOP)

Sweeps a cross section along backbone curves to make tubes, ribbons or custom profiles.

![Sweep (PCG): input and result](../images/nodes/PCG_Sweep.png)

Each backbone curve gets a frame using rotation-minimizing frames, so the section does not twist at bends. The cross section's plane comes from its own principal axis, so sections from Circle, Carve and other nodes work whatever plane they were drawn in. Sections are either built in (round tube, square tube, ribbon) or taken from the second input.

At turns the section is stretched by `1/cos(half turn angle)` so the tube keeps its apparent thickness; Max Stretch limits this at sharp corners. Scale can vary from start to end of the curve and can follow the point `pscale`; rotation options add roll and twisting. Output can be faces, lines (rows or columns) or points. Rows, columns and points have no end caps.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `backbone` | GEOMETRY | Curves to sweep along. |
| `cross` *(optional)* | GEOMETRY | Optional cross-section curves, used when Surface Shape is *Second Input Cross Sections*. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The swept surface. |

**Parameters**

*Surface*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Curve Group `group` | string | *(empty)* | Primitive group pattern selecting which backbone curves are swept. Empty means all. |
| Surface Shape `shape` | menu | Round Tube | Cross-section shape. *Second Input Cross Sections* uses a curve from the cross input; the other options are built in. Options: Round Tube (`round_tube`), Square Tube (`square_tube`), Ribbon (`ribbon`), Second Input Cross Sections (`second_input`). |
| Surface Type `surface_type` | menu | Quadrilaterals | What to build: faces (quads, triangles, alternating triangles), rows (one polyline loop per cross section), columns (polylines along the backbone), both, or points only. Options: Quadrilaterals (`quads`), Triangles (`triangles`), Alternating Triangles (`alternating_triangles`), Rows (`rows`), Columns (`columns`), Rows and Columns (`rows_and_columns`), Points (`points`). |
| Columns `cols` | int [3..512] | 8 | Number of points around a round tube. *Hidden when shape = square_tube } { shape = ribbon.* |
| Radius `radius` | float [0.0..] | 0.1 | Radius of the built-in section. Also used as a fallback round tube when Second Input is selected but no cross section is connected. |

*Surface › End Caps*

| Parameter | Type | Default | Description |
|---|---|---|---|
| End Caps `end_caps` | toggle | off | Closes the ends of the tube. |
| End Cap Type `end_cap_type` | menu | Single Polygon | *Single Polygon* is one n-gon per end. *Grid* fills the end with a quad grid; it needs an even number of section points, otherwise it falls back to a single polygon. Options: Single Polygon (`single_polygon`), Grid (`grid`). *Disabled when end_caps is off.* |
| End Cap Group `cap_group` | string | `endcaps` | Name of the primitive group that receives the end cap polygons. |

*Scale › Scale*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Scale `use_scale` | toggle | off | Enables the scale options. |
| Scale Start / End `scale_start` `scale_end` | float [0.0..] | 1, 1 | Scale at the start and at the end of each backbone, interpolated by arc length. |
| Apply pscale Along Curve `use_pscale` | toggle | on | Multiplies the scale by the `pscale` point attribute of the backbone. This option is only read when Use Scale is on; with Use Scale off, `pscale` is always applied. |

*Rotation › Rotation*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Rotation `use_rotation` | toggle | off | Enables the rotation options. |
| Up Vector `up_x` `up_y` `up_z` | float | 0, 1, 0 | Up vector used to orient the first frame. Needs Use Rotation. |
| Roll `roll` | float [-3600..3600] | 0 | Rotates the cross section around the backbone, in degrees. |
| Full Twists `full_twists` | float [-100..100] | 0 | Number of complete turns the section makes from start to end. |
| Partial Twist `partial_twist` | float [-3600..3600] | 0 | Additional twist from start to end, in degrees. |
| Keep Square to Up Vector `fixed_up` | toggle | off | With Rotation on: every cross section is kept square to the up vector (its first axis horizontal, across the curve), so a ribbon stays level across as the curve climbs and turns -- a road. The rotation-minimizing frame, the default, tilts the section on a curve that turns while it climbs. Where the curve runs along the up vector the rotation-minimizing frame is kept. *Disabled when use_rotation is off.* |

*Cross Sections › Cross Section*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Use Cross Opts `use_cross_opts` | toggle | off | Enables the cross section options. |
| Cross Section Group `cross_group` | string | *(empty)* | Primitive group pattern selecting which curve of the cross input to use (the first in the group). Needs Use Cross Opts. *Hidden when shape ≠ second_input.* |
| Reverse Cross Sections `reverse_cross` | toggle | off | Reverses the point order of the cross section, flipping the face orientation. Needs Use Cross Opts. |

*Cross Sections › Turns*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Stretch Around Turns `stretch_around_turns` | toggle | on | Stretches the section at turns so the thickness looks constant. Without it the inside of a bend is pinched. |
| Max Stretch `max_stretch` | float [1.0..] | 10 | Upper limit of the stretch factor at sharp turns. |

*UVs and Attributes › UV*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Compute UVs `use_uv` | toggle | off | Writes UV coordinates. |
| UV Attribute `uv_attrib` | string | `uv` | Name of the UV attribute. |

**Compared with Houdini**

Also covers the uses of PolyWire and Wireframe (round-tube sweep of curves).

**Tips**

- A circle created with the Circle node makes a good second-input cross section; use Reverse Cross Sections if the faces point inward.

---

### Torus (PCG)

<a id="pcg-torus"></a>

`PCG_Torus` · category `PCG/generate` · Houdini: Torus (SOP)

Creates a torus.

![Torus (PCG): input and result](../images/nodes/PCG_Torus.png)

Rows is the number of segments around the cross section and Columns the number of segments around the main circle. Both directions are periodic, so no duplicate end points are created (a duplicated ring would produce zero-area quads and undefined normals at the seam). This differs from Grid and Tube, where Rows/Columns count points rather than segments. The torus comes with periodic `uv`.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated torus. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Orientation `plane` | menu | ZX Plane | The plane the main circle lies in. Options: ZX Plane (`zx`), XY Plane (`xy`), YZ Plane (`yz`). |
| Radius `radius` `section_radius` | float [0.0..] | 1, 0.3 | Radius of the main circle (first value) and of the cross section (second value). |
| Rows `rows` | int [3..1024] | 12 | Number of segments around the cross section (not points). |
| Columns `cols` | int [3..1024] | 24 | Number of segments around the main circle. |

*Center*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Center `center_x` `center_y` `center_z` | float | 0, 0, 0 | Center of the torus. |

---

### Tree Generator (PCG)

<a id="pcg-treegenerator"></a>

`PCG_TreeGenerator` · category `PCG/generate`

Builds a procedural tree as a game asset: a trunk and branches as tapered tubes, leaves as cards.

A tree to place thousands of times needs to be light, varied by a seed, and ready for an LOD chain. This node grows one in two forms:

- **Broadleaf**: the trunk ends in the crown. From the crown base up, branches leave it in a spiral (golden-angle turns), each at about `Branch Angle` from its parent, curving up and wandering by `Gnarl`; each level is `Length Ratio` of its parent's length, and the last level carries the leaves on its outer part.
- **Conifer**: the trunk runs to the top. Whorls of slightly drooping branches leave it, long at the bottom and short at the top (a cone), with needle sprays (cards) along them.

Branches are tubes with `Sides` around the trunk (fewer on thinner branches), tapered, with a flare at the root; their uv runs in metres (u around, v along), so a tiling bark texture keeps its size. Each leaf is one quad card of about `Leaf Size`, `Leaves` of them in all.

Point attributes: `Cd` (bark colour; leaves darker inside and low in the crown, where less sky reaches), `N` (bark radial; each leaf card's normal bent toward "out of the crown" by `Normal Bend`, so the crown shades as one soft volume instead of a cloud of facets) and `uv`. Prim attributes: `part` (bark / leaf), `material` (M_Bark / M_Leaf) and `level` (0 the trunk, 1.. the branch levels, -1 the leaves).

The same seed gives the same tree. For an LOD chain, decimating cards does little (each is an island of four points), so use a coarser tree of the same seed (one branch level, fewer and larger leaves, three sides) as LOD Create's custom level, and Impostor Textures for the far cards.

The leaf cards' uv runs 0..1 with v along their branch, and `Leaf Material` names their material: Leaf Card Texture with that name as its Prefix draws a twig of leaves or a needle spray to cut them out with (Textures: `alpha = @{material}_alpha`). With Leaf Color white, the cards' `Cd` is the shading (darker inside the crown) and tints the texture (`basecolor_tint`).

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The tree: bark tubes and leaf cards. |
| `report` | STRING | JSON: kind, points, faces, triangles, bark faces, leaf cards, height. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Kind `kind` | menu | Broadleaf | Broadleaf (branching crown) or conifer (a trunk to the top with whorls of branches). Options: Broadleaf (`broadleaf`), Conifer (`conifer`). |

*Shape*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Height `height` | float [0.1..200.0] | 10 | Height of the tree in metres (a conifer's top is exactly here). |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Trunk Radius `trunk_radius` | float [0.005..10.0] | 0.25 | Radius of the trunk at the base (the root flare is 1.25 times this). |
| Crown Base `crown_base` | float [0.0..0.95] | 0.35 | Where the branches start, as a fraction of the height. |
| Crown Width `crown_width` | float [0.1..100.0] | 6 | Diameter of the crown in metres. |

*Branches*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Branch Levels `branch_levels` | int [1..3] | 2 | Broadleaf: levels of branching; the last carries the leaves. |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Branches `branches` | int [1..20] | 5 | Branches per parent and level; for a conifer it sets the number of whorls. |
| Branch Angle `branch_angle` | float [0.0..120.0] | 45 | Angle of a branch from its parent, in degrees. |
| Length Ratio `length_ratio` | float [0.05..1.5] | 0.6 | A child branch's length as a fraction of its parent's. |
| Gnarl `gnarl` | float [0.0..3.0] | 0.3 | How much the branches wander. |

*Leaves*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Leaves `leaves` | int [0..20000] | 300 | Number of leaf cards. |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Leaf Size `leaf_size` | float [0.01..10.0] | 0.7 | Size of a leaf card in metres. |
| Leaf Color `leaf_color` | string | `0.26 0.40 0.13` | Leaf colour, three numbers 0..1 (display values, like Cd). |
| Bark Color `bark_color` | string | `0.24 0.18 0.13` | Bark colour, three numbers 0..1. |

*Detail*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Sides `sides` | int [3..24] | 6 | Sides around the trunk; thinner branches get fewer. |

| Parameter | Type | Default | Description |
|---|---|---|---|
| Normal Bend `normal_bend` | float [0.0..1.0] | 0.8 | How far each leaf card's normal is turned toward out of the crown (0 = the card's own normal). |
| Seed `rand_seed` | int [0..] | 1 | Random seed: another seed, another tree of the same kind. |
| Segments `segments` | int [2..64] | 8 | Rings along the trunk; the branches get proportionally fewer. Lower for a light, distant variant. |

*Leaves*

| Parameter | Type | Default | Description |
|---|---|---|---|
| Leaf Material `leaf_material` | string | `M_Leaf` | The leaf cards' material (M_Leaf by default; for example M_Needle on a conifer), so each kind finds its own leaf texture. |

**Compared with Houdini**

Corresponds to SideFX Labs' tree tools (Tree Trunk / Branch / Leaf generators) or a SpeedTree asset, in one node.

---

### Tube (PCG)

<a id="pcg-tube"></a>

`PCG_Tube` · category `PCG/generate` · Houdini: Tube (SOP)

Creates a tube, cylinder or cone with optional end caps.

![Tube (PCG): input and result](../images/nodes/PCG_Tube.png)

A tube along the chosen axis with separate bottom and top radii (a cone when one is zero). The radius scale multiplies both. Rows and Columns count points: rows along the height and columns around the circumference.

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated tube. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Orientation `orientation` | menu | Y Axis | The axis the tube runs along. Options: Y Axis (`y`), X Axis (`x`), Z Axis (`z`). |
| End Caps `caps` | toggle | on | Closes the ends with caps. |
| Center `center_x` `center_y` `center_z` | float | 0, 0, 0 | Center of the tube. |
| Rotate `rx` `ry` `rz` | float [-3600..3600] | 0, 0, 0 | Rotation in degrees (X, Y, Z). |
| Radius `radius1` `radius2` | float [0.0..] | 1, 1 | Radius at the bottom end (first value) and at the top end (second value). |
| Radius Scale `radius_scale` | float [0.0..] | 1 | Scale applied to both radii. |
| Height `height` | float [0.0..] | 2 | Length of the tube along its axis. |
| Rows `rows` | int [2..1024] | 2 | Number of points along the height. |
| Columns `cols` | int [3..1024] | 16 | Number of points around the circumference. |

---

### Volume (PCG)

<a id="pcg-volume"></a>

`PCG_Volume` · category `PCG/generate` · Houdini: Volume (SOP)

Creates a constant-value volume.

Generates a volume sampled on a grid whose first and last grid points sit on the corners of the box. If the optional bound input is connected, its bounding box (expanded by Bounds Padding) defines the extent instead of Center and Size. A positive Voxel Size computes the resolution as extent divided by voxel size (voxels are cubes); otherwise Resolution is used. *Fog Volume* marks the field as a density (positive inside); when off it is an SDF.

**Inputs**

| Input | Type | Description |
|---|---|---|
| `bound` *(optional)* | GEOMETRY | Optional geometry whose bounding box defines the extent. |

**Outputs**

| Output | Type | Description |
|---|---|---|
| `geo` | GEOMETRY | The generated volume. |

**Parameters**

| Parameter | Type | Default | Description |
|---|---|---|---|
| Name `name` | string | *(empty)* | Name of the volume. |
| Initial Value `value` | float | 0 | Value every voxel is initialized to. |
| Fog Volume `fog` | toggle | off | Marks the volume as a fog (density) field. When off it is an SDF. |
| Center `center_x` `center_y` `center_z` | float | 0, 0, 0 | Center of the volume. Not used when the bound input is connected. |
| Size `size_x` `size_y` `size_z` | float [1e-06..] | 1, 1, 1 | Size of the volume. Not used when the bound input is connected. |
| Voxel Size `voxel_size` | float [0.0..] | 0 | Edge length of the cubic voxels. When greater than 0 the resolution follows from it and Resolution is ignored. |
| Resolution `res_x` `res_y` `res_z` | int [2..1024] | 32, 32, 32 | Number of grid points along X, Y and Z. *Disabled when voxel_size > 0.* |
| Bounds Padding `padding` | float [0.0..] | 0 | Expands the bounding box of the bound input on all sides. Only used when bound is connected. |

---
