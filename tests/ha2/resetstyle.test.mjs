// A reset that starts at a leaf part's reset output (or an FPGA pin) with no
// reset style has a ⚠ on Port usages (the user, 2026-12-14: the SDD's Reset
// tree says "not set" and warns, and every SDD warning is a ⚠ in HA 2). A
// reset input of a leaf starts nothing: no ⚠.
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

async function markOf(part, def, port) {
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const title = await E(
    page,
    `document.querySelector('#paBody tr[data-port="${port}"] .pk-mark')?.title || ''`,
  );
  await E(page, "closePartActions()");
  return title;
}

test("a leaf's reset output with no reset style has a ⚠ until it says one", async () => {
  const [part, def] = await leafPart();
  await addPort(def, "rst_made", "ResetOut");
  assert.match(await markOf(part, def, "rst_made"), NOT_SET);
  await E(
    page,
    `applyOp('pair_clock', { def: '${def}', port: 'rst_made', clock: null })`,
  );
  await saved(page);
  assert.doesNotMatch(await markOf(part, def, "rst_made"), NOT_SET);
});

test("a leaf's reset input starts no reset: no ⚠", async () => {
  const [part, def] = await leafPart();
  await addPort(def, "rst_taken", "ResetIn");
  assert.doesNotMatch(await markOf(part, def, "rst_taken"), NOT_SET);
});
