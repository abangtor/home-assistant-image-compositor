"""Fetch a SHA-pinned official HA frontend for offline native-editor browser tests.

Test-only assets; never installed, bundled or served by the integration.
"""

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path
from urllib.request import urlretrieve
from zipfile import ZipFile

URL = (
    "https://files.pythonhosted.org/packages/4d/9c/"
    "9702c96f9702bf7ef3395d915411621176b9d13f22144faa860d0b6efb6b/"
    "home_assistant_frontend-20251203.3-py3-none-any.whl"
)
SHA256 = "8dc70e7aebf541d53c9d1aed02744dad9bbcb39330e4aa5713e3bf5cb62167e0"


def prepare(destination):
    destination.mkdir(parents=True, exist_ok=True)
    wheel = destination / "frontend.whl"
    if not wheel.exists():
        urlretrieve(URL, wheel)
    if sha256(wheel.read_bytes()).hexdigest() != SHA256:
        raise ValueError("Unexpected official frontend wheel checksum")
    chunks = []
    module = None
    app = None
    with ZipFile(wheel) as archive:
        for info in archive.infolist():
            if info.filename.startswith(
                "hass_frontend/static/"
            ) and info.filename.endswith(".json"):
                relative = Path(info.filename.removeprefix("hass_frontend/"))
                if ".." in relative.parts or relative.is_absolute():
                    raise ValueError("Unsafe fixture asset path")
                target = destination / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(archive.read(info))
            prefix = "hass_frontend/frontend_latest/"
            if not info.filename.startswith(prefix):
                continue
            filename = info.filename[len(prefix) :]
            if Path(filename).name != filename or not filename.endswith(".js"):
                continue
            content = archive.read(info)
            (destination / filename).write_bytes(content)
            if filename.startswith("app."):
                app = filename
            if re.match(r"^\d+\.", filename):
                chunks.append(filename)
                text = content.decode()
                needle = 'EM)("ha-code-editor")'
                if needle in text:
                    modules = list(
                        re.finditer(r"(\d+):function\(", text[: text.index(needle)])
                    )
                    module = int(modules[-1][1])
    if not app or not module:
        raise ValueError("Pinned frontend fixture layout changed")
    app_text = (destination / app).read_text()
    groups = list(
        re.finditer(
            r'Promise\.all\(\[([^\]]*\.e\("34310"\)[^\]]*)\]\)\.then\((\w+)\.bind\(\2,(\d+)\)\)',
            app_text,
        )
    )
    if not groups:
        raise ValueError("Pinned HA app editor dependencies were not found")
    group = min(groups, key=lambda match: len(match[1]))
    initial_chunks = re.findall(r'\.e\("(\d+)"\)', group[1])
    fixture = {
        "initial_chunks": initial_chunks,
        "app": app,
        "chunks": chunks,
        "module": module,
        "version": "20251203.3",
    }
    (destination / "fixture.json").write_text(json.dumps(fixture))
    print(f"Official HA frontend {fixture['version']} prepared at {destination}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    prepare(parser.parse_args().destination)
