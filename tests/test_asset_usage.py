"""Exact path matches and syntactic provenance are separate, bounded evidence."""

from copy import deepcopy
from unittest.mock import patch

import pytest

from custom_components.image_compositor.asset_usage import local_path, usage_report


def graph(root):
    (root / "assets").mkdir()
    (root / "assets/a.png").write_bytes(b"image")
    (root / "parts").mkdir()
    (root / "scene.yaml").write_text("version: 1\nlayers: !include parts/layers.yaml\n")
    (root / "parts/layers.yaml").write_text("- id: icon\n  source: ./assets/a.png\n")


def test_literal_paths_include_locations_and_no_mutation(tmp_path):
    graph(tmp_path)
    definitions = {
        "layers": [
            {"id": "icon", "source": "assets/a.png"},
            {"id": "other", "source": "other/a.png"},
        ]
    }
    original = deepcopy(definitions)
    before = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    report = usage_report(
        tmp_path, "scene.yaml", "", "a.png", definitions, definitions, True
    )
    assert report["layers"] == [{"id": "icon", "field": "source", "kind": "definition"}]
    assert report["locations"] == [
        {"filename": "parts/layers.yaml", "line": 2, "column": 11, "kind": "scalar"}
    ]
    assert report["snapshot_current"] and not report["truncated"]
    assert definitions == original and before == {p: p.read_bytes() for p in before}


def test_resolved_jinja_frames_nested_and_scalar_not_active_reference(tmp_path):
    graph(tmp_path)
    (tmp_path / "parts/layers.yaml").write_text('- id: text\n  text: "assets/a.png"\n')
    raw = {
        "layers": [
            {
                "id": "group",
                "group": {
                    "layers": [
                        {"id": "dynamic", "source": "{{ states('sensor.path') }}"},
                        {"id": "frames", "frames": ["assets/a.png", "other.png"]},
                        {"id": "animation", "animated_source": "assets/a.png"},
                    ]
                },
            }
        ]
    }
    resolved = deepcopy(raw)
    resolved["layers"][0]["group"]["layers"][0]["source"] = "assets/a.png"
    report = usage_report(tmp_path, "scene.yaml", "", "a.png", raw, resolved)
    assert report["dynamic_fields"] == 1 and not report["snapshot_current"]
    assert {(r["id"], r["field"], r["kind"]) for r in report["layers"]} == {
        ("dynamic", "source", "resolved"),
        ("frames", "frames[0]", "definition"),
        ("animation", "animated_source", "definition"),
    }
    assert len(report["locations"]) == 1
    assert all(r["id"] != "text" for r in report["layers"])


def test_alias_missing_asset_and_outside_paths(tmp_path):
    graph(tmp_path)
    (tmp_path / "alias.png").symlink_to(tmp_path / "assets/a.png")
    (tmp_path / "assets/a.png").unlink()
    raw = {"layers": [{"id": "alias", "source": "alias.png"}]}
    assert (
        usage_report(tmp_path, "scene.yaml", "", "a.png", raw, None)["layers"][0]["id"]
        == "alias"
    )
    for value in (
        "/etc/a.png",
        "../../a.png",
        "https://x/a.png",
        "{{ x }}",
        "assets/a.png?token=x",
    ):
        assert local_path(tmp_path, tmp_path, value) is None


def test_result_limit_and_protected_partial_sources(tmp_path):
    graph(tmp_path)
    raw = {"layers": [{"id": f"x{i}", "source": "assets/a.png"} for i in range(140)]}
    report = usage_report(tmp_path, "scene.yaml", "", "a.png", raw, None)
    assert (
        len(report["layers"]) + len(report["locations"]) == 128 and report["truncated"]
    )
    with patch(
        "custom_components.image_compositor.asset_usage.read_sources",
        side_effect=ValueError("secret hidden"),
    ):
        report = usage_report(tmp_path, "scene.yaml", "", "a.png", {}, None)
    assert report["warnings"] and "secret hidden" not in str(report)


@pytest.mark.parametrize(
    "folder,filename", [("..", "a.png"), (".storage", "a.png"), ("", "../a.png")]
)
def test_unsafe_targets_refused(tmp_path, folder, filename):
    graph(tmp_path)
    with pytest.raises(ValueError):
        usage_report(tmp_path, "scene.yaml", folder, filename, {}, None)


async def test_asset_inspection_reports_loaded_and_include_usage(hass, tmp_path):
    from PIL import Image

    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor import entry, get

    (tmp_path / "assets").mkdir()
    Image.new("RGBA", (2, 2), "red").save(tmp_path / "assets/a.png")
    e = await entry(hass, tmp_path, "\n- id: artwork\n  source: assets/a.png\n")
    model = await get(hass, e)
    before = deepcopy(dict(e.options))
    raw = (tmp_path / "layers.yaml").read_bytes()
    result = await handle_editor(
        hass,
        {
            "action": "inspect_asset",
            "entry_id": e.entry_id,
            "asset_root": "scene_assets",
            "asset_name": "a.png",
            "expected_revision": model["revision"],
        },
    )
    assert {r["id"] for r in result["usage"]["layers"]} == {"artwork"}
    assert result["usage"]["locations"][0]["filename"] == "layers.yaml"
    assert dict(e.options) == before and (tmp_path / "layers.yaml").read_bytes() == raw


async def test_source_change_during_usage_inspection_rejects_report(hass, tmp_path):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor import entry, get

    e = await entry(hass, tmp_path)
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/a.png").write_bytes(b"asset")
    model = await get(hass, e)
    before = deepcopy(dict(e.options))

    def changed(*args):
        result = usage_report(*args)
        path = tmp_path / "layers.yaml"
        path.write_text(path.read_text() + "\n- id: added\n  text: changed\n")
        return result

    with patch(
        "custom_components.image_compositor.editor.usage_report", side_effect=changed
    ):
        with pytest.raises(HomeAssistantError, match="changed during inspection"):
            await handle_editor(
                hass,
                {
                    "action": "inspect_asset",
                    "entry_id": e.entry_id,
                    "asset_root": "scene_assets",
                    "asset_name": "a.png",
                    "expected_revision": model["revision"],
                },
            )
    assert (tmp_path / "assets/a.png").read_bytes() == b"asset"
    assert dict(e.options) == before
    assert not e.runtime_data._editor_asset_manage_busy


async def test_navigation_context_binds_settings_and_exact_yaml_bytes(hass, tmp_path):
    from custom_components.image_compositor.editor import handle_editor
    from tests.test_editor import entry, get

    e = await entry(hass, tmp_path)
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets/a.png").write_bytes(b"asset")
    model = await get(hass, e)
    result = await handle_editor(
        hass,
        {
            "action": "inspect_asset",
            "entry_id": e.entry_id,
            "asset_root": "scene_assets",
            "asset_name": "a.png",
            "expected_revision": model["revision"],
        },
    )
    report = result["usage"]
    sources = await handle_editor(hass, {"action": "sources", "entry_id": e.entry_id})
    assert report["scene_revision"] == model["revision"]
    assert report["settings_revision"] == sources["settings_revision"]
    assert report["source_revision"] == sources["source_revision"]
    path = tmp_path / "layers.yaml"
    path.write_text("# A new line invalidates old coordinates\n" + path.read_text())
    fresh = await handle_editor(hass, {"action": "sources", "entry_id": e.entry_id})
    assert fresh["source_revision"] != report["source_revision"]
    assert (await get(hass, e))["revision"] == model["revision"]
