# Rendering performance and caches

Core caches arrived in **0.10.0**, animation/output reuse in **0.11.0**,
and dirty-region composition in **0.12.0**. **0.13.0** adds opt-in reduced working
resolution. **0.14.0** reuses unchanged static animation backdrops across builds.
Existing cache/dirty/backdrop optimizations require no YAML or Configure changes;
the new resolution checkbox defaults to off. Image and
camera outputs share one worker/cache per scene entry.

## What is reused

| Cache | Reused when | Invalidated by |
| --- | --- | --- |
| Decoded PNG/JPEG/WebP and rasterized SVG | Resolved file, metadata and SVG target width match. | File metadata/path/target size changes; missing/out-of-root files still fail before lookup. |
| Decoded animated GIF/WebP/APNG containers | Same confined file metadata; charged for every displayed RGBA frame, not just sampled pictures. | Path/metadata changes or eviction; byte/pixel/ref limits remain validated. |
| Generated icon, text and shape layers | Resolved content and styling match. | Text/glyph/color/geometry/style changes, or custom font metadata changes. Parent placement/opacity does not require redrawing the artwork. |
| Text fonts | Same local font file metadata and size, or same built-in font size. | Font file changes, size changes or eviction. At most 16 retained text font objects per scene. |
| Isolated group contents | Dimensions, ordered child content, styling and local placement match; descendants have no animation. | Any child's resolved content/geometry/order/dependency changes. Parent group placement/opacity/filter/rotation can change without rebuilding children. |
| Static resize/rotation variants | Same underlying content, requested raster size and rotation. | Content/size/rotation changes. Animated variants use the separate reuse LRU when eligible; large/dynamic-group finishing transforms remain transient. |
| Small animated layer variants | Same source bitmap, resize and rotation, up to 2 MiB per variant. | Changed base bitmap/size/angle; stored separately from the original asset LRU. |
| Static animation backdrop | Same working canvas/background and ordered, fully resolved roots before the first animated root. | Backdrop content/style, transforms, child/font/source metadata, order, prefix boundary or working dimensions change; LRU eviction/force. |
| Native sampled frames | Same validated sampled poses, selected assets, draw order and canvas/background. | Any effective pose/content/canvas dependency changes; admission/eviction may skip reuse. |
| Animated group samples | Same sampled children and group-local canvas; independent of parent background. | Changed local content/pose/order/dimensions. Parent filters/placement still apply afterward. |
| Static encodings / camera JPEG samples | Same semantic frame, size and format-specific settings; final pixel hashes are a fallback for different descriptions producing identical pixels. | Changed pixels, dimensions or relevant encoding settings. |
| Animated WebP container | Equivalent consecutive visual runs, exact holds, loop flag, image size and WebP quality/lossless settings. | Changed visual timeline or relevant output/encoding metadata. Changed containers are encoded in full. |
| Complete encoded output | Scene, resolved assets, encoding settings and output sizes match. | Any of those inputs change, or a forced build. A hit returns the existing frame and timestamp. |

Group caches are independent of the parent background, so groups still compose
at the correct draw position with their configured blend mode. Their resolved
children are still checked against source/file/pixel budgets before cached group
pixels are used. Sources repeated in a picture sequence keep distinct timeline
positions while sharing decoded artwork.

Metadata/path/confinement checks run before complete-output reuse. Deleted,
corrupt, changed or escaped assets are not hidden by a previous successful render.
File changes are detected through normal state/periodic refreshes; YAML definition
changes still require Reload scene. Keys are bounded hashes retained privately
inside the worker, never exported as HA attributes.

## Memory bounds and eviction

Each scene has a demand-filled **32 MiB accounted LRU budget**, **256 entries** and
a **16-text-font** and **64-alpha-bounds** sublimit, shared across asset/layer/group/transform/font/bounds caches.
Entries larger than the budget render normally but are not retained. Least-
recently-used entries are discarded as needed. Eviction drops the cache's
reference without closing images still borrowed by an active build.

RGBA entries are charged `width × height × 4` bytes per entry; aliases under
separate cache keys may be charged twice. Text fonts are charged their source
bytes plus a 64 KiB accounting allowance. This is **not a process-RSS limit**:
Python/key overhead, native font/glyph allocations, temporary decode/composition
buffers, Pillow/NumPy scratch space, the existing shared MDI font cache and the
last-good encoded output/animation cache are separate. Existing source, pixel,
work and 64 MiB animation-cache limits still apply. Multiple configured scenes
have independent budgets; 32 MiB is a ceiling, not an eager reservation.

