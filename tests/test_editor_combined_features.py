"""Combined own-template adjustments beneath a frozen animated parent."""

import json
from copy import deepcopy

import pytest
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import handle_editor
from custom_components.image_compositor.layout_editor import ENABLED
from custom_components.image_compositor.resolution import coordinate
from custom_components.image_compositor.template_adjustment import adjusted_template


async def combined_entry(hass, root, track_template=None):
    hass.config.config_dir = str(root)
    (root / "scene.yaml").write_text("""version: 1
canvas: {width: 140, height: 80}
animation: {duration: 1, fps: 4, loop: false}
layers:
  - id: parent
    layout: {left: 40, top: 40, width: 40}
    animate:
      left: {from: 40, to: 80}
      width: {from: 40, to: 60}
      rotation: {from: 0, to: 30}
    group:
      width: 20
      height: 20
      layers:
        - id: child
          shape: rectangle
          shape_style: {width: "{{ states('sensor.dimension') | float }}", height: 2}
          layout:
            left: "{{ states('sensor.position') }}%"
            top: '50%'
            width: "{{ states('sensor.width') | float }}"
          rotation: "{{ 5 }}"
""")
    if track_template:
        path = root / "scene.yaml"
        prop = "left" if track_template is True else track_template
        original = {
            "left": "left: {from: 40, to: 80}",
            "width": "width: {from: 40, to: 60}",
            "rotation": "rotation: {from: 0, to: 30}",
        }[prop]
        start = 0 if prop == "rotation" else 40
        replacement = (
            f"{prop}: {{from: {start}, to: "
            + json.dumps("{{ states('sensor.endpoint') | float }}")
            + "}"
        )
        path.write_text(path.read_text().replace(original, replacement))
        hass.states.async_set("sensor.endpoint", "80")
    for entity, value in (
        ("sensor.dimension", "4"),
        ("sensor.position", "50"),
        ("sensor.width", "4"),
    ):
        hass.states.async_set(entity, value)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Combined",
        unique_id="scene.yaml",
        data={"name": "Combined", "scene_file": "scene.yaml"},
        options={ENABLED: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await handle_editor(hass, {"action": "get", "entry_id": entry.entry_id})
    entry.runtime_data._editor_preview_at = 0
    pose = await handle_editor(
        hass,
        {
            "action": "preview_pose",
            "entry_id": entry.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "pose_frame": 3,
        },
    )
    return entry, pose["model"]


async def guarded(
    hass, entry, model, identifier, properties, action="preview_properties"
):
    entry.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": action,
            "entry_id": entry.entry_id,
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "expected_geometry_revision": model["geometry_revision"],
            "canvas_edit": True,
            "pose_frame": model["pose_frame"],
            "layer_id": identifier,
            "properties": properties,
        },
    )


async def test_own_jinja_adjustments_at_nonzero_pose_remain_live(hass, tmp_path):
    entry, model = await combined_entry(hass, tmp_path)
    child = model["object_tree"][0]["children"][0]
    assert model["pose_frame"] == 3
    assert set(child["pose_controls"]) == {"move", "resize", "rotate"}
    assert child["template_control_blocked"] == {}
    controls = child["template_controls"]
    properties = {
        "left": adjusted_template(controls["left"], pixels=2, percent=10),
        "fields": {
            "layout": {"width": adjusted_template(controls["width"], factor=2)},
            "rotation": adjusted_template(controls["rotation"], pixels=10),
        },
    }
    source = (tmp_path / "scene.yaml").read_bytes()
    old = deepcopy(dict(entry.options))
    await guarded(hass, entry, model, "child", properties)
    assert dict(entry.options) == old
    await guarded(hass, entry, model, "child", properties, "save_properties")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (tmp_path / "scene.yaml").read_bytes() == source
    hass.states.async_set("sensor.position", "60")
    hass.states.async_set("sensor.width", "6")
    await hass.async_block_till_done(wait_background_tasks=True)
    resolved = entry.runtime_data.editor_snapshot["layers"][0]["group"]["layers"][0]
    assert coordinate(resolved["layout"]["left"], 20) == 14
    assert resolved["layout"]["width"] == 12
    assert resolved["rotation"] == 15
    assert entry.runtime_data.last_update_success


