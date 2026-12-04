"""Focused include behavior and confinement regressions."""

import pytest
import voluptuous as vol
import yaml

from custom_components.image_compositor import yaml_loader
from custom_components.image_compositor.scene import load_scene

HEADER = "version: 1\ncanvas: {width: 32, height: 32}\n"


def test_nested_include_and_schema(tmp_path):
    (tmp_path / "parts/styles").mkdir(parents=True)
    (tmp_path / "scene.yaml").write_text(
        HEADER + "layers: !include parts/layers.yaml\n"
    )
    (tmp_path / "parts/layers.yaml").write_text("- !include icon.yaml\n")
    (tmp_path / "parts/icon.yaml").write_text(
        "id: hall\nicon: mdi:lightbulb\nicon_style: !include styles/hall.yaml\n"
    )
    (tmp_path / "parts/styles/hall.yaml").write_text(
        "color: '#ffc107'\nbackground_opacity: 0.5\n"
    )
    scene = load_scene(tmp_path, "scene.yaml")
    assert scene["layers"][0]["icon"] == "mdi:lightbulb"
    assert scene["layers"][0]["icon_style"]["color"] == "#ffc107"
    assert scene["layers"][0]["icon_style"]["background_opacity"] == 0.5
    # Schema validation remains in force after include expansion.
    (tmp_path / "parts/icon.yaml").write_text("id: invalid\n")
    with pytest.raises(vol.Invalid, match="exactly one"):
        load_scene(tmp_path, "scene.yaml")


def test_directory_includes_are_sorted_and_typed(tmp_path):
    root = tmp_path / "parts"
    (root / "nested").mkdir(parents=True)
    (root / "a.yaml").write_text("- {id: a, icon: 'mdi:home'}\n")
    (root / "nested/b.yml").write_text("- {id: b, icon: 'mdi:fan'}\n")
    (root / "secrets.yaml").write_text("!unsupported secret\n")
    (root / ".hidden.yaml").write_text("!unsupported hidden\n")
    (tmp_path / "scene.yaml").write_text(
        HEADER + "layers: !include_dir_merge_list parts\n"
    )
    assert [x["id"] for x in load_scene(tmp_path, "scene.yaml")["layers"]] == ["a", "b"]
    reader = yaml_loader.SceneYamlReader(tmp_path)
    (tmp_path / "list.yaml").write_text("!include_dir_list parts\n")
    assert len(reader.read(tmp_path / "list.yaml")) == 2
    (tmp_path / "named.yaml").write_text("!include_dir_named parts\n")
    named = yaml_loader.SceneYamlReader(tmp_path).read(tmp_path / "named.yaml")
    assert list(named) == ["a", "b"]
    (root / "a.yaml").write_text("color: red\nsize: 16\n")
    (root / "nested/b.yml").write_text("color: blue\nopacity: 0.5\n")
    (tmp_path / "merge.yaml").write_text("!include_dir_merge_named parts\n")
    merged = yaml_loader.SceneYamlReader(tmp_path).read(tmp_path / "merge.yaml")
    assert merged == {"color": "blue", "size": 16, "opacity": 0.5}
    with pytest.raises(ValueError, match="requires a list"):
        load_scene(tmp_path, "scene.yaml")
    (root / "nested/a.yaml").write_text("value: duplicate\n")
    with pytest.raises(ValueError, match="Duplicate"):
        yaml_loader.SceneYamlReader(tmp_path).read(tmp_path / "named.yaml")


