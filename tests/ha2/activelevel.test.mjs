// `active` is an ActiveLevel, an enum def (schema 0.15; the user,
// 2026-12-10): Properties… shows it as a list of its values, a value written
// before ("low", a string) is shown as its literal, and saving writes the
// literal (`ActiveLevel::high`). One reset per clock: a second reset paired
// with the same clock gets a ⚠ on Port usages.
import assert from "node:assert/strict";
import { readdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, TOP, openPage, readModel, saved, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  sayRisingEdge();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const SUBSYSTEMS = "wifi_packet_router_subsystems.json";

/** DacInterface.dac_reset says active = "rising edge": none of the literals. */
function sayRisingEdge() {
  const doc = readModel(server.dir, SUBSYSTEMS);
  const dac = doc.package.partDefs.find((each) => each.name === "DacInterface");
  const reset = dac.ports.find((port) => port.name === "dac_reset");
  reset.redefines.active = "rising edge";
  writeFileSync(join(server.dir, SUBSYSTEMS), JSON.stringify(doc, null, 2));
}

/** [part, def, reset]: a part whose def has a clock and a reset said "low" (a string). */
function partWithOldReset() {
  return E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)])
      .map(([part, def]) => [part, def, portsOfDef(def).find((port) => catOfUsage(port) === 'reset' && port.redefines && port.redefines.active === 'low')])
      .filter(([, def, port]) => port && clockPortsOf(def).length)
      .map(([part, def, port]) => [part, def, port.name])[0]`,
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

/** The open dialog's list labelled `text` (its options are in the label's text too). */
function listField(text) {
  return page
    .locator("dialog[open] label:has(select)")
    .filter({ hasText: new RegExp(`^${text}`) })
    .locator("select");
}

async function openProperties(def, port) {
  await E(
    page,
    `partPortMenu({ clientX: 40, clientY: 40 }, '${def}', '${port}')`,
  );
  await page.click('#menu .mi:text-matches("^Properties")');
  await page.waitForSelector("dialog[open]");
}

test('Properties…: active is a list; an old "low" shows as low; Save writes the literal', async () => {
  const found = await partWithOldReset();
  assert.ok(found, 'a reset said active = "low"');
  const [part, def, reset] = found;
  await openProperties(def, reset);
  const options = await listField("active").evaluate((select) =>
    [...select.options].map((option) => option.value),
  );
  assert.deepEqual(options, ["", "high", "low"]);
  assert.equal(await listField("active").inputValue(), "low");
  await listField("active").selectOption("high");
  await page.click('dialog[open] button:text-is("Save")');
  await saved(page);
  assert.deepEqual((await portOnDisk(def, reset)).redefines.active, {
    expr: "ActiveLevel::high",
  });
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const list = `#paBody select[data-setting="${reset}.active"]`;
  assert.equal(
    await E(page, `document.querySelector('${list}').value`),
    "high",
  );
  await E(page, "closePartActions()");
});

test("Port usages: a second reset on the same clock has a ⚠", async () => {
  const [part, def, reset] = await partWithPairedReset();
  const clock = await E(
    page,
    `pairedClock(portsOfDef('${def}').find((port) => port.name === '${reset}'))`,
  );
  await E(
    page,
    `applyOp('add_port', { def: '${def}', name: 'rst_second', type: 'ResetIn' })`,
  );
  await saved(page);
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const mark = (port) =>
    E(
      page,
      `document.querySelector('#paBody tr[data-port="${port}"] .pk-mark').title`,
    );
  assert.doesNotMatch(await mark("rst_second"), /more than one reset/);
  await page.selectOption('select[data-sampled-by="rst_second"]', clock);
  await saved(page);
  for (const port of [reset, "rst_second"]) {
    assert.match(
      await mark(port),
      new RegExp(`${clock} has more than one reset: .*rst_second`),
    );
  }
  await page.selectOption('select[data-sampled-by="rst_second"]', "");
  await saved(page);
  assert.equal(await mark(reset), "", "one reset again");
  await E(page, "closePartActions()");
});

/** [part, def, reset]: a part whose def has a reset paired with a clock. */
function partWithPairedReset() {
  return E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)])
      .map(([part, def]) => [part, def, portsOfDef(def).find((port) => catOfUsage(port) === 'reset' && pairedClock(port))])
      .filter(([, , port]) => port)
      .map(([part, def, port]) => [part, def, port.name])[0]`,
  );
}

test("Properties…: a value that is none of the literals is kept unless changed", async () => {
  await openProperties("DacInterface", "dac_reset");
  assert.equal(await listField("active").inputValue(), "__keep__");
  assert.match(
    await listField("active").evaluate(
      (select) => select.selectedOptions[0].text,
    ),
    /^rising edge \(not high or low\)$/,
  );
  await page.fill(
    "dialog[open] input[placeholder^='what it is']",
    "DAC reset.",
  );
  await page.click('dialog[open] button:text-is("Save")');
  await saved(page);
  const port = await portOnDisk("DacInterface", "dac_reset");
  assert.equal(port.redefines.active, "rising edge");
  assert.equal(port.doc, "DAC reset.");
});

test("Port usages: active is a list in its own column, saved when chosen", async () => {
  const [part, def, reset] = await partWithPairedReset();
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const headings = await E(
    page,
    `[...document.querySelector('#paBody tr[data-port="${reset}"]').closest('table').querySelectorAll('th')].map((th) => th.textContent)`,
  );
  assert.ok(headings.includes("active"), headings.join(","));
  assert.ok(!headings.includes("clock_port"), "Synchronous to says the clock");
  const list = `#paBody select[data-setting="${reset}.active"]`;
  await page.selectOption(list, "low");
  await saved(page);
  assert.deepEqual((await portOnDisk(def, reset)).redefines.active, {
    expr: "ActiveLevel::low",
  });
  assert.equal(await E(page, `document.querySelector('${list}').value`), "low");
  await page.selectOption(list, "");
  await saved(page);
  assert.equal((await portOnDisk(def, reset)).redefines.active, undefined);
  assert.equal(
    await E(page, `document.querySelector('${list}').selectedOptions[0].text`),
    "(unset)",
  );
  await E(page, "closePartActions()");
});
