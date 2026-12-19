// Draft-only track editor. Values are never evaluated or sampled in the browser.
import "./code-field.js?v=0.25.0";
const PROPERTIES = [
  "rotation",
  "opacity",
  "left",
  "top",
  "width",
  "hue",
  "saturation",
];
const EASINGS = ["linear", "ease_in_out", "step"];
const LIMIT = 256 * 1024;
const clone = (value) => structuredClone(value);
const bytes = (value) => new TextEncoder().encode(JSON.stringify(value)).length;
const plain = (value) =>
  value && typeof value === "object" && !Array.isArray(value);
export function validPoints(track) {
  return (
    plain(track) &&
    Object.keys(track).every((key) =>
      ["keyframes", "easing", "ping_pong"].includes(key),
    ) &&
    (!Object.hasOwn(track, "easing") || EASINGS.includes(track.easing)) &&
    (!Object.hasOwn(track, "ping_pong") ||
      typeof track.ping_pong === "boolean") &&
    Array.isArray(track.keyframes) &&
    track.keyframes.length >= 2 &&
    track.keyframes.length <= 32 &&
    track.keyframes.every(
      (point, index, points) =>
        plain(point) &&
        Object.keys(point).every((key) =>
          ["at", "value", "easing"].includes(key),
        ) &&
        typeof point.at === "number" &&
        Number.isFinite(point.at) &&
        point.at >= 0 &&
        point.at <= 1 &&
        (index === 0 ? point.at === 0 : point.at > points[index - 1].at) &&
        (index !== points.length - 1 || point.at === 1) &&
        ((typeof point.value === "number" && Number.isFinite(point.value)) ||
          typeof point.value === "string") &&
        (!Object.hasOwn(point, "easing") || EASINGS.includes(point.easing)),
    )
  );
}
export class CompositorKeyframeEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._tracks = {};
    this.property = "rotation";
    this.history = [];
    this.future = [];
    this.errors = new Set();
    this.generation = 0;
    this.render();
  }
  configureSvg(value) {
    value = !!value;
    if (value === !!this.svgMode) return;
    this.cancelDrag();
    this.svgMode = value;
    this.property = "rotation";
    this.history = [];
    this.future = [];
    this.render();
  }
  get tracks() {
    return clone(this._tracks);
  }
  set tracks(value) {
    if (JSON.stringify(value) === JSON.stringify(this._tracks)) return;
    this.cancelDrag();
    this._tracks = plain(value) ? clone(value) : {};
    this.history = [];
    this.future = [];
    this.clearInvalid();
    this.render();
  }
  set contextKey(value) {
    if (value === this._context) return;
    this.cancelDrag();
    this._context = value;
    this.history = [];
    this.future = [];
    this.clearInvalid();
    this.render();
  }
  set hass(value) {
    this._hass = value;
    for (const field of this.shadowRoot.querySelectorAll(
      "image-compositor-code-field",
    ))
      field.hass = value;
  }
  get disabled() {
    return !!this._disabled;
  }
  set disabled(value) {
    this._disabled = !!value;
    for (const field of this.shadowRoot.querySelectorAll(
      "input,select,button,image-compositor-code-field",
    ))
      field.disabled = this.disabled || field.dataset.locked === "true";
    this.updateTools();
  }
  disconnectedCallback() {
    this.cancelDrag();
    this.generation++;
  }
  emit(name, detail) {
    this.dispatchEvent(
      new CustomEvent(name, { detail, bubbles: true, composed: true }),
    );
  }
  clearInvalid() {
    this.errors.clear();
  }
  invalid(index, message) {
    if (message) this.errors.add(index);
    else this.errors.delete(index);
    this.shadowRoot.getElementById("message").textContent = this.errors.size
      ? "Fix invalid point times or discard invalid inputs before preview/save."
      : "Draft only · Preview and Save stay explicit.";
    this.emit("keyframes-invalid", { invalid: !!this.errors.size });
    this.updateTools();
  }
  remember(value, target) {
    if (bytes(value) > LIMIT) return;
    target.push(clone(value));
    while (
      target.length > 20 ||
      bytes([...this.history, ...this.future]) > LIMIT
    ) {
      if (this.history.length) this.history.shift();
      else this.future.shift();
    }
  }
  commit(value, render = true) {
    if (this.disabled) return false;
    if (bytes(value) > LIMIT) {
      this.invalid("size", true);
      this.shadowRoot.getElementById("message").textContent =
        "Visual draft exceeds 256 KiB. Discard invalid inputs, then use JSON/YAML for larger edits.";
      return false;
    }
    if (JSON.stringify(value) === JSON.stringify(this._tracks)) return false;
    this.future = [];
    this.remember(this._tracks, this.history);
    this._tracks = clone(value);
    this.emit("keyframes-change", { tracks: this.tracks });
    if (render) this.render();
    else this.updateTools();
    return true;
  }
  undo(redo = false) {
    if (this.disabled || this.drag || this.errors.size) return;
    const from = redo ? this.future : this.history,
      to = redo ? this.history : this.future;
    if (!from.length) return;
    const value = from.pop();
    this.remember(this._tracks, to);
    this._tracks = value;
    this.emit("keyframes-change", { tracks: this.tracks });
    this.render();
  }
  updateTools() {
    const get = (id) => this.shadowRoot.getElementById(id);
    if (!get("undo")) return;
    const blocked = this.disabled || !!this.drag || !!this.errors.size;
    get("undo").disabled = blocked || !this.history.length;
    get("redo").disabled = blocked || !this.future.length;
    get("property").disabled = blocked;
    get("discard").disabled = this.disabled || !!this.drag || !this.errors.size;
    for (const control of this.shadowRoot.querySelectorAll("[data-mutation]"))
      control.disabled = blocked || control.dataset.locked === "true";
  }
  render() {
    const generation = ++this.generation;
    this.shadowRoot.innerHTML = `<style>
:host{display:block;min-width:0;font:inherit}*{box-sizing:border-box}button,input,select{font:inherit;color:inherit;background:var(--card-background-color,#fff);border:1px solid var(--divider-color,#aaa);border-radius:5px;padding:7px;min-height:34px}button{cursor:pointer}button:disabled{opacity:.5;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible{outline:2px solid var(--primary-color,#1976d2)}label{display:block;margin:6px 0}p{font-size:12px;line-height:1.5}.toolbar{display:flex;gap:5px;flex-wrap:wrap;margin:8px 0}.rail{position:relative;height:56px;margin:8px 14px;touch-action:pan-y;border-bottom:2px solid var(--divider-color,#aaa)}.marker{position:absolute;top:8px;transform:translateX(-50%);padding:3px;min-width:28px;min-height:30px;touch-action:none;background:var(--primary-color,#1976d2);color:var(--text-primary-color,#fff)}.point{border-top:1px solid var(--divider-color,#aaa);padding:8px 0}.row{display:flex;align-items:center;gap:5px;flex-wrap:wrap}.row input{width:95px}.row select{max-width:100%}image-compositor-code-field{--code-field-min-height:48px}input[aria-invalid=true]{outline:2px solid var(--error-color,#db4437)}[hidden]{display:none!important}
</style><label for="property">Track property</label><select id="property"></select><div class="toolbar"><button id="create" data-mutation>Create / convert track</button><button id="undo">Undo timeline</button><button id="redo">Redo timeline</button></div><p id="hint"></p><div id="points"></div><button id="discard">Discard invalid inputs</button><p id="message" role="status">Draft only · Preview and Save stay explicit.</p>`;
    const get = (id) => this.shadowRoot.getElementById(id);
    for (const name of this.svgMode
      ? [
          "rotation",
          "translate_x",
          "translate_y",
          "scale_x",
          "scale_y",
          "opacity",
          "fill",
          "stroke",
          "stroke_dashoffset",
          "path_data",
        ]
      : PROPERTIES) {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      get("property").append(option);
    }
    get("property").value = this.property;
    get("property").onchange = () => {
      if (this.errors.size || this.drag || this.disabled) return;
      this.property = get("property").value;
      this.render();
    };
    get("undo").onclick = () => this.undo();
    get("redo").onclick = () => this.undo(true);
    get("discard").onclick = () => {
      if (
        !this.disabled &&
        !this.drag &&
        confirm(
          "Discard invalid time inputs? Valid property edits stay in the draft.",
        )
      ) {
        this.clearInvalid();
        this.emit("keyframes-invalid", { invalid: false });
        this.render();
      }
    };
    const track = this._tracks[this.property];
    const convertible =
      plain(track) &&
      Object.keys(track).every((key) =>
        ["from", "to", "easing", "ping_pong"].includes(key),
      ) &&
      Object.hasOwn(track, "from") &&
      Object.hasOwn(track, "to");
    const supported = validPoints(track) && bytes(this._tracks) <= LIMIT;
    get("create").dataset.locked = String(
      (!!track && !convertible) || bytes(this._tracks) > LIMIT,
    );
    get("create").textContent = track
      ? "Convert Start/End to keyframes"
      : "Create keyframe track";
    get("create").onclick = () => {
      if (
        this.disabled ||
        this.errors.size ||
        this.drag ||
        (track && !convertible)
      )
        return;
      const defaults = {
        rotation: [0, 360],
        opacity: [0, 1],
        left: [0, "100%"],
        top: [0, "100%"],
        width: [1, 100],
        hue: [0, 360],
        saturation: [1, 1],
        translate_x: [0, 100],
        translate_y: [0, 100],
        scale_x: [1, 1],
        scale_y: [1, 1],
        fill: ["#ffffff", "#000000"],
        stroke: ["#ffffff", "#000000"],
        stroke_dashoffset: [0, 100],
        path_data: ["M 0 0 L 10 0", "M 0 0 L 10 10"],
      };
      const value = this.tracks,
        [start, end] = defaults[this.property];
      value[this.property] = track
        ? {
            ...clone(track),
            keyframes: [
              { at: 0, value: track.from },
              { at: 1, value: track.to },
            ],
          }
        : {
            keyframes: [
              { at: 0, value: start },
              { at: 1, value: end },
            ],
            easing: "linear",
            ping_pong: false,
          };
      delete value[this.property].from;
      delete value[this.property].to;
      this.commit(value);
    };
    get("hint").textContent = supported
      ? "Drag internal markers or use arrow keys (Shift: 5%). Values preserve Jinja; no state is sampled. Add copies the preceding raw value. First/last times stay 0/1. " +
        (this.svgMode
          ? "SVG numbers use parent user units; colors use names/hex or Jinja."
          : "Layer coordinates use pixels or percentages.")
      : track && !convertible
        ? "This track cannot be edited visually. Close this panel to repair it in JSON/YAML (32 points and 256 KiB visual draft limit)."
        : "Create a track or convert Start/End without evaluating its values. A scene animation timeline is still required.";
    if (supported) {
      const rail = document.createElement("div");
      rail.className = "rail";
      rail.setAttribute("aria-label", "Keyframe timeline");
      get("points").append(rail);
      const controls = document.createElement("div");
      controls.className = "toolbar";
      const easing = document.createElement("select");
      easing.setAttribute("aria-label", "Track easing");
      for (const name of EASINGS) {
        const option = document.createElement("option");
        option.value = name;
        option.textContent = name;
        easing.append(option);
      }
      easing.value = track.easing || "linear";
      easing.dataset.mutation = "";
      easing.onchange = () => {
        const value = this.tracks;
        value[this.property].easing = easing.value;
        this.commit(value);
      };
      const pingLabel = document.createElement("label"),
        ping = document.createElement("input");
      ping.type = "checkbox";
      ping.checked = !!track.ping_pong;
      ping.dataset.mutation = "";
      ping.onchange = () => {
        const value = this.tracks;
        value[this.property].ping_pong = ping.checked;
        this.commit(value);
      };
      pingLabel.append(ping, " Ping-pong");
      controls.append(easing, pingLabel);
      get("points").append(controls);
      track.keyframes.forEach((point, index, points) => {
        const marker = document.createElement("button");
        marker.className = "marker";
        marker.textContent = String(index + 1);
        marker.style.left = `${point.at * 100}%`;
        marker.dataset.mutation = "";
        marker.dataset.locked = String(
          index === 0 || index === points.length - 1,
        );
        marker.setAttribute("role", "slider");
        marker.setAttribute("aria-label", `Keyframe ${index + 1} time marker`);
        marker.setAttribute(
          "aria-valuemin",
          String(index ? points[index - 1].at : 0),
        );
        marker.setAttribute(
          "aria-valuemax",
          String(points[index + 1]?.at ?? 1),
        );
        marker.setAttribute("aria-valuenow", String(point.at));
        rail.append(marker);
        const row = document.createElement("div");
        row.className = "point";
        const label = document.createElement("label");
        label.textContent = `Point ${index + 1} time (0–1)`;
        const time = document.createElement("input");
        time.type = "number";
        time.step = "any";
        time.min = "0";
        time.max = "1";
        time.value = String(point.at);
        time.setAttribute("aria-label", `Keyframe ${index + 1} time`);
        time.dataset.locked = marker.dataset.locked;
        label.append(time);
        row.append(label);
        time.oninput = () => {
          if (this.disabled || this.drag || time.dataset.locked === "true")
            return;
          const at = time.value.trim() === "" ? NaN : Number(time.value),
            value = this.tracks;
          value[this.property].keyframes[index].at = at;
          const valid = validPoints(value[this.property]);
          time.setAttribute("aria-invalid", String(!valid));
          this.invalid(index, !valid);
          if (valid) {
            this.commit(value, false);
            marker.style.left = `${at * 100}%`;
            marker.setAttribute("aria-valuenow", String(at));
          }
        };
        const field = document.createElement("image-compositor-code-field");
        field.setAttribute("language", "jinja2");
        field.setAttribute("label", `Keyframe ${index + 1} value`);
        field.value = String(point.value);
        field.contextKey = `${String(this._context)}:${generation}:${index}`;
        field.hass = this._hass;
        field.dataset.mutation = "";
        field.oninput = () => {
          if (
            this.disabled ||
            this.drag ||
            this.errors.size ||
            generation !== this.generation ||
            !field.isConnected
          )
            return;
          const value = this.tracks,
            raw = field.value;
          const numeric =
            /^-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?$/i.test(
              raw.trim(),
            )
              ? Number(raw)
              : NaN;
          value[this.property].keyframes[index].value = Number.isFinite(numeric)
            ? numeric
            : raw;
          this.commit(value, false);
        };
        row.append(field);
        const tools = document.createElement("div");
        tools.className = "toolbar";
        const segment = document.createElement("select");
        segment.setAttribute(
          "aria-label",
          `Keyframe ${index + 1} outgoing easing`,
        );
        segment.dataset.mutation = "";
        segment.dataset.locked = String(index === points.length - 1);
        for (const name of ["inherit", ...EASINGS]) {
          const option = document.createElement("option");
          option.value = name;
          option.textContent = name;
          segment.append(option);
        }
        segment.value = point.easing || "inherit";
        segment.onchange = () => {
          const value = this.tracks,
            p = value[this.property].keyframes[index];
          if (segment.value === "inherit") delete p.easing;
          else p.easing = segment.value;
          this.commit(value);
        };
        tools.append(segment);
        const add = document.createElement("button");
        add.textContent = "Add after";
        add.setAttribute("aria-label", `Add keyframe after ${index + 1}`);
        add.dataset.mutation = "";
        add.dataset.locked = String(
          points.length >= 32 ||
            index === points.length - 1 ||
            !(
              point.at < (point.at + (points[index + 1]?.at ?? 1)) / 2 &&
              (point.at + (points[index + 1]?.at ?? 1)) / 2 <
                (points[index + 1]?.at ?? 1)
            ),
        );
        add.onclick = () => {
          const value = this.tracks,
            p = value[this.property].keyframes;
          p.splice(index + 1, 0, {
            at: (p[index].at + p[index + 1].at) / 2,
            value: clone(p[index].value),
          });
          this.commit(value);
        };
        const remove = document.createElement("button");
        remove.textContent = "Remove";
        remove.setAttribute("aria-label", `Remove keyframe ${index + 1}`);
        remove.dataset.mutation = "";
        remove.dataset.locked = marker.dataset.locked;
        remove.onclick = () => {
          const value = this.tracks;
          value[this.property].keyframes.splice(index, 1);
          this.commit(value);
        };
        tools.append(add, remove);
        row.append(tools);
        get("points").append(row);
        marker.onpointerdown = (event) => {
          if (
            this.disabled ||
            this.errors.size ||
            marker.dataset.locked === "true" ||
            this.drag ||
            event.button !== 0 ||
            event.isPrimary === false
          )
            return;
          event.preventDefault();
          const rect = rail.getBoundingClientRect();
          if (!rect.width) return;
          this.drag = {
            index,
            pointer: event.pointerId,
            marker,
            time,
            rect,
            current: this._tracks[this.property].keyframes[index].at,
          };
          marker.setPointerCapture?.(event.pointerId);
          this.emit("keyframes-gesture", { active: true });
          this.updateTools();
        };
        marker.onpointermove = (event) => {
          const drag = this.drag;
          if (
            !drag ||
            drag.pointer !== event.pointerId ||
            drag.marker !== marker
          )
            return;
          const p = this._tracks[this.property].keyframes,
            low = p[index - 1].at,
            high = p[index + 1].at;
          let at = (event.clientX - drag.rect.left) / drag.rect.width;
          if (event.shiftKey) at = Math.round(at / 0.05) * 0.05;
          at = Math.min(
            high - 1e-6,
            Math.max(low + 1e-6, Number(at.toFixed(6))),
          );
          if (!(at > low && at < high)) return;
          drag.current = at;
          marker.style.left = `${at * 100}%`;
          marker.setAttribute("aria-valuenow", String(at));
          time.value = String(at);
        };
        marker.onpointerup = (event) => {
          if (
            this.drag?.pointer !== event.pointerId ||
            this.drag?.marker !== marker
          )
            return;
          const at = this.drag.current;
          this.cancelDrag();
          const value = this.tracks;
          value[this.property].keyframes[index].at = at;
          this.commit(value);
        };
        marker.onpointercancel = marker.onlostpointercapture = (event) => {
          if (
            this.drag?.marker === marker &&
            (!event || event.pointerId === this.drag.pointer)
          )
            this.cancelDrag();
        };
        marker.onkeydown = (event) => {
          if (event.key === "Escape") {
            this.cancelDrag();
            return;
          }
          if (
            this.disabled ||
            this.errors.size ||
            this.drag ||
            !["ArrowLeft", "ArrowRight"].includes(event.key) ||
            marker.dataset.locked === "true"
          )
            return;
          event.preventDefault();
          const value = this.tracks,
            points = value[this.property].keyframes,
            at = Number(
              (
                points[index].at +
                (event.key === "ArrowLeft" ? -1 : 1) *
                  (event.shiftKey ? 0.05 : 0.01)
              ).toFixed(6),
            );
          if (at > points[index - 1].at && at < points[index + 1].at) {
            points[index].at = at;
            this.commit(value);
            this.shadowRoot.querySelectorAll(".marker")[index]?.focus();
          }
        };
      });
    }
    this.disabled = this.disabled;
  }
  cancelDrag() {
    const drag = this.drag;
    if (!drag) return;
    this.drag = null;
    drag.marker.style.left = `${this._tracks[this.property].keyframes[drag.index].at * 100}%`;
    drag.time.value = String(
      this._tracks[this.property].keyframes[drag.index].at,
    );
    drag.marker.setAttribute("aria-valuenow", drag.time.value);
    if (drag.marker.hasPointerCapture?.(drag.pointer))
      drag.marker.releasePointerCapture(drag.pointer);
    this.emit("keyframes-gesture", { active: false });
    this.updateTools();
  }
}
customElements.define(
  "image-compositor-keyframe-editor",
  CompositorKeyframeEditor,
);
