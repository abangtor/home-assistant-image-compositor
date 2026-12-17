"""UI setup, validation and duplicate protection."""

import pytest
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN


async def test_form(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"


async def start_blank(hass, tmp_path, **extra):
    hass.config.config_dir = str(tmp_path)
    return await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={
            "name": "New scene",
            "scene_file": "image_compositor/new.yaml",
            "create_blank_scene": True,
            **extra,
        },
    )


async def test_blank_scene_complete_setup_and_editor_build_without_manual_yaml(
    hass, tmp_path
):
    from custom_components.image_compositor.editor import handle_editor

    result = await start_blank(hass, tmp_path, entity_types=["image", "camera"])
    assert result["step_id"] == "blank" and not list(tmp_path.iterdir())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "width": 64.0,
            "height": 32.0,
            "background": "#00000000",
            "enable_visual_editor": True,
        },
    )
    assert result["step_id"] == "create_confirm" and not list(tmp_path.iterdir())
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    e = result["result"]
    assert e.options["enable_visual_editor"] and e.options["entity_types"] == [
        "image",
        "camera",
    ]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("image.new_scene") and hass.states.get("camera.new_scene")
    path = tmp_path / "image_compositor/new.yaml"
    original = path.read_bytes()
    data = await handle_editor(hass, {"action": "get", "entry_id": e.entry_id})
    assert data["ready"] and data["layers"] == []
    preview = await handle_editor(
        hass,
        {
            "action": "preview_structure",
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "structure_operations": [],
            "structure_edit": {"action": "add", "layer": {"id": "hello", "text": "Hi"}},
        },
    )
    e.runtime_data._editor_preview_at = 0
    await handle_editor(
        hass,
        {
            "action": "save_structure",
            "entry_id": e.entry_id,
            "expected_revision": data["revision"],
            "structure_operations": preview["operations"],
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.runtime_data.scene["layers"][0]["id"] == "hello"
    assert path.read_bytes() == original  # Editor still uses non-destructive overrides.


async def test_blank_cancel_and_validation_do_not_write(hass, tmp_path):
    result = await start_blank(hass, tmp_path)
    for width, height, color in [
        (1.5, 10, "#00000000"),
        (4096, 4096, "#00000000"),
        (10, 10, "red"),
    ]:
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"width": width, "height": height, "background": color}
        )
        assert result["errors"] == {"base": "invalid_blank_canvas"}
        assert not list(tmp_path.iterdir())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "width": 10,
            "height": 10,
            "background": "#123456",
            "enable_visual_editor": False,
        },
    )
    assert result["step_id"] == "create_confirm"
    hass.config_entries.flow.async_abort(result["flow_id"])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "filename,error",
    [
        ("outside.yaml", "invalid_new_scene_path"),
        ("image_compositor/.hidden.yaml", "invalid_new_scene_path"),
        ("image_compositor/nested/new.yaml", "invalid_new_scene_path"),
    ],
)
async def test_blank_path_scope(hass, tmp_path, filename, error):
    result = await start_blank(hass, tmp_path, scene_file=filename)
    assert result["errors"] == {"scene_file": error}
    assert not list(tmp_path.iterdir())


async def test_blank_file_appearing_after_confirmation_is_never_overwritten(
    hass, tmp_path
):
    result = await start_blank(hass, tmp_path)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"width": 10, "height": 10, "background": "#00000000"}
    )
    (tmp_path / "image_compositor").mkdir()
    path = tmp_path / "image_compositor/new.yaml"
    path.write_text("# Existing user content\n")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["step_id"] == "create_confirm" and result["errors"] == {
        "base": "new_scene_exists"
    }
    assert path.read_text() == "# Existing user content\n"


