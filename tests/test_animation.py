"""Focused timeline, RGBA, bounds and HA playback regressions."""

import asyncio
from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol
from homeassistant.components.camera import async_get_image as camera_image
from homeassistant.components.image import async_get_image as entity_image
from homeassistant.util import dt as dt_util
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.animation import (
    sample_layer,
    validate_animation,
)
from custom_components.image_compositor.camera import CompositorCamera
from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.coordinator import CompositorCoordinator
from custom_components.image_compositor.renderer import RenderedFrame, SceneRenderer
from custom_components.image_compositor.scene import load_scene

SCENE = """
version: 1
canvas: {width: 20, height: 10}
animation: {duration: 1, fps: 4, loop: true}
layers:
  - id: dot
    source: dot.png
    opacity: 0.5
    animate:
      left: {from: '10%', to: '90%'}
    layout: {left: '10%', top: '50%', width: 2}
  - id: foreground
    source: green.png
    layout: {left: 6, top: 5, width: 2}
"""


def write_scene(tmp_path, text=SCENE):
    Image.new("RGBA", (2, 2), (255, 0, 0, 255)).save(tmp_path / "dot.png")
    Image.new("RGBA", (2, 2), (0, 255, 0, 255)).save(tmp_path / "green.png")
    (tmp_path / "scene.yaml").write_text(text)
    return load_scene(tmp_path, "scene.yaml")


def test_render_webp_alpha_draw_order_cache_and_snapshots(tmp_path):
    scene = write_scene(tmp_path)
    renderer = SceneRenderer(
        tmp_path,
        tmp_path,
        output_format="png",
        output_sizes={"image": (0, 0), "camera": (10, 5)},
    )
    frame = renderer.render(scene)
    assert renderer.render(scene) is frame
    assert frame.render_time > 0
    assert frame.frame_durations_ms == (250, 250, 250, 250)
    assert frame.content_type_for("image") == "image/webp"
    assert frame.content_type_for("camera") == "image/jpeg"
    animated = Image.open(BytesIO(frame.content_for("image")))
    assert animated.n_frames == 4
    assert animated.info["loop"] == 0
    for index, x in enumerate((2, 6, 10, 14)):
        animated.seek(index)
        image = animated.convert("RGBA")
        assert animated.info["duration"] == 250
        assert image.getpixel((x, 5)) == (
            (0, 255, 0, 255) if x == 6 else (255, 0, 0, 128)
        )
        assert image.getpixel((0, 0))[3] == 0
        if index:
            assert image.getpixel((2, 5))[3] == 0  # No previous-frame trails.
    assert len(frame.camera_frames) == 4
    with patch("custom_components.image_compositor.renderer.MAX_ANIMATION_BYTES", 1):
        with pytest.raises(ValueError, match="64 MiB"):
            renderer.render(scene, force=True)
    assert renderer._frame is frame
    assert frame.content_for("camera") == frame.camera_frames[0]
    assert Image.open(BytesIO(frame.camera_frames[0])).size == (10, 5)
    # Updating a track changes the cache key and a one-shot reaches the endpoint.
    scene["animation"]["loop"] = False
    changed = renderer.render(scene)
    assert changed is not frame
    animated = Image.open(BytesIO(changed.content_for("image")))
    assert animated.info["loop"] == 1
    animated.seek(animated.n_frames - 1)
    assert animated.convert("RGBA").getpixel((18, 5)) == (255, 0, 0, 128)


