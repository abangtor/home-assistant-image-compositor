"""Admin-only, scene-bound position editing without YAML loss or stale writes."""

from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol
from homeassistant.components import panel_custom
from homeassistant.exceptions import HomeAssistantError, Unauthorized
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import (
    PANEL,
    handle_editor,
    setup_panel,
    unload_panel,
    websocket_editor,
)
from custom_components.image_compositor.layout_editor import ENABLED, LAYOUT


async def entry(hass, root, extra=""):
    hass.config.config_dir = str(root)
    (root / "s.yaml").write_text(
        "# Preserve this comment\nversion: 1\ncanvas: {width: 100, height: 50}\n"
        "animation: {duration: 1, fps: 2}\nlayers: !include layers.yaml\n"
    )
    (root / "layers.yaml").write_text(
        """- id: room
  shape: rectangle
  shape_style: {width: 10, height: 10, fill: red}
  layout: {left: 20, top: 10}
- id: hidden
  shape: circle
  shape_style: {width: 1, height: 1}
  conditions: [{condition: state, entity_id: light.visible, state: 'on'}]
- id: template
  shape: rectangle
  shape_style: {width: 1, height: 1}
  layout: {left: "{{ 20 }}", top: 0}
- id: moving
  shape: rectangle
  animate: {left: {from: 10, to: 20}}
""".split("- id: moving")[0]
        + """- id: moving
  shape: rectangle
  shape_style: {width: 1, height: 1}
  layout: {top: 45}
  animate: {left: {from: 10, to: 20}}
- id: group
  group:
    width: 2
    height: 2
    layers: [{id: child, shape: rectangle, shape_style: {width: 1, height: 1}}]
  layout: {left: 90, top: 5}
"""
        + extra
    )
    e = MockConfigEntry(
        domain=DOMAIN,
        title="Layout",
        unique_id="s.yaml",
        data={"name": "Layout", "scene_file": "s.yaml"},
        options={ENABLED: True, "quality": 85},
    )
    e.add_to_hass(hass)
    hass.states.async_set("light.visible", "off")
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return e


async def get(hass, e):
    return await handle_editor(hass, {"action": "get", "entry_id": e.entry_id})


async def save(hass, e, data, layouts):
    return await handle_editor(
        hass,
        {
            "action": "save",
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "layouts": layouts,
        },
    )


@pytest.mark.parametrize(
    "action",
    [
        "list",
        "assets",
        "upload_asset",
        "get",
        "save",
        "preview",
        "sources",
        "validate_source",
        "save_source",
        "preview_properties",
        "preview_source",
        "structure",
        "reset_structure",
        "preview_structure",
        "save_structure",
        "overrides",
        "remove_overrides",
        "export_scene",
        "save_properties",
        "inspect_svg",
        "refactor_asset_plan",
        "refactor_asset_apply",
    ],
)
def test_non_admin_rejected_before_access(hass, action):
    connection = SimpleNamespace(user=SimpleNamespace(is_admin=False))
    with pytest.raises(Unauthorized):
        websocket_editor(
            hass,
            connection,
            {"id": 1, "type": "image_compositor/editor", "action": action},
        )