async def test_create_entry(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "image_compositor").mkdir()
    (tmp_path / "image_compositor/floorplan.yaml").write_text(
        "version: 1\ncanvas: {width: 2, height: 2}\nlayers: !include layers.yaml\n"
    )
    (tmp_path / "image_compositor/layers.yaml").write_text("[]\n")
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": " Floorplan ", "scene_file": "image_compositor/./floorplan.yaml"},
    )
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"]["layers"] == "0"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Floorplan"
    assert result["data"] == {
        "name": "Floorplan",
        "scene_file": "image_compositor/floorplan.yaml",
    }
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    "path",
    [
        "",
        "../scene.yaml",
        "/config/scene.yaml",
        "https://example.org/scene.yaml",
        "scene.json",
        "foo/../../scene.yaml",
        r"foo\scene.yaml",
    ],
)
async def test_invalid_scene_path(hass, path):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "Floorplan", "scene_file": path},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"scene_file": "invalid_scene_file"}


async def test_empty_name(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "  ", "scene_file": "scene.yaml"},
    )
    assert result["errors"] == {"name": "empty_name"}


async def test_duplicate(hass):
    MockConfigEntry(
        domain=DOMAIN, unique_id="scene.yaml", data={"scene_file": "scene.yaml"}
    ).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "Other name", "scene_file": "./scene.yaml"},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"scene_file": "already_configured"}


async def test_file_validation_and_preserved_input(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    data = {"name": "My floorplan", "scene_file": "missing.yaml"}
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data=data,
    )
    assert result["errors"] == {"scene_file": "file_not_found"}
    assert result["data_schema"]({}) == {
        **data,
        "entity_types": ["image"],
        "create_blank_scene": False,
    }
    (tmp_path / "missing.yaml").write_text(
        "version: 1\ncanvas: {width: 2, height: 2}\nlayers:\n"
        "  - {id: bad, source: '{{ invalid( }}'}\n"
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], data)
    assert result["errors"] == {"base": "invalid_scene"}
    assert result["description_placeholders"]["error"]


async def test_reconfigure_and_options(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    scene = "version: 1\ncanvas: {width: 2, height: 2}\nlayers: []\n"
    (tmp_path / "old.yaml").write_text(scene)
    (tmp_path / "new.yaml").write_text(scene)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Floorplan",
        unique_id="old.yaml",
        data={"name": "Floorplan", "scene_file": "old.yaml"},
        options={"entity_type": "image"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    entity_id = "image.floorplan"
    assert hass.states.get(entity_id)
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "reconfigure", "entry_id": entry.entry_id},
        data={"name": "Renamed scene", "scene_file": "new.yaml"},
    )
    assert result["step_id"] == "confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.options["entity_types"] == ["image"]
    assert "entity_type" not in entry.options
    assert entry.title == "Renamed scene"
    assert entry.unique_id == "new.yaml"
    assert hass.states.get(entity_id)  # Registry identity survives rename/path changes.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"debounce_ms": 500, "refresh_interval": 120}
    )
    assert result["step_id"] == "encoding"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"png_compression": 3}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.runtime_data.renderer.png_compression == 3
    assert entry.runtime_data.update_interval.total_seconds() == 120
    assert entry.runtime_data._debounced_refresh.cooldown == 0.5
    assert hass.states.get(entity_id)
    # Both management buttons remain usable through HA services.
    buttons = hass.states.async_entity_ids("button")
    assert len(buttons) == 2
    for button in buttons:
        await hass.services.async_call(
            "button", "press", {"entity_id": button}, blocking=True
        )
    assert entry.runtime_data.last_update_success

    # Switch platforms/formats via the real options flow, without orphan entities.
    from homeassistant.components.camera import async_get_image
    from homeassistant.helpers import entity_registry as er

    registry = er.async_get(hass)
    registry.async_update_entity(entity_id, name="Custom floorplan")
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "entity_types": ["camera"],
            "output_format": "jpeg",
            "debounce_ms": 500,
            "refresh_interval": 120,
        },
    )
    assert result["step_id"] == "encoding"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"quality": 85, "jpeg_background": "#ffffff"}
    )
    await hass.async_block_till_done()
    camera_id = er.async_get(hass).async_get_entity_id("camera", DOMAIN, entry.entry_id)
    assert camera_id
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("image", DOMAIN, entry.entry_id) == entity_id
    assert (
        registry.async_get(entity_id).disabled_by
        is er.RegistryEntryDisabler.INTEGRATION
    )
    assert hass.states.get("image.floorplan").state == "unavailable"
    assert hass.states.get(camera_id).state == "idle"
    image = await async_get_image(hass, camera_id)
    assert image.content_type == "image/jpeg"
    assert image.content.startswith(b"\xff\xd8")
    assert len(hass.states.async_entity_ids("button")) == 2
    # Switching back unloads camera even though the selected options are already image.
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "entity_types": ["image"],
            "output_format": "webp",
            "debounce_ms": 250,
            "refresh_interval": 60,
        },
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"quality": 90, "webp_lossless": True}
    )
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("camera", DOMAIN, entry.entry_id) == camera_id
    assert (
        registry.async_get(camera_id).disabled_by
        is er.RegistryEntryDisabler.INTEGRATION
    )
    assert registry.async_get(entity_id).disabled_by is None
    assert registry.async_get(entity_id).name == "Custom floorplan"
    assert hass.states.get(entity_id)
    assert hass.states.get(camera_id).state == "unavailable"
    assert entry.runtime_data.data.content_type == "image/webp"


