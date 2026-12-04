"""HA-side templates/conditions and serialized, debounced rendering."""

import asyncio
import logging
from datetime import timedelta
from pathlib import Path

from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.helpers import condition
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.template import Template, is_template_string
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_DEBOUNCE_MS,
    CONF_JPEG_BACKGROUND,
    CONF_OUTPUT_FORMAT,
    CONF_PNG_COMPRESSION,
    CONF_QUALITY,
    CONF_REFRESH_INTERVAL,
    CONF_SCENE_FILE,
    CONF_WEBP_LOSSLESS,
    DEFAULT_DEBOUNCE_MS,
    DEFAULT_PNG_COMPRESSION,
    DEFAULT_QUALITY,
    DEFAULT_REFRESH_INTERVAL,
)
from .renderer import RenderedFrame, SceneRenderer
from .scene import load_scene, scene_path

_LOGGER = logging.getLogger(__name__)


async def async_prepare_scene(hass, name):
    """Read/schema-check a scene, compile native conditions and all Jinja fields."""
    root = Path(hass.config.config_dir)
    scene = await hass.async_add_executor_job(load_scene, root, name)
    path = await hass.async_add_executor_job(scene_path, root, name)
    checks = []
    values = list(scene["variables"].values())
    for layer in scene["layers"]:
        configs = cv.CONDITIONS_SCHEMA(layer["conditions"])
        configs = await condition.async_validate_conditions_config(hass, configs)
        checks.append(
            [await condition.async_from_config(hass, item) for item in configs]
        )
        values.extend(layer["variables"].values())
        values.extend(layer[key] for key in ("source", "hue", "saturation", "opacity"))
        values.extend(layer["layout"].values())
    for value in values:
        if isinstance(value, str) and is_template_string(value):
            Template(value, hass).ensure_valid()
    return scene, path, checks


class CompositorCoordinator(DataUpdateCoordinator[RenderedFrame | None]):
    """Render snapshots on state changes and a one-minute time/file heartbeat."""

    def __init__(self, hass, entry):
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=timedelta(
                seconds=entry.options.get(
                    CONF_REFRESH_INTERVAL, DEFAULT_REFRESH_INTERVAL
                )
            ),
            always_update=False,
            request_refresh_debouncer=Debouncer(
                hass,
                _LOGGER,
                cooldown=entry.options.get(CONF_DEBOUNCE_MS, DEFAULT_DEBOUNCE_MS)
                / 1000,
                immediate=False,
            ),
        )
        self.entry = entry
        self.root = Path(hass.config.config_dir)
        self.scene = None
        self.renderer = None
        self._checks = []
        self._templates = {}
        self._lock = asyncio.Lock()
        self._stopped = False
        self.reload_scene = True
        self.force_render = False
        self.output_entity = None

    @callback
    def start(self):
        """Listen broadly to cover dynamic template and condition dependencies."""

        @callback
        def changed(event):
            if self._stopped or event.data.get("entity_id") == self.output_entity:
                return
            self.entry.async_create_background_task(
                self.hass, self.async_request_refresh(), "Image Compositor state change"
            )

        self.entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, changed)
        )
        self.entry.async_on_unload(self.stop)

    async def stop(self):
        """Prevent late worker output; let an already-running executor job finish."""
        self._stopped = True
        await self.async_shutdown()
        async with self._lock:
            pass

    def _render_value(self, value, variables):
        if not isinstance(value, str) or not is_template_string(value):
            return value
        if value not in self._templates:
            self._templates[value] = Template(value, self.hass)
        return self._templates[value].async_render(variables, strict=True)

    def _variables(self, definitions, parent):
        result = dict(parent)
        for name, value in definitions.items():
            result[name] = self._render_value(value, result)
        return result

    async def _load(self):
        name = self.entry.data[CONF_SCENE_FILE]
        scene, path, checks = await async_prepare_scene(self.hass, name)
        # Install a complete new scene only after loading/compilation succeeds.
        self.scene, self._checks = scene, checks
        self.renderer = SceneRenderer(
            self.root,
            path.parent,
            output_format=self.entry.options.get(CONF_OUTPUT_FORMAT, "png"),
            png_compression=self.entry.options.get(
                CONF_PNG_COMPRESSION, DEFAULT_PNG_COMPRESSION
            ),
            quality=self.entry.options.get(CONF_QUALITY, DEFAULT_QUALITY),
            jpeg_background=self.entry.options.get(CONF_JPEG_BACKGROUND, "#000000"),
            webp_lossless=self.entry.options.get(CONF_WEBP_LOSSLESS, True),
        )
        self._templates.clear()
        self.reload_scene = False

    async def _async_update_data(self):
        async with self._lock:
            if self._stopped:
                return self.data
            try:
                if self.reload_scene:
                    await self._load()
                variables = self._variables(self.scene["variables"], {})
                layers = []
                for layer, checks in zip(
                    self.scene["layers"], self._checks, strict=True
                ):
                    local = self._variables(layer["variables"], variables)
                    if any(check(self.hass, local) is False for check in checks):
                        continue
                    resolved = {
                        key: self._render_value(layer[key], local)
                        for key in (
                            "source",
                            "opacity",
                            "hue",
                            "saturation",
                            "blend_mode",
                        )
                    }
                    resolved["id"] = layer["id"]
                    resolved["layout"] = {
                        key: self._render_value(value, local)
                        for key, value in layer["layout"].items()
                    }
                    layers.append(resolved)
                snapshot = {"canvas": self.scene["canvas"], "layers": layers}
                force, self.force_render = self.force_render, False
                frame = await self.hass.async_add_executor_job(
                    self.renderer.render, snapshot, force
                )
                return self.data if self._stopped else frame
            except Exception as err:
                # DUC preserves the last good data and records/logs the failure.
                raise UpdateFailed(f"Scene render failed: {err}") from err
