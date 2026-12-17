"""Private bounded raster measurements for canvas editing, never entity state."""

from .resolution import coordinate


def measure_canvas(layers, plan, scene_size, working_size):
    """Map native unrotated/unclipped group descendants into scene coordinates.

    Plans exist even for cached group rasters. Do not infer hierarchy from IDs or
    attempt inverse rotation/clipping or reduced-grid parent coordinates.
    """
    native = scene_size == working_size
    result = {}

    def walk(nodes, origin, scale, clip, space, nested=False):
        for node in nodes:
            w, h, angle, x, y, *_ = plan[node["id"]][0]
            left, top = origin[0] + x * scale[0], origin[1] + y * scale[1]
            width, height = w * scale[0], h * scale[1]
            contained = (
                left >= clip[0] - 1e-9
                and top >= clip[1] - 1e-9
                and left + width <= clip[2] + 1e-9
                and top + height <= clip[3] + 1e-9
            )
            if nested and not contained:
                continue
            geometry = {
                "left": left,
                "top": top,
                "width": width,
                "height": height,
                "rotation": angle,
                "native": native,
            }
            if nested:
                geometry.update(
                    parent_left=origin[0],
                    parent_top=origin[1],
                    scale_x=scale[0],
                    scale_y=scale[1],
                    anchor_left=coordinate(node["layout"]["left"], space[0]),
                    anchor_top=coordinate(node["layout"]["top"], space[1]),
                )
            result[node["id"]] = geometry
            if "group" in node and native and not angle and contained:
                group = node["group"]
                walk(
                    group["layers"],
                    (left, top),
                    (width / group["width"], height / group["height"]),
                    (left, top, left + width, top + height),
                    (group["width"], group["height"]),
                    True,
                )

    walk(
        layers,
        (0, 0),
        (scene_size[0] / working_size[0], scene_size[1] / working_size[1]),
        (0, 0, *scene_size),
        scene_size,
    )
    return result
