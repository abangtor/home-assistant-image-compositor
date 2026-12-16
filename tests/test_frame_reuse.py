"""Sampled-pose reuse, output identity, timeline correctness and bounded failures."""

from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE


def motion_scene(group=False):
    sprite = {
        "id": "sprite",
        "shape": "rectangle",
        "shape_style": {"width": 8, "height": 8, "fill": "#ff000080"},
        "animate": {"left": {"from": 8, "to": 56}},
    }
    layer = (
        {"id": "group", "group": {"width": 64, "height": 32, "layers": [sprite]}}
        if group
        else sprite
    )
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": 64, "height": 32},
            "animation": {"duration": 1, "fps": 4, "loop": False},
            "layers": [layer],
        }
    )


def sequence_scene(root, fps=4):
    for name, color in (("a.png", "red"), ("b.png", "blue")):
        Image.new("RGBA", (8, 8), color).save(root / name)
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": 32, "height": 16},
            "animation": {"duration": 1, "fps": fps},
            "layers": [
                {"id": "pictures", "frames": ["a.png", "b.png"], "layout": {"width": 8}}
            ],
        }
    )


def renderer(root, **kwargs):
    return SceneRenderer(
        root, root, output_sizes={"image": (0, 0), "camera": (0, 0)}, **kwargs
    )


def assert_cold_equal(root, scene, frame, **kwargs):
    cold = renderer(root, reuse_cache_max_bytes=0, **kwargs).render(scene)
    assert cold.content_for("image") == frame.content_for("image")
    assert cold.camera_frames == frame.camera_frames
    assert cold.frame_durations_ms == frame.frame_durations_ms
    assert cold.loop == frame.loop


def test_partial_trajectory_reuses_only_unchanged_pose(tmp_path):
    scene = motion_scene()
    r = renderer(tmp_path)
    first = r.render(scene)
    scene["layers"][0]["animate"]["left"]["to"] = 60
    with patch.object(r, "_compose", wraps=r._compose) as compose:
        with patch.object(r, "_encode", wraps=r._encode) as encode:
            with patch.object(r, "_encode_clip", wraps=r._encode_clip) as clip:
                changed = r.render(scene)
    assert compose.call_count == 3
    assert encode.call_count == 3
    assert clip.call_count == 1
    assert changed.camera_frames[0] is first.camera_frames[0]
    assert changed.render_metrics["reuse_cache_hits"]["frame"] >= 1
    assert not r._packets
    assert_cold_equal(tmp_path, scene, changed)


def test_picture_sequence_fps_change_reuses_equivalent_webp_timeline(tmp_path):
    scene = sequence_scene(tmp_path)
    r = renderer(tmp_path)
    first = r.render(scene)
    scene["animation"]["fps"] = 8
    with patch.object(r, "_compose", wraps=r._compose) as compose:
        with patch.object(r, "_encode", wraps=r._encode) as encode:
            with patch.object(r, "_encode_clip", wraps=r._encode_clip) as clip:
                changed = r.render(scene)
    assert changed is not first
    assert len(changed.camera_frames) == 8
    assert changed.frame_durations_ms == (125,) * 8
    assert changed.content_for("image") is first.content_for("image")
    assert compose.call_count == encode.call_count == clip.call_count == 0
    assert changed.render_metrics["reuse_cache_hits"]["clip"] == 1
    assert_cold_equal(tmp_path, scene, changed)


def test_duplicate_sequence_samples_encode_once_per_pose(tmp_path):
    scene = sequence_scene(tmp_path, fps=16)
    r = renderer(tmp_path)
    with patch.object(r, "_encode", wraps=r._encode) as encode:
        frame = r.render(scene)
    assert encode.call_count == 2
    assert len(frame.camera_frames) == 16
    assert frame.camera_frames[0] is frame.camera_frames[7]
    assert frame.camera_frames[8] is frame.camera_frames[15]
    assert frame.cache_bytes == len(frame.content_for("image")) + sum(
        len(x) for x in (frame.camera_frames[0], frame.camera_frames[8])
    )


@pytest.mark.parametrize("setting,value", [("loop", True), ("fps", 8), ("duration", 2)])
def test_motion_timeline_edits_do_not_use_stale_frames(tmp_path, setting, value):
    scene = motion_scene()
    r = renderer(tmp_path)
    r.render(scene)
    scene["animation"][setting] = value
    result = r.render(scene)
    assert_cold_equal(tmp_path, scene, result)


