"""Measured child geometry follows actual group raster sizing and clipping."""

from copy import deepcopy
from io import BytesIO

import pytest
from PIL import Image

from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import validate_scene


def scene(group=None):
    return validate_scene(
        {
            "version": 1,
            "canvas": {"width": 200, "height": 120},
            "layers": [
                {
                    "id": "parent",
                    "group": group
                    or {
                        "width": 40,
                        "height": 20,
                        "layers": [
                            {
                                "id": "unrelated-id",
                                "shape": "rectangle",
                                "shape_style": {
                                    "width": 10,
                                    "height": 4,
                                    "fill": "red",
                                },
                            }
                        ],
                    },
                    "layout": {
                        "left": 10,
                        "top": 10,
                        "width": 80,
                        "anchor": "top_left",
                    },
                }
            ],
        }
    )


def test_scaled_child_uses_raster_plan_not_namespace_or_source_dimensions(tmp_path):
    frame = SceneRenderer(tmp_path, tmp_path).render(scene())
    child = frame.layer_geometry["unrelated-id"]
    assert child == {
        "left": 40,
        "top": 26,
        "width": 20,
        "height": 8,
        "rotation": 0,
        "native": True,
        "parent_left": 10,
        "parent_top": 10,
        "scale_x": 2,
        "scale_y": 2,
        "anchor_left": 20,
        "anchor_top": 10,
    }
    # Resizing uses Lanczos; measure the solid center, not antialiased edge pixels.
    image = Image.open(BytesIO(frame.content))
    assert image.getpixel((50, 30))[:3] == (255, 0, 0)
    assert image.getpixel((50, 30))[3] > 230


def test_nested_parent_scale_products_and_offsets(tmp_path):
    data = scene(
        {
            "width": 40,
            "height": 20,
            "layers": [
                {
                    "id": "inner",
                    "layout": {"left": 10, "top": 4, "width": 10, "anchor": "top_left"},
                    "group": {
                        "width": 20,
                        "height": 10,
                        "layers": [
                            {
                                "id": "deep",
                                "shape": "rectangle",
                                "shape_style": {"width": 4, "height": 2},
                            }
                        ],
                    },
                }
            ],
        }
    )
    records = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    assert records["inner"]["left"] == 30 and records["inner"]["top"] == 18
    assert records["deep"]["scale_x"] == 1 and records["deep"]["scale_y"] == 1
    assert records["deep"]["left"] == 38 and records["deep"]["top"] == 22
    assert records["deep"]["width"] == 4 and records["deep"]["height"] == 2


def test_group_height_rounding_keeps_independent_scale_axes(tmp_path):
    data = scene(
        {
            "width": 3,
            "height": 2,
            "layers": [
                {
                    "id": "dot",
                    "shape": "rectangle",
                    "shape_style": {"width": 1, "height": 1},
                    "layout": {"left": 1, "top": 1, "anchor": "top_left"},
                }
            ],
        }
    )
    data["layers"][0]["layout"]["width"] = 5
    geometry = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry["dot"]
    assert geometry["scale_x"] == pytest.approx(5 / 3)
    assert geometry["scale_y"] == 1.5
    assert geometry["left"] == pytest.approx(10 + 5 / 3)
    assert geometry["top"] == 11.5


@pytest.mark.parametrize("change", ["child_clipped", "group_clipped", "off_canvas"])
def test_nested_measurements_distinguish_partial_and_hidden(tmp_path, change):
    data = scene()
    group = data["layers"][0]
    if change == "child_clipped":
        group["group"]["layers"][0]["layout"]["left"] = 0
    elif change == "group_clipped":
        group["layout"]["left"] = -1
    else:
        group["layout"]["left"] = 500
    geometry = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    assert "parent" in geometry
    if change == "group_clipped":
        assert "unrelated-id" in geometry
    elif change == "child_clipped":
        assert geometry["unrelated-id"]["clipped"]
        assert set(geometry["unrelated-id"]["visible_polygon"]) == {
            (10, 26),
            (20, 26),
            (20, 34),
            (10, 34),
        }
    else:
        assert "unrelated-id" not in geometry


def test_child_own_rotation_does_not_disable_its_raster_box(tmp_path):
    data = scene()
    data["layers"][0]["group"]["layers"][0]["rotation"] = 45
    geometry = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    assert geometry["unrelated-id"]["rotation"] == 45


@pytest.mark.parametrize("dirty", [False, True])
def test_cached_group_and_dirty_reuse_retain_child_measurements(tmp_path, dirty):
    data = scene()
    data["layers"].append(
        validate_scene(
            {
                "version": 1,
                "canvas": data["canvas"],
                "layers": [{"id": "other", "text": "A"}],
            }
        )["layers"][0]
    )
    renderer = SceneRenderer(tmp_path, tmp_path, dirty_rendering=dirty)
    before = renderer.render(data)
    data = deepcopy(data)
    data["layers"][-1]["text"] = "B"
    after = renderer.render(data)
    if not dirty:
        assert after.render_metrics["cache_hits"]["group"] > 0
    else:
        assert after.render_metrics["dirty_frames"] > 0
    assert before.layer_geometry["unrelated-id"] == after.layer_geometry["unrelated-id"]
    assert renderer.render(data).layer_geometry == after.layer_geometry


