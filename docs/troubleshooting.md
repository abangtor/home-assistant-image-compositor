# Troubleshooting

Check the **[complete configuration tables](configuration.md)** for exact field
names, defaults, template support and limits before copying frontend YAML.

[Quick start](../README.md) · [Scene guides](scenes.md) · [Schema reference](design.md)

## Image or camera missing

Open **Settings → Devices & services → Image Compositor → Configure** and check
**Output entities**. Tick Image, Camera, or both; at least one is required. The
outputs appear on the same scene device. Use their actual entity IDs in cards.

Deselected entities remain in HA's entity registry, disabled by the integration,
and may show as unavailable. Selecting them again preserves IDs/customizations.
If you manually disabled an entity, enable it on its entity page as well; the
integration does not override user disables. Both outputs share format/timing settings but can have different resolutions;
create separate scenes if you need different encodings.

If an **Availability template** is configured, false or a runtime error makes
both outputs unavailable and pauses rendering. Check its referenced entities and
HA logs. Clear the template to remove the gate. Templates are evaluated even
while paused; they do not use scene variables. HA hides extra attributes while
unavailable, so `render_time`/`render_error` may not be shown then.

## Slow dashboard updates

- Relevant state and attribute changes start a render immediately. The burst delay
  only combines follow-up changes; lowering PNG compression can reduce CPU time.
- Camera cards using `auto` poll thumbnails independently, roughly every 10 seconds.
  Use `camera_view: live` and preferably JPEG for compatible cached-frame delivery.
- Bind a card to its entity, not a hard-coded proxy URL. Other cards may cache URLs.
- Time-based conditions/templates and source file changes use periodic refresh.
  Press **Render now** after changing image files, or **Reload scene** after YAML edits.
- Automatic template/condition tracking normally needs no configuration. Add
  `watch_entities` for extra dependencies; it does not restrict automatic tracking.

Rendering and browser delivery are not zero-latency. Live browser display still
needs verification on your HA/client combination.

## Render error or unavailable output

Check the output entity's `render_error` attribute and the Home Assistant logs.
An initial render failure leaves the output unavailable; later failures retain
the last successful frame and timestamp. Fix YAML/assets, then press **Reload scene**.
Download integration diagnostics for dimensions, selected settings and error type;
image bytes, scene files, entity IDs and paths are not included.

- Create the scene YAML before adding the integration. Paths are relative to
  `/config`; `/local/floorplan/example.png` means `/config/www/floorplan/example.png`.
- Remove browser cache suffixes such as `?version=...` from source filenames.
- Use HA Jinja (`{{ ... }}`), not JavaScript (`${...}`), CSS expressions or Inja.
- Native conditions use `entity_id`, not Lovelace's `entity` field.
- Each layer must have a unique ID and exactly one of `source`, `icon`, `frames`, `text`, `shape` or `group`.
- Quote colors such as `"#ffffff"` in YAML; otherwise `#` starts a comment.
- Assets/includes and resolved symlinks must remain inside `/config`. Remote URLs,
  unrestricted SVG markup, `!secret` and `!env_var` are not supported.

## Only one included scene appears

Use a single root merge list to compose full scene fragments:

```yaml
version: 1
canvas: {width: 1038, height: 584, background: '#00000000'}
<<:
  - !include res/floorplan-base.yaml
  - !include res/floorplan-icons-overlay-base.yaml
```

Layer lists concatenate in order. A local `layers:` key deliberately replaces
the included layers, so omit it when composing full fragments. When including
layer-only files, use `layers: [!include lights.yaml, !include icons.yaml]` instead.
Include paths are relative to their containing YAML file; image source paths are
relative to the **main scene file**. Read the [include guide](scenes.md).

## Transparent areas turn black

JPEG does not support alpha; it uses the configured background color. Choose PNG
or WebP for transparency. The live camera feed is most compatible with JPEG;
PNG/WebP multipart support varies between clients. Rendered badges are static
pixels, so navigation/tap actions still belong in dashboard overlays.


## Wrong output size or stretched image

Scene coordinates remain relative to the canvas; output dimensions are a final
resize. In Configure, leave both dimensions `0` for native size, or set only one
to preserve the canvas aspect ratio. Two nonzero values force an exact size and
may stretch. Inferred dimensions also must fit 4096 pixels per side/16 megapixels;
reduce the requested dimension if an extreme canvas aspect ratio exceeds limits.
`render_time` measures the total successful scene render including both encodings,
not per-entity delivery latency; equal resolutions avoid duplicate encoding.


## Animation is static or fails to render

