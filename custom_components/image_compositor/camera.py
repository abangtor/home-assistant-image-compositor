"""Still-image camera exposing the same cached compositor output."""

import asyncio

from aiohttp import web
from homeassistant.components.camera import Camera
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_OUTPUT_FORMAT, CONTENT_TYPES
from .entity import scene_device_info, versioned_picture_url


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
        self.coordinator.output_entities.add(self.entity_id)
        await super().async_added_to_hass()

    async def async_will_remove_from_hass(self) -> None:
        await super().async_will_remove_from_hass()
        self.coordinator.output_entities.discard(self.entity_id)

    @property
    def entity_picture(self):
        return versioned_picture_url(super().entity_picture, self.coordinator.data)

    @property
    def available(self):
        return self.coordinator.scene_available and self.coordinator.data is not None

    @property
    def extra_state_attributes(self):
        frame = self.coordinator.data
        return {
            "last_rendered": frame.updated_at.isoformat() if frame else None,
            "render_time": self.coordinator.data.render_time
            if self.coordinator.data
            else None,
            "render_error": str(self.coordinator.last_exception)
            if self.coordinator.last_exception
            else None,
        }

    async def async_camera_image(self, width=None, height=None):
        """Return cached camera-resolution bytes without rendering."""
        frame = self.coordinator.data
        return frame.content_for("camera") if frame and self.available else None

    async def handle_async_mjpeg_stream(self, request):
        """Push changed cached frames immediately for camera_view: live.

        Send every frame twice: browsers can buffer the latest MJPEG frame until
        the next boundary, which otherwise leaves a quiet floorplan one change
        behind. This does not advertise HLS/RTSP/WebRTC or trigger extra renders.
        """
        changed = asyncio.Event()
        self.coordinator._stream_events.add(changed)
        unsubscribe = self.coordinator.async_add_listener(changed.set)
        response = web.StreamResponse(
            headers={
                "Content-Type": "multipart/x-mixed-replace; boundary=frameboundary",
                "Cache-Control": "no-store",
            }
        )
        try:
            await response.prepare(request)
            while not self.coordinator._stopped:
                changed.clear()
                frame = self.coordinator.data
                if frame is None or not self.available:
                    break
                content = frame.content_for("camera")
                part = (
                    (
                        f"--frameboundary\r\nContent-Type: {frame.content_type}\r\n"
                        f"Content-Length: {len(content)}\r\n\r\n"
                    ).encode()
                    + content
                    + b"\r\n"
                )
                await response.write(part)
                await response.write(part)
                try:
                    # Heartbeats detect disconnected clients even for static scenes.
                    await asyncio.wait_for(changed.wait(), timeout=15)
                except TimeoutError:
                    pass
        except ConnectionResetError:
            pass
        finally:
            unsubscribe()
            self.coordinator._stream_events.discard(changed)
        return response
