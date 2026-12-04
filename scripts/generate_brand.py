"""Generate the geometric layer/floorplan icon from native drawing primitives.

Run with Pillow installed. Outputs light/dark PNGs at 256 and 512 pixels,
including the integration-local brand folder served by HA 2026.3+.
"""

from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]


def icon(size, dark=False):
    scale = size * 4 / 256
    image = Image.new("RGBA", (size * 4, size * 4))
    draw = ImageDraw.Draw(image)

    def polygon(points, fill):
        draw.polygon(
            [(round(x * scale), round(y * scale)) for x, y in points], fill=fill
        )

    def line(points, fill, width):
        draw.line(
            [(round(x * scale), round(y * scale)) for x, y in points],
            fill=fill,
            width=round(width * scale),
            joint="curve",
        )

    polygon([(8, 172), (128, 116), (248, 172), (128, 248)], "#3574AC")
    polygon([(8, 133), (128, 77), (248, 133), (128, 209)], "#24A6BE")
    polygon(
        [(8, 94), (128, 8), (248, 94), (128, 170)], "#23628A" if dark else "#123F65"
    )
    # A tiny isometric floorplan rather than an unrelated generic app glyph.
    line([(49, 94), (128, 40), (207, 94), (128, 143), (49, 94)], "#FFFFFF", 6)
    line([(95, 63), (173, 116)], "#FFFFFF", 5)
    line([(128, 91), (169, 65)], "#FFFFFF", 5)
    # Highlight the room being overlaid.
    polygon([(128, 92), (169, 65), (199, 94), (173, 110)], "#FFC35A")
    return image.resize((size, size), Image.Resampling.LANCZOS)


if __name__ == "__main__":
    for directory in (
        ROOT / "brand",
        ROOT / "custom_components/image_compositor/brand",
    ):
        directory.mkdir(parents=True, exist_ok=True)
        for dark in (False, True):
            for size, suffix in ((256, ""), (512, "@2x")):
                name = ("dark_" if dark else "") + "icon" + suffix + ".png"
                icon(size, dark).save(directory / name, optimize=True)
