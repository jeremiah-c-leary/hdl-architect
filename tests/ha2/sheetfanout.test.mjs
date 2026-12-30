// A walk from the sheet's own port bound to more than one part (the P1
// trial's ADC subsystem, 2026-12-29: its rst feeds every part inside). As at
// a part's port that fans out (fanoutwalk.test.mjs), the walk marks with ▶
// the parts that do something on what comes in, each with its own ◌ arrow
// in the sequence, and the user picks one. The data is
// fixtures/sheet_fan_out: rst -> LED_CTRL, LED_CTRL2 (LedOffOnReset), SPARE.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, beforeEach, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "sheet_fan_out");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "ResetWalkFpga");
});
beforeEach(async () => {
  await E(page, "refreshActions()");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const texts = (selector) =>
  E(
    page,
    `[...document.querySelectorAll(${JSON.stringify(selector)})].map((n) => n.textContent.trim())`,
  );
const hint = () => E(page, "document.getElementById('hint').textContent");
const openCircles = () =>
  E(page, `document.querySelectorAll("circle.seq-open").length`);
/** The scenario's action def, in the sheet's package of scenarios. */
const scenario = () =>
  readModel(server.dir, "sheet_fan_out_fpga.json").package.packages[0]
    .actionDefs[0];

async function menuOpened() {
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the menu",
  );
}

async function pick(label) {
  const entries = await texts("#menu .mi");
  assert.ok(entries.includes(label), entries.join(" | "));
  await E(
    page,
    `[...document.querySelectorAll("#menu .mi")].find((entry) => entry.textContent === ${JSON.stringify(label)}).click()`,
  );
  await saved(page);
  await E(page, "refreshActions()");
}

/** Open the scenario and click the sheet's rst. */
async function startAtTheResetPin() {
  await E(page, "openSequence('resetTurnsLedOff')");
  await page.click('rect[data-edge="rst"]');
}

async function undoAll() {
  while ((scenario().actions || []).length) {
    await E(page, "undo()");
    await saved(page);
  }
  await E(page, "closeSequence()");
  await E(page, "refreshActions()");
}

test("a click on a sheet port that feeds 3 parts: ▶ on the 2 that take it", async () => {
  await startAtTheResetPin();
  assert.match(await hint(), /rst feeds 3 parts; 2 do something/);
  const here = await texts("#canvas .fp-badge.fp-here");
  assert.equal(here.length, 2, here.join(" | "));
  assert.equal(await openCircles(), 2, "LED_CTRL and LED_CTRL2, not SPARE");
  await E(page, "closeSequence()");
});

test("one ◌ arrow per marked part; clicking one starts the walk there", async () => {
  await startAtTheResetPin();
  await page.locator("circle.seq-open").nth(1).click();
  await menuOpened();
  assert.equal((await texts("#menu .hd"))[0], "LED_CTRL2: in by rst");
  await pick("LedOffOnReset");
  assert.deepEqual(scenario().steps, [{ action: "ledOffOnReset" }]);
  assert.equal(await openCircles(), 0, "the other arrow goes");
  await undoAll();
});

test("a click on a marked part on the sheet starts the walk there", async () => {
  await startAtTheResetPin();
  await page.click("#seqWiden"); // the sequence narrows: the sheet shows
  await page.click('rect.comp[data-part="LED_CTRL"]');
  await menuOpened();
  assert.equal((await texts("#menu .hd"))[0], "LED_CTRL: in by rst");
  await pick("LedOffOnReset");
  assert.deepEqual(scenario().steps, [{ action: "ledOffOnReset" }]);
  await undoAll();
});
