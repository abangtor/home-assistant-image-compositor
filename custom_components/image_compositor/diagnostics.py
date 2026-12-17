"""Minimal diagnostics without scene files, entity IDs or filesystem paths."""

from .entity import animation_attributes
from .layout_editor import LAYOUT, PROPERTIES, overrides, property_overrides
from .outputs import selected_outputs
from .structure_editor import STRUCTURE


async def async_get_config_entry_diagnostics(hass, entry):
    coordinator = entry.runtime_data
    scene = coordinator.scene
    return {
        "options": {
            key: value
            for key, value in entry.options.items()
            if key not in ("availability_template", LAYOUT, PROPERTIES, STRUCTURE)
        },
        "editor_override_count": len(overrides(entry)),
        "editor_property_override_count": len(property_overrides(entry)),
        "scene_available": coordinator.scene_available,
        "availability_template_error": coordinator.availability_error is not None,
        **animation_attributes(coordinator.data),
        "output_content_types": coordinator.data.output_content_types
        if coordinator.data
        else {},
        "render_time": coordinator.data.render_time if coordinator.data else None,
        "selected_outputs": list(selected_outputs(entry.options)),
        "render_success": coordinator.last_update_success,
        "dependency_entity_count": len(coordinator._dependencies.entities),
        "dependency_domain_count": len(coordinator._dependencies.domains),
        "dependency_all_states": coordinator._dependencies.all_states,
        "has_image": coordinator.data is not None,
        "content_type": coordinator.data.content_type if coordinator.data else None,
        "encoded_bytes": len(coordinator.data.content) if coordinator.data else 0,
        "cache_bytes": coordinator.data.cache_bytes if coordinator.data else 0,
        "output_sizes": dict(coordinator.data.output_sizes) if coordinator.data else {},
        "last_image_updated": (
            coordinator.data.updated_at.isoformat() if coordinator.data else None
        ),
        "error_type": (
            type(coordinator.last_exception).__name__
            if not coordinator.last_update_success and coordinator.last_exception
            else None
        ),
        "canvas": dict(scene["canvas"]) if scene else None,
        "layer_count": len(scene["layers"]) if scene else None,
    }