def test_animated_groups_reused_after_background_change(tmp_path):
    scene = motion_scene(group=True)
    r = renderer(tmp_path)
    r.render(scene)
    scene["canvas"]["background"] = "#000080"
    with patch.object(r, "_compose", wraps=r._compose) as compose:
        result = r.render(scene)
    assert compose.call_count == 4  # Group raster only, not its child animation.
    assert result.render_metrics["reuse_cache_hits"]["group_frame"] == 4
    assert_cold_equal(tmp_path, scene, result)
    scene["layers"][0]["group"]["layers"][0]["shape_style"]["fill"] = "green"
    result = r.render(scene)
    assert result.render_metrics["reuse_cache_misses"]["group_frame"] == 4
    assert_cold_equal(tmp_path, scene, result)


def test_camera_and_image_share_transient_raster_when_persistent_frames_do_not_fit(
    tmp_path,
):
    scene = motion_scene()
    r = renderer(tmp_path, reuse_cache_max_bytes=1)
    with patch.object(r, "_compose", wraps=r._compose) as compose:
        frame = r.render(scene)
    assert compose.call_count == 4  # Never compose twice for image+camera.
    assert frame.render_metrics["reuse_cache_bytes"] == 0
    assert_cold_equal(tmp_path, scene, frame)


@pytest.mark.parametrize("format_name", ["png", "jpeg", "webp"])
def test_identical_static_pixels_skip_encoding_after_semantic_change(
    tmp_path, format_name
):
    scene = SCENE(
        {
            "version": 1,
            "canvas": {"width": 32, "height": 16},
            "layers": [{"id": "invisible", "opacity": 0, "shape": "rectangle"}],
        }
    )
    r = renderer(tmp_path, output_format=format_name)
    first = r.render(scene)
    scene["layers"][0]["shape_style"]["fill"] = "blue"
    with patch.object(r, "_encode", wraps=r._encode) as encode:
        result = r.render(scene)
    encode.assert_not_called()
    assert result.content_for("image") is first.content_for("image")
    assert result.render_metrics["encode_time"] == 0
    assert_cold_equal(tmp_path, scene, result, output_format=format_name)


def test_encoding_options_and_independent_resolutions_invalidate_correct_output(
    tmp_path,
):
    scene = motion_scene()
    r = renderer(tmp_path)
    first = r.render(scene)
    r.jpeg_background = "#ff00ff"
    with patch.object(r, "_encode_clip", wraps=r._encode_clip) as clip:
        result = r.render(scene)
    clip.assert_not_called()
    assert result.content_for("image") is first.content_for("image")
    assert result.camera_frames != first.camera_frames
    assert_cold_equal(tmp_path, scene, result, jpeg_background="#ff00ff")
    old_camera = result.camera_frames
    r.output_sizes = {"image": (32, 16), "camera": (0, 0)}
    with patch.object(r, "_encode", wraps=r._encode) as encode:
        result = r.render(scene)
    encode.assert_not_called()
    assert result.camera_frames == old_camera
    assert Image.open(BytesIO(result.content_for("image"))).size == (32, 16)
    r.quality = 40
    with patch.object(r, "_encode_clip", wraps=r._encode_clip) as clip:
        result = r.render(scene)
    assert clip.call_count == 1
    cold = SceneRenderer(
        tmp_path,
        tmp_path,
        reuse_cache_max_bytes=0,
        output_sizes=r.output_sizes,
        quality=40,
        jpeg_background="#ff00ff",
    ).render(scene)
    assert result.content == cold.content and result.camera_frames == cold.camera_frames


def test_force_bypasses_both_lru_and_previous_good_payloads(tmp_path):
    scene = motion_scene()
    r = renderer(tmp_path)
    first = r.render(scene)
    with patch.object(r, "_compose", wraps=r._compose) as compose:
        with patch.object(r, "_encode", wraps=r._encode) as encode:
            with patch.object(r, "_encode_clip", wraps=r._encode_clip) as clip:
                forced = r.render(scene, force=True)
    assert compose.call_count == encode.call_count == 4
    assert clip.call_count == 1
    assert forced is not first
    assert forced.content == first.content


