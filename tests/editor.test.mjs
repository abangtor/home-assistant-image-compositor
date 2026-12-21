import test from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { objectPreset } from "../custom_components/image_compositor/www/object-presets.js";
import { Window } from "happy-dom";
const window = new Window();
for (const k of [
  "window",
  "document",
  "HTMLElement",
  "customElements",
  "Event",
  "CustomEvent",
  "KeyboardEvent",
])
  globalThis[k] = k === "window" ? window : window[k];
globalThis.confirm = () => true;
const { adjustedTemplate, currentTemplateControl } =
  await import("../custom_components/image_compositor/www/editor.js");
const model = () => ({
  entry_id: "a",
  title: "Test <img>",
  revision: "one",
  state_revision: 1,
  canvas: { width: 100, height: 50 },
  entity_id: "image.mock",
  ready: true,
  stale: false,
  overrides: {},
  layers: [
    {
      id: "root",
      visible: true,
      editable: true,
      left: 20,
      top: 30,
      base_left: 20,
      base_top: 30,
      anchor: "center",
    },
    {
      id: "dynamic",
      visible: true,
      editable: false,
      left: 40,
      top: 40,
      base_left: null,
      base_top: null,
      anchor: "top_left",
    },
  ],
});
async function panel(data = model(), handler) {
  document.body.replaceChildren();
  globalThis.confirm = () => true;
  const calls = [];
  const p = document.createElement("image-compositor-editor");
  p.hass = {
    states: {
      "image.mock": {
        attributes: {
          entity_picture: "/api/image_proxy/image.mock?token=fake",
        },
      },
    },
    callWS: async (msg) => {
      calls.push(msg);
      if (handler) return handler(msg, data);
      if (msg.action === "list")
        return [{ entry_id: "a", title: "Test <img>" }];
      if (msg.action === "get") return structuredClone(data);
      return { revision: "two", overrides: msg.layouts };
    },
    callService: async (...args) => {
      calls.push(args);
    },
  };
  document.body.append(p);
  await p.ready;
  return { p, calls };
}
test("loads with escaped labels, native preview and readonly markers", async () => {
  const { p } = await panel();
  assert.equal(p.model.layers.length, 2);
  assert.equal(p.el("scenes").options[0].textContent, "Test <img>");
  assert.equal(p.el("scenes").querySelector("img"), null);
  assert.equal(p.el("stage").querySelectorAll(".marker").length, 1);
  assert.equal(p.markers.has("dynamic"), false);
  p.selected = "dynamic";
  p.form();
  assert.equal(p.el("left").disabled, true);
  p.selected = "root";
  p.form();
  assert.match(p.el("preview").src, /image_proxy/);
  assert.equal(p.el("save").disabled, true);
  p.hass = {
    ...p.hass,
    states: {
      "image.mock": {
        attributes: { entity_picture: "https://external.invalid/image" },
      },
    },
  };
  assert.equal(p.el("preview").hasAttribute("src"), false);
});
test("explicit save confirmation and single guarded request", async () => {
  const { p, calls } = await panel();
  p.move("root", 80, 60);
  assert.equal(p.dirty, true);
  assert.equal(calls.filter((c) => c.action === "save").length, 0);
  globalThis.confirm = () => false;
  await p.save();
  assert.equal(calls.filter((c) => c.action === "save").length, 0);
  globalThis.confirm = () => true;
  await p.save();
  const save = calls.filter((c) => c.action === "save");
  assert.equal(save.length, 1);
  assert.equal(save[0].expected_revision, "one");
  assert.deepEqual(save[0].layouts.root, { left: 80, top: 60 });
  assert.equal(p.model.revision, "two");
  assert.equal(p.dirty, false);
});
test("stale save failure retains unsaved data without retry", async () => {
  const { p, calls } = await panel(model(), async (m, d) => {
    if (m.action === "list") return [{ entry_id: "a", title: "Test" }];
    if (m.action === "get") return structuredClone(d);
    throw new Error("Scene/settings changed");
  });
  p.move("root", 60, 50);
  await p.save();
  assert.equal(p.dirty, true);
  assert.match(p.el("status").textContent, /changed/);
  assert.equal(calls.filter((c) => c.action === "save").length, 1);
});
test("pointer movement snaps, clamps and cancellation restores prior edits", async () => {
  const { p } = await panel();
  const stage = p.el("stage");
  stage.getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 1000,
    height: 500,
  });
  stage.setPointerCapture = () => {};
  p.beginDrag({
    target: p.markers.get("root"),
    pointerId: 1,
    clientX: 200,
    clientY: 150,
    preventDefault() {},
  });
  p.dragMove({ pointerId: 1, clientX: 706, clientY: 303 });
  assert.deepEqual(p.layouts.root, { left: 70.5, top: 60.5 });
  p.cancelDrag();
  assert.equal(p.dirty, false);
  assert.equal(Object.hasOwn(p.layouts, "root"), false);
  p.move("root", 999, -1);
  assert.deepEqual(p.layouts.root, { left: 100, top: 0 });
  p.move("dynamic", 70, 70);
  assert.equal(Object.hasOwn(p.layouts, "dynamic"), false);
});
test("keyboard controls, numeric validation and reset to base", async () => {
  const { p } = await panel();
  const marker = p.markers.get("root");
  marker.dispatchEvent(
    new KeyboardEvent("keydown", {
      key: "ArrowRight",
      shiftKey: true,
      bubbles: true,
    }),
  );
  assert.equal(p.layouts.root.left, 20.1);
  p.el("left").value = "101";
  p.numeric();
  assert.equal(p.layouts.root.left, 20.1);
  p.reset(false);
  assert.equal(Object.hasOwn(p.layouts, "root"), false);
  assert.equal(p.point(p.model.layers[0]).left, 20);
  assert.equal(p.dirty, false);
});
test("prototype-like IDs are data, not object inheritance", async () => {
  const d = model();
  d.layers[0].id = "__proto__";
  const { p } = await panel(d);
  assert.equal(p.point(d.layers[0]).left, 20);
  p.move("__proto__", 60, 70);
  assert.equal(Object.hasOwn(p.layouts, "__proto__"), true);
  assert.deepEqual(JSON.parse(JSON.stringify(p.layouts))["__proto__"], {
    left: 60,
    top: 70,
  });
});
test("refresh rejects discard and stale models stay read-only", async () => {
  const { p, calls } = await panel();
  p.move("root", 60, 70);
  globalThis.confirm = () => false;
  const before = calls.length;
  await p.refresh();
  assert.equal(calls.length, before);
  const d = model();
  d.stale = true;
  d.layers.forEach((l) => (l.editable = false));
  const { p: stale } = await panel(d);
  assert.equal(stale.el("save").disabled, true);
  assert.match(stale.el("status").textContent, /changed/);
});
test("older asynchronous get cannot replace newer scene", async () => {
  const { p } = await panel();
  let release;
  const first = new Promise((r) => (release = r));
  let n = 0;
  const d = model();
  p.hass = {
    ...p.hass,
    callWS: async () =>
      ++n === 1 ? first : { ...d, title: "New", revision: "new" },
  };
  const old = p.load();
  await p.load();
  release({ ...d, title: "Old", revision: "old" });
  await old;
  assert.equal(p.model.revision, "new");
});
test("editing Y does not round an untouched subpixel X", async () => {
  const d = model();
  d.canvas.width = 4096;
  d.layers[0].left = (15.5 / 4096) * 100;
  d.layers[0].base_left = d.layers[0].left;
  const { p } = await panel(d);
  p.el("top").value = "70";
  p.el("top").dispatchEvent(new Event("change"));
  assert.equal(p.layouts.root.left, d.layers[0].left);
  assert.equal(p.layouts.root.top, 70);
});

test("undo redo history and YAML reset preserve saved baseline", async () => {
  const d = model();
  d.overrides = { root: { left: 60, top: 70 } };
  d.layers[0].left = 60;
  d.layers[0].top = 70;
  const { p, calls } = await panel(d);
  p.move("root", 80, 90);
  p.travel(false);
  assert.deepEqual(p.layouts, d.overrides);
  assert.equal(p.dirty, false);
  p.travel(true);
  assert.equal(p.layouts.root.left, 80);
  p.reset(false);
  assert.equal(p.point(p.model.layers[0]).left, 20);
  p.travel(false);
  assert.equal(p.layouts.root.left, 80);
  p.travel(false);
  assert.equal(p.dirty, false);
  p.move("root", 30, 40);
  assert.equal(p.future.length, 0);
  assert.equal(calls.filter((c) => c.action === "save").length, 0);
  for (let i = 0; i < 65; i++) p.move("root", i, 40);
  assert.equal(p.history.length, 50);
});
test("drag is one undo step and cancel leaves history intact", async () => {
  const { p } = await panel();
  const stage = p.el("stage");
  stage.getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 100,
  });
  const begin = () =>
    p.beginDrag({
      target: p.markers.get("root"),
      pointerId: 1,
      clientX: 20,
      clientY: 30,
      preventDefault() {},
    });
  begin();
  for (let i = 21; i <= 50; i++)
    p.dragMove({ pointerId: 1, clientX: i, clientY: 60 });
  p.endDrag({ pointerId: 1 });
  assert.equal(p.history.length, 1);
  p.travel(false);
  assert.equal(p.dirty, false);
  p.travel(true);
  const before = structuredClone(p.layouts);
  begin();
  p.dragMove({ pointerId: 1, clientX: 80, clientY: 80 });
  p.cancelDrag();
  assert.deepEqual(p.layouts, before);
  assert.equal(p.history.length, 1);
});
test("search grid markers zoom alignment and nudge", async () => {
  const { p } = await panel();
  p.el("search").value = "dynamic";
  p.el("search").dispatchEvent(new Event("input"));
  assert.equal(p.el("layers").querySelectorAll('[role="treeitem"]').length, 1);
  assert.match(
    treeRow(p, "dynamic").getAttribute("aria-description"),
    /Read-only/,
  );
  p.el("grid").checked = true;
  p.el("grid").dispatchEvent(new Event("change"));
  assert.equal(p.el("stage").dataset.grid, "true");
  p.el("markers").checked = false;
  p.el("markers").dispatchEvent(new Event("change"));
  assert.equal(p.markers.get("root").hidden, true);
  p.el("zoom").value = "2";
  p.el("zoom").dispatchEvent(new Event("change"));
  assert.equal(p.el("stage").style.width, "200%");
  p.el("center-x").click();
  assert.equal(p.layouts.root.left, 50);
  p.el("step").value = "0.25";
  p.el("nudge-down").click();
  assert.equal(p.layouts.root.top, 30.25);
});
test("draft preview is read-only and old responses never replace newer edits", async () => {
  const { p, calls } = await panel();
  let release;
  p.hass = {
    ...p.hass,
    callWS: async (m) => {
      calls.push(m);
      return await new Promise((r) => (release = r));
    },
  };
  p.move("root", 60, 70);
  const request = p.requestPreview();
  assert.equal(calls.at(-1).action, "preview");
  assert.equal(calls.at(-1).expected_state_revision, 1);
  p.move("root", 80, 90);
  release({ png: "aGVsbG8=", width: 100, height: 50 });
  await request;
  assert.equal(p.draftImage, null);
  assert.equal(p.layouts.root.left, 80);
  p.hass = {
    ...p.hass,
    callWS: async (m) => {
      calls.push(m);
      return { png: "aGVsbG8=", width: 100, height: 50 };
    },
  };
  await p.requestPreview();
  assert.match(p.el("preview").src, /^data:image\/png;base64,/);
  assert.match(p.el("preview-status").textContent, /Unsaved draft/);
  assert.equal(
    calls.some((c) => c.action === "save"),
    false,
  );
  p.hass = {
    ...p.hass,
    callWS: async () => {
      throw new Error("Scene changed");
    },
  };
  p.move("root", 90, 90);
  await p.requestPreview();
  assert.match(p.el("preview-status").textContent, /Edits retained/);
  assert.equal(p.layouts.root.left, 90);
});
test("discard navigation warning and history clear after confirmed save", async () => {
  const { p } = await panel();
  p.move("root", 60, 70);
  const e = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(e);
  assert.equal(e.defaultPrevented, true);
  await p.save();
  assert.equal(p.history.length, 0);
  assert.equal(p.dirty, false);
  const clean = new Event("beforeunload", { cancelable: true });
  window.dispatchEvent(clean);
  assert.equal(clean.defaultPrevented, false);
});

test("auto preview debounces edits and never retries a failed draft", async () => {
  const { p, calls } = await panel();
  p.move("root", 30, 40);
  p.move("root", 50, 60);
  await new Promise((r) => setTimeout(r, 1000));
  assert.equal(calls.filter((c) => c.action === "preview").length, 1);
  await new Promise((r) => setTimeout(r, 900));
  assert.equal(calls.filter((c) => c.action === "preview").length, 1);
  p.el("auto-preview").checked = false;
  p.move("root", 60, 70);
  await new Promise((r) => setTimeout(r, 900));
  assert.equal(calls.filter((c) => c.action === "preview").length, 1);
  assert.equal(p.dirty, true);
});
test("only primary drag starts and save remains disabled until gesture ends", async () => {
  const { p, calls } = await panel();
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 100,
  });
  const e = {
    target: p.markers.get("root"),
    pointerId: 1,
    clientX: 20,
    clientY: 30,
    preventDefault() {},
  };
  p.beginDrag({ ...e, button: 2 });
  assert.equal(p.drag, undefined);
  p.beginDrag({ ...e, isPrimary: false });
  assert.equal(p.drag, undefined);
  p.beginDrag(e);
  p.dragMove({ pointerId: 1, clientX: 40, clientY: 50 });
  assert.equal(p.el("save").disabled, true);
  await p.save();
  assert.equal(calls.filter((c) => c.action === "save").length, 0);
  p.el("stage").dispatchEvent(new Event("lostpointercapture"));
  assert.equal(p.drag, null);
  assert.equal(p.history.length, 0);
  assert.equal(p.dirty, false);
});

function sourceHandler(m, d) {
  if (m.action === "list") return [{ entry_id: "a", title: "Test" }];
  if (m.action === "get") return structuredClone(d);
  if (m.action === "sources")
    return {
      files: {
        "scene.yaml": "version: 1\nlayers: !include layers.yaml\n",
        "layers.yaml": "- id: lamp\n  text: Hello\n",
      },
      source_revision: "raw-one",
      settings_revision: "settings-one",
    };
  if (m.action === "preview_source")
    return {
      png: "AA==",
      width: 100,
      height: 50,
      canvas: { width: 100, height: 50 },
      apply_saved_overrides: m.apply_saved_overrides,
      property_override_count: 0,
      position_override_count: 0,
    };
  if (m.action === "validate_source") return { valid: true };
  if (m.action === "save_source") return { backup: ".scene.yaml.backup.bak" };
}
test("full YAML editing validates without writes and requires confirmation for source save", async () => {
  const { p, calls } = await panel(model(), sourceHandler);
  await p.openSources();
  assert.equal(p.el("source-panel").hidden, false);
  assert.equal(p.el("left").disabled, true);
  p.move("root", 70, 80);
  assert.equal(p.dirty, false);
  p.el("source-text").value += "\n# changed";
  p.el("source-text").dispatchEvent(new Event("input"));
  assert.equal(p.sourceDirty, true);
  await p.sourceAction(false);
  assert.equal(calls.filter((c) => c.action === "save_source").length, 0);
  assert.equal(calls.at(-1).source_revision, "raw-one");
  globalThis.confirm = () => false;
  await p.sourceAction(true);
  assert.equal(calls.filter((c) => c.action === "save_source").length, 0);
  globalThis.confirm = () => true;
  await p.sourceAction(true);
  assert.equal(calls.filter((c) => c.action === "save_source").length, 1);
  assert.equal(p.sourceDirty, false);
});
test("source edits survive validation failures and reject navigation discard", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "validate_source"
      ? Promise.reject(new Error("Invalid YAML"))
      : sourceHandler(m, d),
  );
  await p.openSources();
  p.el("source-text").value = "broken: [";
  p.el("source-text").dispatchEvent(new Event("input"));
  await p.sourceAction(false);
  assert.equal(p.el("source-text").value, "broken: [");
  assert.equal(p.sourceDirty, true);
  globalThis.confirm = () => false;
  const n = calls.length;
  await p.refresh();
  assert.equal(calls.length, n);
  p.el("source-files").value = "layers.yaml";
  p.selectSource();
  assert.equal(p.sourceFile, "scene.yaml");
  p.el("close-source").click();
  assert.equal(p.el("source-panel").hidden, false);
});

function inspectorModel() {
  const m = model();
  Object.assign(m.layers[1], {
    properties_editable: true,
    properties: {
      left: "{{ room_x ~ '%' }}",
      top: "{{ room_y ~ '%' }}",
      variables: { room_x: 40, room_y: 40 },
    },
    source_properties: {
      left: "{{ room_x ~ '%' }}",
      top: "{{ room_y ~ '%' }}",
      variables: { room_x: 40, room_y: 40 },
    },
  });
  return m;
}

test("Jinja inspector edits dynamic percentages without enabling numeric dragging", async () => {
  const { p, calls } = await panel(inspectorModel(), async (msg, data) => {
    if (msg.action === "list") return [{ entry_id: "a", title: data.title }];
    if (msg.action === "get") return structuredClone(data);
    if (msg.action === "preview_properties")
      return { png: "AA==", width: 100, height: 50 };
    if (msg.action === "save_properties") return { saved: true };
  });
  p.selectLayer("dynamic");
  assert.equal(p.el("left").disabled, true);
  assert.equal(p.el("property-left").disabled, false);
  assert.equal(p.el("property-left").value, "{{ room_x ~ '%' }}");
  p.el("property-variables").value = '{"room_x":58,"room_y":40}';
  p.el("property-variables").dispatchEvent(new Event("input"));
  assert.ok(p.unsaved());
  await p.propertyAction(false);
  const preview = calls.find((x) => x.action === "preview_properties");
  assert.equal(preview.layer_id, "dynamic");
  assert.equal(preview.properties.variables.room_x, 58);
  assert.match(p.el("preview").src, /data:image\/png;base64/);
  assert.ok(p.propertyDirty);
  globalThis.confirm = () => false;
  await p.propertyAction(true);
  assert.equal(calls.filter((x) => x.action === "save_properties").length, 0);
  globalThis.confirm = () => true;
  await p.propertyAction(true);
  assert.equal(calls.filter((x) => x.action === "save_properties").length, 1);
  assert.ok(!p.propertyDirty);
});

test("inspector preserves failed drafts, rejects bad JSON and guards layer switching", async () => {
  const { p, calls } = await panel(inspectorModel(), async (msg, data) => {
    if (msg.action === "list") return [{ entry_id: "a", title: data.title }];
    if (msg.action === "get") return structuredClone(data);
    throw new Error("Undefined variable");
  });
  p.selectLayer("dynamic");
  p.el("property-left").value = "{{ invalid }}";
  p.el("property-left").dispatchEvent(new Event("input"));
  await p.propertyAction(false);
  assert.match(p.el("property-status").textContent, /Undefined variable/);
  assert.ok(p.propertyDirty);
  globalThis.confirm = () => false;
  assert.equal(p.selectLayer("root"), false);
  assert.equal(p.selected, "dynamic");
  p.el("property-variables").value = "[]";
  const count = calls.length;
  await p.propertyAction(false);
  assert.equal(calls.length, count);
  assert.match(p.el("property-status").textContent, /JSON object/);
  globalThis.confirm = () => true;
  p.selectLayer("root");
  assert.ok(!p.propertyDirty);
  assert.equal(p.selected, "root");
});

test("inspector restore sends only an explicit confirmed reset", async () => {
  const m = inspectorModel();
  m.layers[1].property_override = true;
  const { p, calls } = await panel(m);
  p.selectLayer("dynamic");
  assert.equal(p.el("reset-properties").disabled, false);
  globalThis.confirm = () => false;
  await p.propertyAction(true, true);
  assert.equal(calls.filter((x) => x.action === "save_properties").length, 0);
  globalThis.confirm = () => true;
  await p.propertyAction(true, true);
  const msg = calls.find((x) => x.action === "save_properties");
  assert.equal(msg.layer_id, "dynamic");
  assert.equal(msg.reset_properties, true);
});

