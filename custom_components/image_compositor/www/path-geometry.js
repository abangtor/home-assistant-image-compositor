// Bounded SVG command geometry. No XML, template evaluation or implicit source edits.
const TOKEN =
  /[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?/g;
const ARITY = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7, Z: 0 };
function arcCenter(x, y, rx, ry, angle, large, sweep, ex, ey) {
  const a = (angle * Math.PI) / 180,
    c = Math.cos(a),
    s = Math.sin(a),
    dx = (x - ex) / 2,
    dy = (y - ey) / 2;
  const px = c * dx + s * dy,
    py = -s * dx + c * dy;
  if (!rx || !ry || (x === ex && y === ey)) return { x, y };
  const factor = Math.max(
    1,
    Math.sqrt((px * px) / (rx * rx) + (py * py) / (ry * ry)),
  );
  rx *= factor;
  ry *= factor;
  const denominator = rx * rx * py * py + ry * ry * px * px;
  const k =
    (large === sweep ? -1 : 1) *
    Math.sqrt(
      Math.max(
        0,
        (rx * rx * ry * ry - denominator) / Math.max(denominator, 1e-100),
      ),
    );
  const cx = (k * rx * py) / ry,
    cy = (-k * ry * px) / rx;
  return {
    x: c * cx - s * cy + (x + ex) / 2,
    y: s * cx + c * cy + (y + ey) / 2,
  };
}
export function editablePath(source) {
  if (
    typeof source !== "string" ||
    !source.trim() ||
    new TextEncoder().encode(source).length > 4096
  )
    throw Error(
      "Copy a source path or enter literal SVG commands (up to4096 bytes).",
    );
  if (source.includes("{{") || source.includes("{%") || source.includes("{#"))
    throw Error(
      "Jinja paths remain text-only; never evaluate or bake templates.",
    );
  if (source.replace(TOKEN, "").replace(/[,\s]/g, ""))
    throw Error("Unsupported SVG path syntax.");
  const tokens = source.match(TOKEN) || [],
    segments = [],
    points = [],
    absolute = [];
  if (!["M", "m"].includes(tokens[0]) || tokens.length > 1024)
    throw Error("Start with moveto; at most1024 tokens.");
  for (let i = 0; i < tokens.length;) {
    const command = tokens[i++],
      values = [];
    if (!Object.hasOwn(ARITY, command.toUpperCase()))
      throw Error("Path command required.");
    while (
      i < tokens.length &&
      !Object.hasOwn(ARITY, tokens[i].toUpperCase())
    ) {
      const n = Number(tokens[i++]);
      if (!Number.isFinite(n) || Math.abs(n) > 1e6)
        throw Error("Raw parameters must be finite within ±1000000.");
      values.push(n);
    }
    const size = ARITY[command.toUpperCase()];
    if (
      (!size && values.length) ||
      (size && (!values.length || values.length % size))
    )
      throw Error("Command argument count mismatch.");
    segments.push({ command, values });
  }
  let x = 0,
    y = 0,
    sx = 0,
    sy = 0,
    previous = "",
    cubic = null,
    quad = null;
  const add = (p) => {
    if (
      !Number.isFinite(p.x) ||
      !Number.isFinite(p.y) ||
      Math.abs(p.x) > 4e6 ||
      Math.abs(p.y) > 4e6
    )
      throw Error("Derived graphical coordinates exceed ±4000000.");
    points.push({
      ...p,
      label: `${points.length + 1} · ${p.kind || p.command + (p.control ? " control" : " endpoint")}`,
    });
  };
  segments.forEach(({ command, values }, segment) => {
    const upper = command.toUpperCase(),
      relative = command !== upper,
      size = ARITY[upper];
    if (upper === "Z") {
      absolute.push({ command: "Z", values: [] });
      x = sx;
      y = sy;
      previous = "Z";
      cubic = quad = null;
      return;
    }
    for (let offset = 0; offset < values.length; offset += size) {
      const startX = x,
        startY = y,
        v = values.slice(offset, offset + size),
        base = {
          segment,
          offset,
          startX,
          startY,
          relative,
          command,
          absoluteIndex: absolute.length,
        };
      const pair = (index, control = false) => {
        const px = v[index] + (relative ? startX : 0),
          py = v[index + 1] + (relative ? startY : 0);
        add({
          ...base,
          x: px,
          y: py,
          xIndex: offset + index,
          yIndex: offset + index + 1,
          control,
        });
        return [px, py];
      };
      let normalized = upper,
        out = [];
      if (upper === "M" || upper === "L" || upper === "T") {
        out = pair(0);
        if (upper === "M") {
          if (offset === 0) {
            sx = out[0];
            sy = out[1];
          } else normalized = "L";
        }
        if (upper === "T") {
          const q =
            previous === "Q" || previous === "T" ? quad : [startX, startY];
          const qx = 2 * startX - q[0],
            qy = 2 * startY - q[1];
          out = [qx, qy, ...out];
          quad = [qx, qy];
          normalized = "Q";
        }
      } else if (upper === "H") {
        const px = v[0] + (relative ? startX : 0);
        add({
          ...base,
          x: px,
          y: startY,
          xIndex: offset,
          yIndex: null,
          axis: "x",
          control: false,
        });
        out = [px, startY];
        normalized = "L";
      } else if (upper === "V") {
        const py = v[0] + (relative ? startY : 0);
        add({
          ...base,
          x: startX,
          y: py,
          xIndex: null,
          yIndex: offset,
          axis: "y",
          control: false,
        });
        out = [startX, py];
        normalized = "L";
      } else if (upper === "C") {
        out = [...pair(0, true), ...pair(2, true), ...pair(4)];
        cubic = out.slice(2, 4);
      } else if (upper === "S") {
        const c =
          previous === "C" || previous === "S" ? cubic : [startX, startY];
        out = [
          2 * startX - c[0],
          2 * startY - c[1],
          ...pair(0, true),
          ...pair(2),
        ];
        cubic = out.slice(2, 4);
        normalized = "C";
      } else if (upper === "Q") {
        out = [...pair(0, true), ...pair(2)];
        quad = out.slice(0, 2);
      } else if (upper === "A") {
        if (
          v[0] < 0 ||
          v[1] < 0 ||
          ![0, 1].includes(v[3]) ||
          ![0, 1].includes(v[4])
        )
          throw Error("Arc radii nonnegative; flags must be0/1.");
        const end = pair(5),
          center = arcCenter(startX, startY, ...v.slice(0, 5), ...end),
          angle = (v[2] * Math.PI) / 180;
        const arc = { segment, offset };
        points.at(-1).arc = arc;
        for (const [radius, ux, uy, kind] of [
          [0, Math.cos(angle), Math.sin(angle), "A requested radius X"],
          [1, -Math.sin(angle), Math.cos(angle), "A requested radius Y"],
        ])
          add({
            ...base,
            arc,
            kind,
            control: true,
            radius: offset + radius,
            cx: center.x,
            cy: center.y,
            ux,
            uy,
            x: center.x + v[radius] * ux,
            y: center.y + v[radius] * uy,
          });
        out = [...v.slice(0, 5), ...end];
      }
      absolute.push({ command: normalized, values: out });
      [x, y] = out.slice(-2);
      if (upper !== "C" && upper !== "S") cubic = null;
      if (upper !== "Q" && upper !== "T") quad = null;
      previous = upper;
    }
  });
  if (points.length > 128)
    throw Error("Graphical editor supports at most128 handles.");
  return { segments, points, absolute };
}
export function pathString(model) {
  const source = model.segments
    .map(({ command, values }) =>
      [command, ...values.map((v) => String(Number(v.toPrecision(12))))].join(
        " ",
      ),
    )
    .join(" ");
  editablePath(source);
  return source;
}
export function movedPoint(source, index, x, y) {
  const m = editablePath(source),
    p = m.points[index];
  if (!p || ![x, y].every((v) => Number.isFinite(v) && Math.abs(v) <= 4e6))
    throw Error("Select a handle and finite local coordinates.");
  const v = m.segments[p.segment].values;
  if (p.radius !== undefined)
    v[p.radius] = Math.min(
      1e6,
      Math.abs((x - p.cx) * p.ux + (y - p.cy) * p.uy),
    );
  else {
    if (p.xIndex !== null) v[p.xIndex] = x - (p.relative ? p.startX : 0);
    if (p.yIndex !== null) v[p.yIndex] = y - (p.relative ? p.startY : 0);
  }
  return pathString(m);
}
export function arcParameters(source, index, patch) {
  const m = editablePath(source),
    arc = m.points[index]?.arc;
  if (!arc) throw Error("Select an arc handle.");
  const v = m.segments[arc.segment].values;
  for (const [key, i] of Object.entries({
    rx: 0,
    ry: 1,
    angle: 2,
    large: 3,
    sweep: 4,
  })) {
    if (Object.hasOwn(patch, key)) {
      const n = Number(patch[key]);
      if (
        !Number.isFinite(n) ||
        Math.abs(n) > 1e6 ||
        (i < 2 && n < 0) ||
        (i > 2 && ![0, 1].includes(n))
      )
        throw Error("Invalid arc parameter.");
      v[arc.offset + i] = n;
    }
  }
  return pathString(m);
}
export function topologyEdit(source, index, action, type = "L") {
  const m = editablePath(source),
    p = m.points[index];
  if (!p) throw Error("Select a segment first.");
  const list = m.absolute.map((s) => ({
      command: s.command,
      values: [...s.values],
    })),
    i = p.absoluteIndex,
    current = list[i],
    end = current.values.slice(-2),
    start = [p.startX, p.startY];
  if (action === "absolute") return pathString({ segments: list });
  if (action === "insert") {
    list.splice(i + 1, 0, {
      command: "L",
      values: [Math.min(1e6, end[0] + 10), end[1]],
    });
  } else if (action === "delete") {
    if (current.command === "M")
      throw Error("Moveto deletion is refused; keep subpath starts.");
    list.splice(i, 1);
  } else if (action === "convert") {
    if (current.command === "M" || !["L", "Q", "C", "A"].includes(type))
      throw Error("Select a drawable segment and valid command type.");
    const at = (t) => [
      start[0] + (end[0] - start[0]) * t,
      start[1] + (end[1] - start[1]) * t,
    ];
    const values =
      type === "L"
        ? end
        : type === "Q"
          ? [...at(0.5), ...end]
          : type === "C"
            ? [...at(1 / 3), ...at(2 / 3), ...end]
            : [
                Math.max(1, Math.abs(end[0] - start[0]) / 2),
                Math.max(1, Math.abs(end[1] - start[1]) / 2),
                0,
                0,
                1,
                ...end,
              ];
    list[i] = { command: type, values };
  } else throw Error("Unknown topology action.");
  return pathString({ segments: list });
}
