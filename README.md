# Image Compositor for Home Assistant

<img src="brand/icon.png" alt="Image Compositor icon" width="128">

A Marketplace custom integration for **server-side, state-driven floorplan rendering**.
Stack local images and conditional light overlays, then use the resulting native
Home Assistant `image` and/or `camera` entities in your dashboard.

## Features

- [Advanced editor tools](docs/editor-advanced-tools.md): SVG ID discovery and transformed floorplan
  picking, relative/arc path handles and topology tools, reviewed cross-scene reference
  refactoring, statement-template adjustments and compatible path morphing.

- YAML scenes with Home Assistant **Jinja2** templates and native HA conditions.
- Reusable component templates with required/default parameters, typed `!param`
  substitution, nested groups/slots, instance overrides and multi-file libraries.
- Ordered PNG/JPEG/WebP layers, original per-pixel alpha and layer opacity (0–1).
- Animated GIF/WebP/APNG imports with embedded timing, disposal and transparency.
- Ordered PNG/JPEG/WebP picture sequences with per-picture holds, reverse and ping-pong.
- Cached animation tracks: spinning, pulsing, movement, width and color effects;
  animated WebP image output and looping camera frames, without per-viewer rendering.
- [Visual keyframe timelines](docs/keyframes.md#visual-timeline-editor-052): draggable
  point times, highlighted Jinja values, easing and bounded undo/redo; explicit saves.
- Offline MDI icon badges with dynamic glyphs, colors, backgrounds, borders,
  rotation and independent glyph/background opacity.
- Templated multiline text with local fonts; rectangles, rounded rectangles,
  circles, ellipses, lines, polylines, polygons and arcs for bars/rings.
- Local SVG rasterization, ID-targeted element styling/animation, and nested isolated groups.
  [SVG element controls and runnable example](docs/svg-elements.md).
- CSS-compatible hue rotation (degrees) and saturation multiplier.
- `normal`, `lighten`, `screen`, `multiply`, and `add` blend modes with proper alpha.
- Centered or top-left positioning, pixel/percentage coordinates and width.
- PNG compression 0–9, JPEG quality/background, and lossless or lossy WebP output.
- Separate image/camera resolutions, render duration and optional availability template.
- Optional reduced working-resolution rendering when all enabled outputs are smaller,
  keeping YAML coordinates unchanged (off by default; pixels can differ).
- Automatic dirty-region composition for eligible small changes, with safe full-render
  fallbacks and pixel-identical output.
- Automatic bounded reuse of unchanged static animation backdrops across state updates.
- Pose-based animation-frame/group reuse and pixel-verified encoding reuse for
  PNG/JPEG/WebP, including equivalent animated WebP timelines.
- Bounded persistent asset/layer/group/font caches, normal-blend fast paths and
  detailed read-only rendering/cache metrics. [Performance guide](docs/performance.md).
- Image and Camera checkboxes: enable either or both through HA's authenticated proxies.
- Validated existing-file setup or explicitly create a blank canvas with editor
  enabled, without preparing YAML manually. No existing files are overwritten.
- Per-scene Render now / Reload scene buttons and privacy-conscious diagnostics.
- Static native-grid roots/groups and eligible nested children have measured canvas
  selection, proportional resize and rotation. Child Move handles use local coordinates;
  all transforms remain explicit property drafts, never automatic source rewrites.
- Asset picker for `/local/` and scene-local `assets/` images/SVGs, with explicit
  validated uploads to scene-local assets only. No overwrites or raw SVG previews.
- Guided creation presets for text, MDI icons, existing images/SVGs, eight shapes
  and empty groups; no JSON needed for the initial definition.
- Add concrete objects, duplicate definitions, delete subtrees and reorder siblings
  through a non-destructive structural journal, with preview/confirmed saves.
  Compact redundant structural history with an undoable private preview.
  Reparent with explicit local-coordinate semantics; desktop drag/drop and
  keyboard/mobile destination controls share the same guarded workflow.
- Nested graphical controls support static rotated and sheared groups with stable mappings with local-axis
  movement, resizing, rotation and oriented selection.
- Edit partially clipped static children with a visible move/resize/rotate toolbar,
  including visible descendants of clipped groups.
- Snapshot-bound graphical editing under Jinja-driven parent geometry; stale
  measurements are rejected rather than overwriting expressions.
- [Frozen animation-frame editing](docs/animation-editor.md): choose a timeline
  sample and edit untracked local geometry without changing live playback.
- [Own-templated-object controls](docs/template-adjustments.md): snapshot-based
  editing with explicit, expression-preserving Jinja adjustments.
- Download a flattened effective scene with saved editor changes applied, preserving
  Jinja and conditions without rewriting source files or bundling assets/settings.
- Optional admin visual layout editor: unsaved draft previews, undo/redo, root-anchor
  dragging, search, zoom/grid, keyboard/nudge/numeric controls and guarded overrides
  without rewriting YAML/includes/templates. A resizable left **object tree** shows groups and children with compact rows,
  type icons, highlighted search and selected-object reveal; both sidebars and
  the tree height are resizable. The right-hand **Layer properties & Jinja** inspector
  edits existing roots and nested children: positions/Jinja, variables, appearance,
  content/styles/SVG, conditions and animation, with explicit preview/save/reset.
  A saved-override manager exposes internal values and guarded removal; Find in
  YAML navigates literal ID/include locations and shared component definitions. Separate validated, backed-up **Edit all
  YAML** mode edits every scene property and existing include, with live unsaved
  previews and a source-only/saved-override comparison. All editable code fields
  use HA's native syntax-highlighted editor, completion, search and fullscreen tools. [Setup and controls](docs/editor.md).
- Local light/dark branding with high-DPI assets (HA 2026.3+).
- Immediate dependency-driven updates, burst coalescing, one-minute time/file refresh,
  unchanged-input caching, and reload/render actions.
- Last successful image remains available if a later render fails;
  `render_error` explains the failure. An initial failure leaves it unavailable.

**0.58.1 is an early functional release.** Backend behavior is tested in the isolated
Home Assistant 2025.12 harness. Animation playback has not been smoke-tested on a
live HA/browser dashboard. Camera mode serves cached snapshots or animation
frames; it is not an RTSP, HLS or WebRTC video source.

<!-- ha-marketplace:exclude-start -->
## Installation

Minimum: **Home Assistant 2025.12.0**. This is a **custom repository**, not
listed/approved in the default Marketplace catalog or an official HA integration.

On **Home Assistant 2026.11+**, use **Settings → Marketplace**; it is built in.
On **2026.10 or older**, use HACS instead (subject to this integration's minimum HA version). Do not install HACS on HA 2026.11+.

1. Settings → Marketplace → menu → Custom repositories.
2. Add `https://github.com/abangtor/home-assistant-image-compositor` as **Integration**.
3. Download **Image Compositor**. Restart if requested (required for updates).
4. Either prepare `/config/image_compositor/floorplan.yaml` (example below), or
   choose **Create a new blank scene file** during setup.
5. Settings → Devices & services → Add integration → **Image Compositor**.
6. Enter a name, e.g. `Floorplan`, tick **Image**, **Camera**, or both, and enter
   `image_compositor/floorplan.yaml`.
7. For a blank scene, choose canvas settings and confirm file/helper creation, then
   open the **Image Compositor** sidebar → **Edit objects → Add object**. For existing
   files, review canvas size/layer count and confirm. Missing files, invalid YAML, native
   conditions and Jinja syntax errors are caught before saving. Image sources and
   current template results are checked during rendering.

Manual installation: copy `custom_components/image_compositor` into
`/config/custom_components/`, restart and add the integration.

<!-- ha-marketplace:exclude-end -->

Place images under `/config/www/floorplan/` to use `/local/floorplan/...` sources,
or use paths relative to the scene YAML. Local means **inside your HA server**,
not the browser's filesystem. Local static SVGs use a restricted safe subset;
no external URLs, JS or CSS. Animated GIF/WebP/APNG imports use
[`animated_source`](docs/animated-sources.md); ordinary `source` remains static-only. Generated animation tracks are supported (see below).
Jinja2 is HA's native template language; C++ Inja and `${...}` JS are not supported.

## Configuration reference

**[All configuration options, defaults, units and limits →](docs/configuration.md)**

| Configuration area | Tables |
| --- | --- |
| Helper setup, outputs, resolution and timing | [Setup](docs/configuration.md#setup-and-reconfiguration) · [Configure settings](docs/configuration.md#output-resolution-timing-and-availability) |
| PNG/JPEG/WebP encoding and animation overrides | [Encoding controls](docs/configuration.md#encoding-controls) · [Actual output formats](docs/configuration.md#output-format-rules) |
| Scene YAML and image layers | [Root/canvas](docs/configuration.md#scene-root-and-canvas) · [Layers](docs/configuration.md#layers) · [Layout](docs/configuration.md#layer-layout) |
| Icon backgrounds, borders, colors and opacity | [Every icon-style field](docs/configuration.md#icon-style) |
| Reusable component templates | [Guide and multi-file demo](docs/components.md) · [All options](docs/configuration.md#reusable-component-templates) |
| Text, drawing, SVG and groups | [Guide and runnable demo](docs/drawing.md) · [Option tables](docs/configuration.md#text-layers) |
| Animation and PNG picture sequences | [Timeline](docs/configuration.md#animation-timeline) · [Tracks](docs/configuration.md#animation-tracks) · [Sequence controls](docs/configuration.md#picture-sequence-settings) |
| Templates, conditions and file composition | [Template scope](docs/configuration.md#variables-conditions-and-template-scope) · [Includes/merges](docs/configuration.md#includes-and-merge-rules) |
| Performance and bounded caches | [Caching, timings and benchmark](docs/performance.md) · [Metric fields](docs/configuration.md#render-performance-metrics) |
| Management and troubleshooting | [Buttons/actions](docs/configuration.md#buttons-and-actions) · [Attributes](docs/configuration.md#read-only-entity-attributes) · [Diagnostics](docs/configuration.md#diagnostics) · [Resource limits](docs/configuration.md#resource-limits) |

UI settings belong in **Configure**, scene fields belong in the **YAML file**, and
visibility/tap actions belong in the **dashboard**. They are not interchangeable.
For a full scene combining images, icons, tracks and sequences, see the
[annotated complete example](docs/configuration.md#complete-scene-example).

## Scene example

```yaml
version: 1
canvas:
  width: 1920
  height: 1080
  background: "#00000000"
layers:
  - id: base
    source: /local/floorplan/base.jpeg

  - id: hall_light
    conditions:
      - condition: state
        entity_id: light.hall
        state: "on"
    source: /local/floorplan/hall.red.png
    opacity: >-
      {{ (state_attr('light.hall', 'brightness') | float(0)) / 255 }}
    hue: >-
      {{ (state_attr('light.hall', 'hs_color') or [0, 0])[0] }}
    saturation: >-
      {{ (state_attr('light.hall', 'hs_color') or [0, 100])[1] / 100 }}
    blend_mode: lighten
    layout:
      left: "50%"
      top: "50%"
      width: "100%"
      anchor: center
```

Hue rotates the artwork's existing colors, rather than setting an absolute hue.
Use red overlay artwork as the reference for HA light hue values. For white/color
mode switching, see the [full adapted floorplan example](examples/floorplan.yaml).
Do not use these room entities blindly; replace them with your own.

## Scene guides

- [Complete configuration reference — tables of all options](docs/configuration.md)

- [Split scenes and compose multiple includes](docs/scenes.md#splitting-scenes-with-yaml-includes)
- [Render MDI icons, backgrounds and opacity](docs/scenes.md#icon-layers-with-backgrounds)
- [Turn PNG pictures into an animation](docs/picture-sequences.md) · [Ready-to-copy PNG demo](examples/picture-sequence/scene.yaml)
- [Import animated GIF/WebP/APNG files](docs/animated-sources.md) · [Runnable import demo](examples/animated-import/scene.yaml)
- [Animate icons/images: rotation, pulsing and movement](docs/animation.md) · [Runnable demo](examples/animated-badges.yaml)
- [Full YAML schema and rendering behavior](docs/design.md)
- [Examples](examples/) · [Local icon packs](docs/icon-packs.md) · [Troubleshooting](docs/troubleshooting.md)

## Dashboard

```yaml
type: picture-entity
entity: image.floorplan
show_name: false
show_state: false
```

Use the actual entity IDs shown on the scene device. Tick **Image** to create
`image.floorplan`, **Camera** to create `camera.floorplan`, or both to create both.
They share one coordinator, scene composition and encoding/timing settings.
Each output can have its own resolution. Equal-sized static outputs with the same
encoding reuse bytes; animated image and camera outputs use different encodings.
Each scene also has two management buttons. Rendered icons are pixels, not clickable dashboard controls.

### Animation

Add an `animation` timeline and per-layer `animate` tracks, or a `frames` list of
PNG/JPEG/WebP pictures. Sequences support looping, one-shot, reverse, ping-pong and
per-picture holds, and can be combined with transform tracks. See the
[picture sequence guide](docs/picture-sequences.md). The [animation guide](docs/animation.md)
includes a spinning-fan example, pulse/movement effects, format behavior and limits.
Try [animated-badges.yaml](examples/animated-badges.yaml): it needs no artwork files.
Animated scenes serve WebP from the image entity, JPEG snapshots from the camera,
and loop cached frames with `camera_view: live`. Templates/conditions still follow
HA states; Jinja is not executed per animation frame. Use the chosen static format
for the image when no animated layer is active. Scenes declaring `animation`
keep camera output JPEG even while tracks are inactive. Existing static scenes
without an animation timeline are unchanged.

### Immediate camera display updates

Native HA camera cards in `auto` mode poll still thumbnails roughly every **10
seconds**, even when the integration has already rendered a new image. For prompt
camera updates use the live cached-frame feed:

```yaml
type: picture-entity
entity: camera.floorplan
camera_view: live
show_name: false
show_state: false
```

The feed pushes changed frames as they finish rendering; it does not render on
HTTP requests and is not HLS/RTSP/WebRTC. Each changed frame is flushed twice to
avoid browser MJPEG buffering leaving a quiet floorplan one update behind. JPEG
is the most compatible encoding for live multipart camera feeds; PNG/WebP support
can vary by client. Animated camera clips always use JPEG frames for compatibility.
Image entities need no `camera_view` setting. Cards using a
hard-coded image URL may still cache/poll independently: bind them to the entity.

## Updating scenes

After editing YAML, press **Reload scene** on the scene device, or run
**Developer tools → Actions → `image_compositor.reload`**.
After replacing source images, wait for the periodic refresh (default one minute) or use
`image_compositor.render` to force fresh output immediately.

```yaml
action: image_compositor.reload
data: {}
```

Omit `entry_id` for all loaded scenes; optionally supply a single configuration
entry ID. `render` rerenders without rereading YAML; `reload` rereads and recompiles
YAML, templates and conditions before rendering. Invalid YAML does not replace the
last good output. Check the image's `render_error` attribute and HA logs. A
successful reload/render/refresh clears the active error on both outputs and in
diagnostics; a different new failure replaces the previous message. Historical HA
log entries are not deleted by reloading.

## Configuration interface

**Settings → Devices & services → Image Compositor → Configure** opens two steps.
The [UI option tables](docs/configuration.md#output-resolution-timing-and-availability)
and [encoding table](docs/configuration.md#encoding-controls) list every field,
default and constraint:


1. Tick **Image**, **Camera**, or both under **Output entities**. At least one
   checkbox must stay ticked; saving with neither selected shows a validation
   error. Then choose **PNG/JPEG/WebP**, burst coalescing delay (0–5000 ms) and
   periodic refresh (5–3600 seconds).
   You can also set independent **Image width/height** and **Camera width/height**,
   plus an optional **Availability template** (details below).
2. Encoding controls: static **PNG compression** (0–9, default 6) when applicable,
   plus **quality** (1–100, default 90), **WebP lossless** (default on) and **JPEG /
   animated camera background** (`#RRGGBB`, default black). Animation controls stay
   visible regardless of static format; save to apply automatically.

PNG compression never changes pixels: level 0 is fastest/largest; 9 favors smaller
files at greater CPU cost. PNG and WebP support alpha. JPEG blends transparent
pixels onto the selected background and is always lossy. For lossless WebP, the
quality setting controls compression effort rather than visual fidelity. Active
animations override formats: Image → animated WebP; Camera → JPEG snapshots/frames.
Animation quality/lossless/matte controls are always available in Configure.

Use the integration entry's **⋮ → Reconfigure** to change the scene name or YAML
path. The new scene is validated and summarized before applying. File/name changes
preserve existing entity IDs and customizations.

Changing the checkboxes reloads the scene automatically. Deselected outputs are
**disabled, not deleted**, so selecting them again restores their existing IDs,
names and customizations. HA may show a retained, deselected entity as unavailable.
An entity manually disabled in HA stays disabled; re-enable it on its entity page
if you want to use it. Selecting a new output creates that domain's entity without
renaming the other one.

On upgrade, existing single-output scenes keep their selected image or camera
output. Their legacy setting is converted to the new checkbox list the next time
you save setup/options; no scene YAML changes are required. Older scenes without
an explicit selection still default to Image only. Encoding and timing settings
are preserved (defaults: PNG, compression 6, 250 ms burst delay, 60-second refresh).

Scene devices group selected outputs with **Render now** and **Reload scene**
buttons.
Diagnostics include dimensions, layer count, selected settings, timestamp and
error type—not YAML, entity IDs, image bytes, filesystem paths or template values.
Bundled branding works natively on HA 2026.3+; earlier supported versions may show
a generic integration icon. No upstream brands submission is required.

### Independent output resolutions

Set output dimensions in **Configure**, not the scene YAML. Layout coordinates,
icon sizes and layer positions always use the scene canvas; the final composition
is resized for each selected output. For example, a 1920×1080 canvas can produce
an Image at 1920×1080 and a Camera at 960×540:

- **Image width / height:** `0` / `0` (native canvas size).
- **Camera width / height:** `960` / `0` (height inferred to keep aspect ratio).

Both axes `0` use native size. One axis `0` infers that axis. Setting both axes
forces that exact size and can stretch the result. Dimensions, including inferred
ones, must be ≤4096 per side and ≤16 megapixels. Upscaling is supported but does
not add detail. Separate sizes add resizing/encoding work, not another layer
composition. Both use the same format/quality; the live camera feed uses the
camera resolution too. Defaults preserve existing scene output sizes.

For smaller outputs, **Configure → Render at output resolution (experimental)**
can avoid full native composition. It is **off by default** because raster rounding,
text and thin strokes can look different. All selected outputs must be smaller;
a native image plus a small camera still composes at native size. YAML stays in
scene units. See [working-resolution rules and metrics](docs/performance.md#optional-output-resolution-rendering).

### Rendering time attribute

Both outputs expose **`render_time`**, a floating-point number in **seconds** for
the last successful render (the whole clip for animations): source checks/read/decode, layer composition, output
resizing and encoding of all selected sizes. Outputs also show actual width/height, encoded
byte size and sequence counts. It excludes HA template evaluation,
queue waiting and browser delivery. Both entities report the same total duration.
Unchanged cached refreshes keep the original duration/timestamp, not a near-zero
cache lookup time. A failed render retains the last good duration with its frame.
Home Assistant hides extra state attributes while an entity is unavailable.

### Optional availability template

Set `availability_template` at the scene YAML root (0.59.0+):

```yaml
availability_template: >-
  {{ is_state('input_boolean.floorplan_enabled', 'on')
     and has_value('sensor.floorplan_data') }}
```

For multiple conditions (0.60.0+), all entries must pass by default. Set
`availability_mode: or` (0.61.0+) to accept any true entry:

```yaml
availability_template:
  - "{{ has_value('sensor.floorplan_data') }}"
  - "{{ not is_state('input_boolean.maintenance', 'on') }}"
```

Use `availability_mode: and` for all entries (the default). Runtime errors count
as false entries and are reported; an OR gate can still pass via another entry.

Lists support `!include`, `!include_dir_merge_list` and additive scene-root merge
composition. See [availability lists](docs/configuration.md#availability-lists-and-composition-0600).

Or enter HA Jinja in **Configure → Availability template**:

```jinja
{{ is_state('input_boolean.floorplan_enabled', 'on')
   and has_value('sensor.floorplan_data') }}
```

Non-empty UI text overrides YAML. A blank UI field uses YAML if present; with
neither set, there is no additional availability restriction. Reload the scene
after YAML edits. Boolean conversion follows
HA template rules (true, nonzero numbers, `on`, `yes`, `enable` mean available). False makes
both outputs unavailable and pauses rendering; no stale bytes are served. The
last good frame stays in memory and may be reused after availability returns.
There must still be a successful frame before either output can be available.
Template runtime errors also make the scene unavailable and are logged; fix the
template to recover. Referenced entities/attributes are watched automatically,
including while unavailable. Time-dependent checks use periodic refresh. The
template uses HA helpers directly, not scene/layer variables. Render/Reload
buttons do not bypass this gate. Existing scenes remain unrestricted by default.

## Updates, performance and limits

The integration watches native condition entities and the entities/domains read
by HA Jinja templates, including indirect entity IDs and attribute-only changes
such as brightness, hue and color mode. Dependencies are rebuilt per snapshot.
Unrelated house entities do not request renders. `watch_entities` adds explicit
extra dependencies; it never limits automatic discovery. Broad templates and
opaque device/integration conditions safely fall back to wider state watching.

The **first relevant event renders immediately**, without waiting for periodic
refresh or a trailing debounce timer. Changes during composition are drained
immediately afterwards; an already-superseded snapshot is not published. A single
worker serializes/coalesces updates. The configurable cooldown only batches
follow-up bursts after a completed render; use 0 ms to remove that cooldown.
Rendering/encoding still takes time—especially for large scenes or high
compression. Unchanged resolved fields and file metadata reuse cached output.
Versioned entity-picture URLs invalidate caches in cards that use that attribute.
Time templates and file changes still use the configured periodic refresh;
YAML edits require `reload`. Animation playback uses cached encoded frames; it does
not drive state events, repeated source decoding or per-viewer composition. See
[animation resource limits](docs/animation.md#limits-and-attributes) before using
large canvases or high frame rates.

Image I/O, decode, composition and output encoding run off the event loop, serialized
per scene. Limits: 4096 pixels per canvas/output/resized-layer side, 16 MP per
canvas/source/output/resized image,
128 layers, 32 MiB per source, 128 MiB source bytes and 128 MP combined decoded/
resized layers per render; 1 MiB YAML. Assets and symlinks cannot escape `/config`;
`/local/` assets are confined more tightly to `/config/www`. Remove legacy
`?version=...` cache busters from source filenames.

See [all option tables](docs/configuration.md), [schema and architecture](docs/design.md),
[CONTRIBUTING.md](CONTRIBUTING.md)
and [CHANGELOG.md](CHANGELOG.md). Licensed under [MIT](LICENSE); bundled icons retain their
[upstream licenses](THIRD_PARTY_NOTICES.md).

## Marketplace and legacy HACS

See [Marketplace compatibility](docs/MARKETPLACE.md) for store migration,
update behavior, and publishing references.
