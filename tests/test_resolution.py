"""Opt-in working grids preserve scene coordinates, limits and output contracts."""

from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.resolution import project_scene
from custom_components.image_compositor.scene import SCENE
from custom_components.image_compositor.svg import render_svg


def scene(layers=(), width=200, height=100, **extra):
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": width, "height": height},
            "layers": list(layers),
            **extra,
        }
    )


def rectangle(id="box", **extra):
    return {
        "id": id,
        "shape": "rectangle",
        "shape_style": {"width": 40, "height": 20, "fill": "red"},
        **extra,
    }


def rgba(frame, domain="image"):
    return Image.open(BytesIO(frame.content_for(domain))).convert("RGBA")


@pytest.mark.parametrize(
    "sizes,enabled,working,reason",
    [
        ({"image": (50, 25)}, False, (200, 100), "disabled"),
        (
            {"image": (50, 25), "camera": (100, 50)},
            True,
            (100, 50),
            "output_resolution",
        ),
        (
            {"image": (50, 40), "camera": (100, 20)},
            True,
            (100, 50),
            "output_resolution",
        ),
        (
            {"image": (50, 25), "camera": (200, 100)},
            True,
            (200, 100),
            "native_output_required",
        ),
        ({"camera": (300, 150)}, True, (200, 100), "upscale_required"),
        ({"image": (100, 100)}, True, (200, 100), "native_output_required"),
    ],
)
def test_projection_selection_and_no_mutation(sizes, enabled, working, reason):
    original = scene([rectangle()])
    before = deepcopy(original)
    projected, projection = project_scene(original, sizes, enabled)
    assert original == before
    assert (projected["canvas"]["width"], projected["canvas"]["height"]) == working
    assert projection.reason == reason
    assert projection.metrics["render_resolution_optimized"] == (working != (200, 100))
    assert (projected is original) == (working == (200, 100))


def test_default_off_zero_axes_stretch_and_fallback(tmp_path):
    s = scene([rectangle()])
    for requested, expected in [
        ((0, 0), (200, 100)),
        ((50, 0), (50, 25)),
        ((0, 25), (50, 25)),
        ((50, 40), (50, 40)),
    ]:
        r = SceneRenderer(tmp_path, tmp_path, output_sizes={"image": requested})
        default = r.render(s)
        explicit_off = SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": requested},
            render_at_output_resolution=False,
        ).render(s)
        assert default.content == explicit_off.content
        assert default.render_metrics["render_resolution_reason"] == "disabled"
        r.render_at_output_resolution = True
        direct = r.render(s)
        assert direct.output_sizes == {"image": expected}
        assert rgba(direct).size == expected
        assert direct.render_metrics["scene_width"] == 200
        assert r.render(s) is direct
    # Any enabled native output prevents optimization, preserving exact bytes.
    sizes = {"image": (50, 25), "camera": (0, 0)}
    a = SceneRenderer(tmp_path, tmp_path, output_sizes=sizes).render(s)
    b = SceneRenderer(
        tmp_path, tmp_path, output_sizes=sizes, render_at_output_resolution=True
    ).render(s)
    assert a.outputs == b.outputs
    assert b.render_metrics["render_resolution_reason"] == "native_output_required"


def test_positions_anchors_nested_groups_and_output_variants(tmp_path):
    s = scene(
        [
            rectangle("pixels", layout={"left": 20, "top": 10, "anchor": "top_left"}),
            {
                "id": "outer",
                "group": {
                    "width": 80,
                    "height": 40,
                    "layers": [
                        {
                            "id": "inner",
                            "group": {
                                "width": 40,
                                "height": 20,
                                "layers": [
                                    rectangle(
                                        "child", layout={"left": "50%", "top": "50%"}
                                    )
                                ],
                            },
                            "layout": {"left": "50%", "top": "50%"},
                        }
                    ],
                },
                "layout": {"left": "75%", "top": "50%"},
            },
        ]
    )
    before = deepcopy(s)
    frame = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (100, 50), "camera": (50, 25)},
        render_at_output_resolution=True,
    ).render(s)
    image = rgba(frame)
    assert image.getpixel((10, 5)) == image.getpixel((29, 14)) == (255, 0, 0, 255)
    assert image.getpixel((30, 15))[3] == 0
    assert image.getpixel((75, 25)) == (255, 0, 0, 255)
    assert image.getpixel((64, 25))[3] == 0
    assert rgba(frame, "camera").size == (50, 25)
    assert s == before
    assert frame.render_metrics["render_width"] == 100


