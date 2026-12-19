# Scene-local asset management

In **Edit objects → Add object → Browse local assets**, choose **Scene directory /
assets**. Use **Manage** beside a file, or expand **Manage scene-local assets**
and enter its filename in the current folder. This does not edit the selected layer.

1. **Inspect asset** computes a content/identity revision and current-helper reference
   hints. Inspection does not modify the file or helper settings.
2. Enter a new filename and choose **Rename asset**, or **Move asset to trash**.
3. Read and confirm the warning. These actions change files immediately, even if you
   later discard scene drafts. There is no automatic object creation, property save,
   reference rewrite or scene reload.

**References can break.** Hints are conservative filename occurrences in the current
helper definitions/options/resolved snapshot, not a global reference index. They
may overcount and miss other scenes, includes not used in this helper or dynamic
Jinja paths. Zero hints does not mean unused. Update references explicitly with the
YAML/include/property editors, then reload and verify affected helpers. The editor
never flattens or silently rewrites shared include files.

| Option / boundary | Behavior / limit |
| --- | --- |
| Manageable root | Only this scene's `assets/` tree; public `www` scenes and `/local` files are read-only. |
| Filename | Same simple names as upload: 1–64 ASCII alphanumeric/underscore/hyphen stem, starting alphanumeric; PNG/JPG/JPEG/WebP/SVG extension. Other existing names require manual tools. |
| Folder | Existing safe subfolder, at most 8 components /512 bytes; no hidden folders, traversal, URLs or symlinks. |
| Rename | Same folder and extension (case-insensitive), no overwrite, different filename. No image conversion. |
| Inspection / confirmation | Explicit per file; content SHA-256 plus filesystem identity/time/size. New content/replacement or scene/settings changes require fresh inspection. |
| File type / size | Regular file, one hard link, nonempty, existing scene file-size budget. No decoding or raw SVG sent to the browser. |
| Trash | Per-folder `.image-compositor-trash/`, created0700; existing non-private directory refused. Up to64 files /32MiB; no automatic purge. |
| Restore / permanent cleanup | List/inspect/confirm Restore in the editor (0.48), or use HA file tools. Permanent cleanup remains manual only. Never overwrite existing files. |
| Concurrency / failures | One management request/helper. Coordinate with external file writers; filesystem moves and reference edits are not one transaction. Partial I/O failures can leave both names. Inspect files before retrying; no automatic retry. |

Moves use exclusive same-filesystem hard links followed by old-name removal with
identity checks. Filesystems without hard-link support fail rather than falling
back to an overwrite-prone operation. This is not a filesystem sandbox against a
hostile process concurrently rewriting the configuration directory. No file
contents, original YAML, helper options or cached output are changed by browsing
or inspection. Moving a referenced file may break the next render; a cached image
is not proof its references still work.


## Restore in the editor (0.48)

In the same scene-assets folder, expand **Manage scene-local assets**:

1. Choose **List trash**. This is a bounded metadata-only read; an absent trash
   directory returns an empty list without creating it.
2. Select **Archived asset**. Entries show original name, bytes and a short archive
   ID so repeated deletions can be distinguished.
3. Choose **Inspect archived asset**. The current content/identity revision is
   captured. **New filename (same extension)** defaults to the original name.
4. Optionally choose a different simple filename, then **Restore archived asset**.
   Read and confirm the immediate filesystem change.

Restore only moves into the *same asset folder*. The original extension must be
kept, and an existing file always causes refusal—even if its bytes are identical.
A changed/replaced archive requires a fresh inspection. Restoring under the original
name can repair references; a different name does not rewrite any reference.
Other helpers/Jinja may start using the restored file on their next render. There
is no automatic helper reload or draft save. Reload/verify affected helpers explicitly.

| Control / boundary | Behavior |
| --- | --- |
| List trash | At most64 entries scanned; valid generated archive names only. Nonregular, linked, empty, oversized or malformed entries skipped. No raw file/SVG content returned. |
| Archived asset | Full private UUID-prefixed archive identifier; display uses original name/size/short ID. Paths cannot be supplied arbitrarily. |
| Inspect archived asset | Same content/identity guards and current-helper hints as ordinary asset inspection. Selection/folder/helper changes invalidate the context. |
| Restore target | Defaults to original name; optional alternative uses upload filename rules and same extension. Same folder only, no overwrite. |
| Confirm Restore | Required; consumes current inspected archive revision. Success clears inspection/list; list again for further restores. |
| Unsupported trash / errors | Non-private or symlink trash refused. No permanent deletion, directory restoration, automatic retry or fallback overwrite. Partial I/O errors still require manual inspection. |

The64-file/32MiB trash admission limits and existing scene-asset safety boundaries
remain unchanged. Manual HA file tools are still available for restoration or
permanent cleanup. No extra configuration setting or scene YAML syntax is required.


## Detailed reference reports (0.49)

