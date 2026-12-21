"""Canvas drafts survive unrelated live updates without accepting stale geometry."""

from base64 import b64decode
from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import handle_editor, render_preview
from custom_components.image_compositor.layout_editor import ENABLED, PROPERTIES


async def setup(hass, root, template_conditions=False):
    hass.config.config_dir = str(root)
    Image.new("RGBA", (4, 4), "lime").save(root / "badge.png")
    (root / "scene.yaml").write_text("""version: 1
canvas: {width: 100, height: 50, background: '#00000000'}
watch_entities: [sensor.other, sensor.sibling]
layers:
  - id: parent
    layout: {left: "{{ states('sensor.parent') | float }}", top: 25}
    group:
      width: 40
      height: 40
      layers:
        - id: badge
          source: badge.png
          conditions:
            - condition: state
              entity_id: binary_sensor.badge
              state: 'on'
          layout: {left: "{{ states('sensor.badge') | float }}", top: 20, width: auto}
        - id: sibling
          text: "{{ states('sensor.sibling') }}"
          text_style: {size: 4}
          layout: {left: 35, top: 35}
  - id: unrelated
    shape: circle
    shape_style: {width: 4, height: 4, fill: red}
    layout: {left: "{{ states('sensor.other') | float }}", top: 5}
""")
    if template_conditions:
        path = root / "scene.yaml"
        text = path.read_text().replace(
            "condition: state\n"
            "              entity_id: binary_sensor.badge\n"
            "              state: 'on'",
            "condition: template\n"
            "              value_template: "
            '"{{ not is_state(badge_entity, hidden_state) }}"',
        )
        text = text.replace(
            "          source: badge.png",
            "          variables: {badge_entity: binary_sensor.badge, "
            "hidden_state: 'off'}\n"
            "          source: badge.png",
        )
        text = text.replace(
            "    shape: circle",
            '    conditions: [{condition: template, value_template: "{{ true }}"}]\n'
            "    shape: circle",
        )
        path.write_text(text)
    for entity, value in (
        ("parent", "50"),
        ("badge", "20"),
        ("sibling", "A"),
        ("other", "5"),
    ):
        hass.states.async_set("sensor." + entity, value)
    hass.states.async_set("binary_sensor.badge", "on")
    e = MockConfigEntry(
        domain=DOMAIN,
        title="Canvas",
        unique_id="scene.yaml",
        data={"name": "Canvas", "scene_file": "scene.yaml"},
        options={ENABLED: True},
    )
    e.add_to_hass(hass)
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await handle_editor(hass, {"action": "get", "entry_id": e.entry_id})
    return e, model


def node(model, identifier="badge"):
    def walk(nodes):
        for n in nodes:
            if n["id"] == identifier:
                return n
            if found := walk(n.get("children", [])):
                return found

    return walk(model["object_tree"])


async def action(hass, e, model, action="preview_properties", properties=None, **extra):
    e.runtime_data._editor_preview_at = 0
    return await handle_editor(
        hass,
        {
            "action": action,
            "entry_id": e.entry_id,
            "layer_id": "badge",
            "expected_revision": model["revision"],
            "expected_state_revision": model["state_revision"],
            "expected_geometry_revision": model["geometry_revision"],
            "expected_object_revision": node(model)["canvas_revision"],
            "canvas_edit": True,
            "properties": properties or {"fields": {"layout": {"width": 12}}},
            **extra,
        },
    )


@pytest.mark.parametrize("entity", ["sensor.other", "sensor.sibling"])
@pytest.mark.parametrize("rendered", [False, True])
async def test_unrelated_updates_allow_pixel_preview_and_save(
    hass, tmp_path, entity, rendered
):
    e, model = await setup(hass, tmp_path)
    files = {p: p.read_bytes() for p in tmp_path.iterdir()}
    options = deepcopy(dict(e.options))
    hass.states.async_set(entity, "8" if entity.endswith("other") else "BBBB")
    if rendered:
        await hass.async_block_till_done(wait_background_tasks=True)
        newer = await handle_editor(hass, {"action": "get", "entry_id": e.entry_id})
        assert model["geometry_revision"] != newer["geometry_revision"]
        assert node(model)["canvas_revision"] == node(newer)["canvas_revision"]
    result = await action(hass, e, model)
    image = Image.open(BytesIO(b64decode(result["png"]))).convert("RGBA")
    assert image.getpixel((45, 25)) == (0, 255, 0, 255)
    assert dict(e.options) == options
    await action(hass, e, model, "save_properties")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[PROPERTIES]["layers"]["badge"]["fields"]["layout"]["width"] == 12
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == files


