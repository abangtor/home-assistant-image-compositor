"""Bounded path data and topology-preserving morphing, never XML or script input."""

import math
import re

from .animation import sample_track, track_values

TOKEN = re.compile(
    r"[MmZzLlHhVvCcSsQqTtAa]|[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?"
)
ARITY = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}


def parse_path(source):
    if not isinstance(source, str) or not 0 < len(source.encode()) <= 4096:
        raise ValueError("SVG path data requires 1–4096 UTF-8 bytes")
    if TOKEN.sub("", source).replace(",", "").strip():
        raise ValueError("Unsupported SVG path syntax")
    tokens = TOKEN.findall(source)
    if not tokens or tokens[0] not in {"M", "m"} or len(tokens) > 1024:
        raise ValueError("SVG path must start with moveto and use at most 1024 tokens")
    signature, values, flags = [], [], []
    index = 0
    while index < len(tokens):
        command = tokens[index]
        if command not in "MmZzLlHhVvCcSsQqTtAa":
            raise ValueError("SVG path command required")
        index += 1
        start = len(values)
        while index < len(tokens) and tokens[index] not in "MmZzLlHhVvCcSsQqTtAa":
            value = float(tokens[index])
            if not math.isfinite(value) or abs(value) > 1_000_000:
                raise ValueError("SVG path coordinates must be finite within ±1000000")
            values.append(value)
            index += 1
        count, arity = len(values) - start, ARITY[command.upper()]
        if (arity == 0 and count) or (arity and (not count or count % arity)):
            raise ValueError("SVG path command argument count mismatch")
        if command.upper() == "A":
            for offset in range(start, len(values), 7):
                if values[offset] < 0 or values[offset + 1] < 0:
                    raise ValueError("SVG arc radii cannot be negative")
                for flag in (offset + 3, offset + 4):
                    if values[flag] not in (0, 1):
                        raise ValueError("SVG arc flags must be zero or one")
                    flags.append((flag, values[flag]))
        signature.append((command, count))
    return tuple(signature), tuple(values), tuple(flags)


def format_path(signature, values):
    output, offset = [], 0
    for command, count in signature:
        output.append(command)
        output.extend(format(v, ".12g") for v in values[offset : offset + count])
        offset += count
    return " ".join(output)


def path_data(source):
    signature, values, _ = parse_path(source)
    return format_path(signature, values)


def morph_path(track, progress):
    parsed = [parse_path(item) for item in track_values(track)]
    signature, _, flags = parsed[0]
    if any(item[0] != signature or item[2] != flags for item in parsed):
        raise ValueError(
            "Path morph needs identical command topology and fixed arc flags"
        )
    iterator = iter(parsed)
    values = sample_track(
        track,
        progress,
        lambda _: next(iterator)[1],
        interpolate=lambda a, b, t: tuple(
            x + (y - x) * t for x, y in zip(a, b, strict=True)
        ),
    )
    return format_path(signature, values)
