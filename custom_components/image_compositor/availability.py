"""Normalize composable availability templates without evaluating Jinja."""

import voluptuous as vol


def availability_templates(value):
    """Accept a scalar or flatten included lists with bounded recursion/work."""
    if isinstance(value, str):
        return value
    result, active = [], set()
    count = 0

    def visit(items, depth):
        nonlocal count
        count += 1
        if count > 4096:
            raise vol.Invalid("Availability exceeds 4096 list nodes")
        if not isinstance(items, list):
            raise vol.Invalid("Availability must be a string or list of strings")
        if depth > 16 or id(items) in active:
            raise vol.Invalid("Availability lists are circular or exceed 16 levels")
        active.add(id(items))
        try:
            for item in items:
                if isinstance(item, list):
                    visit(item, depth + 1)
                elif isinstance(item, str):
                    result.append(item)
                    if len(result) > 128:
                        raise vol.Invalid("Availability exceeds 128 templates")
                else:
                    raise vol.Invalid("Availability entries must be template strings")
        finally:
            active.remove(id(items))

    visit(value, 1)
    return result
