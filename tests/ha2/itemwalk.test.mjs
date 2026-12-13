// Building a performed action by walking the sheet (actionwalk.js): click
// the sheet port the request comes in by, then each part it reaches, picking
// what it does. The data is the frozen Wi-Fi fixture, then the user's first
// three rows of their ReadTemperature (2026-11-26), walked in. (The Steps
// table that edited it was removed, the user, 2026-12-12.)
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "wifi_router_estimates");
const TOP = "WifiPacketRouterFpga";
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url);
  await E(page, "refreshActions()");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const texts = (selector) =>
  E(
    page,
    `[...document.querySelectorAll(${JSON.stringify(selector)})].map((n) => n.textContent.trim())`,
  );

/** Click a port on the sheet: a part's ("ethernet", "Interrupt"), or the sheet's own (null, "eth_rgmii"). */
async function clickPort(part, port) {
  const selector = part
    ? `rect[data-part="${part}"][data-port="${port}"]`
    : `rect[data-edge="${port}"]`;
  await page.click(selector);
}

async function settled() {
  await saved(page);
  await E(page, "refreshActions()");
}

/** An action def, wherever it is: a new one is owned by its performer (schema 0.13). */
function actionDef(name) {
  for (const file of readdirSync(server.dir).filter(isModelFile)) {
    const found = actionDefsIn(readModel(server.dir, file).package).find(
      (def) => def.name === name,
    );
    if (found) return found;
  }
  return undefined;
}

/** A package's action defs, its part defs' own and its packages' (a sheet's scenarios). */
function actionDefsIn(sysmlPackage) {
  const owned = (sysmlPackage.partDefs || []).flatMap(
    (part) => part.actionDefs || [],
  );
  const inner = (sysmlPackage.packages || []).flatMap(actionDefsIn);
  return [...(sysmlPackage.actionDefs || []), ...owned, ...inner];
}

function isModelFile(file) {
  return file.endsWith(".json") && !file.endsWith(".layout.json");
}

/** The user's first three action defs, made with hops (so they know their ports), then no actions. */
async function threeActionDefs() {
  const hop = (source, target, item) => [
    "set_hop",
    { sheet: TOP, perform: "readTemperature", source, target, item },
  ];
  const setup = [
    // Define first: the parts perform the action defs the hops use.
    ["add_perform", { def: "Control", action: "ReadFrame" }],
    ["add_perform", { def: "Ethernet", action: "RxFrameReq" }],
    ["add_port", { def: "Ethernet", name: "Interrupt", type: "BitOut" }],
    ["add_port", { def: "Control", name: "eth_int", type: "BitIn" }],
    ["connect", { sheet: TOP, a: "ethernet.Interrupt", b: "Control.eth_int" }],
  ];
  for (const step of TODAY)
    setup.push([
      "delete_step",
      { sheet: TOP, perform: "readTemperature", step },
    ]);
  for (const item of ["ethFrame", "cmd"])
    setup.push(["delete_action_item", { action: "ReceiveFrame", item }]);
  setup.push(
    hop(
      { step: null, port: "eth_rgmii" },
      {
        step: null,
        port: "eth_rgmii",
        new: { part: "ethernet", action: "ReceiveFrame" },
      },
      { name: "ethPacket", type: "EthPacket" },
    ),
    hop(
      { step: "receiveFrame", port: "Interrupt" },
      {
        step: null,
        port: "eth_int",
        new: { part: "Control", action: "ReadFrame" },
      },
      { name: "int", type: "Int" },
    ),
    hop(
      { step: "readFrame", port: "ethernet" },
      {
        step: null,
        port: "cmd",
        new: { part: "ethernet", action: "RxFrameReq" },
      },
      { name: "axi4liteRead", type: "Axi4LiteRead" },
    ),
  );
  for (const step of ["receiveFrame", "readFrame", "rxFrameReq"])
    setup.push([
      "delete_step",
      { sheet: TOP, perform: "readTemperature", step },
    ]);
  for (const [name, args] of setup)
    await E(page, `applyOp(${JSON.stringify(name)}, ${JSON.stringify(args)})`);
  await settled();
}

