// The Actions window and the actions banner (actionswindow.js,
// actionsbanner.js): the sheet's scenarios, filed in groups (packages in the
// file's package, schema 0.12), all from the keyboard as the walkthrough of
// 2026-11-29 has it. On a copy of the Wi-Fi fixture, with three new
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
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const press = (key) => page.keyboard.press(key);

/** The file's package as on disk: [name, [action defs], [groups...]]. */
function outlineOnDisk() {
  const doc = readModel(server.dir, FILE);
  return { version: doc.schemaVersion, tree: outline(doc.package) };
}

function outline(sysmlPackage) {
  return [
    sysmlPackage.name,
    (sysmlPackage.actionDefs || []).map((definition) => definition.name),
    (sysmlPackage.packages || []).map(outline),
  ];
}

/** The window's rows as shown: "1.0 Status and control" or "  Software arms motors". */
const shownRows = () =>
  E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')].map((row) =>
      (row.classList.contains('av-group') ? '' : '  ') +
      row.querySelector('.av-name').textContent.replace(/^[▼▶]/, ''))`,
  );

const selectedRow = () =>
  E(
    page,
    "document.activeElement.closest('.av-row') && document.activeElement.closest('.av-row').querySelector('.av-name').textContent.replace(/^[▼▶]/, '')",
  );

/** The row whose name is `name` gets the keyboard. */
async function selectRow(name) {
  await E(
    page,
    `[...document.querySelectorAll('#avTree .av-row[data-key]')].find((row) =>
      row.querySelector('.av-name').textContent.replace(/^[▼▶]/, '') === ${JSON.stringify(name)}).click()`,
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

const PACKAGE = "WifiPacketRouterFpgaSys";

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

test("Enter makes a group: 1.0, a package in the file's package (0.12)", async () => {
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
    await E(page, "document.querySelector('.ab-view.cur').dataset.tab"),
    "actions",
    "Steps is pressed",
  );
  await E(
    page,
    "document.querySelector('.ab-view[data-tab=sequence]').click()",
  );
  assert.equal(
    await E(page, "document.querySelector('.ab-view.cur').dataset.tab"),
    "sequence",
  );
  await E(
    page,
    "document.querySelector('.ab-view[data-tab=sequence]').click()",
  );
  assert.equal(
    await E(page, "document.getElementById('sequenceView').hidden"),
    true,
    "pressed again, the dock closes",
  );
  assert.match(await banner(), /PPS asserts/, "the action stays open");
  await E(page, "document.querySelector('.ab-close').click()");
  assert.match(await banner(), /No scenario open/);
});

test("Delete on a group moves what it holds up a level", async () => {
  await E(page, "openActionsWindow()");
  await selectRow("1.0Status and control");
  await E(page, "window.confirm = () => true");
  await press("Delete");
  await settledTo(
    [
      PACKAGE,
      ["Software_arms_motors", "Software_enables_buzzer", "PPS_asserts"],
      [["External indicators", [], []]],
    ],
    "the group gone, its actions and group up a level",
  );
  await press("Escape");
  assert.equal(
    await E(page, "document.getElementById('actionsView').hidden"),
    true,
  );
});
