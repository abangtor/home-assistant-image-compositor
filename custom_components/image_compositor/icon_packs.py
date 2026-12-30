"""Bounded local SVG directory / Iconify manifest packs, never executable code."""

import json
import os
import re
import stat
from pathlib import Path
from xml.etree import ElementTree as ET

import voluptuous as vol

PREFIX = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,127}$")
MAX_SVG_BYTES = 256 * 1024
MAX_MANIFEST_BYTES = 2 * 1024 * 1024


def local_path(value):
    """Pack paths are literal config-root-relative paths, not templates or URLs."""
    if (
        not isinstance(value, str)
        or not value
        or len(value) > 512
        or value.startswith("/")
        or any(c in value for c in ("\\", ":", "\x00", "{", "}"))
        or any(p in ("..", ".", "") for p in value.split("/"))
    ):
        raise vol.Invalid(
            "Icon pack paths must be literal configuration-relative paths"
        )
    return value


def validate_icon_packs(value):
    if not isinstance(value, dict) or len(value) > 32:
        raise vol.Invalid("icon_packs must be a mapping of at most 32 prefixes")
    for prefix, config in value.items():
        if (
            not isinstance(prefix, str)
            or not PREFIX.fullmatch(prefix)
            or prefix == "mdi"
        ):
            raise vol.Invalid("Invalid icon prefix (mdi is reserved)")
        if not isinstance(config, dict) or set(config) not in (
            {"directory"},
            {"manifest"},
        ):
            raise vol.Invalid("Icon pack needs exactly directory or manifest")
        local_path(next(iter(config.values())))
    return value


def unique_object(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"Duplicate icon manifest key: {key}")
        result[key] = value
    return result


class IconPackLoader:
    """Per-render file memoization; expose all file stamps to renderer caches."""

    def __init__(self, root, packs):
        self.root = Path(root).resolve()
        self.packs = validate_icon_packs(packs)
        self.stats = {}
        self.documents = {}
        self.manifests = {}
        self.bytes_read = 0

    def path(self, name):
        local_path(name)
        path = self.root
        for part in name.split("/"):
            path = path / part
            if path.is_symlink():
                raise ValueError("Icon pack symlinks are forbidden")
        if not path.resolve().is_relative_to(self.root):
            raise ValueError("Icon pack path escapes configuration directory")
        return path

    def read(self, name, limit):
        path = self.path(name)
        if path not in self.documents:
            # Walk with directory FDs too, so swapping an ancestor for a symlink
            # between inspection and open cannot escape the configured root.
            directory = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                parts = name.split("/")
                for part in parts[:-1]:
                    next_directory = os.open(
                        part,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=directory,
                    )
                    os.close(directory)
                    directory = next_directory
                fd = os.open(
                    parts[-1],
                    os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                    dir_fd=directory,
                )
            finally:
                os.close(directory)
            with os.fdopen(fd, "rb") as stream:
                info = os.fstat(stream.fileno())
                if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
                    raise ValueError(
                        "Icon pack file is not regular or exceeds its size limit"
                    )
                raw = stream.read(limit + 1)
                after = os.fstat(stream.fileno())

                def stamp(s):
                    return (s.st_mtime_ns, s.st_ctime_ns, s.st_size)

                if len(raw) > limit or stamp(info) != stamp(after):
                    raise ValueError("Icon pack file changed or exceeds its size limit")
            self.stats[path] = stamp(info)
            self.documents[path] = raw
            self.bytes_read += len(raw)
        raw = self.documents[path]
        if len(raw) > limit:
            raise ValueError("Icon pack file exceeds its size limit")
        return raw

    def resolve(self, name):
        if not isinstance(name, str) or name.count(":") != 1:
            raise ValueError("Icon must be a prefix:name such as mdi:home or my:boat")
        prefix, icon = name.split(":")
        if not NAME.fullmatch(icon):
            raise ValueError("Invalid local icon name")
        if prefix not in self.packs:
            raise ValueError(f"Unknown icon pack prefix: {prefix}")
        pack = self.packs[prefix]
        if "directory" in pack:
            return self.read(f"{pack['directory']}/{icon}.svg", MAX_SVG_BYTES)
        manifest = pack["manifest"]
        if manifest not in self.manifests:
            try:
                data = json.loads(
                    self.read(manifest, MAX_MANIFEST_BYTES),
                    object_pairs_hook=unique_object,
                )
            except (UnicodeError, RecursionError) as err:
                raise ValueError("Invalid icon manifest JSON") from err
            if (
                not isinstance(data, dict)
                or not isinstance(data.get("icons"), dict)
                or len(data["icons"]) > 10000
            ):
                raise ValueError(
                    "Icon manifest needs an icons mapping of at most 10000 names"
                )
            self.manifests[manifest] = data
        data = self.manifests[manifest]
        item = data["icons"].get(icon)
        if item is None:
            raise ValueError(f"Unknown icon {name} in manifest")
        if isinstance(item, str):
            try:
                local_path(item)
            except vol.Invalid as err:
                raise ValueError(str(err)) from err
            if not item.lower().endswith(".svg"):
                raise ValueError("Icon manifest file entries must point to SVG files")
            relative = (Path(manifest).parent / item).as_posix()
            return self.read(relative, MAX_SVG_BYTES)
        if not isinstance(item, dict) or not isinstance(item.get("body"), str):
            raise ValueError(
                "Icon manifest entries must be SVG filenames or Iconify bodies"
            )
        if any(k in item or k in data for k in ("rotate", "hFlip", "vFlip")):
            raise ValueError(
                "Iconify flip/rotate metadata is unsupported; "
                "bake transforms into the SVG body"
            )
        dimensions = []
        for key, default in (("left", 0), ("top", 0), ("width", 16), ("height", 16)):
            number = item.get(key, data.get(key, default))
            if type(number) not in (float, int):
                raise ValueError("Iconify dimensions must be numeric")
            dimensions.append(str(number))
        root = ET.Element(
            "svg",
            {"xmlns": "http://www.w3.org/2000/svg", "viewBox": " ".join(dimensions)},
        )
        # The body is validated as strict SVG before any native rasterizer call.
        head = ET.tostring(root, encoding="unicode").removesuffix(" />")
        raw = (head + ">" + item["body"] + "</svg>").encode()
        if len(raw) > MAX_SVG_BYTES:
            raise ValueError("Icon SVG exceeds 256 KiB")
        return raw


def clean_icon_svg(raw):
    """Discard inert export metadata, not SVG styling or executable content."""
    try:
        text = raw.decode("utf-8")
        text = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
        text = re.sub(r"^\s*<\?xml\s[^?]*\?>", "", text, count=1)
        if "<!" in text or "<?" in text:
            raise ValueError(
                "Icon SVG DTD, entities and processing instructions forbidden"
            )
        root = ET.fromstring(text)
    except (UnicodeError, ET.ParseError) as err:
        raise ValueError(f"Invalid icon SVG: {err}") from err
    for parent in root.iter():
        for child in list(parent):
            if child.tag == "{http://www.w3.org/2000/svg}metadata":
                parent.remove(child)
    return ET.tostring(root, encoding="utf-8")
