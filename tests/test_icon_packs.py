"""Local packs share badge styling, strict SVG safety and cache invalidation."""

import json
import os
from copy import deepcopy
from io import BytesIO

import pytest
import voluptuous as vol
import yaml
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.icon_packs import IconPackLoader
from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import load_scene, validate_scene
from custom_components.image_compositor.scene_export import prepare_export

SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
    '<path fill="currentColor" d="M0 0H24V24H0Z"/></svg>'
)
HALF = SVG.replace("M0 0H24V24H0Z", "M0 0H12V24H0Z")


def make_scene(tmp_path, packs=None, **extra):
    (tmp_path / "icons").mkdir(exist_ok=True)
    (tmp_path / "icons" / "square.svg").write_text(SVG)
    data = {
        "version": 1,
        "canvas": {"width": 32, "height": 32},
        "icon_packs": packs or {"my": {"directory": "icons"}},
        "layers": [
            {
                "id": "badge",
                "icon": "my:square",
                "icon_style": {
                    "size": 16,
                    "padding": 8,
                    "color": "#ff0000",
                    "background": "#0000ff",
                    "shape": "rectangle",
                },
            }
        ],
        **extra,
    }
    return validate_scene(data)


def pixel(frame, xy=(16, 16)):
    return Image.open(BytesIO(frame.content)).convert("RGBA").getpixel(xy)


def test_directory_styling_rotation_alpha_and_cache(tmp_path):
    scene = make_scene(tmp_path)
    renderer = SceneRenderer(tmp_path, tmp_path)
    frame = renderer.render(scene)
    assert pixel(frame) == (255, 0, 0, 255)
    assert pixel(frame, (1, 1)) == (0, 0, 255, 255)
    assert renderer.render(scene) is frame
    scene["layers"][0]["icon_style"].update(
        opacity=0.5, background_opacity=0, rotation=90
    )
    assert pixel(renderer.render(scene)) == (255, 0, 0, 128)
    (tmp_path / "icons/square.svg").write_text(HALF)
    changed = renderer.render(scene)
    assert changed.content != frame.content
    assert pixel(changed, (16, 10))[3] > pixel(changed, (16, 22))[3]
    (tmp_path / "icons/square.svg").unlink()
    with pytest.raises(ValueError, match="badge"):
        renderer.render(scene)


def test_file_and_iconify_manifests_invalidate(tmp_path):
    scene = make_scene(tmp_path, {"my": {"manifest": "icons/pack.json"}})
    manifest = tmp_path / "icons/pack.json"
    manifest.write_text(json.dumps({"icons": {"square": "square.svg"}}))
    renderer = SceneRenderer(tmp_path, tmp_path)
    first = renderer.render(scene)
    (tmp_path / "icons/square.svg").write_text(HALF)
    assert renderer.render(scene).content != first.content
    body = '<path d="M0 0H24V24H0Z" fill="currentColor"/>'
    manifest.write_text(
        json.dumps({"width": 24, "height": 24, "icons": {"square": {"body": body}}})
    )
    assert pixel(renderer.render(scene)) == (255, 0, 0, 255)
    manifest.write_text(
        json.dumps(
            {
                "width": 24,
                "height": 24,
                "icons": {"square": {"body": body.replace("H24", "H12")}},
            }
        )
    )
    assert renderer.render(scene).content != first.content


@pytest.mark.parametrize(
    "body",
    [
        "<script/>",
        '<image href="https://example.com/x"/>',
        '<path style="fill:red"/>',
        "<foreignObject/>",
        '<path fill="url(https://example.com/x)"/>',
    ],
)
def test_unsafe_svg_body_refused(tmp_path, body):
    scene = make_scene(tmp_path, {"my": {"manifest": "icons/pack.json"}})
    (tmp_path / "icons/pack.json").write_text(
        json.dumps({"icons": {"square": {"body": body}}})
    )
    with pytest.raises(ValueError):
        SceneRenderer(tmp_path, tmp_path).render(scene)


