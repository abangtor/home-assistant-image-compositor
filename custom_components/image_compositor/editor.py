"""Admin scene editor: non-destructive positions and explicit backed-up YAML saves."""

import asyncio
import json
from base64 import b64encode
from copy import deepcopy
from functools import partial
from pathlib import Path

import voluptuous as vol
from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.template import is_template_string

from .asset_browser import list_assets
from .asset_manage import (
    inspect_asset,
    inspect_trash,
    list_trash,
    move_asset,
    restore_asset,
)
from .asset_refactor import apply_refactor, prepare_refactor
from .asset_snapshot_editor import measure_asset_snapshot
from .asset_upload import MAX_ENCODED, prepare_upload, save_upload
from .asset_usage import usage_report
from .canvas_snapshot import object_revision, object_snapshot
from .const import DOMAIN
from .floorplan_pick import floorplan_pick
from .layout_editor import (
    ENABLED,
    LAYOUT,
    LAYOUTS,
    PROPERTIES,
    apply_positions,
    apply_properties,
    editable,
    layer_fields,
    load_with_revision,
    overrides,
    percent,
    property_overrides,
    property_values,
    read_revision,
    revision,
)
from .override_editor import inspect_overrides, remove_overrides, settings_revision
from .pose_editor import pose_model, render_pose, timeline
from .render_cache import fingerprint
from .renderer import SceneRenderer
from .resolution import coordinate
from .scene import scene_path, walk_layers
from .scene_export import prepare_export
from .source_editor import (
    prepare_source_preview,
    read_sources,
    validate_source,
    write_source,
)
from .structure_editor import (
    STRUCTURE,
    apply_structure,
    compact_operations,
    duplicate_operation,
    operations,
    stored_operations,
)
from .svg_inspector import inspect_svg
from .template_adjustment import template_control

PANEL = "image-compositor-editor"


def active_entries(hass):
    return [
        e
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.state is ConfigEntryState.LOADED and e.options.get(ENABLED, False)
    ]


