"""Image entity for cached RGBA PNG output."""

from datetime import datetime

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import CompositorConfigEntry


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CompositorConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a single image entity for the scene."""
    async_add_entities([CompositorImage(hass, entry)])


class CompositorImage(ImageEntity):
    """Serve only completed cached frames; never render in an HTTP request."""

    _attr_should_poll = False
    _attr_content_type = "image/png"
    _attr_icon = "mdi:layers-triple"

    def __init__(self, hass: HomeAssistant, entry: CompositorConfigEntry) -> None:
        """Initialize the entity."""
        super().__init__(hass)
        self._entry = entry
        self._attr_unique_id = entry.entry_id
        self._attr_name = entry.title

    @property
    def available(self) -> bool:
        """Remain unavailable until a real rendered frame exists."""
        return self._entry.runtime_data.frame is not None

    @property
    def image_last_updated(self) -> datetime | None:
        """Return the cached frame's timestamp."""
        frame = self._entry.runtime_data.frame
        return frame.updated_at if frame else None

    async def async_image(self) -> bytes | None:
        """Return cached PNG bytes, or no image in this skeleton."""
        frame = self._entry.runtime_data.frame
        return frame.png if frame else None
