// A port's interface standard in its Properties… window (portstandard.js;
// agreed with the user 2026-12-17, M1-M3): the port picks a standard
// defined once from a list, and Fixed (Yes / No / Not said) is the port's
// own. Standards are defined in the Package window
// (packagestandards.test.mjs); this window only says where. Filled by
// keyboard: Tab, arrows, Enter.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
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
} from "./harness.mjs";

const LIBRARY = join(HERE, "..", "..", "src", "hdl_architect", "library");
const DEF = "DacInterface";
const PORT = "dac_reset";
const LIST = "dialog[open] select.ps-standard";

let server, page;
before(async () => {
  server = await startServer();
  copyFileSync(
    join(LIBRARY, "part_metadata.json"),
    join(server.dir, "part_metadata.json"),
  );
  defineStandard();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** One standard to pick, defined as `ha op` would. */
function defineStandard() {
  const words = [
    "op",
    "define_interface_standard",
    `top=${TOP}`,
    "name=JESD8C_01",
    "standardName=LVCMOS 3.3 V",
    "documentNumber=JESD8C.01",
    "--path",
    server.dir,
  ];
  execFileSync(process.env.HA_CMD || "ha", words);
}

function portOnDisk() {
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const doc = readModel(server.dir, file);
    const found = (doc.package?.partDefs || []).find((d) => d.name === DEF);
    if (found) return found.ports.find((port) => port.name === PORT);
  }
  return null;
}

async function openProperties() {
  await E(
    page,
    `partPortMenu({ clientX: 40, clientY: 40 }, '${DEF}', '${PORT}')`,
  );
  await page.click('#menu .mi:text-matches("^Properties")');
  await page.waitForSelector("dialog[open]");
}

async function saveAndWait() {
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
}

async function tabTo(selector) {
  for (let presses = 0; presses < 12; presses++) {
    await page.keyboard.press("Tab");
    if (await E(page, `document.activeElement.matches("${selector}")`)) return;
  }
  throw new Error(`Tab never reached ${selector}`);
}

test("the window lists the standards, says where they are defined", async () => {
  await openProperties();
  const text = await page.locator("dialog[open]").innerText();
  assert.match(
    text,
    /Protocol standard \(on DacInterface: every DacInterface part\):/,
  );
  assert.match(
    text,
    /Protocol standards are defined in Package → protocol standards/,
  );
  assert.equal(await page.locator(LIST).inputValue(), "");
  const options = await page.locator(`${LIST} option`).allInnerTexts();
  assert.deepEqual(options, [
    "(none)",
    "I2cUm10204: I2C, rev 7.0",
    "JESD8C_01: LVCMOS 3.3 V",
    "SpiSboa621: SPI, rev August 2025",
    "Unknown (not found out yet)",
  ]);
  assert.equal(await page.locator("dialog[open] .ps-fixed button").count(), 0);
  const fixed = await page
    .locator("dialog[open] .ps-fixed input:checked")
    .getAttribute("value");
  assert.equal(fixed, "unsaid");
  await page.keyboard.press("Escape");
});

test("by keyboard: Tab to the list, ↓ picks, arrows pick Yes, Enter saves", async () => {
  await openProperties();
  await tabTo("select.ps-standard");
  await page.keyboard.press("ArrowDown"); // the library's I2cUm10204
  await page.keyboard.press("ArrowDown"); // the design's JESD8C_01
  await tabTo(".ps-fixed input");
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("ArrowUp");
  await saveAndWait();
  assert.deepEqual(portOnDisk().metadata, [
    { type: "JESD8C_01", values: { fixed: true } },
  ]);
});

test("(none) and Not said take it off; undo brings it back", async () => {
  await openProperties();
  assert.equal(await page.locator(LIST).inputValue(), "JESD8C_01");
  await page.locator(LIST).selectOption("");
  await page.locator('dialog[open] .ps-fixed input[value="unsaid"]').check();
  await page.locator(LIST).focus();
  await saveAndWait();
  assert.equal(portOnDisk().metadata, undefined);
  await E(page, "undo()");
  await saved(page);
  assert.equal(portOnDisk().metadata[0].type, "JESD8C_01");
});

test("a Save that leaves the standard alone sends none", async () => {
  const before = JSON.stringify(portOnDisk().metadata);
  await openProperties();
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
  assert.equal(JSON.stringify(portOnDisk().metadata), before);
});
