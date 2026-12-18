"""Multi-point tracks share bounded timing with layers, SVG and pose previews."""

from base64 import b64decode
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
import voluptuous as vol
from PIL import Image

from custom_components.image_compositor.animation import (
    TRACK,
    sample_layer,
    sample_track,
)
from custom_components.image_compositor.pose_editor import render_pose
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.resolution import project_scene
from custom_components.image_compositor.scene import validate_scene
from custom_components.image_compositor.svg_elements import SVG_ELEMENTS, sample
from custom_components.image_compositor.track_editor import endpoint_metadata


def track(values=(2, 14, 18), **extra):
    return TRACK(
        {
            "keyframes": [
                {"at": at, "value": value}
                for at, value in zip((0, 0.5, 1), values, strict=True)
            ],
            **extra,
        }
    )


def scene(loop=True, **animate):
    return validate_scene(
        {
            "version": 1,
            "canvas": {"width": 24, "height": 20},
            "animation": {"duration": 1, "fps": 4, "loop": loop},
            "layers": [
                {
                    "id": "dot",
                    "shape": "rectangle",
                    "shape_style": {"width": 2, "height": 2, "fill": "red"},
                    "layout": {"top": 10},
                    "animate": animate or {"left": track()},
                }
            ],
        }
    )


@pytest.mark.parametrize(
    "points",
    [
        [],
        [{"at": 0, "value": 1}],
        [{"at": 0.1, "value": 1}, {"at": 1, "value": 2}],
        [{"at": 0, "value": 1}, {"at": 0.9, "value": 2}],
        [{"at": 0, "value": 1}, {"at": 0, "value": 2}, {"at": 1, "value": 3}],
        [
            {"at": 0, "value": 1},
            {"at": 0.8, "value": 2},
            {"at": 0.3, "value": 3},
            {"at": 1, "value": 4},
        ],
        [{"at": n / 32, "value": n} for n in range(33)],
    ],
)
def test_invalid_point_arrays(points):
    with pytest.raises((ValueError, vol.Invalid)):
        TRACK({"keyframes": points})


@pytest.mark.parametrize(
    "at", [True, "0", "{{ 0 }}", None, float("nan"), float("inf"), -0.1]
)
def test_positions_are_strict_static_fractions(at):
    with pytest.raises((ValueError, vol.Invalid)):
        TRACK({"keyframes": [{"at": at, "value": 1}, {"at": 1, "value": 2}]})


def test_ambiguous_track_modes_and_invalid_easing_refused():
    for bad in (
        {"from": 0, "to": 1, "keyframes": track()["keyframes"]},
        {
            "keyframes": [
                {"at": 0, "value": 0, "easing": "{{ x }}"},
                {"at": 1, "value": 1},
            ]
        },
    ):
        with pytest.raises(vol.Invalid):
            TRACK(bad)


@pytest.mark.parametrize(
    "phase,expected", [(0, 2), (0.25, 8), (0.5, 14), (0.75, 16), (1, 18)]
)
def test_piecewise_values_and_boundaries(phase, expected):
    assert sample_track(track(), phase) == expected


def test_outgoing_easing_step_pingpong_and_input_isolation():
    t = track((0, 10, 20), easing="ease_in_out")
    t["keyframes"][0]["easing"] = "step"
    before = deepcopy(t)
    assert sample_track(t, 0.499) == 0
    assert sample_track(t, 0.5) == 10
    assert sample_track(t, 0.75) == pytest.approx(15)
    t["ping_pong"] = True
    assert sample_track(t, 0.25) == 10
    assert sample_track(t, 0.5) == 20
    assert sample_track(t, 0.75) == 10
    assert sample_track(t, 1) == 0
    t["ping_pong"] = False
    assert t == before
    old = TRACK({"from": 2, "to": 8, "easing": "step"})
    assert sample_track(old, 0.99) == 2 and sample_track(old, 1) == 8


@pytest.mark.parametrize(
    "prop,bad",
    [
        ("width", 0),
        ("width", 5000),
        ("opacity", 2),
        ("opacity", -1),
        ("saturation", 101),
        ("rotation", float("nan")),
        ("left", True),
    ],
)
def test_every_point_validated_even_when_unsampled(prop, bad):
    t = track((1, bad, 1))
    with pytest.raises(ValueError):
        sample_layer(
            {"layout": {}, "animate": {prop: t}}, 0, {"width": 100, "height": 100}
        )


