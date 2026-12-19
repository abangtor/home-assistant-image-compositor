"""Confirmed static reference edits with rollback copies and an original asset alias."""

import ast
import hashlib
import json
import os
import stat
import tempfile
from pathlib import Path
from uuid import uuid4

import yaml
from jinja2 import Environment, TemplateSyntaxError
from yaml.nodes import MappingNode, ScalarNode, SequenceNode
from yaml.tokens import ScalarToken

from .asset_manage import asset_directory, identity, inspect_fd
from .asset_upload import upload_name
from .asset_usage import local_path
from .scene import load_scene, scene_path
from .source_editor import SourceReader, read_sources


def prepare_refactor(
    root,
    name,
    folder,
    filename,
    target,
    expected,
    *,
    scenes=None,
    protected=None,
    extended=False,
):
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
    source = (directory / "assets" / folder / filename).resolve()
    names = list(dict.fromkeys([name, *(scenes or [])]))
    protected = list(dict.fromkeys(protected or []))
    if len(set(names + protected)) > 32:
        raise ValueError("Global planning supports at most 32 registered scenes")
    reports = {}
    documents = {}
    changes = []
    graphs = {}
    unresolved = nodes = 0
    known = {}
    for scene in names:
        report = scan_graph(root, scene, source, filename, target, extended)
        reports[scene] = report
        graphs[scene] = report["graph"]["source_revision"]
        nodes += report["nodes"]
        unresolved += report["unresolved"]
        for file, text in report["graph"]["files"].items():
            if file in known and known[file] != text:
                raise ValueError("Sources changed during global planning")
            known[file] = text
        if (
            nodes > 100000
            or len(known) > 64
            or sum(len(text.encode()) for text in known.values()) > 8 * 1024 * 1024
        ):
            raise ValueError("Global reference graph exceeds budget")
        for file, pair in report["documents"].items():
            if file in documents and documents[file] != pair:
                raise ValueError("Shared include resolves differently across scenes")
            documents[file] = pair
        for row in report["changes"]:
            if not any(
                r["filename"] == row["filename"] and r["offset"] == row["offset"]
                for r in changes
            ):
                changes.append(row)
    for scene, report in reports.items():
        for file, pair in documents.items():
            if file in report["graph"]["files"] and file not in report["documents"]:
                raise ValueError(
                    "Shared include has ambiguous scene-relative references"
                )
    for scene in protected:
        graph = read_sources(root, scene, locations=False)
        if graph["error"]:
            raise ValueError(
                "Cannot safely inspect another registered scene's include graph"
            )
        graphs[scene] = graph["source_revision"]
        if set(graph["files"]) & set(documents):
            raise ValueError(
                "Changed include is shared with an unselected/editor-disabled "
                "scene; enable and include its scope explicitly"
            )
    if not changes:
        raise ValueError(
            "No definite references found; computed paths remain unresolved"
        )
    if len(changes) > 256 or len(json.dumps(changes).encode()) > 256 * 1024:
        raise ValueError("Reference preview exceeds 256 edits/256 KiB")
    for scene in names:
        load_scene(
            root,
            scene,
            SourceReader(
                root,
                {scene_path(root, file): raw for file, (_, raw) in documents.items()},
            ),
        )
    token = hashlib.sha256(
        json.dumps(
            [graphs, expected, folder, filename, target, extended, changes],
            ensure_ascii=False,
            sort_keys=True,
        ).encode()
    ).hexdigest()
    return {
        "token": token,
        "changes": changes,
        "unresolved": unresolved,
        "scenes": names,
        "original_retained": True,
        "scope": "Registered selected YAML/include graphs. Explicit path fields"
        + (
            " plus reviewed variable/parameter values and literal paths inside Jinja"
            if extended
            else ""
        )
        + ". Computed names and helper overrides remain unchanged; "
        "original asset retained.",
        "_documents": documents,
        "_source_revision": graphs[name],
        "_graph_revisions": graphs,
    }


def verify_graphs(root, plan):
    if any(
        read_sources(root, name, locations=False)["source_revision"] != rev
        for name, rev in plan["_graph_revisions"].items()
    ):
        raise ValueError("YAML graph changed; preview again")


