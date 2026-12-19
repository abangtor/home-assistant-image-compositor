"""Logical SVG hit colors, used only after strict SVG validation."""

NS = "{http://www.w3.org/2000/svg}"
TARGETS = {"g", "path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}


def paint_pick(document, palette):
    def zero(value):
        try:
            return float(value.strip().removesuffix("%")) == 0
        except ValueError:
            return False

    def paint(
        node,
        owner=None,
        fill="black",
        stroke="none",
        blocked=False,
        fill_alpha="1",
        stroke_alpha="1",
    ):
        tag = node.tag.removeprefix(NS)
        blocked = blocked or tag in {
            "defs",
            "clipPath",
            "linearGradient",
            "radialGradient",
        }
        if blocked:
            return
        identifier = node.get("id")
        owner = identifier if identifier in palette else owner
        fill = fill if node.get("fill", "inherit") == "inherit" else node.get("fill")
        stroke = (
            stroke if node.get("stroke", "inherit") == "inherit" else node.get("stroke")
        )
        fill_alpha = node.get("fill-opacity", fill_alpha)
        stroke_alpha = node.get("stroke-opacity", stroke_alpha)
        if zero(node.get("opacity", "1")):
            node.set("display", "none")
        node.set("opacity", "1")
        if tag in TARGETS - {"g"}:
            color = "#" + "".join(f"{v:02x}" for v in palette.get(owner, [0, 0, 0]))
            node.set(
                "fill",
                "none" if fill == "none" or zero(fill_alpha) else color,
            )
            node.set(
                "stroke",
                "none" if stroke == "none" or zero(stroke_alpha) else color,
            )
            node.set("fill-opacity", "1")
            node.set("stroke-opacity", "1")
        for child in node:
            paint(
                child,
                owner,
                fill,
                stroke,
                fill_alpha=fill_alpha,
                stroke_alpha=stroke_alpha,
            )

    paint(document)