Large animated transforms remain transient rather than flooding the original
asset LRU with large variants. Small animated variants use the separate reuse
budget instead. Native samples, small animated-group canvases and encoded samples can be
reused across different state builds; details and bounds follow below. Eligible
changes use dirty-region composition. Opt-in reduced-resolution composition is
available; see below. YAML geometry always remains in declared scene pixels.

**Render now** clears these per-scene persistent caches before a forced build,
then rereads/rebuilds artwork. Duplicate content can still share work *within*
that fresh build, so a forced render can report cache hits. **Reload scene**
creates a new renderer/cache and rereads YAML/includes/components. Integration
unload releases its renderer; cache ownership is not process-global.

## Optional output-resolution rendering

In **Configure → Output and rendering settings**, enable **Render at output
resolution (experimental)**. This is a UI option (`render_at_output_resolution`),
not a scene YAML key. It is **off by default** to preserve existing pixels.

1. Resolve each **selected** output size from the original scene dimensions,
   using the existing zero-axis/aspect rules. Unselected output settings do not count.
2. Take the largest required ratio of output/native width and height. If it is
   below 1, compose once on a proportionally reduced working grid, rounded to
   integers and never smaller in either axis than any selected output.
3. Project resolved pixel/percentage positions, widths, animation endpoints,
   primitive geometry/strokes, text/icons and group-local coordinates into this
   grid. YAML/includes/components and HA templates continue using scene units.
4. Share that composition between outputs, then resize/encode each exact requested
   output size. Explicitly stretched output sizes still stretch the result.

For a 1038×584 scene with image 519×292 and camera 260×146, the working canvas is
519×292. If the image is instead `0/0`, native 1038×584 is still required. If an
output is larger than native in either axis, compose at native size then upscale;
this option does not create extra detail.

**Not pixel-equivalent to native composition followed by resizing.** Integer
rounding, font hinting, thin strokes, very small shapes and antialiasing can differ.
Tiny shapes/strokes can disappear; glyphs have a minimum size of one working pixel.
Circles/glyphs use the smaller axis scale to retain their proportions; rounded grid
axes may differ slightly. Turn the checkbox off if those changes are undesirable.
No scene-YAML edits are needed to switch it on or off.

Composition/frame/group/transform caches and dirty-region bounds use working
pixels. The 64 MP canvas×samples animation budget now uses that working grid;
final output areas×samples and encoded-cache limits are still independent. Original
canvas/group and numeric style limits stay validated. Raw PNG/JPEG/WebP source
files still decode at native size with existing file/source budgets. Explicit SVG
widths rasterize at projected target size; `auto` SVG uses intrinsic raster size
before resizing. There is no cache-cap increase or promise of lower process RSS.

| `render_resolution_reason` | Why this working grid was selected |
| --- | --- |
| `disabled` | Checkbox off; native rendering. |
| `output_resolution` | Reduced grid selected for all enabled outputs. |
| `native_output_required` | At least one resolved output axis needs native size. |
| `upscale_required` | At least one resolved output axis is larger than native. |
| `rounding_to_native` | Requested ratio is smaller, but integer rounding still needs native dimensions. |

Inspect `scene_width/height`, `render_width/height`, `render_scale_x/y` and
`render_resolution_optimized` under `render_metrics` to see the actual decision.
Descriptions below that refer to native samples/baselines mean **working-canvas**
samples/baselines when this mode is active. Normal unchanged-output hits retain
last-successful metrics; saving Configure reloads the renderer with the new mode.

## Animation and encoded-output reuse

A frame plan records each node's selected picture, content dependencies and
validated effective geometry (rounded position/size, rotation, opacity, filters
and blending). It uses group-local coordinate spaces and full draw order.
Therefore a pose shared by two trajectories/FPS settings can share work, while
changing a timeline cannot accidentally serve the old picture at the same index.
All source/path/geometry and conservative pixel/work/encoded limits still apply
before reuse. No state/Jinja dependency evaluation is bypassed.

Native sample reuse skips composition; animated group reuse can skip child drawing
even if a background changes. The static prefix is obtained lazily, only when a
missing sample needs it. Since 0.14.0, an unchanged eligible backdrop can come
from the bounded reuse LRU rather than being drawn again; misses build it at
most once per clip. Camera/image requests for the same
sample share one transient raster/output resize even when persistent admission
is disabled. If every requested encoding is reusable, no root canvas is allocated.

