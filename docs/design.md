# Scene contract and implementation plan

**Draft, not currently parsed or executed.** Only config entries and the image
entity skeleton exist. No custom JavaScript, CSS interpreter, or C++ Inja engine.

## YAML contract v1

- `version`: integer `1`; reject unsupported versions and unknown keys.
- `canvas`: positive integer `width`, `height`, RGBA hex `background`.
  Proposed limits: 4096 pixels per dimension, 16 megapixels total.
- `layers`: ordered list, bottom to top; unique string `id` per layer.
- `variables` (optional at scene/layer level): named literal/Jinja values;
  evaluate declaration order, layer values shadow scene values. Immutable per
  render snapshot. Templates will use HA's native safe template environment.
- `conditions` (optional): native HA condition list, implicitly AND. Support HA
  template/and/or/not conditions through HA helpers, not custom expression eval.
  Use HA's `entity_id`, not the example's frontend-specific `entity` key.
- `source`: literal or Jinja path to a local PNG/JPEG/WebP raster asset.
- `opacity`: literal/Jinja number 0–1, default 1 (not percent or 0–255).
- `hue`: literal/Jinja number in degrees, default 0, modulo 360. **Rotation**,
  not an absolute target hue. Red overlay artwork is the reference for HA hs hue.
- `saturation`: literal/Jinja nonnegative multiplier, default 1; 0 is grayscale.
- `blend_mode`: `normal` (default), `lighten`, `screen`, `multiply`, `add`.
- `layout` (optional): `left: "50%"`, `top: "50%"`, `width: "100%"`,
  `anchor: center` defaults. Percentages are relative to canvas dimensions.
  Width resizes with preserved aspect ratio; integer coordinates/width use pixels.
  Clip out-of-canvas pixels; unsupported units and nonpositive width are errors.
- `watch_entities` (optional scene-level list): explicit dependency fallback for
  dynamic entity IDs, broad state iteration and templates HA cannot track narrowly.

Templating applies only to explicitly template-capable fields and variable values;
YAML structure, canvas size, IDs and condition structure are static. Do not render
the entire YAML text and then parse it: this would enable structural injection.
Reject NaN/Infinity, invalid types, malformed templates, and out-of-range values.
The loader will use HA's safe YAML helpers; templates stay strings until compiled
with HA's template helper and hass binding. No Python eval or JS execution.

## Color and alpha semantics

1. Load as RGBA; honor orientation; resize with alpha-safe resampling.
2. Apply CSS-compatible sRGB hue rotation and saturation matrices to RGB;
   alpha stays untouched. This matches the intent of `hue-rotate()`/`saturate()`
   more closely than replacing HSV hue. Clip channels after each filter.
3. Effective source alpha = source alpha × layer opacity.
4. Apply chosen blend function to RGB with proper source-over alpha composition.
   Blend RGB must not brighten transparent pixels or discard the destination alpha.
5. Encode RGBA PNG; never JPEG, which discards alpha. Transparent canvas is valid.

For straight RGB colors Cb/Cs and alphas ab/as, output alpha is
`ao = as + ab * (1-as)`. Premultiplied output color is
`as*(1-ab)*Cs + as*ab*B(Cb,Cs) + (1-as)*ab*Cb`; divide by ao if nonzero.
Normal B=Cs, lighten=max, screen=1-(1-Cb)(1-Cs), multiply=Cb*Cs,
add=min(1,Cb+Cs), channelwise in normalized sRGB. Specify this explicitly rather
than relying on a library blend helper that may mishandle transparent pixels.

## Runtime architecture

1. Safe YAML loader/schema validator and path resolver.
2. HA-side condition compilation, Jinja rendering, dependency tracking.
3. Immutable, resolved scene snapshot handed to a bounded executor job.
4. Pure CPU compositor: Pillow is the likely backend; no dependency pinned until
   it is used. Loading/decode/resize/encode must never block HA's event loop.
5. Coordinator caches successful PNG + timezone-aware timestamp; pushes updates
   to image entities. The entity only serves cached bytes through HA's existing
   image proxy/authentication; no unauthenticated custom HTTP endpoint.

Debounce state bursts, deduplicate unchanged snapshots, serialize renders and
coalesce pending work. First render on setup. Track condition entities and HA
RenderInfo template dependencies, including time-sensitive templates. Never
silently miss dynamic dependencies: require `watch_entities` where necessary.
Provide explicit reload and rerender actions in a later milestone; source mtime
caching plus reload handles file edits. Cancel subscriptions/tasks on unload;
prevent late workers from publishing after unload.

Initial failure: entity unavailable with useful error logs. Later failure: keep
last good frame/timestamp, expose error diagnostics, and recover on the next
valid render. Do not report a new timestamp for a failed render.

## Files and security

- Scene files must resolve inside `/config` (UI validation is only lexical today;
  canonical/symlink checks are required when the loader is added).
- `/local/foo.png` maps directly to `/config/www/foo.png`, not an HTTP fetch.
  Other relative asset paths resolve relative to the scene file directory.
- Resolve canonical paths and enforce configured allowed roots after symlink
  resolution. Reject escapes, schemes/remote URLs, NULs and query/fragment
  suffixes; remove legacy `?version=...` cache busters from migrated local paths.
- No SVG/executable formats or arbitrary remote fetches initially. Future remote
  support requires HA's approved networking policies, credentials protection,
  bounded size/time, and SSRF protection; never just `requests.get(source)`.
- Bound YAML bytes, layer count, total image bytes/pixels and concurrent jobs;
  treat Pillow decompression-bomb warnings as errors. Reject animated inputs
  initially. Test broken and oversized files, traversal and symlink escapes.

## Milestones

- [x] HACS repository scaffold, config flow, image entity and lifecycle tests.
- [ ] Loader, strict schema, confined local paths and unit tests.
- [ ] RGBA renderer and golden-pixel tests for each alpha/blend/filter operation.
- [ ] HA Jinja/conditions, state/time dependency tracking and render coordinator.
- [ ] Reload/rerender actions, options flow, diagnostics, performance tests.
- [ ] Live HA smoke test, install validation, tagged functional release.
- [ ] Optional camera entity wrapper and HACS default-catalog submission.

The first skeleton deliberately has no background jobs, subscriptions, file reads,
or dummy/blank frames. `render_scene()` raises `NotImplementedError`; setup never
calls it. An unavailable entity is honest, not a renderer pretending to work.
