"""Animated container display frames, timings, bounded decoding and HA lifecycle."""

from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
import voluptuous as vol
from PIL import Image, ImageDraw
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.animated_source import load_animation
from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE, load_scene

FORMATS = [("gif", "GIF"), ("webp", "WEBP"), ("png", "PNG")]


def container(root, ext, fmt, *, poster=False):
    images = []
    for color in ("red", "green", "blue"):
        im = Image.new("RGBA", (16, 16))
        ImageDraw.Draw(im).rectangle((4, 4, 11, 11), fill=color)
        images.append(im)
    options = {"duration": [100, 200, 100], "loop": 0}
    if fmt == "GIF":
        options.update(disposal=2, optimize=False)
    if fmt == "WEBP":
        options.update(lossless=True, kmin=1, kmax=1)
    if poster:
        images.insert(0, Image.new("RGBA", (16, 16), "yellow"))
        options["default_image"] = True
    path = root / f"clip.{ext}"
    images[0].save(path, format=fmt, save_all=True, append_images=images[1:], **options)
    return path


def scene(path, **layer_options):
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": 32, "height": 32},
            "animation": {"duration": 0.4, "fps": 10},
            "layers": [
                {
                    "id": "import",
                    "animated_source": path.name,
                    "layout": {"width": "auto"},
                    **layer_options,
                }
            ],
        }
    )


def render(root, s, **kwargs):
    return SceneRenderer(
        root, root, output_sizes={"image": (0, 0), "camera": (16, 16)}, **kwargs
    ).render(s)


@pytest.mark.parametrize("ext,fmt", FORMATS)
def test_decode_and_playback_timing_alpha_and_independent_outputs(tmp_path, ext, fmt):
    path = container(tmp_path, ext, fmt)
    frames, holds, byte_count = load_animation(path, 1000000, 1000000)
    assert holds == (100, 200, 100)
    assert len(frames) == 3 and byte_count == path.stat().st_size
    assert frames[0].getpixel((0, 0))[3] == 0
    s = scene(path)
    before = deepcopy(s)
    result = render(tmp_path, s)
    assert s == before
    assert result.frame_durations_ms == (100,) * 4
    assert result.sequence_frames == 3 and result.sequence_layers == 1
    assert len(result.camera_frames) == 4
    assert result.camera_frames[1] == result.camera_frames[2]
    assert result.camera_frames[0] != result.camera_frames[1] != result.camera_frames[3]
    clip = Image.open(BytesIO(result.content))
    for i, color in enumerate(((255, 0, 0, 255), (0, 128, 0, 255), (0, 0, 255, 255))):
        clip.seek(i)
        im = clip.convert("RGBA")
        assert im.getpixel((16, 16)) == color
        assert im.getpixel((0, 0))[3] == 0
    assert Image.open(BytesIO(result.camera_frames[0])).size == (16, 16)


def test_apng_poster_is_not_played_and_disposal_is_applied(tmp_path):
    path = container(tmp_path, "apng", "PNG", poster=True)
    frames, holds, _ = load_animation(path, 1000000, 1000000)
    assert len(frames) == 3 and holds == (100, 200, 100)
    assert frames[0].getpixel((8, 8)) == (255, 0, 0, 255)
    assert frames[0].getpixel((0, 0))[3] == 0
    # Frames use source replacement and background disposal; old markers must clear.
    ims = []
    for x, color in ((0, "red"), (8, "blue"), (4, "green")):
        im = Image.new("RGBA", (16, 16))
        ImageDraw.Draw(im).rectangle((x, 0, x + 3, 3), fill=color)
        ims.append(im)
    ims[0].save(
        path,
        format="PNG",
        save_all=True,
        append_images=ims[1:],
        duration=100,
        disposal=[0, 1, 0],
        blend=[0, 0, 0],
    )
    decoded, _, _ = load_animation(path, 1000000, 1000000)
    assert decoded[1].getpixel((0, 0))[3] == 0
    assert decoded[2].getpixel((8, 0))[3] == 0
    assert decoded[2].getpixel((4, 0)) == (0, 128, 0, 255)


