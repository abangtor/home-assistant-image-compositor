"""Non-destructive, scene-bound root layout overrides and revision helpers."""

import json
from copy import deepcopy

import voluptuous as vol
from homeassistant.helpers.template import is_template_string

from .numeric import number
from .render_cache import fingerprint
from .scene import load_scene, validate_scene, walk_layers

ENABLED = "enable_visual_editor"
LAYOUT = "editor_layout"
LAYOUTS = vol.All(
    {
        vol.All(str, vol.Length(min=1, max=128)): {
            vol.Required("left"): lambda v: number(v, 0, 100),
            vol.Required("top"): lambda v: number(v, 0, 100),
        }
    },
    vol.Length(max=128),
)


def editable(layer):
    return not (
        any(k in layer.get("animate", {}) for k in ("left", "top"))
        or any(
            isinstance(v, str) and is_template_string(v)
            for k, v in layer["layout"].items()
            if k in ("left", "top")
        )
    )


def overrides(entry):
    stored = entry.options.get(LAYOUT, {})
    if (
        not isinstance(stored, dict)
        or stored.get("scene_file") != entry.data["scene_file"]
    ):
        return {}
    try:
        return LAYOUTS(stored.get("layers", {}))
    except (vol.Invalid, ValueError, TypeError):
        return {}  # Malformed old storage must remain recoverable by resetting.


def apply_overrides(entry, definitions, layers, canvas):
    apply_positions(overrides(entry), definitions, layers, canvas)


def apply_positions(saved, definitions, layers, canvas):
    if not saved:
        return
    allowed = {layer["id"]: layer for layer in definitions if editable(layer)}
    for layer in layers:
        point = saved.get(layer["id"])
        if point and layer["id"] in allowed:
            for axis, dimension in (("left", "width"), ("top", "height")):
                original = allowed[layer["id"]]["layout"][axis]
                # Preserve pixel/percentage source coordinates exactly when an
                # untouched axis was merely transported through percent controls.
                if point[axis] != percent(original, canvas[dimension]):
                    layer["layout"][axis] = f"{point[axis]}%"


def revision(entry, coordinator):
    return fingerprint(
        (entry.data, entry.options, coordinator.scene["_editor_source_revision"])
    ).hex()


def percent(value, size):
    return (
        number(value[:-1])
        if isinstance(value, str) and value.endswith("%")
        else number(value) / size * 100
    )


def load_with_revision(root, name):
    """Read and hash parsed source on the worker, before HA condition compilation."""
    scene = load_scene(root, name)
    scene["_editor_source_revision"] = fingerprint(scene).hex()
    return scene


def read_revision(root, name):
    return load_with_revision(root, name)["_editor_source_revision"]


PROPERTIES = "editor_properties"


def property_values(value):
    """Bound JSON patches; original left/top/variables storage stays compatible."""
    result = vol.Schema(
        {
            vol.Optional("left"): vol.Any(str, int, float),
            vol.Optional("top"): vol.Any(str, int, float),
            vol.Optional("variables"): {str: object},
            vol.Optional("fields"): {str: object},
            vol.Optional("unset"): vol.All(
                [[vol.All(str, vol.Length(min=1, max=128))]], vol.Length(max=64)
            ),
        }
    )(value)
    visited, active = 0, set()

    def check(item, depth=0):
        nonlocal visited
        visited += 1
        if depth > 16 or visited > 10000:
            raise ValueError("Layer properties exceed nesting/item limits (16/10000)")
        if isinstance(item, (dict, list)):
            if id(item) in active:
                raise ValueError("Circular layer properties")
            active.add(id(item))
            if isinstance(item, dict) and any(not isinstance(k, str) for k in item):
                raise ValueError("Property object keys must be strings")
            for child in item.values() if isinstance(item, dict) else item:
                check(child, depth + 1)
            active.remove(id(item))
        elif item is not None and type(item) not in (str, int, float, bool):
            raise ValueError("Layer properties must be JSON values")

    check(result)
    if len(json.dumps(result, allow_nan=False).encode()) > 65536:
        raise ValueError("Layer properties exceed 64 KiB")
    fields = result.get("fields", {})
    if (
        "id" in fields
        or "layers" in fields
        or "template" in fields
        or "parameters" in fields
    ):
        raise ValueError(
            "Object identity and component structure must be edited in YAML"
        )
    if "group" in fields and (
        not isinstance(fields["group"], dict)
        or set(fields["group"]) - {"width", "height"}
    ):
        raise ValueError(
            "Only group dimensions can be overridden; children stay in YAML"
        )
    for path in result.get("unset", []):
        if (
            not 1 <= len(path) <= 8
            or path[0] == "id"
            or path[0] == "group"
            and (len(path) == 1 or path[1] == "layers")
        ):
            raise ValueError(
                "Cannot unset identity/group children; paths need 1–8 keys"
            )
    for variables in (result.get("variables", {}), fields.get("variables", {})):
        if not isinstance(variables, dict) or len(variables) > 64:
            raise ValueError("At most 64 layer variables can be overridden")
    if len(set(result.get("variables", {})) | set(fields.get("variables", {}))) > 64:
        raise ValueError("At most 64 layer variables can be overridden")
    return result


def property_overrides(entry):
    stored = entry.options.get(PROPERTIES, {})
    if (
        not isinstance(stored, dict)
        or stored.get("scene_file") != entry.data["scene_file"]
    ):
        return {}
    layers = stored.get("layers", {})
    if not isinstance(layers, dict) or len(layers) > 128:
        return {}
    try:
        if (
            len(json.dumps(layers, ensure_ascii=False, allow_nan=False).encode())
            > 256 * 1024
        ):
            return {}
        return {
            key: property_values(value)
            for key, value in layers.items()
            if isinstance(key, str)
        }
    except (ValueError, TypeError, vol.Invalid):
        return {}


def layer_fields(layer):
    """Copy editable fields, without exposing identity or a group's child list."""
    return {
        key: deepcopy({k: v for k, v in value.items() if k != "layers"})
        if key == "group"
        else deepcopy(value)
        for key, value in layer.items()
        if key != "id"
    }


def apply_properties(scene, properties, *, validate=True):
    """Patch each unique raw node before compilation, preserving source identity."""
    result = deepcopy(scene)

    def merge(base, patch):
        for key, value in patch.items():
            if isinstance(value, dict) and isinstance(base.get(key), dict):
                merge(base[key], value)
            else:
                base[key] = deepcopy(value)

    for layer, _ in list(walk_layers(result["layers"])):
        patch = properties.get(layer["id"], {})
        for path in patch.get("unset", []):
            target = layer
            for key in path[:-1]:
                if not isinstance(target, dict):
                    raise ValueError(
                        "Unset paths traverse mappings only, not lists/scalars"
                    )
                target = target.get(key, {})
            if not isinstance(target, dict):
                raise ValueError(
                    "Unset paths traverse mappings only, not lists/scalars"
                )
            target.pop(path[-1], None)
        merge(layer, patch.get("fields", {}))
        if not isinstance(layer.setdefault("layout", {}), dict) or not isinstance(
            layer.setdefault("variables", {}), dict
        ):
            raise ValueError("Layer layout and variables must be mappings")
        layer["layout"].update({k: patch[k] for k in ("left", "top") if k in patch})
        layer.setdefault("variables", {}).update(patch.get("variables", {}))
    if validate and properties:
        marker = result.pop("_editor_source_revision", None)
        result = validate_scene(result)
        if marker is not None:
            result["_editor_source_revision"] = marker
    return result
