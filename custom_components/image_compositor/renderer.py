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
        key = repr((scene["canvas"], prepared))
        if not force and key == self._key and self._frame is not None:
            return self._frame
        canvas = scene["canvas"]
        width, height = canvas["width"], canvas["height"]
        if width * height > MAX_PIXELS:
            raise ValueError("Canvas exceeds 16 megapixels")
        pixels = np.empty((height, width, 4), dtype=np.uint8)
        pixels[:] = ImageColor.getcolor(canvas["background"], "RGBA")
        total_pixels = 0
        for layer, path, *_ in prepared:
            opacity = number(layer["opacity"], 0, 1)
            hue = number(layer["hue"])
            saturation = number(layer["saturation"], 0, 100)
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
            requested_width = layout["width"]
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
            if image.size != (new_width, new_height):
                # Pillow's RGBA resize internally premultiplies alpha.
                image = image.resize((new_width, new_height), Image.Resampling.LANCZOS)
            x = coordinate(layout["left"], width)
            y = coordinate(layout["top"], height)
            if layout["anchor"] == "center":
                x -= new_width / 2
                y -= new_height / 2
            x, y = round(x), round(y)
            left, top = max(0, x), max(0, y)
            right, bottom = min(width, x + new_width), min(height, y + new_height)
            if right <= left or bottom <= top or opacity == 0:
                continue
            overlay = np.asarray(image.crop((left - x, top - y, right - x, bottom - y)))
            composite(
                pixels[top:bottom, left:right],
                overlay,
                opacity,
                hue,
                saturation,
                layer["blend_mode"],
            )
        image = Image.fromarray(pixels)
        encoded = {}
        outputs = {}
        for domain, requested in (self.output_sizes or {"image": (0, 0)}).items():
            size = output_size(requested, image.size)
            if size not in encoded:
                resized = (
                    image
                    if size == image.size
                    else image.resize(size, Image.Resampling.LANCZOS)
                )
                encoded[size] = self._encode(resized)
            outputs[domain] = encoded[size]
        frame = RenderedFrame(
            next(iter(outputs.values())),
            datetime.now(UTC),
            CONTENT_TYPES[self.output_format],
            perf_counter() - started,
            outputs,
        )
        self._key, self._frame = key, frame
        return frame

    def _encode(self, image: Image.Image) -> bytes:
        """Encode each distinct output size once, without repeating composition."""
        output = BytesIO()
        if self.output_format == "png":
            image.save(output, format="PNG", compress_level=self.png_compression)
        elif self.output_format == "jpeg":
            background = Image.new("RGB", image.size, self.jpeg_background)
            background.paste(image, mask=image.getchannel("A"))
            background.save(output, format="JPEG", quality=self.quality)
        elif self.output_format == "webp":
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
