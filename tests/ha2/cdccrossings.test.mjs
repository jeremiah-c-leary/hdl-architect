// The CDC window's [Crossings] tab (the user, 2026-12-11): every connection
// whose ends are in different clock groups, or asynchronous, is a crossing.
// A row opens its drawing below the list; its Status and Justification are
// saved as a CdcReview on the FPGA's part def. Show [To review] hides it
// once reviewed; the open crossing stays open.
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { after, before, test } from "node:test";
import { E, openPage, readModel, saved, startServer } from "./harness.mjs";

const RESET = "sys_reset_f -> CLK_RST_CTRL.RST_SYNC.rst";
const ROW = `#cdcBody tr[data-crossing="${RESET}"]`;

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The FPGA's CDC reviews as they are on disk. */
async function reviewsOnDisk() {
  const name = await E(page, "fpgaSheet()");
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === name,
    );
    if (found)
      return (found.attributes || []).filter(
        (each) => each.type === "CdcReview",
      );
  }
  return [];
}

const rowCount = () =>
  page.locator("#cdcBody tr[data-crossing]:not([hidden])").count();
const mark = () => page.locator(`${ROW} .pk-mark`).textContent();

test("the Crossings tab lists the crossings to review", async () => {
  await page.click("#cdcBtn");
  await page.click('#cdcTabs [data-tab="crossings"]');
  assert.match(await page.locator("#cdcStats").innerText(), /Crossings 8/);
  assert.match(await page.locator("#cdcTabs").innerText(), /Crossings ⚠8/);
  assert.equal(await rowCount(), 8);
  assert.match(await page.locator(ROW).innerText(), /To review/);
  await page.fill("[data-crossing-filter]", "sys_reset_f");
  assert.equal(await rowCount(), 1);
  await page.fill("[data-crossing-filter]", "");
});

test("a row opens its drawing; a review is saved and hides it", async () => {
  await page.focus(ROW);
  await page.keyboard.press("Enter");
  const detail = `[data-open-crossing="${RESET}"]`;
  await page.waitForSelector(`${detail} svg .cdc-line-data`);
  assert.match(
    await page.locator(detail).innerText(),
    /▣ a ClockDomainCrossing part/,
  );
  await page.selectOption(`[data-crossing-status="${RESET}"]`, "notNeeded");
  await saved(page);
  const [review] = await reviewsOnDisk();
  assert.deepEqual(review.redefines, {
    launch: "sys_reset_f",
    capture: "CLK_RST_CTRL.RST_SYNC.rst",
    status: { expr: "CdcStatus::notNeeded" },
  });
  assert.equal(await rowCount(), 7, "Show: To review hides it");
  assert.equal(await page.locator(detail).count(), 1, "it stays open");
  assert.match(
    await page.locator(detail).innerText(),
    /accepted without a justification/,
  );
  await page.fill(
    `[data-crossing-doc="${RESET}"]`,
    "RST_SYNC synchronizes it.",
  );
  await page.keyboard.press("Tab");
  await saved(page);
  assert.equal((await reviewsOnDisk())[0].doc, "RST_SYNC synchronizes it.");
  await page.selectOption("[data-crossing-show]", "accepted");
  assert.equal(await rowCount(), 1);
  assert.equal(await mark(), "");
});

test("To review again takes the status out", async () => {
  await page.selectOption(`[data-crossing-status="${RESET}"]`, "toReview");
  await saved(page);
  const [review] = await reviewsOnDisk();
  assert.equal(review.redefines.status, undefined);
  assert.equal(
    review.doc,
    "RST_SYNC synchronizes it.",
    "the justification stays",
  );
  await page.selectOption("[data-crossing-show]", "all");
  assert.equal(await mark(), "⚠");
  await page.click("#cdcClose");
});