def test_include_cycles_escapes_and_unsafe_tags(tmp_path):
    root = tmp_path / "config"
    root.mkdir()
    outside = tmp_path / "outside.yaml"
    outside.write_text("private: no\n")
    file = root / "scene.yaml"
    # Include support is not installed into the global safe loader.
    with pytest.raises(yaml.constructor.ConstructorError):
        yaml.safe_load("!include outside.yaml")
    for target in ("../outside.yaml", str(outside)):
        file.write_text(f"!include {target}\n")
        with pytest.raises(ValueError, match="inside the configuration"):
            load_scene(root, "scene.yaml")
    (root / "escape.yaml").symlink_to(outside)
    file.write_text("!include escape.yaml\n")
    with pytest.raises(ValueError, match="inside the configuration"):
        load_scene(root, "scene.yaml")
    file.write_text("!include circular.yaml\n")
    (root / "circular.yaml").write_text("!include scene.yaml\n")
    with pytest.raises(ValueError, match="Circular YAML include"):
        load_scene(root, "scene.yaml")
    file.write_text("!include missing.yaml\n")
    with pytest.raises(FileNotFoundError):
        load_scene(root, "scene.yaml")
    for tag in ("!secret token", "!env_var SECRET", "!!python/object:os.system {}"):
        file.write_text(tag)
        with pytest.raises(ValueError, match="Invalid YAML"):
            load_scene(root, "scene.yaml")


def test_include_resource_budgets(tmp_path, monkeypatch):
    file = tmp_path / "scene.yaml"
    (tmp_path / "part.yaml").write_text("a: b\n")
    file.write_text("x: !include part.yaml\ny: !include part.yaml\n")
    monkeypatch.setattr(yaml_loader, "MAX_TOTAL_BYTES", file.stat().st_size + 6)
    with pytest.raises(ValueError, match="total budget"):
        yaml_loader.SceneYamlReader(tmp_path).read(file)
    monkeypatch.setattr(yaml_loader, "MAX_TOTAL_BYTES", 4096)
    monkeypatch.setattr(yaml_loader, "MAX_DOCUMENTS", 2)
    with pytest.raises(ValueError, match="documents"):
        yaml_loader.SceneYamlReader(tmp_path).read(file)
    monkeypatch.setattr(yaml_loader, "MAX_DOCUMENTS", 256)
    monkeypatch.setattr(yaml_loader, "MAX_DEPTH", 1)
    with pytest.raises(ValueError, match="document levels"):
        yaml_loader.SceneYamlReader(tmp_path).read(file)
    monkeypatch.setattr(yaml_loader, "MAX_DEPTH", 16)
    monkeypatch.setattr(yaml_loader, "MAX_DOCUMENT_BYTES", 4)
    with pytest.raises(ValueError, match="exceeds 1 MiB"):
        yaml_loader.SceneYamlReader(tmp_path).read(file)


def test_reported_root_merge_and_nested_style_merge(tmp_path):
    (tmp_path / "res/styles").mkdir(parents=True)
    (tmp_path / "res/styles/base.yaml").write_text("color: blue\nsize: 24\n")
    (tmp_path / "res/floorplan-base.yaml").write_text("""
version: 99
canvas: {width: 999, height: 999}
variables:
  first: 2
  second: '{{ first + 1 }}'
layers:
  - id: hall
    icon: mdi:lightbulb
    icon_style:
      <<: !include styles/base.yaml
      color: red
""")
    # Exact layout/order from the reported error: merge after explicit local keys.
    (tmp_path / "floorplan.yaml").write_text("""
version: 1
canvas:
  width: 1038
  height: 584
  background: '#00000000'
<<: !include res/floorplan-base.yaml
""")
    scene = load_scene(tmp_path, "floorplan.yaml")
    assert scene["version"] == 1
    assert scene["canvas"] == {"width": 1038, "height": 584, "background": "#00000000"}
    assert list(scene["variables"]) == ["first", "second"]
    assert scene["layers"][0]["icon_style"]["size"] == 24
    assert scene["layers"][0]["icon_style"]["color"] == "red"