const TODAY = [
  "receiveFrame",
  "decodeCommand",
  "readSensor",
  "buildResponse",
  "sendFrame",
];

/** Click a part's box on the sheet. */
async function clickPart(part) {
  await page.click(`rect.comp[data-part="${part}"]`);
}

/** Pick an entry of the open menu. */
async function pick(label) {
  const entries = await texts("#menu .mi");
  assert.ok(entries.includes(label), entries.join(" | "));
  await E(
    page,
    `[...document.querySelectorAll("#menu .mi")].find((entry) => entry.textContent === ${JSON.stringify(label)}).click()`,
  );
}

const hint = () => E(page, "document.getElementById('hint').textContent");
const badges = () => texts("#canvas .fp-badge");

test("the walk: the sheet port, then each part it reaches", async () => {
  await threeActionDefs();
  await E(page, "openSequence('readTemperature')");
  assert.ok((await texts("#canvas g.fp-dim")).length > 0, "footprint on");
  assert.match(await hint(), /^Click the sheet port the request comes in by/);

  // The request comes in by the sheet's eth_rgmii: ethernet is next.
  await clickPort(null, "eth_rgmii");
  assert.deepEqual(await badges(), ["▶ next"]);
  assert.match(await hint(), /^▶ ethernet: click it/);

  // Only what comes in by eth_rgmii, one entry per exit.
  await clickPart("ethernet");
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the menu, still open after the click",
  );
  await page.waitForTimeout(100);
  assert.equal(
    await E(page, "document.getElementById('menu').hidden"),
    false,
    "the menu stays open",
  );
  assert.equal((await texts("#menu .hd"))[0], "ethernet: in by eth_rgmii");
  assert.deepEqual(await texts("#menu .mi"), [
    "ReceiveFrame → Interrupt",
    "Define actions of ethernet…",
  ]);
  await pick("ReceiveFrame → Interrupt");
  await settled();
  assert.deepEqual(await texts("#seqSvg .seq-step-name"), ["1 receiveFrame"]);
  assert.match(await hint(), /^▶ Control: click it .* eth_int/);

  await clickPart("Control");
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the menu",
  );
  await pick("ReadFrame → ETH CSR");
  await settled();
  await clickPart("ethernet");
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the menu",
  );
  await pick("RxFrameReq (leaves by no port)"); // its exit is not said yet
  await settled();
  assert.deepEqual(await texts("#seqSvg .seq-step-name"), [
    "1 receiveFrame",
    "2 readFrame",
    "3 rxFrameReq",
  ]);
  const readTemperature = actionDef("ReadTemperature");
  assert.deepEqual(readTemperature.flows, [
    { from: "receiveFrame.int", to: "readFrame.int", succession: true },
    {
      from: "readFrame.axi4liteRead",
      to: "rxFrameReq.axi4liteRead",
      succession: true,
    },
  ]);
  assert.deepEqual(readTemperature.bindings, [
    { ends: ["receiveFrame.ethPacket", "ethPacket"] },
  ]);
});

test("a click on a part the walk is not at selects it, as before", async () => {
  await clickPart("temp_if");
  assert.match(await hint(), /^Selected temp_if/);
  await E(page, "editor.sel = null");
});

test("undo takes back the last pick; the walk is back a part", async () => {
  await E(page, "undo()");
  await settled();
  assert.deepEqual(await texts("#seqSvg .seq-step-name"), [
    "1 receiveFrame",
    "2 readFrame",
  ]);
  assert.ok((await badges()).some((text) => text.endsWith("▶ next")));
});