@pytest.mark.parametrize(
    "kind", ["parent", "badge", "asset", "hidden", "token", "settings", "source"]
)
async def test_relevant_changes_reject_without_saving(hass, tmp_path, kind):
    e, model = await setup(hass, tmp_path)
    if kind in ("parent", "badge"):
        hass.states.async_set("sensor." + kind, "30")
        await hass.async_block_till_done(wait_background_tasks=True)
    elif kind == "hidden":
        hass.states.async_set("binary_sensor.badge", "off")
        await hass.async_block_till_done(wait_background_tasks=True)
    elif kind == "asset":
        Image.new("RGBA", (8, 6), "blue").save(tmp_path / "badge.png")
    elif kind == "token":
        node(model)["canvas_revision"] = "0" * 64
    elif kind == "settings":
        hass.config_entries.async_update_entry(e, options={**e.options, "quality": 75})
        await hass.async_block_till_done(wait_background_tasks=True)
    else:
        path = tmp_path / "scene.yaml"
        path.write_text(path.read_text().replace("top: 5", "top: 6"))
    before = deepcopy(dict(e.options))
    with pytest.raises(HomeAssistantError, match="changed|refresh"):
        await action(hass, e, model, "save_properties")
    assert dict(e.options) == before


@pytest.mark.parametrize(
    "entity,accepted",
    [("sensor.other", True), ("sensor.badge", False), ("sensor.parent", False)],
)
async def test_state_changes_during_preview_are_scoped(
    hass, tmp_path, entity, accepted
):
    e, model = await setup(hass, tmp_path)
    original = hass.async_add_executor_job

    async def executor(target, *args):
        result = await original(target, *args)
        if target is render_preview:
            hass.states.async_set(entity, "30")
        return result

    before = deepcopy(dict(e.options))
    with patch.object(hass, "async_add_executor_job", side_effect=executor):
        if accepted:
            await action(hass, e, model, "save_properties")
        else:
            with pytest.raises(HomeAssistantError, match="changed"):
                await action(hass, e, model, "save_properties")
            assert dict(e.options) == before


async def test_new_draft_dependencies_are_still_guarded(hass, tmp_path):
    e, model = await setup(hass, tmp_path)
    hass.states.async_set("sensor.new", "12")
    original = hass.async_add_executor_job

    async def executor(target, *args):
        result = await original(target, *args)
        if target is render_preview:
            hass.states.async_set("sensor.new", "20")
        return result

    before = deepcopy(dict(e.options))
    with patch.object(hass, "async_add_executor_job", side_effect=executor):
        with pytest.raises(HomeAssistantError, match="draft object changed"):
            await action(
                hass,
                e,
                model,
                "save_properties",
                {"fields": {"layout": {"width": "{{ states('sensor.new') | float }}"}}},
            )
    assert dict(e.options) == before


async def test_root_token_is_exposed_and_survives_other_layer_changes(hass, tmp_path):
    e, model = await setup(hass, tmp_path)
    root = next(n for n in model["layers"] if n["id"] == "unrelated")
    assert root["canvas_revision"] == node(model, "unrelated")["canvas_revision"]
    hass.states.async_set("sensor.sibling", "updated")
    await hass.async_block_till_done(wait_background_tasks=True)
    result = await action(
        hass,
        e,
        model,
        layer_id="unrelated",
        expected_object_revision=root["canvas_revision"],
    )
    assert result["width"] == 100


@pytest.mark.parametrize(
    "entity,accepted", [("sensor.other", True), ("sensor.badge", False)]
)
async def test_final_source_check_cannot_hide_relevant_state_changes(
    hass, tmp_path, entity, accepted
):
    from custom_components.image_compositor.layout_editor import read_revision

    e, model = await setup(hass, tmp_path)
    original = hass.async_add_executor_job
    reads = 0

    async def executor(target, *args):
        nonlocal reads
        result = await original(target, *args)
        if target is read_revision:
            reads += 1
            if reads == 2:
                hass.states.async_set(entity, "30")
        return result

    before = deepcopy(dict(e.options))
    with patch.object(hass, "async_add_executor_job", side_effect=executor):
        if accepted:
            await action(hass, e, model, "save_properties")
        else:
            with pytest.raises(HomeAssistantError, match="changed"):
                await action(hass, e, model, "save_properties")
            assert dict(e.options) == before


@pytest.mark.parametrize("identifier", ["badge", "unrelated"])
@pytest.mark.parametrize(
    "properties", [{"fields": {"layout": {"width": 12}}}, {"left": "60%"}]
)
async def test_template_condition_canvas_previews_and_save_keep_raw_definitions(
    hass, tmp_path, identifier, properties
):
    e, model = await setup(hass, tmp_path, template_conditions=True)
    definitions = deepcopy(e.runtime_data.editor_definitions)
    files = {p: p.read_bytes() for p in tmp_path.iterdir()}
    options = deepcopy(dict(e.options))
    guard = node(model, identifier)["canvas_revision"]
    for _ in range(2):
        result = await action(
            hass,
            e,
            model,
            properties=properties,
            layer_id=identifier,
            expected_object_revision=guard,
        )
        assert result["png"]
        assert e.runtime_data.editor_definitions == definitions
        assert dict(e.options) == options
    await action(
        hass,
        e,
        model,
        "save_properties",
        properties,
        layer_id=identifier,
        expected_object_revision=guard,
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert e.options[PROPERTIES]["layers"][identifier] == properties
    assert e.runtime_data.editor_definitions == definitions
    assert {p: p.read_bytes() for p in tmp_path.iterdir()} == files
