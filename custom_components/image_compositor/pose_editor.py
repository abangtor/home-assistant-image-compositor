"""Isolated selected-frame rendering and bounded frozen-pose metadata."""

from base64 import b64encode
from pathlib import Path

from homeassistant.helpers.template import is_template_string

from .animation import durations, is_dynamic
from .render_cache import fingerprint
from .renderer import SceneRenderer, sampled_geometry_layers
from .resolution import coordinate
from .scene import scene_path, walk_layers
from .track_editor import endpoint_metadata


def timeline(snapshot):
    settings = snapshot.get("animation")
    if not settings or not any(is_dynamic(n) for n in snapshot["layers"]):
        return {"count": 1, "duration": 0, "fps": 1, "loop": False}
    return {"count": len(durations(settings)), **settings}


def render_pose(root, name, snapshot, index):
    """One native sampled canvas, bounded output PNG; no live renderer/cache use."""
    settings = timeline(snapshot)
    if type(index) is not int or not 0 <= index < settings["count"]:
        raise ValueError("Pose frame outside scene timeline")
    width, height = snapshot["canvas"]["width"], snapshot["canvas"]["height"]
    scale = min(1, 1024 / max(width, height))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    renderer = SceneRenderer(
        Path(root),
        scene_path(root, name).parent,
        output_format="png",
        output_sizes={"image": size},
        cache_max_bytes=8 * 1024 * 1024,
        reuse_cache_max_bytes=0,
        still_preview=True,
        preview_frame=index,
    )
    frame = renderer.render(snapshot)
    progress = index / (
        settings["count"] if settings["loop"] else max(1, settings["count"] - 1)
    )
    sampled = sampled_geometry_layers(snapshot["layers"], progress, (width, height))
    geometry = dict(frame.layer_geometry)
    for node, space in walk_layers(sampled, {"width": width, "height": height}):
        if node["id"] in geometry:
            geometry[node["id"]] = {
                **geometry[node["id"]],
                "anchor_left": coordinate(node["layout"]["left"], space["width"]),
                "anchor_top": coordinate(node["layout"]["top"], space["height"]),
            }
    if len(frame.content) > 6 * 1024 * 1024:
        raise ValueError("Pose preview exceeds 6 MiB")
    return {
        "png": b64encode(frame.content).decode("ascii"),
        "width": size[0],
        "height": size[1],
        "geometry": geometry,
        "sampled_layers": sampled,
        "signature": fingerprint((index, frame.content, geometry)).hex(),
    }


def controls(layer, nested):
    """Never edit a base property that an animation track overrides."""
    tracks = layer.get("animate", {})
    result = []
    own_position_template = any(
        is_template_string(str(layer["layout"][key])) for key in ("left", "top")
    )
    if (nested or own_position_template) and not any(
        k in tracks for k in ("left", "top")
    ):
        result.append("move")
    if "width" not in tracks:
        result.append("resize")
    if "rotation" not in tracks:
        result.append("rotate")
    return result


def pose_model(model, definitions, result, index, token, template_metadata=None):
    """Attach frozen geometry without treating expanded-ID text as ancestry."""
    source = {n["id"]: n for n, _ in walk_layers(definitions)}
    sampled = {
        n["id"]: (n, space)
        for n, space in walk_layers(result["sampled_layers"], model["canvas"])
    }
    budget = [256 * 1024]

    def visit(nodes, nested=False):
        for node in nodes:
            raw = source[node["id"]]
            geometry = result["geometry"].get(node["id"])
            if geometry and node.get("properties_editable") and node["id"] in sampled:
                resolved, space = sampled[node["id"]]
                count = model["timeline"]["count"]
                progress = index / (
                    count if model["timeline"]["loop"] else max(1, count - 1)
                )
                node["track_endpoints"] = endpoint_metadata(
                    raw, resolved, space, progress, budget
                )
            if template_metadata and node["id"] in sampled:
                resolved, space = sampled[node["id"]]
                node.update(template_metadata(raw, resolved, space, budget))
            allowed = (
                controls(raw, nested)
                if geometry and node.get("properties_editable")
                else []
            )
            if template_metadata is None:
                # Standalone/older integrations must never bake a template into
                # a sampled constant. The full editor supplies its wrapper helper.
                if any(
                    is_template_string(str(raw["layout"][key]))
                    for key in ("left", "top")
                ):
                    allowed = [kind for kind in allowed if kind != "move"]
                if is_template_string(str(raw["layout"]["width"])):
                    allowed = [kind for kind in allowed if kind != "resize"]
                if is_template_string(str(raw["rotation"])):
                    allowed = [kind for kind in allowed if kind != "rotate"]
            node.update(
                geometry=geometry,
                editable=False,
                transform_editable=False,
                snapshot_transform_editable=bool(allowed),
                pose_controls=allowed,
                pose_frame=index,
                canvas_reason=(
                    f"Frozen frame {index + 1}; "
                    "choose untracked geometry or an explicit track endpoint."
                ),
                pose_control_reason=(
                    "Tracked base properties remain read-only; "
                    "choose a graphical track endpoint or use the inspector."
                ),
            )
            visit(node.get("children", []), True)

    visit(model["object_tree"])
    roots = {n["id"]: n for n in model["object_tree"]}
    for node in model["layers"]:
        node.update(roots[node["id"]])
        geometry = node.get("geometry")
        if geometry:
            node["visible"] = True
            node["left"] = geometry["anchor_left"] * 100 / model["canvas"]["width"]
            node["top"] = geometry["anchor_top"] * 100 / model["canvas"]["height"]
        else:
            node["visible"] = False
    model.update(geometry_revision=token, pose_frame=index, ready=True, stale=False)
    return model
