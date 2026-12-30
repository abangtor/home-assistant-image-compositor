"""Validated scene setup, reconfiguration and rendering settings."""

from pathlib import Path, PurePosixPath
from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_NAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.exceptions import TemplateError
from homeassistant.helpers import selector
from homeassistant.helpers.template import Template

from .animation import durations
from .blank_scene import blank_scene, check_blank_target, create_blank_scene
from .const import (
    CONF_AVAILABILITY_TEMPLATE,
    CONF_CAMERA_HEIGHT,
    CONF_CAMERA_WIDTH,
    CONF_DEBOUNCE_MS,
    CONF_DEBUG_SHOW_ALL,
    CONF_ENTITY_TYPES,
    CONF_IMAGE_HEIGHT,
    CONF_IMAGE_WIDTH,
    CONF_JPEG_BACKGROUND,
    CONF_OUTPUT_FORMAT,
    CONF_PNG_COMPRESSION,
    CONF_QUALITY,
    CONF_REFRESH_INTERVAL,
    CONF_RENDER_AT_OUTPUT_RESOLUTION,
    CONF_SCENE_FILE,
    CONF_WEBP_LOSSLESS,
    DEFAULT_DEBOUNCE_MS,
    DEFAULT_PNG_COMPRESSION,
    DEFAULT_QUALITY,
    DEFAULT_REFRESH_INTERVAL,
    DEFAULT_SCENE_FILE,
    DOMAIN,
)
from .coordinator import async_prepare_scene
from .layout_editor import ENABLED
from .outputs import output_options, selected_outputs
from .renderer import output_size
from .scene import walk_layers


def normalize_scene_file(value: str) -> str:
    """Normalize relative paths without allowing traversal or URL schemes."""
    raw = value.strip()
    path = PurePosixPath(raw)
    if (
        not raw
        or path.is_absolute()
        or ".." in path.parts
        or any(char in raw for char in ("\\", ":", "\x00"))
        or path.suffix.lower() not in {".yaml", ".yml"}
    ):
        raise ValueError("invalid_scene_file")
    return path.as_posix()


def output_selector():
    """Render native checkboxes instead of a single-choice dropdown."""
    return selector.SelectSelector(
        {
            "options": [
                {"value": "image", "label": "Image entity"},
                {"value": "camera", "label": "Camera entity (snapshots + live feed)"},
            ],
            "mode": selector.SelectSelectorMode.LIST,
            "multiple": True,
        }
    )


def scene_form(values, allow_create=False):
    fields = {
        vol.Required(
            CONF_NAME, default=values.get(CONF_NAME, "Floorplan")
        ): selector.TextSelector(),
        vol.Required(
            CONF_SCENE_FILE, default=values.get(CONF_SCENE_FILE, DEFAULT_SCENE_FILE)
        ): selector.TextSelector({"type": selector.TextSelectorType.TEXT}),
        vol.Required(
            CONF_ENTITY_TYPES, default=values.get(CONF_ENTITY_TYPES, ["image"])
        ): output_selector(),
    }
    if allow_create:
        fields[
            vol.Optional(
                "create_blank_scene", default=values.get("create_blank_scene", False)
            )
        ] = selector.BooleanSelector()
    return vol.Schema(fields)


class ImageCompositorConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Configure a local scene with validation and a scene summary."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return CompositorOptionsFlow()

    async def async_step_user(self, user_input=None) -> FlowResult:
        return await self._async_scene_step("user", user_input)

    async def async_step_reconfigure(self, user_input=None) -> FlowResult:
        return await self._async_scene_step("reconfigure", user_input)

    async def _async_scene_step(self, step_id, user_input):
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        values = (
            {
                **entry.data,
                CONF_ENTITY_TYPES: list(selected_outputs(entry.options)),
            }
            if entry
            else {}
        )
        errors, detail = {}, ""
        if user_input is not None:
            values.update(user_input)
            name = values[CONF_NAME].strip()
            if not name:
                errors[CONF_NAME] = "empty_name"
            try:
                outputs = selected_outputs(values)
            except ValueError:
                errors[CONF_ENTITY_TYPES] = "no_outputs_selected"
            try:
                path = normalize_scene_file(values[CONF_SCENE_FILE])
            except ValueError:
                errors[CONF_SCENE_FILE] = "invalid_scene_file"
            if not errors:
                duplicates = [
                    e
                    for e in self._async_current_entries()
                    if e.entry_id != (entry.entry_id if entry else None)
                    and e.data.get(CONF_SCENE_FILE) == path
                ]
                if duplicates:
                    errors[CONF_SCENE_FILE] = "already_configured"
                elif step_id == "user" and values.get("create_blank_scene") is True:
                    try:
                        await self.hass.async_add_executor_job(
                            check_blank_target, Path(self.hass.config.config_dir), path
                        )
                    except FileExistsError:
                        errors[CONF_SCENE_FILE] = "new_scene_exists"
                    except ValueError:
                        errors[CONF_SCENE_FILE] = "invalid_new_scene_path"
                    except OSError:
                        errors[CONF_SCENE_FILE] = "cannot_create_scene"
                    else:
                        self._pending = {CONF_NAME: name, CONF_SCENE_FILE: path}
                        self._pending_options = output_options(
                            {CONF_ENTITY_TYPES: list(outputs)}
                        )
                        self._blank_values = {}
                        return await self.async_step_blank()
                else:
                    try:
                        scene, _, _ = await async_prepare_scene(self.hass, path)
                    except FileNotFoundError:
                        errors[CONF_SCENE_FILE] = "file_not_found"
                    except PermissionError:
                        errors[CONF_SCENE_FILE] = "cannot_read"
                    except Exception as err:
                        errors["base"] = "invalid_scene"
                        detail = str(err)
                    else:
                        self._pending = {CONF_NAME: name, CONF_SCENE_FILE: path}
                        self._pending_options = output_options(
                            {
                                **(entry.options if entry else {}),
                                CONF_ENTITY_TYPES: list(outputs),
                            }
                        )
                        timeline = scene.get("animation")
                        self._summary = {
                            "animation": (
                                f"{len(durations(timeline))} frames / "
                                f"{timeline['duration']:g} s"
                            )
                            if timeline
                            else "Static",
                            "sequence_frames": str(
                                sum(
                                    len(layer.get("frames", []))
                                    for layer, _ in walk_layers(scene["layers"])
                                )
                            ),
                            "outputs": " + ".join(outputs),
                            "name": name,
                            "scene_file": path,
                            "width": str(scene["canvas"]["width"]),
                            "height": str(scene["canvas"]["height"]),
                            "layers": str(sum(1 for _ in walk_layers(scene["layers"]))),
                        }
                        self._reconfigure_entry = entry
                        return await self.async_step_confirm()
        return self.async_show_form(
            step_id=step_id,
            data_schema=scene_form(values, allow_create=step_id == "user"),
            errors=errors,
            description_placeholders={"error": detail},
        )

    async def async_step_blank(self, user_input=None):
        errors, detail = {}, ""
        if user_input is not None:
            self._blank_values.update(user_input)
            try:
                if type(user_input.get(ENABLED, True)) is not bool:
                    raise ValueError("Editor selection must be a checkbox")
                self._blank_scene = blank_scene(
                    user_input["width"], user_input["height"], user_input["background"]
                )
            except (ValueError, TypeError, OverflowError, vol.Invalid) as err:
                errors["base"], detail = "invalid_blank_canvas", str(err)
            else:
                self._pending_options[ENABLED] = user_input.get(ENABLED, True)
                return await self.async_step_create_confirm()
        values = {
            "width": 1600,
            "height": 900,
            "background": "#00000000",
            ENABLED: True,
            **self._blank_values,
        }
        return self.async_show_form(
            step_id="blank",
            errors=errors,
            description_placeholders={"error": detail},
            data_schema=vol.Schema(
                {
                    vol.Required(k, default=values[k]): selector.NumberSelector(
                        {
                            "min": 1,
                            "max": 4096,
                            "step": 1,
                            "mode": selector.NumberSelectorMode.BOX,
                        }
                    )
                    for k in ("width", "height")
                }
                | {
                    vol.Required(
                        "background", default=values["background"]
                    ): selector.TextSelector(),
                    vol.Required(
                        ENABLED, default=values[ENABLED]
                    ): selector.BooleanSelector(),
                }
            ),
        )

    async def async_step_create_confirm(self, user_input=None):
        errors = {}
        if user_input is not None:
            await self.async_set_unique_id(self._pending[CONF_SCENE_FILE])
            self._abort_if_unique_id_configured()
            try:
                await self.hass.async_add_executor_job(
                    create_blank_scene,
                    Path(self.hass.config.config_dir),
                    self._pending[CONF_SCENE_FILE],
                    self._blank_scene,
                )
            except FileExistsError:
                errors["base"] = "new_scene_exists"
            except (OSError, ValueError, vol.Invalid):
                errors["base"] = "cannot_create_scene"
            else:
                return self.async_create_entry(
                    title=self._pending[CONF_NAME],
                    data=self._pending,
                    options=self._pending_options,
                )
        return self.async_show_form(
            step_id="create_confirm",
            data_schema=vol.Schema({}),
            errors=errors,
            description_placeholders={
                "name": self._pending[CONF_NAME],
                "scene_file": self._pending[CONF_SCENE_FILE],
                "width": str(self._blank_scene["canvas"]["width"]),
                "height": str(self._blank_scene["canvas"]["height"]),
                "outputs": " + ".join(self._pending_options[CONF_ENTITY_TYPES]),
                "editor": "Enabled" if self._pending_options[ENABLED] else "Disabled",
            },
        )

    async def async_step_confirm(self, user_input=None):
        """Confirm the parsed scene; no assets are rendered or files modified."""
        if user_input is not None:
            if self._reconfigure_entry:
                return self.async_update_reload_and_abort(
                    self._reconfigure_entry,
                    unique_id=self._pending[CONF_SCENE_FILE],
                    title=self._pending[CONF_NAME],
                    data_updates=self._pending,
                    options=self._pending_options,
                )
            await self.async_set_unique_id(self._pending[CONF_SCENE_FILE])
            self._abort_if_unique_id_configured()
            return self.async_create_entry(
                title=self._pending[CONF_NAME],
                data=self._pending,
                options=self._pending_options,
            )
        return self.async_show_form(
            step_id="confirm",
            data_schema=vol.Schema({}),
            description_placeholders=self._summary,
        )


