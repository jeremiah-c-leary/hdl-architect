// A scenario's Gherkin rows in its Properties… window (gherkinrows.js;
// docs/scenario-gherkin.md), all from the keyboard as the walkthrough has
// it. The fixture: an FPGA with a button in and an LED out, a processor
// system (a hard block) with an AXI manager port and an interrupt input,
// and one scenario, not yet described.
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

const FIXTURE = join(HERE, "fixtures", "gherkin");
const TOP = "GherkinFpga";
const FILE = "sysml/gherkin_fpga.json";
const SCENARIO = "Button lights LED";
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const press = (key) => page.keyboard.press(key);
const type = (text) => page.keyboard.type(text);

/** The scenario's rows on disk: "Keyword context: statement". */
function rowsOnDisk() {
  const doc = readModel(server.dir, FILE);
  const found = [];
  const walk = (pkg) => {
    for (const each of pkg.actionDefs || [])
      if (each.name === "Button_lights_LED") found.push(each);
    for (const inner of pkg.packages || []) walk(inner);
  };
  walk(doc.package);
  return (found[0].metadata || []).map(rowText);
}

function rowText(applied) {
  const values = applied.values;
  const keyword = values.keyword.expr.split("::").pop();
  const context = "context" in values ? ` [${values.context}]` : "";
  return `${keyword}${context}: ${values.statement}`;
}

async function openProperties() {
  await E(page, "openActionsWindow()");
  await E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')]
      .find((row) => row.textContent.includes(${JSON.stringify(SCENARIO)}))
      .click()`,
  );
  await press("F2");
  await waitFor(
    () => E(page, "document.querySelector('dialog.ap-dialog') !== null"),
    "the Properties window",
  );
}

const focused = () => E(page, "document.activeElement.className.split(' ')[0]");

/** Tab until a field of this class has the keyboard. */
async function tabTo(className) {
  for (let presses = 0; presses < 8; presses += 1) {
    if ((await focused()) === className) return;
    await press("Tab");
  }
  throw new Error(`no ${className} reached by Tab`);
}

const contextLists = () =>
  E(
    page,
    `[...document.querySelectorAll('.gk-context')].map((list) =>
      [...list.options].map((option) => option.text))`,
  );

/** Press a [+ …] button with the mouse, as a user would. */
async function add(keyword) {
  const button = page.locator(".gk-add-button", { hasText: `+ ${keyword}` });
  await button.click();
}

async function savedTo(expected, what) {
  await saved(page);
  await waitFor(
    async () => JSON.stringify(rowsOnDisk()) === JSON.stringify(expected),
    what,
  );
}

test("a new scenario's Gherkin starts with one empty Given; Tab reaches it", async () => {
  await openProperties();
  assert.deepEqual(
    await E(
      page,
      "[...document.querySelectorAll('.gk-keyword')].map((k) => k.textContent)",
    ),
    ["Given"],
  );
  await tabTo("gk-statement");
  await type("The FPGA is out of reset");
});

test("[+ When] offers the ports a stimulus arrives by; Enter goes on to the statement", async () => {
  await add("When");
  assert.equal(await focused(), "gk-context", "the keyboard is in its list");
  assert.ok(
    await E(page, "document.activeElement.classList.contains('gk-unset')"),
    "◌ until a port is chosen",
  );
  assert.deepEqual((await contextLists())[0], [
    "◌ choose…",
    "BUTTON",
    "PS.M_AXI",
    "GherkinFpga (internal)",
  ]);
  await type("BUTTON");
  await press("Enter");
  assert.equal(
    await focused(),
    "gk-statement",
    "Enter did not close the window",
  );
  await type("The user presses the button");
});

test("[+ Then] offers where a result is seen, the hard block's turned round", async () => {
  await add("Then");
  assert.deepEqual((await contextLists())[1], [
    "◌ choose…",
    "LED",
    "PS.M_AXI",
    "PS.IRQ",
    "GherkinFpga (internal)",
  ]);
  await type("LED");
  await press("Enter");
  await type("The FPGA lights the LED");
});

test("[+ And] under the Then: the FPGA itself; OK saves the rows in order", async () => {
  await add("And");
  await type("G"); // GherkinFpga (internal)
  await press("Enter");
  await type("The press count goes up");
  await press("Enter"); // in a statement, Enter is OK
  await savedTo(
    [
      "Given: The FPGA is out of reset",
      "When [BUTTON]: The user presses the button",
      "Then [LED]: The FPGA lights the LED",
      "And []: The press count goes up",
    ],
    "the rows on disk",
  );
});

test("Alt+↑ moves a row, Ctrl+Delete deletes one; undo takes it back", async () => {
  await openProperties();
  await page.locator('.gk-statement[data-row="3"]').click();
  await press("Alt+ArrowUp");
  assert.equal(
    await E(page, "document.activeElement.dataset.row"),
    "2",
    "the keyboard moves with the row",
  );
  await page.locator('.gk-statement[data-row="0"]').click();
  await press("Control+Delete");
  await page.locator(".ap-dialog button.dlg-primary").click();
  await savedTo(
    [
      "When [BUTTON]: The user presses the button",
      "And []: The press count goes up",
      "Then [LED]: The FPGA lights the LED",
    ],
    "the moved and deleted rows on disk",
  );
  await E(page, "undo()");
  await savedTo(
    [
      "Given: The FPGA is out of reset",
      "When [BUTTON]: The user presses the button",
      "Then [LED]: The FPGA lights the LED",
      "And []: The press count goes up",
    ],
    "the rows back",
  );
});

const countsShown = () =>
  E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')]
      .find((row) => row.textContent.includes(${JSON.stringify(SCENARIO)}))
      .querySelector('.av-gherkin').textContent`,
  );

test("the scenario's row counts its rows, and ◌ for a port not chosen yet", async () => {
  await E(page, "openActionsWindow()");
  await waitFor(
    async () => (await countsShown()) === "Given 1 · When 1 · Then 1 · And 1",
    "the counts in the Scenarios window",
  );
  await openProperties();
  await add("When");
  await press("Tab"); // leave the list at ◌
  await type("A second press");
  await page.locator(".ap-dialog button.dlg-primary").click();
  await saved(page);
  await waitFor(
    async () =>
      (await countsShown()) === "Given 1 · When 2 · Then 1 · And 1 · ◌ 1",
    "◌ counted",
  );
});
