"""Opt-in projection of resolved scene coordinates into a smaller working grid."""

from copy import deepcopy
from dataclasses import dataclass, field

from .animation import value_slots
from .numeric import number


def coordinate(value, dimension):
    return (
        number(value[:-1]) * dimension / 100
        if isinstance(value, str) and value.endswith("%")
        else number(value)
    )


@dataclass(slots=True)
class Projection:
    native: tuple[int, int]
    working: tuple[int, int]
    reason: str
    source_auto: dict[str, float] = field(default_factory=dict)

    @property
    def metrics(self):
        return {
            "scene_width": self.native[0],
            "scene_height": self.native[1],
            "render_width": self.working[0],
            "render_height": self.working[1],
            "render_scale_x": self.working[0] / self.native[0],
            "render_scale_y": self.working[1] / self.native[1],
            "render_resolution_optimized": self.working != self.native,
            "render_resolution_reason": self.reason,
        }


def project_scene(scene, sizes, enabled):
    """Project only a private worker copy; output sizes have already been resolved."""
    native = (scene["canvas"]["width"], scene["canvas"]["height"])
    scale = max(max(w / native[0], h / native[1]) for w, h in sizes.values())
    reason = (
        "disabled"
        if not enabled
        else "upscale_required"
        if scale > 1
        else "native_output_required"
    )
    result = Projection(native, native, reason)
    if not enabled or scale >= 1:
        return scene, result
    working = (
        max(1, max(w for w, _ in sizes.values()), round(native[0] * scale)),
        max(1, max(h for _, h in sizes.values()), round(native[1] * scale)),
    )
    result.working = working
    result.reason = "output_resolution" if working != native else "rounding_to_native"
    if working == native:
        return scene, result
    projected = deepcopy(scene)
    projected["canvas"].update(width=working[0], height=working[1])

    def linear(value, factor, low, high):
        return number(value, low, high) * factor

    def layers(nodes, old_parent, new_parent):
        sx, sy = new_parent[0] / old_parent[0], new_parent[1] / old_parent[1]
        uniform = min(sx, sy)
        for layer in nodes:
            layout = layer["layout"]
            layout["left"] = coordinate(layout["left"], old_parent[0]) * sx
            layout["top"] = coordinate(layout["top"], old_parent[1]) * sy
            if layout["width"] != "auto":
                width = coordinate(layout["width"], old_parent[0])
                if not 1 <= round(width) <= 4096:
                    raise ValueError(
                        "Scene-space layer width must round to 1–4096 pixels"
                    )
                layout["width"] = max(1, width * sx)
            elif any(k in layer for k in ("source", "frames", "animated_source")):
                result.source_auto[layer["id"]] = sx
            for prop, track in layer.get("animate", {}).items():
                if prop not in ("left", "top", "width"):
                    continue
                axis, factor = (
                    (old_parent[1], sy) if prop == "top" else (old_parent[0], sx)
                )
                for holder, key in value_slots(track):
                    value = coordinate(holder[key], axis)
                    if prop == "width" and not (
                        0 < value <= 4096 and round(value) >= 1
                    ):
                        raise ValueError(
                            "Scene-space animated width must round to 1–4096 pixels"
                        )
                    holder[key] = (
                        max(1, value * factor) if prop == "width" else value * factor
                    )
            if "icon" in layer:
                style = layer["icon_style"]
                size = round(number(style["size"], 1, 512))
                padding = round(number(style["padding"], 0, 256))
                side = size + 2 * padding
                border = number(style["border_width"], 0, side / 2)
                style["size"] = max(1, size * uniform)
                style["padding"] = padding * uniform
                style["border_width"] = min(
                    border * uniform,
                    (round(style["size"]) + 2 * round(style["padding"])) / 2,
                )
                style["border_radius"] = linear(style["border_radius"], uniform, 0, 512)
            elif "text" in layer:
                style = layer["text_style"]
                style["size"] = max(1, linear(style["size"], uniform, 1, 512))
                for key, high in (
                    ("padding", 256),
                    ("spacing", 256),
                    ("stroke_width", 32),
                ):
                    style[key] = linear(style[key], uniform, 0, high)
            elif "shape" in layer:
                style = layer["shape_style"]
                w, h = (
                    round(number(style["width"], 0, 4096)),
                    round(number(style["height"], 0, 4096)),
                )
                if layer["shape"] == "circle" and w != h:
                    raise ValueError("Circle width and height must match")
                nw, nh = (
                    (round(w * uniform),) * 2
                    if layer["shape"] == "circle"
                    else (round(w * sx), round(h * sy))
                )
                style["width"], style["height"] = nw, nh
                if w and h:
                    style["stroke_width"] = min(
                        linear(style["stroke_width"], uniform, 0, min(w, h)), nw, nh
                    )
                if layer["shape"] == "rounded_rectangle":
                    style["radius"] = linear(style["radius"], uniform, 0, 4096)
                if "points" in style:
                    points = style["points"]
                    if not 2 <= len(points) <= 1024 or any(len(p) != 2 for p in points):
                        raise ValueError("Shape points need 2–1024 [x, y] pairs")
                    style["points"] = [
                        [
                            number(p[0], 0, w) * nw / max(1, w),
                            number(p[1], 0, h) * nh / max(1, h),
                        ]
                        for p in points
                    ]
            elif "group" in layer:
                group = layer["group"]
                old_size = (group["width"], group["height"])
                new_size = (
                    max(1, round(old_size[0] * sx)),
                    max(1, round(old_size[1] * sy)),
                )
                group["width"], group["height"] = new_size
                layers(group["layers"], old_size, new_size)

    layers(projected["layers"], native, working)
    return projected, result
