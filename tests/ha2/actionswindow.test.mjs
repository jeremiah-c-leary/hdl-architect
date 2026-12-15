// The Actions window and the actions banner (actionswindow.js,
// actionsbanner.js): the sheet's scenarios, filed in groups (packages in the
// sheet's own package, `<sheet>Scenarios`, in the file's package, schema
// 0.12), all from the keyboard as the walkthrough of 2026-11-29 has it. On a copy of the Wi-Fi fixture, with three new
// scenarios; its ReadTemperature is in the behaviour's file, so it is listed
// but not filed.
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

const FIXTURE = join(HERE, "fixtures", "wifi_router_estimates");
const TOP = "WifiPacketRouterFpga";
const FILE = "wifi_packet_router_fpga.json";
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, TOP);
  await E(page, "refreshActions()");
  await E(page, NAME_TEXT);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const press = (key) => page.keyboard.press(key);

/** A sheet's own package as on disk: [name, [action defs], [groups...]]. */
function outlineOnDisk(sheet = TOP) {
  const doc = readModel(server.dir, FILE);
  const own = (doc.package.packages || []).find(
    (each) => each.name === `${sheet}Scenarios`,
  );
  return { version: doc.schemaVersion, tree: own ? outline(own) : null };
}

function outline(sysmlPackage) {
  return [
    sysmlPackage.name,
    (sysmlPackage.actionDefs || []).map((definition) => definition.name),
    (sysmlPackage.packages || []).map(outline),
  ];
}

/** A row's name as shown, without its "⚠ no description" (its own test is
 * at the end). Defined in the page once it is open. */
const NAME_TEXT = `window.nameText = (row) => {
  const name = row.querySelector('.av-name').cloneNode(true);
  name.querySelectorAll('.av-undescribed').forEach((note) => note.remove());
  return name.textContent.replace(/^[▼▶]/, '');
}`;

/** The window's rows as shown: "1.0 Status and control" or "  Software arms motors". */
const shownRows = () =>
  E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')].map((row) =>
      (row.classList.contains('av-group') ? '' : '  ') +
      nameText(row))`,
  );

const selectedRow = () =>
  E(
    page,
    "document.activeElement.closest('.av-row') && nameText(document.activeElement.closest('.av-row'))",
  );

/** The row whose name is `name` gets the keyboard. */
async function selectRow(name) {
  await E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')].find((row) =>
      nameText(row) === ${JSON.stringify(name)}).click()`,
  );
  assert.equal(await selectedRow(), name);
}

async function answerPrompt(answer) {
  await E(page, `window.prompt = () => ${JSON.stringify(answer)}`);
}

async function settledTo(expected, what) {
  await saved(page);
  await waitFor(
    async () =>
      JSON.stringify(outlineOnDisk().tree) === JSON.stringify(expected),
    what,
  );
}

const PACKAGE = "WifiPacketRouterFpgaScenarios";

test("Actions… opens the window; + Action makes three scenarios, not walked", async () => {
  await E(page, "document.getElementById('scenariosModeBtn').click()");
  await E(page, "document.querySelector('.ab-actions').click()");
  for (const name of [
    "Software arms motors",
    "Software enables buzzer",
    "PPS asserts",
  ]) {
    await answerPrompt(name);
    await E(page, "document.getElementById('avAddAction').click()");
    await saved(page);
  }
  await waitFor(async () => (await shownRows()).length === 4, "four rows");
  assert.deepEqual(await shownRows(), [
    "  Software arms motors",
    "  Software enables buzzer",
    "  PPS asserts",
    "  ReadTemperature (another file)",
  ]);
  assert.match(
    await E(
      page,
      "document.querySelector('#avTree .av-action .av-status').textContent",
    ),
    /^○ not walked$/,
  );
  assert.equal(await selectedRow(), "PPS asserts", "the new one is selected");
});

test("Enter makes a group: 1.0, a package in the sheet's own package (0.12)", async () => {
  await selectRow("Software arms motors");
  await answerPrompt("Status and control");
  await press("Enter");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors", "Software_enables_buzzer", "PPS_asserts"],
      [["Status and control", [], []]],
    ],
    "the group on disk",
  );
  assert.equal(outlineOnDisk().version, "0.12");
  assert.equal(await selectedRow(), "1.0Status and control");
});