def test_nested_projection_preserves_positions_and_easing_metadata():
    s = scene(width=track((2, 8, 4)), left=track(("10%", "70%", "90%")))
    before = deepcopy(s)
    small, _ = project_scene(s, {"image": (12, 10)}, True)
    assert small["layers"][0]["animate"]["width"]["keyframes"][1] == {
        "at": 0.5,
        "value": 4,
    }
    for phase in (0, 0.25, 0.5, 0.75, 1):
        a = sample_layer(s["layers"][0], phase, s["canvas"])
        b = sample_layer(small["layers"][0], phase, small["canvas"])
        assert b["layout"]["left"] == pytest.approx(a["layout"]["left"] / 2)
        assert b["layout"]["width"] == pytest.approx(a["layout"]["width"] / 2)
    assert s == before


@pytest.mark.parametrize("loop", [False, True])
def test_playback_and_frozen_pose_are_pixel_identical(tmp_path, loop):
    s = scene(loop)
    (tmp_path / "scene.yaml").write_text("version: 1")
    frame = SceneRenderer(tmp_path, tmp_path).render(s)
    decoded = Image.open(BytesIO(frame.content))
    assert decoded.n_frames == 4
    for index in range(4):
        decoded.seek(index)
        pose = render_pose(tmp_path, "scene.yaml", s, index)
        assert (
            decoded.convert("RGBA").tobytes()
            == Image.open(BytesIO(b64decode(pose["png"]))).convert("RGBA").tobytes()
        )
    data = endpoint_metadata(s["layers"][0], s["layers"][0], s["canvas"], 0.5)["left"]
    assert all(not c["supported"] and "inspector" in c["reason"] for c in data.values())


def test_invalid_middle_point_does_not_replace_successful_clip(tmp_path):
    s = scene(opacity=track((1, 0.5, 1)))
    renderer = SceneRenderer(tmp_path, tmp_path)
    good = renderer.render(s)
    changed = deepcopy(s)
    changed["layers"][0]["animate"]["opacity"]["keyframes"][1] = {
        "at": 0.01,
        "value": 2,
    }
    with pytest.raises(ValueError):
        renderer.render(changed)
    assert renderer._frame is good


def test_svg_color_numeric_keyframes_and_invisible_point_validation():
    spec = SVG_ELEMENTS(
        {
            "rotor": {
                "animate": {
                    "fill": track(("red", "blue", "lime")),
                    "rotation": track((0, 90, 360)),
                }
            }
        }
    )["rotor"]
    values, _ = sample(spec, 0.5)
    assert values["fill"] == (0, 0, 255, 255) and values["rotation"] == 90
    assert sample(spec, 0.25)[0]["fill"] == (128, 0, 128, 255)
    spec["animate"]["rotation"]["keyframes"][1]["value"] = float("inf")
    with pytest.raises(ValueError):
        sample(spec, 0)


def test_svg_raster_width_uses_largest_middle_keyframe(tmp_path):
    from custom_components.image_compositor.svg import render_svg

    (tmp_path / "art.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        '<rect width="10" height="10" fill="red"/></svg>'
    )
    s = scene(width=track((2, 16, 4)))
    s["layers"][0].pop("shape")
    s["layers"][0].pop("shape_style")
    s["layers"][0]["source"] = "art.svg"
    with patch(
        "custom_components.image_compositor.renderer.render_svg", wraps=render_svg
    ) as loader:
        SceneRenderer(tmp_path, tmp_path).render(s)
    assert any(call.args[1] == 16 for call in loader.call_args_list)


def test_scene_point_budget_keeps_legacy_tracks_compatible():
    s = scene()
    points = [{"at": i / 9, "value": 1} for i in range(10)]
    s["layers"] = [
        {
            "id": f"x{i}",
            "shape": "rectangle",
            "shape_style": {"width": 1, "height": 1},
            "animate": {p: {"keyframes": points} for p in ("left", "top", "width")},
        }
        for i in range(70)
    ]
    with pytest.raises(ValueError, match="2048"):
        validate_scene(s)
    for layer in s["layers"]:
        layer["animate"] = {p: {"from": 1, "to": 2} for p in ("left", "top", "width")}
    assert len(validate_scene(s)["layers"]) == 70


