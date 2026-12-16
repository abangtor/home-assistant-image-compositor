"""Dirty composition must match full rendering byte for byte, without trails."""

from io import BytesIO
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.dirty_regions import (
    CanvasState,
    RootState,
    dirty_region,
)
from custom_components.image_compositor.render_cache import RenderCache, fingerprint
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE


def make_scene(background="#123456ff", animation=False):
    data = {
        "version": 1,
        "canvas": {"width": 128, "height": 96, "background": background},
        "layers": [
            {
                "id": "base",
                "shape": "rectangle",
                "shape_style": {"width": 128, "height": 96, "fill": "#35678980"},
            },
            {
                "id": "moving",
                "shape": "rounded_rectangle",
                "shape_style": {"width": 16, "height": 12, "fill": "#ff000080"},
                "layout": {"left": 25, "top": 35},
            },
            {
                "id": "top",
                "shape": "ellipse",
                "shape_style": {"width": 22, "height": 22, "fill": "#00ff0080"},
                "layout": {"left": 30, "top": 40},
            },
        ],
    }
    if animation:
        data["animation"] = {"duration": 1, "fps": 4, "loop": False}
        data["layers"][1]["animate"] = {"left": {"from": 25, "to": 60}}
    return SCENE(data)


def assert_full(root, scene, frame, **kwargs):
    full = SceneRenderer(root, root, dirty_rendering=False, **kwargs).render(scene)
    assert frame.content == full.content
    assert frame.outputs == full.outputs
    assert frame.camera_frames == full.camera_frames
    assert frame.frame_durations_ms == full.frame_durations_ms


@pytest.mark.parametrize(
    "background", ["#123456ff", "#00000000", "#12345680", "#12345600"]
)
@pytest.mark.parametrize("mode", ["normal", "multiply", "screen", "add", "lighten"])
def test_moving_translucent_layers_match_full_with_all_blends(
    tmp_path, background, mode
):
    scene = make_scene(background)
    scene["layers"][1]["blend_mode"] = mode
    r = SceneRenderer(tmp_path, tmp_path)
    first = r.render(scene)
    first_bytes = first.content
    for left in (31, 50, -3, 120, 38):
        scene["layers"][1]["layout"]["left"] = left
        result = r.render(scene)
        assert result.render_metrics["dirty_frames"] == 1
        assert result.render_metrics["dirty_pixels"] < 128 * 96
        assert_full(tmp_path, scene, result)
    assert first.content == first_bytes


def test_layer_removal_addition_rotation_resize_and_order_fallback(tmp_path):
    scene = make_scene()
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(scene)
    removed = scene["layers"].pop(1)
    result = r.render(scene)
    assert result.render_metrics["dirty_frames"] == 1
    assert_full(tmp_path, scene, result)
    removed["layout"]["left"] = 50
    scene["layers"].insert(1, removed)
    result = r.render(scene)
    assert result.render_metrics["dirty_frames"] == 1
    assert_full(tmp_path, scene, result)
    scene["layers"][1]["layout"]["width"] = 24
    scene["layers"][1]["rotation"] = 37
    assert_full(tmp_path, scene, r.render(scene))
    scene["layers"][1:] = list(reversed(scene["layers"][1:]))
    result = r.render(scene)
    assert result.render_metrics["dirty_fallbacks"]["order"] == 1
    assert_full(tmp_path, scene, result)


def test_alpha_bounds_make_full_canvas_light_overlays_small_dirty_regions(tmp_path):
    image = Image.new("RGBA", (128, 96))
    image.paste((255, 0, 0, 128), (20, 20, 35, 35))
    image.save(tmp_path / "overlay.png")
    scene = SCENE(
        {
            "version": 1,
            "canvas": {"width": 128, "height": 96},
            "layers": [{"id": "overlay", "source": "overlay.png"}],
        }
    )
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(scene)
    image = Image.new("RGBA", (128, 96))
    image.paste((0, 255, 0, 128), (25, 25, 40, 40))
    image.save(tmp_path / "overlay.png")
    result = r.render(scene)
    assert result.render_metrics["dirty_pixels"] == 20 * 20
    assert result.render_metrics["dirty_frames"] == 1
    assert_full(tmp_path, scene, result)
    # Colored transparent backgrounds require conservative source footprints.
    scene["canvas"]["background"] = "#12345600"
    r.render(scene)
    scene["layers"][0]["opacity"] = 0.5
    result = r.render(scene)
    assert result.render_metrics["dirty_fallbacks"]["large_region"] == 1
    assert_full(tmp_path, scene, result)