@pytest.mark.parametrize(
    "mode,reverse",
    [("loop", False), ("once", False), ("ping_pong", False), ("loop", True)],
)
def test_existing_sequence_controls_and_transform_tracks(tmp_path, mode, reverse):
    path = container(tmp_path, "webp", "WEBP")
    s = scene(
        path,
        sequence={"mode": mode, "reverse": reverse, "durations": [100, 100, 100]},
        animate={"opacity": {"from": 0.5, "to": 1}},
    )
    s["animation"].update(duration=0.8, fps=10)
    r = render(tmp_path, s)
    assert len(r.camera_frames) == 8
    assert r.camera_frames[0] != r.camera_frames[-1]


def test_cache_invalidation_force_failure_and_path_safety(tmp_path):
    path = container(tmp_path, "webp", "WEBP")
    s = scene(path)
    r = SceneRenderer(tmp_path, tmp_path)
    first = r.render(s)
    assert r.render(s) is first
    s["layers"][0]["opacity"] = 0.8
    with patch(
        "custom_components.image_compositor.renderer.load_animation",
        side_effect=AssertionError,
    ):
        changed = r.render(s)
    assert changed.render_metrics["cache_hits"]["asset"] >= 1
    with patch(
        "custom_components.image_compositor.renderer.load_animation",
        wraps=load_animation,
    ) as spy:
        assert r.render(s, force=True).content == changed.content
        assert spy.call_count == 1
    path.write_bytes(b"broken")
    with pytest.raises(ValueError):
        r.render(s)
    assert r._frame.content == changed.content
    path.unlink()
    with pytest.raises(ValueError, match="No such file"):
        r.render(s)
    path.symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="inside"):
        r.render(s)


@pytest.mark.parametrize("limit", ["bytes", "pixels", "frames", "static", "format"])
def test_decode_limits_and_invalid_inputs(tmp_path, limit):
    path = container(tmp_path, "png", "PNG")
    if limit == "bytes":
        with pytest.raises(ValueError, match="byte budget"):
            load_animation(path, 1, 100000)
    elif limit == "pixels":
        with pytest.raises(ValueError, match="pixel budget"):
            load_animation(path, 100000, 256)
    elif limit == "frames":
        frames = [Image.new("RGBA", (1, 1), (i, 0, 0, 255)) for i in range(121)]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=100)
        with pytest.raises(ValueError, match="120 playable"):
            load_animation(path, 100000, 100000)
    else:
        Image.new("RGB", (1, 1)).save(
            path, format="PNG" if limit == "static" else "JPEG"
        )
        with pytest.raises(ValueError):
            load_animation(path, 100000, 100000)


def test_schema_timeline_skip_and_expanded_reference_budgets(tmp_path):
    path = container(tmp_path, "gif", "GIF")
    with pytest.raises(vol.Invalid):
        scene(path, source="a.png")
    s = scene(path)
    s["animation"].update(duration=0.2, fps=10)
    with pytest.raises(ValueError, match="skips"):
        render(tmp_path, s)
    s["layers"][0]["sequence"]["allow_frame_skip"] = True
    assert render(tmp_path, s).sequence_frames == 3
    s = scene(path)
    s["layers"] = [{**deepcopy(s["layers"][0]), "id": f"i{i}"} for i in range(86)]
    with pytest.raises(ValueError, match="256 expanded"):
        render(tmp_path, s)
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 32, height: 32}\n"
        "layers: [{id: a, animated_source: clip.gif}]\n"
    )
    with pytest.raises(ValueError, match="animation settings"):
        load_scene(tmp_path, "scene.yaml")


def test_nested_group_reduced_resolution_and_static_source_contract(tmp_path):
    path = container(tmp_path, "webp", "WEBP")
    s = scene(path)
    child = s["layers"][0]
    s = SCENE(
        {
            **s,
            "layers": [
                {"id": "group", "group": {"width": 32, "height": 32, "layers": [child]}}
            ],
        }
    )
    r = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (16, 16)},
        render_at_output_resolution=True,
    )
    result = r.render(s)
    assert result.output_sizes == {"image": (16, 16)}
    assert Image.open(BytesIO(result.content)).size == (16, 16)
    ordinary = SCENE(
        {
            "version": 1,
            "canvas": s["canvas"],
            "layers": [{"id": "still", "source": path.name}],
        }
    )
    with pytest.raises(ValueError, match="static"):
        render(tmp_path, ordinary)