function treeModel() {
  const m = inspectorModel();
  m.object_tree = [
    {
      id: "root",
      kind: "group",
      root_id: "root",
      children: [
        {
          id: "root.child",
          kind: "group",
          root_id: "root",
          nested: true,
          properties: {
            left: "{{ local_x }}%",
            top: "20%",
            variables: { local_x: 10 },
          },
          children: [
            {
              id: "root.child.leaf",
              kind: "icon",
              root_id: "root",
              nested: true,
              properties: { left: 0, top: 0, variables: {} },
              children: [],
            },
          ],
        },
      ],
    },
    { id: "dynamic", kind: "icon", root_id: "dynamic", children: [] },
  ];
  return m;
}
const treeRow = (p, id) =>
  Array.from(p.el("layers").querySelectorAll('[role="treeitem"]')).find(
    (row) => row.nodeId === id,
  );

test("object tree preserves hierarchy and nested selection stays read-only", async () => {
  const { p, calls } = await panel(treeModel());
  assert.equal(p.el("layers").getAttribute("role"), "tree");
  assert.equal(treeRow(p, "root.child.leaf").getAttribute("aria-level"), "3");
  assert.equal(treeRow(p, "root").getAttribute("aria-expanded"), "true");
  treeRow(p, "root.child").click();
  assert.equal(p.selected, "root.child");
  assert.equal(p.el("property-left").value, "{{ local_x }}%");
  assert.equal(p.el("property-left").disabled, true);
  assert.equal(p.el("save-properties").disabled, true);
  assert.equal(p.el("left").disabled, true);
  assert.match(p.el("property-context").textContent, /Child of root/);
  await p.propertyAction(true);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  p.toggleTree("root");
  assert.equal(treeRow(p, "root.child"), undefined);
  assert.equal(p.selected, "root.child");
  p.el("search").value = "LEAF";
  p.layerOptions();
  assert.equal(p.treeItems.length, 3);
  assert.ok(treeRow(p, "root") && treeRow(p, "root.child"));
  p.el("search").value = "";
  p.layerOptions();
  assert.equal(p.treeItems.length, 2);
  p.el("expand-tree").click();
  assert.equal(p.treeItems.length, 4);
  p.el("collapse-tree").click();
  assert.equal(p.treeItems.length, 2);
});

test("tree keyboard navigation, safe labels and unsaved property guard", async () => {
  const m = treeModel();
  m.object_tree[0].children[0].children.push({
    id: "<img src=x onerror=alert(1)>",
    kind: "text",
    root_id: "root",
    nested: true,
    properties: { left: 0, top: 0, variables: {} },
    children: [],
  });
  const { p } = await panel(m);
  assert.equal(p.el("layers").querySelector("img"), null);
  treeRow(p, "root").dispatchEvent(
    new KeyboardEvent("keydown", { key: "ArrowRight", bubbles: true }),
  );
  assert.equal(p.shadowRoot.activeElement.nodeId, "root.child");
  treeRow(p, "root.child").dispatchEvent(
    new KeyboardEvent("keydown", { key: "Enter", bubbles: true }),
  );
  assert.equal(p.selected, "root.child");
  treeRow(p, "root.child").dispatchEvent(
    new KeyboardEvent("keydown", { key: "ArrowLeft", bubbles: true }),
  );
  assert.equal(treeRow(p, "root.child").getAttribute("aria-expanded"), "false");
  p.selectLayer("dynamic");
  p.el("property-left").value = "{{ custom }}";
  p.el("property-left").dispatchEvent(new Event("input"));
  globalThis.confirm = () => false;
  treeRow(p, "root").click();
  assert.equal(p.selected, "dynamic");
  assert.ok(p.propertyDirty);
  assert.equal(treeRow(p, "dynamic").getAttribute("aria-selected"), "true");
});

test("pane resizing clamps widths, cancels safely and persists only in browser", async () => {
  window.localStorage.removeItem("image-compositor-editor-pane-sizes-v1");
  const { p, calls } = await panel();
  p.getBoundingClientRect = () => ({ width: 1366 });
  p.applyPaneSizes();
  const initialCalls = calls.length;
  p.keyPaneResize(
    { key: "ArrowLeft", preventDefault() {}, shiftKey: true },
    "properties",
  );
  assert.equal(p.paneWidths.properties, 390);
  p.keyPaneResize(
    { key: "ArrowRight", preventDefault() {}, shiftKey: false },
    "tree",
  );
  assert.equal(p.paneWidths.tree, 230);
  p.setPaneSize("tree", 99999);
  let g = p.paneGeometry();
  assert.ok(g.available - g.tree - g.properties >= 320);
  assert.ok(g.tree <= 560);
  p.el("reset-panes").click();
  assert.deepEqual(p.paneWidths, { tree: 220, properties: 340 });
  const divider = p.el("tree-divider");
  p.beginPaneResize(
    { pointerId: 1, clientX: 220, button: 0, preventDefault() {} },
    "tree",
    divider,
  );
  p.movePaneResize({ pointerId: 1, clientX: 280 });
  assert.equal(p.paneWidths.tree, 280);
  p.finishPaneResize({ pointerId: 2 });
  assert.ok(p.paneDrag);
  p.finishPaneResize({ pointerId: 1 }, true);
  assert.equal(p.paneWidths.tree, 220);
  p.beginPaneResize(
    { pointerId: 3, clientX: 220, button: 2, preventDefault() {} },
    "tree",
    divider,
  );
  assert.equal(p.paneDrag, null);
  p.setPaneSize("height", 240);
  p.storePaneSizes();
  assert.equal(calls.length, initialCalls);
  const saved = JSON.parse(
    window.localStorage.getItem("image-compositor-editor-pane-sizes-v1"),
  );
  assert.equal(saved.height, 240);
  const next = await panel();
  assert.equal(next.p.treeHeight, 240);
  assert.equal(next.p.paneWidths.tree, 220);
  window.localStorage.removeItem("image-compositor-editor-pane-sizes-v1");
});

test("narrow pane geometry stacks without losing preferred widths", async () => {
  const { p } = await panel();
  p.paneWidths = { tree: 300, properties: 400 };
  p.getBoundingClientRect = () => ({ width: 500 });
  p.applyPaneSizes();
  assert.equal(p.el("workspace").dataset.stacked, "true");
  p.getBoundingClientRect = () => ({ width: 1600 });
  p.applyPaneSizes();
  assert.equal(p.el("workspace").dataset.stacked, "false");
  assert.equal(p.style.getPropertyValue("--property-width"), "400px");
  assert.equal(p.style.getPropertyValue("--tree-width"), "300px");
});

test("YAML mode uses a separate workspace and restores panes with discard protection", async () => {
  const { p } = await panel(model(), sourceHandler);
  p.paneWidths = { tree: 260, properties: 400 };
  p.applyPaneSizes();
  await p.openSources();
  assert.equal(p.el("source-panel").parentElement, p.el("workspace"));
  assert.equal(p.el("workspace").dataset.yaml, "true");
  assert.equal(p.el("source-panel").hidden, false);
  assert.match(p.el("preview-help").textContent, /unsaved edits/);
  p.el("source-text").value += "\n# draft";
  p.el("source-text").dispatchEvent(new Event("input"));
  globalThis.confirm = () => false;
  p.el("close-source").click();
  assert.equal(p.el("workspace").dataset.yaml, "true");
  assert.ok(p.sourceDirty);
  globalThis.confirm = () => true;
  await p.sourceAction(true);
  assert.equal(p.el("workspace").dataset.yaml, "true");
  assert.equal(p.el("source-panel").hidden, false);
  p.el("close-source").click();
  assert.equal(p.el("workspace").dataset.yaml, "false");
  assert.equal(p.el("source-panel").hidden, true);
  assert.deepEqual(p.paneWidths, { tree: 260, properties: 400 });
});

test("native editor-save uses the existing explicit YAML confirmation once", async () => {
  const { p, calls } = await panel(model(), sourceHandler);
  await p.openSources();
  p.el("source-text").value += "\n# native shortcut";
  p.el("source-text").dispatchEvent(new Event("input"));
  globalThis.confirm = () => false;
  p.el("source-text").dispatchEvent(
    new window.CustomEvent("editor-save", { bubbles: true, composed: true }),
  );
  assert.equal(calls.filter((c) => c.action === "save_source").length, 0);
  globalThis.confirm = () => true;
  p.el("source-text").dispatchEvent(
    new window.CustomEvent("editor-save", { bubbles: true, composed: true }),
  );
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(calls.filter((c) => c.action === "save_source").length, 1);
});

test("compact tree density is browser-local and does not save or discard drafts", async () => {
  window.localStorage.removeItem("image-compositor-editor-tree-view-v1");
  const { p, calls } = await panel(treeModel());
  assert.equal(p.el("workspace").dataset.treeDensity, "compact");
  p.selectLayer("dynamic");
  p.el("property-left").value = "{{ custom }}";
  p.el("property-left").dispatchEvent(new Event("input"));
  const count = calls.length;
  p.el("tree-density").value = "comfortable";
  p.el("tree-density").dispatchEvent(new Event("change"));
  assert.equal(p.el("workspace").dataset.treeDensity, "comfortable");
  assert.equal(calls.length, count);
  assert.ok(p.propertyDirty);
  assert.equal(p.el("property-left").value, "{{ custom }}");
  assert.deepEqual(
    JSON.parse(
      window.localStorage.getItem("image-compositor-editor-tree-view-v1"),
    ),
    { density: "comfortable" },
  );
  const next = await panel();
  assert.equal(next.p.el("tree-density").value, "comfortable");
  window.localStorage.removeItem("image-compositor-editor-tree-view-v1");
});

test("short child labels retain exact IDs, type icons, counts and accessible states", async () => {
  const { p } = await panel(treeModel());
  const child = treeRow(p, "root.child");
  assert.equal(child.querySelector(".tree-label").textContent, "child");
  assert.equal(child.getAttribute("aria-label"), "root.child");
  assert.match(child.title, /root.child/);
  assert.equal(
    treeRow(p, "root").querySelector(".tree-child-count").textContent,
    "1",
  );
  assert.ok(treeRow(p, "dynamic").querySelector("svg"));
  assert.equal(
    treeRow(p, "dynamic").querySelector(".tree-state").textContent,
    "ƒ",
  );
  assert.match(treeRow(p, "dynamic").getAttribute("aria-description"), /Jinja/);
  p.selectLayer("root.child");
  assert.match(p.el("tree-selection").textContent, /root.child/);
});

test("reveal selected clears filters and opens ancestors without losing a draft", async () => {
  const { p, calls } = await panel(treeModel());
  p.selectLayer("root.child.leaf");
  p.el("collapse-tree").click();
  p.el("search").value = "dynamic";
  p.layerOptions(true);
  const count = calls.length;
  p.el("reveal-selected").click();
  assert.equal(p.el("search").value, "");
  assert.ok(treeRow(p, "root.child.leaf"));
  assert.equal(p.shadowRoot.activeElement.nodeId, "root.child.leaf");
  assert.equal(calls.length, count);
  p.selectLayer("dynamic");
  p.el("property-left").value = "{{ draft }}";
  p.el("property-left").dispatchEvent(new Event("input"));
  p.el("search").value = "root";
  p.layerOptions();
  p.revealSelected();
  assert.equal(p.el("property-left").value, "{{ draft }}");
  assert.ok(p.propertyDirty);
});

test("search counts, clear shortcut and forced branches preserve collapse choices", async () => {
  const { p } = await panel(treeModel());
  p.el("collapse-tree").click();
  const collapsed = [...p.collapsedNodes];
  p.el("search").value = "leaf";
  p.layerOptions(true);
  assert.equal(p.el("tree-count").textContent, "1 match · 3 shown");
  assert.equal(p.el("collapse-tree").disabled, true);
  assert.equal(
    treeRow(p, "root.child.leaf").querySelector("mark").textContent,
    "leaf",
  );
  p.toggleTree("root");
  assert.deepEqual([...p.collapsedNodes], collapsed);
  p.el("search").dispatchEvent(
    new KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
  );
  assert.equal(p.el("search").value, "");
  assert.equal(p.treeItems.length, 2);
  assert.equal(p.el("tree-count").textContent, "4 objects");
  assert.equal(p.el("clear-tree-search").hidden, true);
  p.el("search").value = "nonexistent";
  p.layerOptions();
  assert.match(p.el("layers").textContent, /No matching objects/);
  assert.equal(p.el("clear-tree-search").hidden, false);
  p.el("clear-tree-search").click();
  assert.equal(p.treeItems.length, 2);
});

function editSource(p, text) {
  p.el("source-text").value = text;
  p.el("source-text").dispatchEvent(new Event("input"));
}
const tick = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms));

test("YAML draft preview sends exact include text without saves or blocking typing", async () => {
  let finish;
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "preview_source"
      ? new Promise((resolve) => {
          finish = resolve;
        })
      : sourceHandler(m, d),
  );
  await p.openSources();
  p.el("auto-preview-source").checked = false;
  p.el("source-files").value = "layers.yaml";
  p.selectSource();
  const text =
    "# exact include\n- id: lamp\n  text: '{{ states(\"sensor.temp\") }}'\n";
  editSource(p, text);
  const run = p.requestSourcePreview();
  assert.equal(p.el("source-text").disabled, false);
  assert.equal(p.el("preview-source").disabled, true);
  assert.equal(p.pending, false);
  const request = calls.at(-1);
  assert.deepEqual(request, {
    type: "image_compositor/editor",
    action: "preview_source",
    entry_id: "a",
    filename: "layers.yaml",
    text,
    source_revision: "raw-one",
    settings_revision: "settings-one",
    apply_saved_overrides: true,
  });
  finish({ ...sourceHandler(request), canvas: { width: 40, height: 100 } });
  await run;
  assert.equal(p.sourceDirty, true);
  assert.equal(p.model.canvas.width, 100);
  assert.equal(p.sourcePreviewCanvas.width, 40);
  assert.match(p.el("preview").src, /data:image\/png;base64/);
  assert.match(p.el("preview-status").textContent, /Unsaved YAML preview/);
  assert.equal(
    calls.filter((c) =>
      ["save", "save_properties", "save_source"].includes(c.action),
    ).length,
    0,
  );
  p.el("close-source").click();
  assert.equal(p.sourcePreviewCanvas, null);
  assert.match(p.el("preview").src, /image_proxy/);
});

test("YAML previews reject stale responses after edit, file switch and close", async () => {
  let finish;
  const { p } = await panel(model(), (m, d) =>
    m.action === "preview_source"
      ? new Promise((resolve) => {
          finish = () => resolve(sourceHandler(m));
        })
      : sourceHandler(m, d),
  );
  await p.openSources();
  p.el("auto-preview-source").checked = false;
  let run = p.requestSourcePreview();
  editSource(p, "# newer draft");
  finish();
  await run;
  assert.equal(p.draftImage, null);
  run = p.requestSourcePreview();
  globalThis.confirm = () => false;
  p.el("source-files").value = "layers.yaml";
  p.selectSource();
  assert.equal(p.sourceFile, "scene.yaml");
  finish();
  await run;
  assert.ok(p.sourcePreviewFrame);
  run = p.requestSourcePreview();
  globalThis.confirm = () => true;
  p.el("source-files").value = "layers.yaml";
  p.selectSource();
  finish();
  await run;
  assert.equal(p.draftImage, null);
  run = p.requestSourcePreview();
  p.el("close-source").click();
  finish();
  await run;
  assert.equal(p.draftImage, null);
  assert.equal(p.yamlMode, false);
});

test("YAML source-only comparison, errors and bad responses preserve last successful draft", async () => {
  let fail = false,
    bad = false;
  const { p, calls } = await panel(model(), (m, d) => {
    if (m.action !== "preview_source") return sourceHandler(m, d);
    if (fail) throw new Error("Invalid Jinja");
    return bad
      ? { png: "bad?", canvas: { width: 20, height: 20 } }
      : sourceHandler(m);
  });
  await p.openSources();
  p.el("auto-preview-source").checked = false;
  p.el("source-preview-overrides").checked = false;
  p.el("source-preview-overrides").dispatchEvent(new Event("change"));
  editSource(p, "# candidate");
  await p.requestSourcePreview();
  assert.equal(calls.at(-1).apply_saved_overrides, false);
  assert.match(p.el("preview-status").textContent, /source only/);
  const last = p.draftImage;
  fail = true;
  await p.requestSourcePreview();
  assert.equal(p.draftImage, last);
  assert.match(
    p.el("preview-status").textContent,
    /Last successful draft retained/,
  );
  assert.equal(p.el("source-text").value, "# candidate");
  assert.ok(p.sourceDirty);
  fail = false;
  bad = true;
  await p.requestSourcePreview();
  assert.equal(p.draftImage, last);
  assert.match(
    p.el("source-status").textContent,
    /Invalid YAML preview response/,
  );
});

test("YAML auto preview debounces, queues one new draft and does not retry failures", async () => {
  let finish,
    failure = false;
  const { p, calls } = await panel(model(), (m, d) => {
    if (m.action !== "preview_source") return sourceHandler(m, d);
    if (failure) throw new Error("Invalid draft");
    return new Promise((resolve) => {
      finish = () => resolve(sourceHandler(m));
    });
  });
  await p.openSources();
  editSource(p, "# first");
  await tick(300);
  editSource(p, "# second");
  await tick(750);
  assert.equal(calls.filter((c) => c.action === "preview_source").length, 0);
  await tick(350);
  assert.equal(calls.at(-1).text, "# second");
  editSource(p, "# third");
  await tick(1100);
  assert.equal(calls.filter((c) => c.action === "preview_source").length, 1);
  finish();
  await tick();
  failure = true;
  await tick(1100);
  assert.equal(calls.filter((c) => c.action === "preview_source").length, 2);
  assert.match(p.el("source-status").textContent, /Invalid draft/);
  await tick(1100);
  assert.equal(calls.filter((c) => c.action === "preview_source").length, 2);
  editSource(p, "# cancel pending");
  p.el("auto-preview-source").checked = false;
  p.el("auto-preview-source").dispatchEvent(new Event("change"));
  await tick(1100);
  assert.equal(calls.filter((c) => c.action === "preview_source").length, 2);
});

test("YAML draft image can repair missing live model without mutating helper readiness", async () => {
  const { p } = await panel(model(), sourceHandler);
  await p.openSources();
  p.el("auto-preview-source").checked = false;
  p.model = null;
  await p.requestSourcePreview();
  assert.match(p.el("preview").src, /data:image\/png;base64/);
  assert.equal(p.model, null);
});

test("YAML override-mode changes and scene loads invalidate in-flight images", async () => {
  let finish;
  const { p } = await panel(model(), (m, d) =>
    m.action === "preview_source"
      ? new Promise((resolve) => {
          finish = () => resolve(sourceHandler(m));
        })
      : sourceHandler(m, d),
  );
  await p.openSources();
  p.el("auto-preview-source").checked = false;
  let run = p.requestSourcePreview();
  p.el("source-preview-overrides").checked = false;
  p.el("source-preview-overrides").dispatchEvent(new Event("change"));
  finish();
  await run;
  assert.equal(p.draftImage, null);
  run = p.requestSourcePreview();
  await p.load();
  finish();
  await run;
  assert.equal(p.draftImage, null);
  assert.equal(p.sourceData, null);
});

