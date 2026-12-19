# Advanced SVG and reference tools (0.58)

These tools support SVG discovery, graphical path editing, floorplan part picking
and reviewed reference refactoring in **bounded forms**.
All inspector edits are property drafts until explicit Preview/Save. Reference
refactoring is different: its confirmed Apply **writes files immediately**. Neither
workflow installs an integration update or restarts HA.

## SVG ID discovery

Open **Properties → Conditions & animation → Visual keyframe timeline → Manage
SVG target definitions → Discover SVG IDs** on a saved, current source SVG layer.
Save/discard other editor drafts first. The server reads the source path from the
published resolved scene (including Jinja resolution), never a client-supplied path.

| Option/control | Behavior and limits |
| --- | --- |
| Discover SVG IDs | Read-only, admin-only. Requires current source/state/settings metadata and a loaded source SVG. No file writes or live renderer cache changes. |
| Discovered SVG IDs | Up to256 IDs; standard SVG control-ID syntax, maximum128 characters. Duplicate IDs and IDs under definitions/clipping/gradients or unsupported node types cannot be selected. Invalid IDs are counted; truncated lists are identified. |
| Use selected SVG ID | Selects an existing control binding, or adds a default binding to the draft. Normal32 configured targets/layer limit applies. No automatic Save. |
| Source-artwork preview | Maximum512 per axis; extreme aspect ratios may be refused. Original SVG artwork, **not unsaved control styles, animation pose or the transformed floorplan**. Existing safe2MiB/10000-element/32-depth SVG validation applies. |
| Source part click | Select/add the nearest ID-bearing drawable/ancestor group in the source-space pick map. Topmost painted geometry wins. Clips/transforms are retained; gradients/partial opacity become solid logical hit regions. Transparent/hidden paint and edge pixels may not pick. Use the dropdown for precise selection. |
| Duplicate/unknown/unsupported IDs | Never automatically renamed, repaired or rewritten. Fix the source SVG manually or choose another ID. |
| Freshness | Stale responses for a different layer/model are ignored. A changed draft source requires saving/reloading and rediscovery. External artwork/state changes can invalidate an old preview: discover again. Ordinary property Preview/Save validates current resources/IDs. |

No source XML/script/CSS is inserted into the browser: only text labels and bounded
PNG images. The source-artwork preview is separate from the new floorplan mode
below. Picking non-ID-bearing geometry cannot create an ID in the SVG file. Definitions/clip paths/text are not editing targets.

## Floorplan SVG-part picking (0.58)

Use **Pick SVG parts on floorplan** beside Discover SVG IDs. Save/discard other
drafts first. This shows a matching still and logical pick map of the **saved,
resolved scene**, not the source-space artwork. Click/tap the desired part in the
main preview; **Exit SVG floorplan picking** restores the previous preview and
marker preference. Selecting an existing binding does not edit it. Adding a binding
creates a property draft and leaves picking; normal Preview/Save is still required.

| Control / rule | Behavior |
| --- | --- |
| Frame | Current frozen frame, or frame zero outside frozen mode. Controls are read-only while picking; exit to change the frame. |
| Geometry | The compositor itself renders nested groups, clipping, SVG element controls/path overrides, animation, rotation, layout and layer ordering. No inverse-transform guessing. |
| Preview | At most1024px on the longest side, combined PNG payload at most6MiB. Two isolated renders, no live renderer cache/settings/file mutation. Existing full native frame/pixel/source limits apply. |
| Hit regions | Nearest selectable source ID/group, subject to painted foreground occlusion. Logical fill/stroke colors replace gradients and nonzero SVG opacity. Other layers paint black with their alpha. Blend/hue/saturation effects are neutralized, so visually blended/partially transparent/tiny/edge regions may be unpickable. |
| Edge refusal | Only opaque3×3 logical-color interiors are accepted. Use the ID dropdown for tiny/overlapping parts; clicks never invent IDs or edit source XML. |
| Freshness | Source/state/settings checked before/after work; source/frame/font signatures checked across rendering, maximum512 distinct files. Changed resources reject the report. External changes after a report still require rediscovery; Preview/Save checks current resources. |
| Touch/pen | Primary taps within8px use pointer events directly; swipes, cancellation, secondary pointers and changed contexts refuse selection. Compatibility clicks suppressed350ms after a handled/refused tap or swipe. No pointer capture or forced prevention of page scrolling. |
| Isolation | Mouse/touch, root selection and marker behavior switch to picking; position edits/property changes or mode/helper changes leave it. No automatic Save or source writes. |

