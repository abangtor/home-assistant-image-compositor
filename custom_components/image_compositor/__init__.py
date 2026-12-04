"""Home Assistant lifecycle for Image Compositor."""

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .renderer import RenderedFrame

PLATFORMS = [Platform.IMAGE]


@dataclass(slots=True)
class CompositorRuntime:
    """Cached output; a future coordinator will own rendering and subscriptions."""

    frame: RenderedFrame | None = None


type CompositorConfigEntry = ConfigEntry[CompositorRuntime]


async def async_setup_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> bool:
    """Set up one scene. Scene loading/rendering is not implemented yet."""
    entry.runtime_data = CompositorRuntime()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> bool:
    """Unload the scene and its entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
