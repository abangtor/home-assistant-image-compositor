# Text, drawing, SVG and groups

Available in **0.8.0**. Existing scenes need no changes. See the complete tables:
[text](configuration.md#text-layers), [shapes](configuration.md#basic-drawing),
[SVG](configuration.md#svg-sources), [groups](configuration.md#groups).

The [complete demo](../examples/drawing-and-groups.yaml) combines a two-line label,
a sensor-driven progress bar, an arc progress ring and a rotating SVG inside two
groups. Copy **both** that YAML and [svg-blades.svg](../examples/svg-blades.svg)
to the same directory under `/config/image_compositor/`, then add the YAML as a
scene. Replace `sensor.demo_progress` with your percentage sensor. Without it, the
demo defaults to 25%. No extra PNG assets or browser card plugins are needed.

## Text

```yaml
- id: room_temperature
  text: "{{ states('sensor.office_temperature') }} °C"
  text_style:
    size: 24
    color: '#ffffff'
    padding: 6
    background: '#20252ecc'
  layout: {left: '50%', top: '20%'}
```

Use explicit `\n` in a double-quoted string or YAML `|-` for multiple lines.
Alignment aligns the lines within the text's auto-sized box; `layout` positions
that box. Font size is in scene pixels before optional layer/group/output scaling.
The built-in Pillow font covers basic Latin text; for other scripts or a specific
appearance, set `text_style.font` to your own local `.ttf`/`.otf` font. Font shaping
and character support depend on Pillow and the selected font. There is no HTML,
Markdown, automatic word wrap, ellipsis or browser CSS rendering.

## Shapes replace special-purpose progress helpers

A bar is a background rectangle plus a foreground rectangle with templated width:

```yaml
- id: battery_bar
  shape: rectangle
  shape_style:
    width: "{{ 200 * ([0, [100, states('sensor.battery') | float(0)] | min] | max) / 100 }}"
    height: 12
    fill: '#22ccaa'
  layout: {left: 20, top: 100, anchor: top_left}
```

Zero width/height renders transparent instead of failing. Shape dimensions and
points are **numeric local pixels**, not percentages. Percentage positioning
belongs in `layout`. A foreground bar should use `anchor: top_left` so its left
edge stays fixed as progress changes. An arc uses `start: -90` and a templated
`end` to start at twelve o'clock; angles increase clockwise. A full ring uses a
360-degree sweep. Set `stroke` and a nonzero `stroke_width` for lines and arcs.
The demo hides its foreground arc at zero to avoid drawing a zero-angle stroke.

## SVG

```yaml
- id: blades
  source: /local/icons/fan-blades.svg
  layout: {width: 48}
  animate:
    rotation: {from: 0, to: 360}
```

Add a root `animation` timeline when using tracks. SVG artwork is rasterized by
`resvg-py` at the requested width (the largest endpoint for width animation), with
alpha intact, then passed through normal composition. `layout.width: auto` uses
its viewBox/intrinsic width. Unchanged scene/file inputs reuse the complete cached
output; duplicate SVG paths at the same requested size rasterize once per render.
The dependency supplies wheels for common Linux glibc and musl HA platforms; it
does not require installing Cairo or running a browser.

This is a **safe static SVG subset**, not an embedded browser. Supported: paths,
rectangles, circles, ellipses, lines, polylines/polygons, groups, transforms,
gradients, clipping, alpha and presentation attributes. Only local `url(#id)`
references are permitted. Use plain SVG exports with presentation attributes.
Scripts, event handlers, embedded images, `<use>`, stylesheets/`style`, filters,
foreign objects, SVG text/fonts, animation elements and external resources are
rejected. Convert SVG text to paths or add a compositor text layer instead.
DTD/entities and non-declaration processing instructions are rejected too.
Embedded CSS/SMIL animation does not run. Existing compositor tracks animate the
**whole SVG layer**. For ID-targeted transforms/paint, use
[`svg_elements`](svg-elements.md). Path morphing remains unsupported. MDI icons
still use the bundled icon font, not this SVG path.

## Groups

```yaml
- id: room
  opacity: 0.8
  group:
    width: 120
    height: 80
    layers:
      - id: room_background
        shape: rounded_rectangle
        shape_style: {width: 120, height: 80, fill: '#203040'}
      - id: room_title
        text: Office
        text_style: {size: 20}
  layout: {left: '50%', top: '50%'}
```

A group is an isolated transparent local canvas, **not** YAML include flattening.
Children draw in list order; `50%` means the center of the group's width/height.
Outside pixels are clipped. The group's layout positions/scales the finished
canvas in its parent. Group opacity, hue, saturation, blend and rotation apply
**once after children are composited**. Its blend mode acts on the parent scene;
child blend modes operate only against earlier children in that isolated group.
Rotation retains the existing fixed footprint: add transparent space if corners
must not clip.

Groups may nest eight levels. The 128-layer limit counts groups and children;
IDs remain globally unique. Group variables inherit scene/outer-group variables
and flow down to children; child overrides do not leak to siblings. Parent and
child conditions both apply. Text/source templates inside hidden groups are not
rendered, but conditions and variable definitions are still inspected to maintain
state dependencies. All ordinary tracks work on groups and/or children, using the
same root timeline. Static group contents are reused across animation frames.
Each group and its children contribute to existing pixel/work budgets, so keep
local canvases close to the actual content size.


## Reuse a badge instead of copying it

Groups, text, shapes and SVG layers can all be bodies of a [reusable component](components.md).
Declare named parameters/defaults in root `templates`, then instantiate with
`template`/`parameters`. Typed `!param` can insert geometry, style maps or whole
child lists. Nested component IDs are namespaced automatically. The shared-library
example includes a group with icon, caption, progress bar and optional child slots.
