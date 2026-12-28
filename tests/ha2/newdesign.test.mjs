// The Start box (newdesign.js): HA 2 on a folder with no model offers to
// start a new design, and Create writes it (core.new_design) and opens it.
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  openPage,
  saved,
  startServer,
  status,
  waitFor,
} from "./harness.mjs";

let emptyFolder;
let server;
before(async () => {
  emptyFolder = mkdtempSync(join(tmpdir(), "ha2-new-"));
  server = await startServer(emptyFolder);
});
after(async () => {
  await server.stop();
  rmSync(emptyFolder, { recursive: true, force: true });
});

const startBoxShown = (page) =>
  E(page, "!document.getElementById('startBox').hidden");

test("an empty folder: the Start box replaces the sheet", async () => {
  const page = await openPage(server.url, "");
  await waitFor(() => startBoxShown(page), "the Start box");
  const devices = await E(
    page,
    "[...document.getElementById('ndDevice').options].map((o) => o.value)",
  );
  assert.equal(devices[0], "", "the first choice is 'set it later'");
  assert.ok(devices.includes("XCZU3EG"));
  const text = await E(page, "document.getElementById('startBox').innerText");
  assert.match(text, /This folder has no model yet/);
  assert.match(text, /ha\.toml/);
  assert.match(text, /library\/ \(4 files\)/);
  assert.equal(
    await E(page, "document.getElementById('canvas').style.display"),
    "none",
  );
  assert.deepEqual(page.errors, []);
});

test("a name that is not a name: Create says so and writes nothing", async () => {
  const page = await openPage(server.url, "");
  await waitFor(() => startBoxShown(page), "the Start box");
  await page.fill("#ndName", "2fast");
  await page.click("#ndCreate");
  const problem = await E(
    page,
    "document.querySelector('.nd-problem').textContent",
  );
  assert.match(problem, /a letter, then letters, digits/);
  assert.equal(existsSync(join(server.dir, "ha.toml")), false);
});

test("Create writes the design and opens the system sheet", async () => {
  const page = await openPage(server.url, "");
  await waitFor(() => startBoxShown(page), "the Start box");
  await page.fill("#ndName", "DroneGncFpga");
  await page.selectOption("#ndDevice", "XCZU3EG");
  await Promise.all([
    page.waitForEvent("load"),
    page.press("#ndName", "Enter"),
  ]);
  await waitFor(async () => (await status(page)) === "ready", "the reload");
  assert.equal(await E(page, "editor.sheet"), "DroneGncFpgaSystem");
  assert.equal(await startBoxShown(page), false);
  const top = JSON.parse(
    readFileSync(join(server.dir, "sysml", "drone_gnc_fpga.json"), "utf-8"),
  );
  const fpga = top.package.partDefs[0];
  assert.deepEqual(fpga.specializes, ["FpgaPart"]);
  assert.equal(fpga.attributes[0].type, "XCZU3EG");
  assert.match(
    readFileSync(join(server.dir, "ha.toml"), "utf-8"),
    /top = "DroneGncFpga"/,
  );
  assert.ok(existsSync(join(server.dir, "sysml", "library", "port_defs.json")));
  assert.deepEqual(page.errors, []);
});

test("a folder with a model: no Start box; it opens on the system sheet", async () => {
  // the folder now holds the design the last test made
  const page = await openPage(server.url, "");
  assert.equal(await startBoxShown(page), false);
  assert.equal(await E(page, "editor.sheet"), "DroneGncFpgaSystem");
});

test("the system sheet's column menu adds board parts and HW assemblies, not FPGA blocks", async () => {
  const page = await openPage(server.url, "");
  const box = await page.locator('#canvas [data-col="0"]').boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height - 20, {
    button: "right",
  });
  await page.waitForSelector("#menu:not([hidden])");
  const menu = await E(page, "document.getElementById('menu').innerText");
  assert.match(menu, /Add HwPart…/);
  assert.match(menu, /Add HwAssembly…/);
  assert.doesNotMatch(menu, /Add Rtl…|Add Subsystem…/);
  assert.deepEqual(page.errors, []);
});

/** Right-click part usage `name` on the open sheet, with the mouse. */
async function rightClickPart(page, name) {
  const box = await page
    .locator(`rect.comp[data-part="${name}"]`)
    .boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + 8, { button: "right" });
  await page.waitForSelector("#menu:not([hidden])");
}

test("Move into ▸ a HW assembly, then Move out to the system sheet", async () => {
  const page = await openPage(server.url, "");
  const system = await E(page, "editor.sheet");
  const top = system.replace(/System$/, "");
  for (const [name, kind] of [
    ["Alarms", "HwAssembly"],
    ["Opto", "HwPart"],
  ])
    await E(
      page,
      `applyOp('add_part_def', { top: '${top}', name: '${name}', kind: '${kind}' })`,
    );
  for (const [name, def] of [
    ["ALARMS", "Alarms"],
    ["A0", "Opto"],
  ])
    await E(
      page,
      `applyOp('add_part', { sheet: '${system}', name: '${name}', def: '${def}' })`,
    );
  await saved(page);
  await rightClickPart(page, "A0");
  await page.hover('.mi:text-matches("^Move into")');
  await page.click('.mi:text-matches("^ALARMS \\\\(Alarms\\\\)")');
  await saved(page);
  const inside = () => E(page, "partsOf('Alarms').map((part) => part.name)");
  assert.deepEqual(await inside(), ["A0"]);
  await E(page, "openSheet('Alarms')");
  await rightClickPart(page, "A0");
  await page.click(`.mi:text-matches("^Move out to ${system}")`);
  await saved(page);
  assert.deepEqual(await inside(), []);
  const names = await E(page, `partsOf('${system}').map((part) => part.name)`);
  assert.ok(names.includes("A0"), "back on the system sheet");
  assert.deepEqual(page.errors, []);
});

/** Click part usage `name` on the open sheet with Shift held. */
async function shiftClickPart(page, name) {
  const box = await page
    .locator(`rect.comp[data-part="${name}"]`)
    .boundingBox();
  await page.keyboard.down("Shift");
  await page.mouse.click(box.x + box.width / 2, box.y + 8);
  await page.keyboard.up("Shift");
}

test("Shift+click selects several parts; Move into moves them all", async () => {
  const page = await openPage(server.url, "");
  const system = await E(page, "editor.sheet");
  for (const name of ["B0", "B1"])
    await E(
      page,
      `applyOp('add_part', { sheet: '${system}', name: '${name}', def: 'Opto' })`,
    );
  await saved(page);
  await shiftClickPart(page, "B0");
  await shiftClickPart(page, "B1");
  const selected = await E(
    page,
    "[...document.querySelectorAll('rect.comp.sel')].map((r) => r.dataset.part)",
  );
  assert.deepEqual(selected.sort(), ["B0", "B1"]);
  await rightClickPart(page, "B1");
  const menu = await E(page, "document.getElementById('menu').innerText");
  assert.match(menu, /^2 parts selected/);
  await page.hover('.mi:text-matches("^Move into")');
  await page.click('.mi:text-matches("^ALARMS \\\\(Alarms\\\\)")');
  await saved(page);
  const inside = await E(page, "partsOf('Alarms').map((part) => part.name)");
  assert.deepEqual(inside.sort(), ["B0", "B1"]);
  assert.equal(await E(page, "editor.sel"), null, "the selection is cleared");
  assert.deepEqual(page.errors, []);
});