def test_failure_drops_staging_aliases_and_keeps_last_success(tmp_path):
    scene = motion_scene()
    r = renderer(tmp_path)
    first = r.render(scene)
    aliases = dict(r._previous_packets)
    metrics = deepcopy(first.render_metrics)
    scene["layers"][0]["hue"] = 120
    with patch("custom_components.image_compositor.renderer.MAX_ANIMATION_BYTES", 1):
        with pytest.raises(ValueError, match="64 MiB"):
            r.render(scene)
    assert r._frame is first
    assert r._previous_packets == aliases
    assert not r._packets
    assert first.render_metrics == metrics
    assert r._reuse.bytes <= r._reuse.max_bytes


def test_invalid_cached_inputs_and_source_edits_never_bypass_validation(tmp_path):
    scene = sequence_scene(tmp_path)
    r = renderer(tmp_path)
    first = r.render(scene)
    Image.new("RGBA", (8, 8), "green").save(tmp_path / "a.png")
    changed = r.render(scene)
    assert changed.camera_frames[0] != first.camera_frames[0]
    assert changed.camera_frames[2] is first.camera_frames[2]
    assert_cold_equal(tmp_path, scene, changed)
    scene["layers"][0]["opacity"] = -1
    with pytest.raises(ValueError):
        r.render(scene)
    assert r._frame is changed
    scene["layers"][0]["opacity"] = 1
    (tmp_path / "b.png").write_bytes(b"corrupt")
    with pytest.raises(ValueError):
        r.render(scene)
    assert r._frame is changed


def test_reuse_pressure_keeps_correct_results_and_small_admission_skips_large_frames(
    tmp_path,
):
    scene = motion_scene(group=True)
    r = renderer(tmp_path, reuse_cache_max_bytes=1024)
    r.render(scene)
    scene["canvas"]["background"] = "#224466"
    result = r.render(scene)
    assert result.render_metrics["reuse_cache_bytes"] <= 1024
    assert result.render_metrics["reuse_cache_entries"] <= 128
    assert not any(kind == "frame" for kind, _ in r._reuse.entries)
    assert len(r._previous_packets) <= 512
    assert_cold_equal(tmp_path, scene, result)


