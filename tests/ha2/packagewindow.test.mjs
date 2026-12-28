// The package window (packagewindow.js, packagetree.js, packagedetail.js):
// every definition in a tree of levels and packages, the one selected on
// the right with its ⚠ and the fixes made from it (Items…, Open…). On the
// Wi-Fi router fixture, whose own interfaces carry no items yet.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, saved, startServer, waitFor } from "./harness.mjs";

let server, page;

before(async () => {
  server = await startServer();
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The tree's rows as shown. */
const treeTexts = () =>
  E(
    page,
    "[...document.querySelectorAll('#pkTree .pk-node')].map((row) => row.textContent)",
  );
/** The definition shown in the detail pane. */
const shown = () =>
  E(
    page,
    "document.querySelector('#pkDetail .pk-detail')?.dataset.qualified || ''",
  );
const isHidden = (id) => E(page, `document.getElementById('${id}').hidden`);

/** Select a definition in the tree by its qualified name. */
async function selectInTree(qualified) {
  await E(
    page,
    `document.getElementById('pkFilter').value = ${JSON.stringify(qualified.split("::").pop())}`,
  );
  await E(
    page,
    "document.getElementById('pkFilter').dispatchEvent(new Event('input'))",
  );
  await E(
    page,
    `document.querySelector('[data-id="def:${qualified}"]').click()`,
  );
  await waitFor(
    async () => (await shown()) === qualified,
    `${qualified} shown`,
  );
}

/** Press a button of the detail pane. */
const pressDetail = (text) =>
  E(
    page,
    `[...document.querySelectorAll('#pkDetail button')].find((b) => b.textContent === ${JSON.stringify(text)}).click()`,
  );

test("Package opens a tree of levels, on the first definition with something to fix", async () => {
  await E(page, "document.getElementById('packageBtn').click()");
  await waitFor(async () => (await shown()) !== "", "a definition shown");
  const levels = (await treeTexts()).filter((text) =>
    /^[▼▶▷] (Library|Shared|IP|Design)/.test(text),
  );
  assert.deepEqual(
    levels.map((text) => text.split(" ")[1].replace(":", "")),
    ["Library", "Shared", "IP", "Design"],
  );
  const qualified = await shown();
  assert.match(
    await E(
      page,
      "document.querySelector('#pkDetail .pk-problems').textContent",
    ),
    /⚠/,
  );
  assert.equal(
    await E(page, "document.activeElement.dataset.id"),
    `def:${qualified}`,
    "its row has the focus",
  );
});

test("Items… in the detail pane fixes a port def from here: its ⚠ goes", async () => {
  const bitOut = await E(page, "qualifiedNameOf('BitOut')");
  await selectInTree(bitOut);
  await pressDetail("Items…");
  await waitFor(
    () => E(page, "document.querySelector('dialog.ii-dialog') !== null"),
    "the Items window",
  );
  await E(
    page,
    "[...document.querySelectorAll('dialog.ii-dialog button')].find((b) => b.textContent === '+ Item').click()",
  );
  await page.keyboard.type("level");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Level");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(
    async () =>
      !(
        await E(
          page,
          `document.querySelector('[data-id="def:${bitOut}"]').textContent`,
        )
      ).startsWith("⚠"),
    "BitOut fixed",
  );
  assert.equal(await isHidden("packageView"), false, "still open");
});

test("Open… on a part def opens the part def window on it, over the Package window (General, Datasheet for a board part (no Estimate: it is not in the FPGA), Items, Port defs, Port usages, Action defs, Perform actions); Esc closes one window at a time", async () => {
  await selectInTree(await E(page, "qualifiedNameOf('Tmp117')"));
  await pressDetail("Open…");
  await waitFor(
    async () => !(await isHidden("partActionsView")),
    "the Actions window",
  );
  assert.match(
    await E(page, "document.getElementById('paTitle').textContent"),
    /^part def Tmp117/,
    "on the part def itself, not a part usage of it",
  );
  assert.deepEqual(
    await E(
      page,
      "[...document.querySelectorAll('#paTabs .pk-tab')].map((b) => b.dataset.tab)",
    ),
    [
      "partDef",
      "datasheet",
      "items",
      "portDefs",
      "ports",
      "actionDefs",
      "actions",
    ],
  );
  await E(page, "document.querySelector('#paTabs [data-tab=ports]').click()");
  assert.ok(
    await E(page, "document.querySelector('#paBody [data-port=i2c]') !== null"),
    "the Ports tab lists the part's ports",
  );
  await page.keyboard.press("Escape");
  assert.equal(await isHidden("partActionsView"), true);
  assert.equal(await isHidden("packageView"), false);
  await page.keyboard.press("Escape");
  assert.equal(await isHidden("packageView"), true);
});

test("The part def window: + Item def on Items, then a port def picks it (direction, item def), then a port usage picks its port def", async () => {
  await E(page, "openPartActions('tmp117', 'Tmp117', 'items')");
  await E(page, "document.getElementById('paAddItemDef').click()");
  await page.keyboard.type("Alert");
  await page.keyboard.press("Tab");
  await page.keyboard.type("over temperature");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(
    () =>
      E(
        page,
        "document.querySelector('[data-item-def=Alert].pk-todo') !== null",
      ),
    "Alert listed, nothing carries it yet",
  );
  await E(
    page,
    "document.querySelector('#paTabs [data-tab=portDefs]').click()",
  );
  const type = await E(
    page,
    "document.querySelector('#paBody [data-port-def]').dataset.portDef",
  );
  await E(
    page,
    `[...document.querySelectorAll('[data-port-def="${type}"] .pa-add button')].find((b) => b.textContent === '+ Item').click()`,
  );
  assert.equal(
    await E(page, "document.activeElement.dataset.role"),
    `${type}|newDirection`,
  );
  await page.selectOption(`[data-role="${type}|newItemDef"]`, "Alert");
  await saved(page);
  const items = await E(page, `interfaceItems(${JSON.stringify(type)})`);
  assert.ok(
    items.some((item) => item.name === "alert" && item.type === "Alert"),
    `${type} carries alert : Alert`,
  );
  await E(page, "document.querySelector('#paTabs [data-tab=items]').click()");
  assert.equal(
    await E(
      page,
      "document.querySelector('[data-item-def=Alert].pk-todo') === null",
    ),
    true,
    "Alert is carried now",
  );
  // Port usages: Change… picks a port def from a short list, narrowed by
  // typing; "(no port def)" is a ⚠. Rename… renames the port.
  await E(page, "document.querySelector('#paTabs [data-tab=ports]').click()");
  const port = await E(
    page,
    "document.querySelector('#paBody tr[data-port]').dataset.port",
  );
  const was = await E(
    page,
    `document.querySelector('#paBody tr[data-port="${port}"]').closest('[data-port-def]').dataset.portDef`,
  );
  await changePortDef(port, "no port");
  await waitFor(
    () =>
      E(
        page,
        `document.querySelector('[data-port="${port}"].pk-todo') !== null`,
      ),
    "a port with no port def is a ⚠",
  );
  await changePortDef(port, was);
  await waitFor(
    async () =>
      !(
        await E(
          page,
          `document.querySelector('[data-port="${port}"] .pk-mark').title`,
        )
      ).includes("no port def yet"),
    "its port def back (its clock may still be a ⚠)",
  );
  await rowButton(port, "Rename…");
  await page.keyboard.press("Control+a");
  await page.keyboard.type(`${port}_renamed`);
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(
    () =>
      E(
        page,
        `document.querySelector('#paBody tr[data-port="${port}_renamed"]') !== null`,
      ),
    "the port renamed",
  );
  await E(page, "document.querySelector('#paTabs [data-tab=items]').click()");
  // ✕ deletes the design's item def; refused while something is typed by it.
  await E(page, "window.confirm = () => true");
  await E(
    page,
    "[...document.querySelectorAll('[data-item-def=Alert] button')].find((b) => b.textContent === '✕').click()",
  );
  await waitFor(
    async () =>
      /types/.test(
        await E(page, "document.getElementById('hint').textContent"),
      ),
    "the refusal, saying what Alert types",
  );
  assert.ok(
    await E(page, "document.querySelector('[data-item-def=Alert]') !== null"),
  );
  // A misspelled item def is renamed, not deleted and made again.
  await E(page, "document.getElementById('paAddItemDef').click()");
  await page.keyboard.type("Spaer");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(
    () => E(page, "document.querySelector('[data-item-def=Spaer]') !== null"),
    "Spaer listed",
  );
  await E(
    page,
    "[...document.querySelectorAll('[data-item-def=Spaer] button')].find((b) => b.textContent === 'Rename…').click()",
  );
  await page.keyboard.press("Control+a");
  await page.keyboard.type("Spare");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(
    () => E(page, "document.querySelector('[data-item-def=Spare]') !== null"),
    "renamed Spare",
  );
  await E(
    page,
    "[...document.querySelectorAll('[data-item-def=Spare] button')].find((b) => b.textContent === '✕').click()",
  );
  await saved(page);
  await waitFor(
    () => E(page, "document.querySelector('[data-item-def=Spare]') === null"),
    "Spare deleted",
  );
  assert.equal(
    await E(page, "document.querySelector('.pa-library button')"),
    null,
    "the library's item defs have no ✕",
  );
  await E(page, "closePartActions()");
});

test("Port defs: a new signal, its type and width, saved as they are typed", async () => {
  await E(page, "openPartActions('tmp117', 'Tmp117', 'portDefs')");
  const type = await E(
    page,
    "document.querySelector('#paBody [data-port-def]').dataset.portDef",
  );
  const group = `[data-port-def="${type}"]`;
  await E(
    page,
    `[...document.querySelectorAll('${group} .pa-add button')].find((b) => b.textContent === '+ Signal').click()`,
  );
  await saved(page);
  await waitFor(
    () => E(page, "document.activeElement.value === 'signal'"),
    "the new signal's name, selected",
  );
  await page.keyboard.type("data");
  await page.keyboard.press("Enter");
  await saved(page);
  await page.selectOption(
    `${group} [data-signal=data] select >> nth=1`,
    "LogicVector",
  );
  await saved(page);
  await page.fill(`${group} [data-signal=data] .pd-width`, "12");
  await page.press(`${group} [data-signal=data] .pd-width`, "Enter");
  await saved(page);
  // Kept on the driving role (this part's port may use the mirror).
  const signal = await E(
    page,
    `portDef(drivingRole(${JSON.stringify(type)})).attributes.find((a) => a.name === 'data')`,
  );
  assert.equal(signal.type, "LogicVector");
  assert.deepEqual(signal.redefines, { width: 12 });
  await E(page, "closePartActions()");
});

/** A row's button on the Port usages tab. */
async function rowButton(port, label) {
  await E(
    page,
    `[...document.querySelectorAll('#paBody tr[data-port="${port}"] button')].find((b) => b.textContent === ${JSON.stringify(label)}).click()`,
  );
}

/** Change… on a port: type to narrow the list, Enter picks the first match. */
async function changePortDef(port, typed) {
  await rowButton(port, "Change…");
  await waitFor(
    () => E(page, "document.querySelector('dialog.pdc-dialog') !== null"),
    "the port def chooser",
  );
  await page.keyboard.type(typed);
  await page.keyboard.press("Enter");
  await saved(page);
}

test("Port defs: Specialize… makes a pair that inherits signals, settings and items (greyed)", async () => {
  await E(page, "openPartActions('tmp117', 'Tmp117', 'portDefs')");
  const type = await E(
    page,
    "document.querySelector('#paBody [data-port-def]').dataset.portDef",
  );
  const driver = await E(page, `drivingRole(${JSON.stringify(type)})`);
  await E(
    page,
    `[...document.querySelectorAll('[data-port-def="${type}"] button')].find((b) => b.textContent === 'Specialize…').click()`,
  );
  await page.keyboard.type(`Special${driver}`);
  assert.notEqual(
    await E(page, "document.querySelectorAll('dialog[open] input')[1].value"),
    "",
    "the mirror's name follows the driver's",
  );
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(
    () =>
      E(
        page,
        `document.querySelector('[data-port-def="Special${driver}"]') !== null`,
      ),
    "the new port def's group",
  );
  const text = await E(
    page,
    `document.querySelector('[data-port-def="Special${driver}"]').innerText`,
  );
  assert.match(text, new RegExp(`specializes ${driver}`));
  assert.match(text, new RegExp(`\\(from ${driver}\\)`));
  await E(page, "closePartActions()");
});

test("Action defs: + Existing action def… performs another part's action def here too", async () => {
  await E(page, "openPartActions('tmp117', 'Tmp117', 'actionDefs')");
  await E(page, "document.getElementById('paAddActionDef').click()");
  await page.keyboard.type("ShareMe");
  await page.keyboard.press("Enter");
  await saved(page);
  await E(page, "document.querySelector('#paTabs [data-tab=actions]').click()");
  await E(
    page,
    "document.querySelector('[data-role=\"ShareMe|addPerform\"]').click()",
  );
  await page.keyboard.press("Enter");
  await saved(page);
  await E(page, "closePartActions()");
  const other = await E(
    page,
    "partDefNames().find((name) => name !== 'Tmp117' && !isSheet(name) && !partDef(name).isAbstract && portsOfDef(name).length)",
  );
  await E(
    page,
    `openPartActions(${JSON.stringify(other)}, ${JSON.stringify(other)}, 'actionDefs')`,
  );
  await E(page, "document.getElementById('paAddExistingActionDef').click()");
  await page.selectOption("dialog[open] select", "ShareMe");
  assert.equal(
    await E(page, "document.querySelector('dialog[open] input').value"),
    "shareMe",
  );
  await page.keyboard.press("Enter");
  await saved(page);
  const performs = await E(
    page,
    `(partDef(${JSON.stringify(other)}).performs || []).map((p) => p.type)`,
  );
  // Tmp117 owns ShareMe (0.13): from another part def it is written qualified
  assert.ok(performs.includes("Tmp117::ShareMe"), performs.join(","));
  await E(page, "closePartActions()");
});

test("a design part def's Kind and Crossbar are set in its detail pane", async () => {
  await selectInTree(await E(page, "qualifiedNameOf('Tmp117')"));
  const kinds = await E(
    page,
    "[...document.querySelectorAll('#pkDetail [data-option=Kind] input')].map((radio) => radio.value)",
  );
  assert.ok(kinds.includes("Rtl"), kinds.join(" "));
  const other = kinds.find((kind) => kind !== "Rtl" && kind !== "Subsystem");
  await E(
    page,
    `document.querySelector('#pkDetail [data-option=Kind] input[value="${other}"]').click()`,
  );
  await saved(page);
  assert.equal(await E(page, "kindOf('Tmp117')"), other);
  await E(page, "undo()");
  await saved(page);
  assert.equal(
    await E(page, "document.getElementById('pkCrossbar') !== null"),
    await E(page, "canMarkCrossbars()"),
    "Crossbar beside it, when the model has crossbars",
  );
});
