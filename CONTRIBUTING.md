# Contributing

This is a skeleton, not a functioning renderer. Discuss scene-schema changes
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
Add tests for config flow, setup/unload, path confinement, template dependencies,
RGBA math, hue rotation, and corrupt/oversized image handling as those land.