Use the [animation guide and demo](animation.md). Animated camera playback needs
`camera_view: live`; a camera snapshot is intentionally static. Image clips use
animated WebP even if Configure's static format is PNG/JPEG. Verify your card and
browser preserve animation; backend support alone is not a live dashboard test.
Only active layers with nonempty tracks create clips; check their conditions.
A timeline requires 2–120 frames and must fit cumulative pixel/cache limits; lower
the working canvas size, FPS or duration. Lower camera resolution alone cannot fix
a native canvas budget overflow in the default mode. Opt into **Render at output
resolution (experimental)** with every selected output smaller to reduce the
working grid; a native-size image output prevents this optimization. For animated GIF/WebP/APNG files use
[`animated_source`](animated-sources.md) with a root timeline. Ordinary `source`
stays static-only; check the import guide for frame-skipping and duration rules.


## Picture sequence errors

Use the [ready-to-copy PNG example and sequence guide](picture-sequences.md).
`frames` is an ordered list, with optional `sequence` controls; do not also set
`source` or `icon` on that layer. Every picture must exist and have the same
EXIF-oriented dimensions. Pad mismatched pictures to a common transparent canvas.
When the timeline skips source positions, increase FPS/duration for uniform
sequences, lengthen short custom holds, or explicitly enable `allow_frame_skip`.
Sampling is bounded to 30 FPS/120 output frames, so very short source holds may
need adjustment. Missing/mismatched files preserve the previous clip, not a partial
animation. Output entity attributes show dimensions, byte size and sequence counts;
diagnostics show total cached bytes without exposing paths or source imagery.


## Reload succeeded but the previous error still appears

Versions before 0.7.2 could keep displaying HA's historical exception after a
successful update, or fail to publish a changed error after consecutive failures.
Update the integration and restart HA to load the fix; Reload scene only rereads
scene YAML, not Python integration code.

The output entity `render_error` and diagnostics `error_type` now describe only
an active failed update. A successful Reload scene, Render now or automatic
refresh clears them, including recovery that reuses the same cached picture.
If reloading still fails, its latest error stays visible and the last good picture
is retained. Changed failures update the message; identical failures do not spam
state listeners. Old HA log entries, history and previous error toasts are separate
historical records and are not erased by the reload button.


## SVG rejected or text does not look right