function overrideHandler(m, d) {
  if (m.action === "overrides")
    return {
      settings_revision: "settings-one",
      groups: [
        {
          kind: "position",
          present: true,
          bound: true,
          binding: "scene.yaml",
          total: 1,
          rows: [
            {
              id: "root",
              value: '{"left":20,"top":30}',
              status: "applies when visible",
              removable: true,
            },
          ],
        },
        {
          kind: "properties",
          present: true,
          bound: false,
          binding: "old.yaml",
          total: 1,
          rows: [
            {
              id: "<bad>",
              value: '{"left":"{{ bad }}"}',
              status: "inactive binding",
              removable: true,
            },
          ],
        },
      ],
    };
  if (m.action === "remove_overrides") return { saved: true };
  return sourceHandler(m, d);
}
test("override manager inspects private values, filters and removes only explicitly confirmed entries", async () => {
  const { p, calls } = await panel(model(), overrideHandler);
  await p.openOverrides();
  assert.equal(p.el("workspace").hidden, true);
  assert.equal(p.el("override-panel").hidden, false);
  assert.equal(p.el("override-groups").querySelector("bad"), null);
  assert.match(p.el("override-groups").textContent, /inactive binding/);
  assert.match(p.el("override-groups").textContent, /{{ bad }}/);
  p.el("override-search").value = "root";
  p.el("override-search").dispatchEvent(new Event("input"));
  assert.equal(p.el("override-groups").querySelectorAll("details").length, 1);
  const selection = { targets: [{ kind: "position", layer_id: "root" }] };
  globalThis.confirm = () => false;
  await p.removeOverrides(selection);
  assert.equal(calls.filter((c) => c.action === "remove_overrides").length, 0);
  globalThis.confirm = () => true;
  await p.removeOverrides(selection);
  const req = calls.find((c) => c.action === "remove_overrides");
  assert.equal(req.settings_revision, "settings-one");
  assert.deepEqual(req.override_targets, selection.targets);
  assert.equal(req.clear_override_kinds, undefined);
  assert.equal(p.managerOpen, true);
  p.closeOverrides();
  assert.equal(p.el("workspace").hidden, false);
});
test("override manager rejects mixed drafts and preserves stale removal failures without retry", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "remove_overrides"
      ? Promise.reject(new Error("Settings changed"))
      : overrideHandler(m, d),
  );
  p.move("root", 50, 50);
  await p.openOverrides();
  assert.equal(p.managerOpen, false);
  p.travel(false);
  await p.openOverrides();
  await p.removeOverrides({ clear: ["properties"] });
  assert.match(p.el("override-status").textContent, /Settings changed/);
  assert.equal(calls.filter((c) => c.action === "remove_overrides").length, 1);
  assert.ok(p.managerData);
  assert.equal(p.pending, false);
  p.closeOverrides();
  await p.openSources();
  await p.openOverrides();
  assert.equal(p.managerOpen, false);
});
test("override manager clears groups only via explicit selection and ignores late scene responses", async () => {
  let finish;
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "overrides"
      ? new Promise((r) => (finish = () => r(overrideHandler(m, d))))
      : overrideHandler(m, d),
  );
  const run = p.openOverrides();
  await p.load();
  finish();
  await run;
  assert.equal(p.managerOpen, false);
  assert.equal(p.managerData, null);
  p._hass.callWS = async (m) => {
    calls.push(m);
    return overrideHandler(m, model());
  };
  await p.openOverrides();
  await p.removeOverrides(null);
  assert.deepEqual(
    calls.find((c) => c.action === "remove_overrides").clear_override_kinds,
    ["position", "properties"],
  );
});

const sourceWithLocations = (m, d) =>
  m.action === "sources"
    ? {
        ...sourceHandler(m, d),
        locations: {
          ids: {
            root: [
              {
                filename: "layers.yaml",
                line: 2,
                kind: "instance",
                template: "badge",
              },
            ],
            child: [{ filename: "layers.yaml", line: 1, kind: "id" }],
          },
          templates: {
            badge: [{ filename: "scene.yaml", line: 1, kind: "template" }],
          },
        },
      }
    : sourceHandler(m, d);
test("find in YAML opens include and shared component locations without saving or rewriting IDs", async () => {
  const { p, calls } = await panel(model(), sourceWithLocations);
  let line;
  p.el("source-text").revealLine = async (n) => {
    line = n;
    return true;
  };
  await p.findSource();
  assert.equal(p.yamlMode, true);
  assert.equal(p.sourceFile, "layers.yaml");
  assert.equal(line, 2);
  assert.equal(p.sourceTargets.length, 2);
  assert.equal(p.sourceDirty, false);
  p.el("source-location").value = "1";
  await p.revealSource();
  assert.equal(p.sourceFile, "scene.yaml");
  assert.equal(line, 1);
  assert.equal(calls.filter((c) => c.action.startsWith("save")).length, 0);
  assert.match(p.el("source-location-note").textContent, /Duplicate IDs/);
});
test("generated child navigation shows enclosing instance, protects drafts and does not guess child locations", async () => {
  const m = model();
  m.object_tree = [
    {
      id: "root",
      kind: "group",
      children: [
        {
          id: "root/part",
          kind: "shape",
          root_id: "root",
          nested: true,
          children: [],
        },
      ],
    },
  ];
  const { p } = await panel(m, sourceWithLocations);
  p.selectLayer("root/part");
  p.el("source-text").revealLine = async () => true;
  await p.findSource();
  assert.match(p.el("source-location-note").textContent, /Generated object/);
  assert.equal(p.sourceTargets[0].label, "Enclosing instance: root");
  editSource(p, "# draft");
  globalThis.confirm = () => false;
  p.el("source-location").value = "1";
  await p.revealSource();
  assert.equal(p.sourceFile, "layers.yaml");
  assert.equal(p.el("source-text").value, "# draft");
  p.el("close-source").click();
  assert.equal(p.yamlMode, true);
});

test("source navigation treats prototype-like IDs as data and does not jump into an edited file", async () => {
  const m = model();
  m.layers[0].id = "constructor";
  const { p } = await panel(m, sourceWithLocations);
  p.el("source-text").revealLine = async () => true;
  await p.findSource();
  assert.equal(p.sourceTargets.length, 0);
  assert.match(p.el("source-location-note").textContent, /No literal/);
  p.el("close-source").click();
  p.model.layers[0].id = "root";
  p.selected = "root";
  await p.findSource();
  editSource(p, "# extra line\n# draft");
  await p.revealSource();
  assert.match(
    p.el("source-status").textContent,
    /changed after source locations/,
  );
  assert.ok(p.sourceDirty);
});

function fullPropertyModel() {
  const m = treeModel();
  for (const node of [
    m.layers[0],
    m.object_tree[0],
    ...m.object_tree[0].children,
  ]) {
    node.source_fields = {
      shape: "rectangle",
      shape_style: { width: 10, height: 10, fill: "red" },
      layout: { left: "25%", top: "50%", width: "auto", anchor: "center" },
      variables: { x: 25 },
      opacity: 1,
      rotation: 0,
      hue: 0,
      saturation: 1,
      blend_mode: "normal",
      conditions: [],
    };
    node.fields = structuredClone(node.source_fields);
    node.property_patch = {};
    node.properties_editable = true;
    node.coordinate_space = { width: 40, height: 20 };
    node.source_properties = { left: "25%", top: "50%", variables: { x: 25 } };
    node.properties = structuredClone(node.source_properties);
  }
  return m;
}
function fieldEdit(p, id, value) {
  p.el(id).value = value;
  p.el(id).dispatchEvent(new Event("input"));
}
const fullHandler = (msg, m) => {
  if (msg.action === "preview_properties")
    return {
      png: "AA==",
      width: 100,
      height: 50,
      positions: { root: { left: 20, top: 30 } },
    };
  if (msg.action === "save_properties") return { saved: true };
  return sourceHandler(msg, m);
};
test("nested property inspector edits child local coordinates and styles, not its parent", async () => {
  const { p, calls } = await panel(fullPropertyModel(), fullHandler);
  p.selectLayer("root.child");
  assert.equal(p.el("property-left").disabled, false);
  assert.equal(p.el("left").disabled, true);
  assert.match(
    p.el("property-context").textContent,
    /local coordinates.*40 × 20/,
  );
  fieldEdit(p, "property-left", "{{ x }}%");
  const content = JSON.parse(p.el("property-content").value);
  content.shape_style.fill = "blue";
  fieldEdit(p, "property-content", JSON.stringify(content));
  await p.propertyAction(false);
  const preview = calls.find((c) => c.action === "preview_properties");
  assert.equal(preview.layer_id, "root.child");
  assert.equal(preview.properties.left, "{{ x }}%");
  assert.deepEqual(preview.properties.fields, {
    shape_style: { fill: "blue" },
  });
  assert.equal(preview.properties.variables, undefined);
  await p.propertyAction(true);
  assert.equal(
    calls.find((c) => c.action === "save_properties").layer_id,
    "root.child",
  );
  assert.equal(p.selected, "root.child");
});
test("appearance fields and content blocks produce minimal non-destructive patches", async () => {
  const { p, calls } = await panel(fullPropertyModel(), fullHandler);
  fieldEdit(p, "property-opacity", "{{ states('sensor.dim') | float }}");
  fieldEdit(p, "property-width", "80%");
  p.el("property-anchor").value = "top_left";
  p.el("property-anchor").dispatchEvent(new Event("change"));
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.deepEqual(patch, {
    fields: {
      opacity: "{{ states('sensor.dim') | float }}",
      layout: { width: "80%", anchor: "top_left" },
    },
  });
  assert.equal(patch.left, undefined);
  assert.equal(patch.variables, undefined);
});
test("full patch round trips Jinja, unsets and variable maps without erasing quick edits", async () => {
  const { p, calls } = await panel(fullPropertyModel(), fullHandler);
  fieldEdit(
    p,
    "property-patch",
    JSON.stringify({
      fields: {
        layout: { left: "{{ data.x }}%" },
        variables: { data: { x: 60 } },
        shape_style: { fill: "blue" },
      },
      unset: [["shape_style", "stroke"]],
    }),
  );
  assert.equal(p.el("property-left").value, "{{ data.x }}%");
  assert.equal(JSON.parse(p.el("property-variables").value).data.x, 60);
  fieldEdit(p, "property-left", "70%");
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.equal(patch.left, "70%");
  assert.equal(patch.fields.layout.left, undefined);
  assert.equal(patch.fields.shape_style.fill, "blue");
  assert.deepEqual(patch.unset, [["shape_style", "stroke"]]);
});
test("conditions, animation and invalid JSON retain drafts and require explicit confirmation", async () => {
  const { p, calls } = await panel(fullPropertyModel(), fullHandler);
  fieldEdit(
    p,
    "property-conditions",
    '[{"condition":"state","entity_id":"light.office","state":"on"}]',
  );
  fieldEdit(p, "property-animation", '{"rotation":{"from":0,"to":360}}');
  fieldEdit(p, "property-content", "{broken");
  await p.propertyAction(true);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  fieldEdit(p, "property-content", JSON.stringify(p.model.layers[0].fields));
  // This is not a content-only object, so it remains guarded until corrected.
  await p.propertyAction(false);
  assert.equal(
    calls.filter((c) => c.action === "preview_properties").length,
    0,
  );
  fieldEdit(
    p,
    "property-content",
    JSON.stringify({
      shape: "rectangle",
      shape_style: { width: 10, height: 10, fill: "green" },
    }),
  );
  globalThis.confirm = () => false;
  await p.propertyAction(true);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  globalThis.confirm = () => true;
  await p.propertyAction(true);
  const patch = calls.find((c) => c.action === "save_properties").properties;
  assert.equal(patch.fields.animate.rotation.to, 360);
  assert.equal(patch.fields.conditions[0].entity_id, "light.office");
});
test("prototype-like variables and SVG IDs stay data rather than mutating object prototypes", async () => {
  const { p, calls } = await panel(fullPropertyModel(), fullHandler);
  fieldEdit(
    p,
    "property-patch",
    '{"fields":{"variables":{"__proto__":{"safe":true}},"svg_elements":{"constructor":{"opacity":0.5}}}}',
  );
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.equal(Object.hasOwn(patch.fields.variables, "__proto__"), true);
  assert.equal({}.safe, undefined);
  fieldEdit(p, "property-opacity", "0.5");
  await p.propertyAction(false);
  assert.equal({}.safe, undefined);
});

function canvasModel() {
  const m = fullPropertyModel();
  Object.assign(m.layers[0], {
    geometry: {
      left: 10,
      top: 10,
      width: 20,
      height: 10,
      rotation: 0,
      native: true,
    },
    transform_editable: true,
  });
  return m;
}
function gesture(p, kind, x, y) {
  const button = p.el("stage").querySelector(`[data-transform=${kind}]`);
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  return p.beginTransform({
    target: button,
    pointerId: 8,
    button: 0,
    isPrimary: true,
    clientX: x,
    clientY: y,
    preventDefault() {},
  });
}
test("canvas transform handles draft proportional width, preserve numeric anchors and never autosave", async () => {
  const m = canvasModel();
  m.overrides = { root: { left: 20, top: 30 } };
  const { p, calls } = await panel(m, fullHandler);
  assert.ok(p.el("stage").querySelector("[data-transform=resize]"));
  gesture(p, "resize", 30, 20);
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 25 });
  p.endTransform({ pointerId: 8 });
  const patch = JSON.parse(p.el("property-patch").value);
  assert.equal(patch.fields.layout.width, 40);
  assert.equal(patch.left, "20%");
  assert.equal(patch.top, "30%");
  assert.ok(p.propertyDirty);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  await p.propertyAction(true);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 1);
});
test("rotation snap and pointer cancellation restore the entire prior property draft", async () => {
  const { p } = await panel(canvasModel(), fullHandler);
  gesture(p, "rotate", 30, 10);
  p.transformMove({ pointerId: 8, clientX: 25, clientY: 25, shiftKey: true });
  const angle = JSON.parse(p.el("property-patch").value).fields.rotation;
  assert.equal(angle % 15, 0);
  assert.ok(p.el("save-properties").disabled);
  p.cancelTransform();
  assert.equal(p.el("property-patch").value, "{}");
  assert.equal(p.propertyDirty, false);
  assert.equal(p.canvasDraftGeometry, null);
});
test("canvas selection is reverse draw-order bounds based and dynamic/nested handles stay protected", async () => {
  const m = canvasModel();
  m.layers[1].geometry = {
    left: 10,
    top: 10,
    width: 20,
    height: 10,
    rotation: 0,
    native: true,
  };
  const { p } = await panel(m, fullHandler);
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  p.canvasSelect({ clientX: 15, clientY: 15, target: p.el("stage") });
  assert.equal(p.selected, "dynamic");
  assert.equal(p.el("stage").querySelector("[data-transform]"), null);
  p.selectLayer("root.child");
  assert.equal(p.el("stage").querySelector(".selection-box"), null);
});

function structuralHandler(msg, data) {
  if (msg.action === "structure")
    return { operations: [], settings_revision: "settings-one", problem: null };
  if (msg.action === "reset_structure" || msg.action === "save_structure")
    return { saved: true };
  if (msg.action === "preview_structure")
    return {
      operations: [
        ...msg.structure_operations,
        ...(msg.structure_edit ? [msg.structure_edit] : []),
      ],
      png: "AA==",
      object_tree: [
        { id: "root", kind: "text", root_id: "root", children: [] },
        { id: "added", kind: "text", root_id: "added", children: [] },
      ],
      selected_id: "added",
    };
  return sourceHandler(msg, data);
}
test("structural edits preview before confirmed save, and source/other drafts stay separate", async () => {
  const { p, calls } = await panel(model(), structuralHandler);
  await p.openStructure();
  await p.structureRequest({
    action: "add",
    layer: { id: "added", text: "Added" },
  });
  assert.ok(p.structureDirty);
  assert.equal(p.selected, "added");
  assert.equal(p.model.layers[0].editable, false);
  assert.equal(calls.filter((c) => c.action === "save_structure").length, 0);
  globalThis.confirm = () => false;
  await p.structureRequest(null, true);
  assert.ok(p.structureDirty);
  globalThis.confirm = () => true;
  await p.structureRequest(null, true);
  const req = calls.find((c) => c.action === "save_structure");
  assert.equal(req.expected_revision, "one");
  assert.equal(req.structure_operations.length, 1);
  assert.equal(p.structureMode, false);
  assert.equal(p.structureDirty, false);
});
test("structural preview failure retains journal, and close/reset require confirmation", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "preview_structure"
      ? Promise.reject(new Error("Missing target"))
      : structuralHandler(m, d),
  );
  await p.openStructure();
  await p.structureRequest({ action: "delete", id: "root" });
  assert.match(p.el("structure-status").textContent, /Missing target/);
  assert.deepEqual(p.structureJournal, []);
  p.el("structure-layer").value = "unfinished";
  p.el("structure-layer").dispatchEvent(new Event("input"));
  assert.ok(p.unsaved());
  globalThis.confirm = () => false;
  p.closeStructure();
  assert.equal(p.structureMode, true);
  await p.resetStructure();
  assert.equal(calls.filter((c) => c.action === "reset_structure").length, 0);
  globalThis.confirm = () => true;
  await p.resetStructure();
  assert.equal(
    calls.find((c) => c.action === "reset_structure").settings_revision,
    "settings-one",
  );
  assert.equal(p.structureMode, false);
});
test("structural sibling reordering is explicit, bounded and does not reparent", async () => {
  const { p, calls } = await panel(model(), structuralHandler);
  await p.openStructure();
  p.selected = "dynamic";
  p.structureMove(-1);
  await tick();
  const req = calls.find((c) => c.action === "preview_structure");
  assert.deepEqual(req.structure_edit, {
    action: "move",
    id: "dynamic",
    before: "root",
  });
  assert.equal(req.structure_edit.parent, undefined);
});

test("reopening structural mode cannot replace its original full model", async () => {
  const { p, calls } = await panel(model(), structuralHandler);
  const original = p.model;
  await p.openStructure();
  const reads = calls.filter((c) => c.action === "structure").length;
  await p.structureRequest();
  assert.equal(p.structureDirty, false);
  await p.openStructure();
  assert.equal(calls.filter((c) => c.action === "structure").length, reads);
  p.closeStructure();
  assert.equal(p.model, original);
});

test("cross-group moves require explicit scope confirmation and preserve identifiers", async () => {
  const m = treeModel();
  const { p, calls } = await panel(m, structuralHandler);
  await p.openStructure();
  assert.ok(treeRow(p, "root").draggable);
  globalThis.confirm = () => false;
  await p.reparentObject("root.child", null, null);
  assert.equal(calls.filter((c) => c.action === "preview_structure").length, 0);
  globalThis.confirm = () => true;
  await p.reparentObject("root.child", null, null);
  assert.deepEqual(
    calls.find((c) => c.action === "preview_structure").structure_edit,
    {
      action: "reparent",
      id: "root.child",
      parent: null,
      before: null,
      coordinates: "local",
    },
  );
});
test("tree drop intent uses real sibling hierarchy and ignores external or self drops", async () => {
  const { p, calls } = await panel(treeModel(), structuralHandler);
  await p.openStructure();
  await p.dropTreeObject("root", "root", "inside");
  await p.reparentObject("root", "root.child", null);
  assert.match(p.el("structure-status").textContent, /descendants/);
  assert.equal(calls.filter((c) => c.action === "preview_structure").length, 0);
  await p.dropTreeObject("dynamic", "root", "before");
  assert.deepEqual(
    calls.find((c) => c.action === "preview_structure").structure_edit,
    { action: "move", id: "dynamic", before: "root" },
  );
  p.clearTreeDrop();
  assert.equal(p.treeDragId, null);
});

