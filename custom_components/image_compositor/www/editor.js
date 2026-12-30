import "./path-canvas.js?v=0.58.0";
import "./keyframe-editor.js?v=0.56.0";
import "./code-field.js?v=0.25.0";
import { objectPreset, SHAPE_PRESETS } from "./object-presets.js?v=0.32.0";

// Canonical wrappers keep a validated original expression live and are rebased,
// not recursively wrapped, by later gestures. Header alone is never authority.
export function adjustedTemplate(
  control,
  { pixels = 0, percent = 0, factor = 1 } = {},
) {
  if (!control?.supported) throw Error("Unsupported template adjustment");
  const before = control.adjustment;
  const values = {
    pixels: before.pixels + pixels,
    percent: before.percent + percent,
    factor: before.factor * factor,
  };
  if (
    !Object.values(values).every(Number.isFinite) ||
    Math.abs(values.pixels) > 1e6 ||
    Math.abs(values.percent) > 1e6 ||
    values.factor < 1e-12 ||
    values.factor > 1e12
  )
    throw Error("Template adjustment exceeds finite limits");
  const data = {
    source: control.source,
    kind: control.kind,
    pixels: String(values.pixels),
    percent: String(values.percent),
    factor: String(values.factor),
  };
  return buildTemplate(control, data);
}
function buildTemplate(control, data) {
  const sourceBytes = new TextEncoder().encode(data.source);
  if (sourceBytes.length > 4096)
    throw Error("Template source exceeds4096 bytes");
  const name = "__ic_graphical_value",
    expr = control.expression;
  const value = control.suffix ? `((${expr}) ~ '%')` : `(${expr})`;
  const text = `(${name} | string | trim)`,
    numeric = `((${name} | string) | float)`,
    percentage = `(${text}[:-1] | float)`;
  let body;
  if (data.kind === "width")
    body = `'auto' if ${text} == 'auto' else (((${percentage} * ${data.factor}) | string) ~ '%') if ${text}.endswith('%') else (${numeric} * ${data.factor})`;
  else if (data.kind === "rotation") body = `${numeric} + ${data.pixels}`;
  else
    body = `(((${percentage} + ${data.percent}) | string) ~ '%') if ${text}.endswith('%') else (${numeric} + ${data.pixels})`;
  const bytes = new TextEncoder().encode(JSON.stringify(data));
  const encoded = btoa(
    Array.from(bytes, (b) => String.fromCharCode(b)).join(""),
  );
  const assignment = control.capture
    ? `{% set ${name} %}${expr}{% endset %}`
    : `{% set ${name} = ${value} %}`;
  const result = `{# ic-adjust:${encoded} #}${assignment}{{ ${body} }}`;
  if (new TextEncoder().encode(result).length > 16384)
    throw Error("Template adjustment exceeds16384 bytes");
  return result;
}
export function currentTemplateControl(control, source) {
  if (!control?.supported)
    throw Error(control?.reason || "Template control unavailable");
  if (source === control.source)
    return {
      ...control,
      adjustment: { pixels: 0, percent: 0, factor: 1 },
      resolved_pixels: control.resolved_pixels / control.adjustment.factor,
    };
  if (
    typeof source !== "string" ||
    !source.startsWith("{# ic-adjust:") ||
    source.length > 16384
  )
    throw Error("Template changed; Preview/Save then refresh before dragging");
  const end = source.indexOf(" #}");
  const bytes = Uint8Array.from(atob(source.slice(13, end)), (c) =>
    c.charCodeAt(0),
  );
  const data = JSON.parse(
    new TextDecoder("utf-8", { fatal: true }).decode(bytes),
  );
  if (
    data.source !== control.source ||
    data.kind !== control.kind ||
    Object.keys(data).join(",") !== "source,kind,pixels,percent,factor"
  )
    throw Error("Template adjustment metadata mismatch");
  const values = {};
  for (const key of ["pixels", "percent", "factor"]) {
    if (
      typeof data[key] !== "string" ||
      data[key].length > 40 ||
      !/^-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:e[+-]?[0-9]+)?$/.test(data[key])
    )
      throw Error("Malformed template adjustment");
    values[key] = Number(data[key]);
  }
  const next = { ...control, adjustment: values };
  // Validate finite limits, then reconstruct from exact header number strings.
  adjustedTemplate(next);
  if (buildTemplate(control, data) !== source)
    throw Error("Template adjustment body mismatch");
  next.resolved_pixels =
    control.resolved_pixels * (values.factor / control.adjustment.factor);
  return next;
}

// JSON patch operations never walk inherited keys (IDs/variables may be __proto__).
const mapping = (v) => v !== null && typeof v === "object" && !Array.isArray(v);
const put = (o, k, v) =>
  Object.defineProperty(o, k, {
    value: v,
    enumerable: true,
    writable: true,
    configurable: true,
  });
