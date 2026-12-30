"""HA-side templates/conditions and serialized, debounced rendering."""

import asyncio
import logging
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

from homeassistant.const import EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.helpers import condition
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.debounce import Debouncer
from homeassistant.helpers.template import (
    Template,
    is_template_string,
    result_as_boolean,
)
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    CONF_AVAILABILITY_TEMPLATE,
    CONF_DEBOUNCE_MS,
    CONF_DEBUG_SHOW_ALL,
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
)
from .dependencies import SceneDependencies, condition_dependencies
from .layout_editor import (
    ENABLED,
    apply_overrides,
    apply_positions,
    apply_properties,
    load_with_revision,
    overrides,
    property_overrides,
)
from .outputs import selected_outputs
from .render_cache import fingerprint
from .renderer import RenderedFrame, SceneRenderer
from .scene import scene_path, walk_layers
from .structure_editor import apply_structure, stored_operations

_LOGGER = logging.getLogger(__name__)


async def async_prepare_scene(hass, name):
    """Read/schema-check a scene, compile native conditions and all Jinja fields."""
    root = Path(hass.config.config_dir)
    scene = await hass.async_add_executor_job(load_with_revision, root, name)
    path = await hass.async_add_executor_job(scene_path, root, name)
    return await async_compile_scene(hass, scene, path)


