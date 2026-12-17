"""No overwrite, no symlink following and no writes before explicit confirmation."""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import pytest
import voluptuous as vol

from custom_components.image_compositor.blank_scene import (
    blank_scene,
    check_blank_target,
    create_blank_scene,
)
from custom_components.image_compositor.scene import load_scene


def test_check_is_read_only_and_creation_is_private_loadable(tmp_path):
    check_blank_target(tmp_path, "image_compositor/new.yaml")
    assert not list(tmp_path.iterdir())
    scene = blank_scene(100.0, 50, "#00000000")
    create_blank_scene(tmp_path, "image_compositor/new.yaml", scene)
    path = tmp_path / "image_compositor/new.yaml"
    assert path.stat().st_mode & 0o777 == 0o600
    assert load_scene(tmp_path, "image_compositor/new.yaml") == scene
    original = path.read_bytes()
    for fn in (
        check_blank_target,
        lambda root, name: create_blank_scene(root, name, scene),
    ):
        with pytest.raises(FileExistsError):
            fn(tmp_path, "image_compositor/new.yaml")
    assert path.read_bytes() == original


@pytest.mark.parametrize(
    "name",
    [
        "other/new.yaml",
        "image_compositor/a/b.yaml",
        "../new.yaml",
        "/image_compositor/new.yaml",
        "image_compositor/.hidden.yaml",
        "image_compositor/secrets.yaml",
        "image_compositor/secrets.yml",
        "image_compositor/new.txt",
        "image_compositor/a:b.yaml",
        "image_compositor/a\\b.yaml",
    ],
)
def test_restricted_new_scene_names_never_create_directories(tmp_path, name):
    with pytest.raises(ValueError):
        create_blank_scene(tmp_path, name, blank_scene(1, 1, "#00000000"))
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "width,height,color",
    [
        (0, 1, "#00000000"),
        (4096, 4096, "#00000000"),
        (1.5, 2, "#00000000"),
        (True, 2, "#00000000"),
        (float("inf"), 2, "#00000000"),
        (2, 2, "red"),
        (2, 2, "#123456\n"),
        (2, 2, "{{ color }}"),
    ],
)
def test_canvas_limits(width, height, color):
    with pytest.raises((ValueError, TypeError, OverflowError, vol.Invalid)):
        blank_scene(width, height, color)


def test_directory_and_target_symlinks_and_races_are_refused(tmp_path):
    actual = tmp_path / "actual"
    actual.mkdir()
    folder = tmp_path / "image_compositor"
    folder.symlink_to(actual, target_is_directory=True)
    for fn in (
        check_blank_target,
        lambda root, name: create_blank_scene(
            root, name, blank_scene(1, 1, "#00000000")
        ),
    ):
        with pytest.raises(OSError):
            fn(tmp_path, "image_compositor/new.yaml")
    assert not list(actual.iterdir())
    folder.unlink()
    folder.mkdir()
    target = folder / "new.yaml"
    target.symlink_to(tmp_path / "missing")
    with pytest.raises(FileExistsError):
        create_blank_scene(
            tmp_path, "image_compositor/new.yaml", blank_scene(1, 1, "#00000000")
        )
    assert not (tmp_path / "missing").exists()


def test_concurrent_creation_has_one_winner(tmp_path):
    def create(_):
        try:
            create_blank_scene(
                tmp_path, "image_compositor/new.yaml", blank_scene(2, 2, "#123456")
            )
            return True
        except FileExistsError:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(create, range(2))) == [False, True]
    assert load_scene(tmp_path, "image_compositor/new.yaml")["layers"] == []


def test_partial_write_failure_cleans_only_own_file(tmp_path):
    with patch(
        "custom_components.image_compositor.blank_scene.os.fsync",
        side_effect=OSError("disk fault"),
    ):
        with pytest.raises(OSError):
            create_blank_scene(
                tmp_path, "image_compositor/new.yaml", blank_scene(1, 1, "#00000000")
            )
    assert not (tmp_path / "image_compositor/new.yaml").exists()


def test_flow_error_translations_do_not_contain_html_like_placeholders():
    component = Path(__file__).parents[1] / "custom_components/image_compositor"
    strings = json.loads((component / "strings.json").read_text())
    translated = json.loads((component / "translations/en.json").read_text())
    assert strings == translated
    for value in strings["config"]["error"].values():
        assert not re.search(r"</?[A-Za-z][^>]*>", value), value
