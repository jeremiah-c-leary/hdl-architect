// The Action defs tab's own items and Steps (partactiondefstab.js,
// partactionsteps.js, actionbody.js; schema 0.16): the user's DAC tune
// (2026-12-11) built as the accepted mockup has it, with real clicks, list
// choices and typing, on a small design (fixtures/dac_body: DacFpga around
// DacController, on the library's defs, with DacSpiWrite :> SpiWrite for the
// address and data), the part def window opened from the Package window.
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

/** + Item, its item def chosen: the name is selected, typed over; its values typed as hex. */
async function addItem(itemDef, name, values = {}) {
  await page.click("[data-role='TuneDac|addInternalItem']");
  await page.selectOption("[data-role='TuneDac|newInternalItemDef']", itemDef);
  await waitFor(
    async () => (await focusedRole()).startsWith("TuneDac|item|"),
    "the new item's name, with the keyboard",
  );
  await page.keyboard.type(name);
  await page.keyboard.press("Tab");
  await saved(page);
  for (const [attribute, text] of Object.entries(values)) {
    await page.fill(`[data-role='TuneDac|value|${name}|${attribute}']`, text);
    await page.keyboard.press("Tab");
    await saved(page);
  }
}

/** + When / + Then / + And: its port first, then its item, unless the port carries only one. */
async function addLine(kind, port, item) {
  await page.click(`${BLOCK} button:text-is('+ ${kind}')`);
  await page.selectOption(`[data-role='${await focusedRole()}']`, port);
  if (item) {
    await waitFor(
      async () => /\|linedraft\d+\|item$/.test(await focusedRole()),
      "the item to choose",
    );
    await page.selectOption(`[data-role='${await focusedRole()}']`, item);
  }
  await saved(page);
}

const tabText = (tab) =>
  E(page, `document.querySelector('#paTabs [data-tab=${tab}]').textContent`);

test("own items: named after the item def, typed over; values typed in hex, kept as numbers (0.16)", async () => {
  assert.equal(
    await tabText("items"),
    "Items ⚠1",
    "nothing uses DacSpiWrite yet",
  );
  await addItem("DacSpiWrite", "tuneMode", { address: "0x0F", data: "0x4" });
  await addItem("DacSpiWrite", "stopWrite", { address: "0x06", data: "0" });
  await addItem("Deassert", "transmitOff");
  const action = tuneDac();
  assert.deepEqual(action.items, [
    { name: "tuneMode", type: "DacSpiWrite", values: { address: 15, data: 4 } },
    { name: "stopWrite", type: "DacSpiWrite", values: { address: 6, data: 0 } },
    { name: "transmitOff", type: "Deassert" },
  ]);
  assert.equal(readModel(server.dir, "dac.json").schemaVersion, "0.16");
  assert.equal(
    await tabText("items"),
    "Items ✓",
    "an own item uses DacSpiWrite",
  );
  assert.equal(
    await E(
      page,
      "document.querySelector(\"[data-role='TuneDac|value|tuneMode|address']\").value",
    ),
    "0x0F",
  );
});

test("Tab goes from a row's last value to the next row's name, and stays there after the save", async () => {
  await page.click("[data-role='TuneDac|value|tuneMode|data']");
  await page.keyboard.press("End");
  await page.keyboard.press("Tab");
  assert.equal(await focusedRole(), "TuneDac|item|stopWrite");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await page.keyboard.type("0x01");
  await page.keyboard.press("Tab");
  await saved(page);
  assert.equal(await focusedRole(), "TuneDac|item|transmitOff");
  assert.deepEqual(tuneDac().items[1].values, { address: 6, data: 1 });
  await page.fill("[data-role='TuneDac|value|stopWrite|data']", "0");
  await page.keyboard.press("Tab");
  await saved(page);
});

