// Local coordinate editing only. No SVG XML, template evaluation or server writes.
import {
  editablePath,
  pathString,
  movedPoint,
  arcParameters,
  topologyEdit,
} from "./path-geometry.js?v=0.58.0";
export { editablePath, pathString, movedPoint, arcParameters, topologyEdit };
export class CompositorPathCanvas extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.baseline = "";
    this.value = "";
    this.history = [];
    this.future = [];
    this.selected = 0;
    this.shadowRoot.innerHTML = `<style>:host{display:block;min-width:0}canvas{display:block;width:100%;height:auto;touch-action:none;background:var(--primary-background-color,#f4f6f8);border:1px solid var(--divider-color,#aaa)}button,input,select{font:inherit;color:inherit;background:var(--card-background-color,#fff);border:1px solid var(--divider-color,#aaa);border-radius:5px;padding:7px;max-width:100%;box-sizing:border-box}button{cursor:pointer}button:disabled{opacity:.5}button:focus-visible,input:focus-visible,select:focus-visible,canvas:focus-visible{outline:2px solid var(--primary-color,#1976d2)}.row{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}input{width:110px}label{display:block;margin:6px 0}p{font-size:12px;line-height:1.5}[hidden]{display:none!important}</style><p>Local path coordinates only. Original SVG/group transforms, styling and animation tracks are not displayed. Blue endpoints and orange controls use local absolute coordinates. Relative commands retain their deltas; later relative geometry follows SVG rules. Arc handles show requested radii. Apply to property draft, then Preview/Save properties.</p><canvas width="640" height="360" tabindex="0" aria-label="Local SVG path point canvas"></canvas><label>Selected path point<select id="point" aria-label="Selected path point"></select></label><div class="row"><label>Point X<input id="x" type="number" step="any" min="-4000000" max="4000000" aria-label="Path point X"></label><label>Point Y<input id="y" type="number" step="any" min="-4000000" max="4000000" aria-label="Path point Y"></label></div><fieldset id="arc" hidden><legend>Arc parameters (requested SVG radii)</legend><label>Radius X<input id="rx" type="number" min="0" max="1000000" step="any" aria-label="Arc radius X"></label><label>Radius Y<input id="ry" type="number" min="0" max="1000000" step="any" aria-label="Arc radius Y"></label><label>Angle<input id="angle" type="number" step="any" aria-label="Arc axis angle"></label><label><input id="large" type="checkbox"> Large arc</label><label><input id="sweep" type="checkbox"> Sweep</label></fieldset><details><summary>Path topology tools</summary><p>These normalize to absolute segments and change command topology. Morph endpoints must be kept compatible.</p><button id="absolute">Convert to absolute segments</button><button id="insert">Insert line after segment</button><button id="delete">Delete selected segment</button><label>Convert segment to<select id="segment-type" aria-label="Segment command type"><option>L</option><option>Q</option><option>C</option><option>A</option></select></label><button id="convert">Convert selected segment</button></details><div class="row"><button id="undo">Undo point edit</button><button id="redo">Redo point edit</button><button id="apply">Apply path to property draft</button><button id="cancel">Discard canvas edits</button></div><p id="path-canvas-status" role="status"></p>`;
    this.canvas = this.shadowRoot.querySelector("canvas");
    this.el("point").onchange = () => {
      if (this.disabled || this.drag || this.error) return;
      this.selected = Number(this.el("point").value);
      this.render();
    };
    for (const axis of ["x", "y"]) this.el(axis).oninput = () => this.numeric();
    for (const key of ["rx", "ry", "angle", "large", "sweep"])
      this.el(key).onchange = () => {
        if (this.disabled || this.drag || !this.model) return;
        const patch = {};
        for (const name of ["rx", "ry", "angle"])
          patch[name] =
            this.el(name).value.trim() === ""
              ? NaN
              : Number(this.el(name).value);
        patch.large = Number(this.el("large").checked);
        patch.sweep = Number(this.el("sweep").checked);
        try {
          this.commit(arcParameters(this.value, this.selected, patch));
        } catch (error) {
          this.error = error.message;
          this.notify();
          this.controls();
          this.el("status").textContent = this.error;
        }
      };
    for (const action of ["absolute", "insert", "delete", "convert"])
      this.el(action).onclick = () => {
        if (this.disabled || this.drag || this.error || !this.model) return;
        if (
          !confirm(
            "Change path command topology in the private draft? Relative/smooth commands become absolute. Morph endpoint topology must be updated compatibly. No files are written.",
          )
        )
          return;
        try {
          this.commit(
            topologyEdit(
              this.value,
              this.selected,
              action,
              this.el("segment-type").value,
            ),
          );
        } catch (error) {
          this.el("status").textContent = error.message;
        }
      };
    this.el("undo").onclick = () => this.travel(false);
    this.el("redo").onclick = () => this.travel(true);
    this.el("cancel").onclick = () => {
      if (this.disabled || this.drag) return;
      this.value = this.baseline;
      this.error = "";
      this.history = [];
      this.future = [];
      this.notify();
      this.render();
    };
    this.el("apply").onclick = () => {
      if (this.disabled || this.drag || this.error || !this.dirty) return;
      const detail = {
        value: this.value,
        base: this.baseline,
        contextKey: this._context,
      };
      const history = this.history,
        future = this.future;
      this.baseline = this.value;
      this.history = [];
      this.future = [];
      this.notify();
      if (!this.emit("path-change", detail)) {
        this.baseline = detail.base;
        this.history = history;
        this.future = future;
        this.notify();
      }
      this.render();
    };
    this.canvas.onpointerdown = (event) => this.down(event);
    this.canvas.onpointermove = (event) => this.move(event);
    this.canvas.onpointerup = (event) => this.up(event);
    this.canvas.onpointercancel = this.canvas.onlostpointercapture = (
      event,
    ) => {
      if (
        event.type === "lostpointercapture" &&
        this.canvas.hasPointerCapture?.(event.pointerId)
      )
        return;
      if (this.drag?.pointer === event.pointerId) this.cancelDrag();
    };
    this.canvas.onkeydown = (event) => {
      if (event.key === "Escape") {
        this.cancelDrag();
        return;
      }
      if (this.disabled || this.drag || this.error || !this.model) return;
      if (
        (event.ctrlKey || event.metaKey) &&
        ["z", "y"].includes(event.key.toLowerCase())
      ) {
        event.preventDefault();
        this.travel(event.shiftKey || event.key.toLowerCase() === "y");
        return;
      }
      const delta = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
      }[event.key];
      if (!delta) return;
      event.preventDefault();
      const { x, y } = this.point();
      try {
        this.commit(
          movedPoint(
            this.value,
            this.selected,
            x + delta[0] * (event.shiftKey ? 10 : 1),
            y + delta[1] * (event.shiftKey ? 10 : 1),
          ),
        );
      } catch (error) {
        this.el("status").textContent = error.message;
      }
    };
    this.render();
  }
  el(id) {
    return this.shadowRoot.getElementById(
      id === "status" ? "path-canvas-status" : id,
    );
  }
  emit(name, detail) {
    return this.dispatchEvent(
      new CustomEvent(name, {
        detail,
        bubbles: true,
        composed: true,
        cancelable: true,
      }),
    );
  }
  set contextKey(value) {
    if (value === this._context) return;
    this.cancelDrag(false);
    this._context = value;
    this.baseline = "";
    this.value = "";
    this.error = "";
    this.history = [];
    this.future = [];
    this.selected = 0;
    this.render();
  }
  get contextKey() {
    return this._context;
  }
  set path(value) {
    value = String(value ?? "");
    if (value === this.baseline) return;
    this.cancelDrag(false);
    this.baseline = value;
    this.value = value;
    this.error = "";
    this.history = [];
    this.future = [];
    this.selected = 0;
    this.render();
  }
  get dirty() {
    return this.value !== this.baseline || !!this.error || !!this.drag;
  }
  set disabled(value) {
    this._disabled = !!value;
    this.controls();
  }
  get disabled() {
    return !!this._disabled;
  }
  connectedCallback() {
    if (typeof ResizeObserver !== "undefined") {
      this.observer = new ResizeObserver(() => this.draw());
      this.observer.observe(this.canvas);
    }
    this.draw();
  }
  disconnectedCallback() {
    this.observer?.disconnect();
    this.observer = null;
    this.cancelDrag(false);
  }
  notify() {
    this.emit("path-dirty", { dirty: this.dirty });
  }
  remember(target, value) {
    target.push(value);
    while (
      target.length > 20 ||
      new TextEncoder().encode([...this.history, ...this.future].join(""))
        .length >
        128 * 1024
    ) {
      if (this.history.length) this.history.shift();
      else this.future.shift();
    }
  }
  commit(value, keepInputs = false) {
    if (this.disabled) return;
    if (value === this.value) {
      this.error = "";
      this.notify();
      this.render(keepInputs);
      return;
    }
    this.future = [];
    this.remember(this.history, this.value);
    this.value = value;
    this.error = "";
    this.notify();
    this.render(keepInputs);
  }
  travel(redo) {
    if (this.disabled || this.drag || this.error) return;
    const from = redo ? this.future : this.history,
      to = redo ? this.history : this.future;
    if (!from.length) return;
    this.remember(to, this.value);
    this.value = from.pop();
    this.notify();
    this.render();
  }
  point(index = this.selected) {
    const p = this.model.points[index];
    return { x: p.x, y: p.y };
  }

  view() {
    const points = this.model.points.map((_, index) => this.point(index));
    const minX = Math.min(...points.map((p) => p.x)),
      maxX = Math.max(...points.map((p) => p.x)),
      minY = Math.min(...points.map((p) => p.y)),
      maxY = Math.max(...points.map((p) => p.y));
    const scale = Math.min(
      580 / Math.max(1, maxX - minX),
      300 / Math.max(1, maxY - minY),
    );
    return {
      scale,
      x: 320 - ((minX + maxX) * scale) / 2,
      y: 180 - ((minY + maxY) * scale) / 2,
    };
  }
  numeric() {
    if (this.disabled || this.drag || !this.model) return;
    const x =
        this.el("x").value.trim() === "" ? NaN : Number(this.el("x").value),
      y = this.el("y").value.trim() === "" ? NaN : Number(this.el("y").value);
    try {
      this.commit(movedPoint(this.value, this.selected, x, y), true);
    } catch (error) {
      this.error = error.message;
      this.notify();
      this.controls();
      this.el("status").textContent = this.error;
    }
  }
  controls() {
    if (!this.canvas) return;
    const blocked = this.disabled || !this.model || !!this.drag;
    for (const id of ["x", "y", "point"])
      this.el(id).disabled = blocked || (id === "point" && !!this.error);
    const selected = this.model?.points[this.selected];
    if (selected?.axis === "x") this.el("y").disabled = true;
    if (selected?.axis === "y") this.el("x").disabled = true;
    for (const id of ["rx", "ry", "angle", "large", "sweep"])
      this.el(id).disabled = blocked || !selected?.arc;
    for (const id of [
      "absolute",
      "insert",
      "delete",
      "convert",
      "segment-type",
    ])
      this.el(id).disabled = blocked || !!this.error;
    this.el("undo").disabled = blocked || !!this.error || !this.history.length;
    this.el("redo").disabled = blocked || !!this.error || !this.future.length;
    this.el("apply").disabled = blocked || !!this.error || !this.dirty;
    this.el("cancel").disabled = this.disabled || !!this.drag || !this.dirty;
  }
  render(keepInputs = false) {
    try {
      this.model = editablePath(this.value);
      this.selected = Math.min(this.selected, this.model.points.length - 1);
      this.el("point").replaceChildren();
      for (const [index, p] of this.model.points.entries()) {
        const o = document.createElement("option");
        o.value = String(index);
        o.textContent = p.label;
        this.el("point").append(o);
      }
      this.el("point").value = String(this.selected);
      const { x, y } = this.point();
      const arc = this.model.points[this.selected].arc;
      this.el("arc").hidden = !arc;
      if (arc && !keepInputs) {
        const v = this.model.segments[arc.segment].values;
        for (const [key, index] of [
          ["rx", 0],
          ["ry", 1],
          ["angle", 2],
        ])
          this.el(key).value = String(v[arc.offset + index]);
        this.el("large").checked = !!v[arc.offset + 3];
        this.el("sweep").checked = !!v[arc.offset + 4];
      }
      if (!keepInputs) {
        this.el("x").value = String(x);
        this.el("y").value = String(y);
      }
      this.el("status").textContent =
        this.error ||
        `${this.model.points.length} points · ${this.dirty ? "Unsaved local canvas edits" : "No local edits"}. Arrow keys move1 unit; Shift10. Escape cancels a drag.`;
    } catch (error) {
      this.model = null;
      this.el("arc").hidden = true;
      this.el("point").replaceChildren();
      this.el("x").value = this.el("y").value = "";
      this.el("status").textContent = error.message;
    }
    this.controls();
    this.draw();
  }
  draw() {
    if (typeof Path2D === "undefined") return;
    const ctx = this.canvas.getContext("2d");
    if (!ctx) return;
    ctx.clearRect(0, 0, 640, 360);
    if (!this.model) return;
    const view = this.drag?.view || this.view();
    ctx.save();
    ctx.setTransform(view.scale, 0, 0, view.scale, view.x, view.y);
    const path = new Path2D(this.value);
    ctx.fillStyle = "#1976d233";
    ctx.strokeStyle = "#1976d2";
    ctx.lineWidth = 2 / view.scale;
    ctx.fill(path);
    ctx.stroke(path);
    ctx.strokeStyle = "#888";
    ctx.lineWidth = 1 / view.scale;
    ctx.setLineDash([4 / view.scale, 4 / view.scale]);
    let x = 0,
      y = 0,
      sx = 0,
      sy = 0;
    const guide = (a, b, c, d) => {
      ctx.beginPath();
      ctx.moveTo(a, b);
      ctx.lineTo(c, d);
      ctx.stroke();
    };
    for (const { command, values } of this.model.absolute) {
      const arity = { M: 2, L: 2, C: 6, Q: 4, A: 7, Z: 0 }[command];
      if (command === "Z") {
        x = sx;
        y = sy;
        continue;
      }
      for (let offset = 0; offset < values.length; offset += arity) {
        const v = values.slice(offset, offset + arity);
        if (command === "C") {
          guide(x, y, v[0], v[1]);
          guide(v[2], v[3], v[4], v[5]);
        }
        if (command === "Q") {
          guide(x, y, v[0], v[1]);
          guide(v[0], v[1], v[2], v[3]);
        }
        x = v[v.length - 2];
        y = v[v.length - 1];
        if (command === "M" && offset === 0) {
          sx = x;
          sy = y;
        }
      }
    }
    ctx.restore();
    this.model.points.forEach((p, index) => {
      const point = this.point(index);
      ctx.beginPath();
      ctx.arc(
        point.x * view.scale + view.x,
        point.y * view.scale + view.y,
        ((index === this.selected ? 7 : 5) * 640) /
          (this.canvas.getBoundingClientRect().width || 640),
        0,
        Math.PI * 2,
      );
      ctx.fillStyle = p.control ? "#ef6c00" : "#1976d2";
      ctx.fill();
      if (index === this.selected) {
        ctx.lineWidth = 2;
        ctx.strokeStyle = "#111";
        ctx.stroke();
      }
    });
  }
  down(event) {
    if (
      this.disabled ||
      this.drag ||
      this.error ||
      !this.model ||
      event.button !== 0 ||
      event.isPrimary === false
    )
      return;
    const box = this.canvas.getBoundingClientRect();
    if (!box.width || !box.height) return;
    const x = ((event.clientX - box.left) * 640) / box.width,
      y = ((event.clientY - box.top) * 360) / box.height,
      view = this.view();
    let nearest = -1,
      distance = (18 * 640) / box.width;
    this.model.points.forEach((_, index) => {
      const p = this.point(index),
        d = Math.hypot(
          p.x * view.scale + view.x - x,
          p.y * view.scale + view.y - y,
        );
      if (d < distance) {
        nearest = index;
        distance = d;
      }
    });
    if (nearest < 0) return;
    event.preventDefault();
    this.canvas.focus({ preventScroll: true });
    this.selected = nearest;
    this.drag = { pointer: event.pointerId, box, view, before: this.value };
    this.canvas.setPointerCapture?.(event.pointerId);
    this.notify();
    this.render();
  }
  move(event) {
    const d = this.drag;
    if (!d || d.pointer !== event.pointerId) return;
    const x =
        (((event.clientX - d.box.left) * 640) / d.box.width - d.view.x) /
        d.view.scale,
      y =
        (((event.clientY - d.box.top) * 360) / d.box.height - d.view.y) /
        d.view.scale;
    try {
      this.value = movedPoint(
        d.before,
        this.selected,
        Math.max(-4e6, Math.min(4e6, x)),
        Math.max(-4e6, Math.min(4e6, y)),
      );
      this.model = editablePath(this.value);
      const p = this.point();
      this.el("x").value = String(p.x);
      this.el("y").value = String(p.y);
      this.draw();
    } catch (error) {
      this.el("status").textContent = error.message;
    }
  }
  up(event) {
    if (this.drag?.pointer !== event.pointerId) return;
    const before = this.drag.before;
    this.drag = null;
    if (this.canvas.hasPointerCapture?.(event.pointerId))
      this.canvas.releasePointerCapture(event.pointerId);
    if (before !== this.value) {
      this.future = [];
      this.remember(this.history, before);
    }
    this.notify();
    this.render();
  }
  cancelDrag(notify = true) {
    const drag = this.drag;
    if (!drag) return;
    this.drag = null;
    this.value = drag.before;
    if (this.canvas.hasPointerCapture?.(drag.pointer))
      this.canvas.releasePointerCapture(drag.pointer);
    if (notify) this.notify();
    this.render();
  }
}
customElements.define("image-compositor-path-canvas", CompositorPathCanvas);
