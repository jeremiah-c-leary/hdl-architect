// A scenario built in the sequence diagram (scenarioseq.js, on the tree of
// core/scenario_tree.py, 0.17; the user, 2026-12-12: "what if we used the
// sequence diagram... imagine we are starting from nothing for the DAC
// scenario"). The data is fixtures/scenario_tree: the user's DAC tune, whose
// TuneDac waits on prepare_tune, then twice on start_tune, and forks to the
// RF front end's enable.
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

const FIXTURE = join(HERE, "fixtures", "scenario_tree");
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
const scenario = () => readModel(server.dir, "dac.json").package.actionDefs[0];
const isWide = () =>
  E(
    page,
    "document.getElementById('sequenceView').classList.contains('seq-wide')",
  );
const menuIsOpen = async () =>
  !(await E(page, "document.getElementById('menu').hidden"));
const guide = async () => (await texts("#seqSvg .seq-guide"))[0];

async function settled() {
  await saved(page);
  await E(page, "refreshActions()");
}

async function menuOpened() {
  await waitFor(menuIsOpen, "the menu");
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

/** The block diagram in sight again (⤢), then a click on the sheet's port. */
async function startAt(port) {
  if (await isWide()) await page.click("#seqWiden");
  await page.click(`rect[data-edge="${port}"]`);
  await menuOpened();
}

test("an empty scenario says where to start", async () => {
  assert.match(await guide(), /^Click a port of DacFpga on the block diagram/);
  assert.equal(await isWide(), false);
});

test("started at a later When's port, the menu at its ◌ says where the action starts", async () => {
  // The user, 2026-12-12, clicked start_tune first and read only "nothing it
  // performs comes in by this port".
  await startAt("start_tune");
  assert.equal(await isWide(), true, "the sequence takes the window");
  assert.deepEqual(await texts("#seqSvg .seq-lane-name"), [
    "start_tune",
    "DAC_CTRL",
  ]);
  assert.deepEqual(await texts("#menu .hd"), [
    "DAC_CTRL: in by start_tune",
    "TuneDac starts with a When on prepare_tune:",
    "start the walk at that port",
  ]);
  await page.keyboard.press("Escape");
  assert.equal(await menuIsOpen(), false);
  assert.ok(
    await E(page, "Boolean(dockedAction())"),
    "Escape closes the menu, not the dock",
  );
});

test("picking the action draws its whole conversation, a divider at each When", async () => {
  await startAt("prepare_tune");
  assert.deepEqual(await texts("#menu .mi"), [
    "TuneDac",
    "Define actions of DAC_CTRL…",
  ]);
  await pick("TuneDac");
  assert.deepEqual(scenario().steps, [
    { action: "tuneDac" },
    { accept: "Assert", via: "DacFpga::start_tune" },
    { accept: "Deassert", via: "DacFpga::start_tune" },
  ]);
  assert.deepEqual(await texts("#seqSvg .seq-lane-name"), [
    "prepare_tune",
    "start_tune",
    "DAC_CTRL",
    "RF",
    "dac_spi",
  ]);
  const drawn = await texts(
    "#seqSvg .seq-label, #seqSvg .seq-step-name, #seqSvg .seq-divider-text",
  );
  assert.deepEqual(drawn, [
    "Assert",
    "1 tuneDac",
    "tuneMode",
    "bandSelect",
    "frequency",
    "tuneDac waits: Assert on start_tune",
    "Assert",
    "startWrite",
    "transmitOn",
    "tuneDac waits: Deassert on start_tune",
    "Deassert",
    "stopWrite",
    "transmitOff",
  ]); // not "tuneDac waits: Assert on prepare_tune again": how a leaf ends
  assert.equal((await page.$$("circle.seq-open")).length, 2, "◌ at RF twice");
  assert.match(await guide(), /choose what RF does with it/);
});

test("Enter on a focused ◌ opens its menu (the keyboard)", async () => {
  await page.focus("circle.seq-open");
  await page.keyboard.press("Enter");
  await menuOpened();
  assert.deepEqual(await texts("#menu .hd"), ["RF: in by enable"]);
  await page.keyboard.press("Escape");
});

test("right-click the ◌ on RF: RfOn takes transmitOn, and transmitOff too", async () => {
  const circle = await page.$("circle.seq-open");
  const box = await circle.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2, {
    button: "right",
  });
  await menuOpened();
  await pick("RfOn");
  assert.deepEqual(scenario().steps[3], { action: "rfOn", after: "tuneDac" });
  assert.equal((await page.$$("circle.seq-open")).length, 0);
  assert.ok((await texts("#seqSvg .seq-step-name")).includes("2 rfOn"));
  assert.match(await guide(), /^Every arrival is taken\./);
});

