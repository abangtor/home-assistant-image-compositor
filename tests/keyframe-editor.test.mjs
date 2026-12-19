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
globalThis.confirm = () => true;
const { validPoints } =
  await import("../custom_components/image_compositor/www/keyframe-editor.js");
const base = () => ({
  rotation: {
    keyframes: [
      { at: 0, value: 0 },
      { at: 0.5, value: "{{ angle }}", easing: "step" },
      { at: 1, value: 360 },
    ],
    easing: "ease_in_out",
    ping_pong: true,
  },
});
function editor(tracks = base()) {
  document.body.replaceChildren();
  const e = document.createElement("image-compositor-keyframe-editor");
  e.contextKey = "test";
  e.tracks = tracks;
  document.body.append(e);
  const changes = [],
    invalid = [],
    gestures = [];
  e.addEventListener("keyframes-change", (event) => changes.push(event.detail));
  e.addEventListener("keyframes-invalid", (event) =>
    invalid.push(event.detail.invalid),
  );
  e.addEventListener("keyframes-gesture", (event) =>
    gestures.push(event.detail.active),
  );
  return {
    e,
    get: (id) => e.shadowRoot.getElementById(id),
    find: (label) => e.shadowRoot.querySelector(`[aria-label="${label}"]`),
    changes,
    invalid,
    gestures,
  };
}
function edit(input, value) {
  input.value = value;
  input.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
}
function pointer(h, index = 1) {
  const marker = h.e.shadowRoot.querySelectorAll(".marker")[index];
  marker.parentElement.getBoundingClientRect = () => ({ left: 10, width: 200 });
  marker.onpointerdown({
    preventDefault() {},
    button: 0,
    isPrimary: true,
    pointerId: 7,
  });
  return marker;
}
test("valid points enforce ordering, static times, scalar values, bounds and cap", () => {
  assert.ok(validPoints(base().rotation));
  for (const at of [true, "0.5", "{{ x }}", NaN, Infinity, -1, 0, 1]) {
    const t = base().rotation;
    t.keyframes[1].at = at;
    assert.equal(validPoints(t), false);
  }
  for (const value of [true, {}, [], null, NaN]) {
    const t = base().rotation;
    t.keyframes[1].value = value;
    assert.equal(validPoints(t), false);
  }
  const t = base().rotation;
  t.from = 0;
  assert.equal(validPoints(t), false);
  delete t.from;
  t.keyframes[0].at = 0.1;
  assert.equal(validPoints(t), false);
});
test("conversion preserves expressions and flags without evaluating templates", () => {
  const h = editor({
    rotation: {
      from: "{{ states('sensor.angle') }}",
      to: "{{ end }}",
      easing: "step",
      ping_pong: true,
    },
    opacity: { from: 0, to: 1 },
  });
  h.get("create").click();
  assert.deepEqual(h.e.tracks.rotation, {
    keyframes: [
      { at: 0, value: "{{ states('sensor.angle') }}" },
      { at: 1, value: "{{ end }}" },
    ],
    easing: "step",
    ping_pong: true,
  });
  assert.deepEqual(h.e.tracks.opacity, { from: 0, to: 1 });
  assert.equal(h.changes.length, 1);
  assert.equal(h.get("create").disabled, true);
});
test("create uses explicit defaults, add copies raw Jinja, endpoints cannot be removed", () => {
  const h = editor({});
  h.get("create").click();
  assert.equal(h.e.tracks.rotation.keyframes[1].value, 360);
  const j = editor();
  j.find("Add keyframe after 2").click();
  assert.deepEqual(j.e.tracks.rotation.keyframes[2], {
    at: 0.75,
    value: "{{ angle }}",
  });
  assert.equal(j.find("Remove keyframe 1").disabled, true);
  assert.equal(j.find("Remove keyframe 4").disabled, true);
  j.find("Remove keyframe 2").click();
  assert.equal(j.e.tracks.rotation.keyframes.length, 3);
});
test("values use exact Jinja or finite numeric values and preserve editor focus", () => {
  const h = editor(),
    field = h.e.shadowRoot.querySelectorAll("image-compositor-code-field")[1];
  edit(field, "{% set x = 3 %}{{ x + amount }}");
  assert.equal(
    h.e.tracks.rotation.keyframes[1].value,
    "{% set x = 3 %}{{ x + amount }}",
  );
  assert.equal(
    h.e.shadowRoot.querySelectorAll("image-compositor-code-field")[1],
    field,
  );
  edit(field, "1.25e2");
  assert.equal(h.e.tracks.rotation.keyframes[1].value, 125);
  edit(field, "true");
  assert.equal(h.e.tracks.rotation.keyframes[1].value, "true");
  edit(field, "1e999");
  assert.equal(h.e.tracks.rotation.keyframes[1].value, "1e999");
});
test("invalid times remain visible, block mutations, and recover without dropping valid edits", () => {
  const h = editor(),
    time = h.find("Keyframe 2 time");
  edit(time, "0");
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.5);
  assert.equal(time.value, "0");
  assert.equal(h.invalid.at(-1), true);
  assert.equal(h.find("Add keyframe after 1").disabled, true);
  assert.equal(h.get("property").disabled, true);
  edit(time, "0.25");
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.25);
  assert.equal(h.invalid.at(-1), false);
  assert.equal(h.get("property").disabled, false);
  edit(time, "");
  h.get("discard").click();
  assert.equal(h.invalid.at(-1), false);
  assert.equal(h.find("Keyframe 2 time").value, "0.25");
});
test("echoing tracks retains invalid input, history and native editor instances", () => {
  const h = editor(),
    time = h.find("Keyframe 2 time");
  edit(time, "0.3");
  edit(time, "");
  h.e.tracks = h.e.tracks;
  assert.equal(h.find("Keyframe 2 time"), time);
  assert.equal(time.value, "");
  assert.equal(h.e.errors.size, 1);
  assert.equal(h.e.history.length, 1);
});
test("drag commits one history step and cancellation returns exactly to baseline", () => {
  const h = editor(),
    m = pointer(h);
  assert.deepEqual(h.gestures, [true]);
  m.onpointermove({ pointerId: 7, clientX: 170 });
  m.onpointermove({ pointerId: 7, clientX: 190 });
  assert.equal(h.changes.length, 0);
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.5);
  m.onpointerup({ pointerId: 7 });
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.9);
  assert.equal(h.e.history.length, 1);
  assert.deepEqual(h.gestures, [true, false]);
  const next = pointer(h);
  next.onpointermove({ pointerId: 7, clientX: 100 });
  next.onpointercancel();
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.9);
  assert.equal(h.changes.length, 1);
});
test("drag clamps between neighbors, supports shift snapping and ignores foreign pointers", () => {
  const h = editor(),
    m = pointer(h);
  m.onpointermove({ pointerId: 8, clientX: 200 });
  assert.equal(h.e.drag.current, 0.5);
  m.onpointermove({ pointerId: 7, clientX: 151, shiftKey: true });
  assert.equal(h.e.drag.current, 0.7);
  m.onpointermove({ pointerId: 7, clientX: -500 });
  assert.ok(h.e.drag.current > 0);
  m.onpointermove({ pointerId: 7, clientX: 900 });
  assert.ok(h.e.drag.current < 1);
  m.onpointercancel();
});
test("Escape cancels, arrows edit time and keyboard Shift uses five percent", () => {
  const h = editor(),
    m = pointer(h);
  m.onpointermove({ pointerId: 7, clientX: 200 });
  m.onkeydown(new KeyboardEvent("keydown", { key: "Escape" }));
  assert.equal(h.e.drag, null);
  assert.equal(h.changes.length, 0);
  m.onkeydown(
    new KeyboardEvent("keydown", { key: "ArrowRight", shiftKey: true }),
  );
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.55);
});
test("history is bounded, undo/redo preserves Jinja, and edits clear redo", () => {
  const h = editor();
  for (let i = 1; i <= 25; i++)
    edit(h.find("Keyframe 2 time"), String(Number((0.1 + i / 100).toFixed(2))));
  assert.equal(h.e.history.length, 20);
  h.get("undo").click();
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.34);
  h.get("redo").click();
  assert.equal(h.e.tracks.rotation.keyframes[1].at, 0.35);
  h.get("undo").click();
  edit(h.find("Keyframe 2 time"), "0.6");
  assert.equal(h.e.future.length, 0);
  assert.equal(h.e.tracks.rotation.keyframes[1].value, "{{ angle }}");
});
test("oversized edit blocks save instead of silently accepting a different value", () => {
  const h = editor(),
    field = h.e.shadowRoot.querySelectorAll("image-compositor-code-field")[1];
  edit(field, "x".repeat(256 * 1024));
  assert.equal(h.invalid.at(-1), true);
  assert.equal(h.changes.length, 0);
  assert.match(h.get("message").textContent, /256 KiB/);
  h.get("discard").click();
  assert.equal(h.e.errors.size, 0);
});
test("context changes clear history and private invalid drafts, stale value events ignored", () => {
  const h = editor(),
    field = h.e.shadowRoot.querySelectorAll("image-compositor-code-field")[1];
  edit(h.find("Keyframe 2 time"), "0.2");
  edit(h.find("Keyframe 2 time"), "");
  h.e.contextKey = "new";
  assert.equal(h.e.history.length, 0);
  assert.equal(h.e.errors.size, 0);
  edit(field, "999");
  assert.equal(h.e.tracks.rotation.keyframes[1].value, "{{ angle }}");
});
test("per-point and track easing plus pingpong edits survive undo", () => {
  const h = editor(),
    segment = h.find("Keyframe 2 outgoing easing");
  segment.value = "inherit";
  segment.dispatchEvent(new Event("change"));
  assert.equal(h.e.tracks.rotation.keyframes[1].easing, undefined);
  assert.equal(h.find("Keyframe 3 outgoing easing").disabled, true);
  const easing = h.find("Track easing");
  easing.value = "step";
  easing.dispatchEvent(new Event("change"));
  assert.equal(h.e.tracks.rotation.easing, "step");
  h.get("undo").click();
  assert.equal(h.e.tracks.rotation.easing, "ease_in_out");
});
test("32 point cap, unsupported tracks, external data isolation and disabled controls", () => {
  const data = {
    rotation: {
      keyframes: Array.from({ length: 32 }, (_, i) => ({
        at: i / 31,
        value: i,
      })),
    },
  };
  const h = editor(data);
  assert.equal(h.find("Add keyframe after 1").disabled, true);
  h.e.disabled = true;
  h.get("undo").click();
  assert.deepEqual(h.e.tracks, data);
  h.e.disabled = false;
  edit(h.find("Keyframe 2 time"), "0.02");
  assert.equal(data.rotation.keyframes[1].at, 1 / 31);
  h.e.tracks = { rotation: { from: 0, to: 2, keyframes: [] } };
  assert.equal(h.get("create").disabled, true);
  assert.match(h.get("hint").textContent, /cannot be edited/);
});

