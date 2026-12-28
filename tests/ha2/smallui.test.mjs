// Small UI fixes (the user, 2026-12-10): Description boxes grow to show all
// their text; Add an instance of a library part… groups part defs by level,
// and an IP's by its group folder; the sheet's menus open the sheet's own
// window (Properties of this sheet…).
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, HERE, openPage, saved, startServer } from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "ip_mode");
const TOP = "DroneFpga";
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** Right-click the middle of a column of the open sheet, with the mouse. */
async function rightClickColumn() {
  const box = await page.locator('#canvas [data-col="0"]').boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height - 20, {
    button: "right",
  });
  await page.waitForSelector("#menu:not([hidden])");
}

async function hoverEntry(label) {
  await page.hover(`.mi:text-matches("^${label}")`);
}

const newestMenu = () =>
  E(page, "[...document.querySelectorAll('.menu-box')].pop().innerText");

test("the menus offer only what the open sheet may hold: no board parts on the FPGA's sheet", async () => {
  await E(
    page,
    `applyOp('add_part_def', { top: '${TOP}', name: 'Sensor', kind: 'HwPart' })`,
  );
  await saved(page);
  await page.keyboard.press("Escape");
  await rightClickColumn();
  const menu = await E(page, "document.getElementById('menu').innerText");
  assert.match(menu, /Add Rtl…/);
  assert.doesNotMatch(menu, /Add HwPart…|Add SystemPart…|Add FpgaPart…/);
  await page.click(
    '#menu .mi:text-matches("^Add an instance of a library part")',
  );
  await page.waitForSelector("#menu:not([hidden])");
  const levels = await E(page, "document.getElementById('menu').innerText");
  // Sensor (a HW part, Design level) is left out, so Design is too
  assert.doesNotMatch(levels, /Design/);
  await page.keyboard.press("Escape");
});

test("Add an instance of a library part…: by level, an IP's by its group folder", async () => {
  const root = (await (await fetch(`${server.url}/api/ip`)).json()).roots[0]
    .folder;
  await E(
    page,
    `applyOp('create_ip', { name: 'RstSync', folder: '${root}/Clock_Domain_Crossing' })`,
  );
  await saved(page);
  await rightClickColumn();
  await page.click(
    '#menu .mi:text-matches("^Add an instance of a library part")',
  );
  await page.waitForSelector("#menu:not([hidden])");
  const levels = await E(page, "document.getElementById('menu').innerText");
  // this design has nothing else to add: an empty level is left out
  assert.equal(levels.replace(/\s+/g, " ").trim(), "Add an instance of IP ▸");
  await hoverEntry("IP");
  assert.match(await newestMenu(), /^Clock_Domain_Crossing/);
  await hoverEntry("Clock_Domain_Crossing");
  assert.match(await newestMenu(), /RstSync \(Rtl\)/);
  await E(page, "window.prompt = () => 'rst_sync'"); // its name
  await page.click('.mi:text-matches("^RstSync")');
  await saved(page);
  const types = await E(page, `partsOf('${TOP}').map((part) => part.type)`);
  assert.ok(
    types.some((type) => type.endsWith("RstSync")),
    "added",
  );
});

test("Properties of this sheet…: the sheet's own window, from its menu", async () => {
  await rightClickColumn();
  await page.click(`#menu .mi:text-is("Properties of this sheet (${TOP})…")`);
  await page.waitForSelector("#partActionsView:not([hidden])");
  assert.match(
    await E(page, "document.getElementById('paTitle').textContent"),
    new RegExp(TOP),
  );
});

test("a Description box grows to show all its text", async () => {
  const field = "#paBody textarea.pa-description";
  await page.click(field);
  const oneLine = await E(
    page,
    `document.querySelector('${field}').offsetHeight`,
  );
  await page.keyboard.type(
    "a long description that goes on and on, over more than one line of the box, " +
      "so that the box has to grow to show the whole of it to the reader",
  );
  const grown = await E(
    page,
    `document.querySelector('${field}').offsetHeight`,
  );
  assert.ok(grown > oneLine * 1.5, `${oneLine}px grew to ${grown}px`);
  const look = await E(
    page,
    `getComputedStyle(document.querySelector('${field}')).borderTopStyle`,
  );
  assert.equal(look, "solid", "it looks like a field");
  await E(page, "closePartActions()");
});
