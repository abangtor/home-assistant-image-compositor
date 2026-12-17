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
])
  globalThis[key] = key === "window" ? window : window[key];
const { loadHaCodeEditor } =
  await import("../custom_components/image_compositor/www/code-field.js");
let loads = 0;
let nextMount;
class NativeEditor extends HTMLElement {
  constructor() {
    super();
    this._value = "";
    this.mount = nextMount || Promise.resolve(true);
    nextMount = undefined;
    this.initialReadOnly = undefined;
    this.codemirror = {
      contentDOM: document.createElement("div"),
      requestMeasure() {},
    };
  }
  connectedCallback() {
    this.initialReadOnly = this.readOnly;
  }
  get value() {
    return this._value;
  }
  set value(value) {
    this._value = value;
    this.dispatchEvent(
      new CustomEvent("value-changed", {
        detail: { value },
        bubbles: true,
        composed: true,
      }),
    );
  }
  get updateComplete() {
    return this.mount;
  }
  edit(value) {
    this.value = value;
  }
}
async function field(value = "", readOnly = false) {
  const el = document.createElement("image-compositor-code-field");
  el.setAttribute("language", "jinja2");
  el.setAttribute("label", "Template");
  el.hass = { states: {} };
  el.value = value;
  el.disabled = readOnly;
  document.body.append(el);
  await el.editorReady;
  return el;
}

test("missing HA loader preserves raw text with labelled fallback", async () => {
  const el = await field("layers: !include layers.yaml\n# comment\n");
  assert.equal(el.nativeEditor, undefined);
  assert.equal(el.value, "layers: !include layers.yaml\n# comment\n");
  assert.equal(el.shadowRoot.getElementById("fallback").hidden, false);
  const text = el.shadowRoot.querySelector("textarea");
  assert.equal(text.getAttribute("aria-label"), "Template");
  let inputs = 0;
  el.oninput = () => inputs++;
  text.value = "{{ states('sensor.test') }}";
  text.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
  assert.equal(el.value, "{{ states('sensor.test') }}");
  assert.equal(inputs, 1);
  el.remove();
});

test("shared native loader upgrades fallback without losing an edited draft", async () => {
  let release;
  const ready = new Promise((resolve) => (release = resolve));
  window.loadCardHelpers = async () => {
    loads++;
    return {
      createCardElement: (config) => {
        assert.deepEqual(config, { type: "entities", entities: [] });
        return {
          constructor: {
            getConfigElement: async () => {
              await ready;
              customElements.define("ha-code-editor", NativeEditor);
            },
          },
        };
      },
    };
  };
  const el = document.createElement("image-compositor-code-field");
  el.setAttribute("language", "yaml");
  el.setAttribute("label", "Scene source");
  el.value = "initial";
  document.body.append(el);
  let inputs = 0;
  el.oninput = () => inputs++;
  el.value = "version: 1\r\nlayers: !include layers.yaml\r\n# keep\r\n";
  const shared = loadHaCodeEditor();
  release();
  await shared;
  await el.editorReady;
  assert.equal(loads, 1);
  assert.ok(el.nativeEditor);
  assert.equal(el.nativeEditor.value, el.value);
  assert.equal(inputs, 0);
  assert.equal(el.nativeEditor.mode, "yaml");
  assert.equal(el.nativeEditor.hasToolbar, true);
  assert.equal(el.nativeEditor.disableFullscreen, false);
  assert.equal(el.nativeEditor.autocompleteEntities, true);
  assert.equal(el.nativeEditor.autocompleteIcons, true);
  assert.equal(
    el.nativeEditor.codemirror.contentDOM.getAttribute("aria-label"),
    "Scene source",
  );
  assert.equal(el.shadowRoot.querySelector("textarea").hidden, true);
  el.nativeEditor.edit("changed\n");
  assert.equal(el.value, "changed\n");
  assert.equal(inputs, 1);
  el.remove();
});