test("⤢ gives the block diagram back, and takes it again", async () => {
  assert.equal(await isWide(), true);
  await page.click("#seqWiden");
  assert.equal(await isWide(), false);
  await page.click("#seqWiden");
  assert.equal(await isWide(), true);
});

// Taking back a pick (stepremoval.js; the user, 2026-12-13).

/** Right-click a step's box with the mouse. */
async function rightClickStep(step) {
  const box = await page
    .locator(`#seqSvg g.seq-step[data-step="${step}"]`)
    .boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2, {
    button: "right",
  });
  await menuOpened();
}

/** The menu's remove entry: its label, and the note naming what goes. */
const removeEntry = () =>
  E(
    page,
    `(() => {
      const row = document.querySelector("#menu .mi.danger");
      return { label: row.firstChild.textContent, note: row.querySelector(".mi-note").textContent };
    })()`,
  );

async function chooseRemove() {
  await E(page, `document.querySelector("#menu .mi.danger").click()`);
  await settled();
}

test("right-click RfOn: Remove this step and what follows; both ◌ on RF come back", async () => {
  await rightClickStep("rfOn");
  assert.deepEqual(await texts("#menu .hd"), ["rfOn"]);
  assert.deepEqual(await removeEntry(), {
    label: "Remove this step and what follows (1)",
    note: "rfOn",
  });
  await chooseRemove();
  await waitFor(
    async () => (await texts("#seqSvg circle.seq-open")).length === 2,
    "the two ◌ on RF",
  );
  assert.deepEqual(
    scenario().actions.map((each) => each.name),
    ["tuneDac"],
  );
});

test("undo brings RfOn back", async () => {
  await E(page, "undo()");
  await settled();
  await waitFor(
    async () => (await texts("#seqSvg circle.seq-open")).length === 0,
    "no ◌",
  );
  assert.deepEqual(
    scenario().actions.map((each) => each.name),
    ["tuneDac", "rfOn"],
  );
});

test("Shift+F10 on a focused step: TuneDac goes with RfOn and the sheet's accepts; the ◌ at prepare_tune stays", async () => {
  await E(
    page,
    `document.querySelector('#seqSvg g.seq-step[data-step="tuneDac"]').focus()`,
  );
  await page.keyboard.press("Shift+F10");
  await menuOpened();
  assert.deepEqual(await removeEntry(), {
    label: "Remove this step and what follows (2)",
    note: "tuneDac, rfOn",
  });
  await chooseRemove();
  assert.equal(scenario().actions, undefined);
  assert.equal(scenario().steps, undefined);
  await waitFor(
    async () => (await texts("#seqSvg circle.seq-open")).length === 1,
    "one ◌, where tuneDac was",
  );
  assert.deepEqual(await texts("#seqSvg .seq-lane-name"), [
    "prepare_tune",
    "DAC_CTRL",
  ]);
  await page.locator("#seqSvg circle.seq-open").click();
  await menuOpened();
  assert.ok((await texts("#menu .mi")).includes("TuneDac"));
  await page.keyboard.press("Escape");
});

test("undo brings TuneDac and RfOn back, with no ◌ left at prepare_tune", async () => {
  await E(page, "undo()");
  await settled();
  await waitFor(
    async () => (await texts("#seqSvg .seq-step-name")).length === 2,
    "the two steps",
  );
  assert.equal((await texts("#seqSvg circle.seq-open")).length, 0);
  assert.equal(
    await guide(),
    "Every arrival is taken. Click a sheet port on the block diagram (⤢ to see it) for another path.",
  );
});
