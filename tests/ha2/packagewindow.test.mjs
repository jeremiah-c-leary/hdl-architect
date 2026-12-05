// The package window (packagewindow.js, packagechecks.js): the design's
// definitions, a tab per kind in the order they depend on each other, each
// marked ✓ or ⚠N, and the fixes made from it (Items…, Actions…). On the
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

const tabTexts = () =>
  E(
    page,
    "[...document.querySelectorAll('#pkTabs .pk-tab')].map((b) => b.textContent)",
  );
const openTab = () =>
  E(page, "document.querySelector('#pkTabs .pk-tab.pk-open').dataset.tab");
const rowMark = (name) =>
  E(
    page,
    `document.querySelector('#pkBody [data-name=${name}] .pk-mark').textContent`,
  );
const isHidden = (id) => E(page, `document.getElementById('${id}').hidden`);

function todoCount(text) {
  const found = /⚠(\d+)/.exec(text);
  return found ? Number(found[1]) : 0;
}

test("Package opens on the first tab with something to fix; the tabs go Items, Interfaces, Actions, Parts", async () => {
  await E(page, "document.getElementById('packageBtn').click()");
  const tabs = await tabTexts();
  assert.deepEqual(
    tabs.map((text) => text.split(" ")[0]),
    ["Items", "Interfaces", "Actions", "Parts"],
  );
  assert.equal(tabs[0], "Items ✓");
  assert.equal(await openTab(), "interfaces");
  assert.equal(
    await E(page, "document.activeElement.dataset.tab"),
    "interfaces",
  );
  assert.equal(await rowMark("BitOut"), "⚠");
  assert.equal(await rowMark("BitIn"), "", "a mirror follows its driving role");
});

test("Items… on a row fixes it from here: the ⚠ goes, the tab's count drops", async () => {
  const before = todoCount((await tabTexts())[1]);
  await E(
    page,
    "document.querySelector('#pkBody [data-name=BitOut] button').click()",
  );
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
  await waitFor(async () => (await rowMark("BitOut")) === "", "BitOut fixed");
  assert.equal(todoCount((await tabTexts())[1]), before - 1);
  assert.equal(await isHidden("packageView"), false, "still open");
});

test("Parts ▸ Open… opens the part def window over it (Items, Port defs, Port usages, Action defs, Perform actions); Esc closes one window at a time", async () => {
  await E(page, "document.querySelector('#pkTabs [data-tab=parts]').click()");
  await E(
    page,
    "document.querySelector('#pkBody [data-name=Tmp117] button').click()",
  );
  await waitFor(
    async () => !(await isHidden("partActionsView")),
    "the Actions window",
  );
  assert.match(
    await E(page, "document.getElementById('paTitle').textContent"),
    /: Tmp117/,
  );
  assert.deepEqual(
    await E(
      page,
      "[...document.querySelectorAll('#paTabs .pk-tab')].map((b) => b.dataset.tab)",
    ),
    ["items", "portDefs", "ports", "actionDefs", "actions"],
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
    `document.querySelector('#paBody tr[data-port="${port}"] td:nth-child(3)').textContent`,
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
    () =>
      E(
        page,
        `document.querySelector('[data-port="${port}"].pk-todo') === null`,
      ),
    "its port def back",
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
