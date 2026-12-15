"""Text, generic shapes, safe SVG and isolated recursive group regression tests."""

from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
import voluptuous as vol
import yaml
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.drawing import render_shape, render_text
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import (
    SHAPE_STYLE,
    TEXT_STYLE,
    load_scene,
)
from custom_components.image_compositor.svg import render_svg, svg_size


def make_scene(root, layers, **extra):
    path = root / "scene.yaml"
    path.write_text(
        yaml.safe_dump(
            {
                "version": 1,
                "canvas": {"width": 64, "height": 64},
                "layers": layers,
                **extra,
            }
        )
    )
    return load_scene(root, path.name)


def raster(root, scene):
    return Image.open(BytesIO(SceneRenderer(root, root).render(scene).content))


@pytest.mark.parametrize(
    "kind",
    [
        "rectangle",
        "rounded_rectangle",
        "circle",
        "ellipse",
        "line",
        "polyline",
        "polygon",
        "arc",
    ],
)
def test_shapes(kind, tmp_path):
    style = SHAPE_STYLE(
        {
            "width": 32,
            "height": 32,
            "fill": "#ff000080",
            "stroke": "#00ff00",
            "stroke_width": 2,
            **(
                {"points": [[2, 2], [28, 2], [16, 28]]}
                if kind in ("polyline", "polygon")
                else {}
            ),
        }
    )
    image = render_shape(kind, style)
    assert image.size == (32, 32)
    assert image.getchannel("A").getbbox()
    if kind in ("rectangle", "circle", "ellipse", "rounded_rectangle"):
        assert image.getpixel((16, 16)) == (255, 0, 0, 128)
    layer = {"id": "shape", "shape": kind, "shape_style": style}
    assert raster(tmp_path, make_scene(tmp_path, [layer])).getchannel("A").getbbox()


def test_shape_limits_and_zero_progress():
    assert not render_shape("rectangle", SHAPE_STYLE({"width": 0})).getbbox()
    for kind, values in (
        ("rectangle", {"width": 4097}),
        ("circle", {"width": 12, "height": 13}),
        ("polygon", {"points": [[1, 2], [3, 4]]}),
        ("polyline", {}),
        ("line", {"points": [[1], [2]]}),
    ):
        with pytest.raises(ValueError):
            render_shape(kind, SHAPE_STYLE(values))


def test_text_multiline_bounds_alpha_font_and_limits(tmp_path):
    style = TEXT_STYLE({"size": 20, "padding": 4, "color": "#ff000080"})
    first = render_text("Hello\nWorld", style, tmp_path, tmp_path)
    assert first.height > render_text("Hello", style, tmp_path, tmp_path).height
    assert first.getpixel((0, 0))[3] == 0
    for align in ("left", "center", "right"):
        assert render_text(
            "Office\n25%", {**style, "align": align}, tmp_path, tmp_path
        ).getbbox()
    assert 0 < first.getchannel("A").getextrema()[1] <= 128
    assert render_text("", style, tmp_path, tmp_path).width >= 1
    for text in ("X" * 4097, "\n" * 129, "M" * 4096):
        with pytest.raises(ValueError):
            render_text(text, style, tmp_path, tmp_path)
    (tmp_path / "escape.ttf").symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="inside"):
        render_text("Test", {**style, "font": "escape.ttf"}, tmp_path, tmp_path)
    # Use the actual embedded Pillow font to test custom font rendering/cache stats.
    from PIL import ImageFont

    (tmp_path / "local.ttf").write_bytes(
        ImageFont.load_default(size=20).path.getvalue()
    )
    scene = make_scene(
        tmp_path, [{"id": "text", "text": "Hello", "text_style": {"font": "local.ttf"}}]
    )
    renderer = SceneRenderer(tmp_path, tmp_path)
    frame = renderer.render(scene)
    assert renderer.render(scene) is frame
    assert Image.open(BytesIO(frame.content)).getbbox()
    assert render_text(
        "Test", {**style, "font": "local.ttf"}, tmp_path, tmp_path
    ).getbbox()


SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10">'
    b'<rect width="20" height="10" fill="#ff0000"/></svg>'
)


