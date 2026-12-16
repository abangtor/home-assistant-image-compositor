"""Immutable static animation backdrops reuse only validated, matching pixels."""

from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
from PIL import Image, ImageFont
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE


def make_scene(background="#12345600", blend="normal"):
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": 128, "height": 96, "background": background},
            "animation": {"duration": 1, "fps": 4, "loop": False},
            "layers": [
                {
                    "id": "base",
                    "shape": "rectangle",
                    "shape_style": {"width": 128, "height": 96, "fill": "#24668899"},
                    "blend_mode": blend,
                    "hue": 15,
                    "saturation": 0.8,
                },
                {
                    "id": "room",
                    "group": {
                        "width": 48,
                        "height": 40,
                        "layers": [
                            {"id": "label", "text": "Room", "text_style": {"size": 12}},
                            {
                                "id": "badge",
                                "icon": "mdi:sofa",
                                "icon_style": {"size": 12, "padding": 2},
                                "layout": {"left": 12, "top": 25},
                            },
                        ],
                    },
                    "layout": {"left": 30, "top": 30},
                    "opacity": 0.7,
                },
                {
                    "id": "sprite",
                    "shape": "circle",
                    "shape_style": {"width": 12, "height": 12, "fill": "#ff2200a0"},
                    "animate": {"left": {"from": 20, "to": 110}},
                    "layout": {"top": 60},
                },
                {
                    "id": "foreground",
                    "shape": "rectangle",
                    "shape_style": {"width": 16, "height": 16, "fill": "#00ff0080"},
                    "layout": {"left": 64, "top": 60},
                },
            ],
        }
    )


def renderer(root, **kwargs):
    return SceneRenderer(
        root, root, output_sizes={"image": (0, 0), "camera": (0, 0)}, **kwargs
    )


def edit_sprite(s, color="#0000eea0"):
    s["layers"][-2]["shape_style"]["fill"] = color


def assert_cold_equal(root, s, frame, **kwargs):
    cold = renderer(root, prefix_reuse=False, dirty_rendering=False, **kwargs).render(s)
    assert frame.content == cold.content
    assert frame.outputs == cold.outputs
    assert frame.camera_frames == cold.camera_frames
    assert frame.frame_durations_ms == cold.frame_durations_ms


@pytest.mark.parametrize("dirty", [False, True])
@pytest.mark.parametrize("blend", ["normal", "lighten", "screen", "multiply", "add"])
def test_suffix_edits_reuse_backdrop_with_exact_pixels_and_order(
    tmp_path, dirty, blend
):
    s = make_scene(blend=blend)
    r = renderer(tmp_path, dirty_rendering=dirty)
    first = r.render(s)
    assert first.render_metrics["prefix_builds"] == 1
    assert first.render_metrics["prefix_pixels"] == 128 * 96
    prefix = next(
        value for (kind, _), (value, _) in r._reuse.entries.items() if kind == "prefix"
    )
    assert not prefix.flags.writeable
    before = prefix.tobytes()
    edit_sprite(s)
    with patch.object(r, "_compose", wraps=r._compose) as compose:
        changed = r.render(s)
    assert changed.content != first.content
    assert not any(c.args[1]["id"] in {"base", "room"} for c in compose.call_args_list)
    assert changed.render_metrics["reuse_cache_hits"]["prefix"] == 1
    assert changed.render_metrics["prefix_builds"] == 0
    assert changed.render_metrics["prefix_reused_pixels"] == 128 * 96
    assert (
        prefix.tobytes() == before
    )  # Neither suffix drawing nor dirty patches mutate it.
    assert_cold_equal(tmp_path, s, changed)
    # Static foreground ABOVE the first animated node is never baked into the backdrop.
    s["layers"][-1]["shape_style"]["fill"] = "#ffffff80"
    result = r.render(s)
    assert result.render_metrics["reuse_cache_hits"]["prefix"] == 1
    assert_cold_equal(tmp_path, s, result)


