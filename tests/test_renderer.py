"""Focused rendering math, caching and file confinement checks."""

from io import BytesIO

import pytest
from PIL import Image

from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import load_scene


@pytest.mark.parametrize(
    "mode,expected",
    [
        ("normal", (128, 0, 127, 255)),
        ("lighten", (128, 0, 255, 255)),
        ("screen", (128, 0, 255, 255)),
        ("multiply", (0, 0, 127, 255)),
        ("add", (128, 0, 255, 255)),
    ],
)
def test_blend_alpha_opacity_and_cache(tmp_path, mode, expected):
    Image.new("RGBA", (1, 1), (255, 0, 0, 128)).save(tmp_path / "red.png")
    path = tmp_path / "scene.yaml"
    path.write_text(f"""
version: 1
canvas: {{width: 1, height: 1, background: "#0000ffff"}}
layers:
  - id: red
    source: red.png
    blend_mode: {mode}
""")
    scene = load_scene(tmp_path, "scene.yaml")
    renderer = SceneRenderer(tmp_path, tmp_path)
    frame = renderer.render(scene)
    assert Image.open(BytesIO(frame.png)).getpixel((0, 0)) == expected
    assert renderer.render(scene) is frame
    scene["layers"][0]["opacity"] = 0
    zero = renderer.render(scene)
    assert Image.open(BytesIO(zero.png)).getpixel((0, 0)) == (0, 0, 255, 255)
    # On a transparent canvas, lighten must preserve source alpha and color.
    scene["canvas"]["background"] = "#00000000"
    scene["layers"][0]["opacity"] = 0.5
    alpha = renderer.render(scene)
    assert Image.open(BytesIO(alpha.png)).getpixel((0, 0)) == (255, 0, 0, 64)


def test_filters_layout_and_file_confinement(tmp_path):
    Image.new("RGBA", (1, 1), (255, 0, 0, 255)).save(tmp_path / "red.png")
    (tmp_path / "scene.yaml").write_text("""
version: 1
canvas: {width: 2, height: 1}
layers:
  - id: red
    source: red.png
    hue: 90
    saturation: 0
    layout: {left: 0, top: 0, width: 1, anchor: top_left}
""")
    scene = load_scene(tmp_path, "scene.yaml")
    renderer = SceneRenderer(tmp_path, tmp_path)
    image = Image.open(BytesIO(renderer.render(scene).png))
    r, g, b, a = image.getpixel((0, 0))
    assert r == g == b and a == 255
    assert image.getpixel((1, 0)) == (0, 0, 0, 0)
    # CSS hue rotation of red by 90 degrees is approximately (0, 91, 0).
    scene["layers"][0]["saturation"] = 1
    image = Image.open(BytesIO(renderer.render(scene).png))
    assert image.getpixel((0, 0)) == (0, 91, 0, 255)
    (tmp_path / "escape.png").symlink_to("/etc/passwd")
    scene["layers"][0]["source"] = "escape.png"
    with pytest.raises(ValueError, match="inside"):
        renderer.render(scene)
    scene["layers"][0]["source"] = "https://example.org/red.png"
    with pytest.raises(ValueError, match="local"):
        renderer.render(scene)
