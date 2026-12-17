"""Existing-layer patches are bounded, schema validated and structurally isolated."""

from copy import deepcopy

import pytest
import voluptuous as vol

from custom_components.image_compositor.layout_editor import (
    apply_properties,
    property_values,
)
from custom_components.image_compositor.scene import validate_scene


def sample():
    return validate_scene(
        {
            "version": 1,
            "canvas": {"width": 100, "height": 50},
            "animation": {"duration": 1, "fps": 2},
            "layers": [
                {
                    "id": "room",
                    "group": {
                        "width": 20,
                        "height": 10,
                        "layers": [
                            {
                                "id": "room/child",
                                "shape": "rectangle",
                                "shape_style": {"width": 4, "height": 4, "fill": "red"},
                                "layout": {"left": "25%", "top": "50%"},
                            },
                            {"id": "sibling", "text": "Keep"},
                        ],
                    },
                },
                {"id": "other", "text": "Other"},
            ],
        }
    )


def test_nested_deep_merge_lists_unsets_and_legacy_precedence_preserve_sources():
    scene = sample()
    before = deepcopy(scene)
    patch = property_values(
        {
            "left": "60%",
            "fields": {
                "layout": {"left": "10%", "width": "80%"},
                "shape_style": {"fill": "blue"},
                "conditions": [],
            },
            "unset": [["shape_style", "stroke"]],
        }
    )
    result = apply_properties(scene, {"room/child": patch})
    child = result["layers"][0]["group"]["layers"][0]
    assert child["layout"]["left"] == "60%" and child["layout"]["width"] == "80%"
    assert child["shape_style"]["width"] == 4 and child["shape_style"]["fill"] == "blue"
    assert (
        result["layers"][0]["group"]["layers"][1]
        == before["layers"][0]["group"]["layers"][1]
    )
    assert result["layers"][1] == before["layers"][1] and scene == before


def test_content_conversion_and_map_replacement_before_merge():
    result = apply_properties(
        sample(),
        {
            "room/child": property_values(
                {
                    "unset": [["shape"], ["shape_style"]],
                    "fields": {"text": "Converted", "text_style": {"size": 10}},
                }
            )
        },
    )
    child = result["layers"][0]["group"]["layers"][0]
    assert child["text"] == "Converted" and "shape" not in child
    result = apply_properties(
        result,
        {
            "room/child": property_values(
                {"unset": [["text_style"]], "fields": {"text_style": {"color": "blue"}}}
            )
        },
    )
    assert result["layers"][0]["group"]["layers"][0]["text_style"]["size"] == 24


@pytest.mark.parametrize(
    "patch",
    [
        {"fields": {"id": "renamed"}},
        {"fields": {"group": {"layers": []}}},
        {"fields": {"template": "other"}},
        {"unset": [["id"]]},
        {"unset": [["group"]]},
        {"unset": [["group", "layers"]]},
        {"unset": [[]]},
        {"unset": [["x"] * 9]},
        {"fields": {"opacity": float("inf")}},
        {"fields": {"x": set()}},
        {"variables": {str(i): i for i in range(65)}},
    ],
)
def test_payload_rejects_identity_structure_and_non_json(patch):
    with pytest.raises((ValueError, vol.Invalid)):
        property_values(patch)


@pytest.mark.parametrize(
    "patch",
    [
        {"fields": {"unknown": 1}},
        {"fields": {"layout": None}},
        {"fields": {"group": {"width": 0}}},
        {"fields": {"shape_style": {"unknown": 1}}},
        {"fields": {"text": "conflicts"}},
    ],
)
def test_whole_scene_schema_rechecked(patch):
    with pytest.raises((ValueError, vol.Invalid)):
        apply_properties(sample(), {"room/child": property_values(patch)})


def test_variables_nested_json_unknown_ids_revision_and_circular_limits():
    scene = sample()
    scene["_editor_source_revision"] = "keep"
    result = apply_properties(
        scene,
        {
            "room/child": property_values({"variables": {"data": {"levels": [1, 2]}}}),
            "absent": property_values({"fields": {"text": "Ignored"}}),
        },
    )
    assert result["_editor_source_revision"] == "keep"
    assert result["layers"][0]["group"]["layers"][0]["variables"]["data"]["levels"] == [
        1,
        2,
    ]
    cycle = {}
    cycle["cycle"] = cycle
    with pytest.raises(ValueError, match="Circular"):
        property_values({"variables": cycle})


def test_patched_animation_requires_scene_timeline():
    scene = sample()
    scene.pop("animation")
    with pytest.raises(ValueError, match="animation settings"):
        apply_properties(
            scene,
            {
                "room/child": property_values(
                    {"fields": {"animate": {"rotation": {"from": 0, "to": 360}}}}
                )
            },
        )
