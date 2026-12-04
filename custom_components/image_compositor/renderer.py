"""Boundary between HA state/template handling and CPU-bound image work.

No compositor is implemented in this first skeleton. Future rendering must run
in an executor, consume immutable resolved inputs, and preserve RGBA output.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any


@dataclass(frozen=True, slots=True)
class RenderedFrame:
    """An encoded PNG plus its timezone-aware render timestamp."""

    png: bytes
    updated_at: datetime


def render_scene(scene: dict[str, Any]) -> RenderedFrame:
    """Reserved compositor entry point, intentionally not called by setup."""
    raise NotImplementedError("Scene parsing and RGBA composition are not implemented")