def test_projected_styles_and_rounding(tmp_path):
    s = scene(
        [
            {
                "id": "icon",
                "icon": "mdi:fan",
                "icon_style": {
                    "size": 40,
                    "padding": 8,
                    "border_width": 4,
                    "border_radius": 10,
                },
            },
            {
                "id": "text",
                "text": "Hello\nWorld",
                "text_style": {
                    "size": 32,
                    "padding": 4,
                    "spacing": 8,
                    "stroke_width": 2,
                },
            },
            {
                "id": "circle",
                "shape": "circle",
                "shape_style": {"width": 30, "height": 30, "stroke_width": 4},
            },
            {
                "id": "polygon",
                "shape": "polygon",
                "shape_style": {
                    "width": 33,
                    "height": 27,
                    "points": [[0, 0], [33, 0], [33, 27]],
                    "stroke_width": 3,
                },
            },
            {
                "id": "rounded",
                "shape": "rounded_rectangle",
                "shape_style": {"radius": 8},
            },
        ]
    )
    projected, _ = project_scene(s, {"image": (100, 49)}, True)
    icon, text, circle, polygon, rounded = projected["layers"]
    assert icon["icon_style"]["size"] == 20
    assert icon["icon_style"]["padding"] == 4
    assert text["text_style"]["spacing"] == 4
    assert text["text_style"]["stroke_width"] == 1
    assert circle["shape_style"]["width"] == circle["shape_style"]["height"] == 15
    assert polygon["shape_style"]["points"][-1] == [16, 14]
    assert rounded["shape_style"]["radius"] == 4
    assert rgba(
        SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": (100, 49)},
            render_at_output_resolution=True,
        ).render(s)
    ).getbbox()


@pytest.mark.parametrize(
    "layer",
    [
        {"id": "bad", "icon": "mdi:fan", "icon_style": {"size": 513}},
        {"id": "bad", "text": "X", "text_style": {"size": 513}},
        rectangle(layout={"width": 4097}),
        {"id": "bad", "shape": "circle", "shape_style": {"width": 20, "height": 21}},
        {"id": "bad", "shape": "line", "shape_style": {"points": [[0, 0], [101, 100]]}},
        rectangle(animate={"width": {"from": 20, "to": 4096.1}}),
    ],
)
def test_projection_does_not_hide_invalid_scene_space_values(tmp_path, layer):
    s = scene([layer], animation={"duration": 1, "fps": 2})
    with pytest.raises(ValueError):
        SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": (50, 25)},
            render_at_output_resolution=True,
        ).render(s)


def test_raster_auto_sequence_and_svg_target(tmp_path):
    Image.new("RGBA", (40, 20), "red").save(tmp_path / "a.png")
    Image.new("RGBA", (40, 20), "blue").save(tmp_path / "b.png")
    (tmp_path / "a.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20">'
        '<rect width="40" height="20" fill="green"/></svg>'
    )
    for content in ({"source": "a.png"}, {"frames": ["a.png", "b.png"]}):
        s = scene(
            [{"id": "auto", **content, "layout": {"width": "auto"}}],
            animation={"duration": 1, "fps": 2},
        )
        before = deepcopy(s)
        frame = SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": (100, 50)},
            render_at_output_resolution=True,
        ).render(s)
        assert rgba(frame).getchannel("A").getbbox() == (40, 20, 60, 30)
        assert s == before
        if "frames" in content:
            clip = Image.open(BytesIO(frame.content))
            assert clip.n_frames == 2
            clip.seek(1)
            assert clip.convert("RGBA").getpixel((50, 25)) == (0, 0, 255, 255)
    s = scene([{"id": "svg", "source": "a.svg", "layout": {"width": 80}}])
    with patch(
        "custom_components.image_compositor.renderer.render_svg", wraps=render_svg
    ) as spy:
        frame = SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": (100, 50)},
            render_at_output_resolution=True,
        ).render(s)
        assert spy.call_args.args[1:] == (40, 20)
        assert rgba(frame).getchannel("A").getbbox() == (30, 15, 70, 35)


