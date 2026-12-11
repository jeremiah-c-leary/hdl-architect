// Clock arcs (the user, 2026-12-10): on Port usages, a clock output of a
// leaf part def says, in its own Derived from column, the clock input it is
// derived from, or "Source clock".
// Until the architect decides, the row has a ⚠, counted on the tab. A board
// part's (HwPart) clock outputs need none.
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { after, before, test } from "node:test";
import { E, TOP, openPage, readModel, saved, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** [part, def, input]: a leaf part on the top whose def has one clock, an input. */
function leafWithOneClock() {
  return E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)])
      .filter(([, def]) => !isSheet(def) && clockPortsOf(def).length === 1)
      .map(([part, def]) => [part, def, clockPortsOf(def)[0].name])[0]`,
  );
}

async function portOnDisk(def, name) {
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === def,
    );
    if (found) return found.ports.find((port) => port.name === name);
  }
  return null;
}

const mark = (port) =>
  E(
    page,
    `document.querySelector('#paBody tr[data-port="${port}"] .pk-mark').title`,
  );

const portsTabLabel = () =>
  E(page, "document.querySelector('#paTabs [data-tab=\"ports\"]').textContent");

test("a clock output: ⚠ until derived from an input or a source", async () => {
  const found = await leafWithOneClock();
  assert.ok(found, "a leaf part with one clock input");
  const [part, def, input] = found;
  await E(
    page,
    `applyOp('add_port', { def: '${def}', name: 'clk_gen', type: 'ClockOut' })`,
  );
  await saved(page);
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  assert.match(await mark("clk_gen"), /clock arc not defined/);
  const before = await portsTabLabel();
  const list = 'select[data-clock-arc="clk_gen"]';
  const options = await page
    .locator(list)
    .evaluate((select) => [...select.options].map((option) => option.text));
  assert.deepEqual(options, ["— choose —", input, "Source clock"]);
  await page.selectOption(list, input);
  await saved(page);
  assert.deepEqual((await portOnDisk(def, "clk_gen")).metadata, [
    { type: "DerivedFrom", values: { clock: input } },
  ]);
  assert.equal(await mark("clk_gen"), "");
  assert.notEqual(await portsTabLabel(), before, "the tab's ⚠ count drops");
  await page.selectOption(list, "Source clock");
  await saved(page);
  assert.deepEqual((await portOnDisk(def, "clk_gen")).metadata, [
    { type: "ClockSource" },
  ]);
  assert.equal(
    await E(
      page,
      `document.querySelector('#paBody tr[data-port="${input}"] select[data-clock-arc]')`,
    ),
    null,
    "an input needs no arc",
  );
  const headings = await E(
    page,
    `[...document.querySelector('${list}').closest('table').querySelectorAll('th')].map((th) => th.textContent)`,
  );
  assert.ok(headings.includes("Derived from"), headings.join(","));
  assert.ok(!headings.includes("Synchronous to"), "not mixed with it");
  await E(page, "closePartActions()");
});

test("a board part's clock outputs need no arc", async () => {
  await E(page, "openPartActions(null, 'Hmc7044', 'ports')");
  assert.equal(await mark("ch0"), "");
  assert.equal(
    await E(page, "document.querySelectorAll('select[data-clock-arc]').length"),
    0,
  );
  await E(page, "closePartActions()");
});
