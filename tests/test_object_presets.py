"""Shared browser presets must pass real scene schema and raster validation."""

import json
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import validate_scene

CASES = json.loads((Path(__file__).parent / "fixtures/object-presets.json").read_text())


@pytest.mark.parametrize("case", CASES, ids=[c["options"]["kind"] for c in CASES])
def test_guided_presets_render_with_normal_schema(tmp_path, case):
    (tmp_path / "preset-art.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20">'
        '<rect width="20" height="20" fill="red"/></svg>'
    )
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 256, "height": 256},
            "layers": [case["layer"]],
        }
    )
    frame = SceneRenderer(tmp_path, tmp_path).render(scene)
    bounds = Image.open(BytesIO(frame.content)).getchannel("A").getbbox()
    assert bool(bounds) == (case["options"]["kind"] != "group")