## Reviewed asset-reference refactoring

Open **Edit objects → asset picker → scene-local assets → Manage**, inspect the
asset, enter a new filename, then **Preview static reference refactor**. Save or
explicitly discard other editor drafts first. Review each file/line/path shown.
Only **Apply reference refactor**, with confirmation, changes files.

| Control/rule | Default/behavior |
| --- | --- |
| Asset root | Scene-local `assets/` only; no public `www`, arbitrary paths, symlinks/hard links, overwrite or extension change. New simple filename follows existing upload/rename rules. |
| Preview static reference refactor | Binds plan to current whole source graph, asset identity/content and target name. No files changed. Preview cap256 exact reference edits; source node/depth limits100000/64. |
| Recognized references | Literal `source`, `animated_source`, `frames` items and `font` scalar values in current scene YAML/include graph that resolve to this exact asset. Includes/template-library bodies are scanned without flattening them. |
| Include all registered editor-enabled scenes | Checkbox, **off**. Plans across their source/include graphs, including unloaded but readable scenes. Source paths resolve relative to each scene's main directory. Scopes are derived server-side, not arbitrary client paths. |
| Include reviewed variable/default values and Jinja path literals | Checkbox, **off**. Includes exact local path values inside variables, parameter/default bindings, plus exact string tokens inside Jinja asset/binding fields. Each candidate is labelled in the preview; review its purpose. No template evaluation. |
| Other references | Computed filenames/concatenations, arbitrary code, unrelated text, saved editor overrides and unregistered files remain unchanged. Unresolved mentions are counted, not proof of global non-use. Original asset retained. |
| Shared includes | Deduplicated when all selected contexts produce identical edits. Refuse differing scene-relative meanings or writes shared with unselected/editor-disabled registered helpers. Invalid/incomplete protected graphs also refuse planning. Enable/include intended scopes explicitly, or edit manually. |
| Global budgets | Maximum32 registered scene paths, selected graph union64 files/8MiB,100000 scan nodes, depth64; preview256 edits/256KiB. Rewritten Jinja scalar at most4096 UTF-8 bytes. |
| Apply reference refactor | Explicit confirmation. Creates new asset copy exclusively, then updates planned scalars through temporary-file replacement. Original asset **always retained** as compatibility alias for unresolved/other-helper paths. This is reference-safe renaming by copy, not destructive removal of the old file. |
| Formatting | Preserves comments, anchors/aliases, surrounding whitespace, CRLF and UTF-8 BOM. Edited literal scalar is double-quoted for safe YAML escaping. No whole-file YAML dump or include flattening. |
| Backups | Private `.filename.image-compositor-<id>.bak` for each changed YAML file; maximum20 per file, consistent with source editor. Preview refuses read-only/public-www YAML documents and invalid or incomplete graphs. |
| Conflict handling | A changed asset/graph/target invalidates the plan. Apply re-prepares/rechecks it. Per-file checks and the integration source lock protect ordinary concurrent edits. No automatic retry. |
| Failure/rollback | Attempts to restore only files still matching this operation's candidate bytes. If external changes prevent complete rollback, both asset copies and backups remain for manual recovery. Multi-file changes are not a filesystem-wide atomic transaction or crash-proof journal. Inspect files after uncertain failures. |
| Applying to helper | Successful Apply requests reload for loaded affected helpers. Saved property/structural overrides can still point to the original alias; they are not silently changed. No integration deployment/restart. |

The original asset is intentionally not deleted, so shared includes/dynamic paths
continue to have a valid file. Later changes to the **new** file do not synchronize
the old copy. Review other helpers/Jinja/overrides before separately trashing it.
The new name remains in the same folder. Folder moves and arbitrary computed
reference rewriting require manual tools. Changing either scope checkbox invalidates
the preview; Apply binds to every selected/protected graph and the original asset.

