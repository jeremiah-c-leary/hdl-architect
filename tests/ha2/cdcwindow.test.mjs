// The CDC window (the user, 2026-12-10): [CDC] opens it on the FPGA; its
// Clock groups tab lists every clock, where it traces to, and its group.
// [+ Clock group] asks only a name; a clock's Group list moves it; the
// justification is typed later, a ⚠ until then. A pin of the FPGA may be
// synchronous to a clock made inside it, and one excluded from the HDL
// needs no clock (2026-12-11).
import assert from "node:assert/strict";
import { copyFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  saved,
  startServer,
} from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  useShippedMetadata();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** HA's PartMetadata as it ships: the fixture's copy is older (no ExcludeFromHdl). */
function useShippedMetadata() {
  const shipped = join(
    HERE,
    "..",
    "..",
    "src",
    "hdl_architect",
    "library",
    "part_metadata.json",
  );
  copyFileSync(shipped, join(server.dir, "part_metadata.json"));
}

function top() {
  return E(page, "fpgaSheet()");
}

/** The FPGA's part def as it is on disk. */
async function topOnDisk() {
  const name = await top();
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === name,
    );
    if (found) return found;
  }
  return null;
}

async function groupOnDisk(name) {
  const definition = await topOnDisk();
  return (definition.attributes || []).find((each) => each.name === name);
}

const tabLabel = () =>
  E(page, "document.querySelector('#cdcTabs [data-tab]').textContent");

/** [part, def, input]: a leaf part on the FPGA whose clock input is wired. */
function wiredLeaf() {
  return E(
    page,
    `(() => {
      const sheet = fpgaSheet();
      const byEnd = netsOf(sheet).byEnd;
      for (const part of partsOf(sheet)) {
        const def = partType(sheet, part.name);
        if (isSheet(def) || kindOf(def) === 'HwPart') continue;
        const input = clockPortsOf(def).find((port) => port.type === 'ClockIn' && byEnd[part.name + '.' + port.name]?.src);
        if (input) return [part.name, def, input.name, endStr(byEnd[part.name + '.' + input.name].src)];
      }
      return null;
    })()`,
  );
}

test("[CDC] lists the FPGA's clock pins, each not in a group yet", async () => {
  await page.click("#cdcBtn");
  const clocks = await E(
    page,
    "[...document.querySelectorAll('#cdcBody tr[data-clock]')].map((row) => row.dataset.clock)",
  );
  assert.ok(clocks.length > 0, "some clocks");
  const ungrouped = await E(
    page,
    "[...document.querySelectorAll('#cdcBody [data-group=\"\"] tr[data-clock]')].length",
  );
  assert.equal(ungrouped, clocks.length);
  assert.match(await tabLabel(), /⚠/);
  await page.click("#cdcClose");
});

test("+ Clock group, a clock moved into it, then its justification", async () => {
  await page.click("#cdcBtn");
  const clock = await E(
    page,
    "document.querySelector('#cdcBody tr[data-clock]').dataset.clock",
  );
  await page.click("#cdcAddGroup");
  await page.keyboard.type("board_clocks");
  await page.keyboard.press("Enter");
  await saved(page);
  assert.deepEqual(await groupOnDisk("board_clocks"), {
    name: "board_clocks",
    type: "ClockGroup",
  });
  await page.selectOption(
    `select[data-clock-group="${clock}"]`,
    "board_clocks",
  );
  await saved(page);
  assert.deepEqual((await groupOnDisk("board_clocks")).redefines, {
    clocks: [clock],
  });
  const problems = () =>
    E(
      page,
      "document.querySelector('[data-group=\"board_clocks\"]').innerText",
    );
  assert.match(await problems(), /no justification yet/);
  await page.click('[data-group-doc="board_clocks"]');
  await page.keyboard.type("One crystal on the board.");
  await page.keyboard.press("Tab");
  await saved(page);
  assert.equal(
    (await groupOnDisk("board_clocks")).doc,
    "One crystal on the board.",
  );
  assert.doesNotMatch(await problems(), /no justification yet/);
  await page.click("#cdcClose");
});

test("a derived clock traces through its input's wire; an unset arc says so", async () => {
  const found = await wiredLeaf();
  assert.ok(found, "a leaf part on the FPGA with a wired clock input");
  const [part, def, input, driver] = found;
  await E(
    page,
    `applyOp('add_port', { def: '${def}', name: 'clk_gen', type: 'ClockOut' })`,
  );
  await saved(page);
  await page.click("#cdcBtn");
  const trace = () =>
    E(
      page,
      `document.querySelector('#cdcBody tr[data-clock="${part}.clk_gen"] .cdc-trace').textContent`,
    );
  assert.match(await trace(), /clock arc not set/);
  await E(
    page,
    `applyOp('set_clock_arc', { def: '${def}', port: 'clk_gen', source: '${input}' })`,
  );
  await saved(page);
  assert.match(await trace(), new RegExp(`^${part}\\.${input} ← `));
  assert.ok((await trace()).includes(driver.split(".")[0]));
  await page.click("#cdcClose");
});

test("an FPGA pin may be synchronous to a clock made inside the FPGA", async () => {
  const [part] = await wiredLeaf();
  const fpga = await top();
  const pin = await E(
    page,
    `portsOfDef(fpgaSheet()).find((port) => port.type && !catOfUsage(port)).name`,
  );
  await E(page, `openPartDef('${fpga}', 'ports')`);
  const list = `select[data-synchronous-to="${pin}"]`;
  const options = await page
    .locator(list)
    .evaluate((select) => [...select.options].map((option) => option.value));
  assert.ok(options.includes(`${part}.clk_gen`), options.join(","));
  await page.selectOption(list, `${part}.clk_gen`);
  await saved(page);
  const onDisk = (await topOnDisk()).ports.find((port) => port.name === pin);
  assert.deepEqual(onDisk.metadata.at(-1), {
    type: "SynchronousTo",
    values: { clock: `${part}.clk_gen` },
  });
  assert.equal(
    await E(
      page,
      `document.querySelector('#paBody tr[data-port="${pin}"] .pk-mark').textContent`,
    ),
    "",
  );
  await E(page, "closePartActions()");
});

test("a port excluded from the HDL needs no clock", async () => {
  const fpga = await top();
  await E(
    page,
    `applyOp('add_port', { def: '${fpga}', name: 'ddr_pin', type: 'BitOut' })`,
  );
  await saved(page);
  await E(page, `openPartDef('${fpga}', 'ports')`);
  const row = '#paBody tr[data-port="ddr_pin"]';
  const mark = () => E(page, `document.querySelector('${row} .pk-mark').title`);
  assert.match(await mark(), /not synchronous to a clock yet/);
  await E(
    page,
    `applyOp('set_port_properties', { def: '${fpga}', port: 'ddr_pin', excludeFromHdl: true })`,
  );
  await saved(page);
  assert.equal(await mark(), "");
  assert.equal(
    await E(
      page,
      `document.querySelector('${row} .pa-sampled-by').textContent`,
    ),
    "(not in HDL)",
  );
  await E(page, "closePartActions()");
});
