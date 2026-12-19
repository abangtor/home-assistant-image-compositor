# SVG element styling and animation

Use `svg_elements` on a normal local `.svg` **source** layer. It targets existing
SVG IDs, not CSS selectors. Source files still use the safe SVG subset; embedded
CSS/SMIL/JavaScript is neither enabled nor executed.

Copy the entire [runnable example directory](../examples/svg-elements) under
`/config/image_compositor/`, then configure its `scene.yaml`. It spins the blades
and changes their color while leaving the housing and hub stationary.

```yaml
version: 1
canvas: {width: 240, height: 160}
animation: {duration: 2, fps: 12}
layers:
  - id: fan
    source: fan.svg
    layout: {width: 120}
    svg_elements:
      blades:
        origin: [50, 50]
        animate:
          rotation: {from: 0, to: 360}
```

The file must contain exactly one element with `id="blades"`. Missing or duplicate
target IDs fail, including when opacity/scale would hide the target. Supported
targets: `g`, `path`, `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`.
Root `svg`, definitions, gradient stops, clipping definitions and text are not
targets in this version. Unrelated duplicate IDs are not newly rejected.

## Configuration

`svg_elements` is an optional mapping of **1–32 literal target IDs** to control
mappings. IDs start with an ASCII letter/underscore, followed by up to 127 word,
period or hyphen characters. Use it only with `source`; the resolved file must be
`.svg`. It is not valid with `icon`, `animated_source`, `frames` or `group` itself.
A group's source-SVG children can have their own element controls.

| Field inside each target | Default when omitted | Values / units | Static and animated? |
| --- | --- | --- | --- |
| `origin` | `[0, 0]` | Exactly two numeric coordinates, each ±1000000, in SVG parent user units; no percentages. | Static; individual coordinates may be Jinja. |
| `rotation` | `0` extra degrees | Finite ±1000000 degrees, clockwise. | Both |
| `translate_x`, `translate_y` | `0` extra translation | Finite ±1000000 SVG parent user units. | Both |
| `scale_x`, `scale_y` | `1` extra scale | Finite `0–100`; zero hides that axis, negative mirroring unsupported. | Both |
| `opacity` | Original SVG attribute/inheritance | Finite `0–1`; overrides the target's own opacity, not ancestor opacity. | Both |
| `fill`, `stroke` | Original SVG paint/inheritance | Pillow-supported color names or hex RGB/RGBA. Static `none` allowed; `none`, paint URLs and `currentColor` are not color-track endpoints. | Both |
| `stroke_dashoffset` | Original SVG attribute | Finite ±1000000 SVG user units. Requires a dashed stroke in the source to show a moving dash pattern. | Both |
| `animate` | `{}` | Tracks for the nine properties above, excluding `origin`. | Endpoint values may be Jinja; names/structure are literal. |

Each track uses `from`/`to` or `keyframes` (0.51), plus `easing` (`linear`,
`ease_in_out` or `step`, default `linear`) and `ping_pong` (default `false`).
[Keyframe options and per-segment timing](keyframes.md) match ordinary layer tracks.
Numeric booleans/NaN/infinity are rejected. Color endpoints interpolate rounded
sRGB byte channels and alpha, not perceptual/linear-light colors. Static values
are overridden by a track on the same property.

Static overrides alone need no root timeline. Any nonempty element track requires
root `animation`, even inside a conditional/group/component. It uses that clock:
looping samples use `i/N`, one-shot samples include the ending pose. HA Jinja is
resolved once per state snapshot, never per animation frame. Layer conditions,
variables, reusable component parameters and normal YAML include/merge behavior
remain available. IDs themselves are not templated.

## Coordinates and rendering order

Original SVG transforms remain untouched. Added transforms use an outer wrapper:
**original element transform → extra scale around origin → extra rotation around
origin → extra translation → ancestor transforms**. Thus `origin` is in the
**target's parent coordinate system**, commonly viewBox units for a root-level
group. It is not an automatically computed bounding-box center. Nested ancestor
and descendant targets follow normal SVG transform/paint inheritance semantics.

Paint overrides replace only the selected element's own attributes. A group's
fill is inherited only by children that do not specify their own fill. Group
opacity still multiplies descendant alpha. SVG sibling order, clip paths and
unmodified elements stay in place. Whole-layer layout/opacity/rotation/filter
tracks apply afterward to the rasterized SVG, as before.

SVG coordinates do not change when the compositor projects a scene to reduced
working resolution. Output dimensions change the raster target, not the SVG
viewBox or element coordinate system. Source `layout.width: auto` uses intrinsic
SVG width before any later output resizing; an explicit width can reduce cost.

## Caching, limits and compatibility

Each changed SVG pose is rasterized by `resvg-py`, not rotated as a single bitmap.
This can cost more than whole-layer tracks, especially for large/complex SVGs.
Small icons are the intended starting point. Identical poses within a build share
rasterization. Validated variant bundles use the existing accounted 32 MiB asset
LRU; metadata, bindings, raster width and sampled timeline invalidate them. Native
frame/output reuse and static-backdrop reuse continue to work. No new UI options
or cache-size increase. The internal pose lookup uses bounded hashed keys.