def test_track_easing_rotation_pulse_and_bounds(tmp_path):
    scene = write_scene(tmp_path)
    layer = scene["layers"][0]
    layer["animate"] = {
        "rotation": {"from": 0, "to": 360, "easing": "linear", "ping_pong": False},
        "opacity": {"from": 0, "to": 1, "easing": "ease_in_out", "ping_pong": True},
        "top": {"from": "0%", "to": 10, "easing": "linear", "ping_pong": False},
    }
    sampled = sample_layer(layer, 0.5, scene["canvas"])
    assert sampled["rotation"] == 180
    assert sampled["opacity"] == 1
    assert sampled["layout"]["top"] == 5
    assert sample_layer(layer, 0, scene["canvas"])["opacity"] == 0
    assert sample_layer(layer, 1, scene["canvas"])["opacity"] == 0
    assert layer["layout"]["top"] == "50%"  # Sampling never mutates a snapshot.
    layer["animate"]["opacity"]["to"] = 2
    with pytest.raises(ValueError):
        SceneRenderer(tmp_path, tmp_path).render(scene)
    for settings in (
        {"fps": True},
        {"fps": 31},
        {"duration": 10, "fps": 20},
        {"duration": 0},
        {"loop": "yes"},
    ):
        with pytest.raises((vol.Invalid, ValueError)):
            validate_animation(settings)
    # Actual raster rotation is clockwise, fixed-footprint and alpha-safe.
    scene = write_scene(tmp_path)
    art = Image.new("RGBA", (3, 3))
    art.putpixel((1, 0), (255, 0, 0, 255))
    art.save(tmp_path / "dot.png")
    scene["canvas"].update(width=5, height=5)
    scene["layers"] = scene["layers"][:1]
    layer = scene["layers"][0]
    layer["opacity"] = 1
    layer["layout"].update(width=3, left="50%", top="50%")
    layer["animate"] = {
        "rotation": {"from": 0, "to": 360, "easing": "linear", "ping_pong": False}
    }
    frame = SceneRenderer(tmp_path, tmp_path).render(scene)
    decoded = Image.open(BytesIO(frame.content))
    assert decoded.convert("RGBA").getpixel((2, 1)) == (255, 0, 0, 255)
    decoded.seek(1)
    assert decoded.convert("RGBA").getpixel((3, 2)) == (255, 0, 0, 255)
    # Width tracks always resize original artwork, never an already shrunken base.
    art = Image.new("RGBA", (8, 8))
    for x in range(8):
        for y in range(8):
            art.putpixel((x, y), (255, 0, 0, 255) if x % 2 == 0 else (0, 0, 255, 255))
    art.save(tmp_path / "dot.png")
    scene["canvas"].update(width=10, height=10)
    scene["animation"]["loop"] = False
    layer["layout"]["width"] = 2
    layer["animate"] = {
        "width": {"from": 2, "to": 8, "easing": "linear", "ping_pong": False}
    }
    frame = SceneRenderer(tmp_path, tmp_path).render(scene)
    decoded = Image.open(BytesIO(frame.content))
    decoded.seek(decoded.n_frames - 1)
    assert decoded.convert("RGBA").getpixel((1, 5)) == (255, 0, 0, 255)
    assert decoded.convert("RGBA").getpixel((2, 5)) == (0, 0, 255, 255)
    # Reject excessive frame area before decoding or allocating a loop.
    scene = write_scene(tmp_path)
    scene["canvas"].update(width=4096, height=3000)
    scene["animation"]["fps"] = 12
    with pytest.raises(ValueError, match="64 megapixels"):
        SceneRenderer(tmp_path, tmp_path).render(scene)


