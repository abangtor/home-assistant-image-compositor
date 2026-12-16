import test from "node:test";
import assert from "node:assert/strict";
import { Window } from "happy-dom";
const window = new Window();
for (const k of [
  "window",
  "document",
  "HTMLElement",
  "customElements",
  "Event",
  "KeyboardEvent",
])
  globalThis[k] = k === "window" ? window : window[k];
globalThis.confirm = () => true;
await import("../custom_components/image_compositor/www/editor.js");
const model = () => ({
  entry_id: "a",
  title: "Test <img>",
  revision: "one",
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
  assert.equal(p.dirty, true);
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
  const { p } = await panel(d);
  p.el("top").value = "70";
  p.el("top").dispatchEvent(new Event("change"));
  assert.equal(p.layouts.root.left, d.layers[0].left);
  assert.equal(p.layouts.root.top, 70);
});
