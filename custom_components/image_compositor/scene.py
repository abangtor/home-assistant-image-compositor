"""Bounded scene loading and strict schema with safe HA-style YAML includes."""

from pathlib import Path

import voluptuous as vol

from .animation import (
    ANIMATE,
    MAX_SCENE_KEYFRAMES,
    SEQUENCE,
    durations,
    is_dynamic,
    sequence_indices,
    validate_animation,
)
from .availability import availability_templates
from .icon_packs import validate_icon_packs
from .numeric import number as number
from .svg_elements import SVG_ELEMENTS
from .template_library import expand_templates
from .yaml_loader import SceneYamlReader

MAX_PIXELS = 16_000_000
MAX_FILE_BYTES = 32 * 1024 * 1024
BLEND_MODES = ("normal", "lighten", "screen", "multiply", "add")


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


VALUE = vol.Any(str, int, float)
TEXT_STYLE = vol.Schema(
    {
        vol.Optional("size", default=24): VALUE,
        vol.Optional("color", default="#ffffff"): str,
        vol.Optional("font"): str,
        vol.Optional("padding", default=0): VALUE,
        vol.Optional("spacing", default=4): VALUE,
        vol.Optional("align", default="left"): vol.In(("left", "center", "right")),
        vol.Optional("stroke_width", default=0): VALUE,
        vol.Optional("stroke_color", default="#000000"): str,
        vol.Optional("background", default="#00000000"): str,
    }
)
SHAPE_STYLE = vol.Schema(
    {
        vol.Optional("width", default=100): VALUE,
        vol.Optional("height", default=100): VALUE,
        vol.Optional("fill", default="#ffffff"): str,
        vol.Optional("stroke", default="#00000000"): str,
        vol.Optional("stroke_width", default=0): VALUE,
        vol.Optional("radius", default=12): VALUE,
        vol.Optional("points"): [[VALUE]],
        vol.Optional("start", default=0): VALUE,
        vol.Optional("end", default=360): VALUE,
    }
)
SHAPES = (
    "rectangle",
    "rounded_rectangle",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "arc",
)


def walk_layers(layers, canvas=None):
    """Yield each node and its parent coordinate space in draw order."""
    for layer in layers:
        yield layer, canvas
        if "group" in layer:
            yield from walk_layers(layer["group"]["layers"], layer["group"])


LAYER_FIELDS = vol.Schema(
    {
        vol.Required("id"): vol.All(str, vol.Length(min=1, max=128)),
        vol.Optional("source"): str,
        vol.Optional("animated_source"): str,
        vol.Optional("svg_elements"): SVG_ELEMENTS,
        vol.Optional("frames"): vol.All([str], vol.Length(min=2, max=120)),
        vol.Optional("sequence"): SEQUENCE,
        vol.Optional("icon"): str,
        vol.Optional("text"): str,
        vol.Optional("text_style"): TEXT_STYLE,
        vol.Optional("shape"): vol.In(SHAPES),
        vol.Optional("shape_style"): SHAPE_STYLE,
        vol.Optional("group"): dict,
        vol.Optional("icon_style"): ICON_STYLE,
        vol.Optional("variables", default=dict): VARIABLES,
        vol.Optional("conditions", default=list): list,
        vol.Optional("opacity", default=1): vol.Any(str, int, float),
        vol.Optional("animate"): ANIMATE,
        vol.Optional("rotation", default=0): vol.Any(str, int, float),
        vol.Optional("hue", default=0): vol.Any(str, int, float),
        vol.Optional("saturation", default=1): vol.Any(str, int, float),
        vol.Optional("blend_mode", default="normal"): vol.In(BLEND_MODES),
        vol.Optional("layout", default=dict): LAYOUT,
    }
)


