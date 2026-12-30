# Changelog

## 0.63.0 — Generic local icon packs

- Scene-root `icon_packs` registers SVG directories, SVG-file JSON maps and
  Iconify-style body manifests under custom prefixes; MDI stays bundled/offline.
- Existing badge colors, alpha, backgrounds, borders, rotation, groups and animation
  apply to monochrome SVG masks. Spook `my:` files can be mapped explicitly.
- Strict SVG validation, no-follow config confinement, file/scene budgets and
  file-aware cache invalidation apply. No remote lookup, JS, alias or flip metadata.
- Includes merge by prefix; definitions survive scene export and isolated previews.

## 0.62.0 — Show-all debugging

- Scene-root `debug_show_all: true` or the Configure checkbox bypasses layer
  conditions recursively, including hidden groups and template children.
- Conditions remain validated; runtime evaluation is skipped. Availability,
  opacity, clipping, resource limits and render errors keep their usual behavior.
- Reloads restore normal visibility when both flags are off. Includes and exports
  retain YAML configuration; UI-only flags remain helper settings.

## 0.61.0 — Availability AND/OR selection

- Scene-root `availability_mode: and` (default) or `or` selects all-true or any-true
  combination for the complete availability list, including merged conditions.
- Runtime errors are reported and count as false entries. All templates still
  evaluate for entity tracking; empty/blank gates remain unrestricted in both modes.
- Mode values are validated, follow normal YAML merge precedence and survive export.
  A non-empty UI availability template still overrides the entire YAML gate.

## 0.60.0 — Composable availability lists

- YAML availability accepts a string or list of template strings; all nonblank
  entries must pass. Every entry is evaluated to retain entity dependencies.
- Includes, directory merge lists and nested list includes are supported. Scene-root
  merges concatenate availability when any contribution is a list; scalar-only
  merges keep existing precedence. Empty local lists do not clear inherited gates.
- Non-empty UI availability overrides the whole YAML gate. All YAML templates are
  syntax-checked; exports preserve the flattened list. Invalid types, cycles and
  oversized lists are rejected.

## 0.59.0 — Scene YAML availability

- Scene-root `availability_template` supports the same HA boolean gate as the UI,
  including entity dependency tracking, fail-closed errors and last-good caching.
- Non-empty UI text takes precedence; blank UI text uses YAML if present. Reload
  scene to apply YAML edits or remove the gate. Includes and scene exports retain it.
- Jinja syntax is checked during scene validation, including when overridden by UI.
  Editor previews remain usable while availability is false.

## 0.58.4 — Keep the editor open through helper option reloads

- Save/Restore properties and other option updates retain the existing sidebar
  panel while the helper reloads, preventing HA from navigating to its main screen.
- Setup reuses the registered panel instead of replacing it. Genuine final unloads,
  disabling the last editor, failed/cancelled reloads and overlapping reloads still
  clean up correctly. Source YAML/includes are unchanged.

## 0.58.3 — Preserve raw template conditions across canvas checks

- Isolated editor resolution now compiles a private copy. HA condition validation
  can no longer replace raw `value_template` strings in shared object definitions.
- Fixes guarded move/resize Preview/Save failing for root and nested objects with
  native template conditions. Repeated previews leave source files and raw
  definitions unchanged.

## 0.58.2 — Keep canvas drafts valid across unrelated live updates

- Ordinary canvas Preview/Save uses object-scoped geometry guards instead of
  rejecting a gesture whenever any watched entity updates.
- Rechecks selected values, ancestors, visibility, fresh asset dimensions and new
  draft dependencies, including state changes during rendering and final checks.
- Frozen animation poses keep the conservative whole-scene guard. Preview failures
  are visible below the image instead of leaving it at “preview pending”.


## 0.58.1 — Render graphical transform drafts automatically

- Move/resize/rotation handles now trigger the actual property preview after release
  when Auto preview is enabled, including nested/Jinja/frozen-pose edits. No auto-save.
- Preview draft also renders graphical drafts manually. Last good pixels are kept
  during successive gestures and renders; stale responses cannot replace newer drafts.


## 0.58.0 — Expanded SVG canvas and reviewed reference scopes

- Relative/H/V/smooth/arc path handles, requested-radius/flag controls and confirmed,
  undoable absolute conversion, segment insertion/deletion and L/Q/C/A conversion.
- Saved-floorplan SVG part picking through isolated native render transforms, with
  frame selection, clipping/foreground occlusion and conservative edge refusal.
- Opt-in registered-scene refactoring and reviewed variables/defaults/Jinja string
  paths. Explicit plans, backups, conflicts/budgets and original asset alias retained.
- No source XML writes, automatic morph repair or arbitrary computed-name guesses.


## 0.57.0 — Graphical SVG path points

- Local-coordinate endpoint/control-point canvas for literal absolute M/L/C/Q/Z
  paths, mouse/touch dragging, numeric coordinates and Bézier guides.
- Bounded undo/redo, keyboard movement, cancellation and explicit Apply to property
  draft before normal Preview/Save. Stale rejected Apply retains local edits.
- Templates/other commands remain text-only; no source XML writes, transform guessing,
  node insertion/topology changes or automatic animation keyframes.

## 0.56.0 — SVG discovery, picking, paths and guarded refactoring

- Discover source SVG IDs and select parts from a bounded source-space preview;
  unsupported/duplicate IDs remain read-only. No whole-floorplan part picking.
- Preview/confirm static reference rewrites across YAML/includes, with backups,
  stale-plan checks, rollback and original asset retained for dynamic/other helpers.
- Graphical Jinja wrappers support bounded set/if/for templates evaluated once;
  macros/imports/inheritance and nested wrappers remain refused.
- Draft path command editing and topology-compatible SVG path morph tracks, with
  fixed arc flags, float precision and normal timeline/cache/resource limits.

## 0.55.0 — Guided SVG static styling

- Highlighted/Jinja-capable origin X/Y, transforms, opacity, fill/stroke and dash
  offset controls for each configured SVG ID; no Content JSON editing required.
