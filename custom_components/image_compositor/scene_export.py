"""Bounded, read-only export of effective raw scene definitions."""

import math
import re
from datetime import date, datetime
from io import StringIO
from pathlib import Path

import yaml

from .layout_editor import apply_positions, apply_properties, editable
from .render_cache import fingerprint
from .scene import load_scene, validate_scene, walk_layers
from .source_editor import SourceReader, source_digest
from .structure_editor import apply_structure
from .yaml_loader import MAX_DOCUMENT_BYTES

HEADER = (
    "# Image Compositor effective scene: saved changes only.\n"
    "# Includes and component instances are expanded; Jinja remains unevaluated.\n"
    "# Assets and helper output settings are not bundled.\n"
    "# Save next to the original main scene to retain relative asset paths.\n"
    "# Use a NEW helper without old editor overrides; do not apply them twice.\n"
)


class ExportDumper(yaml.SafeDumper):
    """Flatten shared values; refuse cycles before serializing."""

    def ignore_aliases(self, data):
        return True


class ExportStream(StringIO):
    """Stop serialization before exceeding the normal single-document budget."""

    def __init__(self):
        super().__init__()
        self.byte_count = 0

    def write(self, text):
        self.byte_count += len(text.encode("utf-8"))
        if self.byte_count > MAX_DOCUMENT_BYTES:
            raise ValueError("Export exceeds the 1 MiB YAML document limit")
        return super().write(text)


def check_export_values(scene):
    """Bound traversal before deep copies as well as before serialization."""
    active, count = set(), 0

    def check(value, depth=0):
        nonlocal count
        count += 1
        if count > 100000 or depth > 64:
            raise ValueError("Export exceeds nesting/item budget (64/100000)")
        if type(value) in (dict, list, set):
            if id(value) in active:
                raise ValueError("Cannot export circular YAML values")
            active.add(id(value))
            if isinstance(value, dict):
                for key, child in value.items():
                    check(key, depth + 1)
                    check(child, depth + 1)
            else:
                for child in value:
                    check(child, depth + 1)
            active.remove(id(value))
        elif type(value) not in (
            str,
            int,
            float,
            bool,
            bytes,
            date,
            datetime,
            type(None),
        ):
            raise ValueError("Export contains unsupported non-YAML values")
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError("Cannot export non-finite values")

    check(scene)


def export_yaml(scene):
    """Preserve safe YAML scalar types and expressions without HA objects/tags."""
    check_export_values(scene)
    stream = ExportStream()
    stream.write(HEADER)
    yaml.dump(scene, stream, Dumper=ExportDumper, sort_keys=False, allow_unicode=True)
    text = stream.getvalue()
    # Verify the downloadable document independently, not just the in-memory scene.
    if validate_scene(yaml.safe_load(text)) != scene:
        raise ValueError("Export changed scene values during YAML round trip")
    return text, stream.byte_count


def prepare_export(root, name, journal, properties, positions):
    """Read current safe source graph and apply saved changes in renderer order."""
    reader = SourceReader(root)
    base = load_scene(root, name, reader)
    check_export_values(base)
    source_revision = fingerprint(base).hex()
    scene = apply_properties(apply_structure(base, journal), properties)
    roots = {n["id"] for n in scene["layers"] if editable(n)}
    ids = {n["id"] for n, _ in walk_layers(scene["layers"])}
    apply_positions(positions, scene["layers"], scene["layers"], scene["canvas"])
    scene = validate_scene(scene)
    text, size = export_yaml(scene)
    stem = re.sub(r"[^a-zA-Z0-9_-]", "_", Path(name).stem)[:64] or "scene"
    return scene, {
        "filename": f"{stem}-effective.yaml",
        "directory": Path(name).parent.as_posix(),
        "text": text,
        "bytes": size,
        "source_revision": source_revision,
        "source_digest": source_digest(reader.root, reader.documents),
        "counts": {
            "structural_operations": len(journal),
            "properties_applied": len(ids & properties.keys()),
            "properties_ignored": len(properties.keys() - ids),
            "positions_applied": len(roots & positions.keys()),
            "positions_ignored": len(positions.keys() - roots),
        },
    }
