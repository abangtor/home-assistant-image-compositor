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

## Visual timeline editor (0.52)

Open **Properties → Layer properties & Jinja → Conditions & animation → Visual
keyframe timeline**. This panel edits top-level numeric layer/group tracks:
`rotation`, `opacity`, `left`, `top`, `width`, `hue`, `saturation`. Nested objects
use the same inspector in their parent-local coordinates. In0.53, the Timeline target
selector also exposes configured SVG IDs and their numeric/color tracks (see below).

| Control | Default / behavior | Limits / safety |
| --- | --- | --- |
| Track property | `rotation` selected | Seven numeric layer/group properties above. Selection never creates a track. |
| Create keyframe track | Explicit default values | Rotation/hue0→360, opacity0→1, left/top0→100%, width1→100px, saturation1→1. These are constants, not sampled state. Does not create the scene timeline. |
| Convert Start/End | Replace endpoint track with two points at0/1 | Preserves raw `from`/`to` expressions, easing and ping-pong; Preview/Save validates semantics. Undo is available. |
| Time markers | Drag an internal point's time horizontally | Fractions0–1; cannot cross neighbors. Endpoints locked. Touch supported; Escape/cancel restores the old time. Dragging does not change values or insert points. |
| Keyboard time movement | Left/Right arrows on a marker move1% | Shift moves5%. A move crossing a neighbor is refused. |
| Shift-drag | Snap to nearest5% | Still clamped strictly between neighbors. Normal dragging has six-decimal precision; numeric inputs permit finer values. |
| Point time | Required number0–1 | Strictly increasing; first0/last1 locked. Invalid entries stay visible and block Preview/Save; repair or explicitly discard invalid inputs. |
| Point value | HA highlighted code editor with plain-text fallback | Finite numeric literals become numbers; other raw strings/Jinja stay strings. No browser template evaluation or sampled-state baking. Backend validates all values and property bounds. |
| Track easing | `linear` when omitted | `linear`, `ease_in_out`, `step`. |
| Ping-pong | `false` when omitted | Reflect entire track clock; does not alter point times. |
| Outgoing easing | Inherit track default | Optional per-point override; final point disabled (no outgoing segment). |
| Add after | Midpoint of selected interval | Copies preceding raw value/Jinja, without evaluating it. Disabled after final point, at32 points or when no representable midpoint remains. |
| Remove | Internal points only | First/last cannot be removed. Whole-track removal remains JSON/YAML. |
| Undo/Redo timeline | Up to20 entries per direction,256KiB total retained snapshots | One completed drag is one step. Value keystrokes can consume steps. New edits clear redo. Separate from position/code-editor history; cleared on layer/reload/Save or external raw track replacement. |
| Discard invalid inputs | Explicit confirmation | Restores invalid local inputs to last valid track draft; keeps other valid property edits. |
| Visual draft size |256KiB | Oversized tracks stay JSON/YAML-only. Oversized edits block Preview/Save until discarded. Existing smaller property-override/request budgets still apply. |
| Preview / Save properties | Explicit actions only | Normal state/source/pose guards and confirmation remain. No timeline edit writes files or live helper output automatically. |

While the visual timeline is open, the raw **Animation tracks**, **Content and style fields** and **Full override
patch** fields are disabled. Close it to edit raw JSON; first finish a drag or fix/
discard invalid local inputs. Invalid raw property JSON must be repaired before
opening the timeline. Switching layers or reloading asks before discarding edits.
Native value-editor completions from previous contexts cannot edit the new layer.

The existing **canvas** Start/End handles still refuse multi-point tracks instead
of changing ineffective endpoints. This timeline changes point times/values, not
canvas geometry: it does not insert keyframes by dragging the object on the canvas.
Other untracked canvas controls remain eligible. Preview samples the first frame,
or the chosen frozen frame, not the currently focused keyframe's exact time. Use
Freeze frame to inspect output samples. All existing renderer/resource/save guards
remain authoritative.


## SVG target timelines (0.53)

Choose **Timeline target → SVG #id** for an existing `svg_elements` definition on
the selected layer. This lists configured target IDs, not every element in the SVG
file; add bindings for existing source IDs through Manage SVG target definitions (0.54), or use Content JSON/YAML.
Preview validates the real SVG ID, asset and values using the existing safe renderer.
No embedded CSS/SMIL/scripts are enabled. SVG coordinates use the target's parent
user space, not layer pixel/percentage coordinates or reduced output grids.

