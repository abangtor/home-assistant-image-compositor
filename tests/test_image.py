"""A compact end-to-end HA lifecycle and state/template/reload test."""

from datetime import timedelta
from io import BytesIO

from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.image_compositor.const import DOMAIN


async def test_render_updates_reload_and_unload(hass, tmp_path, freezer):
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
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.last_update_success