async def handle_editor(hass, msg):
    entries = active_entries(hass)
    if msg["action"] == "list":
        return [{"entry_id": e.entry_id, "title": e.title} for e in entries]
    entry = next((e for e in entries if e.entry_id == msg.get("entry_id")), None)
    if entry is None:
        raise HomeAssistantError("No matching loaded scene with visual editor enabled")
    c = entry.runtime_data
    if msg["action"] in {"refactor_asset_plan", "refactor_asset_apply"}:
        if msg.get("asset_root") != "scene_assets":
            raise HomeAssistantError("Refactor scene-local assets only")
        applying = msg["action"] == "refactor_asset_apply"
        if applying and msg.get("confirm_asset") is not True:
            raise HomeAssistantError("Explicit refactor confirmation required")
        lock = hass.data.setdefault(DOMAIN + "_source_lock", asyncio.Lock())
        async with lock, c._lock:
            if (
                c._stopped
                or not c.scene
                or entry.state is not ConfigEntryState.LOADED
                or entry.runtime_data is not c
                or not entry.options.get(ENABLED)
                or msg.get("expected_revision") != revision(entry, c)
            ):
                raise HomeAssistantError("Scene/settings changed; inspect again")
            current = await hass.async_add_executor_job(
                read_revision, c.root, entry.data["scene_file"]
            )
            if (
                c._stopped
                or entry.runtime_data is not c
                or entry.state is not ConfigEntryState.LOADED
                or not entry.options.get(ENABLED)
                or current != c.scene["_editor_source_revision"]
                or msg.get("expected_revision") != revision(entry, c)
            ):
                raise HomeAssistantError(
                    "YAML/settings changed; reload before refactoring"
                )
            args = (
                c.root,
                entry.data["scene_file"],
                msg.get("asset_folder", ""),
                msg.get("asset_name"),
                msg.get("asset_target"),
                msg.get("asset_revision"),
            )
            registered = [
                (e.entry_id, e.data.get("scene_file"), bool(e.options.get(ENABLED)))
                for e in hass.config_entries.async_entries(DOMAIN)
                if isinstance(e.data.get("scene_file"), str)
            ]
            signature = fingerprint(registered)
            scenes = (
                [filename for _, filename, enabled in registered if enabled]
                if msg.get("refactor_global", False)
                else [entry.data["scene_file"]]
            )
            protected = [
                filename
                for _, filename, enabled in registered
                if not enabled or filename not in scenes
            ]
            kwargs = {
                "scenes": scenes,
                "protected": protected,
                "extended": msg.get("extended_refs", False),
            }
            if not applying:
                result = await hass.async_add_executor_job(
                    partial(prepare_refactor, *args, **kwargs)
                )
                after_registered = [
                    (e.entry_id, e.data.get("scene_file"), bool(e.options.get(ENABLED)))
                    for e in hass.config_entries.async_entries(DOMAIN)
                    if isinstance(e.data.get("scene_file"), str)
                ]
                if msg.get("expected_revision") != revision(
                    entry, c
                ) or signature != fingerprint(after_registered):
                    raise HomeAssistantError(
                        "Registered scenes/settings changed during planning"
                    )
                return {
                    key: value
                    for key, value in result.items()
                    if not key.startswith("_")
                }
            result = await hass.async_add_executor_job(
                partial(apply_refactor, *args, msg.get("refactor_token"), **kwargs)
            )
            for other in hass.config_entries.async_entries(DOMAIN):
                coordinator = getattr(other, "runtime_data", None)
                if (
                    other.data.get("scene_file") in scenes
                    and coordinator is not None
                    and other.state is ConfigEntryState.LOADED
                ):
                    coordinator.reload_scene = True
                    hass.async_create_task(coordinator.async_request_refresh())
            return result
    if msg["action"] in {
        "inspect_asset",
        "rename_asset",
        "trash_asset",
        "trash_assets",
        "inspect_trash_asset",
        "restore_asset",
    }:
        if msg.get("asset_root") != "scene_assets":
            raise HomeAssistantError("Manage only scene-local assets")
        if (
            msg["action"] in {"rename_asset", "trash_asset", "restore_asset"}
            and msg.get("confirm_asset") is not True
        ):
            raise HomeAssistantError("Explicit asset confirmation required")
        if getattr(c, "_editor_asset_manage_busy", False):
            raise HomeAssistantError("Asset management busy; inspect again later")
        c._editor_asset_manage_busy = True
        try:
            async with c._lock:
                if (
                    not c.scene
                    or c._stopped
                    or entry.runtime_data is not c
                    or entry.state is not ConfigEntryState.LOADED
                    or not entry.options.get(ENABLED)
                    or msg.get("expected_revision") != revision(entry, c)
                ):
                    raise HomeAssistantError("Scene/settings changed; reopen picker")
                root, name = c.root, entry.data["scene_file"]
                fresh = await hass.async_add_executor_job(read_revision, root, name)
                if (
                    entry.runtime_data is not c
                    or c._stopped
                    or entry.state is not ConfigEntryState.LOADED
                    or not entry.options.get(ENABLED)
                    or fresh != c.scene["_editor_source_revision"]
                    or msg.get("expected_revision") != revision(entry, c)
                ):
                    raise HomeAssistantError("Scene/settings changed; reopen picker")
                if msg["action"] == "trash_assets":
                    return await hass.async_add_executor_job(
                        list_trash, root, name, msg.get("asset_folder", "")
                    )
                if msg["action"] == "restore_asset":
                    return await hass.async_add_executor_job(
                        restore_asset,
                        root,
                        name,
                        msg.get("asset_folder", ""),
                        msg.get("asset_archive"),
                        msg.get("asset_revision"),
                        msg.get("asset_target"),
                    )
                archived = msg["action"] == "inspect_trash_asset"
                args = (
                    root,
                    name,
                    msg.get("asset_folder", ""),
                    msg.get("asset_archive") if archived else msg.get("asset_name"),
                )
                if msg["action"] in {"inspect_asset", "inspect_trash_asset"}:
                    result = await hass.async_add_executor_job(
                        inspect_trash if archived else inspect_asset, *args
                    )
                    # Conservative current-helper hints, not a global reference index.
                    text = json.dumps(
                        [c.scene, dict(entry.options), c.editor_snapshot], default=str
                    )
                    result["reference_hints"] = text.count(
                        result["original_name"] if archived else msg["asset_name"]
                    )
                    result["warning"] = (
                        "Other scenes/Jinja may reference this asset. "
                        "Plain rename/trash do not rewrite references; "
                        "confirmed static refactoring is a separate action."
                    )
                    report = await hass.async_add_executor_job(
                        usage_report,
                        root,
                        name,
                        msg.get("asset_folder", ""),
                        result["original_name"] if archived else msg["asset_name"],
                        deepcopy(c.editor_effective),
                        deepcopy(c.editor_snapshot),
                        c.last_update_success
                        and c.scene_available
                        and c.editor_state_revision == c._state_revision,
                    )
                    after = await hass.async_add_executor_job(read_revision, root, name)
                    if (
                        entry.runtime_data is not c
                        or c._stopped
                        or entry.state is not ConfigEntryState.LOADED
                        or not entry.options.get(ENABLED)
                        or after != fresh
                        or msg.get("expected_revision") != revision(entry, c)
                    ):
                        raise HomeAssistantError(
                            "Scene/settings changed during inspection; inspect again"
                        )
                    report["scene_revision"] = revision(entry, c)
                    report["settings_revision"] = fingerprint(
                        (entry.data, entry.options)
                    ).hex()
                    result["usage"] = report
                    return result
                if msg["action"] == "rename_asset" and not msg.get("asset_target"):
                    raise HomeAssistantError("Rename target required")
                return await hass.async_add_executor_job(
                    move_asset,
                    *args,
                    msg.get("asset_revision"),
                    msg.get("asset_target")
                    if msg["action"] == "rename_asset"
                    else None,
                )
        finally:
            c._editor_asset_manage_busy = False
    if msg["action"] == "upload_asset":
        if msg.get("asset_root", "scene_assets") != "scene_assets":
            raise HomeAssistantError("Uploads only support scene-local assets")
        now = hass.loop.time()
        if getattr(c, "_editor_upload_busy", False) or now < getattr(
            c, "_editor_upload_at", 0
        ):
            raise HomeAssistantError("Upload busy; wait before trying again")
        c._editor_upload_busy, c._editor_upload_at = True, now + 1
        try:
            expected = msg.get("expected_revision")
            async with c._lock:
                if (
                    not c.scene
                    or entry.runtime_data is not c
                    or c._stopped
                    or entry.state is not ConfigEntryState.LOADED
                    or not entry.options.get(ENABLED)
                    or expected != revision(entry, c)
                ):
                    raise HomeAssistantError(
                        "Scene/settings changed; reopen object editing"
                    )
                root, name = c.root, entry.data["scene_file"]
            prepared = await hass.async_add_executor_job(
                prepare_upload, msg.get("asset_name"), msg.get("asset_data")
            )
            async with c._lock:
                fresh = await hass.async_add_executor_job(read_revision, root, name)
                if (
                    entry.runtime_data is not c
                    or c._stopped
                    or entry.state is not ConfigEntryState.LOADED
                    or not entry.options.get(ENABLED)
                    or expected != revision(entry, c)
                    or fresh != c.scene["_editor_source_revision"]
                ):
                    raise HomeAssistantError(
                        "Scene/settings changed before upload; reopen object editing"
                    )
                result = await hass.async_add_executor_job(
                    save_upload, root, name, msg.get("asset_folder", ""), prepared
                )
                result["settings_changed"] = (
                    entry.runtime_data is not c
                    or c._stopped
                    or expected != revision(entry, c)
                )
                return result
        finally:
            c._editor_upload_busy = False
    if msg["action"] == "assets":
        now = hass.loop.time()
        if getattr(c, "_editor_assets_busy", False) or now < getattr(
            c, "_editor_assets_at", 0
        ):
            raise HomeAssistantError("Asset listing busy; wait and list again")
        c._editor_assets_busy, c._editor_assets_at = True, now + 0.3
        try:
            async with c._lock:
                if (
                    entry.runtime_data is not c
                    or c._stopped
                    or entry.state is not ConfigEntryState.LOADED
                    or not entry.options.get(ENABLED)
                ):
                    raise HomeAssistantError("Scene/settings changed; reopen picker")
                expected = settings_revision(entry)
                root, name = c.root, entry.data["scene_file"]
            result = await hass.async_add_executor_job(
                list_assets,
                root,
                name,
                msg.get("asset_root", "www"),
                msg.get("asset_folder", ""),
            )
            async with c._lock:
                if (
                    entry.runtime_data is not c
                    or c._stopped
                    or entry.state is not ConfigEntryState.LOADED
                    or not entry.options.get(ENABLED)
                    or settings_revision(entry) != expected
                ):
                    raise HomeAssistantError(
                        "Scene/settings changed during listing; reopen picker"
                    )
                return result
        finally:
            c._editor_assets_busy = False
    if msg["action"] in ("structure", "reset_structure"):
        async with c._lock:
            if (
                entry.runtime_data is not c
                or c._stopped
                or entry.state is not ConfigEntryState.LOADED
                or not entry.options.get(ENABLED)
            ):
                raise HomeAssistantError("Scene changed; refresh")
            if msg["action"] == "reset_structure":
                if msg.get("settings_revision") != settings_revision(entry):
                    raise HomeAssistantError(
                        "Settings changed; reopen structural editing"
                    )
                options = dict(entry.options)
                options.pop(STRUCTURE, None)
                hass.config_entries.async_update_entry(entry, options=options)
                return {"saved": True}
            try:
                journal = stored_operations(entry)
                problem = None
            except (ValueError, vol.Invalid) as err:
                journal = []
                problem = str(err)
            return {
                "operations": journal,
                "settings_revision": settings_revision(entry),
                "problem": problem,
            }
    if msg["action"] in ("overrides", "remove_overrides"):
        async with c._lock:
            if (
                entry.runtime_data is not c
                or c._stopped
                or entry.state is not ConfigEntryState.LOADED
                or not entry.options.get(ENABLED)
            ):
                raise HomeAssistantError("Scene/settings changed; reload overrides")
            if msg["action"] == "overrides":
                return inspect_overrides(entry, c)
            if msg.get("settings_revision") != settings_revision(entry):
                raise HomeAssistantError("Settings changed; reload overrides")
            options = remove_overrides(
                entry,
                msg.get("override_targets", []),
                msg.get("clear_override_kinds", []),
            )
            hass.config_entries.async_update_entry(entry, options=options)
            return {"saved": True}
    if msg["action"] == "preview_source":
        now = hass.loop.time()
        if getattr(c, "_editor_preview_busy", False) or now < getattr(
            c, "_editor_preview_at", 0
        ):
            raise HomeAssistantError(
                "Preview busy; wait before requesting another draft"
            )
        c._editor_preview_busy = True
        c._editor_preview_at = now + 0.75
        try:
            return await handle_source_preview(hass, entry, c, msg)
        finally:
            c._editor_preview_busy = False
    if msg["action"] in ("sources", "validate_source", "save_source"):
        from .coordinator import async_compile_scene

        lock = hass.data.setdefault(DOMAIN + "_source_lock", asyncio.Lock())
        async with lock, c._lock:
            if (
                entry.runtime_data is not c
                or c._stopped
                or not entry.options.get(ENABLED)
            ):
                raise HomeAssistantError("Scene/settings changed; reopen YAML")
            if msg["action"] == "sources":
                result = await hass.async_add_executor_job(
                    read_sources, c.root, entry.data["scene_file"]
                )
                result["settings_revision"] = fingerprint(
                    (entry.data, entry.options)
                ).hex()
                return result
            expected_settings = fingerprint((entry.data, entry.options)).hex()
            if msg.get("settings_revision") != expected_settings:
                raise HomeAssistantError("Settings changed; reopen YAML")
            required = ("filename", "text", "source_revision")
            if any(k not in msg for k in required):
                raise HomeAssistantError("File, text and source revision are required")
            args = (
                c.root,
                entry.data["scene_file"],
                msg["filename"],
                msg["text"],
                msg["source_revision"],
            )
            scene, path = await hass.async_add_executor_job(validate_source, *args)
            await async_compile_scene(hass, scene, path)
            if (
                entry.runtime_data is not c
                or c._stopped
                or not entry.options.get(ENABLED)
                or fingerprint((entry.data, entry.options)).hex() != expected_settings
            ):
                raise HomeAssistantError("Scene/settings changed; reopen YAML")
            if msg["action"] == "validate_source":
                return {"valid": True}
            result = await hass.async_add_executor_job(write_source, *args)
            c.reload_scene = True
            hass.async_create_task(c.async_request_refresh())
            return result
    if msg["action"] in (
        "preview",
        "preview_properties",
        "save_properties",
        "preview_structure",
        "save_structure",
        "export_scene",
        "preview_pose",
        "inspect_svg",
    ):
        now = hass.loop.time()
        if getattr(c, "_editor_preview_busy", False) or now < getattr(
            c, "_editor_preview_at", 0
        ):
            raise HomeAssistantError(
                "Preview busy; wait before requesting another draft"
            )
        c._editor_preview_busy = True
        c._editor_preview_at = now + 0.75
        try:
            return await handle_scene(hass, entry, c, msg)
        finally:
            c._editor_preview_busy = False
    return await handle_scene(hass, entry, c, msg)


