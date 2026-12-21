"""Lifecycle and reload/render actions for Image Compositor."""

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN
from .coordinator import CompositorCoordinator
from .editor import remove_unused_panel, setup_panel, unload_panel, websocket_editor
from .outputs import OUTPUT_TYPES, selected_outputs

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

    websocket_api.async_register_command(hass, websocket_editor)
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
    selected = selected_outputs(entry.options)
    registry = er.async_get(hass)
    for domain in OUTPUT_TYPES:
        entity_id = registry.async_get_entity_id(domain, DOMAIN, entry.entry_id)
        if entity_id is None:
            continue
        entity = registry.async_get(entity_id)
        if domain not in selected and entity.disabled_by is None:
            registry.async_update_entity(
                entity_id, disabled_by=er.RegistryEntryDisabler.INTEGRATION
            )
        elif (
            domain in selected
            and entity.disabled_by is er.RegistryEntryDisabler.INTEGRATION
        ):
            registry.async_update_entity(entity_id, disabled_by=None)
    coordinator = entry.runtime_data = CompositorCoordinator(hass, entry)
    coordinator.platforms = [
        *(Platform(domain) for domain in selected),
        Platform.BUTTON,
    ]
    coordinator.start()
    await coordinator.async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, coordinator.platforms)
    await setup_panel(hass, entry)
    entry.async_on_unload(lambda: unload_panel(hass, entry))
    entry.async_on_unload(entry.add_update_listener(async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> bool:
    """Unload entities; entry unload callbacks stop subscriptions and worker output."""
    return await hass.config_entries.async_unload_platforms(
        entry, entry.runtime_data.platforms
    )


async def async_reload_entry(hass: HomeAssistant, entry: CompositorConfigEntry) -> None:
    """Apply UI option changes through the normal unload/setup lifecycle."""
    # Updating options must not briefly unregister the active sidebar route:
    # HA navigates away as soon as its panel disappears, even if setup restores it.
    panel = hass.data.setdefault(DOMAIN + "_editor", {})
    panel["reloads"] = panel.get("reloads", 0) + 1
    try:
        await hass.config_entries.async_reload(entry.entry_id)
    finally:
        panel["reloads"] -= 1
        remove_unused_panel(hass)
