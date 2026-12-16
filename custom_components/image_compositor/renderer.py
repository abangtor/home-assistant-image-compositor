"""Executor-only RGBA composition, CSS color filters and bounded local assets."""

import math
import warnings
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageColor, ImageFont, ImageOps

from .animation import (
    MAX_ANIMATION_BYTES,
    MAX_ANIMATION_PIXELS,
    durations,
    is_dynamic,
    sample_layer,
    sequence_indices,
)
from .const import CONTENT_TYPES
from .drawing import render_shape, render_text
from .icons import render_icon
from .render_cache import (
    DEFAULT_CACHE_BYTES,
    DEFAULT_CACHE_ENTRIES,
    RenderCache,
    fingerprint,
)
from .scene import MAX_FILE_BYTES, MAX_PIXELS, asset_path, number, walk_layers
from .svg import render_svg, svg_size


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
    ):
        self.output_format = output_format
        self.png_compression = int(png_compression)
        self.quality = int(quality)
        self.jpeg_background = jpeg_background
        self.webp_lossless = webp_lossless
        self.output_sizes = dict(output_sizes or {})
        self.root = root
        self.directory = directory
        self._key = None
        self._frame = None
        self._cache = RenderCache(cache_max_bytes, cache_max_entries)
        self._timings = {}
        self._asset_bytes_read = 0

    def render(self, scene: dict, force: bool = False) -> RenderedFrame:
        """Resolve assets, skip unchanged snapshots, then composite visible layers."""
        started = perf_counter()
        self._cache.reset_counters()
        if force:
            self._cache.clear()
        self._timings = dict.fromkeys(
            (
                "metadata_time",
                "asset_time",
                "composition_time",
                "resize_time",
                "encode_time",
            ),
            0.0,
        )
        self._asset_bytes_read = 0
        prepared, stats = [], {}
        total_bytes = 0
        references = 0
        all_layers = list(walk_layers(scene["layers"], scene["canvas"]))
        for layer, parent_canvas in all_layers:
            paths = []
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
                layer.get("frames", [layer["source"]] if "source" in layer else [])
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
        timing = durations(animation) if animation else ()
        sizes = {
            domain: output_size(requested, (width, height))
            for domain, requested in (self.output_sizes or {"image": (0, 0)}).items()
        }
        if animation:
            count = len(timing)
            if (
                width * height * count > MAX_ANIMATION_PIXELS
                or sum(w * h for w, h in set(sizes.values())) * count
                > MAX_ANIMATION_PIXELS
            ):
                raise ValueError(
                    "Animation exceeds 64 megapixels across frames; "
                    "reduce canvas, output size, fps or duration"
                )
        pixels = np.empty((height, width, 4), dtype=np.uint8)
        pixels[:] = ImageColor.getcolor(canvas["background"], "RGBA")
        selections = {
            layer["id"]: sequence_indices(layer, timing)
            for layer, _ in all_layers
            if "frames" in layer
        }
        self._timings["metadata_time"] = perf_counter() - started
        asset_started = perf_counter()
        decoded, image_cache, decoded_keys = [], {}, {}
        total_pixels = actual_bytes = 0
        for layer, paths, parent_canvas in prepared:
            parent_width = parent_canvas["width"]
            images = []
            native_size = None
            keys = []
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
                                )
                            )
                            image = self._cache.get("layer", content_key)
                            if image is None:
                                if "icon" in layer:
                                    image = render_icon(layer["icon"], style)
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
                    else:
                        path = item[0]
                        svg_width = None
                        if path.suffix.lower() == ".svg":
                            track = layer.get("animate", {}).get("width")
                            requested = layer["layout"]["width"]
                            if track:
                                svg_width = max(
                                    coordinate(track[k], parent_width)
                                    for k in ("from", "to")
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
                    width_track = layer.get("animate", {}).get("width")
                    requested_width = (
                        max(
                            coordinate(width_track[key], parent_width)
                            for key in ("from", "to")
                        )
                        if width_track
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
            decoded.append((layer, tuple(images)))
            decoded_keys[layer["id"]] = tuple(keys)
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

        def draw_node(target, layer, progress=0, frame_index=0):
            local_canvas = {"width": target.shape[1], "height": target.shape[0]}
            if "group" in layer:
                group = layer["group"]
                image_key = group_keys[layer["id"]]
                cacheable = not any(is_dynamic(child) for child in group["layers"])
                image = static_groups.get(layer["id"]) if cacheable else None
                if image is None and cacheable:
                    image = self._cache.get("group", image_key)
                if image is None:
                    group_pixels = np.zeros(
                        (group["height"], group["width"], 4), dtype=np.uint8
                    )
                    for child in group["layers"]:
                        draw_node(group_pixels, child, progress, frame_index)
                    image = Image.fromarray(group_pixels)
                    if cacheable:
                        self._cache.put(
                            "group", image_key, image, image.width * image.height * 4
                        )
                if cacheable:
                    static_groups[layer["id"]] = image
                else:
                    # A timeline edit can change this frame without changing children.
                    # Do not retain transformed dynamic groups across builds.
                    image_key = None
            else:
                selected = (
                    selections[layer["id"]][frame_index] if "frames" in layer else 0
                )
                image = decoded_by_id[layer["id"]][selected]
                image_key = decoded_keys[layer["id"]][selected]
            sampled = (
                sample_layer(layer, progress, local_canvas)
                if layer.get("animate")
                else layer
            )
            # Animated transforms would flood the LRU with one variant per frame.
            # Keep persistent storage for reusable assets and static geometry.
            self._compose(
                target, sampled, image, None if layer.get("animate") else image_key
            )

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
                        coordinate(width_track[key], parent["width"])
                        for key in ("from", "to")
                    )
                    if width_track
                    else image.width
                )
                if side > 4096 or side * image.height / image.width > 4096:
                    raise ValueError(
                        "Animation width track exceeds resized image limits"
                    )
                work += round(side) * max(1, round(side * image.height / image.width))
            if work * len(timing) > 256_000_000:
                raise ValueError("Animation layer work exceeds 256 megapixels")
        del flat_decoded
        for layer, _ in all_layers:
            if "group" in layer:
                decoded_by_id.pop(layer["id"], None)  # Blank preflight footprint only.
        compose_started = perf_counter()
        for layer in decoded[:split]:
            draw_node(pixels, layer)
        self._timings["composition_time"] += perf_counter() - compose_started
        for layer, _ in walk_layers(decoded[:split]):
            decoded_by_id.pop(layer["id"], None)
            static_groups.pop(layer["id"], None)
        decoded = decoded[split:]  # Prefix rasters are no longer needed by the clip.
        split = 0
        if not animation:
            outputs, encoded, types = {}, {}, {}
            image = Image.fromarray(pixels)
            for domain, size in sizes.items():
                # Keep declared animation cameras JPEG even while all tracks are
                # inactive, so live clients never need to change codec midstream.
                format_name = (
                    "jpeg"
                    if domain == "camera" and "animation" in scene
                    else self.output_format
                )
                key_size = (size, format_name)
                if key_size not in encoded:
                    encoded[key_size] = self._encode(
                        self._resize_output(image, size),
                        format_name,
                    )
                outputs[domain] = encoded[key_size]
                types[domain] = CONTENT_TYPES[format_name]
            frame = RenderedFrame(
                next(iter(outputs.values())),
                datetime.now(UTC),
                next(iter(types.values())),
                perf_counter() - started,
                outputs,
                types,
            )
        else:
            image_frames, camera_frames = [], []
            encoded_bytes = 0
            for i in range(len(timing)):
                progress = i / (len(timing) if animation["loop"] else len(timing) - 1)
                compose_started = perf_counter()
                frame_pixels = pixels.copy()
                for layer in decoded[split:]:
                    draw_node(frame_pixels, layer, progress, i)
                image = Image.fromarray(frame_pixels)
                self._timings["composition_time"] += perf_counter() - compose_started
                resized = {
                    size: self._resize_output(image, size)
                    for size in set(sizes.values())
                }
                if "image" in sizes:
                    image_frames.append(resized[sizes["image"]])
                if "camera" in sizes:
                    packet = self._encode(resized[sizes["camera"]], "jpeg")
                    camera_frames.append(packet)
                    encoded_bytes += len(packet)
                if encoded_bytes > MAX_ANIMATION_BYTES:
                    raise ValueError("Animation exceeds 64 MiB encoded cache budget")
            outputs, types = {}, {}
            if image_frames:
                output = BytesIO()
                encode_started = perf_counter()
                image_frames[0].save(
                    output,
                    format="WEBP",
                    save_all=True,
                    append_images=image_frames[1:],
                    duration=list(timing),
                    loop=0 if animation["loop"] else 1,
                    lossless=self.webp_lossless,
                    quality=self.quality,
                    method=4,
                    minimize_size=False,
                )
                self._timings["encode_time"] += perf_counter() - encode_started
                outputs["image"], types["image"] = output.getvalue(), "image/webp"
                encoded_bytes += len(outputs["image"])
            if camera_frames:
                outputs["camera"], types["camera"] = camera_frames[0], "image/jpeg"
            if encoded_bytes > MAX_ANIMATION_BYTES:
                raise ValueError("Animation exceeds 64 MiB encoded cache budget")
            frame = RenderedFrame(
                next(iter(outputs.values())),
                datetime.now(UTC),
                next(iter(types.values())),
                perf_counter() - started,
                outputs,
                types,
                tuple(camera_frames),
                timing,
                animation["loop"],
            )
        frame = replace(
            frame,
            sequence_layers=len(selections),
            sequence_frames=sum(
                len(layer.get("frames", [])) for layer, _ in all_layers
            ),
            output_sizes=sizes,
            render_time=perf_counter() - started,
            render_metrics={
                **self._timings,
                **self._cache.metrics(),
                "asset_bytes_read": self._asset_bytes_read,
            },
        )
        self._key, self._frame = key, frame
        return frame

    def _compose(self, pixels, layer, image, content_key=None):
        height, width = pixels.shape[:2]
        opacity = number(layer["opacity"], 0, 1)
        hue = number(layer["hue"])
        saturation = number(layer["saturation"], 0, 100)
        layout = layer["layout"]
        requested = layout["width"]
        new_width = (
            image.width if requested == "auto" else round(coordinate(requested, width))
        )
        new_height = max(1, round(image.height * new_width / image.width))
        if (
            not 1 <= new_width <= 4096
            or new_height > 4096
            or new_width * new_height > MAX_PIXELS
        ):
            raise ValueError("Animated layer exceeds resized image limits")
        rotation = number(layer.get("rotation", 0)) % 360
        image, _ = self._transform(
            image, content_key, (new_width, new_height), rotation
        )
        x = coordinate(layout["left"], width)
        y = coordinate(layout["top"], height)
        if layout["anchor"] == "center":
            x -= new_width / 2
            y -= new_height / 2
        x, y = round(x), round(y)
        left, top = max(0, x), max(0, y)
        right, bottom = min(width, x + new_width), min(height, y + new_height)
        if right <= left or bottom <= top or opacity == 0:
            return
        overlay = np.asarray(image.crop((left - x, top - y, right - x, bottom - y)))
        composite(
            pixels[top:bottom, left:right],
            overlay,
            opacity,
            hue,
            saturation,
            layer["blend_mode"],
        )

    def _transform(self, image, content_key, size, rotation=0):
        if image.size == size and not rotation:
            return image, content_key
        key = (
            fingerprint((content_key, size, rotation))
            if content_key is not None
            else None
        )
        cached = self._cache.get("transform", key) if key is not None else None
        if cached is None:
            cached = (
                image
                if image.size == size
                else image.resize(size, Image.Resampling.LANCZOS)
            )
            if rotation:
                cached = cached.rotate(-rotation, resample=Image.Resampling.BICUBIC)
            if key is not None:
                self._cache.put(
                    "transform", key, cached, cached.width * cached.height * 4
                )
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
                        "use frames for a picture sequence"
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
