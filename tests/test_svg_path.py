"""Path morphing preserves topology, float precision and safe path-only targets."""

import pytest

from custom_components.image_compositor.animation import TRACK
from custom_components.image_compositor.svg_elements import (
    SVG_ELEMENTS,
    render_elements,
)
from custom_components.image_compositor.svg_path import (
    morph_path,
    parse_path,
    path_data,
)


def test_float_precision_and_step_morphs():
    track = TRACK({"from": "M 0 0 L 0.25 1", "to": "M 1 1 L 0.75 2"})
    assert morph_path(track, 0.5) == "M 0.5 0.5 L 0.5 1.5"
    track["easing"] = "step"
    assert morph_path(track, 0.9) == "M 0 0 L 0.25 1"
    assert morph_path(track, 1) == "M 1 1 L 0.75 2"


@pytest.mark.parametrize(
    "text",
    [
        "M",
        "M 0",
        "L 0 0",
        "M 0 0 X 1 2",
        "M 1e999 0",
        "M 0 0 A -1 2 0 0 0 3 4",
        "M 0 0 A 1 2 0 2 0 3 4",
        "M 0 0<script/>",
        "M 0 0" + " L1 1" * 600,
    ],
)
def test_invalid_paths_refused(text):
    with pytest.raises(ValueError):
        parse_path(text)


def test_morph_rejects_topology_and_arc_flag_changes_even_unsampled():
    for other in ["M 0 0 Q 1 2 3 4", "m 0 0 l 2 2"]:
        with pytest.raises(ValueError):
            morph_path(TRACK({"from": "M0 0 L1 1", "to": other}), 0)
    with pytest.raises(ValueError):
        morph_path(
            TRACK({"from": "M0 0 A1 1 0 0 0 2 2", "to": "M0 0 A2 2 0 1 0 3 3"}), 0
        )


def test_path_controls_render_and_refuse_nonpath_targets():
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" '
        b'viewBox="0 0 20 20"><path id="shape" d="'
        b'M0 0L2 0L2 2Z"/><rect id="box" width="1"'
        b' height="1"/></svg>'
    )
    spec = SVG_ELEMENTS(
        {"shape": {"path_data": "M 10 10 L 15 10 L 15 15 Z", "fill": "red"}}
    )
    result = render_elements(svg, spec, (0,), 20, 10000)[0]
    assert result.getpixel((14, 11))[:3] == (255, 0, 0)
    with pytest.raises(ValueError):
        render_elements(
            svg, SVG_ELEMENTS({"box": {"path_data": "M0 0 L1 1"}}), (0,), 20, 10000
        )
    assert path_data("M0,0l1,2z") == "M 0 0 l 1 2 z"


def test_animated_path_uses_cached_frames_and_changes_pixels(tmp_path):
    from io import BytesIO

    from PIL import Image

    from custom_components.image_compositor.renderer import SceneRenderer
    from custom_components.image_compositor.scene import validate_scene

    (tmp_path / "art.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        '<path id="part" d="M0 0 L20 0 L20 20 Z" fill="red"/></svg>'
    )
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 20, "height": 20},
            "animation": {"duration": 1, "fps": 3, "loop": False},
            "layers": [
                {
                    "id": "art",
                    "source": "art.svg",
                    "layout": {"width": 20},
                    "svg_elements": {
                        "part": {
                            "animate": {
                                "path_data": {
                                    "from": "M0 0 L20 0 L20 20 Z",
                                    "to": "M0 0 L10 0 L10 20 Z",
                                }
                            }
                        }
                    },
                }
            ],
        }
    )
    result = SceneRenderer(
        tmp_path, tmp_path, output_format="webp", webp_lossless=True, quality=80
    ).render(scene)
    image = Image.open(BytesIO(result.content))
    image.seek(0)
    first = image.convert("RGBA").copy()
    image.seek(image.n_frames - 1)
    last = image.convert("RGBA")
    assert first.getpixel((15, 5))[3] > 0 and last.getpixel((15, 5))[3] == 0