test("Alt+↓ walks the last action into the group below; Tab files the next", async () => {
  await selectRow("PPS asserts");
  await press("Alt+ArrowDown");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors", "Software_enables_buzzer"],
      [["Status and control", ["PPS_asserts"], []]],
    ],
    "PPS asserts in the group",
  );
  assert.equal(await selectedRow(), "PPS asserts", "it stays selected");
  await selectRow("Software enables buzzer");
  await press("Tab");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors"],
      [["Status and control", ["Software_enables_buzzer", "PPS_asserts"], []]],
    ],
    "the buzzer first in the group",
  );
  assert.deepEqual(await shownRows(), [
    "  Software arms motors",
    "  ReadTemperature (another file)",
    "1.0Status and control",
    "  Software enables buzzer",
    "  PPS asserts",
  ]);
});

test("Tab and Shift+Tab move a group in and out a level", async () => {
  await selectRow("1.0Status and control");
  await answerPrompt("External indicators");
  await press("Enter");
  await saved(page);
  assert.equal(await selectedRow(), "2.0External indicators");
  await press("Tab");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors"],
      [
        [
          "Status and control",
          ["Software_enables_buzzer", "PPS_asserts"],
          [["External indicators", [], []]],
        ],
      ],
    ],
    "External indicators inside",
  );
  assert.equal(await selectedRow(), "1.1External indicators");
  await press("Shift+Tab");
  await saved(page);
  assert.equal(await selectedRow(), "2.0External indicators");
  await press("Tab"); // back in, for the rest
  await saved(page);
});

test("F2 opens Properties…: a new name, and Enter saves it", async () => {
  await selectRow("Software enables buzzer");
  await press("F2");
  await waitFor(
    () => E(page, "document.querySelector('dialog.ap-dialog') !== null"),
    "the Properties window",
  );
  await press("Control+A");
  await page.keyboard.type("Software sounds the buzzer");
  await press("Enter");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors"],
      [
        [
          "Status and control",
          ["Software_sounds_the_buzzer", "PPS_asserts"],
          [["External indicators", [], []]],
        ],
      ],
    ],
    "the new name on disk",
  );
  await waitFor(
    async () => (await shownRows()).includes("  Software sounds the buzzer"),
    "the new name shown",
  );
});

test("undo takes the name back", async () => {
  await E(page, "undo()");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors"],
      [
        [
          "Status and control",
          ["Software_enables_buzzer", "PPS_asserts"],
          [["External indicators", [], []]],
        ],
      ],
    ],
    "the old name on disk",
  );
});

test("Ctrl+Enter opens an action: the banner shows its group, name and views", async () => {
  await waitFor(
    async () => (await shownRows()).includes("  PPS asserts"),
    "the rows after undo",
  );
  await selectRow("PPS asserts");
  await press("Control+Enter");
  await waitFor(
    () => E(page, "document.getElementById('actionsView').hidden"),
    "the window closed",
  );
  const banner = () =>
    E(page, "document.getElementById('modeBanner').innerText");
  assert.match(await banner(), /1\.0\s+PPS asserts\s+○ not walked/);
  assert.match(await banner(), /1 of 4 walked · ⚠ 4/);
  assert.equal(
    await E(page, "document.querySelector('.ab-view.cur').textContent"),
    "Sequence",
    "Sequence is pressed",
  );
  await E(page, "document.querySelector('.ab-view.cur').click()");
  assert.equal(
    await E(page, "document.getElementById('sequenceView').hidden"),
    true,
    "pressed again, the dock closes",
  );
  assert.match(await banner(), /PPS asserts/, "the action stays open");
  await E(page, "document.querySelector('.ab-close').click()");
  assert.match(await banner(), /No scenario open/);
});

const SUBSYSTEM = "CLKRSTCTRL"; // a second sheet, in the FPGA's file

const noteText = () => E(page, "document.getElementById('avNote').textContent");

test("a subsystem's sheet has its own groups; it may copy the FPGA's, empty", async () => {
  await E(page, `openSheet('${SUBSYSTEM}')`);
  await E(page, "openActionsWindow()");
  assert.deepEqual(await shownRows(), [], "none of the FPGA's groups here");
  assert.match(await noteText(), /This sheet has no groups yet/);
  await page.click(`#avNote [data-copy-groups="${TOP}"]`);
  await saved(page);
  await waitFor(
    async () =>
      JSON.stringify(outlineOnDisk(SUBSYSTEM).tree) ===
      JSON.stringify([
        `${SUBSYSTEM}Scenarios`,
        [],
        [["Status and control", [], [["External indicators", [], []]]]],
      ]),
    "the FPGA's groups, copied empty",
  );
  assert.deepEqual(await shownRows(), [
    "1.0Status and control",
    "1.1External indicators",
  ]);
  assert.equal(await noteText(), "", "no note once it has groups");
  await selectRow("1.0Status and control");
  await E(page, "window.confirm = () => true");
  await press("Delete");
  await saved(page);
  await waitFor(
    async () =>
      JSON.stringify(outlineOnDisk(SUBSYSTEM).tree) ===
      JSON.stringify([`${SUBSYSTEM}Scenarios`, [], []]),
    "the copy's group deleted",
  );
  assert.deepEqual(
    outlineOnDisk().tree[2].map((group) => group[0]),
    ["Status and control"],
    "the FPGA's own groups stay",
  );
  await press("Escape");
  await E(page, `openSheet('${TOP}')`);
});