def render_preview(root, name, snapshot, definitions, layouts):
    """Isolated bounded still; never mutate coordinator pixels, caches or options."""
    draft = deepcopy(snapshot)
    for layer in draft["layers"]:
        definition = definitions[layer["id"]]
        if editable(definition):
            layer["layout"].update(
                {k: definition["layout"][k] for k in ("left", "top")}
            )
    apply_positions(
        layouts, list(definitions.values()), draft["layers"], draft["canvas"]
    )
    width, height = draft["canvas"]["width"], draft["canvas"]["height"]
    scale = min(1, 1024 / max(width, height))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    renderer = SceneRenderer(
        root,
        scene_path(root, name).parent,
        output_format="png",
        output_sizes={"image": size},
        render_at_output_resolution=True,
        cache_max_bytes=8 * 1024 * 1024,
        reuse_cache_max_bytes=0,
        still_preview=True,
    )
    result = renderer.render(draft)
    if len(result.content) > 6 * 1024 * 1024:
        raise ValueError("Draft preview exceeds 6 MiB")
    return {
        "png": b64encode(result.content).decode("ascii"),
        "width": size[0],
        "height": size[1],
    }


def scene_object_tree(layers, root_id=None, metadata=None):
    """Explicit hierarchy, independent of dots/namespaces in arbitrary layer IDs."""
    nodes = []
    for layer in layers:
        identifier = layer["id"]
        kind = next(
            (
                key
                for key in (
                    "group",
                    "text",
                    "shape",
                    "icon",
                    "animated_source",
                    "frames",
                    "source",
                )
                if key in layer
            ),
            "layer",
        )
        node = {
            "id": identifier,
            "kind": kind,
            "root_id": root_id or identifier,
            "nested": root_id is not None,
            "properties": {
                "left": layer["layout"]["left"],
                "top": layer["layout"]["top"],
                "variables": deepcopy(layer["variables"]),
            },
            "children": scene_object_tree(
                layer["group"]["layers"], root_id or identifier, metadata
            )
            if "group" in layer
            else [],
        }
        node.update((metadata or {}).get(identifier, {}))
        nodes.append(node)
    return nodes


def object_metadata(entry, c, stale):
    sources = {
        node["id"]: node for node, _ in walk_layers(list(c.editor_definitions.values()))
    }
    patches = property_overrides(entry)
    budget, result = 512 * 1024, {}
    effective = getattr(c, "editor_effective", None) or c.scene
    for layer, canvas in walk_layers(effective["layers"], effective["canvas"]):
        identifier = layer["id"]
        if budget <= 0:
            result[identifier] = {
                "properties_editable": False,
                "field_error": "Inspector budget exceeded; use Edit all YAML.",
                "properties": {"left": "50%", "top": "50%", "variables": {}},
                "source_properties": {},
            }
            continue
        fields, original = layer_fields(layer), layer_fields(sources[identifier])
        patch = patches.get(identifier, {})
        try:
            size = len(json.dumps([fields, original, patch], allow_nan=False).encode())
        except (TypeError, ValueError, RecursionError):
            size = 65537
        if size > 65536 or size > budget:
            result[identifier] = {
                "properties_editable": False,
                "field_error": "Fields too large/non-JSON; use Edit all YAML.",
                "properties": {"left": "50%", "top": "50%", "variables": {}},
                "source_properties": {},
            }
            continue
        budget -= size
        result[identifier] = {
            "properties_editable": not stale,
            "fields": fields,
            "source_fields": original,
            "property_patch": deepcopy(patch),
            "properties": {
                "left": layer["layout"]["left"],
                "top": layer["layout"]["top"],
                "variables": deepcopy(layer["variables"]),
            },
            "source_properties": {
                "left": sources[identifier]["layout"]["left"],
                "top": sources[identifier]["layout"]["top"],
                "variables": deepcopy(sources[identifier]["variables"]),
            },
            "property_override": identifier in patches,
            "coordinate_space": {"width": canvas["width"], "height": canvas["height"]},
        }
    return result


def dynamic_graphics(value):
    """Iterative scan also tolerates shared/cyclic safe-YAML variable containers."""
    pending, seen = [value], set()
    while pending:
        item = pending.pop()
        if isinstance(item, str) and is_template_string(item):
            return True
        if isinstance(item, (dict, list)) and id(item) not in seen:
            seen.add(id(item))
            pending.extend(item.values() if isinstance(item, dict) else item)
    return False


def static_canvas_content(layer):
    """Group intrinsic bounds are fixed, independent of descendant content."""
    fields = {k: v for k, v in layer.items() if k not in ("conditions", "variables")}
    if "group" in fields:
        fields["group"] = {k: v for k, v in fields["group"].items() if k != "layers"}
    return not dynamic_graphics(fields) and not any(
        k in layer.get("animate", {}) for k in ("left", "top", "width", "rotation")
    )


def geometry_tracks(layer):
    return any(
        key in layer.get("animate", {}) for key in ("left", "top", "width", "rotation")
    )


def template_graphics_metadata(layer, resolved, space, budget=None):
    """Describe only validated expression adjustments; never parse Jinja in JS."""
    controls, blocked = {}, {}
    for key in ("left", "top", "width", "rotation"):
        raw = (
            layer.get("rotation", 0)
            if key == "rotation"
            else layer["layout"].get(key, "auto")
        )
        if not isinstance(raw, str) or not is_template_string(raw):
            continue
        value = (
            resolved.get("rotation", 0)
            if key == "rotation"
            else resolved["layout"].get(key, "auto")
        )
        controls[key] = template_control(
            raw, value, key, space["height"] if key == "top" else space["width"]
        )
        if not controls[key]["supported"]:
            blocked[
                "move"
                if key in ("left", "top")
                else "resize"
                if key == "width"
                else "rotate"
            ] = controls[key]["reason"]
    size = len(json.dumps(controls, ensure_ascii=False).encode())
    budget = [256 * 1024] if budget is None else budget
    if size > min(16384, budget[0]):
        controls = {
            key: {
                "supported": False,
                "reason": "Template controls exceed metadata budget; use inspector.",
            }
            for key in controls
        }
        blocked = {
            "move"
            if key in ("left", "top")
            else "resize"
            if key == "width"
            else "rotate": value["reason"]
            for key, value in controls.items()
        }
    else:
        budget[0] -= size
    return {"template_controls": controls, "template_control_blocked": blocked}


