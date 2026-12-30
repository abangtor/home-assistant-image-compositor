"""Executor-only RGBA composition, CSS color filters and bounded local assets."""

import math
import warnings
from copy import deepcopy
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageColor, ImageFont, ImageOps

from .animated_source import load_animation
from .animation import (
    MAX_ANIMATION_BYTES,
    MAX_ANIMATION_PIXELS,
    durations,
    is_dynamic,
    sample_layer,
    sequence_indices,
    track_values,
)
from .const import CONTENT_TYPES
from .dirty_regions import CanvasState, RootState, dirty_region, intersects
from .drawing import render_shape, render_text
from .editor_geometry import measure_canvas
from .icon_packs import IconPackLoader
from .icons import render_icon
from .render_cache import (
    DEFAULT_CACHE_BYTES,
    DEFAULT_CACHE_ENTRIES,
    DEFAULT_REUSE_CACHE_BYTES,
    REUSE_KINDS,
    RenderCache,
    fingerprint,
    pixel_fingerprint,
)
from .resolution import project_scene
from .scene import MAX_FILE_BYTES, MAX_PIXELS, asset_path, number, walk_layers
from .svg import render_svg, svg_size
from .svg_elements import render_elements


@dataclass(frozen=True, slots=True)
class RenderedFrame:
    """Cached output variants, shared duration and timezone-aware timestamp."""

    content: bytes
    updated_at: datetime
    content_type: str = "image/png"
    render_time: float = 0.0
    outputs: dict[str, bytes] = field(default_factory=dict)
    output_content_types: dict[str, str] = field(default_factory=dict)
    camera_frames: tuple[bytes, ...] = ()
    frame_durations_ms: tuple[int, ...] = ()
    loop: bool = True
    sequence_layers: int = 0
    sequence_frames: int = 0
    output_sizes: dict[str, tuple[int, int]] = field(default_factory=dict)
    render_metrics: dict = field(default_factory=dict)
    layer_geometry: dict = field(default_factory=dict)

    @property
    def cache_bytes(self):
        values = (self.content, *self.outputs.values(), *self.camera_frames)
        return sum(
            len(value) for value in {id(value): value for value in values}.values()
        )

    def content_type_for(self, domain: str) -> str:
        return self.output_content_types.get(domain, self.content_type)

    def content_for(self, domain: str) -> bytes:
        """Get a pre-encoded output variant, with native-frame compatibility."""
        return self.outputs.get(domain, self.content)


def coordinate(value, size):
    """Convert pixels or percentages to pixels."""
    if isinstance(value, str) and value.endswith("%"):
        return number(value[:-1]) * size / 100
    return number(value)


def color_matrix(hue, saturation):
    """CSS Filter Effects hue-rotate followed by saturate, in sRGB."""
    angle = math.radians(hue % 360)
    c, s = math.cos(angle), math.sin(angle)
    rotate = np.array(
        [
            [
                0.213 + 0.787 * c - 0.213 * s,
                0.715 - 0.715 * c - 0.715 * s,
                0.072 - 0.072 * c + 0.928 * s,
            ],
            [
                0.213 - 0.213 * c + 0.143 * s,
                0.715 + 0.285 * c + 0.140 * s,
                0.072 - 0.072 * c - 0.283 * s,
            ],
            [
                0.213 - 0.213 * c - 0.787 * s,
                0.715 - 0.715 * c + 0.715 * s,
                0.072 + 0.928 * c + 0.072 * s,
            ],
        ],
        dtype=np.float32,
    )
    sat = np.tile(np.array([0.213, 0.715, 0.072], dtype=np.float32), (3, 1))
    sat = sat * (1 - saturation) + np.eye(3, dtype=np.float32) * saturation
    return rotate, sat


def composite_reference(destination, source, opacity, hue, saturation, mode):
    """Compose matching uint8 RGBA regions in row chunks to bound scratch memory."""
    rotate, sat = (
        color_matrix(hue, saturation) if hue % 360 or saturation != 1 else (None, None)
    )
    for row in range(0, len(destination), 128):
        target = destination[row : row + 128]
        bottom = target.astype(np.float32) / 255
        top = source[row : row + 128].astype(np.float32) / 255
        cb, ab = bottom[..., :3], bottom[..., 3:4]
        cs, alpha = top[..., :3], top[..., 3:4] * opacity
        if hue % 360:
            cs = np.clip(cs @ rotate.T, 0, 1)
        if saturation != 1:
            cs = np.clip(cs @ sat.T, 0, 1)
        if mode == "normal":
            blended = cs
        elif mode == "lighten":
            blended = np.maximum(cb, cs)
        elif mode == "screen":
            blended = 1 - (1 - cb) * (1 - cs)
        elif mode == "multiply":
            blended = cb * cs
        else:  # Validated add mode
            blended = np.minimum(1, cb + cs)
        ao = alpha + ab * (1 - alpha)
        premult = alpha * (1 - ab) * cs + alpha * ab * blended + (1 - alpha) * ab * cb
        rgb = np.divide(premult, ao, out=np.zeros_like(premult), where=ao > 0)
        target[:] = np.rint(
            np.clip(np.concatenate((rgb, ao), axis=2), 0, 1) * 255
        ).astype(np.uint8)


def composite(destination, source, opacity, hue, saturation, mode):
    """Exact normal source-over shortcuts; retain the reference for other cases."""
    if mode != "normal" or hue % 360 or saturation != 1:
        return composite_reference(destination, source, opacity, hue, saturation, mode)
    for row in range(0, len(destination), 128):
        target, overlay = destination[row : row + 128], source[row : row + 128]
        if opacity == 1 and np.all(overlay[..., 3] == 255):
            target[:] = overlay
        elif np.all(target[..., 3] == 255):
            alpha = overlay[..., 3:4].astype(np.float32) / 255 * opacity
            rgb = alpha * (overlay[..., :3].astype(np.float32) / 255)
            rgb += (1 - alpha) * (target[..., :3].astype(np.float32) / 255)
            target[..., :3] = np.rint(np.clip(rgb, 0, 1) * 255).astype(np.uint8)
            # Opaque destination remains opaque, including fractional source alpha.
        else:
            composite_reference(target, overlay, opacity, hue, saturation, mode)


@dataclass(frozen=True, slots=True)
class LayerFootprint:
    """Validate group budgets without allocating an unused blank RGBA raster."""

    width: int
    height: int

    @property
    def size(self):
        return self.width, self.height


def sampled_geometry_layers(nodes, progress, canvas):
    """Sample logical anchors at the same pose as the actual raster plan."""
    result = []
    for layer in nodes:
        node = (
            sample_layer(layer, progress, {"width": canvas[0], "height": canvas[1]})
            if layer.get("animate")
            else deepcopy(layer)
        )
        if "group" in node:
            g = node["group"]
            g["layers"] = sampled_geometry_layers(
                g["layers"], progress, (g["width"], g["height"])
            )
        result.append(node)
    return result


