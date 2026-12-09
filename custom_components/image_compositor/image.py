"""Native image entity serving cached encoded images through HA's image proxy."""

from datetime import datetime

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import CompositorConfigEntry
from .const import CONF_OUTPUT_FORMAT, CONTENT_TYPES
from .coordinator import CompositorCoordinator
from .entity import animation_attributes, scene_device_info, versioned_picture_url


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CompositorConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up a single image entity for the scene."""
    async_add_entities([CompositorImage(hass, entry)])


class CompositorImage(CoordinatorEntity[CompositorCoordinator], ImageEntity):
    """Keep last good output available if a later render fails."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_content_type = "image/png"
    _attr_icon = "mdi:layers-triple"

    def __init__(self, hass: HomeAssistant, entry: CompositorConfigEntry) -> None:
        ImageEntity.__init__(self, hass)
        CoordinatorEntity.__init__(self, entry.runtime_data)
        self._attr_content_type = CONTENT_TYPES[
            entry.options.get(CONF_OUTPUT_FORMAT, "png")
        ]
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = scene_device_info(entry)

    async def async_added_to_hass(self) -> None:
        self.coordinator.output_entities.add(self.entity_id)
        await super().async_added_to_hass()

    async def async_will_remove_from_hass(self) -> None:
        await super().async_will_remove_from_hass()
        self.coordinator.output_entities.discard(self.entity_id)

    @property
    def content_type(self):
        frame = self.coordinator.data
        return frame.content_type_for("image") if frame else self._attr_content_type

    @property
    def entity_picture(self):
        return versioned_picture_url(super().entity_picture, self.coordinator.data)

    @property
    def available(self) -> bool:
        return self.coordinator.scene_available and self.coordinator.data is not None

    @property
    def image_last_updated(self) -> datetime | None:
        frame = self.coordinator.data
        return frame.updated_at if frame else None

    @property
    def extra_state_attributes(self):
        return {
            **animation_attributes(self.coordinator.data, "image"),
            "render_time": self.coordinator.data.render_time
            if self.coordinator.data
            else None,
            "render_error": str(self.coordinator.last_exception)
            if self.coordinator.last_exception
            else None,
        }

    async def async_image(self) -> bytes | None:
        frame = self.coordinator.data
        return frame.content_for("image") if frame and self.available else None