def geometry_revision(entry, c):
    return fingerprint(
        (
            revision(entry, c),
            c.editor_state_revision,
            c.editor_snapshot,
            c.data.layer_geometry,
        )
    ).hex()


def nested_canvas_metadata(c, metadata, ready, template_budget=None):
    """Attach local-space gestures only when every ancestor mapping is stable."""
    effective = getattr(c, "editor_effective", None) or c.scene
    template_budget = [256 * 1024] if template_budget is None else template_budget

    def walk(nodes, ancestors=()):
        for layer in nodes:
            if ancestors:
                node = metadata[layer["id"]]
                geometry = c.data.layer_geometry.get(layer["id"]) if ready else None
                if not ready:
                    reason = "Preview unavailable or stale; refresh first."
                elif not node.get("properties_editable"):
                    reason = "Inspector metadata unavailable; use Edit all YAML."
                elif any(
                    any(
                        k in p.get("animate", {})
                        for k in ("left", "top", "width", "rotation")
                    )
                    for p in ancestors
                ):
                    reason = "Animated ancestor geometry; use inspector."
                elif (
                    c.data.layer_geometry.get(ancestors[0]["id"], {}).get("native")
                    is False
                ):
                    reason = "Native-grid measurements required; use inspector."
                elif not geometry:
                    reason = (
                        "Object/ancestor hidden, clipped or numerically unstable; "
                        "use inspector."
                    )
                elif geometry_tracks(layer):
                    reason = "Animated object geometry; use inspector."
                else:
                    reason = None
                templated_parent = any(
                    dynamic_graphics(
                        [p["layout"], p["rotation"], p.get("variables", {})]
                    )
                    for p in ancestors
                )
                templated_self = not static_canvas_content(layer)
                if geometry:
                    resolved = {
                        n["id"]: n for n, _ in walk_layers(c.editor_snapshot["layers"])
                    }.get(layer["id"])
                    if resolved is not None:
                        node.update(
                            template_graphics_metadata(
                                layer,
                                resolved,
                                node["coordinate_space"],
                                template_budget,
                            )
                        )
                node.update(
                    geometry=geometry,
                    transform_editable=reason is None
                    and not (templated_parent or templated_self),
                    snapshot_transform_editable=reason is None
                    and (templated_parent or templated_self),
                    canvas_reason=reason
                    or (
                        "Snapshot-bound geometry; confirm template adjustments."
                        if templated_parent or templated_self
                        else None
                    ),
                )
            if "group" in layer:
                walk(layer["group"]["layers"], (*ancestors, layer))

    walk(effective["layers"])


