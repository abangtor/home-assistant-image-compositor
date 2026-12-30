# Scene schema v1 and runtime

For user-facing fields, defaults and limits, use the **[complete configuration
reference tables](configuration.md)**. This page explains implementation/runtime
behavior rather than serving as the option catalog.

Implemented by version 0.23.0. No scene-provided JavaScript, CSS interpreter or Inja engine.

## YAML contract

Unknown fields are rejected. A per-load PyYAML SafeLoader subclass resolves
allowlisted `!include` and `!include_dir_*` tags before schema validation, without
modifying global YAML constructors or templating whole documents. Secrets, env
expansion, arbitrary custom tags and Python objects remain unsupported.

- `version`: integer `1`.
- `canvas`: positive integer `width`, `height` (1–4096), total ≤16 million pixels;
  optional `background` as `#RRGGBB` or `#RRGGBBAA` (default transparent black).
- `layers`: ordered list, bottom to top; ≤128 layers, each with unique string `id`.
- `variables` (optional at scene/layer level): named literal values or scalar
  Jinja templates, evaluated in declaration order; layer values shadow scene
  values. Native HA template results allow lists/bools/numbers, not just strings.
  Templates inside nested literal lists/maps are not recursively evaluated.
- `conditions` (optional per layer): native HA condition list, implicitly AND,
  including state, numeric state, template, and/or/not, sun, time, etc. Uses HA's
  `entity_id`, not frontend `entity`. Conditions are validated/compiled via HA
  helpers. Conditions are checked after layer variables and before image fields.
- Optional `svg_elements` on a source SVG targets IDs with typed transforms/paint
  or timeline tracks; static XML remains safe-subset only.