| Limit | Applies to |
| --- | --- |
| 2 MiB XML / 10000 elements / 32 nesting levels | Original SVG and every generated pose, including added transform wrappers. Leave nesting headroom. |
| 1–32 targeted IDs per layer | Finite, typed controls only; arbitrary XML attributes/element insertion are not user options. |
| ≤16 MP per raster / ≤4096 per axis | Existing SVG raster limits. |
| ≤64 MP across sampled SVG variants per layer | Before output resizing; static-only controls have one variant. Repeated poses count conservatively. |
| ≤128 MP combined decoded/prepared scene pixels | Generated variants contribute alongside normal sources/imports. Layer/source/work/output/encoded-cache limits still apply. |
| Source confinement and validation | Normal local path/metadata checks before reuse; generated markup is revalidated before rasterization. |

Forced rendering clears caches; reload rereads the SVG scene/includes; failed
updates retain the last-good output. SVG-generated poses are **not** counted as
picture-sequence inputs in `sequence_layers` / `sequence_frames`. Image animation
outputs animated WebP; live cameras play cached JPEG frames. No path morphing,
SVG text animation, CSS/SMIL execution or internal click
handlers. Live HA/browser playback still needs testing on your installation.


## Guided static style inspector (0.55)

In **Properties → Conditions & animation → Visual keyframe timeline**, choose
**Timeline target → SVG #id**, then expand **SVG origin & static styling**.
Targets can be added with [Manage SVG target definitions](keyframes.md#manage-svg-target-definitions-054).
These fields edit control definitions, not SVG XML. Static controls do not require
an animation timeline; nonempty tracks still do. No new integration settings.

| Field / control | When unset / reset | Units / accepted values |
| --- | --- | --- |
| Origin X, Y | Each displays0 when origin omitted; Reset removes entire origin pair, renderer defaults to[0,0] | Target parent's SVG user coordinates, finite ±1000000 or Jinja. Editing one retains the other's raw value/Jinja. Empty coordinate is an invalid draft, not zero. |
| Rotation |0 extra rotation | Finite ±1000000 degrees clockwise or Jinja; original transform preserved. |
| Translate X, Y |0 extra translation | Finite ±1000000 parent SVG user units or Jinja, not screen pixels/percentages. |
| Scale X, Y |1 extra scale |0–100 or Jinja;0 hides that axis, no negative mirroring. |
| Opacity | Original target opacity/inheritance |0–1 or Jinja; parent opacity still multiplies. |
| Fill, Stroke | Original SVG paint/inheritance | Raw supported color name, RGB/RGBA hex, static `none`, or Jinja. No paint URLs/currentColor. `none` is static-only, not a color-track point. |
| Dash offset | Original stroke-dashoffset | Finite ±1000000 SVG units or Jinja; source needs a dashed stroke for visible movement. |
| Blank optional value | Removes that static attribute | Applies to nine fields above except origin coordinates. Does not remove its animation track. |
| Remove SVG … override | Explicitly unsets selected static attribute | Reveals source SVG attribute/inheritance or transform defaults, **not the YAML control value**. No confirmation needed until ordinary Save properties. |
| Reset SVG origin to[0,0] | Unsets control origin | Resets both coordinates; does not change source transforms or tracks. |
| Preview / Save properties | Explicit actions only | Current source/state/pose checks, value validation, resource limits and Save confirmation remain. No automatic template evaluation, file writes or helper updates on typing. |

All fields use HA's native highlighted/Jinja editor (plain-text fallback if missing).
Finite numeric literals become numbers; other raw strings/Jinja are preserved.
Empty/invalid origin, nonfinite values, invalid colors or out-of-range values remain
editable drafts; Preview/Save validation rejects them and retains the last successful
live output. Value-editor history is isolated per target/layer/reload. No color picker
or automatic SVG bounding-box pivot is provided.

Tracks take precedence over static controls on the same property. Static values are
retained for when a track is removed. Static styling does not change timeline-local
undo history, and timeline Undo does not undo static style edits. Restore all YAML
properties through **Restore properties from YAML**, or explicitly discard drafts;
per-attribute buttons remove effective static controls instead. Raw Content/animation/
full-patch editors stay disabled while visual timeline is open; close it to use JSON.
Other target IDs, source artwork, original transforms and includes stay untouched.


## Advanced tools (0.56)

SVG ID discovery/source-space picking, exact static reference refactoring across the
current YAML graph, local statement-template graphical adjustments and compatible
path-data editing/morphing are available in bounded forms.
[Complete controls, defaults, budgets, backup/rollback behavior and limitations](editor-advanced-tools.md).


## Graphical path-point editing (0.57)

The selected SVG target's static `path_data` now has a local-coordinate point canvas
for all literal SVG commands, including relative/smooth commands and arcs. Mouse/touch, numeric fields, Bézier guides,
keyboard and bounded undo operate on a private draft. Explicit Apply transfers it
to properties; Preview/Save remain separate. Arc parameters and confirmed topology
tools are available. No Jinja baking, source-file writes or automatic keyframe insertion.
[Complete controls, defaults, limits and remaining scope](editor-advanced-tools.md#graphical-path-point-canvas-057).


## Expanded path, picking and reference tools (0.58)

All literal SVG commands now support local graphical editing, including relative
coordinates, H/V constraints, smooth curves and arc endpoints/radii. Confirmed,
undoable topology tools insert/delete/convert segments without source XML writes.
Pick SVG parts on the saved floorplan through the actual render pipeline. Asset
refactoring can include registered editor-enabled scene graphs and reviewed
variable/default/Jinja literal references. Both scope options default off; ambiguous
shared includes/computed paths are never guessed. Original asset retained, backups
and explicit Apply required.
[Complete control tables, limits and safety boundaries](editor-advanced-tools.md).
