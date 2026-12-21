import { chromium } from "playwright";
import { createServer } from "node:http";
import { readFile, mkdir } from "node:fs/promises";
import { join, basename } from "node:path";
import assert from "node:assert/strict";
const script = await readFile(
  new URL(
    "../custom_components/image_compositor/www/editor.js",
    import.meta.url,
  ),
  "utf8",
);
const codeFieldScript = await readFile(
  new URL(
    "../custom_components/image_compositor/www/code-field.js",
    import.meta.url,
  ),
  "utf8",
);
const nativeRoot = process.env.NATIVE_HA_FRONTEND_DIR;
let nativeBootstrap;
if (nativeRoot) {
  const fixture = JSON.parse(
    await readFile(join(nativeRoot, "fixture.json"), "utf8"),
  );
  const app = await readFile(join(nativeRoot, fixture.app), "utf8");
  assert.ok(app.includes("u(8412);"));
  // Test-only bootstrap: retain the official module runtime but skip HA app startup.
  nativeBootstrap =
    app.replace("u(8412);", "window.__haWebpack=u;") +
    `
await Promise.all(${JSON.stringify(fixture.initial_chunks)}.map(id=>window.__haWebpack.e(id)));await window.__haWebpack(${fixture.module});`;
}
const html = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{margin:0;font-family:Arial;--primary-color:#1976d2}</style><script type="module">
import '/editor.js';
${nativeRoot ? `try{await import('/frontend_latest/native-bootstrap.js');}catch(error){window.fixtureError={text:String(error),type:typeof error,name:error?.name,message:error?.message,keys:Object.getOwnPropertyNames(error||{}),eventType:error?.type,target:error?.target?.src||error?.target?.href};console.error('Bootstrap error',JSON.stringify(window.fixtureError));}` : ""}
${nativeRoot ? `window.loadCardHelpers=async()=>({createCardElement:()=>({constructor:{getConfigElement:()=>import('/frontend_latest/native-bootstrap.js')}})});` : ""}
const model={entry_id:'a',title:'Living room floorplan',revision:'one',state_revision:1,canvas:{width:1000,height:500},entity_id:'image.mock',ready:true,stale:false,overrides:{},layers:[{id:'room-icon',editable:true,visible:true,left:20,top:30,base_left:20,base_top:30,anchor:'center'},{id:'phone-position',editable:false,visible:true,left:65,top:40,base_left:null,base_top:null,anchor:'center',properties_editable:true,properties:{left:'{{ room_x }}%',top:'{{ room_y }}%',variables:{room_x:65,room_y:40}},source_properties:{left:'{{ room_x }}%',top:'{{ room_y }}%',variables:{room_x:65,room_y:40}}}]};
model.object_tree=[{id:'room-icon',kind:'group',root_id:'room-icon',children:[{id:'room-icon.label',kind:'text',nested:true,root_id:'room-icon',properties:{left:'50%',top:'50%',variables:{}},children:[]}]},{id:'phone-position',kind:'icon',root_id:'phone-position',children:[]}];
const inspectorFields={text:'Office',text_style:{size:20,color:'#ffffff'},layout:{left:'50%',top:'50%',width:'auto',anchor:'center'},variables:{},conditions:[],opacity:1,rotation:0,hue:0,saturation:1,blend_mode:'normal'};
const nested=model.object_tree[0].children[0];nested.properties_editable=true;nested.fields=structuredClone(inspectorFields);nested.source_fields=structuredClone(inspectorFields);nested.property_patch={};nested.source_properties=structuredClone(nested.properties);nested.coordinate_space={width:200,height:100};
for(const root of model.layers){root.fields=structuredClone(inspectorFields);root.source_fields=structuredClone(inspectorFields);root.property_patch={};root.coordinate_space={width:1000,height:500};root.fields.layout.left=root.source_properties?.left || '20%';root.source_fields.layout.left=root.fields.layout.left;root.fields.variables=root.source_properties?.variables || {};root.source_fields.variables=structuredClone(root.fields.variables);}
for(const root of model.layers){root.properties_editable=true;root.fields.layout.top=root.source_properties?.top || String(root.top)+'%';root.source_fields.layout.top=root.fields.layout.top;root.properties ||= {left:root.fields.layout.left,top:root.fields.layout.top,variables:{}};root.source_properties ||= structuredClone(root.properties);}
model.layers[0].geometry={left:100,top:100,width:200,height:100,rotation:0,native:true};model.layers[0].transform_editable=true;
window.sourceText='version: 1\\nlayers: []\\n';window.calls=[];const p=document.createElement('image-compositor-editor');p.hass={states:{'image.mock':{attributes:{entity_picture:'/api/image_proxy/image.mock'}}},callWS:async m=>{window.calls.push(m);if(m.action==='inspect_svg'){const c=document.createElement('canvas');c.width=c.height=64;const x=c.getContext('2d');x.fillStyle='red';x.fillRect(0,0,32,64);x.fillStyle='blue';x.fillRect(32,0,32,64);const png=c.toDataURL('image/png').split(',')[1];x.fillStyle='rgb(32,32,32)';x.fillRect(0,0,32,64);x.fillStyle='rgb(60,32,32)';x.fillRect(32,0,32,64);return{ids:[{id:'blades',tag:'g',selectable:true,color:[32,32,32]},{id:'shape',tag:'path',selectable:true,color:[60,32,32],path_data:'M0 0 L20 0 L20 20 Z'}],width:64,height:64,png,pick_png:c.toDataURL('image/png').split(',')[1],source:'fan.svg',truncated:false,source_space:!m.floorplan,pose_frame:m.pose_frame||0};}if(m.action==='refactor_asset_plan')return{token:'b'.repeat(64),changes:[{filename:'fragment.yaml',line:2,old:'assets/uploaded.png',new:'assets/renamed.png'}],scope:'Static graph only',unresolved:1,original_retained:true};if(m.action==='refactor_asset_apply')return{applied:true,original_retained:true,references_updated:1};if(m.action==='preview_pose'){const f=structuredClone(p.model);f.timeline={count:4,duration:1,fps:4,loop:false};f.pose_frame=m.pose_frame;f.geometry_revision='e'.repeat(63)+String(m.pose_frame);f.ready=true;f.stale=false;const root=f.object_tree[0];root.geometry={left:100+m.pose_frame*20,top:100,width:200,height:100,rotation:0,native:true};root.pose_controls=['resize','rotate'];root.transform_editable=false;root.snapshot_transform_editable=true;root.editable=false;Object.assign(f.layers[0],root);const n=root.children[0];n.geometry={left:160+m.pose_frame*20,top:135,width:80,height:30,rotation:0,native:true,parent_left:100+m.pose_frame*20,parent_top:100,scale_x:1,scale_y:1,anchor_left:100,anchor_top:50};n.coordinate_space={width:200,height:100};n.fields.text=n.source_fields.text="{{ states('sensor.label') }}";n.pose_controls=['move','resize','rotate'];n.transform_editable=false;n.snapshot_transform_editable=true;n.fields.layout.left=n.source_fields.layout.left='{{ 50 }}%';n.template_controls={left:{supported:true,source:'{{ 50 }}%',expression:' 50 ',suffix:true,kind:'left',adjustment:{pixels:0,percent:0,factor:1},resolved_pixels:100}};n.template_control_blocked={};n.fields.animate=n.source_fields.animate={left:{from:0,to:'{{ 100 }}'}};n.track_endpoints={left:{to:{supported:true,reason:null,value:100,weight:1,percent:false,size:200,property:'left',endpoint:'to',kind:'move',template:{supported:true,source:'{{ 100 }}',expression:' 100 ',suffix:false,kind:'left',adjustment:{pixels:0,percent:0,factor:1},resolved_pixels:100}}}};const c=document.createElement('canvas');c.width=1000;c.height=500;const x=c.getContext('2d');x.fillStyle='#e8eef4';x.fillRect(0,0,1000,500);x.fillStyle='#1976d2';x.fillRect(n.geometry.left,n.geometry.top,80,30);return{png:c.toDataURL('image/png').split(',')[1],width:1000,height:500,model:f};}if(m.action==='list')return[{entry_id:'a',title:model.title}];if(m.action==='get')return structuredClone(model);if(m.action==='export_scene')return{filename:'scene-effective.yaml',directory:'.',bytes:51,text:'version: 1\\ncanvas: {width: 10, height: 10}\\nlayers: []\\n',counts:{structural_operations:0,properties_applied:0,properties_ignored:0,positions_applied:0,positions_ignored:0}};if(m.action==='trash_assets')return{items:[{archive:'a'.repeat(32)+'-uploaded.png',name:'uploaded.png',bytes:12}]};if(m.action==='inspect_trash_asset')return{asset_revision:'e'.repeat(64),original_name:'uploaded.png',reference_hints:0,bytes:12};if(m.action==='restore_asset')return{moved:true,restored:true,target:'assets/uploaded.png',references_rewritten:false};if(m.action==='inspect_asset')return{asset_revision:'f'.repeat(64),bytes:12,reference_hints:2,usage:{scene_revision:model.revision,source_revision:'source-one',settings_revision:'settings-one',layers:[{id:'room-icon',field:'source',kind:'definition'}],locations:[{filename:'fragment.yaml',line:2,column:3}],dynamic_fields:1,snapshot_current:true,truncated:false,warnings:[]}};if(m.action==='rename_asset'||m.action==='trash_asset')return{moved:true,target:'assets/renamed.png',references_rewritten:false};if(m.action==='upload_asset')return{uploaded:true,source:'assets/uploaded.png',bytes:68,width:1,height:1,settings_changed:false};if(m.action==='assets')return{root:m.asset_root,folder:m.asset_folder||'',items:m.asset_folder?[{name:'art.svg',folder:null,source:'/local/holidays/art.svg',bytes:100}]:[{name:'holidays',folder:'holidays',source:null,bytes:null}]};if(m.action==='sources')return{files:{'scene.yaml':window.sourceText,'fragment.yaml':'# Fragment\\nlayers: []\\n'},source_revision:'source-one',settings_revision:'settings-one',locations:{ids:{'room-icon':[{filename:'fragment.yaml',line:2,kind:'id'}],'room-icon.label':[{filename:'fragment.yaml',line:2,kind:'id'}]},templates:{},warnings:[]}};if(m.action==='structure')return{operations:window.journal||[],settings_revision:'settings-one',problem:null};if(m.action==='reset_structure'){window.journal=[];return{saved:true};}if(m.action==='save_structure'){window.journal=m.structure_operations;const node={id:'created',kind:'text',root_id:'created',children:[]};model.object_tree.push(node);model.layers.push({...node,visible:true,editable:false});return{saved:true};}if(m.action==='overrides')return{settings_revision:'settings-one',groups:[{kind:'position',present:true,bound:true,binding:'scene.yaml',total:1,rows:[{id:'room-icon',value:JSON.stringify(model.overrides?.['room-icon']||{left:20,top:30},null,2),status:'applies when visible',removable:true}]},{kind:'properties',present:false,bound:false,rows:[],total:0}]};if(m.action==='remove_overrides'){delete model.overrides['room-icon'];return{saved:true};}if(m.action==='validate_source')return{valid:true};if(m.action==='save_source'){window.sourceText=m.text;return{backup:'.scene.yaml.test.bak'};}if(m.action==='save_properties')return{saved:true};if(m.action==='preview'||m.action==='preview_properties'||m.action==='preview_source'||m.action==='preview_structure'){const c=document.createElement('canvas');c.width=1000;c.height=500;const x=c.getContext('2d');x.fillStyle='#e8eef4';x.fillRect(0,0,1000,500);x.strokeStyle='#526778';x.lineWidth=12;x.strokeRect(30,30,940,440);x.beginPath();x.moveTo(350,30);x.lineTo(350,470);x.moveTo(650,30);x.lineTo(650,300);x.lineTo(970,300);x.stroke();const pos=(m.layouts||{})['room-icon']||{left:20,top:30};x.beginPath();x.arc(pos.left*10,pos.top*5,35,0,2*Math.PI);x.fillStyle='#1976d2';x.fill();return{png:c.toDataURL('image/png').split(',')[1],width:1000,height:500,canvas:{width:1000,height:500},apply_saved_overrides:m.apply_saved_overrides!==false,property_override_count:0,position_override_count:Object.keys(model.overrides||{}).length,...(m.action==='preview_structure'?{operations:m.compact_structure?m.structure_operations.slice(-1):[...m.structure_operations,...(m.structure_edit?[m.structure_edit]:[])],...(m.compact_structure?{compaction:{changed:true,operations_before:m.structure_operations.length,operations_after:1,bytes_before:200,bytes_after:100}}:{}),object_tree:[...model.object_tree,...(m.structure_edit?.action==='add'?[{id:'created',kind:'text',root_id:'created',children:[]}]:[])],selected_id:m.structure_edit?.action==='add'?'created':null}:{})};}model.overrides=m.layouts;model.revision='two';return{revision:'two',overrides:m.layouts};},callService:async()=>{throw new Error('No HA services in this mock browser test');}};document.body.append(p);${nativeRoot ? `p.hass={...p.hass,entities:{},devices:{},areas:{},floors:{},localize:(key)=>({'ui.common.undo':'Undo','ui.common.redo':'Redo','ui.components.yaml-editor.copy_to_clipboard':'Copy to Clipboard','ui.components.yaml-editor.enter_fullscreen':'Enter fullscreen','ui.components.yaml-editor.exit_fullscreen':'Exit fullscreen'}[key]||key),formatEntityState:s=>s.state,formatEntityName:s=>s.attributes.friendly_name||s.entity_id,language:'en',locale:{language:'en'},states:{...p.hass.states,'sensor.editor_demo':{entity_id:'sensor.editor_demo',state:'25',attributes:{friendly_name:'Demo temperature'}}}};p.hass.states['image.mock'].entity_id='image.mock';p.hass.states['image.mock'].state='2025-12-01';` : ""}window.panel=p;window.ready=p.ready;
</script>`;
const svg =
  '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="500"><rect width="1000" height="500" fill="#e8eef4"/><path d="M30 30H970V470H30ZM350 30V470M650 30V300H970M30 300H350" fill="none" stroke="#526778" stroke-width="12"/><circle cx="200" cy="150" r="35" fill="#1976d2"/><text x="500" y="440" font-size="28">Synthetic layout preview</text></svg>';
const server = createServer(async (req, res) => {
  const path = new URL(req.url, "http://localhost").pathname;
  try {
    if (
      process.env.NATIVE_TEST_DEBUG &&
      nativeRoot &&
      !path.endsWith(".js") &&
      !path.startsWith("/api/") &&
      path !== "/"
    )
      console.error("Native asset requested:", path);
    let body, type;
    if (path === "/editor.js") {
      body = script;
      type = "text/javascript";
    } else if (path === "/object-presets.js") {
      body = await readFile(
        new URL(
          "../custom_components/image_compositor/www/object-presets.js",
          import.meta.url,
        ),
        "utf8",
      );
      type = "text/javascript";
    } else if (path === "/path-geometry.js") {
      body = await readFile(
        new URL(
          "../custom_components/image_compositor/www/path-geometry.js",
          import.meta.url,
        ),
        "utf8",
      );
      type = "text/javascript";
    } else if (path === "/path-canvas.js") {
      body = await readFile(
        new URL(
          "../custom_components/image_compositor/www/path-canvas.js",
          import.meta.url,
        ),
        "utf8",
      );
      type = "text/javascript";
    } else if (path === "/keyframe-editor.js") {
      body = await readFile(
        new URL(
          "../custom_components/image_compositor/www/keyframe-editor.js",
          import.meta.url,
        ),
        "utf8",
      );
      type = "text/javascript";
    } else if (path === "/code-field.js") {
      body = codeFieldScript;
      type = "text/javascript";
    } else if (nativeRoot && path === "/frontend_latest/native-bootstrap.js") {
      body = nativeBootstrap;
      type = "text/javascript";
    } else if (
      nativeRoot &&
      path.startsWith("/frontend_latest/") &&
      path.endsWith(".js")
    ) {
      body = await readFile(join(nativeRoot, basename(path)));
      type = "text/javascript";
    } else if (
      nativeRoot &&
      path.startsWith("/static/") &&
      path.endsWith(".json")
    ) {
      body = await readFile(join(nativeRoot, path.slice(1)));
      type = "application/json";
    } else if (path.startsWith("/api/")) {
      body = svg;
      type = "image/svg+xml";
    } else {
      body = html;
      type = "text/html";
    }
    res.setHeader("Content-Type", type);
    res.end(body);
  } catch {
    res.writeHead(404);
    res.end();
  }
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
    if (nativeRoot)
      page.on("console", (msg) => {
        if (msg.type() === "error")
          console.error("Native fixture console:", msg.text());
      });
    page.on("pageerror", (e) => {
      errors.push(e.message);
      if (nativeRoot) console.error("Native fixture page error:", e.stack);
    });
    const dialogMessages = [];
    page.on("dialog", (d) => {
      dialogMessages.push(d.message());
      d.accept();
    });
    await page.goto("http://127.0.0.1:" + server.address().port);
    await page.waitForFunction(() => !!window.ready, {}, { timeout: 60000 });
    if (nativeRoot) {
      const error = await page.evaluate(() => window.fixtureError);
      assert.equal(error, undefined, JSON.stringify(error));
    }
    await page.evaluate(() => window.ready);
    const [download] = await Promise.all([
      page.waitForEvent("download"),
      page
        .getByRole("button", { name: "Download scene YAML", exact: true })
        .click(),
    ]);
    assert.equal(download.suggestedFilename(), "scene-effective.yaml");
    const exportedText = await readFile(await download.path(), "utf8");
    assert.ok(exportedText.startsWith("version: 1\ncanvas:"));
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "export_scene").length,
      ),
      1,
    );
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.find((c) => c.action === "export_scene")
            .expected_revision,
      ),
      "one",
    );
    assert.ok(
      (await page.locator("#status").textContent()).includes("NEW helper"),
    );
    if (nativeRoot)
      await page.waitForFunction(
        () => !!window.panel.el("property-left").nativeEditor,
        {},
        { timeout: 60000 },
      );
    const firstRow = page.getByRole("treeitem", {
      name: "room-icon",
      exact: true,
    });
    const compactBox = await firstRow.boundingBox();
    assert.ok(
      compactBox.height <= (name === "desktop" ? 28 : 36),
      JSON.stringify(compactBox),
    );
    await page
      .getByLabel("Tree row density", { exact: true })
      .selectOption("comfortable");
    const comfortableBox = await firstRow.boundingBox();
    assert.ok(comfortableBox.height >= (name === "desktop" ? 37 : 43));
    await page
      .getByLabel("Tree row density", { exact: true })
      .selectOption("compact");
    const label = firstRow.locator(".tree-label"),
      originalLabel = await label.textContent();
    await label.evaluate(
      (el) => (el.textContent = "very_long_object_name_".repeat(12)),
    );
    assert.ok(
      await page.evaluate(() => {
        const el = window.panel.el("tree-scroll");
        return el.scrollWidth <= el.clientWidth + 1;
      }),
    );
    await label.evaluate(
      (el, value) => (el.textContent = value),
      originalLabel,
    );
    assert.equal(
      await page
        .getByRole("treeitem", { name: "room-icon.label", exact: true })
        .locator(".tree-label")
        .textContent(),
      "label",
    );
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
      await page.waitForFunction(() => !!window.ready, {}, { timeout: 60000 });
      await page.evaluate(() => window.ready);
      if (nativeRoot)
        await page.waitForFunction(
          () => !!window.panel.el("property-left").nativeEditor,
          {},
          { timeout: 60000 },
        );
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
    if (nativeRoot)
      await page
        .getByLabel("Left expression (pixels, % or Jinja)", { exact: true })
        .press("Control+s");
    else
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
    if (nativeRoot) {
      await page.waitForFunction(
        () => !!window.panel.el("source-text").nativeEditor,
      );
      const native = page.locator("#source-text").locator("ha-code-editor");
      const text = page.getByLabel("YAML source", { exact: true });
      const nativeBox = await native.boundingBox();
      assert.ok(
        nativeBox.height >= viewport.height * 0.5,
        JSON.stringify(nativeBox),
      );
      await text.fill("first file draft");
      await page
        .getByLabel("YAML file", { exact: true })
        .selectOption("fragment.yaml");
      await page.waitForFunction(
        () => !!window.panel.el("source-text").nativeEditor,
      );
      const fragment = await page.evaluate(
        () => window.panel.el("source-text").value,
      );
      await text.press("Control+z");
      assert.equal(
        await page.evaluate(() => window.panel.el("source-text").value),
        fragment,
      );
      await page
        .getByLabel("YAML file", { exact: true })
        .selectOption("scene.yaml");
      await page.waitForFunction(
        () => !!window.panel.el("source-text").nativeEditor,
      );
      await text.fill(
        "version: 1\ncanvas:\n  width: 100\n  height: 50\nlayers: !include layers.yaml\n# keep this comment\n",
      );
      await page.waitForFunction(() => window.panel.sourceDirty);
      assert.ok(await native.locator(".cm-lineNumbers").count());
      assert.ok(await native.locator(".cm-content span[class]").count());
      assert.ok(await native.locator(".cm-foldGutter").count());
      await native
        .locator(".cm-foldGutter .cm-gutterElement")
        .filter({ hasText: "⌄" })
        .first()
        .click();
      assert.ok(await native.locator(".cm-foldPlaceholder").count());
      await native.locator(".cm-foldPlaceholder").first().click();
      assert.ok(
        await native
          .getByRole("button", { name: "Copy to Clipboard", exact: true })
          .count(),
      );
      await text.press("Control+f");
      await native
        .locator(".cm-search input")
        .first()
        .waitFor({ state: "visible" });
      await native.locator(".cm-search input").first().press("Escape");
      await native
        .getByRole("button", { name: "Enter fullscreen", exact: true })
        .click();
      await page.waitForFunction(() =>
        window.panel
          .el("source-text")
          .nativeEditor.classList.contains("fullscreen"),
      );
      const fullscreenBox = await native.boundingBox();
      assert.ok(fullscreenBox.width > viewport.width * 0.85);
      await native
        .getByRole("button", { name: "Exit fullscreen", exact: true })
        .click();
      await text.fill("entity_id: sensor.editor_");
      await text.press("End");
      await text.press("Control+Space");
      const option = native
        .getByRole("option")
        .filter({ hasText: "sensor.editor_demo" })
        .first();
      await option.waitFor({ state: "visible" });
      await option.click();
      await page.waitForFunction(() =>
        window.panel.el("source-text").value.includes("sensor.editor_demo"),
      );
      const before = await page.evaluate(
        () => window.panel.el("source-text").value,
      );
      await text.press("Control+End");
      await text.press("Enter");
      await text.pressSequentially("# change");
      await text.press("Control+z");
      assert.ok(
        (await page.evaluate(() => window.panel.el("source-text").value))
          .length <
          before.length + 10,
      );
      await page.screenshot({
        path: out + "/" + name + "-native-code.png",
        fullPage: true,
      });
    }
    await page.screenshot({
      path: out + "/" + name + "-yaml-split.png",
      fullPage: true,
    });
    if (nativeRoot)
      await page.waitForFunction(
        () => !!window.panel.el("source-text").nativeEditor,
      );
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
    // Auto-preview the exact in-memory source while the code editor stays usable.
    await page.waitForFunction(() => window.panel.sourcePreviewFrame);
    assert.match(
      await page.locator("#preview-status").textContent(),
      /Unsaved YAML preview/,
    );
    assert.equal(
      await page.getByLabel("YAML source", { exact: true }).isEditable(),
      true,
    );
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save_source").length,
      ),
      0,
    );
    await page.getByLabel("Auto-preview YAML", { exact: true }).uncheck();
    await page.getByLabel("Apply saved overrides", { exact: true }).uncheck();
    assert.match(
      await page.locator("#preview-status").textContent(),
      /out of date/,
    );
    await page
      .getByRole("button", { name: "Preview YAML", exact: true })
      .click();
    await page.waitForFunction(() => !window.panel.sourcePreviewBusy);
    assert.match(
      await page.locator("#preview-status").textContent(),
      /source only/,
    );
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) => c.action === "preview_source").at(-1)
            .apply_saved_overrides,
      ),
      false,
    );
    await page.screenshot({
      path: out + "/" + name + "-yaml-live.png",
      fullPage: true,
    });
    if (nativeRoot)
      await page.getByLabel("YAML source", { exact: true }).press("Control+s");
    else
      await page
        .getByRole("button", { name: "Save YAML", exact: true })
        .click();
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
    await page
      .getByRole("button", { name: "Saved overrides", exact: true })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    assert.equal(await page.locator("#workspace").isVisible(), false);
    await page.locator("#override-groups summary").click();
    assert.match(
      await page.locator("#override-groups pre").textContent(),
      /left/,
    );
    await page.screenshot({
      path: out + "/" + name + "-overrides.png",
      fullPage: true,
    });
    await page
      .getByRole("button", {
        name: "Remove position override: room-icon",
        exact: true,
      })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        window.calls.some((c) => c.action === "remove_overrides"),
    );
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) => c.action === "remove_overrides").length,
      ),
      1,
    );
    await page
      .getByRole("button", { name: "Close overrides", exact: true })
      .click();
    await page.evaluate(() => window.panel.selectLayer("room-icon"));
    await page
      .getByRole("button", { name: "Find in YAML", exact: true })
      .click();
    await page.waitForFunction(() =>
      window.panel
        .el("source-status")
        .textContent.includes("Source line selected"),
    );
    assert.equal(
      await page.getByLabel("YAML file", { exact: true }).inputValue(),
      "fragment.yaml",
    );
    if (nativeRoot) {
      const line = await page.evaluate(() => {
        const view = window.panel.el("source-text").nativeEditor.codemirror;
        return view.state.doc.lineAt(view.state.selection.main.from).number;
      });
      assert.equal(line, 2);
    } else {
      const selection = await page.evaluate(
        () =>
          window.panel.el("source-text").shadowRoot.querySelector("textarea")
            .selectionStart,
      );
      assert.ok(selection > 0);
    }
    await page.screenshot({
      path: out + "/" + name + "-source-navigation.png",
      fullPage: true,
    });
    assert.equal(await page.evaluate(() => window.panel.sourceDirty), false);
    await page.getByRole("button", { name: "Close YAML", exact: true }).click();
    await page.evaluate(() => window.panel.selectLayer("room-icon.label"));
    assert.equal(
      await page
        .getByLabel("Left expression (pixels, % or Jinja)", { exact: true })
        .isEditable(),
      true,
    );
    assert.match(
      await page.locator("#property-context").textContent(),
      /local coordinates.*200 × 100/,
    );
    await page
      .locator("#full-properties")
      .getByText("Appearance", { exact: true })
      .click();
    if (nativeRoot)
      await page.waitForFunction(
        () => !!window.panel.el("property-opacity").nativeEditor,
      );
    await page
      .getByLabel("Opacity (0–1 or Jinja)", { exact: true })
      .fill("{{ 0.5 }}");
    await page
      .getByRole("button", {
        name: "Validate & preview properties",
        exact: true,
      })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    const nestedRequest = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "preview_properties").at(-1),
    );
    assert.equal(nestedRequest.layer_id, "room-icon.label");
    assert.equal(nestedRequest.properties.fields.opacity, "{{ 0.5 }}");
    await page.screenshot({
      path: out + "/" + name + "-nested-properties.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    assert.equal(
      await page.evaluate(() => window.panel.selected),
      "room-icon.label",
    );
    // Add measured child metadata only here, after earlier root/mobile checks.
    await page.evaluate(() => {
      const p = window.panel,
        n = p.model.object_tree[0].children[0];
      n.geometry = {
        left: 160,
        top: 135,
        width: 80,
        height: 30,
        rotation: 0,
        native: true,
        parent_left: 100,
        parent_top: 100,
        scale_x: 1,
        scale_y: 1,
        anchor_left: 100,
        anchor_top: 50,
      };
      n.transform_editable = false;
      n.snapshot_transform_editable = true;
      p.model.geometry_revision = "d".repeat(64);
      n.canvas_revision = "b".repeat(64);
      p.form();
    });
    const nestedSavesBefore = await page.evaluate(
      () => window.calls.filter((c) => c.action === "save_properties").length,
    );
    const mover = page.getByRole("button", {
      name: "Move room-icon.label",
      exact: true,
    });
    await mover.scrollIntoViewIfNeeded();
    const moveBox = await mover.boundingBox(),
      mx = moveBox.x + moveBox.width / 2,
      my = moveBox.y + moveBox.height / 2;
    const childGrips = [
      moveBox,
      await page
        .getByRole("button", { name: "Resize room-icon.label", exact: true })
        .boundingBox(),
      await page
        .getByRole("button", { name: "Rotate room-icon.label", exact: true })
        .boundingBox(),
    ];
    for (let i = 0; i < childGrips.length; i++)
      for (let j = i + 1; j < childGrips.length; j++) {
        const a = childGrips[i],
          b = childGrips[j];
        assert.ok(
          a.x + a.width <= b.x ||
            b.x + b.width <= a.x ||
            a.y + a.height <= b.y ||
            b.y + b.height <= a.y,
          "Child grip touch targets overlap",
        );
      }
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: mx, y: my, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: mx + 8, y: my + 3, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      await client.detach();
    } else {
      await page.mouse.move(mx, my);
      await page.mouse.down();
      await page.mouse.move(mx + 8, my + 3, { steps: 3 });
      await page.mouse.up();
    }
    assert.equal(await page.evaluate(() => window.panel.propertyDirty), true);
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save_properties").length,
      ),
      nestedSavesBefore,
    );
    const movedPatch = await page.evaluate(() =>
      JSON.parse(window.panel.el("property-patch").value),
    );
    assert.ok(Number(movedPatch.left.slice(0, -1)) > 50);
    assert.ok(Number(movedPatch.top.slice(0, -1)) > 50);
    await page.screenshot({
      path: out + "/" + name + "-nested-transform.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    const savedChildMove = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save_properties").at(-1),
    );
    assert.equal(savedChildMove.canvas_edit, true);
    assert.equal(savedChildMove.expected_geometry_revision, "d".repeat(64));
    assert.equal(savedChildMove.expected_object_revision, "b".repeat(64));
    assert.equal(savedChildMove.expected_state_revision, 1);
    assert.equal(savedChildMove.layer_id, "room-icon.label");
    assert.equal(savedChildMove.properties.left, movedPatch.left);
    // Exercise a real CSS affine handle with mouse and mobile touch.
    await page.evaluate(() => {
      const p = window.panel;
      p.selectLayer("room-icon.label");
      const find = (nodes) => {
        for (const n of nodes) {
          if (n.id === "room-icon.label") return n;
          const found = find(n.children || []);
          if (found) return found;
        }
        return null;
      };
      const n = find(p.treeRoots());
      window.affineNode = n;
      window.affineOld = structuredClone(n.geometry);
      n.geometry = {
        ...n.geometry,
        left: 250,
        top: 150,
        width: 180,
        height: 80,
        scale_x: 2,
        scale_y: 2,
        anchor_left: 20,
        anchor_top: 10,
        parent_basis: [1, 0, 0.6, 0.8],
        rotation: 0,
        native: true,
      };
      n.coordinate_space = { width: 40, height: 20 };
      n.transform_editable = true;
      p.form();
    });
    const affineMove = page.getByRole("button", {
      name: "Move room-icon.label",
      exact: true,
    });
    await affineMove.scrollIntoViewIfNeeded();
    const affineBox = await affineMove.boundingBox();
    const ax = affineBox.x + affineBox.width / 2,
      ay = affineBox.y + affineBox.height / 2;
    assert.match(
      await page.locator(".selection-box").getAttribute("style"),
      /matrix\(/,
    );
    const affineStep = await page.evaluate(() => {
      const p = window.panel,
        r = p.el("stage").getBoundingClientRect();
      return {
        x: (24 * r.width) / p.model.canvas.width,
        y: (32 * r.height) / p.model.canvas.height,
      };
    });
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: ax, y: ay, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: ax + affineStep.x, y: ay + affineStep.y, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      await client.detach();
    } else {
      await page.mouse.move(ax, ay);
      await page.mouse.down();
      await page.mouse.move(ax + affineStep.x, ay + affineStep.y, { steps: 3 });
      await page.mouse.up();
    }
    const affinePatch = await page.evaluate(() =>
      window.panel.readPropertyPatch(),
    );
    assert.equal(affinePatch.left, undefined);
    assert.ok(parseFloat(affinePatch.top) > 50);
    // Clipped controls remain reachable as an unskewed toolbar.
    await page.evaluate(() => {
      const p = window.panel,
        n = window.affineNode;
      p.canvasDraftGeometry = null;
      p.propertyDirty = false;
      p.el("property-patch").value = "{}";
      n.geometry.clipped = true;
      n.geometry.visible_polygon = [
        [340, 150],
        [430, 150],
        [478, 214],
        [388, 214],
      ];
      p.form();
    });
    assert.equal(
      await page
        .getByRole("button", { name: "Resize room-icon.label", exact: true })
        .count(),
      1,
    );
    assert.equal(
      await page
        .getByRole("button", { name: "Rotate room-icon.label", exact: true })
        .count(),
      1,
    );
    const toolbarBoxes = await Promise.all(
      ["Move", "Resize", "Rotate"].map((kind) =>
        page
          .getByRole("button", { name: `${kind} room-icon.label`, exact: true })
          .boundingBox(),
      ),
    );
    for (let i = 0; i < toolbarBoxes.length; i++) {
      assert.ok(toolbarBoxes[i].width >= 25 && toolbarBoxes[i].height >= 25);
      if (i)
        assert.ok(
          toolbarBoxes[i].x >=
            toolbarBoxes[i - 1].x + toolbarBoxes[i - 1].width,
        );
    }
    const recovery = page.getByRole("button", {
      name: "Move room-icon.label",
      exact: true,
    });
    await recovery.scrollIntoViewIfNeeded();
    const recoveryBox = await recovery.boundingBox();
    const rx = recoveryBox.x + recoveryBox.width / 2,
      ry = recoveryBox.y + recoveryBox.height / 2;
    await page.mouse.move(rx, ry);
    await page.mouse.down();
    await page.mouse.move(rx + 6, ry, { steps: 3 });
    await page.mouse.up();
    assert.equal(await page.evaluate(() => window.panel.propertyDirty), true);
    const clippedResize = await page
      .getByRole("button", { name: "Resize room-icon.label", exact: true })
      .boundingBox();
    await page.mouse.move(clippedResize.x + 13, clippedResize.y + 13);
    await page.mouse.down();
    await page.mouse.move(clippedResize.x + 21, clippedResize.y + 15, {
      steps: 3,
    });
    await page.mouse.up();
    assert.ok(
      await page.evaluate(
        () => window.panel.readPropertyPatch().fields.layout.width > 90,
      ),
    );
    const clippedRotate = await page
      .getByRole("button", { name: "Rotate room-icon.label", exact: true })
      .boundingBox();
    await page.mouse.move(clippedRotate.x + 13, clippedRotate.y + 13);
    await page.mouse.down();
    await page.mouse.move(clippedRotate.x + 26, clippedRotate.y + 4, {
      steps: 3,
    });
    await page.mouse.up();
    assert.ok(
      await page.evaluate(() =>
        Number.isFinite(window.panel.readPropertyPatch().fields.rotation),
      ),
    );
    await page.evaluate(() => {
      const p = window.panel;
      window.affineNode.geometry = window.affineOld;
      p.canvasDraftGeometry = null;
      p.propertyDirty = false;
      p.el("property-patch").value = "{}";
      p.form();
    });
    await page.evaluate(() => window.panel.selectLayer("room-icon"));
    const resize = page.getByRole("button", {
      name: "Resize room-icon",
      exact: true,
    });
    await resize.scrollIntoViewIfNeeded();
    const graphicalPreviewsBefore = await page.evaluate(
      () =>
        window.calls.filter((c) => c.action === "preview_properties").length,
    );
    const handle = await resize.boundingBox();
    await page.mouse.move(
      handle.x + handle.width / 2,
      handle.y + handle.height / 2,
    );
    await page.mouse.down();
    await page.mouse.move(
      handle.x + handle.width / 2 + 25,
      handle.y + handle.height / 2 + 10,
      { steps: 3 },
    );
    await page.mouse.up();
    assert.equal(await page.evaluate(() => window.panel.propertyDirty), true);
    assert.ok(
      await page.evaluate(
        () =>
          JSON.parse(window.panel.el("property-patch").value).fields.layout
            .width > 200,
      ),
    );
    await page.waitForFunction(
      (before) =>
        !window.panel.pending &&
        window.calls.filter((c) => c.action === "preview_properties").length >
          before &&
        window.panel.draftImage &&
        window.panel.el("preview").src === window.panel.draftImage,
      graphicalPreviewsBefore,
    );
    assert.match(
      await page.locator("#preview-status").textContent(),
      /Unsaved property preview/,
    );
    await page.screenshot({
      path: out + "/" + name + "-canvas-transform.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    // Freeze a nonzero frame, then edit an untracked templated label locally.
    await page.evaluate(() => {
      window.panel.model.timeline = {
        count: 4,
        duration: 1,
        fps: 4,
        loop: false,
      };
      window.panel.form();
    });
    const poseCallsBefore = await page.evaluate(
      () => window.calls.filter((c) => c.action === "preview_pose").length,
    );
    await page.getByLabel("Animation frame", { exact: true }).fill("3");
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "preview_pose").length,
      ),
      poseCallsBefore,
    );
    await page
      .getByRole("button", { name: "Freeze frame", exact: true })
      .click();
    await page.waitForFunction(
      () => window.panel.poseMode && !window.panel.pending,
    );
    assert.equal(await page.evaluate(() => window.panel.model.pose_frame), 3);
    await page.evaluate(() => window.panel.selectLayer("room-icon.label"));
    const frozenMove = page.getByRole("button", {
      name: "Move room-icon.label",
      exact: true,
    });
    await frozenMove.scrollIntoViewIfNeeded();
    const fm = await frozenMove.boundingBox();
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: fm.x + 13, y: fm.y + 13, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: fm.x + 21, y: fm.y + 17, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      await client.detach();
    } else {
      await page.mouse.move(fm.x + 13, fm.y + 13);
      await page.mouse.down();
      await page.mouse.move(fm.x + 21, fm.y + 17, { steps: 3 });
      await page.mouse.up();
    }
    assert.equal(await page.evaluate(() => window.panel.propertyDirty), true);
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        !window.panel.propertyDirty &&
        !window.panel.poseMode,
    );
    const frozenSave = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save_properties").at(-1),
    );
    assert.equal(frozenSave.pose_frame, 3);
    assert.equal(frozenSave.canvas_edit, true);
    assert.equal(frozenSave.expected_object_revision, undefined);
    assert.equal(frozenSave.expected_geometry_revision, "e".repeat(63) + "3");
    assert.equal(frozenSave.properties.fields?.text, undefined);
    assert.ok(
      dialogMessages.some((m) => m.startsWith("Adjust templated left")),
    );
    assert.ok(frozenSave.properties.left.startsWith("{# ic-adjust:"));
    const frozenHeader = JSON.parse(
      Buffer.from(
        frozenSave.properties.left
          .slice("{# ic-adjust:".length)
          .split(" #}")[0],
        "base64",
      ).toString("utf8"),
    );
    assert.equal(frozenHeader.source, "{{ 50 }}%");
    assert.ok(Number(frozenHeader.pixels) > 0);
    // Explicit track editing updates only the chosen endpoint, including on touch.
    await page.evaluate(() => {
      window.panel.model.timeline = {
        count: 4,
        duration: 1,
        fps: 4,
        loop: false,
      };
      window.panel.form();
    });
    await page.getByLabel("Animation frame", { exact: true }).fill("3");
    await page
      .getByRole("button", { name: "Freeze frame", exact: true })
      .click();
    await page.waitForFunction(
      () => window.panel.poseMode && !window.panel.pending,
    );
    await page.evaluate(() => window.panel.selectLayer("room-icon.label"));
    await page
      .getByLabel("Graphical target", { exact: true })
      .selectOption("left");
    await page.getByLabel("Endpoint", { exact: true }).selectOption("to");
    await frozenMove.scrollIntoViewIfNeeded();
    const tm = await frozenMove.boundingBox();
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: tm.x + 13, y: tm.y + 13, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: tm.x + 23, y: tm.y + 15, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
      await client.detach();
    } else {
      await page.mouse.move(tm.x + 13, tm.y + 13);
      await page.mouse.down();
      await page.mouse.move(tm.x + 23, tm.y + 15, { steps: 3 });
      await page.mouse.up();
    }
    assert.equal(await page.evaluate(() => window.panel.propertyDirty), true);
    await page.screenshot({
      path: out + "/" + name + "-track.png",
      fullPage: true,
    });
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        !window.panel.propertyDirty &&
        !window.panel.poseMode,
    );
    const trackSave = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save_properties").at(-1),
    );
    const endpointWrapper = trackSave.properties.fields.animate.left.to;
    assert.ok(endpointWrapper.startsWith("{# ic-adjust:"));
    const endpointHeader = JSON.parse(
      Buffer.from(
        endpointWrapper.slice(13).split(" #}")[0],
        "base64",
      ).toString(),
    );
    assert.equal(endpointHeader.source, "{{ 100 }}");
    assert.ok(Number(endpointHeader.pixels) > 0);
    assert.equal(trackSave.properties.fields.animate.left.from, undefined);
    assert.equal(trackSave.properties.left, undefined);
    assert.equal(trackSave.properties.fields.layout, undefined);
    assert.equal(trackSave.pose_frame, 3);
    assert.equal(trackSave.canvas_edit, true);
    assert.ok(dialogMessages.some((m) => m.startsWith("Adjust left.to")));

    await page
      .getByRole("button", { name: "Edit objects", exact: true })
      .click();
    await page.waitForFunction(
      () => window.panel.structureMode && !window.panel.pending,
    );
    if (name === "desktop") {
      await page
        .getByRole("treeitem", { name: "phone-position", exact: true })
        .dragTo(page.getByRole("treeitem", { name: "room-icon", exact: true }));
      await page.waitForFunction(
        () =>
          !window.panel.pending &&
          window.calls.some(
            (c) =>
              c.action === "preview_structure" &&
              c.structure_edit?.action === "reparent",
          ),
      );
      const drop = await page.evaluate(
        () =>
          window.calls.find(
            (c) =>
              c.action === "preview_structure" &&
              c.structure_edit?.action === "reparent",
          ).structure_edit,
      );
      assert.equal(drop.parent, "room-icon");
      assert.equal(drop.coordinates, "local");
    } else {
      await page
        .getByRole("treeitem", { name: "phone-position", exact: true })
        .click();
      await page
        .locator("#structure-panel")
        .getByText("Move to another group / root", { exact: true })
        .click();
      await page
        .getByLabel("Destination group ID (blank = root)", { exact: true })
        .fill("room-icon");
      await page
        .getByRole("button", {
          name: "Preview move to destination",
          exact: true,
        })
        .click();
      await page.waitForFunction(
        () =>
          !window.panel.pending &&
          window.calls.some(
            (c) =>
              c.action === "preview_structure" &&
              c.structure_edit?.action === "reparent",
          ),
      );
      assert.equal(
        await page.evaluate(
          () =>
            window.calls.find(
              (c) =>
                c.action === "preview_structure" &&
                c.structure_edit?.action === "reparent",
            ).structure_edit.parent,
        ),
        "room-icon",
      );
    }
    await page
      .locator("#structure-panel")
      .getByText("Add object", { exact: true })
      .click();
    if (nativeRoot)
      await page.waitForFunction(
        () => !!window.panel.el("structure-layer").nativeEditor,
      );
    if (nativeRoot)
      await page.waitForFunction(
        () =>
          !!window.panel.el("preset-value").nativeEditor &&
          !!window.panel.el("preset-color").nativeEditor,
      );
    await page
      .getByRole("button", { name: "Browse local assets", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Open asset folder holidays", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Use asset art.svg", exact: true })
      .click();
    assert.equal(
      await page.evaluate(() => window.panel.el("preset-value").value),
      "/local/holidays/art.svg",
    );
    assert.equal(
      await page.evaluate(() => window.panel.el("preset-kind").value),
      "source",
    );
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) => c.structure_edit?.action === "add").length,
      ),
      0,
    );
    await page
      .getByLabel("Asset root", { exact: true })
      .selectOption("scene_assets");
    await page
      .getByText("Upload new image (scene assets only)", { exact: true })
      .click();
    await page.getByLabel("File to upload", { exact: true }).setInputFiles({
      name: "uploaded.png",
      mimeType: "image/png",
      buffer: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jFZkAAAAASUVORK5CYII=",
        "base64",
      ),
    });
    await page
      .getByRole("button", { name: "Upload new asset", exact: true })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        window.calls.some((c) => c.action === "upload_asset"),
    );
    assert.ok(
      (await page.locator("#asset-upload-status").textContent()).includes(
        "Uploaded assets/uploaded.png",
      ),
    );
    const upload = await page.evaluate(() =>
      window.calls.find((c) => c.action === "upload_asset"),
    );
    assert.equal(upload.asset_name, "uploaded.png");
    assert.ok(upload.asset_data.length > 0);
    await page.getByText("Manage scene-local assets", { exact: true }).click();
    await page
      .getByLabel("Asset filename (current folder)", { exact: true })
      .fill("uploaded.png");
    await page
      .getByRole("button", { name: "Inspect asset", exact: true })
      .click();
    await page.waitForFunction(
      () => !!window.panel.assetInspection && !window.panel.pending,
    );
    await page
      .getByText("Reference details (read-only)", { exact: true })
      .click();
    assert.ok(
      (await page.locator("#asset-usage-layers").textContent()).includes(
        "room-icon",
      ),
    );
    assert.ok(
      (await page.locator("#asset-usage-locations").textContent()).includes(
        "fragment.yaml:2:3",
      ),
    );
    await page
      .getByLabel("New filename (same extension)", { exact: true })
      .fill("renamed.png");
    await page
      .getByRole("button", { name: "Rename asset", exact: true })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        window.calls.some((c) => c.action === "rename_asset"),
    );
    const moved = await page.evaluate(() =>
      window.calls.find((c) => c.action === "rename_asset"),
    );
    assert.equal(moved.confirm_asset, true);
    assert.equal(moved.asset_revision, "f".repeat(64));
    assert.equal(moved.asset_name, "uploaded.png");
    assert.equal(moved.asset_target, "renamed.png");
    await page.getByRole("button", { name: "List trash", exact: true }).click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        window.panel.el("asset-archive").options.length === 1,
    );
    await page
      .getByRole("button", { name: "Inspect archived asset", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !!window.panel.assetInspection,
    );
    assert.equal(
      await page
        .getByLabel("New filename (same extension)", { exact: true })
        .inputValue(),
      "uploaded.png",
    );
    await page
      .getByRole("button", { name: "Restore archived asset", exact: true })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending &&
        window.calls.some((c) => c.action === "restore_asset"),
    );
    const restore = await page.evaluate(() =>
      window.calls.find((c) => c.action === "restore_asset"),
    );
    assert.equal(restore.asset_archive, "a".repeat(32) + "-uploaded.png");
    assert.equal(restore.asset_revision, "e".repeat(64));
    assert.equal(restore.confirm_asset, true);
    await page.screenshot({
      path: out + "/" + name + "-trash-restore.png",
      fullPage: true,
    });

    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) => c.structure_edit?.action === "add").length,
      ),
      0,
    );
    await page
      .getByRole("button", { name: "Close picker", exact: true })
      .click();
    await page.getByLabel("Object type", { exact: true }).selectOption("text");
    await page.getByLabel("New object ID", { exact: true }).fill("created");
    await page
      .getByLabel("Text, MDI name or image path (Jinja allowed)", {
        exact: true,
      })
      .fill("Created in editor");
    await page
      .getByRole("button", { name: "Build object draft", exact: true })
      .click();
    const built = await page.evaluate(() =>
      JSON.parse(window.panel.el("structure-layer").value),
    );
    assert.equal(built.id, "created");
    assert.equal(built.text, "Created in editor");
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) => c.structure_edit?.action === "add").length,
      ),
      0,
    );
    await page
      .getByRole("button", { name: "Preview add", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && window.panel.structureDirty,
    );
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save_structure").length,
      ),
      0,
    );
    await page.screenshot({
      path: out + "/" + name + "-structure.png",
      fullPage: true,
    });
    // Compaction is a separate preview action; undo restores its input journal.
    const journalBeforeCompact = await page.evaluate(() =>
      JSON.stringify(window.panel.structureJournal),
    );
    await page
      .getByRole("button", { name: "Compact journal", exact: true })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.pending && window.calls.some((c) => c.compact_structure),
    );
    assert.match(
      await page.locator("#structure-status").textContent(),
      /Compacted/,
    );
    await page
      .getByRole("button", { name: "Undo draft action", exact: true })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    assert.equal(
      await page.evaluate(() => JSON.stringify(window.panel.structureJournal)),
      journalBeforeCompact,
    );
    await page
      .getByRole("button", { name: "Save objects", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.structureMode,
    );
    assert.equal(
      await page.evaluate(
        () => window.calls.filter((c) => c.action === "save_structure").length,
      ),
      1,
    );
    // Re-enter with no drafts: navigate from inspected references without writes.
    const writesBeforeNav = await page.evaluate(
      () =>
        window.calls.filter((c) =>
          ["save_source", "save_properties", "save_structure"].includes(
            c.action,
          ),
        ).length,
    );
    async function inspectReference() {
      await page
        .getByRole("button", { name: "Edit objects", exact: true })
        .click();
      await page.waitForFunction(
        () => window.panel.structureMode && !window.panel.pending,
      );
      await page.evaluate(
        () => (window.panel.el("preset-kind").closest("details").open = true),
      );
      await page
        .getByRole("button", { name: "Browse local assets", exact: true })
        .click();
      await page.waitForFunction(
        () =>
          window.panel.assetOpen &&
          !window.panel.assetBusy &&
          !window.panel.pending,
      );
      await page
        .getByLabel("Asset root", { exact: true })
        .selectOption("scene_assets");
      await page.evaluate(
        () =>
          (window.panel.el("asset-manage-name").closest("details").open = true),
      );
      await page
        .getByLabel("Asset filename (current folder)", { exact: true })
        .fill("uploaded.png");
      await page
        .getByRole("button", { name: "Inspect asset", exact: true })
        .click();
      await page.waitForFunction(
        () => !!window.panel.assetInspection && !window.panel.pending,
      );
      await page.evaluate(
        () => (window.panel.el("asset-usage-report").open = true),
      );
    }
    await inspectReference();
    await page
      .getByRole("button", {
        name: "Open asset reference fragment.yaml:2",
        exact: true,
      })
      .click();
    await page.waitForFunction(
      () =>
        window.panel.yamlMode &&
        !window.panel.pending &&
        window.panel
          .el("source-status")
          .textContent.includes("fragment.yaml:2"),
    );
    assert.equal(
      await page.evaluate(() => window.panel.sourceFile),
      "fragment.yaml",
    );
    assert.equal(await page.evaluate(() => window.panel.sourceDirty), false);
    await page.screenshot({
      path: out + "/" + name + "-reference-yaml.png",
      fullPage: true,
    });
    await page.getByRole("button", { name: "Close YAML", exact: true }).click();
    await inspectReference();
    await page
      .getByRole("button", {
        name: "Select asset reference room-icon",
        exact: true,
      })
      .click();
    await page.waitForFunction(
      () =>
        !window.panel.structureMode &&
        !window.panel.pending &&
        window.panel.selected === "room-icon",
    );
    assert.equal(
      await page.evaluate(() => window.panel.el("search").value),
      "",
    );
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) =>
            ["save_source", "save_properties", "save_structure"].includes(
              c.action,
            ),
          ).length,
      ),
      writesBeforeNav,
    );
    // Keyframe JSON uses the same native/fallback inspector and explicit Save path.
    await page.evaluate(() => {
      window.panel.el("property-inspector").open = true;
      window.panel.el("property-animation").closest("details").open = true;
    });
    const keyframes = [
      { at: 0, value: 0 },
      { at: 0.4, value: 90, easing: "step" },
      { at: 1, value: 360 },
    ];
    await page
      .getByLabel("Animation tracks (JSON object)", { exact: true })
      .fill(JSON.stringify({ rotation: { keyframes } }));
    await page
      .getByRole("button", {
        name: "Validate & preview properties",
        exact: true,
      })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && window.panel.propertyDirty,
    );
    const keyPreview = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "preview_properties").at(-1),
    );
    assert.deepEqual(
      keyPreview.properties.fields.animate.rotation.keyframes,
      keyframes,
    );
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    const keySave = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save_properties").at(-1),
    );
    assert.deepEqual(
      keySave.properties.fields.animate.rotation.keyframes,
      keyframes,
    );
    // Visual timeline: native highlighted values, real mouse/touch time dragging,
    // one-step undo, invalid-input guards and explicit preview/save.
    await page.evaluate(() => {
      window.panel.el("property-inspector").open = true;
      window.panel.el("property-animation").closest("details").open = true;
      window.panel.el("keyframe-panel").open = true;
    });
    await page
      .getByRole("button", { name: "Create keyframe track", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Add keyframe after 1", exact: true })
      .click();
    await page
      .getByLabel("Keyframe 2 value", { exact: true })
      .fill("{{ 45 + 45 }}");
    await page
      .getByLabel("Keyframe 2 outgoing easing", { exact: true })
      .selectOption("step");
    const timelineMarker = page.getByRole("slider", {
      name: "Keyframe 2 time marker",
      exact: true,
    });
    await timelineMarker.scrollIntoViewIfNeeded();
    const markerBox = await timelineMarker.boundingBox(),
      tx = markerBox.x + markerBox.width / 2,
      ty = markerBox.y + markerBox.height / 2;
    const oldTime = Number(await timelineMarker.getAttribute("aria-valuenow"));
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: tx, y: ty, id: 1 }],
      });
      assert.equal(
        await page
          .getByRole("button", { name: "Save properties", exact: true })
          .isEnabled(),
        false,
      );
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: tx + 30, y: ty, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
    } else {
      await page.mouse.move(tx, ty);
      await page.mouse.down();
      assert.equal(
        await page
          .getByRole("button", { name: "Save properties", exact: true })
          .isEnabled(),
        false,
      );
      await page.mouse.move(tx + 30, ty, { steps: 3 });
      await page.mouse.up();
    }
    const movedTime = Number(
      await timelineMarker.getAttribute("aria-valuenow"),
    );
    assert.ok(movedTime > oldTime);
    await page
      .getByRole("button", { name: "Undo timeline", exact: true })
      .click();
    assert.equal(
      Number(await timelineMarker.getAttribute("aria-valuenow")),
      oldTime,
    );
    await page
      .getByRole("button", { name: "Redo timeline", exact: true })
      .click();
    const timeInput = page.getByLabel("Keyframe 2 time", { exact: true });
    await timeInput.fill("0");
    assert.equal(
      await page
        .getByRole("button", {
          name: "Validate & preview properties",
          exact: true,
        })
        .isEnabled(),
      false,
    );
    await timeInput.fill("0.65");
    await page
      .getByRole("button", {
        name: "Validate & preview properties",
        exact: true,
      })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    const visualPreview = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "preview_properties").at(-1),
    );
    assert.deepEqual(
      visualPreview.properties.fields.animate.rotation.keyframes,
      [
        { at: 0, value: 0 },
        { at: 0.65, value: "{{ 45 + 45 }}", easing: "step" },
        { at: 1, value: 360 },
      ],
    );
    await timelineMarker.scrollIntoViewIfNeeded();
    await page.screenshot({
      path: out + "/" + name + "-keyframes.png",
      fullPage: false,
    });
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    const visualSave = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "save_properties").at(-1),
    );
    assert.deepEqual(
      visualSave.properties.fields.animate.rotation.keyframes,
      visualPreview.properties.fields.animate.rotation.keyframes,
    );
    await page.evaluate(() => {
      const p = window.panel;
      for (const n of [p.model.layers[0], p.model.object_tree[0]]) {
        n.source_fields ||= structuredClone(p.model.layers[0].source_fields);
        n.source_fields.source = "fan.svg";
        n.source_fields.svg_elements = {
          blades: {
            origin: [12, 12],
            animate: { fill: { from: "{{ 'red' }}", to: "blue" } },
          },
          hub: { fill: "white" },
        };
        n.fields = structuredClone(n.source_fields);
      }
      p.propertyLayer = null;
      p.form();
      p.el("property-inspector").open = true;
      p.el("property-animation").closest("details").open = true;
      p.el("keyframe-panel").open = true;
    });
    await page
      .getByText("Manage SVG target definitions", { exact: true })
      .click();
    await page
      .getByRole("button", { name: "Discover SVG IDs", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && window.panel.svgInspection?.pixels,
    );
    // Pick a rendered part directly on the floorplan, mouse or touch.
    await page
      .getByRole("button", { name: "Pick SVG parts on floorplan", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !!window.panel.svgFloorplan?.pixels,
    );
    assert.equal(
      await page.evaluate(
        () =>
          window.calls.filter((c) => c.action === "inspect_svg").at(-1)
            .floorplan,
      ),
      true,
    );
    const pickStage = page.locator("#stage");
    await pickStage.scrollIntoViewIfNeeded();
    const pickBox = await pickStage.boundingBox();
    const pickPosition = { x: pickBox.width / 4, y: pickBox.height / 2 };
    if (name === "mobile") await pickStage.tap({ position: pickPosition });
    else await pickStage.click({ position: pickPosition });
    await page.waitForFunction(
      () => window.panel.el("keyframe-target").value === "blades",
    );
    assert.equal(
      await page.evaluate(() => window.panel.el("keyframe-target").value),
      "blades",
    );
    await page
      .getByRole("button", { name: "Exit SVG floorplan picking", exact: true })
      .click();
    assert.equal(await page.evaluate(() => !!window.panel.svgFloorplan), false);
    await page
      .getByLabel("Discovered SVG IDs", { exact: true })
      .selectOption("shape");
    await page
      .getByRole("button", { name: "Use selected SVG ID", exact: true })
      .click();
    await page
      .getByText("SVG origin & static styling", { exact: true })
      .click();
    await page
      .getByRole("button", {
        name: "Copy discovered source path to draft",
        exact: true,
      })
      .click();
    assert.equal(
      await page.evaluate(() => window.panel.el("svg-style-path_data").value),
      "M0 0 L20 0 L20 20 Z",
    );
    await page
      .getByText("Graphical path points (local coordinates)", { exact: true })
      .click();
    const localPath = page.getByLabel("Local SVG path point canvas", {
      exact: true,
    });
    await localPath.scrollIntoViewIfNeeded();
    const coords = await page.evaluate(() => {
      const e = window.panel.el("path-canvas"),
        b = e.canvas.getBoundingClientRect(),
        p = e.point(),
        v = e.view();
      return {
        x: b.x + ((p.x * v.scale + v.x) * b.width) / 640,
        y: b.y + ((p.y * v.scale + v.y) * b.height) / 360,
      };
    });
    if (name === "mobile") {
      const client = await context.newCDPSession(page);
      await client.send("Input.dispatchTouchEvent", {
        type: "touchStart",
        touchPoints: [{ x: coords.x, y: coords.y, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchMove",
        touchPoints: [{ x: coords.x + 24, y: coords.y + 12, id: 1 }],
      });
      await client.send("Input.dispatchTouchEvent", {
        type: "touchEnd",
        touchPoints: [],
      });
    } else {
      await page.mouse.move(coords.x, coords.y);
      await page.mouse.down();
      await page.mouse.move(coords.x + 24, coords.y + 12, { steps: 3 });
      await page.mouse.up();
    }
    assert.equal(await page.evaluate(() => window.panel.pathCanvasDirty), true);
    assert.equal(
      await page
        .getByRole("button", { name: "Save properties", exact: true })
        .isEnabled(),
      false,
    );
    await page
      .getByRole("button", { name: "Undo point edit", exact: true })
      .click();
    await page
      .getByRole("button", { name: "Redo point edit", exact: true })
      .click();
    await page.getByLabel("Path point X", { exact: true }).fill("2.5");
    await page
      .getByRole("button", {
        name: "Apply path to property draft",
        exact: true,
      })
      .click();
    assert.equal(
      await page.evaluate(() => window.panel.pathCanvasDirty),
      false,
    );
    assert.match(
      await page.evaluate(() => window.panel.el("svg-style-path_data").value),
      /^M 2.5 /,
    );
    // Exercise relative/arc parameters and confirmed private topology controls.
    await page.evaluate(() => {
      const p = window.panel,
        field = p.el("svg-style-path_data");
      field.value = "m0 0 a20 10 30 0 1 30 5";
      field.dispatchEvent(new Event("input"));
    });
    await page
      .getByLabel("Selected path point", { exact: true })
      .selectOption("1");
    await page.getByLabel("Arc radius X", { exact: true }).fill("25");
    await page.getByLabel("Arc radius Y", { exact: true }).click();
    assert.match(
      await page.evaluate(() => window.panel.el("path-canvas").value),
      /a 25 10/,
    );
    await page.getByText("Path topology tools", { exact: true }).click();
    await page
      .getByRole("button", { name: "Insert line after segment", exact: true })
      .click();
    assert.match(
      await page.evaluate(() => window.panel.el("path-canvas").value),
      / L /,
    );
    await page
      .getByRole("button", { name: "Undo point edit", exact: true })
      .click();
    assert.match(
      await page.evaluate(() => window.panel.el("path-canvas").value),
      /a 25 10/,
    );
    await page
      .getByRole("button", {
        name: "Apply path to property draft",
        exact: true,
      })
      .click();
    await page
      .getByLabel("Track property", { exact: true })
      .selectOption("path_data");
    await page
      .getByRole("button", { name: "Create keyframe track", exact: true })
      .click();
    await page
      .getByLabel("Keyframe 1 value", { exact: true })
      .fill("M0 0 L20 0 L20 20 Z");
    await page
      .getByLabel("Keyframe 2 value", { exact: true })
      .fill("M0 0 L10 0 L10 20 Z");
    await page
      .getByLabel("SVG source part selection", { exact: true })
      .click({ position: { x: 10, y: 10 } });
    assert.equal(
      await page.getByLabel("Timeline target", { exact: true }).inputValue(),
      "blades",
    );

    await page.evaluate(
      () => (window.panel.el("svg-style-panel").open = false),
    );
    await page.getByLabel("New SVG target ID", { exact: true }).fill("spare");
    await page
      .getByRole("button", { name: "Add SVG target to draft", exact: true })
      .click();
    assert.equal(
      await page.getByLabel("Timeline target", { exact: true }).inputValue(),
      "spare",
    );
    await page
      .getByRole("button", { name: "Remove selected SVG target", exact: true })
      .click();
    assert.equal(
      await page.getByLabel("Timeline target", { exact: true }).inputValue(),
      "",
    );
    await page
      .getByLabel("Timeline target", { exact: true })
      .selectOption("blades");
    await page
      .getByText("SVG origin & static styling", { exact: true })
      .click();
    await page
      .getByLabel("SVG origin X (parent units or Jinja)", { exact: true })
      .fill("{{ 6 + 6 }}");
    await page
      .getByLabel("SVG fill (color, none or Jinja)", { exact: true })
      .fill("#12345678");
    await page
      .getByLabel("SVG opacity (0–1 or Jinja)", { exact: true })
      .fill("0.5");
    await page
      .getByRole("button", { name: "Remove SVG opacity override", exact: true })
      .click();
    assert.equal(
      await page.evaluate(() => window.panel.el("svg-style-opacity").value),
      "",
    );
    await page
      .getByLabel("SVG opacity (0–1 or Jinja)", { exact: true })
      .fill("0.65");
    await page
      .getByLabel("Track property", { exact: true })
      .selectOption("fill");
    await page
      .getByRole("button", {
        name: "Convert Start/End to keyframes",
        exact: true,
      })
      .click();
    await page
      .getByRole("button", { name: "Add keyframe after 1", exact: true })
      .click();
    await page
      .getByLabel("Keyframe 2 value", { exact: true })
      .fill("#00ff0080");
    await page
      .getByRole("button", {
        name: "Validate & preview properties",
        exact: true,
      })
      .click();
    await page.waitForFunction(() => !window.panel.pending);
    const svgRequest = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "preview_properties").at(-1),
    );
    assert.equal(
      svgRequest.properties.fields.svg_elements.shape.animate.path_data
        .keyframes[1].value,
      "M0 0 L10 0 L10 20 Z",
    );
    assert.deepEqual(svgRequest.properties.fields.svg_elements.blades.origin, [
      "{{ 6 + 6 }}",
      12,
    ]);
    assert.equal(
      svgRequest.properties.fields.svg_elements.blades.fill,
      "#12345678",
    );
    assert.equal(
      svgRequest.properties.fields.svg_elements.blades.opacity,
      0.65,
    );
    assert.deepEqual(
      svgRequest.properties.fields.svg_elements.blades.animate.fill.keyframes,
      [
        { at: 0, value: "{{ 'red' }}" },
        { at: 0.5, value: "#00ff0080" },
        { at: 1, value: "blue" },
      ],
    );
    await page
      .getByRole("button", { name: "Save properties", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.propertyDirty,
    );
    await page.evaluate(async () => {
      const p = window.panel;
      await p.openStructure();
      p.assetOpen = true;
      p.el("asset-picker").hidden = false;
      p.el("asset-root").value = "scene_assets";
      p.el("asset-folder").value = "";
      p.el("asset-manage-name").value = "uploaded.png";
      p.el("asset-target").value = "renamed.png";
      for (
        let node = p.el("asset-manage-name").parentElement;
        node && node !== p.shadowRoot;
        node = node.parentElement
      )
        if (node.tagName === "DETAILS") node.open = true;
      p.form();
      await p.manageAsset("inspect_asset");
    });
    await page.locator("#refactor-global").check();
    await page.locator("#refactor-extended").check();
    await page
      .getByRole("button", {
        name: "Preview static reference refactor",
        exact: true,
      })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !!window.panel.assetRefactorPlan,
    );
    assert.ok(await page.locator("#asset-refactor-preview").textContent());
    await page
      .getByRole("button", { name: "Apply reference refactor", exact: true })
      .click();
    await page.waitForFunction(
      () => !window.panel.pending && !window.panel.structureMode,
    );
    const refactored = await page.evaluate(() =>
      window.calls.filter((c) => c.action === "refactor_asset_apply").at(-1),
    );
    assert.equal(refactored.confirm_asset, true);
    assert.equal(refactored.refactor_global, true);
    assert.equal(refactored.extended_refs, true);
    assert.equal(refactored.refactor_token, "b".repeat(64));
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