async def handle_scene(hass, entry, c, msg):
    async with c._lock:
        if not c.scene:
            raise HomeAssistantError("Scene has not loaded; fix YAML and reload first")
        fresh = await hass.async_add_executor_job(
            read_revision, c.root, entry.data["scene_file"]
        )
        if (
            entry.state is not ConfigEntryState.LOADED
            or entry.runtime_data is not c
            or c._stopped
            or not entry.options.get(ENABLED)
        ):
            raise HomeAssistantError("Scene/settings changed; refresh before editing")
        stale = fresh != c.scene["_editor_source_revision"]
        if msg["action"] == "export_scene":
            return await handle_export(hass, entry, c, msg, stale, fresh)
        registry = er.async_get(hass)
        entity_id = None
        for domain in ("image", "camera"):
            identifier = registry.async_get_entity_id(domain, DOMAIN, entry.entry_id)
            state = hass.states.get(identifier) if identifier else None
            if (
                state
                and state.state not in ("unavailable", "unknown")
                and isinstance(state.attributes.get("entity_picture"), str)
                and state.attributes["entity_picture"].startswith(
                    ("/api/image_proxy/", "/api/camera_proxy/")
                )
            ):
                entity_id = identifier
                break
        ready = (
            c.last_update_success
            and c.scene_available
            and c.data is not None
            and entity_id is not None
            and c.editor_source_revision == c.scene["_editor_source_revision"]
            and c.editor_state_revision == c._state_revision
            and c.editor_layout_revision == fingerprint(overrides(entry))
        )
        if msg["action"] == "inspect_svg":
            if (
                not ready
                or stale
                or msg.get("expected_revision") != revision(entry, c)
                or msg.get("expected_state_revision") != c.editor_state_revision
            ):
                raise HomeAssistantError(
                    "Source/state/settings changed; refresh SVG inspector"
                )
            layers = {n["id"]: n for n, _ in walk_layers(c.editor_snapshot["layers"])}
            selected = layers.get(msg.get("layer_id"), {})
            source = selected.get("source")
            if not isinstance(source, str):
                raise HomeAssistantError("Select a visible source SVG layer")
            if msg.get("floorplan", False):
                result = await hass.async_add_executor_job(
                    floorplan_pick,
                    c.root,
                    entry.data["scene_file"],
                    deepcopy(c.editor_snapshot),
                    msg.get("layer_id"),
                    msg.get("pose_frame", 0),
                )
            else:
                result = await hass.async_add_executor_job(
                    inspect_svg, c.root, entry.data["scene_file"], source
                )
            after = await hass.async_add_executor_job(
                read_revision, c.root, entry.data["scene_file"]
            )
            if (
                stale
                or after != fresh
                or msg.get("expected_revision") != revision(entry, c)
                or msg.get("expected_state_revision") != c._state_revision
                or c._stopped
                or entry.runtime_data is not c
            ):
                raise HomeAssistantError(
                    "Source/state/settings changed during SVG inspection"
                )
            return result
        definitions = {layer["id"]: layer for layer in c.scene["layers"]}
        if msg["action"] in ("preview_structure", "save_structure"):
            return await handle_structure(hass, entry, c, msg, stale, fresh)
        if msg["action"] in ("preview_properties", "save_properties"):
            return await handle_properties(hass, entry, c, msg, stale, fresh)
        if msg["action"] in ("save", "preview"):
            # Check after the executor await, with no await between CAS and update.
            if (
                entry.state is not ConfigEntryState.LOADED
                or entry.runtime_data is not c
                or c._stopped
                or not entry.options.get(ENABLED)
                or stale
                or msg.get("expected_revision") != revision(entry, c)
            ):
                raise HomeAssistantError(
                    "Scene/settings changed; reload YAML or refresh before saving"
                )
            if not ready:
                raise HomeAssistantError("Scene is unavailable or has a render error")
            if "layouts" not in msg:
                raise HomeAssistantError("An explicit layouts mapping is required")
            layouts = LAYOUTS(msg["layouts"])
            for identifier in layouts:
                if identifier not in definitions or not editable(
                    definitions[identifier]
                ):
                    raise HomeAssistantError(
                        "Only static-position root layers can be edited"
                    )
                if identifier not in c.editor_positions and layouts[
                    identifier
                ] != overrides(entry).get(identifier):
                    raise HomeAssistantError("Hidden layers cannot be positioned")
            if msg["action"] == "preview":
                state_revision = c.editor_state_revision
                if (
                    msg.get("expected_state_revision") != state_revision
                    or c.editor_snapshot is None
                ):
                    raise HomeAssistantError(
                        "Scene state changed; refresh before previewing"
                    )
                result = await hass.async_add_executor_job(
                    render_preview,
                    c.root,
                    entry.data["scene_file"],
                    c.editor_snapshot,
                    definitions,
                    layouts,
                )
                fresh_after = await hass.async_add_executor_job(
                    read_revision, c.root, entry.data["scene_file"]
                )
                if (
                    entry.state is not ConfigEntryState.LOADED
                    or entry.runtime_data is not c
                    or c._stopped
                    or not entry.options.get(ENABLED)
                    or msg.get("expected_revision") != revision(entry, c)
                    or state_revision != c._state_revision
                    or fresh_after != fresh
                ):
                    raise HomeAssistantError(
                        "Scene/settings changed during preview; refresh"
                    )
                return result
            options = {
                **entry.options,
                LAYOUT: {"scene_file": entry.data["scene_file"], "layers": layouts},
            }
            hass.config_entries.async_update_entry(entry, options=options)
            return {"revision": revision(entry, c), "overrides": layouts}
        metadata = object_metadata(entry, c, stale)
        roots = []
        for identifier, layer in definitions.items():
            position = c.editor_positions.get(identifier)
            roots.append(
                {
                    "id": identifier,
                    "properties_editable": not stale
                    and not any(
                        key in layer.get("animate", {}) for key in ("left", "top")
                    ),
                    "properties": {
                        "left": layer["layout"]["left"],
                        "top": layer["layout"]["top"],
                        "variables": deepcopy(layer["variables"]),
                    },
                    "source_properties": {
                        "left": c.editor_definitions[identifier]["layout"]["left"],
                        "top": c.editor_definitions[identifier]["layout"]["top"],
                        "variables": deepcopy(
                            c.editor_definitions[identifier]["variables"]
                        ),
                    },
                    "property_override": identifier in property_overrides(entry),
                    "editable": bool(
                        ready and not stale and position and editable(layer)
                    ),
                    "visible": position is not None,
                    "left": percent(position["left"], c.scene["canvas"]["width"])
                    if position
                    else None,
                    "top": percent(position["top"], c.scene["canvas"]["height"])
                    if position
                    else None,
                    "anchor": layer["layout"]["anchor"],
                    "base_left": percent(
                        layer["layout"]["left"], c.scene["canvas"]["width"]
                    )
                    if editable(layer)
                    else None,
                    "base_top": percent(
                        layer["layout"]["top"], c.scene["canvas"]["height"]
                    )
                    if editable(layer)
                    else None,
                }
            )
        template_budget = [256 * 1024]
        for root in roots:
            root.update(metadata.get(root["id"], {}))
            geometry = c.data.layer_geometry.get(root["id"]) if ready else None
            root["geometry"] = geometry
            layer = definitions[root["id"]]

            eligible = bool(
                geometry
                and geometry["native"]
                and root.get("properties_editable")
                and not geometry_tracks(layer)
            )
            root["transform_editable"] = eligible and static_canvas_content(layer)
            root["snapshot_transform_editable"] = (
                eligible and not static_canvas_content(layer)
            )
            if geometry:
                resolved = {
                    n["id"]: n for n, _ in walk_layers(c.editor_snapshot["layers"])
                }.get(layer["id"])
                if resolved is not None:
                    root.update(
                        template_graphics_metadata(
                            layer, resolved, c.scene["canvas"], template_budget
                        )
                    )
                    if any(key in root["template_controls"] for key in ("left", "top")):
                        geometry = {
                            **geometry,
                            "anchor_left": coordinate(
                                resolved["layout"]["left"], c.scene["canvas"]["width"]
                            ),
                            "anchor_top": coordinate(
                                resolved["layout"]["top"], c.scene["canvas"]["height"]
                            ),
                        }
                        root["geometry"] = geometry
            metadata[root["id"]].update(
                geometry=geometry,
                transform_editable=root["transform_editable"],
                snapshot_transform_editable=root["snapshot_transform_editable"],
                template_controls=root.get("template_controls", {}),
                template_control_blocked=root.get("template_control_blocked", {}),
            )
        nested_canvas_metadata(c, metadata, ready and not stale, template_budget)
        if ready and not stale:
            for identifier, node in metadata.items():
                node["canvas_revision"] = object_revision(
                    revision(entry, c),
                    c.editor_snapshot,
                    c.data.layer_geometry,
                    identifier,
                )
            for root in roots:
                root["canvas_revision"] = metadata[root["id"]]["canvas_revision"]
        model = {
            "entry_id": entry.entry_id,
            "title": entry.title,
            "revision": revision(entry, c),
            "state_revision": c.editor_state_revision,
            "geometry_revision": geometry_revision(entry, c)
            if ready and not stale
            else None,
            "canvas": dict(c.scene["canvas"]),
            "ready": ready,
            "stale": stale,
            "entity_id": entity_id,
            "layers": roots,
            "object_tree": scene_object_tree(
                (getattr(c, "editor_effective", None) or c.scene)["layers"],
                metadata=metadata,
            ),
            "overrides": {
                k: v
                for k, v in overrides(entry).items()
                if k in definitions and editable(definitions[k])
            },
        }

        model["timeline"] = (
            timeline(c.editor_snapshot)
            if ready and c.editor_snapshot
            else {"count": 1, "duration": 0, "fps": 1, "loop": False}
        )
        if msg["action"] == "preview_pose":
            return await handle_pose(hass, entry, c, msg, model, fresh)
        if msg["action"] == "get":
            c._editor_pose = {}
        return model


async def handle_pose(hass, entry, c, msg, model, fresh):
    if (
        not model["ready"]
        or model["stale"]
        or msg.get("expected_revision") != model["revision"]
        or msg.get("expected_state_revision") != model["state_revision"]
    ):
        raise HomeAssistantError("Scene changed; refresh before choosing a pose")
    index = msg.get("pose_frame")
    base = {k: v for k, v in c.scene.items() if k != "layers"}
    base["layers"] = list(deepcopy(c.editor_definitions).values())
    path = await hass.async_add_executor_job(
        scene_path, c.root, entry.data["scene_file"]
    )
    live_msg = {k: v for k, v in msg.items() if k != "pose_frame"}
    live_msg["expected_geometry_revision"] = geometry_revision(entry, c)
    await check_geometry_snapshot(hass, entry, c, live_msg, base, path)
    state_revision = c._state_revision
    result = await hass.async_add_executor_job(
        render_pose, c.root, entry.data["scene_file"], c.editor_snapshot, index
    )
    await check_geometry_snapshot(hass, entry, c, live_msg, base, path)
    after = await hass.async_add_executor_job(
        read_revision, c.root, entry.data["scene_file"]
    )
    if (
        entry.runtime_data is not c
        or c._stopped
        or entry.state is not ConfigEntryState.LOADED
        or not entry.options.get(ENABLED)
        or fresh != after
        or msg["expected_revision"] != revision(entry, c)
        or state_revision != c._state_revision
    ):
        raise HomeAssistantError("Scene/state/settings changed during pose preview")
    base_revision = geometry_revision(entry, c)
    token = fingerprint((base_revision, index, result["signature"])).hex()
    effective = (getattr(c, "editor_effective", None) or c.scene)["layers"]
    model = pose_model(
        model,
        effective,
        result,
        index,
        token,
        template_metadata=template_graphics_metadata,
    )
    c._editor_pose = {
        "frame": index,
        "token": token,
        "signature": result["signature"],
        "base_revision": base_revision,
        "state_revision": state_revision,
    }
    return {
        "png": result["png"],
        "width": result["width"],
        "height": result["height"],
        "model": model,
    }


