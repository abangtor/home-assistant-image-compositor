"""Explicit endpoint sensitivity follows the same easing/ping-pong clock."""

import pytest

from custom_components.image_compositor.track_editor import endpoint_metadata


@pytest.mark.parametrize(
    "ping,phase,expected", [(False, 0.25, 0.25), (True, 0.25, 0.5), (True, 0.75, 0.5)]
)
def test_endpoint_weights_and_units(ping, phase, expected):
    raw = {"animate": {"left": {"from": "10%", "to": 80, "ping_pong": ping}}}
    data = endpoint_metadata(raw, raw, {"width": 200, "height": 100}, phase)["left"]
    assert data["to"]["weight"] == expected
    assert data["from"]["value"] == 20 and data["from"]["percent"]
    assert data["to"]["value"] == 80 and not data["to"]["percent"]
    assert data["from"]["weight"] + data["to"]["weight"] == 1


def test_easing_low_influence_and_template_refusal():
    raw = {
        "animate": {
            "rotation": {
                "from": '{{ states("sensor.x") }}{{ 1 }}',
                "to": 90,
                "easing": "ease_in_out",
            }
        }
    }
    resolved = {"animate": {"rotation": {"from": 0, "to": 90, "easing": "ease_in_out"}}}
    data = endpoint_metadata(raw, resolved, {"width": 100, "height": 100}, 0.01)[
        "rotation"
    ]
    assert not data["from"]["supported"] and "Multiple" in data["from"]["reason"]
    assert not data["to"]["supported"] and "5%" in data["to"]["reason"]
    data = endpoint_metadata(raw, resolved, {"width": 100, "height": 100}, 0.5)[
        "rotation"
    ]
    assert data["to"]["weight"] == pytest.approx(0.5)
    assert data["to"]["supported"]


@pytest.mark.parametrize("loop,index", [(False, 3), (True, 3)])
def test_nested_sampled_anchor_matches_endpoint_clock(tmp_path, loop, index):
    from custom_components.image_compositor.pose_editor import render_pose
    from custom_components.image_compositor.scene import validate_scene

    scene = validate_scene(
        {
            "version": 1,
            "canvas": {"width": 100, "height": 60},
            "animation": {"duration": 1, "fps": 4, "loop": loop},
            "layers": [
                {
                    "id": "parent",
                    "group": {
                        "width": 40,
                        "height": 20,
                        "layers": [
                            {
                                "id": "child",
                                "shape": "rectangle",
                                "shape_style": {"width": 4, "height": 4},
                                "animate": {"left": {"from": "10%", "to": "50%"}},
                            }
                        ],
                    },
                }
            ],
        }
    )
    (tmp_path / "scene.yaml").write_text("version: 1")
    result = render_pose(tmp_path, "scene.yaml", scene, index)
    progress = index / (4 if loop else 3)
    assert result["geometry"]["child"]["anchor_left"] == pytest.approx(
        4 + 16 * progress
    )
    child = scene["layers"][0]["group"]["layers"][0]
    data = endpoint_metadata(child, child, {"width": 40, "height": 20}, progress)
    assert data["left"]["to"]["value"] == 20
    # Half influence arises at progress .5; loop and once still use their own clocks.
    assert data["left"]["to"]["weight"] == progress


@pytest.mark.parametrize("prop", ["left", "top", "width", "rotation"])
@pytest.mark.parametrize("endpoint", ["from", "to"])
@pytest.mark.parametrize(
    "easing,ping", [("linear", False), ("ease_in_out", False), ("ease_in_out", True)]
)
def test_inverse_endpoint_delta_matches_renderer(prop, endpoint, easing, ping):
    from copy import deepcopy

    from custom_components.image_compositor.animation import sample_layer

    space = {"width": 200, "height": 100}
    layer = {
        "layout": {},
        "animate": {
            prop: {
                "from": 10 if prop == "rotation" else "10%",
                "to": 70 if prop == "rotation" else "70%",
                "easing": easing,
                "ping_pong": ping,
            }
        },
    }
    data = endpoint_metadata(layer, layer, space, 0.25)[prop][endpoint]
    assert data["supported"]
    before = sample_layer(layer, 0.25, space)
    changed = deepcopy(layer)
    updated = data["value"] + 3 / data["weight"]
    changed["animate"][prop][endpoint] = (
        f"{updated / data['size'] * 100}%" if data["percent"] else updated
    )
    after = sample_layer(changed, 0.25, space)
    a = after if prop == "rotation" else after["layout"]
    b = before if prop == "rotation" else before["layout"]
    assert a[prop] - b[prop] == pytest.approx(3)
    other = "to" if endpoint == "from" else "from"
    assert changed["animate"][prop][other] == layer["animate"][prop][other]


@pytest.mark.parametrize("prop", ["left", "top", "width", "rotation"])
def test_template_metadata_supported_and_budgeted(prop):
    raw = {"animate": {prop: {"from": "{{ 10 }}", "to": "{{ 20 }}"}}}
    resolved = {"animate": {prop: {"from": 10, "to": 20}}}
    budget = [256 * 1024]
    data = endpoint_metadata(raw, resolved, {"width": 100, "height": 100}, 0.5, budget)[
        prop
    ]
    assert all(c["supported"] and c["template"]["supported"] for c in data.values())
    assert budget[0] < 256 * 1024
    data = endpoint_metadata(raw, resolved, {"width": 100, "height": 100}, 0.5, [0])[
        prop
    ]
    assert all(not c["supported"] and "budget" in c["reason"] for c in data.values())
