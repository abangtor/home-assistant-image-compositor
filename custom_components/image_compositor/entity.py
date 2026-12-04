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
