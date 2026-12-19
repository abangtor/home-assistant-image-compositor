"""Typed SVG element controls, never CSS, scripts or arbitrary XML mutations."""

from copy import deepcopy
from xml.etree import ElementTree as ET

import voluptuous as vol
from PIL import ImageColor

from .animation import TRACK, sample_track
from .numeric import number
from .render_cache import fingerprint
from .svg import render_svg, svg_size
from .svg_path import morph_path, path_data
from .svg_pick import paint_pick

NUMERIC = {
    "rotation": (-1_000_000, 1_000_000),
    "translate_x": (-1_000_000, 1_000_000),
    "translate_y": (-1_000_000, 1_000_000),
    "scale_x": (0, 100),
    "scale_y": (0, 100),
    "opacity": (0, 1),
    "stroke_dashoffset": (-1_000_000, 1_000_000),
}
COLORS = {"fill", "stroke"}
PROPERTIES = (*NUMERIC, *sorted(COLORS), "path_data")
VALUE = vol.Any(str, int, float)
ELEMENT = vol.Schema(
    {
        **{vol.Optional(k): VALUE for k in NUMERIC},
        **{vol.Optional(k): str for k in COLORS},
        vol.Optional("path_data"): str,
        vol.Optional("origin", default=lambda: [0, 0]): vol.ExactSequence(
            [VALUE, VALUE]
        ),
        vol.Optional("animate", default=dict): {vol.In(PROPERTIES): TRACK},
    }
)
SVG_ELEMENTS = vol.All(
    {vol.Match(r"^[A-Za-z_][\w.\-]{0,127}$"): ELEMENT}, vol.Length(min=1, max=32)
)
TARGETS = {"g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
NS = "{http://www.w3.org/2000/svg}"


def value(prop, item, animated=False):
    if prop == "path_data":
        return path_data(item)
    if prop in NUMERIC:
        return number(item, *NUMERIC[prop])
    if item == "none" and not animated:
        return "none"
    if not isinstance(item, str):
        raise ValueError("SVG colors must be color strings")
    return ImageColor.getcolor(item, "RGBA")


def sample(spec, progress):
    result = {k: value(k, v) for k, v in spec.items() if k in PROPERTIES}
    for prop, track in spec.get("animate", {}).items():
        result[prop] = (
            morph_path(track, progress)
            if prop == "path_data"
            else sample_track(track, progress, lambda v: value(prop, v, True))
        )
    origin = tuple(number(v, -1_000_000, 1_000_000) for v in spec["origin"])
    return result, origin


def render_elements(
    raw, specs, progress_values, requested_width, remaining_pixels, *, pick_palette=None
):
    """Rasterize bounded poses, preserving original transforms inside wrappers."""
    markup, width, height = svg_size(raw, requested_width)
    if width * height * len(progress_values) > min(64_000_000, remaining_pixels):
        raise ValueError("SVG element samples exceed 64 MP or scene source budget")
    base = ET.fromstring(markup)
    # Validate target identity/type even when opacity/scale hides every pixel.
    for target in specs:
        matches = [n for n in base.iter() if n.get("id") == target]
        if len(matches) != 1:
            raise ValueError(f"SVG target '{target}' must match exactly one element")
        if (
            "path_data" in specs[target]
            or "path_data" in specs[target].get("animate", {})
        ) and matches[0].tag != NS + "path":
            raise ValueError("SVG path_data requires a path target")
        if matches[0].tag.removeprefix(NS) not in TARGETS:
            raise ValueError(f"SVG target '{target}' is not a supported drawable/group")
    frames, poses = [], {}
    for progress in progress_values:
        root = deepcopy(base)
        parents = {child: parent for parent in root.iter() for child in parent}
        nodes = {n.get("id"): n for n in root.iter() if n.get("id") in specs}
        for target, spec in specs.items():
            props, (ox, oy) = sample(spec, progress)
            node = nodes[target]
            for prop in ("fill", "stroke", "opacity", "stroke_dashoffset", "path_data"):
                if prop not in props:
                    continue
                v = props[prop]
                if prop in COLORS and v != "none":
                    v = "#" + "".join(f"{c:02x}" for c in v)
                node.set("d" if prop == "path_data" else prop.replace("_", "-"), str(v))
            if any(
                k in props
                for k in (
                    "rotation",
                    "translate_x",
                    "translate_y",
                    "scale_x",
                    "scale_y",
                )
            ):
                wrapper = ET.Element(
                    NS + "g",
                    {
                        "transform": (
                            f"translate({props.get('translate_x', 0)} "
                            f"{props.get('translate_y', 0)}) "
                            f"translate({ox} {oy}) rotate({props.get('rotation', 0)}) "
                            f"scale({props.get('scale_x', 1)} "
                            f"{props.get('scale_y', 1)}) "
                            f"translate({-ox} {-oy})"
                        )
                    },
                )
                parent = parents[node]
                index = list(parent).index(node)
                parent.remove(node)
                wrapper.append(node)
                parent.insert(index, wrapper)
        if pick_palette is not None:
            paint_pick(root, pick_palette)
        # Revalidate wrapper depth, element/byte limits and the full safe subset.
        safe, w, h = svg_size(ET.tostring(root), width)
        key = fingerprint(safe)
        if key not in poses:
            poses[key] = render_svg(safe, w, h)
        frames.append(poses[key])
    return tuple(frames)