async def test_root_save_reload_reset_preserves_sources_and_other_options(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    data = await get(hass, e)
    assert data["ready"] and not data["stale"]
    assert data["entity_id"] == "image.layout"
    roots = {layer["id"]: layer for layer in data["layers"]}
    assert (
        roots["room"]["editable"]
        and roots["room"]["left"] == 20
        and roots["room"]["top"] == 20
    )
    assert not roots["hidden"]["editable"] and not roots["template"]["editable"]
    result = await save(hass, e, data, {"room": {"left": 80, "top": 80}})
    assert result["revision"] != data["revision"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options["quality"] == 85 and e.options[ENABLED]
    im = Image.open(BytesIO(e.runtime_data.data.content))
    assert im.getpixel((80, 40)) == (255, 0, 0, 255)
    assert e.runtime_data.scene["layers"][0]["layout"]["left"] == 20
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == before
    data = await get(hass, e)
    assert data["overrides"] == {"room": {"left": 80, "top": 80}}
    assert data["layers"][0]["base_left"] == 20
    await save(hass, e, data, {})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.editor_positions["room"]["left"] == 20
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == before


@pytest.mark.parametrize(
    "identifier", ["hidden", "template", "missing", "moving", "child"]
)
async def test_invalid_or_dynamic_roots_never_write(hass, tmp_path, identifier):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    old = deepcopy(dict(e.options))
    with pytest.raises(HomeAssistantError):
        await save(hass, e, data, {identifier: {"left": 10, "top": 10}})
    assert dict(e.options) == old


@pytest.mark.parametrize(
    "point",
    [
        {"left": -1, "top": 10},
        {"left": 50, "top": 101},
        {"left": float("nan"), "top": 0},
        {"left": True, "top": 0},
        {"left": 1},
        {"left": 1, "top": 2, "extra": 3},
    ],
)
async def test_bad_layout_values_rejected(hass, tmp_path, point):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    with pytest.raises((ValueError, vol.Invalid)):
        await save(hass, e, data, {"room": point})
    assert LAYOUT not in e.options


async def test_stale_edit_and_semantic_include_change_rejected(hass, tmp_path):
    e = await entry(hass, tmp_path)
    old = await get(hass, e)
    await save(hass, e, old, {"room": {"left": 30, "top": 30}})
    await hass.async_block_till_done(wait_background_tasks=True)
    with pytest.raises(HomeAssistantError, match="changed"):
        await save(hass, e, old, {})
    data = await get(hass, e)
    (tmp_path / "layers.yaml").write_text(
        (tmp_path / "layers.yaml").read_text().replace("fill: red", "fill: blue")
    )
    assert (await get(hass, e))["stale"]
    with pytest.raises(HomeAssistantError, match="changed"):
        await save(hass, e, data, {})
    assert e.options[LAYOUT]["layers"]["room"]["left"] == 30


async def test_comments_are_not_overwritten_and_flag_does_not_disable_overrides(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    with (tmp_path / "layers.yaml").open("a") as f:
        f.write("# New comment while editor was open\n")
    await save(hass, e, data, {"room": {"left": 70, "top": 70}})
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.config_entries.async_update_entry(e, options={**e.options, ENABLED: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.editor_positions["room"]["left"] == "70.0%"
    assert (await handle_editor(hass, {"action": "list"})) == []
    with pytest.raises(HomeAssistantError):
        await get(hass, e)
    assert "# New comment" in (tmp_path / "layers.yaml").read_text()


async def test_reconfigure_file_binding_and_hidden_unchanged_override(hass, tmp_path):
    e = await entry(hass, tmp_path)
    hass.states.async_set("light.visible", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    data = await get(hass, e)
    await save(hass, e, data, {"hidden": {"left": 50, "top": 50}})
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_set("light.visible", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    data = await get(hass, e)
    await save(
        hass,
        e,
        data,
        {"hidden": {"left": 50, "top": 50}, "room": {"left": 30, "top": 30}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    (tmp_path / "new.yaml").write_text((tmp_path / "s.yaml").read_text())
    hass.config_entries.async_update_entry(e, data={**e.data, "scene_file": "new.yaml"})
    await hass.config_entries.async_reload(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.editor_positions["room"]["left"] == 20


async def test_panel_lifecycle_and_native_options_not_hijacked(hass, tmp_path):
    e = await entry(hass, tmp_path)
    hass.config.components.add("frontend")
    with patch.object(
        hass.http, "async_register_static_paths", new_callable=AsyncMock
    ) as paths:
        await setup_panel(hass, e)
        await setup_panel(
            hass, SimpleNamespace(entry_id="second", options={ENABLED: True})
        )
        paths.assert_awaited_once()
        assert "/image_compositor/path-canvas.js" in {
            item.url_path for item in paths.await_args.args[0]
        }
        assert "/image_compositor/keyframe-editor.js" in {
            item.url_path for item in paths.await_args.args[0]
        }
        assert "/image_compositor/object-presets.js" in {
            item.url_path for item in paths.await_args.args[0]
        }
    panel = hass.data["frontend_panels"][PANEL].to_response()
    assert panel["require_admin"] and panel["config_panel_domain"] is None
    unload_panel(hass, e)
    assert PANEL in hass.data["frontend_panels"]
    unload_panel(hass, SimpleNamespace(entry_id="second"))
    assert PANEL not in hass.data["frontend_panels"]
    result = await hass.config_entries.options.async_init(e.entry_id)
    assert result["step_id"] == "init" and result["data_schema"]({})[ENABLED]


async def test_diagnostics_redacts_saved_root_ids_and_file_binding(hass, tmp_path):
    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    await save(hass, e, data, {"room": {"left": 70, "top": 70}})
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await async_get_config_entry_diagnostics(hass, e)
    assert result["editor_override_count"] == 1
    assert LAYOUT not in result["options"]
    assert "s.yaml" not in repr(result) and "'room'" not in repr(result)


async def test_superseded_preview_or_unavailable_output_cannot_save(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    c = e.runtime_data
    c.editor_state_revision = -1
    assert not (await get(hass, e))["ready"]
    with pytest.raises(HomeAssistantError):
        await save(hass, e, data, {"room": {"left": 70, "top": 70}})
    c.editor_state_revision = c._state_revision
    c.editor_source_revision = "old"
    assert not (await get(hass, e))["ready"]
    c.editor_source_revision = c.scene["_editor_source_revision"]
    saved_layout_revision = c.editor_layout_revision
    c.editor_layout_revision = b"old"
    assert not (await get(hass, e))["ready"]
    c.editor_layout_revision = saved_layout_revision
    hass.states.async_set("image.layout", "unavailable")
    assert not (await get(hass, e))["ready"]
    assert LAYOUT not in e.options


async def test_native_options_flow_preserves_editor_layout_and_flag(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    await save(hass, e, data, {"room": {"left": 60, "top": 60}})
    await hass.async_block_till_done(wait_background_tasks=True)
    stored = deepcopy(e.options[LAYOUT])
    result = await hass.config_entries.options.async_init(e.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"debounce_ms": 0}
    )
    await hass.config_entries.options.async_configure(
        result["flow_id"], {"quality": 80}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[LAYOUT] == stored and e.options[ENABLED]
    assert e.runtime_data.editor_positions["room"]["left"] == "60.0%"


async def test_save_requires_explicit_layouts_and_rejects_large_map(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    with pytest.raises(HomeAssistantError, match="explicit"):
        await handle_editor(
            hass,
            {
                "action": "save",
                "entry_id": e.entry_id,
                "expected_revision": data["revision"],
            },
        )
    with pytest.raises(vol.Invalid):
        await save(hass, e, data, {f"i{i}": {"left": 0, "top": 0} for i in range(129)})
    assert LAYOUT not in e.options


async def test_untouched_half_pixel_axis_keeps_original_rounding(hass, tmp_path):
    e = await entry(hass, tmp_path)
    path = tmp_path / "s.yaml"
    path.write_text(path.read_text().replace("width: 100", "width: 4096"))
    path = tmp_path / "layers.yaml"
    path.write_text(
        path.read_text().replace("left: 20, top: 10", "left: 15.5, top: 10")
    )
    await hass.config_entries.async_reload(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    data = await get(hass, e)
    await save(hass, e, data, {"room": {"left": data["layers"][0]["left"], "top": 60}})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.editor_positions["room"]["left"] == 15.5
    im = Image.open(BytesIO(e.runtime_data.data.content)).convert("RGBA")
    assert im.getpixel((10, 30)) == (255, 0, 0, 255)
    assert im.getpixel((20, 30))[3] == 0


async def preview(hass, e, data, layouts):
    return await handle_editor(
        hass,
        {
            "action": "preview",
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "expected_state_revision": data["state_revision"],
            "layouts": layouts,
        },
    )


async def test_draft_preview_pixels_without_any_saved_or_live_mutation(hass, tmp_path):
    from base64 import b64decode

    e = await entry(hass, tmp_path)
    c = e.runtime_data
    data = await get(hass, e)
    frame, snapshot = c.data, deepcopy(c.editor_snapshot)
    key = c.renderer._key
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    result = await preview(hass, e, data, {"room": {"left": 80, "top": 80}})
    image = Image.open(BytesIO(b64decode(result["png"])))
    assert image.format == "PNG" and not getattr(image, "is_animated", False)
    assert image.getpixel((80, 40)) == (255, 0, 0, 255)
    assert image.getpixel((20, 10))[3] == 0
    assert image.getpixel((10, 44))[3] == 255  # Moving root sampled at start.
    assert result["width"] == 100 and result["height"] == 50
    assert c.data is frame and c.renderer._key == key
    assert c.editor_snapshot == snapshot and LAYOUT not in e.options
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == before
    with pytest.raises(HomeAssistantError, match="busy"):
        await preview(hass, e, data, {})


async def test_draft_reset_uses_yaml_not_saved_override(hass, tmp_path):
    from base64 import b64decode

    e = await entry(hass, tmp_path)
    await save(hass, e, await get(hass, e), {"room": {"left": 80, "top": 80}})
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await preview(hass, e, await get(hass, e), {})
    image = Image.open(BytesIO(b64decode(result["png"])))
    assert image.getpixel((20, 10)) == (255, 0, 0, 255)
    assert e.options[LAYOUT]["layers"]["room"]["left"] == 80


@pytest.mark.parametrize("identifier", ["hidden", "moving", "child", "missing"])
async def test_preview_rejects_same_invalid_targets_as_save(hass, tmp_path, identifier):
    e = await entry(hass, tmp_path)
    with pytest.raises(HomeAssistantError):
        await preview(
            hass, e, await get(hass, e), {identifier: {"left": 10, "top": 20}}
        )
    assert not e.runtime_data._editor_preview_busy and LAYOUT not in e.options


async def test_preview_state_and_source_freshness(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    data["state_revision"] = -1
    with pytest.raises(HomeAssistantError, match="state changed"):
        await preview(hass, e, data, {})
    e.runtime_data._editor_preview_at = 0
    data = await get(hass, e)
    path = tmp_path / "layers.yaml"
    path.write_text(path.read_text().replace("fill: red", "fill: blue"))
    with pytest.raises(HomeAssistantError, match="changed"):
        await preview(hass, e, data, {})


async def test_preview_rejects_superseded_worker_result(hass, tmp_path):
    from custom_components.image_compositor.editor import render_preview

    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    c = e.runtime_data

    def changed(*args):
        result = render_preview(*args)
        c._state_revision += 1
        return result

    with patch(
        "custom_components.image_compositor.editor.render_preview", side_effect=changed
    ):
        with pytest.raises(HomeAssistantError, match="during preview"):
            await preview(hass, e, data, {})
    assert not c._editor_preview_busy and LAYOUT not in e.options


async def test_draft_resolution_bounded_and_non_looping_animation(hass, tmp_path):
    from base64 import b64decode

    e = await entry(hass, tmp_path)
    path = tmp_path / "s.yaml"
    path.write_text(
        path.read_text()
        .replace("width: 100, height: 50", "width: 2000, height: 1000")
        .replace("fps: 2", "fps: 2, loop: false")
    )
    await hass.config_entries.async_reload(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await preview(hass, e, await get(hass, e), {})
    image = Image.open(BytesIO(b64decode(result["png"])))
    assert image.size == (1024, 512) and image.format == "PNG"
    assert len(b64decode(result["png"])) <= 6 * 1024 * 1024


async def test_preview_samples_sequences_imports_svg_and_groups_once(hass, tmp_path):
    from base64 import b64decode

    Image.new("RGBA", (2, 2), "red").save(tmp_path / "red.png")
    Image.new("RGBA", (2, 2), "blue").save(tmp_path / "blue.png")
    Image.new("RGBA", (2, 2), "green").save(
        tmp_path / "clip.gif",
        save_all=True,
        append_images=[Image.new("RGBA", (2, 2), "yellow")],
        duration=500,
        loop=0,
    )
    (tmp_path / "icon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="2" height="2">'
        '<rect id="r" width="2" height="2" fill="red"/></svg>'
    )
    e = await entry(
        hass,
        tmp_path,
        """
- id: pictures
  frames: [red.png, blue.png]
  sequence: {reverse: true}
  layout: {left: 60, top: 0, width: 2, anchor: top_left}
- id: imported
  animated_source: clip.gif
  layout: {left: 65, top: 0, width: 2, anchor: top_left}
- id: svg
  source: icon.svg
  svg_elements:
    r: {animate: {fill: {from: '#00ff00', to: '#0000ff'}}}
  layout: {left: 70, top: 0, width: 2, anchor: top_left}
""",
    )
    c = e.runtime_data
    original = c.data
    result = await preview(
        hass, e, await get(hass, e), {"group": {"left": 95, "top": 50}}
    )
    image = Image.open(BytesIO(b64decode(result["png"])))
    assert image.getpixel((60, 0)) == (0, 0, 255, 255)  # Reverse sequence starts blue.
    assert image.getpixel((65, 0)) == (0, 128, 0, 255)  # First playable GIF frame.
    assert image.getpixel((70, 0)) == (0, 255, 0, 255)  # Initial SVG paint sample.
    assert image.getpixel((94, 24))[3] == 255  # Whole group moved.
    assert c.data is original and original.frame_durations_ms == (500, 500)


async def source_call(hass, e, action, **kwargs):
    return await handle_editor(
        hass, {"action": action, "entry_id": e.entry_id, **kwargs}
    )


async def test_source_include_edit_validation_backup_and_reload(hass, tmp_path):
    e = await entry(hass, tmp_path)
    sources = await source_call(hass, e, "sources")
    assert set(sources["files"]) == {"s.yaml", "layers.yaml"}
    raw = (tmp_path / "layers.yaml").read_bytes()
    args = {
        "filename": "layers.yaml",
        "text": raw.decode().replace("fill: red", "fill: blue"),
        "source_revision": sources["source_revision"],
        "settings_revision": sources["settings_revision"],
    }
    assert (await source_call(hass, e, "validate_source", **args))["valid"]
    assert (tmp_path / "layers.yaml").read_bytes() == raw
    result = await source_call(hass, e, "save_source", **args)
    assert (tmp_path / result["backup"]).read_bytes() == raw
    assert (tmp_path / result["backup"]).stat().st_mode & 0o777 == 0o600
    await hass.async_block_till_done(wait_background_tasks=True)
    image = Image.open(BytesIO(e.runtime_data.data.content))
    assert image.getpixel((20, 10)) == (0, 0, 255, 255)
    assert (tmp_path / "s.yaml").read_text().startswith("# Preserve this comment")
    with pytest.raises(ValueError, match="changed"):
        await source_call(hass, e, "save_source", **args)


async def test_source_invalid_proposals_never_write_and_broken_source_repair(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    data = await source_call(hass, e, "sources")
    args = {
        "filename": "s.yaml",
        "text": "invalid: true",
        "source_revision": data["source_revision"],
        "settings_revision": data["settings_revision"],
    }
    original = (tmp_path / "s.yaml").read_bytes()
    with pytest.raises((ValueError, vol.Invalid)):
        await source_call(hass, e, "save_source", **args)
    assert (tmp_path / "s.yaml").read_bytes() == original
    assert not list(tmp_path.glob(".*.bak"))
    (tmp_path / "s.yaml").write_text("layers: [broken")
    broken = await source_call(hass, e, "sources")
    assert broken["error"] and "s.yaml" in broken["files"]
    args.update(text=original.decode(), source_revision=broken["source_revision"])
    await source_call(hass, e, "save_source", **args)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.last_update_success


@pytest.mark.parametrize(
    "name",
    ["../secrets.yaml", "secrets.yaml", "unrelated.yaml", ".storage/core.config"],
)
async def test_source_editor_rejects_non_graph_files(hass, tmp_path, name):
    e = await entry(hass, tmp_path)
    data = await source_call(hass, e, "sources")
    with pytest.raises(ValueError, match="include graph"):
        await source_call(
            hass,
            e,
            "save_source",
            filename=name,
            text="version: 1",
            source_revision=data["source_revision"],
            settings_revision=data["settings_revision"],
        )


async def test_source_editor_jinja_syntax_and_stale_settings_rejected(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await source_call(hass, e, "sources")
    args = {
        "filename": "layers.yaml",
        "text": data["files"]["layers.yaml"].replace("{{ 20 }}", "{{ invalid( }}"),
        "source_revision": data["source_revision"],
        "settings_revision": data["settings_revision"],
    }
    with pytest.raises(HomeAssistantError):
        await source_call(hass, e, "save_source", **args)
    args["settings_revision"] = "stale"
    with pytest.raises(HomeAssistantError, match="Settings changed"):
        await source_call(hass, e, "save_source", **args)
    assert not list(tmp_path.glob(".*.bak"))


@pytest.mark.parametrize("blocked", ["readonly", "backups"])
async def test_source_saves_refuse_readonly_and_backup_overflow(
    hass, tmp_path, blocked
):
    e = await entry(hass, tmp_path)
    data = await source_call(hass, e, "sources")
    path = tmp_path / "layers.yaml"
    original = path.read_bytes()
    if blocked == "readonly":
        path.chmod(0o444)
    else:
        for index in range(20):
            (tmp_path / f".layers.yaml.image-compositor-{index}.bak").write_bytes(
                b"old"
            )
    try:
        with pytest.raises(ValueError, match="read-only|20 YAML backups"):
            await source_call(
                hass,
                e,
                "save_source",
                filename="layers.yaml",
                text=original.decode() + "\n# proposed",
                source_revision=data["source_revision"],
                settings_revision=data["settings_revision"],
            )
        assert path.read_bytes() == original
    finally:
        path.chmod(0o644)


async def test_source_reader_never_exposes_secret_include(hass, tmp_path):
    e = await entry(hass, tmp_path)
    (tmp_path / "secrets.yaml").write_text("sensitive_value: do-not-expose")
    path = tmp_path / "s.yaml"
    path.write_text(path.read_text().replace("layers.yaml", "secrets.yaml"))
    data = await source_call(hass, e, "sources")
    assert data["error"] and "secrets.yaml" not in data["files"]
    assert "do-not-expose" not in repr(data)


async def property_action(hass, e, action, identifier, properties=None, **extra):
    e.runtime_data._editor_preview_at = 0
    data = await get(hass, e)
    return await handle_editor(
        hass,
        {
            "action": action,
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "layer_id": identifier,
            **({"properties": properties} if properties is not None else {}),
            **extra,
        },
    )


INSPECTOR_LAYER = """
- id: inspector
  variables: {room_x: 58, room_y: 40}
  shape: rectangle
  shape_style: {width: 4, height: 4, fill: lime}
  layout: {left: "{{ room_x ~ '%' }}", top: "{{ room_y ~ '%' }}"}
"""


async def test_inspector_constant_jinja_preview_save_and_reset(hass, tmp_path):
    from base64 import b64decode

    from custom_components.image_compositor.layout_editor import PROPERTIES

    e = await entry(hass, tmp_path, INSPECTOR_LAYER)
    c = e.runtime_data
    before = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    original_frame, snapshot = c.data, deepcopy(c.editor_snapshot)
    options = deepcopy(dict(e.options))
    layer = next(x for x in (await get(hass, e))["layers"] if x["id"] == "inspector")
    assert layer["properties_editable"] and not layer["editable"]
    assert layer["properties"]["left"] == "{{ room_x ~ '%' }}"
    props = {
        "left": "{{ room_x ~ '%' }}",
        "top": "{{ room_y ~ '%' }}",
        "variables": {"room_x": 80, "room_y": 60},
    }
    result = await property_action(hass, e, "preview_properties", "inspector", props)
    image = Image.open(BytesIO(b64decode(result["png"])))
    assert image.getpixel((80, 30)) == (0, 255, 0, 255)
    assert c.data is original_frame and c.editor_snapshot == snapshot
    assert dict(e.options) == options
    await property_action(hass, e, "save_properties", "inspector", props)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[PROPERTIES]["layers"]["inspector"] == props
    assert e.runtime_data.editor_positions["inspector"]["left"] == "80%"
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == before
    await property_action(
        hass, e, "save_properties", "inspector", reset_properties=True
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.editor_positions["inspector"]["left"] == "58%"
    assert not e.options[PROPERTIES]["layers"]


async def test_inspector_state_dependency_and_scene_binding(hass, tmp_path):
    from custom_components.image_compositor.layout_editor import property_overrides

    e = await entry(hass, tmp_path, INSPECTOR_LAYER)
    hass.states.async_set("sensor.editor_x", "60")
    props = {"left": "{{ states('sensor.editor_x') | float }}%", "top": "40%"}
    await property_action(hass, e, "save_properties", "inspector", props)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "sensor.editor_x" in e.runtime_data._dependencies.entities
    hass.states.async_set("sensor.editor_x", "70")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.editor_positions["inspector"]["left"] == "70.0%"
    bound = SimpleNamespace(
        data={**e.data, "scene_file": "other.yaml"}, options=e.options
    )
    assert property_overrides(bound) == {}


@pytest.mark.parametrize(
    "props",
    [
        {"left": "{{ broken"},
        {"left": "{{ not_defined }}"},
        {"left": "not-a-coordinate"},
        {"left": float("inf")},
        {"variables": {"bad": float("nan")}},
        {"unknown": "value"},
        {"left": "x" * 65537},
    ],
)
async def test_inspector_invalid_never_saves(hass, tmp_path, props):
    e = await entry(hass, tmp_path, INSPECTOR_LAYER)
    before = deepcopy(dict(e.options))
    frame = e.runtime_data.data
    with pytest.raises((HomeAssistantError, ValueError, vol.Invalid)):
        await property_action(hass, e, "save_properties", "inspector", props)
    assert dict(e.options) == before
    assert e.runtime_data.data is frame


@pytest.mark.parametrize("identifier", ["missing"])
async def test_inspector_rejects_unknown_nested_animated_roots(
    hass, tmp_path, identifier
):
    e = await entry(hass, tmp_path)
    with pytest.raises(HomeAssistantError):
        await property_action(hass, e, "save_properties", identifier, {"left": "10%"})


async def test_inspector_removes_only_selected_numeric_override(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    await save(
        hass,
        e,
        data,
        {"room": {"left": 30, "top": 20}, "group": {"left": 80, "top": 80}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    await property_action(
        hass, e, "save_properties", "room", {"left": "70%", "top": "50%"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "room" not in e.options[LAYOUT]["layers"]
    assert "group" in e.options[LAYOUT]["layers"]
    assert e.runtime_data.editor_positions["room"]["left"] == "70%"


async def test_inspector_stale_revision_and_missing_payload_rejected(hass, tmp_path):
    e = await entry(hass, tmp_path)
    with pytest.raises(HomeAssistantError, match="Explicit"):
        await property_action(hass, e, "save_properties", "room")
    with pytest.raises(HomeAssistantError, match="changed"):
        await property_action(
            hass, e, "save_properties", "room", {}, expected_revision="old"
        )
    data = await get(hass, e)
    (tmp_path / "layers.yaml").write_text(
        (tmp_path / "layers.yaml").read_text().replace("left: 20", "left: 21")
    )
    e.runtime_data._editor_preview_at = 0
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(
            hass,
            {
                "action": "save_properties",
                "entry_id": e.entry_id,
                "layer_id": "room",
                "expected_revision": data["revision"],
                "properties": {},
            },
        )


async def test_inspector_redacts_private_expressions(hass, tmp_path):
    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    e = await entry(hass, tmp_path)
    await property_action(
        hass, e, "save_properties", "room", {"variables": {"private": "sensor.secret"}}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    data = await async_get_config_entry_diagnostics(hass, e)
    assert "sensor.secret" not in str(data)
    assert data["editor_property_override_count"] == 1


async def test_inspector_rejects_new_dependency_change_during_worker(hass, tmp_path):
    import asyncio
    from threading import Event

    from custom_components.image_compositor import editor as module

    e = await entry(hass, tmp_path)
    hass.states.async_set("sensor.new_position", "20")
    entered, finish = Event(), Event()
    original = module.render_preview

    def delayed(*args):
        entered.set()
        assert finish.wait(5)
        return original(*args)

    before = deepcopy(dict(e.options))
    with patch.object(module, "render_preview", delayed):
        task = hass.async_create_task(
            property_action(
                hass,
                e,
                "save_properties",
                "room",
                {"left": "{{ states('sensor.new_position') | float }}%"},
            )
        )
        try:
            for _ in range(100):
                if entered.is_set():
                    break
                await asyncio.sleep(0.01)
            assert entered.is_set()
            hass.states.async_set("sensor.new_position", "80")
        finally:
            finish.set()
        with pytest.raises(HomeAssistantError, match="changed"):
            await task
    assert dict(e.options) == before


async def test_inspector_can_repair_runtime_template_error(hass, tmp_path):
    e = await entry(hass, tmp_path)
    hass.states.async_set("sensor.position", "30")
    await property_action(
        hass,
        e,
        "save_properties",
        "room",
        {"left": "{{ states('sensor.position') | float }}%"},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_set("sensor.position", "not-a-number")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not e.runtime_data.last_update_success
    assert not (await get(hass, e))["ready"]
    await property_action(hass, e, "save_properties", "room", reset_properties=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.last_update_success
    assert e.runtime_data.editor_positions["room"]["left"] == 20


async def test_inspector_with_compiled_jinja_conditions_and_group(hass, tmp_path):
    extra = INSPECTOR_LAYER.replace(
        "  variables: {room_x: 58, room_y: 40}",
        "  conditions: [{condition: template, "
        "value_template: \"{{ is_state('light.visible', 'on') }}\"}]\n"
        "  variables: {room_x: 58, room_y: 40}",
    )
    e = await entry(hass, tmp_path, extra)
    hass.states.async_set("light.visible", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    await property_action(
        hass, e, "preview_properties", "inspector", {"variables": {"room_x": 70}}
    )
    await property_action(
        hass, e, "save_properties", "inspector", {"variables": {"room_x": 70}}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.last_update_success
    assert e.runtime_data.editor_positions["inspector"]["left"] == "70%"
    hass.states.async_set("light.visible", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "inspector" not in e.runtime_data.editor_positions


async def test_object_tree_contains_real_groups_and_readonly_child_properties(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    tree = {node["id"]: node for node in data["object_tree"]}
    assert list(tree) == [layer["id"] for layer in data["layers"]]
    group = tree["group"]
    assert group["kind"] == "group" and not group["nested"]
    assert len(group["children"]) == 1
    child = group["children"][0]
    assert child["id"] == "child"
    assert child["nested"] and child["root_id"] == "group"
    assert child["kind"] == "shape" and child["children"] == []
    assert isinstance(child["fields"]["conditions"], list)
    assert child["coordinate_space"] == {"width": 2, "height": 2}
    assert set(child["properties"]) == {"left", "top", "variables"}
    assert child["properties_editable"]
    await property_action(hass, e, "save_properties", child["id"], {"left": "20%"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (
        e.runtime_data.scene["layers"][-1]["group"]["layers"][0]["layout"]["left"]
        == "20%"
    )


async def source_preview(hass, e, filename, text, **extra):
    e.runtime_data._editor_preview_at = 0
    sources = await handle_editor(hass, {"action": "sources", "entry_id": e.entry_id})
    return await handle_editor(
        hass,
        {
            "action": "preview_source",
            "entry_id": e.entry_id,
            "filename": filename,
            "text": text,
            "source_revision": sources["source_revision"],
            "settings_revision": sources["settings_revision"],
            **extra,
        },
    )


def preview_image(result):
    from base64 import b64decode

    return Image.open(BytesIO(b64decode(result["png"])))


async def test_yaml_draft_include_isolation_and_canvas(hass, tmp_path):
    e = await entry(hass, tmp_path)
    c = e.runtime_data
    files = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    options = deepcopy(dict(e.options))
    live = (c.data, c.renderer, c.scene, c.editor_snapshot)
    result = await source_preview(
        hass,
        e,
        "layers.yaml",
        files["layers.yaml"].decode().replace("fill: red", "fill: blue"),
    )
    assert preview_image(result).getpixel((20, 10)) == (0, 0, 255, 255)
    assert result["canvas"]["width"] == 100 and result["width"] == 100
    assert result["apply_saved_overrides"] is True
    assert all(
        a is b for a, b in zip(live, (c.data, c.renderer, c.scene, c.editor_snapshot))
    )
    assert dict(e.options) == options
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files
    assert not list(tmp_path.glob(".*.bak"))
    changed = files["s.yaml"].decode().replace("width: 100", "width: 200")
    result = await source_preview(hass, e, "s.yaml", changed)
    assert result["canvas"]["width"] == 200
    assert preview_image(result).size == (200, 50)


async def test_yaml_preview_optional_saved_positions_and_properties(hass, tmp_path):
    e = await entry(hass, tmp_path)
    from custom_components.image_compositor.layout_editor import PROPERTIES

    hass.config_entries.async_update_entry(
        e,
        options={
            **e.options,
            LAYOUT: {
                "scene_file": "s.yaml",
                "layers": {"room": {"left": 80, "top": 80}},
            },
            PROPERTIES: {
                "scene_file": "s.yaml",
                "layers": {"room": {"left": "50%", "top": "50%", "variables": {}}},
            },
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    live = e.runtime_data.data
    text = (tmp_path / "layers.yaml").read_text()
    result = await source_preview(hass, e, "layers.yaml", text)
    assert result["position_override_count"] == result["property_override_count"] == 1
    assert preview_image(result).getpixel((80, 40)) == (255, 0, 0, 255)
    result = await source_preview(
        hass, e, "layers.yaml", text, apply_saved_overrides=False
    )
    assert result["position_override_count"] == result["property_override_count"] == 0
    assert preview_image(result).getpixel((20, 10)) == (255, 0, 0, 255)
    assert e.runtime_data.data is live


@pytest.mark.parametrize(
    "text",
    [
        "version: 1\ncanvas: {width: -1, height: 50}\nlayers: []",
        (
            "version: 1\ncanvas: {width: 100, height: 50}\n"
            'layers: [{id: bad, text: "{{ broken( }}}"}]'
        ),
        (
            "version: 1\ncanvas: {width: 100, height: 50}\n"
            "layers: [{id: bad, source: missing.png}]"
        ),
    ],
)
async def test_yaml_preview_invalid_draft_never_changes_live(hass, tmp_path, text):
    e = await entry(hass, tmp_path)
    before = e.runtime_data.data
    files = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    with pytest.raises((ValueError, HomeAssistantError, vol.Invalid)):
        await source_preview(hass, e, "s.yaml", text)
    assert e.runtime_data.data is before
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files
    assert not e.runtime_data._editor_preview_busy


async def test_yaml_preview_repairs_broken_scene_only_in_memory(hass, tmp_path):
    e = await entry(hass, tmp_path)
    path = tmp_path / "s.yaml"
    good = path.read_text()
    path.write_text("version: [broken")
    e.runtime_data.reload_scene = True
    await e.runtime_data.async_refresh()
    assert not e.runtime_data.last_update_success
    result = await source_preview(hass, e, "s.yaml", good)
    assert preview_image(result).getpixel((20, 10)) == (255, 0, 0, 255)
    assert path.read_text() == "version: [broken"
    assert not e.runtime_data.last_update_success


@pytest.mark.parametrize(
    "extra",
    [
        {"source_revision": "old"},
        {"settings_revision": "old"},
        {"filename": "outside.yaml"},
        {"filename": "../outside.yaml"},
        {"filename": "secrets.yaml"},
    ],
)
async def test_yaml_preview_rejects_stale_or_outside_files(hass, tmp_path, extra):
    e = await entry(hass, tmp_path)
    with pytest.raises((ValueError, HomeAssistantError)):
        await source_preview(
            hass,
            e,
            extra.get("filename", "s.yaml"),
            (tmp_path / "s.yaml").read_text(),
            **{k: v for k, v in extra.items() if k != "filename"},
        )


@pytest.mark.parametrize(
    "kind",
    [
        "state",
        "template",
        "same_state",
        "new_include",
        "source",
        "settings",
        "unrelated",
    ],
)
async def test_yaml_preview_worker_freshness_checks(hass, tmp_path, kind):
    import asyncio
    from threading import Event

    from custom_components.image_compositor import editor as module

    e = await entry(hass, tmp_path)
    (tmp_path / "new.yaml").write_text("- id: fresh\n  text: Fresh\n")
    hass.states.async_set("light.new_draft", "on")
    candidate = (
        "version: 1\ncanvas: {width: 100, height: 50}\nlayers: !include new.yaml\n"
    )
    if kind in ("state", "same_state"):
        candidate = (
            "version: 1\ncanvas: {width: 100, height: 50}\nlayers: [{id: new, "
            "text: hello, conditions: [{condition: state, "
            "entity_id: light.new_draft, state: 'on'}]}]"
        )
    elif kind == "template":
        candidate = (
            "version: 1\ncanvas: {width: 100, height: 50}\n"
            "layers: [{id: new, text: \"{{ states('light.new_draft') }}\"}]"
        )
    entered, finish = Event(), Event()
    original = module.render_preview

    def delayed(*args):
        entered.set()
        assert finish.wait(5)
        return original(*args)

    with patch.object(module, "render_preview", delayed):
        task = hass.async_create_task(source_preview(hass, e, "s.yaml", candidate))
        try:
            for _ in range(100):
                if entered.is_set():
                    break
                await asyncio.sleep(0.01)
            if task.done():
                await task
            assert entered.is_set()
            if kind in ("state", "template"):
                hass.states.async_set("light.new_draft", "off")
            elif kind == "same_state":
                hass.states.async_set("light.new_draft", "on", force_update=True)
            elif kind == "new_include":
                (tmp_path / "new.yaml").write_text("- id: fresh\n  text: Changed\n")
            elif kind == "source":
                (tmp_path / "layers.yaml").write_text("[]\n")
            elif kind == "settings":
                # Avoid scheduling a helper reload while testing an in-flight request.
                object.__setattr__(e, "options", {**e.options, "quality": 80})
            else:
                e.runtime_data._state_revision += 1
                hass.states.async_set("sensor.unrelated", "99")
        finally:
            finish.set()
        if kind == "unrelated":
            assert (await task)["width"] == 100
        else:
            with pytest.raises((HomeAssistantError, ValueError), match="changed"):
                await task


async def test_yaml_preview_shared_busy_and_rate_guard(hass, tmp_path):
    e = await entry(hass, tmp_path)
    c = e.runtime_data
    c._editor_preview_busy = True
    with pytest.raises(HomeAssistantError, match="busy"):
        await handle_editor(hass, {"action": "preview_source", "entry_id": e.entry_id})
    c._editor_preview_busy = False
    await source_preview(hass, e, "layers.yaml", (tmp_path / "layers.yaml").read_text())
    with pytest.raises(HomeAssistantError, match="busy"):
        await handle_editor(hass, {"action": "preview", "entry_id": e.entry_id})


async def test_yaml_preview_availability_gate_and_first_animation_sample(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    hass.config_entries.async_update_entry(
        e, options={**e.options, "availability_template": "{{ false }}"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    c = e.runtime_data
    before = c.data
    candidate = (
        "version: 1\ncanvas: {width: 1600, height: 800}\n"
        "animation: {duration: 2, fps: 24}\nlayers:\n"
        "- id: animated\n  shape: rectangle\n"
        "  shape_style: {width: 50, height: 50, fill: blue}\n"
        "  layout: {top: 100}\n  animate: {left: {from: 100, to: 500}}\n"
    )
    result = await source_preview(hass, e, "s.yaml", candidate)
    image = preview_image(result)
    assert image.size == (1024, 512)
    assert image.n_frames == 1
    assert image.getpixel((64, 64)) == (0, 0, 255, 255)
    assert image.getpixel((320, 64))[3] == 0
    assert c.data is before and not c.scene_available
    assert e.options["availability_template"] == "{{ false }}"


async def test_override_manager_auth_settings_guards_and_surgical_removal(
    hass, tmp_path
):
    from custom_components.image_compositor.layout_editor import PROPERTIES

    e = await entry(hass, tmp_path)
    hass.config_entries.async_update_entry(
        e,
        options={
            **e.options,
            LAYOUT: {
                "scene_file": "s.yaml",
                "layers": {
                    "room": {"left": 80, "top": 80},
                    "group": {"left": 90, "top": 10},
                },
            },
            PROPERTIES: {
                "scene_file": "s.yaml",
                "layers": {"room": {"left": "50%", "top": "50%"}},
            },
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    sources = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    options = deepcopy(dict(e.options))
    live = e.runtime_data.data
    data = await handle_editor(hass, {"action": "overrides", "entry_id": e.entry_id})
    assert data["groups"][0]["total"] == 2
    assert dict(e.options) == options and e.runtime_data.data is live
    msg = {
        "action": "remove_overrides",
        "entry_id": e.entry_id,
        "settings_revision": data["settings_revision"],
        "override_targets": [{"kind": "position", "layer_id": "room"}],
    }
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(hass, {**msg, "settings_revision": "old"})
    assert (await handle_editor(hass, msg))["saved"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[LAYOUT]["layers"] == {"group": options[LAYOUT]["layers"]["group"]}
    assert e.options[PROPERTIES] == options[PROPERTIES]
    assert e.options["quality"] == 85
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(hass, msg)
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == sources
    assert not list(tmp_path.glob(".*.bak"))


async def test_override_manager_can_clear_inactive_malformed_storage_when_yaml_broken(
    hass, tmp_path
):
    from custom_components.image_compositor.layout_editor import PROPERTIES

    e = await entry(hass, tmp_path)
    object.__setattr__(
        e,
        "options",
        {
            **e.options,
            LAYOUT: "bad",
            PROPERTIES: {
                "scene_file": "old.yaml",
                "layers": {"gone": {"left": "{{ bad }}"}},
            },
        },
    )
    (tmp_path / "s.yaml").write_text("version: [broken")
    e.runtime_data.reload_scene = True
    await e.runtime_data.async_refresh()
    data = await handle_editor(hass, {"action": "overrides", "entry_id": e.entry_id})
    assert data["groups"][0]["problem"]
    result = await handle_editor(
        hass,
        {
            "action": "remove_overrides",
            "entry_id": e.entry_id,
            "settings_revision": data["settings_revision"],
            "clear_override_kinds": ["position", "properties"],
        },
    )
    assert result["saved"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert LAYOUT not in e.options and PROPERTIES not in e.options
    assert not e.runtime_data.last_update_success
    assert (tmp_path / "s.yaml").read_text() == "version: [broken"


async def test_override_manager_requires_explicit_payload_and_preserves_other_settings(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    data = await handle_editor(hass, {"action": "overrides", "entry_id": e.entry_id})
    before = deepcopy(dict(e.options))
    with pytest.raises(ValueError, match="explicitly"):
        await handle_editor(
            hass,
            {
                "action": "remove_overrides",
                "entry_id": e.entry_id,
                "settings_revision": data["settings_revision"],
            },
        )
    assert dict(e.options) == before
    hass.config_entries.async_update_entry(e, options={**e.options, ENABLED: False})
    with pytest.raises(HomeAssistantError, match="No matching"):
        await handle_editor(hass, {"action": "overrides", "entry_id": e.entry_id})


async def test_nested_full_property_preview_save_restore_and_parent_scope(
    hass, tmp_path
):
    from custom_components.image_compositor.layout_editor import PROPERTIES

    e = await entry(hass, tmp_path)
    files = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    await save(hass, e, await get(hass, e), {"room": {"left": 80, "top": 80}})
    await hass.async_block_till_done(wait_background_tasks=True)
    await property_action(
        hass,
        e,
        "save_properties",
        "group",
        {"fields": {"group": {"width": 20, "height": 10}, "variables": {"x": 25}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    before = e.runtime_data.data
    patch = {
        "left": "{{ x }}%",
        "fields": {
            "shape_style": {"fill": "blue", "width": 2, "height": 2},
            "opacity": "{{ 1 }}",
        },
    }
    preview = await property_action(hass, e, "preview_properties", "child", patch)
    assert preview_image(preview).getpixel((85, 5)) == (0, 0, 255, 255)
    assert preview["local_positions"]["child"] == {"left": 25, "top": 50}
    assert e.runtime_data.data is before
    await property_action(hass, e, "save_properties", "child", patch)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert Image.open(BytesIO(e.runtime_data.data.content)).getpixel((85, 5)) == (
        0,
        0,
        255,
        255,
    )
    assert e.options[LAYOUT]["layers"] == {"room": {"left": 80, "top": 80}}
    data = await get(hass, e)
    child = data["object_tree"][-1]["children"][0]
    assert child["properties_editable"] and child["property_override"]
    assert child["coordinate_space"] == {"width": 20, "height": 10}
    assert (
        child["property_patch"] == patch
        and child["source_fields"]["shape_style"]["fill"] == "#ffffff"
    )
    await property_action(hass, e, "save_properties", "child", reset_properties=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (
        "child" not in e.options[PROPERTIES]["layers"]
        and "group" in e.options[PROPERTIES]["layers"]
    )
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files


async def test_full_properties_template_children_are_instance_specific(hass, tmp_path):
    e = await entry(hass, tmp_path)
    (tmp_path / "s.yaml").write_text("""version: 1
canvas: {width: 100, height: 50}
templates:
  badge:
    layer:
      group:
        width: 10
        height: 10
        layers:
          - {id: dot, shape: rectangle, shape_style: {width: 4, height: 4, fill: red}}
layers:
  - {id: first, template: badge, layout: {left: 20, top: 20}}
  - {id: second, template: badge, layout: {left: 70, top: 20}}
""")
    e.runtime_data.reload_scene = True
    await e.runtime_data.async_refresh()
    before = (tmp_path / "s.yaml").read_bytes()
    await property_action(
        hass,
        e,
        "save_properties",
        "first/dot",
        {"fields": {"shape_style": {"fill": "blue"}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    im = Image.open(BytesIO(e.runtime_data.data.content))
    assert im.getpixel((20, 20)) == (0, 0, 255, 255) and im.getpixel((70, 20)) == (
        255,
        0,
        0,
        255,
    )
    assert (tmp_path / "s.yaml").read_bytes() == before


async def test_nested_conditions_animation_and_dependencies_update(hass, tmp_path):
    import json

    e = await entry(hass, tmp_path)
    hass.states.async_set("light.new_child", "on")
    patch = {
        "fields": {
            "conditions": [
                {
                    "condition": "template",
                    "value_template": "{{ is_state('light.new_child', 'on') }}",
                }
            ],
            "animate": {"opacity": {"from": 1, "to": 0}},
            "shape_style": {"fill": "blue"},
        }
    }
    await property_action(hass, e, "save_properties", "child", patch)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "light.new_child" in e.runtime_data._dependencies.entities
    data = await get(hass, e)
    assert "light.new_child" in json.dumps(data)
    assert data["object_tree"][-1]["children"][0]["fields"]["conditions"][0][
        "value_template"
    ].startswith("{{")
    hass.states.async_set("light.new_child", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not e.runtime_data.editor_snapshot["layers"][-1]["group"]["layers"]
    assert e.runtime_data.last_update_success


@pytest.mark.parametrize(
    "patch",
    [
        {"fields": {"shape_style": {"fill": "not-a-color"}}},
        {"fields": {"layout": None}},
        {"fields": {"unknown": 1}},
        {
            "fields": {"source": "https://unsafe.example/pic.png"},
            "unset": [["shape"], ["shape_style"]],
        },
        {"fields": {"group": {"width": 0}}},
        {"fields": {"conditions": [{"condition": "invalid"}]}},
        {"fields": {"animate": {"opacity": {"from": 2, "to": 0}}}},
    ],
)
async def test_invalid_full_properties_never_write_or_mutate_live(
    hass, tmp_path, patch
):
    e = await entry(hass, tmp_path)
    options = deepcopy(dict(e.options))
    frame = e.runtime_data.data
    with pytest.raises((HomeAssistantError, ValueError, vol.Invalid)):
        await property_action(hass, e, "save_properties", "child", patch)
    assert dict(e.options) == options and e.runtime_data.data is frame


async def test_moving_targets_are_editable_without_enabling_drag(hass, tmp_path):
    e = await entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "moving",
        {
            "fields": {
                "animate": {"left": {"from": 15, "to": 25}},
                "shape_style": {"fill": "blue"},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    layer = next(n for n in (await get(hass, e))["layers"] if n["id"] == "moving")
    assert layer["properties_editable"] and not layer["editable"]
    assert layer["fields"]["animate"]["left"]["from"] == 15


async def test_property_display_budget_does_not_publish_huge_layer_fields(
    hass, tmp_path
):
    import json

    e = await entry(hass, tmp_path, "- id: verbose\n  text: '" + "X" * 35000 + "'\n")
    data = await get(hass, e)
    layer = next(n for n in data["layers"] if n["id"] == "verbose")
    assert (
        not layer["properties_editable"]
        and "field_error" in layer
        and "fields" not in layer
    )
    assert len(json.dumps(data)) < 50000


async def test_full_nested_patches_are_used_by_yaml_preview_and_redacted_diagnostics(
    hass, tmp_path
):
    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    e = await entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {
            "fields": {
                "shape_style": {"fill": "blue", "width": 2, "height": 2},
                "variables": {"private": "sensor.private_value"},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    text = (tmp_path / "layers.yaml").read_text() + "\n# draft unchanged\n"
    result = await source_preview(hass, e, "layers.yaml", text)
    assert preview_image(result).getpixel((89, 4)) == (0, 0, 255, 255)
    result = await source_preview(
        hass, e, "layers.yaml", text, apply_saved_overrides=False
    )
    assert preview_image(result).getpixel((89, 4)) == (255, 255, 255, 255)
    diagnostics = await async_get_config_entry_diagnostics(hass, e)
    assert "sensor.private_value" not in str(diagnostics)
    assert diagnostics["editor_property_override_count"] == 1


async def test_measured_root_geometry_and_dynamic_handle_eligibility(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    roots = {n["id"]: n for n in data["layers"]}
    assert roots["room"]["geometry"] == {
        "left": 15,
        "top": 5,
        "width": 10,
        "height": 10,
        "rotation": 0,
        "native": True,
    }
    assert roots["room"]["transform_editable"]
    assert (
        not roots["template"]["transform_editable"]
        and not roots["moving"]["transform_editable"]
    )
    assert roots["hidden"]["geometry"] is None
    assert data["object_tree"][-1]["children"][0]["geometry"]["width"] == 1
    assert data["object_tree"][-1]["children"][0]["transform_editable"]
    await property_action(
        hass,
        e,
        "save_properties",
        "room",
        {"fields": {"rotation": 45, "layout": {"width": 20}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    room = (await get(hass, e))["layers"][0]
    assert room["geometry"]["width"] == 20 and room["geometry"]["rotation"] == 45


async def test_reduced_grid_measurements_cannot_enable_transform_handles(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    hass.config_entries.async_update_entry(
        e,
        options={
            **e.options,
            "render_at_output_resolution": True,
            "image_width": 50,
            "image_height": 25,
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    room = (await get(hass, e))["layers"][0]
    assert room["geometry"] and not room["geometry"]["native"]
    assert not room["transform_editable"]


async def structure_request(hass, e, journal, edit=None, save=False):
    e.runtime_data._editor_preview_at = 0
    model = await get(hass, e)
    return await handle_editor(
        hass,
        {
            "action": "save_structure" if save else "preview_structure",
            "entry_id": e.entry_id,
            "expected_revision": model["revision"],
            "structure_operations": journal,
            **({"structure_edit": edit} if edit else {}),
        },
    )


async def test_structural_preview_save_reload_and_unchanged_yaml(hass, tmp_path):
    from custom_components.image_compositor.structure_editor import STRUCTURE

    e = await entry(hass, tmp_path)
    files = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    before = e.runtime_data.data
    options = deepcopy(dict(e.options))
    result = await structure_request(
        hass,
        e,
        [],
        {"action": "add", "layer": {"id": "new", "text": "Added"}, "parent": "group"},
    )
    assert result["object_tree"][-1]["children"][-1]["id"] == "new"
    assert e.runtime_data.data is before and dict(e.options) == options
    await structure_request(hass, e, result["operations"], save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[STRUCTURE]["operations"] == result["operations"]
    assert e.runtime_data.scene["layers"][-1]["group"]["layers"][-1]["text"] == "Added"
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files
    assert not list(tmp_path.glob(".*.bak"))


async def test_duplicate_captures_properties_and_numeric_position(hass, tmp_path):
    e = await entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "room",
        {"fields": {"shape_style": {"fill": "blue"}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    await save(hass, e, await get(hass, e), {"room": {"left": 70, "top": 60}})
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await structure_request(
        hass, e, [], {"action": "duplicate", "id": "room", "new_id": "room_copy"}
    )
    clone = result["operations"][0]["layer"]
    assert (
        clone["shape_style"]["fill"] == "blue"
        and float(clone["layout"]["left"][:-1]) == 70
    )
    assert result["operations"][0]["action"] == "add"


async def test_missing_journal_target_can_reset_without_valid_scene(hass, tmp_path):
    from custom_components.image_compositor.structure_editor import STRUCTURE

    e = await entry(hass, tmp_path)
    hass.config_entries.async_update_entry(
        e,
        options={
            **e.options,
            STRUCTURE: {
                "scene_file": "s.yaml",
                "operations": [{"action": "delete", "id": "missing"}],
            },
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not e.runtime_data.last_update_success
    info = await handle_editor(hass, {"action": "structure", "entry_id": e.entry_id})
    with pytest.raises(HomeAssistantError, match="Settings changed"):
        await handle_editor(
            hass,
            {
                "action": "reset_structure",
                "entry_id": e.entry_id,
                "settings_revision": "old",
            },
        )
    await handle_editor(
        hass,
        {
            "action": "reset_structure",
            "entry_id": e.entry_id,
            "settings_revision": info["settings_revision"],
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.last_update_success and STRUCTURE not in e.options


async def test_structure_stale_settings_invalid_ops_and_diagnostics(hass, tmp_path):
    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    e = await entry(hass, tmp_path)
    with pytest.raises((ValueError, vol.Invalid)):
        await structure_request(
            hass, e, [], {"action": "add", "layer": {"id": "room", "text": "duplicate"}}
        )
    e.runtime_data._editor_preview_at = 0
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(
            hass,
            {
                "action": "save_structure",
                "entry_id": e.entry_id,
                "expected_revision": "old",
                "structure_operations": [],
            },
        )
    result = await structure_request(
        hass,
        e,
        [],
        {"action": "add", "layer": {"id": "private", "text": "Private journal text"}},
    )
    await structure_request(hass, e, result["operations"], save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "Private journal text" not in str(
        await async_get_config_entry_diagnostics(hass, e)
    )


async def test_reparent_renders_in_new_parent_scope_without_source_changes(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "group",
        {
            "fields": {
                "variables": {"message": "Inherited"},
                "group": {"width": 40, "height": 20},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    added = await structure_request(
        hass,
        e,
        [],
        {
            "action": "add",
            "layer": {"id": "scoped", "text": "{{ message }}"},
            "parent": "group",
        },
    )
    await structure_request(hass, e, added["operations"], save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    options = deepcopy(dict(e.options))
    frame = e.runtime_data.data
    with pytest.raises((HomeAssistantError, ValueError)):
        await structure_request(
            hass,
            e,
            added["operations"],
            {
                "action": "reparent",
                "id": "scoped",
                "parent": None,
                "coordinates": "local",
            },
        )
    assert dict(e.options) == options and e.runtime_data.data is frame
    result = await structure_request(
        hass,
        e,
        added["operations"],
        {"action": "reparent", "id": "room", "parent": "group", "coordinates": "local"},
    )
    await structure_request(hass, e, result["operations"], save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert "room" in [
        n["id"] for n in e.runtime_data.scene["layers"][-1]["group"]["layers"]
    ]
    assert "id: room" in (tmp_path / "layers.yaml").read_text()


async def export_scene(hass, e, data=None, **extra):
    e.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": "export_scene",
            "entry_id": e.entry_id,
            "expected_revision": (data or await get(hass, e))["revision"],
            **extra,
        },
    )


async def test_effective_export_roundtrip_matches_live_output_without_writes(
    hass, tmp_path
):
    import yaml

    e = await entry(hass, tmp_path)
    await property_action(
        hass, e, "save_properties", "room", {"fields": {"opacity": 0.5}}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    await save(hass, e, await get(hass, e), {"room": {"left": 80, "top": 80}})
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await structure_request(
        hass, e, [], {"action": "add", "layer": {"id": "label", "text": "{{ 20 }}"}}
    )
    await structure_request(hass, e, result["operations"], save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    original = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    options, frame, renderer = (
        deepcopy(dict(e.options)),
        e.runtime_data.data,
        e.runtime_data.renderer,
    )
    result = await export_scene(hass, e, layouts={"room": {"left": 1, "top": 1}})
    scene = yaml.safe_load(result["text"])
    assert float(scene["layers"][0]["layout"]["left"].rstrip("%")) == 80
    assert scene["layers"][0]["opacity"] == 0.5
    assert scene["layers"][-1]["text"] == "{{ 20 }}"
    assert scene["layers"][2]["layout"]["left"] == "{{ 20 }}"
    assert result["counts"]["structural_operations"] == 1
    assert dict(e.options) == options and e.runtime_data.data is frame
    assert e.runtime_data.renderer is renderer
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == original
    assert "!!python" not in result["text"] and "_editor" not in result["text"]
    assert (
        "enable_visual_editor" not in result["text"]
        and "quality:" not in result["text"]
    )
    exported = tmp_path / result["filename"]
    exported.write_text(result["text"])
    new = MockConfigEntry(
        domain=DOMAIN,
        title="Exported",
        unique_id=exported.name,
        data={"name": "Exported", "scene_file": exported.name},
        options={ENABLED: True, "quality": 85},
    )
    new.add_to_hass(hass)
    assert await hass.config_entries.async_setup(new.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert new.runtime_data.data.content == frame.content


async def test_export_does_not_require_successful_current_render(hass, tmp_path):
    e = await entry(hass, tmp_path)
    e.runtime_data.last_update_success = False
    e.runtime_data.scene_available = False
    e.runtime_data.data = None
    result = await export_scene(hass, e)
    assert "id: room" in result["text"]
    assert e.runtime_data.data is None and not e.runtime_data.scene_available


async def test_export_rejects_stale_revision_and_source(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    with pytest.raises(HomeAssistantError, match="changed"):
        await export_scene(hass, e, {"revision": "wrong"})
    path = tmp_path / "layers.yaml"
    path.write_text(path.read_text().replace("fill: red", "fill: blue"))
    with pytest.raises(HomeAssistantError, match="changed"):
        await export_scene(hass, e, data)


async def test_export_detects_comment_only_source_race(hass, tmp_path):
    from custom_components.image_compositor.scene_export import prepare_export

    e = await entry(hass, tmp_path)

    def changed(*args):
        result = prepare_export(*args)
        path = tmp_path / "layers.yaml"
        path.write_text(path.read_text() + "# concurrent file edit\n")
        return result

    with patch(
        "custom_components.image_compositor.editor.prepare_export", side_effect=changed
    ):
        with pytest.raises(HomeAssistantError, match="changed during export"):
            await export_scene(hass, e)
    assert not e.runtime_data._editor_preview_busy


async def test_export_detects_settings_race_but_not_entity_changes(hass, tmp_path):
    from custom_components.image_compositor.coordinator import async_compile_scene

    e = await entry(hass, tmp_path)

    async def entity_changed(*args):
        result = await async_compile_scene(*args)
        e.runtime_data._state_revision += 1
        return result

    with patch(
        "custom_components.image_compositor.coordinator.async_compile_scene",
        side_effect=entity_changed,
    ):
        result = await export_scene(hass, e)
        assert "{{ 20 }}" in result["text"]

    async def settings_changed(*args):
        result = await async_compile_scene(*args)
        hass.config_entries.async_update_entry(e, options={**e.options, "quality": 80})
        return result

    with patch(
        "custom_components.image_compositor.coordinator.async_compile_scene",
        side_effect=settings_changed,
    ):
        with pytest.raises(HomeAssistantError, match="changed during export"):
            await export_scene(hass, e)


async def test_export_shares_preview_rate_gate(hass, tmp_path):
    e = await entry(hass, tmp_path)
    e.runtime_data._editor_preview_busy = True
    with pytest.raises(HomeAssistantError, match="busy"):
        await export_scene(hass, e)


async def nested_canvas_entry(hass, tmp_path):
    e = await entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "group",
        {
            "fields": {
                "group": {"width": 40, "height": 20},
                "layout": {"left": 50, "top": 25, "width": 80},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {"fields": {"shape_style": {"width": 10, "height": 4}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    return e


def child_metadata(data):
    return data["object_tree"][-1]["children"][0]


async def test_nested_canvas_metadata_and_local_save_preserve_sources(hass, tmp_path):
    e = await nested_canvas_entry(hass, tmp_path)
    original = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and child["canvas_reason"] is None
    assert child["geometry"] == {
        "left": 40,
        "top": 21,
        "width": 20,
        "height": 8,
        "rotation": 0,
        "native": True,
        "parent_left": 10,
        "parent_top": 5,
        "scale_x": 2,
        "scale_y": 2,
        "anchor_left": 20,
        "anchor_top": 10,
    }
    assert child["coordinate_space"] == {"width": 40, "height": 20}
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {
            "left": "75%",
            "top": "50%",
            "fields": {
                "layout": {"width": 6},
                "shape_style": {"width": 10, "height": 4},
                "rotation": 30,
            },
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["geometry"]["left"] == 64
    assert child["geometry"]["width"] == 12 and child["geometry"]["rotation"] == 30
    assert child["transform_editable"]
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == original
    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    diagnostics = await async_get_config_entry_diagnostics(hass, e)
    assert "parent_left" not in str(diagnostics) and "layer_geometry" not in str(
        diagnostics
    )


@pytest.mark.parametrize(
    "fields,reason",
    [
        (
            {"animate": {"width": {"from": 80, "to": 40}}},
            "Animated ancestor",
        ),
        (
            {
                "conditions": [
                    {"condition": "state", "entity_id": "light.visible", "state": "on"}
                ]
            },
            "hidden, clipped or numerically unstable",
        ),
    ],
)
async def test_nested_canvas_guards_unsafe_ancestor_mapping(
    hass, tmp_path, fields, reason
):
    e = await nested_canvas_entry(hass, tmp_path)
    patch = {
        "fields": {
            "group": {"width": 40, "height": 20},
            "layout": {"left": 50, "top": 25, "width": 80},
            **fields,
        }
    }
    if "layout" in fields:
        patch["fields"]["layout"] = {
            "left": 50,
            "top": 25,
            "width": 80,
            **fields["layout"],
        }
    await property_action(hass, e, "save_properties", "group", patch)
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert not child["transform_editable"]
    assert reason in child["canvas_reason"]


@pytest.mark.parametrize(
    "fields",
    [
        {"layout": {"left": "{{ 20 }}"}},
        {"animate": {"rotation": {"from": 0, "to": 90}}},
        {"shape_style": {"width": 10, "height": 4, "fill": "{{ 'red' }}"}},
    ],
)
async def test_nested_dynamic_content_uses_snapshot_controls_except_tracks(
    hass, tmp_path, fields
):
    e = await nested_canvas_entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {"fields": {"shape_style": {"width": 10, "height": 4}, **fields}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    data = await get(hass, e)
    assert data["layers"][-1]["transform_editable"]  # Group bounds are fixed.
    child = child_metadata(data)
    assert child["properties_editable"] and not child["transform_editable"]
    if "animate" in fields:
        assert not child["snapshot_transform_editable"]
        assert "Animated object geometry" in child["canvas_reason"]
    else:
        assert child["snapshot_transform_editable"]
        assert "Snapshot-bound" in child["canvas_reason"]


async def test_nested_canvas_disabled_when_grid_stale_or_state_unavailable(
    hass, tmp_path
):
    e = await nested_canvas_entry(hass, tmp_path)
    e.runtime_data.editor_state_revision -= 1
    child = child_metadata(await get(hass, e))
    assert child["geometry"] is None and not child["transform_editable"]
    e.runtime_data.editor_state_revision += 1
    path = tmp_path / "layers.yaml"
    original = path.read_text()
    path.write_text(original.replace("fill: red", "fill: blue"))
    child = child_metadata(await get(hass, e))
    assert not child["transform_editable"] and "stale" in child["canvas_reason"]
    path.write_text(original)
    hass.config_entries.async_update_entry(
        e,
        options={
            **e.options,
            "render_at_output_resolution": True,
            "image_width": 50,
            "image_height": 25,
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert not child["transform_editable"] and "Native-grid" in child["canvas_reason"]


async def test_asset_listing_is_private_read_only_and_rate_limited(hass, tmp_path):
    e = await entry(hass, tmp_path)
    (tmp_path / "www").mkdir()
    (tmp_path / "www/test.svg").write_text("private SVG content not returned")
    options, frame = deepcopy(dict(e.options)), e.runtime_data.data
    result = await handle_editor(
        hass, {"action": "assets", "entry_id": e.entry_id, "asset_root": "www"}
    )
    assert result["items"][0]["source"] == "/local/test.svg"
    assert "private SVG content" not in str(result)
    assert dict(e.options) == options and e.runtime_data.data is frame
    with pytest.raises(HomeAssistantError, match="busy"):
        await handle_editor(hass, {"action": "assets", "entry_id": e.entry_id})
    e.runtime_data._editor_assets_at = 0
    with pytest.raises(ValueError):
        await handle_editor(
            hass, {"action": "assets", "entry_id": e.entry_id, "asset_folder": "../"}
        )
    assert not e.runtime_data._editor_assets_busy


async def test_asset_listing_rejects_changed_settings(hass, tmp_path):
    e = await entry(hass, tmp_path)
    (tmp_path / "www").mkdir()
    with patch(
        "custom_components.image_compositor.editor.settings_revision",
        side_effect=["before", "after"],
    ):
        with pytest.raises(HomeAssistantError, match="changed during listing"):
            await handle_editor(hass, {"action": "assets", "entry_id": e.entry_id})
    assert not e.runtime_data._editor_assets_busy


async def test_upload_is_confirmed_new_file_not_scene_edit(hass, tmp_path):
    from base64 import b64encode

    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    buffer = BytesIO()
    Image.new("RGB", (8, 4), "red").save(buffer, format="PNG")
    options, frame = deepcopy(dict(e.options)), e.runtime_data.data
    result = await handle_editor(
        hass,
        {
            "action": "upload_asset",
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "asset_name": "new.png",
            "asset_data": b64encode(buffer.getvalue()).decode(),
        },
    )
    assert result["uploaded"] and result["source"] == "assets/new.png"
    assert (tmp_path / "assets/new.png").read_bytes() == buffer.getvalue()
    assert dict(e.options) == options and e.runtime_data.data is frame
    assert not e.runtime_data._editor_upload_busy
    e.runtime_data._editor_upload_at = 0
    with pytest.raises(FileExistsError):
        await handle_editor(
            hass,
            {
                "action": "upload_asset",
                "entry_id": e.entry_id,
                "expected_revision": data["revision"],
                "asset_name": "new.png",
                "asset_data": b64encode(buffer.getvalue()).decode(),
            },
        )


async def test_upload_stale_request_cannot_create_file(hass, tmp_path):
    e = await entry(hass, tmp_path)
    with pytest.raises(HomeAssistantError, match="changed"):
        await handle_editor(
            hass,
            {
                "action": "upload_asset",
                "entry_id": e.entry_id,
                "expected_revision": "old",
                "asset_name": "new.png",
                "asset_data": "anything",
            },
        )
    assert not (tmp_path / "assets").exists()


async def test_upload_source_race_cannot_write(hass, tmp_path):
    from base64 import b64encode

    from custom_components.image_compositor.asset_upload import prepare_upload

    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    buffer = BytesIO()
    Image.new("RGB", (8, 4), "red").save(buffer, format="PNG")

    def changed(*args):
        result = prepare_upload(*args)
        path = tmp_path / "s.yaml"
        path.write_text(path.read_text().replace("width: 100", "width: 101"))
        return result

    with patch(
        "custom_components.image_compositor.editor.prepare_upload", side_effect=changed
    ):
        with pytest.raises(HomeAssistantError, match="before upload"):
            await handle_editor(
                hass,
                {
                    "action": "upload_asset",
                    "entry_id": e.entry_id,
                    "expected_revision": data["revision"],
                    "asset_name": "new.png",
                    "asset_data": b64encode(buffer.getvalue()).decode(),
                },
            )
    assert not (tmp_path / "assets").exists()


async def test_upload_reports_late_settings_change_after_success(hass, tmp_path):
    from base64 import b64encode

    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    buffer = BytesIO()
    Image.new("RGB", (8, 4), "red").save(buffer, format="PNG")
    with patch(
        "custom_components.image_compositor.editor.revision",
        side_effect=[data["revision"], data["revision"], "changed"],
    ):
        result = await handle_editor(
            hass,
            {
                "action": "upload_asset",
                "entry_id": e.entry_id,
                "expected_revision": data["revision"],
                "asset_name": "new.png",
                "asset_data": b64encode(buffer.getvalue()).decode(),
            },
        )
    assert result["settings_changed"] and result["uploaded"]
    assert (tmp_path / "assets/new.png").exists()


async def test_structure_compaction_preview_save_reload_preserves_includes(
    hass, tmp_path
):
    from custom_components.image_compositor.structure_editor import STRUCTURE

    e = await entry(hass, tmp_path)
    journal = [{"action": "move", "id": "room", "before": "hidden"}] * 256
    files = {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    model = await get(hass, e)
    options, frame = deepcopy(dict(e.options)), e.runtime_data.data
    result = await handle_editor(
        hass,
        {
            "action": "preview_structure",
            "entry_id": e.entry_id,
            "expected_revision": model["revision"],
            "structure_operations": journal,
            "compact_structure": True,
        },
    )
    assert result["operations"] == []
    assert result["compaction"]["operations_before"] == 256
    assert result["compaction"]["changed"]
    assert e.runtime_data.data is frame and dict(e.options) == options
    assert {p.name: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files
    await structure_request(hass, e, result["operations"], save=True)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[STRUCTURE]["operations"] == []
    assert e.runtime_data.last_update_success
    path = tmp_path / "layers.yaml"
    path.write_text(path.read_text().replace("fill: red", "fill: blue"))
    e.runtime_data.reload_scene = True
    await e.runtime_data.async_request_refresh()
    assert e.runtime_data.scene["layers"][0]["shape_style"]["fill"] == "blue"
    assert not list(tmp_path.glob("*.bak"))


@pytest.mark.parametrize(
    "action,edit",
    [
        ("save_structure", None),
        ("preview_structure", {"action": "delete", "id": "room"}),
    ],
)
async def test_compaction_requires_explicit_separate_preview(
    hass, tmp_path, action, edit
):
    e = await entry(hass, tmp_path)
    model = await get(hass, e)
    options = deepcopy(dict(e.options))
    with pytest.raises(ValueError, match="separate structural preview"):
        await handle_editor(
            hass,
            {
                "action": action,
                "entry_id": e.entry_id,
                "expected_revision": model["revision"],
                "structure_operations": [],
                "compact_structure": True,
                **({"structure_edit": edit} if edit else {}),
            },
        )
    assert dict(e.options) == options


async def test_compaction_stale_and_invalid_requests_never_save(hass, tmp_path):
    e = await entry(hass, tmp_path)
    model = await get(hass, e)
    options = deepcopy(dict(e.options))
    for rev, journal, error in [
        ("old", [], HomeAssistantError),
        (model["revision"], [{"action": "delete", "id": "missing"}], ValueError),
    ]:
        e.runtime_data._editor_preview_at = 0
        with pytest.raises(error):
            await handle_editor(
                hass,
                {
                    "action": "preview_structure",
                    "entry_id": e.entry_id,
                    "expected_revision": rev,
                    "structure_operations": journal,
                    "compact_structure": True,
                },
            )
        assert dict(e.options) == options


async def test_compaction_source_change_during_worker_rejected(hass, tmp_path):
    from custom_components.image_compositor.structure_editor import compact_operations

    e = await entry(hass, tmp_path)
    model = await get(hass, e)
    options, frame = deepcopy(dict(e.options)), e.runtime_data.data

    def changed(*args):
        result = compact_operations(*args)
        path = tmp_path / "layers.yaml"
        path.write_text(path.read_text().replace("fill: red", "fill: blue"))
        return result

    with patch(
        "custom_components.image_compositor.editor.compact_operations",
        side_effect=changed,
    ):
        with pytest.raises(
            HomeAssistantError, match="changed during structural preview"
        ):
            await handle_editor(
                hass,
                {
                    "action": "preview_structure",
                    "entry_id": e.entry_id,
                    "expected_revision": model["revision"],
                    "structure_operations": [
                        {"action": "move", "id": "room", "before": "hidden"}
                    ]
                    * 20,
                    "compact_structure": True,
                },
            )
    assert dict(e.options) == options and e.runtime_data.data is frame


@pytest.mark.parametrize("angle", [30, 45, 135, 90, 180, 270])
async def test_quarter_turn_child_handles_save_local_coordinates(hass, tmp_path, angle):
    e = await nested_canvas_entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "group",
        {
            "fields": {
                "rotation": angle,
                "group": {"width": 40, "height": 20},
                "layout": {"left": 50, "top": 25, "width": 80},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    files = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and child["canvas_reason"] is None
    assert child["geometry"]["parent_rotation"] == pytest.approx(angle)
    await property_action(hass, e, "save_properties", "child", {"left": "55%"})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert child_metadata(await get(hass, e))["geometry"]["anchor_left"] == 22
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files


async def test_sheared_grandchild_save_preserves_local_definition_and_sources(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    path = tmp_path / "layers.yaml"
    path.write_text("""- id: parent
  layout: {left: 50, top: 25, width: 50}
  group:
    width: 31
    height: 20
    layers:
      - id: inner
        rotation: 30
        layout: {left: 15, top: 10, width: 10}
        group:
          width: 20
          height: 20
          layers:
            - id: deep
              shape: rectangle
              shape_style: {width: 4, height: 4}
""")
    e.runtime_data.reload_scene = True
    await e.runtime_data.async_request_refresh()
    data = await get(hass, e)
    deep = data["object_tree"][0]["children"][0]["children"][0]
    assert deep["transform_editable"] and len(deep["geometry"]["parent_basis"]) == 4
    files = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    await property_action(hass, e, "save_properties", "deep", {"left": "55%"})
    await hass.async_block_till_done(wait_background_tasks=True)
    deep = (await get(hass, e))["object_tree"][0]["children"][0]["children"][0]
    assert deep["geometry"]["anchor_left"] == 11
    assert deep["transform_editable"]
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files


async def test_partial_clip_recovery_moves_child_back_without_source_changes(
    hass, tmp_path
):
    e = await nested_canvas_entry(hass, tmp_path)
    files = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {"left": "0%", "fields": {"shape_style": {"width": 10, "height": 4}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and child["geometry"]["clipped"]
    assert len(child["geometry"]["visible_polygon"]) >= 3
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {"left": "50%", "fields": {"shape_style": {"width": 10, "height": 4}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and not child["geometry"].get("clipped")
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files


async def test_visible_descendant_of_clipped_group_remains_editable_and_source_safe(
    hass, tmp_path
):
    e = await nested_canvas_entry(hass, tmp_path)
    files = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    await property_action(
        hass,
        e,
        "save_properties",
        "group",
        {
            "fields": {
                "group": {"width": 40, "height": 20},
                "layout": {"left": 50, "top": 25, "width": 200},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and not child["geometry"].get("clipped")
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {"left": "0%", "fields": {"shape_style": {"width": 30, "height": 4}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and child["geometry"]["clipped"]
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {"left": "50%", "fields": {"shape_style": {"width": 10, "height": 4}}},
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not child_metadata(await get(hass, e))["geometry"].get("clipped")
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files


async def test_clipped_child_width_and_rotation_save_keep_sources(hass, tmp_path):
    e = await nested_canvas_entry(hass, tmp_path)
    files = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {
            "left": "0%",
            "fields": {
                "shape_style": {"width": 10, "height": 4},
                "layout": {"width": 20},
                "rotation": 45,
            },
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["transform_editable"] and child["geometry"]["clipped"]
    assert child["geometry"]["width"] == 40 and child["geometry"]["rotation"] == 45
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files


async def templated_parent_entry(hass, tmp_path):
    e = await nested_canvas_entry(hass, tmp_path)
    hass.states.async_set("sensor.parent_x", "50")
    await property_action(
        hass,
        e,
        "save_properties",
        "group",
        {
            "fields": {
                "group": {"width": 40, "height": 20},
                "layout": {
                    "left": "{{ states('sensor.parent_x')|float }}",
                    "top": 25,
                    "width": 80,
                },
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    return e


async def canvas_action(hass, e, data, action="preview_properties"):
    e.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": action,
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "expected_state_revision": data["state_revision"],
            "expected_geometry_revision": data["geometry_revision"],
            "canvas_edit": True,
            "layer_id": "child",
            "properties": {"left": "55%"},
        },
    )


async def test_templated_parent_snapshot_canvas_save_keeps_jinja(hass, tmp_path):
    e = await templated_parent_entry(hass, tmp_path)
    data = await get(hass, e)
    child = child_metadata(data)
    assert not child["transform_editable"] and child["snapshot_transform_editable"]
    assert len(data["geometry_revision"]) == 64
    files = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    options = deepcopy(dict(e.options))
    await canvas_action(hass, e, data)
    assert dict(e.options) == options
    await canvas_action(hass, e, data, "save_properties")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert child_metadata(await get(hass, e))["geometry"]["anchor_left"] == 22
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == files
    assert "sensor.parent_x" in str(e.options)


@pytest.mark.parametrize("kind", ["token", "state", "new_render", "missing"])
async def test_canvas_snapshot_stale_request_retains_settings(hass, tmp_path, kind):
    e = await templated_parent_entry(hass, tmp_path)
    data = await get(hass, e)
    options = deepcopy(dict(e.options))
    if kind == "token":
        data["geometry_revision"] = "0" * 64
    elif kind == "state":
        data["state_revision"] -= 1
    elif kind == "missing":
        data["geometry_revision"] = None
    else:
        hass.states.async_set("sensor.parent_x", "55")
        await hass.async_block_till_done(wait_background_tasks=True)
    with pytest.raises(HomeAssistantError, match="Canvas snapshot changed"):
        await canvas_action(hass, e, data, "save_properties")
    assert dict(e.options) == options


async def test_canvas_guard_checks_fresh_resolution_not_only_event_revision(
    hass, tmp_path
):
    from custom_components.image_compositor.editor import resolve_editor_snapshot

    e = await templated_parent_entry(hass, tmp_path)
    data = await get(hass, e)
    options = deepcopy(dict(e.options))

    async def changed(*args):
        snapshot, deps = await resolve_editor_snapshot(*args)
        snapshot["layers"][-1]["layout"]["left"] += 1
        return snapshot, deps

    with patch(
        "custom_components.image_compositor.editor.resolve_editor_snapshot",
        side_effect=changed,
    ):
        with pytest.raises(HomeAssistantError, match="Canvas geometry/state changed"):
            await canvas_action(hass, e, data, "save_properties")
    assert dict(e.options) == options


@pytest.mark.parametrize("during", ["render", "final_resolution"])
async def test_canvas_guard_rejects_mid_preview_changes(hass, tmp_path, during):
    from custom_components.image_compositor.editor import (
        render_preview,
        resolve_editor_snapshot,
    )

    e = await templated_parent_entry(hass, tmp_path)
    data = await get(hass, e)
    options = deepcopy(dict(e.options))
    frame = e.runtime_data.data
    if during == "render":

        def changed(*args):
            result = render_preview(*args)
            e.runtime_data._state_revision += 1
            return result

        target = "render_preview"
    else:
        count = 0

        async def changed(*args):
            nonlocal count
            count += 1
            snapshot, deps = await resolve_editor_snapshot(*args)
            if count == 3:
                snapshot["layers"][-1]["layout"]["left"] += 1
            return snapshot, deps

        target = "resolve_editor_snapshot"
    with patch(
        "custom_components.image_compositor.editor." + target, side_effect=changed
    ):
        with pytest.raises(HomeAssistantError, match="Canvas"):
            await canvas_action(hass, e, data, "save_properties")
    assert dict(e.options) == options and e.runtime_data.data is frame


async def test_own_template_content_and_geometry_have_snapshot_controls(hass, tmp_path):
    from custom_components.image_compositor.template_adjustment import adjusted_template

    e = await nested_canvas_entry(hass, tmp_path)
    hass.states.async_set("sensor.own_x", "20")
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {
            "fields": {
                "shape_style": {"width": "{{ 10 }}", "height": 4},
                "layout": {
                    "left": "{{ states('sensor.own_x')|float }}",
                    "width": "{{ 10 }}",
                },
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await get(hass, e)
    child = child_metadata(model)
    assert not child["transform_editable"] and child["snapshot_transform_editable"]
    assert child["template_controls"]["left"]["supported"]
    before = {p: p.read_bytes() for p in tmp_path.glob("*.yaml")}
    control = child["template_controls"]["left"]
    wrapped = adjusted_template(control, pixels=2, percent=5)
    e.runtime_data._editor_preview_at = 0
    await handle_editor(
        hass,
        {
            "action": "save_properties",
            "entry_id": e.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "expected_geometry_revision": model["geometry_revision"],
            "canvas_edit": True,
            "layer_id": "child",
            "properties": {"left": wrapped},
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert child_metadata(await get(hass, e))["geometry"]["anchor_left"] == 22
    hass.states.async_set("sensor.own_x", "24")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert child_metadata(await get(hass, e))["geometry"]["anchor_left"] == 26
    assert {p: p.read_bytes() for p in tmp_path.glob("*.yaml")} == before


async def test_root_own_template_positions_receive_resolved_anchors(hass, tmp_path):
    e = await entry(hass, tmp_path)
    data = await get(hass, e)
    node = next(n for n in data["layers"] if n["id"] == "template")
    assert node["snapshot_transform_editable"] and not node["transform_editable"]
    assert node["geometry"]["anchor_left"] == 20
    assert node["template_controls"]["left"]["supported"]


async def test_unsupported_statement_template_blocks_only_affected_control(
    hass, tmp_path
):
    e = await nested_canvas_entry(hass, tmp_path)
    await property_action(
        hass,
        e,
        "save_properties",
        "child",
        {
            "fields": {
                "rotation": "{% macro angle() %}45{% endmacro %}{{ angle() }}",
                "shape_style": {"width": 10, "height": 4},
            }
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    child = child_metadata(await get(hass, e))
    assert child["snapshot_transform_editable"]
    assert "rotate" in child["template_control_blocked"]
    assert "move" not in child["template_control_blocked"]
    assert not child["template_controls"]["rotation"]["supported"]


@pytest.mark.parametrize(
    "properties",
    [
        {"fields": {"layout": {"left": 60, "top": 30}}},
        {"fields": {"layout": {"width": 20}}},
    ],
)
async def test_canvas_patch_changes_preview_pixels_and_saved_output(
    hass, tmp_path, properties
):
    from base64 import b64decode

    e = await entry(hass, tmp_path)
    before = e.runtime_data.data.content
    result = await property_action(hass, e, "preview_properties", "room", properties)
    preview = Image.open(BytesIO(b64decode(result["png"]))).convert("RGBA")
    if "width" in properties["fields"]["layout"]:
        assert preview.getpixel((12, 10)) == (255, 0, 0, 255)
    else:
        assert preview.getpixel((60, 30)) == (255, 0, 0, 255)
        assert preview.getpixel((20, 10)) != (255, 0, 0, 255)
    assert e.runtime_data.data.content == before
    await property_action(hass, e, "save_properties", "room", properties)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.data.content != before


@pytest.mark.parametrize("reset", [False, True])
async def test_property_save_restore_never_unregisters_active_editor(
    hass, tmp_path, reset
):
    e = await entry(hass, tmp_path, INSPECTOR_LAYER)
    hass.config.components.add("frontend")
    await setup_panel(hass, e)
    panel = hass.data["frontend_panels"][PANEL]
    if reset:
        await property_action(hass, e, "save_properties", "inspector", {"left": "60%"})
        await hass.async_block_till_done(wait_background_tasks=True)
    with (
        patch(
            "custom_components.image_compositor.editor.frontend.async_remove_panel"
        ) as remove,
        patch(
            "custom_components.image_compositor.editor.panel_custom.async_register_panel",
            wraps=panel_custom.async_register_panel,
        ) as register,
    ):
        await property_action(
            hass,
            e,
            "save_properties",
            "inspector",
            {"left": "70%"},
            reset_properties=reset,
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        remove.assert_not_called()
        register.assert_not_called()
    assert hass.data["frontend_panels"][PANEL] is panel
    assert hass.data[DOMAIN + "_editor"]["entries"] == {e.entry_id}
    assert not hass.data[DOMAIN + "_editor"]["reloads"]
    assert e.runtime_data.last_update_success


async def test_disabling_last_editor_removes_panel_after_reload(hass, tmp_path):
    e = await entry(hass, tmp_path)
    hass.config.components.add("frontend")
    await setup_panel(hass, e)
    hass.config_entries.async_update_entry(e, options={**e.options, ENABLED: False})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert PANEL not in hass.data["frontend_panels"]
    assert not hass.data[DOMAIN + "_editor"]["reloads"]


@pytest.mark.parametrize(
    "outcome", ["failure", "exception", "cancel", "unload_failure"]
)
async def test_failed_reload_does_not_leak_panel_retention(hass, tmp_path, outcome):
    import asyncio

    from custom_components.image_compositor import async_reload_entry

    e = await entry(hass, tmp_path)
    hass.config.components.add("frontend")
    await setup_panel(hass, e)

    async def reloading(entry_id):
        assert PANEL in hass.data["frontend_panels"]
        if outcome != "unload_failure":
            unload_panel(hass, e)
        assert PANEL in hass.data["frontend_panels"]
        if outcome == "exception":
            raise RuntimeError("setup failed")
        if outcome == "cancel":
            raise asyncio.CancelledError
        return False

    with patch.object(hass.config_entries, "async_reload", side_effect=reloading):
        if outcome in ("exception", "cancel"):
            with pytest.raises(
                RuntimeError if outcome == "exception" else asyncio.CancelledError
            ):
                await async_reload_entry(hass, e)
        else:
            await async_reload_entry(hass, e)
    assert not hass.data[DOMAIN + "_editor"]["reloads"]
    assert (PANEL in hass.data["frontend_panels"]) == (outcome == "unload_failure")


async def test_overlapping_option_reloads_keep_panel_until_last_reload_finishes(
    hass, tmp_path
):
    import asyncio

    from custom_components.image_compositor import async_reload_entry

    e = await entry(hass, tmp_path)
    second = SimpleNamespace(entry_id="second", options={ENABLED: True})
    hass.config.components.add("frontend")
    await setup_panel(hass, e)
    await setup_panel(hass, second)
    panel = hass.data["frontend_panels"][PANEL]
    started = {e.entry_id: asyncio.Event(), "second": asyncio.Event()}
    resume = {e.entry_id: asyncio.Event(), "second": asyncio.Event()}

    async def reloading(identifier):
        unload_panel(hass, e if identifier == e.entry_id else second)
        started[identifier].set()
        await resume[identifier].wait()
        return False

    with patch.object(hass.config_entries, "async_reload", side_effect=reloading):
        tasks = [
            asyncio.create_task(async_reload_entry(hass, item)) for item in (e, second)
        ]
        try:
            await asyncio.gather(*(event.wait() for event in started.values()))
            assert hass.data[DOMAIN + "_editor"]["reloads"] == 2
            assert hass.data["frontend_panels"][PANEL] is panel
            resume[e.entry_id].set()
            await tasks[0]
            assert hass.data["frontend_panels"][PANEL] is panel
            resume["second"].set()
            await tasks[1]
            assert PANEL not in hass.data["frontend_panels"]
            assert not hass.data[DOMAIN + "_editor"]["reloads"]
        finally:
            for event in resume.values():
                event.set()
            await asyncio.gather(*tasks)


async def test_yaml_availability_preview_bypasses_gate_and_validates_syntax(
    hass, tmp_path
):
    e = await entry(hass, tmp_path)
    path = tmp_path / "s.yaml"
    path.write_text(path.read_text() + 'availability_template: "{{ false }}"\n')
    c = e.runtime_data
    c.reload_scene = True
    await c.async_refresh()
    assert not c.scene_available
    before = c.data
    original = path.read_bytes()
    candidate = path.read_text()
    result = await source_preview(hass, e, "s.yaml", candidate)
    assert preview_image(result).size == (100, 50)
    assert c.data is before and not c.scene_available
    assert path.read_bytes() == original
    with pytest.raises(HomeAssistantError):
        await source_preview(
            hass, e, "s.yaml", candidate.replace("{{ false }}", "{{ broken( }}")
        )
    assert path.read_bytes() == original