Encoded reuse first checks semantic dependencies and relevant encoder settings.
On a miss it hashes final resized RGBA pixels in bounded row chunks to detect
pixel-identical outputs (for example, a small state change below 8-bit precision).
The same mechanism also checks the normalized pixel timeline before rebuilding
a WebP container. Consecutive identical samples are combined for matching holds:
raising FPS on an unchanged two-picture sequence can preserve its image payload,
while camera sample count/pacing still updates correctly. Changed holds/loop flags
or actual poses produce new matching outputs. File changes still invalidate
assets, and a malformed/deleted asset fails even if a previous encoding exists.

WebP is reused only as a **whole container**. When its visual timeline/settings
change, the integration encodes a fresh WebP using reused rasters where possible;
it does not splice independently encoded WebP frame chunks. JPEG samples and
PNG/JPEG/static-WebP outputs can be reused independently. JPEG matte changes do
not invalidate an otherwise unchanged animated WebP image output; image/camera
size changes invalidate their own encoding dependencies.

### Static animation backdrop reuse

This optimization is **automatic**, with no new YAML or Configure fields. A static
backdrop is the canvas background plus all ordered root layers before the first
animated root. A group containing an animated child is an animated root; this
cache does not extract static children from inside such a group. Static roots
above an animated layer remain in the suffix and keep their correct draw order.
Do not reorder overlays merely to chase cache hits.

When relevant state changes rebuild a fan/marker/picture clip, an unchanged
backdrop is reused without redrawing those root layers. Its key includes the
working canvas/background, validated content/asset/font dependencies and effective
ordered geometry/blends/filters, recursively including static group children.
Changing a prefix root or moving the first animated root invalidates it. Changing
only suffix artwork, timeline or output encoding does not intrinsically invalidate
it, though complete/native/encoded reuse can skip backdrop lookup altogether.

The cached RGBA array is **immutable**. Every suffix sample and dirty patch copies
before drawing; no current/previous clip can modify it. It is a normal evictable
entry in the existing 16 MiB / 128-entry reuse LRU, with **one backdrop slot per
scene**, capped at **8 MiB and half the reuse budget**. Large backdrops render
normally without retention; cache caps remain 32+16 MiB. Raw source validation,
geometry checks and logical animation/output budgets still precede lookup. Force
rebuilds it; reload/unload replaces/releases the worker. A failed encode retains
the last-good published clip; valid cache entries may still have been warmed.

`reuse_cache_hits.prefix` counts actual backdrop lookups that hit. `prefix_builds`
and `prefix_pixels` count real nonempty-prefix construction and its working canvas
area; `prefix_reused_pixels` counts area supplied by an actual hit. A zero build
count alone does **not** prove reuse: a clip/native/encoding hit may need no
backdrop, or there may be no static prefix. Unchanged whole-output hits retain
last-successful metrics as usual.

### Additional reuse memory limits

A separate demand-filled **16 MiB accounted / 128-entry LRU** holds native frames,
animated-layer variants, animated-group samples, a static backdrop and encoded payloads. Together with the original 32 MiB
render LRU, the accounted persistent ceiling is **48 MiB per scene**, excluding
the existing last-good payload/clip, temporary working memory and native/Python
object overhead. This is not a process-RSS cap or an eager reservation.

- Native frames are admitted only when **all distinct samples** fit within half
  the reuse budget and at most **8 MiB**. Otherwise full-frame raster retention is
  skipped to avoid sequential-cache thrashing; encoded/group reuse still works.
- At most one static backdrop is retained, at most **8 MiB** and **half the reuse
  budget**. It competes with frames/encoded entries; it is not pinned or extra RAM.
- An animated group sample or layer-transform variant larger than **2 MiB** is not retained. Other entries
  larger than the reuse budget are also skipped, not rejected as valid artwork.
- Payloads already owned by the currently published frame can be borrowed directly
  via at most **512 bounded metadata aliases**, even if too large for the LRU. This
  does not retain additional old payload byte strings. Unused old aliases are dropped;
  intermediate aliases are cleared on successful and failed builds.
- RGBA entries are charged by pixel bytes; encoded entries by payload length.
  Different semantic/pixel aliases may conservatively charge the same bytes twice.
  The separate existing 64 MiB encoded animation limit still counts declared JPEG
  sample positions conservatively, even when they share byte objects.
