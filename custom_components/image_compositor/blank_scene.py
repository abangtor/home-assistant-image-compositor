"""Explicit no-overwrite blank scenes, confined to one real config subdirectory."""

import os
import re
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

import yaml

from .scene import validate_scene


def blank_scene(width, height, background):
    if not isinstance(background, str) or not re.fullmatch(
        r"#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?", background
    ):
        raise ValueError("Background needs exactly 6 or 8 hex digits after #")

    def integer(value):
        if isinstance(value, bool) or float(value) != int(value):
            raise ValueError("Canvas dimensions must be whole pixels")
        return int(value)

    return validate_scene(
        {
            "version": 1,
            "canvas": {
                "width": integer(width),
                "height": integer(height),
                "background": background,
            },
            "layers": [],
        }
    )


def target_name(name):
    path = PurePosixPath(name)
    if (
        len(path.parts) != 2
        or path.parts[0] != "image_compositor"
        or not re.fullmatch(
            r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}\.ya?ml", path.name, re.I | re.ASCII
        )
        or path.stem.lower() == "secrets"
    ):
        raise ValueError(
            "New scenes need image_compositor/<name>.yaml (simple filenames only)"
        )
    return path.name


@contextmanager
def directory(root, create):
    root_fd = os.open(Path(root).resolve(strict=True), os.O_RDONLY | os.O_DIRECTORY)
    folder_fd = None
    try:
        try:
            folder_fd = os.open(
                "image_compositor",
                os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                dir_fd=root_fd,
            )
        except FileNotFoundError:
            if create:
                try:
                    os.mkdir("image_compositor", 0o755, dir_fd=root_fd)
                except FileExistsError:
                    pass
                folder_fd = os.open(
                    "image_compositor",
                    os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                    dir_fd=root_fd,
                )
        yield folder_fd
    finally:
        if folder_fd is not None:
            os.close(folder_fd)
        os.close(root_fd)


def check_blank_target(root, name):
    filename = target_name(name)
    with directory(root, False) as folder:
        if folder is not None:
            try:
                os.stat(filename, dir_fd=folder, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError("The new scene target already exists")


def create_blank_scene(root, name, scene):
    """Create only after confirmation; exclusive/no-follow open wins file races."""
    filename = target_name(name)
    scene = validate_scene(scene)
    if scene["layers"]:
        raise ValueError("New scene setup only creates an empty canvas")
    raw = (
        "# Created by Image Compositor. Editor changes stay in helper settings.\n"
        + yaml.safe_dump(
            {"version": 1, "canvas": scene["canvas"], "layers": []}, sort_keys=False
        )
    ).encode()
    with directory(root, True) as folder:
        fd = os.open(
            filename,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600,
            dir_fd=folder,
        )
        identity = os.fstat(fd)
        with os.fdopen(fd, "wb") as stream:
            try:
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
            except BaseException:
                # Keep the fd open during identity checking so its inode cannot
                # be recycled for an unrelated file before cleanup.
                current = os.stat(filename, dir_fd=folder, follow_symlinks=False)
                if (current.st_dev, current.st_ino) == (
                    identity.st_dev,
                    identity.st_ino,
                ):
                    os.unlink(filename, dir_fd=folder)
                raise
