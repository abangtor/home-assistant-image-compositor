"""Reusable component defaults, isolation, includes, merges and reactive rendering."""

from copy import deepcopy
from io import BytesIO

import pytest
import voluptuous as vol
import yaml
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.scene import load_scene
from custom_components.image_compositor.template_library import (
    ParameterRef,
    TemplateExpander,
    expand_templates,
    template_library,
)
from custom_components.image_compositor.yaml_loader import SceneYamlReader

HEADER = "version: 1\ncanvas: {width: 64, height: 32}\n"
LIBRARY = """
label:
  parameters:
    label: {default: Hello}
    size: {default: 16}
    color: {default: '#ffffff'}
  layer:
    text: !param label
    text_style:
      size: !param size
      color: '{{ color }}'
"""


def test_defaults_structural_types_and_instance_overrides(tmp_path):
    (tmp_path / "library.yaml").write_text(LIBRARY)
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates: !include library.yaml
layers:
  - id: first
    template: label
    text_style: {padding: 4}
    layout: {left: '25%'}
  - id: second
    template: label
    parameters: {label: Second, size: 12, color: red}
    text_style: {background: '#00000080'}
"""
    )
    scene = load_scene(tmp_path, "scene.yaml")
    a, b = scene["layers"]
    assert "templates" not in scene
    assert a["text"] == "Hello" and b["text"] == "Second"
    assert a["text_style"]["size"] == 16 and b["text_style"]["size"] == 12
    assert a["text_style"]["padding"] == 4 and b["text_style"]["padding"] == 0
    assert a["layout"]["left"] == "25%" and b["layout"]["left"] == "50%"
    assert b["variables"]["color"] == "red"
    assert a["variables"]["color"] == "#ffffff"
    assert "template" not in a and "parameters" not in a


def test_typed_mapping_list_bool_null_and_forward_references(tmp_path):
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  sequence:
    parameters:
      pictures: {default: [a.png, b.png]}
      width: {default: !param actual_width}
      actual_width: {default: 10}
      mode: {default: {reverse: true, allow_frame_skip: false}}
      empty: {default: null}
    layer:
      frames: !param pictures
      sequence: !param mode
      layout: {width: !param width}
animation: {fps: 2, duration: 1}
layers:
  - id: sequence_a
    template: sequence
  - id: sequence_b
    template: sequence
    parameters: {actual_width: 20, mode: {reverse: false}}
"""
    )
    a, b = load_scene(tmp_path, "scene.yaml")["layers"]
    assert a["frames"] == ["a.png", "b.png"]
    assert a["sequence"]["reverse"] is True
    assert b["sequence"]["reverse"] is False
    assert a["layout"]["width"] == 10 and b["layout"]["width"] == 20
    assert a["variables"]["empty"] is None
    assert b["variables"]["width"] == 20


def test_nested_components_namespace_and_nonmutation(tmp_path):
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  label:
    parameters:
      title: {}
    layer:
      text: !param title
  badge:
    parameters:
      title: {default: Default}
      size: {default: 32}
    layer:
      group:
        width: !param size
        height: !param size
        layers:
          - id: label
            template: label
            parameters: {title: !param title}
          - id: nested
            group:
              width: 8
              height: 8
              layers:
                - id: label
                  text: Subgroup
layers:
  - id: left
    template: badge
  - id: ordinary
    group:
      width: 32
      height: 32
      layers:
        - id: right
          template: badge
          parameters: {title: Custom, size: 16}