def validate_layer(value, _depth=0, _active=None, _budget=None):
    _budget = [0] if _budget is None else _budget
    _budget[0] += 1
    if _budget[0] > 128:
        raise vol.Invalid("Scene exceeds 128 layers including group children")
    if _depth > 8:
        raise vol.Invalid("Groups exceed 8 nesting levels")
    _active = set() if _active is None else _active
    if id(value) in _active:
        raise vol.Invalid("Circular group alias")
    layer = LAYER_FIELDS(value)
    if (
        sum(
            key in layer
            for key in (
                "source",
                "animated_source",
                "icon",
                "frames",
                "text",
                "shape",
                "group",
            )
        )
        != 1
    ):
        raise vol.Invalid(
            "Each layer needs exactly one of source, animated_source, icon, frames, "
            "text, shape or group"
        )
    if "sequence" in layer and not any(
        k in layer for k in ("frames", "animated_source")
    ):
        raise vol.Invalid("sequence settings require frames or animated_source")
    if "frames" in layer or "animated_source" in layer:
        layer.setdefault("sequence", SEQUENCE({}))
        holds = layer["sequence"].get("durations")
        if (
            "frames" in layer
            and holds is not None
            and len(holds) != len(layer["frames"])
        ):
            raise vol.Invalid("sequence durations must have one value per frame")
    if "icon" not in layer and "icon_style" in layer:
        raise vol.Invalid("icon_style can only be used with an icon layer")
    if "icon" in layer:
        layer.setdefault("icon_style", ICON_STYLE({}))
    for content, schema in (("text", TEXT_STYLE), ("shape", SHAPE_STYLE)):
        style = f"{content}_style"
        if style in layer and content not in layer:
            raise vol.Invalid(f"{style} requires a {content} layer")
        if content in layer:
            layer.setdefault(style, schema({}))
    if "group" in layer:
        group = vol.Schema(
            {
                vol.Required("width"): dimension,
                vol.Required("height"): dimension,
                vol.Required("layers"): list,
            }
        )(layer["group"])
        if group["width"] * group["height"] > MAX_PIXELS:
            raise vol.Invalid("Group exceeds 16 megapixels")
        _active.add(id(value))
        group["layers"] = validate_layers(group["layers"], _depth + 1, _active, _budget)
        _active.remove(id(value))
        layer["group"] = group
    if "svg_elements" in layer and "source" not in layer:
        raise vol.Invalid("svg_elements requires a source SVG layer")
    native = any(key in layer for key in ("icon", "text", "shape", "group"))
    layer["layout"].setdefault("width", "auto" if native else "100%")
    return layer


def validate_layers(value, _depth=0, _active=None, _budget=None):
    """Concatenate explicit single-layer/list includes in order, without deep merges."""
    if not isinstance(value, list):
        raise vol.Invalid("layers must be a list of layer mappings or included lists")
    _budget = [0] if _budget is None else _budget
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
                    result.append(validate_layer(item, _depth, _active, _budget))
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
        vol.Optional("icon_packs"): validate_icon_packs,
        vol.Optional("availability_template"): availability_templates,
        vol.Optional("availability_mode"): vol.In(("and", "or")),
        vol.Optional("debug_show_all"): bool,
        vol.Optional("animation"): validate_animation,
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


def load_scene(root: Path, name: str, reader=None) -> dict:
    """Load a bounded safe YAML document in an executor."""
    path = scene_path(root, name)
    return validate_scene(
        expand_templates((reader or SceneYamlReader(root)).read(path))
    )


def validate_scene(value):
    """Validate loaded or editor-patched data with identical schema/resource rules."""
    scene = SCENE(value)
    if type(scene["version"]) is not int:
        raise ValueError("Scene version must be integer 1")
    if scene["canvas"]["width"] * scene["canvas"]["height"] > MAX_PIXELS:
        raise ValueError("Canvas exceeds 16 megapixels")
    all_layers = [layer for layer, _ in walk_layers(scene["layers"])]
    if len(all_layers) > 128:
        raise ValueError("Scene exceeds 128 layers including group children")
    if any(is_dynamic(layer) for layer in all_layers) and "animation" not in scene:
        raise ValueError(
            "Animated tracks and picture sequences require scene animation settings"
        )
    if (
        sum(
            len(layer.get("frames", []))
            or int("source" in layer or "animated_source" in layer)
            for layer in all_layers
        )
        > 256
    ):
        raise ValueError("Scene exceeds 256 source image references")
    for layer in all_layers:
        if "frames" in layer:
            sequence_indices(layer, durations(scene["animation"]))
    keyframes = sum(
        len(track.get("keyframes", []))
        for layer in all_layers
        for tracks in (
            layer.get("animate", {}),
            *(
                spec.get("animate", {})
                for spec in layer.get("svg_elements", {}).values()
            ),
        )
        for track in tracks.values()
    )
    if keyframes > MAX_SCENE_KEYFRAMES:
        raise ValueError("Scene exceeds 2048 keyframe points")
    ids = [layer["id"] for layer in all_layers]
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
