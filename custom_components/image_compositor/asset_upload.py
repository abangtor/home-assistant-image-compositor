"""Validated, confirmed-only new files in scene-local assets; never overwrite."""

import base64
import binascii
import os
import re
import warnings
from io import BytesIO
from pathlib import Path

from PIL import Image

from .asset_browser import safe_parts
from .scene import scene_path
from .svg import render_svg, svg_size

MAX_UPLOAD = 2 * 1024 * 1024
MAX_ENCODED = 4 * ((MAX_UPLOAD + 2) // 3)


def upload_name(filename):
    if not isinstance(filename, str) or not re.fullmatch(
        r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\.(?:png|jpe?g|webp|svg)",
        filename,
        re.I | re.ASCII,
    ):
        raise ValueError(
            "Use a simple 1–64 character stem and PNG/JPEG/WebP/SVG extension"
        )
    return filename


def prepare_upload(filename, encoded):
    filename = upload_name(filename)
    if not isinstance(encoded, str) or len(encoded) > MAX_ENCODED:
        raise ValueError("Upload exceeds 2 MiB")
    try:
        raw = base64.b64decode(encoded, validate=True)
    except (ValueError, binascii.Error) as err:
        raise ValueError("Invalid base64 upload") from err
    if not raw or len(raw) > MAX_UPLOAD:
        raise ValueError("Upload must contain 1 byte to 2 MiB")
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".svg":
            markup, width, height = svg_size(raw)
            if width * height > 4000000:
                raise ValueError("Upload exceeds 4 megapixels")
            render_svg(markup, width, height).close()
        else:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(BytesIO(raw)) as image:
                    expected = {
                        ".png": "PNG",
                        ".jpg": "JPEG",
                        ".jpeg": "JPEG",
                        ".webp": "WEBP",
                    }[suffix]
                    if image.format != expected:
                        raise ValueError("Image format does not match filename")
                    width, height = image.size
                    if (
                        not 1 <= width <= 4096
                        or not 1 <= height <= 4096
                        or width * height > 4000000
                    ):
                        raise ValueError("Upload exceeds dimensions/4 megapixels")
                    if getattr(image, "n_frames", 1) != 1:
                        raise ValueError(
                            "Only static uploads; place animated files manually"
                        )
                    image.load()
    except Exception as err:
        raise ValueError(f"Invalid image: {err}") from err
    return filename, raw, {"width": width, "height": height, "bytes": len(raw)}


def save_upload(root, name, folder, prepared):
    root = Path(root).resolve(strict=True)
    directory = scene_path(root, name).parent
    if (directory / "assets").is_relative_to((root / "www").resolve()):
        raise ValueError("Uploads into the public www tree are not supported")
    filename, raw, info = prepared
    upload_name(filename)
    parts = safe_parts(folder)
    relative = "/".join((*parts, filename))
    if len(relative.encode()) > 512:
        raise ValueError("Asset path exceeds 512 bytes")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in directory.relative_to(root).parts:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
        try:
            child = os.open(
                "assets", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
        except FileNotFoundError:
            try:
                os.mkdir("assets", 0o700, dir_fd=fd)
            except FileExistsError:
                pass
            child = os.open(
                "assets", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
        os.close(fd)
        fd = child
        for part in parts:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
        output = os.open(
            filename,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=fd,
        )
        identity = os.fstat(output)
        with os.fdopen(output, "wb") as stream:
            try:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            except BaseException:
                current = os.stat(filename, dir_fd=fd, follow_symlinks=False)
                if (identity.st_dev, identity.st_ino) == (
                    current.st_dev,
                    current.st_ino,
                ):
                    os.unlink(filename, dir_fd=fd)
                raise
        return {"uploaded": True, "source": "assets/" + relative, **info}
    finally:
        os.close(fd)
