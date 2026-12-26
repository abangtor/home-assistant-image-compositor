"""Scene-root availability retains UI compatibility and HA dependency tracking."""

import pytest
import voluptuous as vol
import yaml
from homeassistant.exceptions import TemplateError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.coordinator import async_prepare_scene
from custom_components.image_compositor.scene import validate_scene
from custom_components.image_compositor.scene_export import prepare_export

BASE = "version: 1\ncanvas: {width: 4, height: 4}\nlayers: []\n"
GATE = "{{ is_state('input_boolean.ready', 'on') }}"


async def setup(hass, tmp_path, gate=GATE, ui="", mode=None):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "gate.yaml").write_text(yaml.safe_dump(gate))
    (tmp_path / "scene.yaml").write_text(
        BASE
        + "availability_template: !include gate.yaml\n"
        + (yaml.safe_dump({"availability_mode": mode}) if mode is not None else "")
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="YAML gate",
        data={"name": "YAML gate", "scene_file": "scene.yaml"},
        options={
            "entity_types": ["image", "camera"],
            "debounce_ms": 0,
            "availability_template": ui,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


async def test_gate_tracks_entities_and_recovers_both_outputs(hass, tmp_path):
    entry = await setup(hass, tmp_path)
    c = entry.runtime_data
    assert c.last_update_success
    assert not c.scene_available
    assert c.data is None
    assert "input_boolean.ready" in c._dependencies.entities
    for domain in ("image", "camera"):
        assert hass.states.get(f"{domain}.yaml_gate").state == "unavailable"
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    frame = c.data
    assert frame is not None
    for domain in ("image", "camera"):
        assert hass.states.get(f"{domain}.yaml_gate").state != "unavailable"
    hass.states.async_set("input_boolean.ready", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not c.scene_available
    assert c.data is frame
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.scene_available
    assert c.data is frame


@pytest.mark.parametrize(
    "ui, gate, expected",
    [
        ("{{ true }}", "{{ false }}", True),
        ("{{ false }}", "{{ true }}", False),
        ("  ", "{{ false }}", False),
        ("", "", True),
    ],
)
async def test_ui_precedence(hass, tmp_path, ui, gate, expected):
    entry = await setup(hass, tmp_path, gate, ui)
    assert entry.runtime_data.scene_available is expected
    if ui.strip():
        hass.config_entries.async_update_entry(
            entry, options={**entry.options, "availability_template": ""}
        )
        await hass.async_block_till_done(wait_background_tasks=True)
        assert entry.runtime_data.scene_available is not expected


async def test_reload_changes_and_removes_gate(hass, tmp_path):
    entry = await setup(hass, tmp_path, "{{ false }}")
    c = entry.runtime_data
    (tmp_path / "gate.yaml").write_text(yaml.safe_dump("{{ true }}"))
    c.reload_scene = True
    await c.async_refresh()
    assert c.scene_available
    assert c.data is not None
    (tmp_path / "gate.yaml").write_text(yaml.safe_dump("{{ false }}"))
    c.reload_scene = True
    await c.async_refresh()
    assert not c.scene_available
    (tmp_path / "scene.yaml").write_text(BASE)
    c.reload_scene = True
    await c.async_refresh()
    assert c.scene_available
    assert c._availability_template is None


async def test_runtime_error_fails_closed_and_recovers(hass, tmp_path):
    entry = await setup(hass, tmp_path, "{{ 1 / states('sensor.divisor') | int }}")
    c = entry.runtime_data
    assert not c.scene_available
    assert c.availability_error
    hass.states.async_set("sensor.divisor", "1")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.scene_available
    assert c.availability_error is None
    assert "sensor.divisor" in c._dependencies.entities


async def test_invalid_syntax_rejected_before_installing_scene(hass, tmp_path):
    entry = await setup(hass, tmp_path, "{{ true }}", "{{ true }}")
    c = entry.runtime_data
    previous = c.scene
    (tmp_path / "gate.yaml").write_text(yaml.safe_dump("{{ broken( }}"))
    with pytest.raises(TemplateError):
        await async_prepare_scene(hass, "scene.yaml")
    c.reload_scene = True
    await c.async_refresh()
    assert not c.last_update_success
    assert c.scene is previous


@pytest.mark.parametrize("gate", [False, 1, None, {}, [False], [1], [None], [{}]])
def test_yaml_gate_requires_string(gate):
    with pytest.raises(vol.Invalid):
        validate_scene({**yaml.safe_load(BASE), "availability_template": gate})


def test_export_preserves_included_availability(tmp_path):
    (tmp_path / "gate.yaml").write_text(yaml.safe_dump(GATE))
    path = tmp_path / "scene.yaml"
    path.write_text(BASE + "availability_template: !include gate.yaml\n")
    original = path.read_bytes()
    scene, exported = prepare_export(tmp_path, "scene.yaml", [], {}, {})
    assert scene["availability_template"] == GATE
    assert yaml.safe_load(exported["text"])["availability_template"] == GATE
    assert path.read_bytes() == original


async def test_list_is_and_and_tracks_every_gate(hass, tmp_path):
    gates = [GATE, "{{ is_state('input_boolean.other', 'on') }}"]
    e = await setup(hass, tmp_path, gates)
    c = e.runtime_data
    assert not c.scene_available and c.data is None
    assert {"input_boolean.ready", "input_boolean.other"} <= c._dependencies.entities
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not c.scene_available
    hass.states.async_set("input_boolean.other", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    frame = c.data
    assert c.scene_available and frame is not None
    hass.states.async_set("input_boolean.ready", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not c.scene_available and c.data is frame
    for domain in ("image", "camera"):
        assert hass.states.get(f"{domain}.yaml_gate").state == "unavailable"


async def test_error_does_not_skip_later_templates_and_recovers(hass, tmp_path):
    e = await setup(hass, tmp_path, ["{{ 1 / states('sensor.divisor') | int }}", GATE])
    c = e.runtime_data
    assert not c.scene_available and c.availability_error
    assert "input_boolean.ready" in c._dependencies.entities
    hass.states.async_set("sensor.divisor", "1")
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.scene_available and c.availability_error is None


@pytest.mark.parametrize("gates", [[], ["", "  "], ["{{ true }}", ["{{ true }}"]]])
async def test_empty_blank_and_nested_lists(hass, tmp_path, gates):
    e = await setup(hass, tmp_path, gates)
    assert e.runtime_data.scene_available and e.runtime_data.data is not None


async def test_ui_replaces_whole_list_and_clear_restores_it(hass, tmp_path):
    e = await setup(hass, tmp_path, [GATE, "{{ false }}"], "{{ true }}")
    assert e.runtime_data.scene_available
    assert "input_boolean.ready" not in e.runtime_data._dependencies.entities
    hass.config_entries.async_update_entry(
        e, options={**e.options, "availability_template": ""}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not e.runtime_data.scene_available
    assert "input_boolean.ready" in e.runtime_data._dependencies.entities


async def test_every_list_template_validated_even_when_ui_overrides(hass, tmp_path):
    e = await setup(hass, tmp_path, ["{{ true }}"], "{{ true }}")
    c = e.runtime_data
    old = c.scene
    (tmp_path / "gate.yaml").write_text(
        yaml.safe_dump(["{{ false }}", "{{ broken( }}"])
    )
    with pytest.raises(TemplateError):
        await async_prepare_scene(hass, "scene.yaml")
    c.reload_scene = True
    await c.async_refresh()
    assert not c.last_update_success and c.scene is old


async def test_reloading_list_removes_old_entity_dependencies(hass, tmp_path):
    e = await setup(hass, tmp_path, [GATE])
    c = e.runtime_data
    (tmp_path / "gate.yaml").write_text("[]")
    c.reload_scene = True
    await c.async_refresh()
    assert c.scene_available and c._availability_template is None
    assert "input_boolean.ready" not in c._dependencies.entities


def test_include_merge_list_composition_and_export(tmp_path):
    from custom_components.image_compositor.scene import load_scene

    (tmp_path / "common.yaml").write_text(
        yaml.safe_dump({"availability_template": [GATE]})
    )
    (tmp_path / "other.yaml").write_text(
        yaml.safe_dump({"availability_template": "{{ true }}"})
    )
    # Availability-only fragments compose recursively, without needing layers.
    (tmp_path / "combined.yaml").write_text(
        "<<: [!include common.yaml, !include other.yaml]\n"
        "availability_template: ['{{ 1 }}']\n"
    )
    root = tmp_path / "scene.yaml"
    root.write_text(
        BASE + "<<: !include combined.yaml\navailability_template: ['{{ 2 }}']\n"
    )
    expected = [GATE, "{{ true }}", "{{ 1 }}", "{{ 2 }}"]
    assert load_scene(tmp_path, "scene.yaml")["availability_template"] == expected
    scene, result = prepare_export(tmp_path, "scene.yaml", [], {}, {})
    assert scene["availability_template"] == expected
    assert yaml.safe_load(result["text"])["availability_template"] == expected


def test_directory_and_nested_list_includes(tmp_path):
    from custom_components.image_compositor.scene import load_scene

    parts = tmp_path / "gates"
    parts.mkdir()
    (parts / "01.yaml").write_text(yaml.safe_dump([GATE]))
    (parts / "02.yaml").write_text(yaml.safe_dump(["{{ true }}"]))
    root = tmp_path / "scene.yaml"
    root.write_text(BASE + "availability_template: !include_dir_merge_list gates\n")
    assert load_scene(tmp_path, "scene.yaml")["availability_template"] == [
        GATE,
        "{{ true }}",
    ]
    root.write_text(
        BASE + "availability_template:\n  - !include gates/01.yaml\n  - '{{ true }}'\n"
    )
    assert load_scene(tmp_path, "scene.yaml")["availability_template"] == [
        GATE,
        "{{ true }}",
    ]


def test_scalar_only_merges_retain_existing_override_semantics(tmp_path):
    from custom_components.image_compositor.scene import load_scene

    (tmp_path / "base.yaml").write_text("availability_template: '{{ false }}'\n")
    (tmp_path / "scene.yaml").write_text(
        BASE + "<<: !include base.yaml\navailability_template: '{{ true }}'\n"
    )
    assert load_scene(tmp_path, "scene.yaml")["availability_template"] == "{{ true }}"


def test_list_resource_and_cycle_guards():
    from custom_components.image_compositor.availability import availability_templates

    circular = []
    circular.append(circular)
    deep = []
    for _ in range(17):
        deep = [deep]
    for value in (circular, deep, ["{{ true }}"] * 129, [[]] * 4097):
        with pytest.raises(vol.Invalid):
            availability_templates(value)


@pytest.mark.parametrize("mode", ["and", "or"])
@pytest.mark.parametrize(
    "values",
    [[], [False], [True], [False, True], [True, False], [True, True], [False, False]],
)
async def test_availability_mode_truth_table(hass, tmp_path, mode, values):
    gates = ["{{ true }}" if value else "{{ false }}" for value in values]
    e = await setup(hass, tmp_path, gates, mode=mode)
    expected = (any(values) if mode == "or" else all(values)) if values else True
    assert e.runtime_data.scene_available is expected
    for domain in ("image", "camera"):
        assert (
            hass.states.get(f"{domain}.yaml_gate").state != "unavailable"
        ) is expected


async def test_or_tracks_every_gate_and_mode_reload(hass, tmp_path):
    other = "{{ is_state('input_boolean.other', 'on') }}"
    hass.states.async_set("input_boolean.ready", "on")
    e = await setup(hass, tmp_path, [GATE, other], mode="or")
    c = e.runtime_data
    assert c.scene_available
    assert {"input_boolean.ready", "input_boolean.other"} <= c._dependencies.entities
    hass.states.async_set("input_boolean.other", "on")
    hass.states.async_set("input_boolean.ready", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.scene_available
    path = tmp_path / "scene.yaml"
    path.write_text(
        path.read_text().replace("availability_mode: or", "availability_mode: and")
    )
    c.reload_scene = True
    await c.async_refresh()
    assert not c.scene_available
    hass.states.async_set("input_boolean.ready", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.scene_available


@pytest.mark.parametrize("mode, expected", [("and", False), ("or", True)])
@pytest.mark.parametrize(
    "gates", [["{{ 1 / 0 }}", "{{ true }}"], ["{{ true }}", "{{ 1 / 0 }}"]]
)
async def test_mode_runtime_errors_are_false_entries(
    hass, tmp_path, mode, expected, gates
):
    e = await setup(hass, tmp_path, gates, mode=mode)
    assert e.runtime_data.scene_available is expected
    assert e.runtime_data.availability_error


async def test_or_error_can_recover_and_ui_still_overrides(hass, tmp_path):
    e = await setup(
        hass, tmp_path, ["{{ 1 / states('sensor.divisor') | int }}", GATE], mode="or"
    )
    c = e.runtime_data
    assert not c.scene_available and c.availability_error
    hass.states.async_set("sensor.divisor", "1")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.scene_available and c.availability_error is None
    hass.config_entries.async_update_entry(
        e, options={**e.options, "availability_template": "{{ false }}"}
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not e.runtime_data.scene_available


@pytest.mark.parametrize("mode", ["xor", "AND", "OR", "", None, False, [], {}])
def test_invalid_availability_modes(mode):
    with pytest.raises(vol.Invalid):
        validate_scene({**yaml.safe_load(BASE), "availability_mode": mode})


def test_merged_mode_local_precedence_and_export(tmp_path):
    from custom_components.image_compositor.scene import load_scene

    (tmp_path / "common.yaml").write_text(
        "availability_mode: or\navailability_template: ['{{ false }}']\n"
    )
    path = tmp_path / "scene.yaml"
    path.write_text(
        BASE + "<<: !include common.yaml\navailability_template: ['{{ true }}']\n"
    )
    assert load_scene(tmp_path, "scene.yaml")["availability_mode"] == "or"
    path.write_text(path.read_text() + "availability_mode: and\n")
    assert load_scene(tmp_path, "scene.yaml")["availability_mode"] == "and"
    scene, result = prepare_export(tmp_path, "scene.yaml", [], {}, {})
    assert scene["availability_mode"] == "and"
    assert yaml.safe_load(result["text"])["availability_mode"] == "and"
