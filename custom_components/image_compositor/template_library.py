"""Bounded reusable layer expansion, distinct from runtime Home Assistant Jinja."""

import re
from dataclasses import dataclass

NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]{0,127}\Z")
PARAMETER_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
OVERRIDES = {
    "variables",
    "conditions",
    "layout",
    "animate",
    "opacity",
    "rotation",
    "hue",
    "saturation",
    "blend_mode",
    "icon_style",
    "text_style",
    "shape_style",
}


@dataclass(frozen=True)
class ParameterRef:
    """A typed structural reference; never evaluated as Python or Jinja."""

    name: str


def template_library(value):
    """Accept named mappings or explicit lists of library mappings; first wins."""
    result, active = {}, set()
    visited = 0

    def visit(item, depth=0):
        nonlocal visited
        visited += 1
        if visited > 4096 or depth > 16:
            raise ValueError("Template libraries exceed nesting/item limits")
        if id(item) in active:
            raise ValueError("Circular template library alias")
        if not isinstance(item, (dict, list)):
            raise ValueError("templates must be a mapping or list of library mappings")
        active.add(id(item))
        try:
            if isinstance(item, list):
                for child in item:
                    visit(child, depth + 1)
            else:
                for name, definition in item.items():
                    if not isinstance(name, str) or not NAME.fullmatch(name):
                        raise ValueError(f"Invalid template name: {name!r}")
                    if name not in result:
                        result[name] = definition
                    if len(result) > 128:
                        raise ValueError("Scene exceeds 128 template definitions")
        finally:
            active.remove(id(item))

    visit(value)
    return result


def merge_templates(current, incoming, *, overwrite=False):
    """Merge whole named definitions, never splice unrelated parameter/body maps."""
    result = template_library(current)
    for name, definition in template_library(incoming).items():
        if name not in result or overwrite:
            result[name] = definition
    return result


def _has_templates(value):
    """Leave legacy validation unchanged; scan shared aliases only once."""
    pending, seen = [value], set()
    while pending:
        item = pending.pop()
        if isinstance(item, ParameterRef):
            return True
        if not isinstance(item, (list, dict)) or id(item) in seen:
            continue
        seen.add(id(item))
        if isinstance(item, dict):
            if "template" in item or "templates" in item:
                return True
            if any(isinstance(key, ParameterRef) for key in item):
                return True
            pending.extend(item.values())
        else:
            pending.extend(item)
    return False


