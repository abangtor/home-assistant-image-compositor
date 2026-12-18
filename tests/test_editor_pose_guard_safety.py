"""Independent pose-cache substitution and asset/source/settings race checks."""

from copy import deepcopy
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import handle_editor, render_pose
from custom_components.image_compositor.layout_editor import ENABLED


async def pose_entry(hass, root):
    hass.config.config_dir = str(root)
    Image.new("RGBA", (4, 4), "red").save(root / "asset.png")
    (root / "scene.yaml").write_text(
        """version: 1
canvas: {width: 40, height: 20}
animation: {duration: 1, fps: 4, loop: false}
layers:
  - id: moving
    animate: {left: {from: 10, to: 30}}
    layout: {left: 10, top: 10}
    group:
      width: 8
      height: 8
      layers:
        - id: child
          source: asset.png
          layout: {left: 4, top: 4, width: 4}
"""
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Pose safety",
        unique_id="scene.yaml",
        data={"name": "Pose safety", "scene_file": "scene.yaml"},
        options={ENABLED: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await handle_editor(hass, {"action": "get", "entry_id": entry.entry_id})
    return entry, model


async def choose(hass, entry, model, index):
    entry.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": "preview_pose",
            "entry_id": entry.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "pose_frame": index,
        },
    )


async def save_pose(hass, entry, model, index):
    entry.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": "save_properties",
            "entry_id": entry.entry_id,
            "layer_id": "child",
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "expected_geometry_revision": model["geometry_revision"],
            "canvas_edit": True,
            "pose_frame": index,
            "properties": {"left": "55%"},
        },
    )


async def test_invalid_pose_selection_keeps_last_accepted_pose(hass, tmp_path):
    entry, model = await pose_entry(hass, tmp_path)
    accepted = await choose(hass, entry, model, 1)
    cached = deepcopy(entry.runtime_data._editor_pose)
    options = deepcopy(dict(entry.options))
    for bad in (-1, 4, True, 1.5, 120):
        with pytest.raises((HomeAssistantError, ValueError, TypeError)):
            await choose(hass, entry, model, bad)
        assert entry.runtime_data._editor_pose == cached
        assert dict(entry.options) == options
    assert accepted["model"]["geometry_revision"] == cached["token"]


async def test_pose_token_cannot_be_reused_for_another_frame(hass, tmp_path):
    entry, model = await pose_entry(hass, tmp_path)
    first = (await choose(hass, entry, model, 1))["model"]
    options = deepcopy(dict(entry.options))
    with pytest.raises(HomeAssistantError):
        await save_pose(hass, entry, first, 2)
    await choose(hass, entry, model, 2)
    with pytest.raises(HomeAssistantError):
        await save_pose(hass, entry, first, 1)
    assert dict(entry.options) == options


async def test_changed_picture_invalidates_pose_without_writing_settings(
    hass, tmp_path
):
    entry, model = await pose_entry(hass, tmp_path)
    pose = (await choose(hass, entry, model, 2))["model"]
    options, frame = deepcopy(dict(entry.options)), entry.runtime_data.data
    source = (tmp_path / "scene.yaml").read_bytes()
    Image.new("RGBA", (4, 4), "blue").save(tmp_path / "asset.png")
    with pytest.raises(HomeAssistantError, match="artwork/geometry changed"):
        await save_pose(hass, entry, pose, 2)
    assert dict(entry.options) == options and entry.runtime_data.data is frame
    assert (tmp_path / "scene.yaml").read_bytes() == source


@pytest.mark.parametrize("change", ["source", "settings"])
async def test_pose_worker_race_does_not_replace_accepted_cache(hass, tmp_path, change):
    entry, model = await pose_entry(hass, tmp_path)
    await choose(hass, entry, model, 1)
    c = entry.runtime_data
    cached = deepcopy(c._editor_pose)
    original = dict(entry.options)

    def changed(*args):
        result = render_pose(*args)
        if change == "source":
            path = tmp_path / "scene.yaml"
            path.write_text(path.read_text().replace("width: 40", "width: 41"))
        else:
            hass.loop.call_soon_threadsafe(
                lambda: hass.config_entries.async_update_entry(
                    entry, options={**entry.options, "quality": 82}
                )
            )
        return result

    with patch(
        "custom_components.image_compositor.editor.render_pose", side_effect=changed
    ):
        with pytest.raises(HomeAssistantError):
            await choose(hass, entry, model, 2)
    assert c._editor_pose == cached
    expected = {**original, "quality": 82} if change == "settings" else original
    assert dict(entry.options) == expected
