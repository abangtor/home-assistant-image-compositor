"""Confirmed static reference edits with rollback copies and an original asset alias."""

import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path
from uuid import uuid4

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode
from yaml.tokens import ScalarToken

from .asset_manage import asset_directory, identity, inspect_fd
from .asset_upload import upload_name
from .asset_usage import local_path
from .scene import load_scene, scene_path
from .source_editor import SourceReader, read_sources


def prepare_refactor(root, name, folder, filename, target, expected):
    root = Path(root).resolve(strict=True)
    directory = scene_path(root, name).parent
    upload_name(target)
    if (
        target == filename
        or Path(target).suffix.lower() != Path(filename).suffix.lower()
    ):
        raise ValueError("Choose a different filename with the same extension")
    with asset_directory(root, name, folder) as fd:
        info, _ = inspect_fd(fd, filename)
        if info["asset_revision"] != expected:
            raise ValueError("Asset changed; inspect again")
        try:
            os.stat(target, dir_fd=fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError(
                "Target already exists; refactoring never overwrites assets"
            )
    graph = read_sources(root, name, locations=False)
    if graph["error"]:
        raise ValueError("Repair the complete YAML graph before refactoring")
    source = (directory / "assets" / folder / filename).resolve()
    documents, changes, unresolved = {}, [], 0
    visited = 0
    for file, text in graph["files"].items():
        tree = yaml.compose(text, Loader=yaml.SafeLoader)
        tokens = [t for t in yaml.scan(text) if isinstance(t, ScalarToken)]
        replacements, pending, active = {}, [(tree, False, 0, False)], set()
        while pending:
            node, semantic, depth, leaving = pending.pop()
            if node is None:
                continue
            if leaving:
                active.remove(id(node))
                continue
            visited += 1
            if visited > 100000 or depth > 64:
                raise ValueError("Reference scan exceeds node/depth budget")
            if isinstance(node, ScalarNode):
                if node.tag != "tag:yaml.org,2002:str":
                    continue
                if semantic and ("{{" in node.value or "{%" in node.value):
                    unresolved += 1
                if local_path(root, directory, node.value) != source:
                    continue
                if not semantic or not node.value.endswith(filename):
                    unresolved += 1
                    continue
                token = next(
                    (
                        t
                        for t in tokens
                        if t.start_mark.index >= node.start_mark.index
                        and t.end_mark.index <= node.end_mark.index
                        and t.value == node.value
                    ),
                    None,
                )
                if token is None:
                    raise ValueError(
                        "Cannot preserve this scalar's syntax; edit it manually"
                    )
                key = (token.start_mark.index, token.end_mark.index)
                replacement = node.value[: -len(filename)] + target
                replacements[key] = json.dumps(replacement, ensure_ascii=False)
                if not any(
                    row["filename"] == file and row["offset"] == key[0]
                    for row in changes
                ):
                    changes.append(
                        {
                            "filename": file,
                            "line": token.start_mark.line + 1,
                            "old": node.value,
                            "new": replacement,
                            "offset": key[0],
                        }
                    )
                    if len(changes) > 256:
                        raise ValueError("Refactoring exceeds 256 reference edits")
                continue
            if id(node) in active:
                raise ValueError("Recursive YAML aliases require manual refactoring")
            active.add(id(node))
            pending.append((node, semantic, depth, True))
            if isinstance(node, MappingNode):
                for key, value in node.value:
                    pending.append(
                        (
                            value,
                            isinstance(key, ScalarNode)
                            and key.value
                            in {"source", "animated_source", "frames", "font"},
                            depth + 1,
                            False,
                        )
                    )
            elif isinstance(node, SequenceNode):
                pending.extend(
                    (value, semantic, depth + 1, False) for value in node.value
                )
        if replacements:
            candidate = text
            for (start, end), value in sorted(replacements.items(), reverse=True):
                candidate = candidate[:start] + value + candidate[end:]
            path = scene_path(root, file)
            if path.is_relative_to((root / "www").resolve()):
                raise ValueError("Refactoring refuses public-www YAML; edit manually")
            old = path.read_bytes()
            if old.decode("utf-8-sig") != text:
                raise ValueError("YAML changed while preparing; preview again")
            new = (
                b"\xef\xbb\xbf" if old.startswith(b"\xef\xbb\xbf") else b""
            ) + candidate.encode()
            if not path.stat().st_mode & 0o222:
                raise ValueError("A referenced YAML file is read-only")
            if (
                len(list(path.parent.glob(f".{path.name}.image-compositor-*.bak")))
                >= 20
            ):
                raise ValueError(
                    "20 YAML backups already exist; archive before refactoring"
                )
            documents[file] = (old, new)
    if not changes:
        raise ValueError(
            "No definite static path fields found; pa"
            "rameter/Jinja references require manual "
            "editing"
        )
    load_scene(
        root,
        name,
        SourceReader(
            root, {scene_path(root, f): new for f, (_, new) in documents.items()}
        ),
    )
    token = hashlib.sha256(
        json.dumps(
            [graph["source_revision"], expected, folder, filename, target, changes],
            ensure_ascii=False,
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return {
        "token": token,
        "changes": changes,
        "unresolved": unresolved,
        "original_retained": True,
        "scope": (
            "Static source/animated_source/frames/fon"
            "t fields in current YAML/include graph o"
            "nly; overrides, parameters, Jinja and ot"
            "her helpers are not rewritten. Original "
            "asset retained."
        ),
        "_documents": documents,
        "_source_revision": graph["source_revision"],
    }


def _replace(path, raw, mode):
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as stream:
            os.fchmod(stream.fileno(), stat.S_IMODE(mode))
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def apply_refactor(root, name, folder, filename, target, expected, token):
    plan = prepare_refactor(root, name, folder, filename, target, expected)
    if token != plan["token"]:
        raise ValueError("Refactor plan changed; preview again")
    root = Path(root).resolve(strict=True)
    backups, applied, created = [], [], None
    if (
        read_sources(root, name, locations=False)["source_revision"]
        != plan["_source_revision"]
    ):
        raise ValueError("YAML graph changed; preview again")
    with asset_directory(root, name, folder) as fd:
        info, before = inspect_fd(fd, filename)
        if info["asset_revision"] != expected:
            raise ValueError("Asset changed before applying")
        source_fd = os.open(filename, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=fd)
        try:
            chunks, total = [], 0
            while total <= before.st_size:
                block = os.read(source_fd, min(65536, before.st_size + 1 - total))
                if not block:
                    break
                chunks.append(block)
                total += len(block)
            raw = b"".join(chunks)
            if (
                identity(os.fstat(source_fd)) != identity(before)
                or len(raw) != before.st_size
            ):
                raise ValueError("Asset changed while copying")
        finally:
            os.close(source_fd)
        try:
            if (
                read_sources(root, name, locations=False)["source_revision"]
                != plan["_source_revision"]
            ):
                raise ValueError("YAML graph changed before copying")
            output = os.open(
                target,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                stat.S_IMODE(before.st_mode),
                dir_fd=fd,
            )
            with os.fdopen(output, "wb") as stream:
                created = os.fstat(stream.fileno())
                stream.write(raw)
                stream.flush()
                os.fsync(stream.fileno())
                created = os.fstat(stream.fileno())
            for file, (old, new) in plan["_documents"].items():
                path = scene_path(root, file)
                if path.read_bytes() != old or not path.stat().st_mode & 0o222:
                    raise ValueError(
                        "YAML changed/read-only while applying; rollback requested"
                    )
                backup = path.with_name(
                    f".{path.name}.image-compositor-{uuid4().hex}.bak"
                )
                with os.fdopen(
                    os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb"
                ) as stream:
                    stream.write(old)
                    stream.flush()
                    os.fsync(stream.fileno())
                backups.append(str(backup.relative_to(root)))
                _replace(path, new, path.stat().st_mode)
                applied.append((path, old, new))
        except Exception as error:
            rollback_ok = True
            for path, old, new in reversed(applied):
                try:
                    if path.read_bytes() == new:
                        _replace(path, old, path.stat().st_mode)
                    else:
                        rollback_ok = False
                except OSError:
                    rollback_ok = False
            if not rollback_ok:
                raise ValueError(
                    "Refactor interrupted; external changes prevented rollback. "
                    "Keep both asset copies and inspect backups."
                ) from error
            if created is not None:
                current = os.stat(target, dir_fd=fd, follow_symlinks=False)
                if identity(current) == identity(created):
                    os.unlink(target, dir_fd=fd)
            raise
    return {
        "applied": True,
        "references_updated": len(plan["changes"]),
        "backups": backups,
        "original_retained": True,
    }
