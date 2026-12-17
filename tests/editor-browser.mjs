import { chromium } from "playwright";
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import assert from "node:assert/strict";
const script = await readFile(
  new URL(
    "../custom_components/image_compositor/www/editor.js",
    import.meta.url,
  ),
  "utf8",
);
const html = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0;font-family:Arial;--primary-color:#1976d2}</style><script type="module">
import '/editor.js';
const model={entry_id:'a',title:'Living room floorplan',revision:'one',state_revision:1,canvas:{width:1000,height:500},entity_id:'image.mock',ready:true,stale:false,overrides:{},layers:[{id:'room-icon',editable:true,visible:true,left:20,top:30,base_left:20,base_top:30,anchor:'center'},{id:'phone-position',editable:false,visible:true,left:65,top:40,base_left:null,base_top:null,anchor:'center',properties_editable:true,properties:{left:'{{ room_x }}%',top:'{{ room_y }}%',variables:{room_x:65,room_y:40}},source_properties:{left:'{{ room_x }}%',top:'{{ room_y }}%',variables:{room_x:65,room_y:40}}}]};
model.object_tree=[{id:'room-icon',kind:'group',root_id:'room-icon',children:[{id:'room-icon.label',kind:'text',nested:true,root_id:'room-icon',properties:{left:'50%',top:'50%',variables:{}},children:[]}]},{id:'phone-position',kind:'icon',root_id:'phone-position',children:[]}];
window.sourceText='version: 1\\nlayers: []\\n';window.calls=[];const p=document.createElement('image-compositor-editor');p.hass={states:{'image.mock':{attributes:{entity_picture:'/api/image_proxy/image.mock'}}},callWS:async m=>{window.calls.push(m);if(m.action==='list')return[{entry_id:'a',title:model.title}];if(m.action==='get')return structuredClone(model);if(m.action==='sources')return{files:{'scene.yaml':window.sourceText},source_revision:'source-one',settings_revision:'settings-one'};if(m.action==='validate_source')return{valid:true};if(m.action==='save_source'){window.sourceText=m.text;return{backup:'.scene.yaml.test.bak'};}if(m.action==='save_properties')return{saved:true};if(m.action==='preview'||m.action==='preview_properties'){const c=document.createElement('canvas');c.width=1000;c.height=500;const x=c.getContext('2d');x.fillStyle='#e8eef4';x.fillRect(0,0,1000,500);x.strokeStyle='#526778';x.lineWidth=12;x.strokeRect(30,30,940,440);x.beginPath();x.moveTo(350,30);x.lineTo(350,470);x.moveTo(650,30);x.lineTo(650,300);x.lineTo(970,300);x.stroke();const pos=(m.layouts||{})['room-icon']||{left:20,top:30};x.beginPath();x.arc(pos.left*10,pos.top*5,35,0,2*Math.PI);x.fillStyle='#1976d2';x.fill();return{png:c.toDataURL('image/png').split(',')[1],width:1000,height:500};}model.overrides=m.layouts;model.revision='two';return{revision:'two',overrides:m.layouts};},callService:async()=>{throw new Error('No HA services in this mock browser test');}};document.body.append(p);window.panel=p;window.ready=p.ready;
</script>`;
const svg =
  '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="500"><rect width="1000" height="500" fill="#e8eef4"/><path d="M30 30H970V470H30ZM350 30V470M650 30V300H970M30 300H350" fill="none" stroke="#526778" stroke-width="12"/><circle cx="200" cy="150" r="35" fill="#1976d2"/><text x="500" y="440" font-size="28">Synthetic layout preview</text></svg>';
const server = createServer((req, res) => {
  const path = new URL(req.url, "http://localhost").pathname;
  res.setHeader(
    "Content-Type",
    path === "/editor.js"
      ? "text/javascript"
      : path.startsWith("/api/")
        ? "image/svg+xml"
        : "text/html",
  );
  res.end(
    path === "/editor.js" ? script : path.startsWith("/api/") ? svg : html,
  );
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.CHROMIUM_PATH,
});
const out = process.env.SCREENSHOT_DIR || "/tmp/image-compositor-editor";
await mkdir(out, { recursive: true });
try {
  for (const [name, viewport] of [
    ["desktop", { width: 1366, height: 900 }],
    ["mobile", { width: 390, height: 844 }],
  ]) {
    const context = await browser.newContext({
      viewport,
      isMobile: name === "mobile",
      hasTouch: name === "mobile",
    });
    const page = await context.newPage();
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("dialog", (d) => d.accept());
    await page.goto("http://127.0.0.1:" + server.address().port);
    await page.evaluate(() => window.ready);
    const stage = page.locator("#stage"),
      marker = page.getByRole("button", {
        name: "Position room-icon",
        exact: true,
      });
    await page
      .getByRole("treeitem", { name: "room-icon.label", exact: true })
      .click();
    assert.equal(
      await page
        .getByRole("button", { name: "Save properties", exact: true })
        .isDisabled(),
      true,
    );
    assert.match(
      await page.locator("#property-context").textContent(),
      /Child of room-icon/,
    );
    await page
      .getByRole("treeitem", { name: "room-icon", exact: true })
      .click();
    if (name === "desktop") {
      for (const [label, delta] of [
        ["Resize object tree", 60],
        ["Resize properties sidebar", -60],
      ]) {
        const divider = page.getByRole("separator", {
          name: label,
          exact: true,
        });
        const before = Number(await divider.getAttribute("aria-valuenow"));
        await divider.scrollIntoViewIfNeeded();
        const r = await divider.boundingBox();
        await page.mouse.move(
          r.x + r.width / 2,
          r.y + Math.min(30, r.height / 2),
        );
        await page.mouse.down();
        await page.mouse.move(
          r.x + r.width / 2 + delta,
          r.y + Math.min(30, r.height / 2),
          { steps: 5 },
        );
        await page.mouse.up();
        assert.ok(
          Number(await divider.getAttribute("aria-valuenow")) > before + 40,
        );
      }
      const stored = await page.evaluate(() =>
        JSON.parse(
          localStorage.getItem("image-compositor-editor-pane-sizes-v1"),
        ),
      );
      assert.equal(stored.tree, 280);
      assert.equal(stored.properties, 400);
      await page.reload();
      await page.evaluate(() => window.ready);
      assert.equal(
        await page
          .getByRole("separator", { name: "Resize object tree", exact: true })
          .getAttribute("aria-valuenow"),
        "280",
      );
      const props = page.getByRole("separator", {
        name: "Resize properties sidebar",
        exact: true,
      });
      await props.focus();
      await props.press("Home");
      assert.equal(await props.getAttribute("aria-valuenow"), "340");
      await page
        .getByRole("button", { name: "Reset pane sizes", exact: true })
        .click();
    } else {
      assert.equal(
        await page
          .getByRole("separator", { name: "Resize object tree", exact: true })
          .isVisible(),
        false,
      );
      const divider = page.getByRole("separator", {
        name: "Resize object tree height",
        exact: true,
      });
      await divider.scrollIntoViewIfNeeded();
      const r = await divider.boundingBox();
      const client = await context.newCDPSession(page);
      const x = r.x + r.width / 2,
        y = r.y + r.height / 2;
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x, y, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x, y: y - 60, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      assert.ok(Number(await divider.getAttribute("aria-valuenow")) < 330);
    }
    await stage.scrollIntoViewIfNeeded();
    const box = await stage.boundingBox();
    const start = await marker.boundingBox();
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      const x = start.x + start.width / 2,
        y = start.y + start.height / 2;
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x, y, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [
          { x: box.x + box.width * 0.7, y: box.y + box.height * 0.6, id: 1 },
        ],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
    } else {
      await page.mouse.move(
        start.x + start.width / 2,
        start.y + start.height / 2,
      );
      await page.mouse.down();
      await page.mouse.move(box.x + box.width * 0.7, box.y + box.height * 0.6, {
        steps: 5,
      });
      await page.mouse.up();
    }
    const point = await page.evaluate(() => window.panel.layouts["room-icon"]);
    assert.ok(
      Math.abs(point.left - 70) < 1 && Math.abs(point.top - 60) < 1,
      JSON.stringify(point),
    );
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save").length,
      ),
      0,
    );
    await page.getByRole("button", { name: "Center X", exact: true }).click();
    await page.getByRole("button", { name: "Nudge left", exact: true }).click();
    assert.equal(
      await page.evaluate(() => window.panel.layouts["room-icon"].left),
      49,
    );
    await page.getByLabel("Left (%)", { exact: true }).fill("80.25");
    await page.getByLabel("Top (%)", { exact: true }).fill("40.5");
    await page.getByLabel("Top (%)", { exact: true }).press("Tab");
    await page.waitForFunction(() =>
      window.panel.draftImage?.startsWith("data:image/png;base64,"),
    );
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save").length,
      ),
      0,
    );
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await page.getByRole("button", { name: "Redo", exact: true }).click();
    assert.equal(
      await page.evaluate(() => window.panel.layouts["room-icon"].top),
      40.5,
    );
    await page.getByLabel("Grid", { exact: true }).check();
    await page.getByLabel("Zoom", { exact: true }).selectOption("2");
    assert.equal(
      await page.evaluate(() => window.panel.el("stage").style.width),
      "200%",
    );
    assert.equal(
      await page.evaluate(() => {
        const v = window.panel.shadowRoot.querySelector(".viewport");
        return v.scrollWidth > v.clientWidth;
      }),
      true,
    );
    await page.getByLabel("Markers", { exact: true }).uncheck();
    assert.equal(await marker.isVisible(), false);
    await page.getByLabel("Markers", { exact: true }).check();
    await page.getByLabel("Zoom", { exact: true }).selectOption("1");
    await page.getByLabel("Search layers", { exact: true }).fill("phone");
    assert.equal(await page.getByRole("treeitem").count(), 1);
    await page.getByLabel("Search layers", { exact: true }).fill("");
    await page.waitForFunction(() => !!window.panel.draftImage);
    await page.screenshot({
      path: out + "/" + name + "-draft.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Save positions", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.dirty && !window.panel.pending,
    );
    const saves = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save"),
    );
    assert.equal(saves.length, 1);
    assert.deepEqual(saves[0].layouts["room-icon"], { left: 80.25, top: 40.5 });
    assert.equal(saves[0].expected_revision, "one");
    await page
      .getByRole("treeitem", { name: "phone-position", exact: true })
      .click();
    assert.equal(
      await page.getByLabel("Left (%)", { exact: true }).isDisabled(),
      true,
    );
    await page
      .getByLabel("Left expression (pixels, % or Jinja)", { exact: true })
      .fill("{{ room_x + 5 }}%");
    await page
      .getByLabel("Layer variables (JSON object; strings may contain Jinja)", {
        exact: true,
      })
      .fill('{"room_x":58,"room_y":40}');
    await page
      .getByRole("button", {
        name: "Validate & preview properties",
        exact: true,
      })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    assert.match(
      await page.locator("#property-status").textContent(),
      /current render valid/,
    );
    await page.screenshot({
      path: out + "/" + name + "-inspector.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    const propertySaves = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save_properties"),
    );
    assert.equal(propertySaves.length, 1);
    assert.equal(propertySaves[0].properties.left, "{{ room_x + 5 }}%");
    assert.equal(propertySaves[0].properties.variables.room_x, 58);
    await page
      .getByRole("treeitem", { name: "room-icon", exact: true })
      .click();
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth,
      ),
      false,
    );
    await page
      .getByRole("button", { name: "Edit all YAML", exact: true })
      .click();
    assert.equal(
      await page.getByRole("navigation", { name: "Scene objects" }).isVisible(),
      false,
    );
    assert.equal(
      await page
        .getByRole("complementary", { name: "Selected object properties" })
        .isVisible(),
      false,
    );
    assert.equal(
      await page
        .getByRole("separator", {
          name: "Resize properties sidebar",
          exact: true,
        })
        .isVisible(),
      false,
    );
    assert.equal(
      await page.getByLabel("Auto preview", { exact: true }).isVisible(),
      false,
    );
    assert.equal(
      await page.getByLabel("Markers", { exact: true }).isVisible(),
      false,
    );
    const previewBox = await page.locator("main").boundingBox();
    const yamlBox = await page.locator("#source-panel").boundingBox();
    if (name === "desktop") {
      assert.ok(yamlBox.x >= previewBox.x + previewBox.width - 1);
      assert.ok(Math.abs(yamlBox.y - previewBox.y) < 2);
    } else assert.ok(yamlBox.y >= previewBox.y + previewBox.height - 1);
    await page.screenshot({
      path: out + "/" + name + "-yaml-split.png",
      fullPage: true,
    });
    await page
      .getByLabel("YAML source", { exact: true })
      .fill("version: 1\nlayers: []\n# source draft");
    await page
      .getByRole("button", { name: "Validate YAML", exact: true })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save_source").length,
      ),
      0,
    );
    await page.getByRole("button", { name: "Save YAML", exact: true }).click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.sourceDirty,
    );
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save_source").length,
      ),
      1,
    );
    assert.equal(
      await page.evaluate(() => window.panel.el("workspace").dataset.yaml),
      "true",
    );
    await page.getByRole("button", { name: "Close YAML", exact: true }).click();
    assert.equal(
      await page.getByRole("navigation", { name: "Scene objects" }).isVisible(),
      true,
    );
    assert.equal(
      await page
        .getByRole("complementary", { name: "Selected object properties" })
        .isVisible(),
      true,
    );
    assert.deepEqual(errors, []);
    await page.screenshot({ path: out + "/" + name + ".png", fullPage: true });
    if (name === "desktop") {
      await page.evaluate(() => {
        window.panel.model.canvas = { width: 50, height: 100 };
        window.panel.draw();
      });
      const portrait = await stage.boundingBox();
      assert.ok(portrait.height <= viewport.height * 0.71);
      assert.ok(Math.abs(portrait.width / portrait.height - 0.5) < 0.01);
      await page.evaluate(() => {
        window.panel.style.width = "500px";
      });
      assert.equal(
        await page.evaluate(
          () =>
            getComputedStyle(
              window.panel.shadowRoot.querySelector(".body"),
            ).gridTemplateColumns.split(/\s+/).length === 1,
        ),
        true,
      );
    }
    await context.close();
    console.log(
      name +
        " drag/touch, numeric edits, confirmation, single save, readonly and responsive checks passed",
    );
  }
} finally {
  await browser.close();
  await new Promise((r) => server.close(r));
}