def test_animation_track_coordinates_and_working_pixel_budget(tmp_path):
    s = scene(
        [
            {
                "id": "g",
                "group": {
                    "width": 200,
                    "height": 100,
                    "layers": [
                        rectangle(
                            animate={
                                "left": {"from": 20, "to": "90%"},
                                "top": {"from": "20%", "to": 80},
                                "width": {"from": 20, "to": "30%"},
                            }
                        )
                    ],
                },
            }
        ],
        animation={"duration": 1, "fps": 2},
    )
    projected, _ = project_scene(s, {"image": (100, 50)}, True)
    track = projected["layers"][0]["group"]["layers"][0]["animate"]
    assert track["left"]["from"] == 10 and track["left"]["to"] == 90
    assert track["top"]["from"] == 10 and track["top"]["to"] == 40
    assert track["width"]["from"] == 10 and track["width"]["to"] == 30
    r = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (100, 50), "camera": (100, 50)},
        render_at_output_resolution=True,
    )
    frame = r.render(s)
    assert frame.frame_durations_ms == (500, 500)
    assert len(frame.camera_frames) == 2
    assert frame.content_type_for("image") == "image/webp"
    assert Image.open(BytesIO(frame.camera_frames[0])).size == (100, 50)
    assert rgba(frame).getchannel("A").getbbox() == (5, 8, 15, 13)
    # Native composition would exceed 64 MP; reduced-grid composition does not.
    big = scene(
        [rectangle(animate={"opacity": {"from": 0, "to": 1}})],
        width=2000,
        height=1000,
        animation={"duration": 2, "fps": 24},
    )
    with pytest.raises(ValueError, match="64 megapixels"):
        SceneRenderer(tmp_path, tmp_path, output_sizes={"image": (100, 50)}).render(big)
    small = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (100, 50)},
        render_at_output_resolution=True,
    ).render(big)
    assert len(small.frame_durations_ms) == 48
    assert small.render_metrics["render_width"] == 100
    # Large outputs still hit their own output-frame budget.
    with pytest.raises(ValueError, match="64 megapixels"):
        SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": (2000, 1000)},
            render_at_output_resolution=True,
        ).render(big)


def test_cache_and_dirty_updates_use_working_geometry(tmp_path):
    s = scene([rectangle(layout={"left": 20, "top": 20})])
    r = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (100, 50)},
        render_at_output_resolution=True,
    )
    first = r.render(s)
    s["layers"][0]["layout"]["left"] = 160
    moved = r.render(s)
    cold = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes=r.output_sizes,
        render_at_output_resolution=True,
        dirty_rendering=False,
    ).render(s)
    assert moved.content == cold.content != first.content
    assert rgba(moved).getpixel((10, 10))[3] == 0
    assert rgba(moved).getpixel((80, 10)) == (255, 0, 0, 255)
    r.output_sizes = {"image": (50, 25)}
    resized = r.render(s)
    assert resized.output_sizes == {"image": (50, 25)}
    assert resized.render_metrics["render_width"] == 50
    assert r.render(s) is resized
    assert r.render(s, force=True).content == resized.content


