"""Focused badge-alpha, validation and reactive icon checks."""

from io import BytesIO

import pytest
import voluptuous as vol
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.icons import render_icon
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import ICON_STYLE, load_scene


def test_badge_alpha_and_shared_layer_composition(tmp_path):
    (tmp_path / "scene.yaml").write_text("""
version: 1
canvas: {width: 32, height: 32}
layers:
  - id: badge
    icon: mdi:square
    opacity: 0.5
    icon_style:
      size: 16
      padding: 8
      opacity: 0
      background: '#0000ff80'
      background_opacity: 0.5
      shape: rectangle
""")
    scene = load_scene(tmp_path, "scene.yaml")
    assert scene["layers"][0]["layout"]["width"] == "auto"
    renderer = SceneRenderer(tmp_path, tmp_path)
    frame = renderer.render(scene)
    assert Image.open(BytesIO(frame.content)).getpixel((16, 16)) == (0, 0, 255, 32)
    assert renderer.render(scene) is frame
    layer = scene["layers"][0]
    layer["opacity"] = 1
    layer["icon_style"].update(opacity=0.5, color="#ff0000", background_opacity=0)
    frame = renderer.render(scene)
    assert Image.open(BytesIO(frame.content)).getpixel((16, 16)) == (255, 0, 0, 128)
    layer["icon_style"].update(border_color="#00ff00", border_width=2)
    frame = renderer.render(scene)
    assert Image.open(BytesIO(frame.content)).getpixel((0, 16)) == (0, 255, 0, 255)
    layer["icon_style"].update(shape="circle", border_width=0, background_opacity=1)
    frame = renderer.render(scene)
    assert Image.open(BytesIO(frame.content)).getpixel((0, 0))[3] == 0


def test_icon_validation(tmp_path):
    with pytest.raises(ValueError, match="Unknown bundled"):
        render_icon("mdi:not-a-real-icon", ICON_STYLE({}))
    with pytest.raises(ValueError, match="mdi:"):
        render_icon("https://example.org/icon.svg", ICON_STYLE({}))
    for fields in (
        "icon: mdi:home\n    source: home.png",
        "opacity: 1",
        "source: home.png\n    icon_style: {size: 32}",
    ):
        (tmp_path / "scene.yaml").write_text(
            "version: 1\ncanvas: {width: 32, height: 32}\nlayers:\n  - id: bad\n    "
            + fields
        )
        with pytest.raises(vol.Invalid):
            load_scene(tmp_path, "scene.yaml")
    # Tiny badges still work with the default rounded-corner radius.
    assert render_icon("mdi:home", ICON_STYLE({"size": 1, "padding": 0})).size == (1, 1)


async def test_icon_templates_react_to_attribute_changes(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text("""
version: 1
canvas: {width: 48, height: 48}
layers:
  - id: badge
    icon: >-
      {{ 'mdi:lightbulb' if is_state('light.test', 'on') else 'mdi:lightbulb-off' }}
    icon_style:
      color: "{{ '#ffcc00' if is_state('light.test', 'on') else '#ffffff' }}"
      background_opacity: >-
        {{ (state_attr('light.test', 'brightness') | float(0)) / 255 }}
    layout: {left: '50%', top: '50%'}
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Icons",
        unique_id="scene.yaml",
        data={"name": "Icons", "scene_file": "scene.yaml"},
        options={"debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("light.test", "on", {"brightness": 32})
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    assert "light.test" in c._dependencies.entities
    first = c.data.content
    hass.states.async_set("light.test", "on", {"brightness": 255})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data.content != first
    second = c.data.content
    hass.states.async_set("light.test", "off", {"brightness": 255})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data.content != second
    assert await hass.config_entries.async_unload(entry.entry_id)