def test_reduced_grid_only_exposes_scene_scaled_root_measurements(tmp_path):
    frame = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (100, 60)},
        render_at_output_resolution=True,
    ).render(scene())
    assert set(frame.layer_geometry) == {"parent"}
    assert not frame.layer_geometry["parent"]["native"]


def test_frame_zero_child_measurements_are_not_last_animation_pose(tmp_path):
    data = scene()
    data["animation"] = {"duration": 1, "fps": 2, "loop": False}
    data["layers"][0]["animate"] = {"left": {"from": 10, "to": 20}}
    frame = SceneRenderer(tmp_path, tmp_path).render(validate_scene(data))
    assert frame.layer_geometry["unrelated-id"]["parent_left"] == 10


@pytest.mark.parametrize("raw", ["1_0", "٢٥%"])
def test_local_anchors_use_renderer_numeric_syntax_without_js_reparsing(tmp_path, raw):
    data = scene()
    data["layers"][0]["group"]["layers"][0]["layout"]["left"] = raw
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    assert frame.layer_geometry["unrelated-id"]["anchor_left"] == 10


@pytest.mark.parametrize("angle", [90, 180, 270, -90, 450])
def test_quarter_turn_geometry_matches_visible_pixels(tmp_path, angle):
    from math import cos, radians, sin

    data = scene()
    data["layers"][0]["rotation"] = angle
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    child = frame.layer_geometry["unrelated-id"]
    assert child["parent_rotation"] == angle % 360
    assert child["scale_x"] == child["scale_y"] == 2
    image = Image.open(BytesIO(frame.content))
    r = radians(angle)
    x = child["left"] + cos(r) * 10 - sin(r) * 4
    y = child["top"] + sin(r) * 10 + cos(r) * 4
    pixel = image.getpixel((int(x), int(y)))
    assert pixel[:3] == (255, 0, 0) and pixel[3] > 230


def test_rotated_group_offers_partial_recovery_but_excludes_fully_hidden(tmp_path):
    data = scene()
    parent = data["layers"][0]
    parent["rotation"] = 90
    child = parent["group"]["layers"][0]
    child["layout"]["top"] = -1
    assert (
        SceneRenderer(tmp_path, tmp_path)
        .render(data)
        .layer_geometry["unrelated-id"]["clipped"]
    )
    child["layout"]["top"] = "50%"
    child["layout"]["left"] = 3
    assert (
        "unrelated-id"
        not in SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    )


def test_composed_quarter_turns_with_different_scales(tmp_path):
    data = scene(
        {
            "width": 40,
            "height": 20,
            "layers": [
                {
                    "id": "inner",
                    "rotation": 270,
                    "layout": {"left": 20, "top": 10, "width": 10},
                    "group": {
                        "width": 20,
                        "height": 10,
                        "layers": [
                            {
                                "id": "deep",
                                "shape": "rectangle",
                                "shape_style": {"width": 2, "height": 2},
                            }
                        ],
                    },
                }
            ],
        }
    )
    data["layers"][0]["rotation"] = 90
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    child = frame.layer_geometry["deep"]
    assert child.get("parent_rotation", 0) == 0
    assert child["scale_x"] == child["scale_y"] == 1
    image = Image.open(BytesIO(frame.content))
    # Two resampling passes soften this tiny 2x2 glyph; its measured center
    # must still land on the visible raster rather than a transparent corner.
    assert image.getpixel((int(child["left"] + 1), int(child["top"] + 1)))[3] > 100


@pytest.mark.parametrize("angle", [30, 45, 135, -30, 405])
def test_arbitrary_rotation_geometry_matches_raster_center(tmp_path, angle):
    from math import cos, radians, sin

    data = scene()
    data["layers"][0]["rotation"] = angle
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    geo = frame.layer_geometry["unrelated-id"]
    assert geo["parent_rotation"] == pytest.approx(angle % 360)
    r = radians(angle)
    x = geo["left"] + cos(r) * geo["width"] / 2 - sin(r) * geo["height"] / 2
    y = geo["top"] + sin(r) * geo["width"] / 2 + cos(r) * geo["height"] / 2
    pixel = Image.open(BytesIO(frame.content)).getpixel((int(x), int(y)))
    assert pixel[:3] == (255, 0, 0) and pixel[3] > 200


