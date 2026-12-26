// The memory map view (decision 14): its Map and Define tabs, the windows and
// root dialogs, and the menu entries that lead to them, on a frozen copy of
// FpgaOne (one root, ps.csr, and a crossbar with two windows).
import assert from "node:assert/strict";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  startServer,
  waitFor,
} from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "fpga_one");
const TOP = "FpgaOne";
const FPGA_FILE = "fpgas/fpga_one/fpga_one.json";
const PS_FILE = "ip/zynq_ps/zynq_ps.json";
const DIALOG = "dialog.mm-dialog";

let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const CLICK = "{ clientX: 40, clientY: 40, preventDefault() {} }";

const text = (id) => E(page, `document.getElementById('${id}').innerText`);

async function menuText() {
  await page.waitForSelector("#menu:not([hidden])");
  return E(page, "document.getElementById('menu').innerText");
}

/** The FPGA sheet's connection between two ends, from the file. */
function connection(ends) {
  const fpga = readModel(server.dir, FPGA_FILE).package.partDefs.find(
    (definition) => definition.name === TOP,
  );
  return fpga.connections.find((wire) => wire.ends.join() === ends.join());
}

async function mapShows(fragment) {
  await waitFor(
    async () => (await text("mmMap")).includes(fragment),
    `the map to show ${fragment}`,
  );
}

test("the Map tab lists the blocks in address order", async () => {
  await E(page, "openMemoryMap('map')");
  await mapShows("serial.regs");
  const shown = await text("mmMap");
  assert.match(shown, /Memory map ps: from FpgaOne\.ps\.csr, at 0x4000_0000/);
  assert.ok(shown.indexOf("csr") < shown.indexOf("serial.regs"));
  assert.match(shown, /0x4000_1000\s+serial\.regs/);
  assert.match(await text("mmNotes"), /No problems/);
});

test("the Define tab draws the tree with a window on each line", async () => {
  await E(page, "showMapTab('define')");
  const drawn = await E(page, "document.getElementById('mmSvg').textContent");
  for (const fragment of ["ps.csr", 'root "ps"', "crossbar", "serial.regs"])
    assert.ok(drawn.includes(fragment), `${fragment} in the tree`);
  assert.ok(drawn.includes("m1  0x4000_1000  4 KiB"), "m1's window label");
  const labels = await E(
    page,
    "document.querySelectorAll('.mm-label-edit').length",
  );
  assert.equal(labels, 2);
});

test("a window's label opens the crossbar's windows; Save sets it", async () => {
  await page.click(".mm-label-edit >> nth=1"); // m1
  await page.waitForSelector(DIALOG);
  const focused = await E(page, "document.activeElement.value");
  assert.equal(focused, "0x0000_1000", "m1's base has the cursor");
  await page.fill(`${DIALOG} tr:nth-child(3) input >> nth=0`, "0x2000");
  await page.click(`${DIALOG} button[value=ok]`);
  await waitFor(
    async () =>
      connection(["crossbar.m1", "serial.csr"]).attributes[0].redefines.base ===
      0x2000,
    "the window to be saved",
  );
  await E(page, "showMapTab('map')");
  await mapShows("0x4000_2000");
  assert.match(await text("mmMap"), /\(unused\)/, "the gap before it");
});

test("overlapping windows cannot be saved", async () => {
  await E(page, "(editWindows('FpgaOne', 'crossbar'), 0)");
  await page.waitForSelector(DIALOG);
  await page.fill(`${DIALOG} tr:nth-child(3) input >> nth=0`, "0x800");
  await waitFor(
    async () =>
      (
        await E(
          page,
          `document.querySelector('${DIALOG} .mm-dlg-problem').textContent`,
        )
      ).includes("overlap"),
    "the overlap to be shown",
  );
  await page.click(`${DIALOG} button[value=ok]`);
  assert.ok(
    await E(page, `Boolean(document.querySelector('${DIALOG}'))`),
    "still open",
  );
  await page.click(`${DIALOG} button[value=cancel]`);
  assert.equal(
    connection(["crossbar.m1", "serial.csr"]).attributes[0].redefines.base,
    0x2000,
  );
});