## Statement-based graphical Jinja adjustments

Existing consent-based canvas move/resize/rotation controls now accept bounded
local statement templates such as:

```jinja2
{% set offset = states('sensor.offset') | float(0) %}
{% if is_state('input_boolean.compact', 'on') %}
  {{ offset + 20 }}%
{% else %}
  {{ offset + 40 }}%
{% endif %}
```

| Rule | Behavior |
| --- | --- |
| Supported statements | Local `set` (including capture blocks), `if` and `for` with output; scalar numeric/percentage result appropriate to the selected control. |
| Evaluation | Captures the original whole template once per normal state evaluation, then applies the graphical numeric/percentage offset or width factor. No sampled-state baking or per-frame Jinja. |
| Budget | Original4096 UTF-8 bytes; wrapper16384 bytes; statement AST at most256 nodes/24 levels. Existing finite adjustment bounds remain. |
| Canonicalization | Header/body exact reconstruction, original-source identity and bounded rebasing retained. Nested graphical-wrapper sources refused. Existing single-expression wrapper format stays compatible. |
| Refused forms | Imports/includes/macros/call blocks/template inheritance, oversized/deep ASTs and unsupported mixed output forms. Numeric invalids/booleans stay invalid, not coerced to1. Use inspector editing for unsupported cases. |
| Other safety | HA's template sandbox/dependency tracking remains authoritative. Existing consent, pose/state/source/asset geometry checks and explicit Save remain. This does not make arbitrary Jinja safe or enable remote resource access. |

## SVG path artwork editing and compatible morphing

Select a **path** ID. Under **SVG origin & static styling**, use **Copy discovered
source path to draft** after discovery, or type commands in **SVG path data**.
This stores a `svg_elements.<id>.path_data` control; it does not edit the source SVG
XML. Clearing/removing the control restores the original path. Other SVG target
types refuse `path_data` even when invisible. The graphical canvas below edits literal
paths; Jinja remains in the command-text editor. This is not a full SVG illustration app.

```yaml
# In a source SVG layer targeting <path id="shape">:
svg_elements:
  shape:
    animate:
      path_data:
        from: M0 0 L20 0 L20 20 Z
        to: M0 0 L10 0 L10 20 Z
        easing: ease_in_out
```

[Runnable morph example](../examples/svg-path-morph/scene.yaml) and
[source SVG](../examples/svg-path-morph/shape.svg).

| Option/limit | Default/behavior |
| --- | --- |
| `svg_elements.<id>.path_data` | Optional original-`d` override; string or Jinja resolving to a path string. Original artwork unchanged. |
| `animate.path_data` | Existing `from`/`to` or2–32 keyframes, easing/held steps/ping-pong. Normal root timeline and2048 scene keyframe cap. |
| Syntax | SVG `M/m Z/z L/l H/h V/v C/c S/s Q/q T/t A/a`, numeric coordinates, relative/absolute commands and repeated parameter groups. First command must be moveto. |
| Size/numbers |1–4096 UTF-8 bytes, at most1024 tokens/path, finite numeric coordinates within±1000000. Arc radii nonnegative; arc flags0/1. All active point values are checked, even points skipped by FPS. |
| Compatibility | Every point has identical command letters/case, order and argument counts. Arc flags must remain fixed. No topology repair, path resampling, command conversion, contour matching or automatic alignment. Incompatible paths are rejected. |
| Interpolation | Floating-point coordinates, not color-byte rounding. Numeric path output canonicalized to12 significant digits. Existing segment easing, step holds, loop/once and ping-pong clocks apply. |
| Visual timeline | `path_data` property available for SVG targets. New track starts with simple explicit line-command defaults; replace both endpoints with compatible artwork. Values may use Jinja; no browser template evaluation. |
| Cache/resources | Existing safe SVG validation after applying path, source/clip/frame/pixel/cache budgets and cached WebP/camera playback. No embedded CSS/SMIL/scripts, arbitrary attributes or source-file writes. |

Use exported picture sequences for incompatible artwork/topology changes. Source
file node creation, arbitrary artwork transforms on a node canvas and raw XML file
editing are outside this command-control editor. File backups/refactoring above do
not apply to path property drafts: those use helper options and explicit Save.