- Individual reset buttons/blank optional values unset static attributes while
  preserving tracks, sibling IDs and original SVG/YAML files. Origin reset uses [0,0].
- Draft-only, explicit Preview/Save; native text contexts isolated per target/reload,
  raw decimal typing preserved, and existing gesture/invalid-draft guards respected.

## 0.54.0 — SVG target management

- Create target definitions in the inspector without editing JSON; defaults origin
  to [0,0], then select the new target for timeline editing. Source layers only.
- Confirm removal of target controls/tracks from drafts, preserving source artwork
  and sibling definitions. Last removal unsets the entire optional mapping.
- Duplicate/ID/count validation, invalid-draft/gesture guards and explicit Preview/Save.
- Does not create SVG artwork, discover IDs or rewrite SVG/YAML/include files.

## 0.53.0 — SVG target timelines

- Select configured SVG IDs and edit all nine numeric/color tracks visually.
- Preserve origins, styles, sibling targets and whole-layer animations; conversion
  removes old endpoint keys through existing guarded override patches.
- Per-target history contexts, invalid-time scope protection and highlighted Jinja
  values. Content JSON is locked while the timeline is open to avoid conflicting drafts.
- Existing targets only; target creation, pivots and static styling remain in JSON/YAML.

## 0.52.0 — Visual keyframe timeline

- Draft-only numeric layer/group timelines: drag internal time markers, edit
  highlighted Jinja values, add/remove points and choose outgoing easing.
- Explicit Start/End conversion preserves expressions. Locked endpoints, strict
  ordering, cancelled-drag recovery and bounded timeline undo/redo.
- Invalid time inputs block Preview/Save and remain visible; raw JSON and timeline
  editing are mutually exclusive. No automatic preview, saving or YAML rewriting.
- SVG target tracks remain JSON/YAML-only; scene animation timeline still required.

## 0.51.0 — Multi-point animation keyframes

- Intermediate keyframe values for layers/groups and SVG numeric/color tracks,
  with outgoing segment easing, held steps, ping-pong and templated values.
- Bounded2–32 points/track,2048 scene points; all active values and intermediate
  width peaks validated. Existing endpoint tracks remain compatible.
- Playback/frozen previews/reduced grids share timing; inspector/YAML editing
  converts tracks without ambiguous endpoint keys. No draggable timeline editor.

## 0.50.0 — Guarded asset-reference navigation

- Open an inspected YAML/include scalar location in split view, or select/reveal
  its matching layer in the current tree. Explicit navigation only; no edits.
- Bind exact source/settings/scene revisions, refuse stale or missing targets and
  protect all unsaved drafts/gestures. Comment-only line shifts invalidate links.
- Reuse existing source editor validation/backups and preserve reference warnings.

## 0.49.0 — Detailed read-only asset references

- Inspect matching loaded layer fields, resolved Jinja paths and YAML/include scalar
  locations separately, with normalized paths rather than basename-only guesses.
- Bounded current-helper reports show stale snapshots, dynamic paths, partial scans
  and truncation. Recheck source/settings after inspection.
- No automatic file/reference changes or unused-file guarantee; reports are escaped
  text and preserve all rename/trash/restore warnings and confirmations.

## 0.48.0 — In-editor asset trash restoration

- List private scene-local trash, inspect an archived asset and explicitly restore
  to its original or another same-extension filename without overwrite.
- Reuse content/identity/source/settings guards and bounded regular-file metadata
  listing. No raw SVG contents, arbitrary hidden paths or permanent deletion.
- Preserve YAML/references/helper options; no implicit reload or draft save.

## 0.47.0 — Guarded asset rename and recoverable deletion

- Inspect scene-local image files, rename without overwrite, or move into bounded
  private trash. Explicit confirmation, source/file freshness and path guards.
- Conservative current-helper reference warnings; no implicit YAML/include rewrite,
  helper save/reload or permanent deletion. Manual restore/cleanup documented.

## 0.46.0 — Live Jinja track endpoint adjustments

- Graphical Start/End edits preserve supported Jinja expressions instead of baking
  current values. Position/rotation offsets and calibrated width factors stay live.
- Rebase repeated gestures; no-op/cancel preserve drafts. Shared bounded metadata
  and unsupported-expression refusals retain existing pose and save safety.

## 0.45.0 — Explicit graphical animation endpoints

- Frozen-frame Graphical target and Start/End selectors for existing left/top/width/
  rotation tracks. Only the selected endpoint changes; no implicit keyframes or
  ineffective tracked-base writes.
- Weight-aware edits respect easing, ping-pong and loop/once timing, preserve
  percentage units and full rotation turns. Low-influence/Jinja endpoints remain
  inspector-only; invalid gestures retain drafts.
- Repeated gestures accumulate; manual edits invalidate graphical endpoint context.
  Existing guarded property previews/saves preserve source YAML and includes.
- Measure nested anchors from the sampled local layouts, not track-overridden bases.

## 0.44.0 — Frozen animation poses and own-template graphical editing

- Explicit frame slider/Freeze/Exit workflow with native selected-pose geometry
  and isolated still PNGs. Correct track/sequence/import/SVG timing; live playback
  and files remain unchanged. Untracked local edits under animated parents supported.
- Own Jinja text/image/icon/style controls plus confirmed, bounded expression
  adjustments for supported position/width/rotation syntax. Original expressions
  stay live; repeated gestures rebase instead of growing nested wrappers.
- Combine pose and template control restrictions, preserve snapshot/pose guards
  through graphical and manual previews, and keep tracked-base edits read-only.
- Fresh asset remeasurement closes same-path dimension/aspect staleness; independent
  safety tests cover frame parity, wrapper tampering/recursion and source/state races.

## 0.43.0 — Snapshot-safe templated parent editing

- Graphically edit static children under Jinja-driven parent geometry without
  overwriting parent expressions. New snapshot-only capability protects old clients.
- Carry frame/state guards through graphical drafts; re-resolve unchanged scene
  before/after rendering and reject stale preview/saves with edits retained.