async def test_partial_reuse_through_real_ha_templates_and_metrics(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text("""version: 1
canvas: {width: 64, height: 32}
animation: {duration: 1, fps: 4, loop: false}
layers:
  - id: sprite
    shape: rectangle
    shape_style: {width: 8, height: 8}
    animate:
      left: {from: 8, to: "{{ states('sensor.endpoint') | int(56) }}"}
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Reuse",
        unique_id="scene.yaml",
        data={"name": "Reuse", "scene_file": "scene.yaml"},
        options={"entity_types": ["image", "camera"], "debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.endpoint", "56")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    first = c.data
    hass.states.async_set("sensor.endpoint", "60")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success
    assert c.data.camera_frames[0] is first.camera_frames[0]
    assert c.data.camera_frames[3] != first.camera_frames[3]
    assert c.data.render_metrics["reuse_cache_hits"]["encoded"] >= 1
    for entity in ("camera.reuse", "image.reuse"):
        assert (
            hass.states.get(entity).attributes["render_metrics"]
            == c.data.render_metrics
        )
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    "mutation",
    [
        "reverse",
        "hold",
        "once",
        "picture_order",
        "overlay",
        "resize_group",
        "rotation",
    ],
)
def test_sequence_and_layering_edits_match_cold_build(tmp_path, mutation):
    scene = sequence_scene(tmp_path, fps=8)
    r = renderer(tmp_path)
    r.render(scene)
    layer = scene["layers"][0]
    if mutation == "reverse":
        layer["sequence"]["reverse"] = True
    elif mutation == "hold":
        layer["sequence"]["durations"] = [250, 750]
    elif mutation == "once":
        layer["sequence"].update(mode="once", durations=[250, 250])
    elif mutation == "picture_order":
        layer["frames"].reverse()
    elif mutation == "overlay":
        layer["opacity"] = 0.5
        scene["layers"] = SCENE(
            {
                "version": 1,
                "canvas": scene["canvas"],
                "layers": [
                    {
                        "id": "overlay",
                        "shape": "rectangle",
                        "shape_style": {"width": 4, "height": 4, "fill": "green"},
                    },
                ],
            }
        )["layers"] + [layer]
    elif mutation == "resize_group":
        scene["layers"] = SCENE(
            {
                "version": 1,
                "canvas": scene["canvas"],
                "animation": scene["animation"],
                "layers": [
                    {
                        "id": "group",
                        "layout": {"width": 24},
                        "group": {"width": 32, "height": 16, "layers": [layer]},
                    }
                ],
            }
        )["layers"]
    else:
        layer["rotation"] = 90
    result = r.render(scene)
    assert_cold_equal(tmp_path, scene, result)


def test_budgets_still_apply_when_all_packets_are_reusable(tmp_path):
    scene = sequence_scene(tmp_path)
    r = renderer(tmp_path)
    first = r.render(scene)
    scene["animation"]["fps"] = 8
    with patch("custom_components.image_compositor.renderer.MAX_ANIMATION_BYTES", 1):
        with pytest.raises(ValueError, match="64 MiB"):
            r.render(scene)
    assert r._frame is first and not r._packets
    with patch("custom_components.image_compositor.renderer.MAX_ANIMATION_PIXELS", 1):
        with pytest.raises(ValueError, match="64 megapixels"):
            r.render(scene)
    assert r._frame is first


def test_pixel_encoding_fallback_has_bounded_scratch_and_distinguishes_pixels():
    from custom_components.image_compositor.render_cache import pixel_fingerprint

    image = Image.new("RGBA", (19, 257), "red")
    assert pixel_fingerprint(image) == pixel_fingerprint(image.copy())
    image.putpixel((0, 256), (255, 0, 0, 128))
    assert pixel_fingerprint(image) != pixel_fingerprint(
        Image.new("RGBA", (19, 257), "red")
    )


def test_all_encoded_hits_skip_canvas_allocation(tmp_path):
    scene = sequence_scene(tmp_path)
    r = renderer(tmp_path)
    first = r.render(scene)
    scene["animation"]["fps"] = 8
    with patch(
        "custom_components.image_compositor.renderer.np.empty",
        side_effect=AssertionError("unexpected canvas allocation"),
    ):
        result = r.render(scene)
    assert result.content is first.content
    assert len(result.camera_frames) == 8


def test_pixel_identical_animation_skips_webp_and_jpeg_encoding(tmp_path):
    scene = motion_scene()
    scene["layers"][0]["opacity"] = 0.50001
    r = renderer(tmp_path)
    first = r.render(scene)
    scene["layers"][0]["opacity"] = 0.50002  # Distinct state, same final 8-bit pixels.
    with patch.object(r, "_encode", wraps=r._encode) as encode:
        with patch.object(r, "_encode_clip", wraps=r._encode_clip) as clip:
            result = r.render(scene)
    assert encode.call_count == clip.call_count == 0
    assert result.content_for("image") is first.content_for("image")
    assert result.camera_frames == first.camera_frames
    assert_cold_equal(tmp_path, scene, result)


def test_last_payload_alias_table_is_bounded_and_only_references_live_outputs(tmp_path):
    scene = sequence_scene(tmp_path)
    r = renderer(tmp_path)
    first = r.render(scene)
    r._previous_packets.update({("encoded", i): first.content for i in range(1000)})
    scene["animation"]["fps"] = 8
    result = r.render(scene)
    live = {id(x) for x in (*result.outputs.values(), *result.camera_frames)}
    assert result.content is first.content
    assert len(r._previous_packets) == 512
    assert all(id(x) in live for x in r._previous_packets.values())
    assert not r._packets


def test_small_animated_layer_transforms_reused_without_polluting_asset_lru(tmp_path):
    scene = motion_scene()
    scene["layers"][0]["animate"] = {
        "rotation": {"from": 0, "to": 360, "easing": "linear", "ping_pong": False}
    }
    r = renderer(tmp_path)
    r.render(scene)
    scene["canvas"]["background"] = "#224466"
    result = r.render(scene)
    assert result.render_metrics["reuse_cache_hits"]["layer_frame"] >= 2
    assert not any(kind == "transform" for kind, _ in r._cache.entries)
    assert_cold_equal(tmp_path, scene, result)


def test_large_animated_layer_variants_not_retained(tmp_path):
    r = renderer(tmp_path)
    image = Image.new("RGBA", (1024, 1024), "red")
    result, _ = r._transform(image, b"large", image.size, 90, animated=True)
    assert result.size == image.size
    assert not any(kind == "layer_frame" for kind, _ in r._reuse.entries)