def test_multiple_merge_includes_and_layer_list_includes(tmp_path):
    (tmp_path / "base.yaml").write_text(
        "variables: {winner: first}\nlayers: [{id: ignored, icon: 'mdi:home'}]\n"
    )
    (tmp_path / "other.yaml").write_text("variables: {winner: second}\n")
    (tmp_path / "lights.yaml").write_text(
        "- {id: light_a, icon: 'mdi:lightbulb'}\n"
        "- {id: light_b, icon: 'mdi:lightbulb'}\n"
    )
    (tmp_path / "icons.yaml").write_text("- {id: fan, icon: 'mdi:fan'}\n")
    (tmp_path / "single.yaml").write_text("id: door\nicon: mdi:door\n")
    # Both merge-list spellings, mixed with existing local YAML merge aliases.
    for merges in (
        "<<: [!include base.yaml, !include other.yaml]\n",
        "<<:\n  - !include base.yaml\n  - !include other.yaml\n",
    ):
        (tmp_path / "scene.yaml").write_text(
            HEADER
            + merges
            + """
layers:
  - !include lights.yaml
  - !include icons.yaml
  - !include single.yaml
  - &local {id: local, icon: 'mdi:home'}
  - {<<: *local, id: local_override}
"""
        )
        scene = load_scene(tmp_path, "scene.yaml")
        assert scene["variables"]["winner"] == "first"
        assert [layer["id"] for layer in scene["layers"]] == [
            "light_a",
            "light_b",
            "fan",
            "door",
            "local",
            "local_override",
        ]
    # An included list of mappings also works directly as a merge source.
    (tmp_path / "merge-list.yaml").write_text(
        "- variables: {winner: first}\n- layers: []\n"
    )
    (tmp_path / "scene.yaml").write_text(HEADER + "<<: !include merge-list.yaml\n")
    assert load_scene(tmp_path, "scene.yaml")["variables"]["winner"] == "first"


def test_merge_include_safety_and_flat_layer_limits(tmp_path):
    root = tmp_path / "config"
    root.mkdir()
    file = root / "scene.yaml"
    (tmp_path / "outside.yaml").write_text("layers: []\n")
    file.write_text(HEADER + "<<: !include ../outside.yaml\n")
    with pytest.raises(ValueError, match="inside the configuration"):
        load_scene(root, "scene.yaml")
    file.write_text(HEADER + "<<: !include loop.yaml\n")
    (root / "loop.yaml").write_text("<<: !include scene.yaml\n")
    with pytest.raises(ValueError, match="Circular YAML include"):
        load_scene(root, "scene.yaml")
    for invalid in ("scalar", "- 1\n- 2", "- {layers: []}\n- invalid"):
        (root / "bad.yaml").write_text(invalid)
        file.write_text(HEADER + "<<: !include bad.yaml\n")
        with pytest.raises(ValueError, match="expected a mapping"):
            load_scene(root, "scene.yaml")
    file.write_text(HEADER + "layers: &loop [*loop]\n")
    with pytest.raises(vol.Invalid, match="Circular layer list"):
        load_scene(root, "scene.yaml")
    file.write_text(HEADER + "layers: " + "[" * 17 + "]" * 17)
    with pytest.raises(vol.Invalid, match="nesting levels"):
        load_scene(root, "scene.yaml")
    file.write_text(
        HEADER
        + "layers: ["
        + ",".join(f"{{id: layer_{i}, icon: 'mdi:home'}}" for i in range(129))
        + "]"
    )
    with pytest.raises(vol.Invalid, match="128 layers"):
        load_scene(root, "scene.yaml")

    file.write_text(
        HEADER + "layers: [[{id: duplicate, icon: 'mdi:home'}], "
        "[{id: duplicate, icon: 'mdi:fan'}]]"
    )
    with pytest.raises(ValueError, match="unique"):
        load_scene(root, "scene.yaml")
    file.write_text(HEADER + "layers: []\nvariables: &self {<<: *self}\n")
    with pytest.raises(ValueError, match="circular YAML merge alias"):
        load_scene(root, "scene.yaml")


