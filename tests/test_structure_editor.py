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


def compact(source, journal):
    from custom_components.image_compositor.structure_editor import compact_operations

    original, before = deepcopy(journal), deepcopy(source)
    result, stats = compact_operations(source, journal)
    assert source == before and journal == original
    assert apply_structure(source, result) == apply_structure(source, journal)
    assert len(result) <= len(journal)
    assert stats["bytes_after"] <= stats["bytes_before"]
    again, _ = compact_operations(source, result)
    assert again == result
    return result, stats


def test_compact_full_reorder_history_and_source_definitions_stay_live():
    source = scene()
    source["_editor_source_revision"] = "source-revision"
    journal = [{"action": "move", "id": "b", "before": "a"}] * 256
    result, stats = compact(source, journal)
    assert len(result) == 1 and stats["changed"]
    assert stats["operations_before"] == 256
    source["layers"][0]["text"] = '{{ states("sensor.room") }}'
    assert (
        apply_structure(source, result)["layers"][1]["text"]
        == '{{ states("sensor.room") }}'
    )
    assert (
        apply_structure(source, result)["_editor_source_revision"] == "source-revision"
    )


def test_compact_temporary_add_delete_lifetimes_to_empty_journal():
    journal = []
    for i in range(30):
        journal.extend(
            [
                {"action": "add", "layer": {"id": f"temp{i}", "text": "temporary"}},
                {"action": "delete", "id": f"temp{i}"},
            ]
        )
    result, stats = compact(scene(), journal)
    assert result == [] and stats["operations_after"] == 0


def test_compact_rescues_live_source_children_before_group_deletion():
    journal = [
        {"action": "reparent", "id": "g/child", "parent": None, "coordinates": "local"},
        {"action": "delete", "id": "g"},
        *[{"action": "move", "id": "b", "before": "a"}] * 20,
    ]
    result, _ = compact(scene(), journal)
    assert len(result) < len(journal)
    assert not any(op["action"] == "add" for op in result)
    source = scene()
    source["layers"][1]["group"]["layers"][0]["text"] = "Updated child"
    assert locate_text(apply_structure(source, result), "g/child") == "Updated child"


def locate_text(source, identifier):
    from custom_components.image_compositor.structure_editor import locate

    return locate(source["layers"], identifier)[2]["text"]


def test_compact_recreated_id_keeps_its_explicit_definition():
    journal = [
        {"action": "delete", "id": "a"},
        {"action": "add", "layer": {"id": "a", "text": "Replacement"}},
        *[{"action": "move", "id": "a", "before": "g"}] * 30,
    ]
    result, _ = compact(scene(), journal)
    assert len(result) < len(journal)
    assert any(op["action"] == "delete" and op["id"] == "a" for op in result)
    source = scene()
    source["layers"][0]["text"] = "Changed source"
    assert locate_text(apply_structure(source, result), "a") == "Replacement"


def test_compact_ancestry_inversion_and_added_group_preserve_local_definitions():
    source = scene()
    source["layers"][1]["group"]["layers"].append(
        {"id": "inner", "group": {"width": 10, "height": 10, "layers": []}}
    )
    source = validate_scene(source)
    journal = [
        {"action": "reparent", "id": "inner", "parent": None, "coordinates": "local"},
        {"action": "reparent", "id": "g", "parent": "inner", "coordinates": "local"},
        {
            "action": "add",
            "layer": {"id": "new", "group": {"width": 20, "height": 20, "layers": []}},
        },
        {"action": "reparent", "id": "a", "parent": "new", "coordinates": "local"},
        *[{"action": "move", "id": "b"}] * 30,
    ]
    result, _ = compact(source, journal)
    assert len(result) < len(journal)
    assert not any(
        op.get("layer", {}).get("id") in ("g", "inner", "a") for op in result
    )


def test_compact_never_expands_short_history_or_repairs_invalid_input():
    journal = [{"action": "add", "layer": {"id": "x", "text": "X"}}]
    result, stats = compact(scene(), journal)
    assert result == journal and not stats["changed"]
    from custom_components.image_compositor.structure_editor import compact_operations

    with pytest.raises(ValueError, match="target missing"):
        compact_operations(scene(), [{"action": "delete", "id": "missing"}])


def test_compact_randomized_nested_histories_are_equivalent():
    import random

    from custom_components.image_compositor.scene import walk_layers

    for seed in range(20):
        rng, original = random.Random(seed), scene()
        current, journal = original, []
        for step in range(35):
            nodes = [n for n, _ in walk_layers(current["layers"])]
            if not nodes or rng.random() < 0.25:
                op = {"action": "add", "layer": {"id": f"n{step}", "text": "New"}}
            else:
                node = rng.choice(nodes)
                if rng.random() < 0.15:
                    op = {"action": "delete", "id": node["id"]}
                else:
                    groups = [None] + [n["id"] for n in nodes if "group" in n]
                    op = {
                        "action": "reparent",
                        "id": node["id"],
                        "parent": rng.choice(groups),
                        "coordinates": "local",
                    }
                    if rng.random() < 0.5:
                        op = {
                            "action": "move",
                            "id": node["id"],
                            "before": rng.choice(nodes)["id"],
                        }
            try:
                candidate = apply_structure(current, [op])
            except (ValueError, vol.Invalid):
                continue
            current, journal = candidate, journal + [op]
        compact(original, journal)


def test_compact_normalizes_explicit_nested_child_lists_before_tracking_ids():
    journal = [
        {
            "action": "add",
            "layer": {
                "id": "addedgroup",
                "group": {
                    "width": 10,
                    "height": 10,
                    "layers": [[{"id": "addedchild", "text": "New child"}]],
                },
            },
        },
        *[{"action": "move", "id": "b", "before": "a"}] * 30,
    ]
    result, stats = compact(scene(), journal)
    assert stats["changed"] and len(result) < len(journal)


def test_compact_candidate_over_budget_keeps_original():
    from unittest.mock import patch

    from custom_components.image_compositor import structure_editor

    journal = [{"action": "move", "id": "b", "before": "a"}] * 20
    check = structure_editor.operations

    def checked(value):
        if (
            len(value) == 1
            and value[0].get("action") == "move"
            and "layer" not in value[0]
        ):
            # Simulate candidate replay failing a normal scene/journal resource guard.
            raise ValueError("candidate resource budget")
        return check(value)

    with patch.object(structure_editor, "operations", side_effect=checked):
        result, stats = structure_editor.compact_operations(scene(), journal)
    assert result == journal and not stats["changed"]
