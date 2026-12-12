// The CDC window's [Crossings] tab (the user, 2026-12-11): every connection
// whose ends are in different clock groups, or asynchronous, is a crossing.
// A row opens its drawing below the list; its Status and Justification are
// saved as a CdcReview on the FPGA's part def. Show [To review] hides it
// once reviewed; the open crossing stays open. An asynchronous capture port
// may say how its part copes (a mitigation and its reason, set on the part
// def's Port usages; the crossing links there): a claim, never a status; its
// reason is offered as the justification (the architect always says a
// crossing is valid: the user, 2026-12-11). A ClockDomainCrossing part with
// two clocks has a crossing inside it; a part with two clocks that is not
// one is listed with a ⚠.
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
  const titles = await page
    .locator(`${detail} svg .cdc-sheet-title`)
    .allTextContents();
  assert.ok(
    titles.includes("CLK_RST_CTRL"),
    `a subsystem's box shows its part usage name only: ${titles}`,
  );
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

test("a port that says how its part copes is a claim: still To review", async () => {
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
  const row = await page.locator(ALERT_ROW).innerText();
  assert.match(row, /To review/, "only the architect accepts a crossing");
  assert.match(row, new RegExp(`synchronizer \\(by ${defName}\\)`));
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
    /handles it \(synchronizer\): "Two flops\."/,
  );
  assert.equal(
    await page.locator(`[data-crossing-doc="${ALERT}"]`).inputValue(),
    "Two flops.",
    "the claim's reason is offered as the justification",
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
});

