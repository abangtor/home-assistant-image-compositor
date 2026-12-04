# Image Compositor for Home Assistant

<img src="brand/icon.png" alt="Image Compositor icon" width="128">

A HACS custom integration for **server-side, state-driven floorplan rendering**.
Stack local images and conditional light overlays, then use the resulting native
Home Assistant `image` or still-image `camera` entity in your dashboard.

## Features

- YAML scenes with Home Assistant **Jinja2** templates and native HA conditions.
- Ordered PNG/JPEG/WebP layers, original per-pixel alpha and layer opacity (0–1).
- Offline MDI icon badges with dynamic glyphs, colors, backgrounds, borders,
  rotation and independent glyph/background opacity.
- CSS-compatible hue rotation (degrees) and saturation multiplier.
- `normal`, `lighten`, `screen`, `multiply`, and `add` blend modes with proper alpha.
- Centered or top-left positioning, pixel/percentage coordinates and width.
- PNG compression 0–9, JPEG quality/background, and lossless or lossy WebP output.
- Selectable image or still-camera entity through HA's authenticated proxy.
- Validated setup with scene summary, editable settings and reconfiguration.
- Per-scene Render now / Reload scene buttons and privacy-conscious diagnostics.
- Local light/dark branding with high-DPI assets (HA 2026.3+).
- Immediate dependency-driven updates, burst coalescing, one-minute time/file refresh,
  unchanged-input caching, and reload/render actions.
- Last successful image remains available if a later render fails;
  `render_error` explains the failure. An initial failure leaves it unavailable.

**0.3.3 is an early functional release.** Tested in the isolated Home Assistant
2025.12 test harness, not yet installed/smoke-tested on a live HA instance.
Camera mode serves cached still images; it is not an RTSP, HLS or WebRTC video source.

## Installation

Minimum: **Home Assistant 2025.12.0**. This is a HACS **custom repository**, not
listed/approved in the default HACS catalog or an official HA integration.

1. HACS → ⋮ → Custom repositories.
2. Add `https://github.com/abangtor/home-assistant-image-compositor` as **Integration**.
3. Download **Image Compositor**, then restart Home Assistant.
4. Create `/config/image_compositor/floorplan.yaml` (example below).
5. Settings → Devices & services → Add integration → **Image Compositor**.
6. Enter a name, e.g. `Floorplan`, select image or camera output, and enter
   `image_compositor/floorplan.yaml`.
7. Review canvas size/layer count and confirm. Missing files, invalid YAML, native
   conditions and Jinja syntax errors are caught before saving. Image sources and
   current template results are checked during rendering.

Manual installation: copy `custom_components/image_compositor` into
`/config/custom_components/`, restart and add the integration.

Place images under `/config/www/floorplan/` to use `/local/floorplan/...` sources,
or use paths relative to the scene YAML. Local means **inside your HA server**,
not the browser's filesystem. No external URLs, SVGs, animations, JS or CSS.
Jinja2 is HA's native template language; C++ Inja and `${...}` JS are not supported.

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

## Splitting scenes with YAML includes

Home Assistant-style `!include` tags are supported, including nested includes:

```yaml
# /config/image_compositor/scene.yaml
version: 1
canvas: {width: 1038, height: 584, background: '#00000000'}
variables: !include variables.yaml
layers: !include layers.yaml
```

```yaml
# /config/image_compositor/layers.yaml — a LIST, not a second scene document
- id: hall_icon
  icon: mdi:lightbulb
  icon_style: !include styles/hall.yaml
  layout: {left: '58%', top: '40%'}
```

```yaml
# /config/image_compositor/styles/hall.yaml
size: 32
color: '#ffc107'
background: '#203050cc'
```

Supported tags:

- `!include file.yaml`: insert that file's YAML value (mapping/list/scalar).
- `!include_dir_list folder`: one list item per `.yaml`/`.yml` file; each file
  should be a single layer mapping when used for `layers`.
- `!include_dir_merge_list folder`: combine files containing layer **lists**.
- `!include_dir_named folder`: mapping keyed by filename stem; duplicate stems
  are rejected rather than silently overwritten.
