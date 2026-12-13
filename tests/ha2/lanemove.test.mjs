// Moving lifelines in the sequence (lanemove.js; the user, 2026-12-13: "I
// would like to move the Timer to the left of DAC_CTRL. Subsystems would
// have to be honored"; the order is kept per scenario, in the layout file).
// The data is fixtures/scenario_trace, walked to the end first: go →
// DEBOUNCE → SEQ → DAC_CTRL, and TIMER inside TIMING.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, HERE, openPage, saved, startServer, waitFor } from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "scenario_trace");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "DacFpga");
  await E(page, "refreshActions()");
  await E(page, "openSequence('softwareTunesTheDac')");
  await walkToTheEnd();
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const lanes = () =>
  E(
    page,
    `[...document.querySelectorAll("#seqSvg .seq-lane-name")].map((n) => n.textContent)`,
  );

/** sheets.DacFpga.sequences in the layout file. */
function keptOrder() {
  const text = readFileSync(join(server.dir, "dac.layout.json"), "utf-8");
  return JSON.parse(text).sheets.DacFpga.sequences;
}

async function settled() {
  await saved(page);
  await E(page, "refreshActions()");
}

async function pick(label) {
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the menu",
  );
  await E(
    page,
    `[...document.querySelectorAll("#menu .mi")].find((entry) => entry.textContent.startsWith(${JSON.stringify(label)})).click()`,
  );
  await settled();
}

async function atTheOpenCircle(label) {
  await page.locator("#seqSvg circle.seq-open").first().click();
  await pick(label);
}

async function walkToTheEnd() {
  await page.click('rect.comp[data-part="DAC_CTRL"]');
  await pick("Start: TuneDac");
  for (const label of ["KickTune", "Debounce", "Open TIMING", "StartTimer"])
    await atTheOpenCircle(label);
}

/** Press on `from`, move to x, let go: a real mouse drag. */
async function dragSideways(from, toX) {
  await from.scrollIntoViewIfNeeded();
  const box = await from.boundingBox();
  const y = box.y + box.height / 2;
  await page.mouse.move(box.x + 10, y);
  await page.mouse.down();
  await page.mouse.move(box.x - 20, y, { steps: 4 });
  await page.mouse.move(toX, y, { steps: 6 });
  await page.mouse.up();
  await settled();
}

const laneHeading = (lane) =>
  page.locator(`#seqSvg g.seq-lane[data-lane="${lane}"]`);

test("drag TIMING's title left of DAC_CTRL: the frame moves, TIMER with it", async () => {
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "DAC_CTRL",
    "TIMER",
    "dac_spi",
  ]);
  const dac = await laneHeading("DAC_CTRL").boundingBox();
  await dragSideways(page.locator("#seqSvg .seq-frame-title"), dac.x - 10);
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "TIMER",
    "DAC_CTRL",
    "dac_spi",
  ]);
  assert.deepEqual(keptOrder(), {
    softwareTunesTheDac: { "": ["DEBOUNCE", "SEQ", "TIMING", "DAC_CTRL"] },
  });
  assert.deepEqual(
    await E(
      page,
      `[...document.querySelectorAll("#seqSvg .seq-frame-title")].map((n) => n.firstChild.textContent)`,
    ),
    ["TIMING : TimingSubsys ▾"],
    "the drag did not fold the frame",
  );
});

test("TIMER stays in its frame: dragged far left, nothing changes", async () => {
  const debounce = await laneHeading("DEBOUNCE").boundingBox();
  await dragSideways(laneHeading("TIMING.TIMER"), debounce.x);
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "TIMER",
    "DAC_CTRL",
    "dac_spi",
  ]);
});

test("Alt+← on SEQ: one place left, and it keeps the focus", async () => {
  await laneHeading("SEQ").focus();
  await page.keyboard.press("Alt+ArrowLeft");
  await settled();
  assert.deepEqual(await lanes(), [
    "go",
    "SEQ",
    "DEBOUNCE",
    "TIMER",
    "DAC_CTRL",
    "dac_spi",
  ]);
  assert.equal(await E(page, "document.activeElement.dataset.unit"), "SEQ");
  await page.keyboard.press("Alt+ArrowRight");
  await settled();
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "TIMER",
    "DAC_CTRL",
    "dac_spi",
  ]);
});

test("folded, TIMING keeps its place", async () => {
  await page.locator("#seqSvg .seq-frame-title").click();
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "TIMING ▸",
    "DAC_CTRL",
    "dac_spi",
  ]);
  await laneHeading("TIMING").click();
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "TIMER",
    "DAC_CTRL",
    "dac_spi",
  ]);
});

test("undo puts the lanes back", async () => {
  for (let count = 0; count < 3; count++) await E(page, "undo()");
  await settled();
  assert.deepEqual(await lanes(), [
    "go",
    "DEBOUNCE",
    "SEQ",
    "DAC_CTRL",
    "TIMER",
    "dac_spi",
  ]);
});