def test_svg_target_size_cache_invalidation_and_gradients(tmp_path):
    path = tmp_path / "icon.svg"
    path.write_bytes(SVG)
    scene = make_scene(
        tmp_path, [{"id": "svg", "source": "icon.svg", "layout": {"width": 40}}]
    )
    renderer = SceneRenderer(tmp_path, tmp_path)
    with patch(
        "custom_components.image_compositor.renderer.render_svg", wraps=render_svg
    ) as spy:
        frame = renderer.render(scene)
        assert spy.call_args.args[1:] == (40, 20)
        assert renderer.render(scene) is frame
        assert spy.call_count == 1
        path.write_bytes(SVG.replace(b"#ff0000", b"#00ff00"))
        assert renderer.render(scene).content != frame.content
    image = Image.open(BytesIO(frame.content))
    assert image.getpixel((32, 32)) == (255, 0, 0, 255)
    assert image.getpixel((0, 0))[3] == 0
    markup, w, h = svg_size(
        b"""<?xml version="1.0" encoding="UTF-8"?>
<!-- export comment --><svg xmlns="http://www.w3.org/2000/svg" width="20" height="10">
<defs><linearGradient id="g"><stop offset="0" stop-color="red"/>
<stop offset="1" stop-color="blue"/></linearGradient></defs>
<rect width="20" height="10" fill="url(#g)"/></svg>""",
        40,
    )
    gradient = render_svg(markup, w, h)
    assert gradient.size == (40, 20)
    assert gradient.getpixel((0, 5))[0] > gradient.getpixel((39, 5))[0]


@pytest.mark.parametrize(
    "markup",
    [
        b'<!DOCTYPE svg [<!ENTITY x SYSTEM "file:///etc/passwd">]>' + SVG,
        SVG.replace(b"<rect", b"<script"),
        SVG.replace(b"<rect", b"<foreignObject"),
        SVG.replace(b"<rect", b'<image href="file:///etc/passwd"'),
        SVG.replace(b"<rect", b'<use href="#foo"'),
        SVG.replace(b"<rect", b"<animate"),
        SVG.replace(b"<rect", b"<style"),
        SVG.replace(b'fill="#ff0000"', b'fill="url(https://example.org/image)"'),
        SVG.replace(b'fill="#ff0000"', b'style="fill:red"'),
        SVG.replace(b'fill="#ff0000"', b'onload="alert(1)"'),
        SVG.replace(b"20 10", b"nan 10"),
        SVG.replace(b"20 10", b"0 10"),
        b"<?unsafe data?>" + SVG,
        SVG.replace(b"<rect", b"<g>" * 33 + b"<rect").replace(
            b"</svg>", b"</g>" * 33 + b"</svg>"
        ),
        b" " * (2 * 1024 * 1024 + 1),
    ],
)
def test_svg_rejects_unsafe_and_unbounded_markup(markup):
    with patch("resvg_py.svg_to_bytes") as native:
        with pytest.raises(ValueError):
            svg_size(markup)
        native.assert_not_called()


def test_group_isolation_local_coordinates_clipping_and_z_order(tmp_path):
    children = [
        {
            "id": "red",
            "shape": "rectangle",
            "shape_style": {"width": 16, "height": 16, "fill": "red"},
        },
        {
            "id": "blue",
            "shape": "rectangle",
            "shape_style": {"width": 8, "height": 8, "fill": "blue"},
        },
    ]
    scene = make_scene(
        tmp_path,
        [
            {
                "id": "group",
                "opacity": 0.5,
                "group": {"width": 16, "height": 16, "layers": children},
                "layout": {"left": 0, "top": 0, "anchor": "top_left", "width": 32},
            }
        ],
    )
    image = raster(tmp_path, scene)
    # Opacity is applied once to the isolated group, not to each child.
    assert image.getpixel((16, 16)) == (0, 0, 255, 128)
    assert image.getpixel((1, 1)) == (255, 0, 0, 128)
    assert image.getpixel((33, 16))[3] == 0
    nested = {"id": "nested", "group": {"width": 16, "height": 16, "layers": children}}
    scene = make_scene(
        tmp_path,
        [{"id": "outer", "group": {"width": 32, "height": 32, "layers": [nested]}}],
    )
    assert raster(tmp_path, scene).getpixel((32, 32)) == (0, 0, 255, 255)


def test_group_child_animation_sequence_and_svg(tmp_path):
    (tmp_path / "icon.svg").write_bytes(SVG)
    for name, color in (("red.png", "red"), ("green.png", "green")):
        Image.new("RGBA", (4, 4), color).save(tmp_path / name)
    scene = make_scene(
        tmp_path,
        [
            {
                "id": "group",
                "group": {
                    "width": 32,
                    "height": 32,
                    "layers": [
                        {
                            "id": "moving",
                            "source": "icon.svg",
                            "layout": {"width": 8},
                            "animate": {"left": {"from": "0%", "to": "100%"}},
                        },
                        {
                            "id": "sequence",
                            "frames": ["red.png", "green.png"],
                            "layout": {"width": 4, "top": "80%"},
                        },
                    ],
                },
            }
        ],
        animation={"duration": 1, "fps": 2, "loop": False},
    )
    frame = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"image": (0, 0), "camera": (0, 0)}
    ).render(scene)
    image = Image.open(BytesIO(frame.content))
    assert image.n_frames == 2
    assert frame.sequence_layers == 1 and frame.sequence_frames == 2
    image.seek(0)
    first = image.convert("RGBA")
    image.seek(1)
    second = image.convert("RGBA")
    assert first.getpixel((17, 32))[0] == 255
    assert second.getpixel((17, 32))[3] == 0
    assert second.getpixel((46, 32))[0] == 255
    assert len(frame.camera_frames) == 2


