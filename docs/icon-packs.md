# Local icon packs (0.63.0+)

Use SVG artwork as named `icon` badges, alongside the bundled `mdi:` font.
No downloads, provider JavaScript, frontend registration or Spook dependency.

## SVG directories (including Spook custom icons)

```yaml
version: 1
canvas: {width: 320, height: 180}
icon_packs:
  my:
    directory: spook/icons
  custom:
    directory: image_compositor/assets/icons
layers:
  - id: boat
    icon: my:boat
    icon_style:
      size: 32
      padding: 8
      color: '#ffcc00'
      background: '#203050'
      shape: circle
    layout: {left: '50%', top: '50%'}
```

`my:boat` reads `/config/spook/icons/boat.svg`. Use your actual HA configuration
directory if not `/config`. All **pack declaration paths are config-root-relative**,
not relative to the scene/include file. Directory filenames are exact lowercase
`<name>.svg`. Packs are explicit: installing Spook or another frontend icon provider
does not register it automatically. Spook's bundled `spook:` set still needs a
compatible local export/manifest; this feature does not extract frontend JS.

## JSON manifests

```yaml
icon_packs:
  custom:
    manifest: image_compositor/assets/icons/pack.json
```

A file map resolves SVG paths relative to the **manifest** directory:

```json
{"icons": {"boat": "boat.svg", "fan": "devices/fan.svg"}}
```

Or supply an Iconify-style body manifest:

```json
{
  "prefix": "custom",
  "width": 24,
  "height": 24,
  "icons": {
    "square": {"body": "<path fill=\"currentColor\" d=\"M2 2H22V22H2Z\"/>"}
  }
}
```

The YAML prefix is authoritative; JSON `prefix` is informational. `left`, `top`,
`width` and `height` can be set on individual icons, falling back to manifest
values (`0`, `0`, `16`, `16`). A manifest may mix filename and body entries.
Aliases are **not** expanded. Iconify `rotate`, `hFlip` and `vFlip` metadata is
refused; export flattened SVG bodies instead. Unknown names fail clearly.

## Complete options and limits

| Option | Default / limit | Behavior |
|---|---|---|
| `icon_packs` | Absent; up to 32 prefixes | Scene root mapping; static configuration, not Jinja. |
| `icon_packs.<prefix>` | Required mapping | Prefix `[a-z][a-z0-9_-]{0,31}`; `mdi` is reserved. |
| `.directory` | Exactly one of directory/manifest | Read `<name>.svg` directly from this config-relative folder. No recursive catalog scan. |
| `.manifest` | Exactly one of directory/manifest | Config-relative JSON file; at most 2 MiB and 10,000 icon entries. Duplicate JSON keys are rejected. |
| Pack path | 1–512 characters | No absolute path, traversal, symlink, URL, template, backslash or empty/dot component. |
| Icon name | 1–128 characters | Lowercase letters/digits/underscore/hyphen; first character a letter or digit. |
| Used SVG | At most 256 KiB | Strict static SVG subset; unsafe elements, external resources, CSS/style, DTD/entities and processing instructions are refused. Inert metadata is stripped. |
| `icon_style` / layer options | Existing defaults | Color, opacity, padding, background, border, glyph rotation, layout, blend mode, conditions and animation unchanged. |

SVG alpha becomes a **monochrome mask** painted with `icon_style.color`;
`currentColor` works, `fill="none"`/strokes and opacity are retained. Original
multicolor fills are not preserved: use an ordinary SVG `source` layer for those.
Non-square viewBoxes fit inside the square glyph box without stretching. Existing
SVG raster-size/pixel and scene asset budgets still apply. Embedded SVG animations
are not played. `svg_elements` applies to SVG `source` layers, not icon masks.

Only referenced icons are loaded. Render/refresh rechecks used files; edits at the
same filename invalidate icon, frame and animation caches. A missing or unsafe
replacement is an error, not permission to serve stale artwork. File changes are
noticed on the next render/periodic refresh, not through a new filesystem watcher.

## Includes, templates and previews

```yaml
# packs.yaml
icon_packs:
  my: {directory: spook/icons}
```

```yaml
# root scene fragment
<<: !include packs.yaml
icon_packs:
  other: {manifest: image_compositor/assets/other.json}
```

Root merges combine **different prefixes**. Earlier included definitions win a
duplicate prefix; an explicit local definition replaces that entire prefix.
`icon_packs: !include packs-map.yaml` also works (the file is the prefix map only).
Exports preserve the declarations, but do not bundle artwork or manifest files.
UI-only settings are unchanged. Jinja icon names/styles work in groups and reusable
components. Both live outputs and isolated editor previews use the loader.

Asset-reference reports/refactoring do not expand indirect icon-pack references
into SVG filenames; a zero-match report is not proof that a pack file is unused.
Keep pack assets out of rename/delete operations unless references are reviewed.

## Runnable example

Copy the complete [local-icon-pack](../examples/local-icon-pack/) directory to
`/config/image_compositor/local-icon-pack/`, then configure its `scene.yaml`.
It demonstrates both directory and Iconify-manifest icons with bundled artwork.
