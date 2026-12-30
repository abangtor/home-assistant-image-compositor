"""Condition bypass applies recursively without bypassing validation/availability."""

from io import BytesIO

import pytest
import voluptuous as vol
import yaml
from homeassistant.exceptions import HomeAssistantError
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.coordinator import async_prepare_scene
from custom_components.image_compositor.scene import load_scene, validate_scene
from custom_components.image_compositor.scene_export import prepare_export


def scene(debug=False):
    hidden = [{"condition": "template", "value_template": "{{ false }}"}]
    return {
        "version": 1,
        "canvas": {"width": 16, "height": 16},
        "debug_show_all": debug,
        "layers": [
            {
                "id": "parent",
                "conditions": hidden,
                "group": {
                    "width": 16,
                    "height": 16,
                    "layers": [
                        {
                            "id": "child",
                            "conditions": hidden,
                            "shape": "rectangle",
                            "shape_style": {
                                "width": 16,
                                "height": 16,
                                "fill": "#ff0000",
                            },
                        }
                    ],
                },
            }
        ],
    }


async def setup(hass, tmp_path, data, ui=False):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text(yaml.safe_dump(data))
    e = MockConfigEntry(
        domain=DOMAIN,
        title="Debug",
        data={"name": "Debug", "scene_file": "scene.yaml"},
        options={
            "entity_types": ["image", "camera"],
            "debounce_ms": 0,
            "debug_show_all": ui,
        },
    )
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return e


@pytest.mark.parametrize(
    "yaml_flag,ui,shown",
    [
        (False, False, False),
        (True, False, True),
        (False, True, True),
        (True, True, True),
    ],
)
async def test_recursive_pixel_visibility(hass, tmp_path, yaml_flag, ui, shown):
    e = await setup(hass, tmp_path, scene(yaml_flag), ui)
    c = e.runtime_data
    assert c.last_update_success
    pixel = (
        Image.open(BytesIO(c.data.content_for("image")))
        .convert("RGBA")
        .getpixel((8, 8))
    )
    assert pixel == ((255, 0, 0, 255) if shown else (0, 0, 0, 0))


async def test_reload_disables_debug(hass, tmp_path):
    e = await setup(hass, tmp_path, scene(True))
    c = e.runtime_data
    (tmp_path / "scene.yaml").write_text(yaml.safe_dump(scene(False)))
    c.reload_scene = True
    await c.async_refresh()
    assert not Image.open(BytesIO(c.data.content)).getchannel("A").getbbox()


async def test_runtime_condition_not_evaluated_and_availability_retained(
    hass, tmp_path
):
    data = scene(True)
    data["layers"][0]["conditions"][0]["value_template"] = "{{ 1 / 0 }}"
    e = await setup(hass, tmp_path, data)
    assert e.runtime_data.last_update_success
    assert e.runtime_data.data is not None
    data["availability_template"] = "{{ false }}"
    (tmp_path / "scene.yaml").write_text(yaml.safe_dump(data))
    c = e.runtime_data
    c.reload_scene = True
    await c.async_refresh()
    assert not c.scene_available
    assert hass.states.get("image.debug").state == "unavailable"


@pytest.mark.parametrize("invalid", ["true", "false", 0, 1, [], {}, None])
def test_strict_boolean(invalid):
    with pytest.raises(vol.Invalid):
        validate_scene(scene(invalid))


async def test_invalid_condition_still_rejected(hass, tmp_path):
    data = scene(True)
    data["layers"][0]["conditions"] = [{"condition": "nonsense"}]
    (tmp_path / "scene.yaml").write_text(yaml.safe_dump(data))
    hass.config.config_dir = str(tmp_path)
    with pytest.raises(HomeAssistantError):
        await async_prepare_scene(hass, "scene.yaml")


def test_include_export(tmp_path):
    data = scene()
    del data["debug_show_all"]
    (tmp_path / "debug.yaml").write_text("debug_show_all: true\n")
    (tmp_path / "scene.yaml").write_text(
        yaml.safe_dump(data) + "<<: !include debug.yaml\n"
    )
    assert load_scene(tmp_path, "scene.yaml")["debug_show_all"] is True
    _, exported = prepare_export(tmp_path, "scene.yaml", [], {}, {})
    assert yaml.safe_load(exported["text"])["debug_show_all"] is True


async def test_options_checkbox_persists(hass):
    e = MockConfigEntry(domain=DOMAIN, data={}, options={})
    e.add_to_hass(hass)
    form = await hass.config_entries.options.async_init(e.entry_id)
    assert form["data_schema"]({})["debug_show_all"] is False
    form = await hass.config_entries.options.async_configure(
        form["flow_id"], {"debug_show_all": True}
    )
    result = await hass.config_entries.options.async_configure(form["flow_id"], {})
    assert result["data"]["debug_show_all"] is True


@pytest.mark.parametrize("ui", [False, True])
async def test_private_editor_preview_uses_debug_without_mutation(hass, tmp_path, ui):
    from copy import deepcopy

    from custom_components.image_compositor.editor import resolve_editor_snapshot

    e = MockConfigEntry(domain=DOMAIN, data={}, options={"debug_show_all": ui})
    candidate = validate_scene(scene(not ui))
    original = deepcopy(candidate)
    snapshot, _ = await resolve_editor_snapshot(
        hass, e, candidate, tmp_path / "scene.yaml", {}
    )
    assert snapshot["layers"][0]["id"] == "parent"
    assert snapshot["layers"][0]["group"]["layers"][0]["id"] == "child"
    assert candidate == original