function mergeFields(base, patch) {
  for (const [key, value] of Object.entries(patch)) {
    if (mapping(value) && Object.hasOwn(base, key) && mapping(base[key]))
      mergeFields(base[key], value);
    else put(base, key, structuredClone(value));
  }
  return base;
}
function deleteField(base, path) {
  for (const key of path.slice(0, -1)) {
    if (!mapping(base) || !Object.hasOwn(base, key)) return;
    base = base[key];
  }
  if (mapping(base)) delete base[path.at(-1)];
}
function setField(base, path, value) {
  for (const key of path.slice(0, -1)) {
    if (!Object.hasOwn(base, key) || !mapping(base[key])) put(base, key, {});
    base = base[key];
  }
  put(base, path.at(-1), structuredClone(value));
}
function patchFields(base, patch) {
  const result = structuredClone(base);
  for (const path of patch.unset || []) deleteField(result, path);
  mergeFields(result, patch.fields || {});
  result.layout ||= {};
  result.variables ||= {};
  for (const key of ["left", "top"])
    if (Object.hasOwn(patch, key)) put(result.layout, key, patch[key]);
  for (const [key, value] of Object.entries(patch.variables || {}))
    put(result.variables, key, structuredClone(value));
  return result;
}
function diffFields(oldValue, newValue, path, patch) {
  if (mapping(oldValue) && mapping(newValue)) {
    for (const key of Object.keys(oldValue))
      if (!Object.hasOwn(newValue, key)) {
        const target = [...path, key];
        deleteField(patch.fields, target);
        if (
          !patch.unset.some((p) => JSON.stringify(p) === JSON.stringify(target))
        )
          patch.unset.push(target);
      }
    for (const [key, value] of Object.entries(newValue))
      diffFields(
        Object.hasOwn(oldValue, key) ? oldValue[key] : undefined,
        value,
        [...path, key],
        patch,
      );
  } else if (JSON.stringify(oldValue) !== JSON.stringify(newValue))
    setField(patch.fields, path, newValue);
}
const CONTENT_KEYS = [
  "source",
  "animated_source",
  "frames",
  "sequence",
  "icon",
  "text",
  "shape",
  "group",
  "icon_style",
  "text_style",
  "shape_style",
  "svg_elements",
];
const SVG_STYLE_FIELDS = [
  ["origin_x", "SVG origin X (parent units or Jinja)"],
  ["origin_y", "SVG origin Y (parent units or Jinja)"],
  ["rotation", "SVG rotation (degrees or Jinja)"],
  ["translate_x", "SVG translate X (parent units or Jinja)"],
  ["translate_y", "SVG translate Y (parent units or Jinja)"],
  ["scale_x", "SVG scale X (0–100 or Jinja)"],
  ["scale_y", "SVG scale Y (0–100 or Jinja)"],
  ["opacity", "SVG opacity (0–1 or Jinja)"],
  ["fill", "SVG fill (color, none or Jinja)"],
  ["stroke", "SVG stroke (color, none or Jinja)"],
  ["stroke_dashoffset", "SVG dash offset (SVG units or Jinja)"],
  ["path_data", "SVG path data (commands or Jinja)"],
];
// Admin editor: DOM text only. Position overrides and explicit YAML saves are separate.
export class ImageCompositorEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.layouts = {};
    this.dirty = false;
    this.pending = false;
    this.requestId = 0;
    this.selected = "";
    this.history = [];
    this.future = [];
    this.savedLayouts = {};
    this.previewId = 0;
    this.zoom = 1;
    this.sourcePreviewVersion = 0;
    this.managerRequestId = 0;
    this.exportUrls = new Map();
    this.collapsedNodes = new Set();
    this.paneWidths = { tree: 220, properties: 340 };
    this.treeHeight = 360;
    this.beforeUnload = (e) => {
      if (this.unsaved() || this.assetUploading) {
        e.preventDefault();
        e.returnValue = "";
      }
    };
  }
  connectedCallback() {
    if (!this.built) this.build();
    this.observePanes();
    window.addEventListener("beforeunload", this.beforeUnload);
    if (this._hass && !this.started) this.ready = this.start();
  }
  disconnectedCallback() {
    this.cancelTransform();
    if (this.drag) this.cancelDrag();
    this.finishPaneResize(null, true);
    this.paneObserver?.disconnect();
    window.removeEventListener("resize", this.paneWindowResize);
    window.removeEventListener("beforeunload", this.beforeUnload);
    clearTimeout(this.previewTimer);
    this.previewId++;
    this.cancelSourcePreview();
    this.closeAssets();
    for (const url of this.exportUrls.keys()) this.releaseExport(url);
  }
  set hass(value) {
    this._hass = value;
    if (this.isConnected && this.built && !this.started)
      this.ready = this.start();
    this.updateCodeFields();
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
    *{box-sizing:border-box}header{display:flex;gap:12px;align-items:center;padding:16px;flex-wrap:wrap;background:var(--card-background-color,white);border-bottom:1px solid var(--divider-color,#ccd2da)}h1{font-size:20px;margin:0;flex:1}button,select,input{font:inherit;color:inherit;background:var(--card-background-color,white);border:1px solid var(--divider-color,#aeb8c2);border-radius:8px;padding:9px;min-height:40px}button{cursor:pointer}button:disabled{opacity:.5;cursor:default}button:focus-visible,input:focus-visible,select:focus-visible{outline:3px solid var(--primary-color,#1976d2)}#save{background:var(--primary-color,#1976d2);color:white;border:0}.body{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:18px;padding:18px}main,aside{min-width:0}#stage{max-height:70vh;margin-inline:auto;position:relative;width:100%;overflow:hidden;touch-action:pan-y;border-radius:12px;border:1px solid var(--divider-color,#ccd2da);background:repeating-conic-gradient(#ccd2da33 0% 25%,transparent 0% 50%) 0/20px 20px}#preview{position:absolute;inset:0;width:100%;height:100%;object-fit:fill;pointer-events:none}.marker{position:absolute;transform:translate(-50%,-50%);padding:0;width:26px;height:26px;min-height:26px;border-radius:50%;border:2px solid white;background:#1976d2;color:white;font-size:12px;box-shadow:0 1px 5px #0008;touch-action:none}.marker.active{background:#e44d26;outline:3px solid #e44d2688}.marker:disabled{background:#64748b;opacity:.85}aside{background:var(--card-background-color,white);padding:16px;border-radius:12px}label{display:block;margin:10px 0 5px}select,input{max-width:100%;width:100%}#scenes{width:320px}aside>button{display:block;width:100%;margin-top:10px}.row{display:flex;gap:10px}.row>*{flex:1;min-width:0}p{font-size:13px;line-height:1.5;color:var(--secondary-text-color,#52606d)}#status{padding:4px 18px 18px;white-space:pre-wrap;overflow-wrap:anywhere}#layer-note{overflow-wrap:anywhere}#dirty{font-size:13px;color:#cf6215;flex:0 0 100px;min-width:100px;min-height:18px;white-space:nowrap}@media(max-width:700px){.body{grid-template-columns:1fr;padding:12px;gap:12px}header{padding:12px}aside{padding:12px}#scenes{max-width:100%;flex-basis:100%}#stage{min-height:100px}}
    @container(max-width:700px){.body{grid-template-columns:1fr;padding:12px;gap:12px}header{padding:12px}aside{padding:12px}#scenes{max-width:100%;flex-basis:100%}}
    #pose-tools{display:flex;flex-wrap:wrap;align-items:center;gap:6px;max-width:100%;min-width:0}#pose-tools[hidden]{display:none}#pose-frame{width:120px;max-width:100%;padding:0}#pose-status{flex-basis:100%;overflow-wrap:anywhere;font-size:12px}#pose-tools button{min-height:34px;padding:7px}
    .tools{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}.tools label{display:flex;align-items:center;gap:5px;margin:0;font-size:13px}.tools input[type=checkbox]{width:auto;min-height:0}.tools select{width:auto}.viewport{overflow:auto;max-height:72vh;overscroll-behavior:contain}#stage{max-height:none;flex-shrink:0}.grid{display:none;position:absolute;inset:0;pointer-events:none;background-image:linear-gradient(to right,#1976d255 1px,transparent 1px),linear-gradient(to bottom,#1976d255 1px,transparent 1px);background-size:10% 10%}#stage[data-grid=true] .grid{display:block}.align{display:flex;gap:6px;margin:8px 0}.align button{flex:1;font-size:13px;padding:7px}.nudge{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:8px}#preview-status{margin:8px 0;min-height:20px}#layers{height:145px}#search{margin-bottom:6px}
    .inspector{border-top:1px solid var(--divider-color,#ccd2da);margin-top:18px;padding-top:12px}.inspector textarea{display:block;width:100%;min-height:70px;resize:vertical;font:13px/1.5 monospace;color:inherit;background:var(--primary-background-color,#f4f6f8);border:1px solid var(--divider-color,#aeb8c2);border-radius:8px;padding:8px}.inspector button{margin:5px 0;width:100%}aside summary{cursor:pointer;font-weight:600;padding:8px 0}#numeric-controls{margin-top:14px}#numeric-controls>button{width:100%;margin-top:8px}.inspector pre{white-space:pre-wrap;overflow-wrap:anywhere;font:12px/1.4 monospace}.inspector p{white-space:pre-wrap;overflow-wrap:anywhere}aside{align-self:start}
    .source{margin:0 18px 18px;padding:16px;border:1px solid var(--divider-color,#ccd2da);border-radius:12px;background:var(--card-background-color,white)}.source .tools{margin-top:12px}.source textarea{display:block;box-sizing:border-box;width:100%;min-height:420px;padding:12px;resize:vertical;font:14px/1.5 monospace;color:inherit;background:var(--primary-background-color,#f4f6f8);border:1px solid var(--divider-color,#ccd2da);border-radius:8px;tab-size:2}.source select{width:min(100%,500px)}#source-status{white-space:pre-wrap;overflow-wrap:anywhere}

    .body{grid-template-columns:var(--tree-width,220px) 10px minmax(280px,1fr) 10px var(--property-width,340px);gap:0;align-items:start}.body main{padding-inline:12px}.object-pane{min-width:0;background:var(--card-background-color,white);padding:12px;border-radius:12px}.object-pane h2{font-size:16px;margin:0 0 12px}.tree-tools{display:flex;gap:6px;margin-block:8px}.tree-tools button{flex:1;padding:5px;font-size:12px}.tree-scroll{overflow:auto;height:var(--tree-height,360px);min-height:120px;max-height:65vh;border:1px solid var(--divider-color,#ccd2da);border-radius:8px}#layers{height:auto;min-height:100%;padding:4px}.tree-row{display:flex;align-items:center;gap:5px;padding:7px 5px;min-height:36px;cursor:pointer;white-space:nowrap;width:max-content;min-width:100%;border-radius:4px;font-size:13px}.tree-row[aria-selected=true]{background:var(--primary-color,#1976d2);color:white}.tree-row:focus-visible{outline:2px solid var(--primary-color,#1976d2);outline-offset:-2px}.tree-label{padding-right:8px}.tree-toggle{display:inline-flex;align-items:center;justify-content:center;min-width:22px;min-height:26px;cursor:pointer}.tree-kind{font-size:11px;opacity:.75}.pane-divider{align-self:stretch;min-height:120px;cursor:col-resize;touch-action:none;position:relative}.pane-divider:after{content:"";position:absolute;inset:0 3px;background:var(--divider-color,#ccd2da);border-radius:5px;opacity:.6}.pane-divider:hover:after,.pane-divider:focus-visible:after{background:var(--primary-color,#1976d2);opacity:1}.pane-divider:focus-visible{outline:2px solid var(--primary-color,#1976d2)}#tree-height-divider{height:12px;min-height:12px;cursor:row-resize;touch-action:none;border-block:3px solid transparent;background:var(--divider-color,#ccd2da);background-clip:content-box}#tree-height-divider:focus-visible{outline:2px solid var(--primary-color,#1976d2)}#properties-pane{max-height:80vh;overflow:auto;overscroll-behavior:contain}.resizing{user-select:none}.resizing #stage{pointer-events:none}.object-pane .tree-note{font-size:12px;margin-bottom:0}.body[data-stacked=true]{grid-template-columns:minmax(0,1fr);gap:12px}.body[data-stacked=true]>.pane-divider{display:none}.body[data-stacked=true] main{padding-inline:0}.body[data-stacked=true] #properties-pane{max-height:none}.body[data-stacked=true] .tree-scroll{max-height:45vh}
    @media(max-width:1000px){.body{grid-template-columns:minmax(0,1fr);gap:12px}.body>.pane-divider{display:none}.body main{padding-inline:0}#properties-pane{max-height:none}.tree-scroll{max-height:45vh}}
    @container(max-width:1000px){.body{grid-template-columns:minmax(0,1fr);gap:12px}.body>.pane-divider{display:none}.body main{padding-inline:0}#properties-pane{max-height:none}.tree-scroll{max-height:45vh}}

    .body[data-yaml=true]{grid-template-columns:minmax(0,1fr) minmax(320px,1fr);gap:18px}.body[data-yaml=true]>.object-pane,.body[data-yaml=true]>.pane-divider,.body[data-yaml=true]>#properties-pane{display:none}.body[data-yaml=true] main{grid-column:1;padding-inline:0}.body[data-yaml=true]>.source{grid-column:2;margin:0;min-width:0}.body[data-yaml=true] .marker{display:none}.body[data-yaml=true] #draft,.body[data-yaml=true] #auto-preview-control,.body[data-yaml=true] #markers-control,.body[data-yaml=true] #nested-pick-control{display:none}.body[data-yaml=true][data-stacked=true]{grid-template-columns:minmax(0,1fr)}.body[data-yaml=true][data-stacked=true]>.source{grid-column:1}.body[data-yaml=true] .source textarea{min-height:55vh}.body[data-yaml=true] .source h2{margin-top:0}
    @media(max-width:1000px){.body[data-yaml=true]{grid-template-columns:minmax(0,1fr)}.body[data-yaml=true]>.source{grid-column:1}}
    @container(max-width:1000px){.body[data-yaml=true]{grid-template-columns:minmax(0,1fr)}.body[data-yaml=true]>.source{grid-column:1}}
    image-compositor-code-field{display:block;width:100%;min-width:0}.inspector image-compositor-code-field{--code-mirror-min-height:100px;--code-mirror-max-height:280px;--code-field-min-height:100px}.source image-compositor-code-field{--code-mirror-min-height:55vh;--code-mirror-max-height:65vh;--code-field-min-height:55vh}

    .object-pane h2{display:flex;align-items:center;justify-content:space-between;gap:6px;margin:0 0 8px}#tree-count{min-width:0;overflow:hidden;text-overflow:ellipsis;flex:1;text-align:right;font-size:11px;font-weight:400;color:var(--secondary-text-color,#52606d);white-space:nowrap}.tree-search{position:relative}.tree-search input{min-height:30px;height:30px;padding:5px 28px 5px 8px;font-size:12px;margin:0}.tree-search button{position:absolute;inset-inline-end:2px;top:2px;min-height:26px;width:26px;padding:0;border:0;background:transparent;font-size:16px}.tree-search button[hidden]{display:none}.tree-search input::-webkit-search-cancel-button{display:none}.tree-tools{gap:4px;margin-block:6px}.tree-tools button{min-height:28px;height:28px;padding:3px 6px;font-size:11px}.tree-view-tools{display:flex;flex-wrap:wrap;gap:4px;margin-bottom:6px;align-items:center}.tree-view-tools select{width:0;flex:1 1 92px;min-width:92px;min-height:28px;height:28px;padding:3px;font-size:11px}.tree-view-tools button{flex:1 1 86px;min-height:28px;height:28px;font-size:11px;padding:3px 6px;white-space:nowrap}#layers{padding:2px;position:relative}.tree-row{user-select:none;height:26px;min-height:26px;line-height:20px;padding:0 4px;gap:4px;width:100%;overflow:hidden;font-size:12px;border-radius:4px}.tree-row:hover:not([aria-selected=true]){background:var(--secondary-background-color,#edf1f5)}.tree-row[aria-selected=true]{box-shadow:inset 2px 0 currentColor}.tree-row[aria-selected=true]:focus-visible{outline-color:currentColor}.tree-row[aria-selected=true] .tree-child-count{background:transparent;opacity:1;box-shadow:inset 0 0 0 1px #ffffff66}.tree-toggle{flex:0 0 18px;width:18px;min-width:18px;min-height:22px;height:22px;line-height:18px}.tree-toggle[data-forced=true]{opacity:.5;cursor:default}.tree-label mark{color:inherit;background:rgba(127,127,127,.22);font-weight:600;border-radius:2px}.tree-row[aria-selected=true] .tree-label mark{background:transparent;text-decoration:underline}.tree-label{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;padding:0}.tree-type-icon{flex:0 0 14px;width:14px;height:14px;color:inherit;opacity:.8}.tree-state{flex:0 0 16px;width:16px;text-align:center;font:600 12px/20px monospace;opacity:.85}.tree-child-count{flex:0 0 auto;font:10px/16px monospace;padding:0 4px;border-radius:7px;background:var(--divider-color,#ccd2da33);opacity:.85}.tree-row[data-hidden=true]:not([aria-selected=true]) .tree-label{opacity:.6}#workspace[data-tree-density=comfortable] .tree-row{height:38px;min-height:38px;font-size:13px}.tree-selection{margin:6px 0 0;font-size:11px;line-height:1.4;overflow-wrap:anywhere}.tree-selection:empty{display:none}.tree-search-label{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}#reset-panes{min-height:28px;padding:3px 6px;font-size:11px}
    @media(pointer:coarse){.tree-row{height:34px;min-height:34px;font-size:13px}.tree-toggle{min-height:30px;height:30px;flex-basis:24px;width:24px}#workspace[data-tree-density=comfortable] .tree-row{height:44px;min-height:44px}.tree-tools button,.tree-view-tools select,.tree-view-tools button{min-height:32px;height:32px}.tree-search input{height:34px;min-height:34px}.tree-search button{min-height:30px;height:30px}}
    #workspace[hidden]{display:none}.override-manager[hidden]{display:none}.override-manager{padding:18px}.override-group{margin:12px 0;padding:12px;border:1px solid var(--divider-color,#ccd2da);border-radius:10px}.override-entry{border-top:1px solid var(--divider-color,#ccd2da);padding:8px 0}.override-entry summary{cursor:pointer;overflow-wrap:anywhere}.override-manager pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:260px;overflow:auto;font:12px/1.5 monospace}.override-group h3{margin:0}.override-group p{overflow-wrap:anywhere}.override-manager button{max-width:100%;overflow-wrap:anywhere;white-space:normal}.override-heading{display:flex;gap:12px;align-items:center;justify-content:space-between;flex-wrap:wrap}.source-location{overflow-wrap:anywhere}#source-targets{margin-block:8px}.yaml-preview-controls{display:none}.body[data-yaml=true] .yaml-preview-controls{display:contents}
    .body[data-structure=true]{grid-template-columns:var(--tree-width,220px) 10px minmax(280px,1fr)}.body[data-structure=true] #properties-pane,.body[data-structure=true] #property-divider{display:none}.body[data-structure=true][data-stacked=true]{grid-template-columns:1fr}
    .tree-row[data-drop=before]{box-shadow:inset 0 3px var(--primary-color,#1976d2)}.tree-row[data-drop=after]{box-shadow:inset 0 -3px var(--primary-color,#1976d2)}.tree-row[data-drop=inside]{outline:2px solid var(--primary-color,#1976d2)}
    </style>
    <header><h1>Image Compositor</h1><span id="dirty"></span><select id="scenes" aria-label="Scene"></select><button id="refresh">Refresh</button><button id="reload">Reload YAML</button><button id="undo">Undo</button><button id="redo">Redo</button><button id="save">Save positions</button><button id="open-source">Edit all YAML</button><button id="open-overrides">Saved overrides</button><button id="open-structure">Edit objects</button><button id="export-scene" title="Download expanded scene with saved editor changes; does not write YAML or include assets">Download scene YAML</button></header>
    <section id="override-panel" class="override-manager" hidden aria-label="Saved overrides"><h2>Saved overrides</h2><p>These values are stored in this helper, not in YAML. Status is relative to loaded root definitions; hidden layers apply when visible. Removing entries does not rewrite source files. It may reveal YAML errors on the next render.</p><div class="tools"><button id="reload-overrides">Reload overrides</button><button id="clear-overrides">Clear all saved overrides</button><button id="close-overrides">Close overrides</button></div><label for="override-search">Filter override IDs</label><input id="override-search" type="search" placeholder="Search saved IDs…"><div id="override-groups"></div><p id="override-status" role="status"></p></section>
    <section id="structure-panel" hidden style="padding:16px"><h2>Edit objects</h2><p>Structural drafts do not change YAML. Select objects in the tree, then preview changes and explicitly Save objects. Duplicates snapshot the current definition. Deleting groups also removes their children.</p><div class="tools"><button id="structure-preview">Preview objects</button><button id="structure-save">Save objects</button><button id="structure-undo">Undo draft action</button><button id="structure-compact" title="Preview a smaller current-source journal; Save objects is still required. Removed history may behave differently after future YAML edits.">Compact journal</button><button id="structure-reset">Reset all structural edits</button><button id="structure-close">Close object editing</button></div><details><summary>Add object</summary><p>Build a concrete draft, then Preview add and Save objects. Nothing saves automatically. Icon names also accept configured local-pack prefixes, such as my:boat.</p><label for="preset-kind">Object type</label><select id="preset-kind"><option value="text">Text</option><option value="icon">Icon (MDI / local pack)</option><option value="source">Image / SVG</option><option value="group">Group</option>${SHAPE_PRESETS.map((k) => `<option value="${k}">${k.replaceAll("_", " ")}</option>`).join("")}</select><label for="preset-id">New object ID</label><input id="preset-id" maxlength="128"><button id="preset-suggest">Suggest unique ID</button><label for="preset-value">Text, MDI name or image path (Jinja allowed)</label><image-compositor-code-field id="preset-value" language="jinja2" label="Text, MDI name or image path (Jinja allowed)"></image-compositor-code-field><button id="browse-assets">Browse local assets</button><section id="asset-picker" hidden aria-label="Local asset picker"><h3>Local assets</h3><p>Metadata only; PNG/JPEG/WebP/SVG. Files populate a static image source. Browsing is read-only. Upload below requires separate confirmation; no automatic scene save.</p><label for="asset-root">Asset root</label><select id="asset-root"><option value="www">HA www (/local/)</option><option value="scene_assets">Scene directory / assets</option></select><label for="asset-folder">Folder below root (blank = root)</label><input id="asset-folder" maxlength="512"><div class="tools"><button id="asset-list">List folder</button><button id="asset-up">Up one folder</button><button id="asset-close">Close picker</button></div><label for="asset-filter">Filter listed names</label><input id="asset-filter" type="search"><div id="asset-items" style="max-height:280px;overflow:auto"></div><p id="asset-status" role="status"></p><details><summary>Upload new image (scene assets only)</summary><p>Choose Scene directory / assets above. Static PNG/JPEG/WebP/SVG, up to 2 MiB and 4 megapixels. Existing filenames are never overwritten. Upload writes a file immediately; discarded scene edits do not remove it. Existing references may use it on refresh.</p><label for="asset-upload-file">File to upload</label><input id="asset-upload-file" type="file" accept=".png,.jpg,.jpeg,.webp,.svg"><label for="asset-upload-name">Upload filename</label><input id="asset-upload-name" maxlength="80"><button id="asset-upload">Upload new asset</button><p id="asset-upload-status" role="status"></p></details><details><summary>Manage scene-local assets</summary><p>Rename without overwriting, or move to private trash (explicit restoration). These change files immediately, not scene drafts. YAML/includes and references are never rewritten. Other scenes/Jinja can reference any file.</p><label for="asset-manage-name">Asset filename (current folder)</label><input id="asset-manage-name" maxlength="80"><button id="asset-inspect">Inspect asset</button><label for="asset-target">New filename (same extension)</label><input id="asset-target" maxlength="80"><div class="tools"><label><input type="checkbox" id="refactor-global"> Include all registered editor-enabled scenes</label><label><input type="checkbox" id="refactor-extended"> Include reviewed variable/default values and Jinja path literals</label><p>Computed paths and saved overrides remain unchanged. Original asset is retained; ambiguous shared includes are refused.</p><button id="asset-refactor-plan">Preview static reference refactor</button><button id="asset-refactor-apply" disabled>Apply reference refactor</button><pre id="asset-refactor-preview"></pre><button id="asset-rename">Rename asset</button><button id="asset-trash">Move asset to trash</button></div><p id="asset-manage-status" role="status"></p><details id="asset-usage-report" hidden><summary>Reference details (read-only)</summary><p id="asset-usage-summary"></p><ul id="asset-usage-layers"></ul><p>YAML scalar mentions below are syntactic locations, not proof of active usage. Other scenes, unsaved drafts and future Jinja values are not covered.</p><ul id="asset-usage-locations"></ul><p id="asset-usage-warnings"></p></details><h4>Restore from this folder’s trash</h4><p>List, inspect, then confirm Restore. Existing files are never overwritten; references and helper settings stay unchanged.</p><button id="asset-trash-list">List trash</button><label for="asset-archive">Archived asset</label><select id="asset-archive"></select><button id="asset-trash-inspect">Inspect archived asset</button><button id="asset-restore">Restore archived asset</button></details></section><label for="preset-color">Primary color (CSS or Jinja)</label><image-compositor-code-field id="preset-color" language="jinja2" label="Primary color (CSS or Jinja)"></image-compositor-code-field><div class="row"><div><label for="preset-width">Local width (shape/group pixels)</label><input id="preset-width" type="number" min="1" max="4096" step="1" value="100"></div><div><label for="preset-height">Local height (shape/group pixels)</label><input id="preset-height" type="number" min="1" max="4096" step="1" value="60"></div></div><p>Circle uses width for both axes. Groups start empty/transparent. Image/SVG paths must already exist; text/icon/path fields and colors preserve Jinja.</p><button id="preset-build">Build object draft</button><label for="structure-parent">Parent group ID (blank = root)</label><input id="structure-parent"><label for="structure-before">Before sibling ID (blank = append)</label><input id="structure-before"><label for="structure-layer">New layer (JSON)</label><image-compositor-code-field id="structure-layer" language="yaml" label="New layer (JSON)"></image-compositor-code-field><button id="structure-add">Preview add</button></details><label for="structure-copy-id">Duplicate ID</label><input id="structure-copy-id" value="object_copy"><div class="tools"><button id="structure-duplicate">Duplicate selected</button><button id="structure-delete">Delete selected</button><button id="structure-up">Move earlier</button><button id="structure-down">Move later</button><button id="structure-root-drop">Drop at scene root</button></div><details><summary>Move to another group / root</summary><p>Keep local coordinate definitions and IDs. Visual position, scaling, visibility and inherited variables may change; root-only numeric overrides may stop/apply.</p><label for="structure-target-parent">Destination group ID (blank = root)</label><input id="structure-target-parent"><label for="structure-target-before">Before destination sibling ID (blank = append)</label><input id="structure-target-before"><button id="structure-reparent">Preview move to destination</button></details><details><summary>Stored/draft journal</summary><pre id="structure-journal" style="max-height:240px;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere"></pre></details><p id="structure-status" role="status"></p></section><div class="body" id="workspace"><nav class="object-pane" aria-label="Scene objects"><h2>Objects <span id="tree-count" aria-live="polite"></span></h2><label class="tree-search-label" for="search">Search objects</label><div class="tree-search"><input id="search" type="search" aria-label="Search layers" placeholder="Search objects…"><button id="clear-tree-search" aria-label="Clear object search" title="Clear search (Escape)" hidden>×</button></div><div class="tree-tools"><button id="expand-tree" aria-label="Expand all" title="Expand all groups">Expand</button><button id="collapse-tree" aria-label="Collapse all" title="Collapse all groups">Collapse</button></div><div class="tree-view-tools"><select id="tree-density" aria-label="Tree row density"><option value="compact">Compact</option><option value="comfortable">Comfortable</option></select><button id="reveal-selected" title="Clear the filter and reveal the selected object">Reveal selected</button></div><div class="tree-scroll" id="tree-scroll"><div id="layers" role="tree" aria-label="Scene object tree"></div></div><div id="tree-height-divider" role="separator" tabindex="0" aria-orientation="horizontal" aria-label="Resize object tree height" aria-valuemin="120" aria-valuemax="900" aria-valuenow="360"></div><button id="reset-panes">Reset pane sizes</button><p class="tree-selection" id="tree-selection"></p></nav><div class="pane-divider" id="tree-divider" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Resize object tree" aria-controls="tree-scroll" aria-valuemin="160" aria-valuemax="560" aria-valuenow="220"></div><main><div class="tools"><button id="draft">Preview draft</button><label id="auto-preview-control"><input type="checkbox" id="auto-preview" checked>Auto preview</label><span class="yaml-preview-controls"><button id="preview-source">Preview YAML</button><label><input type="checkbox" id="auto-preview-source" checked>Auto-preview YAML</label><label title="Match the helper's saved property and position overrides"><input type="checkbox" id="source-preview-overrides" checked>Apply saved overrides</label></span><label><input type="checkbox" id="grid">Grid</label><label id="markers-control"><input type="checkbox" id="markers" checked>Markers</label><label id="nested-pick-control" title="Select nested objects by measured bounds; Alt-click also works"><input type="checkbox" id="nested-pick">Pick nested objects</label><span id="pose-tools"><label for="pose-frame">Animation frame</label><input id="pose-frame" type="range" min="0" max="119" step="1" value="0"><button id="freeze-pose">Freeze frame</button><button id="exit-pose">Exit frame</button><label for="track-property">Graphical target</label><select id="track-property"><option value="">Untracked geometry</option><option value="left">Left track</option><option value="top">Top track</option><option value="width">Width track</option><option value="rotation">Rotation track</option></select><label for="track-endpoint">Endpoint</label><select id="track-endpoint"><option value="from">Start (from)</option><option value="to">End (to)</option></select><span id="pose-status" role="status"></span></span><label for="zoom">Zoom</label><select id="zoom"><option value="1">Fit</option><option value="1.5">150%</option><option value="2">200%</option><option value="3">300%</option></select></div><div class="viewport"><div id="stage"><img id="preview" alt="Rendered scene preview"><div class="grid"></div></div></div><p id="preview-status" role="status">Saved output · edits are not saved automatically.</p><p id="preview-help">Drag a numbered anchor. Draft previews show unsaved pixels after a short pause; animations are sampled at their first frame. Save applies positions to the helper.</p></main>
    <div class="pane-divider" id="property-divider" role="separator" tabindex="0" aria-orientation="vertical" aria-label="Resize properties sidebar" aria-controls="properties-pane" aria-valuemin="240" aria-valuemax="560" aria-valuenow="340"></div><aside id="properties-pane" aria-label="Selected object properties"><h2>Properties</h2><p id="layer-note"></p><button id="find-source">Find in YAML</button><details id="property-inspector" class="inspector"><summary>Layer properties &amp; Jinja</summary><p id="property-context"></p><label for="property-left">Left expression (pixels, % or Jinja)</label><image-compositor-code-field id="property-left" language="jinja2" label="Left expression (pixels, % or Jinja)"></image-compositor-code-field><label for="property-top">Top expression (pixels, % or Jinja)</label><image-compositor-code-field id="property-top" language="jinja2" label="Top expression (pixels, % or Jinja)"></image-compositor-code-field><label for="property-variables">Layer variables (JSON object; strings may contain Jinja)</label><image-compositor-code-field id="property-variables" language="yaml" label="Layer variables (JSON object; strings may contain Jinja)"></image-compositor-code-field><div id="full-properties"><details><summary>Appearance</summary><div id="appearance-fields"></div><label for="property-anchor">Anchor</label><select id="property-anchor"><option value="center">Center</option><option value="top_left">Top left</option></select><label for="property-blend">Blend mode</label><select id="property-blend"><option value="normal">Normal</option><option value="lighten">Lighten</option><option value="screen">Screen</option><option value="multiply">Multiply</option><option value="add">Add</option></select></details><details><summary>Content, styles &amp; SVG</summary><p>JSON fields for this object. Edit text/icon/source, shapes, styles, image sequences, SVG targets, or group width/height. Group children and IDs remain in YAML.</p><label for="property-content">Content and style fields (JSON)</label><image-compositor-code-field id="property-content" language="yaml" label="Content and style fields (JSON)"></image-compositor-code-field></details><details><summary>Conditions &amp; animation</summary><label for="property-conditions">Conditions (JSON list)</label><image-compositor-code-field id="property-conditions" language="yaml" label="Conditions (JSON list)"></image-compositor-code-field><p>Use either from/to or keyframes: [{at: 0, value: ...}, ..., {at: 1, value: ...}] per track. Keyframe positions are static fractions; values can use Jinja. Per-point easing controls the following segment (linear, ease_in_out, step). Use the visual timeline below for layer/group or configured SVG target tracks. Multi-point tracks do not use Start/End canvas handles.</p><details id="keyframe-panel"><summary>Visual keyframe timeline</summary><p>Times are fractions of the animation cycle. Closing this panel re-enables raw JSON editing. Preview/Save remain explicit.</p><label for="keyframe-target">Timeline target</label><select id="keyframe-target" aria-label="Timeline target"><option value="">Whole layer</option></select><details><summary>Manage SVG target definitions</summary><p>Available for source layers only. Use an existing ID from your source SVG. This adds controls, not artwork. Preview checks that the ID exists. Removing a definition also removes its tracks, but never removes SVG artwork.</p><button id="svg-discover">Discover SVG IDs</button><button id="svg-floorplan">Pick SVG parts on floorplan</button><button id="svg-floorplan-exit" disabled>Exit SVG floorplan picking</button><p>Read-only source-artwork preview, not the transformed floorplan or unsaved styles. Click a visible part to select/add its binding to the draft.</p><label for="svg-discovered-ids">Discovered SVG IDs</label><select id="svg-discovered-ids" disabled></select><button id="svg-use-id" disabled>Use selected SVG ID</button><canvas id="svg-source-preview" hidden style="display:block;max-width:100%;height:auto;cursor:crosshair" aria-label="SVG source part selection" tabindex="0"></canvas><p id="svg-discovery-status" role="status"></p><label for="svg-target-id">New SVG target ID</label><input id="svg-target-id" type="text" maxlength="128" autocomplete="off" spellcheck="false"><button id="svg-target-add">Add SVG target to draft</button><button id="svg-target-remove">Remove selected SVG target</button><p id="svg-target-status" role="status"></p></details><details id="svg-style-panel" hidden><summary>SVG origin &amp; static styling</summary><p>Values and Jinja are drafts. Empty optional fields remove that override; original SVG paint/opacity or transform defaults apply. Origin must contain two valid numbers/expressions. Tracks take precedence over static values. No SVG file is changed.</p><div id="svg-style-fields"></div><details id="path-canvas-panel"><summary>Graphical path points (local coordinates)</summary><image-compositor-path-canvas id="path-canvas"></image-compositor-path-canvas></details><button id="svg-copy-source-path">Copy discovered source path to draft</button><button id="svg-style-reset-origin">Reset SVG origin to [0,0]</button><p id="svg-style-note" role="status"></p></details><image-compositor-keyframe-editor id="keyframes"></image-compositor-keyframe-editor></details><label for="property-animation">Animation tracks (JSON object)</label><image-compositor-code-field id="property-animation" language="yaml" label="Animation tracks (JSON object)"></image-compositor-code-field></details><details><summary>Full override patch</summary><p>Advanced JSON: fields merges layer properties; unset is a list of key paths removed before merging. Existing left/top/variables keys remain supported. IDs, group children and scene-wide settings are not editable here.</p><label for="property-patch">Layer override patch (JSON)</label><image-compositor-code-field id="property-patch" language="yaml" label="Layer override patch (JSON)"></image-compositor-code-field></details></div><details><summary>Definition before property overrides</summary><pre id="property-original"></pre></details><button id="preview-properties">Validate &amp; preview properties</button><button id="save-properties">Save properties</button><button id="reset-properties">Restore properties from YAML</button><p id="property-status" role="status"></p></details><details id="numeric-controls" open><summary>Numeric positioning (static roots)</summary><div class="row"><div><label for="left">Left (%)</label><input id="left" type="number" min="0" max="100" step="0.1"></div><div><label for="top">Top (%)</label><input id="top" type="number" min="0" max="100" step="0.1"></div></div><div class="align"><button id="center-x">Center X</button><button id="center-y">Center Y</button></div><label for="step">Nudge step (%)</label><input id="step" type="number" min="0.01" max="100" step="0.1" value="1"><div class="nudge"><button id="nudge-left" aria-label="Nudge left">←</button><button id="nudge-up" aria-label="Nudge up">↑</button><button id="nudge-down" aria-label="Nudge down">↓</button><button id="nudge-right" aria-label="Nudge right">→</button></div><label for="snap">Drag snap (%)</label><input id="snap" type="number" min="0" max="10" step="0.1" value="0.5"><button id="reset">Reset selected to YAML</button><button id="reset-all">Reset all to YAML</button><p>Saved overrides stay separate from YAML, includes and templates. Only static-position root layers are editable. Hidden, templated-position and moving layers are read-only. A group moves as one root. Use the expression inspector below for Jinja positions.</p></details></aside><section id="source-panel" class="source" hidden><h2>Scene YAML and includes</h2><p>Edit every scene property here: nested layers/groups, text, shapes, SVG styling, size, rotation, opacity, conditions, templates, reusable components and animation. Only Save YAML writes files. Position overrides can still mask YAML positions: reset/save them separately when needed. Included files may be shared by other scenes.</p><label for="source-files">YAML file</label><select id="source-files"></select><div id="source-targets" hidden><label for="source-location">Object source locations</label><select id="source-location"></select><button id="reveal-source">Go to line</button><p id="source-location-note" class="source-location"></p></div><label for="source-text">YAML source</label><image-compositor-code-field id="source-text" language="yaml" label="YAML source"></image-compositor-code-field><div class="tools"><button id="validate-source">Validate YAML</button><button id="save-source">Save YAML</button><button id="close-source">Close YAML</button></div><p id="source-status" role="status"></p></section></div><div id="status" role="status" aria-live="polite"></div>`;
    this.propertyControlIds = [
      "property-left",
      "property-top",
      "property-variables",
      "property-content",
      "property-conditions",
      "property-animation",
      "property-patch",
    ];
    for (const [key, label] of [
      ["width", "Width (pixels, %, auto or Jinja)"],
      ["opacity", "Opacity (0–1 or Jinja)"],
      ["rotation", "Rotation (degrees or Jinja)"],
      ["hue", "Hue (degrees or Jinja)"],
      ["saturation", "Saturation (multiplier or Jinja)"],
    ]) {
      const wrapper = document.createElement("div"),
        field = document.createElement("image-compositor-code-field"),
        caption = document.createElement("label");
      field.id = "property-" + key;
      field.setAttribute("language", "jinja2");
      field.setAttribute("label", label);
      caption.htmlFor = field.id;
      caption.textContent = label;
      caption.onclick = () => field.focus();
      wrapper.append(caption, field);
      this.el("appearance-fields").append(wrapper);
      this.propertyControlIds.push(field.id);
    }
    for (const id of this.propertyControlIds)
      this.el(id).oninput = () => this.propertyEdited(id);
    for (const id of ["property-anchor", "property-blend"])
      this.el(id).onchange = () => this.propertyEdited(id);
    for (const [key, label] of SVG_STYLE_FIELDS) {
      const wrapper = document.createElement("div"),
        caption = document.createElement("label"),
        field = document.createElement("image-compositor-code-field");
      field.id = "svg-style-" + key;
      field.setAttribute("language", "jinja2");
      field.setAttribute("label", label);
      caption.htmlFor = field.id;
      caption.textContent = label;
      caption.onclick = () => field.focus();
      field.oninput = () => this.svgStyleEdited(key);
      wrapper.append(caption, field);
      if (!key.startsWith("origin_")) {
        const reset = document.createElement("button");
        reset.id = "svg-style-reset-" + key;
        reset.textContent = "Remove SVG " + key + " override";
        reset.onclick = () => this.svgStyleEdited(key, true);
        wrapper.append(reset);
      }
      this.el("svg-style-fields").append(wrapper);
    }
    this.el("svg-copy-source-path").onclick = () => {
      const report = this.svgInspection,
        id = this.el("keyframe-target").value;
      const path = report?.ids.find(
        (row) => row.id === id && row.selectable,
      )?.path_data;
      const fields = patchFields(
        this.propertyBaseFields,
        this.readPropertyPatch(),
      );
      if (
        this.el("svg-style-path_data").disabled ||
        !path ||
        fields.source !== report.sourceField
      )
        return;
      this.el("svg-style-path_data").value = path;
      this.svgStyleEdited("path_data");
    };
    this.el("svg-style-reset-origin").onclick = () =>
      this.svgStyleEdited("origin", true);
    this.el("path-canvas").addEventListener("path-dirty", (event) => {
      if (event.detail.dirty && !this.pathCanvasDirty)
        this.pathCanvasWasPropertyDirty = !!this.propertyDirty;
      this.pathCanvasDirty = event.detail.dirty;
      this.propertyDirty = this.pathCanvasDirty
        ? true
        : !!this.pathCanvasWasPropertyDirty;
      if (this.pathCanvasDirty) this.invalidatePreview();
      this.form();
    });
    this.el("path-canvas").addEventListener("path-change", (event) => {
      const detail = event.detail;
      if (
        detail.contextKey !== this.el("path-canvas").contextKey ||
        detail.base !== this.el("svg-style-path_data").value ||
        this.el("svg-style-path_data").disabled
      ) {
        this.el("property-status").textContent =
          "Path context changed; local edits retained. Reload before applying points.";
        event.preventDefault();
        return;
      }
      this.el("svg-style-path_data").value = detail.value;
      this.svgStyleEdited("path_data");
    });
    this.el("path-canvas-panel").ontoggle = () => {
      if (this.pathCanvasDirty) this.el("path-canvas-panel").open = true;
    };
    const keyframes = this.el("keyframes");
    keyframes.addEventListener("keyframes-change", (event) => {
      const target = this.el("keyframe-target").value;
      if (target) {
        const content = JSON.parse(this.el("property-content").value);
        if (!Object.hasOwn(content.svg_elements || {}, target)) return;
        put(content.svg_elements[target], "animate", event.detail.tracks);
        this.el("property-content").value = JSON.stringify(content, null, 2);
        this.propertyEdited("property-content");
      } else {
        this.el("property-animation").value = JSON.stringify(
          event.detail.tracks,
          null,
          2,
        );
        this.propertyEdited("property-animation");
      }
    });
    this.el("keyframe-target").onchange = () => {
      if (
        this.keyframeInvalid ||
        this.keyframeGesture ||
        this.pathCanvasDirty ||
        this.pending
      )
        return;
      keyframes.contextKey = Symbol("timeline-target");
      this.syncTimeline();
      this.form();
    };
    this.el("svg-discover").onclick = () => this.discoverSvg();
    this.el("svg-floorplan").onclick = () => this.discoverSvg(true);
    this.el("svg-floorplan-exit").onclick = () => this.exitSvgFloorplan();

    this.el("svg-use-id").onclick = () => this.useSvgId();
    this.el("svg-source-preview").onclick = (event) => {
      const report = this.svgInspection;
      if (
        !report?.pixels ||
        this.pending ||
        this.keyframeGesture ||
        this.keyframeInvalid
      )
        return;
      const canvas = this.el("svg-source-preview"),
        box = canvas.getBoundingClientRect();
      const x = Math.floor(
          ((event.clientX - box.left) * report.width) / box.width,
        ),
        y = Math.floor(
          ((event.clientY - box.top) * report.height) / box.height,
        );
      if (x < 0 || y < 0 || x >= report.width || y >= report.height) return;
      const offset = (y * report.width + x) * 4,
        color = Array.from(report.pixels.slice(offset, offset + 3));
      const row = report.ids.find(
        (row) =>
          row.selectable &&
          row.color.every((value, i) => Math.abs(value - color[i]) <= 1),
      );
      // Reject resampled edges, which can accidentally equal another ID color.
      const interior =
        row &&
        [-1, 0, 1].every((dy) =>
          [-1, 0, 1].every((dx) => {
            const px = x + dx,
              py = y + dy;
            if (px < 0 || py < 0 || px >= report.width || py >= report.height)
              return false;
            const i = (py * report.width + px) * 4;
            return (
              report.pixels[i + 3] === 255 &&
              row.color.every((v, c) => Math.abs(v - report.pixels[i + c]) <= 1)
            );
          }),
        );
      if (interior) {
        this.el("svg-discovered-ids").value = row.id;
        this.useSvgId();
      }
    };
    this.el("svg-target-add").onclick = () => this.manageSvgTarget(false);
    this.el("svg-target-remove").onclick = () => this.manageSvgTarget(true);
    keyframes.addEventListener("keyframes-invalid", (event) => {
      this.keyframeInvalid = event.detail.invalid;
      if (this.keyframeInvalid) {
        this.propertyDirty = true;
        this.invalidatePreview();
      }
      this.form();
    });
    keyframes.addEventListener("keyframes-gesture", (event) => {
      this.keyframeGesture = event.detail.active;
      this.form();
    });
    this.el("keyframe-panel").ontoggle = () => {
      const panel = this.el("keyframe-panel");
      if (
        !panel.open &&
        (this.keyframeInvalid || this.keyframeGesture || this.pathCanvasDirty)
      ) {
        panel.open = true;
        this.el("property-status").textContent =
          "Finish the time drag or fix/discard invalid timeline inputs before closing.";
      } else if (
        panel.open &&
        !this.keyframeInvalid &&
        !this.keyframeGesture &&
        Object.keys(this.propertyErrors || {}).length
      ) {
        panel.open = false;
        this.el("property-status").textContent =
          "Fix invalid property JSON before opening the visual timeline.";
      }
      this.form();
    };
    this.el("preview-properties").onclick = () => this.propertyAction(false);
    this.el("save-properties").onclick = () => this.propertyAction(true);
    this.el("reset-properties").onclick = () => this.propertyAction(true, true);
    for (const id of [
      "source-text",
      "property-left",
      "property-top",
      "property-variables",
      "property-content",
      "property-conditions",
      "property-animation",
      "property-patch",
    ]) {
      this.shadowRoot.querySelector(`label[for="${id}"]`).onclick = () =>
        this.el(id).focus();
    }
    this.shadowRoot.addEventListener("editor-save", (e) => {
      e.stopPropagation();
      if (this.structureMode) this.structureRequest(null, true);
      else if (this.sourceData) this.sourceAction(true);
      else if (this.propertyDirty) this.propertyAction(true);
    });
    this.el("open-structure").onclick = () => this.openStructure();
    this.el("structure-layer").oninput = () => {
      this.structureInputDirty =
        this.structureWizardDirty ||
        this.el("structure-layer").value !== this.structureLayerBaseline;
      this.form();
    };
    this.presetIds = [
      "preset-kind",
      "preset-id",
      "preset-value",
      "preset-color",
      "preset-width",
      "preset-height",
    ];
    for (const id of this.presetIds)
      this.el(id).oninput = () => {
        this.structureWizardDirty = this.structureInputDirty = true;
        this.form();
      };
    this.el("preset-kind").onchange = () => this.el("preset-kind").oninput();
    this.el("preset-suggest").onclick = () => {
      this.el("preset-id").value = this.suggestObjectId();
      this.structureWizardDirty = this.structureInputDirty = true;
      this.form();
    };
    this.el("preset-build").onclick = () => this.buildObjectPreset();
    this.el("browse-assets").onclick = () => this.openAssets();
    this.el("asset-close").onclick = () => this.closeAssets();
    this.el("asset-list").onclick = () => this.loadAssets();
    this.el("asset-root").onchange = () => {
      this.showAssetUsage(null);
      this.assetInspection = null;
      this.el("asset-archive").replaceChildren();
      this.el("asset-folder").value = "";
      this.assetItems = [];
      this.drawAssets();
      this.form();
    };
    this.el("asset-up").onclick = () => {
      this.el("asset-folder").value = this.el("asset-folder")
        .value.split("/")
        .filter(Boolean)
        .slice(0, -1)
        .join("/");
      this.loadAssets();
    };
    this.el("asset-filter").oninput = () => this.drawAssets();
    this.el("asset-upload-file").onchange = () => {
      this.el("asset-upload-name").value =
        this.el("asset-upload-file").files?.[0]?.name || "";
      this.form();
    };
    this.el("asset-upload").onclick = () => this.uploadAsset();
    this.el("asset-inspect").onclick = () => this.manageAsset("inspect_asset");
    for (const id of ["refactor-global", "refactor-extended"])
      this.el(id).onchange = () => {
        this.assetRefactorPlan = null;
        this.el("asset-refactor-preview").textContent = "";
        this.form();
      };
    this.el("asset-refactor-plan").onclick = () => this.refactorAsset(false);
    this.el("asset-refactor-apply").onclick = () => this.refactorAsset(true);
    this.el("asset-target").oninput = () => {
      this.assetRefactorPlan = null;
      this.el("asset-refactor-preview").textContent = "";
      this.form();
    };
    this.el("asset-rename").onclick = () => this.manageAsset("rename_asset");
    this.el("asset-trash").onclick = () => this.manageAsset("trash_asset");
    this.el("asset-trash-list").onclick = () => this.listTrash();
    this.el("asset-trash-inspect").onclick = () =>
      this.manageAsset("inspect_trash_asset");
    this.el("asset-restore").onclick = () => this.manageAsset("restore_asset");
    this.el("asset-archive").onchange = () => {
      this.showAssetUsage(null);
      this.assetInspection = null;
      this.form();
    };
    this.el("asset-folder").oninput = () => {
      this.assetInspection = null;
      this.showAssetUsage(null);
      this.el("asset-archive").replaceChildren();
    };
    this.el("asset-manage-name").oninput = () => {
      this.showAssetUsage(null);
      this.assetInspection = null;
      this.form();
    };
    this.el("structure-close").onclick = () => this.closeStructure();
    this.el("structure-reset").onclick = () => this.resetStructure();
    this.el("structure-preview").onclick = () => this.structureRequest();
    this.el("structure-save").onclick = () => this.structureRequest(null, true);
    this.el("structure-add").onclick = () => {
      try {
        this.structureRequest({
          action: "add",
          layer: JSON.parse(this.el("structure-layer").value),
          parent: this.el("structure-parent").value.trim() || null,
          before: this.el("structure-before").value.trim() || null,
        });
      } catch (e) {
        this.el("structure-status").textContent = String(e.message || e);
      }
    };
    this.el("structure-duplicate").onclick = () =>
      this.structureRequest({
        action: "duplicate",
        id: this.selected,
        new_id: this.el("structure-copy-id").value.trim(),
      });
    this.el("structure-delete").onclick = () => {
      if (
        this.selected &&
        confirm(
          `Delete ${this.selected} and descendants from the draft? Save objects is required to persist; YAML stays unchanged.`,
        )
      )
        this.structureRequest({ action: "delete", id: this.selected });
    };
    this.el("structure-up").onclick = () => this.structureMove(-1);
    this.el("structure-down").onclick = () => this.structureMove(1);
    this.el("structure-reparent").onclick = () =>
      this.reparentObject(
        this.selected,
        this.el("structure-target-parent").value.trim() || null,
        this.el("structure-target-before").value.trim() || null,
      );
    const rootDrop = this.el("structure-root-drop");
    rootDrop.ondragover = (e) => {
      if (this.structureMode && this.treeDragId && !this.pending) {
        e.preventDefault();
        e.dataTransfer.dropEffect = "move";
      }
    };
    rootDrop.ondrop = (e) => {
      e.preventDefault();
      const id = this.treeDragId;
      this.clearTreeDrop();
      if (id) this.reparentObject(id, null, null);
    };
    rootDrop.onclick = () => {
      if (this.selected) this.reparentObject(this.selected, null, null);
    };
    this.el("structure-undo").onclick = () => {
      const previous = this.structureUndo?.at(-1);
      if (previous)
        this.structureRequest(null, false, JSON.parse(previous), false, true);
    };
    this.el("structure-compact").onclick = () =>
      this.structureRequest(null, false, null, true);
    this.el("export-scene").onclick = () => this.exportScene();
    this.el("open-source").onclick = () => this.openSources();
    this.el("find-source").onclick = () => this.findSource();
    this.el("reveal-source").onclick = () => this.revealSource();
    this.el("source-location").onchange = () => this.revealSource();
    this.el("open-overrides").onclick = () => this.openOverrides();
    this.el("reload-overrides").onclick = () => this.openOverrides();
    this.el("close-overrides").onclick = () => this.closeOverrides();
    this.el("clear-overrides").onclick = () => this.removeOverrides(null);
    this.el("override-search").oninput = () => this.drawOverrides();
    this.el("source-files").onchange = () => this.selectSource();
    this.el("source-text").oninput = () => {
      if (!this.sourceData) return;
      this.sourceDirty =
        this.el("source-text").value !== this.sourceData.files[this.sourceFile];
      this.cancelSourcePreview();
      this.el("source-status").textContent = this.sourceDirty
        ? "Unsaved YAML · validate before saving."
        : "Source unchanged.";
      this.form();
      this.scheduleSourcePreview();
    };
    this.el("preview-source").onclick = () => this.requestSourcePreview();
    this.el("auto-preview-source").onchange = () => {
      clearTimeout(this.sourcePreviewTimer);
      if (this.el("auto-preview-source").checked) this.scheduleSourcePreview();
    };
    this.el("source-preview-overrides").onchange = () => {
      this.cancelSourcePreview();
      this.scheduleSourcePreview();
    };
    this.el("validate-source").onclick = () => this.sourceAction(false);
    this.el("save-source").onclick = () => this.sourceAction(true);
    this.el("close-source").onclick = () => {
      if (this.sourceDirty && !confirm("Discard unsaved YAML edits?")) return;
      this.sourceDirty = false;
      this.sourceData = null;
      this.cancelSourcePreview(true);
      this.setYamlMode(false);
      this.form();
    };
    this.el("undo").onclick = () => this.travel(false);
    this.el("redo").onclick = () => this.travel(true);
    for (const id of ["track-property", "track-endpoint"])
      this.el(id).onchange = () => {
        this.form();
      };
    this.el("freeze-pose").onclick = () => this.freezePose();
    this.el("exit-pose").onclick = () => this.exitPose();
    this.el("pose-frame").oninput = () => {
      this.el("pose-status").textContent =
        `Requested frame ${Number(this.el("pose-frame").value) + 1}; Freeze frame to display.`;
    };
    this.el("draft").onclick = () => this.requestPreview();
    this.el("auto-preview").onchange = () => {
      if (this.el("auto-preview").checked) this.schedulePreview();
      else clearTimeout(this.previewTimer);
    };
    this.el("grid").onchange = () => {
      this.el("stage").dataset.grid = this.el("grid").checked;
    };
    this.el("markers").onchange = () => this.form();
    this.el("zoom").onchange = () => {
      this.zoom = Number(this.el("zoom").value);
      this.fit();
    };
    this.el("search").oninput = () => this.layerOptions(true);
    this.el("search").onkeydown = (e) => {
      if (e.key === "Escape") {
        e.preventDefault();
        this.clearTreeSearch();
      }
    };
    this.el("clear-tree-search").onclick = () => this.clearTreeSearch();
    this.el("reveal-selected").onclick = () => this.revealSelected();
    for (const axis of ["x", "y"])
      this.el("center-" + axis).onclick = () => {
        const layer = this.model?.layers.find((l) => l.id === this.selected);
        if (!layer?.editable) return;
        const p = this.point(layer);
        this.move(
          layer.id,
          axis === "x" ? 50 : p.left,
          axis === "y" ? 50 : p.top,
        );
      };
    for (const [direction, dx, dy] of [
      ["left", -1, 0],
      ["right", 1, 0],
      ["up", 0, -1],
      ["down", 0, 1],
    ])
      this.el("nudge-" + direction).onclick = () => {
        const layer = this.model?.layers.find((l) => l.id === this.selected),
          step = Number(this.el("step").value);
        if (
          !layer?.editable ||
          !Number.isFinite(step) ||
          step < 0.01 ||
          step > 100
        )
          return;
        const p = this.point(layer);
        this.move(layer.id, p.left + dx * step, p.top + dy * step);
      };
    this.shadowRoot.addEventListener("keydown", (e) => {
      if (this.managerOpen) return;
      if (!(e.ctrlKey || e.metaKey)) return;
      if (e.key.toLowerCase() === "s") {
        e.preventDefault();
        if (this.structureMode) this.structureRequest(null, true);
        else if (this.propertyDirty) this.propertyAction(true);
        else if (this.sourceDirty) this.sourceAction(true);
        else this.save();
      } else if (
        ![
          "INPUT",
          "SELECT",
          "TEXTAREA",
          "IMAGE-COMPOSITOR-CODE-FIELD",
          "IMAGE-COMPOSITOR-KEYFRAME-EDITOR",
          "IMAGE-COMPOSITOR-PATH-CANVAS",
          "HA-CODE-EDITOR",
        ].includes(e.target.tagName) &&
        ["z", "y"].includes(e.key.toLowerCase())
      ) {
        e.preventDefault();
        this.travel(e.shiftKey || e.key.toLowerCase() === "y");
      }
    });
    this.el("refresh").onclick = () => this.refresh();
    this.el("reload").onclick = () => this.reload();
    this.el("save").onclick = () => this.save();
    this.el("scenes").onchange = () => this.switchScene();

    for (const axis of ["left", "top"])
      this.el(axis).onchange = () => this.numeric(axis);
    this.el("reset").onclick = () => this.reset(false);
    this.el("reset-all").onclick = () => this.reset(true);
    const stage = this.el("stage");
    stage.onpointerdown = (e) => {
      if (this.svgFloorplan) {
        this.beginSvgPickTap(e);
        return;
      }
      if (!this.beginTransform(e)) this.beginDrag(e);
    };
    stage.onpointermove = (e) => {
      if (this.svgFloorplan) {
        this.moveSvgPickTap(e);
        return;
      }
      if (this.transformGesture) this.transformMove(e);
      else this.dragMove(e);
    };
    stage.onpointerup = (e) => {
      if (this.svgFloorplan || this.svgPickTap) {
        this.endSvgPickTap(e);
        return;
      }
      if (this.transformGesture) this.endTransform(e);
      else this.endDrag(e);
    };
    stage.onpointercancel = () => {
      if (this.svgPickTap) this.suppressCanvasClickUntil = Date.now() + 350;
      this.svgPickTap = null;
      this.cancelTransform();
      this.cancelDrag();
    };
    stage.onlostpointercapture = () => {
      this.svgPickTap = null;
      this.cancelTransform();
      this.cancelDrag();
    };
    stage.addEventListener("click", (e) => this.canvasSelect(e));
    stage.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && this.transformGesture) {
        e.preventDefault();
        this.cancelTransform();
      }
    });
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
    this.setupPaneResizing();
    this.setupTreeView();
    this.el("expand-tree").onclick = () => {
      this.collapsedNodes.clear();
      this.layerOptions();
    };
    this.el("collapse-tree").onclick = () => {
      this.collapsedNodes = new Set(
        this.allTreeNodes()
          .filter((n) => n.children?.length)
          .map((n) => n.id),
      );
      this.layerOptions();
    };
    this.el("reset-panes").onclick = () => {
      this.paneWidths = { tree: 220, properties: 340 };
      this.treeHeight = 360;
      this.applyPaneSizes();
      this.storePaneSizes();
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
        this.layouts = {};
        this.savedLayouts = {};
        this.history = [];
        this.future = [];
        this.dirty = false;
        this.invalidatePreview();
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
    if (this.unsaved() && !confirm("Discard unsaved editor drafts?")) {
      this.el("scenes").value = this.entryId;
      return;
    }
    this.entryId = id;
    await this.load();
  }
  async refresh() {
    if (this.pending) return;
    if (this.unsaved() && !confirm("Discard unsaved editor drafts?")) return;
    this.ready = this.start();
    await this.ready;
  }
  async load(keepYamlMode = false) {
    if (this.built) this.exitSvgFloorplan(false);
    this.poseMode = false;
    this.poseImage = null;
    if (this.built) {
      this.el("track-property").value = "";
      this.el("track-endpoint").value = "to";
    }
    this.closeStructure(true);
    this.closeOverrides(true);
    this.cancelTransform();
    this.canvasDraftGeometry = null;
    this.propertyGeometryGuard = null;
    this.cancelSourcePreview(true);
    this.keyframeGesture = false;
    this.keyframeInvalid = false;
    this.el("keyframes").contextKey = Symbol("reload");
    this.propertyDirty = false;
    this.propertyLayer = null;
    this.sourceDirty = false;
    this.sourceData = null;
    if (!keepYamlMode) this.setYamlMode(false);
    this.invalidatePreview();
    const request = ++this.requestId;
    this.pending = true;
    this.form();
    try {
      const model = await this.ws("get", { entry_id: this.entryId });
      if (request !== this.requestId) return;
      this.model = model;
      this.layouts = structuredClone(model.overrides);
      this.savedLayouts = structuredClone(model.overrides);
      this.history = [];
      this.future = [];
      this.el("search").value = "";
      this.dirty = false;
      this.selected = this.allTreeNodes().some((x) => x.id === this.selected)
        ? this.selected
        : model.layers[0]?.id;
      this.draw();
      this.el("preview-status").textContent =
        "Saved output · edits are not saved automatically.";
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
    if (Object.hasOwn(this.propertyPositions || {}, layer.id))
      return this.propertyPositions[layer.id];
    return (
      (Object.hasOwn(this.layouts, layer.id)
        ? this.layouts[layer.id]
        : null) || {
        left:
          layer.editable && layer.base_left != null
            ? layer.base_left
            : layer.left,
        top:
          layer.editable && layer.base_top != null ? layer.base_top : layer.top,
      }
    );
  }
  draw() {
    const stage = this.el("stage");
    this.fit();
    stage.querySelectorAll(".marker").forEach((x) => x.remove());
    this.markers = new Map();
    this.layerOptions();
    this.model.layers.forEach((layer, index) => {
      if (!layer.visible || !layer.editable) return;
      const b = document.createElement("button");
      b.className = "marker";
      b.layerId = layer.id;
      b.textContent = String(index + 1);
      b.title = layer.id;
      b.setAttribute("aria-label", `Position ${layer.id}`);
      b.disabled = !layer.editable;
      b.onclick = () => this.selectLayer(layer.id);
      stage.append(b);
      this.markers.set(layer.id, b);
    });
    this.preview();
    this.form();
  }
  preview() {
    if (!this.built) return;
    if (this.draftImage) {
      this.el("preview").src = this.draftImage;
      return;
    }
    if (!this.model) {
      this.el("preview").removeAttribute("src");
      return;
    }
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
    const poseCount = this.model?.timeline?.count || 1;
    const timingDrag = !!this.keyframeGesture;
    this.el("pose-tools").hidden =
      poseCount <= 1 || this.yamlMode || this.managerOpen || this.structureMode;
    this.el("pose-frame").max = String(poseCount - 1);
    this.el("pose-frame").disabled =
      this.pending ||
      timingDrag ||
      this.propertyDirty ||
      this.dirty ||
      !!this.transformGesture;
    this.el("freeze-pose").disabled =
      this.pending ||
      timingDrag ||
      !this.model?.ready ||
      this.model.stale ||
      this.propertyDirty ||
      this.dirty;
    this.el("exit-pose").disabled =
      this.pending || timingDrag || !this.poseMode;
    for (const id of ["track-property", "track-endpoint"])
      this.el(id).disabled =
        !this.poseMode ||
        this.pending ||
        timingDrag ||
        this.propertyDirty ||
        !!this.transformGesture;
    const layer = this.selectedObject();
    this.propertyForm(layer);
    const p = layer && !layer.nested ? this.point(layer) : {};
    this.syncTreeSelection();
    for (const axis of ["left", "top"]) {
      this.el(axis).disabled =
        this.pending || timingDrag || this.propertyDirty || !layer?.editable;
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
        b.disabled =
          this.pending ||
          timingDrag ||
          this.propertyDirty ||
          this.structureMode ||
          !l.editable;
        b.hidden = !this.el("markers").checked;
      }
    }
    this.el("dirty").textContent = this.unsaved() ? "Unsaved edits" : "";
    this.el("save").disabled =
      this.pending ||
      timingDrag ||
      !!this.drag ||
      !this.dirty ||
      this.propertyDirty ||
      !this.model?.ready ||
      this.model?.stale;
    this.el("reset").disabled =
      this.pending ||
      timingDrag ||
      this.propertyDirty ||
      !!this.drag ||
      !layer?.editable;
    this.el("reset-all").disabled =
      this.pending ||
      timingDrag ||
      this.propertyDirty ||
      !!this.drag ||
      !this.model?.ready ||
      this.model?.stale;
    for (const id of [
      "center-x",
      "center-y",
      "nudge-left",
      "nudge-up",
      "nudge-down",
      "nudge-right",
    ])
      this.el(id).disabled =
        this.pending || timingDrag || this.propertyDirty || !layer?.editable;
    this.el("undo").disabled =
      this.pending ||
      timingDrag ||
      this.propertyDirty ||
      !!this.drag ||
      !this.history.length;
    this.el("redo").disabled =
      this.pending ||
      timingDrag ||
      this.propertyDirty ||
      !!this.drag ||
      !this.future.length;
    this.el("draft").disabled =
      this.pending ||
      timingDrag ||
      (this.propertyDirty && !this.graphicalDraft()) ||
      !!this.transformGesture ||
      this.previewBusy ||
      !this.model?.ready ||
      this.model?.stale;
    this.el("refresh").disabled = this.pending;
    this.el("reload").disabled = this.pending || timingDrag || !this.entryId;
    this.el("export-scene").disabled =
      this.pending ||
      timingDrag ||
      !!this.drag ||
      !!this.transformGesture ||
      this.previewBusy ||
      this.sourcePreviewBusy ||
      !this.model?.revision ||
      this.model?.stale;
    this.el("scenes").disabled = this.pending;
    this.el("nested-pick").disabled =
      this.pending || timingDrag || !!this.sourceData || this.structureMode;
    this.el("open-source").disabled =
      this.pending || timingDrag || !this.entryId || this.managerOpen;
    this.el("open-overrides").disabled =
      this.pending || timingDrag || !this.entryId || !!this.sourceData;
    this.el("find-source").disabled =
      this.pending || timingDrag || !layer || !!this.sourceData;
    this.el("reload-overrides").disabled = this.pending;
    this.el("close-overrides").disabled = this.pending;
    this.el("clear-overrides").disabled =
      this.pending ||
      timingDrag ||
      !this.managerData?.groups.some((g) => g.present);
    for (const b of this.el("override-groups").querySelectorAll("button"))
      b.disabled =
        this.pending || timingDrag || b.dataset.removable === "false";
    this.el("reveal-source").disabled =
      this.pending || timingDrag || !this.sourceTargets?.length;
    this.el("source-location").disabled = this.pending;
    for (const id of ["source-files", "source-text"])
      this.el(id).disabled = this.pending || timingDrag || !this.sourceData;
    this.el("close-source").disabled = this.pending;
    this.el("preview-source").disabled =
      this.pending || timingDrag || this.sourcePreviewBusy || !this.sourceData;
    this.el("auto-preview-source").disabled =
      this.pending || timingDrag || !this.sourceData;
    this.el("source-preview-overrides").disabled =
      this.pending || timingDrag || !this.sourceData;
    this.el("validate-source").disabled =
      this.pending || timingDrag || !this.sourceData;
    this.el("save-source").disabled =
      this.pending || timingDrag || !this.sourceDirty;
    if (this.sourceData || this.managerOpen) {
      for (const id of [
        "left",
        "top",
        "undo",
        "redo",
        "save",
        "reset",
        "reset-all",
        "center-x",
        "center-y",
        "nudge-left",
        "nudge-right",
        "nudge-up",
        "nudge-down",
      ])
        this.el(id).disabled = true;
      for (const marker of this.markers?.values() || []) marker.disabled = true;
    }
    for (const row of this.el("layers").querySelectorAll('[role="treeitem"]'))
      row.draggable = !!this.structureMode && !this.pending;
    this.el("open-structure").disabled =
      this.pending ||
      timingDrag ||
      !this.entryId ||
      !!this.sourceData ||
      this.managerOpen ||
      this.structureMode;
    if (this.structureMode) {
      for (const id of [
        "open-source",
        "open-overrides",
        "find-source",
        "undo",
        "redo",
        "save",
        "reset",
        "reset-all",
        "draft",
        "left",
        "top",
      ])
        this.el(id).disabled = true;
    }
    for (const id of [
      "structure-preview",
      "structure-add",
      "structure-duplicate",
      "structure-delete",
      "structure-up",
      "structure-down",
      "structure-reset",
      "structure-close",
      "structure-parent",
      "structure-before",
      "structure-copy-id",
      "structure-layer",
      "structure-root-drop",
      "structure-reparent",
      "structure-target-parent",
      "structure-target-before",
    ])
      this.el(id).disabled = this.pending || timingDrag || !this.structureMode;
    for (const id of [...this.presetIds, "preset-build", "preset-suggest"])
      this.el(id).disabled = this.pending || timingDrag || !this.structureMode;
    const kind = this.el("preset-kind").value;
    this.el("preset-width").disabled ||= !["group", ...SHAPE_PRESETS].includes(
      kind,
    );
    this.el("preset-height").disabled ||=
      !["group", ...SHAPE_PRESETS].includes(kind) || kind === "circle";
    this.el("preset-value").disabled ||= !["text", "icon", "source"].includes(
      kind,
    );
    this.el("preset-color").disabled ||= ["group", "source"].includes(kind);
    for (const id of [
      "browse-assets",
      "asset-root",
      "asset-folder",
      "asset-list",
      "asset-up",
    ])
      this.el(id).disabled =
        this.pending || timingDrag || this.assetBusy || !this.structureMode;
    for (const id of [
      "asset-inspect",
      "asset-rename",
      "asset-refactor-plan",
      "refactor-global",
      "refactor-extended",
      "asset-refactor-apply",
      "asset-trash",
      "asset-manage-name",
      "asset-target",
      "asset-trash-list",
      "asset-archive",
      "asset-trash-inspect",
      "asset-restore",
    ])
      this.el(id).disabled =
        this.pending ||
        timingDrag ||
        this.assetBusy ||
        !this.structureMode ||
        !this.assetOpen ||
        this.el("asset-root").value !== "scene_assets";
    for (const id of ["asset-trash-inspect", "asset-restore"])
      this.el(id).disabled ||= !this.el("asset-archive").value;
    this.el("asset-refactor-plan").disabled ||=
      this.unsaved() || !this.assetInspection;
    this.el("asset-refactor-apply").disabled ||=
      this.unsaved() || !this.assetRefactorPlan || !this.assetInspection;
    for (const button of this.el("asset-usage-report").querySelectorAll(
      "button",
    ))
      button.disabled =
        this.pending ||
        timingDrag ||
        this.assetBusy ||
        !this.assetOpen ||
        !this.structureMode ||
        this.assetUsage?.scene_revision !== this.model?.revision ||
        typeof this.assetUsage?.settings_revision !== "string" ||
        typeof this.assetUsage?.source_revision !== "string";
    for (const b of this.el("asset-items").querySelectorAll("button"))
      b.disabled =
        this.pending || timingDrag || this.assetBusy || !this.structureMode;
    for (const id of ["asset-upload-file", "asset-upload-name", "asset-upload"])
      this.el(id).disabled =
        this.pending ||
        timingDrag ||
        this.assetBusy ||
        !this.structureMode ||
        this.el("asset-root").value !== "scene_assets";
    this.el("asset-upload").disabled ||=
      !this.el("asset-upload-file").files?.length;
    this.el("asset-close").disabled = !!this.assetUploading;
    this.el("structure-save").disabled =
      this.pending || timingDrag || !this.structureDirty;
    if (this.structureMode) this.el("auto-preview").disabled = true;
    else this.el("auto-preview").disabled = false;
    this.el("structure-undo").disabled =
      this.pending || timingDrag || !this.structureUndo?.length;
    this.el("structure-compact").disabled =
      this.pending ||
      timingDrag ||
      !this.structureMode ||
      !this.structureJournal?.length;
    this.updateCodeFields();
    this.updateTreeSummary();
    this.drawTransform();
    if (this.poseMode && !this.graphicalDraft()) {
      this.el("draft").disabled = true;
      this.el("auto-preview").disabled = true;
    }
    if (!this.yamlMode)
      this.el("preview-help").textContent = this.poseMode
        ? "Frozen pose: handles edit untracked geometry or the explicitly selected endpoint. Validate & preview properties renders the chosen frame. Save properties is explicit; no keyframes are inserted."
        : "Drag a numbered anchor. Draft previews show unsaved pixels after a short pause; animations are sampled at their first frame. Save applies positions to the helper.";
    const endpointNote = this.selectedEndpoint(layer);
    if (endpointNote)
      this.el("pose-status").textContent = endpointNote.supported
        ? this.propertyDirty &&
          !this.canTransformControl(layer, endpointNote.kind)
          ? "Save or discard the manual draft before further endpoint gestures."
          : `Editing ${endpointNote.property}.${endpointNote.endpoint}; influence ${(endpointNote.weight * 100).toFixed(1)}%. Other endpoint unchanged.`
        : endpointNote.reason;
    else if (this.poseMode)
      this.el("pose-status").textContent =
        `Frozen frame ${this.model.pose_frame + 1}/${this.model.timeline.count}; untracked geometry. Choose a track to edit an endpoint.`;
    this.el("layer-note").textContent = layer?.nested
      ? `${layer.id} · Nested ${layer.kind} under ${layer.root_id}. ${this.canTransform(layer) ? "Available snapshot canvas controls use parent-local units; Save properties applies them." : layer.canvas_reason || "Use the property inspector for local editing."}`
      : layer
        ? `${layer.id} · ${layer.nested ? "Nested object — edit in YAML. " : ""}${layer.anchor === "top_left" ? "Top-left" : "Center"} anchor. ${layer.editable ? "Editable root layer." : !layer.visible ? "Hidden by its conditions." : this.model?.stale ? "YAML changed; reload before editing." : !this.model?.ready ? "Preview unavailable or updating." : this.canTransform(layer) ? "Snapshot canvas controls available; numeric dragging may be disabled. Jinja adjustments require confirmation." : "Dragging disabled for templated/animated positions. Use Position & Jinja below."}`
        : "";
  }
  move(id, left, top, record = true) {
    if (
      this.pending ||
      this.keyframeGesture ||
      this.managerOpen ||
      this.structureMode ||
      this.transformGesture ||
      this.sourceData ||
      this.propertyDirty ||
      !this.model?.layers.find((x) => x.id === id)?.editable
    )
      return;
    if (!Number.isFinite(left) || !Number.isFinite(top)) return;
    this.change(
      {
        ...this.layouts,
        [id]: {
          left: Math.max(0, Math.min(100, left)),
          top: Math.max(0, Math.min(100, top)),
        },
      },
      record,
    );
  }
  numeric(changed) {
    const layer = this.model?.layers.find((x) => x.id === this.selected);
    if (!layer?.editable || this.propertyDirty) return;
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
    if (this.propertyDirty || this.keyframeGesture) return;
    if (
      this.pending ||
      this.managerOpen ||
      this.sourceData ||
      this.transformGesture ||
      this.drag ||
      e.button > 0 ||
      e.isPrimary === false
    )
      return;
    clearTimeout(this.previewTimer);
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
    this.move(this.drag.id, x, y, false);
  }
  cancelDrag() {
    if (!this.drag) return;
    this.layouts = this.drag.layouts;
    this.dirty = this.drag.dirty;
    this.drag = null;
    this.invalidatePreview();
    this.schedulePreview();
    this.form();
  }
  endDrag(e) {
    if (!this.drag || e.pointerId !== this.drag.pointer) return;
    if (this.key(this.layouts) !== this.key(this.drag.layouts)) {
      this.pushHistory(this.drag.layouts);
      this.future = [];
    }
    this.drag = null;
    this.form();
    this.schedulePreview();
  }
  reset(all) {
    if (
      this.pending ||
      this.keyframeGesture ||
      this.managerOpen ||
      this.structureMode ||
      this.transformGesture ||
      this.sourceData ||
      this.propertyDirty ||
      this.drag ||
      !this.model
    )
      return;
    if (
      all &&
      !confirm(
        "Remove all saved position overrides after the next Save? YAML is not changed.",
      )
    )
      return;
    const next = structuredClone(this.layouts);
    for (const id of all ? Object.keys(next) : [this.selected]) delete next[id];
    this.change(next);
  }
  key(layouts) {
    return JSON.stringify(
      Object.keys(layouts)
        .sort()
        .map((id) => [id, layouts[id].left, layouts[id].top]),
    );
  }
  pushHistory(value) {
    this.history.push(structuredClone(value));
    if (this.history.length > 50) this.history.shift();
  }
  change(next, record = true) {
    this.exitSvgFloorplan(false);
    if (this.key(next) === this.key(this.layouts)) return;
    if (record) {
      this.pushHistory(this.layouts);
      this.future = [];
    }
    this.layouts = next;
    this.dirty = this.key(next) !== this.key(this.savedLayouts);
    this.invalidatePreview();
    this.form();
    this.schedulePreview();
  }
  travel(redo) {
    if (this.pending || this.sourceData || this.drag) return;
    const from = redo ? this.future : this.history,
      to = redo ? this.history : this.future;
    if (!from.length) return;
    to.push(structuredClone(this.layouts));
    this.layouts = from.pop();
    this.dirty = this.key(this.layouts) !== this.key(this.savedLayouts);
    this.invalidatePreview();
    this.form();
    this.schedulePreview();
  }
  fit() {
    const canvas =
      this.yamlMode && this.sourcePreviewCanvas
        ? this.sourcePreviewCanvas
        : this.model?.canvas;
    if (!canvas) return;
    const stage = this.el("stage");
    stage.style.aspectRatio = `${canvas.width}/${canvas.height}`;
    stage.style.width = `${this.zoom * 100}%`;
    stage.style.maxWidth =
      this.zoom === 1 ? `calc(70vh * ${canvas.width / canvas.height})` : "none";
    stage.style.minHeight = "0";
  }
  updateCodeFields() {
    if (!this.built) return;
    this.el("keyframes").hass = this._hass;
    for (const [key] of SVG_STYLE_FIELDS)
      this.el("svg-style-" + key).hass = this._hass;
    for (const id of [
      "source-text",
      "structure-layer",
      "preset-value",
      "preset-color",
      ...this.propertyControlIds,
    ]) {
      const field = this.el(id);
      field.hass = this._hass;
      field.contextKey = [
        "structure-layer",
        "preset-value",
        "preset-color",
      ].includes(id)
        ? JSON.stringify([this.entryId, this.structureEpoch])
        : id === "source-text"
          ? JSON.stringify([
              this.entryId,
              this.sourceFile,
              this.sourceEditorEpoch,
            ])
          : JSON.stringify([this.entryId, this.selected, this.model?.revision]);
    }
  }
  setupPaneResizing() {
    try {
      const saved = JSON.parse(
        window.localStorage.getItem("image-compositor-editor-pane-sizes-v1") ||
          "{}",
      );
      for (const side of ["tree", "properties"])
        if (Number.isFinite(saved[side]))
          this.paneWidths[side] = Math.max(
            side === "tree" ? 160 : 240,
            Math.min(560, saved[side]),
          );
      if (Number.isFinite(saved.height))
        this.treeHeight = Math.max(120, Math.min(900, saved.height));
    } catch {
      /* Storage is optional, including private browsing. */
    }
    for (const [id, side] of [
      ["tree-divider", "tree"],
      ["property-divider", "properties"],
      ["tree-height-divider", "height"],
    ]) {
      const divider = this.el(id);
      divider.onpointerdown = (e) => this.beginPaneResize(e, side, divider);
      divider.onpointermove = (e) => this.movePaneResize(e);
      divider.onpointerup = (e) => this.finishPaneResize(e);
      divider.onpointercancel = (e) => this.finishPaneResize(e, true);
      divider.onlostpointercapture = (e) => this.finishPaneResize(e, true);
      divider.onkeydown = (e) => this.keyPaneResize(e, side);
      divider.title =
        side === "height"
          ? "Drag to resize tree height. Up/Down: 10 px; Shift: 50 px; Home: reset."
          : "Drag to resize pane. Left/Right: 10 px; Shift: 50 px; Home: reset.";
    }
    this.applyPaneSizes();
  }
  observePanes() {
    this.paneWindowResize ||= () => this.applyPaneSizes();
    window.addEventListener("resize", this.paneWindowResize);
    if (window.ResizeObserver) {
      this.paneObserver?.disconnect();
      this.paneObserver = new window.ResizeObserver(() =>
        this.applyPaneSizes(),
      );
      this.paneObserver.observe(this);
    }
    this.applyPaneSizes();
  }
  paneGeometry() {
    const width =
      this.getBoundingClientRect().width || window.innerWidth || 1280;
    const available = Math.max(720, width - 56);
    const tree = Math.max(
      160,
      Math.min(this.paneWidths.tree, 560, available - 240 - 320),
    );
    const properties = Math.max(
      240,
      Math.min(this.paneWidths.properties, 560, available - tree - 320),
    );
    return { width, available, tree, properties };
  }
  applyPaneSizes() {
    if (!this.built) return;
    const g = this.paneGeometry();
    this.el("workspace").dataset.stacked = String(g.width <= 1000);
    this.style.setProperty("--tree-width", `${g.tree}px`);
    this.style.setProperty("--property-width", `${g.properties}px`);
    this.style.setProperty("--tree-height", `${this.treeHeight}px`);
    for (const [id, value, max] of [
      ["tree-divider", g.tree, Math.min(560, g.available - g.properties - 320)],
      [
        "property-divider",
        g.properties,
        Math.min(560, g.available - g.tree - 320),
      ],
      [
        "tree-height-divider",
        Math.min(this.treeHeight, this.maxTreeHeight()),
        this.maxTreeHeight(),
      ],
    ]) {
      this.el(id).setAttribute("aria-valuenow", String(Math.round(value)));
      this.el(id).setAttribute("aria-valuemax", String(Math.round(max)));
    }
    this.fit();
  }
  maxTreeHeight() {
    const ratio = this.paneGeometry().width <= 1000 ? 0.45 : 0.65;
    return Math.max(120, Math.min(900, (window.innerHeight || 900) * ratio));
  }
  storePaneSizes() {
    try {
      window.localStorage.setItem(
        "image-compositor-editor-pane-sizes-v1",
        JSON.stringify({ ...this.paneWidths, height: this.treeHeight }),
      );
    } catch {
      /* Editing does not require local storage. */
    }
  }
  setPaneSize(side, value) {
    if (side === "height")
      this.treeHeight = Math.max(120, Math.min(this.maxTreeHeight(), value));
    else {
      const g = this.paneGeometry();
      const other = side === "tree" ? g.properties : g.tree;
      const min = side === "tree" ? 160 : 240,
        max = Math.min(560, g.available - other - 320);
      this.paneWidths[side] = Math.max(min, Math.min(max, value));
    }
    this.applyPaneSizes();
  }
  beginPaneResize(e, side, divider) {
    if (this.paneDrag || this.drag || e.button > 0 || e.isPrimary === false)
      return;
    if (side !== "height" && this.paneGeometry().width <= 1000) return;
    e.preventDefault();
    const g = this.paneGeometry();
    this.paneDrag = {
      side,
      pointer: e.pointerId,
      start: side === "height" ? e.clientY : e.clientX,
      value:
        side === "height"
          ? Math.min(this.treeHeight, this.maxTreeHeight())
          : g[side],
      previous: { ...this.paneWidths },
      height: this.treeHeight,
      divider,
    };
    divider.setPointerCapture?.(e.pointerId);
    this.el("workspace").classList.add("resizing");
  }
  movePaneResize(e) {
    const drag = this.paneDrag;
    if (!drag || drag.pointer !== e.pointerId) return;
    const delta = (drag.side === "height" ? e.clientY : e.clientX) - drag.start;
    this.setPaneSize(
      drag.side,
      drag.value + (drag.side === "properties" ? -delta : delta),
    );
  }
  finishPaneResize(e, cancel = false) {
    const drag = this.paneDrag;
    if (!drag || (e && drag.pointer !== e.pointerId)) return;
    this.paneDrag = null;
    if (cancel) {
      this.paneWidths = drag.previous;
      this.treeHeight = drag.height;
      this.applyPaneSizes();
    } else this.storePaneSizes();
    this.el("workspace").classList.remove("resizing");
    if (drag.divider.hasPointerCapture?.(drag.pointer))
      drag.divider.releasePointerCapture(drag.pointer);
  }
  keyPaneResize(e, side) {
    const vertical = side === "height";
    if (
      ![
        "Home",
        ...(vertical ? ["ArrowUp", "ArrowDown"] : ["ArrowLeft", "ArrowRight"]),
      ].includes(e.key)
    )
      return;
    e.preventDefault();
    if (this.paneDrag || (!vertical && this.paneGeometry().width <= 1000))
      return;
    const direction = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : -1;
    const value =
      e.key === "Home"
        ? side === "tree"
          ? 220
          : side === "properties"
            ? 340
            : 360
        : (vertical
            ? Math.min(this.treeHeight, this.maxTreeHeight())
            : this.paneGeometry()[side]) +
          direction * (side === "properties" ? -1 : 1) * (e.shiftKey ? 50 : 10);
    this.setPaneSize(side, value);
    this.storePaneSizes();
  }
  treeRoots() {
    return (
      this.model?.object_tree ||
      (this.model?.layers || []).map((l) => ({
        ...l,
        kind: "layer",
        root_id: l.id,
        children: [],
      }))
    );
  }
  allTreeNodes() {
    const result = [];
    const walk = (nodes, parent = null, level = 1) => {
      for (const n of nodes) {
        result.push({ ...n, parent, level });
        walk(n.children || [], n.id, level + 1);
      }
    };
    walk(this.treeRoots());
    return result;
  }
  selectedObject() {
    const root = this.model?.layers.find((l) => l.id === this.selected);
    if (root) return root;
    const child = this.allTreeNodes().find((n) => n.id === this.selected);
    return child
      ? {
          ...child,
          editable: false,
          properties_editable: !!child.properties_editable,
          source_properties: child.source_properties || child.properties,
        }
      : null;
  }
  syncTreeSelection() {
    const rows = this.el("layers").querySelectorAll('[role="treeitem"]');
    const visibleSelected = Array.from(rows).some(
      (row) => row.nodeId === this.selected,
    );
    rows.forEach((row, index) => {
      row.setAttribute("aria-selected", String(row.nodeId === this.selected));
      row.tabIndex =
        row.nodeId === this.selected || (!visibleSelected && index === 0)
          ? 0
          : -1;
    });
  }
  setupTreeView() {
    let density = "compact";
    try {
      const saved = JSON.parse(
        window.localStorage.getItem("image-compositor-editor-tree-view-v1") ||
          "{}",
      );
      if (["compact", "comfortable"].includes(saved.density))
        density = saved.density;
    } catch {
      /* Optional browser preference. */
    }
    this.el("workspace").dataset.treeDensity = density;
    this.el("tree-density").value = density;
    this.el("tree-density").onchange = () => {
      const choice = this.el("tree-density").value;
      if (!["compact", "comfortable"].includes(choice)) return;
      this.el("workspace").dataset.treeDensity = choice;
      try {
        window.localStorage.setItem(
          "image-compositor-editor-tree-view-v1",
          JSON.stringify({ density: choice }),
        );
      } catch {
        /* Editing does not require storage. */
      }
    };
  }
  clearTreeSearch() {
    this.el("search").value = "";
    this.layerOptions(true);
    this.el("search").focus();
  }
  treeLabel(node) {
    if (!node.parent) return node.id;
    for (const separator of ["/", ".", "::", "__"]) {
      const prefix = node.parent + separator;
      if (node.id.startsWith(prefix) && node.id.length > prefix.length)
        return node.id.slice(prefix.length);
    }
    return node.id;
  }
  treeIcon(kind) {
    const paths = {
      group: "M3 7h6l2 2h10v11H3z M3 7V4h7l2 3",
      text: "M4 5h16 M12 5v15 M8 20h8",
      shape: "M12 3 22 12 12 21 2 12z",
      icon: "M12 3a9 9 0 1 0 0 18 9 9 0 1 0 0-18 M8 10h.01 M16 10h.01 M8 15q4 3 8 0",
      source: "M3 4h18v16H3z M3 17l6-6 5 5 3-3 4 4 M16 8h.01",
      frames: "M3 4h18v16H3z M7 4v16 M17 4v16 M3 9h4 M3 15h4 M17 9h4 M17 15h4",
      animated_source: "M4 3v18l17-9z",
      layer: "M3 5h18v14H3z M7 9h10 M7 14h6",
    };
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("class", "tree-type-icon");
    const path = document.createElementNS(svg.namespaceURI, "path");
    path.setAttribute(
      "d",
      Object.hasOwn(paths, kind) ? paths[kind] : paths.layer,
    );
    path.setAttribute("fill", "none");
    path.setAttribute("stroke", "currentColor");
    path.setAttribute("stroke-width", "1.6");
    path.setAttribute("stroke-linecap", "round");
    path.setAttribute("stroke-linejoin", "round");
    svg.append(path);
    return svg;
  }
  updateTreeSummary() {
    if (!this.built) return;
    const selected = this.selectedObject();
    this.el("reveal-selected").disabled = !selected;
    this.el("tree-selection").textContent = selected
      ? `Selected: ${selected.id}`
      : "Select an object to inspect it.";
  }
  layerOptions(resetScroll = false) {
    const scroll = this.el("tree-scroll"),
      previousTop = scroll.scrollTop;
    const focused = this.shadowRoot.activeElement?.nodeId;
    const q = this.el("search").value.trim().toLowerCase();
    const all = this.allTreeNodes();
    const matches = (n) =>
      n.id.toLowerCase().includes(q) || (n.children || []).some(matches);
    const items = [];
    const walk = (nodes, parent = null, level = 1) => {
      for (const n of nodes) {
        if (q && !matches(n)) continue;
        items.push({ ...n, parent, level });
        if (q || !this.collapsedNodes.has(n.id))
          walk(n.children || [], n.id, level + 1);
      }
    };
    walk(this.treeRoots());
    this.el("layers").replaceChildren();
    this.treeItems = items;
    const roots = new Map((this.model?.layers || []).map((n) => [n.id, n]));
    const siblingCounts = new Map(),
      siblingPositions = new Map();
    for (const node of items)
      siblingCounts.set(node.parent, (siblingCounts.get(node.parent) || 0) + 1);
    const directMatches = q
      ? all.filter((n) => n.id.toLowerCase().includes(q)).length
      : 0;
    this.el("tree-count").textContent = q
      ? `${directMatches} match${directMatches === 1 ? "" : "es"} · ${items.length} shown`
      : `${all.length} object${all.length === 1 ? "" : "s"}`;
    this.el("tree-count").title = this.el("tree-count").textContent;
    this.el("clear-tree-search").hidden = !this.el("search").value;
    const hasGroups = all.some((node) => node.children?.length);
    for (const id of ["expand-tree", "collapse-tree"]) {
      this.el(id).disabled = !!q || !hasGroups;
      this.el(id).title = q
        ? "Clear search to change group expansion"
        : hasGroups
          ? id === "expand-tree"
            ? "Expand all groups"
            : "Collapse all groups"
          : "This scene has no groups";
    }
    for (const node of items) {
      const root = roots.get(node.id);
      const templated =
        !!root?.properties &&
        [root.properties.left, root.properties.top].some(
          (v) => typeof v === "string" && /\{[\{%#]/.test(v),
        );
      const state = node.nested
        ? node.properties_editable
          ? "Nested child; edit local properties in the inspector"
          : "Nested child; edit in YAML"
        : root?.visible === false
          ? "Not visible in the current preview"
          : root?.editable
            ? "Editable root"
            : root?.properties_editable
              ? templated
                ? "Jinja position; use the inspector"
                : "Use the property inspector"
              : "Read-only position";
      const row = document.createElement("div");
      row.className = "tree-row";
      row.nodeId = node.id;
      row.setAttribute("role", "treeitem");
      row.setAttribute("aria-level", String(node.level));
      const position = (siblingPositions.get(node.parent) || 0) + 1;
      siblingPositions.set(node.parent, position);
      row.setAttribute("aria-posinset", String(position));
      row.setAttribute("aria-setsize", String(siblingCounts.get(node.parent)));
      row.setAttribute("aria-label", node.id);
      row.setAttribute("aria-description", `${node.kind}. ${state}`);
      row.title = `${node.id}\n${node.kind} · ${state}`;
      row.dataset.hidden = String(root?.visible === false);
      row.style.paddingInlineStart = `${Math.min(node.level - 1, 8) * 12 + 4}px`;
      const toggle = document.createElement("span");
      toggle.className = "tree-toggle";
      toggle.setAttribute("aria-hidden", "true");
      const hasChildren = !!node.children?.length;
      if (hasChildren) {
        row.setAttribute(
          "aria-expanded",
          String(!!q || !this.collapsedNodes.has(node.id)),
        );
        toggle.textContent = q || !this.collapsedNodes.has(node.id) ? "▾" : "▸";
        toggle.dataset.forced = String(!!q);
        toggle.title = q
          ? "Clear search to collapse matching branches"
          : "Expand or collapse group";
        toggle.onclick = (e) => {
          e.stopPropagation();
          this.toggleTree(node.id);
        };
      }
      const label = document.createElement("span");
      label.className = "tree-label";
      const display = this.treeLabel(node),
        hit = q ? display.toLowerCase().indexOf(q) : -1;
      if (hit < 0) label.textContent = display;
      else {
        const mark = document.createElement("mark");
        mark.textContent = display.slice(hit, hit + q.length);
        label.append(
          document.createTextNode(display.slice(0, hit)),
          mark,
          document.createTextNode(display.slice(hit + q.length)),
        );
      }
      row.append(toggle, this.treeIcon(node.kind), label);
      if (hasChildren) {
        const count = document.createElement("span");
        count.className = "tree-child-count";
        count.textContent = String(node.children.length);
        count.title = `${node.children.length} direct children`;
        count.setAttribute("aria-hidden", "true");
        row.append(count);
      }
      if (!root?.editable) {
        const status = document.createElement("span");
        status.className = "tree-state";
        status.textContent = node.nested
          ? "↳"
          : root?.visible === false
            ? "◌"
            : root?.properties_editable
              ? templated
                ? "ƒ"
                : "•"
              : "⊘";
        status.title = state;
        status.setAttribute("aria-hidden", "true");
        row.append(status);
      }
      row.draggable = !!this.structureMode && !this.pending;
      row.ondragstart = (e) => {
        if (!this.structureMode || this.pending) {
          e.preventDefault();
          return;
        }
        this.selectLayer(node.id);
        this.treeDragId = node.id;
        e.dataTransfer.effectAllowed = "move";
        e.dataTransfer.setData("text/plain", node.id);
      };
      row.ondragover = (e) => {
        if (!this.structureMode || !this.treeDragId || this.pending) return;
        e.preventDefault();
        this.clearTreeHighlight();
        const r = row.getBoundingClientRect(),
          fraction = (e.clientY - r.top) / Math.max(1, r.height);
        row.dataset.drop =
          fraction < 0.25
            ? "before"
            : fraction > 0.75
              ? "after"
              : node.kind === "group"
                ? "inside"
                : "before";
        e.dataTransfer.dropEffect = "move";
      };
      row.ondragleave = () => delete row.dataset.drop;
      row.ondragend = () => this.clearTreeDrop();
      row.ondrop = (e) => {
        e.preventDefault();
        e.stopPropagation();
        const id = this.treeDragId,
          intent = row.dataset.drop || "before";
        this.clearTreeDrop();
        if (id) this.dropTreeObject(id, node.id, intent);
      };
      row.onclick = () => {
        if (this.selectLayer(node.id)) row.focus({ preventScroll: true });
      };
      row.onkeydown = (e) => this.treeKey(e, node);
      this.el("layers").append(row);
    }
    if (!items.length) {
      const empty = document.createElement("p");
      empty.textContent = q
        ? "No matching objects. Clear search to show all."
        : "No scene objects.";
      this.el("layers").append(empty);
    }
    this.syncTreeSelection();
    this.updateTreeSummary();
    scroll.scrollTop = resetScroll ? 0 : previousTop;
    if (focused && items.some((n) => n.id === focused))
      this.focusTree(focused, false);
  }
  revealSelected(focus = true) {
    const all = this.allTreeNodes(),
      node = all.find((n) => n.id === this.selected);
    if (!node) return;
    const byId = new Map(all.map((n) => [n.id, n]));
    let parent = node.parent;
    while (parent) {
      this.collapsedNodes.delete(parent);
      parent = byId.get(parent)?.parent;
    }
    this.el("search").value = "";
    this.layerOptions();
    if (focus) this.focusTree(node.id);
    else this.scrollTreeRow(node.id);
  }
  scrollTreeRow(id) {
    const row = Array.from(
      this.el("layers").querySelectorAll('[role="treeitem"]'),
    ).find((n) => n.nodeId === id);
    if (!row) return;
    const scroller = this.el("tree-scroll"),
      top = row.offsetTop,
      bottom = top + row.offsetHeight;
    if (top < scroller.scrollTop) scroller.scrollTop = top;
    else if (bottom > scroller.scrollTop + scroller.clientHeight)
      scroller.scrollTop = bottom - scroller.clientHeight;
  }
  toggleTree(id) {
    if (this.el("search").value.trim()) return;
    if (this.collapsedNodes.has(id)) this.collapsedNodes.delete(id);
    else this.collapsedNodes.add(id);
    this.layerOptions();
    this.focusTree(id);
  }
  focusTree(id, scroll = true) {
    const rows = Array.from(
      this.el("layers").querySelectorAll('[role="treeitem"]'),
    );
    rows.forEach((row) => (row.tabIndex = row.nodeId === id ? 0 : -1));
    rows.find((row) => row.nodeId === id)?.focus({ preventScroll: true });
    if (scroll) this.scrollTreeRow(id);
  }
  treeKey(e, node) {
    const items = this.treeItems || [],
      index = items.findIndex((x) => x.id === node.id);
    let target;
    if (e.key === "ArrowDown") target = items[index + 1]?.id;
    else if (e.key === "ArrowUp") target = items[index - 1]?.id;
    else if (e.key === "Home") target = items[0]?.id;
    else if (e.key === "End") target = items.at(-1)?.id;
    else if (e.key === "ArrowRight") {
      if (
        node.children?.length &&
        !this.el("search").value.trim() &&
        this.collapsedNodes.has(node.id)
      )
        this.toggleTree(node.id);
      else
        target =
          items[index + 1]?.parent === node.id ? items[index + 1].id : null;
    } else if (e.key === "ArrowLeft") {
      if (
        node.children?.length &&
        !this.el("search").value.trim() &&
        !this.collapsedNodes.has(node.id)
      )
        this.toggleTree(node.id);
      else target = node.parent;
    } else if (e.key === "Enter" || e.key === " ") {
      this.selectLayer(node.id);
    } else return;
    e.preventDefault();
    if (target) this.focusTree(target);
  }
  invalidatePreview(keepImage = false) {
    clearTimeout(this.previewTimer);
    this.previewId++;
    if (!keepImage) this.draftImage = this.poseMode ? this.poseImage : null;
    this.propertyPositions = null;
    this.preview();
  }
  graphicalDraft() {
    return this.propertyDirty && this.canvasDraftGeometry?.id === this.selected;
  }
  schedulePreview() {
    if (this.svgFloorplan) return;
    if (this.structureMode) return;
    clearTimeout(this.previewTimer);
    if (
      !this.isConnected ||
      !this.el("auto-preview").checked ||
      this.pending ||
      this.drag ||
      this.transformGesture ||
      this.keyframeGesture ||
      this.pathCanvasDirty ||
      this.keyframeInvalid ||
      Object.keys(this.propertyErrors || {}).length ||
      !(this.dirty || this.graphicalDraft())
    )
      return;
    this.el("preview-status").textContent = "Unsaved draft · preview pending…";
    this.previewTimer = setTimeout(() => {
      this.previewTimer = null;
      this.requestPreview();
    }, 850);
  }
  async requestPreview() {
    if (this.svgFloorplan) return;
    if (this.structureMode) return;
    if (this.previewBusy) {
      this.schedulePreview();
      return;
    }
    if (this.graphicalDraft()) {
      if (this.model?.ready && !this.model.stale && this.isConnected)
        await this.propertyAction(false);
      return;
    }
    if (this.poseMode) return;
    if (
      this.pending ||
      this.keyframeGesture ||
      this.drag ||
      !this.model?.ready ||
      this.propertyDirty ||
      this.model.stale ||
      !this.isConnected
    )
      return;
    clearTimeout(this.previewTimer);
    this.previewBusy = true;
    const id = this.previewId,
      entry = this.entryId;
    this.el("preview-status").textContent = "Rendering draft…";
    this.form();
    try {
      const result = await this.ws("preview", {
        entry_id: entry,
        expected_revision: this.model.revision,
        expected_state_revision: this.model.state_revision,
        layouts: structuredClone(this.layouts),
      });
      if (id !== this.previewId || entry !== this.entryId || !this.isConnected)
        return;
      if (
        typeof result.png !== "string" ||
        result.png.length > 8 * 1024 * 1024 ||
        !/^[A-Za-z0-9+/]+={0,2}$/.test(result.png)
      )
        throw new Error("Invalid draft image");
      this.draftImage = "data:image/png;base64," + result.png;
      this.preview();
      this.el("preview-status").textContent =
        `${this.dirty ? "Unsaved draft" : "Draft preview"} · ${result.width} × ${result.height} · first animation frame`;
    } catch (e) {
      if (id === this.previewId && entry === this.entryId)
        this.el("preview-status").textContent =
          `Preview failed: ${e.message || e}. Edits retained; Refresh if scene state changed.`;
    } finally {
      this.previewBusy = false;
      this.form();
      if (id !== this.previewId && entry === this.entryId)
        this.schedulePreview();
    }
  }

  unsaved() {
    return (
      this.dirty ||
      this.sourceDirty ||
      this.propertyDirty ||
      this.structureDirty ||
      this.structureInputDirty ||
      this.keyframeGesture ||
      this.keyframeInvalid
    );
  }
  selectLayer(id) {
    if (
      this.pending ||
      this.drag ||
      this.transformGesture ||
      this.keyframeGesture
    ) {
      this.syncTreeSelection();
      return false;
    }
    if (
      this.propertyDirty &&
      id !== this.selected &&
      !confirm("Discard unsaved property edits?")
    ) {
      this.syncTreeSelection();
      return false;
    }
    if (id !== this.selected) {
      this.propertyDirty = false;
      this.canvasDraftGeometry = null;
      this.propertyGeometryGuard = null;
    }
    if (!this.allTreeNodes().some((n) => n.id === id)) return false;
    if (id !== this.selected) this.exitSvgFloorplan(false);
    this.selected = id;
    if (!this.treeItems?.some((node) => node.id === id))
      this.revealSelected(false);
    this.form();
    this.scrollTreeRow(id);
    return true;
  }
  propertyForm(layer) {
    const supported = !!layer?.properties;
    if (
      !this.propertyDirty &&
      (this.propertyLayer !== layer?.id || this.propertyModel !== this.model)
    ) {
      this.el("property-inspector").open =
        supported && (!layer.editable || layer.property_override);
      this.el("numeric-controls").open = !!layer?.editable;
      this.propertyLayer = layer?.id;
      this.propertyModel = this.model;
      this.propertyBaseFields = structuredClone(
        layer?.source_fields || {
          layout: {
            left:
              layer?.source_properties?.left ??
              layer?.properties?.left ??
              "50%",
            top:
              layer?.source_properties?.top ?? layer?.properties?.top ?? "50%",
          },
          variables:
            layer?.source_properties?.variables ||
            layer?.properties?.variables ||
            {},
        },
      );
      this.keyframeInvalid = false;
      this.keyframeGesture = false;
      this.pathCanvasDirty = false;
      this.pathCanvasWasPropertyDirty = false;
      this.el("keyframe-target").value = "";
      this.el("svg-target-id").value = "";
      this.el("svg-target-status").textContent = "";
      this.svgInspection = null;
      this.el("svg-source-preview").hidden = true;
      this.el("svg-discovered-ids").replaceChildren();
      this.el("svg-discovery-status").textContent = "";
      this.svgStyleEpoch = (this.svgStyleEpoch || 0) + 1;
      this.el("keyframes").contextKey = Symbol("property-context");
      this.propertyErrors = {};
      this.el("property-patch").value = JSON.stringify(
        layer?.property_patch || {},
        null,
        2,
      );
      this.syncPropertyControls();
      this.el("property-original").textContent = JSON.stringify(
        layer?.source_fields || layer?.source_properties || {},
        null,
        2,
      );
      this.el("property-status").textContent = layer?.property_override
        ? "Saved property overrides are active."
        : "YAML values · no property overrides.";
    }
    const blocked =
      this.pending ||
      !!this.drag ||
      !!this.transformGesture ||
      !!this.sourceData ||
      this.managerOpen ||
      this.structureMode ||
      this.dirty ||
      !supported ||
      !layer.properties_editable;
    for (const id of this.propertyControlIds)
      this.el(id).disabled =
        blocked ||
        (!layer?.fields &&
          !["property-left", "property-top", "property-variables"].includes(
            id,
          ));
    this.el("keyframes").disabled =
      blocked || !layer?.fields || !!this.pathCanvasDirty;
    this.el("keyframe-target").disabled =
      blocked ||
      !!this.keyframeInvalid ||
      !!this.keyframeGesture ||
      !!this.pathCanvasDirty;
    let sourceLayer = false,
      count = 32;
    try {
      const fields = patchFields(
        this.propertyBaseFields,
        this.readPropertyPatch(),
      );
      sourceLayer =
        Object.hasOwn(fields, "source") &&
        !["group", "icon", "frames", "animated_source"].some((key) =>
          Object.hasOwn(fields, key),
        );
      count = Object.keys(fields.svg_elements || {}).length;
    } catch {
      /* Invalid drafts remain repairable in raw editors. */
    }
    const targetBlocked =
      blocked ||
      !!this.keyframeInvalid ||
      !!this.keyframeGesture ||
      Object.keys(this.propertyErrors || {}).length > 0 ||
      !!this.pathCanvasDirty;
    this.el("svg-target-add").disabled =
      targetBlocked || !sourceLayer || count >= 32;
    this.el("svg-target-remove").disabled =
      targetBlocked || !this.el("keyframe-target").value;
    this.el("svg-target-id").disabled = this.el("svg-target-add").disabled;
    this.el("svg-discover").disabled =
      targetBlocked || !sourceLayer || this.unsaved() || this.previewBusy;
    this.el("svg-floorplan").disabled = this.el("svg-discover").disabled;
    this.el("svg-floorplan-exit").disabled = this.pending || !this.svgFloorplan;
    this.el("markers").disabled = this.pending || !!this.svgFloorplan;
    if (this.svgFloorplan)
      for (const id of ["pose-frame", "freeze-pose", "exit-pose"])
        this.el(id).disabled = true;
    this.el("svg-use-id").disabled = targetBlocked || !this.svgInspection;
    this.el("svg-discovered-ids").disabled = this.el("svg-use-id").disabled;

    const styleBlocked = targetBlocked || !this.el("keyframe-target").value;
    this.el("path-canvas").disabled =
      blocked ||
      !!this.keyframeInvalid ||
      !!this.keyframeGesture ||
      Object.keys(this.propertyErrors || {}).length > 0 ||
      !this.el("keyframe-target").value;

    for (const [key] of SVG_STYLE_FIELDS) {
      this.el("svg-style-" + key).disabled = styleBlocked;
      if (!key.startsWith("origin_"))
        this.el("svg-style-reset-" + key).disabled = styleBlocked;
    }
    this.el("svg-style-reset-origin").disabled = styleBlocked;
    this.el("svg-copy-source-path").disabled =
      styleBlocked ||
      !this.svgInspection?.ids.some(
        (row) =>
          row.id === this.el("keyframe-target").value &&
          row.selectable &&
          row.path_data,
      );
    const timelineOpen = this.el("keyframe-panel").open;
    for (const id of [
      "property-animation",
      "property-patch",
      "property-content",
    ])
      this.el(id).disabled ||= timelineOpen || !!this.keyframeGesture;
    for (const id of this.propertyControlIds)
      this.el(id).disabled ||= !!this.keyframeGesture || !!this.pathCanvasDirty;
    for (const id of ["property-anchor", "property-blend"])
      this.el(id).disabled =
        blocked || !layer?.fields || !!this.pathCanvasDirty;
    this.el("full-properties").hidden = !layer?.fields;
    this.el("preview-properties").disabled =
      blocked ||
      !!this.keyframeGesture ||
      !!this.keyframeInvalid ||
      !!this.pathCanvasDirty;
    this.el("save-properties").disabled =
      blocked ||
      !!this.transformGesture ||
      !!this.keyframeGesture ||
      !!this.keyframeInvalid ||
      !!this.pathCanvasDirty ||
      !this.propertyDirty;
    this.el("preview-properties").disabled ||= !!this.transformGesture;
    this.el("reset-properties").disabled ||= !!this.transformGesture;
    this.el("reset-properties").disabled =
      blocked ||
      !!this.keyframeGesture ||
      !!this.pathCanvasDirty ||
      !(
        layer?.property_override ||
        Object.hasOwn(this.model?.overrides || {}, layer?.id)
      );
    this.el("property-context").textContent =
      layer?.field_error ||
      (!supported
        ? "Select a layer. Update/restart HA if properties are missing."
        : this.dirty
          ? "Save or undo numeric position edits first."
          : !layer.properties_editable
            ? `${layer.id} · ${layer.nested ? "Child of " + layer.root_id + ". " : ""}Read-only metadata; reload changed YAML or update HA integration.`
            : `${layer.id} · ${layer.nested ? "Child of " + layer.root_id + "; local coordinates" : "Scene coordinates"} ${layer.coordinate_space?.width || this.model?.canvas.width} × ${layer.coordinate_space?.height || this.model?.canvas.height}. Jinja inherits parent variables. Position tracks take precedence over base coordinates. Save preserves YAML/includes; Reset removes only this object's overrides.`);
    const blockedTemplates = Object.entries(
      layer?.template_control_blocked || {},
    )
      .map(([kind, reason]) => `${kind}: ${reason}`)
      .join("; ");
    if (blockedTemplates)
      this.el("property-context").textContent +=
        ` Graphical controls unavailable — ${blockedTemplates}`;
  }
  readPropertyPatch() {
    const text = this.el("property-patch").value;
    if (text.length > 65536) throw new Error("Layer properties exceed 64 KiB");
    const patch = JSON.parse(text);
    if (
      !mapping(patch) ||
      (patch.fields !== undefined && !mapping(patch.fields)) ||
      (patch.variables !== undefined && !mapping(patch.variables)) ||
      (patch.unset !== undefined &&
        (!Array.isArray(patch.unset) ||
          patch.unset.some(
            (p) =>
              !Array.isArray(p) ||
              !p.length ||
              p.some((k) => typeof k !== "string"),
          )))
    )
      throw new Error("Override patch needs JSON objects and key-path lists.");
    return patch;
  }
  async discoverSvg(floorplan = false) {
    if (this.el("svg-discover").disabled) return;
    this.exitSvgFloorplan(false);
    const entry = this.entryId,
      layer = this.selected,
      model = this.model;
    this.pending = true;
    this.form();
    try {
      const sourceField = patchFields(
        this.propertyBaseFields,
        this.readPropertyPatch(),
      ).source;
      const report = await this.ws("inspect_svg", {
        entry_id: entry,
        layer_id: layer,
        expected_revision: model.revision,
        expected_state_revision: model.state_revision,
        floorplan,
        ...(floorplan
          ? { pose_frame: this.poseMode ? model.pose_frame : 0 }
          : {}),
      });
      if (
        this.entryId !== entry ||
        this.selected !== layer ||
        this.model !== model
      )
        return;
      if (
        !Array.isArray(report.ids) ||
        report.ids.length > 256 ||
        !Number.isInteger(report.width) ||
        !Number.isInteger(report.height) ||
        report.width < 1 ||
        report.height < 1 ||
        report.width > (floorplan ? 1024 : 512) ||
        report.height > (floorplan ? 1024 : 512) ||
        typeof report.png !== "string" ||
        typeof report.pick_png !== "string"
      )
        throw Error("Invalid SVG inspection response");
      report.sourceField = sourceField;
      report.layer = layer;
      this.svgInspection = report;
      this.el("svg-discovered-ids").replaceChildren();
      for (const row of report.ids) {
        const option = document.createElement("option");
        option.value = row.id;
        option.textContent =
          row.id + " · " + row.tag + (row.reason ? " · " + row.reason : "");
        option.disabled = !row.selectable;
        this.el("svg-discovered-ids").append(option);
      }
      this.el("svg-discovered-ids").value =
        report.ids.find((row) => row.selectable)?.id || "";
      const picture = new Image(),
        mask = new Image();
      picture.src = "data:image/png;base64," + report.png;
      mask.src = "data:image/png;base64," + report.pick_png;
      await Promise.all([picture.decode(), mask.decode()]);
      if (
        this.svgInspection !== report ||
        this.selected !== layer ||
        this.model !== model
      )
        return;
      const canvas = this.el("svg-source-preview");
      canvas.width = report.width;
      canvas.height = report.height;
      const offscreen = document.createElement("canvas");
      offscreen.width = report.width;
      offscreen.height = report.height;
      const context = offscreen.getContext("2d", { willReadFrequently: true });
      context.drawImage(mask, 0, 0);
      report.pixels = context.getImageData(
        0,
        0,
        report.width,
        report.height,
      ).data;
      canvas.getContext("2d").drawImage(picture, 0, 0);
      canvas.hidden = floorplan;
      if (floorplan) {
        report.previousDraft = this.draftImage;
        report.markers = this.el("markers").checked;
        this.svgFloorplan = report;
        this.el("markers").checked = false;
        this.draftImage = "data:image/png;base64," + report.png;
        this.preview();
        await this.el("preview").decode();
        if (
          this.svgInspection !== report ||
          this.model !== model ||
          this.selected !== layer
        )
          return;
        this.el("preview-status").textContent =
          `SVG floorplan part picking · saved frame ${(report.pose_frame || 0) + 1} · ${layer}. Picking exits when a property draft changes.`;
      }
      this.el("svg-discovery-status").textContent =
        `${report.ids.length} IDs · ${floorplan ? "Saved floorplan pose" : "Source artwork only"}; hidden parts and edge pixels may not be pickable. ${report.truncated ? "ID list capped at256." : ""}`;
    } catch (error) {
      if (this.model === model) {
        this.exitSvgFloorplan(false);
        this.svgInspection = null;
        this.el("svg-discovery-status").textContent = String(
          error.message || error,
        );
      }
    } finally {
      if (this.entryId === entry) {
        this.pending = false;
        this.form();
      }
    }
  }
  exitSvgFloorplan(render = true) {
    this.svgPickTap = null;
    const report = this.svgFloorplan;
    if (!report) return;
    this.svgFloorplan = null;
    this.draftImage = report.previousDraft;
    this.el("markers").checked = report.markers;
    this.el("preview-status").textContent =
      "SVG floorplan picking ended; prior preview restored.";
    this.preview();
    if (render) this.form();
  }
  beginSvgPickTap(event) {
    if (
      !this.svgFloorplan ||
      this.pending ||
      event.isPrimary === false ||
      event.button > 0 ||
      !["touch", "pen"].includes(event.pointerType)
    )
      return;
    this.svgPickTap = {
      pointer: event.pointerId,
      x: event.clientX,
      y: event.clientY,
      report: this.svgFloorplan,
      model: this.model,
    };
  }
  moveSvgPickTap(event) {
    const tap = this.svgPickTap;
    if (
      tap?.pointer === event.pointerId &&
      Math.hypot(event.clientX - tap.x, event.clientY - tap.y) > 8
    )
      tap.cancelled = true;
  }
  endSvgPickTap(event) {
    const tap = this.svgPickTap;
    if (!tap || tap.pointer !== event.pointerId) return;
    this.svgPickTap = null;
    // Also suppress compatibility clicks after swipes/refused gestures.
    this.suppressCanvasClickUntil = Date.now() + 350;
    if (
      tap.cancelled ||
      tap.report !== this.svgFloorplan ||
      tap.model !== this.model ||
      !this.model?.ready ||
      this.model.stale ||
      Math.hypot(event.clientX - tap.x, event.clientY - tap.y) > 8
    )
      return;
    // Do not depend on mobile compatibility clicks or handle the same tap twice.
    this.floorplanSvgClick(event);
  }
  floorplanSvgClick(event) {
    const report = this.svgFloorplan;
    if (
      !report ||
      this.pending ||
      this.keyframeInvalid ||
      this.pathCanvasDirty ||
      this.selected !== report.layer
    )
      return;
    const box = this.el("stage").getBoundingClientRect();
    if (!box.width || !box.height) return;
    const x = Math.floor(
        ((event.clientX - box.left) * report.width) / box.width,
      ),
      y = Math.floor(((event.clientY - box.top) * report.height) / box.height);
    if (x < 0 || y < 0 || x >= report.width || y >= report.height) return;
    const offset = (y * report.width + x) * 4,
      color = report.pixels.slice(offset, offset + 3);
    const row = report.ids.find(
      (row) =>
        row.selectable &&
        row.color.every((value, i) => Math.abs(value - color[i]) <= 1),
    );
    // Reject resampled edges, which can accidentally equal another ID color.
    const interior =
      row &&
      [-1, 0, 1].every((dy) =>
        [-1, 0, 1].every((dx) => {
          const px = x + dx,
            py = y + dy;
          if (px < 0 || py < 0 || px >= report.width || py >= report.height)
            return false;
          const i = (py * report.width + px) * 4;
          return (
            report.pixels[i + 3] === 255 &&
            row.color.every((v, c) => Math.abs(v - report.pixels[i + c]) <= 1)
          );
        }),
      );
    if (interior) {
      this.el("svg-discovered-ids").value = row.id;
      this.useSvgId();
    }
  }
  useSvgId() {
    if (this.el("svg-use-id").disabled) return;
    const report = this.svgInspection,
      id = this.el("svg-discovered-ids").value;
    if (
      !report ||
      report.layer !== this.selected ||
      !report.ids.some((row) => row.id === id && row.selectable)
    )
      return;
    const fields = patchFields(
      this.propertyBaseFields,
      this.readPropertyPatch(),
    );
    if (fields.source !== report.sourceField) {
      this.el("svg-discovery-status").textContent =
        "Source draft changed; save/reload and discover again.";
      return;
    }
    if (Object.hasOwn(fields.svg_elements || {}, id)) {
      this.el("keyframe-target").value = id;
      this.el("keyframe-target").onchange();
    } else {
      this.el("svg-target-id").value = id;
      this.manageSvgTarget(false);
    }
  }
  manageSvgTarget(remove) {
    if (
      this.el(remove ? "svg-target-remove" : "svg-target-add").disabled ||
      this.pending ||
      this.keyframeGesture ||
      this.keyframeInvalid
    )
      return;
    const status = this.el("svg-target-status");
    try {
      const content = JSON.parse(this.el("property-content").value);
      const targets = content.svg_elements || {};
      const id = remove
        ? this.el("keyframe-target").value
        : this.el("svg-target-id").value.trim();
      if (!/^[A-Za-z_][\p{L}\p{N}_.-]{0,127}$/u.test(id))
        throw Error(
          "Enter a literal SVG ID: ASCII letter/underscore first, then letters, numbers, underscores, dots or hyphens (128 characters maximum).",
        );
      if (remove) {
        if (!Object.hasOwn(targets, id))
          throw Error("Target no longer exists in the draft.");
        if (
          !confirm(
            `Remove SVG target ${id} and all its controls/tracks from the draft? Source SVG artwork is unchanged. Preview/Save properties are still required.`,
          )
        )
          return;
        delete targets[id];
        if (!Object.keys(targets).length) delete content.svg_elements;
      } else {
        if (Object.hasOwn(targets, id))
          throw Error(
            "This SVG target is already configured; select it instead.",
          );
        if (Object.keys(targets).length >= 32)
          throw Error("At most 32 SVG targets are allowed.");
        put(targets, id, { origin: [0, 0], animate: {} });
        put(content, "svg_elements", targets);
      }
      this.el("property-content").value = JSON.stringify(content, null, 2);
      this.propertyEdited("property-content");
      this.el("keyframe-target").value = remove ? "" : id;
      this.el("keyframes").contextKey = Symbol("svg-target-management");
      this.syncTimeline();
      if (!remove) this.el("svg-target-id").value = "";
      status.textContent = remove
        ? "Target removed from draft only. SVG artwork is untouched; Preview/Save properties to apply."
        : "Target added to draft with origin [0,0]. Preview checks the SVG ID. Configure origin/static styles and tracks below.";
      this.form();
    } catch (error) {
      status.textContent = String(error.message || error);
    }
  }
  syncTimeline() {
    const fields = patchFields(
      this.propertyBaseFields,
      this.readPropertyPatch(),
    );
    const selector = this.el("keyframe-target"),
      selected = selector.value;
    selector.replaceChildren();
    const layer = document.createElement("option");
    layer.value = "";
    layer.textContent = "Whole layer";
    selector.append(layer);
    const targets = mapping(fields.svg_elements) ? fields.svg_elements : {};
    for (const id of Object.keys(targets).slice(0, 32)) {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = "SVG #" + id;
      selector.append(option);
    }
    selector.value = Object.hasOwn(targets, selected) ? selected : "";
    this.el("keyframes").configureSvg(!!selector.value);
    this.el("keyframes").tracks = selector.value
      ? targets[selector.value]?.animate || {}
      : fields.animate || {};
    this.syncSvgStyles(selector.value ? targets[selector.value] : null);
  }
  syncSvgStyles(target) {
    const id = this.el("keyframe-target").value;
    this.el("svg-style-panel").hidden = !target;
    this.el("path-canvas").contextKey = JSON.stringify([
      this.entryId,
      this.selected,
      this.model?.revision,
      id,
      this.svgStyleEpoch,
    ]);
    this.el("path-canvas").path = target?.path_data ?? "";

    for (const [key] of SVG_STYLE_FIELDS) {
      const field = this.el("svg-style-" + key);
      field.contextKey = JSON.stringify([
        this.entryId,
        this.selected,
        this.model?.revision,
        id,
        this.svgStyleEpoch,
      ]);
      field.hass = this._hass;
      if (this.svgStyleEditing === key) continue;
      field.value = String(
        key.startsWith("origin_")
          ? (target?.origin?.[key === "origin_x" ? 0 : 1] ?? 0)
          : (target?.[key] ?? ""),
      );
    }
    this.el("svg-style-note").textContent = target
      ? `SVG #${id} · Origin uses the target parent's user units, not screen pixels. Static values remain stored when a track overrides them. Reset removes only a selected static override, not its track.`
      : "";
  }
  svgStyleEdited(key, reset = false) {
    if (
      !SVG_STYLE_FIELDS.some(([name]) => name === key) &&
      !(key === "origin" && reset)
    )
      return;
    const field = this.el(
      key === "origin" ? "svg-style-reset-origin" : "svg-style-" + key,
    );
    if (
      field.disabled ||
      this.pending ||
      this.keyframeInvalid ||
      this.keyframeGesture
    )
      return;
    try {
      const content = JSON.parse(this.el("property-content").value),
        id = this.el("keyframe-target").value;
      if (!Object.hasOwn(content.svg_elements || {}, id)) return;
      const target = content.svg_elements[id];
      if (reset) delete target[key];
      else {
        const raw = field.value,
          parsed = Number(raw);
        const value =
          !["fill", "stroke"].includes(key) &&
          /^-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:e[+-]?[0-9]+)?$/i.test(
            raw.trim(),
          ) &&
          Number.isFinite(parsed)
            ? parsed
            : raw;
        if (key.startsWith("origin_")) {
          const origin = Array.isArray(target.origin)
            ? [...target.origin]
            : [0, 0];
          origin[key === "origin_x" ? 0 : 1] = value;
          target.origin = origin;
        } else if (!raw.trim()) delete target[key];
        else put(target, key, value);
      }
      this.el("property-content").value = JSON.stringify(content, null, 2);
      this.svgStyleEditing = reset ? null : key;
      this.propertyEdited("property-content");
    } catch (error) {
      this.el("property-status").textContent = String(error.message || error);
    } finally {
      this.svgStyleEditing = null;
    }
  }
  syncPropertyControls() {
    const patch = this.readPropertyPatch(),
      fields = patchFields(this.propertyBaseFields, patch);
    for (const axis of ["left", "top"])
      this.el("property-" + axis).value = String(
        fields.layout?.[axis] ?? "50%",
      );
    this.el("property-variables").value = JSON.stringify(
      fields.variables || {},
      null,
      2,
    );
    for (const key of ["width", "opacity", "rotation", "hue", "saturation"])
      this.el("property-" + key).value = String(
        (key === "width" ? fields.layout?.width : fields[key]) ??
          { width: "auto", opacity: 1, rotation: 0, hue: 0, saturation: 1 }[
            key
          ],
      );
    this.el("property-anchor").value = fields.layout?.anchor || "center";
    this.el("property-blend").value = fields.blend_mode || "normal";
    const content = {};
    for (const key of CONTENT_KEYS)
      if (Object.hasOwn(fields, key)) put(content, key, fields[key]);
    this.el("property-content").value = JSON.stringify(content, null, 2);
    this.el("property-conditions").value = JSON.stringify(
      fields.conditions || [],
      null,
      2,
    );
    this.el("property-animation").value = JSON.stringify(
      fields.animate || {},
      null,
      2,
    );
    this.syncTimeline();
  }
  propertyEdited(id) {
    this.exitSvgFloorplan(false);
    if (!this.transformGesture) this.canvasDraftGeometry = null;
    this.propertyDirty = true;
    this.invalidatePreview(!!this.transformGesture);
    try {
      let patch = this.readPropertyPatch();
      if (id === "property-patch") {
        this.syncPropertyControls();
        this.propertyErrors = {};
      } else {
        const fields = patchFields(this.propertyBaseFields, patch),
          key = id.replace("property-", "");
        patch.fields ||= {};
        patch.unset ||= [];
        const scalar = (value) =>
          /^-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)$/.test(value.trim())
            ? Number(value)
            : value;
        if (["left", "top"].includes(key)) {
          const value = this.el(id).value.trim();
          if (!value)
            throw new Error("Both position expressions are required.");
          put(patch, key, scalar(value));
          deleteField(patch.fields, ["layout", key]);
        } else if (key === "variables") {
          const value = JSON.parse(this.el(id).value);
          if (!mapping(value))
            throw new Error("Variables must be a JSON object.");
          patch.variables = value;
          delete patch.fields.variables;
        } else if (
          [
            "width",
            "opacity",
            "rotation",
            "hue",
            "saturation",
            "anchor",
            "blend",
          ].includes(key)
        )
          setField(
            patch.fields,
            key === "width" || key === "anchor"
              ? ["layout", key]
              : [key === "blend" ? "blend_mode" : key],
            scalar(this.el(id).value),
          );
        else if (key === "content") {
          const value = JSON.parse(this.el(id).value);
          if (
            !mapping(value) ||
            Object.keys(value).some((k) => !CONTENT_KEYS.includes(k))
          )
            throw new Error(
              "Content must be a JSON object of content/style fields.",
            );
          const old = {};
          for (const name of CONTENT_KEYS)
            if (Object.hasOwn(fields, name)) put(old, name, fields[name]);
          diffFields(old, value, [], patch);
        } else if (key === "conditions") {
          const value = JSON.parse(this.el(id).value);
          if (!Array.isArray(value))
            throw new Error("Conditions must be a JSON list.");
          put(patch.fields, "conditions", value);
        } else if (key === "animation") {
          const value = JSON.parse(this.el(id).value);
          if (!mapping(value))
            throw new Error("Animation tracks must be a JSON object.");
          diffFields(fields.animate || {}, value, ["animate"], patch);
        }
        if (!Object.keys(patch.fields).length) delete patch.fields;
        if (!patch.unset.length) delete patch.unset;
        this.el("property-patch").value = JSON.stringify(patch, null, 2);
        delete this.propertyErrors[id];
        this.syncTimeline();
      }
      this.el("property-status").textContent =
        "Unsaved object properties · validate/preview before saving.";
    } catch (e) {
      this.propertyErrors[id] = String(e.message || e);
      this.el("property-status").textContent = this.propertyErrors[id];
    }
    this.form();
  }
  async propertyAction(save, reset = false) {
    const layer = this.selectedObject();
    if (
      this.pending ||
      this.drag ||
      this.sourceData ||
      this.managerOpen ||
      this.dirty ||
      !layer?.properties_editable ||
      this.transformGesture ||
      this.keyframeGesture ||
      this.pathCanvasDirty ||
      (this.keyframeInvalid && !reset)
    )
      return;
    if (save && !reset && !this.propertyDirty) return;
    let properties;
    try {
      if (Object.keys(this.propertyErrors || {}).length)
        throw new Error(Object.values(this.propertyErrors)[0]);
      properties = this.readPropertyPatch();
      // Recheck quick controls even if a programmatic/native edit omitted input.
      const variables = JSON.parse(this.el("property-variables").value);
      if (!mapping(variables))
        throw new Error("Variables must be a JSON object.");
      const fields = patchFields(this.propertyBaseFields, properties);
      if (JSON.stringify(variables) !== JSON.stringify(fields.variables || {}))
        properties.variables = variables;
      for (const axis of ["left", "top"]) {
        const value = this.el("property-" + axis).value.trim();
        if (!value) throw new Error("Both position expressions are required.");
        if (value !== String(fields.layout?.[axis] ?? "50%")) {
          properties[axis] = /^-?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)$/.test(value)
            ? Number(value)
            : value;
          if (properties.fields?.layout) delete properties.fields.layout[axis];
        }
      }
    } catch (e) {
      if (!reset) {
        this.el("property-status").textContent = e.message;
        return;
      }
    }
    if (
      save &&
      !confirm(
        reset
          ? "Remove this layer's property and numeric position overrides? YAML stays unchanged."
          : "Save this object's properties as helper overrides? YAML stays unchanged. Only this object's numeric override is replaced, if any.",
      )
    )
      return;
    this.invalidatePreview(!save && !!this.graphicalDraft());
    const previewVersion = this.previewId,
      previewModel = this.model,
      previewEntry = this.entryId;
    this.pending = true;
    this.form();
    let saved = false;
    try {
      const poseGuard = this.poseMode
        ? {
            expected_geometry_revision: this.model.geometry_revision,
            expected_state_revision: this.model.state_revision,
            pose_frame: this.model.pose_frame,
          }
        : null;
      const actionGuard =
        poseGuard || (!reset ? this.propertyGeometryGuard : null);
      const result = await this.ws(
        save ? "save_properties" : "preview_properties",
        {
          entry_id: this.entryId,
          expected_revision: this.model.revision,
          layer_id: layer.id,
          properties: reset ? {} : properties,
          reset_properties: reset,
          ...(actionGuard ? { canvas_edit: true, ...actionGuard } : {}),
        },
      );
      if (save) {
        this.propertyDirty = false;
        saved = true;
        this.status(
          "Properties saved. Helper reload requested; YAML/includes are unchanged.",
        );
      } else {
        if (
          previewVersion !== this.previewId ||
          previewModel !== this.model ||
          previewEntry !== this.entryId ||
          !this.isConnected
        )
          return;
        if (
          typeof result.png !== "string" ||
          result.png.length > 8 * 1024 * 1024 ||
          !/^[A-Za-z0-9+/]+={0,2}$/.test(result.png)
        )
          throw Error("Invalid draft image");
        this.draftImage = `data:image/png;base64,${result.png}`;
        this.propertyPositions = result.positions || null;
        this.preview();
        this.el("preview-status").textContent =
          `Unsaved property preview · ${result.width} × ${result.height} · ${this.poseMode ? "frozen frame " + (this.model.pose_frame + 1) : "first animation frame"}`;
        const local = result.local_positions?.[layer.id];
        this.el("property-status").textContent =
          "Jinja and current render valid. No settings or files changed." +
          (this.poseMode
            ? ` Frozen frame ${this.model.pose_frame + 1}. `
            : "") +
          (local
            ? ` Resolved base anchor: ${local.left}%, ${local.top}% in the parent canvas/group (tracks may override it).`
            : result.local_positions
              ? " Selected object is hidden; hidden content may not be exercised."
              : "");
      }
    } catch (e) {
      this.el("property-status").textContent =
        `Not saved: ${e.message || e}. Edits retained.`;
      if (!save)
        this.el("preview-status").textContent =
          `Preview failed: ${e.message || e}. Edits retained; last image is unchanged.`;
    } finally {
      this.pending = false;
      this.form();
    }
    if (saved) await this.load();
  }
  canvasSelect(e) {
    if (
      !this.model?.ready ||
      this.model.stale ||
      this.pending ||
      this.yamlMode ||
      this.managerOpen ||
      this.structureMode ||
      this.transformGesture ||
      e.target.closest("button")
    )
      return;
    if (Date.now() < (this.suppressCanvasClickUntil || 0)) return;
    if (this.svgFloorplan) {
      this.floorplanSvgClick(e);
      return;
    }
    const rect = this.el("stage").getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const x = ((e.clientX - rect.left) * this.model.canvas.width) / rect.width,
      y = ((e.clientY - rect.top) * this.model.canvas.height) / rect.height;
    const candidates =
      this.el("nested-pick").checked || e.altKey
        ? this.allTreeNodes()
        : this.model.layers;
    const hit = [...candidates].reverse().find(
      (n) =>
        n.geometry &&
        (() => {
          if (n.geometry.clipped && !this.insideVisible(n.geometry, x, y))
            return false;
          const p = this.parentDelta(
            n.geometry,
            x - n.geometry.left,
            y - n.geometry.top,
          );
          return (
            p.x >= 0 &&
            p.y >= 0 &&
            p.x <= n.geometry.width &&
            p.y <= n.geometry.height
          );
        })(),
    );
    if (hit) this.selectLayer(hit.id);
  }
  insideVisible(geo, x, y) {
    const p = geo.visible_polygon;
    if (
      !Number.isFinite(x) ||
      !Number.isFinite(y) ||
      !Array.isArray(p) ||
      p.length < 3 ||
      p.length > 64 ||
      p.some(
        (v) => !Array.isArray(v) || v.length !== 2 || !v.every(Number.isFinite),
      )
    )
      return false;
    const area =
      p.reduce((sum, a, i) => {
        const b = p[(i + 1) % p.length];
        return sum + a[0] * b[1] - b[0] * a[1];
      }, 0) / 2;
    if (area < 1e-6) return false;
    return p.every((a, i) => {
      const b = p[(i + 1) % p.length];
      return (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) >= -1e-7;
    });
  }
  selectedEndpoint(layer) {
    if (!this.poseMode || !this.el("track-property").value) return null;
    return (
      layer?.track_endpoints?.[this.el("track-property").value]?.[
        this.el("track-endpoint").value
      ] || { supported: false, reason: "Selected object has no such track." }
    );
  }
  canTransformControl(layer, kind) {
    if (this.svgFloorplan) return false;
    const endpoint = this.selectedEndpoint(layer);
    if (endpoint)
      return (
        this.canTransform(layer) &&
        endpoint.supported &&
        endpoint.kind === kind &&
        (!this.propertyDirty ||
          this.canvasDraftGeometry?.geometry?.endpoint_key ===
            endpoint.property + ":" + endpoint.endpoint)
      );
    return (
      this.canTransform(layer) &&
      !(layer.template_control_blocked || {})[kind] &&
      (!this.poseMode || layer.pose_controls?.includes(kind))
    );
  }
  templateAdjusted(control, delta) {
    try {
      return adjustedTemplate(control, delta);
    } catch (error) {
      this.el("property-status").textContent =
        `Not adjusted: ${error.message || error}. Previous draft retained; use inspector.`;
      return null;
    }
  }
  templateControls(layer, fields, kind) {
    const keys =
      kind === "move"
        ? ["left", "top"]
        : [kind === "resize" ? "width" : "rotation"];
    const result = {};
    for (const key of keys) {
      const control = layer.template_controls?.[key];
      if (control)
        result[key] = currentTemplateControl(
          control,
          key === "rotation" ? fields.rotation : fields.layout?.[key],
        );
    }
    return result;
  }
  canTransform(layer) {
    if (this.poseMode)
      return (
        (!!layer?.pose_controls?.length ||
          !!this.selectedEndpoint(layer)?.supported) &&
        /^[0-9a-f]{64}$/.test(this.model?.geometry_revision || "")
      );
    return (
      !!layer?.transform_editable ||
      !!(
        layer?.snapshot_transform_editable &&
        /^[0-9a-f]{64}$/.test(this.model?.geometry_revision || "") &&
        Number.isInteger(this.model?.state_revision)
      )
    );
  }
  async freezePose() {
    if (this.svgFloorplan) return;
    if (
      this.pending ||
      this.keyframeGesture ||
      this.yamlMode ||
      this.managerOpen ||
      this.structureMode ||
      this.sourceData ||
      this.dirty ||
      this.propertyDirty ||
      this.transformGesture ||
      !this.model?.ready ||
      this.model.stale
    )
      return;
    const index = Number(this.el("pose-frame").value),
      entry = this.entryId;
    if (
      !Number.isInteger(index) ||
      index < 0 ||
      index >= (this.model.timeline?.count || 1)
    )
      return;
    const previous = {
      model: this.model,
      poseMode: this.poseMode,
      poseImage: this.poseImage,
      draftImage: this.draftImage,
    };
    this.pending = true;
    this.form();
    try {
      const result = await this.ws("preview_pose", {
        entry_id: entry,
        expected_revision: this.model.revision,
        expected_state_revision: this.model.state_revision,
        pose_frame: index,
      });
      if (entry !== this.entryId || !this.isConnected) return;
      if (
        typeof result.png !== "string" ||
        result.png.length > 8 * 1024 * 1024 ||
        !/^[A-Za-z0-9+/]+={0,2}$/.test(result.png) ||
        result.model?.pose_frame !== index ||
        !Array.isArray(result.model?.layers) ||
        !Array.isArray(result.model?.object_tree) ||
        !Number.isInteger(result.model?.state_revision) ||
        typeof result.model?.revision !== "string" ||
        !Number.isInteger(result.model?.timeline?.count) ||
        result.model.timeline.count < 1 ||
        result.model.timeline.count > 120 ||
        !Number.isFinite(result.model?.canvas?.width) ||
        !Number.isFinite(result.model?.canvas?.height) ||
        result.model.canvas.width <= 0 ||
        result.model.canvas.height <= 0 ||
        !/^[0-9a-f]{64}$/.test(result.model?.geometry_revision || "")
      )
        throw Error("Invalid frozen pose response");
      this.model = result.model;
      this.poseMode = true;
      this.propertyLayer = null;
      this.propertyGeometryGuard = null;
      this.poseImage = `data:image/png;base64,${result.png}`;
      this.draftImage = this.poseImage;
      this.draw();
      this.el("pose-status").textContent =
        `Frozen frame ${index + 1}/${this.model.timeline.count}; choose untracked geometry or an explicit track endpoint.`;
      this.el("preview-status").textContent =
        "Frozen animation pose · no files or helper output changed";
    } catch (e) {
      Object.assign(this, previous);
      this.el("pose-status").textContent =
        `Pose not changed: ${e.message || e}`;
    } finally {
      this.pending = false;
      this.form();
    }
  }
  async exitPose() {
    if (this.pending || !this.poseMode) return;
    if (
      this.unsaved() &&
      !confirm("Discard unsaved edits and exit frozen frame?")
    )
      return;
    await this.load();
  }
  drawTransform() {
    if (this.svgFloorplan) {
      this.el("stage").querySelector(".selection-box")?.remove();
      return;
    }

    this.el("stage").querySelector(".selection-box")?.remove();
    const layer = this.selectedObject(),
      saved = layer?.geometry;
    if (
      !saved ||
      (layer.nested && this.dirty) ||
      (this.propertyDirty && this.canvasDraftGeometry?.id !== layer.id) ||
      !this.el("markers").checked ||
      this.yamlMode ||
      this.managerOpen ||
      this.structureMode ||
      !this.model.ready ||
      this.model.stale
    )
      return;
    const geo =
      this.canvasDraftGeometry?.id === layer.id
        ? this.canvasDraftGeometry.geometry
        : saved;
    if (!this.parentBasis(geo)) return;
    if (
      geo.clipped &&
      !this.insideVisible(geo, ...(geo.visible_polygon?.[0] || []))
    )
      return;
    const moved = this.dirty && !layer.nested ? this.point(layer) : null;
    const box = document.createElement("div");
    box.className = "selection-box";
    const dx = moved
        ? ((moved.left - layer.left) * this.model.canvas.width) / 100
        : 0,
      dy = moved
        ? ((moved.top - layer.top) * this.model.canvas.height) / 100
        : 0;
    box.style.cssText = `position:absolute;pointer-events:none;border:1px dashed #1976d2;left:${(geo.left / this.model.canvas.width) * 100}%;top:${(geo.top / this.model.canvas.height) * 100}%;width:${(geo.width / this.model.canvas.width) * 100}%;height:${(geo.height / this.model.canvas.height) * 100}%;z-index:2`;
    box.style.transformOrigin = "0 0";
    box.style.transform = `rotate(${geo.parent_rotation || 0}deg)`;
    box.title = geo.clipped
      ? "Partially clipped object: full logical raster outline; the transform toolbar is based on the saved visible region. Preview/Save to refresh clipping."
      : "Measured unrotated raster box; rotation is clipped inside this box.";
    const stageRect = this.el("stage").getBoundingClientRect();
    let selection = box,
      clippedControls = null;
    if (geo.clipped) {
      selection = document.createElement("div");
      selection.className = "selection-box";
      selection.style.cssText =
        "position:absolute;inset:0;pointer-events:none;z-index:2";
      box.className = "clipped-outline";
      selection.append(box);
      if (stageRect.width >= 90 && stageRect.height >= 26) {
        const poly = geo.visible_polygon;
        const center = poly.reduce(
          (p, v) => ({
            x: p.x + v[0] / poly.length,
            y: p.y + v[1] / poly.length,
          }),
          { x: 0, y: 0 },
        );
        clippedControls = {
          x: Math.max(
            45,
            Math.min(
              stageRect.width - 45,
              (center.x / this.model.canvas.width) * stageRect.width,
            ),
          ),
          y: Math.max(
            13,
            Math.min(
              stageRect.height - 13,
              (center.y / this.model.canvas.height) * stageRect.height,
            ),
          ),
        };
      }
    }
    if (geo.parent_basis && stageRect.width && stageRect.height) {
      const [a, c, b, d] = geo.parent_basis;
      const ratio =
        stageRect.height /
        this.model.canvas.height /
        (stageRect.width / this.model.canvas.width);
      box.style.transform = `matrix(${a},${c * ratio},${b / ratio},${d},0,0)`;
    }
    const px = {
      left: (geo.left / this.model.canvas.width) * stageRect.width,
      top: (geo.top / this.model.canvas.height) * stageRect.height,
      width: (geo.width / this.model.canvas.width) * stageRect.width,
      height: (geo.height / this.model.canvas.height) * stageRect.height,
    };
    let gripPad = null;
    if (
      layer.nested &&
      !geo.parent_rotation &&
      !geo.parent_basis &&
      !geo.clipped &&
      (px.width < 64 || px.height < 48) &&
      stageRect.width >= 90 &&
      stageRect.height >= 74
    ) {
      const width = Math.min(Math.max(px.width, 64), stageRect.width - 26);
      const height = Math.min(Math.max(px.height, 48), stageRect.height - 26);
      const left = Math.max(
        13,
        Math.min(
          px.left + px.width / 2 - width / 2,
          stageRect.width - 13 - width,
        ),
      );
      const top = Math.max(
        13,
        Math.min(
          px.top + px.height / 2 - height / 2,
          stageRect.height - 13 - height,
        ),
      );
      gripPad = { left, top, width, height };
      box.title +=
        " Controls are spaced out for a small object; the dashed box is its actual raster size.";
    }
    if (
      this.canTransform(layer) &&
      !this.pending &&
      !this.dirty &&
      (!this.propertyDirty || this.canvasDraftGeometry?.id === layer.id)
    )
      for (const kind of (geo.clipped && !clippedControls
        ? []
        : [
            ...(layer.nested ||
            (this.poseMode && layer.pose_controls?.includes("move")) ||
            this.selectedEndpoint(layer)?.kind === "move" ||
            layer.template_controls?.left ||
            layer.template_controls?.top
              ? ["move"]
              : []),
            "resize",
            "rotate",
          ]
      ).filter((kind) => this.canTransformControl(layer, kind))) {
        const b = document.createElement("button");
        b.dataset.transform = kind;
        b.setAttribute(
          "aria-label",
          `${kind === "resize" ? "Resize" : kind === "move" ? "Move" : "Rotate"} ${layer.id}`,
        );
        b.title =
          kind === "move"
            ? "Move in parent-local coordinates; Shift snaps to 10 local pixels"
            : kind === "resize"
              ? "Resize proportionally; Shift snaps to 10 local pixels"
              : "Rotate inside the local raster box; Shift snaps to 15°";
        b.textContent = kind === "resize" ? "↘" : kind === "move" ? "✥" : "↻";
        b.style.cssText = `position:absolute;pointer-events:auto;touch-action:none;padding:0;min-height:26px;width:26px;height:26px;border-radius:50%;background:#1976d2;color:white;${kind === "move" ? "left:-13px;top:-13px" : `right:-13px;${kind === "resize" ? "bottom:-13px" : "top:-13px"}`}`;
        if (gripPad) {
          const x =
            kind === "move" ? gripPad.left : gripPad.left + gripPad.width;
          const y =
            kind === "resize" ? gripPad.top + gripPad.height : gripPad.top;
          b.style.left = `${x - px.left - 13}px`;
          b.style.top = `${y - px.top - 13}px`;
          b.style.right = b.style.bottom = "auto";
        }
        if (geo.clipped) {
          const index = ["move", "resize", "rotate"].indexOf(kind);
          b.style.left = `${clippedControls.x + (index - 1) * 32 - 13}px`;
          b.style.top = `${clippedControls.y - 13}px`;
          b.style.right = b.style.bottom = "auto";
          b.title =
            "Partially clipped object: controls use the full local raster, not the crop. Toolbar is anchored to the saved visible region; Preview/Save refresh clipping.";
        }
        b.onkeydown = (e) => {
          if (
            ["ArrowLeft", "ArrowRight", "ArrowUp", "ArrowDown"].includes(e.key)
          ) {
            e.stopPropagation();
            e.preventDefault();
          }
        };
        b.onclick = (e) => {
          if (e.detail === 0 && !this.transformGesture) {
            this.el("property-inspector").open = true;
            const field = this.el(
              kind === "resize"
                ? "property-width"
                : kind === "move"
                  ? "property-left"
                  : "property-rotation",
            );
            field.closest("details").open = true;
            field.focus();
            this.el("property-status").textContent =
              "Keyboard transform editing: change this inspector field, then Preview/Save properties.";
          }
        };
        (geo.clipped ? selection : box).append(b);
      }
    this.el("stage").append(selection);
  }
  beginTransform(e) {
    const kind = e.target.closest("[data-transform]")?.dataset.transform;
    if (!kind) return false;
    e.preventDefault();
    const layer = this.selectedObject();
    if (
      this.pending ||
      this.pathCanvasDirty ||
      this.keyframeGesture ||
      this.drag ||
      this.transformGesture ||
      this.dirty ||
      this.sourceData ||
      this.managerOpen ||
      !this.model?.ready ||
      this.model.stale ||
      this.structureMode ||
      !this.canTransformControl(layer, kind) ||
      (kind === "move" &&
        !layer.nested &&
        !(this.poseMode && layer.pose_controls?.includes("move")) &&
        this.selectedEndpoint(layer)?.kind !== "move" &&
        !layer.template_controls?.left &&
        !layer.template_controls?.top) ||
      (this.propertyDirty && this.canvasDraftGeometry?.id !== layer.id) ||
      e.button > 0 ||
      e.isPrimary === false
    )
      return true;
    let controls;
    try {
      controls = this.selectedEndpoint(layer)
        ? {}
        : this.templateControls(
            layer,
            patchFields(this.propertyBaseFields, this.readPropertyPatch()),
            kind,
          );
    } catch (error) {
      this.el("property-status").textContent = String(error.message || error);
      return true;
    }
    const endpoint = this.selectedEndpoint(layer);
    let endpointControl = null;
    if (endpoint?.template) {
      try {
        const fields = patchFields(
          this.propertyBaseFields,
          this.readPropertyPatch(),
        );
        endpointControl = currentTemplateControl(
          endpoint.template,
          fields.animate?.[endpoint.property]?.[endpoint.endpoint],
        );
      } catch (error) {
        this.el("property-status").textContent =
          `Not adjusted: ${error.message || error}. Previous draft retained.`;
        return true;
      }
    }
    if (
      endpoint &&
      !confirm(
        `Adjust ${endpoint.property}.${endpoint.endpoint} using frozen frame ${this.model.pose_frame + 1}? This changes the animation endpoint, not a keyframe.${endpointControl ? " Original Jinja stays live; width scales proportionally, position/rotation gain offsets." : ""} The other endpoint stays unchanged. Preview/Save required.`,
      )
    )
      return true;
    if (
      Object.keys(controls).length &&
      !confirm(
        `Adjust templated ${Object.keys(controls).join(", ")} while preserving the original Jinja expression? Movement/rotation add offsets; resizing applies a factor. This creates a helper override, not a source edit. Preview/Save still required.`,
      )
    )
      return true;
    const geometry = structuredClone(
      this.canvasDraftGeometry?.geometry || layer.geometry,
    );
    if (
      geometry.clipped &&
      !this.insideVisible(geometry, ...(geometry.visible_polygon?.[0] || []))
    )
      return true;
    const rect = this.el("stage").getBoundingClientRect();
    if (!rect.width || !rect.height) return true;
    clearTimeout(this.previewTimer);
    const point = this.transformPoint(e),
      offset = this.sceneDelta(
        geometry,
        geometry.width / 2,
        geometry.height / 2,
      ),
      center = { x: geometry.left + offset.x, y: geometry.top + offset.y };
    if (!Number.isFinite(center.x) || !Number.isFinite(center.y)) return true;
    const basis = this.parentBasis(geometry),
      det = basis[0] * basis[3] - basis[1] * basis[2];
    const pixelNoise =
      0.01 *
      Math.max(
        this.model.canvas.width / rect.width,
        this.model.canvas.height / rect.height,
      );
    this.transformGesture = {
      trackEdit: endpoint
        ? {
            ...endpoint,
            template: endpointControl,
            value:
              geometry.endpoint_key ===
              endpoint.property + ":" + endpoint.endpoint
                ? geometry.endpoint_value
                : endpoint.value,
          }
        : null,
      controls,
      previousGuard: this.propertyGeometryGuard || null,
      guard:
        typeof this.model.geometry_revision === "string"
          ? {
              expected_geometry_revision: this.model.geometry_revision,
              expected_state_revision: this.model.state_revision,
              ...(!this.poseMode && layer.canvas_revision
                ? { expected_object_revision: layer.canvas_revision }
                : {}),
              ...(this.poseMode ? { pose_frame: this.model.pose_frame } : {}),
            }
          : null,
      noise: {
        left: (pixelNoise * (Math.abs(basis[3]) + Math.abs(basis[2]))) / det,
        top: (pixelNoise * (Math.abs(basis[1]) + Math.abs(basis[0]))) / det,
      },
      kind,
      pointer: e.pointerId,
      id: layer.id,
      geometry,
      point,
      center,
      fields: patchFields(this.propertyBaseFields, this.readPropertyPatch()),
      patch: this.el("property-patch").value,
      dirty: this.propertyDirty,
      previewImage: this.draftImage,
      draft: this.canvasDraftGeometry
        ? structuredClone(this.canvasDraftGeometry)
        : null,
    };
    this.el("property-inspector").open = true;
    this.el("stage").setPointerCapture?.(e.pointerId);
    this.form();
    return true;
  }
  parentBasis(geo) {
    if (geo.parent_basis !== undefined) {
      const b = geo.parent_basis;
      return Array.isArray(b) &&
        b.length === 4 &&
        b.every(Number.isFinite) &&
        b[0] * b[3] - b[1] * b[2] > 1e-4
        ? b
        : null;
    }
    const angle = ((geo.parent_rotation || 0) * Math.PI) / 180;
    const snap = (v) =>
      Math.abs(v - Math.round(v)) < 1e-12 ? Math.round(v) : v;
    const c = snap(Math.cos(angle)),
      s = snap(Math.sin(angle));
    return [c, s, -s, c];
  }
  parentDelta(geo, x, y) {
    const b = this.parentBasis(geo);
    if (!b) return { x: NaN, y: NaN };
    const det = b[0] * b[3] - b[1] * b[2];
    return { x: (b[3] * x - b[2] * y) / det, y: (-b[1] * x + b[0] * y) / det };
  }
  sceneDelta(geo, x, y) {
    const b = this.parentBasis(geo);
    return b
      ? { x: b[0] * x + b[2] * y, y: b[1] * x + b[3] * y }
      : { x: NaN, y: NaN };
  }
  transformPoint(e) {
    const r = this.el("stage").getBoundingClientRect();
    return {
      x: ((e.clientX - r.left) * this.model.canvas.width) / r.width,
      y: ((e.clientY - r.top) * this.model.canvas.height) / r.height,
    };
  }
  transformMove(e) {
    const drag = this.transformGesture;
    if (!drag || drag.pointer !== e.pointerId) return;
    const p = this.transformPoint(e);
    if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) return;
    const geo = structuredClone(drag.geometry),
      layer = this.selectedObject();
    let patch = JSON.parse(drag.patch);
    patch.fields ||= {};
    if (
      !drag.trackEdit &&
      !layer.nested &&
      !layer.template_controls?.left &&
      !layer.template_controls?.top &&
      Object.hasOwn(this.model.overrides || {}, layer.id)
    ) {
      const pos = this.point(layer);
      patch.left = `${pos.left}%`;
      patch.top = `${pos.top}%`;
    }
    const sx = geo.scale_x || 1,
      sy = geo.scale_y || 1;
    const localDelta = this.parentDelta(
      geo,
      p.x - drag.point.x,
      p.y - drag.point.y,
    );
    if (drag.kind === "move") {
      const space = layer.coordinate_space;
      let changed = false;
      for (const [axis, dimension, scale, delta] of [
        ["left", "width", sx, localDelta.x],
        ["top", "height", sy, localDelta.y],
      ]) {
        if (drag.trackEdit && axis !== drag.trackEdit.property) continue;
        if (Math.abs(delta) < Math.max(1e-9, drag.noise?.[axis] || 0)) continue;
        const initial = drag.geometry["anchor_" + axis];
        if (!Number.isFinite(initial)) return;
        let local = initial + delta / scale;
        if (e.shiftKey) local = Math.round(local / 10) * 10;
        local = Math.max(0, Math.min(space[dimension], local));
        if (local === initial) continue;
        changed = true;
        const target = drag.controls[axis]
          ? this.templateAdjusted(drag.controls[axis], {
              pixels: local - initial,
              percent: ((local - initial) / space[dimension]) * 100,
            })
          : `${(local / space[dimension]) * 100}%`;
        if (target === null) return;
        patch[axis] = target;
        const shifted = this.sceneDelta(
          geo,
          axis === "left" ? (local - initial) * scale : 0,
          axis === "top" ? (local - initial) * scale : 0,
        );
        geo.left += shifted.x;
        geo.top += shifted.y;
        if (geo.visible_polygon)
          geo.visible_polygon = geo.visible_polygon.map(([x, y]) => [
            x + shifted.x,
            y + shifted.y,
          ]);
        geo["anchor_" + axis] = local;
      }
      if (!changed) {
        this.el("property-patch").value = drag.patch;
        this.propertyDirty = drag.dirty;
        this.propertyGeometryGuard = drag.previousGuard;
        this.canvasDraftGeometry = drag.draft;
        this.syncPropertyControls();
        this.form();
        return;
      }
    } else if (drag.kind === "resize") {
      const centered =
        (drag.fields.layout.anchor || layer.anchor) !== "top_left";
      const oldWidth = geo.width / sx,
        oldHeight = geo.height / sy;
      // Use a canonical raster corner: small-object grips may be padded away
      // from the real box, but dragging right/down must still enlarge it.
      const v = {
        x: oldWidth / (centered ? 2 : 1),
        y: oldHeight / (centered ? 2 : 1),
      };
      const w = {
        x: v.x + localDelta.x / sx,
        y: v.y + localDelta.y / sy,
      };
      const denominator = v.x * v.x + v.y * v.y;
      if (!denominator) return;
      let width = Math.max(
        1,
        Math.min(4096, (oldWidth * (v.x * w.x + v.y * w.y)) / denominator),
      );
      if (e.shiftKey) width = Math.max(1, Math.round(width / 10) * 10);
      width = Math.max(
        1,
        Math.floor(
          1e-9 +
            Math.min(
              width,
              (4096 * oldWidth) / oldHeight,
              Math.sqrt((16000000 * oldWidth) / oldHeight),
            ),
        ),
      );
      geo.height = ((oldHeight * width) / oldWidth) * sy;
      geo.width = width * sx;
      if (centered) {
        const offset = this.sceneDelta(geo, geo.width / 2, geo.height / 2);
        geo.left = drag.center.x - offset.x;
        geo.top = drag.center.y - offset.y;
      }
      if (drag.controls.width && Math.abs(width - oldWidth) < 1e-9) {
        this.restoreTemplateNoop(drag);
        return;
      }
      const target = drag.controls.width
        ? this.templateAdjusted(drag.controls.width, {
            factor: width / drag.controls.width.resolved_pixels,
          })
        : width;
      if (target === null) return;
      setField(patch.fields, ["layout", "width"], target);
    } else {
      const now = this.parentDelta(
          geo,
          p.x - drag.center.x,
          p.y - drag.center.y,
        ),
        initial = this.parentDelta(
          geo,
          drag.point.x - drag.center.x,
          drag.point.y - drag.center.y,
        );
      let angle =
        geo.rotation +
        ((Math.atan2(now.y / sy, now.x / sx) -
          Math.atan2(initial.y / sy, initial.x / sx)) *
          180) /
          Math.PI;
      if (e.shiftKey) angle = Math.round(angle / 15) * 15;
      geo.rotation = ((angle % 360) + 360) % 360;
      if (
        drag.controls.rotation &&
        Math.abs(geo.rotation - drag.geometry.rotation) < 1e-9
      ) {
        this.restoreTemplateNoop(drag);
        return;
      }
      const target = drag.controls.rotation
        ? this.templateAdjusted(drag.controls.rotation, {
            pixels: geo.rotation - drag.geometry.rotation,
          })
        : geo.rotation;
      if (target === null) return;
      patch.fields.rotation = target;
    }
    if (drag.trackEdit) {
      const edit = drag.trackEdit;
      const delta =
        edit.property === "left"
          ? geo.anchor_left - drag.geometry.anchor_left
          : edit.property === "top"
            ? geo.anchor_top - drag.geometry.anchor_top
            : edit.property === "width"
              ? (geo.width - drag.geometry.width) / (geo.scale_x || 1)
              : ((geo.rotation - drag.geometry.rotation + 540) % 360) - 180;
      if (Math.abs(delta) < 1e-9) {
        this.restoreTemplateNoop(drag);
        return;
      }
      const value = edit.value + delta / edit.weight;
      if (
        !Number.isFinite(value) ||
        Math.abs(value) > 1e6 ||
        (edit.property === "width" && (value <= 0 || value > 4096))
      ) {
        this.el("property-status").textContent =
          "Endpoint outside limits; previous draft retained.";
        return;
      }
      patch = JSON.parse(drag.patch);
      patch.fields ||= {};
      patch.fields.animate ||= {};
      patch.fields.animate[edit.property] ||= {};
      const target = edit.template
        ? this.templateAdjusted(
            edit.template,
            edit.property === "width"
              ? { factor: value / edit.template.resolved_pixels }
              : {
                  pixels: delta / edit.weight,
                  percent: (delta / edit.weight / edit.size) * 100,
                },
          )
        : edit.percent
          ? `${(value / edit.size) * 100}%`
          : value;
      if (target === null) return;
      patch.fields.animate[edit.property][edit.endpoint] = target;
      geo.endpoint_key = edit.property + ":" + edit.endpoint;
      geo.endpoint_value = value;
    }
    this.propertyGeometryGuard = drag.guard;
    this.canvasDraftGeometry = { id: drag.id, geometry: geo };
    this.el("property-patch").value = JSON.stringify(patch, null, 2);
    this.propertyEdited("property-patch");
  }
  restoreTemplateNoop(drag) {
    this.el("property-patch").value = drag.patch;
    this.propertyDirty = drag.dirty;
    this.propertyGeometryGuard = drag.previousGuard;
    this.canvasDraftGeometry = drag.draft;
    this.syncPropertyControls();
    this.form();
  }
  endTransform(e) {
    if (this.transformGesture?.pointer !== e.pointerId) return;
    this.transformGesture = null;
    this.suppressCanvasClickUntil = Date.now() + 200;
    this.form();
    this.schedulePreview();
    this.el("property-status").textContent =
      "Unsaved canvas transform. Preview and Save properties apply it; YAML stays unchanged.";
  }
  cancelTransform() {
    const drag = this.transformGesture;
    if (!drag) return;
    this.transformGesture = null;
    this.el("property-patch").value = drag.patch;
    this.propertyDirty = drag.dirty;
    this.propertyGeometryGuard = drag.previousGuard;
    this.canvasDraftGeometry = drag.draft;
    this.draftImage = drag.previewImage;
    this.preview();
    this.propertyErrors = {};
    this.syncPropertyControls();
    this.form();
  }
  showAssetUsage(usage) {
    this.assetUsage = usage || null;
    const panel = this.el("asset-usage-report");
    panel.hidden = true;
    this.el("asset-usage-layers").replaceChildren();
    this.el("asset-usage-locations").replaceChildren();
    if (!usage) return;
    if (
      !Array.isArray(usage.layers) ||
      !Array.isArray(usage.locations) ||
      usage.layers.length + usage.locations.length > 128 ||
      !Array.isArray(usage.warnings) ||
      usage.warnings.length > 128 ||
      !usage.warnings.every((w) => typeof w === "string") ||
      !Number.isInteger(usage.dynamic_fields) ||
      usage.dynamic_fields < 0 ||
      !usage.layers.every(
        (r) =>
          typeof r.id === "string" &&
          typeof r.field === "string" &&
          ["definition", "resolved"].includes(r.kind),
      ) ||
      !usage.locations.every(
        (r) =>
          typeof r.filename === "string" &&
          Number.isInteger(r.line) &&
          r.line > 0,
      )
    )
      throw Error("Invalid asset usage report");
    const append = (id, text, target, kind) => {
      const li = document.createElement("li");
      li.textContent = text;
      const button = document.createElement("button");
      button.textContent =
        kind === "source" ? "Open YAML location" : "Select layer";
      button.setAttribute(
        "aria-label",
        kind === "source"
          ? `Open asset reference ${target.filename}:${target.line}`
          : `Select asset reference ${target.id}`,
      );
      button.disabled =
        this.pending ||
        usage.scene_revision !== this.model?.revision ||
        typeof usage.settings_revision !== "string" ||
        typeof usage.source_revision !== "string";
      button.onclick = () => this.navigateAssetReference(usage, target, kind);
      li.append(button);
      this.el(id).append(li);
    };
    for (const r of usage.layers)
      append(
        "asset-usage-layers",
        `${r.id} · ${r.field} · ${r.kind === "definition" ? "loaded definition" : "published resolved path"}`,
        r,
        "layer",
      );
    for (const r of usage.locations)
      append(
        "asset-usage-locations",
        `${r.filename}:${r.line}${r.column ? ":" + r.column : ""} · YAML scalar mention`,
        r,
        "source",
      );
    this.el("asset-usage-summary").textContent =
      `${usage.layers.length} matching layer fields; ${usage.locations.length} scalar locations; ${usage.dynamic_fields} dynamic path fields in loaded definitions. ${usage.snapshot_current ? "Published snapshot was current at capture." : "Snapshot unavailable/stale: resolved matches may be from the last successful render."}`;
    this.el("asset-usage-warnings").textContent =
      (usage.truncated ? "Results truncated by scan/report limits. " : "") +
      usage.warnings.join(" ") +
      " Zero matches does not prove unused. References are never rewritten.";
    panel.hidden = false;
  }
  async navigateAssetReference(usage, target, kind) {
    const status = this.el("asset-manage-status");
    if (
      this.pending ||
      this.assetBusy ||
      !this.structureMode ||
      !this.assetOpen ||
      this.poseMode ||
      this.assetUsage !== usage ||
      this.assetInspection?.usage !== usage
    )
      return;
    if (
      this.drag ||
      this.transformGesture ||
      this.treeDragId ||
      this.paneDrag
    ) {
      status.textContent =
        "Finish or cancel the active gesture before navigating. Edits retained.";
      return;
    }
    if (this.unsaved()) {
      status.textContent =
        "Save or explicitly discard drafts before navigating. Edits retained.";
      return;
    }
    if (
      usage.scene_revision !== this.model?.revision ||
      typeof usage.source_revision !== "string" ||
      typeof usage.settings_revision !== "string" ||
      !["layer", "source"].includes(kind) ||
      !(kind === "source" ? usage.locations : usage.layers).includes(target)
    ) {
      status.textContent =
        "Reference context changed; inspect again before navigating.";
      return;
    }
    const entry = this.entryId,
      epoch = this.structureEpoch;
    const current = () =>
      this.isConnected &&
      this.entryId === entry &&
      this.structureEpoch === epoch &&
      this.structureMode &&
      this.assetOpen &&
      this.assetUsage === usage &&
      this.assetInspection?.usage === usage &&
      !this.unsaved();
    this.pending = true;
    this.form();
    let switched = false;
    try {
      let data;
      if (kind === "source") {
        data = await this.ws("sources", { entry_id: entry });
        if (!current()) return;
        if (
          data.source_revision !== usage.source_revision ||
          data.settings_revision !== usage.settings_revision
        )
          throw Error("YAML/settings changed; inspect again");
        if (
          !data.files ||
          !Object.hasOwn(data.files, target.filename) ||
          typeof data.files[target.filename] !== "string" ||
          !Number.isInteger(target.line) ||
          target.line < 1 ||
          target.line > data.files[target.filename].split(/\r\n|\r|\n/).length
        )
          throw Error("Source location unavailable; inspect again");
      }
      const fresh = await this.ws("get", { entry_id: entry });
      if (!current()) return;
      if (
        fresh.revision !== usage.scene_revision ||
        !Array.isArray(fresh.layers) ||
        !Array.isArray(fresh.object_tree)
      )
        throw Error("Scene/settings changed; inspect again");
      if (kind === "layer") {
        const queue = [...fresh.object_tree];
        let found = false,
          count = 0;
        while (queue.length) {
          const node = queue.pop();
          if (
            ++count > 128 ||
            typeof node?.id !== "string" ||
            (node.children && !Array.isArray(node.children))
          )
            throw Error("Invalid object tree");
          if (node.id === target.id) found = true;
          queue.push(...(node.children || []));
        }
        if (!found)
          throw Error("Referenced layer no longer exists; inspect again");
      }
      // No drafts exist: leave structural mode only after both fresh reads validate.
      this.closeStructure(true);
      this.model = fresh;
      this.draw();
      switched = true;
      if (kind === "source") {
        this.installSources(data);
        this.sourceTargets = [{ ...target, label: "Asset scalar mention" }];
        this.el("source-location").replaceChildren();
        const option = document.createElement("option");
        option.value = "0";
        option.textContent = `${target.filename}:${target.line} · asset scalar mention`;
        this.el("source-location").append(option);
        this.el("source-targets").hidden = false;
        this.el("source-location-note").textContent =
          "Inspected YAML scalar mention, not proof of active use. Includes/components can be shared. No edits applied.";
        this.pending = false;
        this.form();
        await this.revealSource();
      } else {
        this.pending = false;
        this.selectLayer(target.id);
        this.revealSelected();
        this.status(
          `Selected ${target.id} from asset references. No edits applied.`,
        );
      }
    } catch (error) {
      const message = `Navigation refused: ${error.message || error}. No edits applied; drafts retained.`;
      if (switched) this.status(message);
      else status.textContent = message;
    } finally {
      this.pending = false;
      this.form();
    }
  }
  async listTrash() {
    if (this.built) this.showAssetUsage(null);
    if (
      this.pending ||
      this.assetBusy ||
      !this.structureMode ||
      !this.assetOpen ||
      this.el("asset-root").value !== "scene_assets"
    )
      return;
    const entry = this.entryId,
      epoch = this.structureEpoch,
      folder = this.el("asset-folder").value;
    this.assetInspection = null;
    this.el("asset-archive").replaceChildren();
    this.pending = true;
    this.form();
    try {
      const result = await this.ws("trash_assets", {
        entry_id: entry,
        asset_root: "scene_assets",
        asset_folder: folder,
        expected_revision: this.model.revision,
      });
      if (
        !this.isConnected ||
        entry !== this.entryId ||
        epoch !== this.structureEpoch ||
        !this.assetOpen ||
        folder !== this.el("asset-folder").value
      )
        return;
      if (
        !Array.isArray(result.items) ||
        result.items.length > 64 ||
        !result.items.every(
          (r) =>
            typeof r.name === "string" &&
            /^[0-9a-f]{32}-[a-z0-9][a-z0-9_-]{0,63}\.(png|jpe?g|webp|svg)$/i.test(
              r.archive,
            ) &&
            Number.isInteger(r.bytes) &&
            r.bytes > 0,
        )
      )
        throw Error("Invalid trash listing");
      for (const item of result.items) {
        const o = document.createElement("option");
        o.value = item.archive;
        o.textContent = `${item.name} · ${item.bytes} bytes · ${item.archive.slice(0, 8)}`;
        this.el("asset-archive").append(o);
      }
      this.el("asset-manage-status").textContent =
        `${result.items.length} archived files. Select and inspect before restoring. No files changed.`;
    } catch (error) {
      this.el("asset-manage-status").textContent =
        `Could not list trash: ${error.message || error}. No automatic retry.`;
    } finally {
      this.pending = false;
      this.form();
    }
  }
  async refactorAsset(apply) {
    const status = this.el("asset-manage-status");
    if (
      this.pending ||
      this.assetBusy ||
      !this.structureMode ||
      !this.assetOpen ||
      this.unsaved() ||
      this.el("asset-root").value !== "scene_assets" ||
      !this.assetInspection
    )
      return;
    const entry = this.entryId,
      epoch = this.structureEpoch,
      name = this.el("asset-manage-name").value,
      folder = this.el("asset-folder").value,
      target = this.el("asset-target").value;
    const context = JSON.stringify([
      entry,
      epoch,
      folder,
      name,
      this.model.revision,
      false,
    ]);
    if (this.assetInspection.context !== context) {
      status.textContent = "Inspect current asset first.";
      return;
    }
    const binding = JSON.stringify([
      context,
      target,
      this.assetInspection.asset_revision,
      this.el("refactor-global").checked,
      this.el("refactor-extended").checked,
    ]);
    if (apply && this.assetRefactorPlan?.binding !== binding) {
      status.textContent = "Preview this exact refactor again.";
      return;
    }
    if (
      apply &&
      !confirm(
        "Copy this asset to the new name and rewrite the listed YAML/include references now? Backups are retained; original asset remains for unresolved paths. Review variable/default candidates carefully. Computed names and saved overrides are NOT rewritten. This writes files immediately and discarding editor drafts cannot undo it.",
      )
    )
      return;
    this.pending = true;
    this.form();
    try {
      const result = await this.ws(
        apply ? "refactor_asset_apply" : "refactor_asset_plan",
        {
          entry_id: entry,
          expected_revision: this.model.revision,
          asset_root: "scene_assets",
          asset_folder: folder,
          asset_name: name,
          asset_target: target,
          asset_revision: this.assetInspection.asset_revision,
          refactor_global: this.el("refactor-global").checked,
          extended_refs: this.el("refactor-extended").checked,
          ...(apply
            ? {
                confirm_asset: true,
                refactor_token: this.assetRefactorPlan.token,
              }
            : {}),
        },
      );
      if (
        entry !== this.entryId ||
        epoch !== this.structureEpoch ||
        !this.assetOpen
      )
        return;
      if (apply) {
        if (result.applied !== true || result.original_retained !== true)
          throw Error("Uncertain refactor result; inspect files manually");
        this.assetRefactorPlan = null;
        this.assetInspection = null;
        await this.load();
        this.status(
          `Refactored ${result.references_updated} reviewed references. Original asset retained; YAML backups created. Computed references and saved overrides unchanged.`,
        );
      } else {
        if (
          !/^[0-9a-f]{64}$/.test(result.token) ||
          !Array.isArray(result.changes) ||
          result.changes.length > 256 ||
          result.original_retained !== true
        )
          throw Error("Invalid refactor plan");
        this.assetRefactorPlan = { ...result, binding };
        this.el("asset-refactor-preview").textContent =
          result.scope +
          "\n" +
          result.changes
            .map(
              (row) =>
                `${row.filename}:${row.line}  ${row.old} → ${row.new}${row.kind ? " [" + row.kind + "]" : ""}`,
            )
            .join("\n") +
          `\nUnresolved/dynamic mentions: ${result.unresolved}. Original asset kept.`;
        status.textContent =
          "Plan only; no files changed. Review every listed reference before Apply.";
      }
    } catch (error) {
      this.assetRefactorPlan = null;
      status.textContent =
        String(error.message || error) +
        " No automatic retry; inspect backups/files after an apply failure.";
    } finally {
      this.pending = false;
      this.form();
    }
  }
  async manageAsset(action) {
    if (
      this.pending ||
      this.assetBusy ||
      !this.structureMode ||
      !this.assetOpen ||
      this.el("asset-root").value !== "scene_assets"
    )
      return;
    const archived = ["inspect_trash_asset", "restore_asset"].includes(action),
      inspecting = ["inspect_asset", "inspect_trash_asset"].includes(action);
    const status = this.el("asset-manage-status"),
      name = this.el(archived ? "asset-archive" : "asset-manage-name").value,
      folder = this.el("asset-folder").value,
      entry = this.entryId,
      epoch = this.structureEpoch;
    const context = JSON.stringify([
      entry,
      epoch,
      folder,
      name,
      this.model.revision,
      archived,
    ]);
    const inspected = this.assetInspection;
    if (!inspecting && (!inspected || inspected.context !== context)) {
      status.textContent = "Inspect this asset again before changing files.";
      return;
    }
    const target = this.el("asset-target").value;
    if (
      !inspecting &&
      !confirm(
        `${action === "restore_asset" ? "Restore to " + target : action === "trash_asset" ? "Move to private trash" : "Rename to " + target}: assets/${folder}/${archived ? ".image-compositor-trash/" : ""}${name}? ${inspected.reference_hints} current-helper reference hints. Other scenes and Jinja may also reference it. References will NOT be updated and renders may fail. This changes files immediately; discarding drafts cannot undo it.`,
      )
    )
      return;
    this.showAssetUsage(null);
    this.pending = true;
    this.form();
    try {
      const result = await this.ws(action, {
        entry_id: entry,
        expected_revision: this.model.revision,
        asset_root: "scene_assets",
        asset_folder: folder,
        ...(archived ? { asset_archive: name } : { asset_name: name }),
        ...(!inspecting
          ? {
              asset_revision: inspected.asset_revision,
              asset_target: target,
              confirm_asset: true,
            }
          : {}),
      });
      if (
        !this.isConnected ||
        entry !== this.entryId ||
        epoch !== this.structureEpoch ||
        !this.assetOpen
      )
        return;
      if (inspecting) {
        if (
          !/^[0-9a-f]{64}$/.test(result.asset_revision) ||
          !Number.isInteger(result.reference_hints) ||
          result.reference_hints < 0
        )
          throw Error("Invalid asset inspection");
        this.showAssetUsage(result.usage);
        this.assetInspection = { ...result, context };
        if (archived) {
          if (typeof result.original_name !== "string")
            throw Error("Invalid archive inspection");
          this.el("asset-target").value = result.original_name;
        }
        status.textContent = `${result.bytes} bytes; ${result.reference_hints} current-helper reference hints. Other scenes/Jinja may reference it. No files changed.`;
      } else {
        this.assetInspection = null;
        if (
          result.moved !== true ||
          typeof result.target !== "string" ||
          result.references_rewritten !== false
        )
          throw Error("Uncertain asset result; inspect files manually");
        status.textContent = `File moved to ${result.target}. References were NOT updated. Inspect files manually before any retry.`;
        this.el("asset-archive").replaceChildren();
        this.assetItems = [];
        this.drawAssets();
      }
    } catch (error) {
      this.assetInspection = null;
      status.textContent = `Not confirmed: ${error.message || error}. Inspect files before retrying; no automatic retry.`;
    } finally {
      this.pending = false;
      this.form();
    }
  }
  readAssetFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onerror = () => reject(new Error("Could not read selected file"));
      reader.onload = () => resolve(String(reader.result).split(",")[1]);
      reader.readAsDataURL(file);
    });
  }
  async uploadAsset() {
    if (
      this.pending ||
      this.assetBusy ||
      !this.structureMode ||
      !this.assetOpen ||
      this.el("asset-root").value !== "scene_assets"
    )
      return;
    const file = this.el("asset-upload-file").files?.[0],
      name = this.el("asset-upload-name").value;
    const status = this.el("asset-upload-status");
    if (!file || file.size < 1 || file.size > 2 * 1024 * 1024) {
      status.textContent = "Choose a nonempty file up to 2 MiB.";
      return;
    }
    if (!/^[a-z0-9][a-z0-9_-]{0,63}\.(png|jpe?g|webp|svg)$/i.test(name)) {
      status.textContent =
        "Use a simple filename with a supported extension (no spaces/path).";
      return;
    }
    const folder = this.el("asset-folder").value,
      entry = this.entryId,
      epoch = this.structureEpoch;
    if (
      !confirm(
        `Upload ${name} into this scene's assets/${folder}? This writes a new file immediately and never overwrites. Discarding scene drafts will not remove it; existing references may use it on refresh. No object is automatically added.`,
      )
    )
      return;
    this.assetUploading = this.pending = true;
    this.form();
    status.textContent = "Validating and uploading…";
    try {
      const data = await this.readAssetFile(file);
      if (
        !this.isConnected ||
        !this.structureMode ||
        !this.assetOpen ||
        entry !== this.entryId ||
        epoch !== this.structureEpoch
      )
        return;
      const result = await this.ws("upload_asset", {
        entry_id: entry,
        expected_revision: this.structureOriginal?.revision,
        asset_name: name,
        asset_folder: folder,
        asset_data: data,
      });
      if (
        !this.isConnected ||
        entry !== this.entryId ||
        epoch !== this.structureEpoch
      )
        return;
      status.textContent = `Uploaded ${result.source} (${result.bytes} bytes, ${result.width} × ${result.height}). File remains independently of scene drafts. ${result.settings_changed ? "Helper settings changed; reopen object editing." : "List this folder to select it, then Build/Preview/Save the object separately."}`;
      this.el("asset-upload-file").value = "";
    } catch (e) {
      if (this.isConnected && entry === this.entryId)
        status.textContent = `Upload did not complete: ${e.message || e}. List the folder before retrying; no object was added.`;
    } finally {
      this.assetUploading = this.pending = false;
      if (this.isConnected) this.form();
    }
  }
  closeAssets() {
    if (this.built) this.showAssetUsage(null);
    this.assetInspection = null;
    if (this.built) this.el("asset-archive").replaceChildren();
    this.assetRequestId = (this.assetRequestId || 0) + 1;
    this.assetOpen = this.assetBusy = false;
    this.assetItems = [];
    if (this.built) {
      this.el("asset-upload-file").value = "";
      this.el("asset-upload-name").value = "";
      this.el("asset-upload-status").textContent = "";
      this.el("asset-picker").hidden = true;
      this.el("asset-items").replaceChildren();
      if (this.isConnected) this.form();
    }
  }
  openAssets() {
    if (this.pending || !this.structureMode) return;
    this.assetOpen = true;
    this.el("asset-picker").hidden = false;
    this.loadAssets();
  }
  async loadAssets() {
    if (
      this.pending ||
      this.assetBusy ||
      !this.structureMode ||
      !this.assetOpen
    )
      return;
    const request = (this.assetRequestId = (this.assetRequestId || 0) + 1),
      entry = this.entryId,
      epoch = this.structureEpoch;
    this.assetBusy = true;
    this.assetItems = [];
    this.drawAssets();
    this.form();
    this.el("asset-status").textContent = "Listing local asset metadata…";
    try {
      await new Promise((resolve) =>
        setTimeout(
          resolve,
          Math.max(0, 350 - (Date.now() - (this.assetLastAt || 0))),
        ),
      );
      if (
        request !== this.assetRequestId ||
        !this.assetOpen ||
        !this.structureMode ||
        entry !== this.entryId ||
        epoch !== this.structureEpoch ||
        !this.isConnected
      )
        return;
      this.assetLastAt = Date.now();
      const result = await this.ws("assets", {
        entry_id: entry,
        asset_root: this.el("asset-root").value,
        asset_folder: this.el("asset-folder").value,
      });
      if (
        request !== this.assetRequestId ||
        entry !== this.entryId ||
        epoch !== this.structureEpoch ||
        !this.structureMode ||
        !this.isConnected ||
        !this.assetOpen
      )
        return;
      if (
        !Array.isArray(result.items) ||
        result.items.length > 200 ||
        typeof result.folder !== "string" ||
        !result.items.every(
          (item) =>
            item &&
            typeof item.name === "string" &&
            (item.folder === null
              ? typeof item.source === "string" &&
                Number.isFinite(item.bytes) &&
                item.bytes > 0
              : typeof item.folder === "string" && item.source === null),
        )
      )
        throw new Error("Invalid asset listing");
      this.el("asset-folder").value = result.folder;
      this.assetItems = result.items;
      this.drawAssets();
      this.el("asset-status").textContent =
        `${result.items.length} assets/subfolders. Names/extensions only; Preview add validates actual files. No raw SVG previews.`;
    } catch (e) {
      if (request === this.assetRequestId)
        this.el("asset-status").textContent =
          `Could not list: ${e.message || e}. Create missing asset folders through your normal HA file tools, or type a known subfolder and retry.`;
    } finally {
      if (request === this.assetRequestId) {
        this.assetBusy = false;
        this.assetLastAt = Date.now();
        if (this.isConnected) this.form();
      }
    }
  }
  drawAssets() {
    const list = this.el("asset-items");
    list.replaceChildren();
    const query = this.el("asset-filter").value.toLowerCase();
    for (const item of this.assetItems || []) {
      if (!item.name.toLowerCase().includes(query)) continue;
      const b = document.createElement("button");
      b.textContent =
        item.folder !== null
          ? `Folder: ${item.name}`
          : `${item.name} (${item.bytes} bytes)`;
      b.style.cssText =
        "display:block;width:100%;text-align:left;margin:4px 0;overflow-wrap:anywhere;white-space:normal";
      b.setAttribute(
        "aria-label",
        item.folder !== null
          ? `Open asset folder ${item.name}`
          : `Use asset ${item.name}`,
      );
      b.disabled = this.pending || this.assetBusy || !this.structureMode;
      b.onclick = () => {
        if (this.pending || this.assetBusy || !this.structureMode) return;
        if (item.folder !== null) {
          this.el("asset-folder").value = item.folder;
          this.loadAssets();
          return;
        }
        if (
          this.el("preset-value").value &&
          this.el("preset-value").value !== item.source &&
          !confirm(
            "Replace the current guided content/path and switch to Image/SVG? Existing JSON stays unchanged until Build object draft.",
          )
        )
          return;
        this.el("preset-kind").value = "source";
        this.el("preset-value").value = item.source;
        this.structureWizardDirty = this.structureInputDirty = true;
        this.el("asset-status").textContent =
          "Path selected. Build object draft, Preview add, then Save objects. Nothing saved automatically.";
        this.form();
      };
      list.append(b);
      if (
        item.folder === null &&
        this.el("asset-root").value === "scene_assets"
      ) {
        const manage = document.createElement("button");
        manage.textContent = "Manage " + item.name;
        manage.setAttribute("aria-label", "Manage asset " + item.name);
        manage.disabled = this.pending || this.assetBusy;
        manage.onclick = () => {
          if (this.pending || this.assetBusy) return;
          this.assetInspection = null;
          this.el("asset-manage-name").value = item.name;
          this.el("asset-manage-name").closest("details").open = true;
          this.el("asset-manage-name").focus();
        };
        list.append(manage);
      }
    }
  }
  suggestObjectId() {
    const ids = new Set(this.allTreeNodes().map((n) => n.id));
    const base = "new_" + this.el("preset-kind").value;
    let id = base,
      suffix = 2;
    while (ids.has(id)) id = base + "_" + suffix++;
    return id;
  }
  buildObjectPreset() {
    if (this.pending || !this.structureMode) return;
    try {
      const layer = objectPreset({
        kind: this.el("preset-kind").value,
        id: this.el("preset-id").value,
        value: this.el("preset-value").value,
        color: this.el("preset-color").value,
        width: this.el("preset-width").value,
        height: this.el("preset-height").value,
      });
      if (this.allTreeNodes().some((n) => n.id === layer.id))
        throw new Error(
          "Object ID already exists; suggest or enter a unique ID.",
        );
      if (
        this.el("structure-layer").value !== this.structureLayerBaseline &&
        !confirm(
          "Replace the unsubmitted new-object JSON draft? No previewed/saved objects will change.",
        )
      )
        return;
      this.el("structure-layer").value = JSON.stringify(layer, null, 2);
      this.structureWizardDirty = false;
      this.structureInputDirty =
        this.el("structure-layer").value !== this.structureLayerBaseline;
      this.el("structure-status").textContent =
        "Object draft built locally. Adjust parent/before or JSON, then Preview add. Save objects is still required.";
      this.form();
    } catch (e) {
      this.el("structure-status").textContent = String(e.message || e);
    }
  }
  async openStructure() {
    this.exitSvgFloorplan(false);
    if (this.poseMode) {
      this.status("Exit frozen frame before switching editor modes.");
      return;
    }
    if (this.structureMode) return;
    if (
      this.pending ||
      !this.entryId ||
      this.unsaved() ||
      this.sourceData ||
      this.managerOpen
    ) {
      this.status("Save/discard drafts and close other editing modes first.");
      return;
    }
    this.pending = true;
    this.form();
    try {
      const data = await this.ws("structure", { entry_id: this.entryId });
      this.structureData = data;
      this.structureJournal = data.operations;
      this.structureUndo = [];
      this.structureOriginal = this.model;
      this.invalidatePreview();
      this.structureMode = true;
      this.el("preview-help").textContent =
        "Structural mode: select objects in the tree and use the controls above. Preview is a still; Save objects is explicit.";
      this.el("workspace").dataset.structure = "true";
      this.structureDirty = false;
      this.structureEpoch = (this.structureEpoch || 0) + 1;
      this.el("structure-panel").hidden = false;
      this.el("structure-layer").value = JSON.stringify(
        {
          id: "new_text",
          text: "New text",
          layout: { left: "50%", top: "50%" },
        },
        null,
        2,
      );
      this.structureLayerBaseline = this.el("structure-layer").value;
      this.structureWizardDirty = this.structureInputDirty = false;
      this.el("preset-kind").value = "text";
      this.el("preset-value").value = "";
      this.el("preset-color").value = "#00bcd4";
      this.el("preset-width").value = "100";
      this.el("preset-height").value = "60";
      this.el("preset-id").value = this.suggestObjectId();
      this.el("structure-status").textContent =
        data.problem ||
        "Ready. Journal replays before property overrides; source files remain unchanged.";
      this.el("structure-journal").textContent = JSON.stringify(
        this.structureJournal,
        null,
        2,
      );
    } catch (e) {
      this.status(String(e.message || e));
    } finally {
      this.pending = false;
      this.form();
    }
  }
  closeStructure(force = false) {
    if (!this.structureMode) return;
    if (
      !force &&
      (this.pending ||
        ((this.structureDirty || this.structureInputDirty) &&
          !confirm("Discard unsaved structural edits?")))
    )
      return;
    this.closeAssets();
    this.clearTreeDrop();
    this.structureMode = false;
    this.el("workspace").dataset.structure = "false";
    this.structureDirty = false;
    this.structureWizardDirty = this.structureInputDirty = false;
    this.model = this.structureOriginal;
    this.structureData = null;
    this.structureUndo = [];
    this.el("structure-panel").hidden = true;
    this.setYamlMode(false);
    this.invalidatePreview();
    if (this.model) this.draw();
  }
  clearTreeHighlight() {
    for (const row of this.el("layers").querySelectorAll("[data-drop]"))
      delete row.dataset.drop;
  }
  clearTreeDrop() {
    this.treeDragId = null;
    this.clearTreeHighlight();
  }
  async reparentObject(id, parent, before) {
    if (this.pending || !this.structureMode || !id) return;
    const node = this.allTreeNodes().find((n) => n.id === id);
    if (!node) return;
    let destination = this.allTreeNodes().find((n) => n.id === parent);
    while (destination) {
      if (destination.id === id) {
        this.el("structure-status").textContent =
          "Cannot move an object into itself or its descendants.";
        return;
      }
      destination = this.allTreeNodes().find(
        (n) => n.id === destination.parent,
      );
    }
    if ((node.parent || null) === parent) {
      return this.structureRequest({ action: "move", id, before });
    }
    if (
      !confirm(
        `Move ${id} to ${parent || "scene root"}, keeping local coordinate definitions and IDs? World position/size, visibility and inherited variables may change. Root numeric overrides can stop applying or reactivate. Preview may fail if templates need the old parent. Save objects is still required.`,
      )
    )
      return;
    return this.structureRequest({
      action: "reparent",
      id,
      parent,
      before,
      coordinates: "local",
    });
  }
  async dropTreeObject(id, targetId, intent) {
    if (!this.structureMode || this.pending || id === targetId) return;
    const nodes = this.allTreeNodes(),
      target = nodes.find((n) => n.id === targetId),
      source = nodes.find((n) => n.id === id);
    if (!target || !source) return;
    if (intent === "inside") {
      if (target.kind !== "group") return;
      return this.reparentObject(id, targetId, null);
    }
    const parent = target.parent || null;
    const container = parent
      ? nodes.find((n) => n.id === parent)?.children
      : this.treeRoots();
    const siblings = (container || []).filter((n) => n.id !== id);
    const index = siblings.findIndex((n) => n.id === targetId);
    const before =
      intent === "after" ? siblings[index + 1]?.id || null : targetId;
    return this.reparentObject(id, parent, before);
  }
  structureMove(direction) {
    const node = this.allTreeNodes().find((n) => n.id === this.selected);
    if (!node) return;
    const parent = node.parent
      ? this.allTreeNodes().find((n) => n.id === node.parent)
      : null;
    const siblings = parent?.children || this.treeRoots(),
      index = siblings.findIndex((n) => n.id === node.id);
    if (index + direction < 0 || index + direction >= siblings.length) return;
    this.structureRequest({
      action: "move",
      id: node.id,
      before:
        direction < 0
          ? siblings[index - 1].id
          : siblings[index + 2]?.id || null,
    });
  }
  async structureRequest(
    edit = null,
    save = false,
    journal = null,
    compact = false,
    undo = false,
  ) {
    if (this.pending || !this.structureMode || (save && !this.structureDirty))
      return;
    if (
      save &&
      !confirm(
        "Save all previewed structural edits to this helper and reload? Unsubmitted object JSON and guided-form edits are NOT saved. YAML/includes remain unchanged. Property overrides remain separate.",
      )
    )
      return;
    this.pending = true;
    this.form();
    let saved = false;
    try {
      const data = await this.ws(
        save ? "save_structure" : "preview_structure",
        {
          entry_id: this.entryId,
          expected_revision: this.structureOriginal?.revision,
          structure_operations: journal || this.structureJournal,
          ...(edit ? { structure_edit: edit } : {}),
          ...(compact ? { compact_structure: true } : {}),
        },
      );
      if (save) {
        saved = true;
        this.structureDirty = false;
        this.status(
          "Object structure saved. Helper reload requested; YAML unchanged.",
        );
      } else {
        if (
          !Array.isArray(data.operations) ||
          !Array.isArray(data.object_tree) ||
          typeof data.png !== "string" ||
          data.png.length > 8 * 1024 * 1024 ||
          !/^[A-Za-z0-9+/]+={0,2}$/.test(data.png)
        )
          throw new Error("Invalid structural preview response");
        if (edit?.action === "add") {
          this.structureLayerBaseline = this.el("structure-layer").value;
          this.structureInputDirty = !!this.structureWizardDirty;
        }
        if (undo) this.structureUndo.pop();
        else if (
          JSON.stringify(data.operations) !==
          JSON.stringify(this.structureJournal)
        ) {
          this.structureUndo.push(JSON.stringify(this.structureJournal));
          const bytes = (v) => new TextEncoder().encode(v).length;
          while (
            this.structureUndo.length > 50 ||
            this.structureUndo.reduce((n, v) => n + bytes(v), 0) > 1024 * 1024
          )
            this.structureUndo.shift();
        }
        this.structureJournal = data.operations;
        this.structureDirty =
          JSON.stringify(data.operations) !==
          JSON.stringify(this.structureData.operations);
        this.el("structure-journal").textContent = JSON.stringify(
          data.operations,
          null,
          2,
        );
        this.model = {
          ...this.structureOriginal,
          object_tree: data.object_tree,
          layers: data.object_tree.map((n) => ({
            ...n,
            visible: true,
            editable: false,
            properties_editable: false,
          })),
          ready: true,
          stale: false,
          overrides: {},
        };
        if (data.selected_id) this.selected = data.selected_id;
        if (!this.allTreeNodes().some((n) => n.id === this.selected))
          this.selected = this.model.layers[0]?.id;
        this.draftImage = `data:image/png;base64,${data.png}`;
        this.draw();
        this.el("preview-status").textContent =
          `${this.structureDirty ? "Unsaved structural" : "Structural"} preview · first frame · no files changed`;
        this.el("structure-status").textContent =
          `${data.operations.length}/256 journal operations. ${data.compaction ? (data.compaction.changed ? `Compacted ${data.compaction.operations_before} → ${data.compaction.operations_after} operations (${data.compaction.bytes_before} → ${data.compaction.bytes_after} bytes). ` : "No smaller equivalent journal found. ") : ""}Unsaved first-frame preview; Save objects applies the draft.`;
      }
    } catch (e) {
      this.el("structure-status").textContent =
        `Not saved: ${e.message || e}. Draft retained; reopen if source/settings changed.`;
    } finally {
      this.pending = false;
      this.form();
    }
    if (saved) {
      this.closeStructure(true);
      await this.load();
    }
  }
  async resetStructure() {
    if (
      this.pending ||
      !this.structureData ||
      !confirm(
        "Remove ALL saved structural edits and this draft? Added/duplicated objects disappear; source deletions/reorders revert. Separate property/position overrides remain. YAML is unchanged.",
      )
    )
      return;
    this.pending = true;
    this.form();
    let saved = false;
    try {
      await this.ws("reset_structure", {
        entry_id: this.entryId,
        settings_revision: this.structureData.settings_revision,
      });
      saved = true;
    } catch (e) {
      this.el("structure-status").textContent = String(e.message || e);
    } finally {
      this.pending = false;
      this.form();
    }
    if (saved) {
      this.closeStructure(true);
      await this.load();
    }
  }
  releaseExport(url) {
    if (!this.exportUrls.has(url)) return;
    clearTimeout(this.exportUrls.get(url));
    this.exportUrls.delete(url);
    URL.revokeObjectURL(url);
  }
  downloadScene(result) {
    const blob = new Blob([result.text], {
      type: "application/yaml;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    // Retain at most three local download blobs, and release on detach/timeout.
    if (this.exportUrls.size >= 3)
      this.releaseExport(this.exportUrls.keys().next().value);
    this.exportUrls.set(url, null);
    const link = document.createElement("a");
    link.href = url;
    link.download = result.filename;
    link.hidden = true;
    this.shadowRoot.append(link);
    try {
      link.click();
    } finally {
      link.remove();
      this.exportUrls.set(
        url,
        setTimeout(() => this.releaseExport(url), 60000),
      );
    }
  }
  async exportScene() {
    if (
      this.pending ||
      !this.entryId ||
      !this.model?.revision ||
      this.model.stale ||
      this.drag ||
      this.transformGesture ||
      this.previewBusy ||
      this.sourcePreviewBusy
    )
      return;
    if (
      this.unsaved() &&
      !confirm(
        "Unsaved drafts are NOT included. Download only the saved scene and saved editor changes? Your drafts will remain unchanged.",
      )
    )
      return;
    const entry = this.entryId,
      revision = this.model.revision;
    this.pending = true;
    this.form();
    this.status(
      "Preparing saved scene export… Includes/components are expanded; Jinja stays live.",
    );
    try {
      const result = await this.ws("export_scene", {
        entry_id: entry,
        expected_revision: revision,
      });
      if (
        !this.isConnected ||
        entry !== this.entryId ||
        revision !== this.model?.revision
      )
        return;
      this.downloadScene(result);
      const count = result.counts;
      this.status(
        `Downloaded ${result.filename} (${result.bytes} bytes). Saved operations: ${count.structural_operations}; property overrides applied/ignored: ${count.properties_applied}/${count.properties_ignored}; positions applied/ignored: ${count.positions_applied}/${count.positions_ignored}. Assets/settings are not bundled. Save beside the original scene in ${result.directory}; use a NEW helper without old overrides. No source files or helper settings changed.`,
      );
    } catch (e) {
      if (
        this.isConnected &&
        entry === this.entryId &&
        revision === this.model?.revision
      )
        this.status(
          `Export failed: ${e.message || e}. Nothing was saved or changed.`,
        );
    } finally {
      this.pending = false;
      if (this.isConnected) this.form();
    }
  }
  closeOverrides(force = false) {
    if (this.pending && !force) return;
    this.managerRequestId++;
    this.managerOpen = false;
    this.managerData = null;
    if (this.built) {
      this.el("override-panel").hidden = true;
      this.el("workspace").hidden = false;
      this.form();
    }
  }
  async openOverrides() {
    this.exitSvgFloorplan(false);
    if (this.poseMode) {
      this.status("Exit frozen frame before switching editor modes.");
      return;
    }
    if (this.pending || !this.entryId) return;
    if (this.unsaved() || this.sourceData || this.structureMode) {
      this.status(
        "Save or discard drafts and close YAML before opening saved overrides.",
      );
      return;
    }
    const request = ++this.managerRequestId,
      entry = this.entryId;
    this.managerOpen = true;
    this.managerData = null;
    this.el("override-groups").replaceChildren();
    this.el("override-panel").hidden = false;
    this.el("workspace").hidden = true;
    this.el("override-status").textContent = "Loading saved overrides…";
    this.pending = true;
    this.form();
    try {
      const result = await this.ws("overrides", { entry_id: entry });
      if (
        request !== this.managerRequestId ||
        entry !== this.entryId ||
        !this.isConnected
      )
        return;
      this.managerData = result;
      this.drawOverrides();
      this.el("override-status").textContent =
        "Read-only inspection. Remove/Clear always asks for confirmation; YAML stays unchanged.";
    } catch (e) {
      if (request === this.managerRequestId)
        this.el("override-status").textContent =
          `Could not load: ${e.message || e}. Reload overrides before removing entries.`;
    } finally {
      if (request === this.managerRequestId) {
        this.pending = false;
        this.form();
      }
    }
  }
  drawOverrides() {
    const container = this.el("override-groups");
    container.replaceChildren();
    const query = this.el("override-search").value.trim().toLowerCase();
    for (const group of this.managerData?.groups || []) {
      const section = document.createElement("section");
      section.className = "override-group";
      const header = document.createElement("div");
      header.className = "override-heading";
      const heading = document.createElement("h3");
      heading.textContent = `${group.kind === "position" ? "Positions" : "Properties"} · ${group.total} stored ${group.total === 1 ? "entry" : "entries"}`;
      header.append(heading);
      if (group.present) {
        const clear = document.createElement("button");
        clear.textContent = `Clear ${group.kind} overrides`;
        clear.onclick = () => this.removeOverrides({ clear: [group.kind] });
        header.append(clear);
      }
      section.append(header);
      const note = document.createElement("p");
      note.textContent = group.present
        ? `${group.bound ? "Current scene binding" : "Inactive/different binding"}: ${typeof group.binding === "string" ? group.binding : "missing/invalid"}. ${group.problem || ""}`
        : "No saved overrides.";
      section.append(note);
      if (group.raw) {
        const raw = document.createElement("pre");
        raw.textContent = group.raw;
        raw.style.whiteSpace = "pre-wrap";
        raw.style.overflowWrap = "anywhere";
        section.append(raw);
      }
      for (const row of group.rows.filter((r) =>
        String(r.id).toLowerCase().includes(query),
      )) {
        const details = document.createElement("details");
        details.className = "override-entry";
        const title = document.createElement("summary");
        title.textContent = `${row.id} · ${row.status}`;
        const value = document.createElement("pre");
        value.textContent = row.value;
        const remove = document.createElement("button");
        remove.textContent = `Remove ${group.kind} override: ${row.id}`;
        remove.dataset.removable = String(row.removable !== false);
        remove.disabled = this.pending || row.removable === false;
        remove.onclick = () =>
          this.removeOverrides({
            targets: [{ kind: group.kind, layer_id: row.id }],
          });
        details.append(title, value, remove);
        section.append(details);
      }
      if (group.rows.some((row) => row.value_omitted)) {
        const note = document.createElement("p");
        note.textContent =
          "Some values are omitted by the display budget; entries can still be removed.";
        section.append(note);
      }
      if (group.total > group.rows.length) {
        const note = document.createElement("p");
        note.textContent = `Showing first ${group.rows.length} entries; clear the group to remove omitted entries.`;
        section.append(note);
      }
      container.append(section);
    }
    this.form();
  }
  async removeOverrides(selection) {
    if (this.pending || !this.managerOpen || !this.managerData) return;
    const payload = selection?.targets
      ? { override_targets: selection.targets }
      : {
          clear_override_kinds:
            selection?.clear ||
            this.managerData.groups.filter((g) => g.present).map((g) => g.kind),
        };
    if (!(
      payload.override_targets?.length || payload.clear_override_kinds?.length
    ))
      return;
    const label = selection?.targets
      ? selection.targets.map((t) => `${t.kind}: ${t.layer_id}`).join(", ")
      : `${payload.clear_override_kinds.join(" and ")} override groups`;
    if (
      !confirm(
        `Remove ${label}? This cannot be undone here. YAML stays unchanged; the helper reloads and its output may change or expose a YAML error.`,
      )
    )
      return;
    const request = this.managerRequestId,
      entry = this.entryId;
    this.pending = true;
    this.form();
    let saved = false;
    try {
      await this.ws("remove_overrides", {
        entry_id: entry,
        settings_revision: this.managerData.settings_revision,
        ...payload,
      });
      if (request !== this.managerRequestId || entry !== this.entryId) return;
      saved = true;
      this.status(
        "Saved overrides removed. Helper reload requested; YAML files are unchanged.",
      );
    } catch (e) {
      if (request === this.managerRequestId)
        this.el("override-status").textContent =
          `Not removed: ${e.message || e}. No automatic retry; reload overrides.`;
    } finally {
      if (request === this.managerRequestId) {
        this.pending = false;
        this.form();
      }
    }
    if (saved) {
      await this.load();
      await this.openOverrides();
    }
  }
  async findSource() {
    if (this.pending || this.managerOpen || this.unsaved()) {
      this.status("Save or discard drafts before navigating to YAML.");
      return;
    }
    const node = this.selectedObject();
    if (!node) return;
    const chain = [],
      byId = new Map(this.allTreeNodes().map((n) => [n.id, n]));
    let ancestor = byId.get(node.id);
    while (ancestor) {
      chain.push(ancestor.id);
      ancestor = byId.get(ancestor.parent);
    }
    const entry = this.entryId,
      before = this.sourceData;
    await this.openSources();
    if (
      this.sourceData === before ||
      !this.sourceData ||
      !this.yamlMode ||
      entry !== this.entryId
    )
      return;
    const index = this.sourceData.locations || {},
      targets = [],
      seen = new Set();
    const add = (loc, label) => {
      if (
        !Object.hasOwn(this.sourceData.files, loc.filename) ||
        !Number.isInteger(loc.line) ||
        loc.line < 1
      )
        return;
      const key = `${loc.filename}:${loc.line}`;
      if (seen.has(key)) return;
      seen.add(key);
      targets.push({ ...loc, label });
    };
    const locationsFor = (map, key) =>
      map && Object.hasOwn(map, key) && Array.isArray(map[key]) ? map[key] : [];
    for (const id of chain.length ? chain : [node.id]) {
      const locations = locationsFor(index.ids, id);
      for (const loc of locations) {
        add(
          loc,
          `${id === node.id ? "ID occurrence" : "Enclosing instance"}: ${id}`,
        );
        for (const definition of locationsFor(index.templates, loc.template))
          add(definition, `Shared component: ${loc.template}`);
      }
    }
    this.sourceTargets = targets;
    this.el("source-location").replaceChildren();
    for (const [i, target] of targets.entries()) {
      const option = document.createElement("option");
      option.value = String(i);
      option.textContent = `${target.label} · ${target.filename}:${target.line}`;
      this.el("source-location").append(option);
    }
    this.el("source-targets").hidden = false;
    const exact = !!locationsFor(index.ids, node.id).length;
    this.el("source-location-note").textContent = targets.length
      ? exact
        ? "Literal ID locations. Duplicate IDs/aliases may have several occurrences; choose the intended source. Shared component edits affect every instance."
        : "Generated object: showing its enclosing instance and shared component definitions, not a guessed standalone child definition."
      : "No literal source location found. Choose an included file manually; generated IDs may come from parameters/components.";
    if (index.warnings?.length)
      this.el("source-location-note").textContent +=
        " " + index.warnings.slice(0, 3).join(" ");
    if (targets.length) await this.revealSource();
  }
  async revealSource() {
    if (this.pending || !this.sourceData) return;
    const target =
      this.sourceTargets?.[Number(this.el("source-location").value)];
    if (!target) return;
    if (this.sourceDirty && target.filename === this.sourceFile) {
      this.el("source-status").textContent =
        "This draft changed after source locations were indexed. Save/reopen YAML before jumping to a line; edits retained.";
      return;
    }
    if (target.filename !== this.sourceFile) {
      this.el("source-files").value = target.filename;
      this.selectSource();
      if (target.filename !== this.sourceFile) return;
    }
    const field = this.el("source-text"),
      context = field.contextKey;
    const revealed = await field.revealLine(target.line);
    if (this.sourceData && field.contextKey === context)
      this.el("source-status").textContent =
        `${target.filename}:${target.line} · ${revealed ? "Source line selected" : "Use the native editor's Go to line control"}. No files changed.`;
  }
  cancelSourcePreview(resetImage = false) {
    clearTimeout(this.sourcePreviewTimer);
    this.sourcePreviewVersion++;
    if (resetImage) {
      this.sourcePreviewQueued = false;
      this.sourcePreviewCanvas = null;
      this.sourcePreviewFrame = false;
      this.invalidatePreview();
      this.fit();
    }
    if (this.yamlMode && this.sourceData)
      this.el("preview-status").textContent = this.sourcePreviewFrame
        ? "YAML preview out of date · showing the last successful draft."
        : "Saved output · choose Preview YAML to render the current draft.";
  }
  scheduleSourcePreview() {
    clearTimeout(this.sourcePreviewTimer);
    if (
      !this.isConnected ||
      !this.yamlMode ||
      !this.sourceData ||
      this.pending ||
      !this.el("auto-preview-source").checked
    )
      return;
    this.el("preview-status").textContent = this.sourcePreviewFrame
      ? "YAML preview pending · showing the last successful draft."
      : "YAML preview pending · showing saved output.";
    this.sourcePreviewTimer = setTimeout(() => {
      this.sourcePreviewTimer = null;
      this.requestSourcePreview();
    }, 1000);
  }
  async requestSourcePreview() {
    if (!this.isConnected || !this.yamlMode || !this.sourceData || this.pending)
      return;
    if (this.sourcePreviewBusy) {
      this.sourcePreviewQueued = true;
      return;
    }
    clearTimeout(this.sourcePreviewTimer);
    this.sourcePreviewBusy = true;
    this.sourcePreviewQueued = false;
    const version = this.sourcePreviewVersion,
      entry = this.entryId,
      data = this.sourceData;
    const current = () =>
      this.isConnected &&
      this.yamlMode &&
      this.sourceData === data &&
      this.entryId === entry &&
      this.sourcePreviewVersion === version;
    this.el("preview-status").textContent =
      "Rendering YAML draft · no files changed…";
    this.form();
    try {
      const result = await this.ws("preview_source", {
        entry_id: entry,
        filename: this.sourceFile,
        text: this.el("source-text").value,
        source_revision: data.source_revision,
        settings_revision: data.settings_revision,
        apply_saved_overrides: this.el("source-preview-overrides").checked,
      });
      if (!current()) return;
      if (
        typeof result.png !== "string" ||
        result.png.length > 8 * 1024 * 1024 ||
        !/^[A-Za-z0-9+/]+={0,2}$/.test(result.png) ||
        !result.canvas ||
        ![result.canvas.width, result.canvas.height].every(
          (n) => Number.isInteger(n) && n >= 1 && n <= 4096,
        )
      )
        throw new Error("Invalid YAML preview response");
      this.draftImage = `data:image/png;base64,${result.png}`;
      this.propertyPositions = null;
      this.sourcePreviewCanvas = result.canvas;
      this.sourcePreviewFrame = true;
      this.fit();
      this.preview();
      const mode = result.apply_saved_overrides
        ? `saved overrides enabled (${result.property_override_count} property entries, ${result.position_override_count} positions)`
        : "source only · saved overrides ignored";
      this.el("preview-status").textContent =
        `${this.sourceDirty ? "Unsaved YAML preview" : "YAML preview"} · ${result.width} × ${result.height} · first animation frame · ${mode}`;
      this.el("source-status").textContent =
        "Draft preview rendered. No files, settings or live output changed.";
    } catch (error) {
      if (current()) {
        const retained = this.sourcePreviewFrame
          ? "Last successful draft retained"
          : "Saved output retained";
        this.el("preview-status").textContent =
          `YAML preview failed: ${error.message || error}. ${retained}; no files changed.`;
        this.el("source-status").textContent =
          `Preview failed: ${error.message || error}. Your edits are retained.`;
      }
    } finally {
      this.sourcePreviewBusy = false;
      this.form();
      if (
        this.isConnected &&
        this.yamlMode &&
        this.sourceData &&
        (this.sourcePreviewQueued ||
          (this.sourceData === data &&
            this.entryId === entry &&
            version !== this.sourcePreviewVersion))
      )
        this.scheduleSourcePreview();
    }
  }
  setYamlMode(active) {
    this.yamlMode = active;
    this.el("workspace").dataset.yaml = String(active);
    this.el("source-panel").hidden = !active;
    this.el("preview-help").textContent = active
      ? "Preview YAML renders unsaved edits without saving. Auto-preview waits for a pause in typing; Save YAML still writes only the selected file."
      : "Drag a numbered anchor. Draft previews show unsaved pixels after a short pause; animations are sampled at their first frame. Save applies positions to the helper.";
    if (!active && this.model)
      this.el("preview-status").textContent =
        "Saved output · edits are not saved automatically.";
    this.fit();
  }
  installSources(data) {
    this.sourceData = data;
    this.sourceTargets = [];
    this.el("source-targets").hidden = true;
    this.sourceEditorEpoch = (this.sourceEditorEpoch || 0) + 1;
    this.sourceDirty = false;
    this.el("source-files").replaceChildren();
    for (const name of Object.keys(data.files)) {
      const option = document.createElement("option");
      option.value = name;
      option.textContent = name;
      this.el("source-files").append(option);
    }
    this.sourceFile = Object.hasOwn(data.files, this.sourceFile || "")
      ? this.sourceFile
      : Object.keys(data.files)[0];
    this.el("source-files").value = this.sourceFile;
    this.el("source-text").value = data.files[this.sourceFile];
    this.cancelSourcePreview(true);
    this.setYamlMode(true);
    this.el("preview-status").textContent =
      "Saved output · edit YAML to preview changes, or choose Preview YAML.";
    this.el("source-status").textContent = data.error
      ? `Current scene error (repair YAML here): ${data.error}`
      : "Loaded exact source text. Validate checks the full scene; Save YAML keeps a backup.";
  }
  async openSources() {
    this.exitSvgFloorplan(false);
    if (this.poseMode) {
      this.status("Exit frozen frame before switching editor modes.");
      return;
    }
    if (this.pending || this.managerOpen || this.structureMode || !this.entryId)
      return;
    if (this.dirty || this.propertyDirty) {
      this.status(
        "Save or discard position/property edits before opening YAML.",
      );
      return;
    }
    if (
      this.sourceDirty &&
      !confirm("Discard unsaved YAML edits and reread files?")
    )
      return;
    this.pending = true;
    this.form();
    try {
      const data = await this.ws("sources", { entry_id: this.entryId });
      this.installSources(data);
    } catch (e) {
      this.status(e.message || String(e));
    } finally {
      this.pending = false;
      this.form();
    }
  }
  selectSource() {
    if (
      this.sourceDirty &&
      !confirm("Discard unsaved YAML edits before switching files?")
    ) {
      this.el("source-files").value = this.sourceFile;
      return;
    }
    this.cancelSourcePreview(true);
    this.sourceFile = this.el("source-files").value;
    this.el("source-text").value = this.sourceData.files[this.sourceFile];
    this.sourceDirty = false;
    this.el("source-status").textContent = "Loaded source file.";
    this.form();
  }
  async sourceAction(save) {
    if (this.pending || !this.sourceData || (save && !this.sourceDirty)) return;
    if (
      save &&
      !confirm(
        `Replace ${this.sourceFile} with this YAML and reload the scene? A backup is kept. Shared includes affect other scenes on their next reload.`,
      )
    )
      return;
    this.cancelSourcePreview();
    this.pending = true;
    this.form();
    let saved = false;
    try {
      const result = await this.ws(save ? "save_source" : "validate_source", {
        entry_id: this.entryId,
        filename: this.sourceFile,
        text: this.el("source-text").value,
        source_revision: this.sourceData.source_revision,
        settings_revision: this.sourceData.settings_revision,
      });
      if (save) {
        this.sourceDirty = false;
        saved = true;
        this.status(
          `YAML saved. Backup: ${result.backup}. Scene reload requested; runtime asset/template errors may still need repair.`,
        );
      } else
        this.el("source-status").textContent =
          "Full scene schema, conditions and Jinja syntax valid. Runtime values/assets are checked during rendering; no files changed.";
    } catch (e) {
      this.el("source-status").textContent =
        `Not saved: ${e.message || e}. Your edits are retained.`;
    } finally {
      this.pending = false;
      this.form();
    }
    if (!saved) this.scheduleSourcePreview();
    if (saved) {
      await this.load(true);
      await this.openSources();
    }
  }
  async reload() {
    if (this.pending || !this.entryId) return;
    if (this.unsaved() && !confirm("Discard unsaved edits and reload YAML?"))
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
    if (
      this.pending ||
      this.keyframeGesture ||
      this.drag ||
      this.sourceDirty ||
      this.propertyDirty ||
      !this.dirty ||
      this.propertyDirty ||
      !this.model?.ready ||
      this.model?.stale
    )
      return;
    if (
      !confirm(
        "Save these root positions as overrides? YAML/includes/templates stay unchanged.",
      )
    )
      return;
    this.invalidatePreview();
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
      this.savedLayouts = structuredClone(result.overrides);
      this.history = [];
      this.future = [];
      this.dirty = false;
      this.el("preview-status").textContent =
        "Saved output · helper reload pending.";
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