test("a value that is no number is marked, not saved", async () => {
  await page.fill("[data-role='TuneDac|value|tuneMode|data']", "four");
  await page.keyboard.press("Tab");
  assert.equal(
    await E(
      page,
      "document.querySelector(\"[data-role='TuneDac|value|tuneMode|data']\").classList.contains('at-missing')",
    ),
    true,
  );
  assert.deepEqual(tuneDac().items[0].values, { address: 15, data: 4 });
});

test("When, Then, And, port first: the steps a loop, the And a fork; a port's only item fills in", async () => {
  await addLine("When", "prepare_tune", "Assert");
  await addLine("Then", "dac_spi", "tuneMode");
  await addLine("When", "start_tune", "Deassert");
  await addLine("Then", "dac_spi", "stopWrite");
  await addLine("And", "transmit"); // transmitOff is all transmit can send
  assert.deepEqual(tuneDac().steps, [
    {
      loop: [
        { accept: "Assert", via: "prepare_tune" },
        { send: "tuneMode", via: "dac_spi" },
        { accept: "Deassert", via: "start_tune" },
        {
          fork: [
            { send: "stopWrite", via: "dac_spi" },
            { send: "transmitOff", via: "transmit" },
          ],
        },
      ],
    },
  ]);
  assert.equal(
    await E(
      page,
      "document.querySelector('#paTabs [data-tab=actionDefs]').textContent",
    ),
    "Action defs ✓",
  );
});

test("+ And only after a Then; unticking Repeat takes the loop away", async () => {
  const andDisabled = () =>
    E(
      page,
      `document.querySelector("${BLOCK} .ps-steps .pa-add button:last-child").disabled`,
    );
  assert.equal(await andDisabled(), false, "the last line is an And");
  await page.click("[data-role='TuneDac|repeat']");
  await saved(page);
  assert.equal(tuneDac().steps.length, 4);
  assert.deepEqual(tuneDac().steps[0], {
    accept: "Assert",
    via: "prepare_tune",
  });
  await page.click("[data-role='TuneDac|repeat']");
  await saved(page);
  assert.equal(tuneDac().steps.length, 1);
});

const sends = () =>
  tuneDac().steps[0].loop.map((step) =>
    step.fork
      ? step.fork.map((branch) => branch.send)
      : step.send || step.accept,
  );

test("+ Then inserts after the current line (highlighted); Alt+↑ and ↓ move a line, the focus with it", async () => {
  const before = tuneDac().steps;
  await page.click("[data-role='TuneDac|line1|port']");
  assert.equal(
    await E(page, `document.querySelector("${BLOCK} tr.cur").dataset.line`),
    "1",
    "the line clicked is the current one",
  );
  await addLine("Then", "dac_spi", "stopWrite");
  assert.deepEqual(sends(), [
    "Assert",
    "tuneMode",
    "stopWrite",
    "Deassert",
    ["stopWrite", "transmitOff"],
  ]);
  assert.equal(await focusedRole(), "TuneDac|line2|item");
  await page.keyboard.press("Alt+ArrowUp");
  await saved(page);
  await waitFor(
    async () => (await focusedRole()) === "TuneDac|line1|item",
    "the focus to move up with the line",
  );
  assert.deepEqual(sends().slice(1, 3), ["stopWrite", "tuneMode"]);
  await page.click(`${BLOCK} tr[data-line='1'] button:text-is('↓')`);
  await saved(page);
  assert.deepEqual(sends().slice(1, 3), ["tuneMode", "stopWrite"]);
  // An And moved above its Then follows a When: it becomes a Then.
  await page.click("[data-role='TuneDac|line5|grip']");
  await page.keyboard.press("Alt+ArrowUp");
  await saved(page);
  assert.deepEqual(sends().slice(3), ["Deassert", "transmitOff", "stopWrite"]);
  await E(
    page,
    `applyOp('set_action_body', {action: 'TuneDac', steps: ${JSON.stringify(before)}})`,
  );
  await saved(page);
});

