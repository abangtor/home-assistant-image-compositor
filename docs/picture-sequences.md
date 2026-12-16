# Animate a list of PNG pictures

**Option tables:** [Frames/layers](configuration.md#layers),
[sequence controls and defaults](configuration.md#picture-sequence-settings),
and [timeline limits](configuration.md#animation-timeline).

[Quick start](../README.md) · [Animation tracks](animation.md) ·
[Runnable example with four PNGs](../examples/picture-sequence/scene.yaml)

![PNG picture sequence with an opacity track](images/picture-sequence.webp)

Use a **`frames` layer** instead of `source` or `icon`. PNG alpha is preserved;
static JPEG and WebP files can also be used. Pictures are shown in the list's
explicit order, not filesystem or alphabetical order.

```yaml
version: 1
canvas: {width: 1280, height: 720, background: '#00000000'}
animation: {duration: 2, fps: 12, loop: true}
layers:
  - id: pictures
    frames:
      - /local/animation/frame_01.png
      - /local/animation/frame_02.png
      - /local/animation/frame_03.png
      - /local/animation/frame_04.png
    sequence:
      mode: loop
    layout: {left: '50%', top: '50%', width: '100%'}
```

Place these files in `/config/www/animation/`. This example gives each picture
one quarter of the two-second clip, sampled at 12 FPS. The image entity serves
animated WebP; `camera_view: live` plays cached JPEG frames, while the camera
snapshot remains static. Enable the outputs you need in Configure.

For an immediately runnable demo, copy the **whole**
[`examples/picture-sequence/`](../examples/picture-sequence/) directory to
`/config/image_compositor/picture-sequence/`, then configure the scene file as
`image_compositor/picture-sequence/scene.yaml`. Four generic PNGs are included;
`generate_frames.py` only regenerates those demo assets and is not needed on HA.
No image-generation service, frontend resource or extra dependency is required.

## Playback controls

`sequence` is optional. Its defaults are `mode: loop`, `reverse: false`, and
`allow_frame_skip: false`.

- **`loop`**: forward order, repeating a source cycle when explicit hold times are
  shorter than the clip.
- **`once`**: play once within the clip, then hold the last picture.
- **`ping_pong`**: forward then backward, without duplicated turning points.
  Four pictures play `1, 2, 3, 4, 3, 2` before the next cycle starts at 1.
- **`reverse: true`**: reverse the initial picture order; works with every mode.

Without explicit hold times, one source cycle fills the whole scene duration.
With `mode: once`, the complete clip still repeats if the **root**
`animation.loop` is true. Set root `loop: false` for a clip that plays only once.
Source selection uses frame-start timestamps; finite transform tracks can still
reach their final endpoint on the last output sample.

### Per-picture hold times

`durations` is a list of **milliseconds**, one value per original picture:

```yaml
sequence:
  mode: loop
  durations: [100, 100, 200, 100]
```

These four pictures form a 500 ms source cycle. With a two-second root timeline
it repeats four times; choose root `fps: 20` to align with these 100/200 ms holds.
`mode: once` holds the last picture after the first 500 ms instead. Holds remain
attached to their original picture when playback is reversed; ping-pong uses the
same hold whenever it revisits a picture. Values must be 1–10000 ms, literal
numbers. Root duration still controls the **whole cached clip**.

Hold times are sampled at the root timeline's FPS, not encoded as unrestricted
source-rate video. Choose a root duration that is a whole number of source cycles
for a seamless repeat. Otherwise the source resets when the cached clip loops.

### No silent frame dropping

By default setup/rendering rejects a timeline that never samples one or more
listed pictures. Increase FPS/duration for a uniform sequence, or adjust short
holds for a timed sequence. All normal animation limits still apply.

For deliberately resampling a faster sequence, opt in explicitly:

```yaml
sequence:
  allow_frame_skip: true
```

The default guard checks that each source-list position appears at least once in
the complete clip; it does not promise that every source cycle is fully sampled.
WebP may combine visually identical output frames while preserving their duration.

## Combine pictures with transforms and conditions

`frames` layers support normal layer opacity, hue, saturation, blend mode,
rotation, layout and native conditions. They can have `animate` tracks too:

```yaml
- id: animated_pictures
  conditions:
    - condition: state
      entity_id: input_boolean.play_animation
      state: 'on'
  frames:
    - /local/animation/frame_01.png
    - /local/animation/frame_02.png
  sequence: {mode: ping_pong}
  animate:
    opacity: {from: 0.3, to: 1, ping_pong: true, easing: ease_in_out}
  layout: {left: '50%', top: '50%', width: '80%'}
```

This is a layer fragment; include a root `animation` timeline in the full scene.
Sequence frames switch discretely; there is no implicit crossfade or image morph.
Place ordinary static `source` layers before sequences for cached backgrounds;
foreground layers after sequences retain their proper draw order.

Individual paths can be HA Jinja templates. Referenced entities/attributes are
watched automatically, and a state change replaces the cached clip. Templates
resolve once per state snapshot, not at playback time. `frames` itself must be a
YAML list, not a Jinja expression returning a list. `frames: !include frames.yaml`
works when that included file contains a list of paths.

## Assets, limits and diagnostics

- Each layer has exactly one content type: `source`, `icon`, `frames`, `text`, `shape` or `group`.
- A sequence contains **2–120** source references; the entire scene is limited to
  **256** source references, including single-image layers. Repeated paths count
  toward this structural limit but are statted/decoded only once per render.
- All pictures in a sequence must have matching pixel dimensions **after EXIF
  orientation**. Pad/crop them to a common canvas if needed. This prevents jitter
  and inconsistent aspect ratios. Files need not share a file format.
- Positions and percentages still refer to the main scene canvas. `width: auto`
  keeps source size (now supported on single images as well as sequences/icons).
  Output-specific resizing happens after composition.
- Paths follow the normal confinement rules: `/local/...` maps to `/config/www`,
  other paths are relative to the **main** scene YAML. No remote URLs, globbing,
  directory scans for PNGs or external symlinks. For one animated input container,
  use [`animated_source`](animated-sources.md), not `frames` or `source`.
- Asset byte/pixel limits include **all** sequence pictures, even skipped ones.
  Every unique source decodes once, and every listed picture is validated before
  a clip is published. Missing/corrupt/mismatched pictures reject the whole render
  and retain the last good clip. Errors identify the layer/picture position.
- Replacing any source file is detected on periodic refresh or Render now.
  Editing the frame list or other YAML needs Reload scene.
- Existing [animation limits](animation.md#limits-and-attributes) also apply.
  A smaller output size does not undo the cost of large source pictures/native
  canvas frames; resize source assets before uploading if necessary.

Each output exposes `sequence_layers`, `sequence_frames` (input reference count),
`output_width`, `output_height` and `encoded_bytes`, alongside existing animation
metadata and `render_time`. Diagnostics also report `output_sizes` and total
`cache_bytes`, avoiding double-counting the first camera snapshot or shared output
bytes. They do not contain source paths, images or template values.

The encoding screen always exposes WebP lossless/quality and JPEG camera matte,
even when the static format is PNG. You no longer need to switch formats to edit
animation settings. JPEG camera playback flattens alpha onto the chosen matte;
animated WebP image output preserves transparency.

Backend behavior is covered by isolated HA tests. Live HA/browser/card playback
still needs verification on your installation; this release does not deploy or
restart HA automatically.
