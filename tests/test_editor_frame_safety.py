"""Independent selected-pose parity and resource-isolation regressions."""

from copy import deepcopy
from io import BytesIO

import pytest
from PIL import Image

from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import validate_scene


def animation_scene(root, *, loop=True, reverse=False):
    colors = ("red", "lime", "blue")
    for index, color in enumerate(colors):
        Image.new("RGBA", (4, 4), color).save(root / f"frame{index}.png")
    frames = [Image.new("RGBA", (4, 4), color) for color in colors]
    frames[0].save(
        root / "import.webp",
        save_all=True,
        append_images=frames[1:],
        lossless=True,
        duration=[100, 200, 700],
        loop=0,
    )
    return validate_scene(
        {
            "version": 1,
            "canvas": {"width": 40, "height": 20},
            "animation": {"duration": 1, "fps": 6, "loop": loop},
            "layers": [
                {
                    "id": "pictures",
                    "frames": [f"frame{i}.png" for i in range(3)],
                    "sequence": {
                        "durations": [100, 200, 700],
                        "reverse": reverse,
                        "mode": "ping_pong",
                        "allow_frame_skip": True,
                    },
                    "layout": {"left": 5, "top": 5, "width": 4},
                },
                {
                    "id": "imported",
                    "animated_source": "import.webp",
                    "sequence": {"allow_frame_skip": True},
                    "layout": {"left": 10, "top": 15, "width": 4},
                },
                {
                    "id": "moving",
                    "group": {
                        "width": 4,
                        "height": 4,
                        "layers": [
                            {
                                "id": "child",
                                "shape": "rectangle",
                                "shape_style": {"width": 2, "height": 2},
                            }
                        ],
                    },
                    "layout": {"left": 20, "top": 5},
                    "animate": {"left": {"from": 20, "to": 32}},
                },
            ],
        }
    )


@pytest.mark.parametrize("loop", [False, True])
@pytest.mark.parametrize("reverse", [False, True])
def test_selected_pose_matches_full_playback_frame_bytes(tmp_path, loop, reverse):
    scene = animation_scene(tmp_path, loop=loop, reverse=reverse)
    original = deepcopy(scene)
    source_files = {p.name: p.read_bytes() for p in tmp_path.iterdir()}
    options = {"output_sizes": {"camera": (40, 20)}, "quality": 90}
    full = SceneRenderer(tmp_path, tmp_path, **options).render(scene)
    assert len(full.camera_frames) == 6
    # Every sampled source hold and loop/nonloop progress must match real playback.
    for index in (0, 1, 3, 5):
        still = SceneRenderer(
            tmp_path,
            tmp_path,
            **options,
            still_preview=True,
            preview_frame=index,
        ).render(scene)
        assert still.content_for("camera") == full.camera_frames[index]
        assert not still.camera_frames
        expected = 18 + 12 * index / (6 if loop else 5)
        # Renderer integer placement rounds actual raster anchors.
        assert abs(still.layer_geometry["moving"]["left"] - expected) <= 1
    assert scene == original
    assert {p.name: p.read_bytes() for p in tmp_path.iterdir()} == source_files


def test_selected_pose_png_is_one_transparent_frame_not_a_clip(tmp_path):
    scene = animation_scene(tmp_path)
    result = SceneRenderer(
        tmp_path, tmp_path, still_preview=True, preview_frame=5, output_format="png"
    ).render(scene)
    image = Image.open(BytesIO(result.content))
    assert result.content_type == "image/png" and image.n_frames == 1
    assert image.convert("RGBA").getpixel((0, 0))[3] == 0


@pytest.mark.parametrize("index", [-1, True, 1.5, 120, 999])
def test_selected_pose_rejects_invalid_indices_before_sampling(tmp_path, index):
    scene = animation_scene(tmp_path)
    with pytest.raises((ValueError, TypeError)):
        SceneRenderer(
            tmp_path, tmp_path, still_preview=True, preview_frame=index
        ).render(scene)
