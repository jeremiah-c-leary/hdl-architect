// A reset's style belongs to the leaf that uses it (the user, 2026-12-20:
// "there could be a mix of asynchronous and synchronous resets depending on
// the leaves"). A leaf's reset input with none has a ⚠ on Port usages, and
// says it with a list of three: (not set), synchronous, asynchronous (a
// checkbox could not save asynchronous). A reset output takes none; a pin
// or a subsystem's reset input shows what its leaves say, read only.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, saved, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const NOT_SET = /reset style not set/;

/** [part, def]: a part on the top sheet whose def is a leaf. */
function leafPart() {
  return E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)])
      .filter(([, def]) => !isSheet(def))[0]`,
  );
}

async function addPort(def, name, type) {
  await E(
    page,
    `applyOp('add_port', { def: '${def}', name: '${name}', type: '${type}' })`,
  );
  await saved(page);
}

async function openPorts(part, def) {
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
}

const row = (port) => `#paBody tr[data-port="${port}"]`;

function markOf(port) {
  return E(
    page,
    `document.querySelector('${row(port)} .pk-mark')?.title || ''`,
  );
}

function styleList(port) {
  return `#paBody select[data-setting="${port}.synchronous"]`;
}

/** The port as the model holds it (saved: the server wrote it). */
function portInModel(def, name) {
  return E(
    page,
    `portsOfDef('${def}').find((port) => port.name === '${name}')`,
  );
}

test("a leaf's reset input: ⚠ until its Reset style list says one", async () => {
  const [part, def] = await leafPart();
  await addPort(def, "rst_taken", "ResetIn");
  await openPorts(part, def);
  assert.match(await markOf("rst_taken"), NOT_SET);
  const labels = await page
    .locator(styleList("rst_taken"))
    .evaluate((select) => [...select.options].map((option) => option.text));
  assert.deepEqual(labels, ["(not set)", "synchronous", "asynchronous"]);
  await page.selectOption(styleList("rst_taken"), "false");
  await saved(page);
  assert.equal(
    (await portInModel(def, "rst_taken")).redefines.synchronous,
    false,
  );
  assert.doesNotMatch(await markOf("rst_taken"), NOT_SET);
  await E(page, "closePartActions()");
});

test("its column is headed Reset style", async () => {
  const [part, def] = await leafPart();
  await openPorts(part, def);
  const headings = await E(
    page,
    `[...document.querySelector('${row("rst_taken")}').closest('table').querySelectorAll('th')].map((th) => th.textContent)`,
  );
  assert.ok(headings.includes("Reset style"), headings.join(","));
  await E(page, "closePartActions()");
});

test("a leaf's reset output takes no style: no list, no ⚠", async () => {
  const [part, def] = await leafPart();
  await addPort(def, "rst_made", "ResetOut");
  await openPorts(part, def);
  assert.doesNotMatch(await markOf("rst_made"), NOT_SET);
  assert.equal(await page.locator(styleList("rst_made")).count(), 0);
  await E(page, "closePartActions()");
});

test("the FPGA's reset pin shows its leaves' style, read only", async () => {
  await E(page, `openPartDef('${TOP}', 'ports')`);
  const pin = "sys_reset_f";
  assert.equal(await page.locator(styleList(pin)).count(), 0);
  assert.doesNotMatch(await markOf(pin), NOT_SET);
  const text = await E(
    page,
    `document.querySelector('${row(pin)} .pa-derived')?.textContent ?? null`,
  );
  assert.notEqual(text, null, "a read-only Reset style cell");
  await E(page, "closePartActions()");
});
