"""Private bounded raster measurements for canvas editing, never entity state."""

from math import hypot

from .resolution import coordinate


def measure_canvas(layers, plan, scene_size, working_size):
    """Map native, unclipped descendants through static quarter-turn groups.

    Quarter turns keep parent clipping axis-aligned and mapping columns orthogonal,
    including independently rounded raster scales. Arbitrary rotations stay guarded.
    """
    native = scene_size == working_size
    result = {}

    def walk(nodes, origin, matrix, clip, space, nested=False):
        a, b, c, d = matrix
        sx, sy = hypot(a, c), hypot(b, d)

        def point(x, y):
            return origin[0] + a * x + b * y, origin[1] + c * x + d * y

        for node in nodes:
            w, h, angle, x, y, *_ = plan[node["id"]][0]
            left, top = point(x, y)
            corners = [
                point(x + dx, y + dy) for dx, dy in ((0, 0), (w, 0), (0, h), (w, h))
            ]
            bounds = (
                min(p[0] for p in corners),
                min(p[1] for p in corners),
                max(p[0] for p in corners),
                max(p[1] for p in corners),
            )
            contained = (
                bounds[0] >= clip[0] - 1e-9
                and bounds[1] >= clip[1] - 1e-9
                and bounds[2] <= clip[2] + 1e-9
                and bounds[3] <= clip[3] + 1e-9
            )
            if nested and (x < 0 or y < 0 or x + w > space[0] or y + h > space[1]):
                contained = False
            if nested and not contained:
                continue
            geometry = {
                "left": left,
                "top": top,
                "width": w * sx,
                "height": h * sy,
                "rotation": angle,
                "native": native,
            }
            if nested:
                geometry.update(
                    parent_left=origin[0],
                    parent_top=origin[1],
                    scale_x=sx,
                    scale_y=sy,
                    anchor_left=coordinate(node["layout"]["left"], space[0]),
                    anchor_top=coordinate(node["layout"]["top"], space[1]),
                )
                if c or a < 0:
                    geometry["parent_rotation"] = 90 if c > 0 else 270 if c < 0 else 180
            result[node["id"]] = geometry
            if "group" in node and native and angle % 90 == 0 and contained:
                group = node["group"]
                cosine, sine = ((1, 0), (0, 1), (-1, 0), (0, -1))[int(angle / 90) % 4]
                gx, gy = w / group["width"], h / group["height"]
                offset = point(
                    x + w / 2 - cosine * w / 2 + sine * h / 2,
                    y + h / 2 - sine * w / 2 - cosine * h / 2,
                )
                walk(
                    group["layers"],
                    offset,
                    (
                        (a * cosine + b * sine) * gx,
                        (-a * sine + b * cosine) * gy,
                        (c * cosine + d * sine) * gx,
                        (-c * sine + d * cosine) * gy,
                    ),
                    bounds,
                    (group["width"], group["height"]),
                    True,
                )

    walk(
        layers,
        (0, 0),
        (scene_size[0] / working_size[0], 0, 0, scene_size[1] / working_size[1]),
        (0, 0, *scene_size),
        scene_size,
    )
    return result
