"""Synthetic moving-marker benchmark; not an HA/dashboard latency guarantee.

Run: PYTHONPATH=. .venv/bin/python scripts/benchmark_dirty_regions.py --repeats 10
All caches and encoders are identical in both modes; only dirty composition differs.
Every update moves the marker to a new position (no cached-output replay).
"""

import argparse
import json
from hashlib import sha256
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image

from custom_components.image_compositor.renderer import SceneRenderer
from custom_components.image_compositor.scene import SCENE


def benchmark(repeats):
    with TemporaryDirectory() as directory:
        root = Path(directory)
        Image.linear_gradient("L").resize((1038, 584)).convert("RGBA").save(
            root / "base.png"
        )
        scene = SCENE(
            {
                "version": 1,
                "canvas": {"width": 1038, "height": 584},
                "layers": [
                    {"id": "base", "source": "base.png"},
                    {
                        "id": "shade",
                        "shape": "rectangle",
                        "blend_mode": "multiply",
                        "shape_style": {
                            "width": 1038,
                            "height": 584,
                            "fill": "#baccdd80",
                        },
                    },
                    {
                        "id": "marker",
                        "shape": "circle",
                        "shape_style": {"width": 24, "height": 24, "fill": "#ff3300c0"},
                        "layout": {"left": 80, "top": 200},
                    },
                ],
            }
        )
        report = {}
        for mode in ("full", "dirty"):
            renderer = SceneRenderer(
                root, root, output_format="jpeg", dirty_rendering=mode == "dirty"
            )
            times = []
            for i in range(repeats):
                scene["layers"][-1]["layout"]["left"] = 80 + i * 7
                started = perf_counter()
                frame = renderer.render(scene)
                times.append(perf_counter() - started)
            report[mode] = {
                "warm_update_median_seconds": median(times[2:]),
                "last_render_metrics": frame.render_metrics,
                "output_sha256": sha256(frame.content).hexdigest(),
            }
        assert report["full"]["output_sha256"] == report["dirty"]["output_sha256"]
        report["warm_update_speedup"] = (
            report["full"]["warm_update_median_seconds"]
            / report["dirty"]["warm_update_median_seconds"]
        )
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    if not 3 <= args.repeats <= 120:
        parser.error("--repeats must be from 3 to 120")
    print(json.dumps(benchmark(args.repeats), indent=2))