def test_group_schema_budgets_ids_content_and_cycles(tmp_path):
    child = {"id": "text", "text": "Hi"}
    for layer in (
        {**child, "source": "file.png"},
        {"id": "bad", "shape": "rectangle", "text_style": {}},
        {"id": "group", "group": {"width": 32, "height": 32, "layers": [child, child]}},
        {"id": "group", "group": {"width": 32, "height": 32, "layers": [child] * 128}},
    ):
        with pytest.raises((ValueError, vol.Invalid)):
            make_scene(tmp_path, [layer])
    layer = deepcopy(child)
    for i in range(10):
        layer = {
            "id": f"group{i}",
            "group": {"width": 2, "height": 2, "layers": [layer]},
        }
    with pytest.raises(vol.Invalid, match="nesting"):
        make_scene(tmp_path, [layer])
    (tmp_path / "scene.yaml").write_text("""version: 1
canvas: {width: 32, height: 32}
layers:
  - &loop
    id: group
    group: {width: 32, height: 32, layers: [*loop]}
""")
    with pytest.raises(vol.Invalid, match="Circular"):
        load_scene(tmp_path, "scene.yaml")


async def test_nested_template_scope_conditions_watchers_and_recovery(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    make_scene(
        tmp_path,
        [
            {
                "id": "group",
                "variables": {"sensor": "sensor.progress"},
                "conditions": [
                    {
                        "condition": "state",
                        "entity_id": "input_boolean.show",
                        "state": "on",
                    }
                ],
                "group": {
                    "width": 64,
                    "height": 64,
                    "layers": [
                        {
                            "id": "label",
                            "text": "{{ states(sensor) }}%",
                            "text_style": {"size": 16},
                            "layout": {"top": 12},
                        },
                        {
                            "id": "bar",
                            "shape": "rectangle",
                            "shape_style": {
                                "width": "{{ states(sensor) | int(0) }}",
                                "height": 8,
                            },
                            "layout": {"anchor": "top_left", "left": 0, "top": 40},
                        },
                    ],
                },
            }
        ],
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Drawing",
        unique_id="scene.yaml",
        data={"name": "Drawing", "scene_file": "scene.yaml"},
        options={"debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.progress", "10")
    hass.states.async_set("input_boolean.show", "on")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    assert "sensor.progress" in c._dependencies.entities
    first = c.data.content
    hass.states.async_set("sensor.progress", "30")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data.content != first
    assert Image.open(BytesIO(c.data.content)).getpixel((25, 44))[3] == 255
    hass.states.async_set("input_boolean.show", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not Image.open(BytesIO(c.data.content)).getbbox()
    hass.states.async_set("input_boolean.show", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert Image.open(BytesIO(c.data.content)).getbbox()
    hass.states.async_set("sensor.progress", "0")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success
    assert Image.open(BytesIO(c.data.content)).getpixel((0, 44))[3] == 0
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_documented_grouped_demo(hass, tmp_path):
    """Ship an example that really compiles/renders through HA, not just YAML."""
    from pathlib import Path
    from shutil import copyfile

    hass.config.config_dir = str(tmp_path)
    examples = Path(__file__).parents[1] / "examples"
    for name in ("drawing-and-groups.yaml", "svg-blades.svg"):
        copyfile(examples / name, tmp_path / name)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Drawing demo",
        unique_id="drawing-and-groups.yaml",
        data={"name": "Drawing demo", "scene_file": "drawing-and-groups.yaml"},
        options={"debounce_ms": 0, "entity_types": ["image", "camera"]},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    assert len(c.data.camera_frames) == 24
    assert c.data.content_type_for("image") == "image/webp"
    assert "sensor.demo_progress" in c._dependencies.entities
    # Save a reproducible preview when explicitly requested by the developer.
    import os

    if dest := os.environ.get("COMPOSITOR_DEMO_PREVIEW"):
        Image.open(BytesIO(c.data.content)).save(dest, format="PNG")
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda x: x["group"]["layers"][0].update(text="{{ broken"),
        lambda x: x["group"]["layers"][0].update(text_style={"color": "{{ broken"}),
    ],
)
async def test_nested_templates_validated_at_setup(hass, tmp_path, mutate):
    from custom_components.image_compositor.coordinator import async_prepare_scene

    layer = {
        "id": "parent",
        "group": {"width": 32, "height": 32, "layers": [{"id": "child", "text": "Hi"}]},
    }
    mutate(layer)
    make_scene(tmp_path, [layer])
    hass.config.config_dir = str(tmp_path)
    from homeassistant.exceptions import TemplateError

    with pytest.raises(TemplateError):
        await async_prepare_scene(hass, "scene.yaml")
