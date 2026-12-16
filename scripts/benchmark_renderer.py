"""Synthetic local benchmark, not a Home Assistant/dashboard latency guarantee.

Run from the repository: PYTHONPATH=. .venv/bin/python scripts/benchmark_renderer.py
The reference path disables persistent caches and uses the general blend routine.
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

from custom_components.image_compositor import renderer as rendering
from custom_components.image_compositor.scene import SCENE


def benchmark(repeats):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        rng = np.random.default_rng(42)
        rgb = rng.integers(0, 256, (584, 1038, 3), dtype=np.uint8)
        Image.fromarray(rgb).convert("RGBA").save(root / "base.png")
        layers = [{"id": "base", "source": "base.png"}]
        for i in range(17):
            layers.append(
                {
                    "id": f"room{i}",
                    "group": {
                        "width": 100,
                        "height": 80,
                        "layers": [
                            {"id": f"icon{i}", "icon": "mdi:fan"},
                            {
                                "id": f"text{i}",
                                "text": f"Room {i}",
                                "text_style": {"size": 12},
                                "layout": {"top": 65},
                            },
                        ],
                    },
                    "layout": {"left": 70 + (i % 8) * 128, "top": 80 + (i // 8) * 185},
                }
            )
        scene = SCENE(
            {"version": 1, "canvas": {"width": 1038, "height": 584}, "layers": layers}
        )
        report = {}
        for mode in ("reference", "optimized"):
            renderer = rendering.SceneRenderer(
                root,
                root,
                png_compression=1,
                cache_max_bytes=0
                if mode == "reference"
                else rendering.DEFAULT_CACHE_BYTES,
            )
            blend = (
                rendering.composite_reference
                if mode == "reference"
                else rendering.composite
            )
            times = []
            with patch.object(rendering, "composite", blend):
                for i in range(repeats):
                    scene["layers"][-1]["opacity"] = 1 if i % 2 else 0.5
                    started = perf_counter()
                    frame = renderer.render(scene)
                    times.append(perf_counter() - started)
            report[mode] = {
                "first_render_seconds": times[0],
                "warm_update_median_seconds": median(times[2:]),
                "last_render_metrics": frame.render_metrics,
                "output_sha256": sha256(frame.content).hexdigest(),
            }
        assert (
            report["reference"]["output_sha256"] == report["optimized"]["output_sha256"]
        )
        report["warm_update_speedup"] = (
            report["reference"]["warm_update_median_seconds"]
            / report["optimized"]["warm_update_median_seconds"]
        )
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    if args.repeats < 3:
        parser.error("--repeats must be at least 3 (two warm-up updates are excluded)")
    print(json.dumps(benchmark(args.repeats), indent=2))
