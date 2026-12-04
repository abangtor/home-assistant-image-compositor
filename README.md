# Image Compositor for Home Assistant

A HACS custom integration for **server-side, state-driven image composition**.
Intended for floorplans: stack a base image and conditional light overlays, then
expose the result as a native Home Assistant `image` entity.

> **0.0.1 is a skeleton, not a working renderer.** Setup creates an intentionally
> unavailable image entity. Scene YAML loading, Jinja evaluation, conditions,
> blending, alpha, opacity, hue, and automatic updates are **not implemented yet**.

## Intended capabilities

- YAML scenes with Home Assistant **Jinja2** templates (`{{ ... }}` / `{% ... %}`).
  “Inja” is a separate C++ template engine; this Python integration will use HA's
  native Jinja environment. JavaScript `${...}` expressions will not be supported.
- Ordered layers, native HA conditions, dynamic sources and state attributes.
- Preserve per-pixel source alpha; multiply it by layer opacity (0–1).
- Explicit hue rotation (degrees), saturation multiplier, and blend modes.
- Lossless RGBA PNG output via an `image` entity (HA has no `picture` entity
  platform; picture cards consume image/camera entities).
- Event-driven, debounced updates; no rendering on every dashboard fetch.

A camera wrapper may be added later. It is not needed for the initial image
platform, and a video stream is out of scope.

## Install the skeleton

This repository is structured for **HACS custom repositories**, not approved or
listed in the default HACS catalog, and not an official Home Assistant integration.

1. HACS → ⋮ → Custom repositories.
2. Add `https://github.com/abangtor/home-assistant-image-compositor` as **Integration**.
3. Download **Image Compositor**, then restart Home Assistant.
4. Settings → Devices & services → Add integration → **Image Compositor**.
5. Enter a display name and a relative scene path, e.g.
   `image_compositor/floorplan.yaml` (stored for future use; not read yet).

Manual alternative: copy `custom_components/image_compositor` into
`/config/custom_components/`, restart, then add the integration.
Minimum declared version: Home Assistant 2025.12.0.

**Do not install this expecting a rendered floorplan yet.** No deployment to a
live HA instance is performed by this repository's tooling.

## Proposed scene format (not executable yet)

```yaml
version: 1
canvas:
  width: 1920
  height: 1080
  background: "#00000000"
layers:
  - id: base_day
    conditions:
      - condition: state
        entity_id: sun.sun
        state: above_horizon
    source: /local/floorplan/tile/0725/base.jpeg

  - id: hall_light
    conditions:
      - condition: state
        entity_id: light.living_hall_leds_hall_indirect_light
        state: "on"
    source: /local/floorplan/tile/0725/light.living_hall_leds_hall_indirect_light.red.png
    opacity: >-
      {{ (state_attr('light.living_hall_leds_hall_indirect_light', 'brightness')
          | float(0)) / 255 }}
    hue: >-
      {{ (state_attr('light.living_hall_leds_hall_indirect_light', 'hs_color')
          or [0, 0])[0] }}
    blend_mode: lighten
```

See [the full adapted example](examples/floorplan.yaml) and
[the proposed contract and architecture](docs/design.md). The full example
handles white versus colored light modes, saturation, and a fallback night base.
The schema is a design proposal and may change before the renderer is implemented.

## Repository contents

- `custom_components/image_compositor/`: setup/unload, config flow, image entity,
  cached-frame model, explicit unimplemented renderer boundary.
- `examples/`: proposed YAML/Jinja floorplan scene.
- `docs/design.md`: rendering semantics, security constraints and roadmap.
- `tests/`: flow validation, duplicate handling, setup/unload, unavailable-image
  behavior, cached output and renderer-stub tests.
- `.github/workflows/validate.yml`: pytest, Ruff, HACS and hassfest validation.

## Development

See [CONTRIBUTING.md](CONTRIBUTING.md). Licensed under [MIT](LICENSE).