const exportedScene = () => ({
  filename: "test-effective.yaml",
  directory: "image_compositor",
  text: "version: 1\ncanvas: {width: 1, height: 1}\nlayers: []\n",
  bytes: 49,
  counts: {
    structural_operations: 2,
    properties_applied: 1,
    properties_ignored: 1,
    positions_applied: 2,
    positions_ignored: 0,
  },
});
test("export requests saved definitions only and leaves drafts intact", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "export_scene"
      ? exportedScene()
      : m.action === "list"
        ? [{ entry_id: "a", title: "Test" }]
        : structuredClone(d),
  );
  let downloaded;
  p.downloadScene = (result) => (downloaded = result);
  p.move("root", 60, 70);
  const draft = structuredClone(p.layouts);
  globalThis.confirm = () => false;
  await p.exportScene();
  assert.equal(calls.filter((c) => c.action === "export_scene").length, 0);
  globalThis.confirm = () => true;
  await p.exportScene();
  const request = calls.find((c) => c.action === "export_scene");
  assert.deepEqual(request, {
    type: "image_compositor/editor",
    action: "export_scene",
    entry_id: "a",
    expected_revision: "one",
  });
  assert.equal(downloaded.filename, "test-effective.yaml");
  assert.deepEqual(p.layouts, draft);
  assert.ok(p.dirty);
  assert.match(p.el("status").textContent, /NEW helper/);
  assert.match(p.el("status").textContent, /applied\/ignored: 1\/1/);
});
test("export failures and stale models cannot trigger a download", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "export_scene"
      ? Promise.reject(new Error("Source changed"))
      : m.action === "list"
        ? [{ entry_id: "a", title: "Test" }]
        : structuredClone(d),
  );
  p.downloadScene = () => assert.fail("No failed download");
  p.model.stale = true;
  p.form();
  assert.equal(p.el("export-scene").disabled, true);
  await p.exportScene();
  assert.equal(calls.filter((c) => c.action === "export_scene").length, 0);
  p.model.stale = false;
  await p.exportScene();
  assert.match(p.el("status").textContent, /Export failed: Source changed/);
  assert.equal(p.pending, false);
});
test("only one export can run, and a superseded response is ignored", async () => {
  let resolve;
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "export_scene"
      ? new Promise((r) => (resolve = r))
      : m.action === "list"
        ? [{ entry_id: "a", title: "Test" }]
        : structuredClone(d),
  );
  p.downloadScene = () => assert.fail("Stale scene download");
  const request = p.exportScene();
  await p.exportScene();
  assert.equal(calls.filter((c) => c.action === "export_scene").length, 1);
  assert.equal(p.el("export-scene").disabled, true);
  p.entryId = "other";
  resolve(exportedScene());
  await request;
  assert.equal(p.pending, false);
});
test("export is unavailable during gestures or in-flight previews", async () => {
  const { p, calls } = await panel();
  for (const key of [
    "drag",
    "transformGesture",
    "previewBusy",
    "sourcePreviewBusy",
  ]) {
    p[key] = true;
    p.form();
    assert.equal(p.el("export-scene").disabled, true, key);
    await p.exportScene();
    p[key] = false;
  }
  assert.equal(calls.filter((c) => c.action === "export_scene").length, 0);
});
test("local YAML downloads release bounded blob URLs on disconnect", async () => {
  const { p } = await panel();
  const created = [],
    revoked = [];
  const create = URL.createObjectURL,
    revoke = URL.revokeObjectURL;
  URL.createObjectURL = (blob) => {
    created.push(blob);
    return `blob:test-${created.length}`;
  };
  URL.revokeObjectURL = (url) => revoked.push(url);
  try {
    for (let i = 0; i < 4; i++) p.downloadScene(exportedScene());
    assert.equal(p.exportUrls.size, 3);
    assert.deepEqual(revoked, ["blob:test-1"]);
    assert.equal(created[0].type, "application/yaml;charset=utf-8");
    assert.equal(await created[0].text(), exportedScene().text);
    assert.equal(p.shadowRoot.querySelectorAll("a[download]").length, 0);
    p.remove();
    assert.equal(p.exportUrls.size, 0);
    assert.equal(revoked.length, 4);
  } finally {
    URL.createObjectURL = create;
    URL.revokeObjectURL = revoke;
  }
});

function nestedCanvasModel() {
  const m = canvasModel(),
    child = m.object_tree[0].children[0];
  child.kind = "shape";
  child.children = [];
  for (const fields of [child.fields, child.source_fields]) {
    fields.layout.left = fields.layout.top = "50%";
    fields.shape_style = { width: 10, height: 4, fill: "red" };
  }
  child.geometry = {
    left: 40,
    top: 26,
    width: 20,
    height: 8,
    rotation: 0,
    native: true,
    parent_left: 10,
    parent_top: 10,
    scale_x: 2,
    scale_y: 2,
    anchor_left: 20,
    anchor_top: 10,
  };
  child.transform_editable = true;
  m.object_tree[0].geometry = m.layers[0].geometry;
  return m;
}
test("nested move converts scene delta to local percentages and saves only child", async () => {
  const { p, calls } = await panel(nestedCanvasModel(), fullHandler);
  p.selectLayer("root.child");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  const patch = p.readPropertyPatch();
  assert.equal(patch.left, "62.5%");
  assert.equal(patch.top, undefined);
  assert.equal(p.canvasDraftGeometry.geometry.left, 50);
  assert.equal(p.el("left").disabled, true);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  await p.propertyAction(true);
  const req = calls.find((c) => c.action === "save_properties");
  assert.equal(req.layer_id, "root.child");
  assert.equal(req.properties.left, "62.5%");
});
test("nested resize uses local width and ignores inactive former-root numeric anchors", async () => {
  const m = nestedCanvasModel();
  m.overrides["root.child"] = { left: 99, top: 99 };
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  gesture(p, "resize", 60, 34);
  p.transformMove({ pointerId: 8, clientX: 70, clientY: 38 });
  p.endTransform({ pointerId: 8 });
  const patch = p.readPropertyPatch();
  assert.equal(patch.fields.layout.width, 20);
  assert.equal(patch.left, undefined);
  assert.equal(patch.top, undefined);
  assert.equal(p.canvasDraftGeometry.geometry.width, 40);
  assert.equal(p.canvasDraftGeometry.geometry.height, 16);
});
test("nested rotation inverts unequal parent scale axes before computing angle", async () => {
  const m = nestedCanvasModel(),
    child = m.object_tree[0].children[0];
  child.geometry.scale_y = 3;
  child.geometry.height = 12;
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  gesture(p, "rotate", 60, 38);
  p.transformMove({ pointerId: 8, clientX: 46, clientY: 47 });
  p.endTransform({ pointerId: 8 });
  assert.ok(Math.abs(p.readPropertyPatch().fields.rotation - 90) < 1e-10);
});
test("nested gestures snap locally, cancel exactly and returning to start restores draft", async () => {
  const { p } = await panel(nestedCanvasModel(), fullHandler);
  p.selectLayer("root.child");
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 26 });
  assert.equal(p.propertyDirty, false);
  assert.equal(p.el("property-patch").value, "{}");
  p.transformMove({ pointerId: 8, clientX: 56, clientY: 26, shiftKey: true });
  assert.equal(p.readPropertyPatch().left, "75%");
  p.endTransform({ pointerId: 8 });
  const previous = p.el("property-patch").value,
    geometry = structuredClone(p.canvasDraftGeometry);
  gesture(p, "resize", 80, 34);
  p.transformMove({ pointerId: 8, clientX: 90, clientY: 38 });
  p.cancelTransform();
  assert.equal(p.el("property-patch").value, previous);
  assert.ok(p.propertyDirty);
  assert.deepEqual(p.canvasDraftGeometry, geometry);
});
test("nested picking is opt-in or Alt-click and obeys reverse object draw order", async () => {
  const m = nestedCanvasModel();
  m.layers[0].geometry = { left: 10, top: 10, width: 80, height: 40 };
  m.object_tree[0].geometry = m.layers[0].geometry;
  const { p } = await panel(m, fullHandler);
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  const click = { clientX: 45, clientY: 30, target: p.el("stage") };
  p.canvasSelect(click);
  assert.equal(p.selected, "root");
  p.canvasSelect({ ...click, altKey: true });
  assert.equal(p.selected, "root.child");
  p.selectLayer("root");
  p.el("nested-pick").checked = true;
  p.canvasSelect(click);
  assert.equal(p.selected, "root.child");
});
test("unsafe child geometry remains inspector-only and stale gestures are blocked", async () => {
  const m = nestedCanvasModel();
  m.object_tree[0].children[0].transform_editable = false;
  m.object_tree[0].children[0].canvas_reason =
    "Rotated ancestor; use inspector.";
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  assert.equal(p.el("stage").querySelector("[data-transform]"), null);
  assert.match(p.el("layer-note").textContent, /Rotated ancestor/);
  p.model.stale = true;
  p.selected = "root";
  p.form();
  const target = document.createElement("button");
  target.dataset.transform = "resize";
  p.beginTransform({ target, button: 0, pointerId: 1, preventDefault() {} });
  assert.equal(p.transformGesture, undefined);
});

test("nested move trusts measured anchors rather than parsing Python numeric syntax", async () => {
  const m = nestedCanvasModel(),
    c = m.object_tree[0].children[0];
  c.source_fields.layout.left = c.fields.layout.left = "1_0";
  c.geometry.anchor_left = 10;
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().left, "37.5%");
});

test("guided presets match shared raster-validated definitions", async () => {
  const cases = JSON.parse(
    await readFile(
      new URL("./fixtures/object-presets.json", import.meta.url),
      "utf8",
    ),
  );
  for (const c of cases) assert.deepEqual(objectPreset(c.options), c.layer);
  const text = "{{ states('sensor.temperature') }}";
  assert.equal(
    objectPreset({ kind: "text", id: "__proto__", value: text }).text,
    text,
  );
  assert.equal(
    objectPreset({ kind: "icon", id: "a", color: "{{ color }}" }).icon_style
      .color,
    "{{ color }}",
  );
  assert.equal(
    objectPreset({ kind: "circle", id: "a", width: 20, height: 3 }).shape_style
      .height,
    20,
  );
});
test("guided presets reject missing IDs/paths, unknown types and excessive dimensions", () => {
  for (const options of [
    { kind: "text", id: "" },
    { kind: "source", id: "a" },
    { kind: "bad", id: "a" },
    { kind: "group", id: "a", width: 4096, height: 4096 },
    { kind: "rectangle", id: "a", width: 0 },
    { kind: "rectangle", id: "a", height: 1.5 },
    { kind: "text", id: "a", value: "x".repeat(4097) },
  ])
    assert.throws(() => objectPreset(options));
});
test("guided build is local, guarded and explicit; duplicate IDs keep the previous draft", async () => {
  const { p, calls } = await panel(model(), structuralHandler);
  await p.openStructure();
  p.el("preset-kind").value = "circle";
  p.el("preset-id").value = "new_circle";
  p.el("preset-width").value = "20";
  p.el("preset-color").value = "{{ color }}";
  p.buildObjectPreset();
  const built = p.el("structure-layer").value;
  assert.equal(JSON.parse(built).shape_style.height, 20);
  assert.ok(p.structureInputDirty);
  assert.equal(calls.filter((c) => c.action === "preview_structure").length, 0);
  p.el("preset-id").value = "root";
  p.buildObjectPreset();
  assert.equal(p.el("structure-layer").value, built);
  assert.match(p.el("structure-status").textContent, /already exists/);
  p.el("preset-id").value = "other";
  globalThis.confirm = () => false;
  p.buildObjectPreset();
  assert.equal(p.el("structure-layer").value, built);
  globalThis.confirm = () => true;
  p.buildObjectPreset();
  assert.equal(JSON.parse(p.el("structure-layer").value).id, "other");
});
test("guided input participates in discard guards and type-specific controls", async () => {
  const { p } = await panel(model(), structuralHandler);
  await p.openStructure();
  p.el("preset-kind").value = "group";
  p.el("preset-kind").dispatchEvent(new Event("change"));
  assert.ok(p.unsaved());
  assert.equal(p.el("preset-value").disabled, true);
  assert.equal(p.el("preset-width").disabled, false);
  globalThis.confirm = () => false;
  p.closeStructure();
  assert.ok(p.structureMode);
  p.pending = true;
  p.form();
  assert.equal(p.el("preset-build").disabled, true);
  p.pending = false;
  globalThis.confirm = () => true;
  p.closeStructure();
  assert.equal(p.unsaved(), false);
});

const assetRows = () => ({
  root: "www",
  folder: "",
  items: [
    { name: "icons", folder: "icons", source: null, bytes: null },
    { name: "<img>.svg", folder: null, source: "/local/<img>.svg", bytes: 10 },
  ],
});
test("asset picker selects only a draft path, escapes labels and filters locally", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "assets" ? assetRows() : structuralHandler(m, d),
  );
  await p.openStructure();
  p.openAssets();
  await tick();
  await tick();
  assert.equal(p.el("asset-items").querySelector("img"), null);
  p.el("asset-filter").value = "<img>";
  p.drawAssets();
  assert.equal(p.el("asset-items").querySelectorAll("button").length, 1);
  p.el("asset-items").querySelector("button").click();
  assert.equal(p.el("preset-value").value, "/local/<img>.svg");
  assert.equal(p.el("preset-kind").value, "source");
  assert.ok(p.structureInputDirty);
  assert.equal(
    calls.filter(
      (c) => c.action === "preview_structure" || c.action === "save_structure",
    ).length,
    0,
  );
});
test("asset picker replacement can be declined and closes pending responses safely", async () => {
  let resolve;
  const { p } = await panel(model(), (m, d) =>
    m.action === "assets"
      ? new Promise((r) => (resolve = r))
      : structuralHandler(m, d),
  );
  await p.openStructure();
  p.openAssets();
  await tick();
  p.closeAssets();
  resolve(assetRows());
  await tick();
  assert.equal(p.el("asset-picker").hidden, true);
  assert.equal(p.el("browse-assets").disabled, false);
  assert.deepEqual(p.assetItems, []);
  p.assetItems = assetRows().items;
  p.assetOpen = true;
  p.el("preset-value").value = "{{ keep }}";
  p.drawAssets();
  globalThis.confirm = () => false;
  p.el("asset-items").querySelectorAll("button")[1].click();
  assert.equal(p.el("preset-value").value, "{{ keep }}");
});
test("asset errors retain guided input and do not retry or write settings", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "assets"
      ? Promise.reject(new Error("Folder limit"))
      : structuralHandler(m, d),
  );
  await p.openStructure();
  p.el("preset-value").value = "keep.png";
  p.openAssets();
  await tick();
  await tick();
  assert.match(p.el("asset-status").textContent, /Folder limit/);
  assert.equal(p.el("preset-value").value, "keep.png");
  assert.equal(calls.filter((c) => c.action === "assets").length, 1);
  assert.equal(p.assetBusy, false);
});

function selectUpload(p) {
  p.assetOpen = true;
  p.el("asset-root").value = "scene_assets";
  Object.defineProperty(p.el("asset-upload-file"), "files", {
    configurable: true,
    value: [{ name: "new.png", size: 10 }],
  });
  p.el("asset-upload-name").value = "new.png";
  p.readAssetFile = async () => "base64";
}
test("upload requires confirmation and does not add or replace a guided object", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "upload_asset"
      ? { source: "assets/new.png", bytes: 10, width: 8, height: 4 }
      : structuralHandler(m, d),
  );
  await p.openStructure();
  selectUpload(p);
  p.el("preset-value").value = "{{ keep }}";
  globalThis.confirm = () => false;
  await p.uploadAsset();
  assert.equal(calls.filter((c) => c.action === "upload_asset").length, 0);
  globalThis.confirm = () => true;
  await p.uploadAsset();
  const call = calls.find((c) => c.action === "upload_asset");
  assert.equal(call.expected_revision, "one");
  assert.equal(call.asset_data, "base64");
  assert.equal(p.el("preset-value").value, "{{ keep }}");
  assert.equal(
    calls.filter(
      (c) => c.action === "preview_structure" || c.action === "save_structure",
    ).length,
    0,
  );
  assert.match(p.el("asset-upload-status").textContent, /Uploaded assets/);
});
test("upload rejects public root and oversized files without reading bytes", async () => {
  const { p, calls } = await panel(model(), structuralHandler);
  await p.openStructure();
  selectUpload(p);
  p.readAssetFile = () => assert.fail("No file read");
  p.el("asset-root").value = "www";
  await p.uploadAsset();
  p.el("asset-root").value = "scene_assets";
  Object.defineProperty(p.el("asset-upload-file"), "files", {
    configurable: true,
    value: [{ name: "new.png", size: 3 * 1024 * 1024 }],
  });
  await p.uploadAsset();
  assert.equal(calls.filter((c) => c.action === "upload_asset").length, 0);
  assert.match(p.el("asset-upload-status").textContent, /2 MiB/);
});
test("uncertain upload failures preserve drafts and never auto-retry", async () => {
  const { p, calls } = await panel(model(), (m, d) =>
    m.action === "upload_asset"
      ? Promise.reject(new Error("file exists"))
      : structuralHandler(m, d),
  );
  await p.openStructure();
  selectUpload(p);
  p.el("preset-value").value = "keep";
  await p.uploadAsset();
  assert.equal(calls.filter((c) => c.action === "upload_asset").length, 1);
  assert.equal(p.el("preset-value").value, "keep");
  assert.equal(p.pending, false);
  assert.match(
    p.el("asset-upload-status").textContent,
    /List the folder before retrying/,
  );
});

test("structural compaction is an explicit unsaved preview and can be undone to saved history", async () => {
  const history = [
    { action: "move", id: "root" },
    { action: "move", id: "root" },
  ];
  const { p, calls } = await panel(model(), (m, d) => {
    if (m.action === "structure")
      return { operations: history, settings_revision: "settings-one" };
    if (m.action === "preview_structure" && m.compact_structure)
      return {
        ...structuralHandler(m, d),
        operations: [],
        compaction: {
          changed: true,
          operations_before: 2,
          operations_after: 0,
          bytes_before: 80,
          bytes_after: 2,
        },
      };
    return structuralHandler(m, d);
  });
  await p.openStructure();
  assert.equal(p.el("structure-undo").disabled, true);
  assert.equal(p.el("structure-compact").disabled, false);
  await p.structureRequest(null, false, null, true);
  assert.ok(calls.find((c) => c.compact_structure));
  assert.deepEqual(p.structureJournal, []);
  assert.ok(p.structureDirty);
  assert.match(p.el("structure-status").textContent, /Compacted 2 → 0/);
  assert.equal(p.el("structure-undo").disabled, false);
  assert.equal(calls.filter((c) => c.action === "save_structure").length, 0);
  await p.el("structure-undo").onclick();
  await new Promise((r) => setTimeout(r, 30));
  assert.deepEqual(p.structureJournal, history);
  assert.equal(p.structureDirty, false);
  assert.equal(p.structureUndo.length, 0);
});

test("failed compaction or undo retains draft history without automatic save", async () => {
  let fail = false;
  const { p, calls } = await panel(model(), (m, d) => {
    if (fail && m.action === "preview_structure") throw Error("State changed");
    return structuralHandler(m, d);
  });
  await p.openStructure();
  await p.structureRequest({ action: "move", id: "root" });
  const before = JSON.stringify(p.structureJournal),
    undo = JSON.stringify(p.structureUndo);
  fail = true;
  await p.structureRequest(null, false, null, true);
  await p.structureRequest(null, false, [], false, true);
  assert.equal(JSON.stringify(p.structureJournal), before);
  assert.equal(JSON.stringify(p.structureUndo), undo);
  assert.match(p.el("structure-status").textContent, /State changed/);
  assert.equal(calls.filter((c) => c.action === "save_structure").length, 0);
});

test("structural undo snapshots are bounded and unchanged previews do not consume history", async () => {
  const { p } = await panel(model(), structuralHandler);
  await p.openStructure();
  for (let i = 0; i < 52; i++)
    await p.structureRequest({ action: "move", id: "root" });
  assert.equal(p.structureUndo.length, 50);
  await p.structureRequest();
  assert.equal(p.structureUndo.length, 50);
  // Artificially large but bounded saved journals check the independent byte cap.
  p.structureJournal = [
    { action: "add", layer: { id: "new", text: "a".repeat(250000) } },
  ];
  p.structureUndo = [];
  for (let i = 0; i < 6; i++)
    await p.structureRequest({ action: "move", id: "root" });
  assert.ok(p.structureUndo.length < 6);
  assert.ok(
    p.structureUndo.reduce(
      (n, v) => n + new TextEncoder().encode(v).length,
      0,
    ) <=
      1024 * 1024,
  );
  p.closeStructure(true);
  assert.equal(p.structureUndo.length, 0);
});