def test_rotated_clip_polygon_limits_recovery_to_visible_portion(tmp_path):
    data = scene(
        {
            "width": 40,
            "height": 40,
            "layers": [
                {
                    "id": "inner",
                    "rotation": 45,
                    "layout": {"width": 20},
                    "group": {
                        "width": 20,
                        "height": 20,
                        "layers": [
                            {
                                "id": "deep",
                                "shape": "rectangle",
                                "shape_style": {"width": 2, "height": 2},
                                "layout": {"left": 17, "top": 17, "anchor": "top_left"},
                            }
                        ],
                    },
                }
            ],
        }
    )
    data["layers"][0]["rotation"] = 45
    geo = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    assert "inner" in geo and geo["deep"]["clipped"]


def test_nonuniform_scaling_followed_by_rotation_exposes_affine_basis(tmp_path):
    data = scene(
        {
            "width": 31,
            "height": 20,
            "layers": [
                {
                    "id": "inner",
                    "rotation": 30,
                    "layout": {"left": 15, "top": 10, "width": 10},
                    "group": {
                        "width": 20,
                        "height": 20,
                        "layers": [
                            {
                                "id": "deep",
                                "shape": "rectangle",
                                "shape_style": {"width": 4, "height": 4},
                            }
                        ],
                    },
                }
            ],
        }
    )
    data["layers"][0]["layout"]["width"] = 50
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    geo = frame.layer_geometry["deep"]
    a, c, b, d = geo["parent_basis"]
    assert abs(a * b + c * d) > 1e-4
    assert a * d - b * c > 1e-4
    image = Image.open(BytesIO(frame.content))
    x = geo["left"] + (a * geo["width"] + b * geo["height"]) / 2
    y = geo["top"] + (c * geo["width"] + d * geo["height"]) / 2
    assert image.getpixel((int(x), int(y)))[3] > 100


@pytest.mark.parametrize("angle", [0, 30, 90])
def test_partially_off_canvas_group_exposes_visible_descendants(tmp_path, angle):
    data = scene()
    data["layers"][0]["layout"]["left"] = -1
    data["layers"][0]["rotation"] = angle
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    assert "unrelated-id" in frame.layer_geometry
    assert frame.layer_geometry["unrelated-id"]["native"]


def test_clipped_nested_group_preserves_inherited_input_and_output_clips(tmp_path):
    data = scene(
        {
            "width": 40,
            "height": 20,
            "layers": [
                {
                    "id": "inner",
                    "rotation": 30,
                    "layout": {"left": 0, "top": 10, "width": 20},
                    "group": {
                        "width": 20,
                        "height": 20,
                        "layers": [
                            {
                                "id": "partial",
                                "shape": "rectangle",
                                "shape_style": {"width": 10, "height": 4},
                            },
                            {
                                "id": "hidden",
                                "shape": "rectangle",
                                "shape_style": {"width": 2, "height": 2},
                                "layout": {"left": 0, "top": 0},
                            },
                        ],
                    },
                }
            ],
        }
    )
    frame = SceneRenderer(tmp_path, tmp_path).render(data)
    geo = frame.layer_geometry
    assert geo["inner"]["clipped"] and geo["partial"]["clipped"]
    assert "hidden" not in geo
    assert all(x >= 10 - 1e-7 for x, y in geo["partial"]["visible_polygon"])


def test_fully_clipped_root_group_does_not_expose_descendants(tmp_path):
    data = scene()
    data["layers"][0]["layout"]["left"] = -100
    geo = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    assert set(geo) == {"parent"}


def test_rotated_clipped_ancestor_retains_input_canvas_for_grandchildren(tmp_path):
    from math import cos, radians, sin

    data = scene(
        {
            "width": 40,
            "height": 20,
            "layers": [
                {
                    "id": "inner",
                    "layout": {"left": -5, "top": 10, "width": 20},
                    "group": {
                        "width": 20,
                        "height": 20,
                        "layers": [
                            {
                                "id": "deep",
                                "shape": "rectangle",
                                "shape_style": {"width": 10, "height": 10},
                                "layout": {"left": 14, "top": 18},
                            }
                        ],
                    },
                }
            ],
        }
    )
    data["layers"][0]["rotation"] = 45
    geo = SceneRenderer(tmp_path, tmp_path).render(data).layer_geometry
    assert geo["inner"]["clipped"] and geo["deep"]["clipped"]
    r = radians(45)
    ox = 50 - cos(r) * 40 + sin(r) * 20
    oy = 30 - sin(r) * 40 - cos(r) * 20
    for x, y in geo["deep"]["visible_polygon"]:
        local_x = (cos(r) * (x - ox) + sin(r) * (y - oy)) / 2
        local_y = (-sin(r) * (x - ox) + cos(r) * (y - oy)) / 2
        assert -1e-7 <= local_x <= 40 + 1e-7
        assert -1e-7 <= local_y <= 20 + 1e-7
