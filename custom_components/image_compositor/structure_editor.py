"""Bounded scene-bound structural journal, replayed before property overrides."""

import json
from copy import deepcopy

import voluptuous as vol

from .scene import validate_layer, validate_scene, walk_layers

STRUCTURE = "editor_structure"
ID = vol.All(str, vol.Length(min=1, max=128))
OPERATIONS = vol.All(
    [
        vol.Schema(
            {
                vol.Required("action"): vol.In(["add", "delete", "move", "reparent"]),
                vol.Optional("id"): ID,
                vol.Optional("layer"): dict,
                vol.Optional("parent"): vol.Any(None, ID),
                vol.Optional("before"): vol.Any(None, ID),
                vol.Optional("coordinates"): vol.In(["local"]),
            }
        )
    ],
    vol.Length(max=256),
)


def operations(value):
    result = OPERATIONS(value)
    count, active = 0, set()

    def visit(item, depth=0):
        nonlocal count
        count += 1
        if count > 100000 or depth > 40:
            raise ValueError("Structural journal exceeds nesting/item budget")
        if isinstance(item, (dict, list)):
            if id(item) in active:
                raise ValueError("Circular structural journal")
            active.add(id(item))
            if isinstance(item, dict) and any(not isinstance(k, str) for k in item):
                raise ValueError("Structural keys must be strings")
            for child in item.values() if isinstance(item, dict) else item:
                visit(child, depth + 1)
            active.remove(id(item))
        elif item is not None and type(item) not in (str, int, float, bool):
            raise ValueError("Structural values must be JSON")

    visit(result)
    if len(json.dumps(result, allow_nan=False).encode()) > 256 * 1024:
        raise ValueError("Structural journal exceeds 256 KiB")
    for op in result:
        allowed = (
            {"action", "layer", "parent", "before"}
            if op["action"] == "add"
            else {"action", "id", "parent", "before", "coordinates"}
            if op["action"] == "reparent"
            else {"action", "id", "before"}
            if op["action"] == "move"
            else {"action", "id"}
        )
        if set(op) - allowed or ("layer" if op["action"] == "add" else "id") not in op:
            raise ValueError("Incomplete or incompatible structural operation")
        if op["action"] == "reparent" and (
            "parent" not in op or op.get("coordinates") != "local"
        ):
            raise ValueError(
                "Reparent needs explicit parent and local coordinate semantics"
            )
    return result


def stored_operations(entry):
    stored = entry.options.get(STRUCTURE)
    if (
        stored is None
        or isinstance(stored, dict)
        and stored.get("scene_file") != entry.data["scene_file"]
    ):
        return []
    if not isinstance(stored, dict):
        raise ValueError("Malformed structural storage; reset structural edits")
    return operations(stored.get("operations", []))


def locate(nodes, identifier):
    for index, node in enumerate(nodes):
        if node["id"] == identifier:
            return nodes, index, node
        if "group" in node:
            found = locate(node["group"]["layers"], identifier)
            if found:
                return found
    return None


def apply_structure(scene, journal):
    result = deepcopy(scene)
    marker = result.pop("_editor_source_revision", None)
    for op in operations(journal):
        if op["action"] == "add":
            parent = op.get("parent")
            if parent is None:
                target = result["layers"]
            else:
                found = locate(result["layers"], parent)
                if not found or "group" not in found[2]:
                    raise ValueError(
                        "Structural parent missing/not a group; reset or repair journal"
                    )
                target = found[2]["group"]["layers"]
            node = deepcopy(op["layer"])
        else:
            found = locate(result["layers"], op["id"])
            if not found:
                raise ValueError("Structural target missing; reset or repair journal")
            target, index, node = found
            if op["action"] == "delete":
                target.pop(index)
                result = validate_scene(result)
                continue
            if op.get("before") == op["id"]:
                raise ValueError("Cannot move before itself")
            if op["action"] == "reparent":
                parent = op["parent"]
                if parent in {child["id"] for child, _ in walk_layers([node])}:
                    raise ValueError("Cannot reparent into self or descendants")
                destination = (
                    locate(result["layers"], parent) if parent is not None else None
                )
                if parent is not None and (
                    not destination or "group" not in destination[2]
                ):
                    raise ValueError(
                        "Reparent destination must be an existing group or root"
                    )
                target.pop(index)
                target = (
                    destination[2]["group"]["layers"]
                    if destination
                    else result["layers"]
                )
            else:
                target.pop(index)
        before = op.get("before")
        index = (
            next((i for i, n in enumerate(target) if n["id"] == before), None)
            if before
            else len(target)
        )
        if index is None:
            raise ValueError("Before target must be an existing sibling")
        target.insert(index, node)
        result = validate_scene(result)
    if marker is not None:
        result["_editor_source_revision"] = marker
    return result


