"""Floorplan colors follow the compositor transform pipeline."""

from base64 import b64decode
from copy import deepcopy
from io import BytesIO

import pytest
from PIL import Image

from custom_components.image_compositor.floorplan_pick import floorplan_pick
from custom_components.image_compositor.scene import validate_scene


def base(root):
    (root / "scene.yaml").write_text("version: 1")
    (root / "part.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10">'
        '<rect id="left" width="10" height="10" fill="red"/>'
        '<rect id="right" x="10" width="10" height="10" fill="blue"/></svg>'
    )
    return validate_scene(
        {
            "version": 1,
            "canvas": {"width": 80, "height": 80},
            "layers": [
                {
                    "id": "group",
                    "layout": {"left": 40, "top": 40, "width": 60},
                    "rotation": 30,
                    "group": {
                        "width": 40,
                        "height": 40,
                        "layers": [
                            {
                                "id": "art",
                                "source": "part.svg",
                                "rotation": 45,
                                "layout": {"left": 20, "top": 20, "width": 30},
                            }
                        ],
                    },
                }
            ],
        }
    )


def test_nested_rotated_pick_pixels_align_with_normal_scene(tmp_path):
    scene = base(tmp_path)
    old = deepcopy(scene)
    report = floorplan_pick(tmp_path, "scene.yaml", scene, "art")
    actual = Image.open(BytesIO(b64decode(report["png"]))).convert("RGBA")
    mask = Image.open(BytesIO(b64decode(report["pick_png"]))).convert("RGBA")
    left = tuple(report["ids"][0]["color"])
    right = tuple(report["ids"][1]["color"])
    matched = 0
    for color, expected in [(left, (255, 0, 0)), (right, (0, 0, 255))]:
        for y in range(80):
            for x in range(80):
                if (
                    0 < x < 79
                    and 0 < y < 79
                    and all(
                        mask.getpixel((x + dx, y + dy)) == (*color, 255)
                        for dx in (-1, 0, 1)
                        for dy in (-1, 0, 1)
                    )
                ):
                    p = actual.getpixel((x, y))
                    assert (
                        max(abs(a - b) for a, b in zip(p[:3], expected, strict=True))
                        <= 4
                    )
                    matched += 1
    assert matched > 30 and scene == old and report["source_space"] is False


def test_overlay_occludes_mask_and_svg_style_path_moves_pick(tmp_path):
    scene = base(tmp_path)
    scene["layers"].append(
        validate_scene(
            {
                "version": 1,
                "canvas": {"width": 80, "height": 80},
                "layers": [
                    {
                        "id": "cover",
                        "shape": "rectangle",
                        "shape_style": {"width": 80, "height": 80, "fill": "red"},
                        "layout": {"left": 0, "top": 0, "anchor": "top_left"},
                    }
                ],
            }
        )["layers"][0]
    )
    report = floorplan_pick(tmp_path, "scene.yaml", scene, "art")
    mask = Image.open(BytesIO(b64decode(report["pick_png"]))).convert("RGBA")
    assert all(pixel[:3] == (0, 0, 0) for pixel in mask.getdata())
    with pytest.raises(ValueError):
        floorplan_pick(tmp_path, "scene.yaml", scene, "art", 1)


@pytest.mark.parametrize("frame", [-1, 1, 1.5, True])
def test_invalid_frames_rejected(tmp_path, frame):
    with pytest.raises(ValueError, match="frame"):
        floorplan_pick(tmp_path, "scene.yaml", base(tmp_path), "art", frame)


def test_changed_asset_during_pick_refused(tmp_path, monkeypatch):
    from custom_components.image_compositor.renderer import SceneRenderer

    scene = base(tmp_path)
    render = SceneRenderer.render
    calls = 0

    def mutate(self, snapshot):
        nonlocal calls
        result = render(self, snapshot)
        calls += 1
        if calls == 1:
            path = tmp_path / "part.svg"
            path.write_text(path.read_text().replace("red", "green"))
        return result

    monkeypatch.setattr(SceneRenderer, "render", mutate)
    with pytest.raises(ValueError, match="Assets changed"):
        floorplan_pick(tmp_path, "scene.yaml", scene, "art")


def test_selected_svg_transform_and_frame_are_applied(tmp_path):
    scene = base(tmp_path)
    scene["animation"] = {"duration": 1, "fps": 2, "loop": True}
    art = scene["layers"][0]["group"]["layers"][0]
    art["svg_elements"] = {
        "left": {
            "origin": [0, 0],
            "animate": {
                "translate_x": {
                    "from": 0,
                    "to": 10,
                    "easing": "linear",
                    "ping_pong": False,
                }
            },
        }
    }
    a = floorplan_pick(tmp_path, "scene.yaml", scene, "art", 0)
    b = floorplan_pick(tmp_path, "scene.yaml", scene, "art", 1)
    assert a["pick_png"] != b["pick_png"] and a["png"] != b["png"]
    assert b["pose_frame"] == 1
