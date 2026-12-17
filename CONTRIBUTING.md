# Contributing

This is an early functional renderer. Discuss scene-schema changes
before implementing them. See `docs/design.md` for the intended architecture.

```sh
python3.13 -m venv .venv
. .venv/bin/activate
pip install -r requirements-dev.txt
ruff check .
ruff format --check .
pytest -q
```

Never commit house images, HA tokens, private state dumps, or `/config` contents.
Keep tests focused on rendering math, path safety and Home Assistant lifecycle.
Do not add broad test scaffolding for small changes.


## Configuration documentation

When adding/changing a field, update `docs/configuration.md` in the same change:
include its location (UI vs scene vs dashboard), type, effective default, units,
range/enumeration, template support and interactions. Check the executable scene,
layout, icon, animation/sequence schemas and config-flow selectors, including
runtime validation in `renderer.py` / `icons.py`; do not copy an older prose limit.
Keep tutorial links pointed at those tables, and validate fenced scene examples
with the shared loader/native template-condition compilation. Read-only entity
attributes and diagnostics are not configuration options and must stay separate.


## Rendering optimizations

Keep cold-reference output tests alongside warm-cache updates, including source
metadata/deletion/path checks, order/geometry changes, force/reload, failed-build
last-good behavior and byte/pixel equivalence. For a deliberately different raster
mode, state the opt-in contract and test coordinates/output sizes instead of
claiming identical antialiasing. Exercise cache pressure and retain no unaccounted
full-frame baseline or mutable shared backdrop. Check new read-only counters in
`docs/configuration.md` and `docs/performance.md`.

Use deterministic benchmark fixtures that change an appearance on every update;
compare all outputs, not only the last frame. Keep unrelated cache/encoding knobs
constant and report cold/warm scope rather than an HA/browser latency guarantee.
Run the relevant script under `PYTHONPATH=.`; the current examples are listed in
[the benchmark guide](docs/performance.md#reproducible-development-benchmark).


## Visual editor tests

```sh
npm ci --ignore-scripts
npm run check
npm test
npx playwright install chromium
npm run test:browser
```

Browser tests use a local synthetic scene/API server, never a live HA instance.
`CHROMIUM_PATH` can select an existing compatible Chromium binary for development;
CI installs Playwright's matching Chromium. Screenshots default to
`/tmp/image-compositor-editor` (`SCREENSHOT_DIR` overrides it). Test permissions,
semantic source/settings CAS, source/state render freshness, untouched-axis
precision, YAML byte preservation, root-only validation, native Options access,
no automatic saves/retries and both touch/mouse input. Do not turn backend saves
into source round-trip YAML rewrites or leak saved path/ID mappings in diagnostics.

For draft previews, assert live frame identity/cache/options and source bytes stay
unchanged, enforce admin/CAS/state/throttle checks, test reverse sequences/imports/
SVG/group first samples, and discard out-of-order responses in the browser. Keep
undo local and bounded; drag cancellation must not add a history step. Verify
search, zoom overflow, nudge/alignment, dirty baseline and mobile touch together.

Explicit YAML source editing is intentionally separate from position saves. Test
raw graph/settings CAS, in-memory whole-scene validation, Jinja/conditions, private
byte-exact backups, atomic replacements and invalid-scene repair. Never allow
arbitrary/hidden/secrets files, silently merge position drafts, or flatten includes.


### Native HA code-editor browser checks

`npm test` covers raw field bindings, native component events, loading races,
read-only state and fallback. `npm run test:browser` uses the plain-text fallback
with mocked HA APIs. To also run the real native editor against the supported
baseline frontend (no running HA needed):

```sh
python tests/prepare_native_frontend.py /tmp/image-compositor-ha-frontend
NATIVE_HA_FRONTEND_DIR=/tmp/image-compositor-ha-frontend npm run test:browser
```

The preparation downloads the official `home-assistant-frontend==20251203.3` wheel
(about 98 MB), verifies its SHA-256 and stages JS/JSON test assets outside the repo.
No package is installed or deployed. Set `CHROMIUM_PATH` if using an existing
compatible local Chromium instead of Playwright's browser. CI runs both paths on
desktop/mobile. Native checks include highlighting, folding, completion,
search/fullscreen, file-isolated undo, Save shortcuts and explicit confirmations.