- `!include_dir_merge_named folder`: merge mapping files; later sorted files
  override earlier keys. Useful for splitting `variables`.

Paths resolve relative to the file containing each include. Canonical paths and
symlinks must stay within HA's configuration directory. Directory tags recurse
in sorted relative-path order, skip hidden entries and `secrets.yaml`, and do not
follow symlink directories. A single `!include` can explicitly name any readable
YAML file within the configuration root. Remote URLs and Python tags are rejected;
`!secret`/`!env_var` are not supported.

### Multiple includes and mapping merges

Your reported root-mapping syntax is supported:

```yaml
version: 1
canvas: {width: 1038, height: 584, background: '#00000000'}
<<: !include res/floorplan-base.yaml
```

Merge several mappings using a single YAML merge list (flow-style lists work too):

```yaml
<<:
  - !include res/base.yaml
  - !include res/fallbacks.yaml
```

**Scene-aware root composition (0.3.3+):** root `<<:` merges now combine complete
scene fragments rather than losing all but one `layers` value:

```yaml
version: 1
canvas: {width: 1038, height: 584, background: '#00000000'}
<<:
  - !include res/floorplan-base.yaml
  - !include res/floorplan-icons-overlay-base.yaml
```

- Included `layers` lists concatenate in include order: base first, overlay above.
- Included `variables` mappings combine recursively, preserving declaration order.
  Earlier includes win conflicting variable values; explicit local variables
  override individual keys without discarding other included variables.
- Included and local `watch_entities` lists are combined without duplicates.
- Explicit local `version`/`canvas` and other ordinary keys retain YAML precedence.
  A local `layers:` value deliberately **replaces** the composed included layers.
- Nested style/other non-scene mapping merges remain standard, shallow YAML merges.
  This root scene composition is intentionally an integration feature, not plain
  YAML behavior. Duplicate layer IDs still fail with a clear error.

You can also combine files containing layer lists directly:

```yaml
layers:
  - !include res/lights.yaml
  - !include res/icons.yaml
  - !include res/single-room-icon.yaml
```

Each layer include may contain one layer mapping or a list of layers. Their layers
are concatenated in order, preserving draw order and duplicate-ID checks. Nested
layer lists are limited to 16 levels/4096 visited items, with 128 final layers.
Merge includes accept mappings or lists of mappings; scalars and invalid list
members fail with a useful error. All original confinement/budget checks apply.

Expansion happens **before scene validation**. `layers: !include layers.yaml`
expects a list; `layers: [!include layer.yaml]` expects a single-layer mapping.
At `layers:`, nested lists from multiple explicit includes are concatenated in
order. A complete scene document is not a layer: include layer mappings/lists,
not another scene's version/canvas/layers wrapper. YAML anchors remain local to
each document; they cannot refer across files. Both `icon_style: !include ...`
and `icon_style: {<<: !include ..., color: red}` are supported.
Asset `source` paths still resolve relative to the **main scene file**, not the
included fragment; `/local/...` paths are unchanged.

Limits: 1 MiB per document, 4 MiB total, 256 document reads/include references,
16 document levels and 4096 scanned directory entries per load. Cycles, missing
files, wrong list/mapping types and escapes fail with a render/setup error; the
last good image remains available. Edit any include, then press **Reload scene**.

See [the complete include example](examples/include-scene/scene.yaml).

## Icon layers with backgrounds

Icons are native layers, not image URLs. Mix them freely with floorplan images;
**7,447 MDI icons** (font version 7.4.47) are bundled and rendered entirely offline.
The icon name and every `icon_style` value can be a HA Jinja template, with the
same automatic entity/attribute tracking as image layers.

![Examples of rendered icon badges](docs/images/icon-badges.png)

