# Frozen animation-frame editing

The editor offers **Animation frame → Freeze frame** when the resolved scene has
an active animation timeline. The slider requests an exact zero-based timeline
sample; the status displays one-based frame numbers. Nothing renders or saves
merely by moving the slider. **Exit frame** returns to the normal helper output.
A successful property save also returns to the normal editor; select a frame again
if further frozen editing is needed.

## What is sampled

The frozen PNG and geometry use the same frame's track progress, easing,
ping-pong, image-sequence holds/reverse and imported animated-source timing as
normal playback. SVG element animation uses that selected progress too. Looping
clips sample `index/count`; once clips sample `index/(count-1)`. Static scenes
have only frame zero, even if an unused animation block is present.

Geometry is measured on the native scene canvas, while the PNG is capped at1024
pixels on its longest side. One isolated renderer builds one still image, not a
full exported WebP/JPEG clip, and does not touch live pixels, caches or options.
Full timeline/resource validation still applies to explicit frame samples. A scene
whose native animation exceeds those budgets cannot use this editor mode merely
because its configured live outputs render at a reduced resolution.

## Graphical editing semantics

Untracked children may be moved/resized/rotated under frozen animated parents;
all edits remain immediate-parent-local property overrides. Own tracked geometry
is not baked into ineffective base fields. With **Graphical target → Untracked geometry** (the default):

| Control | Read-only when |
| --- | --- |
| Move | Either own `animate.left` or `animate.top` is present |
| Resize | Own `animate.width` is present |
| Rotate | Own `animate.rotation` is present |

Other controls stay available. A root's untracked position normally uses the
inspector, except an explicitly supported own-template position adjustment.
Use the explicit endpoint mode below to change an existing track, or edit tracks
in the inspector/YAML. A frozen frame is not a new keyframe.

## Explicit graphical track endpoints (0.45)

1. Freeze a frame and select an object in the tree.
2. Choose **Graphical target → Left/Top/Width/Rotation track** and **Endpoint →
   Start (from)** or **End (to)**. The track must already exist on that object.
3. Read the endpoint influence in the status. Confirm the endpoint adjustment,
   then use the one eligible canvas control (Move, Resize or Rotate).
4. Use **Validate & preview properties** to see the actual changed pose, then
   **Save properties** to persist the object override. The original YAML/includes
   remain unchanged. Save exits frozen mode; freeze again for another edit.

| Control | Default / limits | Behavior |
| --- | --- | --- |
| Graphical target | Untracked geometry | Explicit track selection enables only the corresponding control, including root Move. Left/Top edits one axis only. No automatic track creation. |
| Endpoint | End (`to`) | Change only `animate.<property>.from` or `.to`. The opposite endpoint, easing, ping-pong and base geometry stay unchanged. |
| Influence | At least 5% | Exact loop/once progress, ping-pong and easing determine the selected endpoint's influence. Low-influence endpoints are disabled; choose another frame. |
| Values | Literal or supported Jinja endpoints | Percent units stay parent-local. Supported Jinja expressions receive a rebased adjustment; unsupported syntax stays inspector-only. |
| Endpoint bounds | Finite, absolute value ≤1,000,000; width >0 and ≤4096px | Out-of-bounds gestures retain the previous draft. Ordinary scene/raster limits still apply and may reject Preview/Save. |
| Rotation | Shortest signed delta per gesture (−180° to <180°) | Adds the adjusted delta to the endpoint, retaining its existing full turns rather than normalizing it to 0–360°. Use repeated gestures or the inspector for large changes. |
| Draft mixing | Same endpoint until Save/discard | Selectors lock while a property draft exists. Repeated gestures accumulate; manual inspector edits disable further endpoint gestures until saved/discarded. |

The renderer samples a track as `(1−weight) × from + weight × to`. To move the
frozen pose by `delta`, the editor adjusts the chosen endpoint by `delta/influence`.
For example, at 50% influence a 10px pose move changes that endpoint by 20px.
This changes the **whole animation**, not just the selected frame. Raster rounding,
clipping and changed width/aspect can make the logical outline differ from a fresh
render: use Preview to confirm actual pixels. No color/opacity/SVG-sub-element
endpoint handles or arbitrary keyframe insertion are supplied by this mode.

## Freshness and persistence

The helper retains at most one private pose signature (not the PNG). The selected
frame index, deterministic PNG, native measured geometry and published scene
revision bind its token. Choosing another frame or returning to ordinary scene
metadata invalidates the old token. State/source/settings changes and changed
artwork reject stale requests. Before and after a candidate preview/save the
unchanged scene is re-resolved and the selected pose is privately rerendered for
comparison. Failed/stale requests keep the editor draft and never save.

Frame switching is disabled while property/numeric drafts exist. Save or discard
those edits first. YAML, override management and structural editing require exiting
frozen mode. Position-only auto preview is disabled; use **Validate & preview
properties**, which preserves the chosen frame. Explicit **Save properties** and
its existing confirmation remain necessary. Source files, includes, templates and
live helper output are not changed by merely freezing/scrubbing frames.


Own templated content/geometry can also participate using the confirmed adjustments
in [the template guide](template-adjustments.md); both template restrictions and
track restrictions apply. Manual inspector previews stay on the selected frame,
even when no graphical gesture preceded them. Only one pose context is retained
per helper, so another client choosing a pose or loading live metadata may invalidate
it. [Complete option reference](configuration.md).


## Jinja endpoints (0.46)

The same explicit Graphical target / Start / End controls now support a single
Jinja expression (optionally followed by a literal `%`). Confirming a gesture
preserves that expression in a helper override; later HA states still flow through
it. Position and rotation receive additive offsets. Width gets a proportional
factor calibrated to the selected endpoint value, not the interpolated pose width.
The inverse influence calculation still determines the desired endpoint first.
The opposite endpoint, easing, ping-pong and base fields are not rewritten.

Repeated gestures rebase one canonical wrapper. No-op/cancel retain the previous
draft. Statements, multiple outputs, malformed/recursive wrappers and oversized
controls fall back to the inspector. Endpoint controls have a separate16KiB/object
admission limit and share the frozen model's256KiB template-control budget with
base geometry controls. Expressions are≤4096 UTF-8 bytes, wrappers≤16384, offsets
absolute≤1e6 and factors1e-12–1e12; the existing5% influence and endpoint/raster
limits also apply. Future states can still exceed scene limits or produce invalid
values: they fail normal rendering, not silently freeze the previous value.
See [expression syntax and wrapper semantics](template-adjustments.md).


## Multi-point tracks (0.51)

Frozen previews use the same [keyframe interpolation](keyframes.md) as playback,
including outgoing easing, held steps and reflected ping-pong. Edit those tracks
in Animation tracks JSON/YAML, not Start/End canvas handles; those selectors display
a multi-point read-only reason. Other eligible controls and all pose save guards
remain. The inspector can replace endpoints with keyframes without leaving both
forms in a merged property override. No automatic keyframe insertion is performed.
