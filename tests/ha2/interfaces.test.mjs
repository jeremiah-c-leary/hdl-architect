// Interfaces by family (interfaces.js) and the port and interface windows
// (portdialogs.js): Add a port ▸ family ▸ role, the New port window with the
// interface's settings and "Exclude from the HDL", Properties…, New
// interface…, and Set interface ▸. On a new design (`ha new`).
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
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

const FIXTURE = join(HERE, "fixtures", "new_design");
const TOP = "DroneFpga";
const TOP_FILE = "drone_fpga.json";
const INTERFACES_FILE = "drone_fpga_interfaces.json";
/** A right-click at (40, 40), as the menus are given it. */
const CLICK = "{ clientX: 40, clientY: 40, preventDefault() {} }";

let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

// ------------------------------------------------------------------ helpers

/** Hover the row starting with `label` in the newest open menu. */
async function hoverRow(label) {
  const boxes = await page.$$("#menu:not([hidden]), .menu-box");
  const newest = boxes[boxes.length - 1];
  const row = await newest.$(`.mi:text-matches("^${label}")`);
  await row.hover();
}

async function clickRow(label) {
  const boxes = await page.$$("#menu:not([hidden]), .menu-box");
  const newest = boxes[boxes.length - 1];
  await (await newest.$(`.mi:text-matches("^${label}")`)).click();
}

async function newestMenuText() {
  return E(page, "[...document.querySelectorAll('.menu-box')].pop().innerText");
}

async function openEdgeMenu() {
  await E(page, `edgeMenu(${CLICK}, 'left')`);
  await page.waitForSelector("#menu:not([hidden])");
}

/** The open dialog's field whose label is exactly `text`. */
function field(text) {
  return page
    .locator("dialog[open] label")
    .filter({ hasText: new RegExp(`^${text}$`) })
    .locator("input, select")
    .first();
}

async function pressDialogButton(text) {
  await page.click(`dialog[open] button:text-is("${text}")`);
}

function topPorts() {
  return readModel(server.dir, TOP_FILE).package.partDefs[0].ports || [];
}

// ------------------------------------------------------------------ the tests

test("Add a port ▸ lists the library's families, then None and New", async () => {
  await openEdgeMenu();
  assert.match(
    await E(page, "document.getElementById('menu').innerText"),
    /^Add a port/,
  );
  await hoverRow("Add a port");
  const text = await newestMenuText();
  for (const family of ["ClocksAndResets", "Discrete", "SPI", "I2C", "UART"])
    assert.ok(text.includes(family), `${family} in the menu`);
  assert.match(text, /No interface yet…/);
  assert.match(text, /New interface…/);
  assert.doesNotMatch(text, /This design/, "no design families yet");
  await hoverRow("SPI");
  const roles = await newestMenuText();
  assert.match(roles, /Spi4WireController/);
  assert.match(roles, /SPI, 4-wire/, "each role shows its description");
  await E(page, "hideMenu()");
  assert.equal(
    await E(page, "document.querySelectorAll('.menu-box').length"),
    0,
  );
});

test("Discrete ▸ BitIn: the New port window, with the settings", async () => {
  await openEdgeMenu();
  await hoverRow("Add a port");
  await hoverRow("Discrete");
  await clickRow("BitIn");
  await page.waitForSelector("dialog[open]");
  assert.equal(await field("Name").inputValue(), "discrete");
  await field("Name").fill("IMU_DRDY");
  await page
    .locator("dialog[open] label:has(select)")
    .filter({ hasText: /^active/ })
    .locator("select")
    .selectOption("high");
  await field("Description").fill("IMU data ready.");
  await pressDialogButton("Add port");
  await saved(page);
  const port = topPorts().find((each) => each.name === "IMU_DRDY");
  assert.equal(port.type, "BitIn");
  assert.deepEqual(port.redefines, {
    active: { expr: "ActiveLevel::high" },
  });
  assert.equal(port.doc, "IMU data ready.");
  assert.equal(
    await E(page, `sheetLayout('${TOP}').edge.IMU_DRDY.side`),
    "left",
  );
});

test("a taken name: Add port waits, and says why", async () => {
  await openEdgeMenu();
  await hoverRow("Add a port");
  await clickRow("No interface yet");
  await page.waitForSelector("dialog[open]");
  await field("Name").fill("IMU_DRDY");
  await pressDialogButton("Add port");
  assert.match(
    await E(
      page,
      "document.querySelector('dialog[open] .mm-dlg-problem').textContent",
    ),
    /already has a port IMU_DRDY/,
  );
  await pressDialogButton("Cancel");
});

test("Properties…: exclude from the HDL; the port is drawn dashed", async () => {
  await E(page, `edgePortMenu(${CLICK}, '${TOP}', 'IMU_DRDY')`);
  await clickRow("Properties");
  await page.waitForSelector("dialog[open]");
  await page.check("dialog[open] .pd-check input");
  await pressDialogButton("Save");
  await saved(page);
  const port = topPorts().find((each) => each.name === "IMU_DRDY");
  assert.deepEqual(port.metadata, [{ type: "ExcludeFromHdl" }]);
  assert.deepEqual(
    port.redefines,
    { active: { expr: "ActiveLevel::high" } },
    "the settings stay",
  );
  assert.ok(
    await E(page, "document.querySelector('.edge-port.excluded') !== null"),
  );
});

