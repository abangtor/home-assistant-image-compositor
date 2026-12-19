"""Reference refactoring preserves aliases, comments and backups."""

from unittest.mock import patch

import pytest

from custom_components.image_compositor.asset_manage import inspect_asset
from custom_components.image_compositor.asset_refactor import (
    apply_refactor,
    prepare_refactor,
)


def setup(root):
    (root / "assets").mkdir()
    (root / "assets/old.png").write_bytes(b"original asset")
    (root / "scene.yaml").write_bytes(
        b"version: 1\r\ncanvas: {width: 20, height: "
        b"20}\r\nlayers: !include layers.yaml\r\n"
    )
    (root / "layers.yaml").write_text(
        "- id: picture\n  source: &art assets/old."
        "png # preserved\n- id: copy\n  source: *ar"
        "t\n"
    )
    revision = inspect_asset(root, "scene.yaml", "", "old.png")["asset_revision"]
    return (root, "scene.yaml", "", "old.png", "new.png", revision)


def test_plan_and_apply_preserve_aliases_comments_crlf_and_original(tmp_path):
    args = setup(tmp_path)
    plan = prepare_refactor(*args)
    assert len(plan["changes"]) == 1
    before = (tmp_path / "layers.yaml").read_bytes()
    assert (tmp_path / "assets/new.png").exists() is False
    result = apply_refactor(*args, plan["token"])
    assert result["original_retained"] and result["references_updated"] == 1
    assert (tmp_path / "assets/old.png").read_bytes() == (
        tmp_path / "assets/new.png"
    ).read_bytes()
    assert '&art "assets/new.png" # preserved' in (tmp_path / "layers.yaml").read_text()
    assert "source: *art" in (tmp_path / "layers.yaml").read_text()
    assert (tmp_path / result["backups"][0]).read_bytes() == before
    assert b"\r\n" in (tmp_path / "scene.yaml").read_bytes()


def test_stale_plan_asset_and_no_overwrite(tmp_path):
    args = setup(tmp_path)
    plan = prepare_refactor(*args)
    (tmp_path / "layers.yaml").write_text(
        (tmp_path / "layers.yaml").read_text() + "# change\n"
    )
    with pytest.raises(ValueError):
        apply_refactor(*args, plan["token"])
    (tmp_path / "assets/new.png").write_bytes(b"do not overwrite")
    with pytest.raises(ValueError):
        prepare_refactor(*args)
    assert (tmp_path / "assets/new.png").read_bytes() == b"do not overwrite"


def test_no_dynamic_rewrite_and_rollback_on_write_failure(tmp_path):
    args = setup(tmp_path)
    plan = prepare_refactor(*args)
    original = (tmp_path / "layers.yaml").read_bytes()
    with (
        patch(
            "custom_components.image_compositor.asset_refactor._replace",
            side_effect=OSError("failure"),
        ),
        pytest.raises(OSError),
    ):
        apply_refactor(*args, plan["token"])
    assert (tmp_path / "layers.yaml").read_bytes() == original
    assert (tmp_path / "assets/old.png").exists() and not (
        tmp_path / "assets/new.png"
    ).exists()


def test_parameters_and_text_mentions_are_not_guessed(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "layers.yaml").write_text("- id: picture\n  text: assets/old.png\n")
    with pytest.raises(ValueError, match="No definite"):
        prepare_refactor(*args)


def test_partial_multifile_failure_rolls_back_and_keeps_backups(tmp_path):
    from custom_components.image_compositor import asset_refactor

    args = setup(tmp_path)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\nlayers:\n"
        " - !include one.yaml\n - !include two.yaml\n"
    )
    (tmp_path / "one.yaml").write_text("id: one\nsource: assets/old.png\n")
    (tmp_path / "two.yaml").write_text("id: two\nsource: assets/old.png\n")
    originals = {
        name: (tmp_path / name).read_bytes() for name in ["one.yaml", "two.yaml"]
    }
    plan = prepare_refactor(*args)
    replace = asset_refactor._replace
    calls = []

    def fail_second(path, raw, mode):
        calls.append(path)
        if len(calls) == 2:
            raise OSError("second replacement fails")
        replace(path, raw, mode)

    with (
        patch.object(asset_refactor, "_replace", side_effect=fail_second),
        pytest.raises(OSError),
    ):
        apply_refactor(*args, plan["token"])
    assert all((tmp_path / name).read_bytes() == raw for name, raw in originals.items())
    assert len(list(tmp_path.glob(".*.image-compositor-*.bak"))) == 2
    assert (tmp_path / "assets/old.png").exists() and not (
        tmp_path / "assets/new.png"
    ).exists()


def test_bom_and_unresolved_mentions_retained(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "layers.yaml").write_bytes(
        b"\xef\xbb\xbf- id: picture\n  source: assets/old.png\n"
        b"- id: message\n  text: assets/old.png\n"
    )
    plan = prepare_refactor(*args)
    assert plan["unresolved"] == 1
    apply_refactor(*args, plan["token"])
    raw = (tmp_path / "layers.yaml").read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"text: assets/old.png" in raw


def test_public_yaml_in_include_graph_is_not_rewritten(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "www").mkdir()
    (tmp_path / "www/layers.yaml").write_text((tmp_path / "layers.yaml").read_text())
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\n"
        "layers: !include www/layers.yaml\n"
    )
    with pytest.raises(ValueError, match="public-www"):
        prepare_refactor(*args)
