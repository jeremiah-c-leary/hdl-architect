// The walk on leaves' steps (walknext.js, core/action_walk.py, 0.17): a
// part whose action def has steps of its own comes in by its first When's
// port and leaves by its Thens' ports, and a pick links no items. The data
// is fixtures/walk_steps: the sheet's go, a sequencer, a DAC controller,
// the sheet's dac_spi.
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

const FIXTURE = join(HERE, "fixtures", "walk_steps");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "DacFpga");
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
const scenario = () => readModel(server.dir, "dac.json").package.actionDefs[0];

async function settled() {
  await saved(page);
  await E(page, "refreshActions()");
}

async function clickPart(part) {
  await page.click(`rect.comp[data-part="${part}"]`);
  await waitFor(
    async () => !(await E(page, "document.getElementById('menu').hidden")),
    "the part's menu",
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

test("the walk follows the steps' ports: in by the first When, out by the Thens", async () => {
  await E(page, "openSequence('softwareTunesTheDac')");
  await page.click('rect[data-edge="go"]');
  assert.match(await hint(), /^▶ SEQ: click it/);

  await clickPart("SEQ");
  assert.equal((await texts("#menu .hd"))[0], "SEQ: in by go");
  assert.deepEqual(await texts("#menu .mi"), [
    "KickTune → prepare",
    "Define actions of SEQ…",
  ]);
  await pick("KickTune → prepare");
  assert.match(await hint(), /^▶ DAC_CTRL: click it .* prepare_tune/);

  await clickPart("DAC_CTRL");
  assert.equal((await texts("#menu .hd"))[0], "DAC_CTRL: in by prepare_tune");
  await pick("TuneDac → dac_spi");
  assert.match(await hint(), /^The walk is done/);

  const walked = scenario();
  assert.deepEqual(walked.steps, [
    { action: "kickTune" },
    { action: "tuneDac" },
  ]);
  assert.equal(walked.flows, undefined, "no item links");
  assert.equal(walked.bindings, undefined, "no item links");
  assert.deepEqual(await texts("#seqSvg .seq-step-name"), [
    "1 kickTune",
    "2 tuneDac",
  ]);
});

test("the Steps table shows each hand-off it found as text, with no item to choose", async () => {
  await E(
    page,
    `[...document.querySelectorAll("button")].find((b) => b.textContent === "Steps").click()`,
  );
  await waitFor(
    async () => (await texts("#actionsTable .at-found")).length === 3,
    "the three hand-offs",
  );
  assert.deepEqual(await texts("#actionsTable .at-found"), [
    "level : Assert",
    "level : Assert",
    "write : DacSpiWrite",
  ]);
  assert.equal(
    await E(
      page,
      "document.querySelectorAll('#actionsTable tr.at-hop select').length",
    ),
    0,
  );
});
