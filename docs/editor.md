# Visual layout editor

The visual editor repositions **root-layer anchors**, including whole groups.
It has unsaved-pixel previews, undo/redo, viewport tools and a
[Jinja-capable property inspector](#position--jinja-inspector). Visual handles edit root positions. **Edit all YAML** edits every supported scene
property, including nested elements, creation/deletion, sizing, styling and animation.
Those advanced edits are source-based, not graphical resize/rotation handles.

## Open it

1. Update the integration and restart HA.
2. Open the scene's **Configure → Output and rendering settings** and enable
   **Enable visual layout editor (admin sidebar)**. Finish both settings screens.
3. As an HA administrator, open **Image Compositor** in the sidebar and select a scene.

Only loaded scenes with this checkbox enabled are listed. The sidebar and its
WebSocket API are admin-only. HA's normal Configure screen remains available;
the sidebar does not replace it. Headless installations retain all normal helper
features but cannot display this panel. No custom Lovelace resource is needed.

Save/Restore properties reloads the helper, but keeps the sidebar route registered
through that reload (0.58.4+), so HA does not navigate away from the editor. The
selected object is retained when it still exists. Disabling the last editor or
unloading/removing its helper still removes the sidebar panel.

## Native HA code editors

The YAML source, Left/Top Jinja expressions and JSON layer-variable fields use
Home Assistant's **`ha-code-editor`**, not a separately bundled editor. They inherit
the component shipped with your installed HA frontend. The December 2025 baseline
and current upstream interface were checked; newer HA can expose additional tools.

| Field / feature | Behavior |
| --- | --- |
| YAML source | Native `yaml` mode, including HA's embedded-Jinja highlighting. Raw comments, anchors and `!include` / `!param` tags are never parsed/reformatted by the browser adapter. |
| Left / Top expression | Native `jinja2` mode; plain numbers and percentages still work. Uses the same inspector preview/save actions as before. |
| Layer variables | Still a **JSON object**. Native YAML-mode highlighting supports JSON syntax; it does not change the field to YAML. Values still pass JSON validation before preview/save. |
| Native editing tools | Syntax highlighting, line numbers, indentation, folding, search/replace shortcuts, multi-selection, text undo/redo and HA's copy/fullscreen toolbar where the installed component provides them. Newer HA versions can have extra toolbar/completion tools. |
| Entity / icon completion | Enabled through HA's native options and current HA context. Suggestions and Jinja-aware completion behavior depend on frontend version and editor mode; no compositor-specific schema/variable completion engine is added. |
| Theme and wrapping | Uses HA's native editor theme and toolbar; line wrapping is enabled. Fullscreen stays HA-native. |
| Ctrl/Cmd+S | Native `editor-save` opens the current YAML/property Save confirmation. It never autosaves or bypasses validation/revision checks. |
| Undo / Redo | Text-editing shortcuts stay inside the code editor, rather than changing numeric layout history. Selecting another file/layer or reopening source creates a fresh native editor history; undo cannot restore another object's text. |
| Pending / read-only fields | Native read-only lock plus adapter guards; programmatic updates do not mark drafts dirty. Oversized/stale/legacy read-only metadata stays locked and supports native view/copy controls. |
| Loading / fallback | Load the native component through HA's built-in helpers without attaching a dashboard card or changing configuration. If unavailable, show **plain-text fallback** and a **Retry** button; preserve the same raw draft and save guards. No CDN, browser extension or Lovelace resource required. |

**Validation remains compositor-owned.** HA's automation-specific form/schema
validation and Developer Tools template debugger are not added by embedding its
code-editor component. Use **Validate YAML** and inspector preview for scene/Jinja
validation; messages remain next to their controls. YAML draft preview is still
saved-output-only. No parsing/dumping is used just to obtain highlighting, so
unknown include tags are not rejected by a browser-side YAML serializer.

Native loading, HA-state updates and toggling a pending lock do not rewrite the
source or reset the cursor on each keystroke. Only existing explicit save actions
persist text/overrides. If a slow native load completes after a field switch, the
old editor cannot overwrite the new draft.

## Resizable workspace and object tree

Wide screens use **Objects → preview → Properties**. Drag the divider beside
either sidebar to resize it. The tree has its own scroll area; drag its bottom
handle to resize its height. **Reset pane sizes** restores the defaults. These
preferences are local to this browser/origin, shared across scenes, and never
change HA options, source files or scene coordinates. Storage-blocked/private
browsers still work; persistence is best-effort.

| Workspace control | Default / limits / behavior |
| --- | --- |
| Left object-tree width | **220 px**, minimum **160 px**, maximum **560 px**, further constrained to leave room for the other pane and the center. |
| Right property-sidebar width | **340 px**, minimum **240 px**, maximum **560 px**, constrained by available workspace width. The center retains at least **320 px** before internal padding on wide screens. |
| Tree scroll-area height | **360 px**, minimum **120 px**, stored maximum **900 px**; displayed height capped at **65vh** on wide screens or **45vh** when stacked. |
| Vertical divider keyboard | Focus with Tab; Left/Right move the divider **10 px**, Shift moves **50 px**. Moving the right divider left makes Properties wider. Home restores that pane's default, subject to space limits. |
| Tree-height handle keyboard | Up/Down change height **10 px**, Shift **50 px**; Home restores the height default, subject to viewport limits. Touch dragging also works. |
| Responsive layout | At viewport or panel widths **1000 px or less**, panes stack: tree, preview, properties. Horizontal dividers disappear; width preferences return when the panel grows. Tree height remains adjustable. |
| Pane size storage | Browser-local key `image-compositor-editor-pane-sizes-v1`; numeric `tree`, `properties`, `height` values only. No scene IDs, YAML, expressions or HA credentials stored. Reset writes defaults; it never resets scene edits. |
| Expand all / Collapse all | Expand or collapse group branches for this panel session. Collapsing never discards edits or changes the selected object. |
| Search objects | Case-insensitive ID search, including nested children. Matching children retain their ancestor path; search temporarily reveals matching branches without changing saved collapse choices. |
| Object selection | Click a row; root selection synchronizes with preview markers and property controls. Nested selection edits its own local properties; it never saves a parent override. Source edits still use **Edit all YAML**. |
| Tree keyboard | Up/Down, Home/End move focus. Right expands or enters a group; Left collapses or focuses its parent. Enter/Space selects, including unsaved-draft confirmation where required. |

The tree uses the actual group structure, not separators in IDs. Its ordering
matches scene draw order. Child IDs remain unchanged; repeated template components
keep their normal expanded IDs. Object labels are DOM text, never executable HTML.
Nested property saves target the selected child ID, never silently change its parent.
Numeric anchor dragging remains root-only. Eligible static children have separate
Move/Resize/Rotate property handles. Long labels truncate to fit the pane; full IDs remain in row tooltips and the
selection footer. Root IDs are unchanged, and child labels only omit a literal
parent prefix for display.

## Compact tree presentation and navigation

The default tree is **Compact**: **26 px** rows on desktop, **34 px** with a coarse
pointer/touchscreen. Choose **Comfortable** for **38 px** desktop / **44 px** touch
rows. Density is saved separately under browser-local
`image-compositor-editor-tree-view-v1` as `{ "density": "compact" }` or
`{ "density": "comfortable" }`; invalid/unavailable storage falls back to Compact.
It never writes HA settings, scene files or draft text. Reset pane sizes affects
pane dimensions, not this separate density preference.

| Tree aid | Behavior |
| --- | --- |
| Type icon | Small inline icon distinguishes groups, text, shapes, MDI icons, image/SVG sources, sequences and animated sources. No downloaded tree-icon library. |
| Group count | Number of **direct children**, not the count of all descendants or active devices. |
| Status | Compact indicators for Jinja/property-inspector positions, nested children/read-only positions and objects missing from the current preview. Hover or focus/select for full ID and descriptive state. Objects remain selectable for inspection. |
| Names | Single-line ellipsis instead of horizontal overflow. Child labels may omit an exact parent-plus-separator prefix; source identity and API targets never change. The footer shows the complete selected ID. |
| Search | Case-insensitive ID filter; matching visible name fragments highlighted. Count distinguishes **direct ID matches** from **shown rows**, which can include ancestors. Empty filter shows the full object count, including collapsed/conditional children. |
| Clear / Escape | Clear search and return focus to it. Filtering temporarily opens matching ancestor paths without modifying collapse choices. Expand/collapse controls are disabled while a filter forces paths open (and for scenes without groups). |
| Reveal selected | Clear search, expand only the selected object's ancestors, focus and scroll its row within the tree. Does not select another object or discard a Jinja draft. |
| Marker selection | If an accepted selection is hidden by a filter/collapse, reveal its ancestor path automatically. Existing unsaved-property confirmation still gates changing the selection. |
| Focus and scrolling | Keep scrolling inside the tree; keyboard navigation and row focus do not intentionally jump the whole page. Rebuilding expansion/search results retains tree scroll unless clearing/changing the filter. |

Dense rows still retain keyboard focus/selection indicators and exact accessible
IDs. SVG type icons and match highlighting use fixed paths / DOM text nodes, never
untrusted HTML. Hidden/read-only statuses are hints about the editor/current
preview, not controls that change entity states or scene conditions.

## Position controls

| Control | Behavior |
| --- | --- |
| Scene | Choose an editor-enabled loaded scene; confirm before discarding unsaved edits. |
| Numbered anchor | Drag an editable root anchor; `center` or `top_left` keeps its normal YAML meaning. A group moves as one object. The marker follows immediately; an isolated **draft image** updates after the gesture and a short pause, without saving. |
| Search objects / Objects tree | Filter the hierarchy by ID, retaining matching ancestors; select a root or nested child. Groups expand/collapse. Nested properties edit in local group coordinates through the inspector; eligible child canvas handles use the same property draft/save workflow. Includes/component-expanded IDs are supported. |
| Left / Top (%) | Set each coordinate from `0–100%` of the **declared canvas**, independent of image/camera output sizes. Editing one axis preserves the other coordinate's precision. |
| Drag snap (%) | Temporary browser setting, default `0.5`; `0` means free dragging, positive values through `10` snap to that percent grid. Not stored in YAML or HA options. |
| Arrow keys | On a focused marker: move 1%; Shift+arrow: 0.1%. Independent of the nudge-step input. |
| Nudge arrows / Step | Four buttons move the selected anchor by the temporary step, default `1%`, range `0.01–100%`; positions clamp to the canvas. |
| Center X / Center Y | Set the selected **anchor** to `50%` on that axis; preserve the other coordinate. This is not visual-bounds edge alignment. |
| Undo / Redo | Up to **50** local steps. A whole drag is one step; numerical, keyboard, nudge, alignment and reset changes also count. New edits clear redo. History clears on load and successful Save; there is no saved-version history. |
| Ctrl/Cmd+Z / Shift+Z / Y | Undo/redo outside text, number and selection controls, which retain their native editing shortcuts. |
| Ctrl/Cmd+S | Open the same explicit Save confirmation; never silently save. |
| Preview draft | Render the current map without changing config-entry options, helper output, timestamps or live render cache. Returns a static PNG. |
| Auto preview | Default **on**. Debounce approximately **850 ms** after editing stops/drag ends; at most one request in flight per panel. Disable for expensive scenes, then preview manually. |
| Grid / Markers | Grid default **off**, at fixed `10%` intervals. Marker visibility default **on**. These change only the editor view, not output. |
| Zoom | Default **Fit**; `150%`, `200%`, `300%` enlarge the stage relative to its container. Scroll inside the preview viewport; Fit restores viewport-constrained aspect ratio. |
| Save positions | Confirm, then save a guarded override map. The helper reloads automatically when settings change; its newly rendered picture appears through the normal entity proxy. No automatic save or retry. |
| Reset selected to YAML | Remove that root's override locally. Click **Save positions** to apply. This restores the current YAML position, not the previous GUI-saved position. |
| Reset all to YAML | Confirm removal of all currently loaded override positions, including hidden ones. Click **Save positions** to persist. |
| Refresh | Reread scene list, metadata and saved positions. Confirm before discarding unsaved edits. Use after conditions/state changes to refresh marker metadata. |
| Reload YAML | Confirm unsaved-edit loss, then invoke this scene's existing reload action. Rereads YAML/includes and rebuilds; it does **not** clear saved overrides. |

Changes are bounded to the canvas (`0–100%`). Use YAML for off-canvas coordinates.
A canceled touch/pointer gesture restores its prior unsaved edits without adding
an undo step. Undoing back to the saved map clears “Unsaved edits.” Reset is
undoable locally and restores YAML coordinates even when a saved override existed.

Save before leaving: drafts/history/view preferences are browser-memory only.
Scene switching, Refresh and Reload YAML prompt before discarding. Browser
reload/closing has a standard unsaved-edits warning when the browser permits it;
HA in-app navigation is not universally interceptable, so that warning is not a
draft-persistence guarantee. The mobile layout supports touch dragging and
numeric/nudge controls; scroll outside markers or within a zoomed viewport.
Portrait Fit previews stay within the viewport; narrow panel containers stack.

## Draft previews and resource limits

The initial **saved-output** preview uses the available image entity proxy,
falling back to camera snapshots. It is normalized to the declared canvas aspect
ratio even if a configured output is stretched. Clicking Preview or editing with
Auto preview enabled replaces it with a clearly labeled **unsaved draft**. Save
remains a separate confirmed action. Each new edit invalidates older preview
responses, so a slow response cannot overwrite a newer draft or another scene.

**Numeric position drafts** use the latest successfully resolved scene/conditions/state snapshot, with
current unsaved root positions applied to a private copy. No new template calls,
device services or file writes happen in numeric draft composition. Property and
YAML drafts resolve templates/conditions independently; see below. An independent
worker renderer uses the normal asset-path, source/SVG and composition budgets;
it does not touch the live renderer's cached bytes, timestamp or counters.

| Preview constraint | Behavior |
| --- | --- |
| Resolution | Longest side at most **1024 px**, no upscaling; preserve aspect ratio, regardless of configured image/camera output sizes. Lower-resolution antialiasing can differ from the saved output. |
| Animation | Render only the **first sample**, including transform tracks, SVG element tracks and nested groups; reverse picture sequences start at their last picture. Imported GIF/WebP/APNG uses its first playable frame (last if reverse); not its APNG poster. No draft animation playback. |
| Decoding | Source images/sequences/containers still use normal bounded decoding; first-sample composition does not guarantee first-frame-only file decoding. Large artwork can still be expensive. |
| Encoding | Static transparent PNG; at most **6 MiB** encoded data. Temporary renderer asset LRU at most **8 MiB**, reuse cache off; normal scratch/source budgets still apply. |
| Requests | Server permits only one preview in flight per scene, with at least **750 ms** between starts, across all editors. A second panel/manual rapid click can receive “Preview busy”; wait before trying again. No automatic retry after a failed request. |
| Freshness | Numeric drafts require source/settings CAS, a successful current render, available native output and a matching watched-state revision. Property drafts check their resolved dependencies too. YAML drafts use the full source-graph and candidate dependency checks described below and do not require a successful live output. |

If entities/conditions change while editing, refresh to get a current snapshot;
that discards local edits only after confirmation. Preview errors keep edits and
history; they never imply a successful save. Preview status distinguishes saved
output, pending draft, rendered unsaved draft and failure. This is not a camera
live stream or a guarantee of production frontend playback.

## What can be edited

Only currently visible, static-position roots are **numerically draggable**. The
[Position & Jinja inspector](#position--jinja-inspector) also edits existing root and nested-object fields. Numeric dragging does not
freeze Jinja-based `layout.left`/`top`, override `animate.left`/`top`, position hidden
conditional roots, or change nested children individually. Rotation/opacity/color
animation can continue while a root anchor is moved. Read-only animation positions
may not represent the current playback phase; those layers have no drag handles.

The backend checks current source/settings revisions and that a successful render
matches the loaded source, saved layout and watched-state revisions. It rejects stale browser
saves, semantic YAML/include changes, unknown/child/dynamic numeric targets, unavailable
previews, pending/superseded renders and invalid numbers. If the scene changes,
use **Reload YAML**, then **Refresh** as appropriate. If a state render is pending,
wait for it to complete and refresh. Unsaved edits survive a rejected save; they
are never blindly retried. Existing unchanged hidden overrides can be retained,
and Reset all can remove them; hidden roots cannot receive new positions.

## Saved override manager

Open **Saved overrides** in the header to inspect the internal position/property
values that can mask YAML. Save/discard numeric or inspector drafts and close YAML
first; these workflows never silently discard each other's changes. The manager
has its own view; **Close overrides** restores the object tree and preview.

| Control / status | Behavior |
| --- | --- |
| Positions / Properties | Separate groups, each with its scene-file binding and stored-entry count. Expand an ID to inspect its read-only JSON value. These are helper options, not scene fields. |
| Filter override IDs | Case-insensitive browser-only filter. It never limits the scope of Clear all/group clear. |
| `applies when visible` | Valid entry for a loaded root/child with a usable binding. Hidden roots can apply later; this is not a claim that pixels currently changed. |
| `ignored dynamic position` | Numeric override cannot replace the root's current templated/animated position. Property overrides can change this classification. |
| `inactive binding` / `unknown root` / `unknown object` | Saved scene path differs, or the ID is not a loaded root (numeric)/object (property). Such values remain visible and removable. |
| `invalid` / `ignored invalid group` | Malformed stored payload, or the normal reader rejected the whole group. Valid-looking sibling rows can therefore also be ignored. |
| Remove position/property override | Confirmation removes only this entry from that group. Removing a numeric entry does not also remove its property entry, or vice versa. Other entries/binding metadata/options remain intact. |
| Clear position/property overrides | Confirmation removes that entire stored option, including malformed storage. |
| Clear all saved overrides | Confirmation removes all present position/property groups, regardless of filter. Never affects another helper. |
| Reload overrides | Reread settings before retrying a rejected/stale action; there is no automatic retry. |

Status uses **loaded object definitions**, not a fresh on-disk scene parse. Reopen or
reload the scene if definitions changed. Actual current visibility/runtime Jinja
is not evaluated by inspection. Settings compare-and-swap and the scene lock stop
stale views from overwriting a later configuration change. Requests require admin,
an editor-enabled loaded entry, but **not a valid scene or available preview**.
That lets you clear bad overrides even when a scene cannot render. Removal invokes
the normal helper reload; underlying YAML errors can become visible afterward.
No YAML/include files, backups, unrelated settings or other helpers are modified.
Removal has no local Undo—retain your own HA backup if you need to restore it.

Inspection is bounded: show at most **256 entries/group**, **64 KiB/value**, and
**256 KiB total displayed value text**, with truncation notices. Non-string or
oversized IDs require group clear. A malformed group's raw summary is bounded as
well. Normal renderer storage limits remain unchanged. Values/paths are private
admin data in this view only; they are not added to entity attributes/diagnostics.

## Find an object's YAML source

Select a root or child and choose **Find in YAML** in Properties. The split editor
opens with **Object source locations** and **Go to line**. Literal ID occurrences
are indexed from the exact files loaded for source editing, including nested and
directory includes. Select a candidate when an ID occurs more than once. Native
HA code-editor line selection/scrolling is used where available; the plain-text
fallback also selects lines, including CRLF files. Selection does not edit text,
clear overrides, flatten components or create an undo-history document change.

Generated/template children often have no literal expanded ID in YAML. Instead,
navigation offers the nearest enclosing literal instance and its **directly
referenced shared component definitions**. It does not fabricate a child source
line or infer ownership from punctuation in an ID. A component body can be shared
by many instances; editing it can affect all of them. Parameter-generated IDs,
merge aliases and arbitrary mappings may need manual file/search navigation.
Locations are syntactic ID occurrences, not proof of which duplicate mapping won
merge/template precedence. Ordinary aliases point to their original declaration.

Locations reflect the **loaded source bytes**, not an unsaved rewritten document.
Switching files retains the normal discard confirmation; jumping within an edited
file is refused until you save/reopen YAML and rebuild its index. No navigation
operation saves for you. Indexing skips invalid YAML files, avoids repeated alias
expansion and stops at **4096 locations / 100000 visited nodes / depth 64** with a
warning; manual file editing remains available. Secret/hidden/out-of-root files
remain excluded by the existing source reader.

## Edit all YAML: unrestricted scene properties

Opening **Edit all YAML** switches the workspace to **preview on the left, YAML
on the right**. The object tree, property sidebar and their dividers are hidden.
At viewport/panel widths of 1000 px or less, preview and YAML stack vertically.
Initially the preview shows **saved output**. Editing replaces it with an
**unsaved YAML preview** after a one-second pause, or use **Preview YAML** to
render on demand. Position markers are hidden. **Validate YAML** checks the draft;
only **Save YAML** writes it.
Saving keeps the split workspace open. **Close YAML** restores the tree, property
sidebar and their preferred widths; unsaved drafts require discard confirmation.


Open **Edit all YAML** in the header after saving/undoing position and property drafts. Choose
an existing file from the scene's include graph. The main document and nested
includes are edited separately: there is no expanded-scene serialization that
would destroy aliases, components or template relationships.

| Control | Behavior |
| --- | --- |
| YAML file | Main scene or an existing referenced include. Switch prompts before discarding edits. Invalid scenes expose the readable portion of their include graph so you can repair them. |
| YAML source | Exact decoded source text, editable with native text undo/redo. Every supported field can be changed: canvas, variables, reusable component defaults/parameters, layers, nested groups, width, rotation, opacity, text/icon/shape/SVG styling, conditions, tracks and frame sequences. Add/remove/reorder layers here. |
| Preview YAML | Render the selected file's exact unsaved text in place of its on-disk version within the complete include graph, without saving. Re-evaluates current Jinja/conditions and checks assets with a private first-frame renderer. Works even if the saved scene is broken or unavailable. |
| Auto-preview YAML | Checked by default for each panel session; wait **1000 ms** after the latest text edit, validation or override-mode change. One request at a time; edits during rendering queue the latest draft, not every keystroke. A failed unchanged draft is not automatically retried. |
| Apply saved overrides | Checked by default for each panel session. Apply the helper's saved position and property overrides to the candidate; uncheck for **source-only** output. Status reports considered override entry counts (not necessarily matched/visible layers). This comparison never removes or saves overrides. |
| Validate YAML | Substitute this one draft into the complete include graph **in memory**, then check scene schema, native condition configuration and Jinja syntax. No file or helper changes. Runtime values, source assets and render success are not guaranteed. |
| Save YAML | Explicit confirmation; validates again, checks raw-byte include-graph/settings revisions, creates a private backup, atomically replaces **only this file**, and requests this helper's reload. This is distinct from Save positions. |
| Close YAML | Discard prompt if dirty; closes source mode. Position controls are disabled while source mode is open to avoid mixed draft loss. |
| Ctrl/Cmd+S | With dirty YAML, opens the YAML-save confirmation. Otherwise normal position-save behavior. |

### YAML preview safety and limits

Only the currently selected file is an unsaved draft. Other includes are read from
disk, including new references introduced by that draft; switching files still
requires discarding unsaved text. This is not a multi-file draft transaction.
The preview uses its draft canvas dimensions, without changing the helper canvas
or output settings. It obeys the **1024 px / first-sample / PNG / temporary-cache**
limits in the [preview table](#draft-previews-and-resource-limits), and shares the
750 ms server request gate with position/property previews. The editor stays
editable while a render runs.

The server rechecks settings, exact original graph bytes, the candidate graph
(including newly referenced files), and entities/domains actually used by the
candidate's templates/conditions/watch list after rendering. It rejects changed
results rather than publishing a stale preview. YAML/settings conflicts require
reopening YAML; for a state-only change, request another preview. Client-side
versions also discard late responses after an edit, file/mode/scene change or
close. Turning auto-preview off cancels pending work but not a request already
being processed. No automatic refresh is subscribed to entity changes in source
mode: edit or click Preview YAML to sample current states again.

Invalid YAML, Jinja or runtime assets keep your text and the **last successful
preview**, clearly marked as failed/out of date (or saved output if no draft has
succeeded). A rendered preview is not a save. Templates are evaluated in the
normal restricted HA context; no device service calls, live render/cache mutation,
listener registration, helper option edits or source/backup writes occur. Admin
source previews intentionally bypass the helper availability gate so unavailable
scenes can be repaired; they do not change that gate or make outputs available.

These source APIs are admin-only and require an editor-enabled loaded entry, but
not a successful render, so broken YAML can be repaired. Existing files only;
there is no arbitrary file browser, new-file creator, image/font uploader or
HA-settings editor. Paths must be actual scene/include YAML under the config
root. Hidden paths, non-YAML files and `secrets.yaml` are refused. Keep scene
artwork and HA output/encoding settings in their existing workflows. Availability
can be defined at the scene root with `availability_template` (0.59.0+); a
non-empty UI availability field overrides it.

Stale drafts are rejected, never blindly retried. Errors retain text. Save one
file at a time; a multi-file coordinated migration must keep the whole scene
valid at each save. Shared include edits affect other scenes when they reload;
only the current helper is automatically reloaded. Existing position overrides
still win over YAML coordinates: Close YAML, Reset positions and Save positions
when you want those removed.

Backups live beside the edited file as
`.filename.yaml.image-compositor-<random-id>.bak`, mode `0600`; the status shows
its relative path. They contain the exact previous bytes. At **20 backups per
file**, saves stop until the owner archives/removes some outside this editor;
there is no automatic backup deletion or rollback. Restore by copying the chosen
backup over its original file and reloading the scene. Original file permissions
are retained on replacement; read-only files are refused. Other source files are
never rewritten. As with the normal loader, the config directory is assumed
operator-controlled, not hostile concurrent filesystem replacement.

Source drafts are memory-only too. Browser closing/navigation warnings have the
same limitations as position drafts. No autosave, arbitrary code execution or
new device-control service is introduced.

## Where positions are stored

Saved positions live in HA's **config-entry options**, separate from YAML:

- Position saves never write YAML, includes, comments, aliases, templates or artwork.
  The separate, explicitly confirmed **Save YAML** action writes its selected file.
- Overrides are bound to the configured scene-file path and root IDs. Renaming a
  root stops applying its old override. New dynamic-position definitions ignore
  old overrides rather than freezing their templates/tracks.
- A changed file path ignores the previous binding. Saving on the new path
  replaces that single binding; returning to the original path before doing so
  can reactivate its old saved positions.
- Other rendering/encoding options are preserved by saving and by Configure.
  Disabling the sidebar checkbox **does not remove saved positions**. To return
  entirely to YAML, Reset all → Save positions before disabling it.
- Literal YAML position edits remain overridden until you reset those saved
  roots. Comments-only changes are safe: revision checks compare parsed scene
  semantics, and the files are never rewritten.
- Include the config-entry storage in HA backups to retain GUI positions; copying
  only the YAML to another HA instance does not transfer them. Undo covers only current local edits, not earlier
  saved layouts.

`editor_layout` is internal storage, **not** a scene key or a field to edit in
HA's `.storage` files manually. No extra HTTP write endpoint or device-control
service is added. Normal HA setup/availability/reload/render behavior remains.
Diagnostics omit the saved ID/path mapping and expose only `editor_override_count`.

## Troubleshooting and verification scope

If the sidebar is missing, verify the scene's checkbox, administrator login,
loaded integration and HA frontend availability. Restart after updating Python
code; refresh the browser after updating panel JavaScript. At least one enabled,
available image/camera entity must provide a current preview. User-disabled
entities must be reenabled on their entity page; selecting an output checkbox does
not override manual disables.

A failed source load/render must be repaired before saving. Rendering can take
time; Save does not promise an immediate updated picture. The initial saved-output image may
play its native animated WebP; camera and draft previews are stills. Test playback on
your installation if it matters to layout work.

Backend behavior is tested in the isolated HA harness, including native panel
registration and Options preservation. Desktop/mobile Chromium tests use synthetic
scene/API fixtures, verify mouse/touch dragging, draft PNG display, history, viewport/search controls and explicit saving, and do not
connect to a live HA instance. They are not a production installation smoke test.

## Position & Jinja inspector

The **Layer properties & Jinja** inspector edits an existing root or nested child
selected in the object tree, including hidden/templated/animated objects. Numeric
canvas dragging is still restricted to static visible roots. Nested expression
positions use the **immediate parent group's native width/height**, not scene or
configured output pixels. The inspector shows that local coordinate-space size;
parent transforms/opacity still apply normally. No child canvas drag/resize or
structural object creation/reordering is implied.

For reusable floorplan overlays, keep `{{ room_x ~ '%' }}` / `{{ room_y ~ '%' }}`
and change the object's **Layer variables**, e.g. `{"room_x":58,"room_y":40}`.
Scene/ancestor variables remain inherited. Existing variable names keep normal
source evaluation order; new names append. Nested JSON values are accepted, but
this does not recursively evaluate Jinja inside arbitrary variable namespaces:
normal compositor variable semantics still apply. Deleting a name from the legacy
variable override restores the original source value rather than deleting it.

| Inspector control | Behavior |
| --- | --- |
| Left / Top expression | Number = local pixels; percent = parent canvas/group; HA Jinja supported. Tracks can override base position at playback time. Numeric `0–100%` drag limits do not constrain these expression fields; normal renderer coordinate limits still apply. |
| Layer variables | JSON object, at most 64 overridden names total. Scalars, arrays and nested mappings; Jinja in supported strings. Scope is this object and descendants, not siblings/ancestors/global variables. |
| Appearance | Width (pixels/%/auto/Jinja), opacity, rotation, hue, saturation; enum anchor and blend mode. Only changed properties enter the draft. Style-only edits do not pin unrelated position/variable values. |
| Content, styles & SVG | Strict JSON object for source/animated_source/frames/sequence, icon/text/shape, their style maps, SVG element controls and group dimensions. Changes diff against the current effective block, leaving untouched map keys inherited; deletions use unsets. Group child lists and IDs excluded. |
| Conditions & animation | Strict JSON list of native HA conditions and JSON object of normal `animate` tracks. Clearing a condition list replaces it; removed tracks become unsets. A root scene animation timeline is still required for dynamic layers. Embedded SVG animation remains disabled. |
| Full override patch | Complete stored JSON patch with `fields`, `unset`, and optional legacy `left`/`top`/`variables`. Valid edits synchronize the quick controls. Jinja must be quoted JSON text. This is not a YAML file editor. |
| Original YAML values | Read-only **source-expanded layer fields**, before overrides, excluding identity/child structure. Shared template parameters/defaults have already expanded; use Find in YAML for literal source/definition locations. |
| Validate & preview properties | Full patched scene schema/resource checks, native conditions and Jinja syntax, current-state resolution and bounded private first-frame PNG. No source/options/live-cache changes. Hidden conditional content/assets are not necessarily exercised. |
| Save properties | Explicit confirmation and validation/render again; stores a scene-bound override under the exact root/child ID, then reloads the helper. Removes only that ID's numeric override if any; other object patches/positions stay intact. No YAML/include/backup writes. |
| Restore properties from YAML | Confirmed removal of that selected object's property/numeric overrides, validating the restored scene. Parent/sibling patches remain. Use Saved overrides manager to recover when unrelated errors block rendering/reset. |
| Ctrl/Cmd+S | Confirms active property draft save; no autosave. |

### Patch semantics and defaults

Old saved `left`, `top`, `variables` maps keep working. New `fields` is a partial
layer mapping: nested maps merge, arrays/scalars replace. `unset` is a list of
**key-path arrays**, not dotted strings or JSON-pointer syntax. Unsets run first,
then `fields` merges, then legacy coordinates/variables take precedence. Removing
a required/defaulted optional value can cause the normal schema default to return;
removing a required field without replacing it is rejected. Example:

```json
{
  "fields": {
    "opacity": "{{ 0.8 if is_state('light.office', 'on') else 0.3 }}",
    "shape_style": {"fill": "#20c9ad"},
    "layout": {"width": "60%"}
  },
  "unset": [["shape_style", "stroke"]]
}
```

To replace an entire mapping, unset that mapping first and provide the replacement
under `fields`. Lists (conditions, frame paths, points) replace as whole values;
unset paths do not index lists. To restore inheritance for one field, remove its
`fields` entry **and** corresponding unset from the patch; Restore resets the
whole selected object. No override means the current source-expanded value applies.

The normal layer schema rejects unknown/incompatible fields and conflicting
content types. Non-group content conversion can explicitly unset its old content
and associated style then add the new type. **IDs, whole-group deletion/conversion,
`group.layers`, template/library declarations and scene-wide settings remain
YAML-only**. Group width/height can change without rewriting children. Adding, deleting, duplicating and sibling reordering use the separate Edit objects
mode, including explicit cross-parent moves with the local-definition semantics
described below.

Nested/template child patches are instance-specific by the actual expanded ID.
They do not rewrite a shared component definition or affect another instance.
Renaming/removing an ID in source leaves an ignored stored entry visible in the
override manager. Unpatched fields still inherit later YAML/include/template edits.

### Guards, limits and privacy

Admin-only, enabled loaded entry, source/settings revision checks and rechecked
state/candidate dependencies apply. Preview/save/reset validates the **whole**
patched scene using the same schema/layer/source/timeline budgets as file loads,
then the protected asset renderer. No services/device actions are called. A current
successful output is not required to repair a render error; the scene must be
loaded and source-current. Unrelated runtime errors can still block an operation.

Patch limits: **64 KiB/object, 128 objects, 256 KiB/scene**, JSON nesting **16** and
**10000 visited values**, finite numbers, 64 unsets of 1–8 string keys. Metadata is
bounded to **64 KiB combined source/effective/patch per object** and **512 KiB shared
field payload**; oversized/non-JSON objects show a read-only explanation and use
Edit all YAML instead. These are editor limits, not new renderer/scene limits.
Raw pre-compilation metadata is retained only while the editor is enabled. Private
field values, conditions, IDs and paths remain excluded from diagnostics.

Save/undo numeric drafts before property editing. Dirty property drafts block
numeric movement, source navigation and override-manager mixing. Layer/scene
switches require discard confirmation. Errors retain drafts; property rendering
is explicit, not per-keystroke Jinja. Text fields have native history; property
saves are not part of numeric undo/redo. Preview resolution/first-frame/rate limits
remain those in the [preview table](#draft-previews-and-resource-limits).


## Canvas selection, resize and rotation

Click a rendered root's measured rectangular raster bounds to select it (topmost
draw order wins). Enable **Pick nested objects** (off by default), Alt-click, or
select a child in the tree to edit eligible descendants. Nested picking follows
the actual hierarchy in reverse paint order, never ID prefixes. This is bounding-box selection, not alpha/pixel hit testing.
The selected object shows a dashed **unrotated** raster box and, when eligible,
Resize and Rotate controls. Nested objects also have a Move grip. Rotation in the compositor is clipped inside this
fixed box, not an expanded CSS-rotated rectangle. Groups resize as whole images.

| Control | Behavior |
| --- | --- |
| Move (nested) | Drag the upper-left grip. Writes changed axes as local `left`/`top` percentages in the immediate parent group, without rewriting untouched axes. Anchor clamps to 0–100%; Shift snaps to 10 local pixels. Uses Save properties, not Save positions. |
| Resize | Proportional width, preserving raster aspect ratio and center/top-left anchor. Writes `fields.layout.width` in immediate-parent pixels (scene pixels for roots), not group dimensions. Shift snaps to 10 local pixels; normal 4096-side/16 MP limits bound the draft. |
| Rotate | Clockwise angular delta around raster center; Shift snaps to 15 degrees. Writes `fields.rotation`. |
| Pointer cancel / Escape | Restore the exact pre-gesture property draft, including previous unsaved transforms. No server writes. |
| Preview / Save properties | Gestures update outline/property fields only. Explicit preview renders unsaved pixels; confirmed Save properties persists through the existing guarded pipeline. Not numeric-position Undo/Redo. |

Handles require static own content/geometry, a current successful **native-grid**
render and bounded editable metadata. Templated content/geometry and own position,
width or rotation tracks are conservatively protected. A group's fixed local canvas
still has stable bounds when only descendants' content is dynamic.

For children, **every ancestor group must have stable cumulative mappings, using static geometry or a guarded Jinja snapshot**. The child raster must be fully
contained for resize/rotation; partial clipping provides a visible toolbar below. Scaled groups and multiple group levels are supported, including
independently rounded X/Y scales. Arbitrary static angles and sheared cumulative mappings are supported when the
normalized mapping determinant is greater than 0.0001. Nearly parallel axes remain
inspector-only to avoid unstable pointer inversion.
Selection boxes follow the full parent mapping (parallelograms for shear),
not the child’s own clipped rotation. Pointer deltas, proportional resize and angular
deltas are converted back into parent-local coordinates. Child rotation itself is
supported; numerically unstable cumulative mappings keep descendants inspector-only. Animated ancestor positions/width/rotation, fully hidden content, invisible ancestors and reduced-grid
renders stay inspector-only, with a reason in the selected object's note.

Moving/resizing into clipping can reduce controls to Move, or hide them when fully outside, after the next save/refresh; use
the inspector to recover. Bounding boxes are logical raster extents, not alpha
hit-tests or a pixel-perfect account of Lanczos edge fringes. Rotated tiny children use real-corner controls rather than padded screen-axis
controls; zoom or use the inspector when those grips are crowded. Tiny children may be
easier to edit with zoom or the inspector. When the preview has room, small-object
grips are spaced apart and kept inside the preview; this does not enlarge the
measured dashed box. Resize uses pointer deltas, so padded grips still enlarge
right/down. Measurements survive group/dirty-cache
reuse and describe frame zero, not the current phase of a live camera animation.
Native renderer measurements cover fonts, MDI, SVG, images, shapes and groups
without browser size guesses. Geometry is private metadata, not entity attributes
or diagnostics. Numeric root movement stays a separate workflow; nested gestures
never resurrect an ignored old root-position override.

Manual property drafts with unknown geometry hide stale outlines/handles until
saved/refreshed. Canvas gesture drafts retain their own outline. Save/undo numeric
root drafts before editing descendants. Refresh after external asset changes.

Keyboard activation of a handle opens its corresponding inspector field.
Save/undo numeric drafts before transforming. Existing saved numeric anchors are
transported into the property draft so a style/size save does not move the object
when its numeric override is removed. Switching away from a dirty property draft
retains discard protection. Tiny/edge objects may be easier to edit using the
inspector/zoom. Structural operations are available separately through Edit objects.


## Add, duplicate, delete and reorder objects

Open **Edit objects** after saving/discarding other drafts and closing YAML or the
override manager. The tree remains selectable, with a first-frame structural
preview; property/canvas editing is locked until you Save/Close this mode. This
mode stores a **scene-bound structural journal** in HA helper options, not YAML.
A valid base scene is required; the new blank-scene setup wizard can generate it
without hand-written YAML. Storage is not fileless.

| Control | Behavior |
| --- | --- |
| Guided builder | Choose Text, Icon (MDI / local pack), Image/SVG, Group or any basic shape. Set ID, content/color and shape/group dimensions, then Build object draft. Native HA highlighting is available for content/color Jinja. No server call occurs until Preview add. |
| Suggest unique ID | Generates `new_<type>`, then numbered suffixes against the entire current object tree, including hidden/nested definitions. Server validation remains authoritative. |
| Add object / New layer (JSON) | Concrete layer mapping with unique ID and one normal content type. Groups may include concrete child layers. Strict JSON, Jinja quoted in strings; normal layer schema applies. No `!include`, `!param` or template-instance declarations in this field. |
| Parent / Before sibling | Blank parent = scene root, otherwise an existing group ID. Blank before = append (drawn later/above earlier siblings). Before must identify an existing sibling in that target group. |
| Preview add | Apply this input to the draft journal and privately render it. Unsubmitted new-object text is not included in Save objects; closing/discarding prompts for that text. |
| Duplicate selected / Duplicate ID | Snapshot current expanded definition, including saved property/numeric overrides. Descendant IDs remap under new prefix; collisions/oversized IDs rejected. The concrete copy is independent of later original-definition/property edits. Entity references and inherited/quoted Jinja still work normally, not frozen pixel/state snapshots. |
| Delete selected | Confirmation previews removal of that object and all descendants. Source remains intact; Save objects persists the deletion override. |
| Move earlier/later | Reorder among current siblings, without changing coordinates or variable scope. Desktop drag/drop can also reorder or reparent; cross-parent moves require explicit scope confirmation. |
| Undo draft action | Restore the journal before a successful draft edit or compaction, then revalidate/render. History is browser-only: ≤50 snapshots / 1 MiB total UTF-8. Closing, saving or reloading clears it; original saved operations are not individually undone. |
| Compact journal | Explicitly build and preview a shorter equivalent journal against current source. Shows before/after operations and JSON bytes. Does not save automatically; Undo draft action restores the previous history. Save objects persists the previewed result. |
| Preview objects | Resample the current structural draft against current states without adding an operation or saving. |
| Save objects | Confirm the complete previewed journal, rerun schema/conditions/Jinja/current-state/private render and revision checks, then save and reload this helper. No YAML/include/backup files rewritten. |
| Reset all structural edits | Confirm removal of all saved structural operations and current draft. Added/copied objects disappear, source deletions/reorders revert. Separate property/numeric overrides remain; reused IDs may pick those up. Works even when replay/scene loading failed. |
| Close object editing | Discard confirmation for applied drafts/unsubmitted new-object text, restore normal editor. No automatic save. |

Replay order is **expanded source → structural journal → property overrides →
numeric root positions → normal template/render pipeline**. Original source
remains live: untouched fields can inherit subsequent YAML/include/shared-template
edits. A duplicate is an explicit expanded-definition snapshot, not a reusable
shared-template instance. Existing copied entity references are not renamed.
JSON-incompatible YAML values (e.g. typed dates) cannot be snapshotted automatically;
create a concrete JSON object or use the source editor instead.

The journal is bounded to **256 operations / 256 KiB**, JSON depth **40** and
**100000 visited values**, with full normal 128-node/depth/source/timeline budgets
validated after every operation. There is no automatic compaction into YAML.
Reset restores source structure. **Compact journal** can remove redundant moves,
reparents and temporary added/deleted objects without flattening source definitions.
It validates the original journal first and every generated step, then compares the
entire resulting scene before property/numeric overrides. It keeps a candidate only when it
fits the budgets, is no larger in operation count and is strictly smaller in
serialized JSON bytes; otherwise it retains the original. This is conservative, not a guaranteed minimal
journal. Invalid/missing-target histories still require repair/reset. At the
256-operation limit, compact before trying another edit; neither limit is raised.

Compaction preserves the **current** scene, not every possible future source edit.
Removed no-op ordering/history dependencies no longer pin those relationships or
require intermediate source IDs. Surviving source definitions remain live, while
explicit added/recreated/duplicated definitions remain snapshots. Later additions,
renames or reparenting in YAML/includes can change the result or invalidate replay:
refresh and review after source edits. Preview is undoable; after Save objects,
resetting restores source structure, not the pre-compaction saved journal.
Download scene YAML can separately export the effective scene.
Changing `scene_file` ignores the old binding; disabling the editor retains its
operations. Malformed or missing-target journals fail rather than silently
selecting another object. Use Reset all structural edits to recover, then rebuild
the desired changes. Raw YAML validation can succeed even if a stored structural
journal no longer matches renamed/removed source IDs.

Missing objects' property/position patches are not automatically deleted. Inspect
Saved overrides to remove them if needed. Editor-created IDs have no literal YAML
location; Find in YAML may offer only an enclosing source or no occurrence.
Definitions shown before property overrides can originate in source **or** this
journal. All APIs remain admin-only/editor-enabled, use source/settings CAS and
state/dependency freshness checks, normal safe asset/SVG loading and bounded
private first-frame rendering. Preview errors retain the existing draft; requests
share the normal 750 ms preview gate and are never blindly retried. Diagnostics
exclude journal content, private definitions and ID/path bindings.


## Reparenting and drag-and-drop

In **Edit objects**, desktop tree rows are draggable. Drop in a row's **top quarter**
to place before it or **bottom quarter** to place after it. The **center of a group**
appends inside; a leaf's center places before it. A highlight shows the intent.
Use **Drop at scene root** as an append target, or activate it for the selected
object. External drags are ignored; identities come from the current tree, never
untrusted drag payloads. Outside object mode, tree rows are not draggable.

For keyboard/mobile (where HTML drag/drop support varies), expand **Move to another
group / root**, enter an existing destination group ID (blank=root), optional
before-sibling ID, and choose **Preview move to destination**. Existing earlier/
later sibling buttons remain available. Drop and explicit controls use the same
structural journal and require Save objects to persist.

Cross-parent changes require confirmation of **keep local definitions** semantics:
IDs and raw local layout/Jinja/variables are retained, with **no world-position
compensation** and no automatic ID/prefix renaming. New parent dimensions, scale,
rotation/clipping, conditions and inherited variables may change the result.
Root-only numeric overrides stop applying after nesting or can reactivate on a
return to root; property overrides remain bound to the unchanged object ID.
Templates needing the old parent's variables can fail preview. Define necessary
local variables beforehand or use the source editor, then retry.

The stored operation is `{"action":"reparent","id":"object","parent":"group",
"coordinates":"local"}` with optional `before`; use JSON null for root. Other
coordinate modes are rejected, not guessed. Missing/non-group parents, self/
descendant cycles, wrong siblings, depth/node/resource violations and stale source/
settings/state reject the entire preview/save. Errors retain the prior draft.
Sibling drops do not change variable scope. Node/descendant IDs remain stable,
including component-expanded IDs whose textual prefix names their old parent.

This is not a promise of pixel-perfect preserved placement after a group change.
Review the first-frame preview before saving; Undo draft action can revert an
accepted move before Save objects. Saved moves follow normal journal reset rules.


## Download the effective scene

**Download scene YAML** creates a browser download of the saved scene as ordinary
safe YAML. It is a read-only export, not Save YAML or a storage backup, and it does
not reset/compact the journal, change helper settings or rewrite any source files.

The document contains, in normal rendering order:

1. The current main scene, with include/merge results and reusable component
   instances expanded into concrete definitions (including normal schema defaults).
2. Saved structural operations replayed, including add/delete/reorder/reparent.
3. Saved property patches for matching object IDs.
4. Saved numeric positions for eligible static roots, including currently hidden
   roots. Unknown IDs, nested numeric positions, templated positions and moving
   positions follow normal applicability rules and are not forced into the export.

**Jinja is not rendered**: expressions, variable declaration order, conditions,
animation tracks, picture sequences and SVG element definitions remain editable
and state-driven. This is not a frame/state snapshot. Comments, formatting,
include boundaries, library definitions and component parameter declarations are
not retained; instances are independent expanded definitions in the new file.

The toolbar reports applied/ignored counts for valid scene-bound property/position
overrides and the number of replayed structural operations. Inactive scene bindings
and malformed override groups are ignored according to normal helper behavior;
this export is not a recovery copy of those entries. Inspect **Saved overrides**
and the stored structural journal separately when diagnosing storage.

If any editor draft is unsaved, export asks whether to download **saved changes
only**. Accepting does not save, discard or include those drafts. Save each mode
first if you want its changes included. Downloads are disabled during active
canvas gestures/previews and pending operations. A failed export retains drafts
and does not retry automatically.

### Using an exported file

- Save it **beside the original main scene**, under a new name, to keep relative
  artwork/font paths working. References are unchanged, even if their definitions
  originally came from an included file. `/local/` references retain HA's normal
  `/config/www/` meaning. This is not an asset bundle or a portable ZIP.
- Create a **new helper with no old editor overrides** pointing at the new file.
  Do not copy the old structural/property/position settings: applying them twice
  can duplicate objects, reference deleted IDs, or overwrite exported values.
- Configure output entities, formats, resolutions and encoding in the new helper
  as needed. These HA settings, cached frames and diagnostic attributes are not
  exported. Scene-root `availability_template` is preserved; UI availability text
  is not exported and overrides YAML if set on the new helper.
- Review the new helper before changing dashboards. The old helper and all its
  source files and saved changes remain untouched.

Treat the download as private: literal scene variables, templates, entity IDs and
other source values are retained, not scrubbed. Only intentionally share it after
reviewing its contents. Protected file checks do not redact secrets pasted directly
into ordinary scene YAML.

### Validation and limits

Admin/editor-enabled/loaded-entry guards and the normal 750 ms preview gate apply.
A successful *render* is not required when the loaded schema is valid; exports do
not evaluate current states, open assets or compose pixels. Source must match the
loaded scene and request revision. Files/settings are checked again after export;
concurrent changes reject the result. Exact source-graph bytes (including comments)
are compared across export preparation and the final check. State changes alone
do not invalidate an expression-preserving export.

Protected source-editor files (`secrets.yaml`, hidden paths, non-YAML documents,
escaping paths) cannot be flattened through export. Normal include and scene
limits remain. Export additionally caps expanded traversal at depth 64 / 100000
visited values and output at **1 MiB UTF-8**, including its explanatory header.
Shared YAML values are written independently without aliases; cycles, non-finite
numbers and unsupported objects are rejected. Standard safe scalar values (for
example quoted numeric strings, timestamps and binary data) retain their types.

The generated text must load as a normal scene with identical values. Native HA
condition validation and Jinja syntax compilation run on a private copy; this is
not a promise that every template value or asset will work at runtime. Oversized
flattened scenes can fail even when their multi-file source fits include budgets;
keep using the source files rather than truncating an export. Local download blobs
are capped at three, released after 60 seconds and on leaving the panel.


## Guided object creation

Open **Edit objects → Add object**. Choose a type, enter a unique ID (or use
**Suggest unique ID**) and adjust the form. **Build object draft** generates the
concrete JSON below it, without a server request. You may edit that JSON, set the
existing Parent/Before fields, then choose **Preview add**. Only a successful
preview enters the structural journal. **Save objects** still requires confirmation.
Existing scenes, includes and component libraries are never rewritten.

| Field/type | Default and behavior |
| --- | --- |
| Object type | Text on opening. Text, Icon (MDI / local pack), static Image/SVG, Group, rectangle, rounded rectangle, circle, ellipse, line, polyline, polygon, arc. |
| New object ID | Suggested `new_text`; 1–128 trimmed characters. Client rejects a current duplicate; server rechecks all IDs and scene limits. |
| Text / icon name / image path | Empty text means `New text`; empty icon means `mdi:home`. Image/SVG needs an existing HA-local path, e.g. `/local/art.svg` or a path relative to the main scene. Jinja strings are preserved, not executed in the browser. No asset upload/download or remote URL support is added. |
| Primary color | `#00bcd4`; CSS/Jinja string. Text color, icon glyph color, shape fill, or line/polyline/arc stroke. Group/image ignore this field. Invalid runtime colors fail normal preview validation. |
| Local width/height | `100 × 60`, whole pixels 1–4096 and at most 16 MP. Used only for shapes and group local canvases, not text/icon/image layout resizing. Circle uses width for both axes and disables height. |
| Placement | Center anchor at `50%`, `50%` in the destination parent. Adjust JSON before preview or use the property/canvas editor after saving. |
| Lines / polygon / arc | Line/polyline starts with two diagonal points; polygon has three triangle vertices. Stroke presets use 4 px; arc spans 0–270°. Edit generated JSON/property style fields for custom points, angles and stroke widths. |
| Group | Empty transparent local canvas. Add children with Parent group ID; no placeholder child is invented. |

Build asks before replacing unsubmitted JSON and never changes previewed/saved
objects. Failed validation and cancelled replacement retain the old JSON and
form. Unbuilt guided input participates in unsaved/discard warnings. Save objects
explicitly excludes unsubmitted JSON/guided form input; build/preview first to
include it. Closing/reopening starts the form from defaults. No automatic retry.

The ordinary full schema, local-asset/SVG safety rules, template syntax checks,
private render budgets and source/settings/state guards still apply at preview
and save. Presets do not create reusable component instances or animation timelines;
use the existing YAML/advanced controls for those. A valid scene/helper is required;
the blank-scene setup wizard can generate its base file. This is **not fileless
storage**: editor overrides still apply on top of that base file.


## Start without a hand-written YAML file

Add a new Image Compositor helper through HA's normal integration setup. Enter a
name and unused `image_compositor/<name>.yaml` filename, select outputs and tick
**Create a new blank scene file**. Choose dimensions/background and leave the
editor enabled if you want to build immediately. Only the final **Create** step
writes a new file and adds the helper. Cancelling earlier writes nothing.

Then open the **Image Compositor** sidebar → **Edit objects → Add object**. Build,
preview and save objects normally. The generated YAML contains only the base
canvas and an empty layer list; editor additions live in this helper's saved
structural/property/position settings. Keep the base file. Export the effective
scene when you need ordinary flattened YAML containing those saved additions.

Creation is intentionally narrow: one simple filename directly inside a real
`image_compositor/` directory under HA config. The directory is created only at
final confirmation if absent. Directory/file symlinks, existing files/directories,
hidden/secrets names and escaping paths are refused. Files use mode `0600`.
Exclusive creation protects against a target appearing after the first check.
Existing-file mode/reconfiguration retain their normal path support and never
create files. No assets, includes or animation timelines are generated.

If final file creation succeeds but HA setup later fails, the file may remain.
Choose existing-file mode to reuse/repair it; retries never overwrite it. Partial
write faults attempt cleanup only for the newly created inode, and may leave the
new directory or a recoverable file if the filesystem itself fails. This is not
an asset-upload or journal-compaction action. Those controls live in the editor.

## Browse local assets

In **Edit objects → Add object → Browse local assets**, choose a root and list a
folder. Folder buttons navigate downward; **Up one folder** navigates upward.
The Folder field accepts a known relative subfolder if the root is too large to
list. **Filter listed names** searches only the current response locally.

| Root | Allowed directory | Inserted source |
| --- | --- | --- |
| HA www | Real `/config/www/` directory | `/local/<folder>/<file>` |
| Scene directory / assets | Real `assets/` directory beside the resolved main scene | `assets/<folder>/<file>` |

Selecting a file switches the guided form to **Image / SVG** and fills its content
field. Replacing nonempty typed content asks for confirmation. Existing object
JSON is not replaced until **Build object draft**, which retains its own discard
confirmation. **Preview add → Save objects** still applies. Merely browsing does
not mark a scene dirty; selection marks an unsaved guided draft. Closing the picker
or leaving object mode invalidates outstanding responses. No automatic retries.

Browsing is **read-only**; uploading is a separate confirmed action described below. Missing folders are not created; use your normal HA
file tools to place assets first. It never sends raw bytes/thumbnails to the
browser or displays SVG directly. Listings contain names, paths and file sizes,
not a promise the extension is genuine or the contents render successfully.
Standard safe asset/SVG validation and pixel/cache limits apply when previewing.

Only nonempty regular PNG/JPG/JPEG/WebP/SVG files up to 32 MiB are listed. Symlinks
(including the root directory itself), hidden/protected names, URL/query/fragment
characters, control characters and Jinja-looking path names are excluded. Browsing
uses pinned directory descriptors with no-follow opens, not arbitrary config
folder access. The asset roots are fixed, never user-supplied absolute paths.
Normal manually entered sources retain their existing renderer policy.

Listings are shallow: maximum 512 inspected entries including skipped names and
200 returned assets/subfolders. Too-large folders fail rather than silently
truncate. Organize files in smaller folders or type a known subfolder. Relative
folder depth is at most 8 and paths at most 512 UTF-8 bytes. Requests share a 300 ms
per-scene listing gate; the UI spaces requests 350 ms apart. Close remains available
while waiting. Server settings/runtime checks reject superseded results; asset
files may still change later, and preview always rechecks them.

Paths inserted by this builder use static `source`. Animated WebP files do not
automatically create an animation timeline; use `animated_source` and the normal
animation settings through advanced editing when desired. GIF/APNG are not listed
here. No asset renaming/deletion, recursive search or automatic creation
of fileless storage is added. Lists stay in panel memory, not saved settings,
entity attributes or diagnostics; the API remains admin/editor-enabled only.


## Upload a new scene asset

Open **Edit objects → Add object → Browse local assets**, select **Scene directory /
assets**, then expand **Upload new image**. Choose a file, enter a simple filename
and click **Upload new asset**. Confirmation is required **before bytes are read
and sent**. The server validates the contents before creating a file; extensions
alone and the browser's MIME type are not trusted.

| Rule | Behavior |
| --- | --- |
| Destination | The resolved main scene's `assets/` directory only, never the public www tree. The base assets directory may be created (0700); nested destination folders must exist already. No arbitrary config paths or symlink traversal. |
| Filename | ASCII alphanumeric first character, then letters/digits/underscore/hyphen; stem1–64, extension png/jpg/jpeg/webp/svg. No spaces or path separators. Rename the upload in the field if needed. |
| File limits | Nonempty, ≤2 MiB binary, ≤4096 pixels per side and≤4 megapixels. PNG/JPEG/WebP fully decoded with extension/format checks. SVG uses the existing no-script/no-external-resource subset and rasterization checks. |
| Animation | Uploads are static only. Place animated GIF/WebP/APNG files through normal HA file tools and use existing animated_source/timeline settings. |
| Creation | Exclusive no-follow create, mode0600. Existing files, directories and dangling symlink names are refused, not replaced or auto-renamed. Filesystem errors attempt cleanup only of the newly created inode while it remains open. |
| Freshness | Source/settings checked before write; stale requests cannot create files. If settings change after a successful write, the response reports the file as uploaded and warns to reopen editing rather than pretending no write occurred. |

**This is an immediate file operation, separate from scene drafts.** Cancelling
before confirmation writes nothing. After upload, closing/discarding scene edits
will **not remove the file**. Existing references to a previously missing filename
may use it on the next normal refresh. No new object or guided path is inserted
automatically: list the folder, select the file, then Build/Preview/Save separately.

No upload is allowed to www, and no raw SVG preview is embedded. Scene-local does
not guarantee private access under every custom server configuration: check any
extra HTTP routes, www symlink aliases and backup-sharing policies you maintain.
Bytes travel through HA's authenticated admin WebSocket; treat sensitive images
and debug logs accordingly. Asset metadata/content is not put in entity attributes
or integration diagnostics by this component.

One upload may be in flight per scene and starts are spaced at least1 second.
The UI blocks duplicate submissions and warns before leaving while an upload is
pending. Network errors can be ambiguous: **list the folder before retrying**.
There is no automatic retry or undo/delete endpoint. Uploaded files or a newly
created assets directory can remain after later setup/preview/network/filesystem
failure. Clean them up through your normal HA file tools if needed.


## Recover partially clipped children (0.40)

A static child that is partly outside its parent can now show an unskewed **Move / Resize / Rotate** toolbar
near its saved visible region. Select it in the tree or use nested picking on
its visible portion. Controls use the full local raster, not the crop. Move/resize/rotate,
Preview if desired, then explicitly Save properties. After refresh, a contained
object regains normal corner controls. YAML/includes stay unchanged.

The dashed outline shows the full logical raster, not its crop. During an unsaved
drag, the recovery handle/visible-region ghost follows the movement; it does not
recompute clipping against the parent until save/refresh. Fully hidden objects,
dynamic/unstable ancestors and reduced-grid
renders still require the inspector. Visibility is geometric, not alpha testing.
Very small visible slivers may require zoom or tree/inspector selection.


### Descendants of clipped groups (0.41)

Visible descendants can now be edited even when an ancestor group is partly outside
its parent or scene. Every ancestor input canvas and output raster remains a clip
constraint. A descendant entirely within their visible intersection keeps normal
move/resize/rotate controls; a partially visible descendant gets the clipped-object toolbar.
Fully hidden descendants and subtrees remain inspector-only. Static, native-grid,
non-singular and source/state freshness requirements remain unchanged. Saving one
child changes its own local property override, not its ancestor or source files.


### Clipped-object toolbar (0.42)

Three 26px controls with 6px gaps are positioned near the saved visible region and
clamped inside the preview. They stay unrotated/unskewed even for affine parents.
A preview smaller than90×26 CSS pixels hides the toolbar; use zoom or inspector.
Resize uses the full measured parent-local raster width/aspect, with centered or
top-left anchoring as configured. Rotation stays inside the existing fixed raster
box, not an expanded SVG/browser rectangle. Clipping metadata and toolbar anchor
are refreshed by Save/reload; unsaved outlines remain logical ghosts, not fresh
cropping calculations. All changes are drafts until explicit Save properties.


## State-driven parent geometry (0.43)

Children with static intrinsic geometry can now use graphical controls when their
parent coordinates/width/rotation come from Jinja or inherited variables. Controls
operate in the displayed rendered snapshot; edits remain child-local and do not
replace parent expressions. Animated geometry tracks use the explicit frozen endpoint mode described below, or the inspector.

Graphical drafts carry a private frame token and state revision through Preview
and Save, including mixed inspector edits. The backend re-resolves the unchanged
scene before/after rendering and rejects a mismatch or stale frame. The draft is
retained on failure; refresh/discard and repeat against current geometry rather
than blindly retrying. As of **0.58.2**, ordinary canvas gestures compare the
selected object's resolved subtree, ancestor context and fresh asset measurements,
not the entire scene's state counter. A different room, phone marker or sibling
updating no longer invalidates an otherwise unchanged edit. Changes to the
selected object, its visibility, parent mapping or asset geometry still reject the
draft. Newly introduced template dependencies and changes during preview/save are
checked too. Frozen animation poses retain their conservative whole-scene guard.
Reset remains available. Manual inspector edits without graphical history retain
normal behavior.
Old browser clients cannot activate these snapshot-only handles; refresh after
updating. Own templated content/geometry and animated ancestor geometry stay
protected. There is no animation scrubber or live dragging against moving frames.


## Animation poses and own-templated objects (0.44)

Use **Animation frame → Freeze frame** to preview a selected timeline sample.
The image and native geometry share that exact sample; merely scrubbing/freezing
never saves or changes live output. Untracked children can be moved/resized/rotated
under animated parents. Own tracked base properties remain read-only in default
Untracked geometry mode. For existing literal left/top/width/rotation tracks,
choose Graphical target and Start/End endpoint to adjust that endpoint explicitly.
Other endpoint/base fields stay unchanged; no implicit keyframes are inserted.
Manual property previews also stay on the chosen pose.

Own Jinja content/styles/image paths can use snapshot controls. When the property
you drag is itself a supported Jinja expression, explicit per-gesture consent
creates a bounded, rebased expression adjustment instead of baking its current
value. Source files remain untouched; Save properties still requires confirmation.
Unsupported multi-output/statement templates and currently-auto templated widths
keep the affected control in the inspector. Frame tokens, state/source/settings
CAS and fresh asset-geometry checks prevent stale transforms. Very dynamic scenes
may reject gestures conservatively and require refresh/reapplication.

See [frozen-frame semantics and limits](animation-editor.md) and
[template adjustments, supported syntax and defaults](template-adjustments.md).


### Explicit track endpoint editing (0.45)

Freeze a frame, select an object, then choose **Graphical target** and **Endpoint**.
Only that track's control is enabled. A confirmation explains that the change affects
the whole animation, not a new keyframe. Weight-aware inverse editing handles easing
and ping-pong, preserves percentage units and original rotation turns, and refuses
endpoints with less than 5% influence. Supported Jinja endpoints use live expression-preserving adjustments (0.46); unsupported expressions stay inspector-only.
Preview/Save properties preserve the frozen guard; files/includes stay untouched.
See [workflow, controls and limits](animation-editor.md#explicit-graphical-track-endpoints-045).


## Scene-local asset management (0.47)

The asset picker now has explicit **Manage**, **Inspect asset**, **Rename asset**
and **Move asset to trash** controls for scene-local files. File changes are separate
from scene saves and require confirmation. References are never rewritten; hints
cover the current helper only. Trash is recoverable through confirmed List/Inspect/Restore controls (0.48), or manual HA file tools.
[Workflow, limits, warnings and restoration](asset-management.md).


### Detailed asset references (0.49)

After normal/archive asset inspection, expand **Reference details (read-only)**.
Loaded layer ID/field matches and resolved Jinja paths are separated from syntactic
YAML/include file/line/column mentions. Staleness, dynamic path counts and scan
limits are visible. Other helpers and unsaved drafts are not scanned; zero matches
is not proof of non-use. No automatic reference edit/navigation is performed. Explicit Select layer/Open YAML location links are available in0.50.
[Coverage and limits](asset-management.md#detailed-reference-reports-049).


### Asset-reference navigation (0.50)

Reference reports offer **Select layer** and **Open YAML location**. Save or
explicitly discard all drafts first; navigation never discards them for you.
Fresh scene/source/settings hashes and target existence are checked before leaving
object mode. YAML links open the normal split view at the scalar line; layer links
select/reveal the current tree ID. No automatic reference changes or saves.
[Limits and stale-response behavior](asset-management.md#navigate-references-050).


### Visual keyframe timeline (0.52)

Open **Layer properties & Jinja → Conditions & animation → Visual keyframe
timeline**. Create/convert numeric layer/group tracks, drag internal time markers,
edit highlighted raw/Jinja values and outgoing easing, add/remove internal points,
and undo/redo timeline edits. First/last times are locked0/1. Time and value edits
are property drafts only: use explicit Preview/Save. The root animation timeline
must already exist. SVG element tracks remain JSON/YAML-only.

Invalid time inputs remain visible and block Preview/Save; repair them or confirm
**Discard invalid inputs**. Close the visual panel to re-enable raw animation/full-
patch JSON editors. A completed drag is one undo step; history is bounded and reset
on context changes. These are time/value controls, not automatic canvas keyframing.
[All controls, defaults and limits](keyframes.md#visual-timeline-editor-052).


### SVG target timelines (0.53)

**Visual keyframe timeline → Timeline target** now selects configured SVG IDs as
well as the whole layer. All nine SVG numeric/color tracks use the existing controls.
Valid drafts survive target switching; timeline undo history resets per scope.
Animation/content/full-patch JSON stays locked while visual mode is open. Target
creation, origin and static styles remain JSON/YAML. No new persisted settings.
[All controls, defaults, units and limits](keyframes.md#svg-target-timelines-053).


### SVG target management (0.54)

Create/remove draft SVG control bindings under **Visual keyframe timeline → Manage
SVG target definitions**. Existing source IDs only; no artwork creation. Add defaults
to origin `[0,0]` and empty tracks; removal requires confirmation, preserves siblings
and unsets the optional map when last target is removed. Normal32-target cap and
Preview/Save guards apply. No new integration settings or file writes.
[All controls, defaults, limits and removal behavior](keyframes.md#manage-svg-target-definitions-054).


### Guided SVG static styling (0.55)

Choose **Timeline target → SVG #id → SVG origin & static styling** for highlighted
origin X/Y, rotation, translation, scale, opacity, fill/stroke and dash offset fields.
Jinja values and other target/track definitions are preserved. Blank optional values
or per-attribute buttons remove static controls; origin reset defaults to[0,0]. This
reveals source SVG/default values, not YAML control values. Explicit Preview/Save only.
[All fields, defaults, bounds, reset semantics and limitations](svg-elements.md#guided-static-style-inspector-055).


## Advanced tools (0.56)

SVG ID discovery/source-space picking, exact static reference refactoring across the
current YAML graph, local statement-template graphical adjustments and compatible
path-data editing/morphing are available in bounded forms.
[Complete controls, defaults, budgets, backup/rollback behavior and limitations](editor-advanced-tools.md).


## Graphical path-point editing (0.57)

The selected SVG target's static `path_data` now has a local-coordinate point canvas
for all literal SVG commands, including relative/smooth commands and arcs. Mouse/touch, numeric fields, Bézier guides,
keyboard and bounded undo operate on a private draft. Explicit Apply transfers it
to properties; Preview/Save remain separate. Arc parameters and confirmed topology
tools are available. No Jinja baking, source-file writes or automatic keyframe insertion.
[Complete controls, defaults, limits and remaining scope](editor-advanced-tools.md#graphical-path-point-canvas-057).


## Expanded path, picking and reference tools (0.58)

All literal SVG commands now support local graphical editing, including relative
coordinates, H/V constraints, smooth curves and arc endpoints/radii. Confirmed,
undoable topology tools insert/delete/convert segments without source XML writes.
Pick SVG parts on the saved floorplan through the actual render pipeline. Asset
refactoring can include registered editor-enabled scene graphs and reviewed
variable/default/Jinja literal references. Both scope options default off; ambiguous
shared includes/computed paths are never guessed. Original asset retained, backups
and explicit Apply required.
[Complete control tables, limits and safety boundaries](editor-advanced-tools.md).


## Graphical transform previews (0.58.1)

Selection frames update immediately during a drag. With **Auto preview** checked,
releasing a move/resize/rotation handle schedules an isolated rendered preview after
850ms; the actual artwork then updates too. This covers nested objects, confirmed
Jinja adjustments and selected frozen animation frames/endpoints. Rendering does
not run continuously per pointer event. Existing resource and freshness guards apply.

| Control / behavior | Details |
| --- | --- |
| Auto preview | Existing checkbox; graphical property drafts now participate. Off cancels pending debounce; use Preview draft or Validate & preview properties manually. |
| Preview draft | Also accepts the current graphical property draft, not just root positions. No settings, YAML or live output changes. |
| During work | Keep the last successful pixels while handles move or a preview renders. A cancelled gesture restores its previous pixels and property draft. Invalid or failed previews retain edits; no automatic retry of the same failed draft. |
| Saving | Still explicit Save properties with confirmation; moving/resizing does not auto-save. |


### Local-pack icons (0.63.0+)

Declare packs under scene-root `icon_packs` in Edit all YAML, then use the guided
Icon type (the content field retains its MDI label) or property inspector with `my:boat` (or any configured prefix). Names
and styles support the same Jinja as MDI. Pack registration is YAML-only; there is
no automatic pack download/import, prefix discovery, icon catalog or frontend
completion for local packs. [Pack setup and formats](icon-packs.md).
