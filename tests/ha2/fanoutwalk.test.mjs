// A walk at a port that feeds more than one part (the button LED trial's
// J3; P1, 2026-12-29): the synchronized reset feeds LED_CTRL, LED_CTRL2 and
// SPARE. The walk marks with ▶ the two that do something on the reset
// (SPARE performs nothing), each with its own ◌ arrow in the sequence, and
// the user picks one there or on the sheet. The data is fixtures/reset_fan_out: rst -> RST_SYNC
// (SyncReset) -> rst_sync -> LED_CTRL, LED_CTRL2 (LedOffOnReset), SPARE.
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

const FIXTURE = join(HERE, "fixtures", "reset_fan_out");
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
/** The scenario's action def, in the sheet's package of scenarios. */
const scenario = () =>
  readModel(server.dir, "reset_fan_out_fpga.json").package.packages[0]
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

/** Start at the reset pin and pick the synchronizer's action. */
async function walkThroughTheSynchronizer() {
  await E(page, "openSequence('resetTurnsLedOff')");
  await page.click('rect[data-edge="rst"]');
  await menuOpened();
  await pick("SyncReset");
}

/** Undo the walk's steps, back to an empty scenario. */
async function undoAll() {
  while ((scenario().actions || []).length) {
    await E(page, "undo()");
    await saved(page);
  }
  await E(page, "closeSequence()");
  await E(page, "refreshActions()");
}

test("at the fan-out, ▶ marks the parts that take the reset", async () => {
  await walkThroughTheSynchronizer();
  assert.match(await hint(), /RST_SYNC\.rst_sync feeds 3 parts/);
  assert.match(await hint(), /; 2 do something with assertion/);
  const here = await texts("#canvas .fp-badge.fp-here");
  assert.equal(here.length, 2, here.join(" | "));
  await undoAll();
});

test("one ◌ arrow per marked part; clicking one walks on", async () => {
  await walkThroughTheSynchronizer();
  const circles = await E(
    page,
    `document.querySelectorAll("circle.seq-open").length`,
  );
  assert.equal(circles, 2, "LED_CTRL and LED_CTRL2, not SPARE");
  await page.locator("circle.seq-open").nth(1).click();
  await menuOpened();
  assert.equal((await texts("#menu .hd"))[0], "LED_CTRL2: in by rst");
  await pick("LedOffOnReset");
  assert.deepEqual(scenario().steps, [
    { action: "syncReset" },
    { action: "ledOffOnReset", after: "syncReset" },
  ]);
  assert.equal(scenario().actions[1].name, "ledOffOnReset");
  assert.equal(
    await E(page, `document.querySelectorAll("circle.seq-open").length`),
    0,
    "the other arrow goes once one is walked",
  );
  await undoAll();
});

test("a click on a marked part on the sheet walks on there", async () => {
  await walkThroughTheSynchronizer();
  await page.click("#seqWiden"); // the sequence narrows: the sheet shows
  await page.click('rect.comp[data-part="LED_CTRL"]');
  await menuOpened();
  assert.equal((await texts("#menu .hd"))[0], "LED_CTRL: in by rst");
  await pick("LedOffOnReset");
  assert.deepEqual(scenario().steps, [
    { action: "syncReset" },
    { action: "ledOffOnReset", after: "syncReset" },
  ]);
  await undoAll();
});
