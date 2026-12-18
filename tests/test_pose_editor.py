"""Frozen pose previews remain isolated and bind exact frame geometry to saves."""

from copy import deepcopy
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import handle_editor
from custom_components.image_compositor.layout_editor import ENABLED
from custom_components.image_compositor.pose_editor import render_pose
from custom_components.image_compositor.scene import validate_scene

SCENE = """version: 1
canvas: {width: 100, height: 60}
animation: {duration: 1, fps: 4, loop: false}
layers:
  - id: parent
    layout: {left: 20, top: 30, width: 40}
    animate: {left: {from: 20, to: 70}}
    group:
      width: 40
      height: 20
      layers:
        - id: child
          shape: rectangle
          shape_style: {width: 10, height: 4, fill: red}
"""


async def setup(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text(SCENE)
    e = MockConfigEntry(
        domain=DOMAIN,
        title="Pose",
        unique_id="pose",
        data={"name": "Pose", "scene_file": "scene.yaml"},
        options={ENABLED: True, "quality": 85},
    )
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return e


async def get(hass, e):
    return await handle_editor(hass, {"action": "get", "entry_id": e.entry_id})


async def freeze(hass, e, model, index):
    e.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": "preview_pose",
            "entry_id": e.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "pose_frame": index,
        },
    )


async def edit(hass, e, model, properties, identifier="child", save=False):
    e.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": "save_properties" if save else "preview_properties",
            "entry_id": e.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "expected_geometry_revision": model["geometry_revision"],
            "canvas_edit": True,
            "pose_frame": model["pose_frame"],
            "layer_id": identifier,
            "properties": properties,
        },
    )


async def test_frozen_animated_parent_child_edit_is_native_and_non_destructive(
    hass, tmp_path
):
    e = await setup(hass, tmp_path)
    model = await get(hass, e)
    options = deepcopy(dict(e.options))
    frame = e.runtime_data.data
    source = (tmp_path / "scene.yaml").read_bytes()
    frozen = await freeze(hass, e, model, 3)
    pose = frozen["model"]
    parent = pose["layers"][0]
    child = pose["object_tree"][0]["children"][0]
    assert pose["timeline"]["count"] == 4 and pose["pose_frame"] == 3
    assert parent["geometry"]["anchor_left"] == 70
    assert parent["geometry"]["native"] and child["geometry"]["native"]
    assert child["geometry"]["parent_left"] == 50
    assert child["pose_controls"] == ["move", "resize", "rotate"]
    assert parent["pose_controls"] == ["resize", "rotate"]
    assert dict(e.options) == options and e.runtime_data.data is frame
    await edit(hass, e, pose, {"left": "55%"})
    assert dict(e.options) == options and e.runtime_data.data is frame
    await edit(hass, e, pose, {"left": "55%"}, save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.last_update_success
    assert (tmp_path / "scene.yaml").read_bytes() == source


async def test_pose_selection_supersedes_old_tokens_and_tracked_base_writes_fail(
    hass, tmp_path
):
    e = await setup(hass, tmp_path)
    model = await get(hass, e)
    first = (await freeze(hass, e, model, 1))["model"]
    second = (await freeze(hass, e, model, 2))["model"]
    options = deepcopy(dict(e.options))
    with pytest.raises(HomeAssistantError, match="snapshot changed"):
        await edit(hass, e, first, {"left": "55%"}, save=True)
    with pytest.raises(HomeAssistantError, match="Tracked base"):
        await edit(hass, e, second, {"left": 35}, identifier="parent", save=True)
    assert dict(e.options) == options
    await get(hass, e)
    with pytest.raises(HomeAssistantError, match="snapshot changed"):
        await edit(hass, e, second, {"left": "55%"}, save=True)


@pytest.mark.parametrize("index", [-1, True, 1.5, 4, 120])
async def test_invalid_pose_never_changes_options_or_grants_token(
    hass, tmp_path, index
):
    e = await setup(hass, tmp_path)
    model = await get(hass, e)
    options = deepcopy(dict(e.options))
    with pytest.raises(ValueError, match="Pose frame"):
        await freeze(hass, e, model, index)
    assert dict(e.options) == options and not getattr(
        e.runtime_data, "_editor_pose", {}
    )


async def test_pose_state_change_during_render_cannot_replace_accepted_pose(
    hass, tmp_path
):
    e = await setup(hass, tmp_path)
    model = await get(hass, e)
    await freeze(hass, e, model, 1)
    accepted = deepcopy(e.runtime_data._editor_pose)

    def changed(*args):
        result = render_pose(*args)
        e.runtime_data._state_revision += 1
        return result

    with patch(
        "custom_components.image_compositor.editor.render_pose", side_effect=changed
    ):
        with pytest.raises(HomeAssistantError, match="snapshot changed"):
            await freeze(hass, e, model, 2)
    assert e.runtime_data._editor_pose == accepted


def test_pose_png_downscales_but_geometry_stays_native(tmp_path):
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 1200, "height": 100},
            "animation": {"duration": 1, "fps": 2},
            "layers": [
                {
                    "id": "x",
                    "shape": "rectangle",
                    "animate": {"left": {"from": 0, "to": 100}},
                    "shape_style": {"width": 10, "height": 10},
                }
            ],
        }
    )
    (tmp_path / "scene.yaml").write_text("# native pose test")
    result = render_pose(tmp_path, "scene.yaml", scene, 1)
    assert result["width"] == 1024 and result["height"] == 85
    assert (
        result["geometry"]["x"]["native"]
        and result["geometry"]["x"]["anchor_left"] == 50
    )


