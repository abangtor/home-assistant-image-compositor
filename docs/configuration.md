# Complete configuration reference

This reference describes **all integration-owned configuration fields in 0.7.2**.
Defaults and limits are checked against the implementation, not inferred from
Lovelace syntax. `/config` means your HA configuration directory (the actual path
can differ on Container installs); paths are on the HA server, not your browser.
MP means **1,000,000 pixels**; MiB means **1,048,576 bytes**.

## Contents

- [Where settings belong](#where-settings-belong)
- [Setup and reconfiguration](#setup-and-reconfiguration)
- [Output, resolution, timing and availability](#output-resolution-timing-and-availability)
- [Encoding controls](#encoding-controls)
- [Scene root and canvas](#scene-root-and-canvas)
- [Layers](#layers)
- [Layer layout](#layer-layout)
- [Icon style](#icon-style)
- [Animation timeline](#animation-timeline)
- [Animation tracks](#animation-tracks)
- [Picture sequence settings](#picture-sequence-settings)
- [Variables, conditions and template scope](#variables-conditions-and-template-scope)
- [Includes and merge rules](#includes-and-merge-rules)
- [Output format rules](#output-format-rules)
- [Buttons and actions](#buttons-and-actions)
- [Read-only entity attributes](#read-only-entity-attributes)
- [Diagnostics](#diagnostics)
- [Resource limits](#resource-limits)
- [Unsupported and commonly confused fields](#unsupported-and-commonly-confused-fields)
- [Complete scene example](#complete-scene-example)

## Where settings belong

| Location | What belongs here | How changes apply |
| --- | --- | --- |
| Add integration / entry **⋮ → Reconfigure** | Scene name, YAML file, output checkboxes. | Validate and confirm the scene; reconfiguration reloads the entry. |
| Entry **Configure** | Output checkboxes, output resolutions, timing, availability, encoding. | Finish both screens; saved options reload the entry automatically. |
| Scene YAML under `/config/` | Canvas, variables, conditions, layers, icon styling, timeline, tracks and sequences. | **Reload scene** button or `image_compositor.reload`. |
| Source PNG/JPEG/WebP files | Artwork and picture-sequence inputs. | Periodic refresh, relevant state refresh, or **Render now**. No YAML reload is needed if paths are unchanged. |
| Dashboard card | Entity reference, `camera_view`, visibility, tap/navigation overlays. | Save the dashboard. These are **not** scene fields. |
| Integration Python code | Updates installed through HACS/manual installation. | Restart HA. Reload scene rereads YAML, not Python code. |

**Do not put UI settings such as `entity_types`, `quality`, `image_width` or
`availability_template` in scene YAML.** Unknown scene fields are rejected.
The integration is UI-configured: do not add an `image_compositor:` stanza to
`configuration.yaml`. The keys shown in the UI tables are storage/diagnostic
names for reference, not instructions to edit HA's internal config-entry storage.

In the YAML tables, `layers[]` means “each item in the layers list”; it is not a
literal key. **Required** means no default is supplied. A missing parent mapping
is allowed only when the parent row says it is optional.

## Setup and reconfiguration

| Option / UI label | Type | Default | Behavior and restrictions |
| --- | --- | --- | --- |
| `name` — Scene name | Text | `Floorplan` | Nonblank after trimming. Names the logical scene device and new output entities. Renaming an existing scene preserves registered entity IDs. |
| `scene_file` — Scene YAML file | Text path | `image_compositor/floorplan.yaml` | Relative to HA's config directory, e.g. `/config/image_compositor/floorplan.yaml`. Must already exist and end in `.yaml`/`.yml`; no absolute paths, `..`, URLs, backslashes or NULs. The same normalized scene-file path cannot be configured twice. Not templated. |
| `entity_types` — Output entities | Checkbox list | `[image]` | Select `image`, `camera`, or both; at least one is required. Both outputs share composition/clip caching, but have independent resolutions. Also editable in Configure. |
| `entity_type` — legacy setting | Single text value | Legacy fallback: `image` | **No new UI field.** Older entries used `image` or `camera`. It is read only when `entity_types` is absent, and removed when the selection is next saved. Do not add it to scene YAML. |

Setup checks YAML, native condition configuration, Jinja syntax, timeline and
sequence structure before confirmation. Source files, generated icon values and
current template results are checked when rendering. The summary shows the
canvas, layer count, declared timeline and number of input sequence pictures;
conditions can mean fewer layers are active at runtime.

Deselecting an existing output disables its registry entry instead of deleting
IDs, names or customizations. Selecting it again clears integration-owned disables.
An entity **manually disabled by you** stays disabled until you enable it on its
entity page. Buttons remain on the scene device regardless of the selected output.

## Output, resolution, timing and availability

Set these in **Configure → Output and rendering settings**.

| Option / UI label | Type and units | Default | Behavior and restrictions |
| --- | --- | --- | --- |
| `entity_types` — Output entities | List of checkbox values | `[image]` for new entries | `image`, `camera`, or both. At least one; existing entries retain their selection. See setup notes above. |
| `output_format` — Image format | Enum | `png` | `png`, `jpeg`, `webp` for **static** output. Animation can override it; see the [format matrix](#output-format-rules). |
| `image_width` — Image width | Whole pixels | `0` | `0–4096`. Width of the cached image-entity output, not the scene coordinate space. See zero-axis rules below. |
| `image_height` — Image height | Whole pixels | `0` | `0–4096`; independent of camera size. Resolved size must fit 16 MP and 4096 per side. |
| `camera_width` — Camera width | Whole pixels | `0` | `0–4096`. Applies to cached camera snapshots **and** animation stream frames. |
| `camera_height` — Camera height | Whole pixels | `0` | `0–4096`; independent of image size. Resolved size must fit 16 MP and 4096 per side. |
| `debounce_ms` — Burst coalescing delay | Number, milliseconds; UI step 50 | `250` | `0–5000`. The first relevant state change renders immediately. This cooldown batches follow-up bursts; changes arriving during rendering are drained afterwards. `0` removes the cooldown. It is **not** animation FPS or a delay before every update. |
| `refresh_interval` — Periodic refresh interval | Number, seconds; UI step 1 | `60` | `5–3600`. Rechecks time-based templates/conditions and source files. Does not reread YAML. There is no `0`/disabled-periodic setting. |
| `availability_template` — Availability template | Optional HA template text | Blank | Blank adds no gate. Otherwise HA boolean conversion decides availability: false **or a runtime error** makes both outputs unavailable, stops serving bytes and pauses composition/encoding. Last-good data stays cached. Uses HA globals, **not** scene/layer variables. Referenced entities remain watched while unavailable. |

### Zero-axis and coordinate rules

| Width / height setting | Result |
| --- | --- |
| `0` / `0` | Use the scene canvas size. |
| Positive / `0` | Infer height from the canvas aspect ratio. |
| `0` / positive | Infer width from the canvas aspect ratio. |
| Both positive | Force exactly that size; a different aspect ratio **stretches** the completed scene. |

Inferred dimensions must also fit 4096 per side / 16 MP. Output dimensions do not
change `canvas`, layer positions, icon sizes or track coordinates. Upscaling is
allowed but adds no detail. Some HA thumbnail/card paths may resize previews
again; the entity's `output_width`/`output_height` describe **cached** dimensions.

Example settings for a 1920×1080 canvas: image `0`/`0`, camera `960`/`0` gives
1920×1080 image output and 960×540 camera output. For animation, smaller output
sizes do **not** bypass the separate native-canvas frame budget.

Example availability text, pasted into the **UI field**, not scene YAML:

```jinja
{{ is_state('input_boolean.floorplan_enabled', 'on')
   and has_value('sensor.floorplan_data') }}
```

True/nonzero numbers and HA's true-like text values (`on`, `yes`, `enable`, etc.)
are truthy; false/zero/unknown text is not. A successful picture is still required
before either output can be available. Availability does not hide a dashboard
card: card visibility is a separate dashboard setting. Reload can read/validate
YAML while the gate is false, but Render/Reload do not bypass the render gate.

## Encoding controls

The second Configure screen always shows quality, WebP lossless and JPEG matte,
including when static PNG is selected. Only PNG compression is PNG-specific.

| Option / UI label | Type | Default | Behavior and restrictions |
| --- | --- | --- | --- |
| `png_compression` — PNG compression level | Whole-number slider | `6` | `0–9`. Static PNG only: `0` is fastest/largest; `9` spends more CPU for smaller files. Never changes pixels or alpha. |
| `quality` — Quality / WebP lossless effort | Whole-number slider | `90` | `1–100`. JPEG and lossy WebP: visual quality. Lossless WebP: compression effort, **not** image fidelity. Shared by image/camera output and animation encoders; ignored by static PNG. |
| `webp_lossless` — Lossless WebP | Boolean | `true` | Applies to static and animated WebP. `true` preserves RGB/alpha; `false` enables lossy RGB compression. No effect on PNG or JPEG. |
| `jpeg_background` — JPEG / animated camera background | Color text | `#000000` | Exactly `#RRGGBB`. Transparent pixels are flattened over this matte before JPEG encoding, including animated camera frames. Not a replacement for `canvas.background`; no effect on PNG/WebP output. |

There is one shared encoding configuration per scene, **not** separate image and
camera quality settings. JPEG cannot preserve transparency; PNG and WebP can.
See [output format rules](#output-format-rules) for when each encoder is used.

## Scene root and canvas

These fields belong in the scene YAML.

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `version` | Integer | **Required** | No | Exactly `1`; not a boolean. This is the scene schema version, **not** the integration release version. |
| `canvas` | Mapping | **Required** | No | Native composition size and background. Supply both required dimensions, including when overriding an included canvas. |
| `canvas.width` | Integer pixels | **Required** | No | `1–4096`; width × height ≤16 MP. |
| `canvas.height` | Integer pixels | **Required** | No | `1–4096`; width × height ≤16 MP. |
| `canvas.background` | Hex color | `#00000000` | No | `#RRGGBB` or `#RRGGBBAA`; the last pair is alpha. Quote `#` colors in YAML. Unlike icon colors, named colors and CSS expressions are not accepted here. |
| `variables` | Mapping | `{}` | Scalar values only | Scene-wide values, evaluated in declaration order. Literal lists/maps are allowed, but nested template strings inside them are not recursively rendered. |
| `watch_entities` | List of entity-ID strings | `[]` | No | **Adds** explicit state/attribute dependencies to automatic discovery; does not restrict it. No wildcards, file paths or polling configuration here. |
| `animation` | Mapping | Absent | No | Optional scene timeline. Required if any layer defines nonempty `animate` tracks or a `frames` sequence, even if its condition is currently false. A timeline alone does not create animated image output. |
| `layers` | Ordered list | **Required** | No | `0–128` layers, drawn bottom to top. Empty is valid and renders only the background. IDs must be unique across the complete expanded scene, including inactive layers. |

Do not move output-specific resolution into this mapping. For example,
`canvas: {width: 1038, height: 584}` fixes the coordinate system; Configure can
then deliver a smaller camera image without changing the scene layout.

## Layers

Each row below is a field inside one `layers` item. **Exactly one** of `source`,
`icon`, or `frames` must be present on that item.

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].id` | String | **Required** | No | Unique, nonempty identifier, 1–128 characters. It is a layer identifier, not an HA entity ID. |
| `layers[].source` | Local path | None | Yes | One static PNG/JPEG/WebP file. `/local/a.png` means `/config/www/a.png`; other relative paths start at the **main scene file's** directory. No remote URLs, absolute paths other than `/local/`, queries or fragments. Animated containers are rejected. |
| `layers[].icon` | `mdi:` name | None | Yes | Bundled MDI 7.4.47 icon, e.g. `mdi:fan`. No remote/custom icon packs; unknown names fail rendering. |
| `layers[].frames` | List of 2–120 local paths | None | Individual paths | Ordered static picture sequence. Same path rules as `source`; pictures must share EXIF-oriented dimensions. The list itself is not a Jinja expression. Requires a root timeline. |
| `layers[].sequence` | Mapping | See sequence defaults | No | Valid **only** with `frames`; mode, reverse, per-picture holds and sampling guard. |
| `layers[].icon_style` | Mapping | See icon defaults | Individual values | Valid **only** with `icon`; use actual style keys below, not arbitrary CSS. |
| `layers[].variables` | Mapping | `{}` | Scalar values only | Layer-local values evaluated over the scene variables; local names shadow scene names. Do not propagate to sibling layers. Evaluated **before** that layer's conditions. |
| `layers[].conditions` | HA condition list | `[]` | HA condition rules | Implicit AND; all must pass for the layer to render. Use native HA condition syntax (`entity_id`, not Lovelace `entity`). Content/source fields resolve only after conditions pass. |
| `layers[].opacity` | Number | `1` | Yes | `0–1` for the **complete** layer. Multiplies original per-pixel alpha, including glyph/background/border on icons. `0.5`, not `50%`. |
| `layers[].rotation` | Degrees | `0` | Yes | Clockwise rotation of the **whole** layer after sizing; normalized modulo 360. Fixed footprint, so corners can clip. Use transparent padding in artwork. |
| `layers[].hue` | Degrees | `0` | Yes | CSS-compatible hue rotation, modulo 360. Rotates existing colors; it is not an absolute light hue setter. Red reference artwork matches HA HS hue conventions. Does not change alpha. |
| `layers[].saturation` | Multiplier | `1` | Yes | `0–100`; `0` is grayscale, `1` unchanged, `2` double saturation. Not a percentage string. Does not change alpha. |
| `layers[].blend_mode` | Enum | `normal` | No | `normal`, `lighten`, `screen`, `multiply`, `add`; see below. |
| `layers[].layout` | Mapping | See layout defaults | Position/width values | Position and width in the native canvas coordinate space. |
| `layers[].animate` | Mapping of tracks | Absent | Endpoints only | Overrides selected layer/layout properties over the root timeline. Can be combined with `source`, `icon` **or** `frames`. Only the seven properties below are valid. |

| `blend_mode` value | RGB blend before source-over alpha composition |
| --- | --- |
| `normal` | Use source RGB. |
| `lighten` | Channel-wise maximum of source and background. Useful for rendered light overlays. |
| `screen` | `1 - (1 - background) × (1 - source)` in normalized RGB. |
| `multiply` | Background × source. |
| `add` | Background + source, clamped at 1. |

All modes respect source alpha and layer opacity. Color filtering/blending uses
sRGB channel values, not a linear-light/HDR renderer. A missing/invalid **active**
source rejects the complete render and retains the previous good frame/clip;
it does not silently omit the bad layer. Opacity `0` still resolves and validates
content; use conditions to skip a layer entirely.

## Layer layout

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].layout.left` | Pixels or percentage string | `50%` | Yes | Horizontal anchor position; percentages use canvas width. Negative/out-of-canvas coordinates are allowed and clipped. |
| `layers[].layout.top` | Pixels or percentage string | `50%` | Yes | Vertical anchor position; percentages use canvas height. |
| `layers[].layout.width` | Pixels, percentage string or `auto` | Images/sequences: `100%`; icons: `auto` | Yes | Percentages use **canvas width**, not source width. Height follows source aspect ratio. `auto` preserves native raster/badge size. Resolved width must round to ≥1 and be ≤4096; resized height ≤4096 and area ≤16 MP. |
| `layers[].layout.anchor` | Enum | `center` | No | `center`: `left`/`top` locate the layer's center. `top_left`: they locate its upper-left corner. |

Pixels are plain numbers (`120`), percentages are strings (`'25%'`). Do not use
`120px`, `vw`, `height`, CSS transforms or a `style` mapping. Output resizing
happens after composition; a 50%-width layer is still 50% of the **native canvas**.

## Icon style

All options below are **individually templatable** and valid only on icon layers.
Sizes are native badge pixels before `layout.width` or final output resizing.
The square badge side is rounded glyph size + twice rounded padding.

| Option | Type | Default | Behavior / restrictions |
| --- | --- | --- | --- |
| `layers[].icon_style.size` | Number, pixels | `32` | Glyph box, `1–512`, rounded to a whole pixel. |
| `layers[].icon_style.padding` | Number, pixels | `8` | Transparent/background space around glyph, `0–256`, rounded to whole pixels. A size-32, padding-8 badge is 48×48. |
| `layers[].icon_style.color` | Color text | `#ffffff` | Glyph color. Pillow-supported CSS color names or hex colors; `#RRGGBB` / `#RRGGBBAA` are recommended. No HA theme `var(--...)` resolution. |
| `layers[].icon_style.opacity` | Number | `1` | `0–1`; **glyph only**, multiplied by its color alpha. Does not dim the background/border. |
| `layers[].icon_style.background` | Color text | `#20252ecc` | Badge background, including optional color alpha. Use `#00000000` for transparent color, or `shape: none` for no background/border. |
| `layers[].icon_style.background_opacity` | Number | `1` | `0–1`; multiplies background color alpha. Does not change glyph opacity or independently control the border. |
| `layers[].icon_style.shape` | Enum | `circle` | `circle`, `rectangle`, `rounded_rectangle`, `none`. `none` keeps padding but does not draw background or border. |
| `layers[].icon_style.border_color` | Color text | `#00000000` | Outline color; alpha respected. Applies when border width >0 and shape is not `none`. |
| `layers[].icon_style.border_width` | Number, pixels | `0` | `0` through half the native badge side. Rounded at the anti-alias drawing scale. |
| `layers[].icon_style.border_radius` | Number, pixels | `8` | `0–512`, clamped to half the badge side; used by `rounded_rectangle`. Not a CSS percentage. |
| `layers[].icon_style.rotation` | Degrees | `0` | Clockwise **glyph-only** rotation, modulo 360; fitted into the glyph box. Unlike whole-layer `rotation`, the background does not rotate. |

Colors are strings, not HA RGB lists. Quote hex colors in YAML. `color: '#ffcc0080'`, glyph `opacity: 0.5` and outer
layer `opacity: 0.5` multiply together; they do not override each other. Styling
fields are still validated even if a shape makes some of them visually irrelevant.

## Animation timeline

Set a root `animation` mapping when using tracks or picture sequences.

| Option | Type | Default when parent present | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `animation.duration` | Number, seconds | `2` | No | `0.1–10`; full cached scene-clip duration, not per-picture hold time. |
| `animation.fps` | Integer, nominal samples/second | `12` | No | `1–30`, including 24/30 FPS. Output count is `ceil(duration × fps)` and must be `2–120`. Other pixel/work/cache limits still apply. |
| `animation.loop` | Boolean | `true` | No | Repeat the completed clip. `false`: animated WebP plays once; camera live holds the last sampled frame. Camera snapshots still use the first frame. |

Each output frame gets a rounded-millisecond hold; total holds equal rounded
clip duration. Effective `animation_fps` can differ slightly from nominal FPS.
At 30 FPS, four seconds reaches the 120-frame cap; at 24 FPS, five seconds does.
A two-second 1920×1080 clip at 24 FPS exceeds the **native 64 MP** frame budget,
even though 48 frames is below the count cap. Lowering only output dimensions
does not fix that native-canvas limit.

All tracks and sequences share this scene clock. Clips rebuild when relevant
state/template/file inputs change; HTTP requests and playback ticks never invoke
the renderer. Unchanged cached refreshes do not reset camera playback. Each live
viewer has its own playback clock; opening/reloading an image card can restart
its WebP playback.

## Animation tracks

Each key inside `layers[].animate` has its own track mapping:

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].animate.<property>.from` | Number or coordinate string | **Required** | Yes | Starting value; percentages only for `left`, `top`, `width`. |
| `layers[].animate.<property>.to` | Number or coordinate string | **Required** | Yes | Ending value; same units/constraints as the chosen property. |
| `layers[].animate.<property>.easing` | Enum | `linear` | No | `linear` or `ease_in_out` (cosine easing). |
| `layers[].animate.<property>.ping_pong` | Boolean | `false` | No | Use one full scene duration for from → to → from. Without it, looping movement can jump back to its start. |

| Supported property | Target and units |
| --- | --- |
| `layers[].animate.rotation` | Whole-layer clockwise degrees, not glyph-only icon rotation. |
| `layers[].animate.opacity` | Whole-layer opacity; both endpoints must be `0–1`. |
| `layers[].animate.left` | Layout horizontal coordinate: pixels / canvas-width percentages. |
| `layers[].animate.top` | Layout vertical coordinate: pixels / canvas-height percentages. |
| `layers[].animate.width` | Layer width: positive pixels / canvas-width percentages (not `auto`); endpoints ≤4096 resolved pixels. Aspect/dimension limits apply too. Resizes original artwork, not a shrunken intermediate. |
| `layers[].animate.hue` | Hue rotation in degrees. Use, for example, `350 → 370` for a short forward path across zero. |
| `layers[].animate.saturation` | Saturation multiplier; endpoints `0–100`. |

A track overrides its property's static value. Other static values remain in
force. Endpoints resolve **once per state snapshot** with scene/layer variables;
there is no per-frame Jinja. Repeating transform clips omit a duplicate end frame;
one-shot transforms include the final endpoint. Picture sequences use discrete
frame-start selection instead. Arbitrary keyframes, per-layer timeline offsets,
`icon_style` subproperty tracks and custom easing functions are not implemented.

## Picture sequence settings

Use `frames` for **2–120 static PNG/JPEG/WebP paths** and optionally add `sequence`.
All pictures in a sequence must share width/height after EXIF orientation. Lists
are explicit, not globs; individual paths can be templated. Matching dimensions
prevent frame-to-frame jumps; pad/crop artwork to a common canvas if necessary.

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].sequence.mode` | Enum | `loop` | No | `loop`, `once`, `ping_pong`. Without custom holds, one source cycle fills the scene duration. With custom holds, loop repeats the source cycle; once clamps to its final picture. Ping-pong reflects order without duplicated turning points. |
| `layers[].sequence.reverse` | Boolean | `false` | No | Reverse the initial picture order; works with every mode. Holds stay attached to original picture positions. |
| `layers[].sequence.durations` | List of numbers, milliseconds | Unset: uniform cycle | No | One `1–10000` ms value per original picture; list length must equal `frames` length. Defines a source cycle, **not** root clip duration. Timed cycles are resampled at root FPS. |
| `layers[].sequence.allow_frame_skip` | Boolean | `false` | No | By default, reject a timeline that never samples one or more source-list positions. `true` explicitly permits dropping them. All listed files are still validated/decoded and count toward source limits. |

`sequence.mode: once` does **not** disable root clip repetition. Set root
`animation.loop: false` to play only once overall. For four pictures, ping-pong
order is `1, 2, 3, 4, 3, 2` before the next cycle returns to 1. Reflected interior
pictures reuse their original holds. Root clip repetition resets the source
cycle; choose a whole number of timed source cycles for a seamless repeat.

A `frames` layer can also have normal opacity, conditions, blend/layout/color
settings and transform tracks. There is no implicit crossfade or morph between
pictures. See the [sequence guide and ready-to-copy assets](picture-sequences.md).

## Variables, conditions and template scope

| Field category | Template behavior |
| --- | --- |
| Scene/layer `variables` | Scalar template values evaluate in declaration order. Literal dictionaries/lists remain data; nested template strings are not recursively evaluated. |
| Layer `source`, `icon`, each `frames` path | Render individually after layer conditions pass; automatic dependencies include the entities/attributes they read. |
| Layer `opacity`, `rotation`, `hue`, `saturation` | Scalar HA Jinja allowed; numeric bounds apply to the result. Booleans, NaN and infinity are rejected as numeric values. |
| Every `icon_style` value | Individually templated, including colors and shape. Result must satisfy its style rule. |
| Layout `left`, `top`, `width` | Individually templated; result is a number, percentage string, or `auto` for width. |
| Track `from` / `to` | Individually templated once per snapshot; results then interpolate numerically in the worker. |
| Layer `conditions` | Native HA condition configuration; HA's template conditions can use scene/layer variables. The list implicitly ANDs; nested `and`, `or`, `not` are supported. |
| Availability template | Separate UI setting using HA globals only. Evaluates before scene/layer variables, even while unavailable. |
| Canvas, IDs, watch list, blend mode, anchor, root timeline, sequence settings, easing/ping-pong | Not templated. Do not use Jinja to generate YAML structure or expect a second template pass. |

Layer variables evaluate **before** that layer's conditions, so conditions cannot
guard errors in those variable expressions. Use safe defaults such as `float(0)`
and `(state_attr('light.hall', 'hs_color') or [0, 0])` where appropriate. Syntax
in scalar template-capable fields is checked at setup even on inactive layers;
current values and asset files are checked when the layer becomes active.

Conditions use **backend HA syntax**, not frontend `picture-elements` syntax:

```yaml
conditions:
  - condition: state
    entity_id: light.hall
    state: 'on'
```

Use `condition: not` around a backend state condition to negate it; do not copy
Lovelace `entity:` / `state_not:` fields. HA's own [condition documentation](https://www.home-assistant.io/docs/scripts/conditions/)
is the reference for the nested native condition types/options; the compositor
passes them to HA rather than defining another condition language.

## Includes and merge rules

Expansion happens before schema/template validation. Include paths are relative
to the file containing the tag; symlinks/canonical paths must stay under `/config`.
This is different from artwork paths, which remain relative to the **main scene**.
Use relative include paths for portable scenes. Directory tags read `.yaml`/`.yml`
files recursively in sorted relative-path order, skip hidden entries and
`secrets.yaml`, and do not follow symlink directories. They parse YAML files, not PNG picture lists; skipped filenames still count toward
the directory-entry budget.

| Tag / syntax | Result and restrictions |
| --- | --- |
| `!include file.yaml` | Insert that file's YAML value; caller must expect that mapping/list/scalar. Supports nested includes. |
| `!include_dir_list folder` | A list with one value per YAML file. For `layers`, each file should hold a layer mapping; layer-list flattening is also supported. |
| `!include_dir_merge_list folder` | Concatenate YAML files that each contain a list. Non-list documents fail. |
| `!include_dir_named folder` | Mapping keyed by filename stem. Duplicate stems fail, including duplicates in different subfolders. |
| `!include_dir_merge_named folder` | Merge YAML mapping files; later sorted files win duplicate keys. Non-mapping files fail. |
| Root `<<: !include scene.yaml` / root `<<: [!include a.yaml, !include b.yaml]` | Compose full scene fragments. Included layers concatenate in declared order; included variables combine recursively (earlier values win, local keys override); watched entities union. |
| Explicit local `layers:` alongside root `<<:` | **Replaces**, not appends to, included layers. Omit the local key to preserve root-composed layers. |
| Nested style/ordinary `<<:` | Normal shallow YAML merge semantics: explicit local keys win; earlier merge-list mappings win conflicts. Not recursive scene composition. |
| `layers: [!include lights.yaml, !include icons.yaml]` | Flatten included single-layer mappings/layer lists in order. A full scene document is not itself a layer. |
| `frames: !include frames.yaml` | Included file must be a list of path strings, not a scene or layer document. |

Anchors are local to each YAML document. Unknown tags, Python objects, `!secret`
and `!env_var` are unsupported. An explicit single include can name a readable
file skipped by directory tags, provided it remains inside `/config`; directory
filtering is not a security boundary. See [include examples](scenes.md#splitting-scenes-with-yaml-includes)
and the limits below.

## Output format rules

| Scene state | Image entity | Camera snapshot | Camera live feed |
| --- | --- | --- | --- |
| No root `animation` | Configured PNG/JPEG/WebP | Configured PNG/JPEG/WebP | Cached still frames in that format; JPEG has the broadest client compatibility. |
| Root `animation`, but no active dynamic layer | Configured static format | JPEG | JPEG still frames; does not create a running clip just because a timeline is declared. |
| Active tracks or picture sequences | Animated WebP, regardless of static format | First cached JPEG frame | Paced cached JPEG frames; repeat/hold follows root `loop`. |

Changed cached frames push immediately to live clients. Idle streams use a
15-second heartbeat without rendering; animation playback uses clip frame holds.
Neither is controlled by the periodic file/time `refresh_interval`.

Both outputs share quality/encoding settings and compose each sample once; they
can use different resolutions. Alpha survives PNG/WebP output; JPEG flattens it
over `jpeg_background`. No HLS, RTSP or WebRTC feature is advertised.

Use a native entity-bound dashboard card. Camera animation needs:

```yaml
type: picture-entity
entity: camera.your_scene
camera_view: live
show_name: false
show_state: false
```

`camera_view: auto` polls thumbnails independently (roughly 10 seconds in native
HA cards) and is not animation playback. Image entities need no `camera_view`.
Custom cards/browsers can cache or handle animated WebP differently. Backend
proxy/stream behavior is tested; live dashboard playback still needs verification
on your installation. Do not infer browser delivery from a successful render alone.

## Buttons and actions

| Control | YAML reload? | Asset render? | Target / behavior |
| --- | --- | --- | --- |
| **Reload scene** button | Yes, including includes/conditions/templates | Forced, unless availability blocks composition | One scene device. Button entity ID depends on your entry/registry name. |
| **Render now** button | Does not request YAML reload | Forced | One scene; rereads source artwork. A previously failed/pending scene load can still be retried. |
| `image_compositor.reload` | Yes | Forced | Optional `entry_id`; omit for all loaded scene entries. |
| `image_compositor.render` | Does not request YAML reload | Forced | Same optional targeting; does not bypass availability. |

| Action field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `entry_id` | Text | Omitted | **Config-entry ID**, not `image.*`/`camera.*` entity ID. Omit for all loaded entries; use a device's button when you want an easy per-scene target. |

```yaml
action: image_compositor.reload
data: {}
```

Multi-entry actions process sequentially and stop if an entry fails; earlier
successful entries are not rolled back. A successful update clears current
`render_error` / diagnostic `error_type`, including cached recovery. A new failure
replaces the previous message and retains the last-good frame/clip. Old HA logs
or previous UI error toasts are historical records, not erased by Reload scene.

## Read-only entity attributes

These are **outputs**, not YAML options. HA also supplies its own standard entity
fields; those can vary by HA version. Extra attributes are hidden by HA while an
entity is unavailable.

| Attribute | Output | Type / units | Meaning |
| --- | --- | --- | --- |
| `render_time` | Both | Float, seconds | Last successful executor build: source checks/read/decode, composition, resize, encoding. For animation this is the **whole clip**, not one frame. Excludes HA template evaluation, queue wait and browser/network delivery. Cached refreshes preserve it. |
| `render_error` | Both | Text or `null` | Current failed update only. Cleared on success; failures keep the last good frame, time and dimensions. Does not expose HA's historical exception as an active error. |
| `output_width` | Both | Integer, pixels | Actual cached output width after resolution settings. |
| `output_height` | Both | Integer, pixels | Actual cached output height. |
| `encoded_bytes` | Both | Integer, bytes | Size of this entity's served payload. Image animation: full WebP container. Camera animation: **snapshot JPEG**, not the entire JPEG-frame cache. |
| `animated` | Both | Boolean | Whether the published frame contains a sampled animation timeline. Can be true even if WebP combines identical samples. |
| `animation_frames` | Both | Integer | Output sample count, `1` for static. WebP's physical frame count may be smaller after identical-frame optimization. |
| `animation_duration` | Both | Seconds | Sum of rounded frame holds; `0` for static. |
| `animation_fps` | Both | Samples/second | Effective sample count / duration; `0` for static. |
| `sequence_layers` | Both | Integer | Number of **active** picture-sequence layers in the published snapshot. |
| `sequence_frames` | Both | Integer | Sum of input references across active picture sequences, including duplicate paths. Not output sample count or unique-file count. |
| `last_rendered` | Camera | ISO timestamp or `null` | Timestamp of the last successful frame/clip build. The image entity exposes its successful timestamp as its native image state instead of this custom attribute. |

Entity-picture URLs include the successful frame revision for cache invalidation.
Failure or a cached refresh does not invent a new successful-render timestamp.

## Diagnostics

Download from the integration's diagnostics UI. These fields are **read-only**;
no YAML, source paths, frame bytes or availability-template text is exported.

| Field | Meaning |
| --- | --- |
| `options` | Stored rendering options, excluding `availability_template`. May omit fields never explicitly saved; use the defaults above. |
| `selected_outputs` | Canonical image/camera selection, including legacy fallback handling. |
| `scene_available` | Availability gate result; does not itself prove that a picture exists or that the most recent render succeeded. |
| `availability_template_error` | Whether availability evaluation failed; boolean only, not the template/value/error text. |
| `render_success` | Last coordinator update succeeded. A paused availability update can succeed without building a new picture. |
| `dependency_entity_count` | Current automatically/explicitly tracked entity count. |
| `dependency_domain_count` | Number of broadly watched domains discovered from templates. |
| `dependency_all_states` | Whether broad fallback state watching is active. The compositor excludes its own outputs to prevent feedback. |
| `has_image` | Whether any successful frame is cached, including last-good data after an error. |
| `content_type` | MIME type of the primary cached payload: image first if selected, otherwise camera. |
| `encoded_bytes` | Primary payload size. Not total clip-cache memory; use `cache_bytes` below. |
| `output_content_types` | Actual MIME type per selected output, accounting for animation overrides. |
| `cache_bytes` | Total cached encoded bytes, de-duplicated by shared bytes object. Includes camera clip frames; does not double-count its first snapshot. Does **not** measure raw images, NumPy/Pillow working buffers or total process RAM. |
| `output_sizes` | Cached `(width, height)` for each output (JSON lists on export). |
| `last_image_updated` | ISO timestamp of last successful build, or `null`. |
| `error_type` | Current failure's class name, or `null` after success; not a stale historical exception. |
| `canvas` | Loaded native canvas mapping, or `null` if it never loaded. |
| `layer_count` | Number of configured layers, including inactive ones, or `null`. |
| `render_time` | Same successful-build duration as entity attribute. |
| `animated`, `animation_frames`, `animation_duration`, `animation_fps` | Same published-clip metadata as the entity attributes. |
| `sequence_layers`, `sequence_frames` | Same active input-sequence counts as the entity attributes. |

## Resource limits

These are implementation safety limits, **not user-adjustable configuration**.
Individual values can be valid while their combined scene exceeds a budget.

| Resource | Limit | Applies to |
| --- | --- | --- |
| Canvas side / output side / resized layer side | 4096 pixels | Both axes; inferred output dimensions and animated widths count. |
| Canvas / output / individual native source / resized layer | 16 MP each | A native source is area-limited; it need not have sides ≤4096 if explicitly resized to a supported layer size. |
| Layer count | 128 | Complete expanded scene, including inactive layers. |
| Layer ID length | 1–128 characters | IDs must be globally unique in the scene. |
| Picture references per sequence | 2–120 | Ordered list positions, not unique paths. |
| Source references per scene | 256 | Configured `source` items + all configured `frames` positions. Icons do not count; duplicate paths still count structurally. |
| Bytes per source file | 32 MiB | Actual raster bytes, including every active sequence picture. |
| Source bytes per render | 128 MiB | Unique active canonical paths; actual reads are checked in addition to file metadata. |
| Combined source/resized pixel budget | 128 MP | Counts decoded unique sources and prepared resized layers; conservative pixel/work budget, not a promise about process RAM. |
| Clip duration / nominal FPS | 0.1–10 s / integer 1–30 FPS | Root timeline values; the frame-count condition must also pass. |
| Output samples per clip | 2–120 | `ceil(duration × fps)`. |
| Native canvas × output sample count | 64 MP | Independent of output downscaling. |
| Sum of distinct output-size areas × sample count | 64 MP | Equal image/camera sizes count once here. Still separate from native-canvas budget. |
| Repeated suffix-layer work | 256 MP | Per-sample layer areas after the first dynamic layer, using largest animated width. Static prefix is composited once. |
| Encoded animation cache | 64 MiB | Animated WebP + camera JPEG frames; snapshot does not require a second copy. Encoding/decoded working memory can be much larger. |
| Native icon glyph / padding | 1–512 px / 0–256 px | Badge side ≤1024 before later layout scaling. Anti-alias buffers are larger internally. |
| YAML bytes | 1 MiB per document, 4 MiB per load | Main file plus includes. |
| Include reads / include references | 256 each | Per scene load; cycles fail. |
| Include document depth / mapping merge depth | 16 | Per expansion. |
| Include directory entries scanned | 4096 | Includes skipped files/directories in the scan count. |
| Flattened layer-list nesting / visited items | 16 / 4096 | Includes nested lists, before the final 128-layer check. |

No resource limit is a frame-delivery SLA. Rendering, state bursts, browser
buffering and slow connections add latency. One clip is shared across viewers,
but stream traffic scales with the number of connected clients.

## Unsupported and commonly confused fields

| Do not use | Use instead / explanation |
| --- | --- |
| Root UI keys such as `output_format`, `entity_types`, `image_width` | Configure the integration entry; they are not scene-schema keys. |
| Lovelace `type`, `elements`, `image`, `state_image`, `style` | Native scene `layers` with `source`, `icon`, or `frames`. Convert state-image maps into source-path templates/conditions. |
| Layer `entity` / `entity_id` | Entity IDs belong inside native conditions or template calls; there is no automatic layer entity binding. |
| Lovelace condition `entity`, `state_not` | Backend `entity_id` and native `condition: not` nesting. |
| `filter`, `mix-blend-mode`, `hue-rotate(...)`, `${...}` | `hue`, `saturation`, `opacity`, `blend_mode` and HA Jinja. No CSS/JS interpreter or C++ Inja engine. |
| Layer `height`, `scale`, arbitrary CSS `transform` | Aspect-preserving `layout.width`, whole-layer `rotation`, and final output width/height settings. |
| `var(--theme-color)` / arbitrary SVG paths / remote icon names | Literal/templated valid colors and bundled `mdi:` names. |
| Animated GIF/APNG/WebP as one `source` | List static files under `frames`, or use transform tracks. Decoding animated containers and exporting GIF/APNG are not implemented. |
| Arbitrary keyframes, custom easing, per-frame Jinja, automatic crossfades | Only documented from/to tracks and discrete picture sequences are supported. |
| Scene tap actions/navigation/visibility | Dashboard overlays/card visibility. Rendered pixels do not become interactive buttons. |
| `render_time`, `render_error`, `cache_bytes` in YAML | Read-only attributes/diagnostics, not settings. |

## Complete scene example

All three content types can coexist. This example requires the referenced local
artwork; it is schema/template-valid, not a promise those files exist on your HA.
For a demo with provided PNG assets, copy the [picture-sequence example](../examples/picture-sequence/).

```yaml
version: 1
canvas:
  width: 1038
  height: 584
  background: '#00000000'
variables:
  hall_light: light.hall
watch_entities:
  - input_boolean.floorplan_refresh
animation:
  duration: 2
  fps: 24
  loop: true
layers:
  - id: base
    source: /local/floorplan/base.png
    layout: {left: '50%', top: '50%', width: '100%', anchor: center}

  - id: hall_light_overlay
    variables:
      level: "{{ (state_attr(hall_light, 'brightness') | float(0)) / 255 }}"
    conditions:
      - condition: state
        entity_id: light.hall
        state: 'on'
    source: /local/floorplan/hall.red.png
    opacity: '{{ level }}'
    hue: "{{ (state_attr(hall_light, 'hs_color') or [0, 0])[0] }}"
    saturation: "{{ (state_attr(hall_light, 'hs_color') or [0, 100])[1] / 100 }}"
    blend_mode: lighten

  - id: spinning_fan
    icon: mdi:fan
    conditions:
      - condition: state
        entity_id: fan.office
        state: 'on'
    icon_style:
      size: 40
      padding: 10
      color: '#ffffff'
      opacity: 1
      background: '#00bcd4cc'
      background_opacity: 0.8
      shape: rounded_rectangle
      border_color: '#ffffff80'
      border_width: 1
      border_radius: 8
      rotation: 0
    animate:
      rotation: {from: 0, to: 360, easing: linear, ping_pong: false}
    layout: {left: '25%', top: '40%', width: auto}

  - id: picture_sequence
    frames:
      - /local/animation/01.png
      - /local/animation/02.png
      - /local/animation/03.png
    sequence:
      mode: once
      reverse: false
      durations: [500, 500, 1000]
      allow_frame_skip: false
    opacity: 0.9
    rotation: 0
    animate:
      opacity: {from: 0.4, to: 0.9, easing: ease_in_out, ping_pong: true}
    layout: {left: '80%', top: '75%', width: '25%', anchor: center}
```

Remember: the sequence's `once` applies **inside** the two-second clip. Root
`loop: true` still repeats the finished clip. Configure output checkboxes,
resolution, encoding and availability in HA separately.
