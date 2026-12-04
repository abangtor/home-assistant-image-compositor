"""Lifecycle and cached output behavior; no real compositor yet."""

from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor import CompositorRuntime
from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.image import CompositorImage
from custom_components.image_compositor.renderer import RenderedFrame


async def test_setup_unload_and_reload(hass):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Floorplan",
        unique_id="scene.yaml",
        data={"name": "Floorplan", "scene_file": "scene.yaml"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    state = hass.states.get("image.floorplan")
    assert state is not None
    assert state.state == "unavailable"
    assert entry.runtime_data.frame is None
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    # HA keeps a restored unavailable state for registry-backed entities.
    assert hass.states.get("image.floorplan").attributes["restored"] is True
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("image.floorplan").state == "unavailable"


async def test_cached_frame(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="Floorplan", data={})
    entry.runtime_data = CompositorRuntime()
    entity = CompositorImage(hass, entry)
    assert not entity.available
    assert await entity.async_image() is None
    assert entity.image_last_updated is None
    stamp = dt_util.utcnow()
    # Deliberately opaque bytes: this test checks caching, not PNG rendering.
    entry.runtime_data.frame = RenderedFrame(png=b"cached-png", updated_at=stamp)
    assert entity.available
    assert entity.content_type == "image/png"
    assert await entity.async_image() == b"cached-png"
    assert entity.image_last_updated == stamp
