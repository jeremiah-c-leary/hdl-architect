// The side panel's sheet tree (the process outline, slice 1, 2026-12-19):
// each sheet under the sheets that have it as a part, a branch folds at its
// ▾, the whole section at its heading, and a click opens the sheet. The
// Library and Interfaces sections are gone.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { HERE, openPage, startServer, waitFor } from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "scenario_nested");

let server, page;
before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "DacFpga");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** Each row as "<indent level> <sheet>", in the order shown. */
async function treeRows() {
  return page.$$eval("#sheets .tree-row", (rows) =>
    rows.map(
      (row) => `${parseInt(row.style.paddingLeft) / 14} ${row.dataset.sheet}`,
    ),
  );
}

const branchToggle = (sheet) =>
  page.locator(`#sheets .tree-row[data-sheet="${sheet}"] .twisty`);

test("each sheet sits under the sheet that has it as a part", async () => {
  assert.deepEqual(await treeRows(), ["0 DacFpga", "1 SubsysA", "2 SubsysB"]);
});

test("the Library and Interfaces sections are gone", async () => {
  assert.equal(
    await page.locator("#library, #interfaces, #libFilter").count(),
    0,
  );
});

test("a branch folds and unfolds at its marker", async () => {
  assert.equal(await branchToggle("SubsysA").textContent(), "▾");
  await branchToggle("SubsysA").click();
  assert.deepEqual(await treeRows(), ["0 DacFpga", "1 SubsysA"]);
  assert.equal(await branchToggle("SubsysA").textContent(), "▸");
  await branchToggle("SubsysA").click();
  assert.deepEqual(await treeRows(), ["0 DacFpga", "1 SubsysA", "2 SubsysB"]);
});

test("a leaf sheet has no fold marker", async () => {
  assert.equal(await branchToggle("SubsysB").textContent(), "");
});

test("a click on a sheet opens it and marks it", async () => {
  await page.click('#sheets .tree-row[data-sheet="SubsysB"] .item');
  await waitFor(
    async () =>
      (await page.locator("#sheets .item.cur").textContent()) === "SubsysB",
    "SubsysB to be the open sheet",
  );
});

test("the heading folds the whole section", async () => {
  const heading = page.locator("#sheetsHeading");
  assert.match(await heading.textContent(), /^▾ Sheets/);
  await heading.click();
  assert.equal(await page.locator("#sheets").isVisible(), false);
  assert.match(await heading.textContent(), /^▸ Sheets/);
  await heading.click();
  assert.equal(await page.locator("#sheets").isVisible(), true);
});