- Each layer has exactly one content field: `source` (local static raster/SVG path), `animated_source` (GIF/WebP/APNG), `icon`
  (literal/Jinja `prefix:name`, bundled MDI or a configured local pack), `frames` (2–120 static picture paths), `text`,
  `shape`, or `group`. See [the drawing reference](configuration.md#text-layers). Sequence
  settings include mode/reverse/holds/skip opt-in. `icon_style` is only valid on icon layers.
  Image layer behavior is unchanged.
- `opacity`: literal/Jinja number 0–1, default 1.
- `hue`: literal/Jinja rotation in degrees, default 0, modulo 360.
- `saturation`: literal/Jinja multiplier 0–100, default 1; 0 is grayscale.
- `blend_mode`: static `normal` (default), `lighten`, `screen`, `multiply`, `add`.
- `layout`: optional `left`, `top`, `width` as pixel numbers or percentage strings
  (Jinja allowed); defaults `50%`, `50%`, `100%` for images. Icon width defaults to `auto` (native badge size).
  Percentages are relative to
  canvas dimensions. Width preserves aspect ratio. `anchor` is static `center`
  (default) or `top_left`. Out-of-canvas pixels are clipped; width must round to
  at least one pixel. CSS units other than `%` are not supported.
- `rotation`: literal/Jinja clockwise degrees for the complete layer (fixed bounds).
- `animation`: optional static duration/fps/loop timeline; `animate` on layers
  defines from/to tracks with easing and ping-pong. See [animation](animation.md).
- `watch_entities`: optional additional entity dependencies, combined with automatic
  discovery from native conditions and HA Jinja render information.

Variable values, source/icon/frames paths, opacity/hue/saturation/rotation, icon_style values and
layout numeric fields and animation track endpoints support templates. Canvas/IDs/layout anchor/blend mode/YAML structure are
static. Booleans, NaN/Infinity and out-of-range numeric results are rejected by
the renderer. Invalid active layers fail the render; no silent partial frame.

## Color and alpha

1. Decode static raster to RGBA, apply EXIF orientation and alpha-safe resizing.
2. Apply CSS sRGB hue rotation, clip, then saturation matrix, clip. Alpha does not
   change. Red artwork is the reference for HA hs hue, not an absolute-hue setter.
3. Effective source alpha = source alpha × layer opacity.
4. Apply the RGB blend function with source-over alpha composition.
5. Encode once as PNG, JPEG or WebP for the selected HA image/camera proxies.
   PNG preserves RGBA and exposes compression 0–9; WebP defaults to lossless with
   alpha. JPEG flattens RGBA onto the configured RGB background before encoding.

For straight RGB colors Cb/Cs and alphas ab/as, `ao = as + ab*(1-as)`.
Premultiplied output RGB is
`as*(1-ab)*Cs + as*ab*B(Cb,Cs) + (1-as)*ab*Cb`; divide by ao if nonzero.
Normal B=Cs, lighten=max, screen=1-(1-Cb)(1-Cs), multiply=Cb*Cs,
add=min(1,Cb+Cs), channelwise in normalized sRGB. RGB is zero where output alpha
is zero. Chunked NumPy operations bound scratch memory; the output is uint8.

## Runtime

- Validated config flow → scene summary → config entry → coordinator → loader,
  HA Jinja and native conditions. Reconfigure changes file/name; options configure
  one or both output entities, encoding and update timing. Existing entries retain
  their output selection and defaults; legacy `entity_type` is read until the next
  save normalizes it to an `entity_types` list.
- Variables and active layer fields resolve on HA's event loop; rendering, file
  access and output encoding run in HA's executor. A per-scene lock serializes jobs.
- A state-event listener filters native condition entities, current Jinja RenderInfo
  entities/domains, and explicit `watch_entities`. Nested/inactive condition branches
  are included; attribute changes count. Dynamic template dependencies are rebuilt
  per snapshot. Broad templates, opaque conditions and template errors have a safe
  wider-listening fallback. No HA template rate-limits delay state updates.
- The listener starts before the initial render. First relevant events run a
  leading-edge refresh. A dirty/revision loop drains changes made during worker
  awaits without routing them through the HA debounce timer (which can drop
  locked requests on older HA versions). Superseded results are not published.
  Follow-up bursts can be coalesced after completion; 0 ms disables the cooldown.
- A configurable coordinator interval (default one minute) handles time templates/conditions and source
  file metadata changes. Time transitions are not guaranteed second-exact.
- A worker-owned cache compares resolved fields plus canonical source paths,
  byte sizes, mtime and ctime. Unchanged inputs reuse PNG bytes and timestamp. Settings reload creates a new worker cache.
- `image_compositor.reload` reloads YAML/recompiles and renders.
  `image_compositor.render` forces encoding without reloading YAML. Both accept
  optional `entry_id`; otherwise all loaded scenes are targeted.
- Initial failure → unavailable entity with `render_error`; later failure → keep
  last successful image/timestamp and expose the error. Correct and reload YAML;
  transient asset failures recover on subsequent state/periodic updates.
- Unload cancels subscriptions/timers, marks the coordinator stopped and waits
  for its existing worker. A completed late worker cannot publish a fresh frame.

## Security and limits

Scene paths resolve canonically inside `/config`. Relative assets resolve from
the canonical scene directory and must remain inside `/config`. `/local/foo.png`
maps to `/config/www/foo.png` and must remain inside `/config/www`, including
symlink resolution. Absolute asset paths, URL schemes, queries, fragments, NULs
and backslashes are rejected. No external HTTP or execution. Explicit `animated_source` supports bounded GIF/WebP/APNG imports. Static SVG files use
a restricted, bounded subset with no resource loading.
Use plain local filenames without old browser `?version=` cache busters.

Limits: YAML 1 MiB per document/4 MiB per expanded load, 128 layers, 32 MiB per source, 128 MiB source bytes,
16 MP per canvas/source/resized image and 128 MP combined source+resized pixels.
Resized dimensions are capped at 4096. Pillow decompression-bomb warnings become
errors. Output arrays are bounded; there is no unbounded decoded-image cache.
The config directory is assumed to be operator-controlled; this is not a sandbox
for malicious administrator-written Jinja or concurrent filesystem replacement.

## Output lifecycle

The native multiple-selection **list** selector renders Image/Camera checkboxes.
Setup, reconfigure and options reject an empty selection. New scenes default to
Image only; one scene can load both platforms and its two management buttons.
Both entities reference the same coordinator and cached `RenderedFrame`, including
its timestamp, content type, total render duration and last-render error. Its
`outputs` mapping holds pre-encoded bytes per domain. One composition is resized
and encoded once per distinct selected output size in the executor; same-sized
outputs share bytes. The legacy `content` field holds the first selected variant. HTTP requests
never perform a second render.

Registry identities use the scene entry ID, independently within each domain.
Deselection unloads the platform and marks existing registry entries disabled by
the integration; reselection only clears integration-owned disables. User disables
are respected. Registry IDs/customizations are not deleted. Unload uses the
platforms actually loaded, even after options change. Both output IDs are excluded
from the coordinator's own state-event listener, preventing render feedback loops
when templates watch all states.

## Remaining work

- Live HA install/dashboard smoke test (not performed automatically).
- Newer HA version matrix and Marketplace default-catalog submission.
- Richer diagnostics and advanced image transforms.

## Camera/frontend latency

The still-camera `auto` dashboard mode has an independent roughly 10-second
thumbnail poll in HA's frontend. Backend events cannot change that card timer.
`camera_view: live` uses an event-driven multipart cached-frame feed instead.
Frames carry their actual MIME type, are sent twice to flush browser buffering,
and do not trigger extra rendering. JPEG is recommended for client compatibility.
A 15-second heartbeat detects disconnected clients; stream listeners/waiters are
removed on cancellation/disconnection or scene unload. No HLS/video feature is
advertised. Image/camera entity-picture URLs include the frame revision timestamp
for cards that consume the attribute; the standard image entity also publishes
its image_last_updated state. Live browser delivery still needs a viewer smoke test.

## Icon badge rendering

`icon_style` defaults: `size: 32`, `padding: 8`, `color: '#ffffff'`, `opacity: 1`,
`background: '#20252ecc'`, `background_opacity: 1`, `shape: circle`,
`border_color: '#00000000'`, `border_width: 0`, `border_radius: 8`, `rotation: 0`.
All values may be Jinja templates. Size is 1–512 pixels; padding is 0–256 pixels,
so a native square badge is bounded to 1024 pixels per side. Border width is
0–half the badge side; corner radius is clamped to half the side. Rotation is a
clockwise, modulo-360 glyph rotation, fitted back into the glyph box.

Glyph and background opacity independently multiply their respective color alpha;
the layer opacity then multiplies the whole badge's resulting alpha. Border color
alpha is respected and composited over the background. Shapes are circle,
rectangle, rounded_rectangle, or none (transparent padding, no background/border).
Glyph/background/border are anti-aliased before passing through the existing RGBA
hue/saturation/blend/positioning pipeline, output encoding and cache. Generated
icon pixels count against the same per-scene decode/resize budget as images.

Pillow uses the bundled MDI 7.4.47 TTF and codepoint map; there are no runtime
network requests or SVG interpretation for MDI badges. Only map-listed
mdi names are accepted. Font instances are bounded to 16 cached sizes, guarded
for concurrent scene workers; metadata is loaded once. Glyph drawing and all
font/file work run in the executor. Colors/numbers/names are checked after
resolution; errors retain the last successful scene frame. Bundled notices and
archive integrity are documented in THIRD_PARTY_NOTICES.md.

## Confined YAML includes

`SceneYamlReader` runs in the executor and implements `!include`, `!include_dir_list`,
`!include_dir_named`, `!include_dir_merge_list` and `!include_dir_merge_named`.
Includes resolve relative to each including file and are canonicalized against
/config, including symlinks. Directory traversal is deterministic (sorted relative
paths), bounded and does not follow symlink directories; hidden paths and
secrets.yaml are skipped for directory tags. Named includes reject duplicate stems;
merge-named follows last-file-wins semantics. Merge tags enforce container types.

Each load owns its active include stack, document/reference count and byte budget.
Cycles, >16 active documents, >256 reads/references, >4096 scanned entries,
>1 MiB/doc and >4 MiB/load fail without installing a partial scene. Missing files
and syntax errors retain helpful file context. Anchors cannot cross documents;
merge-key `<<: !include` and lists of mapping includes are supported. Source asset paths retain the main scene
as their base. Reload rereads all fragments; periodic state refresh does not poll
YAML changes. Existing config-flow and runtime loading share this same reader.

## Included mapping merges and explicit layer lists

Before PyYAML flattens `<<:`, IncludeLoader resolves allowlisted include nodes into
mapping/sequence nodes. Internal IncludedValueNode instances carry values already
constructed by the confined SafeLoader; they are not a public/custom YAML tag and
cannot construct arbitrary objects. No dump/reparse step or unsafe loader is used.
Mapping order and scalar types survive unchanged. PyYAML applies its normal shallow
precedence to nested/non-scene merges. Scene-root collection composition is applied
after construction (see [scene-root composition](#scene-root-composition)).
Invalid merge values and cyclic merge aliases fail. All include budgets still apply.

The scene schema flattens explicit nested layer lists, allowing a `layers` list of
single-layer and multi-layer includes. Flattening preserves order, rejects cycles,
and bounds depth/items/final layers (16/4096/128); existing unique-ID validation
still runs. Explicit `layers: [!include lights.yaml, !include icons.yaml]` remains
available alongside complete scene-fragment composition.

## Scene-root composition

For a document root with scene layers and `<<:` sources, the loader retains merge
members in declared order before YAML flattens them. After safe construction it:

- concatenates members' layer lists, unless the root has an explicit local layers
  field, in which case that field replaces the included defaults;
- combines variable dictionaries recursively without changing declaration order;
  first include wins conflicts, then local variable keys override included keys;
- unions source/local watch_entities in order without duplicates;
- concatenates availability conditions when any contribution is a list, including
  local conditions after merged sources; scalar-only gates retain YAML precedence.

Version/canvas/other keys and nested style merges keep normal YAML precedence.
Composition does not mutate source mappings and variable recursion is guarded to
16 levels with cycle detection. Final layer flattening, schema validation, unique
IDs and all file/path budgets still apply. This scene-aware root behavior is an
intentional extension beyond YAML's shallow merge semantics so full floorplan and
icon scene fragments compose naturally.


## Availability and render timing

The optional scene-root `availability_template` (overridden by non-empty UI
availability text) is syntax-validated at scene compilation and selected on every
scene reload. It is evaluated before scene/layer variables
and conditions, using HA boolean conversion and native RenderInfo dependency
collection. Lists default to AND; `availability_mode: or` selects any-true
combination over the full flattened list. All entries evaluate without
short-circuiting, and runtime errors count as false entries while remaining
reported. Empty gates are unrestricted in either mode. A false combined result
pauses composition and marks both outputs unavailable while
retaining last-good data. Availability dependencies stay subscribed while paused.
The coordinator notifies listeners even when the cached frame is unchanged, so
availability transitions propagate to entities and live streams. Runtime template
errors contribute false, log once per changed error and recover on state/periodic checks.

`render_time` uses a monotonic clock around successful executor renders (asset
checks, decode, composition, resize and encoding). Cached returns preserve the
frame duration. It excludes templates, event-loop/queue delays and delivery.
Output dimensions default to zero/native. A single zero axis preserves aspect
ratio; explicit nonzero axes force exact dimensions. Resolved sizes obey the same
4096-side/16-megapixel bounds; invalid sizes fail without publishing partial output.
Diagnostics omit the availability template, which can contain private values.


## Cached animation clips

`animation.py` validates timeline limits and samples explicit tracks; endpoints
are resolved alongside other layer templates on HA's event loop, with dependency
tracking. Schema v1 remains backward compatible. The renderer fingerprints the
resolved tracks, timeline and source metadata, decodes each source once, and
composites the static prefix once. It then samples the remaining ordered layers,
resizes each output resolution and caches animated WebP plus camera JPEG frames.
Whole-layer rotation has a fixed footprint. Animated input files remain rejected.

`RenderedFrame` retains per-output MIME types, camera frame bytes, millisecond
frame durations and looping semantics. Camera snapshots return the first JPEG;
the image proxy returns raw animated WebP. Entity MIME properties update when
conditions transition between static and animated image output. Cameras for
scenes declaring animation stay JPEG even while tracks are inactive. Camera live connections
use monotonic playback clocks, skip missed frames under backpressure, wake for
clip changes and stop on availability/unload. No frame timers run in the
coordinator and no HTTP request invokes the renderer. Cache hits preserve both
timestamp and render duration. WebP encoding can coalesce duplicate frames.

Budget checks cover frame count, canvas/output cumulative pixels, repeated layer
work and encoded cache bytes, on top of existing asset/dimension limits. Rejected
renders do not replace the previous clip. Timing includes building/encoding the
complete clip, not playback. See [limits and attributes](animation.md#limits-and-attributes).


## Picture sequence sampling and memory

`frames` paths are resolved separately as HA template values and collected for
state dependencies. The shared loader validates sequence shape, hold counts and
whether the declared timeline samples all source positions (unless skip opt-in is
set). Runtime rechecks the resolved snapshot. Source selection uses rational
frame-start timestamps to avoid rounded-millisecond boundary skips; output hold
times still sum to the rounded root timeline duration. Uniform sequences fit one
source cycle into the clip; explicit holds supply a source period with loop,
one-shot clamp or reflected ping-pong ordering. Reverse preserves per-picture holds.

Renderer source metadata includes every picture for invalidation. Unique canonical
paths stat/decode once per render, with actual-byte and remaining-pixel guards
before full decode. Sequence images must share an EXIF-oriented footprint. The
static prefix releases its rasters after composition, and resized sources release
unneeded originals before clip encoding. Sequences and transform tracks share
one bounded cached clip, not one worker or timer per source frame/viewer.

Output metadata includes dimensions, encoded bytes and input sequence counts;
privacy-safe diagnostics include de-duplicated total cache bytes. Setup summaries
show timeline and source-picture count. Encoding controls for animated WebP/JPEG
remain exposed even for static PNG, and options validation checks inferred output
size against the currently loaded canvas. See [picture sequences](picture-sequences.md)
for the source/reference and runtime limits.


## Current error presentation and recovery

HA's coordinator may retain `last_exception` after a successful refresh. The
compositor's `render_error` property gates that historical value on the current
`last_update_success` flag; both output platforms and diagnostics expose current
failure status, not stale exception history. Success clears active error attributes
without discarding the last-good frame or depending on whether cached bytes changed.

Some HA versions suppress notifications for consecutive failed refreshes. The
compositor records the error last delivered to listeners and publishes a missing
error transition after refresh only when its text changes. This covers buttons,
services, state-driven and periodic refreshes without duplicate success/failure
notifications or repeated identical-error spam. Failed reloads remain errors;
no error is cleared merely because a reload was requested. HA logs stay intact.


## Text, drawing, SVG and recursive groups (0.8.0)

HA compiles conditions/templates recursively and snapshots resolved text/style/
geometry with inherited group variables. Children are globally ID-unique and count
against the 128-node budget. Groups have fixed local canvases, clip children, and
apply their own alpha/blend/transforms after isolated composition; percentage tracks
sample in each node's parent space. Static group contents cache within a clip.
Pillow draws bounded text/geometry; small shapes supersample 4×. Text fonts use
local confined paths with metadata-based invalidation. SVG XML is UTF-8/size/tree-
bounded and allowlisted before native resvg rasterization, excluding all resource-
loading constructs and disabling system fonts. SVGs rasterize at requested/max-track
width, share per-render path+size cache entries and enter existing raster budgets.
See [all fields](configuration.md#text-layers) and [runnable examples](drawing.md).


## Reusable layer templates (0.9.0)

`SceneYamlReader` safely constructs a local `ParameterRef` for `!param` without
changing PyYAML globals. Root scene composition unions named component libraries
(including template-only fragments), preserving first-source/local atomic override
semantics independently of variable deep merges and layer concatenation.
`TemplateExpander` clones the library, binds required/default inputs, substitutes
typed references, overlays common instance fields and adds input variables before
body variables. Concrete root layers receive caller IDs; descendant groups and
instances receive hierarchical namespaces. Nested definitions are expanded before
normal SCENE validation, so existing HA compilation, watchers, rendering, animation
and asset confinement work without special renderer branches. Conditions append
rather than disabling template guards. Bound value/depth/instance/list-visit budgets
and cycle detection prevent recursive/alias expansion from escaping normal scene
limits. Each reload rebuilds the entire expansion from a fresh reader.
See [all fields](configuration.md#reusable-component-templates) and [the guide](components.md).


## Persistent worker caches and profiling (0.10.0)

A renderer-owned, demand-filled LRU retains assets/primitives/static groups/static
geometry/fonts across successful snapshots. Hash keys bound retained metadata
size; metadata/path confinement and logical source/pixel budgets precede reuse.
Group dependency keys propagate child and font/asset metadata changes bottom-up
without depending on the parent background or parent placement/filter. Dynamic
transform variants are excluded to avoid frame-sized LRU churn and stale timeline
results. Reference counts remain borrowed safely during eviction. A lightweight
group footprint replaces unused blank rasters during preflight. Complete-output
keys include encoding/output settings and hash the scene once rather than storing
repeated parent trees. Force builds clear caches, reload replaces the renderer,
and failed builds retain previous successful bytes/timings. Normal opaque blend
shortcuts retain reference pixel rounding; all other paths use general composition.
See [limits, profile fields and benchmark methodology](performance.md).


## Pose and encoding reuse (0.11.0)

Build sample plans from concrete geometry and selected raster dependencies in
parent coordinate spaces after existing validation/preflight. Frame keys retain
canvas/background/draw-order semantics; animated-group keys exclude the parent
background and use their own child sample plans. Canvas/prefix allocation is lazy.
A separate bounded reuse LRU holds small animated layer variants, native/group samples and encoded
payloads; current-sample output rasters remain shared without persistent admission.
Packet keys include output dimensions and format-specific settings, with bounded
row-wise pixel hashing as a fallback. Equivalent consecutive visual runs with
identical summed holds/loop/settings can share a whole WebP container; otherwise
rebuild it fully from reused images. Do not splice compressed WebP chunks.
Reuse borrows last-published payloads through bounded metadata aliases rather than
retaining unbounded prior clips. Commit aliases only after success; clear staging
on every exit. Force bypasses borrowing and clears both LRUs. Keep all logical
pixel/work/encoded limits on hits. See [memory, metrics and benchmarks](performance.md).


## Conservative dirty composition (0.12.0)

Snapshot root IDs/signatures and clipped footprints against an immutable native
canvas; keep at most one private anchor backed by the existing reuse LRU. Compare
common-root order and native canvas/background before unioning changed old/new
bounds. Repaint from background upward (or the current static prefix for animated
samples), preserving all intersecting current roots and compositing them with
origin-shifted geometry; group internals still draw at full local dimensions.
Use safe transformed alpha coverage for leaves, conservative group/large-variant
coverage, and a bounded alpha-metadata subcache. Full fallback covers evictions,
capacity/large unions/order/canvas changes and intersecting root matrix filters.
Always copy a baseline before patching, preserve source/geometry/work validation,
and commit anchors only after successful encoding. Native or encoded hits need
no dirty work. See [eligibility, metrics and benchmark](performance.md).


## Opt-in working-resolution projection (0.13.0)

Resolve final output sizes against the declared scene before projection. Select a
reduced working grid only if the Configure checkbox is enabled and all selected
outputs need less than native size in both axes. Keep native composition when any
axis needs native or larger size. Project a private resolved snapshot in the
worker: native-unit positions/widths/tracks, primitive geometry/strokes and
text/icons scale into the new grid; groups recursively project their local spaces.
Keep the HA-loaded scene and template coordinate system unchanged. Delay assigning
projected source-auto widths until all sequence sources have been read so SVG
pictures retain consistent intrinsic decode sizes.

Use working dimensions for frame keys, dirty snapshots, composition, group/transform
caches and animation-work budgets. Continue checking declared canvas/numeric bounds,
native raster source limits, final output sizes and encoded caps. Do not claim
pixel equivalence: text hinting, thin strokes, integer geometry and antialiasing
can differ. Default-off keeps the native composition path. Report both scene and
working dimensions/scales plus the selection reason in render_metrics.

After WebP encoding, inspect the container mode before publishing. If opaque
rectangular crops cause libwebp to drop the alpha flag despite transparent input
pixels, retry with full keyframes; keep normal delta compression for other clips.
This fallback fixes transparent borders, but can increase encoding time/bytes.
See [working-resolution behavior and benchmark](performance.md#optional-output-resolution-rendering).


## Static animation backdrop reuse (0.14.0)

Derive the prefix key from the working canvas and ordered sampled plan entries of
roots before the first dynamic root, after complete asset/style/geometry/budget
validation. Group content keys propagate recursive child geometry and dependencies.
Request the prefix only when a missing sample or dirty patch needs composition;
whole/native/encoded hits must not allocate or probe a backdrop unnecessarily.

Keep at most one read-only NumPy RGBA array under the existing reuse-LRU `prefix`
category, admitted only at ≤8 MiB and half the configured internal reuse budget.
Do not add an unaccounted renderer field or pin it against eviction. Copy before
writing a suffix or dirty patch, and clear source references after prefix
acquisition just as after a fresh build. Replace the dedicated prefix slot on a
new prefix miss; force clears it, reload creates a new worker. Valid immutable
cache data may survive a failed build without changing the published last-good
frame/clip. Report actual prefix builds/working area and reused area, plus the
ordinary LRU hit/miss counters. The `prefix_reuse` renderer argument is internal
for tests/benchmarks, not a scene or Configure field.
See [behavior and memory bounds](performance.md#static-animation-backdrop-reuse).


## Animated container imports (0.15.0)

Validate `animated_source` as an exclusive content type requiring a scene timeline.
Resolve/validate all file metadata before whole-output reuse. Copy import snapshots
privately, decode each canonical container once, and expand its playable frames
into the existing sampled sequence path with embedded holds unless overridden.
Pillow applies frame blend/disposal; exclude APNG default posters. Charge all
imported RGBA canvases to source pixel budgets and retained asset-LRU costs, not
just the selected samples. Bound decoding to 120 frames / 64 MP per container,
128 MP combined scene source/resized work and 256 expanded references. Retain
original file metadata and per-picture index in content keys. Release temporary
container ownership after preparation. Preserve timeline quantization, sequence
skip guards, transforms/groups, output reuse and last-good failure semantics.
See [import semantics and limits](animated-sources.md).


## SVG element controls (0.16.0)

Validate 1–32 ID bindings with nine typed properties and origin. Static controls
do not create a timeline; recursive dynamic discovery includes element tracks.
Prepare target-sized SVG variants on the worker using the same root sample clock,
then feed generated rasters into ordinary sampled composition/output caching.
Preserve base XML transforms inside outer delta wrappers; update only allowlisted
paint/opacity/dash attributes. Require unique supported drawable/group targets.
Revalidate original and generated XML limits/safety; hash pose lookup keys, charge
all variant raster areas to 64 MP per layer /128 MP combined scene budgets and
existing asset LRU costs. Release temporary owners after preparation. Count these
as generated samples, not picture-sequence input references. Keep input snapshots
private, metadata/binding/timeline/width keys complete, and last-good recovery.
See [all controls and coordinate semantics](svg-elements.md).


## Non-destructive visual root editor (0.17.0)

Use an opt-in admin-only native sidebar and WebSocket API, never a config-panel
domain override. Static asset registration is once per runtime; sidebar ownership
is reference-counted across enabled entries and removed on last unload. Keep the
native Options form accessible. Headless setups skip panel registration.

Capture the parsed source fingerprint before native condition compilation; record
root layout metadata/source, effective-layout and watched-state revisions only after a successful,
non-superseded worker result. Apply scene-file-bound literal root overrides to a
private resolved snapshot before rendering. Never mutate loaded definitions or
source files, and preserve original untouched-axis rounding. Block dynamic positions,
unknown/child IDs and new hidden-root edits.

On get/save, reread the bounded YAML/include graph on the worker. Under the scene
lock, compare loaded-source semantics and current settings revisions after that
await; recheck entry/runtime/enablement, render freshness and preview availability
before merging only the layout option into native config-entry storage. Preserve
other settings; normal update listeners reload the helper. Redact saved mappings
from diagnostics. API authorization is server-side, not only sidebar visibility.
Keep data in DOM text/attributes, native same-origin preview URLs, explicit Save,
no automatic retry, discard confirmations and request-order guards.
See [controls, persistence and validation scope](editor.md).

### Isolated editor draft rendering (0.18.0)

Only editor-enabled scenes retain the last resolved data-only snapshot. The admin
`preview` WebSocket action shares Save's root validation/CAS and adds an expected
watched-state revision, one-in-flight/750ms scene throttle, and post-worker
source/state/settings checks. It deep-copies the snapshot, resets editable root
axes to raw static YAML coordinates, then applies the submitted complete map.
A separate short-lived renderer projects to at most 1024 px longest side, samples
only the first animation pose, encodes PNG within 6 MiB, uses an 8 MiB asset LRU and
no reuse cache. Normal path/SVG/source/work budgets remain; animation imports
can still decode the bounded full container. The live renderer/frame/options
are never modified. Serialization under the scene lock avoids concurrent workers
on the same scene; an expensive preview can delay a queued normal render.
Frontend debounce/single-inflight and revision tokens discard superseded images;
failed requests retain drafts and are not retried. Local bounded 50-step history,
search, viewport controls and unsaved-browser warning require no extra storage.


### Explicit source editing (0.19.0)

The admin source actions share a global source-write lock and the current scene
lock. A scoped SourceReader records raw include bytes, refusing hidden/secrets/
non-YAML files; readers for ordinary rendering keep existing behavior. Per-reader
in-memory substitutions validate the full scene without temporary source writes.
Compile native conditions/Jinja on the event loop, then recheck entry/settings
and raw graph revision on the worker before atomic replacement. Private adjacent
backups preserve exact bytes; max20 per file, never automatically deleted. Normal
source limits remain. Only the chosen file changes, no YAML dumping/flattening.
Position overrides remain independent; source mode locks position controls.
Source editing works without a successful render, unlike graphical positioning.
Runtime asset/template failures after saving retain the normal last-good behavior.


### Selected-root Jinja property inspector (0.20.0)

`editor_properties` stores scene-bound scalar variable and position-expression
patches outside YAML. Apply to private source-expanded definitions before HA
resolution; track template dependencies normally. Keep raw definitions for the
inspector and the source fingerprint unchanged. Numeric overrides apply afterward;
property save/reset removes only the target numeric override.

Admin-only property preview/save uses a private resolver and bounded still renderer,
source/settings CAS and post-worker source/state rechecks. No subscriptions or
live output caches are shared with the temporary resolver. Saves update config-entry
options, not YAML files. Root `animate.left`/`top` stays source-edited. Diagnostics
redact inspector values. Drafts and numeric/source modes cannot silently overwrite
each other; original YAML remains visible for recovery.


### Resizable object workspace (0.21.0)

The admin get response adds a limited `object_tree` containing ordered IDs, kinds,
root membership, local expressions/variables and recursive children, not compiled
condition objects. The UI never infers parenthood from ID punctuation. Root APIs
retain their validation scope; selecting a child only inspects it.

Desktop tree/preview/property columns have keyboard-accessible, pointer-captured
resize separators. Bounded numeric pane dimensions alone are persisted to browser
localStorage; no drafts or scene data are stored there. Narrow viewport/container
layouts stack, with independent tree-height adjustment. Search retains ancestor
paths without overwriting expansion state; labels are text nodes. Disconnect and
pointer cancellation release resize state, observers and window listeners.


### Native code-field adapter (0.22.0)

`www/code-field.js` wraps the installed `ha-code-editor` with synchronous raw
`value`, input, pending/read-only, context and native Save contracts. Load through
`window.loadCardHelpers()` and the built-in entities card's `getConfigElement()`
registration chain, or reuse an already registered editor. Production never pins
frontend chunks or imports a CDN. Pass HA context and native completion/toolbar
options; retain defaults for version-specific tools.

Do not use `ha-yaml-editor` to parse/dump raw include-aware documents. Programmatic
native updates are not user input; late mounts are generation-checked. Create a
new native history when file/layer context changes, and block/revert native edits
while pending/read-only. Plain textarea fallback remains labelled and retryable.
Native `editor-save` routes to the same explicit save confirmation, not the
numeric history handler. The UI never stores source text in localStorage.

Tests use the checksum-pinned official HA 20251203.3 frontend wheel in a local
browser fixture. Its runtime is bootstrapped without HA startup; original editor
chunk dependencies and JSON assets are served locally. The wheel and generated
assets remain test-only and are never packaged into the integration.


### Compact object-tree view (0.23.0)

Density is a bounded browser-local enum, independent of scene/source settings and
pane dimensions. Compact desktop/touch metrics keep a consistent single-line row;
Comfortable increases hit targets. Fixed SVG type icons, direct-child counts and
short status symbols free label space. Exact IDs stay in model, ARIA, tooltips and
save requests; only display labels can omit an actual parent's literal prefix.

Filter counts distinguish actual ID matches from shown ancestor rows. Search
forces matching paths open without mutating collapse choices; expansion commands
are disabled until cleared. Reveal selected unfilters and expands only ancestors,
keeps drafts intact, and scrolls the tree rather than the page. Root selection
still uses the same property-draft discard guard. Sibling counts/positions and
root lookup use maps, avoiding quadratic visible-row metadata construction.


### Unsaved YAML preview isolation

`preview_source` uses the existing admin/editor gate and shared per-scene preview
rate/busy guard, then the source lock and coordinator lock. `SourceReader` loads
one in-memory file replacement against the actual include graph. Exact-byte
original/candidate graph hashes protect newly referenced includes as well as the
loaded graph. A private resolver compiles conditions/Jinja and collects candidate
entity/domain/all-state dependencies (including static condition entities and
explicit watchers). A private bounded still renderer samples frame zero. After
worker completion, graph/settings/runtime and candidate dependencies are checked
again. No listener, live cache/output or source/option write is made. Availability
does not gate admin repair previews. This is a one-file draft, not a transaction
across multiple unsaved includes.

The browser debounces YAML changes for 1000 ms, allows typing during requests,
serializes requests, invalidates stale context/version responses and keeps the
last-good preview on error. `Apply saved overrides` defaults on; source-only mode
is a rendering comparison and never changes storage. Draft canvas geometry is
local to YAML mode. Saving remains the existing explicit source CAS/backup path.


### Override manager and syntactic source navigation

Admin `overrides`/`remove_overrides` actions share the loaded-editor/scene-lock
guard. Inspection is bounded and returns raw displayed values/status only to the
admin. Removal requires settings fingerprint CAS plus explicit targets OR whole
groups; deep-copy and surgical deletion preserve unselected malformed siblings
and all unrelated settings. No source parse/render is needed for recovery; normal
entry option listeners reload the helper after removal.

Source reading can add a bounded PyYAML node-only location index from its exact
read document bytes. It invokes no tag constructors, never writes source metadata
into the scene schema and never guesses expanded template provenance. Preview
freshness reads skip index work. The browser offers literal/enclosing instance and
direct component locations, using native CodeMirror selection-only dispatch or
plain textarea selection, with per-context/unsaved-draft guards.


### Existing-node full property patches

`editor_properties` remains scene-bound and accepts legacy coordinates/variables.
`fields` recursively merges supported layer maps; key-path `unset` runs before
merge, legacy keys after. IDs and group child structure are protected. Work from a
private raw expanded scene, collect original traversal before mutation, rerun the
normal complete scene validator, then compile HA/Jinja and render privately. This
prevents invalid newly introduced group structure from escaping schema validation
during traversal. Load/reload and property/YAML preview use the same patch path.

Editor-enabled coordinators retain raw pre-compilation effective fields separately
from native HA Template conditions. Metadata is bounded and per-node; child saves
use globally unique actual IDs and parent-group units. The browser synchronizes
quick controls with a JSON patch and makes minimal mapping diffs without walking
inherited JS keys. Property patches do not mutate structure; structural editing
and nested graphical support are described in their later sections.


### Canvas transforms

RenderedFrame retains bounded first-sample raster measurements: compatible root
records mapped back from the working grid, plus eligible native-grid descendants. It is editor metadata, never entity attributes or
diagnostics. Interactive handles require fresh native-grid output and conservative
static/untemplated eligibility. Unsafe nested geometry stays inspector-only; see
Nested graphical editing below. Geometry follows
Pillow's fixed-size rotation crop, not CSS expanded rotated bounding boxes.

Gestures create existing property drafts only, preserving stored numeric anchors
when that style save removes its numeric override. Pointer cancellation restores
the prior canonical patch/dirty state. Stage pointer capture survives replacement
of overlay DOM. Manual Preview/Save retain normal source/state/resource guards.


### Structural journal

`editor_structure` replays concrete add/delete/sibling-move operations on a private
expanded source copy before property patches; original source fingerprint is
retained. Full scene validation runs after every operation. Missing targets,
wrong parents/siblings and ID collisions never silently fall back. Duplicate is
canonicalized to an add snapshot including current property/numeric overrides,
then remaps descendant identities. No compiled native HA Template objects enter
storage. Journal JSON and scene budgets are separate and both enforced.

Preview/save source/settings/state guards match other editor operations, under
the same lock/rate gate. Reset requires settings CAS only and works without valid
replay. Structural preview trees omit variable payloads; raw journal is private
admin data and excluded from diagnostics. Source-only YAML previews ignore the
journal; effective YAML previews replay it. No source serialization. Explicit
non-destructive journal compaction is described below.


### Reparent semantics and tree drops

Explicit reparent journal entries require parent plus coordinates=local. Resolve
destination and reject subtree cycles before detaching, then insert and run full
scene validation. No identity rewriting, scope materialization or world-space
compensation: property overrides persist by ID, root numeric rules stay root-only.
Tree drops use internal current-tree IDs, actual hierarchy rather than ID-prefix
guesses, and share manual-control confirmation/preview/save paths. Drag/drop is
active only in structural mode; root target/manual controls provide alternatives.


### Read-only effective-scene export

Re-read with SourceReader restrictions, replay the saved scene-bound structure
journal, apply property patches then eligible numeric root positions on raw data.
Do not export coordinator.scene (native conditions are compiled), current template
results, helper settings, caches or private editor metadata. Literal source
values are not redacted; downloads are private admin data. Raw Jinja/types/order
remain. Check source fingerprint against the loaded scene, expected revision
against settings, and exact graph-byte digest again after private HA compilation.
State freshness is intentionally irrelevant: no entity values are evaluated.
Serialize with a local SafeDumper subclass (no aliases), bounded UTF-8 stream,
64/100000 traversal/cycle/finite/type guards and normal schema round-trip equality.
Do not auto-reset or compact overrides; export is a download, not persistence.
New helper/same-main-directory guidance avoids duplicate journal application and
broken relative assets. UI guards drafts with explicit saved-only confirmation,
rejects superseded/disconnected responses and bounds/revokes local Blob URLs.


### Nested graphical editing

measure_canvas derives child boxes from existing first-sample plans, even when a
cached group skips draw_node. Compose parent offsets and independent X/Y raster
scales; retain immediate-parent mapping and renderer-resolved base anchors, never
reparse Python numeric syntax in JS or infer ancestry from IDs. Native
only and conservative fully contained/static orthogonal ancestor chains: do not guess
inverse rotation/clipping/reduced-grid rounding. Root records stay compatible.
Raw metadata checks ancestor geometry expressions/tracks and own dynamic content;
ignore descendant content when deciding a fixed-canvas group's own geometry.
Hidden/stale/unavailable/budgeted records never grant gestures. Metadata is bounded
by existing128-node/depth scene limits and never enters entity state/diagnostics.
Frontend picking is opt-in/Alt or tree selection. Child Move/Resize/Rotate use the
same guarded property pipeline; convert deltas/angles to parent units, preserve
untouched axes, ignore root-only numeric entries for children. Gesture snapshots
restore previous drafts exactly; no-op child movement restores baseline. Unknown
manual property geometry hides old outlines, and numeric drafts block descendants.
No child numeric position storage, source mutation, alpha picking or full affine
ancestor editing is introduced.


### Guided concrete object presets

object-presets.js is a pure bounded-definition generator, not a renderer or a
persistence path. Every preset remains subject to the existing server structural
journal/schema/native template/private render guards. Shared fixture definitions
are compared in JS and schema/raster tested in Python; the browser tests the
local-build → Preview add → Save objects path with the native HA code editor.
Literal content/colors preserve Jinja; no browser evaluation or source insertion.
Protect unsubmitted JSON on replacement; guided input shares structural discard
state. The existing Save confirmation explicitly excludes unsubmitted form/JSON.
No default scene files, assets, library instances or timelines are silently created.


### Blank-scene onboarding

Setup-only create_blank_scene branches from user flow, never reconfigure. Validate
name/path/outputs and check target read-only, then collect bounded static canvas
settings and editor checkbox. Only create_confirm writes, after unique-ID check.
Blank scenes use normal source YAML, not a second internal scene store. Restrict
new names to direct children of image_compositor with simple stems. Pin real
config/subdirectory fds, use O_NOFOLLOW/O_DIRECTORY and final O_CREAT|O_EXCL mode0600.
No arbitrary parent creation, overwrite or automatic deletion on later setup error.
Keep the file fd open during partial-write cleanup identity comparison to prevent
inode recycling; unlink only this created inode. Confirmation cannot promise a
whole HA-entry/filesystem transaction; document residual files and existing-mode
recovery. Other helpers/source/include files and existing reconfiguration untouched.

HA translation error strings reject HTML-like `<name>` placeholders. Use concrete
filename examples in errors; the regression test checks error text and English
translation parity before hassfest CI.


### Read-only asset browser

Assets WS action is admin/editor-enabled/loaded-entry scoped. Copy root/name/settings
under coordinator lock, do bounded filesystem scan in executor without holding the
render lock, then recheck runtime/settings under lock. One inflight/300ms listing
gate; UI350ms spacing is delay-before-request, not failure retry. Fixed www or main
scene assets roots; pin directory fds and no-follow every component. Shallow scan
512 entries/200 rows,8 requested levels/512 UTF-8 bytes, regular nonempty supported
extensions≤32MiB; skip symlinks/hidden/protected/URL/control/template-like names.
Metadata only. Never stream raw SVG/untrusted file contents into browser. Source
is advisory, revalidated by the normal renderer at explicit preview/save. UI uses
DOM text, local filter, request/entry/epoch/close guards; choosing a path is only a
guided draft, not JSON replacement or persistence. No file mutation/endpoints.


### Confirmed scene asset upload

Separate mutation from asset listing: admin/editor-enabled loaded helper, explicit
expected revision and source fingerprint, per-scene inflight/1s gate. Decode/validate
base64/static artwork outside coordinator lock; reacquire/recheck before exclusive
write. Files≤2MiB and4MP/4096 sides; extension matched to decoded PNG/JPEG/WebP or
existing safe SVG schema+rasterizer. No animated uploads or browser SVG display.
Only real scene-local assets trees outside resolved www; root assets may be mkdir,
not nested folders. Pin dir fds/no-follow components and O_EXCL0600 final file;
partial cleanup compares inode while descriptor is live. No overwrite or file undo.
A successful write may outlive source/settings changes or network loss: report
uploaded=true with settings_changed rather than claiming no mutation. UI confirms
before FileReader, sends only on explicit consent, never inserts object/draft path
or retries automatically. Existing references may resolve on normal refresh.


### Structural journal compaction (0.36)

A separate preview_structure request with compact_structure=true (no edit and
never save_structure) runs on the worker. Replay/validate the original first.
Classify retained source IDs versus explicit created/recreated definitions. Detach
changed source edges, rescue surviving descendants, delete removed ancestors,
create new group shells/objects in preorder, attach source survivors to final
parents, then reorder siblings using a longest already-correct subsequence. All
steps use the ordinary validated replay function and unchanged 128-node/depth,
source-reference and timeline limits. Candidate construction emits at most256
operations; validate total JSON bounds and exact full scene equality. Return the
original on representability/budget failure, or if operation count would increase
or JSON bytes would not strictly decrease. No greedy retry/search explosion or
snapshotting surviving source bodies. Explicit created IDs stay snapshots even
when their current bodies happen to match deleted source definitions.

Normal private render and source/settings/state CAS still gate successful preview;
save receives the explicit returned journal and never auto compacts. Browser undo
stores successful pre-action journals as JSON, max50 snapshots/1MiB UTF-8 total;
unchanged previews do not consume history and failed undo retains it. Compaction
and save do not touch property/position overrides, source files, includes, assets
or live rendered bytes before reload. No stored format migration. Future YAML
changes are not equivalent to replaying every original intermediate dependency:
removed no-ops/lifetimes no longer constrain future source relationships/IDs.


### Quarter-turn nested geometry (0.37)

Private plan measurements compose parent 2×2 matrices with integer quarter-turn
cosines/sines and separately rounded raster scales, around each resized group's
center (same rotate(-angle), expand=false semantics as Pillow). Quarter turns keep
matrix columns orthogonal and clip rectangles axis-aligned. Require both the
pre-rotation local child rectangle and its mapped corners to fit the current
clip; a child clipped before rotation must not become editable merely because
its transformed bounds look contained. Only recurse for exact multiples of90°
on native grid. Dynamic ancestor guards remain in metadata; renderer snapshots
alone are not authority for editability. Emit optional cumulative parent_rotation.

Browser inverse rotation precedes inverse X/Y scales for local moves, resizing
and angles. Child boxes/handles inherit parent orientation, not own layer rotation.
Centered resizing preserves the transformed center; top-left preserves the mapped
origin. Hit testing inversely maps scene clicks to the oriented raster box. Avoid
screen-axis padded tiny grips on rotated parents. Ordinary property draft/save
flow, cancellation and CAS are unchanged. No arbitrary-angle/shear/clipped editing.


### Arbitrary static nested rotation (0.38)

Extend quarter-turn measurements with cosine/sine composition. Preserve exact
integer quarter-turn trigonometry for backwards compatibility. Before descending,
reject nonorthogonal cumulative matrix columns (relative dot-product tolerance
1e-10); arbitrary rotation after nonuniform rounded scaling can shear, so its
children remain inspector-only rather than displaying wrong resize handles. Map
parent angle with atan2 and normalize numerical quarter-turn residue. Local and
scene deltas use matching inverse/forward rotation; snap only near integer trig
values. A 1e-9 floor tolerance avoids losing a whole resize pixel to roundoff.

Propagate convex output-tile clipping polygons at every ancestor and test all
mapped child corners, not enclosing AABBs. Each group/child must also fit its
original local canvas before rotation. Full ancestor containment makes inherited
input clipping conservative through the chain. Hidden, clipped, dynamic, reduced
native-grid or shear mappings still expose inspector only. Raster boxes describe
logical support, not exact antialiased alpha fringes. No source changes or new
persistent settings, and all normal preview/save/CAS and metadata budgets remain.


### Stable affine nested editing (0.39)

Remove the orthogonal-only gate; accept positive normalized determinant
(a*d-b*c)/(norm(column1)*norm(column2)) >1e-4. Reject nearly parallel axes before
measuring descendants. For nonorthogonal mappings expose normalized columns as
private parent_basis=[a/sx,c/sx,b/sy,d/sy]. Existing length-valued width/height and
scale_x/scale_y stay compatible; rotation-only/quarter-turn records are unchanged.
Same convex clip polygons, local input containment, native-grid and dynamic guards.

Browser parentDelta solves the normalized 2x2 system; sceneDelta multiplies it.
Existing scale division then maps gestures to local space for position, width and
angular changes. Box selection inversely tests parallelograms; CSS matrix columns
include viewport Y/X ratio corrections. Center offsets use full basis, not first
column angle. Disable screen-axis padded grips for shear. Refuse malformed,
nonfinite or determinant<=1e-4 bases and avoid starting nonfinite gestures. No new
persistent settings, source writes, animation-frame editing or clipped editing.

Affine browser testing exposed subpixel input quantization leaking into an untouched
axis. Move compares projected deltas to a 0.01 CSS-pixel uncertainty bound, scaled
by viewport/scene ratio and absolute inverse-basis row sums. This suppresses tiny
cross-axis numerical noise before creating a property override; explicit inspector
inputs are unaffected. Gesture snapshots retain this bound with the starting basis.


### Partial-clip recovery (0.40)

Intersect full child corners against all ancestor output polygons and immediate
parent input canvas with bounded Sutherland–Hodgman convex clipping. Keep full
geometry plus clipped=true/visible_polygon only for positive area>=1e-6 and3–64
vertices. Never recurse into a clipped group. Static/native/stale/condition guards
remain unchanged; fully empty clips provide no child geometry. No extra rasters.

Frontend clipped picking uses positive-winding visible polygon, with finite/count/
area validation. Draw the full logical raster ghost, but anchor a move-only handle
at visible-vertex average (inside convex region). Move translates the saved visible
polygon ghost; it does not claim recomputed clipping before save/reload. Restrict
beginTransform to move for clipped geometry even for synthetic events. Parent basis
inverse, pointer noise, undo/cancel and guarded property-save workflow unchanged.
No alpha picking, clipped ancestor traversal, resizing or rotation recovery.


### Clipped ancestor traversal (0.41)

Recurse through a clipped group only when its output tile has a bounded positive
visible intersection. Keep root geometry for backwards compatibility even when
its tile is fully outside, but suppress traversal then. Inherited constraints now
carry BOTH the current parent input canvas mapped to scene coordinates and each
child group output tile, plus prior constraints. A clipped nested group must not
lose pre-rotation input clipping when descending to grandchildren. Convex point
containment grants ordinary handles only for descendants inside all constraints;
partial intersections carry existing move-only recovery metadata. Never evaluate
hidden source definitions or infer visible pixels from alpha. Same native/static/
stale/numerically stable gates and64-vertex/area thresholds. No frontend persistence
changes, no source flattening, no ancestor coordinate rewrites.


### Full clipped-object transforms (0.42)

Use existing full geometry for resize/rotation, not clipped polygon bounds. Wrap
clipped outline in an untransformed stage-sized selection container; put three
screen-axis controls near visible-vertex mean, clamped to preview margins. Controls
stay26px with32px pitch even when outline has affine CSS transform. Below90×26 CSS
pixels hide pointer controls rather than overlap them; inspector remains usable.
Keep visible polygon picking/validation and refuse malformed clip metadata at
gesture start. Existing canonical-corner resize/center math, affine inverse,
fixed-box rotation, local patches and cancellation remain unchanged. Ghost clipping
is not recomputed until save/reload; no backend/persistence schema changes.


### Snapshot-bound templated parents (0.43)

Permit static child intrinsic geometry under Jinja-driven parent layout/rotation,
but keep animated geometry tracks blocked. Set new snapshot_transform_editable
capability and leave legacy transform_editable false, so old clients cannot create
unguarded gestures with new metadata. Frame token fingerprints source/settings
revision, editor state revision, resolved snapshot and measured geometry. Browser
carries token/state in graphical drafts, preserving guard through manual mixed
edits and restoring previous guard on cancellation/no-op; load/discard clears it.

For canvas_edit property requests, verify token, successful/available frame and
state revision, then privately resolve unchanged source+existing patches+positions
and compare structurally to published editor_snapshot before and after candidate
rendering. This catches state/clock changes without relying only on queued events.
Run second check BEFORE final source reread and normal state/dependency/settings
CAS, with no new await between final validation and options update. Whole-scene
comparison conservative, not pixel-only or ancestry-only. Reset/manual inspector
requests unchanged. No coordinator listener/cache changes or source mutation.


### Parallel pose/template integration and asset freshness (0.44)

Intersect pose_controls with template_control_blocked in one gesture eligibility
helper. Build template controls from the selected sampled snapshot, using a shared
256KiB model budget, effective raw definitions and original source expressions.
Keep root Move support for templated positions; preserve pose_frame in the guarded
gesture. Manual inspector actions in pose also derive the selected token/frame,
not a live frame-zero preview. No rebase into resolved constants or automatic track
endpoint edits. Re-render selected pose signatures to reject changed artwork;
non-pose guards independently remeasure frame-zero assets and compare actual native
(or matching published reduced-grid) geometry with the live frame. Encode1×1 only
for non-pose measurements and keep source/SVG/decode budgets. Guard work precedes
the final source/state/settings CAS; no extra await before options update.

Independent tests include playback-byte parity, wrapper tampering/recursion,
once-only evaluation, token substitution/cache retention and source/settings races.
Combined tests edit own Jinja position/width/rotation at frame3 beneath animated
parents, save only child overrides, then verify later state changes still flow
through original expressions. Browser tests confirm explicit consent and guarded
payload for a templated child at a nonzero frozen frame on mouse and touch.


### Explicit endpoint gestures (0.45)

A frozen pose publishes bounded per-property/per-endpoint numeric metadata, computed
from effective raw tracks and resolved sampled values in the immediate parent space.
Loop/once clock, ping-pong and easing match sample_layer; endpoints with influence
below .05 or templated own values have no graphical control. Existing base-field
restrictions remain unchanged. Selecting an endpoint explicitly allows only its
move-axis/resize/rotate handle, never implicit track creation or keyframe insertion.
Gesture delta is divided by influence and applied to just the chosen endpoint,
preserving percent units and accumulated full turns. Repeated gestures use browser
draft endpoint state; manual inspector edits invalidate that geometry context.
Candidate edits use the existing property patch and pose signatures/CAS before and
after rendering. Sampling now annotates nested anchors from sampled local layouts,
not their ineffective base values. No new persistence format or source writes.


### Expression-preserving endpoints (0.46)

Use template_control on effective raw endpoint expressions and resolved values,
sharing the pose_model256KiB budget; admit≤16KiB endpoint controls/object. Client
validates current source via currentTemplateControl before confirming a gesture.
Inverse interpolation determines the desired endpoint. Add positional/rotational
deltas, or multiply width by desired/current endpoint value, using existing canonical
wrappers. Repeated drafts calibrate against current factor; no nested expressions.
No-op restores previous patch/context. Existing pose signatures/CAS protect saves.


### Asset trash restoration (0.48)

Generated UUID+original-upload-name identifiers only; hidden arbitrary paths never
accepted. Bounded metadata scan, no decode/file contents to browser. One shared
asset management lock/busy flag and existing source/settings CAS. Inspection hash
uses same regular-file/nlink/content/identity checks; restore links exclusively to
same asset folder and unlinks archive only after inode/content-metadata validation.
Shared move_name preserves rename/trash safety; archive path parser supports original
64-character stems despite UUID prefix. UI scopes inspection to helper/epoch/folder/
archive/type; explicit confirmation; no automatic references or reloads.


### Read-only asset usage evidence (0.49)

Capture loaded raw editor_effective and published snapshot under coordinator lock;
worker scans only known source/animated_source/frames/font fields. Normalize confined
scene-relative or /local paths without requiring the target to exist (trash reports
original path). Raw matches win deduplication by ID/field; unresolved templates counted
separately. SourceReader graph plus safe yaml.compose yields scalar locations, never
claims syntactic text/defaults are active references.128 combined report rows,64-depth/
100k-node traversal, existing source graph caps and visibility protections. Recheck
source/settings after worker; no mutations, new template evaluation or global scan.
UI escapes labels, exposes scope/partial/stale flags and clears on context changes.


### Guarded asset-reference navigation (0.50)

Usage reports now bind parsed scene/settings fingerprints alongside exact source
graph byte digest. Explicit navigation refuses any unsaved draft/gesture, captures
helper/structural epoch/report/inspection identity, then preflights sources (YAML)
and fresh get metadata before mode transition. Raw graph digest catches comment-only
line shifts even when parsed scene revision is unchanged. Target file must be owned
by fetched source map with in-range line; tree ID must exist in bounded fresh tree.
Reuse installSources/revealSource for split view rather than bypass source editor
CAS/backups, or select/reveal fresh tree node. Close structural mode only after clean
preflight; no writes/auto-discard/retries. Reports lacking bindings stay readonly.


### Multi-point track sampling (0.51)

TRACK selects mutually exclusive endpoint or bounded keyframe schema. Static strict
numeric times0..1, first0/last1/increasing;2–32 points/track and2048 new-style points
across layer/group/SVG tracks. Shared sample_track validates/converts every value
before selecting segment, reflects ping-pong first, then outgoing/default easing.
Legacy arithmetic retained; numeric and rounded RGBA interpolation share segment
clock. Width preparation and native bounds inspect every point's maximum, resolution
projection changes value slots only, pose sampling reuses renderer. Multi-point
endpoint metadata refuses canvas Start/End edits; existing inspector diff/unset
logic converts forms safely. No new keyframe handles, per-frame templates or writes.


### Draft-only keyframe timeline (0.52)

keyframe-editor.js is a separate static module with bounded numeric-track controls;
code-field uses the same module URL as the main editor to avoid duplicate custom
registrations. Component events feed the existing property-animation diff/unset path,
never WS writes directly. Echoed identical tracks preserve focus/private invalid inputs.
Context/render generations invalidate old native field callbacks; history20 entries per
direction /256KiB combined. Drag holds a private time until release (one history step);
Escape/capture loss cancels. Active gestures block unrelated canvas/frame/layer edits.
Invalid times/oversized values explicitly block Preview/Save. Raw animation/full-patch
fields disabled while timeline open; cannot close with invalid inputs or active drag.
Value editing preserves Jinja, no evaluation; Add copies preceding raw value, Convert
preserves endpoints and flags. No SVG target UI, scene-timeline creation, automatic
keyframing, continuous renderer preview or new backend editing/storage authority.


### SVG timeline scopes (0.53)

The timeline component configures layer or nine-property SVG mode. Parent target
selection is limited to32 configured SVG IDs from effective property definitions;
DOM option text uses textContent. Content JSON changes flow through existing
CONTENT_KEYS diff/unset, preserving other target fields and whole-layer tracks.
Scope change resets component context/history, not committed property drafts.
Invalid inputs and active drags disable scope selection; raw content/animation/full
patch editors locked while visual panel open. No new renderer, XML mutation, server
endpoint or permission. Existing SVG validation and property/source/pose CAS apply.


### Draft SVG binding management (0.54)

Add/remove reuse property-content diff/unset and normal property save validation.
No XML access/new server endpoint: literal ID validation/32-target limit in UI,
backend SVG ID/schema/resource checks authoritative on Preview/Save. Add only on
source definitions (not group/icon/frames/imports), initializes origin0,0 and empty
animate, selects target/reset timeline context. Remove confirms controls+tracks,
last removal deletes optional map. Siblings/source untouched; raw Content disabled
while timeline open. No add/remove timeline Undo: explicit whole-draft discard or
Content reconstruction; document this distinction. Selection changes call form to
refresh remove availability. Native/fallback browser mocks verify draft-only steps.


### Guided static SVG inspector (0.55)

Known field descriptor list builds11 code-fields (origin axes + nine scalar controls)
with target/layer/reload-isolated native contexts. Events read effective Content draft,
preserve sibling fields and feed existing diff/unset path. Raw finite numeric literals
parsed without evaluating Jinja; paint always strings; blank optional attributes unset.
Origin editing retains other axis, blank origin invalid until backend validates; reset
unsets origin pair, defaults0,0. Keep active raw field while echoing to allow typing1.
then1.5 without cursor loss. Static edits leave track snapshots/history untouched;
timeline Undo not authority for static changes. Same disabled/gesture/error guards,
no new server route/schema, SVG parsing or file-write authority. Backend validates
active values/current resources and source/state/pose CAS on explicit Preview/Save.


### Advanced SVG/reference tools (0.56)

svg_inspector reads only published resolved layer sources under config confinement,
validates safe SVG before XML parsing/rasterization, and generates a bounded source
PNG plus flat logical-ID map in two renders.256 textual IDs,512px axes,2MiB source,
no browser XML. Admin inspect_svg action binds source/state/settings, uses isolated
renderer and ignores stale client contexts. Does not project SVG IDs to floorplan.

asset_refactor prepares exact scalar-token patches from SourceReader's current graph;
no dump/flatten, no Jinja/parameter guessing. Original image retained/new exclusive
copy, hash-bound plan/asset identity, backups and temporary replacements under global
source+coordinator lock. Per-doc old-byte CAS and best-effort compare-before-rollback;
external modifications prevent overwrite and retain copies/backups. Not atomic across
multiple files/crashes. YAML read after graph capture must match captured text, so
planning cannot overwrite unrelated concurrent edits. Source path tokens preserve
anchors/comments/CRLF/BOM. New helper options/other helpers intentionally not changed.

Statement capture wrapper source is validated with bounded Jinja AST (set/if/for,
no imports/macros/inheritance). Legacy single-expression format unchanged; new control
metadata capture flag reconstructs same wrapper on JS/Python, evaluates source once,
and rejects recursive wrapper sources. Shared HA/JS fixtures test exact recognition.

svg_path parses bounded SVG command groups, validates all point signatures and fixed
arc flags before morphing. sample_track's optional internal interpolation callback
preserves float coordinates while existing color interpolation remains rounded. Only
path targets accept path_data; generated SVG revalidated under original safety budgets.
All tools remain in existing explicit draft/preview/save or confirmed file-write APIs.


### Local path-point canvas (0.57)

Separate path-canvas.js module parses a strict literal absolute M/L/C/Q/Z subset,
128 coordinate pairs/4096 bytes, preserves command topology and uses float coordinates.
No XML, templates, backend routes or transformed-asset geometry. Own 640x360 auto-fit
view fixed during drag; mouse/touch/keyboard/numeric edits stay private. Parent marks
private drafts unsaved, disables conflicting controls/Preview/Save, preserves prior
property dirty state on discard, and applies only when original field/context match.
Cancelable path-change retains points/history on rejected Apply. Layer/reload epoch
invalidates old point contexts. Normal property/source/pose guards authoritative.
Timeline undo and position undo remain separate; source/Jinja fields not evaluated.


### Local icon packs (0.63.0)

Scene `icon_packs` declarations survive resolution/export and merge by prefix.
The worker loader reads only used icons, using descriptor-based no-follow opens,
per-file bounds and per-render manifest memoization. File stamps enter the frame
key; SVG bytes enter layer content keys. Cached transforms/animation/output
therefore invalidate with changed artwork. Pack reads count toward scene byte
budgets. MDI remains font-backed; local SVGs are safe-rasterized to alpha masks,
then colored/composited through the existing badge path. SVG metadata is discarded;
all remaining markup is validated before native rasterization. No browser pack
code is executed. See [configuration and supported formats](icon-packs.md).
