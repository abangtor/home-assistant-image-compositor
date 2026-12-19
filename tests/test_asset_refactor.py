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


def test_extended_variables_and_jinja_literals_without_evaluation(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\n"
        "variables: {art: assets/old.png}\nlayers:\n"
        " - id: dynamic\n   source: >-\n"
        "     {{ 'assets/old.png' if is_state('sensor.pick', 'on') else art }}\n"
        " - id: computed\n"
        "   source: \"{{ 'assets/' ~ states('sensor.name') ~ '.png' }}\n\"\n"
        " - id: mention\n   text: assets/old.png\n"
    )
    with pytest.raises(ValueError, match="No definite"):
        prepare_refactor(*args)
    plan = prepare_refactor(*args, extended=True)
    assert {row["kind"] for row in plan["changes"]} == {
        "variable/parameter candidate",
        "Jinja string literal",
    }
    assert plan["unresolved"] >= 2
    apply_refactor(*args, plan["token"], extended=True)
    text = (tmp_path / "scene.yaml").read_text()
    assert "sensor.name" in text and "text: assets/old.png" in text
    assert "assets/new.png" in text and "id: computed" in text


def test_global_registered_graphs_patch_different_scene_directories(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "other").mkdir()
    (tmp_path / "other/scene.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\nlayers:\n"
        " - id: second\n   source: ../assets/old.png\n"
    )
    plan = prepare_refactor(*args, scenes=["other/scene.yaml"])
    assert len(plan["changes"]) == 2
    assert len(plan["scenes"]) == 2
    apply_refactor(*args, plan["token"], scenes=["other/scene.yaml"])
    assert "../assets/new.png" in (tmp_path / "other/scene.yaml").read_text()


def test_protected_and_ambiguous_shared_includes_refused(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "second.yaml").write_bytes((tmp_path / "scene.yaml").read_bytes())
    with pytest.raises(ValueError, match="unselected/editor-disabled"):
        prepare_refactor(*args, protected=["second.yaml"])
    plan = prepare_refactor(*args, scenes=["second.yaml"])
    assert len(plan["changes"]) == 1
    (tmp_path / "other").mkdir()
    (tmp_path / "other/scene.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\nlayers: !include ../layers.yaml\n"
    )
    with pytest.raises(ValueError, match="ambiguous"):
        prepare_refactor(*args, scenes=["other/scene.yaml"])


def test_global_scope_and_other_graph_changes_invalidate_token(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "second.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\nlayers: []\n"
    )
    plan = prepare_refactor(*args, scenes=["second.yaml"])
    with pytest.raises(ValueError, match="plan changed"):
        apply_refactor(*args, plan["token"])
    (tmp_path / "second.yaml").write_text(
        (tmp_path / "second.yaml").read_text() + "# edited\n"
    )
    with pytest.raises(ValueError, match="plan changed"):
        apply_refactor(*args, plan["token"], scenes=["second.yaml"])
    assert not (tmp_path / "assets/new.png").exists()


def test_extended_component_defaults_and_parameters(tmp_path):
    args = setup(tmp_path)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 20, height: 20}\n"
        "templates:\n  picture:\n    parameters:\n"
        "      art: {default: assets/old.png}\n"
        "    layer: {source: !param art}\n"
        "layers:\n - id: a\n   template: picture\n"
        " - id: b\n   template: picture\n"
        "   parameters: {art: assets/old.png}\n"
    )
    plan = prepare_refactor(*args, extended=True)
    assert len(plan["changes"]) == 2
    apply_refactor(*args, plan["token"], extended=True)
    assert "!param art" in (tmp_path / "scene.yaml").read_text()


def test_jinja_only_changes_exact_string_tokens_and_preserves_block_separator(tmp_path):
    from custom_components.image_compositor.asset_refactor import rewrite_jinja

    setup(tmp_path)
    source = tmp_path / "assets/old.png"
    value = "{{ 'assets/old.png' if name == 'old.png' else 'assets/' ~ name }}"
    new = rewrite_jinja(value, tmp_path, tmp_path, source, "old.png", "new.png")
    assert '"assets/new.png"' in new
    assert "name == 'old.png'" in new and "'assets/' ~ name" in new
    assert rewrite_jinja("{{", tmp_path, tmp_path, source, "old.png", "new.png") is None