async def test_checkbox_validation_and_legacy_camera(hass, tmp_path):
    """Reject empty selections without losing input; keep legacy camera identity."""
    from homeassistant.helpers import entity_registry as er

    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 2, height: 2}\nlayers: []\n"
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": "user"},
        data={"name": "Floorplan", "scene_file": "scene.yaml", "entity_types": []},
    )
    assert result["errors"] == {"entity_types": "no_outputs_selected"}
    assert result["data_schema"]({})["entity_types"] == []
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "name": "Floorplan",
            "scene_file": "scene.yaml",
            "entity_types": ["image", "camera"],
        },
    )
    assert result["step_id"] == "confirm"
    assert result["description_placeholders"]["outputs"] == "image + camera"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["options"]["entity_types"] == ["image", "camera"]
    await hass.async_block_till_done()
    await hass.config_entries.async_remove(result["result"].entry_id)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Legacy",
        unique_id="scene.yaml",
        data={"name": "Legacy", "scene_file": "scene.yaml"},
        options={"entity_type": "camera"},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    camera_id = registry.async_get_entity_id("camera", DOMAIN, entry.entry_id)
    assert hass.states.get(camera_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["data_schema"]({})["entity_types"] == ["camera"]
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"entity_types": [], "refresh_interval": 77}
    )
    assert result["errors"] == {"entity_types": "no_outputs_selected"}
    assert result["data_schema"]({})["refresh_interval"] == 77
    assert entry.options == {"entity_type": "camera"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"entity_types": ["image", "camera"]}
    )
    await hass.config_entries.options.async_configure(result["flow_id"], {})
    await hass.async_block_till_done()
    assert registry.async_get_entity_id("camera", DOMAIN, entry.entry_id) == camera_id
    assert hass.states.get("image.legacy")
    assert hass.states.get(camera_id)
    # Respect manual disabling, even when both outputs are selected.
    registry.async_update_entity(camera_id, disabled_by=er.RegistryEntryDisabler.USER)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert registry.async_get(camera_id).disabled_by is er.RegistryEntryDisabler.USER
    assert hass.states.get(camera_id) is None
    assert hass.states.get("image.legacy")


async def test_resolution_and_availability_options_validation(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    from homeassistant.data_entry_flow import InvalidData

    with pytest.raises(InvalidData):
        await hass.config_entries.options.async_configure(
            result["flow_id"], {"availability_template": "{{ broken( }}"}
        )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"image_width": 4096, "image_height": 4096}
    )
    assert result["errors"] == {"image_width": "invalid_resolution"}
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "availability_template": "{{ is_state('light.hall', 'on') }}",
            "image_width": 1024,
            "camera_height": 240,
        },
    )
    assert result["step_id"] == "encoding"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {})
    assert result["data"]["image_width"] == 1024
    assert result["data"]["camera_height"] == 240
    assert "is_state" in result["data"]["availability_template"]
