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
