"""Synthetic partial camera-animation update benchmark; not a live HA SLA.

Run: PYTHONPATH=. .venv/bin/python scripts/benchmark_frame_reuse.py --repeats 10
Both modes retain normal asset caches and deduplicate poses within each build.
Only cross-build frame/encoding reuse differs; one of four pictures changes on
EVERY update (no replay of a previously cached complete animation).
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch

import numpy as np
from PIL import Image

from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE


def benchmark(repeats):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        rng = np.random.default_rng(912)
        Image.fromarray(rng.integers(0, 256, (584, 1038, 3), dtype=np.uint8)).save(
            root / "base.png"
        )
        for name in [f"variant{i}.png" for i in range(repeats)] + [
            "a.png",
            "b.png",
            "c.png",
        ]:
            Image.fromarray(rng.integers(0, 256, (64, 64, 3), dtype=np.uint8)).save(
                root / name
            )
        scene = SCENE(
            {
                "version": 1,
                "canvas": {"width": 1038, "height": 584},
                "animation": {"duration": 2, "fps": 8},
                "layers": [
                    {"id": "base", "source": "base.png"},
                    {
                        "id": "pictures",
                        "frames": ["variant0.png", "a.png", "b.png", "c.png"],
                        "layout": {"width": 64},
                    },
                ],
            }
        )
        report = {}
        for mode in ("reuse_disabled", "reuse_enabled"):
            renderer = SceneRenderer(
                root,
                root,
                output_sizes={"camera": (0, 0)},
                reuse_cache_max_bytes=0 if mode == "reuse_disabled" else None,
            )
            times, calls = [], []
            for i in range(repeats):
                scene["layers"][1]["frames"][0] = f"variant{i}.png"
                with patch.object(
                    renderer, "_encode", wraps=renderer._encode
                ) as encode:
                    started = perf_counter()
                    frame = renderer.render(scene)
                    times.append(perf_counter() - started)
                    calls.append(encode.call_count)
            report[mode] = {
                "warm_update_median_seconds": median(times[2:]),
                "last_jpeg_encode_calls": calls[-1],
                "last_render_metrics": frame.render_metrics,
                "output_sha256": sha256(b"".join(frame.camera_frames)).hexdigest(),
            }
        assert (
            report["reuse_disabled"]["output_sha256"]
            == report["reuse_enabled"]["output_sha256"]
        )
        report["warm_update_speedup"] = (
            report["reuse_disabled"]["warm_update_median_seconds"]
            / report["reuse_enabled"]["warm_update_median_seconds"]
        )
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("--repeats must be at least 3")
    print(json.dumps(benchmark(args.repeats), indent=2))
