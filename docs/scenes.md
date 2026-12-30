# Scene includes and icon layers

**Option tables:** [Include/merge rules](configuration.md#includes-and-merge-rules),
[icon style](configuration.md#icon-style), and [layout](configuration.md#layer-layout).
For parameterized reusable elements and multi-file libraries, see [components](components.md).

[Quick start](../README.md) · [Full schema reference](design.md)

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

Include a scene fragment at the root:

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

**Scene-aware root composition:** root `<<:` merges combine complete scene
fragments, including their ordered layers:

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

See [the complete include example](../examples/include-scene/scene.yaml).

## Icon layers with backgrounds

Icons are native layers, not image URLs. Mix them freely with floorplan images;
**7,447 MDI icons** (font version 7.4.47) are bundled and rendered entirely offline.
The icon name and every `icon_style` value can be a HA Jinja template, with the
same automatic entity/attribute tracking as image layers.

![Examples of rendered icon badges](images/icon-badges.png)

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

A layer must have **exactly one of `source`, `icon`, `frames`, `text`, `shape`, or `group`**.
See [text/drawing/SVG/groups](drawing.md) for the new content types.
See [picture sequences](picture-sequences.md) for multi-image animation. Icons unknown to the bundled
version produce a useful render error and preserve the last good image. Arbitrary
Safe static SVGs are supported through `source`; [local SVG icon packs](icon-packs.md) are also supported through `icon`. Remote icon lookup and browser-only JS packs are not.
See [examples/icon-badges.yaml](../examples/icon-badges.yaml) for a complete scene.



## Reusing definitions across scene files

Root scene merges combine named `templates` libraries before expanding any
instances. Distinct names union; the first included definition wins a duplicate,
and an explicit local definition replaces the whole definition of that name.
See [library composition and ready-to-copy examples](components.md#libraries-across-several-files).
`!param` references survive YAML includes until instance binding, preserving YAML
types without needing anchors across files. Nested styles/ordinary YAML mappings
retain normal shallow merge semantics.