test("the view docks under the sheet, which stays in sight", async () => {
  await E(page, "openSequence('readTemperature')");
  const boxes = await E(
    page,
    `(() => {
      const box = (id) => document.getElementById(id).getBoundingClientRect();
      const sheet = box("canvasWrap");
      const dock = box("sequenceView");
      return { sheetHeight: sheet.height, sheetBottom: sheet.bottom, dockTop: dock.top };
    })()`,
  );
  assert.ok(boxes.sheetHeight > 100, "the sheet has room above the dock");
  assert.ok(
    boxes.sheetBottom <= boxes.dockTop + 1,
    "the dock does not cover it",
  );

  // The footprint is on with the dock; the banner's button turns it off and on.
  assert.ok((await texts("#canvas .fp-badge")).length > 0, "the footprint");
  await E(page, "document.querySelector('.ab-footprint').click()");
  assert.equal((await texts("#canvas .fp-badge")).length, 0, "off");
  assert.equal(
    await E(page, "document.getElementById('sequenceView').hidden"),
    false,
  );
  await E(page, "document.querySelector('.ab-footprint').click()");
  assert.ok((await texts("#canvas .fp-badge")).length > 0, "on again");

  // Another sheet does not perform this action: the dock closes.
  await E(page, "openSheet('Control')");
  await waitFor(
    () => E(page, "document.getElementById('sequenceView').hidden"),
    "the dock closed",
  );
  await E(page, `openSheet(${JSON.stringify(TOP)})`);
});

test("with the dock closed, a click on a port wires as before", async () => {
  await clickPort("ethernet", "Interrupt");
  assert.match(
    await E(page, "document.getElementById('hint').textContent"),
    /^Wiring ethernet\.Interrupt/,
  );
  await E(page, "editor.armed = null");
});

