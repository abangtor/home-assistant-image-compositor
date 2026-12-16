# Rendering performance and caches

Available in **0.10.0**, with no YAML or Configure changes required. Image and
camera outputs share one worker/cache per scene entry.

## What is reused

| Cache | Reused when | Invalidated by |
| --- | --- | --- |
| Decoded PNG/JPEG/WebP and rasterized SVG | Resolved file, metadata and SVG target width match. | File metadata/path/target size changes; missing/out-of-root files still fail before lookup. |
| Generated icon, text and shape layers | Resolved content and styling match. | Text/glyph/color/geometry/style changes, or custom font metadata changes. Parent placement/opacity does not require redrawing the artwork. |
| Text fonts | Same local font file metadata and size, or same built-in font size. | Font file changes, size changes or eviction. At most 16 retained text font objects per scene. |
| Isolated group contents | Dimensions, ordered child content, styling and local placement match; descendants have no animation. | Any child's resolved content/geometry/order/dependency changes. Parent group placement/opacity/filter/rotation can change without rebuilding children. |
| Static resize/rotation variants | Same underlying content, requested raster size and rotation. | Content/size/rotation changes. Animated transform variants and dynamic group transforms are deliberately not retained across builds. |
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

Animated transforms are computed while building a clip instead of retaining one
large raster variant per output sample, which would evict useful static artwork.
This release does not reuse individual encoded animation frames across different
state builds or implement dirty-rectangle composition. It still caches and loops
the completed animation normally.

**Render now** clears these per-scene persistent caches before a forced build,
then rereads/rebuilds artwork. Duplicate content can still share work *within*
that fresh build, so a forced render can report cache hits. **Reload scene**
creates a new renderer/cache and rereads YAML/includes/components. Integration
unload releases its renderer; cache ownership is not process-global.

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
| `metadata_time` | Seconds | Input/path/stat checks, output/timeline preparation, complete-output key and initial canvas setup. |
| `asset_time` | Seconds | Asset/font lookup/read/decode, primitive rasterization, prepared layer resizing and group dependency keys. |
| `composition_time` | Seconds | Static-prefix and per-sample composition, group cache lookup/build, layer transforms and frame-canvas creation. |
| `resize_time` | Seconds | Final output resizing only; layer/group geometry is counted in asset/composition time. |
| `encode_time` | Seconds | PNG/JPEG/static WebP and animated WebP encoding across both outputs and all samples. |
| `cache_hits` | Mapping of integers | LRU hit counts by `asset`, `layer`, `group`, `transform`, `font`. Includes sharing within a build, not just reuse from an earlier build. |
| `cache_misses` | Mapping of integers | Same categories; a miss may be too large to retain. Local per-clip static-group reuse and complete-output hits do not increment these counters. |
| `cache_evictions` | Integer | LRU/entry/font-limit evictions during this build; explicit cache clearing is not an eviction. |
| `cache_bytes` | Bytes | Accounted persistent unencoded entries retained at successful-build completion. **Not** the older top-level diagnostic `cache_bytes`, which measures encoded frame/clip payloads. |
| `cache_entries` | Integer | Retained entries at successful-build completion, including fonts. |
| `cache_limit_bytes` | Bytes | Accounted per-scene limit: `33554432`. |
| `cache_entry_limit` | Integer | Per-scene entry limit: `256`. |
| `asset_bytes_read` | Bytes | Compressed source file and custom-font bytes actually read during this build; cache reuse contributes zero. Not source pixel size, total source metadata bytes, or browser traffic. |

Timings exclude HA Jinja/condition evaluation, queue wait and network/browser
latency. For animation they cover the entire clip. Stage sums can be slightly
less than `render_time` because bookkeeping falls between measured stages.
Metrics contain no paths, entity IDs, text content, cache keys or image bytes.

## Reproducible development benchmark

From a development checkout with its dependencies installed:

```sh
PYTHONPATH=. .venv/bin/python scripts/benchmark_renderer.py --repeats 10
```

The benchmark draws a deterministic noisy 1038×584 background and 17 grouped room
badges, changes one group's opacity per update, excludes the first two updates
from warm medians and verifies identical PNG hashes. It compares persistent
caching/fast blending against disabled persistent caching/general blending in
the same renderer. The reference mode is not a separate checkout of an older
release. It reports first-build time, warm median, stage/counter snapshots and
speedup, with no timing assertion in unit tests.

Treat results as **synthetic local measurements**, not an HA/dashboard SLA.
Encoding can become the dominant cost after drawing is accelerated; smaller
output dimensions or existing PNG compression settings can help that workload.
Cache eviction, very large sources, frequent content changes and animation clips
will have different results. Use your entity's metrics to choose the next step
rather than assuming a universal speedup.
