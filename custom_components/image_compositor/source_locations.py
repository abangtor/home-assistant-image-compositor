"""Bounded, read-only syntactic locations; never guess template provenance."""

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

STRING = "tag:yaml.org,2002:str"
MAX_LOCATIONS = 4096


def source_locations(root, documents):
    result = {"ids": {}, "templates": {}, "warnings": []}
    count = 0
    visited = 0
    for path, raw in documents.items():
        filename = str(path.relative_to(root))
        try:
            document = yaml.compose(raw, Loader=yaml.SafeLoader)
        except (yaml.YAMLError, RecursionError):
            result["warnings"].append(
                f"Locations unavailable in {filename}; repair YAML first."
            )
            continue
        pending, seen = [(document, 0)], set()
        while pending:
            node, depth = pending.pop()
            if node is None or id(node) in seen:
                continue
            seen.add(id(node))
            visited += 1
            if depth > 64 or visited > 100000 or count >= MAX_LOCATIONS:
                result["warnings"].append("Source location depth/item limit reached.")
                return result
            if isinstance(node, MappingNode):
                fields = {
                    k.value: (k, v)
                    for k, v in node.value
                    if isinstance(k, ScalarNode) and k.tag == STRING
                }
                identifier = fields.get("id")
                if (
                    identifier
                    and isinstance(identifier[1], ScalarNode)
                    and identifier[1].tag == STRING
                    and 1 <= len(identifier[1].value) <= 128
                ):
                    key, value = identifier
                    target = fields.get("template", (None, None))[1]
                    template = (
                        target.value
                        if isinstance(target, ScalarNode) and target.tag == STRING
                        else None
                    )
                    location = {
                        "filename": filename,
                        "line": key.start_mark.line + 1,
                        "column": key.start_mark.column + 1,
                        "kind": "instance" if template else "id",
                        "template": template,
                    }
                    result["ids"].setdefault(value.value, []).append(location)
                    count += 1
                for key, value in node.value:
                    if count >= MAX_LOCATIONS:
                        result["warnings"].append("Source location item limit reached.")
                        return result
                    if (
                        isinstance(key, ScalarNode)
                        and key.tag == STRING
                        and 1 <= len(key.value) <= 128
                        and isinstance(value, MappingNode)
                    ):
                        child_keys = {
                            k.value
                            for k, _ in value.value
                            if isinstance(k, ScalarNode) and k.tag == STRING
                        }
                        if "layer" in child_keys and child_keys <= {
                            "layer",
                            "parameters",
                        }:
                            result["templates"].setdefault(key.value, []).append(
                                {
                                    "filename": filename,
                                    "line": key.start_mark.line + 1,
                                    "column": key.start_mark.column + 1,
                                    "kind": "template",
                                    "name": key.value,
                                }
                            )
                            count += 1
                    pending.append((value, depth + 1))
            elif isinstance(node, SequenceNode):
                pending.extend((value, depth + 1) for value in reversed(node.value))
    return result
