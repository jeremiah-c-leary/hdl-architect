// Tracing back in the sequence (traceback.js; slice 3, 2026-12-13). The data
// is fixtures/scenario_trace: go → DEBOUNCE → SEQ (KickTune) → DAC_CTRL's
// prepare_tune, and TIMER inside TIMING (StartTimer, which starts with a
// send) → DAC_CTRL's start_tune. The scenario starts at DAC_CTRL and traces
// back along both: two parts back to the sheet, and into a closed frame.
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

const FIXTURE = join(HERE, "fixtures", "scenario_trace");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "DacFpga");
  await E(page, "refreshActions()");
  await E(page, "openSequence('softwareTunesTheDac')");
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
const opens = async () => (await texts("#seqSvg circle.seq-open")).length;
/** A frame's title, without its tooltip (a <title> inside the text). */
const frameTitles = () =>
  E(
    page,
    `[...document.querySelectorAll("#seqSvg .seq-frame-title")].map((n) => n.firstChild.textContent.trim())`,
  );
const order = () =>
  readModel(server.dir, "dac.json").package.actionDefs[0].steps;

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

async function clickOpen(index) {
  await page.locator("#seqSvg circle.seq-open").nth(index).click();
  await menuOpened();
}

test("start at DAC_CTRL: ◌ at SEQ, and at TIMING, closed", async () => {
  await page.click('rect.comp[data-part="DAC_CTRL"]');
  await menuOpened();
  await pick("Start: TuneDac");
  assert.deepEqual(await texts("#seqSvg .seq-lane-name"), [
    "SEQ",
    "DAC_CTRL",
    "TIMING ▸",
    "dac_spi",
  ]);
  assert.equal(await opens(), 2);
  assert.equal(
    await guide(),
    "◌: something must send it. Click it (or right-click it) to choose what SEQ does that sends Assert.",
  );
});

test("◌ at SEQ: KickTune goes first, and asks who sends what it waits for", async () => {
  await clickOpen(0);
  assert.deepEqual(await texts("#menu .hd"), ["SEQ: sends Assert to tuneDac"]);
  assert.deepEqual(await texts("#menu .mi"), [
    "KickTune",
    "Define actions of SEQ…",
  ]);
  await pick("KickTune");
  assert.deepEqual(order(), [
    { action: "kickTune" },
    { action: "tuneDac", after: "kickTune" },
  ]);
  assert.deepEqual((await texts("#seqSvg .seq-lane-name")).slice(0, 3), [
    "DEBOUNCE",
    "SEQ",
    "DAC_CTRL",
  ]);
  assert.equal(await opens(), 2);
});

test("◌ at DEBOUNCE: Debounce goes first, and the sequence starts at go", async () => {
  await clickOpen(0);
  await pick("Debounce");
  assert.deepEqual(
    order().map((entry) => entry.action),
    ["debounce", "kickTune", "tuneDac"],
  );
  assert.equal((await texts("#seqSvg .seq-lane-name"))[0], "go");
  assert.equal(
    await guide(),
    "◌: it comes from inside TIMING. Click it to open TIMING and follow it back.",
  );
});

test("◌ at TIMING: open it, then StartTimer on TIMER continues tuneDac", async () => {
  await clickOpen(0);
  await pick("Open TIMING ▸ (follow it back)");
  assert.deepEqual(await frameTitles(), ["TIMING : TimingSubsys ▾"]);
  assert.ok((await texts("#seqSvg .seq-crossing-port")).includes("tick"));
  const open = page.locator("#seqSvg circle.seq-open");
  await open.scrollIntoViewIfNeeded();
  const circle = await open.boundingBox();
  await page.mouse.click(
    circle.x + circle.width / 2,
    circle.y + circle.height / 2,
    { button: "right" },
  );
  await menuOpened();
  assert.deepEqual(await texts("#menu .hd"), [
    "TIMER: sends Assert to tuneDac",
  ]);
  await pick("StartTimer");
  assert.equal(await opens(), 0);
  assert.match(await guide(), /^Every arrival is taken/);
  assert.ok((await texts("#seqSvg .seq-label")).includes("startWrite"));
});

test("removing startTimer brings the ◌ at TIMER back", async () => {
  const step = page.locator('#seqSvg g.seq-step[data-step="startTimer"]');
  await step.scrollIntoViewIfNeeded();
  const box = await step.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2, {
    button: "right",
  });
  await menuOpened();
  await E(page, `document.querySelector("#menu .mi.danger").click()`);
  await settled();
  await waitFor(async () => (await opens()) === 1, "the ◌ at TIMER");
});