- Animated geometry remains protected; manual inspector and Reset behavior unchanged.

## 0.42.0 — Full clipped-object transform toolbar

- Move, resize and rotate partially clipped static objects using full local raster
  measurements rather than visible-crop dimensions.
- Unskewed toolbar controls remain inside the preview with separated touch targets.
  Tiny previews fall back to zoom/inspector.
- Preserve anchors, fixed-box rotation, affine mapping, cancellation and explicit
  property saves; source YAML/includes stay untouched.

## 0.41.0 — Recovery through clipped ancestor groups

- Expose visible static descendants of clipped groups, preserving all inherited
  input-canvas and output-raster clipping polygons.
- Fully contained descendants keep normal controls; partly visible descendants
  get move-only recovery. Fully hidden subtrees remain inspector-only.
- Save local child overrides without rewriting ancestor coordinates or source files.
  Native-grid, dynamic, stale and near-singular guards remain unchanged.

## 0.40.0 — Partially clipped child recovery

- Move-only recovery handles inside the visible region of static partially clipped
  children. Nested picking ignores their clipped-away areas.
- Keep full raster geometry/local coordinates and bounded convex visible polygons.
  Save a contained position to regain normal resize/rotation controls.
- Fully hidden objects, descendants of clipped groups and dynamic/unstable mappings
  remain inspector-only. Explicit property saves; no YAML/include changes.

## 0.39.0 — Stable sheared nested mappings

- Edit contained children through static sheared ancestor mappings using the full
  affine basis/inverse for movement, resize, rotation and hit selection.
- Draw parallelogram outlines with viewport-corrected CSS matrices. Preserve
  local definitions, normal explicit property saves and source/include files.
- Reject nearly parallel or malformed bases rather than amplifying pointer motion;
  dynamic/clipped/reduced-grid cases remain inspector-only.

## 0.38.0 — Arbitrary static nested rotations

- Move/resize/rotate eligible children through arbitrary static group angles.
- Use cumulative orthogonal transforms and convex ancestor clipping polygons;
  reject sheared mappings instead of offering misleading graphical controls.
- Preserve exact quarter-turn behavior, local coordinates and guarded property
  saves. Dynamic, clipped and reduced-grid cases remain inspector-only.

## 0.37.0 — Nested quarter-turn graphical editing

- Move, proportionally resize and rotate children inside static quarter-turn groups.
- Compose parent rotations/scales, orient selection boxes and invert hit tests and
  pointer motion into parent-local coordinates. Keep untouched expressions intact.
- Retain native-grid/static/containment guards, including clipping before rotation.
  Arbitrary-angle, dynamic and clipped ancestor chains remain inspector-only.
- Explicit property preview/save and YAML/include-preserving overrides unchanged.

## 0.36.0 — Structural edit-history compaction

- Explicit Compact journal privately previews a smaller equivalent structural
  journal against the current expanded source; Save objects remains required.
- Eliminate temporary add/delete lifetimes and redundant ordering/reparent history
  without materializing surviving source definitions or rewriting YAML/includes.
- Validate original history, every candidate operation and full final-scene equality;
  keep original if not representable within existing budgets or not smaller.
- Undo draft action restores compaction and ordinary edits; at most 50 snapshots
  / 1 MiB total UTF-8 history per open editing session. No storage migration.

## 0.35.0 — Guarded scene-local asset uploads

- Confirm static PNG/JPEG/WebP/SVG uploads from the editor. Files are validated
  before writing: ≤2 MiB, ≤4096 per side/4 MP; extension must match decoded format.
- Existing SVG safety rules and raster decoding reject malformed/unsafe artwork.
  Animated uploads are rejected; normal manually placed animated sources unchanged.
- Only scene-local assets, not www; no-follow directories and exclusive mode0600
  writes. Create only base assets directory; existing subfolders only, no overwrite.
- Uploads persist independently of drafts and can satisfy existing references on
  normal refresh. No automatic object insertion or retry. Stale-before-write guards
  and honest late-settings-change reporting preserve clear file-write semantics.

## 0.34.0 — Local asset picker

- Browse existing static PNG/JPEG/WebP/SVG assets in www or an assets folder beside
  the resolved main scene; choose a path without typing it in the guided builder.
- Admin/editor-enabled API, shallow bounded scans, no-follow directory traversal,
  hidden/protected/template-looking names and symlinks excluded. No file contents,
  uploads, deletion, thumbnails or raw SVG browser rendering.
- Local filtering, folder navigation, stale-response guards and confirmation before
  replacing typed content. Selection only fills the form; Build/Preview/Save remain
  separate. Actual format/SVG/resource validation stays in the renderer.

## 0.33.0 — Create blank scenes during setup

- Explicit new-helper path creates an empty canvas without hand-written YAML and
  enables the visual editor by default. Choose dimensions, background and outputs.
- No writes until final confirmation; existing-file setup/reconfiguration unchanged.
- Restrict generated files to image_compositor/simple-name.yaml or .yml, refuse
  existing/symlink targets and use exclusive owner-only creation. Bounded canvas
  validation, concurrent creation and partial-write cleanup covered by tests.
- Build using the existing editor; preserve its non-destructive helper overrides
  on top of the generated base file. No fileless store/assets upload or automatic
  cleanup if later HA setup fails; existing-file recovery is documented.

## 0.32.0 — Guided object creation

- Create text, MDI icons, local images/SVGs, all eight basic shapes and empty groups
  through a guided form, preserving literal Jinja in content/color fields.
- Generate a concrete editable JSON draft locally, then use existing Preview add
  and confirmed Save objects. No automatic API writes or source changes.
- Suggest unique IDs, check dimensions/IDs and protect existing unsubmitted JSON
  before replacing it. Guided input participates in discard guards; type-specific
  controls explain ignored dimensions and empty/transparent groups.
- Shared browser fixtures are schema/raster-tested by Python. This is not asset
  upload, component-instance creation or fileless helper setup.