| Control / property | Behavior / explicit new-track defaults |
| --- | --- |
| Whole layer | Existing seven layer/group tracks; independent of target animation. |
| SVG target selector | At most32 configured IDs. Literal IDs, including prototype-like names, remain data. No automatic creation/discovery. |
| `rotation`, `opacity` | Same defaults as layer tracks:0→360 degrees,0→1 opacity. |
| `translate_x`, `translate_y` |0→100 SVG parent user units. |
| `scale_x`, `scale_y` |1→1; adjust values explicitly. Renderer allows0–100. |
| `fill`, `stroke` |`#ffffff`→`#000000`. Raw color names/hex RGB(A) or Jinja; no color picker or browser evaluation. All points must resolve to supported colors (not `none`, URLs or `currentColor`). |
| `stroke_dashoffset` |0→100 SVG units. A dashed stroke must already exist in the source. |
| Scope change | Keeps committed valid property drafts; clears timeline-local undo/redo. Disabled during dragging or invalid local inputs. |
| Target origin/static styles | Preserved, not changed by track edits. Edit them in Content JSON/YAML with visual panel closed. |

Create/convert, Add/Remove, time dragging, easing, ping-pong, highlighted values,
limits and explicit Preview/Save behave as above. Each edit patches only the chosen
target's animation and preserves sibling IDs, whole-layer tracks, origin and styles.
Undo applies within the current scope only; switch back to see its retained valid draft.
The scene animation timeline must already exist. There is no SVG path morphing,
canvas target picking or automatic keyframe insertion.


## Manage SVG target definitions (0.54)

Expand **Visual keyframe timeline → Manage SVG target definitions**. These are
bindings to existing source SVG IDs, not new shapes or edits to XML. Preview checks
that the selected source is SVG and each configured ID exists exactly once. Source
paths can still use Jinja. A source layer is required for Add; icons, groups, image
sequences and imported animated-source layers are not supported by SVG controls.

| Control / rule | Default / behavior |
| --- | --- |
| New SVG target ID | Literal case-sensitive ID, maximum128 characters; ASCII letter/underscore first, then letters/numbers/underscores/dots/hyphens. No CSS selectors or Jinja IDs. Surrounding whitespace trimmed. |
| Add SVG target to draft | Explicit action; initializes `origin: [0,0]`, `animate: {}` and selects target. No visible effect until styles/tracks change. Does not change artwork or create a scene animation timeline. |
| Duplicate ID | Refused without overwriting existing controls. Select that target instead. |
| Target limit |32 per layer. Add disabled at limit; removal re-enables it. |
| Remove selected SVG target | Confirmation required; removes all static controls and tracks for selected ID from this draft. Not available for Whole layer. Original source SVG appearance is revealed. |
| Last target removal | Unsets optional `svg_elements` entirely, not an invalid empty mapping. |
| Source/sibling preservation | Only selected control definition changes; other target IDs, source path, whole-layer animation and YAML/includes remain untouched. |
| Draft protection | Disabled during invalid property/timeline inputs, pending actions, canvas/time drags or incompatible editor modes. Existing property permissions apply. |
| Applying changes | Explicit Preview/Save properties, including normal conflict/pose/state guards and confirmation. Switching layers warns about unsaved edits. No automatic save/preview. |

To undo a removal before saving, discard property drafts/reload (which discards
other unsaved property edits too), or reconstruct through Content JSON. Timeline
Undo is for track edits, not target add/remove. Adding the same ID after removal
creates a fresh default definition; it does not restore the removed styles/tracks.
Guided origin/static styling is available in0.55 under SVG origin & static styling; Content JSON/YAML remains available with the timeline closed.
The integration still does not edit SVG XML, discover IDs or pick SVG parts on canvas.


### Static SVG controls (0.55)

Origin/static styling now has [guided highlighted/Jinja fields](svg-elements.md#guided-static-style-inspector-055)
under the selected SVG target. These edit static attributes independently; timeline
Undo leaves them unchanged, and tracks still take precedence. No SVG XML editing.


## Advanced tools (0.56)

SVG ID discovery/source-space picking, exact static reference refactoring across the
current YAML graph, local statement-template graphical adjustments and compatible
path-data editing/morphing are available in bounded forms.
[Complete controls, defaults, budgets, backup/rollback behavior and limitations](editor-advanced-tools.md).
