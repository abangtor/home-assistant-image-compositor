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
    assert node["snapshot_transform_editable"]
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
