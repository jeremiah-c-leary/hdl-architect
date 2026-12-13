// A scenario down and up the hierarchy in the sequence diagram
// (scenarioframes.js; the user, 2026-12-13: "That way I can see the sequence
// diagram going down and up the hierarchy"). The data is
// fixtures/scenario_nested: go → SYNC → A (DAC_CTRL → B (DAC_SPI) → RF).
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

const FIXTURE = join(HERE, "fixtures", "scenario_nested");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "DacFpga");
  await E(page, "refreshActions()");
  await E(page, "openSequence('goToRf')");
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
const guide = async () => (await texts("#seqSvg .seq-guide"))[0];
const laneNames = () => texts("#seqSvg .seq-lane-name");
/** A frame's title, without its tooltip (a <title> inside the text). */
const frameTitles = () =>
  E(
    page,
    `[...document.querySelectorAll("#seqSvg .seq-frame-title")].map((n) => n.firstChild.textContent.trim())`,
  );
const opens = async () => (await texts("#seqSvg circle.seq-open")).length;
const allocations = () =>
  readModel(server.dir, "dac.json")
    .package.partDefs.find((def) => def.name === "DacFpga")
    .allocations.map((each) => each.to);

async function settled() {
  await saved(page);
  await E(page, "refreshActions()");
}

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
  await settled();
}

/** A real click on the one ◌. */
async function clickOpen() {
  await page.locator("#seqSvg circle.seq-open").click();
  await menuOpened();
}

async function clickCentre(selector) {
  const box = await page.locator(selector).boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

test("go, then Synchronize: what SYNC sends goes into A, closed", async () => {
  await page.click('rect[data-edge="go"]');
  await menuOpened();
  await pick("Synchronize");
  assert.deepEqual(await laneNames(), ["go", "SYNC", "A ▸"]);
  assert.equal(
    await guide(),
    "◌: it goes into A. Click it to open A and follow it inside.",
  );
});

test("◌ at A: Open A ▸ shows the frame, and ◌ at DAC_CTRL inside it", async () => {
  await clickOpen();
  assert.deepEqual(await texts("#menu .mi"), ["Open A ▸ (follow it inside)"]);
  await pick("Open A ▸ (follow it inside)");
  assert.deepEqual(await frameTitles(), ["A : SubsysA ▾"]);
  assert.deepEqual(await laneNames(), ["go", "SYNC", "DAC_CTRL"]);
  assert.deepEqual(await texts("#seqSvg .seq-crossing-port"), ["start"]);
  assert.equal(await opens(), 1);
});

test("down into B and back up to RF", async () => {
  await clickOpen();
  await pick("TuneDac");
  await clickOpen();
  await pick("Open B ▸ (follow it inside)");
  await clickOpen();
  await pick("SendSpiWrite");
  await clickOpen();
  await pick("ConfigureRf");
  assert.deepEqual(await frameTitles(), ["A : SubsysA ▾", "B : SubsysB ▾"]);
  assert.deepEqual(await laneNames(), [
    "go",
    "SYNC",
    "DAC_CTRL",
    "DAC_SPI",
    "RF",
  ]);
  assert.deepEqual(await texts("#seqSvg .seq-crossing-port"), [
    "start",
    "cmd",
    "spi",
  ]);
  assert.match(await guide(), /^Every arrival is taken/);
  assert.deepEqual(allocations(), [
    "SYNC.synchronize",
    "A.DAC_CTRL.tuneDac",
    "A.B.DAC_SPI.sendSpiWrite",
    "A.RF.configureRf",
  ]);
});

test("a click on B's title folds it: one lifeline, its step hidden", async () => {
  await clickCentre('#seqSvg g.seq-frame[data-frame="A.B"] .seq-frame-title');
  assert.deepEqual(await frameTitles(), ["A : SubsysA ▾"]);
  assert.deepEqual(await laneNames(), ["go", "SYNC", "DAC_CTRL", "B ▸", "RF"]);
  assert.ok(
    (await texts("#seqSvg .seq-lane-def")).includes("SubsysB · 1 step inside"),
  );
  assert.deepEqual(await texts("#seqSvg .seq-step-name"), [
    "1 synchronize",
    "2 tuneDac",
    "4 configureRf",
  ]);
});

test("Enter on B's heading opens it again", async () => {
  await E(
    page,
    `document.querySelector('#seqSvg g.seq-lane[data-lane="A.B"]').focus()`,
  );
  await page.keyboard.press("Enter");
  await waitFor(async () => (await frameTitles()).length === 2, "B open again");
});

test("A folded: everything after SYNC is inside it", async () => {
  await clickCentre('#seqSvg g.seq-frame[data-frame="A"] .seq-frame-title');
  assert.deepEqual(await laneNames(), ["go", "SYNC", "A ▸"]);
  assert.ok(
    (await texts("#seqSvg .seq-lane-def")).includes("SubsysA · 3 steps inside"),
  );
  assert.deepEqual(await texts("#seqSvg .seq-label"), ["Assert", "synced"]);
  await clickCentre('#seqSvg g.seq-lane[data-lane="A"]');
  await waitFor(async () => (await frameTitles()).length === 2, "A open");
});

test("remove sendSpiWrite: RF goes with it; ◌ at DAC_SPI inside B", async () => {
  const box = await page
    .locator('#seqSvg g.seq-step[data-step="sendSpiWrite"]')
    .boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2, {
    button: "right",
  });
  await menuOpened();
  assert.equal(
    await E(page, `document.querySelector("#menu .mi-note").textContent`),
    "sendSpiWrite, configureRf",
  );
  await E(page, `document.querySelector("#menu .mi.danger").click()`);
  await settled();
  await waitFor(async () => (await opens()) === 1, "one ◌");
  assert.deepEqual(allocations(), ["SYNC.synchronize", "A.DAC_CTRL.tuneDac"]);
  assert.deepEqual(await frameTitles(), ["A : SubsysA ▾", "B : SubsysB ▾"]);
});
