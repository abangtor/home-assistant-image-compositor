"""Saved editor storage inspection/removal never normalizes unselected entries."""

from copy import deepcopy
from types import SimpleNamespace

import pytest

from custom_components.image_compositor.layout_editor import LAYOUT, PROPERTIES
from custom_components.image_compositor.override_editor import (
    inspect_overrides,
    remove_overrides,
)


def stored(options):
    return SimpleNamespace(data={"scene_file": "scene.yaml"}, options=options)


def coordinator():
    return SimpleNamespace(
        editor_definitions={
            "room": {"id": "room", "variables": {}, "layout": {"left": 10, "top": 20}},
            "dynamic": {
                "id": "dynamic",
                "variables": {},
                "layout": {"left": "{{ x }}", "top": 10},
            },
        }
    )


def test_inspection_is_private_readonly_and_reports_statuses():
    e = stored(
        {
            LAYOUT: {
                "scene_file": "scene.yaml",
                "layers": {
                    "room": {"left": 30, "top": 40},
                    "dynamic": {"left": 20, "top": 10},
                    "gone": {"left": 5, "top": 5},
                },
            },
            PROPERTIES: {
                "scene_file": "old.yaml",
                "layers": {"room": {"left": "{{ x }}%"}},
            },
        }
    )
    before = deepcopy(e.options)
    result = inspect_overrides(e, coordinator())
    rows = result["groups"][0]["rows"]
    assert [r["status"] for r in rows] == [
        "applies when visible",
        "ignored dynamic position",
        "unknown root",
    ]
    assert result["groups"][1]["rows"][0]["status"] == "inactive binding"
    assert "{{ x }}%" in result["groups"][1]["rows"][0]["value"]
    assert e.options == before


def test_invalid_group_and_display_budget_are_bounded_but_removable():
    e = stored(
        {
            LAYOUT: {
                "scene_file": "scene.yaml",
                "layers": {"room": {"left": 20, "top": 30}, "bad": None},
            },
            PROPERTIES: {
                "scene_file": "scene.yaml",
                "layers": {
                    str(i): {"variables": {"x": "x" * 60000}} for i in range(130)
                },
            },
        }
    )
    result = inspect_overrides(e, coordinator())
    assert result["groups"][0]["rows"][0]["status"] == "ignored invalid group"
    assert result["groups"][0]["rows"][1]["status"] == "invalid"
    assert "Display budget" in str(result)
    assert len(str(result).encode()) < 300000
    assert all(r["removable"] for r in result["groups"][1]["rows"])


def test_surgical_removal_keeps_malformed_siblings_and_other_settings():
    e = stored(
        {
            "quality": 85,
            LAYOUT: {
                "scene_file": "old.yaml",
                "extra": "keep",
                "layers": {"bad": {"left": -1}, "keep": None},
            },
            PROPERTIES: "malformed",
        }
    )
    before = deepcopy(e.options)
    result = remove_overrides(e, [{"kind": "position", "layer_id": "bad"}], [])
    assert result[LAYOUT] == {
        "scene_file": "old.yaml",
        "extra": "keep",
        "layers": {"keep": None},
    }
    assert result[PROPERTIES] == "malformed" and result["quality"] == 85
    assert e.options == before
    assert remove_overrides(e, [], ["properties"])[LAYOUT] == before[LAYOUT]


@pytest.mark.parametrize(
    "targets,clear",
    [
        ([], []),
        ([{"kind": "position", "layer_id": "no"}], ["position"]),
        ([{"kind": "position", "layer_id": "missing"}], []),
        ([{"kind": "position", "layer_id": "room"}] * 2, []),
        ([], ["position"] * 2),
    ],
)
def test_failed_removals_are_atomic(targets, clear):
    e = stored(
        {
            LAYOUT: {
                "scene_file": "scene.yaml",
                "layers": {"room": {"left": 1, "top": 1}},
            }
        }
    )
    before = deepcopy(e.options)
    with pytest.raises(ValueError):
        remove_overrides(e, targets, clear)
    assert e.options == before


@pytest.mark.parametrize("value", [None, [], "wrong", {"layers": []}])
def test_malformed_groups_remain_clearable(value):
    e = stored({LAYOUT: value, "quality": 85})
    result = inspect_overrides(e, coordinator())["groups"][0]
    assert result["present"] and result["problem"]
    assert remove_overrides(e, [], ["position"]) == {"quality": 85}