```yaml
# Add this to your scene's layers list, after the floorplan images.
- id: hall_icon
  icon: "{{ 'mdi:lightbulb-on' if is_state('light.hall', 'on') else 'mdi:lightbulb-off' }}"
  opacity: 0.9                     # Whole badge: glyph + background + border
  icon_style:
    size: 32                       # Glyph box in pixels
    padding: 10                    # Badge becomes 52 × 52 pixels
    color: "{{ '#ffcc00' if is_state('light.hall', 'on') else '#ffffff' }}"
    opacity: 1                     # Glyph only
    background: '#203050cc'         # Color can include its own alpha
    background_opacity: 0.8         # Multiplies background color alpha
    shape: rounded_rectangle       # circle, rectangle, rounded_rectangle, none
    border_radius: 10
    border_color: '#ffffff80'
    border_width: 1
    rotation: 0                    # Clockwise degrees; glyph only
  layout:
    left: '25%'
    top: '40%'
    anchor: center
```

Omit `layout.width` to keep a badge at its native size; use a pixel/percentage
width to scale it. Image layers keep their existing 100%-width default. Colors
accept CSS color names or `#RRGGBB`/`#RRGGBBAA` strings. `shape: none` draws just the
glyph, keeping its padding transparent. Layer opacity, hue, saturation, blend
modes and conditions also work on the complete badge. Use `blend_mode: normal`
(the default) when a background should cover the floorplan rather than lighten it.

A layer must have **exactly one of `source` or `icon`**. Icons unknown to the bundled
version produce a useful render error and preserve the last good image. Arbitrary
SVGs, remote icon lookups and custom icon packs are not supported.
See [examples/icon-badges.yaml](examples/icon-badges.yaml) for a complete scene.

### Dashboard

```yaml
type: picture-entity
entity: image.floorplan
show_name: false
show_state: false
```

Use the actual entity ID created by your chosen integration name. In camera mode,
use `entity: camera.floorplan` instead. The integration only creates one output
entity per scene, plus its two management buttons.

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
can vary by client. Image entities need no `camera_view` setting. Cards using a
hard-coded image URL may still cache/poll independently: bind them to the entity.

### Updating scenes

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
last good output. Check the image's `render_error` attribute and HA logs.

## Configuration interface

**Settings → Devices & services → Image Compositor → Configure** opens two steps:

1. Choose **Image** or **Camera**, the **PNG/JPEG/WebP** encoding, burst coalescing delay
   (0–5000 ms) and periodic refresh (5–3600 seconds).
2. Format-specific controls: **PNG compression** (0–9, default 6), or **quality**
   (1–100, default 90). JPEG also offers a `#RRGGBB` background color (default black);
   WebP offers a lossless switch (default on). Save to apply automatically.

PNG compression never changes pixels: level 0 is fastest/largest; 9 favors smaller
files at greater CPU cost. PNG and WebP support alpha. JPEG blends transparent
pixels onto the selected background and is always lossy. For lossless WebP, the
quality setting controls compression effort rather than visual fidelity.

Use the integration entry's **⋮ → Reconfigure** to change the scene name or YAML
path. The new scene is validated and summarized before applying. File/name changes
preserve entity identity **unless you switch output entity type**. Switching between
image and camera removes the old output entity and creates the new domain entity;
update dashboards/automations that reference the previous ID. Switching back does
not restore customizations of the removed entity. Existing 0.1.0 scenes keep image,
PNG, compression 6, 250 ms debounce and 60-second refresh without migration.

Scene devices group the output with **Render now** and **Reload scene** buttons.
Diagnostics include dimensions, layer count, selected settings, timestamp and
error type—not YAML, entity IDs, image bytes, filesystem paths or template values.
Bundled branding works natively on HA 2026.3+; earlier supported versions may show
a generic integration icon. No upstream brands submission is required.

## Performance and limits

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
YAML edits require `reload`.

Image I/O, decode, composition and PNG encoding run off the event loop, serialized
per scene. Limits: 4096 pixels per dimension, 16 MP canvas/source/resized image,
128 layers, 32 MiB per source, 128 MiB source bytes and 128 MP combined decoded/
resized layers per render; 1 MiB YAML. Assets and symlinks cannot escape `/config`;
`/local/` assets are confined more tightly to `/config/www`. Remove legacy
`?version=...` cache busters from source filenames.

See [schema and architecture](docs/design.md), [CONTRIBUTING.md](CONTRIBUTING.md)
and [CHANGELOG.md](CHANGELOG.md). Licensed under [MIT](LICENSE); bundled icons retain their
[upstream licenses](THIRD_PARTY_NOTICES.md).
