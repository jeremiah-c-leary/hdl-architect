// A fan-out that goes on into a subsystem (the P1 trial's ADC, 2026-12-29:
// its rst feeds every part inside). fixtures/subsystem_fan_out is
// reset_fan_out with LED_CTRL and LED_CTRL2 moved into the subsystem LEDS.
// With LEDS closed, its lifeline has one ◌ (open it to follow inside); open,
// each part inside has its own.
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

const FIXTURE = join(HERE, "fixtures", "subsystem_fan_out");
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
  readModel(server.dir, "subsystem_fan_out_fpga.json").package.packages[0]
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

const openCircles = () =>
  E(page, `document.querySelectorAll("circle.seq-open").length`);

test("closed, the subsystem has one ◌; open, each part inside has one", async () => {
  await walkThroughTheSynchronizer();
  assert.match(await hint(), /RST_SYNC\.rst_sync feeds 3 parts/);
  assert.equal(await openCircles(), 1, "LEDS, closed");
  await page.locator("circle.seq-open").first().click();
  await menuOpened();
  const entries = await texts("#menu .mi");
  const open = entries.find((entry) => entry.startsWith("Open LEDS"));
  assert.ok(open, entries.join(" | "));
  await E(
    page,
    `[...document.querySelectorAll("#menu .mi")].find((entry) => entry.textContent.startsWith("Open LEDS")).click()`,
  );
  await waitFor(async () => (await openCircles()) === 2, "two ◌ inside LEDS");
  await page.locator("circle.seq-open").nth(1).click();
  await menuOpened();
  assert.equal((await texts("#menu .hd"))[0], "LEDS.LED_CTRL2: in by rst");
  await pick("LedOffOnReset");
  assert.deepEqual(scenario().steps, [
    { action: "syncReset" },
    { action: "ledOffOnReset", after: "syncReset" },
  ]);
  await undoAll();
});
