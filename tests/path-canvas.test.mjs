import test from "node:test";
import assert from "node:assert/strict";
import { Window } from "happy-dom";
const window = new Window();
for (const key of [
  "window",
  "document",
  "HTMLElement",
  "customElements",
  "Event",
  "CustomEvent",
  "KeyboardEvent",
])
  globalThis[key] = key === "window" ? window : window[key];
const { editablePath, movedPoint } =
  await import("../custom_components/image_compositor/www/path-canvas.js");
const path = "M 0 0 L 20 0 C 25 0 25 20 20 20 Q 10 30 0 20 Z";
function editor(source = path) {
  document.body.replaceChildren();
  const e = document.createElement("image-compositor-path-canvas");
  e.contextKey = "one";
  e.path = source;
  document.body.append(e);
  const dirty = [],
    changes = [];
  e.addEventListener("path-dirty", (event) => dirty.push(event.detail.dirty));
  e.addEventListener("path-change", (event) => changes.push(event.detail));
  return { e, dirty, changes };
}
function input(e, id, value) {
  e.el(id).value = value;
  e.el(id).dispatchEvent(new Event("input"));
}
function pointer(e) {
  const p = e.point(),
    view = e.view();
  e.canvas.getBoundingClientRect = () => ({
    left: 0,
    top: 0,
    width: 640,
    height: 360,
  });
  const x = p.x * view.scale + view.x,
    y = p.y * view.scale + view.y;
  e.down({
    button: 0,
    isPrimary: true,
    pointerId: 5,
    clientX: x,
    clientY: y,
    preventDefault() {},
  });
  return { x, y };
}
test("path parser keeps topology and distinguishes curve controls/endpoints", () => {
  const m = editablePath(path);
  assert.equal(m.points.length, 7);
  assert.deepEqual(
    m.points.map((p) => p.control),
    [false, false, true, true, false, true, false],
  );
  const changed = movedPoint(path, 2, 26.125, -4);
  assert.equal(editablePath(changed).segments[2].values[0], 26.125);
  assert.deepEqual(
    editablePath(changed).segments.map((s) => [s.command, s.values.length]),
    m.segments.map((s) => [s.command, s.values.length]),
  );
});
test("relative, implicit, arc and templated paths stay text-only instead of being baked", () => {
  for (const source of [
    "m0 0l1 1",
    "M0 0 H1",
    "M0 0 A1 1 0 0 0 2 2",
    "{{ path }}",
    "M0",
    "M0 0 X1 1",
    "M0 0L1e999 1",
    "M0 0" + " L1 1".repeat(128),
  ])
    assert.throws(() => editablePath(source));
});
test("numerical edits are private until Apply and preserve a bound original", () => {
  const { e, dirty, changes } = editor();
  input(e, "x", "1.25");
  assert.equal(e.dirty, true);
  assert.equal(changes.length, 0);
  assert.equal(dirty.at(-1), true);
  e.el("apply").click();
  assert.equal(changes.length, 1);
  assert.equal(changes[0].base, path);
  assert.equal(changes[0].contextKey, "one");
  assert.match(changes[0].value, /M 1.25 0/);
  assert.equal(e.dirty, false);
});
test("invalid coordinates are retained and block Apply until fixed or discarded", () => {
  const { e, changes } = editor();
  input(e, "x", "");
  assert.equal(e.el("x").value, "");
  assert.equal(e.dirty, true);
  assert.equal(e.el("apply").disabled, true);
  e.el("apply").click();
  assert.equal(changes.length, 0);
  input(e, "x", "12.5");
  assert.equal(e.el("apply").disabled, false);
  e.el("cancel").click();
  assert.equal(e.value, path);
  assert.equal(e.dirty, false);
});
test("a completed drag is one history step; foreign pointers and cancellation do not commit", () => {
  const { e, changes } = editor();
  const { x, y } = pointer(e);
  e.move({ pointerId: 6, clientX: x + 10, clientY: y + 10 });
  assert.equal(e.value, path);
  e.move({ pointerId: 5, clientX: x + 30, clientY: y + 15 });
  assert.notEqual(e.value, path);
  e.up({ pointerId: 5 });
  assert.equal(e.history.length, 1);
  assert.equal(changes.length, 0);
  const current = e.value;
  pointer(e);
  e.move({ pointerId: 5, clientX: x + 40, clientY: y + 30 });
  e.cancelDrag();
  assert.equal(e.value, current);
  e.el("undo").click();
  assert.equal(e.value, path);
  e.el("redo").click();
  assert.equal(e.value, current);
});
test("keyboard movement and boundary refusal never throw or save", () => {
  const { e, changes } = editor("M 1000000 0 L 999990 0");
  assert.doesNotThrow(() =>
    e.canvas.onkeydown(new KeyboardEvent("keydown", { key: "ArrowRight" })),
  );
  assert.equal(e.dirty, false);
  e.canvas.onkeydown(
    new KeyboardEvent("keydown", { key: "ArrowLeft", shiftKey: true }),
  );
  assert.match(e.value, /M 999990 0/);
  assert.equal(changes.length, 0);
});
test("history is bounded, context resets private drafts, and disabled controls cannot apply", () => {
  const { e, changes } = editor();
  for (let i = 1; i <= 25; i++) input(e, "x", String(i));
  assert.equal(e.history.length, 20);
  e.disabled = true;
  e.el("apply").click();
  assert.equal(changes.length, 0);
  e.contextKey = "two";
  e.path = path;
  assert.equal(e.dirty, false);
  assert.equal(e.history.length, 0);
});
test("echoed base leaves private points and invalid input intact", () => {
  const { e } = editor();
  input(e, "x", "5");
  input(e, "y", "");
  e.path = path;
  assert.equal(e.el("y").value, "");
  assert.equal(e.dirty, true);
  e.el("cancel").click();
  assert.equal(e.value, path);
});

test("a rejected Apply retains points and undo history", () => {
  const { e } = editor();
  input(e, "x", "5");
  e.addEventListener("path-change", (event) => event.preventDefault());
  e.el("apply").click();
  assert.equal(e.dirty, true);
  assert.equal(e.baseline, path);
  assert.equal(e.history.length, 1);
  assert.match(e.value, /M 5 0/);
});

test("canvas keyboard undo/redo is private and does not change source baseline", () => {
  const { e } = editor();
  input(e, "x", "3");
  e.canvas.onkeydown(new KeyboardEvent("keydown", { key: "z", ctrlKey: true }));
  assert.equal(e.value, path);
  e.canvas.onkeydown(
    new KeyboardEvent("keydown", { key: "z", ctrlKey: true, shiftKey: true }),
  );
  assert.match(e.value, /M 3 0/);
  assert.equal(e.baseline, path);
});
