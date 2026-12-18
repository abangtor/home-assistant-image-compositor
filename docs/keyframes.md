# Multi-point animation keyframes (0.51)

Keyframe tracks add intermediate values to the existing cached animation engine.
They work on ordinary layer tracks (including groups) and numeric/color
[SVG element tracks](svg-elements.md). A root `animation` timeline is required.
Existing `from`/`to` scenes keep working without edits.

```yaml
animation: {duration: 4, fps: 24, loop: true}
# In an existing layer:
animate:
  left:
    easing: ease_in_out
    keyframes:
      - {at: 0, value: 10%}
      - {at: 0.25, value: 45%, easing: step}
      - {at: 0.5, value: 75%}
      - {at: 1, value: 10%}
```

This eases toward45% during the first quarter, holds there until halfway, jumps
to75%, then eases back. Positions are **fractions of the track clock, not seconds**.
Without ping-pong, `at: 0.25` on a four-second timeline is one second. With ping-pong,
the whole0→1→0 traversal fills that same four seconds.

[Self-contained runnable demo](../examples/keyframes.yaml) (no files/entities needed).

## Complete options

| Option | Default / limit | Meaning / templates |
| --- | --- | --- |
| `keyframes` |2–32 point mappings | Alternative to `from`/`to`, never combined. List order is significant. |
| `keyframes[].at` | Required static numeric0–1 | Must strictly increase; first exactly0, last exactly1. Booleans, numeric strings and Jinja positions rejected. |
| `keyframes[].value` | Required scalar | Same units/bounds as track property. May use Jinja; resolved once per scene-state snapshot, not per frame. |
| `keyframes[].easing` | Inherit track easing | Controls the **outgoing** segment from this point to the next. Final point has no outgoing segment. Static enum only. |
| Track `easing` | `linear` | Default for segments: `linear`, cosine `ease_in_out`, or held `step`. A point override applies only to its outgoing segment. Also works on legacy `from`/`to`. |
| Track `ping_pong` | `false` | Reflect the timeline phase before selecting/easing a segment. One full outward/return traversal per scene duration. |
| Scene keyframe budget |2048 points | Counts keyframe points across all layers, nested groups and SVG targets. Legacy endpoint tracks do not consume this new cap. |

A `step` segment holds the left point until the next boundary, then takes the
next point's value. Other modes interpolate between neighboring values. Geometry
percentages resolve in the immediate parent canvas; SVG numeric controls use SVG
units (not percentages), color controls interpolate rounded sRGB/alpha channels.
There is no path morphing or arbitrary custom easing function support.

All values of every active sampled track are validated, including points the FPS
never samples exactly. Width preparation/resource checks include intermediate
peaks. Numeric booleans/NaN/infinity and invalid property ranges still fail.
All existing source/raster/clip/cache/editor byte limits remain in force;32 points
is not a promise that every possible value payload fits those other budgets.
Hidden conditional layers retain their usual deferred-resolution behavior.

## Playback and frame sampling

Output remains animated WebP / cached camera frames. Looping clips sample `i/N`,
so the duplicate endpoint at1 is not exported; one-shot clips sample `i/(N−1)`
and reach the final point. Use equal first/last values for seamless loops when
appropriate. Points can fall between output samples: increase FPS/duration if a
short hold or sharp turn is not visible. Adding points does not create extra frames
or bypass the120-frame/30FPS/resource caps. Frozen frame previews sample the same
curve and use native scene coordinates. Reduced output grids project values, not
keyframe times/easing. Jinja dependency changes rebuild the loop normally.

## Editing in the visual editor

Use **Properties → Conditions & animation → Animation tracks (JSON object)**:

```json
{"rotation":{"keyframes":[{"at":0,"value":0},{"at":0.4,"value":90,"easing":"step"},{"at":1,"value":360}]}}
```

Replace the old property track's whole mapping. The inspector emits explicit
unset paths when converting from `from`/`to`; Preview and Save properties still
require their usual validation/confirmation and preserve source YAML/includes.
For advanced **Full override patch** edits, explicitly unset old `from`/`to` keys
before merging `keyframes`, or validation rejects the ambiguous mapping. The same
warning applies to ordinary YAML merge keys: do not shallow-merge both track forms.
Lists/track mappings can use normal `!include` files; positions remain static.

**This release does not add a draggable timeline/keyframe-handle editor.** Multi-
point tracks are inspector/YAML-only. Their Start/End canvas controls show a clear
read-only reason rather than changing an ineffective endpoint or baking a sampled
pose. Other untracked controls remain eligible. Frame selection/Preview/Save guards
and source-editor backup/conflict rules are unchanged.
