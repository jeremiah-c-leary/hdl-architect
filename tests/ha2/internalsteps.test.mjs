// Internal steps in the Steps section (schema 0.22; the user, 2026-12-29):
// a Then's or an And's port list ends with (internal); its item becomes a
// text field, and the text is the step (`{"doc": text}` in the file). By
// keyboard, as the user fills windows: choose (internal), type, Enter saves
// and adds another line of the same kind. On fixtures/dac_body.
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

const FIXTURE = join(HERE, "fixtures", "dac_body");
const DAC = "DacController";
const BLOCK = "[data-action-def='TuneDac']";
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, "DacFpga");
  await page.click("#packageBtn");
  await page.click(`#packageView button:text-is('${DAC}')`);
  await page.click("#packageView button:text-is('Open…')");
  await page.click("#paTabs [data-tab=actionDefs]");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const tuneDac = () =>
  readModel(server.dir, "dac.json").package.partDefs[0].actionDefs[0];

const focusedRole = () => E(page, "document.activeElement.dataset.role || ''");

async function focusedIs(pattern, what) {
  await waitFor(async () => pattern.test(await focusedRole()), what);
}

/** + When, its port and item: the line the internal steps follow. */
async function addWhen() {
  await page.click(`${BLOCK} button:text-is('+ When')`);
  await page.selectOption(
    `[data-role='${await focusedRole()}']`,
    "prepare_tune",
  );
  await focusedIs(/\|linedraft\d+\|item$/, "the When's item");
  await page.selectOption(`[data-role='${await focusedRole()}']`, "Assert");
  await saved(page);
}

test("(internal), typed, Enter: an internal step, and a new Then to fill", async () => {
  await addWhen();
  await page.click(`${BLOCK} button:text-is('+ Then')`);
  await focusedIs(/\|linedraft\d+\|port$/, "the new Then's port");
  await page.selectOption(`[data-role='${await focusedRole()}']`, "(internal)");
  await focusedIs(/\|linedraft\d+\|item$/, "the text field, with the keyboard");
  await page.keyboard.type("count the tunes");
  await page.keyboard.press("Enter");
  await saved(page);
  assert.deepEqual(tuneDac().steps, [
    {
      loop: [
        { accept: "Assert", via: "prepare_tune" },
        { doc: "count the tunes" },
      ],
    },
  ]);
  assert.equal(readModel(server.dir, "dac.json").schemaVersion, "0.22");
  await focusedIs(/\|linedraft\d+\|port$/, "a new Then's port after Enter");
});

test("an And that is internal too makes a fork with the Then", async () => {
  await page.selectOption(`[data-role='${await focusedRole()}']`, "(internal)");
  await focusedIs(/\|linedraft\d+\|item$/, "the text field");
  const kind = (await focusedRole()).replace(/item$/, "kind");
  await page.selectOption(`[data-role='${kind}']`, "and");
  await page.click(`[data-role='${kind.replace(/kind$/, "item")}']`);
  await page.keyboard.type("light the tune LED");
  await page.keyboard.press("Tab");
  await saved(page);
  assert.deepEqual(tuneDac().steps[0].loop[1], {
    fork: [{ doc: "count the tunes" }, { doc: "light the tune LED" }],
  });
});

test("the text is edited in place", async () => {
  const field = `${BLOCK} input.ps-text >> nth=0`;
  await page.fill(field, "count every tune");
  await page.keyboard.press("Tab");
  await saved(page);
  assert.deepEqual(tuneDac().steps[0].loop[1].fork[0], {
    doc: "count every tune",
  });
});
