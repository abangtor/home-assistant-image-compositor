"""Bounded endpoint sensitivity metadata for an explicitly selected frozen pose."""

import json
from math import isfinite

from homeassistant.helpers.template import is_template_string

from .animation import eased
from .numeric import number
from .resolution import coordinate
from .template_adjustment import template_control


def endpoint_metadata(raw, resolved, space, progress, budget=None):
    budget = [256 * 1024] if budget is None else budget
    remaining = min(16384, budget[0])
    result = {}
    for prop, track in raw.get("animate", {}).items():
        if prop not in ("left", "top", "width", "rotation"):
            continue
        if "keyframes" in track:
            result[prop] = {
                key: {
                    "supported": False,
                    "reason": "Multi-point keyframes use the animation inspector/YAML.",
                }
                for key in ("from", "to")
            }
            continue
        sampled = resolved["animate"][prop]
        phase = 1 - abs(2 * progress - 1) if sampled.get("ping_pong") else progress
        phase = eased(phase, sampled.get("easing", "linear"))
        size = space["height"] if prop == "top" else space["width"]
        endpoints = {}
        for endpoint, weight in (("from", 1 - phase), ("to", phase)):
            value = sampled[endpoint]
            reason = None
            control = None
            if is_template_string(str(track[endpoint])):
                control = template_control(track[endpoint], value, prop, size)
                cost = len(json.dumps(control, ensure_ascii=False).encode())
                if cost > remaining:
                    control = {
                        "supported": False,
                        "reason": "Endpoint metadata budget exceeded; use inspector.",
                    }
                else:
                    remaining -= cost
                    budget[0] -= cost
                if not control["supported"]:
                    reason = control["reason"]
            if weight < 0.05:
                reason = "Endpoint influence below 5%; choose another frame."
            pixels = number(value) if prop == "rotation" else coordinate(value, size)
            if not isfinite(pixels) or abs(pixels) > 1e6:
                reason = "Endpoint magnitude requires the inspector."
            endpoints[endpoint] = {
                **({"template": control} if control else {}),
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