class SceneRenderer:
    """One worker-owned cache per scene; reuse output for unchanged inputs."""

    def __init__(
        self,
        root: Path,
        directory: Path,
        *,
        output_format="png",
        png_compression=6,
        quality=90,
        jpeg_background="#000000",
        webp_lossless=True,
        output_sizes=None,
        cache_max_bytes=DEFAULT_CACHE_BYTES,
        cache_max_entries=DEFAULT_CACHE_ENTRIES,
        reuse_cache_max_bytes=None,
        dirty_rendering=True,
        render_at_output_resolution=False,
        prefix_reuse=True,
        still_preview=False,
        preview_frame=None,
        svg_pick=None,
    ):
        self.svg_pick = deepcopy(svg_pick)
        self.still_preview = bool(still_preview)
        self.explicit_pose = preview_frame is not None
        if self.explicit_pose and (
            type(preview_frame) is not int or not 0 <= preview_frame < 120
        ):
            raise ValueError("Preview frame must be an integer from 0 to 119")
        if self.explicit_pose and not self.still_preview:
            raise ValueError("Selected frame requires still preview")
        self.preview_frame = preview_frame or 0
        self.output_format = output_format
        self.png_compression = int(png_compression)
        self.quality = int(quality)
        self.jpeg_background = jpeg_background
        self.webp_lossless = webp_lossless
        self.output_sizes = dict(output_sizes or {})
        self.render_at_output_resolution = bool(render_at_output_resolution)
        self.root = root
        self.directory = directory
        self._key = None
        self._frame = None
        self._cache = RenderCache(cache_max_bytes, cache_max_entries)
        reuse_limit = (
            (DEFAULT_REUSE_CACHE_BYTES if cache_max_bytes else 0)
            if reuse_cache_max_bytes is None
            else reuse_cache_max_bytes
        )
        self._reuse = RenderCache(reuse_limit, 128, kinds=REUSE_KINDS)
        self._previous_packets = {}
        self._packets = {}
        self._allow_previous = False
        self._prefix_enabled = bool(prefix_reuse)
        self._dirty_enabled = bool(dirty_rendering)
        self._dirty_anchor = None
        self._timings = {}
        self._asset_bytes_read = 0

    def render(self, scene: dict, force: bool = False) -> RenderedFrame:
        """Never retain temporary packet aliases from a successful or failed build."""
        try:
            return self._render(scene, force)
        finally:
            self._packets.clear()

    def _render(self, scene: dict, force: bool = False) -> RenderedFrame:
        """Resolve assets, skip unchanged snapshots, then composite visible layers."""
        started = perf_counter()
        self._cache.reset_counters()
        self._reuse.reset_counters()
        self._packets = {}
        self._allow_previous = not force and self._reuse.max_bytes > 0
        self._dirty_metrics = {
            "dirty_frames": 0,
            "dirty_empty_frames": 0,
            "dirty_pixels": 0,
            "full_frames": 0,
            "full_pixels": 0,
            "dirty_fallbacks": {},
        }
        if force:
            self._cache.clear()
            self._reuse.clear()
            self._dirty_anchor = None
        self._timings = dict.fromkeys(
            (
                "metadata_time",
                "asset_time",
                "composition_time",
                "resize_time",
                "encode_time",
                "reuse_time",
            ),
            0.0,
        )
        self._asset_bytes_read = 0
        prefix_metrics = dict.fromkeys(
            ("prefix_builds", "prefix_pixels", "prefix_reused_pixels"), 0
        )
        scene_size = (scene["canvas"]["width"], scene["canvas"]["height"])
        if scene_size[0] * scene_size[1] > MAX_PIXELS:
            raise ValueError("Canvas exceeds 16 megapixels")
        sizes = {
            domain: output_size(requested, scene_size)
            for domain, requested in (self.output_sizes or {"image": (0, 0)}).items()
        }
        scene, projection = project_scene(
            scene, sizes, self.render_at_output_resolution
        )
        if any(
            "animated_source" in layer or "svg_elements" in layer
            for layer, _ in walk_layers(scene["layers"])
        ):
            scene = deepcopy(scene)  # Imported sequences never mutate HA's snapshot.
        packs = IconPackLoader(self.root, scene.get("icon_packs", {}))
        pack_icons = {}
        prepared, stats = [], {}
        total_bytes = 0
        references = 0
        all_layers = list(walk_layers(scene["layers"], scene["canvas"]))
        for layer, parent_canvas in all_layers:
            paths = []
            if "icon" in layer and not layer["icon"].startswith("mdi:"):
                try:
                    pack_icons[layer["id"]] = packs.resolve(layer["icon"])
                except (OSError, ValueError) as err:
                    raise ValueError(f"Layer '{layer['id']}': {err}") from err
            font = layer.get("text_style", {}).get("font")
            if font:
                font_path = asset_path(self.root, self.directory, font)
                stat = font_path.stat()
                if stat.st_size > 8 * 1024 * 1024:
                    raise ValueError("Text font exceeds 8 MiB")
                if font_path not in stats:
                    total_bytes += stat.st_size
                    stats[font_path] = (
                        stat.st_mtime_ns,
                        stat.st_ctime_ns,
                        stat.st_size,
                    )
            for index, source in enumerate(
                layer.get(
                    "frames",
                    [layer.get("source", layer.get("animated_source"))]
                    if "source" in layer or "animated_source" in layer
                    else [],
                )
            ):
                references += 1
                if references > 256:
                    raise ValueError("Scene exceeds 256 source image references")
                try:
                    path = asset_path(self.root, self.directory, source)
                except (OSError, ValueError) as err:
                    raise ValueError(
                        f"Layer '{layer['id']}', picture {index + 1}: {err}"
                    ) from err
                if path not in stats:
                    stat = path.stat()
                    total_bytes += stat.st_size
                    if stat.st_size > MAX_FILE_BYTES or total_bytes > 128 * 1024 * 1024:
                        raise ValueError(
                            "Image byte budget exceeded (32 MiB/file, 128 MiB/scene)"
                        )
                    stats[path] = (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)
                paths.append((path, *stats[path]))
            prepared.append((layer, paths, parent_canvas))
        for path, stamp in packs.stats.items():
            if path not in stats:
                total_bytes += stamp[2]
                stats[path] = stamp
        if total_bytes > 128 * 1024 * 1024:
            raise ValueError("Scene asset byte budget exceeded")
        key = fingerprint(
            (
                scene,
                stats,
                self.output_format,
                self.png_compression,
                self.quality,
                self.jpeg_background,
                self.webp_lossless,
                self.output_sizes,
                self.render_at_output_resolution,
                scene_size,
            )
        )
        if not force and key == self._key and self._frame is not None:
            return self._frame
        canvas = scene["canvas"]
        width, height = canvas["width"], canvas["height"]
        if width * height > MAX_PIXELS:
            raise ValueError("Canvas exceeds 16 megapixels")
        if (
            any(is_dynamic(layer) for layer in scene["layers"])
            and "animation" not in scene
        ):
            raise ValueError("Animated layers require scene animation settings")
        animation = (
            scene.get("animation")
            if any(is_dynamic(layer) for layer in scene["layers"])
            else None
        )
        full_timing = durations(animation) if animation else ()
        if self.still_preview and self.preview_frame >= (len(full_timing) or 1):
            raise ValueError("Preview frame outside scene timeline")
        timing = full_timing
        if self.still_preview:
            timing = timing[self.preview_frame : self.preview_frame + 1]

        def sample_progress(index):
            if not animation:
                return 0
            actual = self.preview_frame if self.still_preview else index
            return actual / (
                len(full_timing) if animation["loop"] else max(1, len(full_timing) - 1)
            )

        if animation:
            count = len(full_timing) if self.explicit_pose else len(timing)
            if (
                width * height * count > MAX_ANIMATION_PIXELS
                or sum(w * h for w, h in set(sizes.values())) * count
                > MAX_ANIMATION_PIXELS
            ):
                raise ValueError(
                    "Animation exceeds 64 megapixels across frames; "
                    "reduce canvas, output size, fps or duration"
                )
        self._timings["metadata_time"] = perf_counter() - started
        asset_started = perf_counter()
        imported, containers, svg_keys = {}, {}, {}
        total_pixels = 0
        actual_bytes = packs.bytes_read
        self._asset_bytes_read += packs.bytes_read
        for layer, paths, parent in prepared:
            if (
                "svg_elements" in layer
                or self.svg_pick
                and layer["id"] == self.svg_pick["layer"]
            ):
                item = paths[0]
                if item[0].suffix.lower() != ".svg":
                    raise ValueError("svg_elements requires a .svg source file")
                dynamic_svg = any(
                    v.get("animate") for v in layer.get("svg_elements", {}).values()
                )
                phases = (
                    tuple(sample_progress(i) for i in range(len(timing)))
                    if dynamic_svg
                    else (0,)
                )
                requested = layer["layout"]["width"]
                width_track = layer.get("animate", {}).get("width")
                target_width = (
                    max(
                        coordinate(value, parent["width"])
                        for value in track_values(width_track)
                    )
                    if width_track
                    else None
                    if requested == "auto"
                    else coordinate(requested, parent["width"])
                )
                variant_key = fingerprint(
                    (
                        "svg_elements",
                        item,
                        layer.get("svg_elements", {}),
                        phases,
                        target_width,
                        self.svg_pick,
                    )
                )
                try:
                    cached = self._cache.get("asset", variant_key)
                    if cached is None:
                        with item[0].open("rb") as stream:
                            raw = stream.read(
                                min(2 * 1024 * 1024, 128 * 1024 * 1024 - actual_bytes)
                                + 1
                            )
                        if len(raw) > min(
                            2 * 1024 * 1024, 128 * 1024 * 1024 - actual_bytes
                        ):
                            raise ValueError("SVG exceeds byte budget")
                        images = render_elements(
                            raw,
                            layer.get("svg_elements", {}),
                            phases,
                            target_width,
                            128_000_000 - total_pixels,
                            **(
                                {"pick_palette": self.svg_pick["palette"]}
                                if self.svg_pick
                                and layer["id"] == self.svg_pick["layer"]
                                else {}
                            ),
                        )
                        cached = (images, len(raw))
                        self._asset_bytes_read += len(raw)
                        self._cache.put(
                            "asset",
                            variant_key,
                            cached,
                            sum(im.width * im.height * 4 for im in images),
                        )
                    images, byte_count = cached
                    area = sum(im.width * im.height for im in images)
                    if self.explicit_pose and dynamic_svg:
                        # Charge the same full-timeline SVG source-pixel budget
                        # even though the isolated preview rasterizes one pose.
                        area *= len(full_timing)
                    if (
                        area > 128_000_000 - total_pixels
                        or byte_count > 128 * 1024 * 1024 - actual_bytes
                    ):
                        raise ValueError("SVG samples exceed scene budgets")
                    actual_bytes += byte_count
                    total_pixels += area
                    imported[layer["id"]] = images
                    svg_keys[layer["id"]] = variant_key
                    if dynamic_svg:
                        layer["frames"] = [layer["source"]] * len(images)
                    del images, cached
                except (OSError, ValueError) as err:
                    raise ValueError(f"Layer '{layer['id']}': {err}") from err
                continue
            if "animated_source" not in layer:
                continue
            item = paths[0]
            import_key = fingerprint(("animated_source", item))
            if import_key not in containers:
                try:
                    cached = self._cache.get("asset", import_key)
                    if cached is None:
                        cached = load_animation(
                            item[0],
                            128 * 1024 * 1024 - actual_bytes,
                            128_000_000 - total_pixels,
                        )
                        self._asset_bytes_read += cached[2]
                        self._cache.put(
                            "asset",
                            import_key,
                            cached,
                            sum(im.width * im.height * 4 for im in cached[0]),
                        )
                    frames, holds, byte_count = cached
                    area = sum(im.width * im.height for im in frames)
                    if (
                        area > 128_000_000 - total_pixels
                        or byte_count > 128 * 1024 * 1024 - actual_bytes
                    ):
                        raise ValueError("Cached animated source exceeds scene budgets")
                    total_pixels += area
                    actual_bytes += byte_count
                    containers[import_key] = cached
                    cached = None
                except (OSError, ValueError) as err:
                    raise ValueError(f"Layer '{layer['id']}': {err}") from err
            frames, holds, _ = containers[import_key]
            references += len(frames) - 1
            if references > 256:
                raise ValueError("Scene exceeds 256 expanded source references")
            imported[layer["id"]] = frames
            layer["frames"] = [layer["animated_source"]] * len(frames)
            layer.setdefault("sequence", {}).setdefault("durations", list(holds))
            del frames, holds
        background = ImageColor.getcolor(canvas["background"], "RGBA")
        pixels = None  # Allocate only when a sample actually needs composition.
        selections = {
            layer["id"]: (
                (
                    (sequence_indices(layer, full_timing)[self.preview_frame],)
                    if self.explicit_pose
                    else (
                        len(layer["frames"]) - 1
                        if layer.get("sequence", {}).get("reverse")
                        else 0,
                    )
                )
                if self.still_preview
                else sequence_indices(layer, timing)
            )
            for layer, _ in all_layers
            if "frames" in layer
        }
        decoded, image_cache, decoded_keys = [], {}, {}
        for layer, paths, parent_canvas in prepared:
            parent_width = parent_canvas["width"]
            images = []
            auto_width = None
            native_size = None
            keys = []
            if layer["id"] in imported:
                paths = paths * len(imported[layer["id"]])
            for index, item in enumerate(paths or [None]):
                try:
                    if item is None:
                        if "group" in layer:
                            group = layer["group"]
                            image = LayerFootprint(group["width"], group["height"])
                            content_key = None
                        else:
                            style = next(
                                layer[k]
                                for k in ("icon_style", "text_style", "shape_style")
                                if k in layer
                            )
                            font = style.get("font") if "text" in layer else None
                            font_path = (
                                asset_path(self.root, self.directory, font)
                                if font
                                else None
                            )
                            content_key = fingerprint(
                                (
                                    [
                                        (k, layer[k])
                                        for k in ("icon", "text", "shape")
                                        if k in layer
                                    ],
                                    style,
                                    font_path,
                                    stats.get(font_path),
                                    pack_icons.get(layer["id"]),
                                )
                            )
                            image = self._cache.get("layer", content_key)
                            if image is None:
                                if "icon" in layer:
                                    image = render_icon(
                                        layer["icon"],
                                        style,
                                        svg=pack_icons.get(layer["id"]),
                                    )
                                elif "text" in layer:
                                    image = render_text(
                                        layer["text"],
                                        style,
                                        self.root,
                                        self.directory,
                                        font_loader=self._text_font,
                                    )
                                else:
                                    image = render_shape(layer["shape"], style)
                                self._cache.put(
                                    "layer",
                                    content_key,
                                    image,
                                    image.width * image.height * 4,
                                )
                        total_pixels += image.width * image.height
                    elif layer["id"] in imported:
                        image = imported[layer["id"]][index]
                        content_key = fingerprint(
                            ("animated_source", item, index, svg_keys.get(layer["id"]))
                        )
                    else:
                        path = item[0]
                        svg_width = None
                        if path.suffix.lower() == ".svg":
                            track = layer.get("animate", {}).get("width")
                            requested = layer["layout"]["width"]
                            if track:
                                svg_width = max(
                                    coordinate(value, parent_width)
                                    for value in track_values(track)
                                )
                            elif requested != "auto":
                                svg_width = coordinate(requested, parent_width)
                        cache_key = (path, svg_width)
                        content_key = fingerprint((item, svg_width))
                        if cache_key not in image_cache:
                            cached = self._cache.get("asset", content_key)
                            if cached is None:
                                cached = self._load_raster(
                                    path,
                                    128 * 1024 * 1024 - actual_bytes,
                                    128_000_000 - total_pixels,
                                    svg_width,
                                )
                                self._asset_bytes_read += cached[1]
                                self._cache.put(
                                    "asset",
                                    content_key,
                                    cached,
                                    cached[0].width * cached[0].height * 4,
                                )
                            image, read_bytes = cached
                            if read_bytes > 128 * 1024 * 1024 - actual_bytes:
                                raise ValueError(
                                    "Cached source exceeds scene byte budget"
                                )
                            if image.width * image.height > min(
                                MAX_PIXELS, 128_000_000 - total_pixels
                            ):
                                raise ValueError(
                                    "Cached source exceeds scene pixel budget"
                                )
                            image_cache[cache_key] = image
                            total_pixels += image.width * image.height
                            actual_bytes += read_bytes
                        image = image_cache[cache_key]
                    if native_size is not None and image.size != native_size:
                        raise ValueError(
                            "Sequence pictures must have matching dimensions; "
                            "pad them to a common canvas"
                        )
                    native_size = image.size
                    auto_scale = projection.source_auto.get(layer["id"])
                    if auto_scale is not None and not layer.get("animate", {}).get(
                        "width"
                    ):
                        if image.width > 4096 or image.height > 4096:
                            raise ValueError(
                                "Native auto-sized source exceeds 4096 pixels per side"
                            )
                        auto_width = max(1, round(image.width * auto_scale))
                    width_track = layer.get("animate", {}).get("width")
                    requested_width = (
                        max(
                            coordinate(value, parent_width)
                            for value in track_values(width_track)
                        )
                        if width_track
                        else auto_width
                        if auto_width is not None
                        else layer["layout"]["width"]
                    )
                    new_width = (
                        image.width
                        if requested_width == "auto"
                        else round(coordinate(requested_width, parent_width))
                    )
                    new_height = max(1, round(image.height * new_width / image.width))
                    if (
                        not 1 <= new_width <= 4096
                        or new_height > 4096
                        or new_width * new_height > MAX_PIXELS
                    ):
                        raise ValueError("Resized layer exceeds dimension/pixel limits")
                    total_pixels += new_width * new_height
                    if total_pixels > 128_000_000:
                        raise ValueError(
                            "Source and resized layers exceed 128 megapixels"
                        )
                    if not width_track and image.size != (new_width, new_height):
                        if "group" in layer:
                            image = LayerFootprint(new_width, new_height)
                        else:
                            image, content_key = self._transform(
                                image, content_key, (new_width, new_height)
                            )
                    images.append(image)
                    keys.append(content_key)
                except (OSError, ValueError) as err:
                    raise ValueError(
                        f"Layer '{layer['id']}', picture {index + 1}: {err}"
                    ) from err
            if auto_width is not None:
                layer["layout"]["width"] = auto_width
            decoded.append((layer, tuple(images)))
            decoded_keys[layer["id"]] = tuple(keys)
        imported.clear()
        containers.clear()
        image_cache.clear()  # Release originals already replaced by resized rasters.
        decoded_by_id = {layer["id"]: images for layer, images in decoded}
        static_groups = {}
        group_keys, node_keys = {}, {}
        for layer, parent in reversed(all_layers):
            group = layer.get("group")
            if group is not None:
                group_keys[layer["id"]] = fingerprint(
                    (
                        group["width"],
                        group["height"],
                        [node_keys[c["id"]] for c in group["layers"]],
                    )
                )
            node_keys[layer["id"]] = fingerprint(
                (
                    {k: v for k, v in layer.items() if k not in ("id", "group")},
                    decoded_keys[layer["id"]],
                    group_keys.get(layer["id"]),
                )
            )
        self._timings["asset_time"] = perf_counter() - asset_started

        dynamic_nodes = {layer["id"]: is_dynamic(layer) for layer, _ in all_layers}
        static_plans = {}

        # Sampling determines keys from actual poses and selected source pictures,
        # not frame indices, template metadata or the unsampled track descriptions.
        def make_plan(progress, frame_index):
            plan = {}

            def node(layer, parent_size):
                cached = static_plans.get(layer["id"])
                if cached is not None:
                    plan.update(cached[1])
                    return cached[0]
                props = {
                    k: layer[k]
                    for k in (
                        "opacity",
                        "rotation",
                        "hue",
                        "saturation",
                        "blend_mode",
                        "layout",
                    )
                }
                if layer.get("animate"):
                    props["animate"] = layer["animate"]
                    props = sample_layer(
                        props,
                        progress,
                        {"width": parent_size[0], "height": parent_size[1]},
                    )
                if "group" in layer:
                    group = layer["group"]
                    native = (group["width"], group["height"])
                    children = [node(child, native) for child in group["layers"]]
                    content_key = fingerprint(("group", native, children))
                    selected = None
                else:
                    selected = (
                        selections[layer["id"]][frame_index] if "frames" in layer else 0
                    )
                    native = decoded_by_id[layer["id"]][selected].size
                    content_key = decoded_keys[layer["id"]][selected]
                geometry = self._geometry(parent_size, props, native)
                plan[layer["id"]] = (geometry, selected, content_key)
                signature = fingerprint((content_key, geometry))
                if not dynamic_nodes[layer["id"]]:
                    static_plans[layer["id"]] = (
                        signature,
                        {
                            child["id"]: plan[child["id"]]
                            for child, _ in walk_layers([layer])
                        },
                    )
                return signature

            root_keys = [node(layer, (width, height)) for layer in scene["layers"]]
            return plan, fingerprint((canvas, root_keys))

        def draw_node(target, layer, plan, origin=(0, 0)):
            geometry, selected, image_key = plan[layer["id"]]
            if "group" in layer:
                group = layer["group"]
                cacheable = not any(
                    dynamic_nodes[child["id"]] for child in group["layers"]
                )
                image = static_groups.get(layer["id"]) if cacheable else None
                if image is None:
                    image = (
                        self._cache.get("group", group_keys[layer["id"]])
                        if cacheable
                        else self._reuse.get("group_frame", image_key)
                    )
                if image is None:
                    group_pixels = np.zeros(
                        (group["height"], group["width"], 4), dtype=np.uint8
                    )
                    for child in group["layers"]:
                        draw_node(group_pixels, child, plan)
                    image = Image.fromarray(group_pixels)
                    if cacheable:
                        self._cache.put(
                            "group",
                            group_keys[layer["id"]],
                            image,
                            image.width * image.height * 4,
                        )
                    elif image.width * image.height * 4 <= 2 * 1024 * 1024:
                        self._reuse.put(
                            "group_frame",
                            image_key,
                            image,
                            image.width * image.height * 4,
                        )
                if cacheable:
                    static_groups[layer["id"]] = image
                else:
                    image_key = None
            else:
                image = decoded_by_id[layer["id"]][selected]
            if origin != (0, 0):
                geometry = (
                    *geometry[:3],
                    geometry[3] - origin[0],
                    geometry[4] - origin[1],
                    *geometry[5:],
                )
            self._compose(target, layer, image, image_key, geometry)

        flat_decoded = decoded
        decoded = scene["layers"]
        # Static prefix is composited once; static layers above animated ones stay
        # in draw order and are recomposited without decoding their assets again.
        split = next(
            (i for i, layer in enumerate(decoded) if is_dynamic(layer)),
            len(decoded),
        )
        if animation:
            work = 0
            suffix_ids = {node["id"] for node, _ in walk_layers(decoded[split:])}
            parents = {node["id"]: parent for node, parent in all_layers}
            for layer, images in flat_decoded:
                if layer["id"] not in suffix_ids:
                    continue
                image = images[0]
                parent = parents[layer["id"]]
                if "group" in layer:
                    work += layer["group"]["width"] * layer["group"]["height"]
                sample_layer(layer, 0, parent)
                sample_layer(layer, 1, parent)
                width_track = layer.get("animate", {}).get("width")
                side = (
                    max(
                        coordinate(value, parent["width"])
                        for value in track_values(width_track)
                    )
                    if width_track
                    else image.width
                )
                if side > 4096 or side * image.height / image.width > 4096:
                    raise ValueError(
                        "Animation width track exceeds resized image limits"
                    )
                work += round(side) * max(1, round(side * image.height / image.width))
            if (
                work * (len(full_timing) if self.explicit_pose else len(timing))
                > 256_000_000
            ):
                raise ValueError("Animation layer work exceeds 256 megapixels")
        del flat_decoded
        for layer, _ in all_layers:
            if "group" in layer:
                decoded_by_id.pop(layer["id"], None)
        compose_started = perf_counter()
        plans, frame_keys = [], []
        for i in range(len(timing) if animation else 1):
            progress = sample_progress(i)
            plan, frame_key = make_plan(progress, i)
            plans.append(plan)
            frame_keys.append(frame_key)
        self._timings["composition_time"] += perf_counter() - compose_started
        # A partial clip of huge native frames would thrash the LRU. Admit native
        # frames only when all distinct samples can fit within half the reuse cap.
        keep_frames = width * height * 4 * len(set(frame_keys)) <= min(
            8 * 1024 * 1024, self._reuse.max_bytes // 2
        )
        dirty_capacity = self._reuse.max_bytes > 0 and width * height * 4 <= min(
            8 * 1024 * 1024, self._reuse.max_bytes // 2
        )
        dirty_eligible = self._dirty_enabled and dirty_capacity
        prefix_ready = False
        prefix_cacheable = (
            self._prefix_enabled
            and animation is not None
            and split > 0
            and self._reuse.max_entries > 0
            and dirty_capacity
        )
        prefix_key = (
            fingerprint(
                ("prefix", canvas, [plans[0][layer["id"]] for layer in decoded[:split]])
            )
            if prefix_cacheable
            else None
        )
        current_native_key, current_native, current_state = None, None, None
        current_output_index, current_outputs = None, {}
        snapshots, bounds_memo = {}, {}

        def root_state(index):
            if index not in snapshots:
                roots = []
                positive_alpha = background[3] > 0
                safe_target = positive_alpha or background[:3] == (0, 0, 0)
                for layer in decoded:
                    geometry, selected, content = plans[index][layer["id"]]
                    memo_key = (
                        layer["id"],
                        geometry,
                        selected,
                        safe_target,
                        positive_alpha,
                    )
                    if memo_key not in bounds_memo:
                        w, h, angle, x, y, opacity, *_ = geometry
                        box, proves_opaque = None, False
                        if (
                            opacity
                            and x < width
                            and y < height
                            and x + w > 0
                            and y + h > 0
                        ):
                            visible = (0, 0, w, h)
                            candidate = (
                                not positive_alpha
                                and opacity == 1
                                and x <= 0
                                and y <= 0
                                and x + w >= width
                                and y + h >= height
                            )
                            measure = "group" not in layer and (
                                safe_target or candidate
                            )
                            if measure:
                                image = decoded_by_id[layer["id"]][selected]
                                # Large uncached variants use conservative coverage.
                                measure = not (
                                    w * h * 4 > 2 * 1024 * 1024
                                    and (angle or image.size != (w, h))
                                )
                            if measure:
                                bound_key = fingerprint(
                                    ("bounds", content, w, h, angle)
                                )
                                alpha_info = self._cache.get("bounds", bound_key)
                                if alpha_info is None:
                                    image, _ = self._transform(
                                        image,
                                        content,
                                        (w, h),
                                        angle,
                                        animated=bool(layer.get("animate")),
                                    )
                                    alpha = image.getchannel("A")
                                    alpha_info = (
                                        alpha.getbbox() or (0, 0, 0, 0),
                                        alpha.getextrema()[0] == 255,
                                    )
                                    self._cache.put("bounds", bound_key, alpha_info, 32)
                                proves_opaque = candidate and alpha_info[1]
                                if safe_target or proves_opaque:
                                    visible = alpha_info[0]
                            if visible[2] > visible[0] and visible[3] > visible[1]:
                                clipped = (
                                    max(0, x + visible[0]),
                                    max(0, y + visible[1]),
                                    min(width, x + visible[2]),
                                    min(height, y + visible[3]),
                                )
                                if clipped[2] > clipped[0] and clipped[3] > clipped[1]:
                                    box = clipped
                        bounds_memo[memo_key] = (box, proves_opaque)
                    box, proves_opaque = bounds_memo[memo_key]
                    roots.append(
                        RootState(layer["id"], fingerprint((content, geometry)), box)
                    )
                    if proves_opaque:
                        positive_alpha = safe_target = True
                    elif (
                        not positive_alpha
                        and box is not None
                        and 0 < geometry[5] <= 0.5
                    ):
                        # Fractional alpha may round to zero while RGB remains
                        # nonzero. Later transparent pixels can clear that RGB.
                        safe_target = False
                snapshots[index] = CanvasState(
                    (width, height), background, tuple(roots)
                )
            return snapshots[index]

        def ensure_prefix():
            nonlocal prefix_ready, pixels
            if prefix_ready:
                return
            pixels = self._reuse.get("prefix", prefix_key) if prefix_cacheable else None
            if pixels is None:
                pixels = np.empty((height, width, 4), dtype=np.uint8)
                pixels[:] = background
                for layer in decoded[:split]:
                    draw_node(pixels, layer, plans[0])
                if animation and split > 0:
                    prefix_metrics["prefix_builds"] += 1
                    prefix_metrics["prefix_pixels"] += width * height
                if prefix_cacheable:
                    # Samples and patches copy before drawing. Keep at most one
                    # immutable backdrop inside the existing accounted reuse LRU.
                    pixels.flags.writeable = False
                    self._reuse.discard_kind("prefix")
                    self._reuse.put("prefix", prefix_key, pixels, pixels.nbytes)
            else:
                prefix_metrics["prefix_reused_pixels"] += width * height
            prefix_ready = True
            for prefix_layer, _ in walk_layers(decoded[:split]):
                decoded_by_id.pop(prefix_layer["id"], None)
                static_groups.pop(prefix_layer["id"], None)

        def frame_image(index):
            nonlocal current_native_key, current_native, current_state
            started = perf_counter()
            try:
                if (
                    current_native_key == frame_keys[index]
                    and current_native is not None
                ):
                    return current_native
                state = root_state(index) if dirty_eligible else None
                image = (
                    self._reuse.get("frame", frame_keys[index]) if keep_frames else None
                )
                if image is None:
                    base, previous = current_native, current_state
                    if (
                        base is None
                        and state is not None
                        and self._dirty_anchor is not None
                    ):
                        kind, anchor_key, previous = self._dirty_anchor
                        base = self._reuse.get(kind, anchor_key)
                    reason, region = (
                        (
                            "disabled"
                            if not self._dirty_enabled
                            else "budget"
                            if not dirty_capacity
                            else "baseline_missing"
                        ),
                        None,
                    )
                    if state is not None and base is not None and previous is not None:
                        region, reason = dirty_region(previous, state)
                        if region is not None and region[2] > region[0]:
                            # NumPy matrix kernels may round differently at a new
                            # row width. Retain full-root filtering for exact pixels.
                            patch_start = split if animation else 0
                            for layer, root in zip(
                                decoded[patch_start:],
                                state.layers[patch_start:],
                                strict=True,
                            ):
                                geo = plans[index][layer["id"]][0]
                                if intersects(root.bounds, region) and (
                                    geo[6] % 360 or geo[7] != 1
                                ):
                                    region, reason = None, "root_filter"
                                    break
                    if region is not None:
                        left, top, right, bottom = region
                        area = (right - left) * (bottom - top)
                        if area == 0:
                            image = base
                            self._dirty_metrics["dirty_empty_frames"] += 1
                        else:
                            if animation:
                                ensure_prefix()
                                patch = pixels[top:bottom, left:right].copy()
                                layers = list(
                                    zip(
                                        decoded[split:],
                                        state.layers[split:],
                                        strict=True,
                                    )
                                )
                            else:
                                patch = np.empty(
                                    (bottom - top, right - left, 4), dtype=np.uint8
                                )
                                patch[:] = background
                                layers = list(zip(decoded, state.layers, strict=True))
                            for layer, root in layers:
                                if intersects(root.bounds, region):
                                    draw_node(patch, layer, plans[index], (left, top))
                            image = base.copy()
                            # Replacement, not alpha blending: patch already holds
                            # the complete recomposed RGBA result for this region.
                            image.paste(Image.fromarray(patch), (left, top))
                        self._dirty_metrics["dirty_frames"] += 1
                        self._dirty_metrics["dirty_pixels"] += area
                    else:
                        fallbacks = self._dirty_metrics["dirty_fallbacks"]
                        fallbacks[reason] = fallbacks.get(reason, 0) + 1
                        ensure_prefix()
                        frame_pixels = pixels.copy() if animation else pixels
                        for layer in decoded[split:]:
                            draw_node(frame_pixels, layer, plans[index])
                        image = Image.fromarray(frame_pixels)
                        self._dirty_metrics["full_frames"] += 1
                        self._dirty_metrics["full_pixels"] += width * height
                    if keep_frames:
                        self._reuse.put(
                            "frame", frame_keys[index], image, width * height * 4
                        )
                current_native_key, current_native, current_state = (
                    frame_keys[index],
                    image,
                    state,
                )
                return image
            finally:
                self._timings["composition_time"] += perf_counter() - started

        def output_image(index, size):
            nonlocal current_output_index, current_outputs
            if current_output_index != index:
                current_output_index, current_outputs = index, {}
            if size not in current_outputs:
                current_outputs[size] = self._resize_output(frame_image(index), size)
            return current_outputs[size]

        pixel_keys = {}

        def output_pixels(index, size, image):
            lookup = (frame_keys[index], size)
            if lookup not in pixel_keys:
                started = perf_counter()
                pixel_keys[lookup] = pixel_fingerprint(image)
                self._timings["reuse_time"] += perf_counter() - started
            return pixel_keys[lookup]

        def encoded_frame(index, size, format_name):
            key = self._encoding_key(frame_keys[index], size, format_name)
            packet = self._packet_get("encoded", key)
            if packet is None:
                resized = output_image(index, size)
                if self._reuse.max_bytes == 0:
                    packet = self._encode(resized, format_name)
                    self._packet_put("encoded", key, packet)
                    return packet
                pixel_key = self._encoding_key(
                    output_pixels(index, size, resized), size, format_name
                )
                packet = self._packet_get("encoded", pixel_key)
                if packet is None:
                    packet = self._encode(resized, format_name)
                self._packet_put("encoded", pixel_key, packet)
            self._packet_put("encoded", key, packet)
            return packet

        if not animation or self.still_preview:
            outputs, types = {}, {}
            for domain, size in sizes.items():
                format_name = (
                    "jpeg"
                    if domain == "camera" and "animation" in scene
                    else self.output_format
                )
                outputs[domain] = encoded_frame(0, size, format_name)
                types[domain] = CONTENT_TYPES[format_name]
            frame = RenderedFrame(
                next(iter(outputs.values())),
                datetime.now(UTC),
                next(iter(types.values())),
                outputs=outputs,
                output_content_types=types,
            )
        else:
            camera_frames = []
            encoded_bytes = 0
            outputs, types = {}, {}

            def clip_signature(kind, keys):
                runs = []
                for sample_key, hold in zip(keys, timing, strict=True):
                    if runs and runs[-1][0] == sample_key:
                        runs[-1] = (sample_key, runs[-1][1] + hold)
                    else:
                        runs.append((sample_key, hold))
                return fingerprint(
                    (
                        kind,
                        runs,
                        sizes.get("image"),
                        animation["loop"],
                        self.quality,
                        self.webp_lossless,
                    )
                )

            clip_key = clip_signature("clip", frame_keys)
            clip = self._packet_get("clip", clip_key) if "image" in sizes else None
            image_frames = []
            # A repeated semantic sample may share its resized image within a clip.
            resized_images = {}
            for i in range(len(timing)):
                if "image" in sizes and clip is None:
                    image_key = (frame_keys[i], sizes["image"])
                    if image_key not in resized_images:
                        resized_images[image_key] = output_image(i, sizes["image"])
                    else:
                        current_output_index = i
                        current_outputs = {sizes["image"]: resized_images[image_key]}
                    image_frames.append(resized_images[image_key])
                if "camera" in sizes:
                    packet = encoded_frame(i, sizes["camera"], "jpeg")
                    camera_frames.append(packet)
                    encoded_bytes += len(packet)
                if encoded_bytes > MAX_ANIMATION_BYTES:
                    raise ValueError("Animation exceeds 64 MiB encoded cache budget")
            if "image" in sizes:
                if clip is None:
                    pixel_clip_key = None
                    if self._reuse.max_bytes:
                        pixel_clip_key = clip_signature(
                            "pixel_clip",
                            [
                                output_pixels(i, sizes["image"], image)
                                for i, image in enumerate(image_frames)
                            ],
                        )
                        clip = self._packet_get("clip", pixel_clip_key)
                    if clip is None:
                        clip = self._encode_clip(
                            image_frames, timing, animation["loop"]
                        )
                    if pixel_clip_key is not None:
                        self._packet_put("clip", pixel_clip_key, clip)
                self._packet_put("clip", clip_key, clip)
                outputs["image"], types["image"] = clip, "image/webp"
                encoded_bytes += len(clip)
            if camera_frames:
                outputs["camera"], types["camera"] = camera_frames[0], "image/jpeg"
            if encoded_bytes > MAX_ANIMATION_BYTES:
                raise ValueError("Animation exceeds 64 MiB encoded cache budget")
            frame = RenderedFrame(
                next(iter(outputs.values())),
                datetime.now(UTC),
                next(iter(types.values())),
                outputs=outputs,
                output_content_types=types,
                camera_frames=tuple(camera_frames),
                frame_durations_ms=timing,
                loop=animation["loop"],
            )
        # Commit only metadata and an LRU-owned bitmap after encoding succeeds.
        # Never retain an unaccounted full-canvas baseline on the renderer itself.
        if dirty_eligible and current_native is not None and current_state is not None:
            self._reuse.discard_kind("dirty_base")
            if ("frame", current_native_key) in self._reuse.entries:
                self._dirty_anchor = ("frame", current_native_key, current_state)
            else:
                self._reuse.put(
                    "dirty_base", current_native_key, current_native, width * height * 4
                )
                self._dirty_anchor = ("dirty_base", current_native_key, current_state)
        frame = replace(
            frame,
            sequence_layers=sum(
                identifier not in svg_keys for identifier in selections
            ),
            sequence_frames=sum(
                len(layer.get("frames", []))
                for layer, _ in all_layers
                if layer["id"] not in svg_keys
            ),
            layer_geometry=measure_canvas(
                sampled_geometry_layers(
                    scene["layers"], sample_progress(0), (width, height)
                ),
                plans[0],
                scene_size,
                (width, height),
            ),
            output_sizes=sizes,
            render_time=perf_counter() - started,
            render_metrics={
                **self._timings,
                **projection.metrics,
                **prefix_metrics,
                **self._dirty_metrics,
                **self._cache.metrics(),
                "asset_bytes_read": self._asset_bytes_read,
                **{f"reuse_{k}": v for k, v in self._reuse.metrics().items()},
            },
        )
        live_packets = {
            id(v)
            for v in (frame.content, *frame.outputs.values(), *frame.camera_frames)
        }
        # Preserve useful aliases only for the currently published payloads,
        # without owning any extra old byte strings; cap the tag table itself.
        aliases = {
            k: v for k, v in self._previous_packets.items() if id(v) in live_packets
        }
        for packet_key, packet in self._packets.items():
            if id(packet) in live_packets:
                aliases.pop(packet_key, None)
                aliases[packet_key] = packet
        self._previous_packets = (
            dict(list(aliases.items())[-512:]) if self._reuse.max_bytes else {}
        )
        self._key, self._frame = key, frame
        return frame

    def _geometry(self, parent_size, layer, native):
        width, height = parent_size
        opacity = number(layer["opacity"], 0, 1)
        hue = number(layer["hue"])
        saturation = number(layer["saturation"], 0, 100)
        layout = layer["layout"]
        new_width = (
            native[0]
            if layout["width"] == "auto"
            else round(coordinate(layout["width"], width))
        )
        new_height = max(1, round(native[1] * new_width / native[0]))
        if (
            not 1 <= new_width <= 4096
            or new_height > 4096
            or new_width * new_height > MAX_PIXELS
        ):
            raise ValueError("Animated layer exceeds resized image limits")
        rotation = number(layer.get("rotation", 0)) % 360
        x, y = coordinate(layout["left"], width), coordinate(layout["top"], height)
        if layout["anchor"] == "center":
            x -= new_width / 2
            y -= new_height / 2
        return (
            new_width,
            new_height,
            rotation,
            round(x),
            round(y),
            opacity,
            hue,
            saturation,
            layer["blend_mode"],
        )

    def _compose(self, pixels, layer, image, content_key=None, geometry=None):
        height, width = pixels.shape[:2]
        geometry = geometry or self._geometry((width, height), layer, image.size)
        new_width, new_height, rotation, x, y, opacity, hue, saturation, mode = geometry
        if self.svg_pick:
            hue, saturation, mode = 0, 1, "normal"
            if "group" not in layer and layer["id"] != self.svg_pick["layer"]:
                alpha = image.getchannel("A")
                image = Image.new("RGBA", image.size)
                image.putalpha(alpha)
                content_key = fingerprint(("pick-black", content_key, layer["id"]))
        image, _ = self._transform(
            image,
            content_key,
            (new_width, new_height),
            rotation,
            animated=bool(layer.get("animate")),
        )
        left, top = max(0, x), max(0, y)
        right, bottom = min(width, x + new_width), min(height, y + new_height)
        if right <= left or bottom <= top or opacity == 0:
            return
        overlay = np.asarray(image.crop((left - x, top - y, right - x, bottom - y)))
        composite(
            pixels[top:bottom, left:right], overlay, opacity, hue, saturation, mode
        )

    def _encoding_key(self, content_key, size, format_name):
        options = {
            "png": (self.png_compression,),
            "jpeg": (self.quality, self.jpeg_background),
            "webp": (self.quality, self.webp_lossless),
        }[format_name]
        return fingerprint((format_name, content_key, size, options))

    def _packet_get(self, kind, key):
        started = perf_counter()
        try:
            lookup = (kind, key)
            packet = self._packets.get(lookup)
            if packet is None and self._allow_previous:
                packet = self._previous_packets.get(lookup)
            if packet is not None:
                self._reuse.hits[kind] += 1
                return packet
            return self._reuse.get(kind, key)
        finally:
            self._timings["reuse_time"] += perf_counter() - started

    def _packet_put(self, kind, key, value):
        self._packets[(kind, key)] = value
        if self._reuse.max_bytes:
            self._reuse.put(kind, key, value, len(value))

    def _encode_clip(self, images, timing, loop):
        started = perf_counter()
        try:
            output = BytesIO()
            settings = dict(
                format="WEBP",
                save_all=True,
                append_images=images[1:],
                duration=list(timing),
                loop=0 if loop else 1,
                lossless=self.webp_lossless,
                quality=self.quality,
                method=4,
                minimize_size=False,
            )
            images[0].save(output, **settings)
            packet = output.getvalue()
            # libwebp can crop every frame to an opaque rectangle and omit the
            # container alpha flag, turning the untouched transparent border black.
            # Keep delta compression normally; force full keyframes only on this
            # detected failure (header inspection does not decode the clip).
            with Image.open(BytesIO(packet)) as encoded:
                lost_alpha = encoded.mode != "RGBA" and any(
                    image.getchannel("A").getextrema()[0] < 255 for image in images
                )
            if lost_alpha:
                output = BytesIO()
                images[0].save(output, **settings, kmin=1, kmax=1)
                packet = output.getvalue()
            return packet
        finally:
            self._timings["encode_time"] += perf_counter() - started

    def _transform(self, image, content_key, size, rotation=0, *, animated=False):
        if image.size == size and not rotation:
            return image, content_key
        key = (
            fingerprint((content_key, size, rotation))
            if content_key is not None
            else None
        )
        cache = self._reuse if animated else self._cache
        kind = "layer_frame" if animated else "transform"
        cached = cache.get(kind, key) if key is not None else None
        if cached is None:
            cached = (
                image
                if image.size == size
                else image.resize(size, Image.Resampling.LANCZOS)
            )
            if rotation:
                cached = cached.rotate(-rotation, resample=Image.Resampling.BICUBIC)
            cost = cached.width * cached.height * 4
            if key is not None and (not animated or cost <= 2 * 1024 * 1024):
                cache.put(kind, key, cached, cost)
        return cached, key

    def _text_font(self, path, size):
        stat = path.stat() if path is not None else None
        key = fingerprint(
            (
                path,
                size,
                (stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size) if stat else None,
            )
        )
        font = self._cache.get("font", key)
        if font is None:
            if path is not None:
                with path.open("rb") as stream:
                    raw = stream.read(8 * 1024 * 1024 + 1)
                if len(raw) > 8 * 1024 * 1024:
                    raise ValueError("Text font exceeds 8 MiB")
                self._asset_bytes_read += len(raw)
                font = ImageFont.truetype(BytesIO(raw), size)
                cost = len(raw)
            else:
                font = ImageFont.load_default(size=size)
                cost = font.path.getbuffer().nbytes
            self._cache.put("font", key, font, cost + 64 * 1024)
        return font

    def _resize_output(self, image, size):
        if image.size == size:
            return image
        started = perf_counter()
        result = image.resize(size, Image.Resampling.LANCZOS)
        self._timings["resize_time"] += perf_counter() - started
        return result

    def _load_raster(self, path, remaining_bytes, remaining_pixels, svg_width=None):
        """Read each unique static source once, enforcing budgets before decode."""
        limit = min(MAX_FILE_BYTES, remaining_bytes)
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with path.open("rb") as stream:
                raw = stream.read(limit + 1)
            if len(raw) > limit:
                raise ValueError(
                    "Image grew beyond the 32 MiB/file or 128 MiB/scene byte budget"
                )
            if path.suffix.lower() == ".svg":
                markup, width, height = svg_size(raw, svg_width)
                if width * height > remaining_pixels:
                    raise ValueError("SVG exceeds remaining source pixel budget")
                return render_svg(markup, width, height), len(raw)
            with Image.open(BytesIO(raw)) as opened:
                if opened.format not in {"PNG", "JPEG", "WEBP"} or getattr(
                    opened, "is_animated", False
                ):
                    raise ValueError(
                        "Use static PNG, JPEG or WebP files; "
                        "use animated_source for containers or "
                        "frames for a picture sequence"
                    )
                pixels = opened.width * opened.height
                if pixels > MAX_PIXELS or pixels > remaining_pixels:
                    raise ValueError(
                        "Source image exceeds pixel budget (16 MP/image, 128 MP/scene)"
                    )
                image = ImageOps.exif_transpose(opened).convert("RGBA")
        return image, len(raw)

    def _encode(self, image: Image.Image, output_format=None) -> bytes:
        started = perf_counter()
        try:
            return self._encode_image(image, output_format)
        finally:
            self._timings["encode_time"] += perf_counter() - started

    def _encode_image(self, image: Image.Image, output_format=None) -> bytes:
        """Encode each distinct output size once, without repeating composition."""
        output = BytesIO()
        output_format = output_format or self.output_format
        if output_format == "png":
            image.save(output, format="PNG", compress_level=self.png_compression)
        elif output_format == "jpeg":
            background = Image.new("RGB", image.size, self.jpeg_background)
            background.paste(image, mask=image.getchannel("A"))
            background.save(output, format="JPEG", quality=self.quality)
        elif output_format == "webp":
            image.save(
                output,
                format="WEBP",
                quality=self.quality,
                lossless=self.webp_lossless,
                method=4,
            )
        else:
            raise ValueError("Unknown output format")
        return output.getvalue()


def output_size(requested, native):
    """Zero means native on both axes, or infer one axis preserving aspect ratio."""
    width, height = requested
    if any(
        isinstance(value, bool) or not isinstance(value, int) or value < 0
        for value in requested
    ):
        raise ValueError("Output dimensions must be non-negative integers")
    if width == height == 0:
        width, height = native
    elif width == 0:
        width = max(1, round(height * native[0] / native[1]))
    elif height == 0:
        height = max(1, round(width * native[1] / native[0]))
    if width > 4096 or height > 4096 or width * height > MAX_PIXELS:
        raise ValueError(
            "Output resolution exceeds 4096 pixels per side or 16 megapixels"
        )
    return width, height
