"""Non-destructive, scene-bound root layout overrides and revision helpers."""

import voluptuous as vol
from homeassistant.helpers.template import is_template_string

from .numeric import number
from .render_cache import fingerprint
from .scene import load_scene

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