"""
    )
    raw = SceneYamlReader(tmp_path).read(tmp_path / "scene.yaml")
    before = deepcopy(raw)
    expanded = expand_templates(raw)
    assert raw == before
    assert expand_templates(raw) == expanded
    left = expanded["layers"][0]
    right = expanded["layers"][1]["group"]["layers"][0]
    assert left["group"]["width"] == 32 and right["group"]["width"] == 16
    assert [x["id"] for x in left["group"]["layers"]] == ["left/label", "left/nested"]
    assert left["group"]["layers"][1]["group"]["layers"][0]["id"] == "left/nested/label"
    assert right["id"] == "right"
    assert right["group"]["layers"][0]["id"] == "right/label"
    assert right["group"]["layers"][0]["text"] == "Custom"
    assert load_scene(tmp_path, "scene.yaml")


@pytest.mark.parametrize(
    "spelling",
    [
        "[!include a.yaml, !include b.yaml]",
        "{<<: [!include a.yaml, !include b.yaml]}",
        "!include_dir_merge_named definitions",
        "!include_dir_list definitions",
    ],
)
def test_library_include_forms_and_nested_include_styles(tmp_path, spelling):
    (tmp_path / "definitions").mkdir()
    (tmp_path / "a.yaml").write_text(LIBRARY)
    (tmp_path / "b.yaml").write_text("icon: {layer: {icon: 'mdi:fan'}}\n")
    (tmp_path / "definitions/a.yaml").write_text(LIBRARY)
    (tmp_path / "definitions/b.yaml").write_text("icon: {layer: {icon: 'mdi:fan'}}\n")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + f"templates: {spelling}\n"
        + """
layers:
  - {id: label, template: label}
  - {id: fan, template: icon}
"""
    )
    scene = load_scene(tmp_path, "scene.yaml")
    assert scene["layers"][0]["text"] == "Hello"
    assert scene["layers"][1]["icon"] == "mdi:fan"


def test_named_directory_and_template_definition_body_includes(tmp_path):
    (tmp_path / "components/styles").mkdir(parents=True)
    (tmp_path / "components/styles/shape.yaml").write_text(
        "width: !param size\nheight: !param size\nfill: blue\n"
    )
    # Named scans recurse: place body/style files outside this library directory.
    (tmp_path / "named").mkdir()
    (tmp_path / "named/square.yaml").write_text("""
parameters: {size: {default: 8}}
layer: !include ../body.yaml
""")
    (tmp_path / "body.yaml").write_text("""
shape: rectangle
shape_style: !include components/styles/shape.yaml
""")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates: !include_dir_named named
layers: [{id: square, template: square}]
"""
    )
    layer = load_scene(tmp_path, "scene.yaml")["layers"][0]
    assert layer["shape_style"]["width"] == 8 and layer["shape_style"]["fill"] == "blue"


def test_scene_merges_union_libraries_and_atomic_precedence(tmp_path):
    (tmp_path / "a.yaml").write_text("""
templates:
  first: {layer: {text: First}}
  shared:
    parameters: {label: {default: First}}
    layer: {text: !param label}
layers: [{id: first, template: first}, {id: shared, template: shared}]
""")
    (tmp_path / "b.yaml").write_text("""
templates:
  second: {layer: {text: Second}}
  shared:
    parameters: {different: {default: Later}}
    layer: {text: !param different}
layers: [{id: second, template: second}]
""")
    (tmp_path / "scene.yaml").write_text(
        HEADER + "<<: [!include a.yaml, !include b.yaml]\n"
    )
    scene = load_scene(tmp_path, "scene.yaml")
    assert [x["text"] for x in scene["layers"]] == ["First", "First", "Second"]
    # Explicit local replacement is atomic: stale parameter specs do not leak in.
    with (tmp_path / "scene.yaml").open("a") as stream:
        stream.write("templates: {shared: {layer: {text: Local}}}\n")
    scene = load_scene(tmp_path, "scene.yaml")
    assert [x["text"] for x in scene["layers"]] == ["First", "Local", "Second"]
    assert scene["layers"][1]["variables"] == {}


