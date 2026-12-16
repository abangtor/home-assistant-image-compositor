"""Pixel equivalence, bounded reuse, dependency invalidation and profiling."""

from io import BytesIO
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image, ImageFont
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.render_cache import RenderCache, fingerprint
from custom_components.image_compositor.renderer import (
    SceneRenderer,
    composite,
    composite_reference,
)
from custom_components.image_compositor.scene import SCENE


def scene(layers, **kwargs):
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": 64, "height": 32},
            "layers": layers,
            **kwargs,
        }
    )


def rgba(frame):
    return Image.open(BytesIO(frame.content)).convert("RGBA")


@pytest.mark.parametrize("opacity", [0, 0.01, 0.1, 0.25, 0.5, 0.7, 1])
@pytest.mark.parametrize("background", ["opaque", "transparent", "random"])
def test_normal_fast_paths_are_pixel_exact(opacity, background):
    rng = np.random.default_rng(1234)
    bottom = rng.integers(0, 256, (257, 199, 4), dtype=np.uint8)
    top = rng.integers(0, 256, bottom.shape, dtype=np.uint8)
    if background == "opaque":
        bottom[..., 3] = 255
    elif background == "transparent":
        bottom[..., 3] = 0
    # Exercise the opaque-source direct-copy branch on the final partial chunk.
    top[256:, ..., 3] = 255
    expected = bottom.copy()
    composite_reference(expected, top, opacity, 0, 1, "normal")
    composite(bottom, top, opacity, 0, 1, "normal")
    np.testing.assert_array_equal(bottom, expected)


@pytest.mark.parametrize(
    "mode,hue,saturation",
    [
        ("screen", 0, 1),
        ("multiply", 0, 1),
        ("add", 120, 0),
        ("lighten", 0, 1),
        ("normal", 15, 1),
        ("normal", 0, 2),
    ],
)
def test_effects_keep_reference_pixels(mode, hue, saturation):
    rng = np.random.default_rng(19)
    bottom = rng.integers(0, 256, (16, 17, 4), dtype=np.uint8)
    top = rng.integers(0, 256, bottom.shape, dtype=np.uint8)
    expected = bottom.copy()
    composite_reference(expected, top, 0.3, hue, saturation, mode)
    composite(bottom, top, 0.3, hue, saturation, mode)
    np.testing.assert_array_equal(bottom, expected)


def test_lru_bytes_entries_fonts_oversize_and_borrowers():
    cache = RenderCache(16, 2)
    cache.put("layer", b"a", "a", 8)
    cache.put("layer", b"b", "b", 8)
    assert cache.get("layer", b"a") == "a"
    cache.put("layer", b"c", "c", 8)
    assert cache.get("layer", b"b") is None
    assert cache.get("layer", b"a") == "a"
    assert cache.bytes == 16 and len(cache.entries) == 2
    cache.put("asset", b"oversize", "too big", 17)
    assert len(cache.entries) == 2
    cache.put("layer", b"a", "replacement", 4)
    assert cache.bytes == 12
    cache.clear()
    assert cache.bytes == 0 and not cache.entries
    cache = RenderCache(10000, 256)
    for i in range(30):
        cache.put("font", fingerprint(i), object(), 1)
    assert len(cache.entries) == 16 and cache.evictions == 14
    image = Image.new("RGBA", (2, 2), "red")
    cache = RenderCache(16, 1)
    cache.put("asset", b"a", image, 16)
    borrowed = cache.get("asset", b"a")
    cache.put("asset", b"b", object(), 16)
    assert borrowed.getpixel((0, 0)) == (255, 0, 0, 255)  # Not closed on eviction.


def test_assets_primitives_groups_fonts_and_transforms_reuse(tmp_path):
    Image.new("RGBA", (4, 4), "red").save(tmp_path / "a.png")
    s = scene(
        [
            {"id": "base", "source": "a.png"},
            {
                "id": "group",
                "group": {
                    "width": 20,
                    "height": 20,
                    "layers": [
                        {"id": "label", "text": "Hello", "text_style": {"size": 8}},
                        {"id": "icon", "icon": "mdi:fan", "icon_style": {"size": 8}},
                    ],
                },
                "layout": {"left": 20},
            },
        ]
    )
    renderer = SceneRenderer(tmp_path, tmp_path)
    first = renderer.render(s)
    with patch.object(renderer, "_load_raster", wraps=renderer._load_raster) as load:
        with patch("custom_components.image_compositor.renderer.render_text") as text:
            s["layers"][1]["opacity"] = 0.5
            second = renderer.render(s)
            assert second is not first and second.content != first.content
            load.assert_not_called()
            text.assert_not_called()
    m = second.render_metrics
    assert m["cache_hits"]["asset"] == 1
    assert m["cache_hits"]["layer"] >= 2
    assert m["cache_hits"]["group"] == 1
    assert m["cache_hits"]["transform"] >= 1
    assert m["asset_bytes_read"] == 0
    # Text changes use the same font; the group gets new content.
    s["layers"][1]["group"]["layers"][0]["text"] = "Other"
    third = renderer.render(s)
    assert third.render_metrics["cache_hits"]["font"] == 1
    assert third.render_metrics["cache_misses"]["group"] == 1
    assert renderer.render(s) is third
    assert third.render_metrics == renderer.render(s).render_metrics