test("the root dialog renames the map and moves it", async () => {
  await E(page, "(editRoot('ZynqPs', 'csr'), 0)");
  await page.waitForSelector(DIALOG);
  await page.fill(`${DIALOG} input >> nth=0`, "cpu");
  await page.fill(`${DIALOG} input >> nth=1`, "0x8000_0000");
  await page.click(`${DIALOG} button[value=ok]`);
  await mapShows("Memory map cpu");
  const root = readModel(server.dir, PS_FILE).package.partDefs[0].ports.find(
    (port) => port.name === "csr",
  );
  assert.deepEqual(root.redefines, { map_name: "cpu", base: 0x8000_0000 });
  assert.match(await text("mmMap"), /0x8000_2000\s+serial\.regs/);
});

test("a root's port def is filed in its bus's family, not MemoryMapRoot's", async () => {
  assert.equal(await E(page, "familyOf('AxiLiteRoot')"), "MemoryMappedManager");
  assert.equal(
    await E(page, "familyOf('AxiLiteRoot')"),
    await E(page, "familyOf('AxiLite')"),
  );
});

test("the menus: a root port's values, a crossbar's windows", async () => {
  await E(page, `partPortMenu(${CLICK}, 'ZynqPs', 'csr')`);
  assert.match(await menuText(), /Memory map root \(cpu\)…/);
  await E(page, `partPortMenu(${CLICK}, 'AxiCrossbar1to2', 'm0')`);
  assert.doesNotMatch(
    await menuText(),
    /Memory map root/,
    "not on a manager port that is not a root's",
  );
  await E(page, `partPortMenu(${CLICK}, 'DeviceCsr', 'csr')`);
  assert.doesNotMatch(
    await menuText(),
    /Memory map root/,
    "not on a subordinate",
  );
  await E(page, `partMenu(${CLICK}, '${TOP}', 'crossbar')`);
  assert.match(await menuText(), /Memory map windows…/);
  await E(page, `partMenu(${CLICK}, '${TOP}', 'csr')`);
  const csrMenu = await menuText();
  assert.doesNotMatch(csrMenu, /Memory map windows/);
  assert.doesNotMatch(csrMenu, /Crossbar/, "Crossbar is on General now");
  await E(page, "hideMenu()");
  const crossbarBox = (part) =>
    E(
      page,
      `(openPartDef(partType('${TOP}', '${part}'), 'partDef'), document.getElementById('paCrossbar').checked)`,
    );
  assert.equal(await crossbarBox("crossbar"), true);
  assert.equal(await crossbarBox("csr"), false);
  await E(page, "closePartActions()");
});

test("a part def that is no longer a crossbar: the problem is listed", async () => {
  await E(page, "setCrossbar('AxiCrossbar1to2', false)");
  await waitFor(
    async () => (await text("mmNotes")).includes("is not a crossbar"),
    "the problem",
  );
  await E(page, "setCrossbar('AxiCrossbar1to2', true)");
  await waitFor(
    async () => (await text("mmNotes")).includes("No problems"),
    "no problems again",
  );
  const crossbar = readModel(
    server.dir,
    "ip/axi_crossbar/axi_crossbar.json",
  ).package.partDefs.find(
    (definition) => definition.name === "AxiCrossbar1to2",
  );
  assert.deepEqual(crossbar.specializes, ["VendorIp", "Crossbar"]);
});

test("[Bus bridge] on the part def tab says the memory map passes through it", async () => {
  await E(page, `openPartDef(partType('${TOP}', 'csr'), 'partDef')`);
  await page.waitForSelector("#paBusBridge");
  assert.equal(
    await E(page, "document.getElementById('paBusBridge').checked"),
    false,
  );
  await page.click("#paBusBridge");
  await waitFor(
    async () =>
      (await text("mmNotes")).includes("a bus bridge (DeviceCsr :> BusBridge)"),
    "the bridge's problem: it has no manager port",
  );
  await page.click("#paBusBridge");
  await waitFor(
    async () => (await text("mmNotes")).includes("No problems"),
    "no problems again",
  );
  await E(page, "closePartActions()");
});

test("a block in the Map tab goes to it on its sheet", async () => {
  await E(page, "showMapTab('map')");
  await page.click("#mmMap .mm-row:has-text('serial.regs')");
  assert.equal(await E(page, "editor.sheet"), "SerialSubsystem");
  assert.deepEqual(await E(page, "editor.sel"), { kind: "part", name: "regs" });
});

// ------------------------------------------------------------------ the mode and its banner

