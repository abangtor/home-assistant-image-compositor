# Advanced SVG and reference tools (0.56)

This release implements five previously deferred capabilities in **bounded forms**.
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
PNG images. Source space avoids guessing through nested floorplan transforms; this
is **not** whole-floorplan per-path hit testing. Picking non-ID-bearing geometry
cannot create an ID in the SVG file. Definitions/clip paths/text are not editing targets.

## Static-reference asset refactoring

Open **Edit objects → asset picker → scene-local assets → Manage**, inspect the
asset, enter a new filename, then **Preview static reference refactor**. Save or
explicitly discard other editor drafts first. Review each file/line/path shown.
Only **Apply reference refactor**, with confirmation, changes files.

| Control/rule | Default/behavior |
| --- | --- |
| Asset root | Scene-local `assets/` only; no public `www`, arbitrary paths, symlinks/hard links, overwrite or extension change. New simple filename follows existing upload/rename rules. |
| Preview static reference refactor | Binds plan to current whole source graph, asset identity/content and target name. No files changed. Preview cap256 exact reference edits; source node/depth limits100000/64. |
| Recognized references | Literal `source`, `animated_source`, `frames` items and `font` scalar values in current scene YAML/include graph that resolve to this exact asset. Includes/template-library bodies are scanned without flattening them. |
| Other references | Jinja paths, parameter/default/variable indirection, text mentions, editor overrides, other helpers and unloaded/unreadable graphs are **not guessed or rewritten**. Unresolved mentions are reported; report is not proof of global non-use. |
| Apply reference refactor | Explicit confirmation. Creates new asset copy exclusively, then updates planned scalars through temporary-file replacement. Original asset **always retained** as compatibility alias for unresolved/other-helper paths. This is reference-safe renaming by copy, not destructive removal of the old file. |
| Formatting | Preserves comments, anchors/aliases, surrounding whitespace, CRLF and UTF-8 BOM. Edited literal scalar is double-quoted for safe YAML escaping. No whole-file YAML dump or include flattening. |
| Backups | Private `.filename.image-compositor-<id>.bak` for each changed YAML file; maximum20 per file, consistent with source editor. Preview refuses read-only/public-www YAML documents and invalid or incomplete graphs. |
| Conflict handling | A changed asset/graph/target invalidates the plan. Apply re-prepares/rechecks it. Per-file checks and the integration source lock protect ordinary concurrent edits. No automatic retry. |
| Failure/rollback | Attempts to restore only files still matching this operation's candidate bytes. If external changes prevent complete rollback, both asset copies and backups remain for manual recovery. Multi-file changes are not a filesystem-wide atomic transaction or crash-proof journal. Inspect files after uncertain failures. |
| Applying to helper | Successful Apply requests scene reload. Saved property/structural overrides can still point to the original alias; they are not silently changed. No integration deployment/restart. |

The original asset is intentionally not deleted, so shared includes/dynamic paths
continue to have a valid file. Later changes to the **new** file do not synchronize
the old copy. Review other helpers/Jinja/overrides before separately trashing it.
To move between folders or refactor indirection/global references, use manual file
and YAML tools; this version's confirmed automatic refactor is same-folder only.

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
types refuse `path_data` even when invisible. The editor is a command-text editor,
**not a Bézier-node canvas editor or a full SVG illustration application**.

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
| Supported grammar | Literal absolute `M`, `L`, `C`, `Q`, `Z` with repeated parameter groups. Relative commands, H/V/S/T/arcs and Jinja remain text-only with a reason; never auto-converted or evaluated. |
| Point count/data | At most128 coordinate pairs,4096 UTF-8 bytes/1024 tokens, finite ±1000000 coordinates. Backend path/schema limits still apply. |
| Canvas | Auto-fitted local path, blue endpoints, orange Bézier controls and dashed guide lines. Existing command letters/order/counts are retained; controls move independently. No topology/node insertion/deletion or whole-shape transform guessing. |
| Mouse/touch | Drag a nearby point; viewport remains fixed during gesture. One completed drag = one history step. Pointer cancellation/Escape restores pre-drag points. |
| Selected path point | Accessible dropdown selects endpoint/control, including overlapping or hard-to-touch points. |
| Point X/Y | Native numeric inputs (`step: any`), no Jinja. Invalid/incomplete input remains visible and blocks Apply until repaired/discarded. |
| Keyboard on canvas | Arrow keys move selected point1 unit; Shift10 units. Ctrl/Cmd+Z undoes; Shift+Ctrl/Cmd+Z or Ctrl/Cmd+Y redoes. Native input undo is not intercepted by floorplan position history. |
| Undo/Redo point edit |20 entries per direction,128KiB total retained strings. No helper changes. New edits clear redo. Context/reload/apply clears local history. |
| Apply path to property draft | Transfers local points into static `path_data` only, then use ordinary explicit Preview/Save properties. Original field/context must still match; rejected Apply keeps points/history. No automatic Save or server call. |
| Discard canvas edits | Restores last applied/property-field baseline, leaving earlier property drafts intact. Not a reset to original SVG/YAML. |
| Draft/mode protection | Target/style/timeline controls and Preview/Save are blocked during private canvas edits. Apply or Discard first. Switching layers/reloading uses the ordinary discard guard and resets local context; no silently carried stale points. |

Graphical editing does not change `animate.path_data` or insert keyframes. A path
track still overrides the static path at playback, so removing that track reveals
the edited static path. Use the timeline's value editor to change tracked points.
This is not full vector-illustration software, whole-floorplan SVG node editing,
arbitrary topology conversion or source SVG/XML file editing. Those broader tools
remain open; the existing raw path editor/morpher supports more commands than this
initial graphical surface.