async def test_pose_artwork_mutation_rejects_stale_save_without_state_event(
    hass, tmp_path
):
    from PIL import Image

    e = await setup(hass, tmp_path)
    path = tmp_path / "scene.yaml"
    path.write_text(
        SCENE.replace(
            "shape: rectangle\n"
            "          shape_style: {width: 10, height: 4, fill: red}",
            "source: artwork.png",
        )
    )
    Image.new("RGBA", (10, 4), "red").save(tmp_path / "artwork.png")
    e.runtime_data.reload_scene = True
    await e.runtime_data.async_request_refresh()
    model = await get(hass, e)
    pose = (await freeze(hass, e, model, 2))["model"]
    options = deepcopy(dict(e.options))
    frame = e.runtime_data.data
    Image.new("RGBA", (10, 4), "blue").save(tmp_path / "artwork.png")
    with pytest.raises(HomeAssistantError, match="artwork/geometry changed"):
        await edit(hass, e, pose, {"left": "55%"}, save=True)
    assert dict(e.options) == options and e.runtime_data.data is frame


def test_explicit_pose_preserves_full_native_animation_budget(tmp_path):
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 1200, "height": 1200},
            "animation": {"duration": 4, "fps": 30},
            "layers": [
                {
                    "id": "x",
                    "shape": "rectangle",
                    "animate": {"rotation": {"from": 0, "to": 360}},
                }
            ],
        }
    )
    (tmp_path / "scene.yaml").write_text("# resource guard")
    with pytest.raises(ValueError, match="64 megapixels"):
        render_pose(tmp_path, "scene.yaml", scene, 0)


def test_explicit_pose_charges_full_svg_phase_source_budget(tmp_path):
    (tmp_path / "scene.yaml").write_text("# SVG source budget")
    (tmp_path / "large.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="2000" height="1000">'
        '<circle id="dot" cx="1000" cy="500" r="10"/></svg>'
    )
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 10, "height": 10},
            "animation": {"duration": 4, "fps": 30},
            "layers": [
                {
                    "id": "x",
                    "source": "large.svg",
                    "svg_elements": {
                        "dot": {"animate": {"rotation": {"from": 0, "to": 360}}}
                    },
                    "layout": {"width": "auto"},
                }
            ],
        }
    )
    with pytest.raises(ValueError, match="SVG samples exceed scene budgets"):
        render_pose(tmp_path, "scene.yaml", scene, 0)


async def test_pose_controls_include_tracks_added_by_saved_overrides(hass, tmp_path):
    from custom_components.image_compositor.layout_editor import PROPERTIES

    e = await setup(hass, tmp_path)
    hass.config_entries.async_update_entry(
        e,
        options={
            **e.options,
            PROPERTIES: {
                "scene_file": "scene.yaml",
                "layers": {
                    "child": {"fields": {"animate": {"width": {"from": 5, "to": 10}}}}
                },
            },
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await get(hass, e)
    pose = (await freeze(hass, e, model, 2))["model"]
    child = pose["object_tree"][0]["children"][0]
    assert child["pose_controls"] == ["move", "rotate"]
