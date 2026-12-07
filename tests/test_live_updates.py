"""Focused regressions for prompt dependencies, in-flight changes and live frames."""

import asyncio
from datetime import timedelta
from io import BytesIO
from unittest.mock import AsyncMock, patch

from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.camera import CompositorCamera
from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.coordinator import CompositorCoordinator
from custom_components.image_compositor.renderer import RenderedFrame


async def setup_scene(hass, tmp_path, debounce=0):
    hass.config.config_dir = str(tmp_path)
    Image.new("RGBA", (1, 1), (255, 0, 0, 255)).save(tmp_path / "red.png")
    (tmp_path / "scene.yaml").write_text("""
version: 1
canvas: {width: 1, height: 1}
watch_entities: [input_boolean.extra]
variables:
  selected: "{{ states('input_text.selected') }}"
  level: "{{ (state_attr(selected, 'brightness') | float(0)) / 255 }}"
layers:
  - id: light
    source: red.png
    opacity: "{{ level }}"
    conditions:
      - condition: or
        conditions:
          - condition: state
            entity_id: light.gate
            state: 'on'
          - condition: template
            value_template: "{{ is_state('binary_sensor.override', 'on') }}"
""")
    for entity, state, attributes in (
        ("input_text.selected", "light.first", {}),
        ("light.first", "on", {"brightness": 32}),
        ("light.second", "on", {"brightness": 64}),
        ("light.gate", "on", {}),
        ("binary_sensor.override", "off", {}),
    ):
        hass.states.async_set(entity, state, attributes)
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Floorplan",
        unique_id="scene.yaml",
        data={"name": "Floorplan", "scene_file": "scene.yaml"},
        options={"debounce_ms": debounce, "refresh_interval": 3600},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def alpha(coordinator):
    return Image.open(BytesIO(coordinator.data.content)).getpixel((0, 0))[3]


async def test_immediate_dynamic_and_attribute_dependencies(hass, tmp_path):
    entry = await setup_scene(hass, tmp_path, debounce=5000)
    c = entry.runtime_data
    assert c._dependencies.entities >= {
        "light.first",
        "light.gate",
        "input_text.selected",
        "binary_sensor.override",
        "input_boolean.extra",
    }
    # First event is immediate, even with a 5-second burst cooldown configured.
    # Neither a cooldown timer nor the one-hour periodic refresh is advanced.
    before_url = hass.states.get("image.floorplan").attributes["entity_picture"]
    hass.states.async_set("light.first", "on", {"brightness": 128})
    await hass.async_block_till_done(wait_background_tasks=True)
    assert alpha(c) == 128
    assert hass.states.get("image.floorplan").attributes["entity_picture"] != before_url
    # Test the rest without a burst cooldown; zero is now a UI-supported setting.
    c._burst_delay, c._cooldown_until = 0, 0
    revision = c._state_revision
    hass.states.async_set("sensor.unrelated", "99")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c._state_revision == revision
    hass.states.async_set("input_text.selected", "light.second")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert alpha(c) == 64
    assert "light.second" in c._dependencies.entities
    assert "light.first" not in c._dependencies.entities
    # A branch skipped by HA's OR check still contributes its dependencies.
    hass.states.async_set("light.gate", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert alpha(c) == 0
    hass.states.async_set("binary_sensor.override", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert alpha(c) == 64
    revision = c._state_revision
    hass.states.async_set("input_boolean.extra", "on")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c._state_revision == revision + 1


async def test_change_during_render_is_not_dropped_or_published_stale(hass, tmp_path):
    entry = await setup_scene(hass, tmp_path)
    c = entry.runtime_data
    started, release = asyncio.Event(), asyncio.Event()
    original_job = hass.async_add_executor_job
    real_render = c.renderer.render
    calls, published = [], []

    async def delayed_job(target, *args):
        if target == real_render:
            calls.append(args[0])
            if len(calls) == 1:
                started.set()
                await release.wait()
        return await original_job(target, *args)

    unsubscribe = c.async_add_listener(lambda: published.append(alpha(c)))
    try:
        with patch.object(hass, "async_add_executor_job", side_effect=delayed_job):
            hass.states.async_set("light.first", "on", {"brightness": 64})
            await asyncio.wait_for(started.wait(), 3)
            hass.states.async_set("light.first", "on", {"brightness": 192})
            await hass.async_block_till_done()
            release.set()
            await hass.async_block_till_done(wait_background_tasks=True)
        assert len(calls) == 2
        assert alpha(c) == 192
        assert 64 not in published
    finally:
        release.set()
        unsubscribe()


async def test_camera_live_stream_pushes_and_flushes_each_changed_frame(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="Floorplan", data={})
    entry.add_to_hass(hass)
    c = entry.runtime_data = CompositorCoordinator(hass, entry)
    c.data = RenderedFrame(
        b"native-first", dt_util.utcnow(), outputs={"camera": b"first"}
    )
    camera = CompositorCamera(entry)
    first, second = asyncio.Event(), asyncio.Event()
    packets = []

    async def write(packet):
        packets.append(packet)
        if len(packets) == 2:
            first.set()
        if len(packets) == 4:
            second.set()

    with patch(
        "custom_components.image_compositor.camera.web.StreamResponse"
    ) as response:
        response.return_value.prepare = AsyncMock()
        response.return_value.write = AsyncMock(side_effect=write)
        task = asyncio.create_task(camera.handle_async_mjpeg_stream(object()))
        try:
            await asyncio.wait_for(first.wait(), 2)
            c.async_set_updated_data(
                RenderedFrame(
                    b"native-second",
                    dt_util.utcnow() + timedelta(seconds=1),
                    outputs={"camera": b"second"},
                )
            )
            await asyncio.wait_for(second.wait(), 2)
            assert packets[0] == packets[1]
            assert packets[0].endswith(b"first\r\n")
            assert b"native-" not in packets[0]
            assert packets[2] == packets[3]
            assert packets[2].endswith(b"second\r\n")
            assert b"Content-Type: image/png" in packets[2]
            assert len(c._listeners) == 1
        finally:
            await c.stop()
            await asyncio.wait_for(task, 2)
    assert not c._listeners
    assert not c._stream_events
