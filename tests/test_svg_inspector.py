"""Read-only discovery excludes ambiguous IDs and uses bounded source-space maps."""

from base64 import b64decode
from io import BytesIO

import pytest
from PIL import Image

from custom_components.image_compositor.svg_inspector import inspect_svg


def inspect(tmp_path, content):
    (tmp_path / "scene.yaml").write_text("version: 1")
    (tmp_path / "source.svg").write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 10">{content}</svg>'
    )
    return inspect_svg(tmp_path, "scene.yaml", "source.svg")


def test_discovers_and_picks_nearest_owned_drawables(tmp_path):
    report = inspect(
        tmp_path,
        (
            '<g id="housing"><rect x="0" width="10" h'
            'eight="10"/></g><circle id="blades" cx="'
            '15" cy="5" r="4" fill="red"/>'
        ),
    )
    assert [r["id"] for r in report["ids"]] == ["housing", "blades"]
    image = Image.open(BytesIO(b64decode(report["pick_png"])))
    assert image.getpixel((100, 100))[:3] == tuple(report["ids"][0]["color"])
    assert image.getpixel((380, 128))[:3] == tuple(report["ids"][1]["color"])
    assert report["width"] == 512 and report["height"] == 256


def test_duplicate_defs_and_invalid_ids_are_not_selectable(tmp_path):
    report = inspect(
        tmp_path,
        (
            '<defs><clipPath id="clip"><rect width="1'
            '0" height="10"/></clipPath></defs><rect '
            'id="same" width="5" height="5"/><circle '
            'id="same" r="2"/><g id="bad id"/>'
        ),
    )
    assert not any(row["selectable"] for row in report["ids"])
    assert report["invalid_ids"] == 1


def test_bounded_discovery_and_source_safety(tmp_path):
    report = inspect(
        tmp_path, "".join(f'<rect id="r{i}" width="1" height="1"/>' for i in range(300))
    )
    assert len(report["ids"]) == 256 and report["truncated"]
    with pytest.raises(ValueError):
        inspect(tmp_path, "<script>alert(1)</script>")
    with pytest.raises((ValueError, OSError)):
        inspect_svg(tmp_path, "scene.yaml", "../escape.svg")
