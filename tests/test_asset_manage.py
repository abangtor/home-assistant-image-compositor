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


def archived(root, filename="a.png"):
    token = setup(root)
    if filename != "a.png":
        (root / "assets/a.png").rename(root / "assets" / filename)
        token = inspect_asset(root, "scene.yaml", "", filename)["asset_revision"]
    result = move_asset(root, "scene.yaml", "", filename, token)
    return result["target"].split("/")[-1]


def test_list_inspect_restore_roundtrip_with_long_name(tmp_path):
    from custom_components.image_compositor.asset_manage import (
        inspect_trash,
        list_trash,
        restore_asset,
    )

    filename = "a" * 64 + ".png"
    archive = archived(tmp_path, filename)
    row = list_trash(tmp_path, "scene.yaml", "")["items"][0]
    assert row["archive"] == archive and row["name"] == filename
    info = inspect_trash(tmp_path, "scene.yaml", "", archive)
    assert info["original_name"] == filename
    restore_asset(tmp_path, "scene.yaml", "", archive, info["asset_revision"], filename)
    assert (tmp_path / "assets" / filename).read_bytes() == b"test artwork"
    assert list_trash(tmp_path, "scene.yaml", "")["items"] == []


@pytest.mark.parametrize(
    "archive",
    ["../a.png", "a.png", "/a.png", "f" * 32 + "-../a.png", "f" * 32 + "-.hidden.png"],
)
def test_restore_rejects_arbitrary_archive_paths(tmp_path, archive):
    from custom_components.image_compositor.asset_manage import inspect_trash

    setup(tmp_path)
    with pytest.raises(ValueError):
        inspect_trash(tmp_path, "scene.yaml", "", archive)


def test_restore_collision_staleness_and_extension_keep_archive(tmp_path):
    from custom_components.image_compositor.asset_manage import (
        inspect_trash,
        restore_asset,
    )

    archive = archived(tmp_path)
    info = inspect_trash(tmp_path, "scene.yaml", "", archive)
    (tmp_path / "assets/a.png").write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        restore_asset(
            tmp_path, "scene.yaml", "", archive, info["asset_revision"], "a.png"
        )
    with pytest.raises(ValueError, match="extension"):
        restore_asset(
            tmp_path, "scene.yaml", "", archive, info["asset_revision"], "b.svg"
        )
    path = tmp_path / "assets" / TRASH / archive
    path.write_bytes(b"changed")
    with pytest.raises(ValueError, match="changed"):
        restore_asset(
            tmp_path, "scene.yaml", "", archive, info["asset_revision"], "b.png"
        )
    assert path.read_bytes() == b"changed"
    assert (tmp_path / "assets/a.png").read_bytes() == b"keep"


def test_trash_listing_missing_private_symlinks_and_limits(tmp_path):
    from custom_components.image_compositor.asset_manage import (
        inspect_trash,
        list_trash,
    )

    setup(tmp_path)
    assert list_trash(tmp_path, "scene.yaml", "") == {"items": []}
    trash = tmp_path / "assets" / TRASH
    assert not trash.exists()
    trash.mkdir(mode=0o700)
    archive = "f" * 32 + "-a.png"
    (trash / archive).symlink_to(tmp_path / "assets/a.png")
    assert list_trash(tmp_path, "scene.yaml", "") == {"items": []}
    with pytest.raises(OSError):
        inspect_trash(tmp_path, "scene.yaml", "", archive)
    trash.chmod(0o755)
    with pytest.raises(ValueError, match="private"):
        list_trash(tmp_path, "scene.yaml", "")
    trash.chmod(0o700)
    for i in range(64):
        (trash / str(i)).touch()
    with pytest.raises(ValueError, match="64"):
        list_trash(tmp_path, "scene.yaml", "")


async def test_restore_api_requires_confirmation_and_keeps_scene_settings(
    hass, tmp_path
):
    from copy import deepcopy

    from homeassistant.exceptions import HomeAssistantError

    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor import entry, get

    e = await entry(hass, tmp_path)
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/a.png").write_bytes(b"asset")
    before = deepcopy(dict(e.options))
    model = await get(hass, e)
    base = {
        "entry_id": e.entry_id,
        "asset_root": "scene_assets",
        "expected_revision": model["revision"],
    }
    info = await handle_editor(
        hass, {**base, "action": "inspect_asset", "asset_name": "a.png"}
    )
    await handle_editor(
        hass,
        {
            **base,
            "action": "trash_asset",
            "asset_name": "a.png",
            "confirm_asset": True,
            "asset_revision": info["asset_revision"],
        },
    )
    rows = await handle_editor(hass, {**base, "action": "trash_assets"})
    archive = rows["items"][0]["archive"]
    info = await handle_editor(
        hass, {**base, "action": "inspect_trash_asset", "asset_archive": archive}
    )
    request = {
        **base,
        "action": "restore_asset",
        "asset_archive": archive,
        "asset_revision": info["asset_revision"],
        "asset_target": "b.png",
    }
    with pytest.raises(HomeAssistantError, match="confirmation"):
        await handle_editor(hass, request)
    with pytest.raises(HomeAssistantError, match="scene-local"):
        await handle_editor(
            hass, {**request, "confirm_asset": True, "asset_root": "www"}
        )
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(
            hass, {**request, "confirm_asset": True, "expected_revision": "stale"}
        )
    result = await handle_editor(hass, {**request, "confirm_asset": True})
    assert result["restored"] and (tmp_path / "assets/b.png").read_bytes() == b"asset"
    assert dict(e.options) == before


async def test_restore_recovers_referenced_artwork_after_failed_render(hass, tmp_path):
    from copy import deepcopy

    from PIL import Image

    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor import entry, get

    (tmp_path / "assets").mkdir()
    Image.new("RGBA", (4, 4), "red").save(tmp_path / "assets/a.png")
    e = await entry(hass, tmp_path, "\n- id: artwork\n  source: assets/a.png\n")
    original = (tmp_path / "layers.yaml").read_bytes()
    before = deepcopy(dict(e.options))
    model = await get(hass, e)
    base = {
        "entry_id": e.entry_id,
        "asset_root": "scene_assets",
        "asset_name": "a.png",
        "expected_revision": model["revision"],
    }
    info = await handle_editor(hass, {**base, "action": "inspect_asset"})
    await handle_editor(
        hass,
        {
            **base,
            "action": "trash_asset",
            "confirm_asset": True,
            "asset_revision": info["asset_revision"],
        },
    )
    await e.runtime_data.async_refresh()
    assert not e.runtime_data.last_update_success
    model = await get(hass, e)
    base["expected_revision"] = model["revision"]
    rows = await handle_editor(hass, {**base, "action": "trash_assets"})
    archive = rows["items"][0]["archive"]
    info = await handle_editor(
        hass, {**base, "action": "inspect_trash_asset", "asset_archive": archive}
    )
    await handle_editor(
        hass,
        {
            **base,
            "action": "restore_asset",
            "asset_archive": archive,
            "asset_target": "a.png",
            "confirm_asset": True,
            "asset_revision": info["asset_revision"],
        },
    )
    await e.runtime_data.async_refresh()
    assert e.runtime_data.last_update_success
    assert dict(e.options) == before
    assert (tmp_path / "layers.yaml").read_bytes() == original
