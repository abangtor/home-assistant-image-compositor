"""Scene management buttons, available even if the first render failed."""

from homeassistant.components.button import ButtonEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory

from .entity import scene_device_info


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([SceneButton(entry, action) for action in ("render", "reload")])


class SceneButton(ButtonEntity):
    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, entry, action):
        self.entry = entry
        self.action = action
        self._attr_translation_key = action
        self._attr_unique_id = f"{entry.entry_id}_{action}"
        self._attr_device_info = scene_device_info(entry)
        self._attr_icon = (
            "mdi:refresh" if action == "reload" else "mdi:image-sync-outline"
        )

    async def async_press(self):
        coordinator = self.entry.runtime_data
        if self.action == "reload":
            coordinator.reload_scene = True
        coordinator.force_render = True
        await coordinator.async_refresh()
        if not coordinator.last_update_success:
            raise HomeAssistantError(str(coordinator.last_exception))
