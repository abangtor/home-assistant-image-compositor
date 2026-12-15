"""Strict local static SVG subset: no CSS, scripts, images or resource loading."""

import math
import re
from io import BytesIO
from xml.etree import ElementTree as ET

import resvg_py
from PIL import Image

ALLOWED_ELEMENTS = {
    "svg",
    "g",
    "path",
    "rect",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "defs",
    "linearGradient",
    "radialGradient",
    "stop",
    "clipPath",
    "title",
    "desc",
}
# Presentation attributes only: deliberately no style, href, filters, use or fonts.
ALLOWED_ATTRIBUTES = {
    "id",
    "version",
    "width",
    "height",
    "viewBox",
    "preserveAspectRatio",
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "d",
    "points",
    "fill",
    "fill-rule",
    "fill-opacity",
    "stroke",
    "stroke-width",
    "stroke-opacity",
    "stroke-linecap",
    "stroke-linejoin",
    "stroke-miterlimit",
    "stroke-dasharray",
    "stroke-dashoffset",
    "opacity",
    "transform",
    "clip-path",
    "clip-rule",
    "color",
    "gradientUnits",
    "gradientTransform",
    "spreadMethod",
    "offset",
    "stop-color",
    "stop-opacity",
    "fx",
    "fy",
    "fr",
    "clipPathUnits",
    "display",
    "visibility",
}
LOCAL_URL = re.compile(r"url\(#[A-Za-z_][\w.\-]*\)")


def svg_size(raw, requested_width=None):
    """Validate markup before calling the native rasterizer; return safe dimensions."""
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("SVG exceeds 2 MiB")
    try:
        text = raw.decode("utf-8")
        # XML comments and an initial declaration are inert; no DTD/entity/PI.
        text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        text = re.sub(r"^\s*<\?xml\s[^?]*\?>", "", text, count=1)
        if "<!" in text or "<?" in text:
            raise ValueError(
                "SVG DTD, entities and processing instructions are forbidden"
            )
        root = ET.fromstring(text)
    except (ET.ParseError, UnicodeError) as err:
        raise ValueError(f"Invalid SVG: {err}") from err
    if root.tag != "{http://www.w3.org/2000/svg}svg":
        raise ValueError("SVG requires an svg root with the standard SVG namespace")
    nodes = list(root.iter())
    if len(nodes) > 10000:
        raise ValueError("SVG exceeds 10000 elements")
    pending = [(root, 1)]
    while pending:
        node, depth = pending.pop()
        if depth > 32:
            raise ValueError("SVG exceeds 32 nesting levels")
        pending.extend((child, depth + 1) for child in node)
    for element in nodes:
        tag = element.tag.removeprefix("{http://www.w3.org/2000/svg}")
        if tag not in ALLOWED_ELEMENTS:
            raise ValueError(f"Unsupported or unsafe SVG element: {tag}")
        for key, value in element.attrib.items():
            if key not in ALLOWED_ATTRIBUTES:
                raise ValueError(f"Unsupported or unsafe SVG attribute: {key}")
            if "url" in value.lower() and not LOCAL_URL.fullmatch(value):
                raise ValueError("SVG resources must be local fragment references")
            if any(char in value for char in ("\\", "@", ":")):
                raise ValueError("SVG external resources and CSS are forbidden")
    viewbox = root.get("viewBox", "").replace(",", " ").split()
    try:
        if viewbox:
            values = [float(v) for v in viewbox]
            if len(values) != 4 or not all(math.isfinite(v) for v in values):
                raise ValueError("Invalid SVG viewBox")
            width, height = values[2:]
        else:
            width, height = (
                float(root.get(k, "0").removesuffix("px")) for k in ("width", "height")
            )
        if not (0 < width <= 16384 and 0 < height <= 16384):
            raise ValueError(
                "SVG needs positive dimensions/viewBox at most 16384 per axis"
            )
        out_width = round(requested_width if requested_width is not None else width)
        out_height = max(1, round(out_width * height / width))
    except (ValueError, OverflowError) as err:
        raise ValueError(f"Invalid SVG dimensions: {err}") from err
    if (
        not 1 <= out_width <= 4096
        or out_height > 4096
        or out_width * out_height > 16_000_000
    ):
        raise ValueError("SVG raster exceeds dimension/pixel limits")
    if not viewbox:
        root.set("viewBox", f"0 0 {width} {height}")
    root.set("width", str(out_width))
    root.set("height", str(out_height))
    return ET.tostring(root, encoding="unicode"), out_width, out_height


def render_svg(markup, width, height):
    png = resvg_py.svg_to_bytes(
        svg_string=markup, width=width, height=height, skip_system_fonts=True
    )
    with Image.open(BytesIO(png)) as image:
        return image.convert("RGBA")