def test_template_only_fragments_and_standard_nested_yaml_merge(tmp_path):
    (tmp_path / "a.yaml").write_text("templates: {first: {layer: {text: First}}}\n")
    (tmp_path / "b.yaml").write_text("templates: {second: {layer: {text: Second}}}\n")
    (tmp_path / "library.yaml").write_text("<<: [!include a.yaml, !include b.yaml]\n")
    library = SceneYamlReader(tmp_path).read(tmp_path / "library.yaml")
    assert set(library) == {"templates"}  # No synthetic layers/variables injected.
    assert set(library["templates"]) == {"first", "second"}
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
<<: !include library.yaml
layers: [{id: first, template: first}, {id: second, template: second}]
"""
    )
    assert [x["text"] for x in load_scene(tmp_path, "scene.yaml")["layers"]] == [
        "First",
        "Second",
    ]


@pytest.mark.parametrize(
    "body, instance, match",
    [
        (
            "parameters: {label: {}}\nlayer: {text: !param label}",
            "template: t",
            "missing required",
        ),
        ("layer: {text: Hello}", "template: unknown", "unknown template"),
        (
            "layer: {text: Hello}",
            "template: t, parameters: {unknown: 1}",
            "unknown parameters",
        ),
        (
            "layer: {text: Hello}",
            "template: t, source: image.png",
            "unsupported instance",
        ),
        (
            "layer: {text: Hello}",
            "text: Hi, parameters: {unknown: 1}",
            "parameters require",
        ),
        (
            "parameters: {label: {default: !param missing}}\nlayer: {text: Hi}",
            "template: t",
            "unknown !param",
        ),
        (
            "parameters: {a: {default: !param b}, b: {default: !param a}}\n"
            "layer: {text: Hi}",
            "template: t",
            "circular parameter",
        ),
        ("layer: {text: !param missing}", "template: t", "unknown !param"),
        ("layer: {id: forbidden, text: Hi}", "template: t", "omit id"),
        ("layer: {template: other}", "template: t", "must be concrete"),
        (
            "parameters: {label: Hi}\nlayer: {text: Hi}",
            "template: t",
            "expected a default",
        ),
    ],
)
def test_template_validation_errors(tmp_path, body, instance, match):
    (tmp_path / "definition.yaml").write_text(body)
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + "templates: {t: !include definition.yaml}\n"
        + f"layers: [{{id: x, {instance}}}]\n"
    )
    with pytest.raises(ValueError, match=match):
        load_scene(tmp_path, "scene.yaml")


def test_orphan_refs_library_cycles_and_expansion_budgets(tmp_path):
    (tmp_path / "scene.yaml").write_text(
        HEADER + "layers: [{id: x, text: !param orphan}]\n"
    )
    with pytest.raises(ValueError, match="only valid inside"):
        load_scene(tmp_path, "scene.yaml")
    with pytest.raises(yaml.constructor.ConstructorError):
        yaml.safe_load("!param x")
    cycle = []
    cycle.append(cycle)
    with pytest.raises(ValueError, match="Circular template library"):
        template_library(cycle)
    with pytest.raises(ValueError, match="128 template"):
        template_library({f"t{i}": {} for i in range(129)})
    with pytest.raises(ValueError, match="Invalid template name"):
        template_library({"bad name": {}})
    expander = TemplateExpander({})
    with pytest.raises(ValueError, match="100000/64"):
        expander.copy([0] * 100001)
    with pytest.raises(ValueError, match="mapping key"):
        TemplateExpander({}).copy({ParameterRef("x"): 1})
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  recursive:
    layer:
      group: {width: 8, height: 8, layers: [{id: child, template: recursive}]}
layers: [{id: x, template: recursive}]
"""
    )
    with pytest.raises(ValueError, match="Circular template reference"):
        load_scene(tmp_path, "scene.yaml")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  simple: {layer: {text: Hi}}
