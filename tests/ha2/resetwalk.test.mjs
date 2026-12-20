// A scenario starts at the FPGA's reset pin (the button LED trial,
// 2026-12-20): a reset carries its assertion (#185), so the walk takes a
// click on the sheet's reset port instead of the net menu, and follows the
// reset net through a synchronizer to the part it resets. The data is
// fixtures/reset_walk: rst -> RST_SYNC (SyncReset) -> rst_sync ->
// LED_CTRL (LedOffOnReset) -> led.
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "reset_walk");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "ResetWalkFpga");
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
  readModel(server.dir, "reset_walk_fpga.json").package.packages[0]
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

test("the sequence: in by rst, through the synchronizer, to the LED", async () => {
  await E(page, "openSequence('resetTurnsLedOff')");
  await page.click('rect[data-edge="rst"]');
  await menuOpened();
  assert.equal((await texts("#menu .hd"))[0], "RST_SYNC: in by rst");
  await pick("SyncReset");
  assert.match(await hint(), /^▶ LED_CTRL/);
  await page.click("circle.seq-open");
  await menuOpened();
  await pick("LedOffOnReset");
  assert.deepEqual(scenario().steps, [
    { action: "syncReset" },
    { action: "ledOffOnReset", after: "syncReset" },
  ]);
});
