"""Shared output selection and backward-compatible option normalization."""

from collections.abc import Mapping
from typing import Any

from .const import CONF_ENTITY_TYPE, CONF_ENTITY_TYPES

OUTPUT_TYPES = ("image", "camera")


def selected_outputs(options: Mapping[str, Any]) -> tuple[str, ...]:
    """Read checkbox selections, falling back to the legacy single output."""
    selected = options.get(CONF_ENTITY_TYPES)
    if selected is None:
        selected = [options.get(CONF_ENTITY_TYPE, "image")]
    if (
        not isinstance(selected, list)
        or not selected
        or any(value not in OUTPUT_TYPES for value in selected)
    ):
        raise ValueError("Select at least one supported output entity")
    return tuple(value for value in OUTPUT_TYPES if value in selected)


def output_options(options: Mapping[str, Any]) -> dict[str, Any]:
    """Save the canonical list while preserving unrelated rendering settings."""
    normalized = dict(options)
    normalized[CONF_ENTITY_TYPES] = list(selected_outputs(options))
    normalized.pop(CONF_ENTITY_TYPE, None)
    return normalized
