"""Static-backdrop reuse benchmark; not an HA/dashboard latency guarantee.

Run: PYTHONPATH=. .venv/bin/python scripts/benchmark_prefix_reuse.py --repeats 10
Hold all other caches/dirty rendering/output settings constant. A new marker color
on every update prevents native-sample/encoded replay of an earlier appearance.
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
                "animation": {"duration": 1, "fps": 8},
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
                        "shape_style": {"width": 32, "height": 32, "fill": "#ff6600"},
                        "animate": {"left": {"from": 200, "to": 600}},
                        "layout": {"top": 300},
                    },
                ],
            }
        )
        report = {}
        hashes = []
        for mode in ("prefix_disabled", "prefix_enabled"):
            renderer = SceneRenderer(
                root,
                root,
                output_sizes={"camera": (260, 146)},
                prefix_reuse=mode == "prefix_enabled",
            )
            times, digests = [], []
            for i in range(repeats):
                scene["layers"][-1]["shape_style"]["fill"] = (
                    f"#{(100 + i * 53) % 256:02x}{(60 + i * 97) % 256:02x}"
                    f"{(10 + i * 193) % 256:02x}"
                )
                started = perf_counter()
                frame = renderer.render(scene)
                times.append(perf_counter() - started)
                digests.append(sha256(b"".join(frame.camera_frames)).hexdigest())
            hashes.append(digests)
            report[mode] = {
                "first_build_seconds": times[0],
                "warm_update_median_seconds": median(times[2:]),
                "last_render_metrics": frame.render_metrics,
                "output_sha256": digests[-1],
            }
        assert hashes[0] == hashes[1]  # Compare EVERY update, not only the last.
        assert len(set(hashes[0])) == repeats
        report["warm_update_speedup"] = (
            report["prefix_disabled"]["warm_update_median_seconds"]
            / report["prefix_enabled"]["warm_update_median_seconds"]
        )
        return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeats", type=int, default=10)
    args = parser.parse_args()
    if not 3 <= args.repeats <= 120:
        parser.error("--repeats must be from 3 to 120")
    print(json.dumps(benchmark(args.repeats), indent=2))
