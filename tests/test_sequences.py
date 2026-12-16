"""Focused multi-picture sequence, timing, bounds and UI regression coverage."""

from io import BytesIO
from unittest.mock import patch

import pytest
import voluptuous as vol
import yaml
from homeassistant.components.image import async_get_image
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.animation import sequence_indices
from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import load_scene

COLORS = [(255, 0, 0, 128), (0, 255, 0, 128), (0, 0, 255, 128), (255, 255, 255, 128)]


def write_sequence(tmp_path):
    names = [f"{i}.png" for i in range(4)]
    for name, color in zip(names, COLORS, strict=True):
        Image.new("RGBA", (2, 2), color).save(tmp_path / name)
    (tmp_path / "frames.yaml").write_text(yaml.safe_dump(names))
    (tmp_path / "scene.yaml").write_text("""
version: 1
canvas: {width: 4, height: 4}
animation: {duration: 1, fps: 4}
layers:
  - id: pictures
    frames: !include frames.yaml
    layout: {width: auto}
""")
    return load_scene(tmp_path, "scene.yaml")


def test_sequence_alpha_cache_mime_and_changed_middle_picture(tmp_path):
    scene = write_sequence(tmp_path)
    renderer = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"image": (4, 4), "camera": (8, 8)}
    )
    with patch.object(renderer, "_load_raster", wraps=renderer._load_raster) as decode:
        frame = renderer.render(scene)
        assert decode.call_count == 4
        assert renderer.render(scene) is frame
        assert decode.call_count == 4
    assert frame.sequence_layers == 1
    assert frame.sequence_frames == 4
    assert frame.output_sizes == {"image": (4, 4), "camera": (8, 8)}
    assert frame.cache_bytes == len(frame.content_for("image")) + sum(
        map(len, frame.camera_frames)
    )
    clip = Image.open(BytesIO(frame.content_for("image")))
    assert clip.n_frames == 4
    for index, color in enumerate(COLORS):
        clip.seek(index)
        decoded = clip.convert("RGBA")
        assert decoded.getpixel((1, 1)) == color
        assert decoded.getpixel((0, 0))[3] == 0
        assert clip.info["duration"] == 250
        assert Image.open(BytesIO(frame.camera_frames[index])).size == (8, 8)
    Image.new("RGBA", (2, 2), (255, 255, 0, 128)).save(tmp_path / "1.png")
    changed = renderer.render(scene)
    assert changed is not frame
    clip = Image.open(BytesIO(changed.content_for("image")))
    clip.seek(1)
    assert clip.convert("RGBA").getpixel((1, 1)) == (255, 255, 0, 128)
    # Repeated paths reuse the persistent decode, but list positions stay distinct.
    scene["layers"][0]["frames"] = ["0.png"] * 4
    with patch.object(renderer, "_load_raster", wraps=renderer._load_raster) as decode:
        renderer.render(scene)
        assert decode.call_count == 0
    good = renderer._frame
    scene["layers"][0]["frames"] = ["0.png", "1.png", "2.png", "3.png"]
    Image.new("RGBA", (3, 2)).save(tmp_path / "1.png")
    with pytest.raises(ValueError, match="picture 2.*matching dimensions"):
        renderer.render(scene)
    assert renderer._frame is good
    scene["layers"][0]["frames"][0] = "https://example.org/frame.png"
    with pytest.raises(ValueError):
        renderer.render(scene)
    # A static prefix survives raster release, and can share a decoded file.
    scene = write_sequence(tmp_path)
    prefix = {**scene["layers"][0], "id": "base", "source": "0.png"}
    prefix.pop("frames")
    prefix.pop("sequence")
    scene["layers"].insert(0, prefix)
    with patch.object(renderer, "_load_raster", wraps=renderer._load_raster) as decode:
        layered = renderer.render(scene)
        assert decode.call_count == 4
    clip = Image.open(BytesIO(layered.content_for("image")))
    clip.seek(1)
    assert clip.convert("RGBA").getpixel((1, 1)) == (85, 170, 0, 192)


