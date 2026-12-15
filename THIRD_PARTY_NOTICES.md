# Third-party assets

Image Compositor's own code is MIT licensed. Bundled Material Design Icons assets
retain their upstream licenses; they are not relicensed under this repository's MIT.

## Material Design Icons / Pictogrammers

- Package: `@mdi/font` 7.4.47, 7,447 named glyphs.
- Upstream: https://github.com/Templarian/MaterialDesign-Font
- Site: https://pictogrammers.com/library/mdi/
- Font/icons: Apache 2.0 as described in the upstream Pictogrammers Free License.
- The derived SCSS name/codepoint map is upstream non-font code covered by MIT.
- Original notice and full Apache license:
  `custom_components/image_compositor/assets/mdi/LICENSE.txt` and `APACHE-2.0.txt`.
- Exact npm archive URL and SHA-512 integrity are recorded in `PROVENANCE.json`.

`scripts/vendor_mdi.py` can reproduce the bundle and verifies the pinned archive
integrity before reading named archive members. Vendoring is a development step;
the installed integration makes no network requests to resolve or render icons.


## SVG rendering dependency

- `resvg-py` 0.5.0: https://github.com/baseplate-admin/resvg-py — MIT licensed.
- Installed as a pinned dependency, not vendored. Its wheel includes the upstream
  Rust SVG stack (`resvg`/`usvg`/`tiny-skia`) and dependency notices/licenses.
- Pillow's embedded default text font is used through `ImageFont.load_default`;
  no additional text font asset is copied into this repository.
