"""UI setup for a future composited image scene."""

from pathlib import PurePosixPath
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.data_entry_flow import FlowResult

from .const import CONF_SCENE_FILE, DEFAULT_SCENE_FILE, DOMAIN


class ImageCompositorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Register scenes without reading or rendering their files in this skeleton."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Handle user setup."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = user_input[CONF_NAME].strip()
            raw_path = user_input[CONF_SCENE_FILE].strip()
            path = PurePosixPath(raw_path)
            if not name:
                errors[CONF_NAME] = "empty_name"
            if (
                not raw_path
                or path.is_absolute()
                or ".." in path.parts
                or "\\" in raw_path
                or ":" in raw_path
                or "\x00" in raw_path
                or path.suffix.lower() not in {".yaml", ".yml"}
            ):
                errors[CONF_SCENE_FILE] = "invalid_scene_file"
            if not errors:
                scene_file = path.as_posix()
                await self.async_set_unique_id(scene_file)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={CONF_NAME: name, CONF_SCENE_FILE: scene_file},
                )

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NAME, default="Floorplan"): str,
                    vol.Required(CONF_SCENE_FILE, default=DEFAULT_SCENE_FILE): str,
                }
            ),
            errors=errors,
        )
