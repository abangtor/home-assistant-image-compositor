"""UI setup, validation and duplicate protection."""

import pytest
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN


async def test_form(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"


async def test_create_entry(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": " Floorplan ", "scene_file": "image_compositor/./floorplan.yaml"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Floorplan"
    assert result["data"] == {
        "name": "Floorplan",
        "scene_file": "image_compositor/floorplan.yaml",
    }
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "path",
    [
        "",
        "../scene.yaml",
        "/config/scene.yaml",
        "https://example.org/scene.yaml",
        "scene.json",
        "foo/../../scene.yaml",
        r"foo\scene.yaml",
    ],
)
async def test_invalid_scene_path(hass, path):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "Floorplan", "scene_file": path},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"scene_file": "invalid_scene_file"}


async def test_empty_name(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "  ", "scene_file": "scene.yaml"},
    )
    assert result["errors"] == {"name": "empty_name"}


async def test_duplicate(hass):
    MockConfigEntry(domain=DOMAIN, unique_id="scene.yaml", data={}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "Other name", "scene_file": "./scene.yaml"},
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
