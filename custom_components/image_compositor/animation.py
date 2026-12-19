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


EASINGS = ("linear", "ease_in_out", "step")
MAX_KEYFRAMES = 32
MAX_SCENE_KEYFRAMES = 2048


def key_time(value):
    if type(value) not in (int, float):
        raise vol.Invalid("Keyframe at must be a static number from 0 to 1")
    return number(value, 0, 1)


POINT = vol.Schema(
    {
        vol.Required("at"): key_time,
        vol.Required("value"): vol.Any(str, int, float),
        vol.Optional("easing"): vol.In(EASINGS),
    }
)


_COMMON_TRACK = {
    vol.Optional("easing", default="linear"): vol.In(EASINGS),
    vol.Optional("ping_pong", default=False): bool,
}
_ENDPOINT_TRACK = vol.Schema(
    {
        **_COMMON_TRACK,
        vol.Required("from"): vol.Any(str, int, float),
        vol.Required("to"): vol.Any(str, int, float),
    }
)
_KEYFRAME_TRACK = vol.Schema(
    {
        **_COMMON_TRACK,
        vol.Required("keyframes"): vol.All(
            vol.Length(min=2, max=MAX_KEYFRAMES), [POINT]
        ),
    }
)


def validate_track(value):
    if not isinstance(value, dict):
        raise vol.Invalid("Animation track must be a mapping")
    if "keyframes" not in value:
        return _ENDPOINT_TRACK(value)
    result = _KEYFRAME_TRACK(value)
    points = result["keyframes"]
    if (
        points[0]["at"] != 0
        or points[-1]["at"] != 1
        or any(a["at"] >= b["at"] for a, b in zip(points, points[1:]))
    ):
        raise vol.Invalid("Keyframes must start at 0, end at 1 and strictly increase")
    return result


TRACK = validate_track
ANIMATE = vol.Schema({vol.In(TRACK_PROPERTIES): TRACK})


def value_slots(track):
    """Mutable value slots, never timeline positions/easing metadata."""
    if "keyframes" in track:
        yield from ((point, "value") for point in track["keyframes"])
    else:
        yield track, "from"
        yield track, "to"


def track_values(track):
    return tuple(holder[key] for holder, key in value_slots(track))


def eased(phase, mode):
    if mode == "ease_in_out":
        return (1 - math.cos(math.pi * phase)) / 2
    if mode == "step":
        return 1 if phase >= 1 else 0
    return phase


def sample_track(track, progress, convert=number, *, interpolate=None):
    """Validate every value, then interpolate one segment on a shared clock."""
    from bisect import bisect_right

    phase = number(progress, 0, 1)
    if track.get("ping_pong", False):
        phase = 1 - abs(2 * phase - 1)
    values = tuple(convert(v) for v in track_values(track))
    if "keyframes" in track:
        points = track["keyframes"]
        if phase >= 1:
            return values[-1]
        index = max(0, bisect_right([p["at"] for p in points], phase) - 1)
        left, right = points[index], points[index + 1]
        weight = (phase - left["at"]) / (right["at"] - left["at"])
        mode = left.get("easing", track.get("easing", "linear"))
    else:
        index, weight, mode = 0, phase, track.get("easing", "linear")
    weight = eased(weight, mode)
    a, b = values[index : index + 2]
    if interpolate is not None:
        return interpolate(a, b, weight)
    if isinstance(a, tuple):
        return tuple(round(x + (y - x) * weight) for x, y in zip(a, b, strict=True))
    return number(a + (b - a) * weight)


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

        def checked(v):
            resolved = value(v)
            if prop == "opacity":
                return number(resolved, 0, 1)
            if prop == "saturation":
                return number(resolved, 0, 100)
            if prop == "width" and not 0 < resolved <= 4096:
                raise ValueError(
                    "Animated width values must be positive and at most 4096 pixels"
                )
            return resolved

        target = result["layout"] if prop in ("left", "top", "width") else result
        target[prop] = sample_track(track, progress, checked)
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
