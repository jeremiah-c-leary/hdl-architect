// The Part def and Part usage tabs of the part def window
// (partgeneraltab.js; the user, 2026-12-06): Part def first, the part
// def's own settings for every part usage; Part usage last, only on a
// part, that part's own name and description. Each saves at once.
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { after, before, test } from "node:test";
import {
  E,
  TOP,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const PART = "temp_if";
const defOf = () => E(page, `partType('${TOP}', '${PART}')`);
const openGeneral = async (tab) =>
  E(page, `openPartActions('${PART}', '${await defOf()}', '${tab}')`);
const setting = (name) =>
  `document.querySelector('#paBody tr[data-setting="${name}"]')`;

/** The model files of the test design (not the layout files). */
function modelFiles() {
  return readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
}

/** The part def's JSON, wherever its file is. */
async function partDefOnDisk(name) {
  for (const file of modelFiles()) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === name,
    );
    if (found) return found;
  }
  return null;
}

const tabKeys = () =>
  E(
    page,
    "[...document.querySelectorAll('#paTabs .pk-tab')].map((b) => b.dataset.tab)",
  );
const settings = () =>
  E(
    page,
    "[...document.querySelectorAll('#paBody tr[data-setting]')].map((row) => row.dataset.setting)",
  );

test("on a part: Part def first, its tabs, then Part usage last", async () => {
  await openGeneral("partDef");
  assert.deepEqual(await tabKeys(), [
    "partDef",
    "attributes",
    "items",
    "portDefs",
    "ports",
    "actionDefs",
    "actions",
    "partUsage",
  ]);
  for (const name of ["Name", "Description", "Kind", "Package"])
    assert.ok((await settings()).includes(name), `${name} on Part def`);
});

test("on the part def itself, there is no Part usage tab", async () => {
  await E(page, `openPartDef('${await defOf()}', 'partUsage')`);
  const keys = await tabKeys();
  assert.ok(!keys.includes("partUsage"));
  assert.notEqual(
    await E(page, "document.querySelector('#paTabs .pk-open').dataset.tab"),
    "partUsage",
    "asked for Part usage: opens on the first tab to fix instead",
  );
});

test("Part usage: this part's own name, definition and description", async () => {
  await openGeneral("partUsage");
  assert.deepEqual(await settings(), [
    "Part usage",
    "Definition",
    "Description",
  ]);
});

// The user, 2026-12-07: moved here from the part's right-click menu.
test("Part usage's Change definition… makes it another part def's part, and the window follows", async () => {
  const def = await defOf();
  await openGeneral("partUsage");
  await E(
    page,
    `[...${setting("Definition")}.querySelectorAll('button')].find((b) => b.textContent === 'Change definition…').click()`,
  );
  const menu = await E(page, "document.getElementById('menu').innerText");
  assert.match(menu, /Type of temp_if/);
  assert.match(menu, new RegExp(`✓ ${def}`), "the current one is ticked");
  const other = await E(
    page,
    `instantiablePartDefNames().find((name) => name !== '${def}' && name !== '${TOP}')`,
  );
  await E(
    page,
    `[...document.querySelectorAll('#menu .mi')].find((row) => row.textContent === '${other}').click()`,
  );
  await saved(page);
  assert.equal(await defOf(), other);
  await waitFor(
    async () =>
      (await E(
        page,
        `${setting("Definition")}.querySelector('b').textContent`,
      )) === other,
    "the window shows the new part def",
  );
  await E(page, "undo()");
  await saved(page);
  assert.equal(await defOf(), def);
  await E(page, "closePartActions()");
});

test("Part usage's Description is the part's own, not the part def's", async () => {
  const def = await defOf();
  const defDoc = (await partDefOnDisk(def)).doc;
  await openGeneral("partUsage");
  await E(
    page,
    `(() => { const field = ${setting("Description")}.querySelector('textarea'); field.value = 'the board temperature sensor'; field.dispatchEvent(new Event('change')); })()`,
  );
  await saved(page);
  const top = await partDefOnDisk(TOP);
  const part = top.parts.find((each) => each.name === PART);
  assert.equal(part.doc, "the board temperature sensor");
  assert.equal((await partDefOnDisk(def)).doc, defDoc, "not the part def's");
});

test("Part usage's Rename… renames this part only, and the window follows it", async () => {
  const def = await defOf();
  await openGeneral("partUsage");
  await E(page, "window.prompt = () => 'temp_if_renamed'");
  await E(
    page,
    `[...${setting("Part usage")}.querySelectorAll('button')].find((b) => b.textContent === 'Rename…').click()`,
  );
  await saved(page);
  await waitFor(
    async () =>
      (await E(
        page,
        `${setting("Part usage")}.querySelector('b').textContent`,
      )) === "temp_if_renamed",
    "the window shows the new name",
  );
  assert.equal(await E(page, `partType('${TOP}', 'temp_if_renamed')`), def);
  await E(page, "undo()");
  await saved(page);
  await E(page, "closePartActions()");
});

