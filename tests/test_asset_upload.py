"""Upload validation and exclusive writes cannot replace existing assets."""

from base64 import b64encode
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image

from custom_components.image_compositor.asset_upload import (
    MAX_UPLOAD,
    prepare_upload,
    save_upload,
)


def encoded(fmt="PNG", size=(8, 4)):
    out = BytesIO()
    Image.new("RGB", size, "red").save(out, format=fmt)
    return b64encode(out.getvalue()).decode()


@pytest.mark.parametrize(
    "filename,fmt",
    [
        ("new.png", "PNG"),
        ("new.jpg", "JPEG"),
        ("new.jpeg", "JPEG"),
        ("new.webp", "WEBP"),
    ],
)
def test_static_raster_validation(filename, fmt):
    name, raw, info = prepare_upload(filename, encoded(fmt))
    assert (
        name == filename
        and info["width"] == 8
        and info["height"] == 4
        and info["bytes"] == len(raw)
    )


def test_svg_validation_and_unsafe_scripts():
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="8" height="4">'
        b'<rect width="8" height="4" fill="red"/></svg>'
    )
    assert prepare_upload("new.svg", b64encode(svg).decode())[2]["width"] == 8
    with pytest.raises(ValueError):
        prepare_upload(
            "new.svg",
            b64encode(svg.replace(b"<rect", b"<script>bad</script><rect")).decode(),
        )


@pytest.mark.parametrize(
    "name,data",
    [
        ("../evil.png", "a"),
        (".hidden.png", "a"),
        ("a b.png", "a"),
        ("new.js", "a"),
        ("new.png", "notbase64"),
        ("new.png", ""),
        ("new.svg", encoded()),
        ("new.jpg", encoded()),
    ],
)
def test_invalid_names_formats_and_payloads(name, data):
    with pytest.raises(ValueError):
        prepare_upload(name, data)


def test_upload_size_pixels_and_animation_limits():
    with pytest.raises(ValueError):
        prepare_upload("big.png", b64encode(b"x" * (MAX_UPLOAD + 1)).decode())
    with pytest.raises(ValueError):
        prepare_upload("big.png", encoded(size=(2500, 2000)))
    out = BytesIO()
    frames = [Image.new("RGBA", (4, 4), color) for color in ("red", "blue")]
    frames[0].save(
        out, format="PNG", save_all=True, append_images=frames[1:], duration=100
    )
    with pytest.raises(ValueError, match="static"):
        prepare_upload("animated.png", b64encode(out.getvalue()).decode())


def test_write_is_private_exclusive_and_confined(tmp_path):
    (tmp_path / "scene.yaml").write_text("source")
    prepared = prepare_upload("new.png", encoded())
    result = save_upload(tmp_path, "scene.yaml", "", prepared)
    path = tmp_path / "assets/new.png"
    before = path.read_bytes()
    assert result["source"] == "assets/new.png" and path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        save_upload(tmp_path, "scene.yaml", "", prepared)
    assert path.read_bytes() == before
    with pytest.raises(ValueError):
        save_upload(tmp_path, "scene.yaml", "../", prepared)
    (tmp_path / "assets/link").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(OSError):
        save_upload(tmp_path, "scene.yaml", "link", prepared)


def test_public_www_and_asset_symlink_refused(tmp_path):
    (tmp_path / "www").mkdir()
    (tmp_path / "www/scene.yaml").write_text("source")
    prepared = prepare_upload("new.png", encoded())
    with pytest.raises(ValueError, match="public"):
        save_upload(tmp_path, "www/scene.yaml", "", prepared)
    (tmp_path / "scene.yaml").write_text("source")
    (tmp_path / "assets").symlink_to(tmp_path / "www", target_is_directory=True)
    with pytest.raises(OSError):
        save_upload(tmp_path, "scene.yaml", "", prepared)


def test_partial_write_cleanup(tmp_path):
    (tmp_path / "scene.yaml").write_text("source")
    with patch(
        "custom_components.image_compositor.asset_upload.os.fsync",
        side_effect=OSError("disk fault"),
    ):
        with pytest.raises(OSError):
            save_upload(
                tmp_path, "scene.yaml", "", prepare_upload("new.png", encoded())
            )
    assert not (tmp_path / "assets/new.png").exists()