@pytest.mark.parametrize(
    "mutation",
    [
        "background",
        "canvas",
        "fill",
        "layout",
        "rotation",
        "hue",
        "saturation",
        "blend",
        "child",
        "group_size",
        "group_opacity",
        "order",
        "remove",
        "insert",
    ],
)
def test_prefix_dependency_changes_never_reuse_stale_backdrop(tmp_path, mutation):
    s = make_scene()
    r = renderer(tmp_path)
    r.render(s)
    edit_sprite(s)
    base, group = s["layers"][:2]
    if mutation == "background":
        s["canvas"]["background"] = "#abcdef80"
    elif mutation == "canvas":
        s["canvas"]["width"] = 132
    elif mutation == "fill":
        base["shape_style"]["fill"] = "#889900aa"
    elif mutation == "layout":
        base["layout"]["left"] = 60
    elif mutation == "rotation":
        base["rotation"] = 90
    elif mutation == "hue":
        base["hue"] = 30
    elif mutation == "saturation":
        base["saturation"] = 0.5
    elif mutation == "blend":
        base["blend_mode"] = "add"
    elif mutation == "child":
        group["group"]["layers"][0]["text"] = "Other"
    elif mutation == "group_size":
        group["group"]["width"] = 52
    elif mutation == "group_opacity":
        group["opacity"] = 0.4
    elif mutation == "order":
        s["layers"][:2] = [group, base]
    elif mutation == "remove":
        s["layers"].pop(1)
    else:
        s["layers"].insert(1, {**deepcopy(base), "id": "inserted", "opacity": 0.5})
    result = r.render(s)
    assert result.render_metrics["reuse_cache_hits"]["prefix"] == 0
    assert result.render_metrics["prefix_builds"] == 1
    assert result.render_metrics["prefix_pixels"] == s["canvas"]["width"] * 96
    assert sum(kind == "prefix" for kind, _ in r._reuse.entries) == 1
    assert_cold_equal(tmp_path, s, result)


def test_files_fonts_and_geometry_are_validated_before_backdrop_reuse(tmp_path):
    Image.new("RGBA", (128, 96), "red").save(tmp_path / "base.png")
    font = tmp_path / "font.ttf"
    font.write_bytes(ImageFont.load_default(size=12).path.getvalue())
    s = make_scene()
    s["layers"][0] = SCENE(
        {
            "version": 1,
            "canvas": s["canvas"],
            "layers": [{"id": "base", "source": "base.png"}],
        }
    )["layers"][0]
    s["layers"][1]["group"]["layers"][0]["text_style"]["font"] = "font.ttf"
    r = renderer(tmp_path)
    r.render(s)
    edit_sprite(s)
    reused = r.render(s)
    assert reused.render_metrics["reuse_cache_hits"]["prefix"] == 1
    Image.new("RGBA", (128, 96), "blue").save(tmp_path / "base.png")
    changed = r.render(s)
    assert changed.render_metrics["prefix_builds"] == 1
    assert changed.content != reused.content
    assert_cold_equal(tmp_path, s, changed)
    # Metadata-only font replacement invalidates even when the bytes are the same.
    font.write_bytes(font.read_bytes())
    changed = r.render(s)
    assert changed.render_metrics["prefix_builds"] == 1
    s["layers"][0]["opacity"] = -1
    with pytest.raises(ValueError):
        r.render(s)
    assert r._frame is changed
    s["layers"][0]["opacity"] = 1
    (tmp_path / "base.png").unlink()
    with pytest.raises(ValueError, match="No such file"):
        r.render(s)
    (tmp_path / "base.png").symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="inside"):
        r.render(s)
    assert r._frame is changed


