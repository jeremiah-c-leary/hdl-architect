// A When line's item list is narrowed by its port, and only by that port
// (the button LED trial, 2026-12-20): a part whose BitIn carries Level and
// whose reset input carries Assert and Deassert offered nothing for the
// reset, because Assert was hidden under Level (carried by the BitIn) and
// Level then dropped as not on the reset port.
import assert from "node:assert/strict";
import { copyFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, HERE, openPage, saved, startServer, waitFor } from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "dac_body");
const LIBRARY = join(HERE, "..", "..", "src", "hdl_architect", "library");
const DAC = "DacController";
const BLOCK = "[data-action-def='TuneDac']";
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  // the library whose ResetOut carries assertion and deassertion
  copyFileSync(
    join(LIBRARY, "port_defs.json"),
    join(server.dir, "library", "port_defs.json"),
  );
  page = await openPage(server.url, "DacFpga");
  await E(
    page,
    `applyOp('add_port', { def: '${DAC}', name: 'rst', type: 'ResetIn' })`,
  );
  await saved(page);
  await E(page, `openPartDef('${DAC}', 'actionDefs')`);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const focusedRole = () => E(page, "document.activeElement.dataset.role || ''");

async function whenOn(port) {
  await page.click(`${BLOCK} button:text-is('+ When')`);
  await page.selectOption(`[data-role='${await focusedRole()}']`, port);
  await waitFor(
    async () => /\|linedraft\d+\|item$/.test(await focusedRole()),
    "the item to choose",
  );
  return E(
    page,
    `[...document.activeElement.options].map((option) => option.value).filter(Boolean)`,
  );
}

test("When rst: its Assert and Deassert, though a BitIn carries Level", async () => {
  const items = await whenOn("rst");
  assert.ok(items.includes("Assert"), items.join(","));
  assert.ok(items.includes("Deassert"), items.join(","));
  assert.ok(!items.includes("Level"), "rst carries no Level");
});

test("When prepare_tune: Level, with Assert and Deassert under it", async () => {
  const port = "[data-role='TuneDac|linedraft0|port']";
  await page.selectOption(port, "prepare_tune");
  const items = await E(
    page,
    `[...document.querySelector("[data-role='TuneDac|linedraft0|item']").options].map((option) => option.value).filter(Boolean)`,
  );
  assert.ok(items.includes("Level"), items.join(","));
  assert.ok(items.includes("Assert"), items.join(","));
});