layers:
"""
        + "".join(f"  - {{id: instance_{i}, template: simple}}\n" for i in range(129))
    )
    with pytest.raises(ValueError, match="128 layers"):
        load_scene(tmp_path, "scene.yaml")


def test_post_expansion_schema_validation_and_duplicate_names(tmp_path):
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  wrong:
    parameters: {width: {default: '{{ 32 }}'}}
    layer: {group: {width: !param width, height: 32, layers: []}}
layers: [{id: x, template: wrong}]
"""
    )
    # Runtime Jinja cannot turn a static-schema field into a dynamic one.
    with pytest.raises(vol.Invalid, match="dimensions"):
        load_scene(tmp_path, "scene.yaml")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  group:
    layer:
      group:
        width: 32
        height: 32
        layers: [{id: child, text: Hi}, {id: child, text: There}]
layers: [{id: parent, template: group}]
"""
    )
    with pytest.raises(ValueError, match="unique"):
        load_scene(tmp_path, "scene.yaml")


async def test_real_ha_includes_nested_scopes_conditions_and_updates(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "label.yaml").write_text("""
label:
  parameters:
    text: {default: '{{ title }}'}
  layer:
    text: '{{ text }}'
    text_style: {size: 8}
    layout: {top: 8}
""")
    (tmp_path / "badge.yaml").write_text("""
badge:
  parameters:
    entity: {}
    color: {default: red}
    title: {default: '{{ states(entity) }}'}
  layer:
    conditions:
      - condition: template
        value_template: "{{ not is_state(entity, 'unavailable') }}"
    group:
      width: 24
      height: 32
      layers:
        - id: label
          template: label
        - id: bar
          shape: rectangle
          shape_style: {width: 24, height: 8, fill: '{{ color }}'}
          layout: {top: 24}