async def handle_export(hass, entry, c, msg, stale, fresh):
    """Export raw saved definitions, never live state values or unsaved drafts."""
    from .coordinator import async_compile_scene

    expected = msg.get("expected_revision")
    if stale or expected != revision(entry, c):
        raise HomeAssistantError("Source/settings changed; refresh before exporting")
    scene, result = await hass.async_add_executor_job(
        prepare_export,
        c.root,
        entry.data["scene_file"],
        stored_operations(entry),
        property_overrides(entry),
        overrides(entry),
    )
    if result["source_revision"] != fresh:
        raise HomeAssistantError("Source changed during export; reload YAML")
    path = await hass.async_add_executor_job(
        scene_path, c.root, entry.data["scene_file"]
    )
    await async_compile_scene(hass, scene, path)
    current = await hass.async_add_executor_job(
        partial(read_sources, c.root, entry.data["scene_file"], locations=False)
    )
    if (
        entry.runtime_data is not c
        or c._stopped
        or entry.state is not ConfigEntryState.LOADED
        or not entry.options.get(ENABLED)
        or expected != revision(entry, c)
        or current["error"]
        or result["source_digest"] != current["source_revision"]
    ):
        raise HomeAssistantError("Source/settings changed during export; refresh")
    result.pop("source_digest")
    return result


async def resolve_editor_snapshot(hass, entry, candidate, path, layouts):
    """Private resolver only: no live listeners, output bytes, timers or caches."""
    from .coordinator import CompositorCoordinator, async_compile_scene
    from .dependencies import SceneDependencies, condition_dependencies
    from .scene import walk_layers

    # HA condition validation replaces YAML strings with runtime Template objects.
    # Never let a private preview compile its caller's raw definitions in place:
    # scoped snapshots intentionally share their selected subtree with that input.
    candidate, _, checks = await async_compile_scene(hass, deepcopy(candidate), path)
    resolver = CompositorCoordinator(hass, entry)
    resolver.scene, resolver._checks = candidate, checks
    resolver._collecting = SceneDependencies()
    resolver._collecting.entities.update(candidate["watch_entities"])
    for layer, _ in walk_layers(candidate["layers"]):
        dependencies, templates = condition_dependencies(layer["conditions"])
        resolver._collecting.entities.update(dependencies.entities)
        resolver._collecting.domains.update(dependencies.domains)
        resolver._collecting.all_states |= dependencies.all_states
        resolver._condition_templates.append(templates)
    return resolver.resolve_snapshot(layouts), resolver._collecting


def dependency_revision(hass, dependencies):
    return fingerprint(
        sorted(
            (state.entity_id, state.as_dict())
            for state in hass.states.async_all()
            if dependencies.matches(state.entity_id)
        )
    )


async def handle_source_preview(hass, entry, c, msg):
    """Render one in-memory source-file draft against its full include graph."""
    lock = hass.data.setdefault(DOMAIN + "_source_lock", asyncio.Lock())
    async with lock, c._lock:
        settings = fingerprint((entry.data, entry.options)).hex()
        if (
            entry.runtime_data is not c
            or c._stopped
            or entry.state is not ConfigEntryState.LOADED
            or not entry.options.get(ENABLED)
            or msg.get("settings_revision") != settings
        ):
            raise HomeAssistantError("Scene/settings changed; reopen YAML")
        if any(key not in msg for key in ("filename", "text", "source_revision")):
            raise HomeAssistantError("File, text and source revision are required")
        args = (
            c.root,
            entry.data["scene_file"],
            msg["filename"],
            msg["text"],
            msg["source_revision"],
        )
        candidate, path, graph = await hass.async_add_executor_job(
            prepare_source_preview, *args
        )
        use_overrides = msg.get("apply_saved_overrides", True)
        properties = property_overrides(entry) if use_overrides else {}
        layouts = overrides(entry) if use_overrides else {}
        if use_overrides:
            candidate = await hass.async_add_executor_job(
                apply_structure, candidate, stored_operations(entry)
            )
        candidate = apply_properties(candidate, properties)
        snapshot, dependencies = await resolve_editor_snapshot(
            hass, entry, candidate, path, layouts
        )
        before = dependency_revision(hass, dependencies)
        result = await hass.async_add_executor_job(
            render_preview,
            c.root,
            entry.data["scene_file"],
            snapshot,
            {node["id"]: node for node in snapshot["layers"]},
            {},
        )
        _, _, after_graph = await hass.async_add_executor_job(
            prepare_source_preview, *args
        )
        if (
            entry.runtime_data is not c
            or c._stopped
            or entry.state is not ConfigEntryState.LOADED
            or not entry.options.get(ENABLED)
            or fingerprint((entry.data, entry.options)).hex() != settings
            or graph != after_graph
            or dependency_revision(hass, dependencies) != before
        ):
            raise HomeAssistantError(
                "Source/state/settings changed during YAML preview; refresh"
            )
        return {
            **result,
            "canvas": dict(snapshot["canvas"]),
            "apply_saved_overrides": use_overrides,
            "property_override_count": len(properties),
            "position_override_count": len(layouts),
        }


async def resolve_object_snapshot(hass, entry, scene, path, layouts, identifier):
    scoped = object_snapshot(scene, identifier)
    if scoped is None:
        raise HomeAssistantError("Selected object is no longer visible; refresh")
    # Explicit scene watchers trigger live updates but do not define object
    # geometry. Collect actual template/condition reads for this branch instead.
    scoped["watch_entities"] = []
    return await resolve_editor_snapshot(hass, entry, scoped, path, layouts)


async def check_object_snapshot(hass, entry, c, msg, base, path):
    """Remeasure the unchanged object without treating siblings as edit conflicts."""
    if (
        not c.last_update_success
        or not c.scene_available
        or c.data is None
        or c.editor_snapshot is None
        or "pose_frame" in msg
    ):
        raise HomeAssistantError("Canvas snapshot unavailable; refresh before editing")
    current = apply_properties(base, property_overrides(entry))
    identifier = msg.get("layer_id")
    snapshot, _ = await resolve_object_snapshot(
        hass, entry, current, path, dict(overrides(entry)), identifier
    )
    geometry = await hass.async_add_executor_job(
        measure_asset_snapshot, c.root, entry.data["scene_file"], snapshot
    )
    # State can change while assets are measured. Re-resolve after that await.
    after, deps = await resolve_object_snapshot(
        hass, entry, current, path, dict(overrides(entry)), identifier
    )
    expected = msg.get("expected_object_revision")
    if (
        snapshot != after
        or expected is None
        or expected != object_revision(revision(entry, c), after, geometry, identifier)
    ):
        raise HomeAssistantError(
            "Selected object or parent geometry changed; refresh before editing"
        )
    return deps, dependency_revision(hass, deps)


async def check_geometry_snapshot(hass, entry, c, msg, base, path):
    if "expected_object_revision" in msg:
        return await check_object_snapshot(hass, entry, c, msg, base, path)
    if (
        not c.last_update_success
        or not c.scene_available
        or c.data is None
        or c.editor_snapshot is None
        or c.editor_state_revision != c._state_revision
        or msg.get("expected_state_revision") != c.editor_state_revision
        or msg.get("expected_geometry_revision")
        != (
            getattr(c, "_editor_pose", {}).get("token")
            if "pose_frame" in msg
            else geometry_revision(entry, c)
        )
    ):
        raise HomeAssistantError("Canvas snapshot changed; refresh before editing")
    pose = getattr(c, "_editor_pose", {}) if "pose_frame" in msg else None
    if pose is not None and (
        pose.get("frame") != msg["pose_frame"]
        or pose.get("base_revision") != geometry_revision(entry, c)
    ):
        raise HomeAssistantError("Frozen pose changed; choose the frame again")
    current = apply_properties(base, property_overrides(entry))
    snapshot, _ = await resolve_editor_snapshot(
        hass, entry, current, path, dict(overrides(entry))
    )
    if snapshot != c.editor_snapshot:
        raise HomeAssistantError(
            "Canvas geometry/state changed; refresh before editing"
        )
    if pose is not None:
        sampled = await hass.async_add_executor_job(
            render_pose, c.root, entry.data["scene_file"], snapshot, msg["pose_frame"]
        )
        if sampled["signature"] != pose["signature"]:
            raise HomeAssistantError(
                "Frozen pose artwork/geometry changed; choose frame again"
            )
    else:
        reduced = any(
            value.get("native") is False for value in c.data.layer_geometry.values()
        )
        geometry = await hass.async_add_executor_job(
            measure_asset_snapshot,
            c.root,
            entry.data["scene_file"],
            snapshot,
            dict(c.renderer.output_sizes) if reduced else None,
            reduced,
        )
        if geometry != c.data.layer_geometry:
            raise HomeAssistantError(
                "Canvas asset geometry changed; render and refresh before editing"
            )