test("a Then's word swaps it to an And (a fork with the Then above) and back; no And after a When", async () => {
  // The lines: When, Then tuneMode, When, Then stopWrite, And transmitOff.
  const kindChoices = (line) =>
    E(
      page,
      `[...document.querySelector("[data-role='TuneDac|line${line}|kind']").options].map((option) => option.value)`,
    );
  assert.deepEqual(await kindChoices(1), ["then"], "a When is above");
  assert.deepEqual(await kindChoices(4), ["then", "and"]);
  await page.selectOption("[data-role='TuneDac|line4|kind']", "then");
  await saved(page);
  assert.deepEqual(sends().slice(2), ["Deassert", "stopWrite", "transmitOff"]);
  assert.equal(await focusedRole(), "TuneDac|line4|kind");
  await page.keyboard.press("a"); // the list, by keyboard
  await saved(page);
  assert.deepEqual(sends().slice(2), [
    "Deassert",
    ["stopWrite", "transmitOff"],
  ]);
});

test("a port that does not carry the item is flagged ⚠, and the tab counts it", async () => {
  // The port list offers only ports that fit; a port's interface changed
  // later leaves a misfit, as a When on dac_spi (no Assert comes in) does.
  const lines = tuneDac().steps[0].loop;
  lines[0] = { accept: "Assert", via: "dac_spi" };
  await E(
    page,
    `applyOp('set_action_body', {action: 'TuneDac', steps: ${JSON.stringify([{ loop: lines }])}})`,
  );
  await saved(page);
  await waitFor(
    async () =>
      /dac_spi carries no Assert in/.test(
        await E(
          page,
          `document.querySelector("${BLOCK} [data-line='0']").textContent`,
        ),
      ),
    "the line's ⚠",
  );
  assert.match(
    await E(
      page,
      "document.querySelector('#paTabs [data-tab=actionDefs]').textContent",
    ),
    /⚠1/,
  );
});

test("removing a Then makes the And after it a Then; removing an item removes its lines", async () => {
  await page.click(`${BLOCK} [data-line='3'] button:text-is('✕')`);
  await saved(page);
  const loop = () => tuneDac().steps[0].loop;
  assert.deepEqual(loop()[3], { send: "transmitOff", via: "transmit" });
  await E(page, "window.confirm = () => true");
  await page.click(`${BLOCK} tr[data-item='tuneMode'] button:text-is('✕')`);
  await saved(page);
  assert.deepEqual(
    loop().map((step) => step.send || step.accept),
    ["Assert", "Deassert", "transmitOff"],
  );
});

test("Copy…: a new name (its ending selected to type over), the same items and steps, performed under its name", async () => {
  const actionDefs = () =>
    readModel(server.dir, "dac.json").package.partDefs[0].actionDefs;
  const copyOf = async (name) => {
    await page.click(
      `[data-action-def='${name}'] .pa-group-heading button:text-is('Copy…')`,
    );
    await waitFor(
      async () =>
        E(page, "Boolean(document.querySelector('dialog[open] input'))"),
      "the copy dialog",
    );
  };
  const selected = () =>
    E(
      page,
      "(() => { const f = document.activeElement; return f.value.slice(f.selectionStart, f.selectionEnd); })()",
    );
  await copyOf("TuneDac");
  assert.equal(await selected(), "", "no ending: the cursor at the end");
  await page.keyboard.type("M0");
  await page.keyboard.press("Enter");
  await saved(page);
  await copyOf("TuneDacM0");
  assert.equal(await selected(), "M0");
  await page.keyboard.type("M1");
  await page.keyboard.press("Enter");
  await saved(page);
  const [original, first, second] = actionDefs();
  assert.deepEqual(
    [original.name, first.name, second.name],
    ["TuneDac", "TuneDacM0", "TuneDacM1"],
  );
  assert.deepEqual(second.steps, original.steps);
  assert.deepEqual(second.items, original.items);
  assert.deepEqual(
    readModel(server.dir, "dac.json").package.partDefs[0].performs.map(
      (perform) => perform.type,
    ),
    ["TuneDac", "TuneDacM0", "TuneDacM1"],
    "each performed under its own name",
  );
});
