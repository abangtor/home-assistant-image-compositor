"""Effective exports preserve expressions, replay order and source bytes."""

from copy import deepcopy
from datetime import date

import pytest
import yaml

from custom_components.image_compositor.scene import load_scene, validate_scene
from custom_components.image_compositor.scene_export import export_yaml, prepare_export


def source(root):
    (root / "components.yaml").write_text(
        "card:\n  parameters: {label: {default: '{{ caption }}'}}\n"
        "  layer:\n    group:\n      width: 40\n      height: 20\n"
        "      layers: [{id: label, text: !param label}]\n"
    )
    (root / "layers").mkdir()
    (root / "layers" / "1.yaml").write_text(
        "- {id: room, template: card, layout: {left: 20, top: '30%'}}\n"
        "- {id: image, source: art/fan.svg, layout: {width: 10}}\n"
    )
    (root / "layers" / "2.yaml").write_text(
        "- {id: dynamic, text: Dynamic, layout: {left: '{{ x }}'}}\n"
        "- {id: deleted, text: Deleted}\n"
        "- {id: hidden, text: Hidden, conditions: [{condition: state, "
        "entity_id: light.visible, state: 'on'}]}\n"
    )
    (root / "s.yaml").write_text(
        "# Original comment\nversion: 1\ncanvas: {width: 100, height: 50}\n"
        "variables: {caption: '{{ states(\"sensor.temp\") }}', x: 10}\n"
        "templates: !include components.yaml\n"
        "layers: !include_dir_merge_list layers\n"
    )


def test_export_expands_files_components_and_saved_overrides_in_order(tmp_path):
    source(tmp_path)
    original = {p: p.read_bytes() for p in tmp_path.rglob("*.yaml")}
    operations = [
        {"action": "delete", "id": "deleted"},
        {"action": "add", "layer": {"id": "new", "text": "{{ caption }}"}},
        {"action": "reparent", "id": "image", "parent": "room", "coordinates": "local"},
        {"action": "move", "id": "new", "before": "room"},
    ]
    properties = {
        "room/label": {"fields": {"text_style": {"color": "red"}}},
        "new": {"left": "{{ x }}%"},
        "deleted": {"left": 5},
    }
    positions = {
        "room": {"left": 70, "top": 30},
        "hidden": {"left": 40, "top": 50},
        "image": {"left": 80, "top": 80},
        "dynamic": {"left": 80, "top": 80},
        "new": {"left": 80, "top": 80},
    }
    saved = deepcopy((operations, properties, positions))
    scene, result = prepare_export(
        tmp_path, "s.yaml", operations, properties, positions
    )
    loaded = validate_scene(yaml.safe_load(result["text"]))
    assert loaded == scene
    assert result["bytes"] == len(result["text"].encode())
    assert result["filename"] == "s-effective.yaml" and result["directory"] == "."
    assert result["counts"] == {
        "structural_operations": 4,
        "properties_applied": 2,
        "properties_ignored": 1,
        "positions_applied": 2,
        "positions_ignored": 3,
    }
    assert [n["id"] for n in scene["layers"]] == ["new", "room", "dynamic", "hidden"]
    room = scene["layers"][1]
    assert room["layout"]["left"] == "70%" and room["layout"]["top"] == "30%"
    assert room["group"]["layers"][0]["text"] == "{{ caption }}"
    assert room["group"]["layers"][0]["text_style"]["color"] == "red"
    assert room["group"]["layers"][1]["source"] == "art/fan.svg"
    assert scene["layers"][0]["layout"]["left"] == "{{ x }}%"
    assert scene["layers"][-1]["layout"]["left"] == "40%"
    assert scene["layers"][-1]["conditions"][0]["entity_id"] == "light.visible"
    assert "templates:" not in result["text"] and "!include" not in result["text"]
    assert "_editor_source_revision" not in result["text"]
    assert {p: p.read_bytes() for p in tmp_path.rglob("*.yaml")} == original
    assert (operations, properties, positions) == saved
    # Export can be loaded as a new scene without the original include files.
    (tmp_path / result["filename"]).write_text(result["text"])
    assert load_scene(tmp_path, result["filename"]) == scene


