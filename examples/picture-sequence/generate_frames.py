"""Regenerate the four generic PNG example assets; not needed for HA playback."""

from pathlib import Path

from PIL import Image, ImageDraw

root = Path(__file__).with_name("frames")
root.mkdir(exist_ok=True)
colors = ("#00bcd4", "#66bb6a", "#ffca28", "#f06292")
for index, color in enumerate(colors):
    image = Image.new("RGBA", (640, 360))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle(
        (20, 20, 620, 340), radius=32, fill="#314153cc", outline="#ffffff60", width=3
    )
    x = 120 + index * 130
    draw.ellipse((x - 42, 138, x + 42, 222), fill=color, outline="white", width=4)
    draw.text((40, 45), f"PNG picture {index + 1} / 4", fill="white", font_size=28)
    image.resize((320, 180), Image.Resampling.LANCZOS).save(
        root / f"{index + 1:02d}.png"
    )
