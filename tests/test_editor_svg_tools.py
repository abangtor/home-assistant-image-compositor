"""SVG inspection and reference plans require fresh admin scene metadata."""

from base64 import b64decode
from io import BytesIO

import pytest
from homeassistant.exceptions import HomeAssistantError
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import handle_editor
from custom_components.image_compositor.layout_editor import ENABLED


async def setup(hass, root):
    hass.config.config_dir = str(root)
    (root / "assets").mkdir()
    (root / "assets/art.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<path id="part" d="M0 0 L20 0 L20 20 Z" fill="red"/></svg>'
    )
    (root / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 40, height: 40}\n"
        "layers: [{id: art, source: assets/art.svg, layout: {width: 20}}]\n"
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Tools",
        unique_id="scene.yaml",
        data={"name": "Tools", "scene_file": "scene.yaml"},
        options={ENABLED: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await handle_editor(hass, {"action": "get", "entry_id": entry.entry_id})
    return entry, model


async def test_inspection_is_fresh_and_does_not_change_live_output(hass, tmp_path):
    entry, model = await setup(hass, tmp_path)
    original = entry.runtime_data.data.content
    args = {
        "action": "inspect_svg",
        "entry_id": entry.entry_id,
        "expected_revision": model["revision"],
        "expected_state_revision": model["state_revision"],
        "layer_id": "art",
    }
    report = await handle_editor(hass, args)
    assert report["ids"][0]["id"] == "part" and report["ids"][0]["path_data"]
    assert Image.open(BytesIO(b64decode(report["png"]))).size == (512, 512)
    assert entry.runtime_data.data.content == original
    with pytest.raises(HomeAssistantError):
        await handle_editor(hass, {**args, "expected_revision": "stale"})


async def test_refactor_requires_plan_confirmation_and_retains_original(hass, tmp_path):
    entry, model = await setup(hass, tmp_path)
    base = {
        "entry_id": entry.entry_id,
        "expected_revision": model["revision"],
        "asset_root": "scene_assets",
        "asset_folder": "",
        "asset_name": "art.svg",
        "asset_target": "new.svg",
    }
    inspected = await handle_editor(hass, {**base, "action": "inspect_asset"})
    base["asset_revision"] = inspected["asset_revision"]
    plan = await handle_editor(hass, {**base, "action": "refactor_asset_plan"})
    assert "_documents" not in plan and not (tmp_path / "assets/new.svg").exists()
    with pytest.raises(HomeAssistantError):
        await handle_editor(
            hass,
            {**base, "action": "refactor_asset_apply", "refactor_token": plan["token"]},
        )
    result = await handle_editor(
        hass,
        {
            **base,
            "action": "refactor_asset_apply",
            "refactor_token": plan["token"],
            "confirm_asset": True,
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert result["original_retained"]
    assert (tmp_path / "assets/art.svg").read_bytes() == (
        tmp_path / "assets/new.svg"
    ).read_bytes()
    assert "assets/new.svg" in (tmp_path / "scene.yaml").read_text()


async def test_floorplan_inspection_is_scene_sized_and_isolated(hass, tmp_path):
    entry, model = await setup(hass, tmp_path)
    coordinator = entry.runtime_data
    original = coordinator.data.content
    report = await handle_editor(
        hass,
        {
            "action": "inspect_svg",
            "entry_id": entry.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "layer_id": "art",
            "floorplan": True,
            "pose_frame": 0,
        },
    )
    assert report["source_space"] is False
    assert report["layer_id"] == "art" and report["pose_frame"] == 0
    assert Image.open(BytesIO(b64decode(report["png"]))).size == (40, 40)
    assert coordinator.data.content == original


async def test_global_refactor_registered_scopes_and_refreshed_helpers(hass, tmp_path):
    entry, model = await setup(hass, tmp_path)
    (tmp_path / "second.yaml").write_bytes((tmp_path / "scene.yaml").read_bytes())
    other = MockConfigEntry(
        domain=DOMAIN,
        title="Other",
        unique_id="second.yaml",
        data={"name": "Other", "scene_file": "second.yaml"},
        options={ENABLED: True},
    )
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    args = {
        "entry_id": entry.entry_id,
        "expected_revision": model["revision"],
        "asset_root": "scene_assets",
        "asset_folder": "",
        "asset_name": "art.svg",
        "asset_target": "new.svg",
        "refactor_global": True,
        "extended_refs": True,
    }
    info = await handle_editor(hass, {**args, "action": "inspect_asset"})
    args["asset_revision"] = info["asset_revision"]
    plan = await handle_editor(hass, {**args, "action": "refactor_asset_plan"})
    assert set(plan["scenes"]) == {"scene.yaml", "second.yaml"}
    assert len(plan["changes"]) == 2
    await handle_editor(
        hass,
        {
            **args,
            "action": "refactor_asset_apply",
            "confirm_asset": True,
            "refactor_token": plan["token"],
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "assets/new.svg" in (tmp_path / "second.yaml").read_text()
    assert other.runtime_data.last_update_success
    assert other.runtime_data.scene["layers"][0]["source"] == "assets/new.svg"