## 0.31.0 — Nested canvas selection and transforms

- Opt-in nested bounding-box picking/Alt-click plus tree selection, using measured
  frame-zero geometry through static unrotated and fully contained group chains.
- Move/resize/rotate eligible children in immediate-parent coordinates, accounting
  for cumulative and unequal X/Y scales. Preserve untouched position axes/IDs.
- Child gestures create existing guarded property drafts, with local snapping,
  exact cancellation and explicit Preview/Save. Ignored old root numeric overrides
  are not transported into nested edits. Numeric-position undo stays separate.
- Keep rotated/dynamic/clipped ancestors, dynamic own content/geometry and reduced
  grids inspector-only with explanatory reasons. Fixed group bounds no longer
  become read-only just because descendants have dynamic content.
- Measurements survive cached-group/dirty rendering without extra raster work;
  no source/include/template rewriting, entity metadata or new cache budget.

## 0.30.0 — Effective-scene YAML export

- Download the expanded scene with saved structural/property/position changes
  applied in renderer order, preserving Jinja, conditions and animation definitions.
- Read-only admin action with stale source/settings protection, protected-file
  checks, schema/native compilation validation and a bounded safe-YAML round trip.
- Includes/components are flattened; orphan/nested/dynamic position entries follow
  normal override applicability. Report applied/ignored valid override counts.
- Unsaved drafts require explicit saved-only confirmation and remain intact. No
  original files/settings are written, no journal reset or compaction is performed.
- Exports do not bundle artwork/fonts or helper output settings. Save next to the
  original main scene and use a new helper without the old overrides.

## 0.29.0 — Reparenting and tree drag/drop

- Move objects across groups/root with explicit keep-local-definition semantics;
  retain IDs and require scope/position-change confirmation before preview.
- Desktop tree drops: top/bottom quarters place before/after, group center appends
  inside. Root drop target and explicit destination/before fields provide keyboard
  and mobile alternatives.
- Reject self/descendant cycles, missing/non-group destinations and invalid sibling
  placement; full normal scene validation and source/state/settings guards remain.
- Preserve structural draft/save workflow. No world-space compensation or identity
  renaming is implied; inherited variables/visibility and root overrides may change.

## 0.28.0 — Non-destructive object structure editing

- Add concrete objects at root/inside groups, duplicate independent expanded
  definitions with saved appearance/position, delete subtrees and reorder siblings.
- Explicit first-frame preview, draft-operation undo and confirmed Save objects;
  bounded scene-bound journal replays before ordinary property overrides.
- Source/includes/shared templates remain untouched. Reset structural edits works
  without a valid scene; stale source/settings/state reject writes.
- Full schema/resource/condition/Jinja/render validation and diagnostic redaction.
- Cross-parent reparenting and tree drag/drop remain unsupported; use sibling
  controls and concrete JSON for new objects.

## 0.27.0 — Measured canvas selection and static transform handles

- Select roots using renderer-measured raster bounds; topmost rectangle wins.
- Static native-grid roots/groups support proportional resize and clockwise
  rotation as non-destructive property drafts, with Shift snapping and cancellation.
- Preserve saved numeric anchors during transform saves; protect templated,
  animated geometry, nested objects and experimental reduced-grid renders.
- Explicit property Preview/Save remain required. No structural object operations
  or pixel-alpha hit testing added.

## 0.26.0 — Full and nested object property inspector

- Edit existing roots and nested group children using scene-bound overrides:
  positions/Jinja, inherited variables, width/anchor, opacity/rotation/hue/saturation,
  blend mode, content/styles/SVG, conditions and animation tracks.
- Common appearance controls and structured native JSON editors synchronize with a
  full override patch editor. Unchanged coordinates/variables are not pinned by
  style-only edits. Partial mappings merge; explicit key-path unsets run first.
- Validate the complete patched scene with the normal schema, layer/source/timeline
  budgets, HA conditions/Jinja and bounded private rendering before saving.
- Preserve source/includes/components and unrelated object/numeric overrides.
  Template child edits are instance-specific; local coordinates use parent group
  dimensions. Old left/top/variables patches remain compatible.
- Bounded metadata and JSON patches; identity and group child-list changes remain
  YAML-only. Graphical child handles/resize/reordering are not added in this release.

## 0.25.0 — Saved override manager and source navigation

- Inspect saved numeric/property overrides separately from YAML, including inactive
  bindings, missing roots, invalid entries and malformed groups. Search IDs, expand
  raw values, remove one entry, or explicitly clear selected/all groups.
- Admin/editor-enabled loaded entries only; settings CAS, confirmations and
  surgical removal preserve unrelated options. No successful render needed for
  recovery; removal requests the normal helper reload without rewriting YAML.
- Find in YAML opens the split editor at recorded literal ID/include locations,
  with choices for duplicate occurrences and directly referenced shared component
  definitions. Generated children use enclosing instances, never guessed lines.
- Native/fallback line selection preserves text and undo history. Draft guards
  prevent losing edits; source navigation itself never writes or removes overrides.
- Reserve toolbar status space so the first dirty edit does not move the canvas
  mid-drag when header controls wrap.

## 0.24.0 — Live unsaved YAML previews

- Render unsaved main/include YAML in the split editor, automatically after a
  one-second typing pause or explicitly with Preview YAML. Jinja, conditions,
  component definitions and the draft canvas resolve independently of live output.
- Compare source-only output with saved property/position overrides. No files,
  options, live caches or helper availability are changed by previewing.
- Bound preview work and reject changed include graphs/settings/dependencies and
  late browser responses; keep text and the last good image on errors.
- Saved broken/unavailable scenes can be previewed in memory before committing a
  repair. Save YAML remains a separate confirmed backed-up single-file action.

## 0.23.0 — Compact, more usable object tree

- Reduce default rows to 26 px on desktop / 34 px on touch; offer a browser-local
  Comfortable option (38 / 44 px) without changing scene or helper settings.