- A forced build clears **both** LRUs and bypasses previous-payload borrowing.
  Within-build sharing is still allowed. Reload creates fresh renderer state.

Capacity pressure can reduce speedups but cannot change pixels, output dimensions,
container timing or the last-good-frame/error behavior. Failed builds never commit
new published payload aliases or metrics.

## Dirty-region composition

Since 0.12.0, eligible state changes and consecutive animation poses can start
from an immutable cached native canvas and recompose only the union of changed
old/new root-layer footprints. The old canvas is copied, never modified in place;
old positions are cleared so moving, shrinking, hiding and removing elements do
not leave trails. Every intersecting current layer is redrawn in order, including
unchanged translucent/blended layers above and below the changed object.

For static scenes the patch starts from `canvas.background`. Animation builds
retain the existing static-prefix optimization: prepare the current prefix at
most once when needed, restore its patch, then redraw intersecting suffix layers.
Groups are isolated and drawn at their full local size before their root bitmap
is cropped into the patch. Resize/rotation happens **before** cropping, preserving
resampling edges. Final outputs are still complete native/resized images and JPEG
samples/WebP containers; this is not partial HTTP delivery or WebP chunk splicing.

### Coverage and automatic full-render fallbacks

- Unchanged nodes are compared by sampled content/geometry signatures and stable
  root IDs. Layer insertion/removal can stay partial if common IDs keep their order.
- Leaf coverage uses transformed alpha bounds where safe; opacity-zero and fully
  off-canvas roots have no footprint. Bounds include antialiased pixels and clip
  to the native canvas. Alpha metadata has a 64-entry sublimit to avoid evicting
  expensive artwork with many tiny bound records.
- Groups use their full transformed rectangular footprint. Changing one child in
  a whole-floorplan-sized group can therefore trigger a full fallback; room-sized
  groups are more granular. Large (>2 MiB) resize/rotation variants use conservative
  footprints instead of building an uncached transform just for alpha inspection.
- Transparent canvases with nonzero hidden RGB (e.g. `#12345600`), or uncertain
  fractional-alpha layers that can round alpha to zero while leaving RGB nonzero,
  use conservative downstream source coverage. Transparent source pixels can
  normalize those hidden bits. A proven full-canvas opaque leaf restores tight
  downstream coverage; positive-alpha canvas backgrounds are safe throughout.
- A missing/evicted baseline, changed native canvas/background, reordered common
  roots, or dirty union covering **60% or more** of the native canvas triggers a
  full rebuild. A changed encoding/output resolution can still reuse native pixels.
- A **root** hue/saturation filter that would be redrawn inside the patch also
  triggers a full rebuild, conservatively preserving matrix row-width/rounding.
  Filters already baked into the current animation prefix are safe to crop, as
  are child filters rendered in an isolated group's full local coordinates.
  All five blend modes support dirty composition.
- Baseline eligibility requires a native RGBA canvas ≤**8 MiB** and ≤half the reuse
  budget. This is separate from the ordinary scene/output pixel limits. Oversized
  valid scenes still work with full rendering and other caches.

There is at most one persistent dirty anchor. Its bitmap is owned by the existing
16 MiB reuse LRU (or an existing native `frame` entry), not an extra unaccounted
renderer buffer. Its private metadata describes at most 128 roots. Temporary
sample plans/bounds and the required native-canvas copy remain working memory;
the original 32+16 MiB accounted limits are unchanged, not process-RSS caps.
Eviction safely loses the optimization. Failed builds do not commit a new anchor;
force clears old anchors/bypasses old baselines but may still share fresh work
between samples within that forced build. Reload creates fresh renderer state.
No YAML/Configure switches or scene syntax changes are required.

## Fast normal blending

For unfiltered `normal` blending, fully opaque source rows copy directly.
Compositing onto opaque destination rows uses a simplified source-over calculation
without color matrices or large intermediate RGBA concatenations. Other alpha
cases, color filters and special blend modes retain the reference composition
path. Randomized pixel-equivalence tests exercise opacity, transparent/opaque/
partial-alpha backgrounds, partial row chunks and all effect modes; PNG pixels
remain identical to the reference path.

## Read-only `render_metrics`

Both output entities and integration diagnostics expose the same nested
`render_metrics` mapping. It describes the **last successful build**, alongside
`render_time` in seconds. It is not a Configure/YAML setting or live process monitor.
An unchanged complete-output cache hit preserves the original frame, timestamp,
render duration and metrics. Failed builds retain previous successful metrics.

