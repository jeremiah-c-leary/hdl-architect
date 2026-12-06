// The General tab of the part def window (partgeneraltab.js; the user,
// 2026-12-06): the part def's own settings, moved off the part's
// right-click menu. Each saves at once, for every instance.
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

test("General is the first tab, and lists the part def's settings", async () => {
  await openGeneral();
  assert.equal(
    await E(page, "document.querySelector('#paTabs .pk-tab').dataset.tab"),
    "general",
  );
  const names = await E(
    page,
    "[...document.querySelectorAll('#paBody tr[data-setting]')].map((row) => row.dataset.setting)",
  );
  for (const name of ["Name", "Description", "Kind", "Package"])
    assert.ok(names.includes(name), `${name} on General`);
});

test("Description saves when the field is left", async () => {
  const def = await defOf();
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

test("Kind is a choice of the model's kinds; picking one changes the part def", async () => {
  const def = await defOf();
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

test("Rename… renames the part def, and the window follows it", async () => {
  const def = await defOf();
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