async def test_real_ha_template_source_and_reload(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    container(tmp_path, "gif", "GIF")
    container(tmp_path, "webp", "WEBP")
    (tmp_path / "scene.yaml").write_text("""version: 1
canvas: {width: 32, height: 32}
animation: {duration: 0.4, fps: 10}
layers:
  - id: animated
    animated_source: "{{ states('sensor.artwork') }}"
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Imports",
        unique_id="scene.yaml",
        data={"name": "Imports", "scene_file": "scene.yaml"},
        options={"entity_types": ["image", "camera"], "debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.artwork", "clip.gif")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success and len(c.data.camera_frames) == 4
    previous = c.data
    hass.states.async_set("sensor.artwork", "clip.webp")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success and c.data is not previous
    await hass.services.async_call(
        DOMAIN, "reload", {"entry_id": entry.entry_id}, blocking=True
    )
    assert c.last_update_success
    assert await hass.config_entries.async_unload(entry.entry_id)


def test_gif_restore_previous_and_clear_background(tmp_path):
    images = []
    for x, color in ((0, "red"), (8, "blue"), (4, "green")):
        im = Image.new("RGBA", (16, 16))
        ImageDraw.Draw(im).rectangle((x, 0, x + 3, 3), fill=color)
        images.append(im)
    path = tmp_path / "disposal.gif"
    images[0].save(
        path,
        save_all=True,
        append_images=images[1:],
        duration=100,
        disposal=[1, 3, 1],
        optimize=False,
    )
    frames, _, _ = load_animation(path, 1000000, 1000000)
    assert frames[1].getpixel((8, 0)) == (0, 0, 255, 255)
    assert frames[2].getpixel((8, 0))[3] == 0
    assert frames[2].getpixel((0, 0)) == (255, 0, 0, 255)
    assert frames[2].getpixel((4, 0)) == (0, 128, 0, 255)


def test_replaced_file_updates_intermediate_frame_and_shared_decode(tmp_path):
    path = container(tmp_path, "webp", "WEBP")
    s = scene(path)
    s["layers"].append({**deepcopy(s["layers"][0]), "id": "second", "opacity": 0.5})
    r = SceneRenderer(tmp_path, tmp_path, output_sizes={"camera": (0, 0)})
    with patch(
        "custom_components.image_compositor.renderer.load_animation",
        wraps=load_animation,
    ) as spy:
        first = r.render(s)
        assert spy.call_count == 1
    frames, holds, _ = load_animation(path, 1000000, 1000000)
    ImageDraw.Draw(frames[1]).rectangle((4, 4, 11, 11), fill="yellow")
    frames[0].save(
        path,
        save_all=True,
        append_images=frames[1:],
        lossless=True,
        duration=list(holds),
        kmin=1,
        kmax=1,
    )
    replaced = r.render(s)
    assert replaced.camera_frames[0] == first.camera_frames[0]
    assert replaced.camera_frames[1] != first.camera_frames[1]
    assert replaced.camera_frames[3] == first.camera_frames[3]
    cold = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"camera": (0, 0)}, reuse_cache_max_bytes=0
    ).render(s)
    assert replaced.camera_frames == cold.camera_frames


def test_missing_zero_duration_default_and_explicit_override(tmp_path):
    path = container(tmp_path, "gif", "GIF")
    frames, _, _ = load_animation(path, 1000000, 1000000)
    frames[0].save(
        path, save_all=True, append_images=frames[1:], duration=0, disposal=2
    )
    _, holds, _ = load_animation(path, 1000000, 1000000)
    assert holds == (100, 100, 100)
    s = scene(path, sequence={"durations": [100, 200, 100]})
    assert len(render(tmp_path, s).camera_frames) == 4
    s["layers"][0]["sequence"]["durations"] = [100, 100]
    with pytest.raises(ValueError, match="durations must match"):
        render(tmp_path, s)
