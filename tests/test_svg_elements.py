"""Targeted SVG controls preserve geometry, safety and cached output semantics."""

from copy import deepcopy
from io import BytesIO
from unittest.mock import patch

import pytest
import voluptuous as vol
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE, load_scene
from custom_components.image_compositor.svg_elements import (
    SVG_ELEMENTS,
    render_elements,
    sample,
)

SVG = b"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
<g id="rotor" transform="translate(4 0)"><rect id="blade" x="0" y="0"
width="4" height="4" fill="red"/></g>
<circle id="housing" cx="20" cy="20" r="2" fill="blue"/></svg>"""


def scene(root, specs, animated=False):
    (root / "fan.svg").write_bytes(SVG)
    return SCENE(
        {
            "version": 1,
            "canvas": {"width": 48, "height": 48},
            **(
                {"animation": {"duration": 1, "fps": 4, "loop": False}}
                if animated
                else {}
            ),
            "layers": [{"id": "fan", "source": "fan.svg", "svg_elements": specs}],
        }
    )


def test_preserves_original_transform_and_nested_target_order():
    specs = SVG_ELEMENTS({"rotor": {"translate_x": 4}, "blade": {"fill": "green"}})
    im = render_elements(SVG, specs, (0,), 48, 100000)[0]
    assert im.getpixel((20, 4)) == (0, 128, 0, 255)
    assert im.getpixel((10, 4))[3] == 0
    assert im.getpixel((40, 40)) == (0, 0, 255, 255)
    reversed_specs = dict(reversed(list(specs.items())))
    assert (
        render_elements(SVG, reversed_specs, (0,), 48, 100000)[0].tobytes()
        == im.tobytes()
    )


@pytest.mark.parametrize(
    "prop,a,b,expected",
    [
        ("rotation", 0, 180, 90),
        ("translate_x", -4, 4, 0),
        ("translate_y", 2, 6, 4),
        ("scale_x", 0, 2, 1),
        ("scale_y", 1, 3, 2),
        ("opacity", 0, 1, 0.5),
        ("stroke_dashoffset", 0, 20, 10),
        ("fill", "#ff000000", "#0000ffff", (128, 0, 128, 128)),
        ("stroke", "red", "blue", (128, 0, 128, 255)),
    ],
)
def test_track_sampling_and_easing(prop, a, b, expected):
    spec = SVG_ELEMENTS({"blade": {"animate": {prop: {"from": a, "to": b}}}})["blade"]
    assert sample(spec, 0.5)[0][prop] == expected
    spec["animate"][prop].update(easing="ease_in_out", ping_pong=True)
    assert sample(spec, 0)[0][prop] == sample(spec, 1)[0][prop]


@pytest.mark.parametrize(
    "spec",
    [
        {"opacity": 1.1},
        {"rotation": float("nan")},
        {"scale_x": -1},
        {"translate_y": True},
        {"origin": [float("inf"), 0]},
        {"fill": "url(#housing)"},
        {"animate": {"fill": {"from": 1, "to": "red"}}},
    ],
)
def test_reject_invalid_values_before_rasterization(spec):
    with patch("custom_components.image_compositor.svg_elements.render_svg") as spy:
        with pytest.raises((ValueError, vol.Invalid)):
            render_elements(SVG, SVG_ELEMENTS({"blade": spec}), (0, 1), 48, 100000)
    spy.assert_not_called()


@pytest.mark.parametrize(
    "raw,target",
    [
        (SVG, "missing"),
        (SVG.replace(b'id="housing"', b'id="blade"'), "blade"),
        (SVG.replace(b'<g id="rotor"', b'<g onclick="x" id="rotor"'), "rotor"),
        (SVG.replace(b"<circle", b"<script"), "rotor"),
        (
            SVG.replace(b'<g id="rotor"', b'<defs id="definition"/><g id="rotor"'),
            "definition",
        ),
    ],
)
def test_unknown_duplicate_and_unsafe_targets_fail(raw, target):
    with pytest.raises(ValueError):
        render_elements(raw, SVG_ELEMENTS({target: {"opacity": 0}}), (0,), 48, 100000)


def test_animation_output_cache_force_and_file_edits(tmp_path):
    s = scene(
        tmp_path,
        {
            "rotor": {
                "origin": [12, 12],
                "animate": {"rotation": {"from": 0, "to": 180}},
            }
        },
        True,
    )
    before = deepcopy(s)
    r = SceneRenderer(
        tmp_path, tmp_path, output_sizes={"image": (0, 0), "camera": (24, 24)}
    )
    first = r.render(s)
    assert s == before and r.render(s) is first
    assert first.sequence_layers == first.sequence_frames == 0
    assert len(first.camera_frames) == 4 and len(set(first.camera_frames)) == 4
    assert Image.open(BytesIO(first.content)).n_frames == 4
    s["layers"][0]["opacity"] = 0.5
    with patch(
        "custom_components.image_compositor.renderer.render_elements",
        side_effect=AssertionError,
    ):
        changed = r.render(s)
    assert changed.content != first.content
    cold = SceneRenderer(
        tmp_path, tmp_path, output_sizes=r.output_sizes, reuse_cache_max_bytes=0
    ).render(s)
    assert (
        cold.outputs == changed.outputs and cold.camera_frames == changed.camera_frames
    )
    assert r.render(s, force=True).content == changed.content
    (tmp_path / "fan.svg").write_bytes(SVG.replace(b'fill="red"', b'fill="green"'))
    modified = r.render(s)
    assert modified.content != changed.content
    (tmp_path / "fan.svg").unlink()
    with pytest.raises(ValueError):
        r.render(s)
    assert r._frame is modified
    (tmp_path / "fan.svg").symlink_to("/etc/passwd")
    with pytest.raises(ValueError, match="inside"):
        r.render(s)


def test_opacity_color_scale_dash_and_budget():
    specs = SVG_ELEMENTS(
        {
            "rotor": {"opacity": 0.5, "scale_x": 2},
            "blade": {"fill": "#00ff0080", "stroke": "red", "stroke_dashoffset": 2},
        }
    )
    im = render_elements(SVG, specs, (0,), 48, 100000)[0]
    assert im.getpixel((24, 4)) == (0, 255, 0, 64)
    assert im.getpixel((40, 40)) == (0, 0, 255, 255)
    with pytest.raises(ValueError, match="64 MP"):
        render_elements(SVG, specs, (0, 1), 48, 48 * 48)
    with pytest.raises(vol.Invalid):
        SVG_ELEMENTS({f"a{i}": {} for i in range(33)})
    with pytest.raises(vol.Invalid):
        SVG_ELEMENTS({"a": {"animate": {"d": {"from": 0, "to": 1}}}})


def test_static_style_and_width_tracks_reduced_resolution(tmp_path):
    s = scene(tmp_path, {"blade": {"fill": "green"}})
    r = SceneRenderer(
        tmp_path,
        tmp_path,
        output_sizes={"image": (24, 24)},
        render_at_output_resolution=True,
    )
    im = Image.open(BytesIO(r.render(s).content))
    assert im.getpixel((5, 2)) == (0, 128, 0, 255)
    s["animation"] = {"duration": 1, "fps": 4, "loop": False}
    s["layers"][0]["animate"] = {
        "width": {"from": 24, "to": 48, "easing": "linear", "ping_pong": False}
    }
    assert len(r.render(s).frame_durations_ms) == 4
    s["layers"] = SCENE(
        {
            **s,
            "layers": [
                {"id": "g", "group": {"width": 48, "height": 48, "layers": s["layers"]}}
            ],
        }
    )["layers"]
    assert len(r.render(s).frame_durations_ms) == 4


def test_schema_timeline_and_post_wrapper_safety(tmp_path):
    with pytest.raises(vol.Invalid):
        SCENE(
            {
                "version": 1,
                "canvas": {"width": 2, "height": 2},
                "layers": [{"id": "x", "icon": "mdi:fan", "svg_elements": {"a": {}}}],
            }
        )
    (tmp_path / "s.yaml").write_text(
        "version: 1\ncanvas: {width: 2, height: 2}\nlayers:\n"
        "- id: a\n  source: fan.svg\n  svg_elements:\n"
        "    rotor:\n      animate:\n        opacity: {from: 0, to: 1}\n"
    )
    with pytest.raises(ValueError, match="animation settings"):
        load_scene(tmp_path, "s.yaml")
    raw = (
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
        + b"<g>" * 30
        + b'<path id="p" d="M0 0L1 1"/>'
        + b"</g>" * 30
        + b"</svg>"
    )
    with pytest.raises(ValueError, match="nesting"):
        render_elements(raw, SVG_ELEMENTS({"p": {"rotation": 1}}), (0,), 48, 100000)


async def test_ha_templated_element_style(hass, tmp_path):
    hass.config.config_dir = str(tmp_path)
    (tmp_path / "fan.svg").write_bytes(SVG)
    (tmp_path / "s.yaml").write_text("""version: 1
canvas: {width: 48, height: 48}
animation: {duration: 1, fps: 4}
layers:
  - id: fan
    source: fan.svg
    svg_elements:
      rotor:
        origin: [12, 12]
        animate:
          rotation: {from: 0, to: 360}
      blade:
        fill: "{{ states('sensor.paint') }}"
""")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="SVG",
        unique_id="s.yaml",
        data={"name": "SVG", "scene_file": "s.yaml"},
        options={"debounce_ms": 0},
    )
    entry.add_to_hass(hass)
    hass.states.async_set("sensor.paint", "red")
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = entry.runtime_data
    assert c.last_update_success
    old = c.data
    hass.states.async_set("sensor.paint", "green")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.last_update_success and c.data.content != old.content
    await hass.services.async_call(
        DOMAIN, "reload", {"entry_id": entry.entry_id}, blocking=True
    )
    assert c.last_update_success
    assert await hass.config_entries.async_unload(entry.entry_id)