test("Delete on a group deletes everything under it, after saying what", async () => {
  await E(page, "openActionsWindow()");
  await selectRow("1.0Status and control");
  await E(
    page,
    "window.confirm = (question) => { window.lastQuestion = question; return true; }",
  );
  await press("Delete");
  await settledTo(
    [PACKAGE, ["Software_arms_motors"], []],
    "the group gone, with its group and scenarios",
  );
  assert.match(
    await E(page, "window.lastQuestion"),
    /^Delete 1\.0 Status and control, its 1 group and 2 scenarios\?/,
  );
  await press("Escape");
  assert.equal(
    await E(page, "document.getElementById('actionsView').hidden"),
    true,
  );
});

// ------------------------------------------------ descriptions (SDD 4.2, slice 3)

/** The scenario row's "⚠ no description", or "" without one. */
const undescribedNote = (name) =>
  E(
    page,
    `(() => {
      const row = [...document.querySelectorAll('#avTree .av-row[data-key]')]
        .find((each) => nameText(each).trim() === ${JSON.stringify(name)});
      const note = row.querySelector('.av-undescribed');
      return note ? note.textContent : '';
    })()`,
  );

const rowTitle = (name) =>
  E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')]
      .find((each) => nameText(each).trim() === ${JSON.stringify(name)}).title`,
  );

async function describeInProperties(dialogClass, text) {
  await press("F2");
  await waitFor(
    () => E(page, `document.querySelector('dialog.${dialogClass}') !== null`),
    "the Properties window",
  );
  const fields = await tabTo("TEXTAREA");
  await page.keyboard.type(text);
  for (let back = 0; back < fields; back += 1) await press("Shift+Tab");
  assert.equal(await focusedTag(), "INPUT", "back on the Name");
  await press("Enter");
  await saved(page);
}

const focusedTag = () => E(page, "document.activeElement.tagName");

/** Tab to the next field of this tag (a scenario has Group before its
 * Description); how many presses it took. */
async function tabTo(tag) {
  for (let presses = 1; presses <= 4; presses += 1) {
    await press("Tab");
    if ((await focusedTag()) === tag) return presses;
  }
  throw new Error(`no ${tag} in the window`);
}

test("a scenario without a description says so; F2 to describe it", async () => {
  await E(page, "openActionsWindow()");
  assert.equal(
    await undescribedNote("Software arms motors"),
    " ⚠ no description",
  );
  await selectRow("Software arms motors");
  await describeInProperties(
    "ap-dialog",
    "When software arms\nThen the ESCs run",
  );
  await waitFor(
    async () => (await undescribedNote("Software arms motors")) === "",
    "the note gone",
  );
  assert.equal(
    await rowTitle("Software arms motors"),
    "When software arms\nThen the ESCs run",
    "hovering shows the description",
  );
});

test("a group's Properties… (F2) names and describes it: its package's doc", async () => {
  await answerPrompt("Status and control");
  await press("Enter");
  await settledTo(
    [PACKAGE, ["Software_arms_motors"], [["Status and control", [], []]]],
    "the group on disk",
  );
  await describeInProperties("ap-dialog", "Indicators, buzzer and arming.");
  const own = readModel(server.dir, FILE).package.packages.find(
    (each) => each.name === PACKAGE,
  );
  assert.equal(own.packages[0].doc, "Indicators, buzzer and arming.");
  await waitFor(
    async () =>
      (await rowTitle("1.0Status and control")) ===
      "Indicators, buzzer and arming.",
    "hovering the group shows its description",
  );
});

test("the group's menu says Properties… (F2)", async () => {
  await page.locator("#avTree .av-row.av-group").click({ button: "right" });
  const labels = await E(
    page,
    "[...document.querySelectorAll('#menu .mi')].map((entry) => entry.textContent)",
  );
  assert.ok(labels.includes("Properties… (F2)"), labels.join(" | "));
  await press("Escape");
});
