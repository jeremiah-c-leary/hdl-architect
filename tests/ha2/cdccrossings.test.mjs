// The CDC window's [Crossings] tab (the user, 2026-12-11): every connection
// whose ends are in different clock groups, or asynchronous, is a crossing.
// A row opens its drawing below the list; its Status and Justification are
// saved as a CdcReview on the FPGA's part def. Show [To review] hides it
// once reviewed; the open crossing stays open. An asynchronous capture port
// may say how its part copes (a mitigation and its reason, set on the part
// def's Port usages; the crossing links there): every crossing into it is
// then mitigated by the part; a review overrides it.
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

const ALERT = "temp_alert -> temp_if.temp_alert";
const ALERT_ROW = `#cdcBody tr[data-crossing="${ALERT}"]`;

/** temp_if's part def, its port temp_alert (and the FPGA's pin) made asynchronous. */
async function asynchronousAlert() {
  const defName = await E(page, "partType(fpgaSheet(), 'temp_if')");
  await E(
    page,
    "applyOp('set_synchronous_to', { def: fpgaSheet(), port: 'temp_alert', clock: null })",
  );
  await saved(page);
  await E(
    page,
    `applyOp('set_synchronous_to', { def: '${defName}', port: 'temp_alert', clock: null })`,
  );
  await saved(page);
  return defName;
}

function alertMetadata(defName) {
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === defName,
    );
    if (found)
      return found.ports.find((port) => port.name === "temp_alert").metadata;
  }
  return null;
}

test("the capture part says how it copes: mitigated by the part", async () => {
  const defName = await asynchronousAlert();
  await page.click("#cdcBtn");
  await page.click('#cdcTabs [data-tab="crossings"]');
  await page.selectOption("[data-crossing-show]", "all");
  await page.click(ALERT_ROW);
  const detail = `[data-open-crossing="${ALERT}"]`;
  assert.equal(
    await page.locator(`${detail} [data-mitigation]`).count(),
    0,
    "a crossing does not change the part",
  );
  await page.click(`${detail} .cdc-arc-link`);
  await page.selectOption(
    '#paBody [data-mitigation="temp_alert"]',
    "synchronizer",
  );
  await saved(page);
  assert.match(
    await page.locator(ALERT_ROW).innerText(),
    new RegExp(`Accepted: mitigated \\(by ${defName}\\)`),
  );
  assert.equal(await page.locator(`${ALERT_ROW} .pk-mark`).textContent(), "⚠");
  await page.fill(
    '#paBody [data-mitigation-reason="temp_alert"]',
    "Two flops.",
  );
  await page.keyboard.press("Tab");
  await saved(page);
  await E(page, "closePartActions()");
  assert.match(
    await page.locator(detail).innerText(),
    /handles it \(synchronizer\): Two flops\./,
  );
  assert.deepEqual(alertMetadata(defName), [
    {
      type: "Asynchronous",
      values: {
        mitigation: { expr: "CdcMitigation::synchronizer" },
        reason: "Two flops.",
      },
    },
  ]);
  assert.equal(await page.locator(`${ALERT_ROW} .pk-mark`).textContent(), "");
});

test("a review overrides the part's mitigation; To review hands it back", async () => {
  await page.selectOption(`[data-crossing-status="${ALERT}"]`, "needsFix");
  await saved(page);
  assert.match(await page.locator(ALERT_ROW).innerText(), /Needs a fix/);
  await page.fill(`[data-crossing-doc="${ALERT}"]`, "Too short a pulse.");
  await page.keyboard.press("Tab");
  await saved(page);
  await page.selectOption(`[data-crossing-status="${ALERT}"]`, "toReview");
  await saved(page);
  assert.match(
    await page.locator(ALERT_ROW).innerText(),
    /Accepted: mitigated \(by /,
    "To review hands it back to the part",
  );
  await page.click("#cdcClose");
});

test("Port usages shows the mitigation next to (asynchronous)", async () => {
  const defName = await E(page, "partType(fpgaSheet(), 'temp_if')");
  await E(page, `openPartDef('${defName}', 'ports')`);
  const list = '#paBody [data-mitigation="temp_alert"]';
  await page.waitForSelector(list);
  assert.equal(await page.locator(list).inputValue(), "synchronizer");
  assert.equal(
    await page
      .locator('#paBody [data-mitigation-reason="temp_alert"]')
      .inputValue(),
    "Two flops.",
  );
  await E(page, "closePartActions()");
});
