"""Structural journals keep sources immutable and reject ambiguous replay."""

from copy import deepcopy
from types import SimpleNamespace

import pytest
import voluptuous as vol

from custom_components.image_compositor.scene import validate_scene
from custom_components.image_compositor.structure_editor import (
    STRUCTURE,
    apply_structure,
    duplicate_operation,
    operations,
    stored_operations,
)


def scene():
    return validate_scene(
        {
            "version": 1,
            "canvas": {"width": 100, "height": 50},
            "layers": [
                {"id": "a", "text": "A"},
                {
                    "id": "g",
                    "group": {
                        "width": 20,
                        "height": 10,
                        "layers": [{"id": "g/child", "text": "Child"}],
                    },
                },
                {"id": "b", "text": "B"},
            ],
        }
    )


def test_add_delete_reorder_nested_and_immutable_source():
    original = scene()
    before = deepcopy(original)
    original["_editor_source_revision"] = "keep"
    journal = [
        {"action": "add", "layer": {"id": "new", "text": "New"}, "parent": "g"},
        {"action": "move", "id": "new", "before": "g/child"},
        {"action": "delete", "id": "a"},
        {"action": "move", "id": "b", "before": "g"},
    ]
    result = apply_structure(original, journal)
    assert [n["id"] for n in result["layers"]] == ["b", "g"]
    assert [n["id"] for n in result["layers"][1]["group"]["layers"]] == [
        "new",
        "g/child",
    ]
    assert (
        original["layers"] == before["layers"]
        and result["_editor_source_revision"] == "keep"
    )


def test_duplicate_snapshot_remaps_descendants_and_rejects_collisions():
    source = scene()
    op = duplicate_operation(source, "g", "copy")
    assert op["layer"]["group"]["layers"][0]["id"] == "copy/child"
    result = apply_structure(source, [op])
    op["layer"]["group"]["layers"][0]["text"] = "Mutate"
    assert result["layers"][-1]["group"]["layers"][0]["text"] == "Child"
    with pytest.raises(ValueError, match="unique"):
        apply_structure(source, [duplicate_operation(source, "g", "a")])


@pytest.mark.parametrize(
    "op",
    [
        {"action": "move", "id": "a", "before": "g/child"},
        {"action": "move", "id": "a", "before": "a"},
        {"action": "delete", "id": "missing"},
        {"action": "add", "parent": "a", "layer": {"id": "x", "text": "Hi"}},
        {"action": "add", "layer": {"id": "a", "text": "duplicate"}},
        {"action": "add", "layer": {"id": "x", "text": "x", "source": "bad"}},
        {"action": "delete", "id": "a", "extra": 1},
        {"action": "add"},
    ],
)
def test_invalid_journal_never_modifies_input(op):
    source = scene()
    before = deepcopy(source)
    with pytest.raises((ValueError, vol.Invalid)):
        apply_structure(source, [op])
    assert source == before


def test_limits_cycles_and_scene_binding():
    with pytest.raises((ValueError, vol.Invalid)):
        operations([{"action": "delete", "id": "a"}] * 257)
    cycle = {}
    cycle["cycle"] = cycle
    with pytest.raises(ValueError, match="Circular"):
        operations([{"action": "add", "layer": cycle}])
    e = SimpleNamespace(
        data={"scene_file": "now.yaml"},
        options={
            STRUCTURE: {
                "scene_file": "old.yaml",
                "operations": [{"action": "delete", "id": "a"}],
            }
        },
    )
    assert stored_operations(e) == []
    e.options[STRUCTURE] = "broken"
    with pytest.raises(ValueError, match="Malformed"):
        stored_operations(e)


def test_reparent_preserves_ids_local_definitions_and_source():
    source = scene()
    before = deepcopy(source)
    result = apply_structure(
        source,
        [
            {
                "action": "reparent",
                "id": "g/child",
                "parent": None,
                "before": "b",
                "coordinates": "local",
            }
        ],
    )
    assert [n["id"] for n in result["layers"]] == ["a", "g", "g/child", "b"]
    assert result["layers"][1]["group"]["layers"] == []
    assert (
        result["layers"][2]["layout"]
        == source["layers"][1]["group"]["layers"][0]["layout"]
    )
    assert source == before
    result = apply_structure(
        source,
        [{"action": "reparent", "id": "a", "parent": "g", "coordinates": "local"}],
    )
    assert [n["id"] for n in result["layers"][0]["group"]["layers"]] == ["g/child", "a"]


@pytest.mark.parametrize(
    "op",
    [
        {"action": "reparent", "id": "g", "parent": "g", "coordinates": "local"},
        {"action": "reparent", "id": "g", "parent": "g/child", "coordinates": "local"},
        {"action": "reparent", "id": "a", "parent": "b", "coordinates": "local"},
        {"action": "reparent", "id": "a", "parent": "missing", "coordinates": "local"},
        {"action": "reparent", "id": "a", "parent": "g"},
        {"action": "reparent", "id": "a", "parent": None, "coordinates": "world"},
        {
            "action": "reparent",
            "id": "a",
            "parent": "g",
            "before": "b",
            "coordinates": "local",
        },
    ],
)
def test_reparent_rejects_cycles_scopes_and_implicit_modes(op):
    source = scene()
    before = deepcopy(source)
    with pytest.raises((ValueError, vol.Invalid)):
        apply_structure(source, [op])
    assert source == before
