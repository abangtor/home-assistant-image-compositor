"""Private bounded raster measurements for canvas editing, never entity state."""

from math import atan2, cos, degrees, hypot, radians, sin

from .resolution import coordinate


def measure_canvas(layers, plan, scene_size, working_size):
    """Map contained native descendants through stable affine ancestor chains.

    Keep convex raster clipping polygons and reject nearly parallel mapping axes.
    """
    native = scene_size == working_size
    result = {}

    def walk(nodes, origin, matrix, clips, space, nested=False):
        a, b, c, d = matrix
        sx, sy = hypot(a, c), hypot(b, d)
        if not sx or not sy or (a * d - b * c) / (sx * sy) <= 1e-4:
            return
        sheared = abs(a * b + c * d) > 1e-10 * sx * sy

        def inside(points, polygon):
            for first, last in zip(polygon, polygon[1:] + polygon[:1]):
                dx, dy = last[0] - first[0], last[1] - first[1]
                if any(
                    dx * (p[1] - first[1]) - dy * (p[0] - first[0])
                    < -1e-7 * hypot(dx, dy)
                    for p in points
                ):
                    return False
            return True

        def point(x, y):
            return origin[0] + a * x + b * y, origin[1] + c * x + d * y

        for node in nodes:
            w, h, angle, x, y, *_ = plan[node["id"]][0]
            left, top = point(x, y)
            corners = [
                point(x + dx, y + dy) for dx, dy in ((0, 0), (w, 0), (w, h), (0, h))
            ]
            contained = all(inside(corners, clip) for clip in clips)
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
                parent_angle = degrees(atan2(c, a)) % 360
                quarter = round(parent_angle / 90) * 90
                if abs(parent_angle - quarter) < 1e-9:
                    parent_angle = quarter % 360
                if parent_angle:
                    geometry["parent_rotation"] = parent_angle
                if sheared:
                    geometry["parent_basis"] = [a / sx, c / sx, b / sy, d / sy]
            result[node["id"]] = geometry
            if "group" in node and native and contained:
                group = node["group"]
                cosine, sine = (
                    ((1, 0), (0, 1), (-1, 0), (0, -1))[int(angle / 90) % 4]
                    if angle % 90 == 0
                    else (cos(radians(angle)), sin(radians(angle)))
                )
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
                    [*clips, corners],
                    (group["width"], group["height"]),
                    True,
                )

    walk(
        layers,
        (0, 0),
        (scene_size[0] / working_size[0], 0, 0, scene_size[1] / working_size[1]),
        [[(0, 0), (scene_size[0], 0), scene_size, (0, scene_size[1])]],
        scene_size,
    )
    return result
