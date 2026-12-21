"""Object-scoped canvas guards, independent of unrelated scene state updates."""

from .render_cache import fingerprint
from .scene import walk_layers


def object_snapshot(snapshot, identifier):
    """Keep the selected subtree and its ancestor context, never sibling content."""

    def branch(nodes):
        for node in nodes:
            if node["id"] == identifier:
                return node
            if "group" in node:
                child = branch(node["group"]["layers"])
                if child is not None:
                    return {
                        **node,
                        "group": {**node["group"], "layers": [child]},
                    }
        return None

    selected = branch(snapshot["layers"])
    if selected is None:
        return None
    return {**snapshot, "layers": [selected]}


def object_revision(scene_revision, snapshot, geometry, identifier):
    """Bind to resolved values, coordinate context and actual raster dimensions."""
    selected = object_snapshot(snapshot, identifier)
    if selected is None or not geometry.get(identifier):
        return None
    return fingerprint(
        (
            scene_revision,
            selected,
            {
                node["id"]: geometry.get(node["id"])
                for node, _ in walk_layers(selected["layers"])
            },
        )
    ).hex()
