// The right-click menus: each opens with its entries, and the menus they lead
// to open too and stay open (the menus were split out of menus.js, and a
// menu opened from a menu no longer vanishes at once, 2026-11-27).
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, startServer } from "./harness.mjs";

let server, page;

before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** A right-click at (40, 40), as the menus are given it. */
const CLICK = "{ clientX: 40, clientY: 40, preventDefault() {} }";

async function menuText() {
  await page.waitForSelector("#menu:not([hidden])");
  return E(page, "document.getElementById('menu').innerText");
}

/** Click the menu entry that starts with `label`; it opens the next menu. */
async function choose(label) {
  await page.click(`#menu .mi:text-matches("^${label}")`);
}

/** The text of the newest submenu (menus.js opens it beside its row). */
async function submenuText() {
  await page.waitForSelector(".menu-box");
  return E(page, "[...document.querySelectorAll('.menu-box')].pop().innerText");
}

test("a part's menu: Properties, the drawing and Delete only", async () => {
  await E(page, `partMenu(${CLICK}, '${TOP}', 'temp_if')`);
  const text = await menuText();
  const entries = ["temp_if : ", "Properties…", "Flip", "Delete"];
  for (const entry of entries)
    assert.ok(text.includes(entry), `${entry} in the menu`);
  // trimmed 2026-12-07: double-click, the mouse and the Part usage tab do these
  const trimmed = [
    "Open its sheet",
    "Move one column",
    "Rename instance",
    "Change definition",
  ];
  for (const gone of trimmed)
    assert.ok(!text.includes(gone), `${gone} is not in the menu`);
  for (const moved of [
    "Kind",
    "Crossbar",
    "Description of",
    "Rename definition",
    "Estimate",
    "Add a port",
  ])
    assert.ok(
      !text.includes(moved),
      `${moved} is on the General tab, not the menu`,
    );
  await E(page, "hideMenu()");
});

test("a port's menu, and its Set interface menu", async () => {
  const def = await E(page, `partType('${TOP}', 'temp_if')`);
  const port = await E(page, `portsOfDef('${def}')[0].name`);
  await E(page, `partPortMenu(${CLICK}, '${def}', '${port}')`);
  const text = await menuText();
  for (const entry of [`${def}.${port}`, "Set interface", "Rename…"])
    assert.ok(text.includes(entry), `${entry} in the menu`);
  await choose("Set interface");
  assert.match(await submenuText(), new RegExp(`Interface of ${port}`));
  await E(page, "hideMenu()");
});

test("an edge port's menu", async () => {
  await E(page, `edgePortMenu(${CLICK}, '${TOP}', 'sys_clock')`);
  assert.match(await menuText(), new RegExp(`${TOP}\\.sys_clock`));
  await E(page, "hideMenu()");
});

test("several picked ports have their own menu", async () => {
  await E(
    page,
    `(editor.picked = [{ P: '${TOP}', port: 'sys_clock', isEdge: true }, { P: '${TOP}', port: 'jesd_refclk', isEdge: true }], edgePortMenu(${CLICK}, '${TOP}', 'sys_clock'))`,
  );
  assert.match(await menuText(), /2 ports picked/);
  await choose("Set their interface");
  assert.match(await submenuText(), /Interface of 2 ports/);
  await E(page, "(editor.picked = [], hideMenu())");
});

test("the sheet's edge and column menus, and the library menu", async () => {
  await E(page, `edgeMenu(${CLICK}, 'left')`);
  assert.match(await menuText(), /^Add a port/);
  await E(page, `columnMenu(${CLICK}, 0)`);
  const text = await menuText();
  assert.match(text, /Column 1/);
  assert.match(text, /Remove this column/);
  await choose("Add an instance of a library part");
  assert.match(await menuText(), /Add an instance of/);
  await E(page, "hideMenu()");
});

// The user, 2026-12-07: a double-click opens a subsystem's sheet; any other
// part opens its Properties window (no "Open its sheet" in the menu). A real
// mouse double-click: the first click redraws the sheet, so the second lands
// on a new box (it once did nothing for that reason).
async function doubleClickPart(part) {
  const middle = await E(
    page,
    `(() => { const box = [...document.querySelectorAll('rect.comp')].find((el) => el.textContent.startsWith('${part} :')); const r = box.getBoundingClientRect(); return { x: r.x + r.width / 2, y: r.y + r.height / 2 }; })()`,
  );
  await page.mouse.dblclick(middle.x, middle.y);
}

const partWhere = (isOrNot) =>
  E(
    page,
    `partsOf('${TOP}').find((part) => ${isOrNot}isSheet(part.type)).name`,
  );

test("double-click a leaf: its Properties window, no sheet", async () => {
  await doubleClickPart(await partWhere("!"));
  assert.equal(await E(page, "editor.sheet"), TOP);
  assert.ok(
    !(await E(page, "document.getElementById('partActionsView').hidden")),
    "the leaf's Properties window is open",
  );
  await E(page, "closePartActions()");
});

test("double-click a subsystem: its sheet", async () => {
  const subsystem = await partWhere("");
  const def = await E(page, `partType('${TOP}', '${subsystem}')`);
  await doubleClickPart(subsystem);
  assert.equal(await E(page, "editor.sheet"), def);
  await E(page, `openSheet('${TOP}')`);
});