- Add type icons, compact status indicators and group child counts. Fit long
  names with ellipsis; shorten only actual child ID prefixes for display, keeping
  exact IDs in accessible labels, tooltips, selection details and API requests.
- Add highlighted search, accurate match/shown counts, clear/Escape and Reveal
  selected; preserve ancestor/collapse choices, dirty drafts and page scroll.
- Keep selection visible within the tree, prevent ineffective expansion during
  filtering, and build sibling metadata in a linear pass for larger hierarchies.

## 0.22.0 — Native Home Assistant code editors

- Replace YAML source, Jinja position and JSON-variable textareas with HA's own
  `ha-code-editor`, including its installed-version highlighting, folding,
  line numbers, indentation, entity/icon completion, search, native undo/redo,
  copy/fullscreen toolbar and keyboard behavior. No editor framework bundled.
- Load through HA's built-in card helpers; pass current HA context, preserve
  read-only/pending locks and route native Save through existing confirmations.
- Keep synchronous raw draft text, suppress programmatic change echoes, isolate
  undo history across files/layers and retain labelled fallback textareas with
  Retry if the native editor is unavailable. No browser YAML parse/dump.
- Exercise native and fallback desktop/mobile editing, including the real
  SHA-pinned official HA frontend bundle in CI; no fixture assets are shipped.

## 0.21.1 — Dedicated split-screen YAML workspace

- Edit all YAML shows saved-output preview on the left and selected source file
  on the right, hiding the object tree, property sidebar and pane dividers.
- Stack preview/source on narrow viewports/panels; hide positional markers and
  numeric draft preview while source editing to avoid implying live YAML preview.
- Keep source mode open through Save YAML; Close restores ordinary pane layout
  and preserves preferred sizes. Retain unsaved-draft and source-save guards.

## 0.21.0 — Resizable object tree and property sidebar

- Replace the root dropdown with a searchable left-hand object tree using actual
  group hierarchy, expanded component IDs, preserved draw order and safe labels.
- Expand/collapse groups, navigate by keyboard, and inspect nested local
  positions/variables read-only; keep root save guards and unsaved Jinja drafts.
- Add pointer/touch and keyboard-resizable left/right dividers plus a tree-height
  handle, bounded browser-local size preferences and Reset pane sizes.
- Preserve a usable center pane, independently scroll properties, stack at narrow
  viewport/panel widths and restore preferred widths when space returns.
- No HA/source changes from navigation or resizing; nested edits remain source-based.

## 0.20.0 — Jinja-capable selected-layer inspector

- Add a right-hand Position & Jinja inspector (stacked below the preview on mobile).
  Edit root Left/Top expressions and scalar layer variables without replacing
  Jinja with numbers or rewriting YAML, shared aliases, templates or includes.
- Show original definitions and resolved coordinates; explicitly validate/render
  unsaved properties with a private bounded first-frame renderer before saving.
- Save scene-bound helper property overrides with source/settings/state conflict
  guards; remove only the selected root's numeric position override. Restore
  YAML removes both overrides for that root. State dependencies stay tracked.
- Preserve failed drafts, confirm/discard navigation and layer changes, protect
  numeric/source editing modes, and redact property values from diagnostics.
- Root-position animation tracks still require YAML editing; numeric dragging
  remains limited to static positions. Source files are unchanged by inspector saves.

## 0.19.0 — Full scene and include source editor

- Add admin Edit all YAML for every supported field, nested layers/groups,
  component templates, conditions, animation, sizing and styling in existing
  scene/include files. Keep graphical root-position mode separate and intact.
- Validate drafts against the full include graph in memory, including native
  condition configuration and Jinja syntax; repair readable broken source files.
- Explicit YAML Save uses raw graph/settings CAS, private byte-exact adjacent
  backups and atomic single-file replacement; requests current helper reload.
  Refuse hidden/secrets/non-graph paths, read-only files and more than 20 backups.
- Preserve drafts on errors, prompt on navigation/file switching, lock position
  controls during source editing, and route Ctrl/Cmd+S to the active draft.
- No new-file creation, asset upload, source round-trip normalization, blanket
  reload of other scenes or automatic retries. Not deployed to live HA.

## 0.18.0 — Editor draft previews and usability

- Add isolated first-frame draft PNG previews without saving, with auto-preview
  debounce, state/source/settings guards, per-scene throttling, bounded resolution
  and fresh worker caches. Normal image/camera bytes, timestamps and YAML stay intact.
- Add 50-step undo/redo (one step per drag), search, scrollable layer list,
  zoom/scroll, grid/marker toggles, one-axis centering and configurable nudge buttons.
- Add Ctrl/Cmd shortcuts and browser unsaved-edit warnings; fix dirty-baseline and
  saved-override reset behavior. Preserve precise untouched axes and rejected edits.
- Discard superseded draft responses, clear history only on load/successful save,
  and document all defaults/limits, root-only scope and preview costs.
- Expand isolated HA/DOM tests and desktop/mobile synthetic browser coverage.
  No live HA deployment or production HA browser smoke test performed.

## 0.17.0 — Non-destructive visual root layout editor

- Add opt-in admin-only sidebar scene preview, root-anchor mouse/touch dragging,
  snapping, keyboard and numeric percentage controls, explicit Save and YAML resets.
- Store scene-file-bound layout overrides in config-entry options, never rewriting
  source YAML, includes, comments, templates or artwork. Preserve other options,
  untouched-axis subpixel rounding and native Configure access. Groups move as roots.
- Enforce server-side admin, source/settings CAS, current source/state render and
  native preview checks. Block new hidden-root edits, dynamic positions and child/
  unknown IDs. Preserve unsaved edits on rejection; no blind retries or auto-save.
- Keep saved positions when hiding the sidebar; Reset all → Save restores YAML.
  Redact private override mappings from diagnostics, exposing only a count.
- Add 24 backend tests, 9 UI tests and desktop/mobile Chromium smoke coverage,
  including real touch gestures against synthetic fixtures; wire frontend CI.
