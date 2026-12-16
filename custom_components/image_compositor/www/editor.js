// Admin layout editor: data is DOM text, never markup. No YAML/file writes.
export class ImageCompositorEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.layouts = {};
    this.dirty = false;
    this.pending = false;
    this.requestId = 0;
    this.selected = "";
  }
  connectedCallback() {
    if (!this.built) this.build();
    if (this._hass && !this.started) this.ready = this.start();
  }
  disconnectedCallback() {
    if (this.drag) this.cancelDrag();
  }
  set hass(value) {
    this._hass = value;
    if (this.isConnected && this.built && !this.started)
      this.ready = this.start();
    this.preview();
  }
  get hass() {
    return this._hass;
  }
  ws(action, extra = {}) {
    return this.hass.callWS({
      type: "image_compositor/editor",
      action,
      ...extra,
    });
  }
  el(id) {
    return this.shadowRoot.getElementById(id);
  }
  status(text) {
    if (this.built) this.el("status").textContent = text;
  }
  build() {
    this.built = true;
    this.shadowRoot.innerHTML = `<style>
    :host{container-type:inline-size;display:block;box-sizing:border-box;height:100%;overflow:auto;background:var(--primary-background-color,#f4f6f8);color:var(--primary-text-color,#18212b);font-family:var(--paper-font-body1_-_font-family,Arial)}
    *{box-sizing:border-box}header{display:flex;gap:12px;align-items:center;padding:16px;flex-wrap:wrap;background:var(--card-background-color,white);border-bottom:1px solid var(--divider-color,#ccd2da)}h1{font-size:20px;margin:0;flex:1}button,select,input{font:inherit;color:inherit;background:var(--card-background-color,white);border:1px solid var(--divider-color,#aeb8c2);border-radius:8px;padding:9px;min-height:40px}button{cursor:pointer}button:disabled{opacity:.5;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid var(--primary-color,#1976d2)}#save{background:var(--primary-color,#1976d2);color:white;border:0}.body{display:grid;grid-template-columns:minmax(0,1fr) 270px;gap:18px;padding:18px}main,aside{min-width:0}#stage{max-height:70vh;margin-inline:auto;position:relative;width:100%;overflow:hidden;touch-action:pan-y;border-radius:12px;border:1px solid var(--divider-color,#ccd2da);background:repeating-conic-gradient(#ccd2da33 0% 25%,transparent 0% 50%) 0/20px 20px}#preview{position:absolute;inset:0;width:100%;height:100%;object-fit:fill;pointer-events:none}.marker{position:absolute;transform:translate(-50%,-50%);padding:0;width:26px;height:26px;min-height:26px;border-radius:50%;border:2px solid white;background:#1976d2;color:white;font-size:12px;box-shadow:0 1px 5px #0008;touch-action:none}.marker.active{background:#e44d26;outline:3px solid #e44d2688}.marker:disabled{background:#64748b;opacity:.85}aside{background:var(--card-background-color,white);padding:16px;border-radius:12px}label{display:block;margin:10px 0 5px}select,input{max-width:100%;width:100%}#scenes{width:320px}aside>button{display:block;width:100%;margin-top:10px}.row{display:flex;gap:10px}.row>*{flex:1;min-width:0}p{font-size:13px;line-height:1.5;color:var(--secondary-text-color,#52606d)}#status{padding:4px 18px 18px;white-space:pre-wrap;overflow-wrap:anywhere}#layer-note{overflow-wrap:anywhere}#dirty{font-size:13px;color:#cf6215}@media(max-width:700px){.body{grid-template-columns:1fr;padding:12px;gap:12px}header{padding:12px}aside{padding:12px}#scenes{max-width:100%;flex-basis:100%}#stage{min-height:100px}}
    @container(max-width:700px){.body{grid-template-columns:1fr;padding:12px;gap:12px}header{padding:12px}aside{padding:12px}#scenes{max-width:100%;flex-basis:100%}}
    </style>
    <header><h1>Image Compositor</h1><span id="dirty"></span><select id="scenes" aria-label="Scene"></select><button id="refresh">Refresh</button><button id="reload">Reload YAML</button><button id="save">Save positions</button></header>
    <div class="body"><main><div id="stage"><img id="preview" alt="Rendered scene preview"></div><p>Drag a numbered anchor, or select it and use arrow keys (Shift: 0.1%). The picture updates after Save; dragging moves the anchor, not the baked-in image.</p></main>
    <aside><label for="layers">Root layer</label><select id="layers" aria-label="Root layer"></select><p id="layer-note"></p><div class="row"><div><label for="left">Left (%)</label><input id="left" type="number" min="0" max="100" step="0.1"></div><div><label for="top">Top (%)</label><input id="top" type="number" min="0" max="100" step="0.1"></div></div><label for="snap">Drag snap (%)</label><input id="snap" type="number" min="0" max="10" step="0.1" value="0.5"><button id="reset">Reset selected to YAML</button><button id="reset-all">Reset all to YAML</button><p>Saved overrides stay separate from YAML, includes and templates. Only static-position root layers are editable. Hidden, templated-position and moving layers are read-only. A group moves as one root.</p></aside></div><div id="status" role="status" aria-live="polite"></div>`;
    this.el("refresh").onclick = () => this.refresh();
    this.el("reload").onclick = () => this.reload();
    this.el("save").onclick = () => this.save();
    this.el("scenes").onchange = () => this.switchScene();
    this.el("layers").onchange = () => {
      this.selected = this.el("layers").value;
      this.form();
    };
    for (const axis of ["left", "top"])
      this.el(axis).onchange = () => this.numeric(axis);
    this.el("reset").onclick = () => this.reset(false);
    this.el("reset-all").onclick = () => this.reset(true);
    const stage = this.el("stage");
    stage.onpointerdown = (e) => this.beginDrag(e);
    stage.onpointermove = (e) => this.dragMove(e);
    stage.onpointerup = () => {
      this.drag = null;
    };
    stage.onpointercancel = () => this.cancelDrag();
    stage.onkeydown = (e) => {
      const key = {
        ArrowLeft: [-1, 0],
        ArrowRight: [1, 0],
        ArrowUp: [0, -1],
        ArrowDown: [0, 1],
      }[e.key];
      const marker = e.target.closest(".marker");
      if (!key || !marker) return;
      const layer = this.model?.layers.find((x) => x.id === marker.layerId);
      if (!layer?.editable) return;
      e.preventDefault();
      this.selected = layer.id;
      const p = this.point(layer);
      const step = e.shiftKey ? 0.1 : 1;
      this.move(layer.id, p.left + key[0] * step, p.top + key[1] * step);
    };
    this.form();
  }
  async start() {
    this.started = true;
    this.pending = true;
    this.form();
    try {
      this.scenes = await this.ws("list");
      this.el("scenes").replaceChildren();
      for (const scene of this.scenes) {
        const o = document.createElement("option");
        o.value = scene.entry_id;
        o.textContent = scene.title;
        this.el("scenes").append(o);
      }
      this.entryId = this.scenes.some((s) => s.entry_id === this.entryId)
        ? this.entryId
        : this.scenes[0]?.entry_id;
      this.el("scenes").value = this.entryId || "";
      if (this.entryId) await this.load();
      else {
        this.model = null;
        this.el("stage")
          .querySelectorAll(".marker")
          .forEach((x) => x.remove());
        this.el("preview").removeAttribute("src");
        this.status("Enable the visual editor in a scene’s Configure screen.");
      }
    } catch (e) {
      this.status(e.message || String(e));
    } finally {
      this.pending = false;
      this.form();
    }
  }
  async switchScene() {
    const id = this.el("scenes").value;
    if (this.dirty && !confirm("Discard unsaved position edits?")) {
      this.el("scenes").value = this.entryId;
      return;
    }
    this.entryId = id;
    await this.load();
  }
  async refresh() {
    if (this.pending) return;
    if (this.dirty && !confirm("Discard unsaved position edits?")) return;
    this.ready = this.start();
    await this.ready;
  }
  async load() {
    const request = ++this.requestId;
    this.pending = true;
    this.form();
    try {
      const model = await this.ws("get", { entry_id: this.entryId });
      if (request !== this.requestId) return;
      this.model = model;
      this.layouts = structuredClone(model.overrides);
      this.dirty = false;
      this.selected = model.layers.some((x) => x.id === this.selected)
        ? this.selected
        : model.layers[0]?.id;
      this.draw();
      this.status(
        model.stale
          ? "YAML/includes changed. Reload YAML before editing."
          : !model.ready
            ? "Scene/preview is unavailable, updating, or has a render error. Wait for a current render, enable an output entity, or fix the scene before editing."
            : "Positions are anchors in the declared scene canvas. Save explicitly to apply.",
      );
    } catch (e) {
      if (request === this.requestId) {
        this.model = null;
        this.el("stage")
          .querySelectorAll(".marker")
          .forEach((x) => x.remove());
        this.el("preview").removeAttribute("src");
        this.status(e.message || String(e));
      }
    } finally {
      if (request === this.requestId) {
        this.pending = false;
        this.form();
      }
    }
  }
  point(layer) {
    return (
      (Object.hasOwn(this.layouts, layer.id)
        ? this.layouts[layer.id]
        : null) || { left: layer.left, top: layer.top }
    );
  }
  draw() {
    const stage = this.el("stage");
    stage.style.aspectRatio = `${this.model.canvas.width}/${this.model.canvas.height}`;
    stage.style.maxWidth = `calc(70vh * ${this.model.canvas.width / this.model.canvas.height})`;
    stage.querySelectorAll(".marker").forEach((x) => x.remove());
    this.markers = new Map();
    this.el("layers").replaceChildren();
    this.model.layers.forEach((layer, index) => {
      const o = document.createElement("option");
      o.value = layer.id;
      o.textContent = `${index + 1}. ${layer.id}${layer.editable ? "" : " (read-only)"}`;
      this.el("layers").append(o);
      if (!layer.visible || !layer.editable) return;
      const b = document.createElement("button");
      b.className = "marker";
      b.layerId = layer.id;
      b.textContent = String(index + 1);
      b.title = layer.id;
      b.setAttribute("aria-label", `Position ${layer.id}`);
      b.disabled = !layer.editable;
      b.onclick = () => {
        this.selected = layer.id;
        this.form();
      };
      stage.append(b);
      this.markers.set(layer.id, b);
    });
    this.preview();
    this.form();
  }
  preview() {
    if (!this.built || !this.model) return;
    const src =
      this._hass?.states?.[this.model.entity_id]?.attributes?.entity_picture;
    if (
      this.model.ready &&
      typeof src === "string" &&
      /^\/api\/(image_proxy|camera_proxy)\//.test(src)
    ) {
      if (this.el("preview").getAttribute("src") !== src)
        this.el("preview").setAttribute("src", src);
    } else this.el("preview").removeAttribute("src");
  }
  form() {
    if (!this.built) return;
    const layer = this.model?.layers.find((x) => x.id === this.selected);
    const p = layer ? this.point(layer) : {};
    this.el("layers").value = this.selected || "";
    for (const axis of ["left", "top"]) {
      this.el(axis).disabled = this.pending || !layer?.editable;
      this.el(axis).value = Number.isFinite(p[axis])
        ? Math.round(p[axis] * 10000) / 10000
        : "";
    }
    for (const l of this.model?.layers || []) {
      const b = this.markers?.get(l.id);
      if (b) {
        const pos = this.point(l);
        b.style.left = `${pos.left}%`;
        b.style.top = `${pos.top}%`;
        b.classList.toggle("active", l.id === this.selected);
        b.disabled = this.pending || !l.editable;
      }
    }
    this.el("dirty").textContent = this.dirty ? "Unsaved edits" : "";
    this.el("save").disabled =
      this.pending || !this.dirty || !this.model?.ready || this.model?.stale;
    this.el("reset").disabled = this.pending || !layer?.editable;
    this.el("reset-all").disabled =
      this.pending || !this.model?.ready || this.model?.stale;
    this.el("refresh").disabled = this.pending;
    this.el("reload").disabled = this.pending || !this.entryId;
    this.el("scenes").disabled = this.pending;
    this.el("layer-note").textContent = layer
      ? `${layer.anchor === "top_left" ? "Top-left" : "Center"} anchor. ${layer.editable ? "Editable root layer." : !layer.visible ? "Hidden by its conditions." : "Read-only: dynamic position or unavailable/stale preview."}`
      : "";
  }
  move(id, left, top) {
    if (this.pending || !this.model?.layers.find((x) => x.id === id)?.editable)
      return;
    if (!Number.isFinite(left) || !Number.isFinite(top)) return;
    this.layouts = {
      ...this.layouts,
      [id]: {
        left: Math.max(0, Math.min(100, left)),
        top: Math.max(0, Math.min(100, top)),
      },
    };
    this.dirty = true;
    this.form();
  }
  numeric(changed) {
    const layer = this.model?.layers.find((x) => x.id === this.selected);
    if (!layer?.editable) return;
    const point = this.point(layer);
    const left = changed === "top" ? point.left : Number(this.el("left").value),
      top = changed === "left" ? point.top : Number(this.el("top").value);
    if (
      !this.el("left").value ||
      !this.el("top").value ||
      left < 0 ||
      left > 100 ||
      top < 0 ||
      top > 100
    ) {
      this.status("Coordinates must be from 0 to 100%.");
      return;
    }
    this.move(this.selected, left, top);
  }
  beginDrag(e) {
    if (this.pending) return;
    const b = e.target.closest(".marker");
    if (!b || b.disabled) return;
    const l = this.model.layers.find((x) => x.id === b.layerId);
    if (!l?.editable) return;
    e.preventDefault();
    this.selected = l.id;
    const r = this.el("stage").getBoundingClientRect(),
      p = this.point(l);
    this.drag = {
      id: l.id,
      pointer: e.pointerId,
      offsetX: e.clientX - r.left - (r.width * p.left) / 100,
      offsetY: e.clientY - r.top - (r.height * p.top) / 100,
      layouts: structuredClone(this.layouts),
      dirty: this.dirty,
    };
    this.el("stage").setPointerCapture?.(e.pointerId);
    this.form();
  }
  dragMove(e) {
    if (!this.drag || e.pointerId !== this.drag.pointer) return;
    const r = this.el("stage").getBoundingClientRect();
    if (!r.width || !r.height) return;
    let x = ((e.clientX - r.left - this.drag.offsetX) / r.width) * 100,
      y = ((e.clientY - r.top - this.drag.offsetY) / r.height) * 100;
    const snap = Number(this.el("snap").value);
    if (Number.isFinite(snap) && snap > 0 && snap <= 10) {
      x = Math.round(x / snap) * snap;
      y = Math.round(y / snap) * snap;
    }
    this.move(this.drag.id, x, y);
  }
  cancelDrag() {
    if (!this.drag) return;
    this.layouts = this.drag.layouts;
    this.dirty = this.drag.dirty;
    this.drag = null;
    this.form();
  }
  reset(all) {
    if (this.pending || !this.model) return;
    if (
      all &&
      !confirm(
        "Remove all saved position overrides after the next Save? YAML is not changed.",
      )
    )
      return;
    const ids = all ? Object.keys(this.layouts) : [this.selected];
    for (const id of ids) {
      delete this.layouts[id];
      const l = this.model.layers.find((x) => x.id === id);
      if (l && l.base_left !== null) {
        l.left = l.base_left;
        l.top = l.base_top;
      }
    }
    this.dirty = true;
    this.form();
  }
  async reload() {
    if (this.pending || !this.entryId) return;
    if (this.dirty && !confirm("Discard unsaved edits and reload YAML?"))
      return;
    this.pending = true;
    this.form();
    try {
      await this.hass.callService("image_compositor", "reload", {
        entry_id: this.entryId,
      });
      await this.load();
    } catch (e) {
      this.status(e.message || String(e));
    } finally {
      this.pending = false;
      this.form();
    }
  }
  async save() {
    if (this.pending || !this.dirty || !this.model?.ready || this.model?.stale)
      return;
    if (
      !confirm(
        "Save these root positions as overrides? YAML/includes/templates stay unchanged.",
      )
    )
      return;
    this.pending = true;
    this.form();
    try {
      const result = await this.ws("save", {
        entry_id: this.entryId,
        expected_revision: this.model.revision,
        layouts: structuredClone(this.layouts),
      });
      this.model.revision = result.revision;
      this.layouts = structuredClone(result.overrides);
      for (const l of this.model.layers) {
        if (l.editable) {
          const p = this.point(l);
          l.left = p.left;
          l.top = p.top;
        }
      }
      this.dirty = false;
      this.status(
        "Saved. The helper reloads automatically; the rendered picture updates when that completes.",
      );
    } catch (e) {
      this.status(e.message || String(e));
    } finally {
      this.pending = false;
      this.form();
    }
  }
}
if (!customElements.get("image-compositor-editor"))
  customElements.define("image-compositor-editor", ImageCompositorEditor);