for (const angle of [30, 45, 135, 90, 180, 270]) {
  test(`rotated ${angle} parent inverts move/resize and hit selection`, async () => {
    const m = nestedCanvasModel(),
      child = m.object_tree[0].children[0];
    child.geometry.parent_rotation = angle;
    const { p } = await panel(m, fullHandler);
    p.selectLayer("root.child");
    p.el("stage").getBoundingClientRect = () => ({
      left: 0,
      top: 0,
      width: 100,
      height: 50,
    });
    const center = p.sceneDelta(child.geometry, 10, 4);
    p.selectLayer("root");
    p.canvasSelect({
      clientX: 40 + center.x,
      clientY: 26 + center.y,
      altKey: true,
      target: p.el("stage"),
    });
    assert.equal(p.selected, "root.child");
    const shift = p.sceneDelta(child.geometry, 10, 0);
    gesture(p, "move", 40, 26);
    p.transformMove({
      pointerId: 8,
      clientX: 40 + shift.x,
      clientY: 26 + shift.y,
    });
    p.endTransform({ pointerId: 8 });
    assert.ok(Math.abs(parseFloat(p.readPropertyPatch().left) - 62.5) < 1e-8);
    assert.equal(p.readPropertyPatch().top, undefined);
    p.canvasDraftGeometry = null;
    p.propertyDirty = false;
    p.el("property-patch").value = "{}";
    p.form();
    const grow = p.sceneDelta(child.geometry, 10, 4);
    gesture(p, "resize", 40, 26);
    p.transformMove({
      pointerId: 8,
      clientX: 40 + grow.x,
      clientY: 26 + grow.y,
    });
    p.endTransform({ pointerId: 8 });
    assert.equal(p.readPropertyPatch().fields.layout.width, 20);
    assert.equal(
      p.el("stage").querySelector(".selection-box").style.transform,
      `rotate(${angle}deg)`,
    );
    p.canvasDraftGeometry = null;
    p.propertyDirty = false;
    p.el("property-patch").value = "{}";
    p.form();
    const start = p.sceneDelta(child.geometry, 10, 0),
      end = p.sceneDelta(child.geometry, 0, 10);
    gesture(p, "rotate", 40 + center.x + start.x, 26 + center.y + start.y);
    p.transformMove({
      pointerId: 8,
      clientX: 40 + center.x + end.x,
      clientY: 26 + center.y + end.y,
    });
    p.endTransform({ pointerId: 8 });
    assert.ok(Math.abs(p.readPropertyPatch().fields.rotation - 90) < 1e-8);
    p.cancelTransform();
  });
}

test("sheared basis preserves local movement, resize, rotation and hit selection", async () => {
  const m = nestedCanvasModel(),
    child = m.object_tree[0].children[0];
  child.geometry.parent_basis = [1, 0, 0.6, 0.8];
  const { p, calls } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  const center = p.sceneDelta(child.geometry, 10, 4);
  p.selectLayer("root");
  p.canvasSelect({
    clientX: 40 + center.x,
    clientY: 26 + center.y,
    altKey: true,
    target: p.el("stage"),
  });
  assert.equal(p.selected, "root.child");
  assert.match(
    p.el("stage").querySelector(".selection-box").style.transform,
    /matrix\(/,
  );
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 46.000001, clientY: 34 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().left, undefined);
  assert.equal(p.readPropertyPatch().top, "75%");
  const clear = () => {
    p.canvasDraftGeometry = null;
    p.propertyDirty = false;
    p.el("property-patch").value = "{}";
    p.form();
  };
  clear();
  gesture(p, "resize", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 52.4, clientY: 29.2 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().fields.layout.width, 20);
  clear();
  const start = p.sceneDelta(child.geometry, 10, 0),
    end = p.sceneDelta(child.geometry, 0, 10);
  gesture(p, "rotate", 40 + center.x + start.x, 26 + center.y + start.y);
  p.transformMove({
    pointerId: 8,
    clientX: 40 + center.x + end.x,
    clientY: 26 + center.y + end.y,
  });
  p.endTransform({ pointerId: 8 });
  assert.ok(Math.abs(p.readPropertyPatch().fields.rotation - 90) < 1e-8);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
});

for (const basis of [
  [1, 0, 1, 0],
  [1, 0, 1, 0.00001],
  [1, 2, 3],
  [1, 0, NaN, 1],
])
  test(`invalid or unstable affine basis refuses gestures: ${basis}`, async () => {
    const m = nestedCanvasModel();
    m.object_tree[0].children[0].geometry.parent_basis = basis;
    const { p } = await panel(m, fullHandler);
    p.selectLayer("root.child");
    assert.equal(p.el("stage").querySelector("[data-transform]"), null);
    assert.ok(Number.isNaN(p.parentDelta({ parent_basis: basis }, 1, 1).x));
  });

test("partially clipped child has visible toolbar and guarded picking", async () => {
  const m = nestedCanvasModel(),
    child = m.object_tree[0].children[0];
  child.geometry.clipped = true;
  child.geometry.visible_polygon = [
    [50, 26],
    [60, 26],
    [60, 34],
    [50, 34],
  ];
  const { p, calls } = await panel(m, fullHandler);
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  p.selectLayer("root.child");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  assert.ok(p.el("stage").querySelector("[data-transform=resize]"));
  assert.ok(p.el("stage").querySelector("[data-transform=rotate]"));
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  p.selectLayer("root");
  p.canvasSelect({
    clientX: 45,
    clientY: 30,
    altKey: true,
    target: p.el("stage"),
  });
  assert.equal(p.selected, "root");
  p.canvasSelect({
    clientX: 55,
    clientY: 30,
    altKey: true,
    target: p.el("stage"),
  });
  assert.equal(p.selected, "root.child");
  gesture(p, "move", 55, 30);
  p.transformMove({ pointerId: 8, clientX: 65, clientY: 30 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().left, "62.5%");
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  assert.equal(p.canvasDraftGeometry.geometry.visible_polygon[0][0], 60);
});

test("malformed or empty recovery polygons never provide graphical handles", async () => {
  for (const polygon of [
    [],
    [
      [1, 1],
      [2, 2],
      [3, 3],
    ],
    [
      [1, 1],
      [2, 2],
      [NaN, 3],
    ],
  ]) {
    const m = nestedCanvasModel();
    Object.assign(m.object_tree[0].children[0].geometry, {
      clipped: true,
      visible_polygon: polygon,
    });
    const { p } = await panel(m, fullHandler);
    p.selectLayer("root.child");
    assert.equal(p.el("stage").querySelector("[data-transform]"), null);
  }
});

for (const anchor of ["center", "top_left"])
  test(`clipped ${anchor} resize uses full raster and stays a cancellable draft`, async () => {
    const m = nestedCanvasModel(),
      n = m.object_tree[0].children[0];
    Object.assign(n.geometry, {
      clipped: true,
      visible_polygon: [
        [50, 26],
        [60, 26],
        [60, 34],
        [50, 34],
      ],
    });
    n.fields.layout.anchor = anchor;
    n.source_fields.layout.anchor = anchor;
    const { p, calls } = await panel(m, fullHandler);
    p.el("stage").getBoundingClientRect = () => ({
      left: 0,
      top: 0,
      width: 100,
      height: 50,
    });
    p.selectLayer("root.child");
    gesture(p, "resize", 50, 30);
    p.transformMove({
      pointerId: 8,
      clientX: anchor === "center" ? 60 : 70,
      clientY: anchor === "center" ? 34 : 38,
    });
    assert.equal(p.readPropertyPatch().fields.layout.width, 20);
    assert.equal(p.canvasDraftGeometry.geometry.width, 40);
    assert.equal(
      p.canvasDraftGeometry.geometry.left,
      anchor === "center" ? 30 : 40,
    );
    p.cancelTransform();
    assert.equal(p.propertyDirty, false);
    assert.equal(p.el("property-patch").value, "{}");
    gesture(p, "rotate", 60, 30);
    p.transformMove({ pointerId: 8, clientX: 50, clientY: 40 });
    p.endTransform({ pointerId: 8 });
    assert.ok(Math.abs(p.readPropertyPatch().fields.rotation - 90) < 1e-8);
    assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
  });

test("clipped toolbar fits preview with separated unskewed controls and tiny fallback", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0];
  Object.assign(n.geometry, {
    clipped: true,
    parent_basis: [1, 0, 0.6, 0.8],
    visible_polygon: [
      [40, 26],
      [50, 26],
      [50, 30],
      [40, 30],
    ],
  });
  const { p } = await panel(m, fullHandler);
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 100,
    height: 50,
  });
  p.selectLayer("root.child");
  const buttons = [...p.el("stage").querySelectorAll("[data-transform]")];
  assert.equal(buttons.length, 3);
  const x = buttons.map((b) => parseFloat(b.style.left));
  assert.ok(x[0] >= 0 && x[2] + 26 <= 100);
  assert.equal(x[1] - x[0], 32);
  assert.equal(x[2] - x[1], 32);
  assert.ok(
    buttons.every((b) => b.parentElement.classList.contains("selection-box")),
  );
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 80,
    height: 20,
  });
  p.form();
  assert.equal(p.el("stage").querySelectorAll("[data-transform]").length, 0);
});

test("templated-parent canvas drafts carry snapshot guards through mixed edits and failures", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0];
  n.transform_editable = false;
  n.snapshot_transform_editable = true;
  m.geometry_revision = "a".repeat(64);
  m.state_revision = 3;
  const { p, calls } = await panel(m, (msg, data) =>
    msg.action === "save_properties"
      ? Promise.reject(Error("Canvas snapshot changed"))
      : fullHandler(msg, data),
  );
  p.selectLayer("root.child");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  await p.propertyAction(false);
  const preview = calls.find((c) => c.action === "preview_properties");
  assert.equal(preview.canvas_edit, true);
  assert.equal(preview.expected_state_revision, 3);
  assert.equal(preview.expected_geometry_revision, "a".repeat(64));
  p.propertyEdited("property-patch");
  assert.ok(p.propertyGeometryGuard);
  await p.propertyAction(true);
  assert.ok(p.propertyDirty);
  assert.ok(p.propertyGeometryGuard);
  assert.match(p.el("property-status").textContent, /snapshot changed/);
});

test("snapshot-only handles require fresh metadata and cancel restores previous guard", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0];
  n.transform_editable = false;
  n.snapshot_transform_editable = true;
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  assert.equal(p.el("stage").querySelector("[data-transform]"), null);
  p.model.geometry_revision = "b".repeat(64);
  p.model.state_revision = 4;
  p.form();
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  assert.ok(p.propertyGeometryGuard);
  p.cancelTransform();
  assert.equal(p.propertyGeometryGuard, null);
});

function ownControl(
  kind = "left",
  source = "{{ 20 }}",
  expression = " 20 ",
  value = 20,
) {
  return {
    supported: true,
    source,
    expression,
    suffix: false,
    kind,
    adjustment: { pixels: 0, percent: 0, factor: 1 },
    resolved_pixels: value,
  };
}

test("own templated positions require consent and remain responsive canonical wrappers", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0],
    control = ownControl();
  n.transform_editable = false;
  n.snapshot_transform_editable = true;
  n.template_controls = { left: control };
  n.template_control_blocked = {};
  n.fields.layout.left = n.source_fields.layout.left = control.source;
  m.geometry_revision = "a".repeat(64);
  const { p, calls } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  globalThis.confirm = () => false;
  gesture(p, "move", 40, 26);
  assert.equal(p.transformGesture, undefined);
  assert.equal(p.propertyDirty, false);
  globalThis.confirm = () => true;
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  const first = p.readPropertyPatch().left;
  assert.ok(first.startsWith("{# ic-adjust:"));
  assert.equal(currentTemplateControl(control, first).adjustment.pixels, 5);
  gesture(p, "move", 50, 26);
  p.transformMove({ pointerId: 8, clientX: 60, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  const second = p.readPropertyPatch().left;
  assert.equal(currentTemplateControl(control, second).adjustment.pixels, 10);
  assert.equal((second.match(/ic-adjust:/g) || []).length, 1);
  await p.propertyAction(true);
  assert.equal(
    calls.find((c) => c.action === "save_properties").properties.left,
    second,
  );
});

test("own template resize calibrates raw pixels and no-op/cancel preserves expression", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0],
    control = ownControl("width", "{{ 10.3 }}", " 10.3 ", 10.3);
  n.transform_editable = false;
  n.snapshot_transform_editable = true;
  n.template_controls = { width: control };
  n.template_control_blocked = {};
  n.fields.layout.width = n.source_fields.layout.width = control.source;
  m.geometry_revision = "b".repeat(64);
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  gesture(p, "resize", 60, 34);
  p.transformMove({ pointerId: 8, clientX: 60, clientY: 34 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.propertyDirty, false);
  assert.equal(p.el("property-patch").value, "{}");
  gesture(p, "resize", 60, 34);
  p.transformMove({ pointerId: 8, clientX: 70, clientY: 38 });
  const wrapper = p.readPropertyPatch().fields.layout.width;
  assert.ok(
    Math.abs(
      currentTemplateControl(control, wrapper).adjustment.factor - 20 / 10.3,
    ) < 1e-10,
  );
  p.cancelTransform();
  assert.equal(p.el("property-patch").value, "{}");
});

test("unsupported own template only disables affected control", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0];
  n.transform_editable = false;
  n.snapshot_transform_editable = true;
  n.template_controls = {
    rotation: {
      supported: false,
      reason: "Statement blocks require inspector editing",
    },
  };
  n.template_control_blocked = {
    rotate: "Statement blocks require inspector editing",
  };
  m.geometry_revision = "c".repeat(64);
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  assert.ok(p.el("stage").querySelector("[data-transform=resize]"));
  assert.equal(p.el("stage").querySelector("[data-transform=rotate]"), null);
  assert.match(p.el("property-context").textContent, /Statement blocks/);
});

test("canonical adjustment rejects body edits and rebases without growth", () => {
  const c = ownControl(
    "left",
    "{{ '25%' if '房间' else 0 }}",
    " '25%' if '房间' else 0 ",
    25,
  );
  let wrapper = adjustedTemplate(c, { pixels: 2, percent: 5 });
  const next = currentTemplateControl(c, wrapper);
  wrapper = adjustedTemplate(next, { pixels: 3, percent: 5 });
  assert.equal(currentTemplateControl(c, wrapper).adjustment.pixels, 5);
  assert.equal((wrapper.match(/ic-adjust:/g) || []).length, 1);
  assert.throws(() => currentTemplateControl(c, wrapper + " "), /mismatch/);
});

test("own template JS canonical wrappers match shared HA-rendered fixtures", async () => {
  const cases = JSON.parse(
    await readFile(
      new URL("./fixtures/own-template-adjustments.json", import.meta.url),
      "utf8",
    ),
  );
  for (const c of cases) {
    assert.equal(adjustedTemplate(c.control, c.adjustment), c.wrapper, c.name);
    assert.equal(
      currentTemplateControl(c.control, c.wrapper).source,
      c.control.source,
    );
    assert.equal(
      currentTemplateControl(c.control, c.server_wrapper).source,
      c.control.source,
    );
  }
});

test("template factor overflow retains prior draft without throwing pointer errors", async () => {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0],
    control = ownControl("width", "{{ 1e-12 }}", " 1e-12 ", 1e-12);
  n.transform_editable = false;
  n.snapshot_transform_editable = true;
  n.template_controls = { width: control };
  n.template_control_blocked = {};
  n.fields.layout.width = n.source_fields.layout.width = control.source;
  m.geometry_revision = "e".repeat(64);
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root.child");
  gesture(p, "resize", 60, 34);
  assert.doesNotThrow(() =>
    p.transformMove({ pointerId: 8, clientX: 70, clientY: 38 }),
  );
  assert.equal(p.propertyDirty, false);
  assert.equal(p.el("property-patch").value, "{}");
  assert.match(p.el("property-status").textContent, /finite limits/);
  p.cancelTransform();
});

test("root own-position template uses guarded Move without baking inactive numeric overrides", async () => {
  const m = canvasModel(),
    root = m.layers[0],
    control = ownControl();
  root.transform_editable = false;
  root.snapshot_transform_editable = true;
  root.template_controls = { left: control };
  root.template_control_blocked = {};
  root.coordinate_space = { width: 100, height: 50 };
  root.fields.layout.left = root.source_fields.layout.left = control.source;
  Object.assign(root.geometry, { anchor_left: 20, anchor_top: 15 });
  root.editable = false;
  m.geometry_revision = "f".repeat(64);
  m.overrides.root = { left: 99, top: 99 };
  const { p } = await panel(m, fullHandler);
  p.selectLayer("root");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  assert.match(
    p.el("layer-note").textContent,
    /Snapshot canvas controls available/,
  );
  gesture(p, "move", 10, 10);
  p.transformMove({ pointerId: 8, clientX: 20, clientY: 10 });
  p.endTransform({ pointerId: 8 });
  assert.equal(
    currentTemplateControl(control, p.readPropertyPatch().left).adjustment
      .pixels,
    10,
  );
  assert.equal(p.readPropertyPatch().top, undefined);
});

function poseHandler(msg, data) {
  if (msg.action === "preview_pose") {
    const next = structuredClone(data);
    next.pose_frame = msg.pose_frame;
    next.geometry_revision = "f".repeat(64);
    next.timeline = { count: 4, duration: 1, fps: 4, loop: false };
    for (const n of [next.object_tree[0], next.object_tree[0].children[0]]) {
      n.pose_frame = msg.pose_frame;
      n.pose_controls =
        n.id === "root.child" ? ["move", "resize", "rotate"] : ["resize"];
      n.transform_editable = false;
      n.snapshot_transform_editable = true;
    }
    next.layers[0] = {
      ...next.layers[0],
      ...next.object_tree[0],
      editable: false,
    };
    return { png: "AA==", width: 100, height: 50, model: next };
  }
  return fullHandler(msg, data);
}

test("frozen frame uses explicit isolated preview, per-track controls and guarded pose saves", async () => {
  const m = nestedCanvasModel();
  m.timeline = { count: 4, duration: 1, fps: 4, loop: false };
  m.state_revision = 1;
  const { p, calls } = await panel(m, poseHandler);
  p.el("pose-frame").value = "2";
  await p.freezePose();
  assert.ok(p.poseMode);
  assert.equal(p.model.pose_frame, 2);
  assert.equal(p.el("draft").disabled, true);
  assert.equal(p.el("stage").querySelector("[data-transform=rotate]"), null);
  assert.ok(p.el("stage").querySelector("[data-transform=resize]"));
  p.selectLayer("root.child");
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  await p.propertyAction(false);
  const req = calls.find((c) => c.action === "preview_properties");
  assert.equal(req.pose_frame, 2);
  assert.equal(req.canvas_edit, true);
  assert.equal(req.expected_geometry_revision, "f".repeat(64));
  globalThis.confirm = () => false;
  await p.exitPose();
  assert.ok(p.poseMode);
  globalThis.confirm = () => true;
  await p.exitPose();
  assert.equal(p.poseMode, false);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
});

test("failed or malformed pose preview keeps existing scene and never saves", async () => {
  const m = nestedCanvasModel();
  m.timeline = { count: 4 };
  const { p, calls } = await panel(m, (msg, data) =>
    msg.action === "preview_pose"
      ? { png: "bad data", model: { pose_frame: 0 } }
      : fullHandler(msg, data),
  );
  await p.freezePose();
  assert.equal(p.poseMode, false);
  assert.match(p.el("pose-status").textContent, /Invalid frozen pose/);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 0);
});

test("manual inspector preview stays on the frozen pose without a preceding gesture", async () => {
  const m = nestedCanvasModel();
  m.timeline = { count: 4, duration: 1, fps: 4, loop: false };
  m.state_revision = 1;
  const { p, calls } = await panel(m, poseHandler);
  p.el("pose-frame").value = "3";
  await p.freezePose();
  p.selectLayer("root.child");
  assert.equal(p.propertyGeometryGuard, null);
  await p.propertyAction(false);
  const request = calls.find((c) => c.action === "preview_properties");
  assert.equal(request.pose_frame, 3);
  assert.equal(request.canvas_edit, true);
  assert.equal(request.expected_geometry_revision, "f".repeat(64));
  assert.ok(p.poseMode);
});

function endpointModel(property = "left", endpoint = "to", weight = 0.5) {
  const m = nestedCanvasModel(),
    n = m.object_tree[0].children[0];
  m.pose_frame = 1;
  m.geometry_revision = "a".repeat(64);
  m.state_revision = 1;
  n.pose_controls = [];
  n.track_endpoints = {
    [property]: {
      [endpoint]: {
        supported: true,
        property,
        endpoint,
        weight,
        value: property === "width" ? 10 : 20,
        percent: property === "left",
        size: 40,
        kind:
          property === "width"
            ? "resize"
            : property === "rotation"
              ? "rotate"
              : "move",
      },
    },
  };
  return m;
}