- Document enablement, persistence/backups and root-position-only first-version
  limits. No live HA deployment or native production-browser smoke test performed.

## 0.16.0 — SVG element styling and animation

- Add svg_elements on source SVGs: target IDs with rotation, translation, scale,
  opacity, fill/stroke color and dash-offset overrides or sampled animation tracks.
- Preserve source transforms and SVG inheritance/order with typed outer wrappers;
  support explicit parent-user-unit pivots, linear/ease-in-out and ping-pong.
- Support static templated overrides without a timeline and dynamic endpoints on
  the existing root timeline. Keep SVG safe-subset validation, unique target checks,
  32-target limit, post-wrapper XML budgets and bounded hashed pose/cache keys.
- Bound generated samples to 64 MP per layer and existing combined source/work/
  output/cache budgets. Reuse normal image/camera output and force/reload/recovery;
  generated poses do not count as picture-sequence inputs. No CSS/SMIL or morphing.
- Add 27 regression cases, a real HA state/reload test, full option tables and a
  self-contained spinning/color-changing fan SVG example. Not deployed to HA.

## 0.15.0 — Animated GIF/WebP/APNG imports

- Add explicit animated_source layers with confined, templatable local paths.
  Preserve ordinary static source and separate picture-sequence behavior.
- Decode full displayed RGBA frames using embedded holds and container disposal /
  blend operations; exclude APNG posters, normalize missing/zero holds to 100 ms.
- Reuse existing root timeline, sequence loop/once/ping-pong/reverse/hold overrides
  and strict frame-skipping guard, plus transforms, groups, components/includes,
  separate image/camera sizes, animated WebP output and live JPEG frames.
- Bound imports to 2–120 playable frames / 64 MP per container, retain scene
  bytes/pixel/work/expanded-reference limits, metadata invalidation, bounded asset
  caches and force/reload/last-good semantics. No animated GIF/APNG export.
- Add 20 regression tests, an animated-import guide, full reference-table updates
  and a self-contained synthetic WebP example. No live HA deployment/browser test.

## 0.14.0 — Reuse static animation backdrops

- Reuse unchanged static root-layer prefixes across state-driven clip rebuilds,
  preserving exact alpha, filters, blend order, static groups and foreground layers.
- Lazily key backdrops by validated working canvas/background, ordered effective
  geometry and recursive content/source/font dependencies; suffix-only or timeline
  changes can keep the backdrop. Retain all source, geometry and budget checks.
- Store one immutable backdrop in the existing 16 MiB reuse LRU, capped at 8 MiB
  and half that budget. No increase to the 48 MiB accounted total; oversized or
  evicted backdrops rebuild normally. Force/reload still rebuilds, and failed
  builds keep the last-good clip. No new scene or Configure options.
- Add prefix hit/miss counters plus prefix_builds, prefix_pixels and
  prefix_reused_pixels diagnostics; document memory limits and interpretation.
- Add 33 regression cases, including cold-render equivalence across blends,
  nested content, metadata/order/geometry invalidation, memory pressure, working
  resolution, failure/force and real HA state/reload behavior. Add a deterministic
  benchmark comparing every changed clip's encoded frames, not timing assertions.

## 0.13.0 — Opt-in output-resolution rendering

- Add an experimental Configure checkbox (off by default) to compose on a reduced
  shared working canvas when every selected output is smaller than the scene.
  Native/larger outputs keep native composition; final output sizes remain exact.
- Keep YAML positions, percentage/pixel widths, animation endpoints, text/icons,
  primitives and nested groups in scene units; project a private worker copy.
  Rounding, antialiasing, font hinting and tiny geometry can differ from native
  composition followed by resizing. The default native composition path stays unchanged.
- Apply composition/animation work and dirty/frame caches to working pixels while
  retaining declared canvas/style, raw source, output and encoded-cache limits.
- Expose declared/working dimensions, per-axis scales and grid-selection reasons
  in render_metrics. Document all UI/metric fields, fallback rules and trade-offs.
- Detect WebP delta encoding that loses the transparency flag around cropped opaque
  pictures and retry with full keyframes; retain delta compression normally.
- Add 30 regression cases, a real HA options-flow test and a deterministic
  reduced-resolution benchmark (no pixel-equality or timing guarantee).

## 0.12.0 — Conservative dirty-region rendering

- Recompose changed native-canvas regions from the background upward, clearing
  old/new footprints and preserving layer order, alpha, clipping and all blends.
- Support static state changes and animation samples; compare stable root IDs,
  ordered signatures and clipped geometry. Add/remove layers without stale pixels;
  conservatively rebuild for reordered common layers and large/canvas changes.
- Use tight transformed-alpha bounds for eligible leaf layers and conservative
  group/large-variant footprints; preserve hidden RGB after fractional-alpha
  quantization. Bound alpha metadata to 64 entries; avoid
  creating large transient transforms twice merely to find their coverage.
- Borrow immutable native baselines from the existing reuse LRU, retaining at most
  one dedicated anchor when needed; no increase to the 48 MiB accounted cache caps.
- Fall back for missing/evicted/oversized baselines and root hue/saturation filters
  where cropped matrix kernels could change reference rounding. Child-group
  filters continue rendering in their full local coordinate space.
- Add actual full/partial frame/area counts and fallback reasons to render_metrics;
  keep full output encoding, validation, force semantics and last-good recovery.
- Add cold-render equivalence, randomized edits, transparency/all-blend, animation,
  visibility, bounds-pressure/failure/force/HA tests and a deterministic benchmark.

## 0.11.0 — Animation-frame and encoded-output reuse

- Plan animation reuse from validated sampled geometry, ordered content and selected
  picture dependencies, not frame indices or raw track/template metadata.
- Add bounded native-sample, small animated-layer variant and group bitmap reuse;
  keep image/camera transient rasters shared even when persistent frames do not fit.
- Reuse JPEG/static output bytes by semantic keys with exact final-pixel hashing
  as fallback. Reuse whole WebP containers when normalized sampled/pixel timelines,
  holds, loop flags, output size and encoder settings match; never splice WebP chunks.