@pytest.mark.parametrize(
    "packs",
    [
        [],
        None,
        {"mdi": {"directory": "icons"}},
        {"Bad": {"directory": "icons"}},
        {"x:": {"directory": "icons"}},
        {"my": {}},
        {"my": {"directory": "icons", "manifest": "pack.json"}},
        {"my": {"directory": "../icons"}},
        {"my": {"directory": "/config/icons"}},
        {"my": {"directory": "https://example.com/icons"}},
        {"my": {"directory": "{{ path }}"}},
        {"my": {"directory": "a//b"}},
        {"my": {"directory": 12}},
        {f"p{i}": {"directory": "icons"} for i in range(33)},
    ],
)
def test_invalid_pack_schema(tmp_path, packs):
    data = make_scene(tmp_path)
    data["icon_packs"] = packs
    with pytest.raises(vol.Invalid):
        validate_scene(data)


@pytest.mark.parametrize(
    "name",
    [
        "my:../secret",
        "my:a/b",
        "other:square",
        "my:missing",
        "https://example.org/a",
        "my:",
        "my:square.svg",
    ],
)
def test_bad_or_missing_icons(tmp_path, name):
    scene = make_scene(tmp_path)
    scene["layers"][0]["icon"] = name
    with pytest.raises(ValueError):
        SceneRenderer(tmp_path, tmp_path).render(scene)


def test_symlink_special_files_and_sizes(tmp_path):
    make_scene(tmp_path)

    def loader():
        return IconPackLoader(tmp_path, {"my": {"directory": "icons"}})

    (tmp_path / "icons/link.svg").symlink_to(tmp_path / "icons/square.svg")
    with pytest.raises(ValueError, match="symlink"):
        loader().resolve("my:link")
    os.mkfifo(tmp_path / "icons/fifo.svg")
    with pytest.raises(ValueError, match="regular"):
        loader().resolve("my:fifo")
    (tmp_path / "icons/big.svg").write_bytes(b"x" * (256 * 1024 + 1))
    with pytest.raises(ValueError, match="size limit"):
        loader().resolve("my:big")
    (tmp_path / "linked").symlink_to(tmp_path / "icons", target_is_directory=True)
    with pytest.raises(ValueError, match="symlink"):
        IconPackLoader(tmp_path, {"my": {"directory": "linked"}}).resolve("my:square")


@pytest.mark.parametrize(
    "manifest",
    [
        '{"icons":{},"icons":{}}',
        '{"icons":[]}',
        "[]",
        '{"icons":{"square":"../outside.svg"}}',
        '{"icons":{"square":"a.png"}}',
        '{"icons":{"square":{"body":"<path/>","width":"bad"}}}',
        '{"icons":{"square":{"body":"<path/>","hFlip":true}}}',
        '{"icons":{"square":false}}',
    ],
)
def test_invalid_manifests(tmp_path, manifest):
    scene = make_scene(tmp_path, {"my": {"manifest": "icons/pack.json"}})
    (tmp_path / "icons/pack.json").write_text(manifest)
    with pytest.raises(ValueError):
        SceneRenderer(tmp_path, tmp_path).render(scene)


def test_include_merge_export_and_spook_location(tmp_path):
    (tmp_path / "common.yaml").write_text(
        "icon_packs:\n  my: {directory: spook/icons}\n  custom: {directory: old}\n"
    )
    (tmp_path / "extra.yaml").write_text(
        "icon_packs:\n  other: {manifest: icons/set.json}\n  my: {directory: ignored}\n"
    )
    (tmp_path / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 32, height: 32}\n"
        "<<: [!include common.yaml, !include extra.yaml]\n"
        "icon_packs:\n  custom: {directory: local}\nlayers: []\n"
    )
    scene = load_scene(tmp_path, "scene.yaml")
    assert scene["icon_packs"] == {
        "my": {"directory": "spook/icons"},
        "other": {"manifest": "icons/set.json"},
        "custom": {"directory": "local"},
    }
    _, result = prepare_export(tmp_path, "scene.yaml", [], {}, {})
    assert yaml.safe_load(result["text"])["icon_packs"] == scene["icon_packs"]