def test_export_root_merges_and_animation_stay_live(tmp_path):
    (tmp_path / "a.yaml").write_text(
        "layers: [{id: a, text: '{{ value }}', animate: {opacity: {from: 0, to: 1}}}]\n"
    )
    (tmp_path / "b.yaml").write_text("layers: [{id: b, text: Second}]\n")
    (tmp_path / "s.yaml").write_text(
        "version: 1\ncanvas: {width: 10, height: 10}\n"
        "animation: {duration: 1, fps: 24}\nvariables: {value: '{{ now() }}'}\n"
        "<<: [!include a.yaml, !include b.yaml]\n"
    )
    scene, result = prepare_export(tmp_path, "s.yaml", [], {}, {})
    assert [n["id"] for n in scene["layers"]] == ["a", "b"]
    assert scene["animation"]["fps"] == 24
    assert "{{ now() }}" in result["text"] and "{{ value }}" in result["text"]


@pytest.mark.parametrize("name", ["secrets.yaml", ".hidden.yaml", "raw.txt"])
def test_export_refuses_protected_source_documents(tmp_path, name):
    (tmp_path / name).write_text("layers: []\n")
    (tmp_path / "s.yaml").write_text(
        "version: 1\ncanvas: {width: 10, height: 10}\n" + f"<<: !include {name}\n"
    )
    with pytest.raises(ValueError, match="refuses"):
        prepare_export(tmp_path, "s.yaml", [], {}, {})


def test_export_safe_yaml_types_and_variable_order():
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 1, "height": 1},
            "variables": {
                "date": date(2026, 12, 17),
                "bool_string": "on",
                "zero_string": "01",
                "data": b"binary",
                "tags": {"a", "b"},
                "first": "1",
                "second": "{{ first }}",
            },
            "layers": [{"id": "label", "text": "Hello\n中文 🦀\n{{ second }}"}],
        }
    )
    text, _ = export_yaml(scene)
    result = yaml.safe_load(text)
    assert result == scene
    assert list(result["variables"]) == list(scene["variables"])
    assert "!!python" not in text


@pytest.mark.parametrize("value", [float("nan"), float("inf"), object(), (1, 2)])
def test_export_refuses_nonportable_values(value):
    with pytest.raises(ValueError):
        export_yaml({"variables": {"bad": value}})


def test_export_cycle_depth_item_and_document_limits():
    cyclic = []
    cyclic.append(cyclic)
    with pytest.raises(ValueError, match="circular"):
        export_yaml({"variables": {"cyclic": cyclic}})
    deep = []
    for _ in range(65):
        deep = [deep]
    with pytest.raises(ValueError, match="budget"):
        export_yaml({"variables": {"deep": deep}})
    with pytest.raises(ValueError, match="budget"):
        export_yaml({"variables": {"many": [0] * 100001}})
    with pytest.raises(ValueError, match="1 MiB"):
        export_yaml({"variables": {"huge": "中文" * 200000}})


def test_export_alias_expansion_cannot_evade_byte_limit():
    value = "x" * 600000
    with pytest.raises(ValueError, match="1 MiB"):
        export_yaml({"variables": {"first": [value], "second": [value]}})


def test_export_rejects_excessive_source_depth_before_copying(tmp_path):
    from unittest.mock import patch

    (tmp_path / "s.yaml").write_text(
        "version: 1\ncanvas: {width: 1, height: 1}\nlayers: []\n"
        + "variables: {deep: "
        + "[" * 70
        + "0"
        + "]" * 70
        + "}\n"
    )
    with patch(
        "custom_components.image_compositor.scene_export.apply_structure"
    ) as apply:
        with pytest.raises(ValueError, match="budget"):
            prepare_export(tmp_path, "s.yaml", [], {}, {})
        apply.assert_not_called()