def rewrite_jinja(value, root, directory, source, filename, target):
    if len(value.encode()) > 4096:
        return None
    try:
        Environment().parse(value)
        cursor = 0
        edits = []
        for _, kind, raw in Environment().lex(value):
            pos = value.find(raw, cursor)
            if pos < 0:
                return None
            cursor = pos + len(raw)
            if kind != "string":
                continue
            try:
                literal = ast.literal_eval(raw)
            except (ValueError, SyntaxError):
                continue
            if (
                isinstance(literal, str)
                and literal.endswith(filename)
                and local_path(root, directory, literal) == source
            ):
                edits.append(
                    (
                        pos,
                        cursor,
                        json.dumps(
                            literal[: -len(filename)] + target, ensure_ascii=False
                        ),
                    )
                )
        if not edits:
            return None
        for start, end, new in reversed(edits):
            value = value[:start] + new + value[end:]
        Environment().parse(value)
        return value
    except (TemplateSyntaxError, RecursionError):
        return None


def scan_graph(root, name, source, filename, target, extended):
    directory = scene_path(root, name).parent
    graph = read_sources(root, name, locations=False)
    if graph["error"]:
        raise ValueError("Repair the complete YAML graph before refactoring")
    documents, changes, unresolved = {}, [], 0
    visited = 0
    for file, text in graph["files"].items():
        tree = yaml.compose(text, Loader=yaml.SafeLoader)
        tokens = [t for t in yaml.scan(text) if isinstance(t, ScalarToken)]
        replacements, pending, active = {}, [(tree, False, 0, False, False)], set()
        while pending:
            node, semantic, depth, leaving, binding = pending.pop()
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
                new_value = None
                kind = "literal path"
                dynamic = "{{" in node.value or "{%" in node.value or "{#" in node.value
                if dynamic and (semantic or binding):
                    unresolved += 1
                    if extended and (semantic or binding):
                        new_value = rewrite_jinja(
                            node.value, root, directory, source, filename, target
                        )
                        kind = "Jinja string literal"
                elif local_path(root, directory, node.value) == source:
                    if (semantic or extended and binding) and node.value.endswith(
                        filename
                    ):
                        new_value = node.value[: -len(filename)] + target
                        if binding and not semantic:
                            kind = "variable/parameter candidate"
                    else:
                        unresolved += 1
                if new_value is None:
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
                replacement = new_value
                ending = text[token.start_mark.index : token.end_mark.index]
                separator = (
                    "\r\n"
                    if ending.endswith("\r\n")
                    else "\n"
                    if ending.endswith("\n")
                    else ""
                )
                replacements[key] = (
                    json.dumps(replacement, ensure_ascii=False) + separator
                )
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
                            "kind": kind,
                            "scene": name,
                        }
                    )
                    if len(changes) > 256:
                        raise ValueError("Refactoring exceeds 256 reference edits")
                continue
            if id(node) in active:
                raise ValueError("Recursive YAML aliases require manual refactoring")
            active.add(id(node))
            pending.append((node, semantic, depth, True, binding))
            if isinstance(node, MappingNode):
                for key, value in node.value:
                    label = key.value if isinstance(key, ScalarNode) else ""
                    pending.append(
                        (
                            value,
                            label in {"source", "animated_source", "frames", "font"},
                            depth + 1,
                            False,
                            (
                                binding
                                or label in {"variables", "parameters", "defaults"}
                            )
                            and label != "description",
                        )
                    )
            elif isinstance(node, SequenceNode):
                pending.extend(
                    (value, semantic, depth + 1, False, binding) for value in node.value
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
    load_scene(
        root,
        name,
        SourceReader(
            root, {scene_path(root, f): new for f, (_, new) in documents.items()}
        ),
    )
    return {
        "documents": documents,
        "changes": changes,
        "unresolved": unresolved,
        "graph": graph,
        "nodes": visited,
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


def apply_refactor(
    root,
    name,
    folder,
    filename,
    target,
    expected,
    token,
    *,
    scenes=None,
    protected=None,
    extended=False,
):
    plan = prepare_refactor(
        root,
        name,
        folder,
        filename,
        target,
        expected,
        scenes=scenes,
        protected=protected,
        extended=extended,
    )
    if token != plan["token"]:
        raise ValueError("Refactor plan changed; preview again")
    root = Path(root).resolve(strict=True)
    backups, applied, created = [], [], None
    verify_graphs(root, plan)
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
            verify_graphs(root, plan)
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
