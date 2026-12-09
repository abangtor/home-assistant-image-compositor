"""A compact end-to-end HA lifecycle and state/template/reload test."""

from datetime import timedelta
from io import BytesIO

import pytest
from homeassistant.components.camera import async_get_image as camera_image
from homeassistant.components.image import async_get_image as entity_image
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.image_compositor.const import DOMAIN


@pytest.mark.parametrize("outputs", [["image"], ["image", "camera"]])
async def test_render_updates_reload_and_unload(hass, tmp_path, freezer, outputs):
    hass.config.config_dir = str(tmp_path)
    Image.new("RGBA", (2, 2), (255, 0, 0, 255)).save(tmp_path / "red.png")
    scene = tmp_path / "scene.yaml"
    included = tmp_path / "included.yaml"
    included.write_text("""
version: 1
canvas: {width: 2, height: 2}
variables:
  light_entity: light.test
  level: "{{ (state_attr(light_entity, 'brightness') | float(0)) / 255 }}"
layers:
  - id: red
    source: red.png
    opacity: "{{ level }}"
    conditions:
      - condition: state
        entity_id: light.test
        state: 'on'
""")
    scene.write_text("!include included.yaml\n")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Floorplan",
        unique_id="scene.yaml",
        data={"name": "Floorplan", "scene_file": "scene.yaml"},
        options={"entity_types": outputs},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("light.test", "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    assert coordinator.last_update_success
    assert Image.open(BytesIO(coordinator.data.content)).getpixel((0, 0)) == (
        0,
        0,
        0,
        0,
    )
    assert hass.states.get("image.floorplan").state != "unavailable"
    # State change goes through the actual debounce listener and worker.
    hass.states.async_set("light.test", "on", {"brightness": 128})
    await hass.async_block_till_done()
    freezer.tick(timedelta(seconds=1))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done(wait_background_tasks=True)
    assert Image.open(BytesIO(coordinator.data.content)).getpixel((0, 0)) == (
        255,
        0,
        0,
        128,
    )
    assert coordinator.output_entities == {f"{domain}.floorplan" for domain in outputs}
    if "camera" in outputs:
        # Both authenticated proxies serve the very same cached render.
        rendered = coordinator.data
        image = await entity_image(hass, "image.floorplan")
        camera = await camera_image(hass, "camera.floorplan")
        assert image.content == camera.content == rendered.content
        assert coordinator.data is rendered
        assert (
            hass.states.get("camera.floorplan").attributes["last_rendered"]
            == rendered.updated_at.isoformat()
        )
    # Even broad templates must not feed output state changes back into rendering.
    coordinator._dependencies.all_states = True
    revision = coordinator._state_revision
    for entity_id in coordinator.output_entities:
        hass.bus.async_fire("state_changed", {"entity_id": entity_id})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert coordinator._state_revision == revision
    # Failed reload retains the last good image and records the error.
    previous = coordinator.data
    included.write_text("invalid: yaml")
    coordinator.reload_scene = True
    await coordinator.async_refresh()
    assert coordinator.data is previous
    assert not coordinator.last_update_success
    assert hass.states.get("image.floorplan").attributes["render_error"]
    # The real reload action recovers after fixing the YAML.
    included.write_text("""
version: 1
canvas: {width: 2, height: 2, background: '#00ff00ff'}
layers: []
""")
    await hass.services.async_call(
        DOMAIN, "reload", {"entry_id": entry.entry_id}, blocking=True
    )
    assert coordinator.last_update_success
    for domain in outputs:
        assert hass.states.get(f"{domain}.floorplan").attributes["render_error"] is None
    assert Image.open(BytesIO(coordinator.data.content)).getpixel((0, 0)) == (
        0,
        255,
        0,
        255,
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert coordinator._stopped
    assert not coordinator.output_entities
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.last_update_success


async def test_availability_and_independent_outputs(hass, tmp_path):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 80, height: 40}\nlayers: []\n"
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Floorplan",
        unique_id="scene.yaml",
        data={"name": "Floorplan", "scene_file": "scene.yaml"},
        options={
            "entity_types": ["image", "camera"],
            "image_width": 40,
            "camera_height": 10,
            "debounce_ms": 0,
            "availability_template": "{{ is_state('input_boolean.ready', 'on') }}",
        },
    )
    entry.add_to_hass(hass)
    hass.states.async_set("input_boolean.ready", "off")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.data is None
    assert "input_boolean.ready" in c._dependencies.entities
    assert hass.states.get("image.floorplan").state == "unavailable"
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    for domain, fetch, size in (
        ("image", entity_image, (40, 20)),
        ("camera", camera_image, (20, 10)),
    ):
        result = await fetch(hass, f"{domain}.floorplan")
        assert Image.open(BytesIO(result.content)).size == size
        assert (
            hass.states.get(f"{domain}.floorplan").attributes["render_time"]
            == c.data.render_time
        )
    previous = c.data
    hass.states.async_set("input_boolean.ready", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data is previous
    for domain, fetch in (("image", entity_image), ("camera", camera_image)):
        assert hass.states.get(f"{domain}.floorplan").state == "unavailable"
        with pytest.raises(HomeAssistantError):
            await fetch(hass, f"{domain}.floorplan")
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data is previous  # Availability restores even with a cached frame.
    assert hass.states.get("camera.floorplan").state == "idle"
    # Runtime errors fail closed, retain last good output, and can recover.
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "availability_template": "{{ 1 / 0 }}"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not entry.runtime_data.scene_available
    assert entry.runtime_data.availability_error
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert "availability_template" not in diagnostics["options"]
    hass.config_entries.async_update_entry(
        entry, options={**entry.options, "availability_template": ""}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("camera.floorplan").state == "idle"


async def test_reload_button_and_cached_refresh_clear_current_errors(hass, tmp_path):
    from unittest.mock import patch

    from homeassistant.exceptions import HomeAssistantError

    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    hass.config.config_dir = str(tmp_path)
    path = tmp_path / "scene.yaml"
    valid = "version: 1\ncanvas: {width: 2, height: 2}\nlayers: []\n"
    path.write_text(valid)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Recovery",
        unique_id="scene.yaml",
        data={"name": "Recovery", "scene_file": "scene.yaml"},
        options={"entity_types": ["image", "camera"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    previous = c.data
    updates = []
    unsubscribe = c.async_add_listener(lambda: updates.append(c.render_error))
    entry.async_on_unload(unsubscribe)
    # Changing failures must publish, but repeated identical failures must not spam.
    for broken in ("version: [invalid yaml", "not_a_scene: true", "not_a_scene: true"):
        path.write_text(broken)
        with pytest.raises(HomeAssistantError, match="Scene render failed"):
            await hass.services.async_call(
                "button",
                "press",
                {"entity_id": "button.recovery_reload_scene"},
                blocking=True,
            )
        assert c.data is previous
        for entity in ("image.recovery", "camera.recovery"):
            assert hass.states.get(entity).attributes["render_error"] == str(
                c.last_exception
            )
        assert (await async_get_config_entry_diagnostics(hass, entry))[
            "error_type"
        ] == "UpdateFailed"
    assert len(updates) == 2
    path.write_text(valid)
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.recovery_reload_scene"}, blocking=True
    )
    assert c.last_update_success
    for entity in ("image.recovery", "camera.recovery"):
        assert hass.states.get(entity).attributes["render_error"] is None
    assert (await async_get_config_entry_diagnostics(hass, entry))["error_type"] is None
    # Recovery can also return the identical cached frame: no new picture needed.
    previous = c.data
    with patch.object(
        c.renderer, "render", side_effect=ValueError("transient image error")
    ):
        await c.async_refresh()
    for entity in ("image.recovery", "camera.recovery"):
        assert (
            "transient image error"
            in hass.states.get(entity).attributes["render_error"]
        )
    await c.async_refresh()
    assert c.data is previous
    assert c.last_update_success
    for entity in ("image.recovery", "camera.recovery"):
        assert hass.states.get(entity).attributes["render_error"] is None
    assert (await async_get_config_entry_diagnostics(hass, entry))["error_type"] is None