test("Part def: Kind is a choice; picking one changes the part def", async () => {
  const def = await defOf();
  await openGeneral("partDef");
  const kinds = await E(
    page,
    `[...${setting("Kind")}.querySelectorAll('input')].map((radio) => radio.value)`,
  );
  const other = kinds.find((kind) => kind !== "Rtl" && kind !== "Subsystem");
  await E(
    page,
    `${setting("Kind")}.querySelector('input[value="${other}"]').click()`,
  );
  await saved(page);
  assert.equal((await partDefOnDisk(def)).specializes[0], other);
  await E(page, "undo()");
  await saved(page);
});

test("Part def: ComponentSubsystem is offered next to Subsystem", async () => {
  // the user, 2026-12-06: a subsystem that is one component
  await openGeneral("partDef");
  const kinds = await E(
    page,
    `[...${setting("Kind")}.querySelectorAll('input')].map((radio) => radio.value)`,
  );
  const next = kinds[kinds.indexOf("Subsystem") + 1];
  assert.equal(next, "ComponentSubsystem");
});

test("Part def: Description is the part def's", async () => {
  const def = await defOf();
  await openGeneral("partDef");
  await E(
    page,
    `(() => { const field = ${setting("Description")}.querySelector('textarea'); field.value = 'the temperature sensor interface'; field.dispatchEvent(new Event('change')); })()`,
  );
  await saved(page);
  assert.equal(
    (await partDefOnDisk(def)).doc,
    "the temperature sensor interface",
  );
});

test("Part def: Rename… renames it, and the window follows it", async () => {
  const def = await defOf();
  await openGeneral("partDef");
  await E(page, `window.prompt = () => '${def}_renamed'`);
  await E(
    page,
    `[...${setting("Name")}.querySelectorAll('button')].find((b) => b.textContent === 'Rename…').click()`,
  );
  await saved(page);
  await waitFor(
    async () =>
      (await E(page, `${setting("Name")}.querySelector('b').textContent`)) ===
      `${def}_renamed`,
    "the window shows the new name",
  );
  assert.equal(await defOf(), `${def}_renamed`, "the part usage follows");
  await E(page, "closePartActions()");
});

test("Port usages: Sampled by pairs a reset with one of the part def's clocks", async () => {
  const found = await E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)]).find(([, name]) => clockPortsOf(name).length && portsOfDef(name).some((port) => pairable(port)))`,
  );
  assert.ok(found, "a part with a clock and a reset or SYSREF");
  const [part, def] = found;
  const port = await E(
    page,
    `portsOfDef('${def}').find((each) => pairable(each)).name`,
  );
  const clock = await E(page, `clockPortsOf('${def}')[0].name`);
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  await page.selectOption(`select[data-sampled-by="${port}"]`, clock);
  await saved(page);
  assert.equal(
    await E(
      page,
      `pairedClock(portsOfDef('${def}').find((each) => each.name === '${port}'))`,
    ),
    clock,
  );
  await page.selectOption(`select[data-sampled-by="${port}"]`, "");
  await saved(page);
  assert.equal(
    await E(
      page,
      `pairedClock(portsOfDef('${def}').find((each) => each.name === '${port}'))`,
    ),
    null,
  );
  await E(page, "closePartActions()");
});

test("a part's port menu has no Sampled by (it is on Port usages)", async () => {
  const def = await defOf();
  const port = await E(page, `portsOfDef('${def}')[0].name`);
  await E(
    page,
    `partPortMenu({ clientX: 10, clientY: 10 }, '${def}', '${port}')`,
  );
  assert.doesNotMatch(
    await E(page, "document.getElementById('menu').innerText"),
    /Sampled by/,
  );
  await E(page, "hideMenu()");
});

// ------------------------------------------------------------------ Synchronous to

/** A part on the top whose def has one clock port and a port that needs one. */
async function partWithOneClock() {
  return E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)]).find(([, name]) => clockPortsOf(name).length === 1 && portsOfDef(name).some((port) => port.type && !catOfUsage(port)))`,
  );
}

const portOnDisk = async (def, name) =>
  (await partDefOnDisk(def)).ports.find((each) => each.name === name);

