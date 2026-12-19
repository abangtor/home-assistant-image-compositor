"""Bounded read-only SVG discovery and source-space picking; never edit XML."""

import re
from base64 import b64encode
from collections import Counter
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree as ET

from .scene import asset_path, scene_path
from .svg import render_svg, svg_size
from .svg_elements import NS, TARGETS
from .svg_pick import paint_pick

ID = re.compile(r"^[A-Za-z_][\w.\-]{0,127}$")
MAX_IDS = 256


def inspect_svg(root, name, source):
    root = Path(root).resolve(strict=True)
    path = asset_path(root, scene_path(root, name).parent, source)
    if path.suffix.lower() != ".svg":
        raise ValueError("Select a source SVG layer")
    with path.open("rb") as stream:
        raw = stream.read(2 * 1024 * 1024 + 1)
    safe, _, _ = svg_size(raw, 1)
    document = ET.fromstring(safe)
    box = list(map(float, document.get("viewBox").replace(",", " ").split()))
    width = max(1, min(512, round(512 * box[2] / box[3])))
    safe, width, height = svg_size(raw, width)
    if height > 512:
        raise ValueError("SVG aspect ratio too tall for a bounded preview")
    document = ET.fromstring(safe)
    counts = Counter(n.get("id") for n in document.iter() if n.get("id"))
    entries, ignored, truncated = [], 0, False
    palette = {}

    def scan(node, blocked=False):
        nonlocal ignored, truncated
        tag = node.tag.removeprefix(NS)
        blocked = blocked or tag in {
            "defs",
            "clipPath",
            "linearGradient",
            "radialGradient",
        }
        identifier = node.get("id")
        if identifier:
            if not ID.fullmatch(identifier):
                ignored += 1
            elif len(entries) >= MAX_IDS:
                truncated = True
            else:
                reason = (
                    "Duplicate ID"
                    if counts[identifier] != 1
                    else "Not a drawable source element"
                    if blocked or tag not in TARGETS
                    else None
                )
                index = len(entries)
                color = [
                    32 + 28 * (index % 8),
                    32 + 28 * ((index // 8) % 8),
                    32 + 56 * (index // 64),
                ]
                entries.append(
                    {
                        "id": identifier,
                        "tag": tag,
                        "selectable": reason is None,
                        "reason": reason,
                        "color": color,
                        "path_data": node.get("d")
                        if tag == "path" and len(node.get("d", "").encode()) <= 4096
                        else None,
                    }
                )
                if reason is None:
                    palette[identifier] = color
        for child in node:
            scan(child, blocked)

    scan(document)

    def png(image):
        stream = BytesIO()
        image.save(stream, "PNG")
        if stream.tell() > 2 * 1024 * 1024:
            raise ValueError("SVG inspector image exceeds 2 MiB")
        return b64encode(stream.getvalue()).decode("ascii")

    preview = png(render_svg(safe, width, height))
    paint_pick(document, palette)
    mask, _, _ = svg_size(ET.tostring(document), width)
    return {
        "ids": entries,
        "truncated": truncated,
        "invalid_ids": ignored,
        "width": width,
        "height": height,
        "png": preview,
        "pick_png": png(render_svg(mask, width, height)),
        "source": source,
        "source_space": True,
    }
