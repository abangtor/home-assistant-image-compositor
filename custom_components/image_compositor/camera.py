"""Still-image camera exposing the same cached compositor output."""

from homeassistant.components.camera import Camera
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_OUTPUT_FORMAT, CONTENT_TYPES
from .entity import scene_device_info


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([CompositorCamera(entry)])


class CompositorCamera(CoordinatorEntity, Camera):
    """A still camera, not an RTSP/HLS/WebRTC video source."""

    _attr_has_entity_name = True
    _attr_name = None
    _attr_should_poll = False
    _attr_icon = "mdi:layers-triple"

    def __init__(self, entry):
        Camera.__init__(self)
        CoordinatorEntity.__init__(self, entry.runtime_data)
        self.content_type = CONTENT_TYPES[entry.options.get(CONF_OUTPUT_FORMAT, "png")]
        self._attr_unique_id = entry.entry_id
        self._attr_device_info = scene_device_info(entry)

    async def async_added_to_hass(self):
        self.coordinator.output_entity = self.entity_id
        await super().async_added_to_hass()

    @property
    def available(self):
        return self.coordinator.data is not None

    @property
    def extra_state_attributes(self):
        frame = self.coordinator.data
        return {
            "last_rendered": frame.updated_at.isoformat() if frame else None,
            "render_error": str(self.coordinator.last_exception)
            if self.coordinator.last_exception
            else None,
        }

    async def async_camera_image(self, width=None, height=None):
        """Return cached bytes at the configured canvas size, without rendering."""
        frame = self.coordinator.data
        return frame.content if frame else None
