"""Constants for Image Compositor."""

DOMAIN = "image_compositor"
CONF_SCENE_FILE = "scene_file"
DEFAULT_SCENE_FILE = "image_compositor/floorplan.yaml"
CONF_DEBOUNCE_MS = "debounce_ms"
CONF_REFRESH_INTERVAL = "refresh_interval"
DEFAULT_DEBOUNCE_MS = 250
DEFAULT_REFRESH_INTERVAL = 60
CONF_ENTITY_TYPE = "entity_type"  # Legacy single-output option, read on upgrade.
CONF_ENTITY_TYPES = "entity_types"
CONF_OUTPUT_FORMAT = "output_format"
CONF_PNG_COMPRESSION = "png_compression"
CONF_QUALITY = "quality"
CONF_JPEG_BACKGROUND = "jpeg_background"
DEFAULT_PNG_COMPRESSION = 6
DEFAULT_QUALITY = 90
CONTENT_TYPES = {"png": "image/png", "jpeg": "image/jpeg", "webp": "image/webp"}
CONF_WEBP_LOSSLESS = "webp_lossless"
CONF_AVAILABILITY_TEMPLATE = "availability_template"
CONF_IMAGE_WIDTH = "image_width"
CONF_IMAGE_HEIGHT = "image_height"
CONF_CAMERA_WIDTH = "camera_width"
CONF_CAMERA_HEIGHT = "camera_height"
CONF_RENDER_AT_OUTPUT_RESOLUTION = "render_at_output_resolution"

CONF_DEBUG_SHOW_ALL = "debug_show_all"