- Keep a separate 16 MiB/128-entry reuse LRU, limited native-frame admission and
  at most 512 metadata aliases to the current last-good payloads. Drop temporary
  aliases on success/failure and allocate a root canvas only for actual composition.
- Extend render_metrics with reuse timing and frame/group/encoded/clip counters.
  Preserve all source, pixel, animation-work and encoded-cache safety limits on hits.
- Force builds bypass previous payloads and clear both LRUs. Add cold-output,
  partial-update, timing/FPS/loop, file/style, eviction, failure and real HA tests,
  plus a synthetic camera benchmark that changes a picture on every update.

## 0.10.0 — Bounded rendering caches and performance metrics

- Reuse decoded local raster/SVG assets, generated text/icons/shapes, text fonts,
  static isolated group contents and static resize/rotation variants across builds.
- Bound retained cache accounting to 32 MiB and 256 entries per scene, with at most
  16 text fonts; evict LRU entries, skip oversized values and preserve borrowers.
- Keep file/path checks and logical scene budgets active on reuse; invalidate
  dependent groups for file/font/content/style/order/geometry changes. Force builds
  clear caches; reload creates fresh renderer state. Do not retain animated
  transform variants or stale transformed dynamic groups across timelines.
- Add pixel-exact normal-blending shortcuts for opaque sources/destinations while
  preserving general alpha/filter/special-blend behavior and last-good frames.
- Avoid unused group raster allocations and oversized retained frame-key strings;
  include output/encoding settings in complete-output invalidation.
- Expose per-stage seconds, cache hits/misses/evictions/occupancy and bytes actually
  read via `render_metrics` on image/camera entities and sanitized diagnostics.
- Add a deterministic synthetic reference/optimized benchmark and correctness,
  invalidation, cache-pressure, animation, metrics and HA state-update regressions.

## 0.9.0 — Reusable component libraries

- Add named scene `templates` with required/default parameters and optional
  descriptions. Instantiate through `template`/`parameters` on a layer.
- Add typed local `!param` substitution for scalars, mappings, lists and optional
  child slots; expose parameter values to ordinary HA Jinja with inherited scopes.
- Support all concrete content types, nested components, namespaced child IDs,
  safe mapping overrides and additive instance conditions without hidden wrappers.
- Combine libraries across direct/list/directory includes and full-scene merges;
  preserve first-source/local override precedence and replace definitions atomically.
- Validate fresh expanded scenes on reload; reject unknown/missing parameters,
  cycles, excessive expansion and duplicate expanded IDs without mutating definitions.
- Add option tables, a complete shared-library/multi-fragment demo and regression
  coverage for reactive HA updates and reloading changed nested definition files.

## 0.8.0 — Text, drawing, SVG and groups

- Add templated multiline text, local TTF/OTF fonts, alignment, padding, background,
  line spacing and text outlines.
- Add rectangle, rounded rectangle, circle, ellipse, line, polyline, polygon and arc
  layers, with templated geometry/colors for generic progress bars and rings.
- Rasterize local static SVGs at layer resolution with pinned `resvg-py` wheels;
  enforce a restricted XML subset, file/tree/pixel budgets and no external resources.
- Add nested isolated local-canvas groups with inherited variables, HA conditions,
  shared transforms and cached static children; discover dependencies recursively.
- Count children in summaries/budgets, preserve all original content/animation paths,
  and add a complete grouped progress/SVG demo and exhaustive option tables.

### Configuration reference improvements

- Add a schema-audited complete option reference with tables for setup/Configure,
  canvas/layers/layout/icons, timeline/tracks/sequences, templates/includes, output
  formats, actions, read-only attributes/diagnostics and every resource budget.
- Clarify defaults, units, scope, conditional settings and UI/YAML boundaries;
  add a complete multi-content example and reference links from all guides.

## 0.7.2 — Clear stale errors after recovery

- Stop displaying HA's historical last exception after a successful scene update;
  clear image/camera `render_error` and diagnostic `error_type` on recovery.
- Publish changed errors from consecutive failed refreshes, while avoiding duplicate
  notifications for identical failures. Keep last-good pictures and active failures.
- Cover real Reload scene button recovery, reload service recovery, differing repeat
  failures and recovery that returns the identical cached frame.
- Clarify that reloading does not remove historical HA logs or reload Python code.

## 0.7.1 — Standard 24/30 FPS animation

- Raise the animation rate ceiling from 20 to 30 FPS, including standard 24 FPS.
- Keep the 120-frame, cumulative pixel/work and encoded-cache limits unchanged.
- Verify 24/30 FPS camera-frame counts, animated WebP duration and budget failures.

## 0.7.0 — Picture sequences and animation polish

- Add `frames` layers: ordered static PNG/JPEG/WebP pictures with preserved alpha,
  independent conditions/layout and optional simultaneous transform tracks.
- Add loop/once/ping-pong, reverse and per-picture millisecond holds; guard skipped
  source positions unless explicitly permitted. Validate holds, dimensions and
  timeline sampling, with layer/picture context on source errors.
- Track templated paths and all source files for state/file-change invalidation;
  deduplicate stat/decode and enforce actual byte/pixel budgets before decode.
- Release unneeded source/prefix rasters before encoding; retain last-good clips
  on missing/corrupt/mismatched pictures. Static helpers remain compatible.
- Always expose WebP quality/lossless and JPEG camera matte controls, even for PNG;
  improve setup summaries and inferred-resolution validation.
- Expose actual output dimensions, encoded size and sequence counts; add accurate
  total cached bytes to privacy-safe diagnostics.
- Add a ready-to-copy four-PNG demo, animated preview, detailed guide and five
  focused sequence/configuration regression tests. No live HA/browser deployment.

## 0.6.0 — Cached animation loops

- Add scene duration/FPS/loop timelines and layer rotation, opacity, movement,
  width, hue and saturation tracks with linear/ease-in-out easing and ping-pong.
