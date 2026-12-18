"""Isolated native frame-zero asset measurements for guarded graphical drafts."""

from pathlib import Path

from .renderer import SceneRenderer
from .scene import scene_path


def measure_asset_snapshot(root, name, snapshot, output_sizes=None, reduced=False):
    """Remeasure real assets without live caches, source writes or a full encode.

    A stable resolved path is not a stable raster: image/font/SVG bytes can change
    without entity events or YAML changes. Keep native composition/geometry, but
    encode only a 1x1 still to avoid creating a second full preview payload. Normal
    scene/source/SVG/decode bounds remain enforced by the renderer. If the saved
    frame used a reduced working grid, reproduce its output sizes/grid instead;
    those records are not live canvas-editable, but pose setup still validates
    the published baseline before producing its own native measurements.
    """
    renderer = SceneRenderer(
        Path(root),
        scene_path(root, name).parent,
        output_format="png",
        output_sizes=output_sizes if reduced else {"image": (1, 1)},
        render_at_output_resolution=reduced,
        cache_max_bytes=8 * 1024 * 1024,
        reuse_cache_max_bytes=0,
        still_preview=True,
    )
    return renderer.render(snapshot).layer_geometry
