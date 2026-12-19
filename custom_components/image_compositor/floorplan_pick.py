"""Isolated scene-space SVG hit maps use the exact compositor transform pipeline."""

from base64 import b64encode
from copy import deepcopy
from math import ceil
from pathlib import Path

from .renderer import SceneRenderer
from .scene import asset_path, scene_path, walk_layers
from .svg_inspector import inspect_svg


def assets(root, directory, snapshot):
    result = {}
    for layer, _ in walk_layers(snapshot["layers"]):
        paths = layer.get("frames", [layer.get("source", layer.get("animated_source"))])
        paths = [*paths, layer.get("text_style", {}).get("font")]
        for source in paths:
            if source is None:
                continue
            path = asset_path(root, directory, source)
            s = path.stat()
            result[str(path)] = (
                s.st_dev,
                s.st_ino,
                s.st_size,
                s.st_mtime_ns,
                s.st_ctime_ns,
            )
            if len(result) > 512:
                raise ValueError("Asset signature exceeds512 files")
    return result


def floorplan_pick(root, name, snapshot, identifier, frame=0):
    root = Path(root)
    directory = scene_path(root, name).parent
    layer = next(
        (n for n, _ in walk_layers(snapshot["layers"]) if n["id"] == identifier), None
    )
    if not layer or not isinstance(layer.get("source"), str):
        raise ValueError("Select a source SVG layer")
    animation = snapshot.get("animation")
    count = ceil(animation["duration"] * animation["fps"]) if animation else 1
    if type(frame) is not int or not 0 <= frame < count:
        raise ValueError("Pick frame outside timeline")
    before = assets(root, directory, snapshot)
    report = inspect_svg(root, name, layer["source"])
    palette = {row["id"]: row["color"] for row in report["ids"] if row["selectable"]}
    width, height = snapshot["canvas"]["width"], snapshot["canvas"]["height"]
    scale = min(1, 1024 / max(width, height))
    size = (max(1, round(width * scale)), max(1, round(height * scale)))
    kwargs = dict(
        output_format="png",
        output_sizes={"image": size},
        cache_max_bytes=0,
        reuse_cache_max_bytes=0,
        dirty_rendering=False,
        prefix_reuse=False,
        still_preview=True,
        preview_frame=frame if animation else None,
    )
    normal = SceneRenderer(root, directory, **kwargs).render(deepcopy(snapshot))
    mask = deepcopy(snapshot)
    mask["canvas"]["background"] = "#00000000"
    picked = SceneRenderer(
        root, directory, svg_pick={"layer": identifier, "palette": palette}, **kwargs
    ).render(mask)
    if before != assets(root, directory, snapshot):
        raise ValueError("Assets changed while creating floorplan pick map")
    if len(normal.content) + len(picked.content) > 6 * 1024 * 1024:
        raise ValueError("Pick preview exceeds6 MiB")
    return {
        **report,
        "png": b64encode(normal.content).decode(),
        "pick_png": b64encode(picked.content).decode(),
        "width": size[0],
        "height": size[1],
        "source_space": False,
        "pose_frame": frame,
        "layer_id": identifier,
    }