## Graphical path-point canvas (0.57)

Select an SVG path binding and open **SVG origin & static styling → Graphical path
points (local coordinates)**. First copy the discovered source path into the draft,
or enter a literal `path_data`. The canvas edits **local path coordinates** only:
source SVG/group transforms, source styling, clipping and animation poses are not
shown. It is separate from the source-artwork picker and the floorplan preview.

| Control / limit | Behavior |
| --- | --- |
| Supported grammar | All literal SVG commands `M/m L/l H/h V/v C/c S/s Q/q T/t A/a Z/z`, repeated parameter groups. Jinja stays text-only; never evaluated/baked. Ordinary point edits retain command case/grouping. |
| Point count/data | At most128 handles (arc endpoint plus two radii count as3),4096 UTF-8 bytes/1024 tokens. Raw parameters finite±1000000; derived absolute coordinates bounded±4000000. Backend path limits still apply. |
| Canvas | Auto-fitted local path, blue endpoints, orange Bézier controls and dashed guide lines. Existing command letters/order/counts are retained; controls move independently. Relative points display absolute local coordinates, but write deltas; later relative segments naturally move with earlier endpoints. H/V controls lock the unused axis. Smooth reflected controls are derived, not extra editable raw fields. |
| Mouse/touch | Drag a nearby point; viewport remains fixed during gesture. One completed drag = one history step. Pointer cancellation/Escape restores pre-drag points. |
| Selected path point | Accessible dropdown selects endpoint/control, including overlapping or hard-to-touch points. |
| Point X/Y | Native numeric inputs (`step: any`), no Jinja. Invalid/incomplete input remains visible and blocks Apply until repaired/discarded. |
| Arc controls (0.58) | Endpoint and two requested-radius handles, plus Radius X/Y, axis Angle, Large arc and Sweep fields. Radii nonnegative≤1000000, angle finite±1000000, flags0/1. SVG may automatically enlarge effective radii to connect endpoints; handles show requested parameters, not that effective ellipse. Invalid drafts remain repairable. |
| Path topology tools (0.58) | Confirmed **Convert to absolute segments**, **Insert line after segment**, **Delete selected segment**, **Convert selected segment** (`L/Q/C/A`). Normalize relative/H/V/smooth commands to equivalent explicit absolute segments first. Undoable private edits; no server writes. Moveto deletion/conversion refused to preserve subpath starts. |
| Topology semantics | Insertion adds a line10 units to the right (bounded); deletion removes the selected drawable segment including its controls. Conversion preserves its endpoint but generates straight interpolated curve controls/default arc parameters, so artwork may change. No automatic contour matching, arbitrary resampling or repair of other morph endpoints. Normalization may refuse derived coordinates outside raw backend bounds. |
| Keyboard on canvas | Arrow keys move selected point1 unit; Shift10 units. Ctrl/Cmd+Z undoes; Shift+Ctrl/Cmd+Z or Ctrl/Cmd+Y redoes. Native input undo is not intercepted by floorplan position history. |
| Undo/Redo point edit |20 entries per direction,128KiB total retained strings. No helper changes. New edits clear redo. Context/reload/apply clears local history. |
| Apply path to property draft | Transfers local points into static `path_data` only, then use ordinary explicit Preview/Save properties. Original field/context must still match; rejected Apply keeps points/history. No automatic Save or server call. |
| Discard canvas edits | Restores last applied/property-field baseline, leaving earlier property drafts intact. Not a reset to original SVG/YAML. |
| Draft/mode protection | Target/style/timeline controls and Preview/Save are blocked during private canvas edits. Apply or Discard first. Switching layers/reloading uses the ordinary discard guard and resets local context; no silently carried stale points. |

Graphical editing does not change `animate.path_data` or insert keyframes. A path
track still overrides the static path at playback, so removing that track reveals
the edited static path. Use the timeline's value editor to change tracked points.
This does not edit source SVG/XML or automatically synchronize topology across
an animation track. Keep all morph endpoint command letters/case/counts compatible;
changing only a static path does not change the overriding animated path. Whole-shape
illustration and arbitrary path resampling remain outside this control editor.
