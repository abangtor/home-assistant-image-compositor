"""Lifecycle and reload/render actions for Image Compositor."""

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import CONF_ENTITY_TYPE, DOMAIN
from .coordinator import CompositorCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

type CompositorConfigEntry = ConfigEntry[CompositorCoordinator]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register actions once; omit entry_id to target all loaded scenes."""

    async def handle_action(call: ServiceCall):
        entries = [
            entry
            for entry in hass.config_entries.async_entries(DOMAIN)
            if entry.state is ConfigEntryState.LOADED
            and (
                not call.data.get("entry_id") or entry.entry_id == call.data["entry_id"]
            )
        ]
        if not entries:
            raise HomeAssistantError("No matching loaded Image Compositor scene")
        for entry in entries:
            coordinator = entry.runtime_data
            if call.service == "reload":
                coordinator.reload_scene = True
            coordinator.force_render = True
            await coordinator.async_refresh()
            if not coordinator.last_update_success:
                raise HomeAssistantError(str(coordinator.last_exception))

    for service in ("reload", "render"):
        hass.services.async_register(
            DOMAIN,
            service,
            handle_action,
            schema=vol.Schema({vol.Optional("entry_id"): str}),
        )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> bool:
    """Load and render; initial errors create an unavailable, recoverable entity."""
    selected = Platform(entry.options.get(CONF_ENTITY_TYPE, "image"))
    registry = er.async_get(hass)
    other = "camera" if selected == Platform.IMAGE else "image"
    if old_entity := registry.async_get_entity_id(other, DOMAIN, entry.entry_id):
        registry.async_remove(old_entity)
    coordinator = entry.runtime_data = CompositorCoordinator(hass, entry)
    coordinator.platforms = [selected, Platform.BUTTON]
    await coordinator.async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, coordinator.platforms)
    coordinator.start()
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> bool:
    """Unload entities; entry unload callbacks stop subscriptions and worker output."""
    return await hass.config_entries.async_unload_platforms(
        entry, entry.runtime_data.platforms
    )


async def async_reload_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> None:
    """Apply UI option changes through the normal unload/setup lifecycle."""
    await hass.config_entries.async_reload(entry.entry_id)
