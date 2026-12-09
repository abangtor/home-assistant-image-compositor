"""Shared strict finite-number validation for scenes and animation tracks."""

import math


def number(value, low=None, high=None):
    """Reject booleans, NaN and infinity as well as out-of-range numbers."""
    if isinstance(value, bool):
        raise ValueError("Expected a number, not a boolean")
    result = float(value)
    if (
        not math.isfinite(result)
        or (low is not None and result < low)
        or (high is not None and result > high)
    ):
        raise ValueError(f"Number outside allowed range: {value}")
    return result