async def test_pose_cannot_write_ineffective_tracked_parent_base(hass, tmp_path):
    entry, model = await combined_entry(hass, tmp_path)
    assert model["object_tree"][0]["pose_controls"] == []
    before = deepcopy(dict(entry.options))
    with pytest.raises(HomeAssistantError, match="Tracked base geometry"):
        await guarded(hass, entry, model, "parent", {"left": 90}, "save_properties")
    assert dict(entry.options) == before


@pytest.mark.parametrize("endpoint,value", [("from", "15%"), ("to", "75%")])
async def test_explicit_track_endpoint_save_is_isolated(
    hass, tmp_path, endpoint, value
):
    entry, model = await combined_entry(hass, tmp_path)
    source = (tmp_path / "scene.yaml").read_bytes()
    before = deepcopy(dict(entry.options))
    parent = model["object_tree"][0]
    controls = parent["track_endpoints"]["left"]
    assert controls["to"]["weight"] == 1
    assert not controls["from"]["supported"]
    patch = {"fields": {"animate": {"left": {endpoint: value}}}}
    await guarded(hass, entry, model, "parent", patch)
    assert dict(entry.options) == before
    await guarded(hass, entry, model, "parent", patch, "save_properties")
    await hass.async_block_till_done(wait_background_tasks=True)
    resolved = entry.runtime_data.editor_snapshot["layers"][0]
    assert resolved["animate"]["left"][endpoint] == value
    other = "to" if endpoint == "from" else "from"
    assert resolved["animate"]["left"][other] == (80 if other == "to" else 40)
    assert resolved["layout"]["left"] == 40
    assert (tmp_path / "scene.yaml").read_bytes() == source
    assert entry.runtime_data.last_update_success


async def test_endpoint_edit_rejects_superseded_pose(hass, tmp_path):
    entry, model = await combined_entry(hass, tmp_path)
    before = deepcopy(dict(entry.options))
    await handle_editor(hass, {"action": "get", "entry_id": entry.entry_id})
    with pytest.raises(HomeAssistantError, match="snapshot changed"):
        await guarded(
            hass,
            entry,
            model,
            "parent",
            {"fields": {"animate": {"left": {"to": 90}}}},
            "save_properties",
        )
    assert dict(entry.options) == before


@pytest.mark.parametrize("prop", ["left", "width", "rotation"])
async def test_jinja_endpoint_override_preserves_future_states_and_source(
    hass, tmp_path, prop
):
    entry, model = await combined_entry(hass, tmp_path, track_template=prop)
    control = model["object_tree"][0]["track_endpoints"][prop]["to"]["template"]
    assert control["supported"]
    patch = {
        "fields": {
            "animate": {
                prop: {
                    "to": adjusted_template(control, factor=1.5)
                    if prop == "width"
                    else adjusted_template(control, pixels=5, percent=5)
                }
            }
        }
    }
    source = (tmp_path / "scene.yaml").read_bytes()
    before = deepcopy(dict(entry.options))
    await guarded(hass, entry, model, "parent", patch)
    assert dict(entry.options) == before
    await guarded(hass, entry, model, "parent", patch, "save_properties")
    await hass.async_block_till_done(wait_background_tasks=True)
    hass.states.async_set("sensor.endpoint", "85")
    await hass.async_block_till_done(wait_background_tasks=True)
    node = entry.runtime_data.editor_snapshot["layers"][0]
    assert node["animate"][prop]["to"] == (127.5 if prop == "width" else 90)
    assert node["animate"][prop]["from"] == (0 if prop == "rotation" else 40)
    assert node["layout"]["left"] == 40
    assert (tmp_path / "scene.yaml").read_bytes() == source
    assert entry.runtime_data.last_update_success
