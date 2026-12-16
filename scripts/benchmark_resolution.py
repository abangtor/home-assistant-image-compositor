"""Synthetic reduced-working-grid benchmark, not an HA/dashboard latency SLA.

Run: PYTHONPATH=. .venv/bin/python scripts/benchmark_resolution.py --repeats 10
Both modes use identical output dimensions and cache/encoding settings. Each update
changes a full-canvas blend to avoid replaying a previous encoded appearance.
Pixels need not match: direct drawing intentionally changes antialiasing/rounding.
"""

import argparse
import json
from io import BytesIO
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
        layers = [
            {"id": "base", "source": "base.png"},
            {
                "id": "shade",
                "shape": "rectangle",
                "blend_mode": "multiply",
                "shape_style": {"width": 1038, "height": 584, "fill": "#aabbcc80"},
            },
        ]
        for i in range(17):
            layers.append(
                {
                    "id": f"room{i}",
                    "group": {
                        "width": 120,
                        "height": 80,
                        "layers": [
                            {
                                "id": f"icon{i}",
                                "icon": "mdi:fan",
                                "icon_style": {"size": 40},
                            },
                            {
                                "id": f"label{i}",
                                "text": f"Room {i}",
                                "text_style": {"size": 12},
                                "layout": {"top": 68},
                            },
                        ],
                    },
                    "layout": {"left": 80 + i % 6 * 170, "top": 80 + i // 6 * 180},
                }
            )
        layers.append(
            {
                "id": "marker",
                "shape": "rectangle",
                "shape_style": {"width": 24, "height": 24, "fill": "red"},
                "layout": {"left": 900, "top": 500},
            }
        )
        scene = SCENE(
            {"version": 1, "canvas": {"width": 1038, "height": 584}, "layers": layers}
        )
        report = {}
        for mode in ("native", "direct"):
            renderer = SceneRenderer(
                root,
                root,
                png_compression=1,
                output_sizes={"image": (519, 292)},
                render_at_output_resolution=mode == "direct",
            )
            times = []
            for i in range(repeats):
                scene["layers"][1]["shape_style"]["fill"] = f"#{80 + i:02x}bbcc80"
                started = perf_counter()
                frame = renderer.render(scene)
                times.append(perf_counter() - started)
                image = Image.open(BytesIO(frame.content)).convert("RGBA")
                assert image.size == (519, 292)
                assert image.getpixel((450, 250)) == (255, 0, 0, 255)
            report[mode] = {
                "first_build_seconds": times[0],
                "warm_update_median_seconds": median(times[2:]),
                "output_size": frame.output_sizes["image"],
                "last_render_metrics": frame.render_metrics,
            }
        report["warm_update_speedup"] = (
            report["native"]["warm_update_median_seconds"]
            / report["direct"]["warm_update_median_seconds"]
        )
        report["pixel_equivalence_expected"] = False
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    if not 3 <= args.repeats <= 120:
        parser.error("--repeats must be from 3 to 120")
    print(json.dumps(benchmark(args.repeats), indent=2))