- Resolve templated endpoints once per state snapshot with automatic tracking;
  preserve conditions, includes, alpha, blend modes and draw order.
- Decode assets once per clip, cache static prefixes, and reuse complete clips
  across refreshes/viewers. Existing static scenes keep their selected format.
- Serve animated WebP image output and paced JPEG camera loops; camera snapshots
  remain static. Update MIME types when conditions enable/disable animation.
- Enforce frame-count, cumulative pixel/work and encoded-cache budgets; preserve
  last-good clips on failure and stop live playback on availability/unload.
- Add animation metadata, a runnable icon demo/preview and focused renderer/HA/
  stream regressions. Document limits and lack of live HA/browser verification.

## 0.5.0 — Output resolution, timing and availability

- Expose last successful executor `render_time` in seconds on image/camera entities;
  cached refreshes retain the frame's original duration.
- Add independent Image/Camera width and height controls, defaulting to native size;
  one zero axis infers aspect ratio, two explicit axes force exact dimensions.
- Compose once, resize/encode each distinct output size once, cache both variants,
  and use the camera variant for snapshots and live multipart delivery.
- Add an optional availability template with syntax validation, automatic entity
  watching, paused rendering while false, error logging and recovery. Blank keeps
  previous behavior. Unavailability never serves the retained last-good frame.
- Preserve resolution bounds and omit availability templates from diagnostics.
- Document timing scope, resizing/aspect rules and availability semantics.

## 0.4.0 — Image and camera together

- Replace the single-output dropdown with native Image/Camera checkboxes in setup,
  reconfigure and options; require at least one selection.
- Enable both entities for one scene, sharing cached bytes, timestamps and encoding
  settings without duplicate rendering.
- Preserve legacy image/camera selections and unrelated settings on upgrade/save.
- Disable deselected registry entries instead of deleting their IDs/customizations;
  restore integration-disabled entries on reselection, respecting user disables.
- Exclude both output entities from state watching to prevent render feedback loops.
- Restructure documentation into a quick start, scene guides, schema reference and
  troubleshooting; remove obsolete single-output/switching instructions.
- Extend focused lifecycle coverage for dual output, empty selections and upgrades.

## 0.3.3 — Compose full scene fragments

- Fix root include merges silently keeping only the first scene's layers.
- Concatenate included scene layer lists in order, so base + icons both render.
- Merge variable namespaces/palettes and union watched entities across fragments.
- Keep local canvas/version overrides; explicit local layers replace defaults.
- Preserve normal shallow nested/style YAML merges and duplicate-ID checks.
- Add a real-render regression using the reported base-plus-icons configuration.

## 0.3.2 — Included mapping merges and include lists

- Fix the reported `<<: !include res/floorplan-base.yaml` parser error.
- Support block/flow merge lists containing multiple single includes.
- Preserve standard shallow YAML precedence and explicit local overrides.
- Concatenate explicit lists of single-layer/multi-layer includes at `layers`.
- Retain path/resource safeguards and reject invalid/cyclic merge/list values.

## 0.3.1 — YAML includes

- Support nested `!include` and HA-style include_dir list/named/merge variants.
- Resolve include paths relative to their containing file, confined to /config.
- Bound recursion, documents, bytes and directory scans; reject cycles and escapes.
- Preserve safe YAML parsing and full scene validation after expansion.
- Add working include examples and focused parser/setup/reload regressions.

## 0.3.0 — Offline icon badges

- Add `icon: mdi:...` layers backed by 7,447 bundled Material Design Icons.
- Add templated glyph color, size, padding, rotation, background shape/color,
  rounded corners, borders and independent glyph/background opacity.
- Reuse layer opacity, hue, saturation, blends, conditions and positioning.
- Icon badges default to intrinsic size; existing image layout defaults stay intact.
- Watch icon/style template entities for immediate state-driven rendering.
- Include offline font/codepoint assets, pinned archive integrity and licenses.

## 0.2.1 — Prompt state-driven updates

- Automatically track native-condition and Jinja entity/domain dependencies,
  including indirect references and attribute changes. watch_entities now adds
  explicit dependencies. Unrelated states no longer request renders.
- Render immediately on the first relevant event; retain/drain changes arriving
  during composition and never publish an already-superseded snapshot.
- Allow 0 ms burst cooldown and start listening before the first render.
- Version output picture URLs; provide an event-driven live multipart camera feed
  with browser-buffer flushing and unload cleanup. Document camera_view: live
  to avoid HA auto-thumbnail polling latency.
- Focused regressions for dependency changes, in-flight updates and live frames.

## 0.2.0 — Configuration and output options

- Scene-file/schema/condition/Jinja validation with actionable setup errors and
  a canvas/layer summary before confirmation.
- Reconfigure name/path without recreating the scene; editable rendering options.
- Select image or still-camera output, PNG/JPEG/WebP format and encoding settings.
- PNG compression 0–9, JPEG quality/background, lossless/lossy WebP.
- Adjustable state debounce and periodic refresh; automatic apply/reload.
- Scene device with Render now / Reload scene buttons and safe diagnostics.
- Bundled light/dark/high-DPI icons served locally by HA 2026.3+.
- Existing scenes retain their default image/PNG behavior.

## 0.1.0 — Functional rendering

- Safe local scene loading, strict schema and confined paths.
- PNG/JPEG/WebP composition preserving RGBA, opacity, CSS hue/saturation,
  normal/lighten/screen/multiply/add blends, sizing and positioning.
- Native HA conditions and Jinja variables with dynamic state updates.
- Debounced executor rendering, input/file metadata cache, periodic time refresh.
- Reload/render actions, last-good-frame recovery and render_error reporting.
- Focused pixel-math and end-to-end HA lifecycle checks.

## 0.0.1 — Skeleton

- HACS repository layout, manifest, config flow, image entity, lifecycle hooks.
- Draft YAML/Jinja scene contract and translated floorplan example.
- Renderer boundary, tests, linting, HACS and hassfest CI.
- No scene loading, composition, template evaluation, or live updates yet.