async def test_ha_animation_state_dependencies_mime_and_availability(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    write_scene(
        tmp_path,
        SCENE.replace(
            "    opacity: 0.5",
            """    conditions:
      - condition: state
        entity_id: fan.office
        state: 'on'
    opacity: 0.5""",
        ).replace("to: '90%'", "to: \"{{ states('input_number.position') }}%\""),
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Animated",
        unique_id="scene.yaml",
        data={"scene_file": "scene.yaml"},
        options={
            "entity_types": ["image", "camera"],
            "output_format": "png",
            "debounce_ms": 0,
            "availability_template": "{{ is_state('input_boolean.ready', 'on') }}",
        },
    )
    entry.add_to_hass(hass)
    hass.states.async_set("input_boolean.ready", "on")
    hass.states.async_set("fan.office", "on")
    hass.states.async_set("input_number.position", "90")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success, c.last_exception
    assert "input_number.position" in c._dependencies.entities
    assert (await entity_image(hass, "image.animated")).content_type == "image/webp"
    assert (await camera_image(hass, "camera.animated")).content_type == "image/jpeg"
    before = c.data
    hass.states.async_set("input_number.position", "70")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data is not before
    assert hass.states.get("image.animated").attributes["animated"] is True
    hass.states.async_set("fan.office", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (await entity_image(hass, "image.animated")).content_type == "image/png"
    assert (await camera_image(hass, "camera.animated")).content_type == "image/jpeg"
    assert not c.data.camera_frames
    # Failed timeline reload keeps the last good bytes.
    previous = c.data
    (tmp_path / "scene.yaml").write_text(SCENE.replace("fps: 4", "fps: 99"))
    c.reload_scene = True
    await c.async_refresh()
    assert not c.last_update_success
    assert c.data is previous
    (tmp_path / "scene.yaml").write_text(SCENE)
    await c.async_refresh()
    assert c.last_update_success
    hass.states.async_set("input_boolean.ready", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert hass.states.get("camera.animated").state == "unavailable"


async def test_camera_cached_loop_replacement_and_pause(hass):
    entry = MockConfigEntry(domain=DOMAIN, title="Animation", data={})
    entry.add_to_hass(hass)
    c = entry.runtime_data = CompositorCoordinator(hass, entry)
    c.data = RenderedFrame(
        b"snapshot",
        dt_util.utcnow(),
        camera_frames=(b"a", b"b"),
        frame_durations_ms=(100, 100),
    )
    camera = CompositorCamera(entry)
    packets = []
    looped, replaced = asyncio.Event(), asyncio.Event()

    async def write(packet):
        packets.append(packet)
        if len(packets) >= 6:
            looped.set()
        if packet.endswith(b"new\r\n"):
            replaced.set()

    with patch(
        "custom_components.image_compositor.camera.web.StreamResponse"
    ) as response:
        response.return_value.prepare = AsyncMock()
        response.return_value.write = AsyncMock(side_effect=write)
        task = asyncio.create_task(camera.handle_async_mjpeg_stream(object()))
        try:
            await asyncio.wait_for(looped.wait(), 3)
            assert any(p.endswith(b"a\r\n") for p in packets)
            assert any(p.endswith(b"b\r\n") for p in packets)
            assert all(b"Content-Type: image/jpeg" in p for p in packets)
            c.async_set_updated_data(RenderedFrame(b"new", dt_util.utcnow()))
            await asyncio.wait_for(replaced.wait(), 2)
            c.scene_available = False
            c.async_set_updated_data(c.data)
            await asyncio.wait_for(task, 2)
        finally:
            await c.stop()
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
    assert not c._listeners
    assert not c._stream_events


@pytest.mark.parametrize("fps", [24, 30])
def test_standard_video_rates_preserve_duration_and_budgets(tmp_path, fps):
    scene = write_scene(
        tmp_path, SCENE.replace("duration: 1, fps: 4", f"duration: 2, fps: {fps}")
    )
    frame = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"image": (0, 0), "camera": (0, 0)}
    ).render(scene)
    assert len(frame.frame_durations_ms) == fps * 2
    assert len(frame.camera_frames) == fps * 2
    assert sum(frame.frame_durations_ms) == 2000
    clip = Image.open(BytesIO(frame.content_for("image")))
    duration = 0
    for index in range(clip.n_frames):
        clip.seek(index)
        clip.load()
        duration += clip.info["duration"]
    assert duration == 2000  # WebP may merge visually identical samples.
    with pytest.raises(vol.Invalid, match="2–120"):
        validate_animation({"fps": fps, "duration": 10})
    scene["canvas"].update(width=1920, height=1080)
    with pytest.raises(ValueError, match="64 megapixels"):
        SceneRenderer(tmp_path, tmp_path).render(scene)
