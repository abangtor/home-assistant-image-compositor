"""Vendor the pinned MDI font and glyph map, verifying npm's SHA-512 integrity.

Development-only command; the installed integration never downloads icons.
"""

import base64
import hashlib
import io
import json
import re
import tarfile
import urllib.request
from pathlib import Path

VERSION = "7.4.47"
INTEGRITY = (
    "sha512-43MtGpd585SNzHZPcYowu/84Vz2a2g31TvPMTm9uTiCSWzaheQySUcSyUH/"
    "46fPnuPQWof2yd0pGBtzee/IQWw=="
)
URL = f"https://registry.npmjs.org/@mdi/font/-/font-{VERSION}.tgz"
DESTINATION = (
    Path(__file__).resolve().parents[1]
    / "custom_components/image_compositor/assets/mdi"
)


if __name__ == "__main__":
    with urllib.request.urlopen(URL, timeout=30) as response:
        data = response.read()
    actual = "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode()
    if actual != INTEGRITY:
        raise ValueError("MDI archive integrity mismatch")
    DESTINATION.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as archive:
        # Read only named archive members; never extract arbitrary paths.
        for source, target in (
            (
                "package/fonts/materialdesignicons-webfont.ttf",
                "materialdesignicons.ttf",
            ),
            ("package/LICENSE", "LICENSE.txt"),
        ):
            (DESTINATION / target).write_bytes(archive.extractfile(source).read())
        variables = archive.extractfile("package/scss/_variables.scss").read().decode()
    glyphs = {
        name: int(code, 16)
        for name, code in re.findall(r'"([a-z0-9-]+)": ([A-F0-9]+)', variables)
    }
    if len(glyphs) < 7000:
        raise ValueError("Incomplete MDI glyph map")
    (DESTINATION / "codepoints.json").write_text(
        json.dumps(glyphs, sort_keys=True) + "\n"
    )
    (DESTINATION / "PROVENANCE.json").write_text(
        json.dumps(
            {
                "package": "@mdi/font",
                "version": VERSION,
                "url": URL,
                "integrity": INTEGRITY,
                "glyph_count": len(glyphs),
                "source": "https://github.com/Templarian/MaterialDesign-Font",
            },
            indent=2,
        )
        + "\n"
    )
    with urllib.request.urlopen(
        "https://www.apache.org/licenses/LICENSE-2.0.txt", timeout=30
    ) as response:
        (DESTINATION / "APACHE-2.0.txt").write_bytes(response.read())
    print(f"Vendored MDI {VERSION}: {len(glyphs)} icons")
