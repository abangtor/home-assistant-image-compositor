"""Offline anti-aliased font and safe SVG-mask icon badges."""

import json
from functools import lru_cache
from pathlib import Path
from threading import Lock
from xml.etree import ElementTree as ET

from PIL import Image, ImageColor, ImageDraw, ImageFont

from .icon_packs import clean_icon_svg
from .scene import number
from .svg import render_svg, svg_size

ASSETS = Path(__file__).parent / "assets" / "mdi"
_FONT_LOCK = Lock()


@lru_cache(maxsize=1)
def codepoints():
    return json.loads((ASSETS / "codepoints.json").read_text())


@lru_cache(maxsize=16)
def icon_font(size):
    return ImageFont.truetype(str(ASSETS / "materialdesignicons.ttf"), size)


def rgba(value, opacity=1):
    if not isinstance(value, str):
        raise ValueError("Icon colors must be CSS color names or hex strings")
    r, g, b, a = ImageColor.getcolor(value, "RGBA")
    return r, g, b, round(a * number(opacity, 0, 1))


def render_icon(name, style, *, svg=None):
    """Render an icon and optional background, independently controlling alpha."""
    if svg is None and (not isinstance(name, str) or not name.startswith("mdi:")):
        raise ValueError("Icon must be an mdi: name, for example mdi:lightbulb")
    point = codepoints().get(name[4:]) if svg is None else None
    if svg is None and point is None:
        raise ValueError(f"Unknown bundled MDI 7.4.47 icon: {name}")
    size = round(number(style["size"], 1, 512))
    padding = round(number(style["padding"], 0, 256))
    side = size + 2 * padding
    scale = 4 if side <= 256 else 2
    box = side * scale
    border = round(number(style["border_width"], 0, side / 2) * scale)
    radius = round(min(number(style["border_radius"], 0, 512), side / 2) * scale)
    shape = style["shape"]
    if shape not in {"circle", "rectangle", "rounded_rectangle", "none"}:
        raise ValueError(
            "Icon shape must be circle, rectangle, rounded_rectangle or none"
        )
    background = rgba(style["background"], style["background_opacity"])
    color = rgba(style["color"], style["opacity"])
    outline = rgba(style["border_color"])
    rotation = number(style["rotation"]) % 360
    image = Image.new("RGBA", (box, box))

    def draw_shape(draw, **kwargs):
        bounds = (0, 0, box - 1, box - 1)
        if shape == "circle":
            draw.ellipse(bounds, **kwargs)
        elif shape == "rectangle":
            draw.rectangle(bounds, **kwargs)
        elif shape == "rounded_rectangle":
            draw.rounded_rectangle(bounds, radius=radius, **kwargs)

    if shape != "none":
        draw_shape(ImageDraw.Draw(image), fill=background)
        if border:
            border_image = Image.new("RGBA", image.size)
            draw_shape(ImageDraw.Draw(border_image), outline=outline, width=border)
            image.alpha_composite(border_image)
    glyph_size = size * scale
    mask = Image.new("L", (glyph_size, glyph_size))
    if svg is not None:
        # Validate before XML inspection and before calling the native rasterizer.
        svg = clean_icon_svg(svg)
        markup, _, _ = svg_size(svg, 1)
        root = ET.fromstring(markup)
        _, _, view_width, view_height = map(
            float, root.get("viewBox").replace(",", " ").split()
        )
        requested = max(1, round(glyph_size * min(1, view_width / view_height)))
        markup, width, height = svg_size(svg, requested)
        root = ET.fromstring(markup)
        root.set("color", "#ffffff")  # Resolve currentColor without browser CSS.
        raster = render_svg(ET.tostring(root, encoding="unicode"), width, height)
        raster.thumbnail((glyph_size, glyph_size), Image.Resampling.LANCZOS)
        mask.paste(
            raster.getchannel("A"),
            ((glyph_size - raster.width) // 2, (glyph_size - raster.height) // 2),
        )
    else:
        with _FONT_LOCK:
            font = icon_font(glyph_size)
            character = chr(point)
            left, top, right, bottom = font.getbbox(character)
            ImageDraw.Draw(mask).text(
                (
                    (glyph_size - right + left) / 2 - left,
                    (glyph_size - bottom + top) / 2 - top,
                ),
                character,
                font=font,
                fill=255,
            )
    if rotation:
        mask = mask.rotate(-rotation, resample=Image.Resampling.BICUBIC, expand=True)
        mask.thumbnail((glyph_size, glyph_size), Image.Resampling.LANCZOS)
    mask = mask.point(lambda value: round(value * color[3] / 255))
    glyph = Image.new("RGBA", mask.size, color[:3] + (0,))
    glyph.putalpha(mask)
    image.alpha_composite(glyph, ((box - glyph.width) // 2, (box - glyph.height) // 2))
    return image.resize((side, side), Image.Resampling.LANCZOS)