test("Define actions of … opens the part's Action defs; what is defined and performed there is offered", async () => {
  await E(page, "openSequence('readTemperature')");
  await waitFor(
    async () => /^▶ ethernet: click it .* cmd/.test(await hint()),
    "the walk's hint, once the sheet's actions are in",
  );
  await clickPart("ethernet");
  await menuShowing("ethernet: in by cmd");
  await pick("Define actions of ethernet…");
  await waitFor(
    async () =>
      !(await E(page, "document.getElementById('partActionsView').hidden")),
    "the part's Actions window",
  );
  assert.match(
    await E(page, "document.getElementById('paTitle').textContent"),
    /^ethernet : Ethernet/,
  );
  // Action defs (the tab it opens on): + Action def, then its items, each
  // a direction and an item def (named after it).
  assert.equal(
    await E(page, "document.querySelector('#paTabs .pk-open').dataset.tab"),
    "actionDefs",
  );
  await E(page, "document.getElementById('paAddActionDef').click()");
  await page.keyboard.type("GetTemp");
  await page.keyboard.press("Enter");
  await settled();
  for (const [direction, itemDef] of [
    ["in", "Axi4LiteRead"],
    ["out", "Int"],
  ]) {
    await E(
      page,
      "[...document.querySelectorAll('[data-action-def=GetTemp] .pa-add button')].find((b) => b.textContent === '+ Item').click()",
    );
    await page.selectOption('[data-role="GetTemp|newDirection"]', direction);
    // only what ethernet's ports carry that way, each with its ports
    assert.ok(
      (await itemDefChoices()).includes(
        direction === "in" ? "Axi4LiteRead  (cmd)" : "Int  (Interrupt)",
      ),
    );
    await page.selectOption('[data-role="GetTemp|newItemDef"]', itemDef);
    await settled();
  }
  // Other item defs… lists every item def, as the design's and the library's
  await E(
    page,
    "[...document.querySelectorAll('[data-action-def=GetTemp] .pa-add button')].find((b) => b.textContent === '+ Item').click()",
  );
  const carriedIn = await itemDefChoices();
  assert.deepEqual(carriedIn.slice(-1), ["Other item defs…"]);
  await page.selectOption('[data-role="GetTemp|newItemDef"]', "*other*");
  await waitFor(
    async () => (await itemDefChoices()).length > carriedIn.length,
    "every item def",
  );
  assert.equal(
    await E(page, "document.activeElement.dataset.role"),
    "GetTemp|newItemDef",
  );
  await E(
    page,
    "document.querySelector('[data-action-def=GetTemp] .pa-draft button').click()",
  );
  assert.deepEqual(actionDef("GetTemp").parameters, [
    { name: "axi4LiteRead", direction: "in", type: "Axi4LiteRead" },
    { name: "int", direction: "out", type: "Int" },
  ]);
  // Perform actions: + Perform action (getTemp suggested); each item's only
  // fitting port is set with it.
  await E(page, "document.querySelector('#paTabs [data-tab=actions]').click()");
  await E(
    page,
    "document.querySelector('[data-role=\"GetTemp|addPerform\"]').click()",
  );
  await waitFor(
    () => E(page, "document.querySelector('dialog.pa-dialog input') !== null"),
    "the perform action's name",
  );
  assert.equal(
    await E(page, "document.querySelector('dialog.pa-dialog input').value"),
    "getTemp",
  );
  await page.keyboard.press("Enter");
  await settled();
  assert.deepEqual(
    await E(
      page,
      "[...document.querySelectorAll('[data-perform=getTemp] tbody tr')].map((row) => row.querySelector('select').value)",
    ),
    ["cmd", "Interrupt"],
  );
  // the row reads "in Axi4LiteRead by cmd's item"
  assert.deepEqual(
    await E(
      page,
      "[...document.querySelectorAll('[data-perform=getTemp] thead th')].map((th) => th.textContent)",
    ),
    ["Direction", "Item def", "Port", "Item", ""],
  );
  await E(page, "closePartActions()");
  await clickPart("ethernet");
  await menuShowing("ethernet: in by cmd");
  await pick("GetTemp → Interrupt");
  await settled();
  assert.deepEqual(await texts("#seqSvg .seq-step-name"), [
    "1 receiveFrame",
    "2 readFrame",
    "3 getTemp",
  ]);
  await E(page, "closeSequence()");
});

/** The texts of + Item's item def choices for GetTemp. */
function itemDefChoices() {
  return E(
    page,
    "[...document.querySelector('[data-role=\"GetTemp|newItemDef\"]').options].map((option) => option.textContent)",
  );
}

/** Wait for the menu to show, headed `head`. */
async function menuShowing(head) {
  await waitFor(
    async () =>
      !(await E(page, "document.getElementById('menu').hidden")) &&
      (await texts("#menu .hd"))[0] === head,
    `the menu "${head}"`,
  );
}

test("+ Action in the Actions window makes the sheet perform a new action def", async () => {
  await E(page, "openSheet('Control')");
  await E(page, "openActionsWindow()");
  await E(page, "window.prompt = () => 'Report status'");
  await E(page, "document.getElementById('avAddAction').click()");
  await settled();
  await waitFor(
    async () =>
      /Report status/.test(
        await E(page, "document.getElementById('avTree').innerText"),
      ),
    "the new action listed",
  );
  assert.ok(actionDef("Report_status"), "its action def");
  // Ctrl+Enter opens it: the window closes, the dock opens on its steps,
  // footprint on, ready to walk.
  await page.keyboard.press("Control+Enter");
  await waitFor(
    async () =>
      !(await E(page, "document.getElementById('sequenceView').hidden")),
    "the dock open",
  );
  assert.equal(
    await E(page, "document.getElementById('actionsView').hidden"),
    true,
  );
  assert.equal(
    await E(page, "document.querySelector('.ab-name').textContent"),
    "Report status",
  );
  assert.equal(
    await E(page, "document.querySelector('.ab-footprint.cur') !== null"),
    true,
    "footprint on",
  );
});