@pytest.mark.parametrize("reuse_limit", [0, 4096])
def test_ineligible_or_evicted_prefix_rebuilds_without_exceeding_budget(
    tmp_path, reuse_limit
):
    s = make_scene()
    r = renderer(tmp_path, reuse_cache_max_bytes=reuse_limit)
    r.render(s)
    edit_sprite(s)
    frame = r.render(s)
    assert frame.render_metrics["prefix_builds"] == 1
    assert frame.render_metrics["reuse_cache_hits"]["prefix"] == 0
    assert not any(kind == "prefix" for kind, _ in r._reuse.entries)
    assert r._reuse.bytes <= reuse_limit
    assert_cold_equal(tmp_path, s, frame)


def test_eviction_force_failure_and_lazy_cache_lookup(tmp_path):
    s = make_scene()
    r = renderer(tmp_path)
    first = r.render(s)
    # Ordinary complete-output hits retain last-good metrics and timestamp.
    assert r.render(s) is first
    edit_sprite(s)
    r._reuse.discard_kind("prefix")
    rebuilt = r.render(s)
    assert rebuilt.render_metrics["prefix_builds"] == 1
    prefix = next(
        value for (kind, _), (value, _) in r._reuse.entries.items() if kind == "prefix"
    )
    prefix_pixels = prefix.tobytes()
    # This new appearance fails AFTER the prefix has been reused.
    edit_sprite(s, "#ee00ffa0")
    with patch("custom_components.image_compositor.renderer.MAX_ANIMATION_BYTES", 1):
        with pytest.raises(ValueError, match="64 MiB"):
            r.render(s)
    assert r._frame is rebuilt and not r._packets
    assert prefix.tobytes() == prefix_pixels
    recovered = r.render(s)
    assert_cold_equal(tmp_path, s, recovered)
    forced = r.render(s, force=True)
    assert forced.content == recovered.content
    assert forced.render_metrics["prefix_builds"] == 1
    assert forced.render_metrics["reuse_cache_hits"]["prefix"] == 0
    # Only encoding changes: cached samples suffice, so do not probe/build backdrop.
    r.quality = 70
    encoding_only = r.render(s)
    assert encoding_only.render_metrics["prefix_builds"] == 0
    assert encoding_only.render_metrics["reuse_cache_hits"]["prefix"] == 0
    assert encoding_only.render_metrics["prefix_reused_pixels"] == 0


def test_no_static_prefix_and_static_only_scenes_do_not_cache_backdrops(tmp_path):
    s = make_scene()
    s["layers"][0]["animate"] = {
        "opacity": {"from": 0.2, "to": 0.8, "easing": "linear", "ping_pong": False}
    }
    r = renderer(tmp_path)
    first = r.render(s)
    assert first.render_metrics["prefix_builds"] == 0
    assert not any(kind == "prefix" for kind, _ in r._reuse.entries)
    del s["layers"][0]["animate"]
    del s["layers"][-2]["animate"]
    static = r.render(s)
    assert static.render_metrics["prefix_builds"] == 0
    assert not any(kind == "prefix" for kind, _ in r._reuse.entries)
    assert_cold_equal(tmp_path, s, static)


def test_reduced_working_grid_and_independent_outputs(tmp_path):
    s = make_scene()
    sizes = {"image": (64, 48), "camera": (32, 24)}
    r = SceneRenderer(
        tmp_path, tmp_path, output_sizes=sizes, render_at_output_resolution=True
    )
    r.render(s)
    edit_sprite(s)
    f = r.render(s)
    assert f.render_metrics["prefix_reused_pixels"] == 64 * 48
    assert f.output_sizes == sizes
    assert Image.open(BytesIO(f.content_for("image"))).size == (64, 48)
    cold = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes=sizes,
        prefix_reuse=False,
        dirty_rendering=False,
        render_at_output_resolution=True,
    ).render(s)
    assert f.outputs == cold.outputs and f.camera_frames == cold.camera_frames
    r.output_sizes = {"image": (80, 60), "camera": (32, 24)}
    resized = r.render(s)
    assert resized.render_metrics["prefix_builds"] == 1
    assert resized.render_metrics["prefix_pixels"] == 80 * 60