test("New interface…: a new family and its two roles, then the port", async () => {
  await openEdgeMenu();
  await hoverRow("Add a port");
  await clickRow("New interface");
  await page.waitForSelector("dialog[open]");
  await page.selectOption("dialog[open] select", "__new__");
  await field("Family name").fill("MotorControl");
  await field("Driving side").fill("DshotOut");
  await page.keyboard.press("Tab");
  assert.equal(await field("Other side").inputValue(), "DshotIn", "suggested");
  await field("Description").fill("DShot600 to an ESC.");
  await page.fill("dialog[open] .pd-row input >> nth=0", "sig");
  await pressDialogButton("Create");
  // the New port window opens with the new interface
  await waitFor(
    async () =>
      (await E(page, "document.querySelectorAll('dialog[open]').length")) ===
        1 &&
      (
        await E(page, "document.querySelector('dialog[open]').innerText")
      ).includes("DshotOut"),
    "the New port window",
  );
  await field("Name").fill("esc1");
  await pressDialogButton("Add port");
  await saved(page);
  assert.ok(existsSync(join(server.dir, INTERFACES_FILE)));
  const portDefs = readModel(server.dir, INTERFACES_FILE).package.portDefs;
  assert.deepEqual(
    portDefs.map((definition) => definition.name),
    ["MotorControl", "DshotOut", "DshotIn"],
  );
  assert.equal(
    topPorts().find((each) => each.name === "esc1").type,
    "DshotOut",
  );
});

test("New interface…: keyboard and defaults (+ Add focus, Boolean picker, main button)", async () => {
  await E(page, "(setTimeout(() => newInterface(null), 0), 0)");
  await page.waitForSelector("dialog[open]");
  const add = page.locator("dialog[open] button", { hasText: "+ Add" }).nth(1);
  await add.focus();
  await page.keyboard.press("Enter");
  assert.equal(
    await E(page, "document.activeElement.placeholder"),
    "setting name",
    "+ Add puts the focus in the new row's name",
  );
  const settingRow = page
    .locator("dialog[open] .pd-rows")
    .nth(1)
    .locator(".pd-row");
  await settingRow.locator("select").first().selectOption("Boolean");
  const options = await settingRow
    .locator("select")
    .nth(1)
    .locator("option")
    .allTextContents();
  assert.deepEqual(options, ["no default", "true", "false"]);
  assert.match(
    await page.getAttribute("dialog[open] button:text-is('Create')", "class"),
    /dlg-primary/,
  );
  await pressDialogButton("Cancel");
});

test("the design's families come after the divider", async () => {
  await openEdgeMenu();
  await hoverRow("Add a port");
  const text = await newestMenuText();
  assert.match(text, /This design\s+MotorControl/);
  await E(page, "hideMenu()");
});

test("Set interface ▸ on a port: family ▸ role", async () => {
  await E(page, `edgePortMenu(${CLICK}, '${TOP}', 'esc1')`);
  await hoverRow("Set interface");
  await hoverRow("I2C");
  await clickRow("I2cController");
  await saved(page);
  assert.equal(
    topPorts().find((each) => each.name === "esc1").type,
    "I2cController",
  );
});

test("undo after New interface leaves the interfaces file empty", async () => {
  // undo: the Set interface, the port, then the interface
  for (let step = 0; step < 3; step++) await E(page, "undo()");
  await saved(page);
  assert.equal(
    topPorts().find((each) => each.name === "esc1"),
    undefined,
  );
  const portDefs = readModel(server.dir, INTERFACES_FILE).package.portDefs;
  assert.deepEqual(portDefs, []);
});

test("Items of an interface…: + Item, typed in, Enter saves (on the driving role)", async () => {
  await E(page, "void (window.__items = editInterfaceItems('BitIn'))");
  await waitFor(
    () => E(page, "document.querySelector('dialog.ii-dialog') !== null"),
    "the Items window",
  );
  assert.match(
    await E(page, "document.querySelector('dialog.ii-dialog b').textContent"),
    /^Items BitOut carries/,
  );
  await E(
    page,
    "[...document.querySelectorAll('dialog.ii-dialog button')].find((b) => b.textContent === '+ Item').click()",
  );
  await page.keyboard.type("pulse");
  await page.keyboard.press("Tab");
  await page.keyboard.type("Pulse");
  await page.keyboard.press("Enter");
  await E(page, "window.__items");
  await saved(page);
  const library = readModel(server.dir, "library/port_defs.json").package;
  const bitOut = library.portDefs.find(
    (definition) => definition.name === "BitOut",
  );
  assert.deepEqual(bitOut.items, [
    { name: "pulse", direction: "out", type: "Pulse" },
  ]);
  assert.ok(library.itemDefs.some((definition) => definition.name === "Pulse"));
});
