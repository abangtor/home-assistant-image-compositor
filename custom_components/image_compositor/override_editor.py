"""Admin inspection and surgical removal of saved editor overrides."""

import json
from copy import deepcopy

import voluptuous as vol

from .layout_editor import (
    LAYOUT,
    LAYOUTS,
    PROPERTIES,
    apply_properties,
    editable,
    overrides,
    property_overrides,
    property_values,
)
from .render_cache import fingerprint
from .scene import walk_layers

KINDS = {"position": LAYOUT, "properties": PROPERTIES}
MAX_DISPLAY_BYTES = 256 * 1024


def settings_revision(entry):
    return fingerprint((entry.data, entry.options)).hex()


def inspect_overrides(entry, coordinator):
    groups = []
    definitions = getattr(coordinator, "editor_definitions", {})
    patches = property_overrides(entry)
    try:
        effective = {
            node["id"]: node
            for node, _ in walk_layers(
                apply_properties(
                    {"layers": list(definitions.values())}, patches, validate=False
                )["layers"]
            )
        }
    except (ValueError, TypeError, KeyError, AttributeError):
        effective = {}
    objects = {node["id"]: node for node, _ in walk_layers(list(definitions.values()))}
    for kind, key in KINDS.items():
        stored = entry.options.get(key)
        present = key in entry.options
        bound = (
            isinstance(stored, dict)
            and stored.get("scene_file") == entry.data["scene_file"]
        )
        layers = stored.get("layers") if isinstance(stored, dict) else None
        accepted = overrides(entry) if kind == "position" else patches
        rows = []
        problem = None
        if present and not isinstance(layers, dict):
            problem = "Malformed storage; clear this override group to recover."
        if isinstance(layers, dict):
            for identifier, value in list(layers.items())[:256]:
                valid = isinstance(identifier, str) and 1 <= len(identifier) <= 128
                if valid:
                    try:
                        (
                            LAYOUTS({identifier: value})
                            if kind == "position"
                            else property_values(value)
                        )
                    except (ValueError, TypeError, vol.Invalid):
                        valid = False
                status = (
                    "invalid"
                    if not valid
                    else "inactive binding"
                    if not bound
                    else "ignored invalid group"
                    if identifier not in accepted
                    else ("unknown object" if kind == "properties" else "unknown root")
                    if identifier
                    not in (objects if kind == "properties" else definitions)
                    else "ignored dynamic position"
                    if kind == "position"
                    and not editable(
                        effective.get(
                            identifier, {"layout": {"left": "{{ invalid }}", "top": 0}}
                        )
                    )
                    else "applies when visible"
                )
                text = json.dumps(value, ensure_ascii=False, indent=2)
                if len(text.encode()) > 65536:
                    text = (
                        "Value exceeds 64 KiB; inspect HA backups for its full value."
                    )
                rows.append(
                    {
                        "id": identifier[:1024]
                        if isinstance(identifier, str)
                        else str(identifier)[:1024],
                        "value": text,
                        "status": status,
                        "removable": isinstance(identifier, str)
                        and 1 <= len(identifier) <= 1024,
                    }
                )
        groups.append(
            {
                "kind": kind,
                "present": present,
                "bound": bound,
                "binding": str(stored.get("scene_file"))[:1024]
                if isinstance(stored, dict)
                else None,
                "problem": problem,
                "raw": json.dumps(stored, ensure_ascii=False, indent=2)
                .encode()[:65536]
                .decode(errors="ignore")
                if problem
                else None,
                "rows": rows,
                "total": len(layers) if isinstance(layers, dict) else 0,
            }
        )
    # Bound displayed values even if someone manually corrupted .storage.
    remaining = MAX_DISPLAY_BYTES
    for group in groups:
        remaining -= len((group["raw"] or "").encode())
        for row in group["rows"]:
            cost = len(row["value"].encode())
            if cost > remaining:
                row["value_omitted"] = True
                row["value"] = b"Display budget exceeded; entry can still be removed."[
                    :remaining
                ].decode(errors="ignore")
            remaining -= len(row["value"].encode())
    return {"settings_revision": settings_revision(entry), "groups": groups}


def remove_overrides(entry, targets, clear_kinds):
    """No normalization: preserve unselected stored values and unrelated options."""
    if bool(targets) == bool(clear_kinds):
        raise ValueError("Choose entries OR whole override groups explicitly")
    options = deepcopy(dict(entry.options))
    if clear_kinds:
        if len(set(clear_kinds)) != len(clear_kinds):
            raise ValueError("Duplicate override group")
        for kind in clear_kinds:
            key = KINDS[kind]
            if key not in options:
                raise ValueError("Override group changed; reload overrides")
            options.pop(key)
    else:
        seen = set()
        for target in targets:
            kind, identifier = target["kind"], target["layer_id"]
            if (kind, identifier) in seen:
                raise ValueError("Duplicate override entry")
            seen.add((kind, identifier))
            group = options.get(KINDS[kind])
            layers = group.get("layers") if isinstance(group, dict) else None
            if not isinstance(layers, dict) or identifier not in layers:
                raise ValueError("Override entry changed; reload overrides")
            layers.pop(identifier)
    return options
