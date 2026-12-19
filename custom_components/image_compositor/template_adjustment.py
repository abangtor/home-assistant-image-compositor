"""Bounded, recognizable adjustments preserve original scalar Jinja templates."""

import base64
import json
import math
import re

from jinja2 import Environment, TemplateSyntaxError, nodes

from .numeric import number
from .resolution import coordinate

PREFIX = "{# ic-adjust:"
NAME = "__ic_graphical_value"
LIMIT = 4096
WRAPPER_LIMIT = 16384
KINDS = {"left", "top", "width", "rotation"}
DECIMAL = re.compile(r"^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?$")


def capture_source(source):
    """Only balanced local statement templates; no imports/macros/block inheritance."""
    parsed = Environment().parse(source.strip())
    statements = any(not isinstance(node, nodes.Output) for node in parsed.body)
    if not statements:
        return False
    allowed = (nodes.Assign, nodes.AssignBlock, nodes.If, nodes.For, nodes.Output)
    if any(not isinstance(node, allowed) for node in parsed.body):
        raise ValueError(
            "Imports, macros and template inheritance require inspector editing"
        )
    pending = [(parsed, 0)]
    visited = 0
    while pending:
        node, depth = pending.pop()
        visited += 1
        if depth > 24 or visited > 256:
            raise ValueError("Statement template exceeds 24 levels/256 nodes")
        if isinstance(
            node,
            (
                nodes.Include,
                nodes.Import,
                nodes.FromImport,
                nodes.Extends,
                nodes.Macro,
                nodes.CallBlock,
                nodes.Block,
            ),
        ):
            raise ValueError(
                "Imports, macros and template inheritance require inspector editing"
            )
        pending.extend((child, depth + 1) for child in node.iter_child_nodes())
    return True


def expression(source):
    if not isinstance(source, str) or len(source.encode()) > LIMIT:
        raise ValueError("Expression exceeds 4096 UTF-8 bytes")
    raw = source.strip()
    if raw.startswith(PREFIX):
        raise ValueError("Nested graphical wrapper sources are forbidden")
    if capture_source(raw):
        return raw, False
    suffix = raw.endswith("%")
    body = raw[:-1].rstrip() if suffix else raw
    if not (body.startswith("{{") and body.endswith("}}")):
        raise ValueError(
            "Only one Jinja expression, optionally with %, supports adjustment"
        )
    parsed = Environment().parse(raw)
    if len(parsed.body) != 1 or not isinstance(parsed.body[0], nodes.Output):
        raise ValueError("Statement blocks require inspector editing")
    output = parsed.body[0].nodes
    if suffix:
        if (
            len(output) != 2
            or not isinstance(output[-1], nodes.TemplateData)
            or output[-1].data.strip() != "%"
        ):
            raise ValueError(
                "Multiple expressions or output text require inspector editing"
            )
        output = output[:-1]
    if len(output) != 1 or isinstance(output[0], nodes.TemplateData):
        raise ValueError(
            "Multiple expressions or output text require inspector editing"
        )
    return body[2:-2], suffix


def _payload(source, kind, pixels, percent, factor):
    return {
        "source": source,
        "kind": kind,
        "pixels": str(pixels),
        "percent": str(percent),
        "factor": str(factor),
    }


def _build(data):
    inner, suffix = expression(data["source"])
    value = f"(({inner}) ~ '%')" if suffix else f"({inner})"
    text = f"({NAME} | string | trim)"
    numeric = f"(({NAME} | string) | float)"
    percentage = f"({text}[:-1] | float)"
    if data["kind"] == "width":
        body = (
            f"'auto' if {text} == 'auto' else "
            f"((({percentage} * {data['factor']}) | string) ~ '%') "
            f"if {text}.endswith('%') else ({numeric} * {data['factor']})"
        )
    elif data["kind"] == "rotation":
        body = f"{numeric} + {data['pixels']}"
    else:
        body = (
            f"((({percentage} + {data['percent']}) | string) ~ '%') "
            f"if {text}.endswith('%') else ({numeric} + {data['pixels']})"
        )
    encoded = base64.b64encode(
        json.dumps(data, ensure_ascii=False, separators=(",", ":")).encode()
    ).decode()
    assignment = (
        f"{{% set {NAME} %}}{inner}{{% endset %}}"
        if capture_source(data["source"])
        else f"{{% set {NAME} = {value} %}}"
    )
    result = f"{PREFIX}{encoded} #}}{assignment}{{{{ {body} }}}}"
    if len(result.encode()) > WRAPPER_LIMIT:
        raise ValueError("Graphical adjustment exceeds 16384 UTF-8 bytes")
    return result


def _read(source, kind):
    if not isinstance(source, str):
        raise ValueError("Template source must be text")
    if not source.startswith(PREFIX):
        expression(source)
        return _payload(source, kind, 0, 0, 1)
    if len(source.encode()) > WRAPPER_LIMIT:
        raise ValueError("Adjustment exceeds size limit")
    header = source[len(PREFIX) :].split(" #}", 1)[0]
    data = json.loads(base64.b64decode(header, validate=True))
    if (
        not isinstance(data, dict)
        or list(data) != ["source", "kind", "pixels", "percent", "factor"]
        or data["kind"] != kind
    ):
        raise ValueError("Invalid adjustment metadata")
    for key in ("pixels", "percent", "factor"):
        value = data[key]
        if (
            not isinstance(value, str)
            or len(value) > 40
            or not DECIMAL.fullmatch(value)
        ):
            raise ValueError("Invalid adjustment number")
        number = float(value)
        if not math.isfinite(number) or (
            not 1e-12 <= number <= 1e12 if key == "factor" else abs(number) > 1e6
        ):
            raise ValueError("Adjustment outside finite limits")
    if _build(data) != source:
        raise ValueError("Adjustment body/header mismatch")
    return data


def template_control(source, resolved, kind, size):
    """Return safe base expression and accumulated adjustment, or precise refusal."""
    try:
        if kind not in KINDS:
            raise ValueError("Unknown graphical field")
        data = _read(source, kind)
        if kind == "width" and str(resolved).strip() == "auto":
            raise ValueError("Templated auto width requires inspector editing")
        pixels = number(resolved) if kind == "rotation" else coordinate(resolved, size)
        if not math.isfinite(pixels) or kind == "width" and pixels <= 0:
            raise ValueError(
                "Resolved graphical value must be finite and width positive"
            )
        if kind == "rotation" and abs(pixels) > 1e9:
            raise ValueError(
                "Resolved angle too large for precise adjustment; use inspector"
            )
        inner, suffix = expression(data["source"])
        return {
            "supported": True,
            "source": data["source"],
            "expression": inner,
            "suffix": suffix,
            "capture": capture_source(data["source"]),
            "kind": kind,
            "adjustment": {
                key: float(data[key]) for key in ("pixels", "percent", "factor")
            },
            "resolved_pixels": pixels,
        }
    except (
        ValueError,
        TypeError,
        KeyError,
        UnicodeError,
        TemplateSyntaxError,
        RecursionError,
    ) as err:
        return {"supported": False, "reason": str(err)}


def adjusted_template(control, *, pixels=0, percent=0, factor=1):
    """Test/reference constructor; client uses the same canonical representation."""
    if not control.get("supported"):
        raise ValueError("Unsupported template control")
    before = control["adjustment"]
    data = _payload(
        control["source"],
        control["kind"],
        before["pixels"] + pixels,
        before["percent"] + percent,
        before["factor"] * factor,
    )
    result = _build(data)
    _read(result, control["kind"])
    return result
