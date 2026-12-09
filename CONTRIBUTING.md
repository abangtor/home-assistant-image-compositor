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