async def test_real_ha_event_templates_reload_and_metrics(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "scene.yaml").write_text("""version: 1
canvas: {width: 64, height: 32}
animation: {duration: 1, fps: 4}
layers:
  - id: base
    shape: rectangle
    shape_style: {width: 64, height: 32, fill: '#203040ff'}
  - id: marker
    icon: mdi:fan
    icon_style:
      size: 12
      color: "{{ states('sensor.color') }}"
    animate:
      rotation: {from: 0, to: 360}
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Backdrop",
        unique_id="scene.yaml",
        data={"name": "Backdrop", "scene_file": "scene.yaml"},
        options={"entity_types": ["image", "camera"], "debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.color", "red")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    first = c.data
    hass.states.async_set("sensor.color", "blue")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success and c.data.content != first.content
    assert c.data.render_metrics["reuse_cache_hits"]["prefix"] == 1
    for domain in ("image", "camera"):
        assert (
            hass.states.get(f"{domain}.backdrop").attributes["render_metrics"][
                "prefix_builds"
            ]
            == 0
        )
    await hass.services.async_call(
        DOMAIN, "reload", {"entry_id": entry.entry_id}, blocking=True
    )
    assert c.last_update_success
    assert c.data.render_metrics["prefix_builds"] == 1
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_prefix_lru_pressure_and_large_canvas_admission(tmp_path):
    s = make_scene()
    r = renderer(tmp_path)
    r.render(s)
    # Fill the existing cache to evict the backdrop naturally, without pinning it.
    r._reuse.put("encoded", b"pressure", b"accounting fixture", r._reuse.max_bytes)
    assert not any(kind == "prefix" for kind, _ in r._reuse.entries)
    edit_sprite(s)
    result = r.render(s)
    assert result.render_metrics["prefix_builds"] == 1
    assert result.render_metrics["reuse_cache_hits"]["prefix"] == 0
    assert result.render_metrics["reuse_cache_bytes"] <= 16 * 1024 * 1024
    assert_cold_equal(tmp_path, s, result)
    # Valid animation, but a >8 MiB working backdrop is never admitted.
    large = SCENE(
        {
            "version": 1,
            "canvas": {"width": 1536, "height": 1536},
            "animation": {"duration": 1, "fps": 2},
            "layers": [
                {
                    "id": "base",
                    "shape": "rectangle",
                    "shape_style": {"width": 1536, "height": 1536, "fill": "blue"},
                },
                {
                    "id": "sprite",
                    "text": "X",
                    "animate": {"left": {"from": 50, "to": 100}},
                },
            ],
        }
    )
    large_renderer = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"camera": (64, 64)}
    )
    large_renderer.render(large)
    assert not any(kind == "prefix" for kind, _ in large_renderer._reuse.entries)
    large["layers"][1]["text"] = "Y"
    changed = large_renderer.render(large)
    assert changed.render_metrics["prefix_builds"] == 1
    assert changed.render_metrics["reuse_cache_hits"]["prefix"] == 0


def test_prefix_boundary_and_timeline_edits(tmp_path):
    s = make_scene()
    r = renderer(tmp_path)
    r.render(s)
    s["animation"].update(fps=5, duration=2)
    edit_sprite(s)
    retimed = r.render(s)
    assert retimed.render_metrics["reuse_cache_hits"]["prefix"] == 1
    assert_cold_equal(tmp_path, s, retimed)
    # Previously static group becomes animated: it must leave the backdrop.
    s["layers"][1]["animate"] = {
        "opacity": {"from": 0, "to": 1, "easing": "linear", "ping_pong": False}
    }
    changed = r.render(s)
    assert changed.render_metrics["prefix_builds"] == 1
    assert changed.render_metrics["reuse_cache_hits"]["prefix"] == 0
    assert_cold_equal(tmp_path, s, changed)