def test_metadata_invalidation_file_deletion_symlinks_and_force(tmp_path):
    p = tmp_path / "a.png"
    Image.new("RGBA", (4, 4), "red").save(p)
    s = scene(
        [
            {
                "id": "group",
                "group": {
                    "width": 32,
                    "height": 32,
                    "layers": [{"id": "asset", "source": "a.png"}],
                },
            }
        ]
    )
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(s)
    Image.new("RGBA", (4, 4), "blue").save(p)
    changed = r.render(s)
    assert rgba(changed).getpixel((32, 16)) == (0, 0, 255, 255)
    assert changed.render_metrics["cache_misses"]["asset"] == 1
    assert changed.render_metrics["cache_misses"]["group"] == 1
    with patch.object(r, "_load_raster", wraps=r._load_raster) as load:
        forced = r.render(s, force=True)
        assert load.call_count == 1 and forced is not changed
    p.unlink()
    with pytest.raises(ValueError, match="No such file"):
        r.render(s)
    p.symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="inside"):
        r.render(s)
    assert r._frame is forced  # Failed builds never replace last good bytes/metrics.


def test_svg_and_font_content_invalidate_groups(tmp_path):
    p = tmp_path / "a.svg"
    p.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4">'
        '<rect width="4" height="4" fill="red"/></svg>'
    )
    font = tmp_path / "a.ttf"
    font.write_bytes(ImageFont.load_default(size=8).path.getvalue())
    s = scene(
        [
            {"id": "svg", "source": "a.svg"},
            {"id": "text", "text": "Hi", "text_style": {"font": "a.ttf", "size": 8}},
        ]
    )
    r = SceneRenderer(tmp_path, tmp_path)
    first = r.render(s)
    s["layers"][1]["text"] = "Hey"
    with patch("custom_components.image_compositor.renderer.render_svg") as svg:
        second = r.render(s)
        svg.assert_not_called()
    assert second.render_metrics["cache_hits"]["font"] == 1
    p.write_text(p.read_text().replace('fill="red"', 'fill="blue"'))
    third = r.render(s)
    assert third.content != first.content
    assert third.render_metrics["cache_misses"]["asset"] == 1
    font.write_bytes(b"broken font")
    with pytest.raises(ValueError):
        r.render(s)
    assert r._frame is third


def test_cache_never_bypasses_logical_pixel_budgets(tmp_path):
    Image.new("RGBA", (10, 10), "red").save(tmp_path / "a.png")
    s = scene([{"id": "asset", "source": "a.png", "layout": {"width": 1}}])
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(s)
    s["layers"][0]["opacity"] = 0.5
    with patch("custom_components.image_compositor.renderer.MAX_PIXELS", 50):
        # Shrink the scene to pass its canvas limit, then hit the cached source limit.
        s["canvas"].update(width=4, height=4)
        with pytest.raises(ValueError, match="Cached source.*pixel budget"):
            r.render(s)


def test_bounded_cache_eviction_matches_uncached_pixels_and_metrics(tmp_path):
    s = scene(
        [
            {
                "id": f"shape{i}",
                "shape": "rectangle",
                "shape_style": {"width": 8, "height": 8, "fill": color},
                "layout": {"left": 8 + i * 12},
            }
            for i, color in enumerate(("red", "blue", "green"))
        ]
    )
    cached = SceneRenderer(tmp_path, tmp_path, cache_max_bytes=256, cache_max_entries=1)
    uncached = SceneRenderer(tmp_path, tmp_path, cache_max_bytes=0)
    assert cached.render(s).content == uncached.render(s).content
    s["layers"][0]["opacity"] = 0.7
    a, b = cached.render(s), uncached.render(s)
    assert a.content == b.content
    m = a.render_metrics
    assert m["cache_bytes"] <= 256 and m["cache_entries"] <= 1
    assert m["cache_evictions"] > 0
    assert all(
        m[k] >= 0
        for k in (
            "metadata_time",
            "asset_time",
            "composition_time",
            "resize_time",
            "encode_time",
        )
    )
    assert sum(m[k] for k in m if k.endswith("_time")) <= a.render_time
    assert b.render_metrics["cache_bytes"] == 0


def test_dynamic_resized_groups_do_not_reuse_stale_frame_transforms(tmp_path):
    s = scene(
        [
            {
                "id": "group",
                "layout": {"width": 32},
                "group": {
                    "width": 64,
                    "height": 32,
                    "layers": [
                        {
                            "id": "moving",
                            "shape": "rectangle",
                            "shape_style": {"width": 4, "height": 4},
                            "animate": {"left": {"from": 8, "to": 56}},
                        }
                    ],
                },
            }
        ],
        animation={"duration": 1, "fps": 2, "loop": True},
    )
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(s)
    s["animation"]["loop"] = False
    a = r.render(s)
    b = SceneRenderer(tmp_path, tmp_path, cache_max_bytes=0).render(s)
    assert a.content == b.content
    s["animation"]["fps"] = 4
    assert (
        r.render(s).content
        == SceneRenderer(tmp_path, tmp_path, cache_max_bytes=0).render(s).content
    )