**Inspect asset** and **Inspect archived asset** now populate **Reference details
(read-only)** below the status. Expand it to see:

- **Loaded definition**: a matching path in the current helper's loaded effective
  layer fields (including nested groups, saved overrides and expanded components).
  A definition can be hidden by conditions; this is not proof it is currently drawn.
- **Published resolved path**: a matching path in the published resolved snapshot,
  including Jinja results. Duplicate ID/field pairs already found in definitions
  appear only once. Stale/unavailable snapshot status is shown explicitly.
- **YAML scalar mention**: a filename/one-based line/column in the readable scene
  include graph whose string normalizes to the same path. Text, variables, unused
  component defaults or mapping keys can be mentions without being active assets.
  Asset strings inside included files are compared relative to the scene directory,
  as the renderer does—not relative to each fragment. The YAML include directives
  themselves still resolve relative to their including file.

Path normalization distinguishes equal basenames in different folders and supports
local aliases within the renderer's confinement rules. Trashed assets are compared
against their original path, so missing originals can still be reported. Image,
animated-source, picture-frame and text-font layer fields are examined, not arbitrary
strings treated as active file references. No Jinja is evaluated by this scan.

| Report boundary | Limit / behavior |
| --- | --- |
| Coverage | This helper's loaded definitions, published snapshot and readable YAML/include graph only. Other helpers/scenes and unsaved drafts are excluded. |
| Matching | Candidate path strings≤512 characters; normalized local paths, not basename occurrence or equal image bytes. Existing filename hint count remains conservative and separate. |
| Dynamic paths | Counts templated path fields in loaded definitions; this count is not a count of references to the selected asset. Future state values are unknown. |
| Report rows | At most128 combined layer/scalar rows. Truncation clearly flagged. |
| YAML traversal | Safe compose only, no tag construction/code execution;≤100000 nodes, depth≤64, aliases visited once/file. Existing source-reader file/byte/visibility limits apply. |
| Source exclusions / errors | Secrets, hidden/non-YAML source files remain protected. Incomplete/unreadable graphs produce partial-result warnings, not an unused-file claim. |
| Source freshness | Source/settings rechecked after report construction. Locations describe inspected text; reopen the YAML editor before editing independently changed files. |
| UI lifecycle | Report is plain escaped text; cleared on selection/root/folder changes, close and file mutations. No edits or automatic navigation/reference rewriting; explicit guarded links are available in0.50. |

**Zero matches never proves unused.** All confirmation warnings remain in effect.
These details are evidence for an explicit review, not an automatic safe-delete or
reference-refactoring engine. File contents/YAML snippets are not returned in the
report, and merely inspecting never changes source files, overrides or cached pixels.


## Navigate references (0.50)

After inspecting an asset, expand **Reference details (read-only)**:

- **Select layer** leaves asset/object-editing mode, fetches fresh scene metadata,
  selects the referenced ID and reveals it in the tree (clearing the tree filter
  and expanding ancestors). This selects the current object; it does not apply an
  old resolved pose or guess a component's source definition.
- **Open YAML location** opens the existing preview-left/YAML-right split view,
  selects the file and highlights the inspected scalar's line. The displayed column
  remains informational; no text is edited or replaced. Shared includes/components
  may affect multiple instances when you later choose to edit/save them.

| Guard / default | Behavior |
| --- | --- |
| Unsaved drafts | Navigation refuses while structural, guided-form, property, numeric-position or YAML drafts exist. Save or explicitly discard through existing controls first. No automatic discard or hidden save. |
| Active gesture | Finish/cancel before navigating. Pending requests disable navigation buttons. |
| Source line freshness | Fresh `sources` response must match report's exact source-graph hash and settings hash; filename must be present and line in range. Comment-only changes invalidate source coordinates too. |
| Layer freshness | Fresh scene revision must match inspected context and referenced ID must still exist. Missing/stale objects are refused without leaving the report. |
| Transition | Mode changes happen only after read-only preflight succeeds. API errors, stale/missing targets and late responses after close/helper switch retain the existing mode/drafts. |
| Compatibility | Reports lacking navigation metadata remain readable, with disabled links; update/restart HA and refresh/reinspect. |
| Saved effects | None. No reference edit, YAML save, override write, helper reload or asset move is performed. |

If the native editor cannot select the line immediately, use its **Go to line**
control. Later manual YAML edits and saves use the same backups, validation and
source/settings conflict checks as ordinary YAML mode. Files changed independently
after navigation can still make a later Save fail its normal freshness checks.
These links do not expand the report's current-helper-only coverage or certify
that a file is unused.


## Advanced tools (0.56)

SVG ID discovery/source-space picking, exact static reference refactoring across the
current YAML graph, local statement-template graphical adjustments and compatible
path-data editing/morphing are available in bounded forms.
[Complete controls, defaults, budgets, backup/rollback behavior and limitations](editor-advanced-tools.md).
