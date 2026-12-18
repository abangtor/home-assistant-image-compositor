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
is not baked into ineffective base fields:

| Control | Read-only when |
| --- | --- |
| Move | Either own `animate.left` or `animate.top` is present |
| Resize | Own `animate.width` is present |
| Rotate | Own `animate.rotation` is present |

Other controls stay available. A root's untracked position normally uses the
inspector, except an explicitly supported own-template position adjustment.
Animation endpoints remain editable explicitly through the inspector/YAML, not
through an implicit keyframe insertion or track rewrite. A frozen frame is not a
new keyframe and the feature does not interpolate new endpoint values.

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