def test_output_encoding_changes_invalidate_whole_frame_cache(tmp_path):
    s = scene([])
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(s)
    r.output_format = "webp"
    frame = r.render(s)
    assert frame.content_type == "image/webp"
    r.output_sizes = {"image": (16, 8)}
    assert rgba(r.render(s)).size == (16, 8)


async def test_metrics_exposed_without_paths_and_state_updates_still_work(
    hass, tmp_path
):
    from custom_components.image_compositor.diagnostics import (
        async_get_config_entry_diagnostics,
    )

    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text("""version: 1
canvas: {width: 32, height: 16}
layers:
  - id: text
    text: "{{ states('sensor.example') }}"
    text_style: {size: 8}
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Metrics",
        unique_id="scene.yaml",
        data={"name": "Metrics", "scene_file": "scene.yaml"},
        options={"entity_types": ["image", "camera"], "debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.example", "first")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    first = c.data
    hass.states.async_set("sensor.example", "second")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success and c.data.content != first.content
    assert c.data.render_metrics["cache_hits"]["font"] == 1
    for entity_id in ("image.metrics", "camera.metrics"):
        assert (
            hass.states.get(entity_id).attributes["render_metrics"]
            == c.data.render_metrics
        )
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["render_metrics"] == c.data.render_metrics
    assert str(tmp_path) not in str(diagnostics["render_metrics"])
    assert "sensor.example" not in str(diagnostics["render_metrics"])
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(
    "property,value",
    [
        ("opacity", 0.4),
        ("hue", 80),
        ("saturation", 0),
        ("blend_mode", "add"),
        ("rotation", 90),
        ("layout", {"width": 8, "left": 4, "top": 6, "anchor": "top_left"}),
        ("shape_style", {"width": 8, "height": 8, "fill": "blue"}),
    ],
)
def test_group_invalidation_for_child_styling_and_geometry(tmp_path, property, value):
    s = scene(
        [
            {
                "id": "group",
                "group": {
                    "width": 20,
                    "height": 20,
                    "layers": [
                        {
                            "id": "child",
                            "shape": "rectangle",
                            "shape_style": {"width": 8, "height": 8, "fill": "red"},
                        }
                    ],
                },
            }
        ]
    )
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(s)
    child = s["layers"][0]["group"]["layers"][0]
    if isinstance(value, dict):
        child[property].update(value)
    else:
        child[property] = value
    result = r.render(s)
    assert (
        result.content
        == SceneRenderer(tmp_path, tmp_path, cache_max_bytes=0).render(s).content
    )
    assert result.render_metrics["cache_misses"]["group"] == 1


def test_reordered_layers_and_parent_canvas_changes_do_not_use_stale_groups(tmp_path):
    s = scene(
        [
            {
                "id": "outer",
                "group": {
                    "width": 32,
                    "height": 32,
                    "layers": [
                        {
                            "id": "inner",
                            "group": {
                                "width": 16,
                                "height": 16,
                                "layers": [
                                    {
                                        "id": "red",
                                        "shape": "rectangle",
                                        "shape_style": {
                                            "width": 8,
                                            "height": 8,
                                            "fill": "red",
                                        },
                                    },
                                    {
                                        "id": "blue",
                                        "shape": "rectangle",
                                        "shape_style": {
                                            "width": 8,
                                            "height": 8,
                                            "fill": "blue",
                                        },
                                    },
                                ],
                            },
                        }
                    ],
                },
            }
        ]
    )
    r = SceneRenderer(tmp_path, tmp_path)
    r.render(s)
    s["layers"][0]["group"]["layers"][0]["group"]["layers"].reverse()
    a = r.render(s)
    assert (
        a.content
        == SceneRenderer(tmp_path, tmp_path, cache_max_bytes=0).render(s).content
    )
    s["layers"][0]["group"]["width"] = 48
    assert (
        r.render(s).content
        == SceneRenderer(tmp_path, tmp_path, cache_max_bytes=0).render(s).content
    )


def test_animation_variants_do_not_evict_static_assets(tmp_path):
    s = scene(
        [
            {
                "id": "spinning",
                "shape": "rectangle",
                "shape_style": {"width": 16, "height": 16},
                "animate": {"rotation": {"from": 0, "to": 360}},
            }
        ],
        animation={"duration": 1, "fps": 30},
    )
    r = SceneRenderer(tmp_path, tmp_path)
    frame = r.render(s)
    assert len(frame.frame_durations_ms) == 30
    assert not any(kind == "transform" for kind, _ in r._cache.entries)
    assert frame.render_metrics["cache_misses"]["layer"] == 1