test("explicit endpoint move solves sensitivity, preserves units and never writes tracked base", async () => {
  const { p, calls } = await panel(endpointModel(), fullHandler);
  p.poseMode = true;
  p.el("track-property").value = "left";
  p.el("track-endpoint").value = "to";
  p.selectLayer("root.child");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 50, clientY: 36 });
  p.endTransform({ pointerId: 8 });
  const patch = p.readPropertyPatch();
  assert.equal(patch.fields.animate.left.to, "75%");
  assert.equal(patch.left, undefined);
  assert.equal(patch.top, undefined);
  assert.equal(patch.fields.animate.left.from, undefined);
  assert.equal(p.canvasDraftGeometry.geometry.top, 26);
  await p.propertyAction(false);
  assert.equal(
    calls.find((c) => c.action === "preview_properties").pose_frame,
    1,
  );
  assert.match(p.el("preview-status").textContent, /frozen frame 2/);
  assert.match(p.el("preview-help").textContent, /no keyframes/);
});

for (const property of ["width", "rotation"])
  test(`endpoint ${property} edits one endpoint and cancel restores draft`, async () => {
    const { p } = await panel(endpointModel(property), fullHandler);
    p.poseMode = true;
    p.el("track-property").value = property;
    p.el("track-endpoint").value = "to";
    p.selectLayer("root.child");
    gesture(p, property === "width" ? "resize" : "rotate", 60, 34);
    p.transformMove({
      pointerId: 8,
      clientX: property === "width" ? 70 : 46,
      clientY: property === "width" ? 38 : 40,
    });
    const patch = p.readPropertyPatch();
    assert.ok(Number.isFinite(patch.fields.animate[property].to));
    assert.equal(patch.fields.layout, undefined);
    assert.equal(patch.fields.rotation, undefined);
    p.cancelTransform();
    assert.equal(p.el("property-patch").value, "{}");
    assert.equal(p.propertyDirty, false);
  });

test("endpoint consent and influence guard prevent accidental changes", async () => {
  const m = endpointModel();
  const n = m.object_tree[0].children[0];
  n.track_endpoints.left.to.supported = false;
  n.track_endpoints.left.to.reason = "Endpoint influence below 5%";
  const { p } = await panel(m, fullHandler);
  p.poseMode = true;
  p.el("track-property").value = "left";
  p.el("track-endpoint").value = "to";
  p.selectLayer("root.child");
  assert.equal(p.el("stage").querySelector("[data-transform=move]"), null);
  assert.match(p.el("pose-status").textContent, /5%/);
  p.model.object_tree[0].children[0].track_endpoints.left.to.supported = true;
  p.form();
  globalThis.confirm = () => false;
  gesture(p, "move", 40, 26);
  assert.equal(p.transformGesture == null, true);
  assert.equal(p.propertyDirty, false);
});

