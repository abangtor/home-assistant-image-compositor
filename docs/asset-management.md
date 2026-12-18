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