def test_sequence_timing_reverse_holds_and_skip_guard():
    layer = {"id": "sequence", "frames": ["a", "b", "c", "d"]}
    assert sequence_indices(layer, (1,) * 24) == tuple(i // 6 for i in range(24))
    layer["sequence"] = {"mode": "ping_pong"}
    assert sequence_indices(layer, (100,) * 12) == (0, 0, 1, 1, 2, 2, 3, 3, 2, 2, 1, 1)
    layer["sequence"]["reverse"] = True
    assert sequence_indices(layer, (100,) * 12) == (3, 3, 2, 2, 1, 1, 0, 0, 1, 1, 2, 2)
    layer["sequence"] = {"mode": "loop", "durations": [100, 100, 100, 100]}
    assert sequence_indices(layer, (100,) * 8) == (0, 1, 2, 3, 0, 1, 2, 3)
    layer["sequence"]["mode"] = "once"
    assert sequence_indices(layer, (100,) * 8) == (0, 1, 2, 3, 3, 3, 3, 3)
    layer["sequence"] = {}
    with pytest.raises(ValueError, match="skips 2"):
        sequence_indices(layer, (100,) * 2)
    layer["sequence"]["allow_frame_skip"] = True
    assert sequence_indices(layer, (100,) * 2) == (0, 2)


def test_sequence_schema_and_path_guards(tmp_path):
    scene = write_sequence(tmp_path)
    base = {key: value for key, value in scene.items()}
    for change in (
        {"frames": ["a"]},
        {"source": "a"},
        {"icon": "mdi:fan"},
        {"sequence": {"mode": "invalid"}},
        {"sequence": {"durations": [100, 200]}},
        {"frames": ["a"] * 121},
    ):
        invalid = {**base, "layers": [{**base["layers"][0], **change}]}
        (tmp_path / "invalid.yaml").write_text(yaml.safe_dump(invalid))
        with pytest.raises((vol.Invalid, ValueError)):
            load_scene(tmp_path, "invalid.yaml")
    invalid = {
        **base,
        "layers": [{"id": str(i), "frames": ["a"] * 100} for i in range(3)],
    }
    (tmp_path / "invalid.yaml").write_text(yaml.safe_dump(invalid))
    with pytest.raises(ValueError, match="256 source"):
        load_scene(tmp_path, "invalid.yaml")
    del base["animation"]
    (tmp_path / "invalid.yaml").write_text(yaml.safe_dump(base))
    with pytest.raises(ValueError, match="require scene animation"):
        load_scene(tmp_path, "invalid.yaml")
    # Frame symlinks are confined by the same /config rules as single sources.
    outside = tmp_path.parent / "outside-frame.png"
    Image.new("RGBA", (2, 2)).save(outside)
    (tmp_path / "escape.png").symlink_to(outside)
    scene["layers"][0]["frames"][0] = "escape.png"
    with pytest.raises(ValueError, match="configuration directory"):
        SceneRenderer(tmp_path, tmp_path).render(scene)


async def test_sequence_ha_templates_metadata_and_last_good(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    scene = write_sequence(tmp_path)
    scene["layers"][0]["frames"][0] = "{{ states('input_text.picture') }}"
    scene["layers"][0]["conditions"] = [
        {"condition": "state", "entity_id": "input_boolean.play", "state": "on"}
    ]
    scene["layers"][0]["animate"] = {"rotation": {"from": 0, "to": 360}}
    (tmp_path / "scene.yaml").write_text(yaml.safe_dump(scene))
    hass.states.async_set("input_boolean.play", "on")
    hass.states.async_set("input_text.picture", "0.png")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Pictures",
        unique_id="scene.yaml",
        data={"scene_file": "scene.yaml"},
        options={"entity_types": ["image", "camera"], "debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success, c.last_exception
    assert "input_text.picture" in c._dependencies.entities
    attrs = hass.states.get("image.pictures").attributes
    assert attrs["sequence_frames"] == 4
    assert attrs["output_width"] == 4
    assert attrs["output_height"] == 4
    assert attrs["encoded_bytes"] == len(c.data.content_for("image"))
    assert (await async_get_image(hass, "image.pictures")).content_type == "image/webp"
    previous = c.data
    hass.states.async_set("input_text.picture", "missing.png")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert not c.last_update_success
    assert c.data is previous
    hass.states.async_set("input_text.picture", "1.png")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success
    assert c.data is not previous
    hass.states.async_set("input_boolean.play", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert (await async_get_image(hass, "image.pictures")).content_type == "image/png"
    assert hass.states.get("image.pictures").attributes["sequence_frames"] == 0


async def test_animation_encoding_controls_always_available(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"output_format": "png"}
    )
    defaults = result["data_schema"]({})
    assert {
        "png_compression",
        "quality",
        "webp_lossless",
        "jpeg_background",
    } <= defaults.keys()
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {"quality": 75, "webp_lossless": False, "jpeg_background": "#123456"},
    )
    assert result["data"]["quality"] == 75
    assert result["data"]["webp_lossless"] is False
    assert result["data"]["jpeg_background"] == "#123456"
