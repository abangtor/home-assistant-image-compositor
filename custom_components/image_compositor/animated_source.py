"""Bounded local animated-container decoding; Pillow applies disposal and blending."""

import warnings
from io import BytesIO

from PIL import Image, ImageOps

from .numeric import number
from .scene import MAX_FILE_BYTES, MAX_PIXELS

MAX_IMPORTED_PIXELS = 64_000_000


def load_animation(path, remaining_bytes, remaining_pixels):
    """Copy full displayed RGBA frames, excluding an APNG's optional poster."""
    limit = min(MAX_FILE_BYTES, remaining_bytes)
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Animated source exceeds file/scene byte budget")
    frames, holds = [], []
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(BytesIO(raw)) as opened:
            if opened.format not in {"GIF", "WEBP", "PNG"}:
                raise ValueError("animated_source requires GIF, WebP or APNG")
            area = opened.width * opened.height
            if area > MAX_PIXELS:
                raise ValueError("Animated source canvas exceeds 16 megapixels")
            index = int(bool(opened.info.get("default_image", False)))
            while True:
                try:
                    opened.seek(index)
                except EOFError:
                    break
                if opened.width * opened.height != area:
                    raise ValueError("Animated source frame canvas dimensions changed")
                if len(frames) >= 120:
                    raise ValueError("Animated source exceeds 120 playable frames")
                if area * (len(frames) + 1) > min(
                    MAX_IMPORTED_PIXELS, remaining_pixels
                ):
                    raise ValueError("Animated source exceeds decoded pixel budget")
                image = ImageOps.exif_transpose(opened).convert("RGBA")
                if image.width * image.height != area:
                    raise ValueError("Animated source frame dimensions changed")
                # WebP populates per-frame timing during load/convert.
                hold = opened.info.get("duration", 100)
                hold = 100 if hold is None or hold == 0 else number(hold, 1, 10_000)
                frames.append(image)
                holds.append(hold)
                index += 1
    if len(frames) < 2:
        raise ValueError("animated_source needs at least two playable frames")
    return tuple(frames), tuple(holds), len(raw)