test("native locks initialise safely, reject edits while locked and propagate HA context", async () => {
  const el = await field("{{ original }}", true);
  const native = el.nativeEditor;
  assert.equal(native.initialReadOnly, false);
  assert.equal(native.readOnly, true);
  native.edit("unauthorised");
  assert.equal(el.value, "{{ original }}");
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(native.value, "{{ original }}");
  el.disabled = false;
  assert.equal(native.readOnly, false);
  native.edit("{{ allowed }}");
  assert.equal(el.value, "{{ allowed }}");
  const hass = { states: { "sensor.new": { state: "5" } } };
  el.hass = hass;
  assert.equal(native.hass, hass);
  let saves = 0;
  el.addEventListener("editor-save", () => saves++);
  native.dispatchEvent(
    new CustomEvent("editor-save", { bubbles: true, composed: true }),
  );
  assert.equal(saves, 1);
  el.readOnly = true;
  native.dispatchEvent(
    new CustomEvent("editor-save", { bubbles: true, composed: true }),
  );
  assert.equal(saves, 1);
  el.remove();
});

test("file contexts recreate native history without losing raw values or emitting edits", async () => {
  const el = await field("first");
  const first = el.nativeEditor;
  let inputs = 0;
  el.oninput = () => inputs++;
  el.value = "second: !param value\n";
  el.contextKey = "file-two";
  await el.editorReady;
  assert.notEqual(el.nativeEditor, first);
  assert.equal(el.value, "second: !param value\n");
  assert.equal(el.nativeEditor.value, el.value);
  assert.equal(inputs, 0);
  first.edit("old file");
  assert.equal(el.value, "second: !param value\n");
  el.remove();
});

test("a late native mount cannot overwrite the next file or survive removal", async () => {
  let release;
  nextMount = new Promise((resolve) => (release = resolve));
  const el = document.createElement("image-compositor-code-field");
  el.value = "old";
  document.body.append(el);
  await Promise.resolve();
  el.value = "new source";
  el.contextKey = "new-file";
  let inputs = 0;
  el.oninput = () => inputs++;
  release();
  await el.editorReady;
  await el.editorReady;
  assert.equal(el.nativeEditor.value, "new source");
  assert.equal(el.shadowRoot.querySelectorAll("ha-code-editor").length, 1);
  assert.equal(inputs, 0);
  el.remove();
  assert.equal(el.nativeEditor, undefined);
  document.body.append(el);
  await el.editorReady;
  assert.equal(el.nativeEditor.value, "new source");
  el.remove();
});

test("source line reveal selects without editing native text or undo history", async () => {
  const el = await field("one\nsecond\nthird");
  let selection,
    focused = false,
    events = 0;
  el.oninput = () => events++;
  el.nativeEditor.codemirror = {
    state: {
      doc: {
        lines: 3,
        line: (n) => ({ from: [0, 4, 11][n - 1], to: [3, 10, 16][n - 1] }),
      },
    },
    dispatch: (s) => (selection = s),
    focus: () => (focused = true),
  };
  assert.equal(await el.revealLine(2), true);
  assert.deepEqual(selection, {
    selection: { anchor: 4, head: 10 },
    scrollIntoView: true,
  });
  assert.equal(focused, true);
  assert.equal(events, 0);
  assert.equal(el.value, "one\nsecond\nthird");
  assert.equal(await el.revealLine(-1), false);
  el.remove();
});
test("line reveal rejects stale context and plain-text fallback handles CRLF", async () => {
  const el = await field("one\r\nsecond\rthird");
  el._native.remove();
  el._native = undefined;
  el._input.hidden = false;
  assert.equal(await el.revealLine(2), true);
  assert.equal(el._input.selectionStart, 5);
  assert.equal(el._input.selectionEnd, 11);
  let finish;
  el.editorReady = new Promise((r) => (finish = r));
  const reveal = el.revealLine(3);
  el._contextKey = "different";
  finish();
  assert.equal(await reveal, false);
  el.remove();
});
