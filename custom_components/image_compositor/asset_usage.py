"""Bounded read-only asset references; syntactic mentions are not proof of use."""

from pathlib import Path

import yaml
from homeassistant.helpers.template import is_template_string
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

from .asset_browser import safe_parts
from .asset_upload import upload_name
from .scene import scene_path, walk_layers
from .source_editor import read_sources

LIMIT = 128


def local_path(root, directory, value):
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 512
        or any(c in value for c in ("?", "#", ":", "\\", "\x00"))
        or is_template_string(value)
    ):
        return None
    try:
        allowed = root
        if value.startswith("/local/"):
            allowed = (root / "www").resolve()
            path = allowed / value.removeprefix("/local/")
        elif Path(value).is_absolute():
            return None
        else:
            path = directory / value
        path = path.resolve()
        return path if path.is_relative_to(allowed) else None
    except (OSError, RuntimeError, ValueError):
        return None


def paths(layer):
    for key in ("source", "animated_source"):
        if key in layer:
            yield key, layer[key]
    for index, value in enumerate(layer.get("frames", [])):
        yield f"frames[{index}]", value
    if "font" in layer.get("text_style", {}):
        yield "text_style.font", layer["text_style"]["font"]


def usage_report(root, name, folder, filename, definitions, snapshot, current=False):
    root = Path(root).resolve(strict=True)
    directory = scene_path(root, name).parent
    upload_name(filename)
    target = (directory / "assets" / Path(*safe_parts(folder)) / filename).resolve()
    report = {
        "layers": [],
        "locations": [],
        "dynamic_fields": 0,
        "warnings": [],
        "truncated": False,
        "snapshot_current": current,
        "scope": "Loaded definitions, published snapshot and readable YAML graph only.",
    }
    if not target.is_relative_to(root):
        raise ValueError("Asset outside config directory")
    seen = set()

    def add(category, row):
        if len(report["layers"]) + len(report["locations"]) >= LIMIT:
            report["truncated"] = True
            return
        report[category].append(row)

    for label, layers in (
        ("definition", (definitions or {}).get("layers", [])),
        ("resolved", (snapshot or {}).get("layers", [])),
    ):
        for node, _ in walk_layers(layers):
            for field, value in paths(node):
                if isinstance(value, str) and is_template_string(value):
                    if label == "definition":
                        report["dynamic_fields"] += 1
                    continue
                if local_path(root, directory, value) != target:
                    continue
                key = (node["id"], field)
                if key in seen:
                    continue
                seen.add(key)
                add("layers", {"id": node["id"], "field": field, "kind": label})
    try:
        graph = read_sources(root, name, locations=False)
        report["source_revision"] = graph["source_revision"]
        if graph["error"]:
            report["warnings"].append(
                "YAML graph is incomplete or invalid; results may be partial."
            )
        visited = 0
        for filename, text in graph["files"].items():
            try:
                document = yaml.compose(text, Loader=yaml.SafeLoader)
            except (yaml.YAMLError, RecursionError):
                report["warnings"].append(f"Cannot locate scalars in {filename}.")
                continue
            pending, nodes_seen = [(document, 0)], set()
            while pending:
                node, depth = pending.pop()
                if node is None or id(node) in nodes_seen:
                    continue
                nodes_seen.add(id(node))
                visited += 1
                if depth > 64 or visited > 100000:
                    report["truncated"] = True
                    report["warnings"].append("YAML scan depth/node budget reached.")
                    return report
                if isinstance(node, ScalarNode):
                    if (
                        node.tag == "tag:yaml.org,2002:str"
                        and local_path(root, directory, node.value) == target
                    ):
                        add(
                            "locations",
                            {
                                "filename": filename,
                                "line": node.start_mark.line + 1,
                                "column": node.start_mark.column + 1,
                                "kind": "scalar",
                            },
                        )
                elif isinstance(node, MappingNode):
                    for key, value in reversed(node.value):
                        pending.extend(((value, depth + 1), (key, depth + 1)))
                elif isinstance(node, SequenceNode):
                    pending.extend((value, depth + 1) for value in reversed(node.value))
    except (ValueError, OSError, RecursionError):
        report["warnings"].append(
            "Source locations unavailable; use the YAML editor to inspect the graph."
        )
    return report