test("the architect accepts it: the offered justification is saved", async () => {
  await page.selectOption(`[data-crossing-status="${ALERT}"]`, "mitigated");
  await saved(page);
  assert.match(
    await page.locator(ALERT_ROW).innerText(),
    /Accepted: mitigated/,
  );
  assert.equal(await page.locator(`${ALERT_ROW} .pk-mark`).textContent(), "");
  const review = (await reviewsOnDisk()).find(
    (each) => each.redefines.capture === "temp_if.temp_alert",
  );
  assert.equal(review.doc, "Two flops.");
  await page.selectOption(`[data-crossing-status="${ALERT}"]`, "toReview");
  await saved(page);
  assert.match(await page.locator(ALERT_ROW).innerText(), /To review/);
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

const INSIDE = "uart.clk -> uart.clk_b";
const INSIDE_ROW = `#cdcBody tr[data-crossing="${INSIDE}"]`;

/** uart gets a second clock, clk_b (a new FPGA clock pin): processing on clk, status_uart on clk_b. */
async function twoClockUart() {
  const top = await E(page, "fpgaSheet()");
  const steps = [
    ["add_port", { def: top, name: "clk_b", type: "ClockIn" }],
    ["add_port", { def: "Uart", name: "clk_b", type: "ClockIn" }],
    ["assign_net", { sheet: top, end: "uart.clk_b", source: "clk_b" }],
    ["set_synchronous_to", { def: "Uart", port: "processing", clock: "clk" }],
    [
      "set_synchronous_to",
      { def: "Uart", port: "status_uart", clock: "clk_b" },
    ],
  ];
  for (const [name, args] of steps) {
    await E(page, `applyOp('${name}', ${JSON.stringify(args)})`);
    await saved(page);
  }
}

test("a part with two clocks that is not a CDC part is listed with a ⚠", async () => {
  await twoClockUart();
  await page.click("#cdcBtn");
  await page.click('#cdcTabs [data-tab="crossings"]');
  const line = '[data-unmarked="uart"]';
  assert.match(
    await page.locator(line).innerText(),
    /uart \(Uart\) has ports on clk_b and clk, in different clock groups/,
  );
  assert.equal(await page.locator(INSIDE_ROW).count(), 0);
  await page.click(`${line} .cdc-arc-link`);
  await page.click("#paCrossing");
  await saved(page);
  await E(page, "closePartActions()");
  assert.equal(await page.locator(line).count(), 0, "marked: no ⚠");
});

test("a CDC part with two clocks has a crossing inside it, drawn, to review", async () => {
  await page.selectOption("[data-crossing-show]", "all");
  const row = await page.locator(INSIDE_ROW).innerText();
  assert.match(row, /To review/);
  assert.match(row, /uart\.clk \(inside\)/);
  assert.match(row, /▣ CDC part/);
  await page.click(INSIDE_ROW);
  const detail = `[data-open-crossing="${INSIDE}"]`;
  const text = await page.locator(detail).innerText();
  assert.match(text, /inside uart: clk → clk_b/);
  assert.match(text, /Ports: processing \(clk\) → status_uart \(clk_b\)/);
  const drawing = page.locator(`${detail} svg`);
  assert.match(await drawing.textContent(), /▣ uart/);
  assert.doesNotMatch(
    await drawing.textContent(),
    /uart : Uart/,
    "a part's box shows its part usage name only",
  );
  assert.equal(
    await drawing.locator(".cdc-inside-arrow").count(),
    1,
    "a dashed arrow inside the part, from its inputs to its outputs",
  );
  assert.equal(
    await drawing.locator(".cdc-line-data").count(),
    1,
    "out to the status_uart pin; processing's subsystem has no part to draw yet",
  );
  const doc = await E(page, "partDef('Uart').doc");
  assert.equal(
    await page.locator(`[data-crossing-doc="${INSIDE}"]`).inputValue(),
    doc,
    "the part's description is offered as the justification",
  );
  await page.click("#cdcClose");
});

test("a crossing into a synchronizer draws what it synchronizes to; a reset synchronizer does not", async () => {
  const defName = await E(page, "partType(fpgaSheet(), 'temp_if')");
  const steps = [
    ["set_clock_domain_crossing", { def: defName, crossing: true }],
    ["set_synchronous_to", { def: defName, port: "temp_i2c", clock: "clk" }],
  ];
  for (const [name, args] of steps) {
    await E(page, `applyOp('${name}', ${JSON.stringify(args)})`);
    await saved(page);
  }
  await page.click("#cdcBtn");
  await page.click('#cdcTabs [data-tab="crossings"]');
  await page.selectOption("[data-crossing-show]", "all");
  await page.click(ALERT_ROW);
  const detail = `[data-open-crossing="${ALERT}"]`;
  assert.match(
    await page.locator(detail).innerText(),
    /Synchronized to: .*, out on temp_i2c/,
  );
  const drawing = page.locator(`${detail} svg`);
  assert.match(await drawing.textContent(), /temp_i2c/);
  assert.equal(await drawing.locator(".cdc-inside-arrow").count(), 1);
  await page.click(ROW);
  assert.equal(
    await page
      .locator(`[data-open-crossing="${RESET}"] .cdc-inside-arrow`)
      .count(),
    0,
    "the reset tree shows where a reset goes",
  );
  await page.click("#cdcClose");
});

/** The corners of a drawn line: [{x, y}, ...] from its M, L, H and V steps. */
function cornersOf(path) {
  const corners = [];
  let at = { x: 0, y: 0 };
  for (const [, step, numbers] of path.matchAll(/([MLHV])([-\d.,]+)/g)) {
    const values = numbers.split(",").map(Number);
    if (step === "H") at = { ...at, x: values[0] };
    else if (step === "V") at = { ...at, y: values[0] };
    else at = { x: values[0], y: values[1] };
    corners.push(at);
  }
  return corners;
}

/** True when the upright piece crosses the box's top or bottom edge. */
function crossesTopOrBottom(piece, box) {
  const [first, second] = piece;
  if (first.x !== second.x) return false;
  if (first.x <= box.x || first.x >= box.x + box.width) return false;
  const low = Math.min(first.y, second.y);
  const high = Math.max(first.y, second.y);
  return [box.y, box.y + box.height].some((edge) => low < edge && high > edge);
}

/** Each line's pieces that go into or out of a box through its top or bottom. */
async function linesThroughTopOrBottom(drawing) {
  const shapes = await drawing.evaluate((element) => ({
    boxes: [...element.querySelectorAll("rect")].map((rect) => ({
      x: Number(rect.getAttribute("x")),
      y: Number(rect.getAttribute("y")),
      width: Number(rect.getAttribute("width")),
      height: Number(rect.getAttribute("height")),
    })),
    paths: [...element.querySelectorAll("path.cdc-line")].map((path) =>
      path.getAttribute("d"),
    ),
  }));
  const wrong = [];
  for (const path of shapes.paths) {
    const corners = cornersOf(path);
    const pieces = corners
      .slice(1)
      .map((corner, index) => [corners[index], corner]);
    if (
      pieces.some((piece) =>
        shapes.boxes.some((box) => crossesTopOrBottom(piece, box)),
      )
    )
      wrong.push(path);
  }
  return wrong;
}

test("lines go into and out of boxes only through their sides, and stay inside the FPGA", async () => {
  await page.click("#cdcBtn");
  await page.click('#cdcTabs [data-tab="crossings"]');
  await page.selectOption("[data-crossing-show]", "all");
  const keys = await page
    .locator("#cdcBody tr[data-crossing]")
    .evaluateAll((rows) => rows.map((row) => row.dataset.crossing));
  for (const key of keys) {
    await page.click(`#cdcBody tr[data-crossing="${key}"]`);
    const drawing = page.locator(`[data-open-crossing="${key}"] svg`);
    await drawing.waitFor();
    assert.deepEqual(await linesThroughTopOrBottom(drawing), [], key);
  }
  await page.click("#cdcClose");
});
