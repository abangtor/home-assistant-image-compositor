// Concrete definitions only. Normal server schema/render validation is authoritative.
export const SHAPE_PRESETS = [
  "rectangle",
  "rounded_rectangle",
  "circle",
  "ellipse",
  "line",
  "polyline",
  "polygon",
  "arc",
];
export function objectPreset({
  kind,
  id,
  value = "",
  color = "#00bcd4",
  width = 100,
  height = 60,
}) {
  id = String(id).trim();
  if (!id || id.length > 128)
    throw new Error("Object ID needs 1–128 characters.");
  if (!["text", "icon", "source", "group", ...SHAPE_PRESETS].includes(kind))
    throw new Error("Unknown object type.");
  if (value.length > 4096 || color.length > 4096)
    throw new Error("Content/color exceeds 4096 characters.");
  const layer = { id, layout: { left: "50%", top: "50%" } };
  if (kind === "text")
    return {
      ...layer,
      text: value || "New text",
      text_style: { color: color || "#00bcd4" },
    };
  if (kind === "icon")
    return {
      ...layer,
      icon: value || "mdi:home",
      icon_style: { color: color || "#00bcd4" },
    };
  if (kind === "source") {
    if (!value.trim())
      throw new Error("An existing image/SVG path is required.");
    return { ...layer, source: value };
  }
  width = Number(width);
  height = kind === "circle" ? width : Number(height);
  if (
    ![width, height].every((n) => Number.isInteger(n) && n >= 1 && n <= 4096) ||
    width * height > 16000000
  )
    throw new Error(
      "Dimensions must be whole pixels from 1–4096, at most 16 megapixels.",
    );
  if (kind === "group")
    return { ...layer, group: { width, height, layers: [] } };
  const style = { width, height, fill: color || "#00bcd4" };
  if (["line", "polyline", "polygon"].includes(kind))
    style.points =
      kind === "polygon"
        ? [
            [width / 2, 0],
            [width - 1, height - 1],
            [0, height - 1],
          ]
        : [
            [0, 0],
            [width - 1, height - 1],
          ];
  if (["line", "polyline", "arc"].includes(kind))
    Object.assign(style, {
      fill: "#00000000",
      stroke: color || "#00bcd4",
      stroke_width: 4,
    });
  if (kind === "arc") Object.assign(style, { start: 0, end: 270 });
  return { ...layer, shape: kind, shape_style: style };
}