| Field inside `render_metrics` | Units / type | Meaning |
| --- | --- | --- |
| `scene_width`, `scene_height` | Pixels | Declared scene canvas dimensions, unchanged by output sizing. |
| `render_width`, `render_height` | Pixels | Actual shared working canvas used for composition/caches and frame-area budgets. |
| `render_scale_x`, `render_scale_y` | Ratios | Working / scene size per axis; integer grid rounding can make them slightly different. |
| `render_resolution_optimized` | Boolean | True only when this successful build used a reduced working grid. |
| `render_resolution_reason` | Text | `disabled`, `output_resolution`, `native_output_required`, `upscale_required`, or `rounding_to_native`. See the working-resolution guide. |
| `metadata_time` | Seconds | Input/path/stat checks, output/timeline preparation, complete-output key and canvas definition validation. |
| `asset_time` | Seconds | Asset/font lookup/read/decode, primitive rasterization, prepared layer resizing and group dependency keys. |
| `composition_time` | Seconds | Sample planning/geometry checks, actual prefix/sample composition, group cache lookup/build, transforms and needed canvas allocation. |
| `resize_time` | Seconds | Final output resizing only; layer/group geometry is counted in asset/composition time. |
| `encode_time` | Seconds | PNG/JPEG/static WebP and animated WebP encoding across both outputs and all samples. |
| `reuse_time` | Seconds | Output pixel hashing and encoded-payload lookups; native/group/layer sample lookup is counted in composition time. |
| `cache_hits` | Mapping of integers | LRU hit counts by `asset`, `layer`, `group`, `transform`, `font`, `bounds`. Includes sharing within a build, not just reuse from an earlier build. |
| `cache_misses` | Mapping of integers | Same categories; a miss may be too large to retain. Local per-clip static-group reuse and complete-output hits do not increment these counters. |
| `cache_evictions` | Integer | LRU/entry/font-limit evictions during this build; explicit cache clearing is not an eviction. |
| `cache_bytes` | Bytes | Accounted persistent unencoded entries retained at successful-build completion. **Not** the older top-level diagnostic `cache_bytes`, which measures encoded frame/clip payloads. |
| `cache_entries` | Integer | Retained entries at successful-build completion, including fonts. |
| `cache_limit_bytes` | Bytes | Accounted per-scene limit: `33554432`. |
| `cache_entry_limit` | Integer | Per-scene entry limit: `256`. |
| `reuse_cache_hits` | Mapping of integers | `frame`, `group_frame`, `layer_frame`, `encoded`, `clip`, `dirty_base`, `prefix` reuse hits. Native-frame hits may also supply a dirty baseline. Encoded/clip hits include LRU, current-build and current-last-good-payload borrowing. |
| `reuse_cache_misses` | Mapping of integers | Same seven categories; encoded misses can include both semantic and pixel-key probes. Not a count of output samples or actual encodes. |
| `reuse_cache_evictions` | Integer | Additional reuse-LRU evictions during the last successful build. |
| `reuse_cache_bytes` | Bytes | Additional LRU accounting only, not last-good borrowed payloads, Python overhead, temporary rasters or the original 32 MiB render LRU. |
| `reuse_cache_entries` | Integer | Additional LRU entries retained at success. |
| `reuse_cache_limit_bytes` | Bytes | Fixed `16777216` (16 MiB) per scene. |
| `reuse_cache_entry_limit` | Integer | Fixed `128`. |
| `prefix_builds` | Integer | Actual nonempty static animation-backdrop builds; at most one per clip build. Static-only scenes and empty prefixes report zero. |
| `prefix_pixels` | Pixels | Working-canvas area drawn for those backdrop builds, not per-layer pixel operations. |
| `prefix_reused_pixels` | Pixels | Working-canvas area supplied by an actual `prefix` cache hit; excludes whole/native/encoded hits that need no backdrop. |
| `dirty_frames` | Integer | Native samples produced by region updating, including zero-area updates. Not total clip sample count. |
| `dirty_empty_frames` | Integer | Subset where changed roots affect no pixels; reuse the immutable baseline directly. |
| `dirty_pixels` | Pixels | Sum of dirty bounding-union areas actually recomposed. Does not count whole-canvas memory copies, layer work, output resizing or encoding. |
| `full_frames` | Integer | Native samples actually fully rebuilt, excluding cached native/encoded samples. |
| `full_pixels` | Pixels | Sum of full native-canvas areas rebuilt; not cumulative layer pixel operations. |
| `dirty_fallbacks` | Mapping of integer counters | Actual full-rebuild reasons: `baseline_missing`, `canvas`, `order`, `large_region`, `root_filter`, `budget`, `disabled`. No paths/IDs. |
| `asset_bytes_read` | Bytes | Compressed source file and custom-font bytes actually read during this build; cache reuse contributes zero. Not source pixel size, total source metadata bytes, or browser traffic. |

