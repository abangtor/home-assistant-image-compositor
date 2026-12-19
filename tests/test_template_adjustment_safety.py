"""Independent expression-preservation and canonical wrapper boundary checks."""

import base64
import math

import pytest
from homeassistant.exceptions import TemplateError
from homeassistant.helpers.template import Template

from custom_components.image_compositor.resolution import coordinate
from custom_components.image_compositor.template_adjustment import (
    adjusted_template,
    template_control,
)


def control(source="{{ value }}", resolved=25, kind="left", size=200):
    result = template_control(source, resolved, kind, size)
    assert result["supported"], result
    return result


@pytest.mark.parametrize("kind", ["left", "top"])
@pytest.mark.parametrize("future,expected", [(30, 40), ("25%", 60)])
async def test_position_wrapper_preserves_future_numeric_or_percent_units(
    hass, kind, future, expected
):
    wrapper = adjusted_template(
        control(resolved="25%", kind=kind), pixels=10, percent=5
    )
    result = Template(wrapper, hass).async_render({"value": future})
    assert coordinate(result, 200) == pytest.approx(expected)


async def test_percent_suffix_wrapper_keeps_literal_units_and_jinja(hass):
    wrapper = adjusted_template(control("{{ value }}%", "25%"), pixels=10, percent=5)
    result = Template(wrapper, hass).async_render({"value": 25})
    assert coordinate(result, 200) == pytest.approx(60)


@pytest.mark.parametrize("future,expected", [(30, 60), ("25%", 100), ("auto", "auto")])
async def test_width_wrapper_keeps_future_auto_or_numeric_percent_units(
    hass, future, expected
):
    wrapper = adjusted_template(control(resolved=25, kind="width"), factor=2)
    result = Template(wrapper, hass).async_render({"value": future})
    if expected == "auto":
        assert result == expected
    else:
        assert coordinate(result, 200) == pytest.approx(expected)


async def test_rotation_is_relative_to_future_expression_not_baked_pose(hass):
    wrapper = adjusted_template(control(resolved=30, kind="rotation"), pixels=45)
    assert Template(wrapper, hass).async_render({"value": 350}) == 395


async def test_original_expression_is_evaluated_once_per_render(hass):
    calls = []

    def get_value():
        calls.append(True)
        return 25

    wrapper = adjusted_template(control("{{ get_value() }}", 25), pixels=10)
    result = Template(wrapper, hass).async_render({"get_value": get_value})
    assert coordinate(result, 200) == 35
    assert calls == [True]


async def test_conditional_expression_and_json_escaping_remain_valid(hass):
    source = '{{ value if enabled else values["odd\\"key"] }}'
    wrapper = adjusted_template(control(source, 25, "width"), factor=2)
    template = Template(wrapper, hass)
    assert (
        template.async_render(
            {"value": 25, "enabled": False, "values": {'odd"key': 30}}
        )
        == 60
    )


@pytest.mark.parametrize(
    "source",
    [
        "{% macro value() %}25{% endmacro %}{{ value() }}",
        "{{ value }} {{ other }}",
        "prefix {{ value }}",
        "{{ value }}px",
        "{{ value }}% extra",
        '{{ "' + "x" * 5000 + '" }}',
    ],
)
def test_unsupported_templates_never_gain_graphical_rewrite_permission(source):
    result = template_control(source, 25, "left", 200)
    assert not result["supported"]


@pytest.mark.parametrize("value", [math.nan, math.inf, -math.inf, 1e13])
def test_nonfinite_or_oversized_adjustments_are_rejected(value):
    with pytest.raises((ValueError, TypeError)):
        adjusted_template(control(), pixels=value)


async def test_future_invalid_expression_values_do_not_silently_become_zero(hass):
    wrapper = adjusted_template(control(), pixels=10)
    with pytest.raises(TemplateError):
        Template(wrapper, hass).async_render({"value": "unavailable"})


def test_canonical_rebase_does_not_nest_wrappers_or_trust_modified_body():
    wrapper = adjusted_template(control(), pixels=10)
    initial_size = len(wrapper)
    for index in range(50):
        parsed = control(wrapper, 35)
        wrapper = adjusted_template(parsed, pixels=index)
    assert len(wrapper) < initial_size + 100
    assert not template_control(wrapper + "forged", 35, "left", 200)["supported"]


@pytest.mark.parametrize(
    "source",
    [
        "{{" + "(" * 1000 + "1" + ")" * 1000 + "}}",
        "{# ic-adjust:"
        + base64.b64encode(("[" * 1500 + "0" + "]" * 1500).encode()).decode()
        + " #}{{25}}",
    ],
)
def test_deep_bounded_inputs_are_refused_not_unhandled_recursion(source):
    assert not template_control(source, 25, "left", 200)["supported"]


def test_nested_wrapper_source_is_not_allowed_after_statement_support():
    from custom_components.image_compositor.template_adjustment import expression

    wrapped = adjusted_template(control(), pixels=5)
    with pytest.raises(ValueError, match="Nested"):
        expression(wrapped)
