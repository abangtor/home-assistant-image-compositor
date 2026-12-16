# Import animated GIF, WebP and APNG

Use `animated_source` for one local animated file. It is a layer content type,
not an output-format option. Ordinary `source` stays static-only; `frames` still
accepts separate static pictures. See the [configuration tables](configuration.md#layers).

```yaml
version: 1
canvas: {width: 320, height: 180, background: '#00000000'}
animation: {duration: 0.4, fps: 10, loop: true}
layers:
  - id: status
    animated_source: /local/animations/status.webp
    layout: {width: auto, left: '50%', top: '50%'}
```

This example assumes three pictures with 100, 200 and 100 ms holds. For a runnable
example, copy the entire [animated-import directory](../examples/animated-import)
under `/config/image_compositor/` and configure its `scene.yaml`. The bundled WebP
is synthetic, local and transparent; no network or external artwork is needed.

## Timing and playback

- The root `animation` is **required**. It controls output clip duration, sampled
  FPS (1–30), and whether the completed exported clip loops. It is not inferred
  from the input file and is not automatically stretched to match it.
- Embedded holds are used by default. Missing/zero holds become **100 ms**;
  other holds must be finite and **1–10000 ms**. APNG's optional default/poster
  image is excluded. GIF disposal, APNG blend/disposal and WebP delta frames are
  decoded into full displayed RGBA canvases by Pillow before composition.
- `sequence.mode`: `loop` (default), `once` (hold the last source picture), or
  `ping_pong`. `sequence.reverse` defaults to false. `sequence.durations` can
  override embedded holds, with one millisecond value per playable input frame.
  These controls use the same semantics as [picture sequences](picture-sequences.md).
- Input files' own loop counts are **ignored**: sequence mode controls input
  traversal, and root `animation.loop` controls the completed output's playback.
  Each rebuild starts at input time zero; there is no persistent wall-clock phase.
- Uniform scene-FPS sampling quantizes input timing. By default, a timeline that
  never samples one or more input pictures fails rather than silently losing
  them. Choose suitable FPS/duration/holds, or explicitly set
  `sequence.allow_frame_skip: true` to permit that loss. Playback is not guaranteed
  to reproduce very short source holds exactly, especially above 30 source FPS.

Import paths and supported style/track values can be templated. Imports work in
nested groups, reusable components and includes, and combine with opacity,
rotation, movement/width tracks, filters and blends. File paths follow normal
confinement: scene-relative paths or `/local/`, never remote URLs or escapes.
The source is decoded once per unique canonical file per build and cached by
metadata when it fits. A changed file invalidates dependent frames; Render now
forces decoding, and Reload scene rereads YAML/includes.

## Output and safety limits

Image entities serve **animated WebP**, even when the static output setting is
PNG/JPEG. Camera snapshots use the first cached JPEG; live camera cards loop the
cached frames with `camera_view: live`. GIF/APNG **export** is not added. Output
sizes, alpha/matte behavior, availability and animation resource limits are unchanged.
Live browser playback still needs verification on your installation.

| Limit | Behavior |
| --- | --- |
| Playable pictures per imported file | **2–120**, excluding an APNG poster. Static files are rejected here. |
| Source canvas area | **16 MP**; decoded displayed frames must keep that canvas footprint. |
| Sum of decoded picture areas per container | **64 MP** before output resizing. |
| Per-file / scene compressed source bytes | **32 MiB / 128 MiB**, with actual-read checks. |
| Expanded active source references | **256**, counting each playable imported frame per layer, plus ordinary source/frames references. Repeated containers decode once but still count per layer. |
| Combined source/resized pixels | Existing **128 MP**; unique decoded container frames count toward it, plus prepared layer rasters. |
| Output/timeline/work/cache | Existing 120 output samples, 64 MP canvas/output frame budgets, 256 MP animation work and 64 MiB encoded clip limits still apply. |

These are logical resource budgets, **not a process-RSS limit**. Large imports
can take substantial decode memory even with small outputs. The 32 MiB asset LRU
charges every retained decoded RGBA frame; oversized containers render without
being retained. Original frames no longer needed after resizing are released
before encoding unless owned by the bounded cache. A failure retains the last-good
output; it does not publish a partial imported clip.

`sequence_layers` / `sequence_frames` include active animated imports after decoding.
Setup summaries count explicit `frames` lists only; imported counts are discovered
at render time. Existing stage timings and asset-cache counters include import work.
