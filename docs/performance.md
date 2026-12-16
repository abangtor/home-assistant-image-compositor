# Rendering performance and caches

Core caches arrived in **0.10.0**; animation/output reuse in **0.11.0**.
No YAML or Configure changes are required. Image and
camera outputs share one worker/cache per scene entry.

## What is reused

| Cache | Reused when | Invalidated by |
| --- | --- | --- |
| Decoded PNG/JPEG/WebP and rasterized SVG | Resolved file, metadata and SVG target width match. | File metadata/path/target size changes; missing/out-of-root files still fail before lookup. |
| Generated icon, text and shape layers | Resolved content and styling match. | Text/glyph/color/geometry/style changes, or custom font metadata changes. Parent placement/opacity does not require redrawing the artwork. |
| Text fonts | Same local font file metadata and size, or same built-in font size. | Font file changes, size changes or eviction. At most 16 retained text font objects per scene. |
| Isolated group contents | Dimensions, ordered child content, styling and local placement match; descendants have no animation. | Any child's resolved content/geometry/order/dependency changes. Parent group placement/opacity/filter/rotation can change without rebuilding children. |
| Static resize/rotation variants | Same underlying content, requested raster size and rotation. | Content/size/rotation changes. Animated variants use the separate reuse LRU when eligible; large/dynamic-group finishing transforms remain transient. |
| Small animated layer variants | Same source bitmap, resize and rotation, up to 2 MiB per variant. | Changed base bitmap/size/angle; stored separately from the original asset LRU. |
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
a **16-text-font** sublimit, shared across asset/layer/group/transform/font caches.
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
reused across different state builds; details and bounds follow below. Dirty-
rectangle updates and composing directly at reduced output resolution are not
implemented. Changed work still uses the native scene canvas.

**Render now** clears these per-scene persistent caches before a forced build,
then rereads/rebuilds artwork. Duplicate content can still share work *within*
that fresh build, so a forced render can report cache hits. **Reload scene**
creates a new renderer/cache and rereads YAML/includes/components. Integration
unload releases its renderer; cache ownership is not process-global.

## Animation and encoded-output reuse

A frame plan records each node's selected picture, content dependencies and
validated effective geometry (rounded position/size, rotation, opacity, filters
and blending). It uses group-local coordinate spaces and full draw order.
Therefore a pose shared by two trajectories/FPS settings can share work, while
changing a timeline cannot accidentally serve the old picture at the same index.
All source/path/geometry and conservative pixel/work/encoded limits still apply
before reuse. No state/Jinja dependency evaluation is bypassed.

Native sample reuse skips composition; animated group reuse can skip child drawing
even if a background changes. The static prefix is built lazily, at most once per
build, only when a missing sample needs it. Camera/image requests for the same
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

### Additional reuse memory limits

A separate demand-filled **16 MiB accounted / 128-entry LRU** holds native frames,
animated-layer variants, animated-group samples and encoded payloads. Together with the original 32 MiB
render LRU, the accounted persistent ceiling is **48 MiB per scene**, excluding
the existing last-good payload/clip, temporary working memory and native/Python
object overhead. This is not a process-RSS cap or an eager reservation.

- Native frames are admitted only when **all distinct samples** fit within half
  the reuse budget and at most **8 MiB**. Otherwise full-frame raster retention is
  skipped to avoid sequential-cache thrashing; encoded/group reuse still works.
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
| `metadata_time` | Seconds | Input/path/stat checks, output/timeline preparation, complete-output key and canvas definition validation. |
| `asset_time` | Seconds | Asset/font lookup/read/decode, primitive rasterization, prepared layer resizing and group dependency keys. |
| `composition_time` | Seconds | Sample planning/geometry checks, actual prefix/sample composition, group cache lookup/build, transforms and needed canvas allocation. |
| `resize_time` | Seconds | Final output resizing only; layer/group geometry is counted in asset/composition time. |
| `encode_time` | Seconds | PNG/JPEG/static WebP and animated WebP encoding across both outputs and all samples. |
| `reuse_time` | Seconds | Output pixel hashing and encoded-payload lookups; native/group/layer sample lookup is counted in composition time. |
| `cache_hits` | Mapping of integers | LRU hit counts by `asset`, `layer`, `group`, `transform`, `font`. Includes sharing within a build, not just reuse from an earlier build. |
| `cache_misses` | Mapping of integers | Same categories; a miss may be too large to retain. Local per-clip static-group reuse and complete-output hits do not increment these counters. |
| `cache_evictions` | Integer | LRU/entry/font-limit evictions during this build; explicit cache clearing is not an eviction. |
| `cache_bytes` | Bytes | Accounted persistent unencoded entries retained at successful-build completion. **Not** the older top-level diagnostic `cache_bytes`, which measures encoded frame/clip payloads. |
| `cache_entries` | Integer | Retained entries at successful-build completion, including fonts. |
| `cache_limit_bytes` | Bytes | Accounted per-scene limit: `33554432`. |
| `cache_entry_limit` | Integer | Per-scene entry limit: `256`. |
| `reuse_cache_hits` | Mapping of integers | `frame`, `group_frame`, `layer_frame`, `encoded`, `clip` reuse hits. Encoded/clip hits include LRU, current-build and current-last-good-payload borrowing. |
| `reuse_cache_misses` | Mapping of integers | Same five categories; encoded misses can include both semantic and pixel-key probes. Not a count of output samples or actual encodes. |
| `reuse_cache_evictions` | Integer | Additional reuse-LRU evictions during the last successful build. |
| `reuse_cache_bytes` | Bytes | Additional LRU accounting only, not last-good borrowed payloads, Python overhead, temporary rasters or the original 32 MiB render LRU. |
| `reuse_cache_entries` | Integer | Additional LRU entries retained at success. |
| `reuse_cache_limit_bytes` | Bytes | Fixed `16777216` (16 MiB) per scene. |
| `reuse_cache_entry_limit` | Integer | Fixed `128`. |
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

Treat results as **synthetic local measurements**, not an HA/dashboard SLA.
Encoding can become the dominant cost after drawing is accelerated; smaller
output dimensions or existing PNG compression settings can help that workload.
Cache eviction, very large sources, frequent content changes and animation clips
will have different results. Use your entity's metrics to choose the next step
rather than assuming a universal speedup.