test("foreign pointer completion and delayed lost capture do not cancel a newer drag", () => {
  const h = editor(),
    old = pointer(h);
  old.onpointermove({ pointerId: 7, clientX: 150 });
  old.onpointerup({ pointerId: 7 });
  const current = pointer(h);
  old.onlostpointercapture({ pointerId: 7 });
  assert.ok(h.e.drag);
  current.onpointercancel({ pointerId: 9 });
  assert.ok(h.e.drag);
  current.onpointerup({ pointerId: 9 });
  assert.ok(h.e.drag);
  current.onpointercancel({ pointerId: 7 });
  assert.equal(h.e.drag, null);
});

test("SVG mode exposes numeric/color/path tracks with explicit SVG-unit and color defaults", () => {
  const h = editor({});
  h.e.configureSvg(true);
  assert.deepEqual(
    Array.from(h.get("property").options).map((o) => o.value),
    [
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
    ],
  );
  h.get("property").value = "fill";
  h.get("property").dispatchEvent(new Event("change"));
  h.get("create").click();
  assert.deepEqual(h.e.tracks.fill.keyframes, [
    { at: 0, value: "#ffffff" },
    { at: 1, value: "#000000" },
  ]);
  h.get("property").value = "translate_x";
  h.get("property").dispatchEvent(new Event("change"));
  h.get("create").click();
  assert.equal(h.e.tracks.translate_x.keyframes[1].value, 100);
  h.e.configureSvg(false);
  assert.equal(h.e.property, "rotation");
  assert.equal(h.e.history.length, 0);
});
