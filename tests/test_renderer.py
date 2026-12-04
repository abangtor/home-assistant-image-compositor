"""Ensure the skeleton cannot silently pretend it rendered a scene."""

import pytest

from custom_components.image_compositor.renderer import render_scene


def test_renderer_explicitly_unimplemented():
    with pytest.raises(NotImplementedError, match="not implemented"):
        render_scene({"version": 1, "layers": []})