class TemplateExpander:
    """Expand definitions before the ordinary strict scene schema runs."""

    def __init__(self, library):
        self.values = 0
        self.nodes = 0
        self.list_items = 0
        self.library = self.copy(template_library(library), preserve_refs=True)
        for name, definition in self.library.items():
            if not isinstance(definition, dict) or set(definition) - {
                "parameters",
                "layer",
            }:
                raise ValueError(f"Template '{name}' needs parameters and a layer body")
            if not isinstance(definition.get("layer"), dict):
                raise ValueError(f"Template '{name}' needs a layer mapping")
            if any(
                key in definition["layer"] for key in ("id", "template", "parameters")
            ):
                raise ValueError(
                    f"Template '{name}': layer body must be concrete and omit id; "
                    "place nested template instances inside group.layers"
                )
            parameters = definition.setdefault("parameters", {})
            if not isinstance(parameters, dict) or len(parameters) > 64:
                raise ValueError(
                    f"Template '{name}': parameters must be a mapping (≤64 names)"
                )
            for param, spec in parameters.items():
                if not isinstance(param, str) or not PARAMETER_NAME.fullmatch(param):
                    raise ValueError(
                        f"Template '{name}': invalid parameter name {param!r}"
                    )
                if not isinstance(spec, dict) or set(spec) - {"default", "description"}:
                    raise ValueError(
                        f"Template '{name}', parameter '{param}': "
                        "expected a default/description mapping"
                    )
                if "description" in spec and not isinstance(spec["description"], str):
                    raise ValueError("Parameter descriptions must be strings")

    def copy(self, value, resolver=None, *, preserve_refs=False, depth=0, active=None):
        """Copy aliases independently, reject cycles and bound expanded structure."""
        self.values += 1
        if self.values > 100000 or depth > 64:
            raise ValueError(
                "Template expansion exceeds value/depth limits (100000/64)"
            )
        if isinstance(value, ParameterRef):
            if resolver is not None:
                return resolver(value.name)
            if preserve_refs:
                return value
            raise ValueError(
                f"!param {value.name} is only valid inside template definitions"
            )
        if not isinstance(value, (dict, list)):
            return value
        active = set() if active is None else active
        if id(value) in active:
            raise ValueError("Circular alias in template expansion")
        active.add(id(value))
        try:

            def child(item):
                return self.copy(
                    item,
                    resolver,
                    preserve_refs=preserve_refs,
                    depth=depth + 1,
                    active=active,
                )

            if isinstance(value, dict):
                if any(isinstance(key, ParameterRef) for key in value):
                    raise ValueError("!param cannot be used as a mapping key")
                return {key: child(item) for key, item in value.items()}
            return [child(item) for item in value]
        finally:
            active.remove(id(value))

    def overlay(self, base, override):
        """Deep override mappings; sequences replace (conditions handled separately)."""
        result = dict(base)
        for key, value in override.items():
            if (
                key in result
                and isinstance(result[key], dict)
                and isinstance(value, dict)
            ):
                result[key] = self.overlay(result[key], value)
            else:
                result[key] = value
        return result

    def layers(self, items, namespace="", stack=(), depth=0, active=None):
        if not isinstance(items, list):
            raise ValueError("Template/group layers must be a list")
        if depth > 16:
            raise ValueError("Template layer lists exceed 16 nesting levels")
        active = set() if active is None else active
        if id(items) in active:
            raise ValueError("Circular layer list alias in template expansion")
        active.add(id(items))
        result = []
        try:
            for item in items:
                self.list_items += 1
                if self.list_items > 4096:
                    raise ValueError("Template layer lists exceed 4096 visited items")
                if isinstance(item, list):
                    result.extend(
                        self.layers(item, namespace, stack, depth + 1, active)
                    )
                else:
                    result.append(self.layer(item, namespace, stack))
        finally:
            active.remove(id(items))
        return result

    def layer(self, raw, namespace, stack):
        if not isinstance(raw, dict):
            raise ValueError("Template layer instances must be mappings")
        identifier = raw.get("id")
        if not isinstance(identifier, str) or not identifier:
            raise ValueError("Every layer/template instance needs a nonempty string id")
        identifier = f"{namespace}/{identifier}" if namespace else identifier
        child_namespace = identifier if namespace else ""
        if "template" in raw:
            name = raw["template"]
            if not isinstance(name, str) or name not in self.library:
                raise ValueError(f"Layer '{identifier}': unknown template {name!r}")
            if name in stack:
                raise ValueError(
                    f"Circular template reference: {' -> '.join((*stack, name))}"
                )
            if len(stack) >= 8:
                raise ValueError("Template instances exceed 8 expansion levels")
            extra = set(raw) - {"id", "template", "parameters"} - OVERRIDES
            if extra:
                raise ValueError(
                    f"Layer '{identifier}': unsupported instance overrides: "
                    f"{sorted(extra, key=str)}"
                )
            definition = self.library[name]
            specs = definition["parameters"]
            arguments = raw.get("parameters", {})
            if not isinstance(arguments, dict):
                raise ValueError(f"Layer '{identifier}': parameters must be a mapping")
            unknown = set(arguments) - set(specs)
            if unknown:
                raise ValueError(
                    f"Layer '{identifier}': unknown parameters: "
                    f"{sorted(unknown, key=str)}"
                )
            bound, resolving = {}, set()

            def bind(param):
                if param not in specs:
                    raise ValueError(f"Template '{name}': unknown !param {param}")
                if param in resolving:
                    raise ValueError(
                        f"Template '{name}': circular parameter default for '{param}'"
                    )
                if param not in bound:
                    resolving.add(param)
                    if param in arguments:
                        value = arguments[param]
                    elif "default" in specs[param]:
                        value = specs[param]["default"]
                    else:
                        raise ValueError(
                            f"Layer '{identifier}': missing required parameter "
                            f"'{param}'"
                        )
                    bound[param] = self.copy(value, bind)
                    resolving.remove(param)
                return self.copy(bound[param])

            for param in specs:
                bind(param)
            body = self.copy(definition["layer"], bind)
            overrides = self.copy({k: v for k, v in raw.items() if k in OVERRIDES})
            # Conditions add restrictions rather than disabling definition guards.
            if "conditions" in overrides:
                base = body.get("conditions", [])
                extra_conditions = overrides.pop("conditions")
                if not isinstance(base, list) or not isinstance(extra_conditions, list):
                    raise ValueError("Template and instance conditions must be lists")
                body["conditions"] = base + extra_conditions
            body = self.overlay(body, overrides)
            variables = body.get("variables", {})
            if not isinstance(variables, dict):
                raise ValueError("Template variables must be a mapping")
            body["variables"] = {**{p: bound[p] for p in specs}, **variables}
            stack = (*stack, name)
            child_namespace = identifier
        else:
            if "parameters" in raw:
                raise ValueError(f"Layer '{identifier}': parameters require template")
            body = self.copy(raw)
        self.nodes += 1
        if self.nodes > 128:
            raise ValueError(
                "Expanded scene exceeds 128 layers including template/group children"
            )
        body["id"] = identifier
        if (
            "group" in body
            and isinstance(body["group"], dict)
            and "layers" in body["group"]
        ):
            group = dict(body["group"])
            group["layers"] = self.layers(group["layers"], child_namespace, stack)
            body["group"] = group
        return body


def expand_templates(scene):
    if not isinstance(scene, dict) or not _has_templates(scene):
        return scene
    expander = TemplateExpander(scene.get("templates", {}))
    result = expander.copy(
        {k: v for k, v in scene.items() if k not in ("templates", "layers")}
    )
    if "layers" in scene:
        result["layers"] = expander.layers(scene["layers"])
    return result