async def async_compile_scene(hass, scene, path):
    """Validate native conditions and Jinja on a private parsed scene."""
    if CONF_AVAILABILITY_TEMPLATE in scene:
        availability = scene[CONF_AVAILABILITY_TEMPLATE]
        for value in availability if isinstance(availability, list) else [availability]:
            Template(value, hass).ensure_valid()
    checks = []
    values = list(scene["variables"].values())
    for layer, _ in walk_layers(scene["layers"]):
        configs = cv.CONDITIONS_SCHEMA(layer["conditions"])
        configs = await condition.async_validate_conditions_config(hass, configs)
        checks.append(
            [await condition.async_from_config(hass, item) for item in configs]
        )
        layer["conditions"] = configs

        def collect(value):
            if isinstance(value, dict):
                for item in value.values():
                    collect(item)
            elif isinstance(value, list):
                for item in value:
                    collect(item)
            else:
                values.append(value)

        values.extend(layer["variables"].values())
        for key, value in layer.items():
            if key not in ("group", "conditions", "variables", "id"):
                collect(value)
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
            always_update=True,
            request_refresh_debouncer=Debouncer(
                hass,
                _LOGGER,
                cooldown=entry.options.get(CONF_DEBOUNCE_MS, DEFAULT_DEBOUNCE_MS)
                / 1000,
                immediate=True,
            ),
        )
        self.entry = entry
        self.root = Path(hass.config.config_dir)
        self.scene = None
        self.renderer = None
        self.editor_snapshot = None
        self.editor_positions = {}
        self.editor_source_revision = None
        self.editor_state_revision = None
        self.editor_layout_revision = None
        self._checks = []
        self._templates = {}
        self._lock = asyncio.Lock()
        self._stopped = False
        self.reload_scene = True
        self.force_render = False
        self._availability_template = None
        self.scene_available = True
        self.availability_error = None
        self._published_render_error: str | None = None
        self.output_entities: set[str] = set()
        self._dependencies = SceneDependencies()
        self._dependencies.all_states = True  # Recover while the scene is not loaded.
        self._static_dependencies = SceneDependencies()
        self._condition_templates = []
        self._collecting = None
        self._state_dirty = False
        self._state_revision = 0
        self._state_task = None
        self._state_timer = None
        self._stream_events = set()
        self._cooldown_until = 0
        self._burst_delay = (
            entry.options.get(CONF_DEBOUNCE_MS, DEFAULT_DEBOUNCE_MS) / 1000
        )

    @property
    def render_error(self) -> str | None:
        """Report only the active failure, not HA's historical last_exception."""
        if self.last_update_success or self.last_exception is None:
            return None
        return str(self.last_exception)

    @callback
    def async_update_listeners(self) -> None:
        """Remember which current error listeners have actually received."""
        self._published_render_error = self.render_error
        super().async_update_listeners()

    async def _async_refresh(self, *args, **kwargs) -> None:
        await super()._async_refresh(*args, **kwargs)
        # HA may coalesce consecutive failures, even when the message changes.
        # Publish only missing error transitions, without duplicating HA updates.
        if not self._stopped and self.render_error != self._published_render_error:
            self.async_update_listeners()

    @callback
    def start(self):
        """Start before the initial render so startup changes cannot be missed."""

        @callback
        def changed(event):
            entity_id = event.data.get("entity_id", "")
            if (
                self._stopped
                or entity_id in self.output_entities
                or not self._dependencies.matches(entity_id)
            ):
                return
            self._state_revision += 1
            self._state_dirty = True
            if self._state_task is None and self._state_timer is None:
                remaining = self._cooldown_until - self.hass.loop.time()
                if remaining > 0:
                    self._state_timer = self.hass.loop.call_later(
                        remaining, self._start_state_task
                    )
                else:
                    self._start_state_task()

        self.entry.async_on_unload(
            self.hass.bus.async_listen(EVENT_STATE_CHANGED, changed)
        )
        self.entry.async_on_unload(self.stop)

    @callback
    def _start_state_task(self):
        self._state_timer = None
        if self._stopped or self._state_task is not None:
            return
        self._state_task = self.entry.async_create_background_task(
            self.hass,
            self._async_state_updates(),
            "Image Compositor entity updates",
            eager_start=False,
        )

    async def _async_state_updates(self):
        """Refresh now and drain in-flight changes without dropping requests."""
        try:
            while not self._stopped:
                self._state_dirty = False
                await self.async_refresh()
                if not self._state_dirty:
                    break
        finally:
            self._state_task = None
            self._cooldown_until = self.hass.loop.time() + self._burst_delay

    async def stop(self):
        """Stop timers and drain pending work without cancelling executor jobs."""
        self._stopped = True
        for event in tuple(self._stream_events):
            event.set()
        if self._state_timer is not None:
            self._state_timer.cancel()
            self._state_timer = None
        await self.async_shutdown()
        if self._state_task is not None:
            await asyncio.gather(self._state_task, return_exceptions=True)
        async with self._lock:
            pass

    def _render_value(self, value, variables):
        if isinstance(value, Template):
            template = value
        elif isinstance(value, str) and is_template_string(value):
            if value not in self._templates:
                self._templates[value] = Template(value, self.hass)
            template = self._templates[value]
        else:
            return value
        info = template.async_render_to_info(variables, strict=True)
        if self._collecting is not None:
            self._collecting.add_render(info)
        return info.result()

    def _variables(self, definitions, parent):
        result = dict(parent)
        for name, value in definitions.items():
            result[name] = self._render_value(value, result)
        return result

    async def _load(self):
        name = self.entry.data[CONF_SCENE_FILE]
        scene = await self.hass.async_add_executor_job(
            load_with_revision, self.root, name
        )
        path = await self.hass.async_add_executor_job(scene_path, self.root, name)
        scene = await self.hass.async_add_executor_job(
            apply_structure, scene, stored_operations(self.entry)
        )
        definitions = {layer["id"]: layer for layer in scene["layers"]}
        scene = apply_properties(scene, property_overrides(self.entry))
        effective = deepcopy(scene) if self.entry.options.get(ENABLED) else None
        scene, path, checks = await async_compile_scene(self.hass, scene, path)
        availability = self.entry.options.get(CONF_AVAILABILITY_TEMPLATE, "").strip()
        if not availability:
            availability = scene.get(CONF_AVAILABILITY_TEMPLATE, "")
        values = availability if isinstance(availability, list) else [availability]
        availability_template = [
            Template(value.strip(), self.hass) for value in values if value.strip()
        ] or None
        # Install a complete new scene only after loading/compilation succeeds.
        self.scene, self._checks = scene, checks
        self._availability_template = availability_template
        self.editor_definitions = definitions
        self.editor_effective = effective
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
            render_at_output_resolution=self.entry.options.get(
                CONF_RENDER_AT_OUTPUT_RESOLUTION, False
            ),
            output_sizes={
                domain: tuple(
                    int(self.entry.options.get(f"{domain}_{axis}", 0))
                    for axis in ("width", "height")
                )
                for domain in selected_outputs(self.entry.options)
            },
        )
        self._static_dependencies = SceneDependencies()
        self._static_dependencies.entities.update(scene["watch_entities"])
        self._condition_templates = []
        for layer, _ in walk_layers(scene["layers"]):
            deps, templates = condition_dependencies(layer["conditions"])
            self._static_dependencies.entities.update(deps.entities)
            self._static_dependencies.all_states |= deps.all_states
            self._condition_templates.append(templates)
        self._templates.clear()
        self.reload_scene = False

    def resolve_snapshot(self, positions=None):
        """Resolve a private scene on HA's loop, recording template dependencies."""
        debug_show_all = bool(
            self.scene.get(CONF_DEBUG_SHOW_ALL, False)
            or self.entry.options.get(CONF_DEBUG_SHOW_ALL, False)
        )
        variables = self._variables(self.scene["variables"], {})
        checks_by_id = {
            layer["id"]: (checks, templates)
            for (layer, _), checks, templates in zip(
                walk_layers(self.scene["layers"]),
                self._checks,
                self._condition_templates,
                strict=True,
            )
        }

        def resolve_value(value, local):
            if isinstance(value, dict):
                return {key: resolve_value(item, local) for key, item in value.items()}
            if isinstance(value, list):
                return [resolve_value(item, local) for item in value]
            return self._render_value(value, local)

        def resolve_layers(nodes, parent, parent_visible=True):
            result = []
            for layer in nodes:
                local = self._variables(layer["variables"], parent)
                checks, templates = checks_by_id[layer["id"]]
                for template in () if debug_show_all else templates:
                    info = template.async_render_to_info(local)
                    self._collecting.add_render(info)
                visible = debug_show_all or (
                    parent_visible
                    and not any(check(self.hass, local) is False for check in checks)
                )
                children = None
                if "group" in layer:
                    children = resolve_layers(layer["group"]["layers"], local, visible)
                if not visible:
                    continue
                resolved = {
                    key: resolve_value(value, local)
                    for key, value in layer.items()
                    if key not in ("variables", "conditions", "group", "id")
                }
                resolved["id"] = layer["id"]
                if children is not None:
                    resolved["group"] = {**layer["group"], "layers": children}
                result.append(resolved)
            return result

        layers = resolve_layers(self.scene["layers"], variables)
        if positions is None:
            apply_overrides(
                self.entry, self.scene["layers"], layers, self.scene["canvas"]
            )
        else:
            apply_positions(
                positions, self.scene["layers"], layers, self.scene["canvas"]
            )
        snapshot = {"canvas": self.scene["canvas"], "layers": layers}
        if "animation" in self.scene:
            snapshot["animation"] = self.scene["animation"]
        if "icon_packs" in self.scene:
            snapshot["icon_packs"] = self.scene["icon_packs"]
        return snapshot

    async def _async_update_data(self):
        async with self._lock:
            if self._stopped:
                return self.data
            try:
                if self.reload_scene:
                    await self._load()
                revision = self._state_revision
                self._collecting = SceneDependencies()
                self._collecting.entities.update(self._static_dependencies.entities)
                self._collecting.all_states = self._static_dependencies.all_states
                previous_availability_error = self.availability_error
                self.availability_error = None
                results = []
                for template in self._availability_template or []:
                    try:
                        results.append(
                            result_as_boolean(self._render_value(template, {}))
                        )
                    except Exception as err:
                        results.append(False)
                        if self.availability_error is None:
                            self.availability_error = str(err)
                        self._collecting.all_states = True
                # No configured gates remains unrestricted, including in OR mode.
                combine = (
                    any if self.scene.get("availability_mode", "and") == "or" else all
                )
                self.scene_available = combine(results) if results else True
                if (
                    self.availability_error is not None
                    and self.availability_error != previous_availability_error
                ):
                    _LOGGER.warning(
                        "Availability template failed: %s", self.availability_error
                    )
                if not self.scene_available:
                    self._dependencies = self._collecting
                    self._collecting = None
                    return self.data  # Keep last-good bytes, but do not serve them.
                snapshot = self.resolve_snapshot()
                layers = snapshot["layers"]
                layout_revision = fingerprint(overrides(self.entry))
                # Install before awaiting the worker: a new dependency can change
                # during composition and must trigger a follow-up render.
                self._dependencies = self._collecting
                self._collecting = None
                force, self.force_render = self.force_render, False
                frame = await self.hass.async_add_executor_job(
                    self.renderer.render, snapshot, force
                )
                if self._stopped or revision != self._state_revision:
                    return self.data  # Never publish an already-superseded snapshot.
                self.editor_snapshot = (
                    snapshot if self.entry.options.get(ENABLED) else None
                )
                self.editor_positions = {
                    layer["id"]: dict(layer["layout"]) for layer in layers
                }
                self.editor_source_revision = self.scene["_editor_source_revision"]
                self.editor_state_revision = revision
                self.editor_layout_revision = layout_revision
                return frame
            except Exception as err:
                if self._collecting is not None:
                    self._dependencies = self._collecting
                    self._dependencies.all_states = True  # Retry template failures.
                    self._collecting = None
                # DUC preserves the last good data and records/logs the failure.
                raise UpdateFailed(f"Scene render failed: {err}") from err
