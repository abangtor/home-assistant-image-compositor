"""Cached snapshots and paced playback of pre-rendered animation frames."""

import asyncio
from bisect import bisect_right
from itertools import accumulate

from aiohttp import web
from homeassistant.components.camera import Camera
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_OUTPUT_FORMAT, CONTENT_TYPES
from .entity import animation_attributes, scene_device_info, versioned_picture_url


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([CompositorCamera(entry)])


class CompositorCamera(CoordinatorEntity, Camera):
    """Cached frame camera, not an RTSP/HLS/WebRTC video source."""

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
    def content_type(self):
        coordinator = getattr(self, "coordinator", None)
        frame = coordinator.data if coordinator else None
        return (
            frame.content_type_for("camera") if frame else self._configured_content_type
        )

    @content_type.setter
    def content_type(self, value):
        self._configured_content_type = value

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
            **animation_attributes(frame, "camera"),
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
        """Push cached snapshots or play animation loops for camera_view: live.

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
        current = None
        epoch = 0
        loop = asyncio.get_running_loop()
        try:
            await response.prepare(request)
            while not self.coordinator._stopped:
                changed.clear()
                frame = self.coordinator.data
                if frame is None or not self.available:
                    break
                now = loop.time()
                if frame is not current:
                    current, epoch = frame, now
                delay = 15
                mime = frame.content_type_for("camera")
                if frame.camera_frames:
                    # Each viewer has a playback clock, never a rendering worker.
                    ends = tuple(accumulate(frame.frame_durations_ms))
                    elapsed = max(0, (now - epoch) * 1000)
                    phase = (
                        elapsed % ends[-1]
                        if frame.loop
                        else min(elapsed, ends[-1] - 0.001)
                    )
                    index = min(bisect_right(ends, phase), len(frame.camera_frames) - 1)
                    content = frame.camera_frames[index]
                    mime = "image/jpeg"
                    if frame.loop or elapsed < ends[-1]:
                        delay = max(0.001, (ends[index] - phase) / 1000)
                else:
                    content = frame.content_for("camera")
                part = (
                    (
                        f"--frameboundary\r\nContent-Type: {mime}\r\n"
                        f"Content-Length: {len(content)}\r\n\r\n"
                    ).encode()
                    + content
                    + b"\r\n"
                )
                await response.write(part)
                await response.write(part)
                try:
                    await asyncio.wait_for(changed.wait(), timeout=delay)
                except TimeoutError:
                    pass
        except ConnectionResetError:
            pass
        finally:
            unsubscribe()
            self.coordinator._stream_events.discard(changed)
        return response