const BANNER = "#modeBanner";

async function bannerShows(fragment) {
  await waitFor(
    async () => (await text("modeBanner")).includes(fragment),
    `the banner to show ${fragment}`,
  );
}

const isLit = (id) =>
  E(page, `document.getElementById('${id}').classList.contains('cur')`);

test("Memory map is a mode: it closes Clocks & resets and shows its banner", async () => {
  await E(page, "openMode('clocks')");
  await page.click("#memoryMapBtn");
  assert.equal(await E(page, "editor.mode"), "memory");
  assert.equal(await isLit("memoryMapBtn"), true);
  assert.equal(await isLit("clocksModeBtn"), false);
  assert.equal(await E(page, "isMemoryMapOpen()"), true, "the view opens");
  await bannerShows("● cpu @ 0x8000_0000");
  await bannerShows("Every window set, no problems ✓");
});

test("a window missing is counted; the count opens its crossbar's windows", async () => {
  const m1 = ["crossbar.m1", "serial.csr"];
  await E(
    page,
    `applyOp('set_windows', {sheet: '${TOP}', windows: [{ends: ${JSON.stringify(m1)}}]})`,
  );
  await bannerShows("1 window missing");
  await page.click(`${BANNER} button.mb-count`);
  await page.waitForSelector(DIALOG);
  assert.equal(await E(page, "document.activeElement.value"), "", "m1's base");
  await page.fill(`${DIALOG} tr:nth-child(3) input >> nth=0`, "0x2000");
  await page.fill(`${DIALOG} tr:nth-child(3) input >> nth=1`, "4K");
  await page.click(`${DIALOG} button[value=ok]`);
  await bannerShows("Every window set, no problems ✓");
  assert.equal(await E(page, "shownTabName()"), "define");
});

test("Roots ▾ lists each root under its part, and the root port defs", async () => {
  await page.click(`${BANNER} .mb-roots`);
  await page.waitForSelector("dialog.mb-roots-dialog");
  const listed = await E(
    page,
    "document.querySelector('dialog.mb-roots-dialog').innerText",
  );
  assert.match(listed, /^ps$/m, "the part, as a heading");
  assert.match(listed, /csr\s+cpu\s+@ 0x8000_0000/);
  assert.match(listed, /Root port defs: AxiLiteRoot/);
  assert.match(listed, /Memory-mapped buses: AxiLite$/m);
  await page.keyboard.press("Enter");
  await waitFor(
    async () =>
      !(await E(
        page,
        "Boolean(document.querySelector('dialog.mb-roots-dialog'))",
      )),
    "the list to close",
  );
  await bannerShows("● cpu");
});

test("Map and Define open the view; pressed again they close it; ✕ leaves the mode", async () => {
  await page.click(`${BANNER} .mb-tab:has-text('Map')`);
  assert.equal(await E(page, "shownTabName()"), "map");
  assert.equal(await E(page, "isMemoryMapOpen()"), true);
  await page.click(`${BANNER} .mb-tab.cur`);
  assert.equal(await E(page, "isMemoryMapOpen()"), false);
  await page.click(`${BANNER} .ab-close`);
  assert.equal(await E(page, "editor.mode"), null);
  assert.equal(await isLit("memoryMapBtn"), false);
  assert.equal(await text("modeBanner"), "");
});

test("on the Map tab, right-click a block for its window, a crossbar for all", async () => {
  await E(page, "openMemoryMap('map')");
  await mapShows("serial.regs");
  await page.click("#mmMap .mm-row:has-text('serial.regs')", {
    button: "right",
  });
  assert.match(
    await menuText(),
    /Window \(crossbar\.m1: 0x8000_2000, 4 KiB\)…/,
  );
  await page.click("#menu >> text=/^Window \\(/");
  await page.waitForSelector(DIALOG);
  assert.equal(
    await E(page, "document.activeElement.value"),
    "0x0000_2000",
    "m1's base has the cursor",
  );
  await page.click(`${DIALOG} button[value=cancel]`);
  await page.click("#mmMap .mm-row:has-text('crossbar')", { button: "right" });
  assert.match(
    await menuText(),
    /Memory map windows… \(all of this crossbar's\)/,
  );
  await page.click("#mmMap .mm-heading", { button: "right" });
  assert.match(await menuText(), /Memory map root…/);
  await E(page, "hideMenu()");
});