async def test_two_full_scene_includes_render_base_and_icons(hass, tmp_path):
    from io import BytesIO

    from PIL import Image
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    from custom_components.image_compositor.const import DOMAIN

    hass.config.config_dir = str(tmp_path)
    (tmp_path / "res").mkdir()
    Image.new("RGBA", (1038, 584), "red").save(tmp_path / "base.png")
    (tmp_path / "res/floorplan-base.yaml").write_text("""
version: 1
canvas: {width: 10, height: 10}
variables:
  base_opacity: 1
  palette: {shared: first, base_only: 1}
watch_entities: [light.base, light.shared]
layers:
  - id: base
    source: base.png
    opacity: '{{ base_opacity }}'
""")
    (tmp_path / "res/floorplan-icons-overlay-base.yaml").write_text("""
version: 1
variables:
  icon_color: '#00ff00'
  palette: {shared: second, icon_only: 2}
watch_entities: [light.shared, light.icons]
layers:
  - id: icon
    icon: mdi:square
    icon_style:
      size: 32
      padding: 0
      shape: none
      color: '{{ icon_color }}'
    layout: {left: '75%', top: '50%'}
""")
    # Exact user configuration, including filenames and dimensions.
    (tmp_path / "floorplan.yaml").write_text("""
version: 1
canvas:
  width: 1038
  height: 584
  background: '#00000000'
<<:
  - !include res/floorplan-base.yaml
  - !include res/floorplan-icons-overlay-base.yaml
""")
    entry = MockConfigEntry(
        domain=DOMAIN, title="Combined", data={"scene_file": "floorplan.yaml"}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success, str(c.last_exception)
    assert [layer["id"] for layer in c.scene["layers"]] == ["base", "icon"]
    assert c.scene["variables"]["palette"] == {
        "shared": "first",
        "base_only": 1,
        "icon_only": 2,
    }
    assert c.scene["watch_entities"] == ["light.base", "light.shared", "light.icons"]
    image = Image.open(BytesIO(c.data.content))
    assert image.size == (1038, 584)
    assert image.getpixel((0, 0)) == (255, 0, 0, 255)
    assert image.getpixel((778, 292)) == (0, 255, 0, 255)
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_scene_composition_local_overrides_and_style_isolation(tmp_path):
    (tmp_path / "first.yaml").write_text("""
variables: {x: first, palette: {a: 1, shared: first}}
watch_entities: [light.first]
layers: [{id: first, icon: 'mdi:home'}]
""")
    (tmp_path / "second.yaml").write_text("""
variables: {y: second, palette: {b: 2, shared: second}}
watch_entities: [light.second, light.first]
layers: [{id: second, icon: 'mdi:fan'}]
""")
    (tmp_path / "scene.yaml").write_text(
        HEADER
        + """
<<: [!include first.yaml, !include second.yaml]
variables: {palette: {shared: local}, z: local}
watch_entities: [light.extra]
"""
    )
    scene = load_scene(tmp_path, "scene.yaml")
    assert [x["id"] for x in scene["layers"]] == ["first", "second"]
    assert scene["variables"] == {
        "x": "first",
        "palette": {"a": 1, "b": 2, "shared": "local"},
        "y": "second",
        "z": "local",
    }
    assert list(scene["variables"]) == ["x", "palette", "y", "z"]
    assert scene["watch_entities"] == ["light.first", "light.second", "light.extra"]
    # Local layers explicitly replace the composed defaults, preserving 0.3.2 behavior.
    with (tmp_path / "scene.yaml").open("a") as stream:
        stream.write("layers: [{id: local, icon: 'mdi:star'}]\n")
    assert [x["id"] for x in load_scene(tmp_path, "scene.yaml")["layers"]] == ["local"]
    # Ordinary style mappings retain standard shallow YAML behavior.
    (tmp_path / "style.yaml").write_text("""
a: &a {palette: {a: 1}}
b: &b {palette: {b: 2}}
style: {<<: [*a, *b]}
""")
    data = yaml_loader.SceneYamlReader(tmp_path).read(tmp_path / "style.yaml")
    assert data["style"] == {"palette": {"a": 1}}
    # Duplicated IDs across composed scene fragments must fail, not silently drop one.
    (tmp_path / "scene.yaml").write_text(
        HEADER + "<<: [!include first.yaml, !include first.yaml]\n"
    )
    with pytest.raises(ValueError, match="unique"):
        load_scene(tmp_path, "scene.yaml")