async def handle_properties(hass, entry, c, msg, stale, fresh):
    """Validate/render root expression overrides without touching live caches/files."""
    if stale or msg.get("expected_revision") != revision(entry, c):
        raise HomeAssistantError(
            "Scene/settings changed; refresh before editing properties"
        )
    identifier = msg.get("layer_id")
    definitions = getattr(c, "editor_definitions", {})
    objects = {node["id"]: node for node, _ in walk_layers(list(definitions.values()))}
    if identifier not in objects:
        raise HomeAssistantError("Select an existing layer or nested object")
    patches = property_overrides(entry)
    if msg.get("reset_properties"):
        patches.pop(identifier, None)
    else:
        if "properties" not in msg:
            raise HomeAssistantError("Explicit layer properties are required")
        patches[identifier] = property_values(msg["properties"])
    if (
        len(json.dumps(patches, ensure_ascii=False, allow_nan=False).encode())
        > 256 * 1024
    ):
        raise HomeAssistantError("Scene property overrides exceed 256 KiB")
    if len(patches) > 128:
        raise HomeAssistantError("At most 128 objects can have property overrides")
    # Original definitions have not been compiled into HA runtime templates.
    base = {key: value for key, value in c.scene.items() if key != "layers"}
    base["layers"] = list(deepcopy(definitions).values())
    candidate = apply_properties(base, patches)
    if "pose_frame" in msg:
        before = apply_properties(base, property_overrides(entry))
        old = next(n for n, _ in walk_layers(before["layers"]) if n["id"] == identifier)
        new = next(
            n for n, _ in walk_layers(candidate["layers"]) if n["id"] == identifier
        )
        for key in ("left", "top", "width", "rotation"):
            if key in old.get("animate", {}):
                a = old["layout"] if key != "rotation" else old
                b = new["layout"] if key != "rotation" else new
                if a.get(key) != b.get(key):
                    raise HomeAssistantError(
                        "Tracked base geometry is read-only in frozen pose mode"
                    )
    path = await hass.async_add_executor_job(
        scene_path, c.root, entry.data["scene_file"]
    )
    if msg.get("canvas_edit"):
        await check_geometry_snapshot(hass, entry, c, msg, base, path)
    state_revision = c._state_revision
    layouts = dict(overrides(entry))
    layouts.pop(identifier, None)
    snapshot, dependencies = await resolve_editor_snapshot(
        hass, entry, candidate, path, layouts
    )
    dependency_before = dependency_revision(hass, dependencies)
    # The snapshot is already resolved: do not restore raw Jinja during preview.
    resolved_definitions = {node["id"]: node for node in snapshot["layers"]}
    if "pose_frame" in msg:
        if not msg.get("canvas_edit"):
            raise HomeAssistantError(
                "Pose property edits require canvas snapshot guard"
            )
        result = await hass.async_add_executor_job(
            render_pose, c.root, entry.data["scene_file"], snapshot, msg["pose_frame"]
        )
        result = {
            k: v
            for k, v in result.items()
            if k not in ("geometry", "signature", "sampled_layers")
        }
    else:
        result = await hass.async_add_executor_job(
            render_preview,
            c.root,
            entry.data["scene_file"],
            snapshot,
            resolved_definitions,
            {},
        )
    scoped = msg.get("canvas_edit") and "expected_object_revision" in msg
    if msg.get("canvas_edit") and not scoped:
        await check_geometry_snapshot(hass, entry, c, msg, base, path)
    if scoped:
        original_deps, original_stamp = await check_geometry_snapshot(
            hass, entry, c, msg, base, path
        )
        candidate_after, candidate_deps = await resolve_object_snapshot(
            hass, entry, candidate, path, layouts, identifier
        )
        candidate_stamp = dependency_revision(hass, candidate_deps)
        if object_snapshot(snapshot, identifier) != candidate_after:
            raise HomeAssistantError(
                "Selected draft object changed during preview; refresh before editing"
            )
    fresh_after = await hass.async_add_executor_job(
        read_revision, c.root, entry.data["scene_file"]
    )
    # No await between the final scoped dependency checks and settings update.
    if scoped and (
        dependency_revision(hass, original_deps) != original_stamp
        or dependency_revision(hass, candidate_deps) != candidate_stamp
        or not c.scene_available
        or not c.last_update_success
    ):
        raise HomeAssistantError("Selected object changed during preview; refresh")
    if (
        entry.runtime_data is not c
        or c._stopped
        or entry.state is not ConfigEntryState.LOADED
        or not entry.options.get(ENABLED)
        or msg.get("expected_revision") != revision(entry, c)
        or fresh_after != fresh
        or (not scoped and c._state_revision != state_revision)
        or (not scoped and dependency_revision(hass, dependencies) != dependency_before)
    ):
        raise HomeAssistantError(
            "Scene/state/settings changed during property preview; refresh"
        )
    result["positions"] = {
        node["id"]: {
            "left": percent(node["layout"]["left"], candidate["canvas"]["width"]),
            "top": percent(node["layout"]["top"], candidate["canvas"]["height"]),
        }
        for node in snapshot["layers"]
    }
    result["local_positions"] = {
        node["id"]: {
            "left": percent(node["layout"]["left"], space["width"]),
            "top": percent(node["layout"]["top"], space["height"]),
        }
        for node, space in walk_layers(snapshot["layers"], snapshot["canvas"])
    }
    if msg["action"] == "save_properties":
        options = {
            **entry.options,
            PROPERTIES: {"scene_file": entry.data["scene_file"], "layers": patches},
            LAYOUT: {"scene_file": entry.data["scene_file"], "layers": layouts},
        }
        hass.config_entries.async_update_entry(entry, options=options)
        return {"saved": True}
    return result