Timings exclude HA Jinja/condition evaluation, queue wait and network/browser
latency. For animation they cover the entire clip. Stage sums can be slightly
less than `render_time` because bookkeeping falls between measured stages.
Metrics contain no paths, entity IDs, text content, cache keys or image bytes.

## Reproducible development benchmark

From a development checkout with its dependencies installed:

```sh
PYTHONPATH=. .venv/bin/python scripts/benchmark_renderer.py --repeats 10
PYTHONPATH=. .venv/bin/python scripts/benchmark_frame_reuse.py --repeats 10
PYTHONPATH=. .venv/bin/python scripts/benchmark_dirty_regions.py --repeats 10
PYTHONPATH=. .venv/bin/python scripts/benchmark_resolution.py --repeats 10
PYTHONPATH=. .venv/bin/python scripts/benchmark_prefix_reuse.py --repeats 10
```

The benchmark draws a deterministic noisy 1038×584 background and 17 grouped room
badges, changes one group's opacity per update, excludes the first two updates
from warm medians and verifies identical PNG hashes. It compares persistent
caching/fast blending against disabled persistent caching/general blending in
the same renderer. The reference mode is not a separate checkout of an older
release. It reports first-build time, warm median, stage/counter snapshots and
speedup, with no timing assertion in unit tests. Because this fixture alternates
two already-seen appearances, 0.11.0 can also replay prior encoded outputs; its
results are not a prediction for continuously changing animation frames.

The second benchmark isolates cross-build camera reuse: a deterministic 1038×584
background and four picture poses form a 16-sample clip, and one picture is replaced
with a previously unseen variant on **every** update. Normal asset caches and
within-build pose deduplication stay enabled in both modes. Only cross-build reuse
changes. It verifies identical JPEG sequences and reports actual JPEG encode calls
as well as warm medians (excluding the first two updates). No prior complete clip
is replayed in this workload.

The dirty-region benchmark holds caching/encoding settings constant and moves a
marker to a new position every update over a 1038×584 background and full-canvas
multiply layer. It compares dirty composition against full composition, excludes
two warm-up updates and verifies identical encoded output hashes. It reports
actual recomposed area and timings; there are no timing thresholds in unit tests.
This fixture deliberately exercises a costly blend backdrop; simpler opaque-only
scenes or encoder-dominated workloads can show much smaller gains.

The resolution benchmark keeps output size (519×292), caches and PNG settings
identical while changing a full-canvas blend on every update. It compares native
1038×584 composition with direct 519×292 composition, with 17 grouped icon/text
badges. It checks output dimensions and a fixed marker's scene-coordinate alignment,
**not pixel/hash equality**. One local ten-update run measured warm medians of
0.1062 s native versus 0.0290 s direct (3.67×); the working area was exactly one
quarter. These values describe this fixture/host, not a universal gain. Raster
source decoding and encoder-dominated scenes may improve much less.

The backdrop benchmark keeps all other caches, dirty rendering, native canvas
(1038×584), eight samples and camera output (260×146) constant. A full-canvas
multiply backdrop stays static while every update gets a distinct marker color,
so no earlier complete clip/appearance can replay. It checks **every update's**
JPEG-frame hashes for equivalence. A local ten-update run measured warm medians
of 0.2009 s without prefix reuse and 0.1121 s with it (1.79×); the enabled
mode built zero new backdrop pixels on the final update, reusing 606192 pixels.
Initial rendering still builds the backdrop. Smaller/simpler backdrops, encoder
cost, cache pressure and live HA hardware can change or eliminate the gain.

Treat results as **synthetic local measurements**, not an HA/dashboard SLA.
Encoding can become the dominant cost after drawing is accelerated; smaller
output dimensions or existing PNG compression settings can help that workload.
Cache eviction, very large sources, frequent content changes and animation clips
will have different results. Use your entity's metrics to choose the next step
rather than assuming a universal speedup.