SVG inputs support a [restricted static subset](drawing.md#svg), not arbitrary
browser exports. Export plain SVG with presentation attributes, convert text to
paths, and remove CSS, images, `<use>`, filters and metadata from unsupported
namespaces. Keep source files local; never enable external resource loading.
For compositor text, provide a local TTF/OTF font when characters are missing or
the default font does not fit your design. Add transparent group/artwork padding
to avoid clipping rotated corners. Groups count toward the 128-node limit.


## Reusable component or parameter error

- Declare named definitions under root `templates`, not inside `layers`.
- Each instance needs `id` and a literal `template` name; pass inputs under
  `parameters`. An input without `default` is required; unknown input names fail.
- Use `{default: value}` for a parameter declaration, not a bare scalar.
- The definition body is under `layer` and omits `id`. For subcomponents, use a
  `group` body and put nested instances in its `layers`.
- `!param` inserts a whole typed value; `'{{ name }}'` evaluates HA Jinja at runtime.
  Literal group geometry still needs integers after expansion. A parameter cannot
  change a static-schema field into a Jinja field.
- Child IDs receive instance prefixes; duplicates within the same component still
  fail, and the final names must fit 128 characters.
- Root/library-list merges use the first duplicate name, while an explicit local
  definition replaces that name atomically. `!include_dir_merge_named` keeps its
  established later-file precedence. Do not repeat literal YAML keys.
- After editing included definitions or defaults, use Reload scene, not Render now.

See [component parameter and include examples](components.md).


## Rendering still feels slow with caching

Inspect `render_metrics` on either output entity. High `encode_time` usually means
compression/output size dominates, not SVG or template work. High `asset_time`
with repeated misses can mean changing artwork, oversized entries or eviction;
`cache_bytes` in this mapping is unencoded accounted storage, separate from the
older encoded `cache_bytes` diagnostic. Unchanged complete-output hits preserve
the last build's metrics; they do not report a fictitious new zero-second render.
Render now intentionally clears caches first. Reload scene rereads YAML and starts
a fresh renderer/cache. No cache-size YAML/Configure keys were added.
See [performance metrics and the reproducible benchmark](performance.md).


## Reuse metrics increase but an animation still takes time

`reuse_cache_hits` distinguishes native `frame`, animated `group_frame`/`layer_frame`, `encoded`
and whole-WebP `clip` hits. A changed WebP timeline still needs full container
encoding even when camera JPEGs or group rasters are reusable. Large native clips
are deliberately not retained when distinct frames exceed admission limits;
encoded reuse can still help. `reuse_time` is hashing/lookup work, not encoding.
The original `cache_bytes` and new `reuse_cache_bytes` are separate accounting
budgets, neither a process-RSS measure. Render now intentionally bypasses previous
outputs. See [reuse limits and timing details](performance.md).


## Why did a small change still fully render?

Check `dirty_fallbacks` under `render_metrics`. There may be no retained baseline,
its native canvas may exceed the baseline budget, common roots may be reordered,
or the bounding union may cover at least 60% of the canvas. Group footprints are
conservative: one full-floorplan group hides child-level sparsity. Intersecting
root hue/saturation filters redrawn inside a patch use full rendering to preserve
reference rounding; child filters and already-prepared animation prefixes remain eligible. A force/reload starts without an
old baseline. Ordinary source validation and pixel/work budgets still apply.

`dirty_pixels` counts recomposed area, not full-canvas memory copies or encoded
payload size. Outputs remain complete images/frames, not network patches.
See [dirty composition and fallbacks](performance.md#dirty-region-composition).


## Smaller outputs still render at native size, or look different

Default behavior composes the native scene before resizing. Enable **Configure →
Render at output resolution (experimental)** to opt in. Check `render_metrics`:
`render_resolution_reason` explains the grid choice. A selected output left at
`0/0`, an output with a native-size axis, or an upscale prevents reduction. Disabled
output settings are ignored. Exact stretched output dimensions are still honored.

YAML coordinates remain scene units; do not shrink them manually. The new grid
can change font hinting, antialiasing and tiny geometry/strokes. Turn the checkbox
off to restore native rendering. Raw source decode cost and cache caps do not
shrink automatically. See [full rules and limits](performance.md#optional-output-resolution-rendering).


## Static backdrop rebuilds on every animation update

Check `reuse_cache_hits.prefix`, `prefix_builds` and `prefix_reused_pixels` in
`render_metrics`. Automatic reuse needs a nonempty static root-layer prefix and
an eligible working canvas (≤8 MiB RGBA and half the reuse budget). An animated
child makes its whole root group dynamic; static layers above that group are
not part of the prefix. Backdrop changes, a changed prefix boundary, working-size
changes, Render now/Reload scene or LRU eviction legitimately rebuild it.

A zero build count can also mean all samples/encodings were reused without any
backdrop lookup. There is no new YAML/Configure switch. Keep visual layer order;
do not move overlays behind animated objects to force a hit.
See [static backdrop reuse](performance.md#static-animation-backdrop-reuse).


## Visual editor missing, read-only or save rejected

Enable **Configure → Enable visual layout editor**, finish the encoding screen,
and use an HA administrator account. The sidebar requires the native HA frontend;
it does not replace Configure. Reload the entry if frontend was started later.

Only static-position, visible roots with a current available image/camera preview
get handles. Templates/movement tracks, hidden conditions, pending/superseded
renders or failed loads are intentionally not editable. Wait/refresh for state
updates; reload changed YAML/includes. A rejected save retains unsaved edits and
never retries automatically.

If YAML positions seem ignored after editing, saved overrides still win. Reset
selected/all → Save to restore current YAML. Turning off the sidebar checkbox
does not remove those positions. See [editor persistence and limits](editor.md).


### Draft preview busy, stale or not updating

Auto preview waits about 850 ms after editing stops/drag ends. Check its checkbox,
the separate preview-status line and whether an image/camera output is available.
Preview is a first-frame static PNG, not animation playback. Only one preview per
scene runs at once, with 750 ms between starts; another editor/manual rapid request
can be busy. Wait and request again explicitly. Relevant state changes or source/
settings edits require a fresh successful render and Refresh/Reload as indicated.
Edits survive errors; there is no blind retry. Disable Auto preview for expensive
artwork and use Preview draft manually. Normal asset budgets still apply, and
preview composition can delay a queued state render under the scene lock. Save is
always separate. See [draft limits](editor.md#draft-previews-and-resource-limits).

## Show layers hidden by conditions (0.62.0+)

Temporarily enable **Configure → Debug: show layers regardless of conditions**,
or set this at the scene YAML root and press **Reload scene**:

```yaml
debug_show_all: true
```

Either enables debug mode for live image/camera output and editor previews. It
bypasses every layer condition, including conditions on template instances,
groups and their children. Includes/scene merges use normal scalar precedence;
YAML exports preserve the flag. A UI-only checkbox remains a helper setting.

This can expose normally hidden artwork. Turn **both** the checkbox and YAML flag
off (or remove the YAML key) when finished. Debug mode does not force opacity,
change clipping or draw order, supply missing assets, bypass validation, or bypass
helper availability. Overlapping layers may still cover each other. Runtime
condition evaluation is skipped, but conditions must still be valid HA config.
Newly visible content templates and assets still need to render successfully.
