"""Scoped recoverable asset moves, stale checks and no-overwrite boundaries."""

import os
from unittest.mock import patch

import pytest

from custom_components.image_compositor.asset_manage import (
    TRASH,
    inspect_asset,
    move_asset,
)


def setup(root):
    (root / "scene.yaml").write_text("version: 1")
    (root / "assets").mkdir()
    (root / "assets/a.png").write_bytes(b"test artwork")
    return inspect_asset(root, "scene.yaml", "", "a.png")["asset_revision"]


def test_rename_then_trash_is_recoverable_and_preserves_bytes(tmp_path):
    token = setup(tmp_path)
    move_asset(tmp_path, "scene.yaml", "", "a.png", token, "b.png")
    assert not (tmp_path / "assets/a.png").exists()
    assert (tmp_path / "assets/b.png").read_bytes() == b"test artwork"
    token = inspect_asset(tmp_path, "scene.yaml", "", "b.png")["asset_revision"]
    result = move_asset(tmp_path, "scene.yaml", "", "b.png", token)
    assert result["trashed"] and not result["references_rewritten"]
    assert not (tmp_path / "assets/b.png").exists()
    assert (tmp_path / result["target"]).read_bytes() == b"test artwork"
    assert (tmp_path / "assets" / TRASH).stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize(
    "target",
    ["../a.png", "/tmp/a.png", ".hidden.png", "evil.svg", "a.png", "{{ bad }}.png"],
)
def test_bad_targets_never_remove_source(tmp_path, target):
    token = setup(tmp_path)
    with pytest.raises(ValueError):
        move_asset(tmp_path, "scene.yaml", "", "a.png", token, target)
    assert (tmp_path / "assets/a.png").read_bytes() == b"test artwork"


def test_stale_content_identity_and_existing_target_refused(tmp_path):
    token = setup(tmp_path)
    (tmp_path / "assets/b.png").write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        move_asset(tmp_path, "scene.yaml", "", "a.png", token, "b.png")
    (tmp_path / "assets/a.png").write_bytes(b"new")
    with pytest.raises(ValueError, match="changed"):
        move_asset(tmp_path, "scene.yaml", "", "a.png", token)
    assert (tmp_path / "assets/a.png").read_bytes() == b"new"
    assert (tmp_path / "assets/b.png").read_bytes() == b"keep"


@pytest.mark.parametrize("folder", ["..", "../outside", ".storage", "/tmp", "link"])
def test_unsafe_folders_and_symlinks_refused(tmp_path, folder):
    setup(tmp_path)
    (tmp_path / "assets/link").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises((ValueError, OSError)):
        inspect_asset(tmp_path, "scene.yaml", folder, "a.png")


def test_symlink_files_hardlinks_fifo_and_trash_symlink_refused(tmp_path):
    token = setup(tmp_path)
    (tmp_path / "assets/link.png").symlink_to(tmp_path / "assets/a.png")
    with pytest.raises(OSError):
        inspect_asset(tmp_path, "scene.yaml", "", "link.png")
    os.link(tmp_path / "assets/a.png", tmp_path / "assets/hard.png")
    with pytest.raises(ValueError, match="Hard-linked"):
        inspect_asset(tmp_path, "scene.yaml", "", "a.png")
    (tmp_path / "assets/hard.png").unlink()
    os.mkfifo(tmp_path / "assets/pipe.png")
    with pytest.raises(ValueError, match="regular"):
        inspect_asset(tmp_path, "scene.yaml", "", "pipe.png")
    (tmp_path / "assets" / TRASH).symlink_to(tmp_path, target_is_directory=True)
    token = inspect_asset(tmp_path, "scene.yaml", "", "a.png")["asset_revision"]
    with pytest.raises(OSError):
        move_asset(tmp_path, "scene.yaml", "", "a.png", token)


def test_public_scene_and_trash_capacity_refused(tmp_path):
    token = setup(tmp_path)
    (tmp_path / "www").mkdir()
    (tmp_path / "www/scene.yaml").write_text("version: 1")
    with pytest.raises(ValueError, match="public"):
        inspect_asset(tmp_path, "www/scene.yaml", "", "a.png")
    trash = tmp_path / "assets" / TRASH
    trash.mkdir(mode=0o700)
    for index in range(64):
        (trash / str(index)).touch()
    with pytest.raises(ValueError, match="64"):
        move_asset(tmp_path, "scene.yaml", "", "a.png", token)
    assert (tmp_path / "assets/a.png").exists()


def test_link_failure_never_removes_original(tmp_path):
    token = setup(tmp_path)
    with patch(
        "custom_components.image_compositor.asset_manage.os.link",
        side_effect=OSError("disk fault"),
    ):
        with pytest.raises(OSError):
            move_asset(tmp_path, "scene.yaml", "", "a.png", token, "b.png")
    assert (tmp_path / "assets/a.png").exists()


async def test_api_confirmation_staleness_and_no_settings_writes(hass, tmp_path):
    from copy import deepcopy

    from homeassistant.exceptions import HomeAssistantError

    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor import entry, get

    e = await entry(hass, tmp_path)
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/a.png").write_bytes(b"asset")
    model = await get(hass, e)
    base = {
        "entry_id": e.entry_id,
        "asset_root": "scene_assets",
        "asset_name": "a.png",
        "expected_revision": model["revision"],
    }
    info = await handle_editor(hass, {**base, "action": "inspect_asset"})
    options = deepcopy(dict(e.options))
    with pytest.raises(HomeAssistantError, match="confirmation"):
        await handle_editor(
            hass,
            {**base, "action": "trash_asset", "asset_revision": info["asset_revision"]},
        )
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(
            hass,
            {
                **base,
                "action": "trash_asset",
                "confirm_asset": True,
                "expected_revision": "stale",
                "asset_revision": info["asset_revision"],
            },
        )
    result = await handle_editor(
        hass,
        {
            **base,
            "action": "rename_asset",
            "confirm_asset": True,
            "asset_target": "b.png",
            "asset_revision": info["asset_revision"],
        },
    )
    assert result["target"] == "assets/b.png" and dict(e.options) == options
    assert info["reference_hints"] >= 0
