"""Bounded read-only listings; no contents, symlinks or arbitrary config roots."""

import pytest

from custom_components.image_compositor.asset_browser import list_assets
from custom_components.image_compositor.scene import MAX_FILE_BYTES, asset_path


def setup(root):
    (root / "scene.yaml").write_text("not parsed by the picker")
    (root / "www/icons").mkdir(parents=True)
    (root / "www/icons/a.svg").write_text("Not decoded or sent to the browser")
    (root / "assets").mkdir()
    (root / "assets/b.png").write_bytes(b"not decoded either")


def test_listing_is_shallow_sorted_and_maps_renderable_paths(tmp_path):
    setup(tmp_path)
    result = list_assets(tmp_path, "scene.yaml", "www")
    assert result["items"] == [
        {"name": "icons", "folder": "icons", "source": None, "bytes": None}
    ]
    result = list_assets(tmp_path, "scene.yaml", "www", "icons")
    row = result["items"][0]
    assert row["source"] == "/local/icons/a.svg"
    assert asset_path(tmp_path, tmp_path, row["source"]) == tmp_path / "www/icons/a.svg"
    assert "Not decoded" not in str(result)
    result = list_assets(tmp_path, "scene.yaml", "scene_assets")
    assert result["items"][0]["source"] == "assets/b.png"


@pytest.mark.parametrize(
    "folder",
    [
        "../",
        "/etc",
        ".storage",
        "icons/../../",
        "a\\b",
        "a?b",
        "a#b",
        "a:b",
        "{{ bad }}",
        "x/" * 9,
    ],
)
def test_unsafe_folders_refused(tmp_path, folder):
    setup(tmp_path)
    with pytest.raises(ValueError):
        list_assets(tmp_path, "scene.yaml", "www", folder)


def test_hidden_symlink_special_and_oversize_files_skipped(tmp_path):
    setup(tmp_path)
    folder = tmp_path / "www"
    for name in [
        ".hidden.png",
        "{{ code }}.png",
        "name#bad.png",
        "script.js",
        "empty.png",
    ]:
        (folder / name).write_bytes(b"x" if name != "empty.png" else b"")
    (folder / "link.svg").symlink_to(tmp_path / "assets/b.png")
    (folder / "dirlink").symlink_to(tmp_path / "assets", target_is_directory=True)
    with (folder / "large.png").open("wb") as stream:
        stream.truncate(MAX_FILE_BYTES + 1)
    assert [r["name"] for r in list_assets(tmp_path, "scene.yaml", "www")["items"]] == [
        "icons"
    ]
    with pytest.raises(OSError):
        list_assets(tmp_path, "scene.yaml", "www", "dirlink")


def test_root_symlink_and_unknown_root_refused(tmp_path):
    (tmp_path / "real").mkdir()
    (tmp_path / "www").symlink_to(tmp_path / "real", target_is_directory=True)
    with pytest.raises(OSError):
        list_assets(tmp_path, "scene.yaml", "www")
    with pytest.raises(ValueError):
        list_assets(tmp_path, "scene.yaml", "config")


@pytest.mark.parametrize(
    "count,extension,message", [(513, ".txt", "512"), (201, ".png", "200")]
)
def test_listing_limits_are_errors_not_silent_truncation(
    tmp_path, count, extension, message
):
    (tmp_path / "www").mkdir()
    for n in range(count):
        (tmp_path / "www" / f"{n}{extension}").write_bytes(b"x")
    with pytest.raises(ValueError, match=message):
        list_assets(tmp_path, "scene.yaml", "www")


def test_missing_folders_are_not_created(tmp_path):
    with pytest.raises(FileNotFoundError):
        list_assets(tmp_path, "scene.yaml", "www")
    assert list(tmp_path.iterdir()) == []
