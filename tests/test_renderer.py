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
    assert Image.open(BytesIO(frame.content)).getpixel((0, 0)) == expected
    assert renderer.render(scene) is frame
    scene["layers"][0]["opacity"] = 0
    zero = renderer.render(scene)
    assert Image.open(BytesIO(zero.content)).getpixel((0, 0)) == (0, 0, 255, 255)
    # On a transparent canvas, lighten must preserve source alpha and color.
    scene["canvas"]["background"] = "#00000000"
    scene["layers"][0]["opacity"] = 0.5
    alpha = renderer.render(scene)
    assert Image.open(BytesIO(alpha.content)).getpixel((0, 0)) == (255, 0, 0, 64)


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
    image = Image.open(BytesIO(renderer.render(scene).content))
    r, g, b, a = image.getpixel((0, 0))
    assert r == g == b and a == 255
    assert image.getpixel((1, 0)) == (0, 0, 0, 0)
    # CSS hue rotation of red by 90 degrees is approximately (0, 91, 0).
    scene["layers"][0]["saturation"] = 1
    image = Image.open(BytesIO(renderer.render(scene).content))
    assert image.getpixel((0, 0)) == (0, 91, 0, 255)
    (tmp_path / "escape.png").symlink_to("/etc/passwd")
    scene["layers"][0]["source"] = "escape.png"
    with pytest.raises(ValueError, match="inside"):
        renderer.render(scene)
    scene["layers"][0]["source"] = "https://example.org/red.png"
    with pytest.raises(ValueError, match="local"):
        renderer.render(scene)


@pytest.mark.parametrize("output", ["png", "jpeg", "webp"])
def test_output_encoding(tmp_path, output):
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 8, height: 8}\nlayers: []\n"
    )
    scene = load_scene(tmp_path, "scene.yaml")
    renderer = SceneRenderer(
        tmp_path,
        tmp_path,
        output_format=output,
        png_compression=0,
        quality=90,
        jpeg_background="#00ff00",
    )
    frame = renderer.render(scene)
    decoded = Image.open(BytesIO(frame.content))
    assert decoded.format == {"png": "PNG", "jpeg": "JPEG", "webp": "WEBP"}[output]
    assert frame.content_type == f"image/{output}"
    if output == "jpeg":
        pixel = decoded.getpixel((0, 0))
        assert pixel[1] >= 250 and pixel[0] <= 5 and pixel[2] <= 5
    else:
        assert decoded.getpixel((0, 0))[3] == 0
    if output == "png":
        compressed = SceneRenderer(tmp_path, tmp_path, png_compression=9).render(scene)
        assert len(compressed.content) < len(frame.content)
        assert Image.open(BytesIO(compressed.content)).tobytes() == decoded.tobytes()


@pytest.mark.parametrize("output_format", ["png", "jpeg", "webp"])
def test_output_resolutions_timing_and_encoding_cache(tmp_path, output_format):
    from unittest.mock import patch

    from custom_components.image_compositor.renderer import output_size

    scene = {
        "canvas": {"width": 80, "height": 40, "background": "#12345680"},
        "layers": [],
    }
    renderer = SceneRenderer(
        tmp_path,
        tmp_path,
        output_format=output_format,
        output_sizes={"image": (40, 0), "camera": (0, 10)},
    )
    frame = renderer.render(scene)
    assert frame.render_time > 0
    assert Image.open(BytesIO(frame.content_for("image"))).size == (40, 20)
    assert Image.open(BytesIO(frame.content_for("camera"))).size == (20, 10)
    assert renderer.render(scene) is frame
    assert renderer.render(scene).render_time == frame.render_time
    # Same resolutions reuse one encoding and one bytes object.
    renderer.output_sizes = {"image": (20, 10), "camera": (20, 10)}
    with patch.object(renderer, "_encode", wraps=renderer._encode) as encode:
        frame = renderer.render(scene, force=True)
        assert encode.call_count == 1
        assert frame.content_for("image") is frame.content_for("camera")
    for size in ((4096, 4096), (0, 4096), (-1, 2), (2.5, 3)):
        with pytest.raises(ValueError):
            output_size(size, (80, 40))
