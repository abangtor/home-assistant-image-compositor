"""Integration guard: an unchanged templated path may hide changed asset geometry."""

from copy import deepcopy
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from PIL import Image
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.image_compositor.const import DOMAIN
from custom_components.image_compositor.editor import handle_editor, render_preview
from custom_components.image_compositor.layout_editor import ENABLED


async def asset_entry(hass, root, nested):
    hass.config.config_dir = str(root)
    Image.new("RGBA", (4, 4), "red").save(root / "asset.png")
    picture = """- id: picture
  source: "{{ states('sensor.path') }}"
  layout: {left: 4, top: 4, width: auto, anchor: top_left}
"""
    if nested:
        picture = """- id: parent
  layout: {left: 20, top: 15}
  group:
    width: 20
    height: 20
    layers:
""" + "".join("      " + line + "\n" for line in picture.splitlines())
    (root / "scene.yaml").write_text(
        "version: 1\ncanvas: {width: 40, height: 30}\nlayers:\n"
        + "".join("  " + line + "\n" for line in picture.splitlines())
    )
    hass.states.async_set("sensor.path", "asset.png")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Asset snapshot safety",
        unique_id="scene.yaml",
        data={"name": "Asset snapshot safety", "scene_file": "scene.yaml"},
        options={ENABLED: True},
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await handle_editor(hass, {"action": "get", "entry_id": entry.entry_id})
    return entry, model


@pytest.mark.parametrize("nested", [False, True])
@pytest.mark.parametrize("when", ["before", "during_render"])
async def test_asset_replacement_invalidates_canvas_geometry(
    hass, tmp_path, nested, when
):
    entry, model = await asset_entry(hass, tmp_path, nested)
    node = model["object_tree"][0]
    if nested:
        node = node["children"][0]
    assert node["geometry"] is not None
    options, frame = deepcopy(dict(entry.options)), entry.runtime_data.data

    def replace():
        Image.new("RGBA", (12, 8), "blue").save(tmp_path / "asset.png")

    def rendering(*args, **kwargs):
        result = render_preview(*args, **kwargs)
        replace()
        return result

    if when == "before":
        replace()
    with patch(
        "custom_components.image_compositor.editor.render_preview",
        side_effect=rendering if when == "during_render" else render_preview,
    ):
        with pytest.raises(
            HomeAssistantError, match="[Cc]anvas|[Gg]eometry|[Aa]rtwork"
        ):
            await handle_editor(
                hass,
                {
                    "action": "save_properties",
                    "entry_id": entry.entry_id,
                    "expected_revision": model["revision"],
                    "expected_state_revision": model["state_revision"],
                    "expected_geometry_revision": model["geometry_revision"],
                    "canvas_edit": True,
                    "layer_id": "picture",
                    "properties": {"fields": {"rotation": 45}},
                },
            )
    assert dict(entry.options) == options and entry.runtime_data.data is frame


@pytest.mark.parametrize("kind", ["static", "sequence", "imported", "svg"])
def test_native_frame_zero_measurement_matches_live_geometry(tmp_path, kind):
    from custom_components.image_compositor.asset_snapshot_editor import (
        measure_asset_snapshot,
    )
    from custom_components.image_compositor.renderer import SceneRenderer
    from custom_components.image_compositor.scene import validate_scene

    Image.new("RGBA", (4, 4), "red").save(tmp_path / "red.png")
    Image.new("RGBA", (4, 4), "blue").save(tmp_path / "blue.png")
    frames = [Image.new("RGBA", (4, 4), color) for color in ("red", "blue")]
    frames[0].save(
        tmp_path / "import.webp",
        save_all=True,
        append_images=frames[1:],
        duration=[500, 500],
        lossless=True,
        loop=0,
    )
    (tmp_path / "icon.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 4 4">'
        '<rect id="box" width="4" height="4" fill="red"/></svg>'
    )
    layer = {"id": "asset", "source": "red.png"}
    if kind == "sequence":
        layer = {
            "id": "asset",
            "frames": ["red.png", "blue.png"],
            "sequence": {"reverse": True},
        }
    elif kind == "imported":
        layer = {"id": "asset", "animated_source": "import.webp"}
    elif kind == "svg":
        layer = {
            "id": "asset",
            "source": "icon.svg",
            "svg_elements": {"box": {"animate": {"opacity": {"from": 0.2, "to": 1}}}},
        }
    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 40, "height": 30},
            "animation": {"duration": 1, "fps": 2, "loop": False},
            "layers": [
                {
                    "id": "parent",
                    "group": {"width": 10, "height": 10, "layers": [layer]},
                    "layout": {"left": 20, "top": 15, "width": 20},
                    "animate": {"rotation": {"from": 30, "to": 90}},
                }
            ],
        }
    )
    (tmp_path / "scene.yaml").write_text("# Snapshot already validated by caller.\n")
    before = deepcopy(scene)
    live = SceneRenderer(tmp_path, tmp_path, output_sizes={"camera": (20, 15)}).render(
        scene
    )
    content, caches = live.content, deepcopy(live.layer_geometry)
    measured = measure_asset_snapshot(tmp_path, "scene.yaml", scene)
    assert measured == live.layer_geometry
    assert scene == before and live.content == content and live.layer_geometry == caches


async def test_manual_inspector_does_not_require_asset_measurement(hass, tmp_path):
    entry, model = await asset_entry(hass, tmp_path, False)
    with patch(
        "custom_components.image_compositor.editor.measure_asset_snapshot",
        side_effect=AssertionError("Manual inspector is not a measured-canvas edit"),
    ):
        await handle_editor(
            hass,
            {
                "action": "save_properties",
                "entry_id": entry.entry_id,
                "expected_revision": model["revision"],
                "layer_id": "picture",
                "properties": {"fields": {"rotation": 45}},
            },
        )


async def test_reduced_published_grid_baseline_stays_comparable(hass, tmp_path):
    """Pose setup can verify its baseline before deriving native frozen geometry."""
    from custom_components.image_compositor.editor import check_geometry_snapshot

    entry, _ = await asset_entry(hass, tmp_path, False)
    hass.config_entries.async_update_entry(
        entry,
        options={
            **entry.options,
            "render_at_output_resolution": True,
            "image_width": 20,
            "image_height": 15,
        },
    )
    await hass.async_block_till_done(wait_background_tasks=True)
    model = await handle_editor(hass, {"action": "get", "entry_id": entry.entry_id})
    assert model["layers"][0]["geometry"]["native"] is False
    assert not model["layers"][0]["transform_editable"]
    c = entry.runtime_data
    base = {key: value for key, value in c.scene.items() if key != "layers"}
    base["layers"] = list(deepcopy(c.editor_definitions).values())
    await check_geometry_snapshot(
        hass,
        entry,
        c,
        {
            "expected_state_revision": model["state_revision"],
            "expected_geometry_revision": model["geometry_revision"],
        },
        base,
        tmp_path / "scene.yaml",
    )
