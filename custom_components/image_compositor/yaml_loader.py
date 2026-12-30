"""Safe, bounded HA-style includes confined to the configuration directory."""

import os
from pathlib import Path

import yaml
from yaml.constructor import ConstructorError
from yaml.nodes import MappingNode, Node, ScalarNode, SequenceNode

from .availability import availability_templates
from .template_library import PARAMETER_NAME, ParameterRef, merge_templates

MAX_DOCUMENT_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 4 * 1024 * 1024
MAX_DOCUMENTS = 256
MAX_DEPTH = 16
MAX_DIRECTORY_ENTRIES = 4096


class SceneYamlReader:
    """One reader per load: no global state, Python tags, secrets or env expansion."""

    def __init__(self, root, overrides=None):
        self.root = Path(root).resolve(strict=True)
        self.overrides = overrides or {}
        self.documents = {}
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
        if path in self.overrides:
            raw = self.overrides[path]
        else:
            with path.open("rb") as stream:
                raw = stream.read(MAX_DOCUMENT_BYTES + 1)
        if len(raw) > MAX_DOCUMENT_BYTES:
            raise ValueError("Scene YAML document exceeds 1 MiB")
        self.documents[path] = raw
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


class IncludedValueNode(Node):
    """Internal node carrying an already safe-constructed value; never a YAML tag."""

    id = "included value"

    def __init__(self, value, mark):
        super().__init__("tag:yaml.org,2002:str", value, mark.start_mark, mark.end_mark)


def merge_variable_maps(current, incoming, *, overwrite=False, depth=0, active=None):
    """Merge variable namespaces without reordering declarations or mutating sources."""
    if depth > 16:
        raise ValueError("Scene variable merges exceed 16 levels")
    active = set() if active is None else active
    pair = (id(current), id(incoming))
    if pair in active:
        raise ValueError("Circular scene variable merge")
    active.add(pair)
    result = dict(current)
    try:
        for key, value in incoming.items():
            if key not in result:
                result[key] = value
            elif isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = merge_variable_maps(
                    result[key],
                    value,
                    overwrite=overwrite,
                    depth=depth + 1,
                    active=active,
                )
            elif overwrite:
                result[key] = value
    finally:
        active.remove(pair)
    return result


def compose_scene(data, sources, explicit):
    """Compose scene-root collections; keep normal YAML semantics elsewhere."""
    if (
        not isinstance(data, dict)
        or not any(
            key in data
            for key in ("layers", "templates", "availability_template", "icon_packs")
        )
        or not sources
    ):
        return data
    if "layers" in data and "layers" not in explicit:
        layers = []
        for source in sources:
            if "layers" in source:
                if not isinstance(source["layers"], list):
                    raise ValueError("Merged scene layers must be lists")
                layers.extend(source["layers"])
        data["layers"] = layers
    templates = {}
    for source in sources:
        if "templates" in source:
            templates = merge_templates(templates, source["templates"])
    if "templates" in explicit:
        templates = merge_templates(templates, data["templates"], overwrite=True)
    if templates or "templates" in data:
        data["templates"] = templates
    packs = {}
    for source in sources:
        if "icon_packs" in source:
            if not isinstance(source["icon_packs"], dict):
                raise ValueError("Merged icon_packs must be mappings")
            for prefix, definition in source["icon_packs"].items():
                packs.setdefault(prefix, definition)
    if "icon_packs" in explicit:
        if not isinstance(data["icon_packs"], dict):
            raise ValueError("Scene icon_packs must be a mapping")
        packs.update(data["icon_packs"])
    if packs or "icon_packs" in data:
        data["icon_packs"] = packs
    variables = {}
    for source in sources:
        if "variables" in source:
            if not isinstance(source["variables"], dict):
                raise ValueError("Merged scene variables must be mappings")
            variables = merge_variable_maps(variables, source["variables"])
    if "variables" in explicit:
        if not isinstance(data["variables"], dict):
            raise ValueError("Scene variables must be a mapping")
        variables = merge_variable_maps(variables, data["variables"], overwrite=True)
    if variables or "variables" in data:
        data["variables"] = variables
    watched, seen = [], set()
    watch_sources = [
        source["watch_entities"] for source in sources if "watch_entities" in source
    ]
    if "watch_entities" in explicit:
        watch_sources.append(data["watch_entities"])
    for entities in watch_sources:
        if not isinstance(entities, list) or any(
            not isinstance(x, str) for x in entities
        ):
            raise ValueError("Scene watch_entities must be lists of entity IDs")
        for entity in entities:
            if entity not in seen:
                seen.add(entity)
                watched.append(entity)
    if watch_sources:
        data["watch_entities"] = watched
    availability = [
        source["availability_template"]
        for source in sources
        if "availability_template" in source
    ]
    if "availability_template" in explicit:
        availability.append(data["availability_template"])
    # Opt into additive composition with a list; scalar-only merges retain YAML
    # precedence for existing scenes. Normalize before concatenating includes.
    if any(isinstance(value, list) for value in availability):
        data["availability_template"] = availability_templates(availability)
    return data


