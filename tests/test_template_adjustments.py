"""JS-generated wrappers stay canonical and valid in the HA-side recognizer."""

import json
from pathlib import Path

import pytest
from homeassistant.helpers.template import Template

from custom_components.image_compositor.template_adjustment import template_control

CASES = json.loads(
    (Path(__file__).parent / "fixtures/own-template-adjustments.json").read_text()
)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
async def test_client_wrapper_matches_server_and_native_ha(hass, case):
    control = template_control(
        case["wrapper"], case["rendered"], case["kind"], case["size"]
    )
    assert control["supported"], control
    assert control["source"] == case["control"]["source"]
    rendered = Template(case["wrapper"], hass).async_render()
    expected = case["rendered"]
    if isinstance(expected, str):
        assert str(rendered).endswith("%")
        assert float(str(rendered)[:-1]) == pytest.approx(float(expected[:-1]))
    else:
        assert float(rendered) == pytest.approx(expected)


def test_huge_resolved_angle_is_inspector_only_not_silently_rounded():
    control = template_control("{{ 1e20 }}", 1e20, "rotation", 100)
    assert not control["supported"] and "precise" in control["reason"]


async def test_future_native_boolean_stays_invalid_not_coerced_to_one(hass):
    from homeassistant.exceptions import TemplateError

    from custom_components.image_compositor.template_adjustment import adjusted_template

    source = "{{ 1 if states('sensor.test') == 'one' else true }}"
    control = template_control(source, 1, "left", 100)
    wrapped = adjusted_template(control, pixels=1)
    hass.states.async_set("sensor.test", "one")
    assert float(Template(wrapped, hass).async_render()) == 2
    hass.states.async_set("sensor.test", "other")
    with pytest.raises(TemplateError):
        Template(wrapped, hass).async_render()