test("endpoint gestures accumulate without nesting or overwriting manual drafts", async () => {
  const { p } = await panel(endpointModel(), fullHandler);
  p.poseMode = true;
  p.el("track-property").value = "left";
  p.el("track-endpoint").value = "to";
  p.selectLayer("root.child");
  gesture(p, "move", 40, 26);
  p.transformMove({ pointerId: 8, clientX: 44, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().fields.animate.left.to, "60%");
  gesture(p, "move", 44, 26);
  p.transformMove({ pointerId: 8, clientX: 48, clientY: 26 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().fields.animate.left.to, "70%");
  p.propertyEdited("property-patch");
  assert.equal(p.canTransformControl(p.selectedObject(), "move"), false);
});

test("endpoint overflow retains the previous draft", async () => {
  const m = endpointModel("width");
  m.object_tree[0].children[0].track_endpoints.width.to.value = 4090;
  const { p } = await panel(m, fullHandler);
  p.poseMode = true;
  p.el("track-property").value = "width";
  p.el("track-endpoint").value = "to";
  p.selectLayer("root.child");
  gesture(p, "resize", 60, 34);
  p.transformMove({ pointerId: 8, clientX: 80, clientY: 44 });
  assert.equal(p.el("property-patch").value, "{}");
  assert.equal(p.propertyDirty, false);
  assert.match(p.el("property-status").textContent, /outside limits/);
  p.cancelTransform();
});

test("root endpoint Move bypasses numeric overrides without baking the base", async () => {
  const m = endpointModel();
  for (const root of [m.layers[0], m.object_tree[0]]) {
    root.geometry = {
      left: 10,
      top: 10,
      width: 20,
      height: 10,
      rotation: 0,
      native: true,
      anchor_left: 20,
      anchor_top: 15,
    };
    root.coordinate_space = { width: 100, height: 50 };
    root.pose_controls = [];
    root.track_endpoints = {
      left: {
        to: {
          ...m.object_tree[0].children[0].track_endpoints.left.to,
          percent: false,
          size: 100,
        },
      },
    };
    root.editable = false;
  }
  m.overrides = { root: { left: 99, top: 99 } };
  const { p } = await panel(m, fullHandler);
  p.poseMode = true;
  p.el("track-property").value = "left";
  p.el("track-endpoint").value = "to";
  p.selectLayer("root");
  assert.ok(p.el("stage").querySelector("[data-transform=move]"));
  gesture(p, "move", 10, 10);
  p.transformMove({ pointerId: 8, clientX: 20, clientY: 10 });
  p.endTransform({ pointerId: 8 });
  assert.equal(p.readPropertyPatch().fields.animate.left.to, 40);
  assert.equal(p.readPropertyPatch().left, undefined);
  assert.equal(p.readPropertyPatch().top, undefined);
});

for (const prop of ["left", "width", "rotation"])
  test(`Jinja ${prop} endpoint stays live and repeated gestures rebase`, async () => {
    const m = endpointModel(prop),
      n = m.object_tree[0].children[0];
    const value = prop === "width" ? 10 : 20;
    const source = `{{ ${value} }}`;
    n.fields.animate = n.source_fields.animate = {
      [prop]: { from: 0, to: source },
    };
    n.track_endpoints[prop].to.template = {
      supported: true,
      source,
      expression: ` ${value} `,
      suffix: false,
      kind: prop,
      adjustment: { pixels: 0, percent: 0, factor: 1 },
      resolved_pixels: value,
    };
    const { p } = await panel(m, fullHandler);
    p.poseMode = true;
    p.el("track-property").value = prop;
    p.el("track-endpoint").value = "to";
    p.selectLayer("root.child");
    const kind =
      prop === "left" ? "move" : prop === "width" ? "resize" : "rotate";
    const start = prop === "left" ? [40, 26] : [60, 34],
      end = prop === "left" ? [44, 26] : prop === "width" ? [64, 36] : [46, 40];
    gesture(p, kind, ...start);
    p.transformMove({ pointerId: 8, clientX: start[0], clientY: start[1] });
    assert.equal(p.propertyDirty, false);
    assert.equal(p.el("property-patch").value, "{}");
    p.transformMove({ pointerId: 8, clientX: end[0], clientY: end[1] });
    p.endTransform({ pointerId: 8 });
    const raw = p.readPropertyPatch().fields.animate[prop].to;
    assert.ok(raw.startsWith("{# ic-adjust:"));
    const header = JSON.parse(
      Buffer.from(raw.slice(13).split(" #}")[0], "base64").toString(),
    );
    assert.equal(header.source, source);
    assert.equal(p.readPropertyPatch().fields.animate[prop].from, undefined);
    if (prop === "left") {
      gesture(p, kind, ...end);
      p.transformMove({ pointerId: 8, clientX: 48, clientY: 26 });
      p.endTransform({ pointerId: 8 });
      const next = p.readPropertyPatch().fields.animate[prop].to;
      const data = JSON.parse(
        Buffer.from(next.slice(13).split(" #}")[0], "base64").toString(),
      );
      assert.equal(data.source, source);
      assert.equal(Number(data.pixels), 8);
      assert.equal(next.split("ic-adjust:").length, 2);
    }
    if (prop === "width") {
      gesture(p, kind, ...end);
      p.transformMove({
        pointerId: 8,
        clientX: end[0] + 4,
        clientY: end[1] + 2,
      });
      p.endTransform({ pointerId: 8 });
      const next = p.readPropertyPatch().fields.animate[prop].to;
      const data = JSON.parse(
        Buffer.from(next.slice(13).split(" #}")[0], "base64").toString(),
      );
      assert.equal(data.source, source);
      assert.ok(Number(data.factor) > Number(header.factor));
      assert.equal(
        Number(data.factor),
        p.canvasDraftGeometry.geometry.endpoint_value / value,
      );
      assert.equal(next.split("ic-adjust:").length, 2);
    }
    p.cancelTransform();
  });

function managementHandler(m, d) {
  if (m.action === "inspect_asset")
    return { asset_revision: "f".repeat(64), bytes: 12, reference_hints: 2 };
  if (["rename_asset", "trash_asset"].includes(m.action))
    return {
      moved: true,
      target: "assets/new.png",
      references_rewritten: false,
    };
  return structuralHandler(m, d);
}
async function managementPanel(handler = managementHandler) {
  const result = await panel(model(), handler),
    p = result.p;
  await p.openStructure();
  p.assetOpen = true;
  p.el("asset-root").value = "scene_assets";
  p.el("asset-manage-name").value = "a.png";
  p.el("asset-target").value = "new.png";
  p.form();
  return result;
}
test("asset management requires inspection and explicit confirmation; never saves drafts", async () => {
  const { p, calls } = await managementPanel();
  p.el("preset-value").value = "keep";
  await p.manageAsset("rename_asset");
  assert.equal(calls.filter((c) => c.action === "rename_asset").length, 0);
  await p.manageAsset("inspect_asset");
  assert.match(p.el("asset-manage-status").textContent, /2 current-helper/);
  globalThis.confirm = () => false;
  await p.manageAsset("rename_asset");
  assert.equal(calls.filter((c) => c.action === "rename_asset").length, 0);
  globalThis.confirm = () => true;
  await p.manageAsset("rename_asset");
  const req = calls.find((c) => c.action === "rename_asset");
  assert.equal(req.asset_revision, "f".repeat(64));
  assert.equal(req.confirm_asset, true);
  assert.equal(req.asset_target, "new.png");
  assert.equal(p.el("preset-value").value, "keep");
  assert.equal(calls.filter((c) => c.action === "save_structure").length, 0);
  assert.match(p.el("asset-manage-status").textContent, /NOT updated/);
  assert.equal(p.assetInspection, null);
});
test("asset inspection is scoped to folder/name and failed moves are never retried", async () => {
  const { p, calls } = await managementPanel((m, d) =>
    m.action === "trash_asset"
      ? Promise.reject(Error("changed"))
      : managementHandler(m, d),
  );
  await p.manageAsset("inspect_asset");
  p.el("asset-folder").value = "other";
  await p.manageAsset("trash_asset");
  assert.equal(calls.filter((c) => c.action === "trash_asset").length, 0);
  p.el("asset-folder").value = "";
  await p.manageAsset("trash_asset");
  assert.equal(calls.filter((c) => c.action === "trash_asset").length, 1);
  assert.equal(p.assetInspection, null);
  assert.match(p.el("asset-manage-status").textContent, /Inspect files/);
  p.el("asset-root").value = "www";
  await p.manageAsset("inspect_asset");
  assert.equal(calls.filter((c) => c.action === "inspect_asset").length, 1);
});

const archiveId = "a".repeat(32) + "-a.png";
function restoreHandler(m, d) {
  if (m.action === "trash_assets")
    return { items: [{ archive: archiveId, name: "a.png", bytes: 12 }] };
  if (m.action === "inspect_trash_asset")
    return {
      asset_revision: "e".repeat(64),
      original_name: "a.png",
      reference_hints: 0,
      bytes: 12,
    };
  if (m.action === "restore_asset")
    return {
      restored: true,
      moved: true,
      target: "assets/a.png",
      references_rewritten: false,
    };
  return managementHandler(m, d);
}
test("trash restoration lists and inspects before confirmed no-overwrite restore", async () => {
  const { p, calls } = await managementPanel(restoreHandler);
  p.el("preset-value").value = "keep";
  assert.equal(p.el("asset-restore").disabled, true);
  await p.listTrash();
  assert.equal(p.el("asset-archive").options.length, 1);
  assert.equal(p.el("asset-archive").value, archiveId);
  await p.manageAsset("restore_asset");
  assert.equal(calls.filter((c) => c.action === "restore_asset").length, 0);
  await p.manageAsset("inspect_trash_asset");
  assert.equal(p.el("asset-target").value, "a.png");
  globalThis.confirm = () => false;
  await p.manageAsset("restore_asset");
  assert.equal(calls.filter((c) => c.action === "restore_asset").length, 0);
  globalThis.confirm = () => true;
  await p.manageAsset("restore_asset");
  const req = calls.find((c) => c.action === "restore_asset");
  assert.equal(req.asset_archive, archiveId);
  assert.equal(req.asset_revision, "e".repeat(64));
  assert.equal(req.confirm_asset, true);
  assert.equal(req.asset_target, "a.png");
  assert.equal(p.el("asset-archive").options.length, 0);
  assert.equal(p.el("asset-restore").disabled, true);
  assert.equal(p.el("preset-value").value, "keep");
  assert.equal(p.assetInspection, null);
  assert.equal(calls.filter((c) => c.action === "save_structure").length, 0);
});
test("trash listing rejects malformed rows, read-only root and late response after close", async () => {
  let resolve;
  const { p, calls } = await managementPanel((m, d) =>
    m.action === "trash_assets"
      ? new Promise((r) => (resolve = r))
      : restoreHandler(m, d),
  );
  p.el("asset-root").value = "www";
  await p.listTrash();
  assert.equal(calls.filter((c) => c.action === "trash_assets").length, 0);
  p.el("asset-root").value = "scene_assets";
  const listing = p.listTrash();
  await tick();
  p.closeAssets();
  resolve({ items: [{ archive: archiveId, name: "a.png", bytes: 12 }] });
  await listing;
  assert.equal(p.el("asset-archive").options.length, 0);
  p.assetOpen = true;
  const bad = p.listTrash();
  await tick();
  resolve({ items: [{ archive: "../bad", name: "x", bytes: 1 }] });
  await bad;
  assert.equal(p.el("asset-archive").options.length, 0);
  assert.match(
    p.el("asset-manage-status").textContent,
    /Invalid trash listing/,
  );
});

function usageFixture() {
  return {
    layers: [
      { id: "<b>layer</b>", field: "source", kind: "definition" },
      { id: "dynamic", field: "source", kind: "resolved" },
    ],
    locations: [{ filename: "parts/icons.yaml", line: 4, column: 7 }],
    dynamic_fields: 1,
    snapshot_current: false,
    truncated: true,
    warnings: ["Partial source graph."],
  };
}
test("asset usage reports escape labels, distinguish scalar mentions and clear on edits", async () => {
  const { p, calls } = await managementPanel((m, d) =>
    m.action === "inspect_asset"
      ? { ...managementHandler(m, d), usage: usageFixture() }
      : managementHandler(m, d),
  );
  await p.manageAsset("inspect_asset");
  assert.equal(p.el("asset-usage-report").hidden, false);
  assert.match(
    p.el("asset-usage-layers").textContent,
    /<b>layer<\/b>.*loaded definition/,
  );
  assert.equal(p.el("asset-usage-layers").querySelector("b"), null);
  assert.match(
    p.el("asset-usage-locations").textContent,
    /parts\/icons.yaml:4:7.*scalar mention/,
  );
  assert.match(
    p.el("asset-usage-warnings").textContent,
    /truncated.*Partial source graph/,
  );
  assert.match(p.el("asset-usage-summary").textContent, /stale/);
  assert.equal(calls.filter((c) => c.action === "save_structure").length, 0);
  p.el("asset-manage-name").dispatchEvent(new Event("input"));
  assert.equal(p.el("asset-usage-report").hidden, true);
  assert.equal(p.assetInspection, null);
});
test("malformed asset usage refuses inspection without mutating drafts", async () => {
  const { p } = await managementPanel((m, d) =>
    m.action === "inspect_asset"
      ? {
          ...managementHandler(m, d),
          usage: {
            ...usageFixture(),
            layers: new Array(129).fill({
              id: "a",
              field: "source",
              kind: "definition",
            }),
          },
        }
      : managementHandler(m, d),
  );
  p.el("preset-value").value = "keep";
  await p.manageAsset("inspect_asset");
  assert.equal(p.assetInspection, null);
  assert.equal(p.el("preset-value").value, "keep");
  assert.match(
    p.el("asset-manage-status").textContent,
    /Invalid asset usage report/,
  );
  assert.equal(p.el("asset-usage-report").hidden, true);
});

function navigationUsage(revision = "one") {
  return {
    ...usageFixture(),
    layers: [{ id: "dynamic", field: "source", kind: "resolved" }],
    locations: [{ filename: "layers.yaml", line: 2, column: 3 }],
    source_revision: "raw-one",
    settings_revision: "settings-one",
    scene_revision: revision,
  };
}
function navigationHandler(m, d) {
  if (m.action === "get") {
    const copy = structuredClone(d);
    copy.object_tree ||= copy.layers.map((n) => ({
      ...n,
      children: [],
      kind: "shape",
    }));
    return copy;
  }
  if (m.action === "sources") return sourceHandler(m, d);
  if (m.action === "inspect_asset")
    return { ...managementHandler(m, d), usage: navigationUsage(d.revision) };
  return managementHandler(m, d);
}
async function navigationPanel(handler = navigationHandler) {
  const result = await managementPanel(handler);
  await result.p.manageAsset("inspect_asset");
  return result;
}
test("asset reference navigation opens exact fresh include line without saves", async () => {
  const { p, calls } = await navigationPanel();
  let line;
  p.el("source-text").revealLine = async (n) => {
    line = n;
    return true;
  };
  const usage = p.assetUsage;
  await p.navigateAssetReference(usage, usage.locations[0], "source");
  assert.equal(p.structureMode, false);
  assert.equal(p.yamlMode, true);
  assert.equal(p.sourceFile, "layers.yaml");
  assert.equal(line, 2);
  assert.equal(p.sourceDirty, false);
  assert.match(p.el("source-location-note").textContent, /scalar mention/);
  assert.equal(
    calls.filter((c) =>
      ["save_source", "save_structure", "save_properties"].includes(c.action),
    ).length,
    0,
  );
});
test("asset reference navigation selects and reveals fresh layer", async () => {
  const { p } = await navigationPanel();
  const usage = p.assetUsage;
  p.el("search").value = "no match";
  await p.navigateAssetReference(usage, usage.layers[0], "layer");
  assert.equal(p.structureMode, false);
  assert.equal(p.yamlMode, false);
  assert.equal(p.selected, "dynamic");
  assert.equal(p.el("search").value, "");
});
test("asset navigation retains drafts and refuses before requesting sources", async () => {
  const { p, calls } = await navigationPanel();
  const usage = p.assetUsage;
  p.structureInputDirty = true;
  p.el("structure-layer").value = "keep this draft";
  await p.navigateAssetReference(usage, usage.locations[0], "source");
  assert.equal(p.structureMode, true);
  assert.equal(p.el("structure-layer").value, "keep this draft");
  assert.equal(calls.filter((c) => c.action === "sources").length, 0);
  assert.match(p.el("asset-manage-status").textContent, /Edits retained/);
});
for (const key of ["source_revision", "settings_revision"])
  test(`asset navigation rejects changed ${key} without leaving report`, async () => {
    const { p } = await navigationPanel((m, d) =>
      m.action === "sources"
        ? { ...sourceHandler(m, d), [key]: "changed" }
        : navigationHandler(m, d),
    );
    const usage = p.assetUsage;
    await p.navigateAssetReference(usage, usage.locations[0], "source");
    assert.equal(p.structureMode, true);
    assert.equal(p.yamlMode, false);
    assert.equal(p.assetUsage, usage);
    assert.match(p.el("asset-manage-status").textContent, /changed/);
  });
test("asset navigation rejects missing source lines and missing layers", async () => {
  const { p } = await navigationPanel();
  const usage = p.assetUsage;
  usage.locations[0].line = 1000;
  await p.navigateAssetReference(usage, usage.locations[0], "source");
  assert.equal(p.structureMode, true);
  assert.match(p.el("asset-manage-status").textContent, /unavailable/);
  usage.layers[0].id = "missing";
  await p.navigateAssetReference(usage, usage.layers[0], "layer");
  assert.equal(p.structureMode, true);
  assert.match(p.el("asset-manage-status").textContent, /no longer exists/);
});
test("asset navigation ignores source response after picker close", async () => {
  let resolve;
  const { p } = await navigationPanel((m, d) =>
    m.action === "sources"
      ? new Promise((r) => (resolve = r))
      : navigationHandler(m, d),
  );
  const usage = p.assetUsage;
  const waiting = p.navigateAssetReference(usage, usage.locations[0], "source");
  await tick();
  p.closeAssets();
  resolve(sourceHandler({ action: "sources" }));
  await waiting;
  assert.equal(p.sourceData, null);
  assert.equal(p.yamlMode, false);
  assert.equal(p.structureMode, true);
});

test("asset navigation rejects changed fresh scene and active gestures", async () => {
  let reads = 0;
  const { p } = await navigationPanel((m, d) =>
    m.action === "get" && ++reads > 1
      ? { ...navigationHandler(m, d), revision: "changed" }
      : navigationHandler(m, d),
  );
  const usage = p.assetUsage;
  p.treeDragId = "root";
  await p.navigateAssetReference(usage, usage.layers[0], "layer");
  assert.match(p.el("asset-manage-status").textContent, /active gesture/);
  p.treeDragId = null;
  await p.navigateAssetReference(usage, usage.layers[0], "layer");
  assert.equal(p.structureMode, true);
  assert.match(
    p.el("asset-manage-status").textContent,
    /Scene\/settings changed/,
  );
});

test("animation inspector replaces endpoints with keyframes without leaving ambiguous fields", async () => {
  const m = fullPropertyModel();
  for (const n of [m.layers[0], m.object_tree[0]]) {
    n.source_fields.animate = {
      rotation: { from: 0, to: 360, easing: "linear", ping_pong: false },
    };
    n.fields = structuredClone(n.source_fields);
  }
  const { p, calls } = await panel(m, fullHandler);
  const frames = [
    { at: 0, value: 0 },
    { at: 0.4, value: "{{ states('sensor.angle') }}", easing: "step" },
    { at: 1, value: 360 },
  ];
  fieldEdit(
    p,
    "property-animation",
    JSON.stringify({ rotation: { keyframes: frames } }),
  );
  await p.propertyAction(false);
  const req = calls.find((c) => c.action === "preview_properties");
  assert.deepEqual(req.properties.fields.animate.rotation.keyframes, frames);
  assert.ok(
    req.properties.unset.some(
      (path) => path.join(".") === "animate.rotation.from",
    ),
  );
  assert.ok(
    req.properties.unset.some(
      (path) => path.join(".") === "animate.rotation.to",
    ),
  );
  assert.equal(req.properties.fields.animate.rotation.from, undefined);
  await p.propertyAction(true);
  assert.equal(calls.filter((c) => c.action === "save_properties").length, 1);
});
test("keyframe tracks expose no misleading Start/End canvas handles", async () => {
  const m = endpointModel();
  for (const endpoint of ["from", "to"])
    m.object_tree[0].children[0].track_endpoints.left[endpoint] = {
      supported: false,
      reason: "Multi-point keyframes use the animation inspector/YAML.",
    };
  const { p } = await panel(m, fullHandler);
  p.poseMode = true;
  p.el("track-property").value = "left";
  p.el("track-endpoint").value = "to";
  p.selectLayer("root.child");
  assert.equal(p.el("stage").querySelector("[data-transform=move]"), null);
  assert.match(p.el("pose-status").textContent, /Multi-point keyframes/);
});

test("visual keyframe conversion becomes an explicit Jinja-preserving property draft", async () => {
  const m = fullPropertyModel();
  for (const n of [m.layers[0], m.object_tree[0]]) {
    n.source_fields.animate = { rotation: { from: "{{ start }}", to: 360 } };
    n.fields = structuredClone(n.source_fields);
  }
  const { p, calls } = await panel(m, fullHandler);
  p.el("keyframe-panel").open = true;
  p.el("keyframe-panel").ontoggle();
  const timeline = p.el("keyframes");
  timeline.shadowRoot.getElementById("create").click();
  assert.equal(p.propertyDirty, true);
  assert.equal(p.el("property-animation").disabled, true);
  assert.equal(p.el("property-patch").disabled, true);
  assert.equal(
    calls.some((c) => c.action === "save_properties"),
    false,
  );
  await p.propertyAction(false);
  const req = calls.find((c) => c.action === "preview_properties");
  assert.deepEqual(req.properties.fields.animate.rotation.keyframes, [
    { at: 0, value: "{{ start }}" },
    { at: 1, value: 360 },
  ]);
  assert.ok(
    req.properties.unset.some(
      (path) =>
        JSON.stringify(path) ===
        JSON.stringify(["animate", "rotation", "from"]),
    ),
  );
  p.el("keyframe-panel").open = false;
  p.el("keyframe-panel").ontoggle();
  assert.equal(p.el("property-animation").disabled, false);
});
async function visualPanel() {
  const m = fullPropertyModel();
  for (const n of [m.layers[0], m.object_tree[0]]) {
    n.source_fields.animate = {
      rotation: {
        keyframes: [
          { at: 0, value: 0 },
          { at: 0.5, value: 90 },
          { at: 1, value: 360 },
        ],
      },
    };
    n.fields = structuredClone(n.source_fields);
  }
  const result = await panel(m, fullHandler);
  result.p.el("keyframe-panel").open = true;
  result.p.el("keyframe-panel").ontoggle();
  return result;
}
test("invalid timeline inputs retain drafts, block preview/save and cannot be closed silently", async () => {
  const { p, calls } = await visualPanel(),
    component = p.el("keyframes"),
    time = component.shadowRoot.querySelector('[aria-label="Keyframe 2 time"]');
  time.value = "0";
  time.dispatchEvent(new Event("input"));
  assert.equal(p.keyframeInvalid, true);
  assert.equal(p.unsaved(), true);
  assert.equal(p.el("save-properties").disabled, true);
  assert.equal(p.el("preview-properties").disabled, true);
  await p.propertyAction(false);
  await p.propertyAction(true);
  assert.equal(
    calls.filter((c) =>
      ["save_properties", "preview_properties"].includes(c.action),
    ).length,
    0,
  );
  p.el("keyframe-panel").open = false;
  p.el("keyframe-panel").ontoggle();
  assert.equal(p.el("keyframe-panel").open, true);
  p.el("property-content").value = "{";
  p.propertyEdited("property-content");
  p.el("keyframe-panel").ontoggle();
  assert.equal(p.el("keyframe-panel").open, true);
  globalThis.confirm = () => false;
  assert.equal(p.selectLayer("root.child"), false);
  assert.equal(time.value, "0");
  globalThis.confirm = () => true;
  component.shadowRoot.getElementById("discard").click();
  assert.equal(p.keyframeInvalid, false);
});
test("active timeline drag prevents frame/layer/canvas changes and saves; cancellation is clean", async () => {
  const { p, calls } = await visualPanel(),
    component = p.el("keyframes"),
    marker = component.shadowRoot.querySelectorAll(".marker")[1];
  marker.parentElement.getBoundingClientRect = () => ({ left: 0, width: 200 });
  marker.onpointerdown({
    button: 0,
    pointerId: 1,
    isPrimary: true,
    preventDefault() {},
  });
  assert.equal(p.keyframeGesture, true);
  assert.equal(p.propertyDirty, false);
  assert.equal(p.unsaved(), true);
  assert.equal(p.el("preview-properties").disabled, true);
  assert.equal(p.selectLayer("root.child"), false);
  p.move("root", 80, 80);
  assert.equal(p.dirty, false);
  await p.freezePose();
  await p.propertyAction(true);
  assert.equal(
    calls.filter((c) => ["preview_pose", "save_properties"].includes(c.action))
      .length,
    0,
  );
  marker.onpointercancel();
  assert.equal(p.keyframeGesture, false);
  assert.equal(p.propertyDirty, false);
  assert.equal(p.unsaved(), false);
});
test("invalid raw property JSON must be repaired before opening visual mode", async () => {
  const { p } = await panel(fullPropertyModel(), fullHandler);
  fieldEdit(p, "property-animation", "{");
  p.el("keyframe-panel").open = true;
  p.el("keyframe-panel").ontoggle();
  assert.equal(p.el("keyframe-panel").open, false);
  assert.equal(p.el("property-animation").disabled, false);
  assert.match(
    p.el("property-status").textContent,
    /Fix invalid property JSON/,
  );
});
test("confirmed selection/reload discards invalid private inputs and timeline history", async () => {
  const { p } = await visualPanel(),
    component = p.el("keyframes"),
    time = component.shadowRoot.querySelector('[aria-label="Keyframe 2 time"]');
  time.value = "0.3";
  time.dispatchEvent(new Event("input"));
  time.value = "0";
  time.dispatchEvent(new Event("input"));
  assert.equal(component.history.length, 1);
  await p.load();
  assert.equal(p.keyframeInvalid, false);
  assert.equal(p.keyframeGesture, false);
  assert.equal(p.propertyDirty, false);
  assert.equal(component.history.length, 0);
  assert.equal(component.errors.size, 0);
});

test("timeline undo retains unrelated appearance drafts and Ctrl+Z stays with nested code fields", async () => {
  const { p } = await visualPanel(),
    component = p.el("keyframes");
  fieldEdit(p, "property-opacity", "0.7");
  const time = component.shadowRoot.querySelector(
    '[aria-label="Keyframe 2 time"]',
  );
  time.value = "0.3";
  time.dispatchEvent(new Event("input"));
  component.shadowRoot.getElementById("undo").click();
  const patch = p.readPropertyPatch();
  assert.equal(patch.fields.opacity, 0.7);
  assert.equal(component.tracks.rotation.keyframes[1].at, 0.5);
  let intercepted = 0;
  p.travel = () => intercepted++;
  component.dispatchEvent(
    new KeyboardEvent("keydown", {
      key: "z",
      ctrlKey: true,
      bubbles: true,
      composed: true,
    }),
  );
  assert.equal(intercepted, 0);
});

async function svgTimelinePanel() {
  const m = fullPropertyModel();
  for (const n of [m.layers[0], m.object_tree[0]]) {
    n.source_fields.svg_elements = {
      blades: {
        origin: [12, 12],
        opacity: 0.8,
        animate: { rotation: { from: "{{ angle }}", to: 360 } },
      },
      hub: { fill: "red" },
      constructor: { animate: { fill: { from: "red", to: "blue" } } },
    };
    n.source_fields.animate = { opacity: { from: 0.5, to: 1 } };
    n.fields = structuredClone(n.source_fields);
  }
  const result = await panel(m, fullHandler);
  const p = result.p;
  p.el("keyframe-panel").open = true;
  p.el("keyframe-panel").ontoggle();
  p.el("keyframe-target").value = "blades";
  p.el("keyframe-target").onchange();
  return result;
}
test("SVG timeline patches only selected animation, preserves origin/styles/siblings and removes old endpoints", async () => {
  const { p, calls } = await svgTimelinePanel(),
    timeline = p.el("keyframes");
  assert.equal(timeline.svgMode, true);
  assert.equal(p.el("property-content").disabled, true);
  timeline.shadowRoot.getElementById("create").click();
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.deepEqual(
    patch.fields.svg_elements.blades.animate.rotation.keyframes,
    [
      { at: 0, value: "{{ angle }}" },
      { at: 1, value: 360 },
    ],
  );
  assert.ok(
    patch.unset.some(
      (path) =>
        JSON.stringify(path) ===
        JSON.stringify([
          "svg_elements",
          "blades",
          "animate",
          "rotation",
          "from",
        ]),
    ),
  );
  const content = JSON.parse(p.el("property-content").value);
  assert.deepEqual(content.svg_elements.blades.origin, [12, 12]);
  assert.equal(content.svg_elements.blades.opacity, 0.8);
  assert.equal(content.svg_elements.hub.fill, "red");
  assert.deepEqual(JSON.parse(p.el("property-animation").value), {
    opacity: { from: 0.5, to: 1 },
  });
  p.el("keyframe-target").value = "";
  p.el("keyframe-target").onchange();
  assert.equal(timeline.svgMode, false);
  assert.equal(timeline.history.length, 0);
});
test("SVG target IDs including prototype-like names remain literal, with invalid-time scope protection", async () => {
  const { p } = await svgTimelinePanel();
  p.el("keyframe-target").value = "constructor";
  p.el("keyframe-target").onchange();
  const t = p.el("keyframes"),
    s = t.shadowRoot.getElementById("property");
  s.value = "fill";
  s.dispatchEvent(new Event("change"));
  t.shadowRoot.getElementById("create").click();
  assert.deepEqual(t.tracks.fill.keyframes, [
    { at: 0, value: "red" },
    { at: 1, value: "blue" },
  ]);
  t.shadowRoot.querySelector('[aria-label="Add keyframe after 1"]').click();
  const input = t.shadowRoot.querySelector('[aria-label="Keyframe 2 time"]');
  input.value = "0";
  input.dispatchEvent(new Event("input"));
  assert.equal(p.el("keyframe-target").disabled, true);
  assert.equal(p.keyframeInvalid, true);
});

async function svgManagementPanel() {
  const m = fullPropertyModel();
  for (const n of [m.layers[0], m.object_tree[0]]) {
    delete n.source_fields.shape;
    delete n.source_fields.shape_style;
    n.source_fields.source = "fan.svg";
    n.fields = structuredClone(n.source_fields);
  }
  const result = await panel(m, fullHandler);
  return result;
}
test("SVG target creation/removal is draft-only, guarded and does not alter source or sibling fields", async () => {
  const { p, calls } = await svgManagementPanel();
  p.el("svg-target-id").value = "blades";
  p.manageSvgTarget(false);
  assert.equal(p.propertyDirty, true);
  assert.equal(p.el("keyframe-target").value, "blades");
  assert.equal(p.el("keyframes").svgMode, true);
  const content = JSON.parse(p.el("property-content").value);
  assert.deepEqual(content.svg_elements.blades, {
    origin: [0, 0],
    animate: {},
  });
  assert.equal(content.source, "fan.svg");
  assert.equal(
    calls.some((c) => c.action === "save_properties"),
    false,
  );
  p.el("svg-target-id").value = "hub";
  p.manageSvgTarget(false);
  assert.equal(
    Object.keys(JSON.parse(p.el("property-content").value).svg_elements).length,
    2,
  );
  globalThis.confirm = () => false;
  p.manageSvgTarget(true);
  assert.ok(JSON.parse(p.el("property-content").value).svg_elements.hub);
  globalThis.confirm = () => true;
  p.manageSvgTarget(true);
  p.el("keyframe-target").value = "blades";
  p.el("keyframe-target").onchange();
  p.manageSvgTarget(true);
  assert.equal(
    JSON.parse(p.el("property-content").value).svg_elements,
    undefined,
  );
  assert.equal(p.el("keyframe-target").value, "");
  await p.propertyAction(false);
  assert.ok(calls.some((c) => c.action === "preview_properties"));
});
test("SVG target management refuses duplicate/invalid IDs, unsupported layers, oversized count and invalid times", async () => {
  const { p } = await svgManagementPanel();
  for (const id of ["", "has space", "1start", "<svg>", "x".repeat(129)]) {
    p.el("svg-target-id").value = id;
    p.manageSvgTarget(false);
    assert.equal(p.propertyDirty, false);
  }
  p.el("svg-target-id").value = "__proto__";
  p.manageSvgTarget(false);
  assert.ok(
    Object.hasOwn(
      JSON.parse(p.el("property-content").value).svg_elements,
      "__proto__",
    ),
  );
  const before = p.el("property-content").value;
  p.el("svg-target-id").value = "__proto__";
  p.manageSvgTarget(false);
  assert.equal(p.el("property-content").value, before);
  assert.match(p.el("svg-target-status").textContent, /already configured/);
  p.keyframeInvalid = true;
  p.form();
  p.el("svg-target-id").value = "next";
  p.manageSvgTarget(false);
  assert.equal(p.el("property-content").value, before);
  const plain = await panel(fullPropertyModel(), fullHandler);
  assert.equal(plain.p.el("svg-target-add").disabled, true);
});
test("removing an existing SVG target emits an unset without deleting its siblings or YAML", async () => {
  const { p, calls } = await svgTimelinePanel();
  p.manageSvgTarget(true);
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.ok(
    patch.unset.some(
      (path) =>
        JSON.stringify(path) === JSON.stringify(["svg_elements", "blades"]),
    ),
  );
  const content = JSON.parse(p.el("property-content").value);
  assert.equal(content.svg_elements.blades, undefined);
  assert.equal(content.svg_elements.hub.fill, "red");
  assert.equal(
    calls.some((c) => c.action === "save_source"),
    false,
  );
});
test("SVG target creation enforces the 32-target limit and re-enables after removing one", async () => {
  const { p } = await svgManagementPanel();
  const content = JSON.parse(p.el("property-content").value);
  content.svg_elements = Object.fromEntries(
    Array.from({ length: 32 }, (_, i) => ["id" + i, { origin: [0, 0] }]),
  );
  fieldEdit(p, "property-content", JSON.stringify(content));
  assert.equal(p.el("svg-target-add").disabled, true);
  p.el("keyframe-target").value = "id0";
  p.el("keyframe-target").onchange();
  p.form();
  p.manageSvgTarget(true);
  assert.equal(p.el("svg-target-add").disabled, false);
});

test("guided SVG styles preserve origin Jinja, tracks, sibling IDs and raw decimal editing", async () => {
  const { p, calls } = await svgTimelinePanel();
  assert.equal(p.el("svg-style-panel").hidden, false);
  fieldEdit(p, "svg-style-origin_x", "{{ pivot }}");
  fieldEdit(p, "svg-style-rotation", "1.");
  assert.equal(p.el("svg-style-rotation").value, "1.");
  fieldEdit(p, "svg-style-rotation", "1.5");
  fieldEdit(p, "svg-style-fill", "none");
  fieldEdit(p, "svg-style-stroke", "{{ stroke_color }}");
  fieldEdit(p, "svg-style-opacity", "0.25");
  const target = JSON.parse(p.el("property-content").value).svg_elements.blades;
  assert.deepEqual(target.origin, ["{{ pivot }}", 12]);
  assert.equal(target.rotation, 1.5);
  assert.equal(target.opacity, 0.25);
  assert.equal(target.fill, "none");
  assert.equal(target.stroke, "{{ stroke_color }}");
  assert.equal(target.animate.rotation.from, "{{ angle }}");
  assert.equal(
    JSON.parse(p.el("property-content").value).svg_elements.hub.fill,
    "red",
  );
  assert.equal(
    calls.some((c) => c.action === "save_properties"),
    false,
  );
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.equal(patch.fields.svg_elements.blades.fill, "none");
});
test("SVG reset removes only static overrides, emits unsets and retains tracks", async () => {
  const { p, calls } = await svgTimelinePanel();
  p.svgStyleEdited("opacity", true);
  p.svgStyleEdited("origin", true);
  assert.equal(p.el("svg-style-opacity").value, "");
  assert.equal(p.el("svg-style-origin_x").value, "0");
  assert.equal(p.el("svg-style-origin_y").value, "0");
  const target = JSON.parse(p.el("property-content").value).svg_elements.blades;
  assert.equal(target.opacity, undefined);
  assert.equal(target.origin, undefined);
  assert.ok(target.animate.rotation);
  await p.propertyAction(false);
  const patch = calls.find((c) => c.action === "preview_properties").properties;
  assert.ok(
    patch.unset.some(
      (path) =>
        JSON.stringify(path) ===
        JSON.stringify(["svg_elements", "blades", "origin"]),
    ),
  );
  assert.ok(
    patch.unset.some(
      (path) =>
        JSON.stringify(path) ===
        JSON.stringify(["svg_elements", "blades", "opacity"]),
    ),
  );
});
test("SVG styles track target contexts, no-target hiding, guards and invalid value retention", async () => {
  const { p } = await svgTimelinePanel(),
    field = p.el("svg-style-fill"),
    oldContext = field.contextKey;
  fieldEdit(p, "svg-style-opacity", "not a number");
  assert.equal(p.el("svg-style-opacity").value, "not a number");
  p.el("keyframe-target").value = "hub";
  p.el("keyframe-target").onchange();
  assert.notEqual(field.contextKey, oldContext);
  assert.equal(field.value, "red");
  fieldEdit(p, "svg-style-fill", "");
  assert.equal(
    JSON.parse(p.el("property-content").value).svg_elements.hub.fill,
    undefined,
  );
  p.keyframeInvalid = true;
  p.form();
  const before = p.el("property-content").value;
  fieldEdit(p, "svg-style-fill", "blue");
  assert.equal(p.el("property-content").value, before);
  p.keyframeInvalid = false;
  p.el("keyframe-target").value = "";
  p.el("keyframe-target").onchange();
  assert.equal(p.el("svg-style-panel").hidden, true);
  assert.equal(field.disabled, true);
});
test("all SVG static scalar fields accept explicit values without changing whole-layer styles", async () => {
  const { p } = await svgTimelinePanel();
  for (const [key, value] of Object.entries({
    translate_x: "-12",
    translate_y: "1e2",
    scale_x: "0",
    scale_y: "2",
    stroke_dashoffset: "{{ dash }}",
  }))
    fieldEdit(p, "svg-style-" + key, value);
  const target = JSON.parse(p.el("property-content").value).svg_elements.blades;
  assert.equal(target.translate_x, -12);
  assert.equal(target.translate_y, 100);
  assert.equal(target.scale_x, 0);
  assert.equal(target.scale_y, 2);
  assert.equal(target.stroke_dashoffset, "{{ dash }}");
  assert.equal(p.readPropertyPatch().fields?.opacity, undefined);
  p.svgStyleEdited("animate", true);
  assert.ok(
    JSON.parse(p.el("property-content").value).svg_elements.blades.animate
      .rotation,
  );
});

test("SVG discovery selection adds only valid bindings and rejects changed draft sources", async () => {
  const { p } = await svgManagementPanel();
  p.svgInspection = {
    layer: p.selected,
    sourceField: "fan.svg",
    ids: [
      { id: "blades", selectable: true, path_data: "M0 0L1 1" },
      { id: "duplicate", selectable: false },
    ],
  };
  p.el("svg-discovered-ids").append(
    Object.assign(document.createElement("option"), {
      value: "blades",
      textContent: "blades",
    }),
  );
  p.el("svg-discovered-ids").value = "blades";
  p.form();
  p.useSvgId();
  assert.equal(p.el("keyframe-target").value, "blades");
  p.el("svg-copy-source-path").click();
  assert.equal(
    JSON.parse(p.el("property-content").value).svg_elements.blades.path_data,
    "M0 0L1 1",
  );
  const content = JSON.parse(p.el("property-content").value);
  content.source = "changed.svg";
  fieldEdit(p, "property-content", JSON.stringify(content));
  p.useSvgId();
  assert.match(
    p.el("svg-discovery-status").textContent,
    /Source draft changed/,
  );
});
test("SVG inspection rejects stale replies and does not issue requests during mixed drafts", async () => {
  let resolve;
  const m = fullPropertyModel();
  for (const n of [m.layers[0], m.object_tree[0]]) {
    n.source_fields.source = "fan.svg";
    n.fields = structuredClone(n.source_fields);
  }
  const { p, calls } = await panel(m, (message, data) =>
    message.action === "inspect_svg"
      ? new Promise((r) => (resolve = r))
      : fullHandler(message, data),
  );
  p.propertyDirty = true;
  p.form();
  await p.discoverSvg();
  assert.equal(
    calls.some((c) => c.action === "inspect_svg"),
    false,
  );
  p.propertyDirty = false;
  p.form();
  const waiting = p.discoverSvg();
  p.model = { ...p.model, revision: "changed" };
  resolve({ ids: [], width: 1, height: 1, png: "", pick_png: "" });
  await waiting;
  assert.equal(p.svgInspection, null);
});
test("reference refactor preview is read-only, bound to the exact target and confirmed before apply", async () => {
  const { p, calls } = await managementPanel((m, d) =>
    m.action === "refactor_asset_plan"
      ? {
          token: "a".repeat(64),
          original_retained: true,
          scope: "Current graph only",
          unresolved: 1,
          changes: [
            {
              filename: "scene.yaml",
              line: 3,
              old: "assets/a.png",
              new: "assets/new.png",
            },
          ],
        }
      : m.action === "refactor_asset_apply"
        ? { applied: true, original_retained: true, references_updated: 1 }
        : managementHandler(m, d),
  );
  await p.manageAsset("inspect_asset");
  await p.refactorAsset(false);
  assert.match(p.el("asset-refactor-preview").textContent, /scene.yaml:3/);
  assert.equal(
    calls.some((c) => c.action === "refactor_asset_apply"),
    false,
  );
  globalThis.confirm = () => false;
  await p.refactorAsset(true);
  assert.equal(
    calls.some((c) => c.action === "refactor_asset_apply"),
    false,
  );
  globalThis.confirm = () => true;
  p.el("asset-target").value = "other.png";
  await p.refactorAsset(true);
  assert.match(p.el("asset-manage-status").textContent, /exact refactor/);
  p.el("asset-target").value = "new.png";
  await p.refactorAsset(true);
  const req = calls.find((c) => c.action === "refactor_asset_apply");
  assert.equal(req.refactor_token, "a".repeat(64));
  assert.equal(req.confirm_asset, true);
});

test("path canvas edits require Apply before guarded property Preview/Save", async () => {
  const { p, calls } = await svgTimelinePanel();
  fieldEdit(p, "svg-style-path_data", "M 0 0 L 10 10 Z");
  const canvas = p.el("path-canvas");
  canvas.el("x").value = "2";
  canvas.el("x").dispatchEvent(new Event("input"));
  assert.equal(p.pathCanvasDirty, true);
  assert.equal(p.el("save-properties").disabled, true);
  assert.equal(p.el("keyframe-target").disabled, true);
  assert.equal(p.el("svg-style-path_data").disabled, true);
  await p.propertyAction(false);
  assert.equal(
    calls.some((c) => c.action === "preview_properties"),
    false,
  );
  canvas.el("apply").click();
  assert.equal(p.pathCanvasDirty, false);
  assert.equal(p.propertyDirty, true);
  assert.match(p.el("svg-style-path_data").value, /M 2 0/);
  await p.propertyAction(false);
  assert.equal(
    calls.find((c) => c.action === "preview_properties").properties.fields
      .svg_elements.blades.path_data,
    "M 2 0 L 10 10 Z",
  );
});
test("discarded canvas edits restore clean state and target/layer changes cannot silently lose edits", async () => {
  const { p } = await svgTimelinePanel();
  fieldEdit(p, "svg-style-path_data", "M0 0 L10 10");
  p.propertyDirty = false;
  const canvas = p.el("path-canvas");
  canvas.el("x").value = "5";
  canvas.el("x").dispatchEvent(new Event("input"));
  globalThis.confirm = () => false;
  assert.equal(p.selectLayer("root.child"), false);
  assert.equal(p.pathCanvasDirty, true);
  globalThis.confirm = () => true;
  canvas.el("cancel").click();
  assert.equal(p.pathCanvasDirty, false);
  assert.equal(p.propertyDirty, false);
  canvas.el("x").value = "6";
  canvas.el("x").dispatchEvent(new Event("input"));
  await p.load();
  assert.equal(p.pathCanvasDirty, false);
  assert.equal(p.propertyDirty, false);
});
test("path canvas cannot bake Jinja or alter an animated path track", async () => {
  const { p } = await svgTimelinePanel();
  fieldEdit(p, "svg-style-path_data", "{{ chosen_path }}");
  const canvas = p.el("path-canvas");
  assert.equal(canvas.model, null);
  assert.match(canvas.el("status").textContent, /Jinja/);
  fieldEdit(p, "svg-style-path_data", "M0 0 L10 10");
  const before = JSON.parse(p.el("property-content").value).svg_elements.blades
    .animate;
  canvas.el("x").value = "1";
  canvas.el("x").dispatchEvent(new Event("input"));
  canvas.el("apply").click();
  assert.deepEqual(
    JSON.parse(p.el("property-content").value).svg_elements.blades.animate,
    before,
  );
});

test("path canvas retains stale rejected Apply instead of silently dropping its draft", async () => {
  const { p } = await svgTimelinePanel();
  fieldEdit(p, "svg-style-path_data", "M0 0 L10 10");
  const canvas = p.el("path-canvas");
  canvas.el("x").value = "4";
  canvas.el("x").dispatchEvent(new Event("input"));
  p.el("svg-style-path_data").value = "M0 0 L20 20";
  canvas.el("apply").click();
  assert.equal(p.pathCanvasDirty, true);
  assert.equal(canvas.dirty, true);
  assert.match(p.el("property-status").textContent, /retained/);
});

test("path canvas Ctrl+Z is not intercepted by floorplan position history", async () => {
  const { p } = await svgTimelinePanel();
  let intercepted = 0;
  p.travel = () => intercepted++;
  p.el("path-canvas").dispatchEvent(
    new KeyboardEvent("keydown", {
      key: "z",
      ctrlKey: true,
      bubbles: true,
      composed: true,
    }),
  );
  assert.equal(intercepted, 0);
});

test("floorplan picking uses solid interior pixels, preserves previews and never saves", async () => {
  const { p, calls } = await svgManagementPanel();
  const width = 9,
    height = 9,
    pixels = new Uint8ClampedArray(width * height * 4);
  for (let i = 0; i < pixels.length; i += 4) pixels.set([32, 32, 32, 255], i);
  const report = {
    layer: p.selected,
    sourceField: "fan.svg",
    width,
    height,
    pixels,
    ids: [{ id: "blades", selectable: true, color: [32, 32, 32] }],
    previousDraft: "prior-preview",
    markers: true,
  };
  p.svgInspection = report;
  p.svgFloorplan = report;
  p.draftImage = "pick-preview";
  p.el("svg-discovered-ids").append(
    Object.assign(document.createElement("option"), {
      value: "blades",
      textContent: "blades",
    }),
  );
  p.el("stage").getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 90,
    height: 90,
  });
  p.form();
  p.el("keyframe-target").value = "";
  p.floorplanSvgClick({ clientX: 5, clientY: 5 });
  assert.equal(p.el("keyframe-target").value, "");
  assert.equal(p.canTransformControl(p.selectedObject(), "move"), false);
  p.exitSvgFloorplan();
  assert.equal(p.draftImage, "prior-preview");
  assert.equal(p.el("markers").checked, true);
  p.svgFloorplan = report;
  p.draftImage = "pick-preview";
  p.form();
  p.floorplanSvgClick({ clientX: 45, clientY: 45 });
  assert.equal(p.el("keyframe-target").value, "blades");
  assert.equal(p.svgFloorplan, null); // New binding enters a property draft.
  assert.equal(p.propertyDirty, true);
  assert.equal(
    calls.some((c) => c.action === "save_properties" || c.action === "save"),
    false,
  );
});