def duplicate_operation(scene, identifier, new_id):
    ID(new_id)
    found = locate(scene["layers"], identifier)
    if not found:
        raise ValueError("Duplicate target missing")
    node = deepcopy(found[2])
    old = node["id"]
    for child, _ in walk_layers([node]):
        child["id"] = (
            new_id
            if child["id"] == old
            else new_id
            + "/"
            + (
                child["id"][len(old) + 1 :]
                if child["id"].startswith(old + "/")
                else child["id"]
            )
        )
    parent = next(
        (
            n["id"]
            for n, _ in walk_layers(scene["layers"])
            if "group" in n and n["group"]["layers"] is found[0]
        ),
        None,
    )
    return {"action": "add", "layer": node, "parent": parent}


def compact_operations(scene, journal):
    """Build a smaller equivalent journal, keeping surviving source nodes live.

    Only explicit user-created/recreated definitions are snapshotted. Validate the
    original first, every generated step, and exact final equality. On budget or
    representability failure retain the original, never partially compact it.
    """
    original = operations(journal)
    expected = apply_structure(scene, original)
    current = deepcopy(scene)
    candidate = []

    def index(value):
        nodes, parents = {}, {}

        def visit(layers, parent=None):
            for node in layers:
                nodes[node["id"]] = node
                parents[node["id"]] = parent
                if "group" in node:
                    visit(node["group"]["layers"], node["id"])

        visit(value["layers"])
        return nodes, parents

    source, old_parents = index(scene)
    final, new_parents = index(expected)
    created = {
        node["id"]
        for op in original
        if op["action"] == "add"
        for node, _ in walk_layers([validate_layer(deepcopy(op["layer"]))])
    }
    retained = (source.keys() & final.keys()) - created
    removed = source.keys() - retained

    def emit(op):
        nonlocal current
        if len(candidate) >= 256:
            raise ValueError("Compacted journal exceeds operation budget")
        current = apply_structure(current, [op])
        candidate.append(op)

    try:
        # Detach changed source edges before removing/recreating ancestors. This
        # also breaks ancestry inversions without ever duplicating an ID.
        for identifier in source:
            if identifier in retained and old_parents[identifier] is not None:
                if old_parents[identifier] in removed or (
                    old_parents[identifier] != new_parents[identifier]
                ):
                    emit(
                        {
                            "action": "reparent",
                            "id": identifier,
                            "parent": None,
                            "coordinates": "local",
                        }
                    )
        for identifier in source:
            if identifier in removed and old_parents[identifier] not in removed:
                emit({"action": "delete", "id": identifier})
        # Preorder guarantees destination groups exist; children are added
        # separately so source survivors are never frozen into a group payload.
        for identifier, node in final.items():
            if identifier not in retained:
                body = deepcopy(node)
                if "group" in body:
                    body["group"]["layers"] = []
                emit(
                    {
                        "action": "add",
                        "layer": body,
                        "parent": new_parents[identifier],
                    }
                )
        for identifier in final:
            if identifier in retained and new_parents[identifier] is not None:
                _, parents = index(current)
                if parents[identifier] != new_parents[identifier]:
                    emit(
                        {
                            "action": "reparent",
                            "id": identifier,
                            "parent": new_parents[identifier],
                            "coordinates": "local",
                        }
                    )

        def order(layers):
            # Preserve a longest already-ordered subsequence; move only the rest.
            # Unique IDs bound this quadratic search to 128 small entries.
            siblings = locate(current["layers"], layers[0]["id"])[0] if layers else []
            positions = {node["id"]: i for i, node in enumerate(siblings)}
            chains = []
            for node in layers:
                prior = max(
                    (
                        chain
                        for chain in chains
                        if positions[chain[-1]] < positions[node["id"]]
                    ),
                    key=len,
                    default=[],
                )
                chains.append([*prior, node["id"]])
            keep = set(max(chains, key=len, default=[]))
            before = None
            for node in reversed(layers):
                siblings, position, _ = locate(current["layers"], node["id"])
                following = (
                    siblings[position + 1]["id"]
                    if position + 1 < len(siblings)
                    else None
                )
                if node["id"] not in keep and following != before:
                    emit({"action": "move", "id": node["id"], "before": before})
                before = node["id"]
            for node in layers:
                if "group" in node:
                    order(node["group"]["layers"])

        order(expected["layers"])
        candidate = operations(candidate)
        if current != expected:
            raise ValueError("Compacted journal differs from original scene")
    except (ValueError, vol.Invalid):
        candidate = original

    def size(value):
        return len(json.dumps(value, allow_nan=False).encode())

    if len(candidate) > len(original) or size(candidate) >= size(original):
        candidate = original
    return candidate, {
        "changed": candidate != original,
        "operations_before": len(original),
        "operations_after": len(candidate),
        "bytes_before": size(original),
        "bytes_after": size(candidate),
    }