""")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates: [!include label.yaml, !include badge.yaml]
layers:
  - id: left
    template: badge
    parameters: {entity: sensor.left}
    layout: {left: 16}
    conditions:
      - condition: state
        entity_id: input_boolean.show
        state: 'on'
  - id: right
    template: badge
    parameters: {entity: sensor.right, color: blue}
    layout: {left: 48}
"""
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Templates",
        unique_id="scene.yaml",
        data={"name": "Templates", "scene_file": "scene.yaml"},
        options={"debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.left", "10")
    hass.states.async_set("sensor.right", "20")
    hass.states.async_set("input_boolean.show", "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success, str(c.last_exception)
    assert {
        "sensor.left",
        "sensor.right",
        "input_boolean.show",
    } <= c._dependencies.entities
    assert len(c.scene["layers"][0]["conditions"]) == 2
    image = Image.open(BytesIO(c.data.content))
    assert image.getpixel((16, 24)) == (255, 0, 0, 255)
    assert image.getpixel((48, 24)) == (0, 0, 255, 255)
    first = c.data.content
    hass.states.async_set("sensor.left", "99")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data.content != first
    hass.states.async_set("sensor.left", "unavailable")
    await hass.async_block_till_done(wait_background_tasks=True)
    image = Image.open(BytesIO(c.data.content))
    assert image.getpixel((16, 24))[3] == 0
    assert image.getpixel((48, 24)) == (0, 0, 255, 255)
    hass.states.async_set("sensor.left", "11")
    hass.states.async_set("input_boolean.show", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert Image.open(BytesIO(c.data.content)).getpixel((16, 24))[3] == 0
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_component_slots_and_library_list_conflicts(tmp_path):
    (tmp_path / "slot.yaml").write_text("- {id: custom, text: Custom}\n")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates:
  - component:
      parameters:
        parts: {default: [{id: default, icon: 'mdi:home'}]}
      layer:
        group: {width: 32, height: 32, layers: !param parts}
  - component: {layer: {text: Should not win}}
layers:
  - id: a
    template: component
  - id: b
    template: component
    parameters: {parts: !include slot.yaml}
"""
    )
    a, b = load_scene(tmp_path, "scene.yaml")["layers"]
    assert a["group"]["layers"][0]["id"] == "a/default"
    assert b["group"]["layers"][0]["id"] == "b/custom"
    assert b["group"]["layers"][0]["text"] == "Custom"


def test_template_and_parameter_depth_limits():
    library = {}
    for i in range(9):
        library[f"t{i}"] = {
            "layer": {
                "group": {
                    "width": 1,
                    "height": 1,
                    "layers": [{"id": "child", "template": f"t{i + 1}"}],
                }
            }
        }
    library["t9"] = {"layer": {"text": "Hi"}}
    with pytest.raises(ValueError, match="8 expansion levels"):
        expand_templates(
            {"templates": library, "layers": [{"id": "x", "template": "t0"}]}
        )
    with pytest.raises(ValueError, match="64 names"):
        TemplateExpander(
            {
                "t": {
                    "parameters": {f"p{i}": {} for i in range(65)},
                    "layer": {"text": "Hi"},
                }
            }
        )


def test_template_merge_includes_stay_confined(tmp_path):
    root = tmp_path / "config"
    root.mkdir()
    (tmp_path / "outside.yaml").write_text(LIBRARY)
    (root / "scene.yaml").write_text(
        HEADER
        + """
templates: !include ../outside.yaml
layers: [{id: x, template: label}]
"""
    )
    with pytest.raises(ValueError, match="inside the configuration"):
        load_scene(root, "scene.yaml")


async def test_documented_multi_file_demo_and_library_reload(hass, tmp_path):
    from pathlib import Path
    from shutil import copytree

    hass.config.config_dir = str(tmp_path)
    example = Path(__file__).parents[1] / "examples/component-library"
    copytree(example, tmp_path / "components-demo")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Components",
        unique_id="components-demo/scene.yaml",
        data={"name": "Components", "scene_file": "components-demo/scene.yaml"},
        options={"debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("light.demo_office", "on", {"brightness": 128})
    hass.states.async_set("light.demo_kitchen", "on", {"brightness": 255})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success, str(c.last_exception)
    assert [x["id"] for x in c.scene["layers"]] == ["office", "kitchen"]
    image = Image.open(BytesIO(c.data.content))
    assert image.getpixel((60, 113)) == (34, 204, 170, 255)
    assert image.getpixel((300, 113)) == (255, 204, 0, 255)
    assert {"light.demo_office", "light.demo_kitchen"} <= c._dependencies.entities
    # Reload rereads shared nested includes, not stale expanded template definitions.
    path = tmp_path / "components-demo/components/light-badge.yaml"
    path.write_text(path.read_text().replace("#ffcc00", "#ff00ff"))
    await hass.services.async_call(DOMAIN, "reload", {}, blocking=True)
    assert c.last_update_success, str(c.last_exception)
    image = Image.open(BytesIO(c.data.content))
    assert image.getpixel((60, 113)) == (34, 204, 170, 255)
    assert image.getpixel((300, 113)) == (255, 0, 255, 255)
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_expansion_bounds_repeated_empty_list_aliases():
    # A small YAML alias graph must not expand into unbounded empty list work.
    layers = []
    for _ in range(8):
        layers = [layers] * 4
    with pytest.raises(ValueError, match="4096 visited items"):
        expand_templates({"templates": {}, "layers": layers})


def test_merge_list_directory_library_and_parameter_map_yaml_merges(tmp_path):
    (tmp_path / "definitions").mkdir()
    (tmp_path / "shared.yaml").write_text(
        "size: {default: 12}\ncolor: {default: red}\n"
    )
    (tmp_path / "definitions/a.yaml").write_text("""
- label:
    parameters:
      <<: !include ../shared.yaml
      color: {default: blue}
    layer:
      text: Hi
      text_style: {size: !param size, color: '{{ color }}'}
""")
    (tmp_path / "definitions/b.yaml").write_text("- icon: {layer: {icon: 'mdi:fan'}}\n")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
templates: !include_dir_merge_list definitions
layers: [{id: label, template: label}, {id: icon, template: icon}]
"""
    )
    first, second = load_scene(tmp_path, "scene.yaml")["layers"]
    assert first["text_style"]["size"] == 12
    assert first["variables"]["color"] == "blue"
    assert second["icon"] == "mdi:fan"
