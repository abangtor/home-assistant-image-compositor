# Reusable component templates

Available in **0.9.0**. Define a component outside `layers`, declare its parameters
and defaults, then instantiate it any number of times. A component can be any
ordinary content type, including a group of shapes, text, icons, SVGs, picture
sequences and other component instances. These reusable definitions are separate
from Home Assistant's runtime **Jinja** templates.

**[All option tables](configuration.md#reusable-component-templates)** ·
**[Complete multi-file example](../examples/component-library/)**

## Minimal example

```yaml
version: 1
canvas: {width: 480, height: 160, background: '#18212b'}

templates:
  room_label:
    parameters:
      title: {}                 # Required: no default field.
      color: {default: '#ffffff'}
      size: {default: 24}
    layer:                      # One concrete layer; its ID comes from the caller.
      text: '{{ title }}'
      text_style:
        color: '{{ color }}'
        size: !param size

layers:
  - id: office
    template: room_label
    parameters: {title: Office}
    layout: {left: '25%', top: '50%'}
  - id: kitchen
    template: room_label
    parameters: {title: Kitchen, color: '#22ccaa', size: 20}
    layout: {left: '75%', top: '50%'}
```

Every instance has an ID and shares the ordinary layer position, opacity, filters,
animation and blend options. Changing one instance cannot mutate another or the
original definition. Unknown/missing parameters fail clearly instead of silently
falling back to a misspelled value.

## Defaults and the two substitution mechanisms

A parameter declaration is a mapping. `{}` means required. `{default: value}`
means optional, including when value is explicitly `null`, `false`, `0`, an empty
list or an empty mapping. An optional `description` documents its purpose; it
is metadata, not a UI control or runtime value. Parameter names are local variable
identifiers, not entity IDs.

**`!param name` preserves YAML types when expanding the scene.** It replaces one
whole YAML value, not part of a string. Use it for numeric geometry, conditions,
style mappings, picture lists, booleans and replaceable child lists. Parameter
values may themselves use `!param` references to other declared parameters;
forward references work, reference cycles fail. The name is literal, not Jinja.

**`'{{ name }}'` uses HA Jinja at runtime.** Parameter values become layer-local
variables in declaration order, over the inherited scene/outer-group variables.
For example, define `entity` first and then a title with
`default: "{{ state_attr(entity, 'friendly_name') or entity }}"`. The title updates
when the referenced entity's attributes change. Body variables evaluate after
parameters; instance `variables` can override body-local definitions. Prefer
`parameters` for changing declared inputs so both structural and Jinja uses agree.
As with normal scene variables, nested expressions inside a literal parameter
list/map are data until inserted into a renderable field using `!param`.

Expansion does **not** bypass the underlying schema. For example,
`group.width: !param width` needs a literal integer parameter. Passing a Jinja
expression there does not make group dimensions dynamic. Use dynamic
`layout.width` to scale the finished group, or use templated shape geometry.
Likewise a literal entity parameter can enter `entity_id: !param entity`; for
runtime-selected entities, use an HA template condition with `is_state(entity, ...)`.
`!param` is not a YAML merge constructor: use `text_style: !param style`, not
`<<: !param style`. Instance style mappings can then override selected fields.

## Groups and nested components

```yaml
templates:
  caption:
    parameters: {title: {}}
    layer:
      text: '{{ title }}'
      text_style: {size: 20}

  badge:
    parameters:
      title: {default: Room}
      icon: {default: 'mdi:home'}
      extra_layers: {default: []}
    layer:
      group:
        width: 120
        height: 100
        layers:
          - id: background
            shape: rounded_rectangle
            shape_style: {width: 120, height: 100, fill: '#203040'}
          - id: icon
            icon: '{{ icon }}'
            icon_style: {size: 28, padding: 0, shape: none}
            layout: {top: 30}
          - id: title
            template: caption
            parameters: {title: !param title}
            layout: {top: 75}
          - !param extra_layers
```

Instantiate `badge` with `parameters: {title: Office, icon: 'mdi:chair-rolling'}`.
A caller can pass a list for `extra_layers`, including `!include` files and nested
instances. This provides optional/replaced subcomponents without custom condition
syntax; use ordinary HA conditions when visibility should depend on entity state.

The instance `id: office` becomes the root ID. Child IDs become
`office/background`, `office/icon`, `office/title`, etc. Deeper local groups append
their own IDs, e.g. `office/status/label`. Repeating a component elsewhere gets a
separate namespace. Ordinary non-template layers retain their existing IDs.
Duplicate sibling IDs inside one component are still errors. IDs, including the
namespace, must fit the existing 128-character limit.

The body must be a **concrete layer** and must omit `id`. For multiple components
use a group; do not set a definition body's root to another `template` instance.
Nested instances belong inside `group.layers`. Self/indirect recursion is rejected;
up to eight template expansions may nest, subject to the existing group limit.
There is no implicit extra canvas/wrapper around a single-layer template.

## Instance overrides

Instances accept `layout`, `opacity`, `rotation`, `hue`, `saturation`, `blend_mode`,
`animate`, `variables`, `conditions`, `icon_style`, `text_style`, `shape_style`.
Mapping overrides merge recursively; lists/scalars replace. Instance conditions
are **added** to the definition conditions (implicit AND), never used to discard
the definition's visibility guards. Existing HA validation still applies to all
merged fields. Content keys (`source`, `icon`, `frames`, `text`, `shape`, `group`)
are defined by the component; expose a parameter when callers should vary them.

## Libraries across several files

An included library mapping contains **names → definitions**, not a whole scene:

```yaml
# scene.yaml
templates:
  - !include components/rooms.yaml
  - !include components/status.yaml
layers:
  - id: office
    template: room_badge
    parameters: {title: Office}
```

Other supported forms:

```yaml
# One mapping file containing several definitions:
templates: !include components.yaml

# Standard YAML merge of named-library mappings:
templates:
  <<: [!include components/rooms.yaml, !include components/status.yaml]

# Each file contains names → definitions; later sorted files win duplicates:
templates: !include_dir_merge_named components

# Each file contains one definition; the filename stem supplies its name:
templates: !include_dir_named component-definitions

# Each file contains names → definitions; library-list precedence applies:
templates: !include_dir_list components
```

For `!include_dir_named`, `room_badge.yaml` contains `parameters:` and `layer:`
directly, without an outer `room_badge:` key. Keep body/style snippets outside the
scanned directory; directory tags recurse. Normal `!include` works for a definition,
parameter mapping, layer body, style mapping or instance parameter too.

### Combining full scene fragments

```yaml
version: 1
canvas: {width: 480, height: 160}
<<:
  - !include parts/office.yaml
  - !include parts/kitchen.yaml
```

Each fragment can supply its own `templates` library and `layers`, or include a
shared library file. Libraries combine before **any** layer is expanded, so a
fragment can reference a component defined by another fragment. Files containing
only `templates` can also be merged this way; they do not inject empty layers.

- Distinct names combine across library lists and scene fragments.
- Duplicate names in a library list or root merge use the **earlier** definition.
- An explicit local `templates` entry overrides that name from root includes.
- Replacing a name replaces its **whole definition**, not half its defaults/body.
- Explicit local `layers` still **replaces** root-composed layer lists, as before.
- `!include_dir_merge_named` first applies its established **later sorted file**
  wins behavior; the resulting mapping then participates in the rules above.
- Ordinary nested YAML merges retain normal shallow YAML behavior. Use an explicit
  `parameters: {<<: ...}`/style merge if you want to combine mappings within one
  definition. Repeating literal YAML keys is not an alternative to merging.

Includes resolve relative to their containing YAML file and remain confined to
HA's configuration directory. Image/font paths inside templates still resolve
relative to the **main scene** directory, or via `/local/`; not to the definition
file. YAML anchors cannot cross files; `!param` needs no cross-file anchor.

The [complete example](../examples/component-library/) demonstrates two scene
fragments, repeated shared-library includes, a nested caption component and
per-instance defaults/overrides. Copy its whole directory, replace the demo entity
IDs, and add `component-library/scene.yaml` as a scene.

## Validation, limits and reload

Definitions/parameter declarations are checked on load; concrete body/schema,
missing inputs and Jinja syntax are checked when instantiated. Unused bodies
cannot be fully validated without parameter values. Existing scene limits apply
to the **expanded** result, including all child assets and animation work.
There are at most 128 definitions, 64 declared parameters per definition and
128 expanded layer/group nodes. Expansion additionally bounds structural nesting
at 64 levels and copied values at 100000; library-list nesting is limited to 16
levels/4096 list visits. Layer-list expansion also caps total visits at 4096
(including empty aliases). Include/file/cycle safeguards remain unchanged.

Install/update and restart HA for the new Python code. Later edits to any
component/parameter/default/include apply through **Reload scene**; this reloads
the entire library and expands fresh instances. **Render now** does not reread
YAML. State-dependent parameter/Jinja updates use normal automatic watchers.