async def test_ha_jinja_reactivity_nested_preview_and_reload(hass, tmp_path):
    from custom_components.image_compositor.editor import resolve_editor_snapshot

    scene = make_scene(tmp_path)
    (tmp_path / "icons/half.svg").write_text(HALF)
    scene["layers"][0]["icon"] = (
        "{{ 'my:square' if is_state('input_boolean.full', 'on') else 'my:half' }}"
    )
    scene["layers"] = [
        {"id": "group", "group": {"width": 32, "height": 32, "layers": scene["layers"]}}
    ]
    path = tmp_path / "scene.yaml"
    path.write_text(yaml.safe_dump(scene))
    hass.config.config_dir = str(tmp_path)
    e = MockConfigEntry(
        domain=DOMAIN,
        title="Pack",
        data={"name": "Pack", "scene_file": "scene.yaml"},
        options={"debounce_ms": 0},
    )
    e.add_to_hass(hass)
    hass.states.async_set("input_boolean.full", "on")
    assert await hass.config_entries.async_setup(e.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    c = e.runtime_data
    assert c.last_update_success and c.data is not None
    first = c.data.content
    hass.states.async_set("input_boolean.full", "off")
    await hass.async_block_till_done(wait_background_tasks=True)
    assert c.data.content != first
    candidate = load_scene(tmp_path, "scene.yaml")
    before = deepcopy(candidate)
    snapshot, _ = await resolve_editor_snapshot(hass, e, candidate, path, {})
    assert snapshot["icon_packs"] == scene["icon_packs"] and candidate == before
    assert SceneRenderer(tmp_path, tmp_path).render(snapshot).content == c.data.content
    (tmp_path / "icons/half.svg").write_text(SVG)
    await c.async_refresh()
    assert c.data.content == first
    assert path.read_text() == yaml.safe_dump(scene)


@pytest.mark.parametrize("viewbox", ["0 0 24 24", "0,0,24,24", "0 0 24 48"])
def test_metadata_aspect_and_viewbox(tmp_path, viewbox):
    scene = make_scene(tmp_path)
    data = SVG.replace("0 0 24 24", viewbox).replace(
        "</svg>",
        '<metadata><source href="https://example.org">License</source></metadata></svg>',
    )
    (tmp_path / "icons/square.svg").write_text(data)
    assert pixel(SceneRenderer(tmp_path, tmp_path).render(scene))[3] == 255


@pytest.mark.parametrize(
    "raw",
    [b'<!DOCTYPE svg [<!ENTITY x "y">]><svg/>', b"<?unsafe data?><svg/>", b"\xff\xfe"],
)
def test_dtd_processing_instructions_and_bad_encoding(tmp_path, raw):
    scene = make_scene(tmp_path)
    (tmp_path / "icons/square.svg").write_bytes(raw)
    with pytest.raises(ValueError):
        SceneRenderer(tmp_path, tmp_path).render(scene)


def test_animated_group_reuses_and_invalidates_pack_icon(tmp_path):
    scene = make_scene(tmp_path)
    scene["animation"] = {"duration": 1, "fps": 4, "loop": True}
    scene["layers"][0]["animate"] = {"rotation": {"from": 0, "to": 90}}
    scene = validate_scene(scene)
    (tmp_path / "icons/square.svg").write_text(HALF)
    renderer = SceneRenderer(tmp_path, tmp_path)
    first = renderer.render(scene)
    assert len(first.frame_durations_ms) == 4
    assert renderer.render(scene) is first
    (tmp_path / "icons/square.svg").write_text(SVG)
    assert renderer.render(scene).content != first.content


def test_manifest_and_svg_size_limits_on_warm_cache(tmp_path):
    scene = make_scene(tmp_path, {"my": {"manifest": "icons/pack.json"}})
    manifest = tmp_path / "icons/pack.json"
    manifest.write_text('{"icons":{"square":"square.svg"}}')
    renderer = SceneRenderer(tmp_path, tmp_path)
    renderer.render(scene)
    manifest.write_bytes(b" " * (2 * 1024 * 1024 + 1))
    with pytest.raises(ValueError, match="size limit"):
        renderer.render(scene)
