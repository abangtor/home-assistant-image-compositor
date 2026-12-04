# Scene schema v1 and runtime

Implemented by version 0.2.1. No custom JavaScript, CSS interpreter or Inja engine.

## YAML contract

Unknown fields are rejected. Custom YAML tags, includes and secrets are not
supported; files are parsed with `yaml.safe_load`, not whole-document templating.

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
- `source`: literal/Jinja local PNG/JPEG/WebP path; required per layer.
- `opacity`: literal/Jinja number 0–1, default 1.
- `hue`: literal/Jinja rotation in degrees, default 0, modulo 360.
- `saturation`: literal/Jinja multiplier 0–100, default 1; 0 is grayscale.
- `blend_mode`: static `normal` (default), `lighten`, `screen`, `multiply`, `add`.
- `layout`: optional `left`, `top`, `width` as pixel numbers or percentage strings
  (Jinja allowed); defaults `50%`, `50%`, `100%`. Percentages are relative to
  canvas dimensions. Width preserves aspect ratio. `anchor` is static `center`
  (default) or `top_left`. Out-of-canvas pixels are clipped; width must round to
  at least one pixel. CSS units other than `%` are not supported.
- `watch_entities`: optional additional entity dependencies, combined with automatic
  discovery from native conditions and HA Jinja render information.

Only variable values and source/opacity/hue/saturation/layout numeric fields are
intended as templates. Canvas/IDs/layout anchor/blend mode/YAML structure are
static. Booleans, NaN/Infinity and out-of-range numeric results are rejected by
the renderer. Invalid active layers fail the render; no silent partial frame.

## Color and alpha

1. Decode static raster to RGBA, apply EXIF orientation and alpha-safe resizing.
2. Apply CSS sRGB hue rotation, clip, then saturation matrix, clip. Alpha does not
   change. Red artwork is the reference for HA hs hue, not an absolute-hue setter.
3. Effective source alpha = source alpha × layer opacity.
4. Apply the RGB blend function with source-over alpha composition.
5. Encode PNG, JPEG or WebP through the selected HA image/camera proxy.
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
  entity type, encoding and update timing. Existing entries retain their defaults.
- Variables and active layer fields resolve on HA's event loop; rendering, file
  access and PNG encoding run in HA's executor. A per-scene lock serializes jobs.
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
and backslashes are rejected. No external HTTP, SVG, animated files or execution.
Use plain local filenames without old browser `?version=` cache busters.

Limits: YAML 1 MiB, 128 layers, 32 MiB per source, 128 MiB source bytes,
16 MP per canvas/source/resized image and 128 MP combined source+resized pixels.
Resized dimensions are capped at 4096. Pillow decompression-bomb warnings become
errors. Output arrays are bounded; there is no unbounded decoded-image cache.
The config directory is assumed to be operator-controlled; this is not a sandbox
for malicious administrator-written Jinja or concurrent filesystem replacement.

## Remaining work (not prerequisites for local image rendering)

- Live HA install/dashboard smoke test (not performed automatically).
- Richer diagnostics and advanced image transforms.

Version 0.2.0 adds format-specific encoding controls, output entity selection,
scene management buttons, local light/dark brands and a minimal safe diagnostics
export. The camera is a cached still-image platform; it advertises no video
stream features. Changing output entity type unloads the actually loaded platform
and removes its old entity registry entry before creating the new output.
- Newer HA version matrix and HACS default-catalog submission.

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
