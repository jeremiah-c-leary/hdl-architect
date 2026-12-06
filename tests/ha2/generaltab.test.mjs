// The General tab of the part def window (partgeneraltab.js; the user,
// 2026-12-06). On a part usage: its own name and description, its part def
// read only. On the part def itself: the part def's settings, for every
// instance. Each saves at once.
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
const openGeneral = async () =>
  E(page, `openPartActions('${PART}', '${await defOf()}', 'general')`);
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

test("General is the first tab: the part usage's own rows, then its part def", async () => {
  await openGeneral();
  assert.equal(
    await E(page, "document.querySelector('#paTabs .pk-tab').dataset.tab"),
    "general",
  );
  const names = await E(
    page,
    "[...document.querySelectorAll('#paBody tr[data-setting]')].map((row) => row.dataset.setting)",
  );
  assert.deepEqual(names.slice(0, 3), [
    "Part usage",
    "Description",
    "Part def",
  ]);
  for (const name of ["Kind", "Package"])
    assert.ok(names.includes(name), `${name} on General`);
});

test("from a part usage, the part def is read only (the user, 2026-12-06)", async () => {
  await openGeneral();
  assert.equal(
    await E(page, `${setting("Kind")}.querySelectorAll('input').length`),
    0,
  );
  assert.deepEqual(
    await E(
      page,
      `[...${setting("Part def")}.querySelectorAll('button')].map((b) => b.textContent)`,
    ),
    ["Edit part def…"],
    "no Rename… for the part def",
  );
});

test("Edit part def… opens the part def in the Package window", async () => {
  const def = await defOf();
  await E(
    page,
    `[...${setting("Part def")}.querySelectorAll('button')].find((b) => b.textContent === 'Edit part def…').click()`,
  );
  await waitFor(
    () =>
      E(
        page,
        "document.querySelector('#pkDetail .pk-detail')?.dataset.qualified || ''",
      ).then(
        async (shown) => shown === (await E(page, `qualifiedNameOf('${def}')`)),
      ),
    "the part def selected in the Package window",
  );
  assert.equal(
    await E(page, "document.getElementById('partActionsView').hidden"),
    true,
  );
  await E(page, "closePackageWindow()");
  await openGeneral();
});

test("Description is the part usage's own, saved when the field is left", async () => {
  const def = await defOf();
  const defDoc = (await partDefOnDisk(def)).doc;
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

test("Rename… renames this part usage only, and the window follows it", async () => {
  const def = await defOf();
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

const openOnItsOwn = async () =>
  E(page, `openPartDef('${await defOf()}', 'general')`);

test("on the part def itself, Kind is a choice; picking one changes the part def", async () => {
  const def = await defOf();
  await openOnItsOwn();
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

test("on the part def itself, Description is the part def's", async () => {
  const def = await defOf();
  await openOnItsOwn();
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

test("on the part def itself, Rename… renames it, and the window follows it", async () => {
  const def = await defOf();
  await openOnItsOwn();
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
  assert.match(
    await E(page, "document.getElementById('paTitle').textContent"),
    /^part def /,
  );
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
