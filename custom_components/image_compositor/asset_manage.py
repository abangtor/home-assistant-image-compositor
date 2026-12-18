"""Confirmed scene-local asset moves; no overwrite, public roots or permanent erase."""

import hashlib
import os
import re
import stat
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from .asset_browser import safe_parts
from .asset_upload import upload_name
from .scene import MAX_FILE_BYTES, scene_path

TRASH = ".image-compositor-trash"


@contextmanager
def asset_directory(root, scene, folder):
    root = Path(root).resolve(strict=True)
    directory = scene_path(root, scene).parent
    if (directory / "assets").is_relative_to((root / "www").resolve()):
        raise ValueError("Asset management does not support public www")
    parts = (*directory.relative_to(root).parts, "assets", *safe_parts(folder))
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            child = os.open(
                part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
            )
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)


def inspect_fd(fd, filename, validator=upload_name):
    validator(filename)
    source = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd)
    try:
        before = os.fstat(source)
        if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= MAX_FILE_BYTES:
            raise ValueError("Only bounded regular image assets can be managed")
        if before.st_nlink != 1:
            raise ValueError("Hard-linked assets require manual file management")
        digest = hashlib.sha256()
        while block := os.read(source, 65536):
            digest.update(block)
            if os.lseek(source, 0, os.SEEK_CUR) > MAX_FILE_BYTES:
                raise ValueError("Asset grew beyond size limit")
        after = os.fstat(source)
        current = os.stat(filename, dir_fd=fd, follow_symlinks=False)
        if identity(before) != identity(after) or identity(after) != identity(current):
            raise ValueError("Asset changed while inspecting; inspect again")
        digest.update(repr(identity(after)).encode())
        digest.update(filename.encode())
        return {"asset_revision": digest.hexdigest(), "bytes": after.st_size}, after
    finally:
        os.close(source)


def inspect_asset(root, scene, folder, filename):
    with asset_directory(root, scene, folder) as fd:
        return inspect_fd(fd, filename)[0]


def move_asset(root, scene, folder, filename, expected, target=None):
    """Move exclusively after identity checks; trash is recoverable."""
    with asset_directory(root, scene, folder) as fd:
        info, before = inspect_fd(fd, filename)
        if info["asset_revision"] != expected:
            raise ValueError("Asset changed; inspect again before confirming")
        destination = fd
        archived = None
        try:
            if target is not None:
                upload_name(target)
                if Path(target).suffix.lower() != Path(filename).suffix.lower():
                    raise ValueError("Rename must keep the file extension")
                if target == filename:
                    raise ValueError("Choose a different filename")
            else:
                try:
                    os.mkdir(TRASH, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                destination = os.open(
                    TRASH, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd
                )
                if os.fstat(destination).st_mode & 0o077:
                    raise ValueError(
                        "Trash must be private (mode 0700); repair manually"
                    )
                total = 0
                with os.scandir(destination) as entries:
                    for index, item in enumerate(entries):
                        if index >= 63:
                            raise ValueError(
                                "Trash has 64 files; restore or clean it manually"
                            )
                        total += item.stat(follow_symlinks=False).st_size
                if total + before.st_size > 32 * 1024 * 1024:
                    raise ValueError(
                        "Trash exceeds 32 MiB; restore or clean it manually"
                    )
                target = uuid4().hex + "-" + filename
                archived = "/".join(("assets", *safe_parts(folder), TRASH, target))
            move_name(fd, filename, destination, target, before)
            return {
                "moved": True,
                "source": "/".join(("assets", *safe_parts(folder), filename)),
                "target": archived or "/".join(("assets", *safe_parts(folder), target)),
                "trashed": archived is not None,
                "references_rewritten": False,
            }
        finally:
            if destination != fd:
                os.close(destination)


def move_name(fd, filename, destination, target, before):
    os.link(
        filename,
        target,
        src_dir_fd=fd,
        dst_dir_fd=destination,
        follow_symlinks=False,
    )
    linked = os.stat(target, dir_fd=destination, follow_symlinks=False)
    current = os.stat(filename, dir_fd=fd, follow_symlinks=False)
    # Linking changes ctime/link count; compare identity and content metadata.
    captured = (
        before.st_dev,
        before.st_ino,
        before.st_size,
        before.st_mtime_ns,
    )
    if any(
        (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns) != captured
        for s in (linked, current)
    ):
        # Never clean up a substituted destination.
        if (linked.st_dev, linked.st_ino) == (before.st_dev, before.st_ino):
            os.unlink(target, dir_fd=destination)
        raise ValueError("Asset changed during move; inspect files before retrying")
    os.unlink(filename, dir_fd=fd)


def archive_name(value):
    match = (
        re.fullmatch(r"[0-9a-f]{32}-(.+)", value) if isinstance(value, str) else None
    )
    if not match:
        raise ValueError("Invalid archive identifier")
    return upload_name(match[1])


@contextmanager
def trash_directory(fd):
    trash = os.open(TRASH, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
    try:
        if os.fstat(trash).st_mode & 0o077:
            raise ValueError("Trash must be private (mode 0700); repair manually")
        yield trash
    finally:
        os.close(trash)


def list_trash(root, scene, folder):
    with asset_directory(root, scene, folder) as fd:
        try:
            with trash_directory(fd) as trash:
                rows = []
                with os.scandir(trash) as entries:
                    for index, item in enumerate(entries):
                        if index >= 64:
                            raise ValueError(
                                "Trash exceeds 64 entries; manage manually"
                            )
                        try:
                            original = archive_name(item.name)
                            info = item.stat(follow_symlinks=False)
                        except (ValueError, FileNotFoundError):
                            continue
                        if (
                            stat.S_ISREG(info.st_mode)
                            and info.st_nlink == 1
                            and 0 < info.st_size <= MAX_FILE_BYTES
                        ):
                            rows.append(
                                {
                                    "archive": item.name,
                                    "name": original,
                                    "bytes": info.st_size,
                                }
                            )
                return {
                    "items": sorted(rows, key=lambda row: (row["name"], row["archive"]))
                }
        except FileNotFoundError:
            return {"items": []}


def inspect_trash(root, scene, folder, archive):
    original = archive_name(archive)
    with asset_directory(root, scene, folder) as fd, trash_directory(fd) as trash:
        return {
            **inspect_fd(trash, archive, archive_name)[0],
            "original_name": original,
        }


def restore_asset(root, scene, folder, archive, expected, target):
    original = archive_name(archive)
    upload_name(target)
    if Path(target).suffix.lower() != Path(original).suffix.lower():
        raise ValueError("Restore must keep the original extension")
    with asset_directory(root, scene, folder) as fd, trash_directory(fd) as trash:
        info, before = inspect_fd(trash, archive, archive_name)
        if info["asset_revision"] != expected:
            raise ValueError("Archived asset changed; inspect again")
        move_name(trash, archive, fd, target, before)
        return {
            "moved": True,
            "restored": True,
            "target": "/".join(("assets", *safe_parts(folder), target)),
            "references_rewritten": False,
        }