async def test_real_options_flow_applies_projection_and_preserves_selection(
    hass, tmp_path
):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 200, height: 100}\nlayers: []\n"
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Floorplan",
        unique_id="scene.yaml",
        data={"name": "Floorplan", "scene_file": "scene.yaml"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.runtime_data.renderer.render_at_output_resolution is False
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["data_schema"]({})["render_at_output_resolution"] is False
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "render_at_output_resolution": True,
            "entity_types": ["camera"],
            "camera_width": 100,
            "camera_height": 0,
        },
    )
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.options["render_at_output_resolution"] is True
    frame = entry.runtime_data.data
    assert frame.output_sizes == {
        "camera": (100, 50)
    }  # Disabled image's 0/0 is ignored.
    assert frame.render_metrics["render_resolution_optimized"]
    assert (
        hass.states.get("camera.floorplan").attributes["render_metrics"]["render_width"]
        == 100
    )
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["data_schema"]({})["render_at_output_resolution"] is True
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"debounce_ms": 500}
    )
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert entry.runtime_data.renderer.render_at_output_resolution


def test_svg_auto_sequence_and_animated_auto_raster_width(tmp_path):
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 20">'
        '<rect width="40" height="20" fill="red"/></svg>'
    )
    (tmp_path / "a.svg").write_text(svg)
    (tmp_path / "b.svg").write_text(svg.replace("red", "blue"))
    Image.new("RGBA", (40, 20), "red").save(tmp_path / "a.png")
    for layer in [
        {"id": "svg", "frames": ["a.svg", "b.svg"], "layout": {"width": "auto"}},
        {
            "id": "raster",
            "source": "a.png",
            "layout": {"width": "auto"},
            "animate": {"width": {"from": 40, "to": 80}},
        },
    ]:
        s = scene([layer], animation={"duration": 1, "fps": 2})
        before = deepcopy(s)
        r = SceneRenderer(
            tmp_path,
            tmp_path,
            output_sizes={"image": (100, 50)},
            render_at_output_resolution=True,
        )
        f = r.render(s)
        assert rgba(f).getchannel("A").getbbox() == (40, 20, 60, 30)
        assert s == before and r.render(s) is f
        assert r.render(s, force=True).content == f.content


def test_source_and_canvas_limits_remain_enforced(tmp_path):
    Image.new("RGBA", (4097, 1), "red").save(tmp_path / "large.png")
    r = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (10, 5)},
        render_at_output_resolution=True,
    )
    with pytest.raises(ValueError, match="4096"):
        r.render(
            scene([{"id": "auto", "source": "large.png", "layout": {"width": "auto"}}])
        )
    with pytest.raises(ValueError, match="16 megapixels"):
        r.render(scene(width=4096, height=4096))
    Image.new("RGBA", (20, 10), "red").save(tmp_path / "a.png")
    s = scene([{"id": "a", "source": "a.png"}])
    good = r.render(s)
    (tmp_path / "a.png").unlink()
    with pytest.raises(ValueError, match="No such file"):
        r.render(s)
    assert r._frame is good
    (tmp_path / "a.png").symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="inside"):
        r.render(s)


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
def test_all_primitives_on_rounded_nonuniform_grid(tmp_path, kind):
    s = scene(
        [
            {
                "id": "shape",
                "shape": kind,
                "shape_style": {
                    "width": 27,
                    "height": 27,
                    "stroke_width": 2,
                    "stroke": "blue",
                    "points": [[0, 0], [27, 0], [27, 27]],
                },
            }
        ],
        width=201,
        height=101,
    )
    f = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (53, 27)},
        render_at_output_resolution=True,
    ).render(s)
    assert rgba(f).size == (53, 27)
    assert rgba(f).getbbox()


def test_opaque_sequence_on_transparent_canvas_keeps_border_without_projection(
    tmp_path,
):
    for name, color in (("a", "red"), ("b", "blue")):
        Image.new("RGBA", (40, 20), color).save(tmp_path / f"{name}.png")
    s = scene(
        [{"id": "sequence", "frames": ["a.png", "b.png"], "layout": {"width": "auto"}}],
        animation={"duration": 1, "fps": 2},
    )
    clip = Image.open(BytesIO(SceneRenderer(tmp_path, tmp_path).render(s).content))
    for index, color in enumerate(((255, 0, 0, 255), (0, 0, 255, 255))):
        clip.seek(index)
        image = clip.convert("RGBA")
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((100, 50)) == color
