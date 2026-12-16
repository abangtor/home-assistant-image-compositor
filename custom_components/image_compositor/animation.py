"""Bounded, deterministic animation tracks; no clocks or templates in the worker."""

import math
from copy import deepcopy

import voluptuous as vol

from .numeric import number

MAX_FPS = 30
MAX_FRAMES = 120
MAX_ANIMATION_PIXELS = 64_000_000
MAX_ANIMATION_BYTES = 64 * 1024 * 1024
TRACK_PROPERTIES = ("rotation", "opacity", "left", "top", "width", "hue", "saturation")


def frame_rate(value):
    if type(value) is not int or not 1 <= value <= MAX_FPS:
        raise vol.Invalid(f"Animation fps must be an integer from 1 to {MAX_FPS}")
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


SEQUENCE = vol.Schema(
    {
        vol.Optional("mode", default="loop"): vol.In(("loop", "once", "ping_pong")),
        vol.Optional("reverse", default=False): bool,
        vol.Optional("durations"): vol.All(
            [lambda value: number(value, 1, 10_000)], vol.Length(min=2, max=120)
        ),
        vol.Optional("allow_frame_skip", default=False): bool,
    }
)


def is_dynamic(layer):
    """Transforms, picture sequences and animated imports require a scene timeline."""
    return bool(
        layer.get("animate")
        or layer.get("frames")
        or layer.get("animated_source")
        or any(v.get("animate") for v in layer.get("svg_elements", {}).values())
        or any(is_dynamic(child) for child in layer.get("group", {}).get("layers", []))
    )


def sequence_indices(layer, timing):
    """Sample an ordered picture sequence on the output clip's exact clock."""
    from bisect import bisect_right
    from fractions import Fraction
    from itertools import accumulate

    count = len(layer["frames"])
    settings = layer.get("sequence", {})
    order = list(range(count))
    if settings.get("reverse", False):
        order.reverse()
    if settings.get("mode", "loop") == "ping_pong":
        order += order[-2:0:-1]  # Never duplicate the turning-point pictures.
    holds = settings.get("durations")
    if holds is not None and len(holds) != count:
        raise ValueError(f"Layer '{layer['id']}': sequence durations must match frames")
    total = sum(timing)
    ends = (
        tuple(accumulate(Fraction(str(holds[index])) for index in order))
        if holds
        else ()
    )
    selected = []
    for index in range(len(timing)):
        # Rational timestamps avoid dropping a frame at a rounded-ms boundary.
        elapsed = Fraction(index * total, len(timing))
        if not ends:
            slot = index * len(order) // len(timing)
        elif settings.get("mode", "loop") == "once":
            slot = min(bisect_right(ends, elapsed), len(order) - 1)
        else:
            slot = bisect_right(ends, elapsed % ends[-1])
        selected.append(order[slot])
    skipped = count - len(set(selected))
    if skipped and not settings.get("allow_frame_skip", False):
        raise ValueError(
            f"Layer '{layer['id']}': timeline skips {skipped} sequence picture(s); "
            "increase fps/duration, adjust holds, or set "
            "sequence.allow_frame_skip: true"
        )
    return tuple(selected)