class IncludeLoader(yaml.SafeLoader):
    """Allowlist include constructors without modifying PyYAML's global loader."""

    def __init__(self, stream, reader, path):
        super().__init__(stream)
        self.reader = reader
        self.path = path
        self._flattening = set()
        self._document_root = None
        self._scene_sources = []
        self._explicit_root_keys = set()

    def construct_document(self, node):
        self._document_root = node
        data = super().construct_document(node)
        return compose_scene(data, self._scene_sources, self._explicit_root_keys)

    def construct_object(self, node, deep=False):
        if isinstance(node, IncludedValueNode):
            return node.value
        return super().construct_object(node, deep=deep)

    def _merge_node(self, node, depth=0):
        """Resolve includes to structural nodes before PyYAML flattens merge keys."""
        if depth > 16:
            raise ConstructorError(
                "while merging YAML",
                node.start_mark,
                "merge sequences exceed 16 nesting levels",
                node.start_mark,
            )
        if isinstance(node, ScalarNode) and node.tag in INCLUDE_TAGS:
            value = self.construct_object(node, deep=True)

            def mapping(item):
                if not isinstance(item, dict):
                    raise ConstructorError(
                        "while merging included YAML",
                        node.start_mark,
                        "expected a mapping or list of mappings",
                        node.start_mark,
                    )
                return MappingNode(
                    "tag:yaml.org,2002:map",
                    [
                        (IncludedValueNode(k, node), IncludedValueNode(v, node))
                        for k, v in item.items()
                    ],
                    node.start_mark,
                    node.end_mark,
                )

            if isinstance(value, list):
                return SequenceNode(
                    "tag:yaml.org,2002:seq",
                    [mapping(item) for item in value],
                    node.start_mark,
                    node.end_mark,
                )
            return mapping(value)
        if isinstance(node, SequenceNode):
            values = []
            for item in node.value:
                resolved = self._merge_node(item, depth + 1)
                if (
                    isinstance(item, ScalarNode)
                    and item.tag in INCLUDE_TAGS
                    and isinstance(resolved, SequenceNode)
                ):
                    values.extend(resolved.value)
                else:
                    values.append(resolved)
            return SequenceNode(node.tag, values, node.start_mark, node.end_mark)
        return node

    def flatten_mapping(self, node):
        if node in self._flattening:
            raise ConstructorError(
                "while constructing a mapping",
                node.start_mark,
                "circular YAML merge alias",
                node.start_mark,
            )
        self._flattening.add(node)
        try:
            for index, (key, value) in enumerate(node.value):
                if key.tag == "tag:yaml.org,2002:merge":
                    expanded = self._merge_node(value)
                    node.value[index] = (key, expanded)
                    if node is self._document_root:
                        members = (
                            expanded.value
                            if isinstance(expanded, SequenceNode)
                            else [expanded]
                        )
                        for member in members:
                            # Let the normal constructor report invalid merge types.
                            if isinstance(member, MappingNode):
                                self._scene_sources.append(
                                    self.construct_object(member, deep=True)
                                )
                elif node is self._document_root:
                    self._explicit_root_keys.add(self.construct_object(key))
            # Standard YAML handles nested/non-scene mappings. Scene-root collection
            # composition runs after construction, with explicit layer overrides.
            super().flatten_mapping(node)
        finally:
            self._flattening.remove(node)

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


INCLUDE_TAGS = {
    "!include",
    *[
        f"!include_dir_{kind}"
        for kind in ("list", "named", "merge_list", "merge_named")
    ],
}


def parameter(loader, node):
    name = loader.construct_scalar(node)

    if not PARAMETER_NAME.fullmatch(name):
        raise ValueError("!param requires one parameter name")
    return ParameterRef(name)


IncludeLoader.add_constructor("!param", parameter)
IncludeLoader.add_constructor("!include", include)
for _kind in ("list", "named", "merge_list", "merge_named"):
    IncludeLoader.add_constructor(f"!include_dir_{_kind}", include_directory)
