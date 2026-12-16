"""Conservative root-canvas invalidation; no background-dependent layer blending."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RootState:
    identifier: str
    signature: bytes
    bounds: tuple[int, int, int, int] | None


@dataclass(frozen=True, slots=True)
class CanvasState:
    size: tuple[int, int]
    background: tuple[int, int, int, int]
    layers: tuple[RootState, ...]


def intersects(a, b):
    return (
        a is not None
        and b is not None
        and (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3])
    )


def dirty_region(previous, current):
    """Return a union box (empty means no pixels changed), or a full fallback."""
    if previous.size != current.size or previous.background != current.background:
        return None, "canvas"
    old = {layer.identifier: layer for layer in previous.layers}
    new = {layer.identifier: layer for layer in current.layers}
    common = old.keys() & new.keys()
    if [s.identifier for s in previous.layers if s.identifier in common] != [
        s.identifier for s in current.layers if s.identifier in common
    ]:
        return None, "order"
    boxes = []
    for identifier in old.keys() | new.keys():
        before, after = old.get(identifier), new.get(identifier)
        if (
            before is not None
            and after is not None
            and before.signature == after.signature
        ):
            continue
        boxes.extend(
            s.bounds for s in (before, after) if s is not None and s.bounds is not None
        )
    if not boxes:
        return (0, 0, 0, 0), "empty"
    box = (
        min(b[0] for b in boxes),
        min(b[1] for b in boxes),
        max(b[2] for b in boxes),
        max(b[3] for b in boxes),
    )
    area = (box[2] - box[0]) * (box[3] - box[1])
    if area * 5 >= current.size[0] * current.size[1] * 3:
        return None, "large_region"
    return box, "partial"
