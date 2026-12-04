"""Bounded scene loading and strict schema with safe HA-style YAML includes."""

import math
from pathlib import Path

import voluptuous as vol

from .yaml_loader import SceneYamlReader

MAX_PIXELS = 16_000_000
MAX_FILE_BYTES = 32 * 1024 * 1024
BLEND_MODES = ("normal", "lighten", "screen", "multiply", "add")


def number(value, low=None, high=None):
    """Reject booleans, NaN and infinity as well as out-of-range numbers."""
    if isinstance(value, bool):
        raise ValueError("Expected a number, not a boolean")
    result = float(value)
    if (
        not math.isfinite(result)
        or (low is not None and result < low)
        or (high is not None and result > high)
    ):
        raise ValueError(f"Number outside allowed range: {value}")
    return result


def dimension(value):
    """Limit integer canvas dimensions."""
    if type(value) is not int or not 1 <= value <= 4096:
        raise vol.Invalid("Canvas dimensions must be integers from 1 to 4096")
    return value


VARIABLES = {str: object}
LAYOUT = vol.Schema(
    {
        vol.Optional("left", default="50%"): vol.Any(str, int, float),
        vol.Optional("top", default="50%"): vol.Any(str, int, float),
        vol.Optional("width"): vol.Any(str, int, float),
        vol.Optional("anchor", default="center"): vol.In(["center", "top_left"]),
    }
)
ICON_STYLE = vol.Schema(
    {
        vol.Optional("size", default=32): vol.Any(str, int, float),
        vol.Optional("padding", default=8): vol.Any(str, int, float),
        vol.Optional("color", default="#ffffff"): str,
        vol.Optional("opacity", default=1): vol.Any(str, int, float),
        vol.Optional("background", default="#20252ecc"): str,
        vol.Optional("background_opacity", default=1): vol.Any(str, int, float),
        vol.Optional("shape", default="circle"): str,
        vol.Optional("border_color", default="#00000000"): str,
        vol.Optional("border_width", default=0): vol.Any(str, int, float),
        vol.Optional("border_radius", default=8): vol.Any(str, int, float),
        vol.Optional("rotation", default=0): vol.Any(str, int, float),
    }
)


LAYER_FIELDS = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=128)),
        vol.Optional("source"): str,
        vol.Optional("icon"): str,
        vol.Optional("icon_style"): ICON_STYLE,
        vol.Optional("variables", default=dict): VARIABLES,
        vol.Optional("conditions", default=list): list,
        vol.Optional("opacity", default=1): vol.Any(str, int, float),
        vol.Optional("hue", default=0): vol.Any(str, int, float),
        vol.Optional("saturation", default=1): vol.Any(str, int, float),
        vol.Optional("blend_mode", default="normal"): vol.In(BLEND_MODES),
        vol.Optional("layout", default=dict): LAYOUT,
    }
)


def validate_layer(value):
    layer = LAYER_FIELDS(value)
    if ("source" in layer) == ("icon" in layer):
        raise vol.Invalid("Each layer needs exactly one of source or icon")
    if "source" in layer and "icon_style" in layer:
        raise vol.Invalid("icon_style can only be used with an icon layer")
    if "icon" in layer:
        layer.setdefault("icon_style", ICON_STYLE({}))
    layer["layout"].setdefault("width", "auto" if "icon" in layer else "100%")
    return layer


def validate_layers(value):
    """Concatenate explicit single-layer/list includes in order, without deep merges."""
    if not isinstance(value, list):
        raise vol.Invalid("layers must be a list of layer mappings or included lists")
    result, active, visited = [], set(), 0

    def visit(items, depth):
        nonlocal visited
        if id(items) in active:
            raise vol.Invalid("Circular layer list alias")
        if depth > 16:
            raise vol.Invalid("Layer lists exceed 16 nesting levels")
        active.add(id(items))
        try:
            for item in items:
                visited += 1
                if visited > 4096:
                    raise vol.Invalid("Layer lists exceed the item budget")
                if isinstance(item, list):
                    visit(item, depth + 1)
                else:
                    result.append(validate_layer(item))
                    if len(result) > 128:
                        raise vol.Invalid("Scene exceeds 128 layers")
        finally:
            active.remove(id(items))

    visit(value, 1)
    return result


LAYER = validate_layer
SCENE = vol.Schema(
    {
        vol.Required("version"): vol.All(int, vol.In([1])),
        vol.Required("canvas"): {
            vol.Required("width"): dimension,
            vol.Required("height"): dimension,
            vol.Optional("background", default="#00000000"): vol.Match(
                r"^#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?$"
            ),
        },
        vol.Optional("variables", default=dict): VARIABLES,
        vol.Optional("watch_entities", default=list): [str],
        vol.Required("layers"): validate_layers,
    }
)


def confined(path: Path, root: Path) -> Path:
    """Resolve symlinks and disallow directory traversal outside the root."""
    resolved = path.resolve(strict=True)
    if not resolved.is_relative_to(root.resolve()) or not resolved.is_file():
        raise ValueError("File must be inside its allowed configuration directory")
    return resolved


def scene_path(root: Path, name: str) -> Path:
    """Scene paths are relative to the HA configuration directory."""
    if Path(name).is_absolute() or ".." in Path(name).parts:
        raise ValueError("Scene path must be relative to the configuration directory")
    return confined(root / name, root)


def load_scene(root: Path, name: str) -> dict:
    """Load a bounded safe YAML document in an executor."""
    path = scene_path(root, name)
    scene = SCENE(SceneYamlReader(root).read(path))
    if type(scene["version"]) is not int:
        raise ValueError("Scene version must be integer 1")
    if scene["canvas"]["width"] * scene["canvas"]["height"] > MAX_PIXELS:
        raise ValueError("Canvas exceeds 16 megapixels")
    ids = [layer["id"] for layer in scene["layers"]]
    if len(ids) != len(set(ids)):
        raise ValueError("Layer IDs must be unique")
    return scene


def asset_path(root: Path, directory: Path, source: str) -> Path:
    """Map /local to www; otherwise allow relative paths inside /config only."""
    if (
        not isinstance(source, str)
        or not source
        or any(char in source for char in ("?", "#", ":", "\x00", "\\"))
    ):
        raise ValueError("Source must be a local file path without URL/query/fragment")
    if source.startswith("/local/"):
        allowed = root / "www"
        return confined(allowed / source.removeprefix("/local/"), allowed)
    if Path(source).is_absolute():
        raise ValueError(
            "Absolute sources are unsupported; use /local/ or relative paths"
        )
    return confined(directory / source, root)
