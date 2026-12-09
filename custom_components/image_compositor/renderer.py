"""Executor-only RGBA composition, CSS color filters and bounded local assets."""

import math
import warnings
from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from time import perf_counter

import numpy as np
from PIL import Image, ImageColor, ImageOps

from .animation import (
    MAX_ANIMATION_BYTES,
    MAX_ANIMATION_PIXELS,
    durations,
    sample_layer,
)
from .const import CONTENT_TYPES
from .icons import render_icon
from .scene import MAX_FILE_BYTES, MAX_PIXELS, asset_path, number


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


def composite(destination, source, opacity, hue, saturation, mode):
    """Compose matching uint8 RGBA regions in row chunks to bound scratch memory."""
    rotate, sat = color_matrix(hue, saturation)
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

    def render(self, scene: dict, force: bool = False) -> RenderedFrame:
        """Resolve assets, skip unchanged snapshots, then composite visible layers."""
        started = perf_counter()
        prepared = []
        total_bytes = 0
        for layer in scene["layers"]:
            if "icon" in layer:
                prepared.append((layer, None, None, None, None))
                continue
            path = asset_path(self.root, self.directory, layer["source"])
            stat = path.stat()
            total_bytes += stat.st_size
            if stat.st_size > MAX_FILE_BYTES or total_bytes > 128 * 1024 * 1024:
                raise ValueError(
                    "Image byte budget exceeded (32 MiB/file, 128 MiB/scene)"
                )
            prepared.append(
                (layer, path, stat.st_mtime_ns, stat.st_ctime_ns, stat.st_size)
            )
        key = repr((scene["canvas"], scene.get("animation"), prepared))
        if not force and key == self._key and self._frame is not None:
            return self._frame
        canvas = scene["canvas"]
        width, height = canvas["width"], canvas["height"]
        if width * height > MAX_PIXELS:
            raise ValueError("Canvas exceeds 16 megapixels")
        if (
            any(layer.get("animate") for layer in scene["layers"])
            and "animation" not in scene
        ):
            raise ValueError("Animated layers require scene animation settings")
        animation = (
            scene.get("animation")
            if any(layer.get("animate") for layer in scene["layers"])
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
        decoded = []
        total_pixels = 0
        for layer, path, *_ in prepared:
            layout = layer["layout"]
            if path is None:
                image = render_icon(layer["icon"], layer["icon_style"])
            else:
                with warnings.catch_warnings():
                    warnings.simplefilter("error", Image.DecompressionBombWarning)
                    with path.open("rb") as stream:
                        raw = stream.read(MAX_FILE_BYTES + 1)
                    if len(raw) > MAX_FILE_BYTES:
                        raise ValueError("Image grew beyond the 32 MiB limit")
                    with Image.open(BytesIO(raw)) as opened:
                        if opened.format not in {"PNG", "JPEG", "WEBP"} or getattr(
                            opened, "is_animated", False
                        ):
                            raise ValueError(
                                "Only static PNG, JPEG and WebP images are supported"
                            )
                        if opened.width * opened.height > MAX_PIXELS:
                            raise ValueError("Source image exceeds 16 megapixels")
                        image = ImageOps.exif_transpose(opened).convert("RGBA")
            total_pixels += image.width * image.height
            if total_pixels > 128_000_000:
                raise ValueError("Decoded scene exceeds 128 megapixels")
            width_track = layer.get("animate", {}).get("width")
            requested_width = (
                max(coordinate(width_track[key], width) for key in ("from", "to"))
                if width_track
                else layout["width"]
            )
            if path is None and requested_width == "auto":
                new_width = image.width
            else:
                new_width = round(coordinate(requested_width, width))
            if not 1 <= new_width <= 4096:
                raise ValueError(
                    "Resized layer width must be between 1 and 4096 pixels"
                )
            new_height = max(1, round(image.height * new_width / image.width))
            if new_height > 4096 or new_width * new_height > MAX_PIXELS:
                raise ValueError("Resized layer exceeds dimension/pixel limits")
            total_pixels += new_width * new_height
            if total_pixels > 128_000_000:
                raise ValueError("Source and resized layers exceed 128 megapixels")
            if not width_track and image.size != (new_width, new_height):
                # Width tracks sample the original raster, not a shrunken base.
                # Pillow's RGBA resize internally premultiplies alpha.
                image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            decoded.append((layer, image))
        # Static prefix is composited once; static layers above animated ones stay
        # in draw order and are recomposited without decoding their assets again.
        split = next(
            (i for i, (layer, _) in enumerate(decoded) if layer.get("animate")),
            len(decoded),
        )
        if animation:
            work = 0
            for layer, image in decoded[split:]:
                sample_layer(layer, 0, canvas)
                sample_layer(layer, 1, canvas)
                width_track = layer.get("animate", {}).get("width")
                side = (
                    max(coordinate(width_track[key], width) for key in ("from", "to"))
                    if width_track
                    else image.width
                )
                if side > 4096 or side * image.height / image.width > 4096:
                    raise ValueError(
                        "Animation width track exceeds resized image limits"
                    )
                work += side * side * image.height / image.width
            if work * len(timing) > 256_000_000:
                raise ValueError("Animation layer work exceeds 256 megapixels")
        for layer, image in decoded[:split]:
            self._compose(pixels, layer, image)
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
                        image
                        if size == image.size
                        else image.resize(size, Image.Resampling.LANCZOS),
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
                frame_pixels = pixels.copy()
                for layer, image in decoded[split:]:
                    sampled = (
                        sample_layer(layer, progress, canvas)
                        if layer.get("animate")
                        else layer
                    )
                    self._compose(frame_pixels, sampled, image)
                image = Image.fromarray(frame_pixels)
                resized = {
                    size: image
                    if size == image.size
                    else image.resize(size, Image.Resampling.LANCZOS)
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
        self._key, self._frame = key, frame
        return frame

    def _compose(self, pixels, layer, image):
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
        if image.size != (new_width, new_height):
            image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
        rotation = number(layer.get("rotation", 0)) % 360
        if rotation:
            # Fixed footprint: corners may clip. Use transparent padded art.
            image = image.rotate(-rotation, resample=Image.Resampling.BICUBIC)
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

    def _encode(self, image: Image.Image, output_format=None) -> bytes:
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
