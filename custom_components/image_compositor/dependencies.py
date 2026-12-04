"""Entity/domain dependencies from HA conditions and native Jinja render info."""

from homeassistant.core import valid_entity_id
from homeassistant.helpers import condition
from homeassistant.helpers.template import Template


class SceneDependencies:
    """Collect a snapshot's dependencies without rate-limiting state events."""

    def __init__(self):
        self.entities = set()
        self.domains = set()
        self.all_states = False

    def add_render(self, info):
        self.entities.update(info.entities)
        self.domains.update(info.domains)
        self.domains.update(info.domains_lifecycle)
        self.all_states |= bool(
            info.all_states or info.all_states_lifecycle or info.exception
        )

    def matches(self, entity_id):
        return (
            self.all_states
            or entity_id in self.entities
            or entity_id.partition(".")[0] in self.domains
        )


def condition_dependencies(configs):
    """Include nested/inactive branches, thresholds, zones and template objects."""
    dependencies = SceneDependencies()
    templates = []

    def walk(value):
        if isinstance(value, Template):
            templates.append(value)
        elif isinstance(value, dict):
            if "condition" in value:
                kind = value["condition"]
                dependencies.entities.update(condition.async_extract_entities(value))
                if kind == "sun":
                    dependencies.entities.add("sun.sun")
                if kind not in {
                    "state",
                    "numeric_state",
                    "template",
                    "sun",
                    "time",
                    "zone",
                    "and",
                    "or",
                    "not",
                }:
                    # Device/integration-specific conditions may hide their entities.
                    dependencies.all_states = True
                for key in ("above", "below", "zone", "before", "after"):
                    entity = value.get(key)
                    if isinstance(entity, str) and valid_entity_id(entity):
                        dependencies.entities.add(entity)
            for child in value.values():
                walk(child)
        elif isinstance(value, list):
            for child in value:
                walk(child)

    walk(configs)
    return dependencies, templates
