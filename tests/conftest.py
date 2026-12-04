"""Enable custom integrations in the isolated HA test instance."""

import pytest


@pytest.fixture(autouse=True)
def custom_integrations(enable_custom_integrations):
    """Allow HA to load the integration under test."""
