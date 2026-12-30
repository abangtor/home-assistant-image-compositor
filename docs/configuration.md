# Complete configuration reference

This reference describes **all integration-owned configuration fields in 0.58.1**.
Defaults and limits are checked against the implementation, not inferred from
Lovelace syntax. `/config` means your HA configuration directory (the actual path
can differ on Container installs); paths are on the HA server, not your browser.
MP means **1,000,000 pixels**; MiB means **1,048,576 bytes**.

## Contents

- [Where settings belong](#where-settings-belong)
- [Setup and reconfiguration](#setup-and-reconfiguration)
- [Output, resolution, timing and availability](#output-resolution-timing-and-availability)
- [Visual editor](#visual-editor)
- [Encoding controls](#encoding-controls)
- [Scene root and canvas](#scene-root-and-canvas)
- [Reusable component templates](#reusable-component-templates)
- [Layers](#layers)
- [Layer layout](#layer-layout)
- [Icon style](#icon-style)
- [Text layers](#text-layers)
- [Basic drawing](#basic-drawing)
- [SVG sources](#svg-sources)
- [SVG element controls](#svg-element-controls)
- [Groups](#groups)
- [Animation timeline](#animation-timeline)
- [Animation tracks](#animation-tracks)
- [Picture sequence settings](#picture-sequence-settings)
- [Variables, conditions and template scope](#variables-conditions-and-template-scope)
- [Includes and merge rules](#includes-and-merge-rules)
- [Output format rules](#output-format-rules)
- [Buttons and actions](#buttons-and-actions)
- [Read-only entity attributes](#read-only-entity-attributes)
- [Render performance metrics](#render-performance-metrics)
- [Diagnostics](#diagnostics)
- [Resource limits](#resource-limits)
- [Unsupported and commonly confused fields](#unsupported-and-commonly-confused-fields)
- [Complete scene example](#complete-scene-example)

## Where settings belong

| Location | What belongs here | How changes apply |
| --- | --- | --- |
| Add integration / entry **⋮ → Reconfigure** | Scene name, YAML file, output checkboxes. | Validate and confirm the scene; reconfiguration reloads the entry. |
| Entry **Configure** | Output checkboxes, output resolutions, timing, availability, encoding. | Finish both screens; saved options reload the entry automatically. |
| Scene YAML under `/config/` | Canvas, variables, conditions, layers, icon styling, timeline, tracks and sequences. | **Reload scene** button or `image_compositor.reload`. |
| Source PNG/JPEG/WebP/SVG and font files | Artwork and picture-sequence inputs. | Periodic refresh, relevant state refresh, or **Render now**. No YAML reload is needed if paths are unchanged. |
| Dashboard card | Entity reference, `camera_view`, visibility, tap/navigation overlays. | Save the dashboard. These are **not** scene fields. |
| Integration Python code | Updates installed through Marketplace (HACS on older HA)/manual installation. | Restart HA. Reload scene rereads YAML, not Python code. |

**Do not put UI settings such as `entity_types`, `quality`, `image_width` or
other output settings in scene YAML.** Unknown scene fields are rejected.
The integration is UI-configured: do not add an `image_compositor:` stanza to
`configuration.yaml`. The keys shown in the UI tables are storage/diagnostic
names for reference, not instructions to edit HA's internal config-entry storage.

In the YAML tables, `layers[]` means “each item in the layers list”; it is not a
literal key. **Required** means no default is supplied. A missing parent mapping
is allowed only when the parent row says it is optional.

## Setup and reconfiguration

| Option / UI label | Type | Default | Behavior and restrictions |
| --- | --- | --- | --- |
| `name` — Scene name | Text | `Floorplan` | Nonblank after trimming. Names the logical scene device and new output entities. Renaming an existing scene preserves registered entity IDs. |
| `scene_file` — Scene YAML file | Text path | `image_compositor/floorplan.yaml` | Relative to HA's config directory, e.g. `/config/image_compositor/floorplan.yaml`. Existing-file mode requires it to exist and end in `.yaml`/`.yml`; no absolute paths, `..`, URLs, backslashes or NULs. The same normalized scene-file path cannot be configured twice. Not templated. |
| `create_blank_scene` — Create a new blank scene file | Checkbox; setup only, not stored | `false` | New helpers only. Defers creation to a separate final confirmation. New targets restricted to `image_compositor/<stem>.yaml`/`.yml`, ASCII alphanumeric first character then letters/digits/underscore/hyphen, stem 1–64 chars. No hidden/secrets names or subfolders. Existing targets and symlink directory/targets refused. No overwrite. |
| Blank canvas `width` / `height` | Number selectors, whole pixels | `1600` / `900` | Each 1–4096; ≤16 megapixels. Used for generated scene canvas, not output resizing. Invalid/fractional/non-finite dimensions fail without writing. |
| Blank canvas `background` | Hex text | `#00000000` | Exactly 6 or 8 hex digits prefixed `#`. Transparent by default. Static, not Jinja. |
| Blank canvas `enable_visual_editor` | Checkbox | `true` in new blank wizard | Stored as the normal editor helper option. Untick to leave it disabled; enable later through Configure. |
| `entity_types` — Output entities | Checkbox list | `[image]` | Select `image`, `camera`, or both; at least one is required. Both outputs share composition/clip caching, but have independent resolutions. Also editable in Configure. |
| `entity_type` — legacy setting | Single text value | Legacy fallback: `image` | **No new UI field.** Older entries used `image` or `camera`. It is read only when `entity_types` is absent, and removed when the selection is next saved. Do not add it to scene YAML. |

Existing-file setup checks YAML, native condition configuration, Jinja syntax, timeline and
sequence structure before confirmation. Source files, generated icon values and
current template results are checked when rendering. The summary shows the
canvas, layer count, declared timeline and number of input sequence pictures;
conditions can mean fewer layers are active at runtime. Blank setup instead confirms
a generated empty scene and creates its source only when submitted. No files or
directories are created on cancellation before that final submission. New files
are owner-only (`0600`); source directory must be real, not a symlink. Failed setup
after creation may leave the file: reuse it through existing-file mode, never an
automatic overwrite. Existing-file reconfiguration never creates files.

Deselecting an existing output disables its registry entry instead of deleting
IDs, names or customizations. Selecting it again clears integration-owned disables.
An entity **manually disabled by you** stays disabled until you enable it on its
entity page. Buttons remain on the scene device regardless of the selected output.

## Output, resolution, timing and availability

Set these in **Configure → Output and rendering settings**.

| Option / UI label | Type and units | Default | Behavior and restrictions |
| --- | --- | --- | --- |
| `entity_types` — Output entities | List of checkbox values | `[image]` for new entries | `image`, `camera`, or both. At least one; existing entries retain their selection. See setup notes above. |
| `output_format` — Image format | Enum | `png` | `png`, `jpeg`, `webp` for **static** output. Animation can override it; see the [format matrix](#output-format-rules). |
| `image_width` — Image width | Whole pixels | `0` | `0–4096`. Width of the cached image-entity output, not the scene coordinate space. See zero-axis rules below. |
| `image_height` — Image height | Whole pixels | `0` | `0–4096`; independent of camera size. Resolved size must fit 16 MP and 4096 per side. |
| `camera_width` — Camera width | Whole pixels | `0` | `0–4096`. Applies to cached camera snapshots **and** animation stream frames. |
| `camera_height` — Camera height | Whole pixels | `0` | `0–4096`; independent of image size. Resolved size must fit 16 MP and 4096 per side. |
| `render_at_output_resolution` — Render at output resolution (experimental) | Boolean checkbox | `false` | When all selected outputs are smaller, compose on one reduced grid large enough for every output; preserve scene-unit YAML coordinates. Any native/larger output keeps native composition. Can change antialiasing, text and thin strokes; see [working-resolution rules](performance.md#optional-output-resolution-rendering). UI only, not a YAML field. |
| `enable_visual_editor` — Enable visual layout editor (admin sidebar) | Boolean | `false` | Lists this loaded scene in the admin-only sidebar editor. Root positions save separately from YAML. Disabling the UI does not remove stored positions; Reset all → Save first to return to YAML. Requires HA frontend and an available output preview. |
| `debounce_ms` — Burst coalescing delay | Number, milliseconds; UI step 50 | `250` | `0–5000`. The first relevant state change renders immediately. This cooldown batches follow-up bursts; changes arriving during rendering are drained afterwards. `0` removes the cooldown. It is **not** animation FPS or a delay before every update. |
| `refresh_interval` — Periodic refresh interval | Number, seconds; UI step 1 | `60` | `5–3600`. Rechecks time-based templates/conditions and source files. Does not reread YAML. There is no `0`/disabled-periodic setting. |
| `debug_show_all` — Debug: show layers regardless of conditions | Boolean checkbox | `false` | Bypass layer conditions recursively when this checkbox **or** YAML `debug_show_all` is true. Availability, clipping, opacity and validation are unchanged. Turn both off after debugging. |
| `availability_template` — Availability template | Optional HA template text | Blank | Non-empty UI text overrides the scene-root `availability_template`; blank uses YAML if present, otherwise adds no gate. HA boolean conversion decides availability: false **or a runtime error** makes both outputs unavailable, stops serving bytes and pauses composition/encoding. Last-good data stays cached. Uses HA globals, **not** scene/layer variables. Referenced entities remain watched while unavailable. |

### Zero-axis and coordinate rules

| Width / height setting | Result |
| --- | --- |
| `0` / `0` | Use the scene canvas size. |
| Positive / `0` | Infer height from the canvas aspect ratio. |
| `0` / positive | Infer width from the canvas aspect ratio. |
| Both positive | Force exactly that size; a different aspect ratio **stretches** the completed scene. |

Inferred dimensions must also fit 4096 per side / 16 MP. Output dimensions do not
change `canvas`, layer positions, icon sizes or track coordinates. Upscaling is
allowed but adds no detail. Some HA thumbnail/card paths may resize previews
again; the entity's `output_width`/`output_height` describe **cached** dimensions.

Example settings for a 1920×1080 canvas: image `0`/`0`, camera `960`/`0` gives
1920×1080 image output and 960×540 camera output. For animation, smaller output
sizes do **not** bypass the separate native-canvas frame budget with the default
rendering mode. If **all** selected outputs are smaller, opt into **Render at output
resolution (experimental)** to apply composition/animation-work budgets to the
reduced grid instead. A native image output still prevents that reduction.

Availability can be defined at the **scene YAML root** (also via `!include`):

```yaml
availability_template: >-
  {{ is_state('input_boolean.floorplan_enabled', 'on')
     and has_value('sensor.floorplan_data') }}
```

A non-empty **UI availability field overrides YAML**. Clear the UI field to use
the YAML gate. Blank/missing YAML and a blank UI field mean no availability gate.
After changing YAML, use **Reload scene** or `image_compositor.reload`. YAML
syntax is validated even when a UI override is set. Availability uses HA globals,
not scene/layer variables, and referenced entities stay watched while paused.
Editor draft previews remain available to repair a gated scene. Scene downloads
preserve the YAML gate; UI-only settings are not included.

### Availability lists and composition (0.60.0+)

By default, a list means **all templates must be true** (AND). Set
`availability_mode: or` (0.61.0+) to require **at least one true template** instead.
Runtime errors count as false entries and are still reported: they block AND, but
do not veto another true entry in OR. Use `not` in a template for a blocking
condition. These are template strings,
not native HA condition dictionaries. All entries are evaluated to retain every
entity dependency, even after an earlier false result or error.

```yaml
availability_template:
  - "{{ is_state('input_boolean.floorplan_enabled', 'on') }}"
  - "{{ has_value('sensor.floorplan_data') }}"
  - "{{ not is_state('input_boolean.maintenance', 'on') }}"
```

OR example:

```yaml
availability_mode: or  # "and" is the default
availability_template:
  - "{{ is_state('input_boolean.manual_enable', 'on') }}"
  - "{{ is_state('binary_sensor.someone_home', 'on') }}"
```

The mode applies to the **entire combined list**, not separately to each included
fragment. It uses normal YAML merge precedence: a local mode overrides an included
mode. Only lowercase `and` and `or` are accepted. Missing templates, empty lists
and all-blank lists remain unrestricted in either mode. A single template behaves
the same in either mode. Scene downloads preserve an explicitly configured mode.

Reuse a list with `availability_template: !include availability.yaml`, or combine
sorted list files with `availability_template: !include_dir_merge_list availability`.
List entries may themselves be included lists; they are flattened in order.

Scene-root merge example, with a shared `common.yaml` fragment:

```yaml
# common.yaml
availability_template:
  - "{{ has_value('sensor.floorplan_data') }}"
```

```yaml
# scene.yaml
<<: !include common.yaml
version: 1
canvas: {width: 800, height: 600}
availability_template:
  - "{{ not is_state('input_boolean.maintenance', 'on') }}"
layers: []
```

When **any availability merge value is a list**, merge-source conditions are
concatenated in source order, followed by local conditions. Scalar contributions
become single entries. Availability-only fragments can compose recursively.
Scalar-only merges retain normal YAML precedence for compatibility. An empty
local list does **not** clear inherited conditions: it adds none. Empty lists and
blank entries add no gate; a non-empty UI template overrides the entire YAML list.
Syntax validation still checks every YAML entry, including overridden entries.
Limits: 128 templates, 16 nested list levels and 4096 visited list nodes. Exports
preserve the flattened list without evaluating its Jinja.

The equivalent **single-template** text can still be pasted into the **UI field**:

```jinja
{{ is_state('input_boolean.floorplan_enabled', 'on')
   and has_value('sensor.floorplan_data') }}
```

True/nonzero numbers and HA's true-like text values (`on`, `yes`, `enable`, etc.)
are truthy; false/zero/unknown text is not. A successful picture is still required
before either output can be available. Availability does not hide a dashboard
card: card visibility is a separate dashboard setting. Reload can read/validate
YAML while the gate is false, but Render/Reload do not bypass the render gate.

## Visual editor

The optional admin sidebar edits static-position **root anchors**, not whole YAML
files through dragging. **Edit all YAML** additionally edits every supported field
and nested child definition in existing scene/include files. Enable it in Configure. All controls, source/state
revision guards, persistence and mobile behavior are in [the editor guide](editor.md).
An isolated first-frame draft PNG updates after a short editing pause without
saving. The actual image/camera output changes only after Save and helper reload. Moving/templated/conditions-hidden roots are
read-only to dragging. Position saves never rewrite YAML; Save YAML explicitly edits
one selected source file with validation, revision guards and a backup. The right-hand
Layer properties & Jinja inspector edits existing root/child properties through separate
scene-bound helper overrides; it does not write YAML.

| Storage / UI | Values / default | Meaning |
| --- | --- | --- |
| `enable_visual_editor` | Boolean; default `false` | Configure checkbox controlling sidebar inclusion, not application of existing overrides. |
| `editor_layout` | Internal optional mapping; absent by default | Config-entry storage only, never scene YAML or a manually edited Options field. Contains `scene_file` binding and `layers` keyed by root ID. |
| `editor_layout.scene_file` | This entry's configured path | A different configured path ignores the old mapping; saving creates a new single binding. |
| `editor_layout.layers` | At most 128 ID-to-point mappings | Each point has finite numeric `left` / `top` percentages `0–100`. Other options remain unchanged. Unknown/now-dynamic IDs are not applied. |
| `editor_properties` | Internal optional mapping; absent by default | Scene-bound existing-object property overrides (roots and children), saved through the [Position & Jinja inspector](editor.md#position--jinja-inspector). Never manually edited `.storage` or scene YAML. Values are excluded from diagnostics. |
| `editor_properties.scene_file` | Configured scene path | Changing the configured path ignores old property overrides. Disabling the editor retains them. |
| `editor_properties.layers` | At most 128 objects; 256 KiB total | Unique root/child ID to optional `left`, `top`, `variables`, `fields`, `unset`. Unknown IDs have no effect. Save/restore validates and renders, removes only the target numeric override, preserves other settings. |
| `editor_properties.layers.<id>.left` / `.top` | Original YAML position unless overridden | Numbers are pixels in the parent canvas/group; percentages and HA Jinja supported. Legacy quick-position keys override matching `fields.layout` values. Position tracks still drive animated poses. |
| `editor_properties.layers.<id>.variables` | Original layer variables unless overridden | At most 64 variable names across legacy/fields variable patches; bounded nested JSON supported, normal variable evaluation rules unchanged. Legacy variables merge by name after `fields`. No sibling/global changes. Total per-object patch at most 64 KiB. |
| `editor_properties.layers.<id>.fields` | Empty partial mapping by default | Any supported layer fields except `id`, `template`, `parameters` or child-list structure. Nested maps merge; lists/scalars replace. `group` accepts width/height only. Whole patched scene is schema/runtime validated. |
| `editor_properties.layers.<id>.unset` | Empty list by default | At most 64 key-path lists, each 1–8 string keys; remove mapping fields **before** merge. Example `[["shape_style", "fill"]]`. No IDs, whole group or `group.layers` removal. Lists edited as whole field values, not indexed paths. |
| Canvas selection / transform handles | Browser interaction; no new HA/YAML option | Measured root raster bounds; topmost rectangular hit test. Static/native-grid roots only for handles, never silently replace Jinja/tracks. Proportional pixel width and clockwise rotation become property drafts; Shift 10 px / 15°, Escape/pointer cancel restores prior draft. Explicit Preview/Save; see [canvas guide](editor.md#canvas-selection-resize-and-rotation). |
| `editor_structure` | Internal scene-bound optional mapping | Saved by Edit objects, not scene YAML. Contains `scene_file` and `operations`; different scene binding is ignored. Excluded from diagnostics. |
| `editor_structure.operations` | Empty list; ≤256 operations, ≤256 KiB JSON | Sequential concrete `add`, subtree `delete`, sibling `move`, and explicit `reparent`. JSON finite values, depth ≤40 / ≤100000 visited values. Full normal scene limits apply after every operation; missing targets fail loudly, never silently skip. |
| Edit objects / Preview add | Explicit browser mode | Add concrete layer JSON; blank parent means root, otherwise existing group ID. Optional before-sibling ID. Preview, not autosave; template references/library declarations still use YAML. |
| Duplicate selected | Explicit preview action | New root ID required. Snapshot the source-expanded definition with saved properties/numeric position; remap descendant IDs. Concrete independent copy; external entity references/Jinja remain shared references. JSON-incompatible definitions require manual creation. |
| Delete / Move earlier/later | Explicit draft actions | Delete selected subtree; reorder within current siblings only. Cross-parent moves use the explicit reparent operation; tree drag/drop is available in object mode. Property/position entries for removed IDs remain separately stored/ignored. |
| Upload new asset | Explicit confirmed filesystem write | Scene-local assets only; reject targets under resolved www. Static PNG/JPEG/WebP/SVG, ≤2 MiB binary / 2,796,204 base64 characters, dimensions≤4096 each and≤4 MP; verify actual format/decode and safe SVG. Simple ASCII stem1–64 with supported extension, no overwrite; new files0600, new base assets directory0700. Existing subfolders only. Requires current source/settings and admin/editor-enabled loaded helper. One upload per scene / second; no auto retry, object insertion or draft rollback of uploaded files. |
| Browse local assets | Read-only, guided builder | Fixed roots: HA `www` → `/local/`, or resolved main-scene directory `assets/` → `assets/`. No symlink directories/files, hidden/protected/template-looking or URL-syntax paths. PNG/JPG/JPEG/WebP/SVG, nonempty regular files ≤32 MiB; renderer validates actual contents on preview. ≤512 scanned entries / ≤200 listed items, depth≤8 / relative UTF-8 path≤512 bytes; over-limit is an error. Server300ms spacing/one in flight, UI350ms spacing; no auto retries. Selection fills static source only; uploads are a separate confirmed action; no delete/raw previews. |
| Guided object builder | Text / suggested ID / empty content / cyan / 100×60 | Twelve concrete presets: text/icon/static source/group/eight shapes. Build locally, then Preview add and Save objects. Colors/content preserve Jinja; dimensions whole 1–4096 / ≤16 MP, circle square. Type-specific disabled controls, duplicate-ID check and replacement confirmation. Existing assets/scene required; uploads are separate confirmed actions, not part of building. No library/timeline creation. |
| Download scene YAML | Explicit read-only download | Expanded saved scene; saved structure → properties → eligible root positions. Jinja/conditions/animation remain live. Includes/components flattened, defaults materialized. Drafts excluded with confirmation; no files/settings written. ≤1 MiB UTF-8, depth ≤64 / 100000 visited values, finite safe YAML, schema round trip + native condition/Jinja syntax validation. Requires fresh source/settings; shares 750 ms preview/export gate. Assets/helper settings excluded; same main-scene directory and new helper without old overrides required. |
| Reparent / destination controls | Explicit structural draft action | `action: reparent`, `id`, explicit `parent` (null=root), `coordinates: local`, optional `before`. Keep raw local values/IDs, not world placement. Confirm changes to inherited variables/visibility/scaling and root-numeric override applicability; schema/preview must pass. |
| Desktop tree drag/drop | Object mode only; no saved preference | Top/bottom row quarters place before/after; group center appends inside. Internal drags only, root drop target provided. Cross-parent drops require the same confirmation; explicit controls are keyboard/mobile fallback. No automatic source save. |
| Compact journal | Explicit preview only | Generate equivalent current-source journal, retaining surviving source definitions. Original and candidate validation plus whole-scene equality; never larger operation count and must reduce JSON bytes, otherwise unchanged. No auto-save/repair/guaranteed minimal result; future source changes may behave differently after redundant dependencies are removed. Existing 256 operations/256 KiB limits unchanged. |
| Save objects / Undo draft action | Confirmation / browser draft action | Save whole journal after validation/render and revision checks. Undo restores previous successful draft edit/compaction, including saved history replaced by that draft action; ≤50 browser snapshots/1 MiB UTF-8 total. No source writes. Closing/reopening clears draft history. |
| Reset all structural edits | Explicit confirmed action | Remove entire structural option and draft, restoring source structure plus remaining property/numeric overrides. Available even with invalid scene/journal; settings revision required. Added copies disappear. No local undo of reset. |
| Common appearance controls | Current source/override values | Width (pixels/%/auto/Jinja), anchor, opacity, rotation, hue, saturation and blend mode. Only changed fields enter the override patch; normal schema/enums/runtime ranges still apply. |
| Content/style, condition, animation editors | Current expanded object values | Strict JSON with HA syntax highlighting; Jinja stays in JSON strings. Block diffs preserve untouched mapping values; deletions create explicit unsets. Root animation timeline, libraries, IDs, child creation/reorder and scene settings remain in Edit all YAML. |
| Full override patch | Stored patch; `{}` if absent | Native JSON editor for legacy keys/fields/unsets. Synchronizes quick controls; malformed drafts remain unsaved. 64 KiB/object, nesting ≤16, ≤10000 visited JSON values; finite numbers only. |
| Inspector metadata limit | 64 KiB combined/object; 512 KiB shared payload budget | Source/effective fields and saved patch are bounded; oversized/non-JSON objects become read-only with Edit all YAML fallback. Does not change render/scene limits. |
| Validate & preview properties | Explicit action | HA Jinja syntax plus current-state scene resolution and isolated bounded first-frame PNG. No saved settings or files changed. |
| Save / Restore properties | Explicit confirmed action | Render validation, source/settings/state guards, helper reload. Does not rewrite sources or create backups; Restore removes both target property/numeric overrides. |
| Left / Top controls | Percentages `0–100` | Declared canvas units, not image/camera pixel dimensions. Untouched-axis precision is preserved. |
| Drag snap control | Default `0.5%`; `0–10%` | Browser-only temporary setting; zero disables snapping. |
| Native code fields | HA `ha-code-editor`; no new HA option | YAML source uses `yaml`; positions use `jinja2`; JSON-variable field uses JSON-compatible YAML highlighting, not YAML input semantics. |
| Native editor tools | Installed HA version | HA syntax highlighting, line numbers, indentation, folding, entity/icon completion, search/replace, copy/fullscreen and native text history. Wrapping and toolbar enabled. |
| Native editor save / read-only | Existing guarded actions | Ctrl/Cmd+S confirms YAML/property Save. Pending/stale/display-budget locks preserved; per-file/layer history isolated. No automatic source normalization or schema migration. |
| Code editor fallback | Labelled plain-text field + Retry | Native component loaded through HA helpers, no CDN/resource installation. Failed/late loading retains draft and save guards. No persisted editor-library preference. |
| Saved overrides | Explicit admin view; no new HA/YAML option | Inspect position/property storage, binding and loaded-root status. Works with broken/unavailable scenes. Other drafts must be saved/discarded and YAML closed first. |
| Override ID filter / value disclosure | Empty filter; values collapsed | Browser-only, case-insensitive ID search. Read-only JSON values; no direct `.storage` editing. At most 256 displayed entries per group, 64 KiB per displayed value and 256 KiB total value text; oversized/omitted entries remain removable through group clear. |
| Remove / Clear overrides | Explicit confirmed action | Remove one position/property entry independently, or clear a selected group/all present groups. Settings revision guard; preserve every unselected value/option. Normal helper reload, no YAML writes or render requirement. No editor undo or automatic retry. |
| Find in YAML | Explicit action on selected root/child | Open split mode with file/line choices indexed from the current graph. Exact literal IDs, duplicates, enclosing instances and directly referenced shared component definitions; no guessed generated-child location. |
| Object source locations / Go to line | Loaded-source navigation; no saved option | Select a candidate and reveal its 1-based line in the native/fallback code editor, without text edits/history entries. Existing unsaved file-switch confirmation; edited same-file line targets require save/reopen to refresh locations. Bounded index: 4096 locations, 100000 visited nodes, depth 64; aliases not expanded repeatedly. |
| Edit all YAML | Explicit source mode | Preview-left/YAML-right workspace; hide tree/property sidebars, stack on narrow panels, Close restores normal panes. All scene fields and nested definitions in the main document/existing include graph. Not graphical resize/rotation or HA settings editing. Position controls locked while open. |
| Validate YAML | Read-only validation | Complete draft scene schema, conditions and Jinja syntax; no runtime asset/template guarantees. |
| Save YAML | Explicit confirmation | Raw include-graph/settings CAS, private adjacent backup, atomic single-file replacement and current-helper reload. No autosave/retry. |
| Preview YAML | Explicit action; no saved option | Render the selected unsaved main/include file against the whole graph and current Jinja/conditions. Private first-frame PNG, longest side 1024 px; no source/options/live-cache changes. Saved successful output/availability is not required. |
| Auto-preview YAML | Boolean; default `true` per panel session | Browser-only toggle; debounce `1000 ms` after edits/validation/override-mode changes. One flight per panel and shared 750 ms scene server gate. Failure retains edits/last-good image, without retrying unchanged text. |
| Apply saved overrides | Boolean; default `true` per panel session | Compare candidate with saved property and position overrides or source-only. Never changes stored overrides. Draft canvas dimensions affect only this preview. |
| YAML editor limits | `1 MiB` per file, existing `4 MiB` graph | YAML files only, no hidden paths/secrets or arbitrary file selection. `20` backups per file then refuse; backup mode `0600`. See [source editing](editor.md#edit-all-yaml-unrestricted-scene-properties). |
| Objects tree / Search | Empty filter, groups expanded | Hierarchical root/group/child selection; filtered ancestor paths remain visible. Child properties edit their own ID in parent-group units; numeric anchors remain root-only; eligible static children have local property Move/Resize/Rotate grips. Never redirect a child save to its parent. |
| Tree density | Browser default `compact` | `26 px` desktop / `34 px` touch rows; `comfortable` is `38` / `44 px`. Stored only as browser-local `image-compositor-editor-tree-view-v1.density`; no HA/YAML option or draft persistence. |
| Tree labels / status | Compact type/status icons and direct-child counts | Long names ellipsize; actual child prefix may be omitted visually. Full IDs stay in title/accessible label/selection footer and API requests. |
| Tree search / Reveal selected | Case-insensitive IDs; empty default | Highlight matches, distinguish direct matches from shown ancestor rows, Clear/Escape, reveal selected ancestor path without discarding drafts. Expansion controls disabled while search forces paths open. |
| Left tree / Right sidebar widths | Browser defaults `220 px` / `340 px` | Draggable and keyboard-resizable dividers, min `160` / `240`, max `560` each, further constrained by workspace space. No HA or YAML settings changed. |
| Tree height | Browser default `360 px` | Bottom drag/keyboard handle; min `120`, max `900`, capped by `65vh` wide / `45vh` stacked. |
| Pane keyboard / Reset | Arrow `10 px`; Shift `50 px`; Home default | Vertical divider arrows move the divider; bottom handle uses Up/Down. Reset pane sizes restores all defaults without discarding drafts. |
| Pane preferences | Optional browser-local storage | `image-compositor-editor-pane-sizes-v1`: numeric `tree`, `properties`, `height`; no scene data. At viewport/panel `≤1000 px`, stack tree/preview/properties and hide horizontal dividers. |
| Tree expand/collapse/navigation | Panel-session state | Expand all/Collapse all; arrows/Home/End focus rows; Enter/Space select with draft guards. Search temporarily exposes matches. |
| Keyboard controls | Arrow `1%`; Shift+arrow `0.1%` | Focus an editable anchor; Ctrl/Cmd+S opens Save confirmation. |
| Nudge step | Default `1%`; `0.01–100%` | Four directional buttons; clamps positions to `0–100%`. Temporary browser setting. |
| Center X / Center Y | Fixed `50%` | Center the selected anchor on one axis without changing the other. |
| Undo / Redo | Maximum `50` local steps | One drag per step; also numeric/nudge/keyboard/reset/alignment. Ctrl/Cmd+Z, Shift+Z or Y outside native form editing. Clears after load/successful save. |
| Auto preview | Boolean; default `true` | Temporary browser control. Debounce `850 ms` after editing/drag end; Preview draft requests explicitly. No changes to live output/options. |
| Draft PNG limits | Longest side `1024 px`, encoded `6 MiB` | Private first-animation-sample composition; normal asset budgets. One in-flight request per scene; minimum `750 ms` between starts. Independent `8 MiB` asset LRU, reuse cache off. |
| Grid | Boolean; default `false` | Temporary editor-only grid at `10%` intervals. Not saved into output. |
| Markers | Boolean; default `true` | Toggle anchors, selection outlines and transform grips without changing layout. |
| Pick nested objects | Boolean; default `false` per panel session | Bounding-box pick children in reverse paint order; Alt-click also works. Tree selection always supports children. No YAML/HA setting. |
| Nested canvas transforms | Stable native-grid measurements; snapshot guard for templated parents | Move writes changed local percentage axes, Resize writes immediate-parent pixel width, Rotate writes local angle. Rotated/sheared, numerically stable ancestors may be clipped; templated parent geometry uses snapshot guards; partial children have a visible move/resize/rotate toolbar; inverse parent rotation and X/Y scales applied independently. Shift: 10 local pixels / 15°. Explicit Preview/Save properties; hidden/clipped/dynamic/reduced-grid cases use inspector. Numeric Undo remains separate. |
| Zoom | `Fit` (default), `150%`, `200%`, `300%` | Scroll inside enlarged preview; Fit constrains portrait height. Browser-only view preference. |

Numeric position Save requires admin access, a current successful preview, matching settings/source
revision and explicit layouts. It does not blindly retry or alter device states.
Reset removes overrides, not YAML values; Save applies it. HA-native config-entry
storage/backups retain saved positions. Diagnostics redact IDs/path bindings and
expose only a count. Ordinary Configure and rendered output formats remain intact.

## Encoding controls

The second Configure screen always shows quality, WebP lossless and JPEG matte,
including when static PNG is selected. Only PNG compression is PNG-specific.

| Option / UI label | Type | Default | Behavior and restrictions |
| --- | --- | --- | --- |
| `png_compression` — PNG compression level | Whole-number slider | `6` | `0–9`. Static PNG only: `0` is fastest/largest; `9` spends more CPU for smaller files. Never changes pixels or alpha. |
| `quality` — Quality / WebP lossless effort | Whole-number slider | `90` | `1–100`. JPEG and lossy WebP: visual quality. Lossless WebP: compression effort, **not** image fidelity. Shared by image/camera output and animation encoders; ignored by static PNG. |
| `webp_lossless` — Lossless WebP | Boolean | `true` | Applies to static and animated WebP. `true` preserves RGB/alpha; `false` enables lossy RGB compression. No effect on PNG or JPEG. |
| `jpeg_background` — JPEG / animated camera background | Color text | `#000000` | Exactly `#RRGGBB`. Transparent pixels are flattened over this matte before JPEG encoding, including animated camera frames. Not a replacement for `canvas.background`; no effect on PNG/WebP output. |

There is one shared encoding configuration per scene, **not** separate image and
camera quality settings. JPEG cannot preserve transparency; PNG and WebP can.
See [output format rules](#output-format-rules) for when each encoder is used.

## Scene root and canvas

These fields belong in the scene YAML.

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `version` | Integer | **Required** | No | Exactly `1`; not a boolean. This is the scene schema version, **not** the integration release version. |
| `canvas` | Mapping | **Required** | No | Native composition size and background. Supply both required dimensions, including when overriding an included canvas. |
| `canvas.width` | Integer pixels | **Required** | No | `1–4096`; width × height ≤16 MP. |
| `canvas.height` | Integer pixels | **Required** | No | `1–4096`; width × height ≤16 MP. |
| `canvas.background` | Hex color | `#00000000` | No | `#RRGGBB` or `#RRGGBBAA`; the last pair is alpha. Quote `#` colors in YAML. Unlike icon colors, named colors and CSS expressions are not accepted here. |
| `variables` | Mapping | `{}` | Scalar values only | Scene-wide values, evaluated in declaration order. Literal lists/maps are allowed, but nested template strings inside them are not recursively rendered. |
| `icon_packs` | Prefix → pack mapping | Absent | No | Up to 32 local packs. Each prefix has exactly `directory` or `manifest`, a literal configuration-relative path. `mdi` is reserved. Includes merge by prefix, earlier sources win; local definitions replace that prefix. See [formats, paths and limits](icon-packs.md). |
| `debug_show_all` | Boolean | `false` | No | Debug condition bypass for all layers/groups/children. Enabled when YAML or Configure checkbox is true; normal merge precedence. Can expose hidden artwork. Does not bypass availability or other rendering rules. |
| `availability_mode` | `and` or `or` | `and` | No | Combine the entire YAML gate list: all true or any true. Normal merge precedence; no effect on an absent/empty list or the single UI override. |
| `availability_template` | String or list of strings | Absent (no gate) | Yes | HA Jinja availability gate; non-empty UI availability overrides YAML. No scene/layer variables. Entries combine using `availability_mode`; errors count as false entries and are reported. Entity dependencies are watched. |
| `watch_entities` | List of entity-ID strings | `[]` | No | **Adds** explicit state/attribute dependencies to automatic discovery; does not restrict it. No wildcards, file paths or polling configuration here. |
| `animation` | Mapping | Absent | No | Optional scene timeline. Required if any layer defines nonempty `animate` tracks or a `frames` sequence / `animated_source` import / nonempty SVG element tracks, even if its condition is currently false. A timeline alone does not create animated image output. |
| `templates` | Named mapping or list of library mappings | Absent | Parameter values can contain Jinja | Build-time component library, expanded before validation. See the tables below; not a runtime HA template string. |
| `layers` | Ordered list | **Required** | No | `0–128` total nodes including groups/children, drawn bottom to top. Empty is valid and renders only the background. IDs must be unique across the complete expanded scene, including inactive layers. |

Do not move output-specific resolution into this mapping. For example,
`canvas: {width: 1038, height: 584}` fixes the coordinate system; Configure can
then deliver a smaller camera image without changing the scene layout.

## Reusable component templates

Component definitions belong in root `templates`, outside `layers`. A layer is
either an instance (`template`/`parameters`) or an ordinary concrete content layer.
Expansion happens after includes/scene merging and before the regular scene and
HA condition/Jinja validation. See the [guide and full multi-file demo](components.md).

| Definition option | Type | Default | Meaning / restrictions |
| --- | --- | --- | --- |
| `templates` | Mapping or library-list | Absent | Each mapping is name → definition. Lists flatten library mappings in order. Maximum 128 definitions. Definitions from scene fragments combine by name. |
| `templates.<name>` | Mapping | **Required** for a named definition | Name matches `[A-Za-z_][A-Za-z0-9_.-]{0,127}`. Allowed definition keys: `parameters`, `layer`. |
| `templates.<name>.parameters` | Mapping | `{}` | Up to 64 declared inputs. Unknown instance inputs fail. Declarations preserve order for runtime variable evaluation. |
| `templates.<name>.parameters.<parameter>` | Mapping | **Required** for each declared input | Name matches `[A-Za-z_][A-Za-z0-9_]{0,63}`. `{}` or a description-only mapping means required. Allowed keys: `default`, `description`. |
| `templates.<name>.parameters.<parameter>.default` | Any safe YAML value | Absent = required | Optional default; `null`, `false`, `0`, empty lists/maps remain explicit defaults. Literal mappings/lists keep types; may use typed `!param` references. Scalar Jinja expressions evaluate as local variables at runtime. |
| `templates.<name>.parameters.<parameter>.description` | String | Absent | Documentation metadata only; does not add a Configure UI field. |
| `templates.<name>.layer` | Layer mapping | **Required** | One concrete `source`/`animated_source`/`icon`/`frames`/`text`/`shape`/`group` body. Omit `id`, `template`, `parameters` on this root. Use group children for nested component instances. All normal concrete layer/style fields apply after substitution. |
| `!param parameter` | YAML value tag | None | Insert a declared parameter value while preserving its YAML type. Supports scalars, lists/maps, booleans and null. Valid in definitions and parameter bindings; not in unrelated scene fields/mapping keys or as a YAML `<<:` source. Forward parameter references work; cycles/unknown names fail. |

| Instance option | Type | Default | Meaning / restrictions |
| --- | --- | --- | --- |
| `layers[].id` | String | **Required** | Root instance ID. Descendants receive `instance/child` names, including nested group paths; complete IDs must fit 128 characters. Repeated components do not share local IDs. |
| `layers[].template` | Literal name | None | Select a declared component. Not Jinja; cannot coexist with concrete content keys. Instances work at the root and in group children. |
| `layers[].parameters` | Mapping | `{}` | Explicit parameter bindings. Overrides defaults; must provide every input lacking a default. Maps/lists replace the corresponding default value, not deep-merge it. |
| `layers[].layout`, `animate`, `variables`, `icon_style`, `text_style`, `shape_style` | Existing mappings | Definition values | Instance mapping fields override recursively; nested lists/scalars replace. Ordinary schema restrictions remain in force. `variables` override body-local definitions. |
| `layers[].conditions` | HA condition list | `[]` added | Appended to definition conditions (implicit AND); does not remove existing guards. |
| `layers[].opacity`, `rotation`, `hue`, `saturation`, `blend_mode` | Existing scalar fields | Definition value, then normal default | Ordinary instance overrides, checked against the normal layer schema. |

Parameters enter local variable scope first in declaration order, followed by
body variables, over inherited scene/parent-group scope. Descendants inherit that
scope; siblings/other instances do not. Use `parameters` to adjust declared inputs
rather than shadowing them in `variables`, so compile-time `!param` and runtime
Jinja remain consistent. Typed insertion does **not** make static schema fields
like `group.width` templatable. Use a literal integer there, and Jinja in supported
runtime fields. Lists of optional child components can be inserted with `!param`;
normal list-include flattening and namespacing still apply.

Named definitions are **atomic** in scene-root merges: earlier included/library-
list definitions win duplicates; explicit local definitions replace that name.
Unrelated names combine. `!include_dir_merge_named` retains its normal later-file
wins behavior before library composition. Definitions/styles/parameters/bodies can
all use ordinary includes. Main-scene-relative artwork/font paths remain unchanged.

At most eight nested component expansions, also subject to the eight-level group
limit and 128 total expanded layer count. Circular references/aliases and oversized
expansion fail before rendering. Definitions/input declarations are validated at
load; concrete body/schema/Jinja checks apply when instantiated. No implicit
wrapper is added for a single-layer component. Reload scene rereads all library
includes and defaults; Render now does not reload YAML.

## Layers

Each row below is a field inside one **concrete** `layers` item. **Exactly one**
of `source`, `animated_source`, `icon`, `frames`, `text`, `shape`, or `group` must be present.
A reusable component instance uses `template` instead; see the preceding tables.

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].id` | String | **Required** | No | Unique, nonempty identifier, 1–128 characters. It is a layer identifier, not an HA entity ID. |
| `layers[].source` | Local path | None | Yes | One static PNG/JPEG/WebP or safe-subset SVG file. `/local/a.png` means `/config/www/a.png`; other relative paths start at the **main scene file's** directory. No remote URLs, absolute paths other than `/local/`, queries or fragments. Animated containers are rejected. |
| `layers[].animated_source` | Local path | None | Yes | One animated GIF/WebP/APNG, 2–120 playable frames, ≤16 MP canvas / 64 MP decoded picture areas per file. Requires root `animation`; embedded holds feed sequence playback. Same confined path rules as `source`. APNG posters are excluded. See [import timing, limits and example](animated-sources.md). |
| `layers[].icon` | `prefix:name` | None | Yes | Bundled `mdi:` or a configured local `icon_packs` prefix. SVG masks use existing icon styling. Unknown names/prefixes fail rendering. No remote lookup or browser JS execution. See [icon packs](icon-packs.md). |
| `layers[].frames` | List of 2–120 local paths | None | Individual paths | Ordered static picture sequence. Same path rules as `source`; pictures must share EXIF-oriented dimensions. The list itself is not a Jinja expression. Requires a root timeline. |
| `layers[].sequence` | Mapping | See sequence defaults | No | Valid with `frames` or `animated_source`; mode, reverse, per-picture holds and sampling guard. Imports default to embedded holds; explicit `durations` override them. |
| `layers[].svg_elements` | ID-to-controls mapping | Absent | Control values/endpoints, not IDs | Only on a `source` SVG. 1–32 targets; static transforms/paint or animated tracks. See [complete element tables](#svg-element-controls). |
| `layers[].icon_style` | Mapping | See icon defaults | Individual values | Valid **only** with `icon`; use actual style keys below, not arbitrary CSS. |
| `layers[].text` | String | None | Yes | Multiline text content; native numeric template results are converted to text. See text limits below. |
| `layers[].text_style` | Mapping | See text defaults | Selected values | Only with `text`. |
| `layers[].shape` | Enum | None | No | `rectangle`, `rounded_rectangle`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `arc`. |
| `layers[].shape_style` | Mapping | See drawing defaults | Numeric/color values | Only with `shape`. Numeric local geometry, not CSS. |
| `layers[].group` | Mapping | None | No | Local canvas and child list; see groups. |
| `layers[].variables` | Mapping | `{}` | Scalar values only | Layer-local values evaluated over scene/parent-group variables; local names shadow scene names. Propagate to group children, not siblings. Evaluated **before** that layer's conditions. |
| `layers[].conditions` | HA condition list | `[]` | HA condition rules | Implicit AND; all must pass for the layer to render. Use native HA condition syntax (`entity_id`, not Lovelace `entity`). Content/source fields resolve only after conditions pass. |
| `layers[].opacity` | Number | `1` | Yes | `0–1` for the **complete** layer. Multiplies original per-pixel alpha, including glyph/background/border on icons. `0.5`, not `50%`. |
| `layers[].rotation` | Degrees | `0` | Yes | Clockwise rotation of the **whole** layer after sizing; normalized modulo 360. Fixed footprint, so corners can clip. Use transparent padding in artwork. |
| `layers[].hue` | Degrees | `0` | Yes | CSS-compatible hue rotation, modulo 360. Rotates existing colors; it is not an absolute light hue setter. Red reference artwork matches HA HS hue conventions. Does not change alpha. |
| `layers[].saturation` | Multiplier | `1` | Yes | `0–100`; `0` is grayscale, `1` unchanged, `2` double saturation. Not a percentage string. Does not change alpha. |
| `layers[].blend_mode` | Enum | `normal` | No | `normal`, `lighten`, `screen`, `multiply`, `add`; see below. |
| `layers[].layout` | Mapping | See layout defaults | Position/width values | Position and width in the native canvas coordinate space. |
| `layers[].animate` | Mapping of tracks | Absent | Endpoints only | Overrides selected layer/layout properties over the root timeline. Works with every content type, including groups and their children. Only the seven properties below are valid. |

| `blend_mode` value | RGB blend before source-over alpha composition |
| --- | --- |
| `normal` | Use source RGB. |
| `lighten` | Channel-wise maximum of source and background. Useful for rendered light overlays. |
| `screen` | `1 - (1 - background) × (1 - source)` in normalized RGB. |
| `multiply` | Background × source. |
| `add` | Background + source, clamped at 1. |

All modes respect source alpha and layer opacity. Color filtering/blending uses
sRGB channel values, not a linear-light/HDR renderer. A missing/invalid **active**
source rejects the complete render and retains the previous good frame/clip;
it does not silently omit the bad layer. Opacity `0` still resolves and validates
content; use conditions to skip a layer entirely.

## Layer layout

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].layout.left` | Pixels or percentage string | `50%` | Yes | Horizontal anchor position; percentages use parent canvas width. Negative/out-of-canvas coordinates are allowed and clipped. |
| `layers[].layout.top` | Pixels or percentage string | `50%` | Yes | Vertical anchor position; percentages use parent canvas height. |
| `layers[].layout.width` | Pixels, percentage string or `auto` | Images/SVG/sequences/imports: `100%`; icons/text/shapes/groups: `auto` | Yes | Percentages use **parent canvas width** (the group canvas for a child), not source width. Height follows source aspect ratio. `auto` preserves native raster/badge size. Resolved width must round to ≥1 and be ≤4096; resized height ≤4096 and area ≤16 MP. |
| `layers[].layout.anchor` | Enum | `center` | No | `center`: `left`/`top` locate the layer's center. `top_left`: they locate its upper-left corner. |

Pixels are plain numbers (`120`), percentages are strings (`'25%'`). Do not use
`120px`, `vw`, `height`, CSS transforms or a `style` mapping. Output resizing
normally happens after native composition; a 50%-width layer is always 50% of the
**declared scene canvas**, even when opt-in working-resolution projection is enabled.

## Icon style

All options below are **individually templatable** and valid only on icon layers.
Sizes are native badge pixels before `layout.width` or final output resizing.
The square badge side is rounded glyph size + twice rounded padding.

| Option | Type | Default | Behavior / restrictions |
| --- | --- | --- | --- |
| `layers[].icon_style.size` | Number, pixels | `32` | Glyph box, `1–512`, rounded to a whole pixel. |
| `layers[].icon_style.padding` | Number, pixels | `8` | Transparent/background space around glyph, `0–256`, rounded to whole pixels. A size-32, padding-8 badge is 48×48. |
| `layers[].icon_style.color` | Color text | `#ffffff` | Glyph color. Pillow-supported CSS color names or hex colors; `#RRGGBB` / `#RRGGBBAA` are recommended. No HA theme `var(--...)` resolution. |
| `layers[].icon_style.opacity` | Number | `1` | `0–1`; **glyph only**, multiplied by its color alpha. Does not dim the background/border. |
| `layers[].icon_style.background` | Color text | `#20252ecc` | Badge background, including optional color alpha. Use `#00000000` for transparent color, or `shape: none` for no background/border. |
| `layers[].icon_style.background_opacity` | Number | `1` | `0–1`; multiplies background color alpha. Does not change glyph opacity or independently control the border. |
| `layers[].icon_style.shape` | Enum | `circle` | `circle`, `rectangle`, `rounded_rectangle`, `none`. `none` keeps padding but does not draw background or border. |
| `layers[].icon_style.border_color` | Color text | `#00000000` | Outline color; alpha respected. Applies when border width >0 and shape is not `none`. |
| `layers[].icon_style.border_width` | Number, pixels | `0` | `0` through half the native badge side. Rounded at the anti-alias drawing scale. |
| `layers[].icon_style.border_radius` | Number, pixels | `8` | `0–512`, clamped to half the badge side; used by `rounded_rectangle`. Not a CSS percentage. |
| `layers[].icon_style.rotation` | Degrees | `0` | Clockwise **glyph-only** rotation, modulo 360; fitted into the glyph box. Unlike whole-layer `rotation`, the background does not rotate. |

Colors are strings, not HA RGB lists. Quote hex colors in YAML. `color: '#ffcc0080'`, glyph `opacity: 0.5` and outer
layer `opacity: 0.5` multiply together; they do not override each other. Styling
fields are still validated even if a shape makes some of them visually irrelevant.

## Text layers

Set `text`, optionally `text_style`. Default layout width is `auto`. Sizes are
native scene pixels before layer/group/output scaling. See [examples](drawing.md).

| Option inside `text_style` | Type | Default | Templated? | Meaning / limits |
| --- | --- | --- | --- | --- |
| `size` | Number, pixels | `24` | Yes | Rounded integer `1–512`. |
| `color` | Color string | `#ffffff` | Yes | Named Pillow/CSS color, `#RRGGBB` or `#RRGGBBAA`; no CSS variables. |
| `font` | Local TTF/OTF path | Built-in Pillow font | Yes | Same confinement/path rules as sources; ≤8 MiB. Default font supports basic Latin. Supply your own font for other scripts/glyphs. Font file stats invalidate cached output. |
| `padding` | Number, pixels | `0` | Yes | `0–256`, around the measured text bounds. |
| `spacing` | Number, pixels | `4` | Yes | `0–256`, extra spacing between explicit lines. |
| `align` | Enum | `left` | No | `left`, `center`, `right`; relative to the longest line, not to the scene. |
| `stroke_width` | Number, pixels | `0` | Yes | `0–32`; outline thickness. |
| `stroke_color` | Color string | `#000000` | Yes | Outline color. |
| `background` | Color string | `#00000000` | Yes | Rectangular background behind the auto-sized text box, including padding. |

Maximum 4096 characters, 129 lines, 4096 pixels per axis and 16 MP after measuring.
Explicit newlines are supported; automatic wrapping/ellipsis, HTML and Markdown
are not. Font character coverage/shaping depends on the chosen font and Pillow.
Text/glyph alpha multiplies the ordinary layer/group `opacity`.

## Basic drawing

Set `shape`, optionally `shape_style`. All eight shapes share this strict schema;
only applicable fields affect each shape. Default layout width is `auto`.
Shapes use a fixed transparent local box. Out-of-box geometry clips; resizing
that box through `layout.width` also scales strokes. See the [progress demo](drawing.md).

| Option inside `shape_style` | Type | Default | Templated? | Meaning / limits |
| --- | --- | --- | --- | --- |
| `width` | Number, local pixels | `100` | Yes | `0–4096`, rounded. Box width, **not** a percentage. Zero returns a transparent layer for empty progress bars. |
| `height` | Number, local pixels | `100` | Yes | `0–4096`, rounded. Width × height ≤16 MP. Zero returns transparent. |
| `fill` | Color string | `#ffffff` | Yes | Interior of rectangles, ellipses/circles and polygons. Ignored for lines/arcs. Supports alpha. |
| `stroke` | Color string | `#00000000` | Yes | Border/line/arc color. Needs nonzero `stroke_width` to be visible. |
| `stroke_width` | Number, pixels | `0` | Yes | `0–min(width,height)`, rounded. Rectangle/ellipse borders stay inside the local box; arc bounds are inset for the stroke. |
| `radius` | Number, pixels | `12` | Yes | `0–4096`. Corner radius for `rounded_rectangle`, naturally clamped to the box. |
| `points` | List of `[x,y]` pairs | Absent | Each coordinate | `2–1024` pairs; x in `0–width`, y in `0–height`. Required for `polyline` and `polygon`; polygon needs ≥3 points. Optional for `line`, which otherwise connects the upper-left/lower-right corners. The whole list is not a template. |
| `start` | Number, degrees | `0` | Yes | Arc start: 0 at three o'clock, increasing clockwise. Use -90 for twelve o'clock. |
| `end` | Number, degrees | `360` | Yes | Arc end angle; 360-degree sweep gives a full ring. Ignored for other shapes. |

`circle` requires equal width and height; use `ellipse` for unequal dimensions.
Line/polyline joints are curved. Small shapes (≤512 per side) are supersampled
4× for smooth edges. Shapes support ordinary layer opacity, color filters, blend
modes and the existing animation tracks; geometry/style fields themselves are
state-templated, **not additional animation-track names**.

## SVG sources

SVG uses the existing `source` key, not an `svg` or `svg_style` mapping. Files must
end in `.svg` and be UTF-8 XML with the standard SVG namespace. Optional `svg_elements` controls are described below.

| Input / behavior | Requirement |
| --- | --- |
| Path | Existing local source confinement; no URLs or external files. |
| Intrinsic geometry | Positive finite `viewBox` width/height, or numeric/`px` root width and height; ≤16384 per intrinsic axis. Root viewport is normalized before rasterizing. |
| Raster size | Requested `layout.width`, or largest animated-width endpoint; `auto` uses intrinsic width. Aspect ratio preserved; ≤4096 per raster axis and ≤16 MP. |
| XML budgets | ≤2 MiB, ≤10000 elements, ≤32 nesting levels. |
| Supported graphics | `svg`, `g`, `path`, `rect`, `circle`, `ellipse`, `line`, `polyline`, `polygon`, `defs`, `linearGradient`, `radialGradient`, `stop`, `clipPath`, `title`, `desc`; presentation attributes, transforms, alpha and `url(#id)` references. |
| Rejected graphics/resources | Scripts/events, CSS/styles, filters, images, `<use>`, foreign objects, text/fonts, animation elements, external references, DTD/entities and processing instructions other than an initial XML declaration. Comments are allowed. |
| Backend | Pinned `resvg-py` wheel; system-font loading disabled, no browser/Cairo requirement. |
| Cache | Complete outputs reused for unchanged scene/source metadata; duplicate path+size rasterizes once per render. Render now forces rebuilding. |
| Animation | Ordinary tracks animate the whole rasterized layer; `svg_elements` targets IDs using typed controls. No CSS/SMIL execution or path morphing. |

Export **plain SVG with presentation attributes**. Convert SVG text to paths or
use a separate compositor text layer. See [SVG examples and restrictions](drawing.md#svg).
MDI `icon` layers continue to use the bundled font.

## SVG element controls

Set `layers[].svg_elements.<id>` on a `.svg` source layer. IDs are literal,
1–128 characters, letter/underscore then word/period/hyphen; exactly one drawable
or `g` must match. 1–32 targets per layer. Missing/duplicate/non-drawable targets
fail. Static values and track endpoints may be Jinja; parent user coordinates are
SVG units, unaffected by scene/output resizing. Original SVG transforms remain.
See [coordinate order, inheritance, safety and runnable example](svg-elements.md).

| Field inside each target | Type / bounds | Default | Templated? |
| --- | --- | --- | --- |
| `origin` | Two coordinates, each finite ±1000000 parent SVG units; no percentages | `[0, 0]` | Individual coordinates |
| `rotation` | Finite degrees ±1000000 | Extra `0` | Yes |
| `translate_x`, `translate_y` | Finite SVG units ±1000000 | Extra `0` | Yes |
| `scale_x`, `scale_y` | Finite `0–100`; negative unsupported | Extra `1` | Yes |
| `opacity` | Finite `0–1` | Keep original/inherited attribute | Yes |
| `fill`, `stroke` | Color name or hex RGB/RGBA; static `none` allowed | Keep original/inherited paint | Yes |
| `stroke_dashoffset` | Finite SVG units ±1000000 | Keep original attribute | Yes |
| `animate` | Mapping of tracks for those nine properties, excluding origin | `{}` | Endpoints only |
| `animate.<property>.from`, `.to` | Required without `keyframes`; numeric bounds above, or color strings (no `none`/URLs/currentColor) | Required | Yes |
| `animate.<property>.easing` | `linear`, `ease_in_out` or `step` | `linear` | No |
| `animate.<property>.ping_pong` | Boolean | `false` | No |

Tracks require the root timeline; static controls do not. Tracks override a static
value on the same property. Color tracks interpolate rounded sRGB/alpha bytes.
Paint modifies only the selected element's own attributes; child-specific paint
can override inherited group paint. Opacity multiplies through SVG ancestry.
Transforms compose original → extra scale/rotation around origin → translation →
ancestor transforms. Wrapper nodes count toward SVG XML/depth limits. Generated
samples fit 64 MP per SVG layer and normal 128 MP combined prepared-source budgets;
source file, frame/work/output/cache limits remain enforced. Generated poses do not
increment picture-sequence input counts. No script/CSS/SMIL execution or path morphing.

## Groups

A group is one content type with an isolated transparent local canvas.
Common layer fields apply to the completed canvas once, after compositing its
children; child blend modes only see that group's earlier children.

| Option inside `group` | Type | Default | Templated? | Meaning / limits |
| --- | --- | --- | --- | --- |
| `width` | Integer pixels | **Required** | No | Local canvas width `1–4096`; area ≤16 MP. |
| `height` | Integer pixels | **Required** | No | Local canvas height `1–4096`. |
| `layers` | Layer list | **Required** | No | Same content types/options, including includes and nested groups. Empty is valid. Drawn bottom to top. |

Children's percentage coordinates/width and animation endpoints resolve against
the **group** dimensions. Child pixels outside the group clip. Parent group layout
then places/scales it within the outer canvas. Group rotation retains a fixed
footprint, so leave padding when rotating. Default group `layout.width` is `auto`.

Up to eight group levels; **128 total nodes**, groups and children combined.
IDs must be unique across all groups after component expansion; template children
are automatically namespaced. Group variables inherit and extend the
parent scope; children may override them without affecting siblings. Conditions
on a parent hide its entire subtree. Conditions/variables are inspected recursively
for dependency discovery; hidden content templates are not evaluated. Group and
child tracks share the root animation timeline; static group contents are cached
across frames. Every local canvas, child raster and animated pass contributes to
existing source/resized/work budgets. See the [complete group example](drawing.md#groups).

## Animation timeline

Set a root `animation` mapping when using tracks or picture sequences.

| Option | Type | Default when parent present | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `animation.duration` | Number, seconds | `2` | No | `0.1–10`; full cached scene-clip duration, not per-picture hold time. |
| `animation.fps` | Integer, nominal samples/second | `12` | No | `1–30`, including 24/30 FPS. Output count is `ceil(duration × fps)` and must be `2–120`. Other pixel/work/cache limits still apply. |
| `animation.loop` | Boolean | `true` | No | Repeat the completed clip. `false`: animated WebP plays once; camera live holds the last sampled frame. Camera snapshots still use the first frame. |

Each output frame gets a rounded-millisecond hold; total holds equal rounded
clip duration. Effective `animation_fps` can differ slightly from nominal FPS.
At 30 FPS, four seconds reaches the 120-frame cap; at 24 FPS, five seconds does.
A two-second 1920×1080 clip at 24 FPS exceeds the **64 MP working-canvas** frame
budget in the default native mode, even though 48 frames is below the count cap.
Lowering only output dimensions does not fix that limit unless you also enable
**Render at output resolution (experimental)** and all selected outputs are
smaller. Output-frame, source, frame-count and encoded-cache limits still apply.

All tracks and sequences share this scene clock. Clips rebuild when relevant
state/template/file inputs change; HTTP requests and playback ticks never invoke
the renderer. Unchanged cached refreshes do not reset camera playback. Each live
viewer has its own playback clock; opening/reloading an image card can restart
its WebP playback.

## Animation tracks

Each key inside `layers[].animate` has its own track mapping:

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].animate.<property>.from` | Number or coordinate string | **Required without keyframes** | Yes | Starting value; percentages only for `left`, `top`, `width`. |
| `layers[].animate.<property>.to` | Number or coordinate string | **Required without keyframes** | Yes | Ending value; same units/constraints as the chosen property. |
| `layers[].animate.<property>.easing` | Enum | `linear` | No | `linear`, `ease_in_out` (cosine easing), or `step` (hold until next boundary). |
| `layers[].animate.<property>.ping_pong` | Boolean | `false` | No | Use one full scene duration for from → to → from. Without it, looping movement can jump back to its start. |

| Supported property | Target and units |
| --- | --- |
| `layers[].animate.rotation` | Whole-layer clockwise degrees, not glyph-only icon rotation. |
| `layers[].animate.opacity` | Whole-layer opacity; both endpoints must be `0–1`. |
| `layers[].animate.left` | Layout horizontal coordinate: pixels / canvas-width percentages. |
| `layers[].animate.top` | Layout vertical coordinate: pixels / canvas-height percentages. |
| `layers[].animate.width` | Layer width: positive pixels / canvas-width percentages (not `auto`); endpoints ≤4096 resolved pixels. Aspect/dimension limits apply too. Resizes original artwork, not a shrunken intermediate. |
| `layers[].animate.hue` | Hue rotation in degrees. Use, for example, `350 → 370` for a short forward path across zero. |
| `layers[].animate.saturation` | Saturation multiplier; endpoints `0–100`. |

A track overrides its property's static value. Other static values remain in
force. Endpoints resolve **once per state snapshot** with scene/layer variables;
there is no per-frame Jinja. Repeating transform clips omit a duplicate end frame;
one-shot transforms include the final endpoint. Picture sequences use discrete
frame-start selection instead. Multi-point keyframes are supported (0.51); per-layer timeline offsets,
`icon_style` subproperty tracks and custom easing functions are not implemented.

## Picture sequence settings

Use `frames` for **2–120 static PNG/JPEG/WebP paths** and optionally add `sequence`.
The same controls apply to `animated_source`; its default holds come from the
file rather than fitting a uniform cycle. See [import rules](animated-sources.md).
All pictures in a sequence must share width/height after EXIF orientation. Lists
are explicit, not globs; individual paths can be templated. Matching dimensions
prevent frame-to-frame jumps; pad/crop artwork to a common canvas if necessary.

| Option | Type | Default | Templated? | Meaning / restrictions |
| --- | --- | --- | --- | --- |
| `layers[].sequence.mode` | Enum | `loop` | No | `loop`, `once`, `ping_pong`. Without custom holds, one source cycle fills the scene duration. With custom holds, loop repeats the source cycle; once clamps to its final picture. Ping-pong reflects order without duplicated turning points. |
| `layers[].sequence.reverse` | Boolean | `false` | No | Reverse the initial picture order; works with every mode. Holds stay attached to original picture positions. |
| `layers[].sequence.durations` | List of numbers, milliseconds | Unset: uniform cycle (`frames`) / embedded holds (`animated_source`) | No | One `1–10000` ms value per original picture; list length must equal the explicit or imported playable-frame count. Defines a source cycle, **not** root clip duration. Timed cycles are resampled at root FPS. |
| `layers[].sequence.allow_frame_skip` | Boolean | `false` | No | By default, reject a timeline that never samples one or more source-list positions. `true` explicitly permits dropping them. All listed files are still validated/decoded and count toward source limits. |

`sequence.mode: once` does **not** disable root clip repetition. Set root
`animation.loop: false` to play only once overall. For four pictures, ping-pong
order is `1, 2, 3, 4, 3, 2` before the next cycle returns to 1. Reflected interior
pictures reuse their original holds. Root clip repetition resets the source
cycle; choose a whole number of timed source cycles for a seamless repeat.

A `frames` layer can also have normal opacity, conditions, blend/layout/color
settings and transform tracks. There is no implicit crossfade or morph between
pictures. See the [sequence guide and ready-to-copy assets](picture-sequences.md).

## Variables, conditions and template scope

| Field category | Template behavior |
| --- | --- |
| Scene/layer `variables` | Scalar template values evaluate in declaration order. Literal dictionaries/lists remain data; nested template strings are not recursively evaluated. |
| Layer `source`, `animated_source`, `icon`, each `frames` path | Render individually after layer conditions pass; automatic dependencies include the entities/attributes they read. |
| SVG target control values / track endpoints | Scalar Jinja after layer conditions; IDs and track names remain literal. Root timeline required for nonempty element tracks. |
| Layer `opacity`, `rotation`, `hue`, `saturation` | Scalar HA Jinja allowed; numeric bounds apply to the result. Booleans, NaN and infinity are rejected as numeric values. |
| Every `icon_style` value | Individually templated, including colors and shape. Result must satisfy its style rule. |
| Layout `left`, `top`, `width` | Individually templated; result is a number, percentage string, or `auto` for width. |
| Track `from` / `to` | Individually templated once per snapshot; results then interpolate numerically in the worker. |
| Layer `conditions` | Native HA condition configuration; HA's template conditions can use scene/layer variables. The list implicitly ANDs; nested `and`, `or`, `not` are supported. |
| Availability template | Separate UI setting using HA globals only. Evaluates before scene/layer variables, even while unavailable. |
| Canvas, IDs, watch list, blend mode, anchor, root timeline, sequence settings, easing/ping-pong | Not templated. Do not use Jinja to generate YAML structure or expect a second template pass. |

Layer variables evaluate **before** that layer's conditions, so conditions cannot
guard errors in those variable expressions. Use safe defaults such as `float(0)`
and `(state_attr('light.hall', 'hs_color') or [0, 0])` where appropriate. Syntax
in scalar template-capable fields is checked at setup even on inactive layers;
current values and asset files are checked when the layer becomes active.

Conditions use **backend HA syntax**, not frontend `picture-elements` syntax:

```yaml
conditions:
  - condition: state
    entity_id: light.hall
    state: 'on'
```

Use `condition: not` around a backend state condition to negate it; do not copy
Lovelace `entity:` / `state_not:` fields. HA's own [condition documentation](https://www.home-assistant.io/docs/scripts/conditions/)
is the reference for the nested native condition types/options; the compositor
passes them to HA rather than defining another condition language.

## Includes and merge rules

Expansion happens before schema/template validation. Include paths are relative
to the file containing the tag; symlinks/canonical paths must stay under `/config`.
This is different from artwork paths, which remain relative to the **main scene**.
Use relative include paths for portable scenes. Directory tags read `.yaml`/`.yml`
files recursively in sorted relative-path order, skip hidden entries and
`secrets.yaml`, and do not follow symlink directories. They parse YAML files, not PNG picture lists; skipped filenames still count toward
the directory-entry budget.

| Tag / syntax | Result and restrictions |
| --- | --- |
| `!include file.yaml` | Insert that file's YAML value; caller must expect that mapping/list/scalar. Supports nested includes. |
| `!include_dir_list folder` | A list with one value per YAML file. For `layers`, each file should hold a layer mapping; layer-list flattening is also supported. |
| `!include_dir_merge_list folder` | Concatenate YAML files that each contain a list. Non-list documents fail. |
| `!include_dir_named folder` | Mapping keyed by filename stem. Duplicate stems fail, including duplicates in different subfolders. |
| `!include_dir_merge_named folder` | Merge YAML mapping files; later sorted files win duplicate keys. Non-mapping files fail. |
| Root `<<: !include scene.yaml` / root `<<: [!include a.yaml, !include b.yaml]` | Compose full scene fragments. Included layers concatenate in declared order; included variables combine recursively (earlier values win, local keys override); watched entities union; named templates combine atomically (earlier wins, local name replaces). |
| Explicit local `layers:` alongside root `<<:` | **Replaces**, not appends to, included layers. Omit the local key to preserve root-composed layers. |
| Nested style/ordinary `<<:` | Normal shallow YAML merge semantics: explicit local keys win; earlier merge-list mappings win conflicts. Not recursive scene composition. |
| `layers: [!include lights.yaml, !include icons.yaml]` | Flatten included single-layer mappings/layer lists in order. A full scene document is not itself a layer. |
| `templates: [!include rooms.yaml, !include status.yaml]` | Combine named libraries; earlier definition wins duplicate names. Single/directory includes work too; see [component libraries](components.md#libraries-across-several-files). |
| `!param name` | Typed component parameter substitution after YAML/includes, before scene validation. Cannot serve as a YAML merge source. |
| `frames: !include frames.yaml` | Included file must be a list of path strings, not a scene or layer document. |

Anchors are local to each YAML document. Unknown tags, Python objects, `!secret`
and `!env_var` are unsupported. An explicit single include can name a readable
file skipped by directory tags, provided it remains inside `/config`; directory
filtering is not a security boundary. See [include examples](scenes.md#splitting-scenes-with-yaml-includes)
and the limits below.

## Output format rules

| Scene state | Image entity | Camera snapshot | Camera live feed |
| --- | --- | --- | --- |
| No root `animation` | Configured PNG/JPEG/WebP | Configured PNG/JPEG/WebP | Cached still frames in that format; JPEG has the broadest client compatibility. |
| Root `animation`, but no active dynamic layer | Configured static format | JPEG | JPEG still frames; does not create a running clip just because a timeline is declared. |
| Active tracks or picture sequences | Animated WebP, regardless of static format | First cached JPEG frame | Paced cached JPEG frames; repeat/hold follows root `loop`. |

Changed cached frames push immediately to live clients. Idle streams use a
15-second heartbeat without rendering; animation playback uses clip frame holds.
Neither is controlled by the periodic file/time `refresh_interval`.

Both outputs share quality/encoding settings and compose each sample once; they
can use different resolutions. Alpha survives PNG/WebP output; JPEG flattens it
over `jpeg_background`. No HLS, RTSP or WebRTC feature is advertised.

Use a native entity-bound dashboard card. Camera animation needs:

```yaml
type: picture-entity
entity: camera.your_scene
camera_view: live
show_name: false
show_state: false
```

`camera_view: auto` polls thumbnails independently (roughly 10 seconds in native
HA cards) and is not animation playback. Image entities need no `camera_view`.
Custom cards/browsers can cache or handle animated WebP differently. Backend
proxy/stream behavior is tested; live dashboard playback still needs verification
on your installation. Do not infer browser delivery from a successful render alone.

## Buttons and actions

| Control | YAML reload? | Asset render? | Target / behavior |
| --- | --- | --- | --- |
| **Reload scene** button | Yes, including includes/conditions/templates | Forced, unless availability blocks composition | One scene device. Button entity ID depends on your entry/registry name. |
| **Render now** button | Does not request YAML reload | Forced, clears persistent caches first | One scene; rereads source artwork. A previously failed/pending scene load can still be retried. |
| `image_compositor.reload` | Yes | Forced | Optional `entry_id`; omit for all loaded scene entries. |
| `image_compositor.render` | Does not request YAML reload | Forced | Same optional targeting; does not bypass availability. |

| Action field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `entry_id` | Text | Omitted | **Config-entry ID**, not `image.*`/`camera.*` entity ID. Omit for all loaded entries; use a device's button when you want an easy per-scene target. |

```yaml
action: image_compositor.reload
data: {}
```

Multi-entry actions process sequentially and stop if an entry fails; earlier
successful entries are not rolled back. A successful update clears current
`render_error` / diagnostic `error_type`, including cached recovery. A new failure
replaces the previous message and retains the last-good frame/clip. Old HA logs
or previous UI error toasts are historical records, not erased by Reload scene.

## Read-only entity attributes

These are **outputs**, not YAML options. HA also supplies its own standard entity
fields; those can vary by HA version. Extra attributes are hidden by HA while an
entity is unavailable.

| Attribute | Output | Type / units | Meaning |
| --- | --- | --- | --- |
| `render_time` | Both | Float, seconds | Last successful executor build: source checks/read/decode, composition, resize, encoding. For animation this is the **whole clip**, not one frame. Excludes HA template evaluation, queue wait and browser/network delivery. Cached refreshes preserve it. |
| `render_metrics` | Both | Mapping | Last successful build stage timings, LRU counters/occupancy and actual asset bytes read. See all nested fields below. Not a configuration option. |
| `render_error` | Both | Text or `null` | Current failed update only. Cleared on success; failures keep the last good frame, time and dimensions. Does not expose HA's historical exception as an active error. |
| `output_width` | Both | Integer, pixels | Actual cached output width after resolution settings. |
| `output_height` | Both | Integer, pixels | Actual cached output height. |
| `encoded_bytes` | Both | Integer, bytes | Size of this entity's served payload. Image animation: full WebP container. Camera animation: **snapshot JPEG**, not the entire JPEG-frame cache. |
| `animated` | Both | Boolean | Whether the published frame contains a sampled animation timeline. Can be true even if WebP combines identical samples. |
| `animation_frames` | Both | Integer | Output sample count, `1` for static. WebP's physical frame count may be smaller after identical-frame optimization. |
| `animation_duration` | Both | Seconds | Sum of rounded frame holds; `0` for static. |
| `animation_fps` | Both | Samples/second | Effective sample count / duration; `0` for static. |
| `sequence_layers` | Both | Integer | Number of **active** picture-sequence / animated-import layers in the published snapshot. |
| `sequence_frames` | Both | Integer | Sum of input references across active picture sequences/imports, including duplicate paths. Not output sample count or unique-file count. |
| `last_rendered` | Camera | ISO timestamp or `null` | Timestamp of the last successful frame/clip build. The image entity exposes its successful timestamp as its native image state instead of this custom attribute. |

Entity-picture URLs include the successful frame revision for cache invalidation.
Failure or a cached refresh does not invent a new successful-render timestamp.

## Render performance metrics

Both entities and diagnostics expose `render_metrics`. Its fields are read-only,
with no YAML/UI options. For complete field descriptions and cache behavior, see
[the performance table](performance.md#read-only-render_metrics).

| Field | Type / units | Meaning |
| --- | --- | --- |
| `scene_width`, `scene_height` | Pixels | Declared scene canvas dimensions, unchanged by output sizing. |
| `render_width`, `render_height` | Pixels | Actual shared working canvas used for composition/caches and frame-area budgets. |
| `render_scale_x`, `render_scale_y` | Ratios | Working / scene size per axis; integer grid rounding can make them slightly different. |
| `render_resolution_optimized` | Boolean | True only when this successful build used a reduced working grid. |
| `render_resolution_reason` | Text | `disabled`, `output_resolution`, `native_output_required`, `upscale_required`, or `rounding_to_native`. See the working-resolution guide. |
| `metadata_time` | Seconds | File/path/metadata checks, key and output/timeline/canvas preparation. |
| `asset_time` | Seconds | Reads, cache lookups, decode/rasterization/fonts, prepared layer sizing and group keys. |
| `composition_time` | Seconds | Prefix/clip composition, group lookup/build and transforms. |
| `resize_time` | Seconds | Final output resizing, not layer geometry. |
| `encode_time` | Seconds | Actual output/container/sample encoding; reused encodings add no encoder work. |
| `reuse_time` | Seconds | Output pixel hashing and encoded-payload key lookup; sampled native/group lookup is in composition time. |
| `cache_hits` | Mapping of integer counters | LRU hits under `asset`, `layer`, `group`, `transform`, `font`, `bounds`, including reuse within this build. |
| `cache_misses` | Mapping of integer counters | Same six categories; oversized values can miss without being retained. |
| `cache_evictions` | Integer | Budget/count-driven evictions during this build; explicit clearing excluded. |
| `cache_bytes` | Bytes | Accounted persistent unencoded caches at successful completion; not encoded payload size or process RSS. |
| `cache_entries` | Integer | Retained unencoded entries/fonts at successful completion. |
| `cache_limit_bytes` | Bytes | Fixed `33554432` (32 MiB), shared by all persistent categories per scene. |
| `cache_entry_limit` | Integer | Fixed `256`; at most 16 text font objects within it. |
| `asset_bytes_read` | Bytes | Actual source/custom-font reads; cache hits contribute zero. |
| `reuse_cache_hits` | Mapping of integers | Additional `frame`, `group_frame`, `layer_frame`, `encoded`, `clip`, `dirty_base`, `prefix` hits, including in-build and last-good payload borrowing. |
| `reuse_cache_misses` | Mapping of integers | Same categories; semantic and pixel probes are separate misses, not necessarily separate samples/encodes. |
| `reuse_cache_evictions` | Integer | Evictions from the additional reuse LRU. |
| `reuse_cache_bytes` | Bytes | Additional accounted frame/group/backdrop/encoded LRU occupancy; excludes last-good borrowed bytes and the original render LRU. |
| `reuse_cache_entries` | Integer | Additional retained LRU entries. |
| `reuse_cache_limit_bytes` | Bytes | Fixed `16777216` (16 MiB) per scene, additional to the 32 MiB render LRU. |
| `reuse_cache_entry_limit` | Integer | Fixed `128`. |
| `prefix_builds` | Integer | Actual nonempty static animation-backdrop builds; at most one per clip build. Static-only scenes and empty prefixes report zero. |
| `prefix_pixels` | Pixels | Working-canvas area drawn for those backdrop builds, not per-layer pixel operations. |
| `prefix_reused_pixels` | Pixels | Working-canvas area supplied by an actual `prefix` cache hit; excludes whole/native/encoded hits that need no backdrop. |
| `dirty_frames` | Integer | Samples actually updated by dirty region, including empty regions. |
| `dirty_empty_frames` | Integer | Dirty updates with no affected pixels; borrow the baseline. |
| `dirty_pixels` | Pixels | Sum of recomposed dirty-union areas; excludes full-canvas copies/encoding. |
| `full_frames` | Integer | Actual full working-canvas sample builds, excluding native/encoded cache hits. |
| `full_pixels` | Pixels | Sum of full working-canvas sample areas rebuilt, not per-layer work. |
| `dirty_fallbacks` | Mapping of counters | Full-render reasons: `baseline_missing`, `canvas`, `order`, `large_region`, `root_filter`, `budget`, `disabled`. |

Timings cover a successful entire build/clip, not HA template evaluation or client
latency. Whole-output hits and failures preserve the last successful metrics.
Dirty decisions are automatic, not YAML/Configure fields; see [eligibility and
falling back safely](performance.md#coverage-and-automatic-full-render-fallbacks).
Counters never include paths/IDs/text/image data. See [memory accounting, forced
builds and the benchmark](performance.md) before interpreting these values.

## Diagnostics

Download from the integration's diagnostics UI. These fields are **read-only**;
no YAML, source paths, frame bytes or availability-template text is exported.

| Field | Meaning |
| --- | --- |
| `render_metrics` | Shared last-successful build timing/cache mapping; no identifiers/paths. |
| `options` | Stored rendering options, excluding `availability_template` and private `editor_layout` / `editor_properties` data. May omit fields never explicitly saved; use the defaults above. |
| `selected_outputs` | Canonical image/camera selection, including legacy fallback handling. |
| `editor_property_override_count` | Number of objects with inspector overrides; no private values. |
| `editor_override_count` | Count of valid saved layout overrides for the bound scene, without IDs/coordinates/path. Not necessarily the number of currently visible roots. |
| `scene_available` | Availability gate result; does not itself prove that a picture exists or that the most recent render succeeded. |
| `availability_template_error` | Whether availability evaluation failed; boolean only, not the template/value/error text. |
| `render_success` | Last coordinator update succeeded. A paused availability update can succeed without building a new picture. |
| `dependency_entity_count` | Current automatically/explicitly tracked entity count. |
| `dependency_domain_count` | Number of broadly watched domains discovered from templates. |
| `dependency_all_states` | Whether broad fallback state watching is active. The compositor excludes its own outputs to prevent feedback. |
| `has_image` | Whether any successful frame is cached, including last-good data after an error. |
| `content_type` | MIME type of the primary cached payload: image first if selected, otherwise camera. |
| `encoded_bytes` | Primary payload size. Not total clip-cache memory; use `cache_bytes` below. |
| `output_content_types` | Actual MIME type per selected output, accounting for animation overrides. |
| `cache_bytes` | Total cached encoded bytes, de-duplicated by shared bytes object. Includes camera clip frames; does not double-count its first snapshot. Does **not** measure raw images, NumPy/Pillow working buffers or total process RAM. |
| `output_sizes` | Cached `(width, height)` for each output (JSON lists on export). |
| `last_image_updated` | ISO timestamp of last successful build, or `null`. |
| `error_type` | Current failure's class name, or `null` after success; not a stale historical exception. |
| `canvas` | Loaded native canvas mapping, or `null` if it never loaded. |
| `layer_count` | Number of configured layers, including inactive ones, or `null`. |
| `render_time` | Same successful-build duration as entity attribute. |
| `animated`, `animation_frames`, `animation_duration`, `animation_fps` | Same published-clip metadata as the entity attributes. |
| `sequence_layers`, `sequence_frames` | Same active input-sequence/import counts as the entity attributes. |

## Resource limits

These are implementation safety limits, **not user-adjustable configuration**.
Individual values can be valid while their combined scene exceeds a budget.
With output-resolution rendering enabled, composition, prepared generated/group
rasters and animation-layer work use projected dimensions. Declared canvas/group
limits, original numeric style bounds, raw raster file/decode budgets and final
output limits remain enforced. Source PNG/JPEG/WebP still decode at native size;
this option is not a source-decode memory reduction guarantee. Cache caps do not change.

| Resource | Limit | Applies to |
| --- | --- | --- |
| Canvas side / output side / resized layer side | 4096 pixels | Both axes; inferred output dimensions and animated widths count. |
| Canvas / output / individual native source / resized layer | 16 MP each | A native source is area-limited; it need not have sides ≤4096 if explicitly resized to a supported layer size. |
| Layer count | 128 | Complete expanded scene, including groups, children and inactive layers. |
| Component definitions / parameters | 128 / 64 per definition | Declared library entries, independently of instance count. |
| Component expansion nesting | 8 | No self/indirect recursion. Group-depth and expanded-node limits still apply. |
| Expansion values / structural depth | 100000 / 64 | Includes bounded copies of definitions, bindings and instances. Cyclic aliases fail. |
| Library-list nesting / visits | 16 / 4096 | Named-library mapping/list expansion. |
| Component layer-list nesting / visited items | 16 / 4096 | All instance/group layer-list traversal; repeated empty aliases count too. |
| Group nesting | 8 | Local group canvases each fit 4096 per axis and 16 MP. |
| SVG element samples / targeted IDs | 64 MP per layer / 1–32 IDs per layer | Original/generated XML each fits normal SVG byte/node/depth limits. Samples count toward combined source/prepared budgets; repeated variants count conservatively. |
| SVG XML | 2 MiB / 10000 elements / 32 levels | Static safe subset only; raster fits normal image budgets. |
| Text length / font file | 4096 characters / 129 lines / 8 MiB font | Text box ≤4096 per axis and ≤16 MP. |
| Layer ID length | 1–128 characters | IDs must be globally unique in the scene. |
| Picture references per sequence | 2–120 | Ordered list positions, not unique paths. |
| Imported container pictures / decoded areas | 2–120 playable frames / 64 MP per file | Before resizing; source canvas ≤16 MP, APNG poster excluded. Active expanded references still fit 256 and combined source/resized pixels fit 128 MP. |
| Source references per scene | 256 | Configured `source` items + all configured `frames` positions + declared imports. At runtime every active imported picture counts toward the same expanded 256-reference cap. Icons do not count; duplicate paths still count structurally. |
| Bytes per source file | 32 MiB | Actual raster bytes, including every active sequence picture. |
| Source bytes per render | 128 MiB | Unique active canonical paths; actual reads are checked in addition to file metadata. |
| Combined source/resized pixel budget | 128 MP | Counts decoded unique sources and prepared resized layers; conservative pixel/work budget, not a promise about process RAM. |
| Clip duration / nominal FPS | 0.1–10 s / integer 1–30 FPS | Root timeline values; the frame-count condition must also pass. |
| Output samples per clip | 2–120 | `ceil(duration × fps)`. |
| Working canvas × output sample count | 64 MP | Native by default; reduced only when output-resolution rendering is enabled and all selected outputs are smaller. |
| Sum of distinct output-size areas × sample count | 64 MP | Equal image/camera sizes count once here. Still separate from working-canvas budget. |
| Animation layer work | 256 MP | Conservative sum of suffix-layer/group/child areas × samples after the first dynamic root layer, using largest animated widths. Includes local group canvases. Static prefix and static group contents are drawn at most once or reused. |
| Persistent render cache | 32 MiB accounted / 256 entries / 16 text fonts per scene | Demand-filled unencoded LRU caches. Separate from encoded frames, temporary buffers and native/Python overhead; see [accounting](performance.md#memory-bounds-and-eviction). |
| Frame/encoding reuse cache | 16 MiB accounted / 128 entries per scene | Additional to the 32 MiB render LRU. Native sample admission ≤8 MiB and half this budget across distinct frames; animated-group/layer-variant entries ≤2 MiB each. |
| Last-good payload alias metadata | 512 tags | References only the currently published bytes; not additional retained old payloads. Cleared/rebuilt on reload, bypassed by forced builds. |
| Static animation backdrop | One working RGBA canvas, ≤8 MiB and half the reuse budget | Automatic, lazy and evictable within the existing reuse LRU; no additional cache cap or user knob. |
| Dirty baseline / alpha metadata | One LRU-owned native bitmap ≤8 MiB and half reuse budget / 128 root records / 64 alpha-bound entries | No extra cache budget; dirty union ≥60% or unsupported context falls back. Groups use conservative footprints. |
| Encoded animation cache | 64 MiB | Animated WebP + camera JPEG frames; snapshot does not require a second copy. Encoding/decoded working memory can be much larger. |
| Native icon glyph / padding | 1–512 px / 0–256 px | Badge side ≤1024 before later layout scaling. Anti-alias buffers are larger internally. |
| YAML bytes | 1 MiB per document, 4 MiB per load | Main file plus includes. |
| Include reads / include references | 256 each | Per scene load; cycles fail. |
| Include document depth / mapping merge depth | 16 | Per expansion. |
| Include directory entries scanned | 4096 | Includes skipped files/directories in the scan count. |
| Flattened layer-list nesting / visited items | 16 / 4096 | Includes nested lists, before the final 128-layer check. |

No resource limit is a frame-delivery SLA. Rendering, state bursts, browser
buffering and slow connections add latency. One clip is shared across viewers,
but stream traffic scales with the number of connected clients.

## Unsupported and commonly confused fields

| Do not use | Use instead / explanation |
| --- | --- |
| Root UI keys such as `output_format`, `entity_types`, `image_width` | Configure the integration entry; they are not scene-schema keys. |
| Lovelace `type`, `elements`, `image`, `state_image`, `style` | Native scene `layers` with one content type. Convert state-image maps into source-path templates/conditions. |
| Layer `entity` / `entity_id` | Entity IDs belong inside native conditions or template calls; there is no automatic layer entity binding. |
| Lovelace condition `entity`, `state_not` | Backend `entity_id` and native `condition: not` nesting. |
| `filter`, `mix-blend-mode`, `hue-rotate(...)`, `${...}` | `hue`, `saturation`, `opacity`, `blend_mode` and HA Jinja. No CSS/JS interpreter or C++ Inja engine. |
| Layer `height`, `scale`, arbitrary CSS `transform` | Aspect-preserving `layout.width`, whole-layer `rotation`, and final output width/height settings. |
| `var(--theme-color)` / inline SVG markup / remote icon names | Literal/templated valid colors, bundled `mdi:` / configured local-pack names, or a local `.svg` source. |
| Animated GIF/APNG/WebP as one `source` | Use `animated_source` and a root timeline. `source` remains static-only; GIF/APNG export is unsupported. |
| Custom easing functions, per-frame Jinja, automatic state crossfades | Unsupported. Multi-point keyframes and held segments are supported in0.51; numeric layer/group tracks now have a draft-only visual timeline (0.52). |
| Scene tap actions/navigation/visibility | Dashboard overlays/card visibility. Rendered pixels do not become interactive buttons. |
| `render_time`, `render_error`, `cache_bytes` in YAML | Read-only attributes/diagnostics, not settings. |

## Complete scene example

All seven content types can coexist; this example demonstrates the original three.
For text/shapes/SVG/groups, use the [drawing demo](../examples/drawing-and-groups.yaml). This example requires the referenced local
artwork; it is schema/template-valid, not a promise those files exist on your HA.
For a demo with provided PNG assets, copy the [picture-sequence example](../examples/picture-sequence/).

```yaml
version: 1
canvas:
  width: 1038
  height: 584
  background: '#00000000'
variables:
  hall_light: light.hall
watch_entities:
  - input_boolean.floorplan_refresh
animation:
  duration: 2
  fps: 24
  loop: true
layers:
  - id: base
    source: /local/floorplan/base.png
    layout: {left: '50%', top: '50%', width: '100%', anchor: center}

  - id: hall_light_overlay
    variables:
      level: "{{ (state_attr(hall_light, 'brightness') | float(0)) / 255 }}"
    conditions:
      - condition: state
        entity_id: light.hall
        state: 'on'
    source: /local/floorplan/hall.red.png
    opacity: '{{ level }}'
    hue: "{{ (state_attr(hall_light, 'hs_color') or [0, 0])[0] }}"
    saturation: "{{ (state_attr(hall_light, 'hs_color') or [0, 100])[1] / 100 }}"
    blend_mode: lighten

  - id: spinning_fan
    icon: mdi:fan
    conditions:
      - condition: state
        entity_id: fan.office
        state: 'on'
    icon_style:
      size: 40
      padding: 10
      color: '#ffffff'
      opacity: 1
      background: '#00bcd4cc'
      background_opacity: 0.8
      shape: rounded_rectangle
      border_color: '#ffffff80'
      border_width: 1
      border_radius: 8
      rotation: 0
    animate:
      rotation: {from: 0, to: 360, easing: linear, ping_pong: false}
    layout: {left: '25%', top: '40%', width: auto}

  - id: picture_sequence
    frames:
      - /local/animation/01.png
      - /local/animation/02.png
      - /local/animation/03.png
    sequence:
      mode: once
      reverse: false
      durations: [500, 500, 1000]
      allow_frame_skip: false
    opacity: 0.9
    rotation: 0
    animate:
      opacity: {from: 0.4, to: 0.9, easing: ease_in_out, ping_pong: true}
    layout: {left: '80%', top: '75%', width: '25%', anchor: center}
```

Remember: the sequence's `once` applies **inside** the two-second clip. Root
`loop: true` still repeats the finished clip. Configure output checkboxes,
resolution and encoding in HA separately. Availability can be set in YAML with
`availability_template` or overridden in the helper UI.

### Static affine nested graphical controls (0.39)

No new helper/YAML fields. Static ancestor rotations at arbitrary angles are
eligible for normal handles when original and rotated raster bounds stay fully contained and the normalized cumulative
mapping determinant exceeds 0.0001. Private
geometry may include `parent_rotation` (degrees in [0,360); absent means0). Oriented hit
selection and move/resize/rotate gestures invert cumulative parent rotation and
independently rounded scale axes before building local property overrides. No
Jinja is replaced on untouched axes. Numerically unstable, dynamic, fully hidden and reduced
resolution ancestor chains remain inspector-only. Normal explicit Preview/Save,
source freshness, property budgets and no-YAML-write behavior are unchanged.

Private `parent_basis`, when present, contains four normalized column coefficients
`[a, c, b, d]`. It is read-only measurement metadata, not a YAML field or helper
option. Full matrix/inverse replaces rotation-only mapping for shear, including
hit tests, centered resizing and local angles. The selection outline uses a CSS
matrix corrected for viewport scale. Malformed/nonfinite/near-singular matrices
are refused in the browser too. Source and explicit property-save behavior is
unchanged; controls on tiny sheared objects may require zoom or the inspector.

Graphical movement ignores projected input noise within a 0.01 CSS-pixel bound
propagated through the inverse basis. Inspector numeric/Jinja inputs are unaffected.

### Partial-clip recovery controls (0.40)

No new configuration. Private child geometry may contain `clipped: true` and
`visible_polygon` (3–64 finite scene-space points, positive area≥1e-6 scene pixels²).
This enables graphical editing for static children of stable
ancestor groups. Picking checks the visible polygon. Controls use the full measured raster; fully hidden objects/subtrees remain inspector-only. Normal local coordinate/property budgets,
explicit saves and stale-state checks apply. Source files are not rewritten.

Clipped-group traversal (0.41): propagate every input-canvas/output-raster polygon.
Descendants fully contained in the resulting intersection retain normal handles;
partly visible ones use the clipped-object toolbar. Root geometry stays compatible,
but entirely off-canvas group subtrees are not exposed. No new configuration or
saved override format; clipping still uses at most64 visible vertices and positive
area>=1e-6 scene pixels². No alpha-based visibility or dynamic-frame editing.

Clipped-object toolbar (0.42): no new settings. Move/Resize/Rotate are screen-aligned
26px buttons spaced32px center-to-center and clamped inside the preview. At less
than90×26 CSS pixels, use inspector/zoom. Width and rotation use full parent-local
geometry, not visible-crop size; standard bounds, snapping, cancellation, freshness
and explicit property-save rules apply. No automatic source or helper writes.

### Snapshot-bound parent geometry (0.43)

No new YAML/helper setting. Private editor metadata adds `geometry_revision` (64-char
frame token) and `snapshot_transform_editable` for children of templated parents.
Legacy `transform_editable` stays false for those children to protect old clients.
New clients use this capability only with valid frame/state metadata. Graphical
property requests carry `canvas_edit`, `expected_geometry_revision` and
`expected_state_revision`; mismatch, failed rendering, unavailable frame or fresh
unchanged-scene resolution differing from the stored frame rejects preview/save.
No automatic retries; drafts retained. Tokens are private admin metadata, never
entity attributes. Parent Jinja preserved, local child patches only. Animated
geometry and own templated intrinsic geometry still require inspector/YAML.

### Frozen frames and own-template controls (0.44)

No scene YAML/helper options are added. These are private admin editor controls:

| Control / metadata | Default / bounds | Behavior |
| --- | --- | --- |
| Animation frame slider | Frame0; integer0–count−1, at most119 | Moves requested selection only; normal loop/once sampling, sequence holds/reverse/ping-pong, imported sources and SVG tracks preserved. |
| Freeze frame | Explicit request; active timeline only | Native canvas geometry plus still PNG≤1024px longest side/6MiB; one isolated frame, unchanged live caches/files/settings. Native animation resource limits still apply. |
| Exit frame | Explicit; discard confirmation when dirty | Returns to saved helper output; successful Save properties also exits. |
| Frozen editing | Per-control eligibility | In default Untracked geometry mode, own left/top tracks block Move, width blocks Resize, rotation blocks Rotate. Explicit endpoint mode enables only the chosen track control; no tracked-base baking. |
| Pose cache | One private signature per helper; no retained PNG | Frame/image/geometry/live-token bound. New pose or normal metadata GET invalidates previous context; another editor can therefore invalidate it. Re-render unchanged selected pose before/after candidate preview/save. |
| Manual property preview in pose | Chosen frame retained | Sends pose guard even without a prior canvas gesture. Inspector and explicit graphical endpoint edits retain the same pose guards. No guessed/implicit keyframes. |
| Own Jinja field adjustment | Explicit confirmation per gesture | Additive local position/angle offsets; calibrated width factor. Runtime numeric/percent detection and one evaluation. Rebase recognized wrappers rather than nesting. |
| Supported expression source | Single AST-validated output, optional literal `%` suffix;≤4096UTF-8 bytes | Statement blocks/multiple outputs/unsupported syntax disable affected control, not unrelated literal controls. Current templated auto width disables Resize; future auto stays auto. |
| Wrapper bounds |≤16384UTF-8 bytes; finite offsets≤1e6, factor1e−12–1e12 | Exact canonical header/body reconstruction; malformed/recursive/oversized data refused. Parent/source expressions remain live. |
| Template control metadata |≤16KiB/object; shared256KiB/model | Private controls/reasons. Oversized controls fall back to inspector; ordinary source fields retain existing budgets. |
| Asset geometry guard | Every non-pose guarded preview/save | Fresh isolated frame-zero measurement, with published native/reduced grid reproduced; encode only1×1 for measurement. Same resolved path is not assumed to mean unchanged image/font/SVG dimensions. |

[Frame guide](animation-editor.md) · [Template guide](template-adjustments.md).


### Explicit graphical track endpoint controls (0.45)

| Editor control / metadata | Default / limits | Behavior |
| --- | --- | --- |
| Graphical target | Untracked geometry | After Freeze frame, select an existing own Left, Top, Width or Rotation track. Only its corresponding handle is enabled. |
| Endpoint | End (`to`) | Start (`from`) or End (`to`); opposite endpoint/base geometry/easing remain unchanged. Selectors lock while drafting. |
| Influence threshold | 5% minimum | Uses selected sample's exact easing/ping-pong/loop clock. Smaller influence is inspector-only to avoid unstable inverse edits. |
| Endpoint values | Literal numbers or percentages | Preserve percentage units. Supported single-expression Jinja endpoints use rebased live wrappers (0.46); unsupported syntax stays inspector-only. |
| Graphical bounds | Absolute value≤1e6; width >0 and≤4096px | Invalid/overflow edits retain prior draft. Native raster and timeline limits still apply. Rotation uses shortest signed delta per gesture, preserving existing turns. |
| `track_endpoints` | Private frozen metadata; ≤4 properties ×2 endpoints/object | Numeric local value, parent axis size, unit flag, interpolation weight, control kind, eligibility/reason. No new persisted setting or YAML syntax. |
| Preview / Save properties | Explicit, existing confirmations/guards | Preview chosen pose; Save stores object property overrides and exits frozen mode. Source/includes remain unchanged. Manual inspector edits disable further endpoint gestures until Save/discard. |

See [endpoint workflow and examples](animation-editor.md#explicit-graphical-track-endpoints-045).


### Jinja graphical track endpoints (0.46)

| Control / limit | Default / behavior |
| --- | --- |
| Eligible endpoints | Existing own left/top/width/rotation track, supported single Jinja output with optional literal `%`; no new YAML setting. |
| Confirm gesture | Explicit; preserve source expression in helper override. Position/rotation additive, width proportional to selected endpoint value; no-op/cancel retain prior draft. |
| Repeated drags | Rebase canonical wrapper; never recursively nest. Opposite endpoint and base/easing fields unchanged. |
| Metadata | Endpoint controls≤16KiB/object, shared256KiB per frozen model with base controls. Exhausted controls are inspector-only. |
| Expression / wrapper |≤4096 /≤16384 UTF-8 bytes; offsets absolute≤1e6; width factors1e-12–1e12; endpoint/raster and5% influence limits still apply. |
| Unsupported / future invalid values | Statements/multiple outputs/tampered wrappers refused graphically. Future invalid states fail normal scene rendering; no state value baking. |


### Asset rename and recoverable deletion (0.47)

| Editor control | Default / behavior |
| --- | --- |
| Manage / Asset filename | Explicit selection in current scene-assets folder; simple upload-style filenames only. Public www remains read-only. |
| Inspect asset | Read-only SHA/content/identity revision and conservative current-helper reference hints. Other scenes/dynamic references can be missed. |
| New filename / Rename asset | Same folder/extension, no overwrite. Explicit inspection and confirmation required. |
| Move asset to trash | Recoverable move into private per-folder `.image-compositor-trash/`;64-file/32MiB limit, no purge. Confirmed in-editor Restore (0.48); permanent cleanup manual only. |
| Saved effect | Changes filesystem immediately, not draft/helper options. No automatic YAML/reference rewriting or helper reload. |
| Stale / uncertain errors | Changed asset/source/settings refused; inspect files before retrying after partial I/O errors. No automatic retry. |

See [complete limits and restoration instructions](asset-management.md).


### In-editor asset trash restoration (0.48)

| Editor control | Default / behavior |
| --- | --- |
| List trash | Read-only metadata listing for current scene-assets folder;≤64 entries. Missing trash returns empty without creation. |
| Archived asset | Generated UUID-prefixed identifier, not arbitrary hidden paths; invalid/symlink/hard-linked/nonregular files omitted. |
| Inspect archived asset | Capture content/identity revision and original-name reference hints; no file/settings changes. |
| New filename (same extension) | Prefilled original filename after archive inspection; optional simple alternative, same folder/extension, no overwrite. |
| Restore archived asset | Explicit confirmation and fresh source/settings/file guards; moves archive back to assets folder, clears context. No YAML/reference rewriting, helper reload or draft save. |
| Error / cleanup policy | Failed or uncertain operations never auto-retry. No permanent deletion; manual file tools remain available. |

See [restore workflow and limits](asset-management.md#restore-in-the-editor-048).


### Detailed asset reference reports (0.49)

| Editor output / limit | Behavior |
| --- | --- |
| Reference details (read-only) | Populated by normal/archive Inspect; expand for loaded layer ID/field and YAML file/line/column matches. No saved setting. |
| Definition / resolved / scalar | Different evidence types; raw loaded definitions can be hidden, resolved snapshot may be stale, scalar mentions can be inactive text/defaults. |
| Scope | Current helper and readable includes only; no other helpers, unsaved drafts or future Jinja values. Zero matches never means safe to delete. |
| Rows |≤128 combined matches; truncation flag. YAML traversal≤100000 nodes/depth64; source reader protections remain. |
| Paths / source context | Candidate path strings≤512 characters; normalize using scene-relative asset semantics. Missing original asset after trash can still be matched. No source snippets returned. |
| Lifecycle | Source/settings checked after inspection; plain-text report clears on context changes/file mutation. Reference rewrites remain manual; explicit guarded navigation is available in0.50. |

[Detailed evidence types and coverage limits](asset-management.md#detailed-reference-reports-049).


### Asset reference navigation (0.50)

| Control / metadata | Default / behavior |
| --- | --- |
| Select layer | Explicit read-only action; preflight fresh scene revision/ID, leave object mode, reveal current ID in tree. |
| Open YAML location | Explicit read-only action; preflight exact source/settings hashes and line bounds, open preview/YAML split and select file/line. Column is informational only. |
| Draft / gesture gate | Save or explicitly discard any draft and finish gestures first. No automatic discard, save or source edits. |
| Report context | Private `scene_revision`, `source_revision`, `settings_revision`; missing metadata disables links. Helper/epoch/report identity guards reject late responses. |
| Stale target / failure | Existing report/mode retained until reads validate. Comment-only YAML changes invalidate line navigation. No automatic retry. |

[Workflow and freshness rules](asset-management.md#navigate-references-050).


### Multi-point animation keyframes (0.51)

| Option / limit | Default / behavior | Templated? |
| --- | --- | --- |
| `animate.<property>.keyframes` (layers/SVG) | Alternative to `from`/`to`,2–32 points; forms cannot coexist. | Structure static |
| `keyframes[].at` | Required numeric0–1, strictly increasing, start0/end1; strings/booleans rejected. Fraction of track clock, not seconds. | No |
| `keyframes[].value` | Required scalar, same property bounds/units. All active values validated, including skipped samples. | Yes, once/state snapshot |
| `keyframes[].easing` | Inherit track easing; outgoing segment only. `linear`, `ease_in_out`, `step`. Last point has no outgoing segment. | No |
| Track `easing` | `linear`; now accepts `step` on legacy tracks too. | No |
| Track `ping_pong` | `false`; reflect full phase before segment selection/easing. | No |
| Scene point cap |2048 across layers/groups/SVG targets; endpoint-only tracks excluded from this new cap. Existing frame/pixel/cache/editor limits remain. | No |
| Inspector editing | Animation tracks JSON or YAML; explicit Preview/Save. Replace whole track form; inspector removes old endpoint keys. Full-override/shallow YAML merges must unset old keys explicitly. | Values only |
| Canvas endpoint handles | Multi-point tracks intentionally read-only with explanation. No sampled base baking or implicit insertion. A separate visual time/value editor is available for numeric layer/group tracks (0.52). | — |

[Timing, editing, includes and runnable example](keyframes.md).


### Visual keyframe controls (0.52)

[Complete control/default/limit table](keyframes.md#visual-timeline-editor-052).
Draft-only time markers, Jinja values, easing and add/remove;20-step/256KiB bounded
history. Numeric layer/group tracks only, not SVG target tracks. A scene timeline
is required; Preview/Save remain explicit. Raw track/full-patch editors are disabled
while visual mode is open. No new persisted integration settings or schema fields.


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
