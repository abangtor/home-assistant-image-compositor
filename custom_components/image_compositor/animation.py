"""Bounded, deterministic animation tracks; no clocks or templates in the worker."""

import math
from copy import deepcopy

import voluptuous as vol

from .numeric import number

MAX_FRAMES = 120
MAX_ANIMATION_PIXELS = 64_000_000
MAX_ANIMATION_BYTES = 64 * 1024 * 1024
TRACK_PROPERTIES = ("rotation", "opacity", "left", "top", "width", "hue", "saturation")


def frame_rate(value):
    if type(value) is not int or not 1 <= value <= 20:
        raise vol.Invalid("Animation fps must be an integer from 1 to 20")
    return value


def validate_animation(value):
    """Validate a static timeline before allocating any frames."""
    result = vol.Schema(
        {
            vol.Optional("duration", default=2): lambda x: number(x, 0.1, 10),
            vol.Optional("fps", default=12): frame_rate,
            vol.Optional("loop", default=True): bool,
        }
    )(value)
    count = math.ceil(result["duration"] * result["fps"])
    if not 2 <= count <= MAX_FRAMES:
        raise vol.Invalid("Animation must contain 2–120 frames (duration × fps)")
    return result


TRACK = vol.Schema(
    {
        vol.Required("from"): vol.Any(str, int, float),
        vol.Required("to"): vol.Any(str, int, float),
        vol.Optional("easing", default="linear"): vol.In(("linear", "ease_in_out")),
        vol.Optional("ping_pong", default=False): bool,
    }
)
ANIMATE = vol.Schema({vol.In(TRACK_PROPERTIES): TRACK})


def durations(settings):
    count = math.ceil(settings["duration"] * settings["fps"])
    total = round(settings["duration"] * 1000)
    return tuple(
        round((i + 1) * total / count) - round(i * total / count) for i in range(count)
    )


def sample_layer(layer, progress, canvas):
    """Override explicit tracks; percentages resolve in the scene coordinate space."""
    result = deepcopy(layer)
    for prop, track in layer.get("animate", {}).items():
        if prop in ("left", "top", "width"):
            size = canvas["height"] if prop == "top" else canvas["width"]

            def value(v):
                return (
                    number(v[:-1]) * size / 100
                    if isinstance(v, str) and v.endswith("%")
                    else number(v)
                )
        else:
            value = number
        start, end = value(track["from"]), value(track["to"])
        if prop == "opacity":
            number(start, 0, 1)
            number(end, 0, 1)
        elif prop == "saturation":
            number(start, 0, 100)
            number(end, 0, 100)
        elif prop == "width" and not (0 < start <= 4096 and 0 < end <= 4096):
            raise ValueError(
                "Animated width endpoints must be positive and at most 4096 pixels"
            )
        phase = 1 - abs(2 * progress - 1) if track["ping_pong"] else progress
        if track["easing"] == "ease_in_out":
            phase = (1 - math.cos(math.pi * phase)) / 2
        target = result["layout"] if prop in ("left", "top", "width") else result
        target[prop] = start + (end - start) * phase
    return result