async def handle_structure(hass, entry, c, msg, stale, fresh):
    if stale or msg.get("expected_revision") != revision(entry, c):
        raise HomeAssistantError("Source/settings changed; refresh structural editor")
    if "structure_operations" not in msg:
        raise ValueError("Explicit structural journal required")
    journal = operations(msg["structure_operations"])
    compaction = None
    if msg.get("compact_structure") and (
        msg["action"] != "preview_structure" or msg.get("structure_edit")
    ):
        raise ValueError("Compaction requires a separate structural preview")
    base = await hass.async_add_executor_job(
        load_with_revision, c.root, entry.data["scene_file"]
    )
    if base["_editor_source_revision"] != fresh:
        raise HomeAssistantError("Source changed")
    if msg.get("compact_structure"):
        journal, compaction = await hass.async_add_executor_job(
            compact_operations, base, journal
        )
    edit = msg.get("structure_edit")
    if edit:
        if edit.get("action") == "duplicate":
            edit = vol.Schema(
                {
                    vol.Required("action"): vol.In(["duplicate"]),
                    vol.Required("id"): str,
                    vol.Required("new_id"): str,
                }
            )(edit)
            draft = await hass.async_add_executor_job(apply_structure, base, journal)
            draft = apply_properties(draft, property_overrides(entry))
            apply_positions(
                overrides(entry), draft["layers"], draft["layers"], draft["canvas"]
            )
            edit = duplicate_operation(draft, edit.get("id"), edit.get("new_id"))
        journal = operations([*journal, edit])
    draft = await hass.async_add_executor_job(apply_structure, base, journal)
    effective = apply_properties(draft, property_overrides(entry))
    tree = scene_object_tree(effective["layers"])

    def compact(nodes):
        for node in nodes:
            node.pop("properties", None)
            compact(node["children"])

    compact(tree)
    path = await hass.async_add_executor_job(
        scene_path, c.root, entry.data["scene_file"]
    )
    snapshot, deps = await resolve_editor_snapshot(
        hass, entry, effective, path, dict(overrides(entry))
    )
    before = dependency_revision(hass, deps)
    result = await hass.async_add_executor_job(
        render_preview,
        c.root,
        entry.data["scene_file"],
        snapshot,
        {n["id"]: n for n in snapshot["layers"]},
        {},
    )
    after = await hass.async_add_executor_job(
        read_revision, c.root, entry.data["scene_file"]
    )
    if (
        entry.runtime_data is not c
        or c._stopped
        or not entry.options.get(ENABLED)
        or entry.state is not ConfigEntryState.LOADED
        or msg["expected_revision"] != revision(entry, c)
        or after != fresh
        or before != dependency_revision(hass, deps)
    ):
        raise HomeAssistantError(
            "Source/state/settings changed during structural preview"
        )
    if msg["action"] == "save_structure":
        hass.config_entries.async_update_entry(
            entry,
            options={
                **entry.options,
                STRUCTURE: {
                    "scene_file": entry.data["scene_file"],
                    "operations": journal,
                },
            },
        )
        return {"saved": True}
    return {
        **result,
        "operations": journal,
        "compaction": compaction,
        "object_tree": tree,
        "selected_id": edit.get("layer", {}).get("id")
        if edit and edit["action"] == "add"
        else None,
    }


@websocket_api.websocket_command(
    {
        vol.Required("type"): "image_compositor/editor",
        vol.Required("action"): vol.In(
            [
                "list",
                "get",
                "assets",
                "upload_asset",
                "inspect_asset",
                "rename_asset",
                "trash_asset",
                "trash_assets",
                "inspect_trash_asset",
                "restore_asset",
                "save",
                "preview",
                "sources",
                "validate_source",
                "save_source",
                "preview_source",
                "structure",
                "reset_structure",
                "preview_structure",
                "save_structure",
                "export_scene",
                "overrides",
                "remove_overrides",
                "preview_properties",
                "save_properties",
                "preview_pose",
                "inspect_svg",
                "refactor_asset_plan",
                "refactor_asset_apply",
            ]
        ),
        vol.Optional("entry_id"): str,
        vol.Optional("asset_root"): vol.In(["www", "scene_assets"]),
        vol.Optional("asset_folder"): vol.All(str, vol.Length(max=512)),
        vol.Optional("asset_name"): vol.All(str, vol.Length(max=80)),
        vol.Optional("asset_archive"): vol.All(str, vol.Length(max=128)),
        vol.Optional("asset_target"): vol.All(str, vol.Length(max=80)),
        vol.Optional("asset_revision"): vol.All(str, vol.Length(min=64, max=64)),
        vol.Optional("refactor_global", default=False): bool,
        vol.Optional("extended_refs", default=False): bool,
        vol.Optional("refactor_token"): vol.All(str, vol.Length(min=64, max=64)),
        vol.Optional("confirm_asset", default=False): bool,
        vol.Optional("asset_data"): vol.All(str, vol.Length(max=MAX_ENCODED)),
        vol.Optional("structure_operations"): operations,
        vol.Optional("structure_edit"): dict,
        vol.Optional("compact_structure", default=False): bool,
        vol.Optional("expected_revision"): str,
        vol.Optional("expected_state_revision"): int,
        vol.Optional("floorplan", default=False): bool,
        vol.Optional("pose_frame"): vol.All(int, vol.Range(min=0, max=119)),
        vol.Optional("expected_object_revision"): vol.All(
            str, vol.Length(min=64, max=64)
        ),
        vol.Optional("expected_geometry_revision"): vol.All(
            str, vol.Length(min=64, max=64)
        ),
        vol.Optional("canvas_edit", default=False): bool,
        vol.Optional("layouts"): dict,
        vol.Optional("layer_id"): vol.All(str, vol.Length(min=1, max=128)),
        vol.Optional("properties"): property_values,
        vol.Optional("reset_properties", default=False): bool,
        vol.Optional("filename"): str,
        vol.Optional("text"): vol.All(str, vol.Length(max=1024 * 1024)),
        vol.Optional("source_revision"): str,
        vol.Optional("settings_revision"): str,
        vol.Optional("apply_saved_overrides", default=True): bool,
        vol.Optional("override_targets"): vol.All(
            [
                {
                    vol.Required("kind"): vol.In(["position", "properties"]),
                    vol.Required("layer_id"): vol.All(str, vol.Length(min=1, max=1024)),
                }
            ],
            vol.Length(min=1, max=256),
        ),
        vol.Optional("clear_override_kinds"): vol.All(
            [vol.In(["position", "properties"])], vol.Length(min=1, max=2)
        ),
    }
)
@websocket_api.require_admin
@websocket_api.async_response
async def websocket_editor(hass, connection, msg):
    try:
        connection.send_result(msg["id"], await handle_editor(hass, msg))
    except (HomeAssistantError, ValueError, vol.Invalid, OSError) as err:
        connection.send_error(msg["id"], "editor_failed", str(err))


async def setup_panel(hass, entry):
    if (
        not entry.options.get(ENABLED)
        or getattr(hass, "http", None) is None
        or "frontend" not in hass.config.components
    ):
        return
    data = hass.data.setdefault(DOMAIN + "_editor", {})
    if not data.get("static"):
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    "/image_compositor/code-field.js",
                    str(Path(__file__).parent / "www/code-field.js"),
                    False,
                ),
                StaticPathConfig(
                    "/image_compositor/object-presets.js",
                    str(Path(__file__).parent / "www/object-presets.js"),
                    False,
                ),
                StaticPathConfig(
                    "/image_compositor/path-geometry.js",
                    str(Path(__file__).parent / "www/path-geometry.js"),
                    False,
                ),
                StaticPathConfig(
                    "/image_compositor/path-canvas.js",
                    str(Path(__file__).parent / "www/path-canvas.js"),
                    False,
                ),
                StaticPathConfig(
                    "/image_compositor/keyframe-editor.js",
                    str(Path(__file__).parent / "www/keyframe-editor.js"),
                    False,
                ),
                StaticPathConfig(
                    "/image_compositor/editor.js",
                    str(Path(__file__).parent / "www/editor.js"),
                    False,
                ),
            ]
        )
        data["static"] = True
    if PANEL not in hass.data.get("frontend_panels", {}):
        await panel_custom.async_register_panel(
            hass,
            frontend_url_path=PANEL,
            webcomponent_name="image-compositor-editor",
            sidebar_title="Image Compositor",
            sidebar_icon="mdi:image-edit",
            module_url="/image_compositor/editor.js?v=0.58.4",
            require_admin=True,
        )
    data.setdefault("entries", set()).add(entry.entry_id)


def unload_panel(hass, entry):
    data = hass.data.get(DOMAIN + "_editor", {})
    data.get("entries", set()).discard(entry.entry_id)
    remove_unused_panel(hass)


def remove_unused_panel(hass):
    """Keep the route stable during reload, remove it after a genuine last unload."""
    data = hass.data.get(DOMAIN + "_editor", {})
    if (
        not data.get("entries")
        and not data.get("reloads", 0)
        and PANEL in hass.data.get("frontend_panels", {})
    ):
        frontend.async_remove_panel(hass, PANEL)
