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
