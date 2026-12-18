"""Read-only shallow asset listings from two explicit, non-symlink roots."""

import os
import stat
from pathlib import Path, PurePosixPath

from .scene import MAX_FILE_BYTES, scene_path

EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg"}


def safe_parts(value):
    if (
        not isinstance(value, str)
        or len(value.encode()) > 512
        or PurePosixPath(value).is_absolute()
        or ".." in PurePosixPath(value).parts
        or any(c in value for c in ("\\", ":", "?", "#", "\x00"))
        or any(tag in value for tag in ("{{", "{%", "{#"))
        or any(ord(c) < 32 for c in value)
    ):
        raise ValueError("Use a relative asset folder without traversal or URL syntax")
    parts = PurePosixPath(value).parts
    if len(parts) > 8 or any(
        p.startswith(".") or p.lower() in {"secrets.yaml", "secrets.yml"} for p in parts
    ):
        raise ValueError("Hidden/protected folders or excessive depth are not allowed")
    return parts


def list_assets(root, name, category, folder=""):
    """List metadata only; never decode files or send file content to a browser."""
    root = Path(root).resolve(strict=True)
    parts = safe_parts(folder)
    folder = PurePosixPath(*parts).as_posix() if parts else ""
    if category == "www":
        base = ("www",)
        prefix = "/local/"
    elif category == "scene_assets":
        base = (*scene_path(root, name).parent.relative_to(root).parts, "assets")
        prefix = "assets/"
    else:
        raise ValueError("Unknown asset root")
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in (*base, *parts):
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
        rows = []
        with os.scandir(fd) as entries:
            for index, entry in enumerate(entries):
                if index >= 512:
                    raise ValueError(
                        "Folder exceeds 512 entries; type a smaller subfolder"
                    )
                try:
                    safe_parts(entry.name)
                    info = entry.stat(follow_symlinks=False)
                except (ValueError, FileNotFoundError, PermissionError):
                    continue
                directory = stat.S_ISDIR(info.st_mode)
                if not directory and not (
                    stat.S_ISREG(info.st_mode)
                    and Path(entry.name).suffix.lower() in EXTENSIONS
                    and 0 < info.st_size <= MAX_FILE_BYTES
                ):
                    continue
                relative = str(PurePosixPath(folder) / entry.name)
                if len(relative.encode()) > 512:
                    continue
                rows.append(
                    {
                        "name": entry.name,
                        "folder": relative if directory else None,
                        "source": None if directory else prefix + relative,
                        "bytes": None if directory else info.st_size,
                    }
                )
                if len(rows) > 200:
                    raise ValueError(
                        "Folder exceeds 200 assets/subfolders; type a smaller subfolder"
                    )
        rows.sort(key=lambda r: (r["folder"] is None, r["name"]))
        return {"root": category, "folder": folder, "items": rows}
    finally:
        os.close(fd)
