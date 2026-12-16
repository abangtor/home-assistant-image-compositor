# Visual layout editor

The first visual editor repositions **root-layer anchors**, including whole groups.
It is not yet a layer-creation, sizing, rotation or nested-child editor.

## Open it

1. Update the integration and restart HA.
2. Open the scene's **Configure → Output and rendering settings** and enable
   **Enable visual layout editor (admin sidebar)**. Finish both settings screens.
3. As an HA administrator, open **Image Compositor** in the sidebar and select a scene.

Only loaded scenes with this checkbox enabled are listed. The sidebar and its
WebSocket API are admin-only. HA's normal Configure screen remains available;
the sidebar does not replace it. Headless installations retain all normal helper
features but cannot display this panel. No custom Lovelace resource is needed.

## Position controls

| Control | Behavior |
| --- | --- |
| Scene | Choose an editor-enabled loaded scene; confirm before discarding unsaved edits. |
| Numbered anchor | Drag an editable root anchor; `center` or `top_left` keeps its normal YAML meaning. A group moves as one object. The picture is already composited: dragging moves the **marker**, not its baked-in pixels. |
| Root layer | Select by ID. Read-only roots remain listed but do not get draggable markers. Includes/component-expanded root IDs are supported. |
| Left / Top (%) | Set each coordinate from `0–100%` of the **declared canvas**, independent of image/camera output sizes. Editing one axis preserves the other coordinate's precision. |
| Drag snap (%) | Temporary browser setting, default `0.5`; `0` means free dragging, positive values through `10` snap to that percent grid. Not stored in YAML or HA options. |
| Arrow keys | On a focused marker: move 1%; Shift+arrow: 0.1%. |
| Save positions | Confirm, then save a guarded override map. The helper reloads automatically when settings change; its newly rendered picture appears through the normal entity proxy. No automatic save or retry. |
| Reset selected to YAML | Remove that root's override locally. Click **Save positions** to apply. This restores the current YAML position, not the previous GUI-saved position. |
| Reset all to YAML | Confirm removal of all currently loaded override positions, including hidden ones. Click **Save positions** to persist. |
| Refresh | Reread scene list, metadata and saved positions. Confirm before discarding unsaved edits. Use after conditions/state changes to refresh marker metadata. |
| Reload YAML | Confirm unsaved-edit loss, then invoke this scene's existing reload action. Rereads YAML/includes and rebuilds; it does **not** clear saved overrides. |

Changes are bounded to the canvas (`0–100%`). Use YAML for off-canvas coordinates.
A canceled touch/pointer gesture restores its prior unsaved edits. Save before leaving the page; drafts are not stored across navigation
or browser restarts. The mobile
layout supports touch dragging and numeric controls; page scrolling is available
outside a marker drag. Portrait previews are fitted to the viewport; narrow panel containers stack controls.
The preview uses the available image output, falling back
to camera snapshots. It is normalized to the scene aspect ratio even if an output
is stretched. It is not a separately composed live draft or camera live stream.

## What can be edited

Only currently visible, static-position roots are editable. The editor does not
freeze Jinja-based `layout.left`/`top`, override `animate.left`/`top`, position hidden
conditional roots, or change nested children individually. Rotation/opacity/color
animation can continue while a root anchor is moved. Read-only animation positions
may not represent the current playback phase; those layers have no drag handles.

The backend checks current source/settings revisions and that a successful render
matches the loaded source, saved layout and watched-state revisions. It rejects stale browser
saves, semantic YAML/include changes, unknown/child/dynamic targets, unavailable
previews, pending/superseded renders and invalid numbers. If the scene changes,
use **Reload YAML**, then **Refresh** as appropriate. If a state render is pending,
wait for it to complete and refresh. Unsaved edits survive a rejected save; they
are never blindly retried. Existing unchanged hidden overrides can be retained,
and Reset all can remove them; hidden roots cannot receive new positions.

## Where positions are stored

Saved positions live in HA's **config-entry options**, separate from YAML:

- Source YAML, includes, comments, aliases, templates and artwork are never written.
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
  only the YAML to another HA instance does not transfer them. There is no GUI
  history/undo for earlier saved layouts yet.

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
time; Save does not promise an immediate updated picture. An image preview may
play its native animated WebP; camera previews are snapshots. Test playback on
your installation if it matters to layout work.

Backend behavior is tested in the isolated HA harness, including native panel
registration and Options preservation. Desktop/mobile Chromium tests use synthetic
scene/API fixtures, verify mouse/touch dragging and explicit saving, and do not
connect to a live HA instance. They are not a production installation smoke test.