async def test_inspector_conversion_jinja_dependencies_and_pose_guards(hass, tmp_path):
    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor_combined_features import combined_entry, guarded

    e, model = await combined_entry(hass, tmp_path)
    hass.states.async_set("sensor.endpoint", "90")
    before = (tmp_path / "scene.yaml").read_bytes()
    points = [
        {"at": 0, "value": 40},
        {"at": 0.5, "value": "{{ states('sensor.endpoint') | float }}"},
        {"at": 1, "value": 60},
    ]
    properties = {
        "fields": {"animate": {"left": {"keyframes": points}}},
        "unset": [["animate", "left", "from"], ["animate", "left", "to"]],
    }
    await guarded(hass, e, model, "parent", properties)
    await guarded(hass, e, model, "parent", properties, "save_properties")
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_set("sensor.endpoint", "100")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (
        e.runtime_data.editor_snapshot["layers"][0]["animate"]["left"]["keyframes"][1][
            "value"
        ]
        == 100
    )
    assert e.runtime_data.last_update_success
    assert (tmp_path / "scene.yaml").read_bytes() == before
    fresh = await handle_editor(hass, {"action": "get", "entry_id": e.entry_id})
    e.runtime_data._editor_preview_at = 0
    frozen = await handle_editor(
        hass,
        {
            "action": "preview_pose",
            "entry_id": e.entry_id,
            "expected_revision": fresh["revision"],
            "expected_state_revision": fresh["state_revision"],
            "pose_frame": 1,
        },
    )
    parent = frozen["model"]["object_tree"][0]
    assert parent["track_endpoints"]["left"]["to"]["supported"] is False


def test_svg_points_share_scene_budget():
    s = scene()
    points = [{"at": i / 31, "value": i} for i in range(32)]
    specs = {
        f"g{i}": {"animate": {"rotation": {"keyframes": points}}} for i in range(32)
    }
    s["layers"] = [
        {"id": f"svg{i}", "source": "art.svg", "svg_elements": specs} for i in range(2)
    ]
    assert len(validate_scene(s)["layers"]) == 2
    s["layers"].append({"id": "overflow", "source": "art.svg", "svg_elements": specs})
    with pytest.raises(ValueError, match="2048"):
        validate_scene(s)


def test_nested_keyframe_anchors_use_local_group_canvas(tmp_path):
    s = scene()
    s["layers"] = [
        {
            "id": "group",
            "layout": {"width": 24},
            "group": {
                "width": 20,
                "height": 20,
                "layers": [
                    {
                        "id": "child",
                        "shape": "rectangle",
                        "shape_style": {"width": 2, "height": 2},
                        "animate": {"left": track(("10%", "50%", "90%"))},
                    }
                ],
            },
        }
    ]
    s = validate_scene(s)
    (tmp_path / "scene.yaml").write_text("version: 1")
    pose = render_pose(tmp_path, "scene.yaml", s, 2)
    assert pose["geometry"]["child"]["anchor_left"] == 10


def test_keyframe_lists_load_across_nested_includes(tmp_path):
    from custom_components.image_compositor.scene import load_scene

    (tmp_path / "parts").mkdir()
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 24, height: 20}\n"
        "animation: {duration: 1, fps: 4}\nlayers: !include parts/layers.yaml\n"
    )
    (tmp_path / "parts/layers.yaml").write_text(
        "- id: icon\n  icon: mdi:fan\n  animate:\n    rotation: !include track.yaml\n"
    )
    (tmp_path / "parts/track.yaml").write_text(
        "easing: ease_in_out\nkeyframes: !include points.yaml\n"
    )
    (tmp_path / "parts/points.yaml").write_text(
        "- {at: 0, value: 0}\n- {at: 0.4, value: 90, easing: step}\n"
        "- {at: 1, value: 360}\n"
    )
    loaded = load_scene(tmp_path, "scene.yaml")
    t = loaded["layers"][0]["animate"]["rotation"]
    assert sample_track(t, 0.4) == 90
    assert sample_track(t, 0.9) == 90
    assert sample_track(t, 1) == 360
