"""Explicit admin source edits; byte-preserving reads and backed-up atomic saves."""

import os
import stat
import tempfile
from hashlib import sha256
from pathlib import Path
from uuid import uuid4

import voluptuous as vol

from .scene import load_scene, scene_path
from .source_locations import source_locations
from .yaml_loader import MAX_DOCUMENT_BYTES, SceneYamlReader


def document_allowed(path, root):
    relative = path.relative_to(root)
    return (
        path.suffix.lower() in {".yaml", ".yml"}
        and path.name != "secrets.yaml"
        and not any(part.startswith(".") for part in relative.parts)
    )


class SourceReader(SceneYamlReader):
    def resolve(self, path, *, directory=False):
        result = super().resolve(path, directory=directory)
        if not directory and not document_allowed(result, self.root):
            raise ValueError("Source editor refuses secrets, hidden or non-YAML files")
        return result


def read_sources(root, name, *, locations=True):
    root = Path(root).resolve(strict=True)
    reader = SourceReader(root)
    error = None
    try:
        load_scene(root, name, reader)
    except (ValueError, OSError, vol.Invalid) as err:
        error = str(err)
    if not reader.documents:
        raise ValueError(error or "No readable scene YAML")
    files = {
        str(p.relative_to(root)): raw.decode("utf-8-sig")
        for p, raw in reader.documents.items()
    }
    return {
        "files": files,
        "source_revision": source_digest(root, reader.documents),
        "error": error,
        "locations": source_locations(root, reader.documents) if locations else {},
    }


def source_digest(root, documents):
    """Hash exact candidate graph bytes, including newly referenced includes."""
    digest = sha256()
    for path, raw in sorted(documents.items()):
        digest.update(str(path.relative_to(root)).encode())
        digest.update(b"\0" + sha256(raw).digest())
    return digest.hexdigest()


def prepare_source_preview(root, name, filename, text, expected):
    root = Path(root).resolve(strict=True)
    current = read_sources(root, name, locations=False)
    if current["source_revision"] != expected:
        raise ValueError("Source files changed; reopen YAML before saving")
    if filename not in current["files"]:
        raise ValueError(
            "Only files in this scene's current include graph can be edited"
        )
    raw = text.encode("utf-8")
    if len(raw) > MAX_DOCUMENT_BYTES:
        raise ValueError("YAML document exceeds 1 MiB")
    path = scene_path(root, filename)
    reader = SourceReader(root, {path: raw})
    scene = load_scene(root, name, reader)
    return scene, scene_path(root, name), source_digest(root, reader.documents)


def validate_source(root, name, filename, text, expected):
    scene, path, _ = prepare_source_preview(root, name, filename, text, expected)
    return scene, path


def write_source(root, name, filename, text, expected):
    """Recheck whole graph immediately before atomic replacement; keep rollback."""
    validate_source(root, name, filename, text, expected)
    root = Path(root).resolve(strict=True)
    path = scene_path(root, filename)
    if sum(1 for _ in path.parent.glob(f".{path.name}.image-compositor-*.bak")) >= 20:
        raise ValueError("20 YAML backups already exist; archive them before saving")
    if not path.stat().st_mode & 0o222:
        raise ValueError("Source file is read-only")
    old = path.read_bytes()
    backup = path.with_name(f".{path.name}.image-compositor-{uuid4().hex}.bak")
    with os.fdopen(
        os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
    ) as stream:
        stream.write(old)
        stream.flush()
        os.fsync(stream.fileno())
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), stat.S_IMODE(path.stat().st_mode))
            stream.write(text.encode("utf-8"))
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return {"backup": str(backup.relative_to(root))}
