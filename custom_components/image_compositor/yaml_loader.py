"""Safe, bounded HA-style includes confined to the configuration directory."""

import os
from pathlib import Path

import yaml

MAX_DOCUMENT_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024
MAX_DOCUMENTS = 256
MAX_DEPTH = 16
MAX_DIRECTORY_ENTRIES = 4096


class SceneYamlReader:
    """One reader per load: no global state, Python tags, secrets or env expansion."""

    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        self.active = []
        self.document_count = 0
        self.total_bytes = 0
        self.include_count = 0
        self.directory_entries = 0

    def resolve(self, path, *, directory=False):
        path = Path(path).resolve(strict=True)
        if not path.is_relative_to(self.root):
            raise ValueError(
                "YAML includes must stay inside the configuration directory"
            )
        if not (path.is_dir() if directory else path.is_file()):
            raise ValueError("YAML include has the wrong file/directory type")
        return path

    def read(self, path):
        path = self.resolve(path)
        if path in self.active:
            chain = " -> ".join(
                str(p.relative_to(self.root)) for p in (*self.active, path)
            )
            raise ValueError(f"Circular YAML include: {chain}")
        if len(self.active) >= MAX_DEPTH:
            raise ValueError(f"YAML includes exceed {MAX_DEPTH} document levels")
        self.document_count += 1
        if self.document_count > MAX_DOCUMENTS:
            raise ValueError(f"YAML includes exceed {MAX_DOCUMENTS} documents")
        with path.open("rb") as stream:
            raw = stream.read(MAX_DOCUMENT_BYTES + 1)
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise ValueError("Scene YAML document exceeds 1 MiB")
        self.total_bytes += len(raw)
        if self.total_bytes > MAX_TOTAL_BYTES:
            raise ValueError("Scene YAML includes exceed the 4 MiB total budget")
        self.active.append(path)
        loader = IncludeLoader(raw, self, path)
        try:
            return loader.get_single_data()
        except yaml.YAMLError as err:
            raise ValueError(
                f"Invalid YAML in {path.relative_to(self.root)}: {err}"
            ) from err
        finally:
            loader.dispose()
            self.active.pop()

    def directory_files(self, path):
        directory = self.resolve(path, directory=True)
        paths = []

        def on_error(error):
            raise error

        for parent, dirs, files in os.walk(
            directory, followlinks=False, onerror=on_error
        ):
            self.directory_entries += len(dirs) + len(files)
            if self.directory_entries > MAX_DIRECTORY_ENTRIES:
                raise ValueError("YAML include directory exceeds the entry limit")
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for name in sorted(files):
                if (
                    name.startswith(".")
                    or name == "secrets.yaml"
                    or Path(name).suffix.lower() not in {".yaml", ".yml"}
                ):
                    continue
                paths.append(Path(parent) / name)
                if len(paths) > MAX_DOCUMENTS:
                    raise ValueError(
                        "YAML include directory exceeds the document limit"
                    )
        # Deterministic ordering across all nested folders, not filesystem order.
        return sorted(paths, key=lambda p: p.relative_to(directory).as_posix())


class IncludeLoader(yaml.SafeLoader):
    """Allowlist include constructors without modifying PyYAML's global loader."""

    def __init__(self, stream, reader, path):
        super().__init__(stream)
        self.reader = reader
        self.path = path

    def target(self, node):
        self.reader.include_count += 1
        if self.reader.include_count > MAX_DOCUMENTS:
            raise ValueError("YAML includes exceed the reference limit")
        value = self.construct_scalar(node)
        if not value.strip() or any(char in value for char in ("\x00", "\\", ":")):
            raise ValueError("YAML include needs a local file or directory path")
        # Relative to the including file, including nested include documents.
        return self.path.parent / value


def include(loader, node):
    return loader.reader.read(loader.target(node))


def include_directory(loader, node):
    tag = node.tag.removeprefix("!include_dir_")
    result = [] if tag in {"list", "merge_list"} else {}
    for path in loader.reader.directory_files(loader.target(node)):
        value = loader.reader.read(path)
        if tag == "list":
            result.append(value)
        elif tag == "named":
            if path.stem in result:
                raise ValueError(f"Duplicate !include_dir_named key: {path.stem}")
            result[path.stem] = value
        elif tag == "merge_list":
            if not isinstance(value, list):
                raise ValueError(
                    f"!include_dir_merge_list requires a list in {path.name}"
                )
            result.extend(value)
        elif tag == "merge_named":
            if not isinstance(value, dict):
                raise ValueError(
                    f"!include_dir_merge_named requires a mapping in {path.name}"
                )
            result.update(value)
    return result


IncludeLoader.add_constructor("!include", include)
for _kind in ("list", "named", "merge_list", "merge_named"):
    IncludeLoader.add_constructor(f"!include_dir_{_kind}", include_directory)
