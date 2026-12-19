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
const { editablePath, movedPoint, arcParameters, topologyEdit } =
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
test("templated, malformed and oversized paths remain refused", () => {
  for (const source of [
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

test("relative points retain commands and later relative geometry follows SVG semantics", () => {
  const source = "m 10 10 l 20 0 0 20 z m 50 0 l 5 5";
  const m = editablePath(source);
  assert.deepEqual(
    m.absolute.map((s) => s.values),
    [[10, 10], [30, 10], [30, 30], [], [60, 10], [65, 15]],
  );
  const changed = editablePath(movedPoint(source, 1, 35, 12));
  assert.equal(changed.segments[1].command, "l");
  assert.deepEqual(changed.segments[1].values, [25, 2, 0, 20]);
  assert.deepEqual(changed.absolute[2].values, [35, 32]);
});
test("horizontal vertical and reflected smooth controls normalize accurately", () => {
  const m = editablePath(
    "M10 10 h20 v20 c0 5 10 5 10 0 s10 -5 10 0 q5 10 10 0 t10 0",
  );
  assert.equal(m.points[1].axis, "x");
  assert.equal(m.points[2].axis, "y");
  assert.deepEqual(m.absolute[4].values, [40, 25, 50, 25, 50, 30]);
  assert.deepEqual(m.absolute[6].values, [65, 20, 70, 30]);
  const { e } = editor("M0 0 H20 V30");
  e.selected = 1;
  e.render();
  assert.equal(e.el("y").disabled, true);
  assert.equal(e.el("x").disabled, false);
});
test("arc endpoint/radius handles and all arc parameters remain bounded", () => {
  const source = "M0 0 a20 10 30 0 1 30 5";
  const m = editablePath(source);
  assert.equal(m.points.length, 4);
  assert.equal(m.points[2].radius, 0);
  const changed = editablePath(
    arcParameters(source, 1, { rx: 25, angle: 60, large: 1, sweep: 0 }),
  );
  assert.deepEqual(changed.segments[1].values, [25, 10, 60, 1, 0, 30, 5]);
  const p = m.points[2];
  const radius = editablePath(
    movedPoint(source, 2, p.cx + 30 * p.ux, p.cy + 30 * p.uy),
  );
  assert.ok(Math.abs(radius.segments[1].values[0] - 30) < 1e-8);
  for (const patch of [{ rx: -1 }, { angle: Infinity }, { large: 2 }])
    assert.throws(() => arcParameters(source, 1, patch));
  assert.throws(() => editablePath("M0 0 A1 1 0 2 0 1 1"));
});
test("topology edits require confirmation, stay private and undo in one step", () => {
  const { e, changes } = editor("m0 0 l20 20");
  e.selected = 1;
  e.render();
  globalThis.confirm = () => false;
  e.el("insert").click();
  assert.equal(e.dirty, false);
  globalThis.confirm = () => true;
  e.el("insert").click();
  assert.equal(editablePath(e.value).absolute.length, 3);
  assert.equal(changes.length, 0);
  e.el("undo").click();
  assert.equal(e.value, "m0 0 l20 20");
  e.el("segment-type").value = "C";
  e.el("convert").click();
  assert.match(e.value, /C /);
  assert.throws(() => topologyEdit("M0 0 L1 1", 0, "delete"), /Moveto/);
});
test("invalid arc inputs block Apply but remain repairable without discarding", () => {
  const { e } = editor("M0 0 A20 10 0 0 1 30 5");
  e.selected = 1;
  e.render();
  e.el("rx").value = "";
  e.el("rx").dispatchEvent(new Event("change"));
  assert.equal(e.el("apply").disabled, true);
  assert.equal(e.el("rx").disabled, false);
  e.el("rx").value = "25";
  e.el("rx").dispatchEvent(new Event("change"));
  assert.equal(e.el("apply").disabled, false);
  assert.equal(e.history.length, 1);
});