def test_group_child_filters_keep_full_local_semantics(tmp_path):
    scene = make_scene()
    child = scene["layers"].pop(1)
    child["hue"] = 93
    child["layout"].update(left="50%", top="50%")
    group = SCENE(
        {
            "version": 1,
            "canvas": scene["canvas"],
            "layers": [
                {
                    "id": "group",
                    "group": {"width": 32, "height": 32, "layers": [child]},
                    "layout": {"left": 35, "top": 40},
                }
            ],
        }
    )["layers"][0]
    scene["layers"].insert(1, group)
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(scene)
    scene["layers"][1]["group"]["layers"][0]["hue"] = 145
    result = r.render(scene)
    assert result.render_metrics["dirty_frames"] == 1
    assert_full(tmp_path, scene, result)
    scene["layers"][1]["hue"] = 90
    result = r.render(scene)
    assert result.render_metrics["dirty_fallbacks"]["root_filter"] == 1
    assert_full(tmp_path, scene, result)


def test_animation_regions_share_prefix_and_match_cold_loop_pixels(tmp_path):
    scene = make_scene(animation=True)
    r = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"image": (64, 48), "camera": (128, 96)}
    )
    result = r.render(scene)
    assert result.render_metrics["full_frames"] == 1
    assert result.render_metrics["dirty_frames"] == 3
    assert_full(tmp_path, scene, result, output_sizes=r.output_sizes)
    scene["layers"][1]["animate"]["left"]["to"] = 70
    result = r.render(scene)
    assert_full(tmp_path, scene, result, output_sizes=r.output_sizes)
    scene["animation"]["loop"] = True
    result = r.render(scene)
    assert_full(tmp_path, scene, result, output_sizes=r.output_sizes)


def test_anchor_is_bounded_and_dropped_when_lru_evicted(tmp_path):
    scene = make_scene()
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(scene)
    assert r._dirty_anchor is not None
    r._reuse.clear()
    scene["layers"][1]["layout"]["left"] = 40
    result = r.render(scene)
    assert result.render_metrics["dirty_fallbacks"]["baseline_missing"] == 1
    assert (
        result.render_metrics["reuse_cache_bytes"]
        <= result.render_metrics["reuse_cache_limit_bytes"]
    )
    assert_full(tmp_path, scene, result)
    small = SceneRenderer(tmp_path, tmp_path, reuse_cache_max_bytes=1024)
    small.render(scene)
    scene["layers"][1]["layout"]["left"] = 43
    result = small.render(scene)
    assert result.render_metrics["dirty_frames"] == 0
    assert small._dirty_anchor is None
    assert_full(tmp_path, scene, result)


def test_failed_build_keeps_baseline_and_force_does_not_use_it(tmp_path):
    scene = make_scene()
    r = SceneRenderer(tmp_path, tmp_path)
    first = r.render(scene)
    anchor = r._dirty_anchor
    scene["layers"][1]["layout"]["left"] = 46
    with patch.object(r, "_encode", side_effect=ValueError("failed encoder")):
        with pytest.raises(ValueError, match="failed encoder"):
            r.render(scene)
    assert r._dirty_anchor is anchor
    assert r._frame is first and not r._packets
    result = r.render(scene)
    assert_full(tmp_path, scene, result)
    scene["layers"][1]["layout"]["left"] = 51
    forced = r.render(scene, force=True)
    assert forced.render_metrics["dirty_frames"] == 0
    assert forced.render_metrics["full_frames"] == 1
    assert_full(tmp_path, scene, forced)


def test_random_small_edits_are_exact_and_do_not_mutate_previous_rasters(tmp_path):
    rng = np.random.default_rng(341)
    scene = make_scene()
    r = SceneRenderer(tmp_path, tmp_path)
    for _ in range(30):
        index = int(rng.integers(1, 3))
        layer = scene["layers"][index]
        layer["opacity"] = float(rng.random())
        layer["layout"]["left"] = int(rng.integers(-10, 138))
        layer["layout"]["top"] = int(rng.integers(-10, 106))
        layer["rotation"] = int(rng.integers(0, 360))
        layer["blend_mode"] = str(
            rng.choice(["normal", "screen", "add", "multiply", "lighten"])
        )
        frame = r.render(scene)
        snapshot = Image.open(BytesIO(frame.content)).copy().tobytes()
        assert_full(tmp_path, scene, frame)
        assert Image.open(BytesIO(frame.content)).tobytes() == snapshot


def test_fallback_canvas_large_region_empty_and_bounds_cache_cap(tmp_path):
    scene = make_scene()
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(scene)
    scene["canvas"]["background"] = "#ff0000ff"
    result = r.render(scene)
    assert result.render_metrics["dirty_fallbacks"]["canvas"] == 1
    scene["layers"][0]["opacity"] = 0.5
    result = r.render(scene)
    assert result.render_metrics["dirty_fallbacks"]["large_region"] == 1
    scene["layers"][1]["opacity"] = 0
    r.render(scene)
    scene["layers"][1]["shape_style"]["fill"] = "blue"
    result = r.render(scene)
    assert result.render_metrics["dirty_empty_frames"] == 1
    assert_full(tmp_path, scene, result)
    cache = RenderCache(10000, 256)
    cache.put("asset", b"keep", object(), 10)
    for i in range(100):
        cache.put("bounds", fingerprint(i), (0, 0, 1, 1), 32)
    assert len([k for k in cache.entries if k[0] == "bounds"]) == 64
    assert cache.get("asset", b"keep") is not None


