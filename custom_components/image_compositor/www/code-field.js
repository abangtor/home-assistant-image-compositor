// Raw-text adapter for HA's native editor. Never parse/dump YAML in the browser.
let nativeLoad;
export function loadHaCodeEditor() {
  if (customElements.get("ha-code-editor")) return Promise.resolve();
  if (nativeLoad) return nativeLoad;
  let timeout;
  nativeLoad = Promise.race([
    (async () => {
      if (!window.loadCardHelpers)
        throw new Error("HA card helpers are unavailable");
      const helpers = await window.loadCardHelpers();
      // This built-in editor imports HA's shared YAML/code editor in supported HA.
      // No card is attached, and no configuration or service is changed.
      const card = await helpers.createCardElement({
        type: "entities",
        entities: [],
      });
      await card.constructor.getConfigElement();
      if (!customElements.get("ha-code-editor"))
        throw new Error("HA did not register its code editor");
    })(),
    new Promise((_, reject) => {
      timeout = setTimeout(
        () => reject(new Error("HA editor loading timed out")),
        10000,
      );
    }),
  ])
    .catch((error) => {
      nativeLoad = undefined;
      throw error;
    })
    .finally(() => clearTimeout(timeout));
  return nativeLoad;
}

export class CompositorCodeField extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open", delegatesFocus: true });
    this._value = "";
    this._disabled = false;
    this._readOnly = false;
    this._error = false;
    this._generation = 0;
    this._syncing = 0;
    this.shadowRoot.innerHTML = `<style>
      :host{display:block;min-width:0} [hidden]{display:none!important}textarea{display:block;width:100%;box-sizing:border-box;min-height:var(--code-field-min-height,90px);padding:10px;resize:vertical;font:14px/1.5 monospace;color:var(--primary-text-color,#18212b);background:var(--primary-background-color,#f4f6f8);border:1px solid var(--divider-color,#aeb8c2);border-radius:8px;tab-size:2}textarea:focus-visible{outline:2px solid var(--primary-color,#1976d2)}:host([error]) textarea{border-color:var(--error-color,#db4437)}ha-code-editor{display:block;min-width:0;--code-mirror-height:var(--code-field-min-height,90px)}p{font:12px/1.4 sans-serif;color:var(--secondary-text-color,#52606d);margin:5px 0}button{font:inherit;cursor:pointer;color:inherit;background:transparent;border:1px solid var(--divider-color,#aeb8c2);border-radius:5px;padding:3px 6px;margin-left:5px}
    </style><textarea spellcheck="false" autocapitalize="off" autocomplete="off"></textarea><p id="fallback" hidden>HA code editor unavailable; plain-text fallback.<button type="button">Retry</button></p>`;
    this._input = this.shadowRoot.querySelector("textarea");
    this._fallback = this.shadowRoot.getElementById("fallback");
    this._fallback.querySelector("button").onclick = () =>
      this.loadNative(true);
    this._input.oninput = (e) => {
      e.stopPropagation();
      if (this.disabled || this.readOnly) return;
      this._value = this._input.value;
      this.error = false;
      this.dispatchEvent(new Event("input", { bubbles: true, composed: true }));
    };
  }
  connectedCallback() {
    this._input.setAttribute(
      "aria-label",
      this.getAttribute("label") || "Code",
    );
    this._input.value = this._value;
    this._input.disabled = this.disabled;
    this._input.readOnly = this.readOnly;
    this.editorReady = this.loadNative();
  }
  disconnectedCallback() {
    this._generation++;
    if (this._native) {
      this._native.remove();
      this._native = undefined;
    }
    this._input.hidden = false;
    this._input.setAttribute(
      "aria-label",
      this.getAttribute("label") || "Code",
    );
  }
  get value() {
    return this._value;
  }
  set value(value) {
    value = String(value ?? "");
    if (value === this._value) return;
    this._value = value;
    this._input.value = value;
    this.syncNativeValue();
  }
  get disabled() {
    return this._disabled;
  }
  set disabled(value) {
    this._disabled = !!value;
    this._input.disabled = this._disabled;
    this.syncNativeOptions();
  }
  get readOnly() {
    return this._readOnly;
  }
  set readOnly(value) {
    this._readOnly = !!value;
    this._input.readOnly = this._readOnly;
    this.syncNativeOptions();
  }
  get error() {
    return this._error;
  }
  set error(value) {
    this._error = !!value;
    this.toggleAttribute("error", this._error);
    this.syncNativeOptions();
  }
  set hass(value) {
    this._hass = value;
    if (this._native) this._native.hass = value;
    if (
      this.isConnected &&
      !this._native &&
      (!this._attempted || customElements.get("ha-code-editor"))
    )
      this.editorReady = this.loadNative();
  }
  get contextKey() {
    return this._contextKey;
  }
  set contextKey(value) {
    if (value === this._contextKey) return;
    this._contextKey = value;
    this._generation++;
    this.error = false;
    if (this._native) {
      this._native.remove();
      this._native = undefined;
    }
    this._input.hidden = false;
    this._input.setAttribute(
      "aria-label",
      this.getAttribute("label") || "Code",
    );
    this._input.value = this._value;
    if (this.isConnected) this.editorReady = this.loadNative(true);
  }
  get nativeEditor() {
    return this._native;
  }
  focus(options) {
    if (this._native) this._native.focus(options);
    else this._input.focus(options);
  }
  async revealLine(number) {
    if (!Number.isInteger(number) || number < 1) return false;
    const context = this._contextKey,
      value = this._value;
    for (let attempt = 0; attempt < 3; attempt++) {
      const ready = this.editorReady;
      await ready;
      if (this.editorReady === ready) break;
    }
    if (
      !this.isConnected ||
      this._contextKey !== context ||
      this._value !== value
    )
      return false;
    const view = this._native?.codemirror;
    if (view?.state?.doc && view.dispatch) {
      const line = view.state.doc.line(Math.min(number, view.state.doc.lines));
      view.dispatch({
        selection: { anchor: line.from, head: line.to },
        scrollIntoView: true,
      });
      view.focus();
      return true;
    }
    if (this._native) {
      this._native.focus();
      return false;
    }
    const breaks = [...this._value.matchAll(/\r\n|\r|\n/g)],
      index = Math.min(number, breaks.length + 1) - 1;
    const start = index
      ? breaks[index - 1].index + breaks[index - 1][0].length
      : 0;
    const end = breaks[index]?.index ?? this._value.length;
    this._input.focus();
    this._input.setSelectionRange(start, end);
    this._input.scrollTop = index * 21;
    return true;
  }
  syncNativeOptions() {
    if (!this._native) return;
    this._native.readOnly = this.disabled || this.readOnly;
    this._native.error = this.error;
  }
  syncNativeValue() {
    const native = this._native;
    if (!native || native.value === this._value) return;
    this._syncing++;
    native.value = this._value;
    Promise.resolve(native.updateComplete)
      .catch(() => {})
      .finally(() => this._syncing--);
  }
  loadNative(retry = false) {
    if (this._loading) return this._loading;
    if (this._native) return Promise.resolve(true);
    if (this._attempted && !retry && !customElements.get("ha-code-editor"))
      return Promise.resolve(false);
    this._attempted = true;
    const generation = this._generation;
    this._loading = (async () => {
      let native;
      try {
        await loadHaCodeEditor();
        if (!this.isConnected || generation !== this._generation) return false;
        native = document.createElement("ha-code-editor");
        native.hidden = true;
        native.mode = this.getAttribute("language") || "yaml";
        native.hass = this._hass;
        native.hasToolbar = true;
        native.disableFullscreen = false;
        native.autocompleteEntities = true;
        native.autocompleteIcons = true;
        native.linewrap = true;
        // Older HA initializes completion sources only when initially editable.
        // Mount hidden, then lock before exposure; canonical input is guarded too.
        native.readOnly = false;
        native.value = this._value;
        native.addEventListener("value-changed", (event) => {
          event.stopPropagation();
          if (this._native !== native || this._syncing) return;
          if (this.disabled || this.readOnly) {
            this.syncNativeValue();
            return;
          }
          const value = event.detail?.value;
          if (typeof value !== "string" || value === this._value) return;
          this._value = value;
          this._input.value = value;
          this.error = false;
          this.dispatchEvent(
            new Event("input", { bubbles: true, composed: true }),
          );
        });
        native.addEventListener("editor-save", (event) => {
          event.stopPropagation();
          if (this._native !== native || this.disabled || this.readOnly) return;
          this.dispatchEvent(
            new CustomEvent("editor-save", { bubbles: true, composed: true }),
          );
        });
        this.shadowRoot.append(native);
        await native.updateComplete;
        native.value = this._value;
        native.readOnly = this.disabled || this.readOnly;
        native.error = this.error;
        await native.updateComplete;
        if (!this.isConnected || generation !== this._generation) {
          native.remove();
          return false;
        }
        native.codemirror?.contentDOM?.setAttribute(
          "aria-label",
          this.getAttribute("label") || "Code",
        );
        this._native = native;
        native.hidden = false;
        this._input.hidden = true;
        this._input.removeAttribute("aria-label");
        this._fallback.hidden = true;
        native.codemirror?.requestMeasure();
        return true;
      } catch (error) {
        this._nativeError = error;
        native?.remove();
        if (generation === this._generation) {
          this._input.hidden = false;
          this._fallback.hidden = false;
        }
        return false;
      } finally {
        this._loading = undefined;
        if (this.isConnected && generation !== this._generation)
          this.editorReady = this.loadNative(true);
      }
    })();
    return this._loading;
  }
}
if (!customElements.get("image-compositor-code-field"))
  customElements.define("image-compositor-code-field", CompositorCodeField);