class CompositorOptionsFlow(config_entries.OptionsFlow):
    """Guided output/timing settings followed by format-specific encoding controls."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        options = {**self.config_entry.options, **(user_input or {})}
        errors = {}
        if user_input is not None:
            try:
                self._settings = output_options(options)
            except ValueError:
                errors[CONF_ENTITY_TYPES] = "no_outputs_selected"
            else:
                availability = options.get(CONF_AVAILABILITY_TEMPLATE, "").strip()
                if availability:
                    try:
                        Template(availability, self.hass).ensure_valid()
                    except TemplateError:
                        errors[CONF_AVAILABILITY_TEMPLATE] = "invalid_availability"
                for domain in ("image", "camera"):
                    width, height = (
                        options.get(f"{domain}_{axis}", 0)
                        for axis in ("width", "height")
                    )
                    if (
                        any(value != int(value) for value in (width, height))
                        or width * height > 16_000_000
                    ):
                        errors[f"{domain}_width"] = "invalid_resolution"
                    else:
                        scene = getattr(
                            getattr(self.config_entry, "runtime_data", None),
                            "scene",
                            None,
                        )
                        if scene:
                            try:
                                output_size(
                                    (int(width), int(height)),
                                    (
                                        scene["canvas"]["width"],
                                        scene["canvas"]["height"],
                                    ),
                                )
                            except ValueError:
                                errors[f"{domain}_width"] = "invalid_resolution"
                if not errors:
                    return await self.async_step_encoding()
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_ENTITY_TYPES,
                        default=options.get(
                            CONF_ENTITY_TYPES,
                            list(selected_outputs(self.config_entry.options)),
                        ),
                    ): output_selector(),
                    vol.Required(
                        CONF_OUTPUT_FORMAT,
                        default=options.get(CONF_OUTPUT_FORMAT, "png"),
                    ): selector.SelectSelector(
                        {
                            "options": [
                                {
                                    "value": "png",
                                    "label": "PNG — lossless, transparency",
                                },
                                {
                                    "value": "jpeg",
                                    "label": "JPEG — lossy, no transparency",
                                },
                                {
                                    "value": "webp",
                                    "label": "WebP — transparency, lossless or lossy",
                                },
                            ],
                            "mode": selector.SelectSelectorMode.DROPDOWN,
                        }
                    ),
                    **{
                        vol.Required(
                            key, default=options.get(key, 0)
                        ): selector.NumberSelector(
                            {
                                "min": 0,
                                "max": 4096,
                                "step": 1,
                                "unit_of_measurement": "px",
                                "mode": selector.NumberSelectorMode.BOX,
                            }
                        )
                        for key in (
                            CONF_IMAGE_WIDTH,
                            CONF_IMAGE_HEIGHT,
                            CONF_CAMERA_WIDTH,
                            CONF_CAMERA_HEIGHT,
                        )
                    },
                    vol.Required(
                        CONF_RENDER_AT_OUTPUT_RESOLUTION,
                        default=options.get(CONF_RENDER_AT_OUTPUT_RESOLUTION, False),
                    ): selector.BooleanSelector(),
                    vol.Required(
                        CONF_DEBUG_SHOW_ALL,
                        default=options.get(CONF_DEBUG_SHOW_ALL, False),
                    ): selector.BooleanSelector(),
                    vol.Required(
                        ENABLED, default=options.get(ENABLED, False)
                    ): selector.BooleanSelector(),
                    vol.Optional(
                        CONF_AVAILABILITY_TEMPLATE,
                        default=options.get(CONF_AVAILABILITY_TEMPLATE, ""),
                    ): selector.TemplateSelector(),
                    vol.Required(
                        CONF_DEBOUNCE_MS,
                        default=options.get(CONF_DEBOUNCE_MS, DEFAULT_DEBOUNCE_MS),
                    ): selector.NumberSelector(
                        {
                            "min": 0,
                            "max": 5000,
                            "step": 50,
                            "unit_of_measurement": "ms",
                            "mode": selector.NumberSelectorMode.BOX,
                        }
                    ),
                    vol.Required(
                        CONF_REFRESH_INTERVAL,
                        default=options.get(
                            CONF_REFRESH_INTERVAL, DEFAULT_REFRESH_INTERVAL
                        ),
                    ): selector.NumberSelector(
                        {
                            "min": 5,
                            "max": 3600,
                            "step": 1,
                            "unit_of_measurement": "s",
                            "mode": selector.NumberSelectorMode.BOX,
                        }
                    ),
                }
            ),
        )

    async def async_step_encoding(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(
                title="", data={**self._settings, **user_input}
            )
        output = self._settings.get(CONF_OUTPUT_FORMAT, "png")
        fields = {}
        if output == "png":
            fields[
                vol.Required(
                    CONF_PNG_COMPRESSION,
                    default=self._settings.get(
                        CONF_PNG_COMPRESSION, DEFAULT_PNG_COMPRESSION
                    ),
                )
            ] = selector.NumberSelector(
                {
                    "min": 0,
                    "max": 9,
                    "step": 1,
                    "mode": selector.NumberSelectorMode.SLIDER,
                }
            )
        # Animation overrides the static format, so its encoding settings must
        # remain accessible even when PNG is selected for static images.
        fields.update(
            {
                vol.Required(
                    CONF_QUALITY,
                    default=self._settings.get(CONF_QUALITY, DEFAULT_QUALITY),
                ): selector.NumberSelector(
                    {
                        "min": 1,
                        "max": 100,
                        "step": 1,
                        "mode": selector.NumberSelectorMode.SLIDER,
                    }
                ),
                vol.Required(
                    CONF_WEBP_LOSSLESS,
                    default=self._settings.get(CONF_WEBP_LOSSLESS, True),
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_JPEG_BACKGROUND,
                    default=self._settings.get(CONF_JPEG_BACKGROUND, "#000000"),
                ): vol.All(str, vol.Match(r"^#[0-9a-fA-F]{6}$")),
            }
        )
        return self.async_show_form(
            step_id="encoding",
            data_schema=vol.Schema(fields),
            description_placeholders={"format": output.upper()},
        )