test("reference scopes are opt-in, included in requests and invalidate existing plans", async () => {
  const { p, calls } = await managementPanel((m, d) =>
    m.action === "refactor_asset_plan"
      ? {
          token: "c".repeat(64),
          original_retained: true,
          scope: "Registered graphs",
          unresolved: 1,
          changes: [
            {
              filename: "other/scene.yaml",
              line: 1,
              old: "assets/a.png",
              new: "assets/new.png",
              kind: "Jinja string literal",
            },
          ],
        }
      : managementHandler(m, d),
  );
  await p.manageAsset("inspect_asset");
  assert.equal(p.el("refactor-global").checked, false);
  assert.equal(p.el("refactor-extended").checked, false);
  p.el("refactor-global").checked = true;
  p.el("refactor-global").dispatchEvent(new Event("change"));
  p.el("refactor-extended").checked = true;
  p.el("refactor-extended").dispatchEvent(new Event("change"));
  await p.refactorAsset(false);
  const req = calls.find((c) => c.action === "refactor_asset_plan");
  assert.equal(req.refactor_global, true);
  assert.equal(req.extended_refs, true);
  assert.match(
    p.el("asset-refactor-preview").textContent,
    /Jinja string literal/,
  );
  p.el("refactor-global").checked = false;
  p.el("refactor-global").dispatchEvent(new Event("change"));
  assert.equal(p.assetRefactorPlan, null);
  assert.equal(p.el("asset-refactor-apply").disabled, true);
});

test("floorplan touch uses primary pointer taps once, ignoring compatibility clicks", async () => {
  const { p } = await svgManagementPanel();
  p.svgFloorplan = { layer: p.selected };
  let picked = 0;
  p.floorplanSvgClick = () => picked++;
  const event = {
    pointerType: "touch",
    isPrimary: true,
    pointerId: 7,
    button: 0,
    clientX: 40,
    clientY: 40,
    target: p.el("stage"),
  };
  p.el("stage").onpointerdown(event);
  p.el("stage").onpointerup({ ...event, clientX: 42 });
  assert.equal(picked, 1);
  assert.ok(p.suppressCanvasClickUntil > Date.now());
  p.canvasSelect(event);
  assert.equal(picked, 1);
  assert.equal(p.svgPickTap, null);
});
test("floorplan swipes, cancelled pointers, stale contexts and secondary touches do not pick", async () => {
  const { p } = await svgManagementPanel();
  p.svgFloorplan = { layer: p.selected };
  let picked = 0;
  p.floorplanSvgClick = () => picked++;
  const event = {
    pointerType: "pen",
    isPrimary: true,
    pointerId: 7,
    button: 0,
    clientX: 40,
    clientY: 40,
    target: p.el("stage"),
  };
  p.el("stage").onpointerdown(event);
  p.el("stage").onpointermove({ ...event, clientY: 52 });
  p.el("stage").onpointerup(event);
  p.canvasSelect(event);
  assert.equal(picked, 0);
  p.el("stage").onpointerdown(event);
  p.el("stage").onpointercancel();
  p.el("stage").onpointerup(event);
  p.canvasSelect(event);
  assert.equal(picked, 0);
  p.el("stage").onpointerdown({ ...event, isPrimary: false });
  p.el("stage").onpointerup(event);
  p.el("stage").onpointerdown(event);
  p.model = { ...p.model };
  p.el("stage").onpointerup(event);
  p.el("stage").onpointerdown(event);
  p.el("stage").onpointerup({ ...event, pointerId: 8 });
  assert.ok(p.svgPickTap);
  p.exitSvgFloorplan();
  assert.equal(p.svgPickTap, null);
  assert.equal(picked, 0);
});

const previewPause = () => new Promise((resolve) => setTimeout(resolve, 1050));
test("resize auto preview renders pixels after release and never saves", async () => {
  const { p, calls } = await panel(canvasModel(), fullHandler);
  gesture(p, "resize", 30, 20);
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 25 });
  assert.equal(
    calls.some((c) => c.action === "preview_properties"),
    false,
  );
  p.endTransform({ pointerId: 8 });
  await previewPause();
  assert.equal(
    calls.filter((c) => c.action === "preview_properties").length,
    1,
  );
  assert.match(p.el("preview").src, /data:image\/png;base64/);
  assert.equal(p.propertyDirty, true);
  assert.equal(
    calls.some((c) => c.action === "save_properties"),
    false,
  );
});
test("nested move and frozen endpoint edits automatically render the selected draft", async () => {
  for (const frozen of [false, true]) {
    const { p, calls } = await panel(
      frozen ? endpointModel() : nestedCanvasModel(),
      fullHandler,
    );
    if (frozen) {
      p.poseMode = true;
      p.el("track-property").value = "left";
      p.el("track-endpoint").value = "to";
    }
    p.selectLayer("root.child");
    gesture(p, "move", 40, 26);
    p.transformMove({ pointerId: 8, clientX: 50, clientY: 36 });
    p.endTransform({ pointerId: 8 });
    await previewPause();
    const request = calls.find((c) => c.action === "preview_properties");
    assert.equal(request.layer_id, "root.child");
    if (frozen) assert.equal(request.pose_frame, 1);
    assert.match(
      p.el("preview-status").textContent,
      /Unsaved property preview/,
    );
  }
});
test("auto preview off keeps a graphical draft manually previewable", async () => {
  const { p, calls } = await panel(canvasModel(), fullHandler);
  p.el("auto-preview").checked = false;
  gesture(p, "resize", 30, 20);
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 25 });
  p.endTransform({ pointerId: 8 });
  await previewPause();
  assert.equal(
    calls.some((c) => c.action === "preview_properties"),
    false,
  );
  assert.equal(p.el("draft").disabled, false);
  await p.requestPreview();
  assert.equal(
    calls.filter((c) => c.action === "preview_properties").length,
    1,
  );
});
test("successive and cancelled transforms preserve prior pixels; failed previews do not retry", async () => {
  const { p, calls } = await panel(canvasModel(), (m, d) =>
    m.action === "preview_properties"
      ? Promise.reject(Error("bad draft"))
      : fullHandler(m, d),
  );
  p.draftImage = "data:image/png;base64,AQ==";
  p.preview();
  gesture(p, "resize", 30, 20);
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 25 });
  assert.equal(p.draftImage, "data:image/png;base64,AQ==");
  p.cancelTransform();
  assert.equal(p.draftImage, "data:image/png;base64,AQ==");
  gesture(p, "resize", 30, 20);
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 25 });
  p.endTransform({ pointerId: 8 });
  await previewPause();
  await previewPause();
  assert.equal(
    calls.filter((c) => c.action === "preview_properties").length,
    1,
  );
  assert.equal(p.draftImage, "data:image/png;base64,AQ==");
  assert.equal(p.propertyDirty, true);
  assert.match(p.el("property-status").textContent, /bad draft/);
  assert.match(p.el("preview-status").textContent, /Preview failed: bad draft/);
  assert.match(p.el("preview-status").textContent, /last image is unchanged/);
});
test("stale graphical preview response cannot replace a newer model image", async () => {
  let resolve;
  const { p } = await panel(canvasModel(), (m, d) =>
    m.action === "preview_properties"
      ? new Promise((r) => (resolve = r))
      : fullHandler(m, d),
  );
  p.el("auto-preview").checked = false;
  gesture(p, "resize", 30, 20);
  p.transformMove({ pointerId: 8, clientX: 40, clientY: 25 });
  p.endTransform({ pointerId: 8 });
  const request = p.requestPreview();
  p.model = { ...p.model, revision: "newer" };
  p.draftImage = "newer-pixels";
  resolve({ png: "AQ==", width: 100, height: 50 });
  await request;
  assert.equal(p.draftImage, "newer-pixels");
});

test("ordinary gestures send object-scoped tokens; frozen poses retain whole-scene guards", async () => {
  for (const frozen of [false, true]) {
    const m = frozen ? endpointModel() : canvasModel();
    const layer = frozen ? m.object_tree[0].children[0] : m.layers[0];
    layer.canvas_revision = "b".repeat(64);
    m.geometry_revision = "a".repeat(64);
    m.timeline = { count: 2, duration: 1, fps: 2, loop: false };
    const { p, calls } = await panel(m, fullHandler);
    p.el("auto-preview").checked = false;
    if (frozen) {
      p.poseMode = true;
      p.el("track-property").value = "left";
      p.el("track-endpoint").value = "to";
      p.selectLayer("root.child");
    }
    gesture(p, frozen ? "move" : "resize", 40, 26);
    p.transformMove({ pointerId: 8, clientX: 50, clientY: 36 });
    p.endTransform({ pointerId: 8 });
    await p.propertyAction(false);
    const request = calls.find((c) => c.action === "preview_properties");
    assert.ok(request);
    if (frozen) {
      assert.equal(request.expected_object_revision, undefined);
      assert.equal(request.pose_frame, 1);
    } else {
      assert.equal(request.expected_object_revision, "b".repeat(64));
    }
  }
});
