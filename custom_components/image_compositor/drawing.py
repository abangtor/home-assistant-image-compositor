"""Bounded text and anti-aliased primitive rasterization in the render worker."""

from math import ceil

from PIL import Image, ImageColor, ImageDraw, ImageFont

from .numeric import number
from .scene import MAX_PIXELS, asset_path


def extent(value):
    return round(number(value, 0, 4096))


def render_text(text, style, root, directory, *, font_loader=None):
    """Draw explicit newlines with a bundled Pillow font or confined TTF/OTF."""
    text = str(text)
    if len(text) > 4096 or text.count("\n") > 128:
        raise ValueError("Text exceeds 4096 characters or 129 lines")
    size = round(number(style["size"], 1, 512))
    padding = round(number(style["padding"], 0, 256))
    spacing = round(number(style["spacing"], 0, 256))
    stroke = round(number(style["stroke_width"], 0, 32))
    path = None
    if "font" in style:
        path = asset_path(root, directory, style["font"])
        if (
            path.suffix.lower() not in {".ttf", ".otf"}
            or path.stat().st_size > 8 * 1024 * 1024
        ):
            raise ValueError("Text font must be a local TTF/OTF no larger than 8 MiB")
    if font_loader is not None:
        font = font_loader(path, size)
    elif path is not None:
        font = ImageFont.truetype(str(path), size)
    else:
        font = ImageFont.load_default(size=size)
    draw = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    box = draw.multiline_textbbox(
        (0, 0),
        text,
        font=font,
        spacing=spacing,
        align=style["align"],
        stroke_width=stroke,
    )
    width = max(1, ceil(box[2] - box[0] + 2 * padding))
    height = max(1, ceil(box[3] - box[1] + 2 * padding))
    if width > 4096 or height > 4096 or width * height > MAX_PIXELS:
        raise ValueError("Text exceeds dimension/pixel limits")
    image = Image.new("RGBA", (width, height), style["background"])
    ImageDraw.Draw(image).multiline_text(
        (padding - box[0], padding - box[1]),
        text,
        font=font,
        fill=style["color"],
        spacing=spacing,
        align=style["align"],
        stroke_width=stroke,
        stroke_fill=style["stroke_color"],
    )
    return image


def render_shape(kind, style):
    """Draw in a fixed local box; strokes stay inside it and geometry is clipped."""
    width, height = extent(style["width"]), extent(style["height"])
    if width == 0 or height == 0:
        return Image.new("RGBA", (max(1, width), max(1, height)))
    if width * height > MAX_PIXELS:
        raise ValueError("Shape exceeds 16 megapixels")
    scale = 4 if max(width, height) <= 512 else 1
    image = Image.new("RGBA", (width * scale, height * scale))
    draw = ImageDraw.Draw(image)
    stroke = round(number(style["stroke_width"], 0, min(width, height)) * scale)
    fill = ImageColor.getcolor(style["fill"], "RGBA")
    outline = ImageColor.getcolor(style["stroke"], "RGBA") if stroke else None
    bounds = (0, 0, width * scale - 1, height * scale - 1)
    kwargs = {"fill": fill, "outline": outline, "width": max(1, stroke)}
    points = style.get("points")
    if points is not None:
        if not 2 <= len(points) <= 1024 or any(len(p) != 2 for p in points):
            raise ValueError("Shape points need 2–1024 [x, y] pairs")
        points = [
            (number(p[0], 0, width) * scale, number(p[1], 0, height) * scale)
            for p in points
        ]
    if kind in {"rectangle", "rounded_rectangle"}:
        if kind == "rectangle":
            draw.rectangle(bounds, **kwargs)
        else:
            radius = number(style["radius"], 0, 4096) * scale
            draw.rounded_rectangle(bounds, radius=radius, **kwargs)
    elif kind in {"circle", "ellipse"}:
        if kind == "circle" and width != height:
            raise ValueError(
                "Circle width and height must match; use ellipse otherwise"
            )
        draw.ellipse(bounds, **kwargs)
    elif kind in {"line", "polyline", "polygon"}:
        if kind != "line" and points is None:
            raise ValueError(f"{kind} requires points")
        points = points or [(0, 0), (width * scale - 1, height * scale - 1)]
        if kind == "polygon":
            if len(points) < 3:
                raise ValueError("Polygon requires at least three points")
            draw.polygon(points, **kwargs)
        elif stroke:
            draw.line(points, fill=outline, width=stroke, joint="curve")
    elif kind == "arc" and stroke:
        inset = stroke / 2
        draw.arc(
            (inset, inset, bounds[2] - inset, bounds[3] - inset),
            start=number(style["start"]),
            end=number(style["end"]),
            fill=outline,
            width=stroke,
        )
    return image.resize((width, height), Image.Resampling.LANCZOS)
