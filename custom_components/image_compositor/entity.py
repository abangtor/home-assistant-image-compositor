"""Shared logical-device information for a configured image scene."""

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo

from .const import DOMAIN


def scene_device_info(entry):
    """Group the image and its management buttons without exposing file paths."""
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=entry.title,
        manufacturer="Image Compositor",
        model="YAML image scene",
        entry_type=DeviceEntryType.SERVICE,
    )


def versioned_picture_url(url, frame):
    """Invalidate browser/custom-card caches when a new frame is published."""
    if not url or frame is None:
        return url
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}v={int(frame.updated_at.timestamp() * 1_000_000)}"


def animation_attributes(frame, domain=None):
    """Shared animation metadata, without exposing cached image bytes."""
    timing = frame.frame_durations_ms if frame else ()
    duration = sum(timing) / 1000
    result = {
        "sequence_layers": frame.sequence_layers if frame else 0,
        "sequence_frames": frame.sequence_frames if frame else 0,
        "animated": bool(timing),
        "render_metrics": frame.render_metrics if frame else {},
        "animation_frames": len(timing) if timing else 1,
        "animation_duration": duration,
        "animation_fps": len(timing) / duration if timing else 0,
    }
    if domain:
        size = frame.output_sizes.get(domain) if frame else None
        result.update(
            output_width=size[0] if size else None,
            output_height=size[1] if size else None,
            encoded_bytes=len(frame.content_for(domain)) if frame else 0,
        )
    return result