test("Port usages: every port says the clock it is synchronous to (the user, 2026-12-10)", async () => {
  const found = await partWithOneClock();
  assert.ok(found, "a part with one clock port");
  const [part, def] = found;
  const port = await E(
    page,
    `portsOfDef('${def}').find((each) => each.type && !catOfUsage(each)).name`,
  );
  const clock = await E(page, `clockPortsOf('${def}')[0].name`);
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const row = `#paBody tr[data-port="${port}"]`;
  assert.equal(
    await E(page, `document.querySelector('${row} .pk-mark').textContent`),
    "⚠",
  );
  await page.selectOption(`select[data-synchronous-to="${port}"]`, clock);
  await saved(page);
  assert.deepEqual((await portOnDisk(def, port)).metadata.at(-1), {
    type: "SynchronousTo",
    values: { clock },
  });
  assert.equal(
    await E(page, `document.querySelector('${row} .pk-mark').textContent`),
    "",
  );
  await page.selectOption(
    `select[data-synchronous-to="${port}"]`,
    "(asynchronous)",
  );
  await saved(page);
  assert.equal(
    (await portOnDisk(def, port)).metadata.at(-1).type,
    "Asynchronous",
  );
  const clockHeadings = await E(
    page,
    `[...document.querySelector('#paBody tr[data-port="${clock}"]').closest('table').querySelectorAll('th')].map((th) => th.textContent)`,
  );
  assert.ok(
    !clockHeadings.includes("Synchronous to"),
    "a group of clocks has no Synchronous to",
  );
  await E(page, "closePartActions()");
});

test("Port usages: a new port takes the part def's only clock", async () => {
  const [part, def] = await partWithOneClock();
  const clock = await E(page, `clockPortsOf('${def}')[0].name`);
  await E(
    page,
    `applyOp('add_port', { def: '${def}', name: 'irq_new', type: 'BitOut' })`,
  );
  await saved(page);
  assert.deepEqual((await portOnDisk(def, "irq_new")).metadata, [
    { type: "SynchronousTo", values: { clock } },
  ]);
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  assert.equal(
    await E(
      page,
      `document.querySelector('select[data-synchronous-to="irq_new"]').value`,
    ),
    clock,
  );
  await E(page, "closePartActions()");
});

test("Part def: a part def says it crosses clock domains; its ports by clock show, and the sheet marks it CDC (the user, 2026-12-10)", async () => {
  const sheet = await E(page, `partType('${TOP}', 'CLK_RST_CTRL')`);
  const def = await E(page, `partType('${sheet}', 'RST_SYNC')`);
  await E(page, `openPartDef('${def}', 'partDef')`);
  const row = setting("Clock domain crossing");
  assert.match(
    await E(page, `${row}.innerText`),
    /ports: clk: rst_out · \(asynchronous\): rst/,
  );
  await page.click("#paCrossing");
  await saved(page);
  assert.deepEqual((await partDefOnDisk(def)).specializes, [
    "Rtl",
    "ClockDomainCrossing",
  ]);
  assert.equal(
    await E(page, "document.getElementById('paCrossing').checked"),
    true,
  );
  await E(page, "closePartActions()");
  await E(page, `openSheet('${sheet}')`);
  const badges = await E(
    page,
    "[...document.querySelectorAll('#canvas text.comp-role')].map((t) => t.textContent)",
  );
  assert.deepEqual(badges, ["CDC"]);
  await E(page, `openSheet('${TOP}')`);
});

test("Part def: a container with no description is marked ⚠ until it has one (the SDD shows it, 2026-12-14)", async () => {
  const container = "CLKRSTCTRL";
  await E(page, `openPartDef('${container}', 'partDef')`);
  await waitFor(
    () => E(page, `${setting("Description")} !== null`),
    "the Part def tab",
  );
  const label = () =>
    E(
      page,
      "document.querySelector('#paTabs .pk-tab[data-tab=\"partDef\"]').textContent",
    );
  assert.match(await label(), /⚠1/);
  assert.match(await E(page, `${setting("Description")}.textContent`), /⚠/);
  await E(
    page,
    `(() => { const field = ${setting("Description")}.querySelector('textarea'); field.value = 'clocks and resets'; field.dispatchEvent(new Event('change')); })()`,
  );
  await saved(page);
  await waitFor(
    async () => !/⚠/.test(await label()),
    "the ⚠ gone once described",
  );
});

test("Part def: a part def used as a part is marked ⚠ too (the SDD describes it under its block diagram)", async () => {
  await openGeneral("partDef");
  await E(
    page,
    `(() => { const field = ${setting("Description")}.querySelector('textarea'); field.value = ''; field.dispatchEvent(new Event('change')); })()`,
  );
  await saved(page);
  await waitFor(
    async () =>
      /⚠1/.test(
        await E(
          page,
          "document.querySelector('#paTabs .pk-tab[data-tab=\"partDef\"]').textContent",
        ),
      ),
    "the ⚠ on a used part def with no description",
  );
});
