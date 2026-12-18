# Cached scene animations

**Option tables:** [Timeline](configuration.md#animation-timeline),
[every track/property](configuration.md#animation-tracks), and
[output/encoding rules](configuration.md#output-format-rules).

[Quick start](../README.md) · [Runnable demo](../examples/animated-badges.yaml) · [PNG picture sequences](picture-sequences.md)

![Animated icon demo](images/animated-badges.webp)

Animation is described in scene YAML, not in a browser card. State/attribute
changes rebuild a bounded animation clip. Playback reuses its cached bytes;
neither camera viewers nor animation ticks trigger scene rendering.

## Spinning fan

```yaml
version: 1
canvas: {width: 640, height: 360, background: '#18212fff'}
animation:
  duration: 2       # Seconds for the complete scene timeline
  fps: 12
  loop: true
layers:
  - id: office_fan
    icon: mdi:fan
    conditions:
      - condition: state
        entity_id: fan.office
        state: 'on'
    icon_style: {size: 64, padding: 14, color: white, background: '#00bcd4'}
    animate:
      rotation: {from: 0, to: 360, easing: linear}
    layout: {left: '50%', top: '50%'}
```

Replace `fan.office` with your entity. The [three-effect demo](../examples/animated-badges.yaml)
is unconditional, uses bundled icons and needs no external images or entities.
Add an ordinary `source` layer before the animated layers for a floorplan base.
Keep static layers first where their visual order allows it: the static prefix
is composed at most once per clip and eligible unchanged backdrops are reused
across state-driven rebuilds. This is automatic and bounded; see
[backdrop reuse and counters](performance.md#static-animation-backdrop-reuse).
Static layers above animated ones still keep their correct draw order.

## Tracks

Each `animate` property uses either `from`/`to` or a `keyframes` list (0.51).
Easing is `linear` (default), `ease_in_out` or held `step`; `ping_pong` defaults
to false. See [all keyframe fields, timing and inspector editing](keyframes.md).
Ping-pong travels from → to → from over one full scene duration, useful for
pulsing or smooth back-and-forth movement. Linear movement without ping-pong
jumps back to the start when the loop repeats; 0→360 rotation is seamless.

Supported properties:

- `rotation`: clockwise degrees, rotates the complete image/badge in a fixed box.
  Corners can clip; use square artwork with transparent padding. For a glyph-only
  static rotation, `icon_style.rotation` remains available.
- `opacity`: 0–1 for the complete layer, including icon background/border.
- `left`, `top`: pixels or percentages of the scene canvas; negative positions work.
- `width`: positive pixels or canvas-width percentages, preserving artwork aspect.
- `hue`: degrees; `saturation`: multiplier 0–100, as on static layers.

Track endpoints can be HA Jinja templates. They resolve once per state snapshot,
with the layer's variables and automatic entity dependency tracking:

```yaml
animate:
  opacity:
    from: 0.1
    to: "{{ (state_attr('light.hall', 'brightness') | float(0)) / 255 }}"
    ping_pong: true
```

Keep the end value in range. Templates do **not** evaluate on every animation
frame. A track overrides that property's static value; animation settings,
property names, easing and ping-pong are not templated. All tracks share one
scene timeline. Empty/inactive tracks do not cause unnecessary animation output.
Static `rotation` is also supported on image and icon layers.

`loop: true` samples the timeline without a duplicate end frame. `loop: false`
plays once, includes the final endpoint and holds the last frame in the camera
feed. A new clip restarts playback; unchanged cached refreshes do not restart
camera playback. WebP/browser/card reloads can restart image playback.

## Image and camera outputs

Enable either or both outputs in Configure; each keeps its independent resolution.

- **Image entity:** active animated scenes automatically serve animated **WebP**
  with alpha, regardless of the static output-format selection. Quality/lossless
  controls are always available in Configure. PNG compression is irrelevant
  to animated WebP. When no animated layer is active, the chosen static format
  is used again, with a correctly updated content type.
- **Camera snapshot:** first cached frame as **JPEG**, not an animated file.
  A scene declaring `animation` keeps its camera JPEG even when all animated
  layers are inactive, so live clients never need to switch codecs.
- **Camera live view:** loops cached JPEG frames at the timeline rate. JPEG loses
  transparency, using the configured JPEG background (black by default). That
  background is always editable on the encoding screen, regardless of static
  output format. Each client has an independent playback clock; no HLS,
  RTSP or WebRTC feature is advertised.

```yaml
type: picture-entity
entity: camera.animated_badges
camera_view: live
show_name: false
show_state: false
```

Use the actual entity ID. Camera `auto` shows snapshots, not animation. Browser
WebP support does not guarantee a custom card preserves playback: use a native
entity-bound card and verify it on your client. Backend image/camera proxy paths
are covered by the HA test harness; live HA/browser dashboard playback has **not**
been smoke-tested or deployed automatically.

Relevant state changes replace the cached clip, rather than changing its frames
in place. Availability false/errors stop playback and withhold cached bytes;
when available again, playback can resume from a cached clip. A render failure
retains the last good clip. A connected camera viewer can keep playing that clip.
Source image changes are detected on periodic refresh or Render now. YAML edits
require Reload scene. Initial rendering can take longer than a static scene.

## Limits and attributes

- Duration: **0.1–10 seconds**; FPS: **1–30**, integer.
- Frame count: `ceil(duration × fps)`, **2–120 frames**. Frame durations round to
  milliseconds while preserving total rounded clip duration.
- Working canvas × frame count: **64 megapixels** maximum (native by default;
  reduced only with the opt-in output-resolution mode and all outputs smaller).
- Sum of distinct output-size pixels × frame count: **64 megapixels** maximum.
- Repeated suffix-layer work: **256 megapixels** maximum, including the largest
  animated width; static prefix is excluded because it is drawn at most once or reused.
- Encoded clip cache: **64 MiB**, including animated WebP and JPEG stream frames.
  Existing scene/source/dimension limits still apply. Invalid endpoints, excessive
  resolutions or budgets fail the whole render, never publish a partial clip.

24 and 30 FPS are supported within the same frame/pixel/cache budgets. For
example, a two-second clip uses 48 frames at 24 FPS or 60 at 30 FPS.
Start around 10–12 FPS and 640×360 or 1038×584 if CPU or memory is limited. A two-second 12-FPS 1920×1080
clip has nearly 50 million canvas pixels across its frames and can consume
substantial memory/CPU. Smaller output resolution alone does not reduce native
canvas composition cost by default. Enable **Render at output resolution
(experimental)** only when all selected outputs are smaller; this keeps scene-unit
YAML but changes the working raster and can change antialiasing. See the
[working-resolution guide](performance.md#optional-output-resolution-rendering).
One pre-rendered clip is shared by all viewers, but
network traffic and copying cached packets scale with connected viewers.

Outputs expose `animated`, `animation_frames` (sampled count),
`animation_duration` (seconds) and `animation_fps` (effective sampled rate).
WebP may combine identical consecutive frames without changing playback duration.
If delta encoding would omit transparency for cropped opaque pictures on a clear
canvas, the renderer detects the missing alpha flag and re-encodes full keyframes.
That rare fallback can cost more bytes/time; normal clips retain delta compression.
`render_time` is the duration of building the **whole clip**, not one frame.
Cached refreshes preserve that value and the timestamp. Metadata is also included
in diagnostics without frame bytes or template values.

Supported content includes generated transform/opacity/color tracks over static
PNG/JPEG/WebP artwork, safe static SVGs, text, shapes, groups and MDI icons, plus [multi-picture sequences](picture-sequences.md). It also imports [animated GIF/WebP/APNG files](animated-sources.md) and supports
[ID-targeted SVG element tracks](svg-elements.md). It does **not**
export GIF/APNG, run per-frame Jinja, or provide a
real-time physics/particle engine. SVG loading uses `resvg-py`; no frontend resources are needed.


## Reuse across animation updates

Since 0.11.0, matching sampled poses and small animated-group canvases may reuse
rasters across state builds. Camera JPEGs and pixel-identical outputs can skip
encoding; an equivalent visual timeline can reuse its full WebP container.
Sampling uses actual geometry/selected pictures, never just the frame index.
Capacity pressure only affects speed, not correct pixels or timing. A changed
WebP timeline is encoded as a whole, not patched/spliced. See the [performance
and memory reference](performance.md#animation-and-encoded-output-reuse).


Multi-point tracks and per-segment holds are supported since0.51; see the
[keyframe guide and runnable example](keyframes.md). A draggable timeline editor
is not included.