def test_dirty_decision_allows_insertions_but_not_changed_common_order():
    a = RootState("a", b"a", (0, 0, 10, 10))
    b = RootState("b", b"b", (10, 10, 20, 20))
    c = RootState("c", b"c", (20, 20, 30, 30))
    old = CanvasState((100, 100), (0, 0, 0, 0), (a, b))
    new = CanvasState(old.size, old.background, (a, c, b))
    assert dirty_region(old, new) == ((20, 20, 30, 30), "partial")
    changed = CanvasState(old.size, old.background, (b, a))
    assert dirty_region(old, changed) == (None, "order")


async def test_ha_updates_visibility_and_reports_regions_without_ids(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text("""version: 1
canvas: {width: 128, height: 96}
layers:
  - id: marker
    shape: rectangle
    shape_style: {width: 10, height: 10}
    conditions:
      - condition: state
        entity_id: input_boolean.show
        state: 'on'
    layout: {left: "{{ states('sensor.position') | int(30) }}", top: 30}
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Dirty",
        unique_id="scene.yaml",
        data={"name": "Dirty", "scene_file": "scene.yaml"},
        options={"debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("input_boolean.show", "on")
    hass.states.async_set("sensor.position", "30")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    hass.states.async_set("sensor.position", "35")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success
    assert c.data.render_metrics["dirty_frames"] == 1
    hass.states.async_set("input_boolean.show", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success and c.data.render_metrics["dirty_frames"] == 1
    assert not Image.open(BytesIO(c.data.content)).getbbox()
    assert "sensor.position" not in str(c.data.render_metrics)
    assert "marker" not in str(c.data.render_metrics)
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_large_variant_is_not_built_twice_just_for_alpha_bounds(tmp_path):
    scene = SCENE(
        {
            "version": 1,
            "canvas": {"width": 1024, "height": 768},
            "layers": [
                {
                    "id": "large",
                    "shape": "rectangle",
                    "rotation": 37,
                    "shape_style": {"width": 768, "height": 768},
                }
            ],
        }
    )
    r = SceneRenderer(tmp_path, tmp_path)
    with patch.object(r, "_transform", wraps=r._transform) as transform:
        result = r.render(scene)
    assert (
        len([c for c in transform.call_args_list if c.args[0].size == (768, 768)]) == 1
    )
    assert_full(tmp_path, scene, result)


def test_fractional_alpha_hidden_rgb_cleanup_is_not_lost(tmp_path):
    Image.new("RGBA", (128, 96)).save(tmp_path / "blank.png")
    scene = SCENE(
        {
            "version": 1,
            "canvas": {"width": 128, "height": 96},
            "layers": [
                {
                    "id": "tiny_alpha",
                    "shape": "rectangle",
                    "opacity": 0.001,
                    "shape_style": {"width": 8, "height": 8, "fill": "white"},
                },
                {"id": "cleanup", "source": "blank.png"},
            ],
        }
    )
    r = SceneRenderer(tmp_path, tmp_path)
    first = r.render(scene)
    scene["layers"][1]["opacity"] = 0
    result = r.render(scene)
    assert first.content != result.content  # Same visible alpha, different hidden RGB.
    assert_full(tmp_path, scene, result)
    scene["layers"][1]["opacity"] = 1
    assert_full(tmp_path, scene, r.render(scene))


def test_baseline_raster_is_never_patched_in_place(tmp_path):
    scene = make_scene()
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(scene)
    kind, key, _ = r._dirty_anchor
    baseline = r._reuse.entries[(kind, key)][0]
    before = baseline.tobytes()
    scene["layers"][1]["layout"]["left"] = 47
    changed = r.render(scene)
    assert changed.render_metrics["dirty_frames"] == 1
    assert baseline.tobytes() == before
    assert_full(tmp_path, scene, changed)


def test_full_width_filtered_animation_prefix_is_safe_to_restore_by_patch(tmp_path):
    scene = make_scene(animation=True)
    scene["layers"][0]["hue"] = 57
    r = SceneRenderer(tmp_path, tmp_path)
    result = r.render(scene)
    assert result.render_metrics["full_frames"] == 1
    assert result.render_metrics["dirty_frames"] == 3
    assert_full(tmp_path, scene, result)
    scene["layers"][0]["hue"] = 90
    result = r.render(scene)
    assert_full(tmp_path, scene, result)
