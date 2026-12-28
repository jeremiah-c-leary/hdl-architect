// Interface standards in the Package window (packagetree.js,
// packagedetail.js, standards.js; the user, 2026-12-17): "interface
// standards" in the tree, with a [New standard…] row (under Design while
// the design has no interfaces package); a standard's fields edited in the
// detail pane and saved together (Enter or [Save standard]), its ⚠ for a
// document 2.2 cannot list whole, Rename… (the
// ports that pick it follow) and Delete (only when no port picks it).
import assert from "node:assert/strict";
import { copyFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  TOP,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const LIBRARY = join(HERE, "..", "..", "src", "hdl_architect", "library");
const DEF = "DacInterface";
const PORT = "dac_reset";
const PACKAGE = `${TOP}Interfaces`;

let server, page;
before(async () => {
  server = await startServer();
  copyFileSync(
    join(LIBRARY, "part_metadata.json"),
    join(server.dir, "part_metadata.json"),
  );
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

function modelFiles() {
  return readdirSync(server.dir, { recursive: true })
    .filter((file) => file.endsWith(".json") && !file.endsWith(".layout.json"))
    .map((file) => readModel(server.dir, file));
}

function standardOnDisk(name) {
  for (const doc of modelFiles()) {
    const defs = doc.package?.metadataDefs || [];
    const found = defs.find((each) => each.name === name);
    if (found) return found;
  }
  return null;
}

function portOnDisk() {
  for (const doc of modelFiles()) {
    const found = (doc.package?.partDefs || []).find((d) => d.name === DEF);
    if (found) return found.ports.find((port) => port.name === PORT);
  }
  return null;
}

const shown = () =>
  E(
    page,
    "document.querySelector('#pkDetail .pk-detail')?.dataset.qualified || ''",
  );

function detailField(label) {
  return page
    .locator("#pkDetail label")
    .filter({ hasText: new RegExp(`^${label}$`) })
    .locator("input");
}

async function openPackage() {
  await E(page, "document.getElementById('packageBtn').click()");
  await waitFor(
    () => E(page, "document.querySelectorAll('#pkTree .pk-node').length > 0"),
    "the tree drawn",
  );
}

const NEW_ROW = '#pkTree [data-id="action:newStandard"]';

test("with no interfaces package yet, Design has the New standard… row", async () => {
  await openPackage();
  const rows = await page.locator("#pkTree .pk-node").allInnerTexts();
  const group = rows.lastIndexOf("▼ protocol standards");
  assert.ok(group > 0, "the group is there");
  assert.equal(rows[group + 1], "New protocol standard…");
});

test("by keyboard: Enter on the row, type, the new one is selected", async () => {
  await page.focus(NEW_ROW);
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open] >> text=New protocol standard");
  await page.keyboard.type("LVCMOS 3.3 V");
  await page.keyboard.press("Tab");
  await page.keyboard.type("JESD8C.01");
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
  await waitFor(
    async () => (await shown()) === `${PACKAGE}::JESD8C_01`,
    "the new standard shown",
  );
  assert.deepEqual(standardOnDisk("JESD8C_01").redefines, {
    standardName: "LVCMOS 3.3 V",
    documentNumber: "JESD8C.01",
  });
  const text = await page.locator("#pkDetail").innerText();
  assert.match(text, /protocol standard · Design/);
  assert.match(text, /⚠ no title, no revision, no date yet/);
});

test("its fields are edited in the pane, Enter saves; its ⚠ goes", async () => {
  await detailField("Title").focus();
  await page.keyboard.type("Interface Standard for nominal 3.0V/3.3V");
  await page.keyboard.press("Tab");
  await page.keyboard.type("C.01");
  await page.keyboard.press("Tab");
  await page.keyboard.type("2007-09");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(async () => {
    const problems = await E(
      page,
      "document.querySelector('#pkDetail .pk-problems')?.textContent",
    );
    return problems === "⚠ used by nothing";
  }, "only: used by nothing");
  assert.equal(standardOnDisk("JESD8C_01").redefines.revision, "C.01");
});

async function pickOnPort(standard) {
  await E(page, "closePackageWindow()");
  await E(
    page,
    `partPortMenu({ clientX: 40, clientY: 40 }, '${DEF}', '${PORT}')`,
  );
  await page.click('#menu .mi:text-matches("^Properties")');
  await page.locator("dialog[open] select.ps-standard").selectOption(standard);
  await page.locator("dialog[open] select.ps-standard").focus();
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
}

async function selectStandard(name) {
  await openPackage();
  await page.click(`#pkTree [data-id="def:${PACKAGE}::${name}"]`);
  await waitFor(async () => (await shown()) === `${PACKAGE}::${name}`, name);
}

test("Rename…: the port that picks it follows; Delete waits", async () => {
  await pickOnPort("JESD8C_01");
  await selectStandard("JESD8C_01");
  assert.ok(await page.locator("#pkDelete").isDisabled());
  assert.match(await page.locator("#pkDetail").innerText(), /dac_reset/);
  await page.click("#pkDetail button:text-is('Rename…')");
  await page.locator("dialog[open] input").fill("Lvcmos33");
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
  assert.ok(standardOnDisk("Lvcmos33"));
  assert.equal(portOnDisk().metadata[0].type, "Lvcmos33");
});

test("Delete, once no port picks it", async () => {
  await pickOnPort("");
  await selectStandard("Lvcmos33");
  await E(page, "window.confirm = () => true");
  await page.click("#pkDelete");
  await saved(page);
  assert.equal(standardOnDisk("Lvcmos33"), null);
});
