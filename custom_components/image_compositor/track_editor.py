"""Bounded endpoint sensitivity metadata for an explicitly selected frozen pose."""

from math import cos, isfinite, pi

from homeassistant.helpers.template import is_template_string

from .numeric import number
from .resolution import coordinate


def endpoint_metadata(raw, resolved, space, progress):
    result = {}
    for prop, track in raw.get("animate", {}).items():
        if prop not in ("left", "top", "width", "rotation"):
            continue
        sampled = resolved["animate"][prop]
        phase = 1 - abs(2 * progress - 1) if sampled.get("ping_pong") else progress
        if sampled.get("easing") == "ease_in_out":
            phase = (1 - cos(pi * phase)) / 2
        size = space["height"] if prop == "top" else space["width"]
        endpoints = {}
        for endpoint, weight in (("from", 1 - phase), ("to", phase)):
            value = sampled[endpoint]
            reason = None
            if is_template_string(str(track[endpoint])):
                reason = "Templated endpoints require the inspector."
            elif weight < 0.05:
                reason = "Endpoint influence below 5%; choose another frame."
            pixels = number(value) if prop == "rotation" else coordinate(value, size)
            if not isfinite(pixels) or abs(pixels) > 1e6:
                reason = "Endpoint magnitude requires the inspector."
            endpoints[endpoint] = {
                "supported": reason is None,
                "reason": reason,
                "value": pixels,
                "weight": weight,
                "percent": isinstance(value, str) and value.endswith("%"),
                "size": size,
                "property": prop,
                "endpoint": endpoint,
                "kind": "move"
                if prop in ("left", "top")
                else "resize"
                if prop == "width"
                else "rotate",
            }
        result[prop] = endpoints
    return result
