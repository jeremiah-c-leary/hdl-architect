// A port's interface standard in its Properties… window (portstandard.js;
// agreed with the user 2026-12-15, the SDD's 4.3 slice 3): Standard, Fixed
// (Yes / No / Not said) and its document, under Description; saved with the
// rest of the window as @InterfaceStandard on the part def's port, one undo
// step. Filled by keyboard: Tab from Description, arrows for Fixed, Enter.
import assert from "node:assert/strict";
import { copyFileSync, readdirSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  saved,
  startServer,
} from "./harness.mjs";

const LIBRARY = join(HERE, "..", "..", "src", "hdl_architect", "library");
const DEF = "DacInterface";
const PORT = "dac_reset";

let server, page;
before(async () => {
  server = await startServer();
  copyFileSync(
    join(LIBRARY, "part_metadata.json"),
    join(server.dir, "part_metadata.json"),
  );
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

function portOnDisk() {
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === DEF,
    );
    if (found) return found.ports.find((port) => port.name === PORT);
  }
  return null;
}

function standardOnDisk() {
  const applied = (portOnDisk().metadata || []).find(
    (each) => each.type === "InterfaceStandard",
  );
  return applied ? applied.values : null;
}

async function openProperties() {
  await E(
    page,
    `partPortMenu({ clientX: 40, clientY: 40 }, '${DEF}', '${PORT}')`,
  );
  await page.click('#menu .mi:text-matches("^Properties")');
  await page.waitForSelector("dialog[open]");
}

function field(text) {
  return page
    .locator("dialog[open] label")
    .filter({ hasText: new RegExp(`^${text}$`) })
    .locator("input");
}

async function saveAndWait() {
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
}

test("the window shows the standard's fields, Fixed not said", async () => {
  await openProperties();
  const text = await page.locator("dialog[open]").innerText();
  assert.match(
    text,
    /Interface standard \(on DacInterface: every DacInterface part\):/,
  );
  assert.match(text, /Its document:/);
  assert.doesNotMatch(text, /SDD/, "the window names no SDD section");
  const fixed = await page
    .locator("dialog[open] .ps-fixed input:checked")
    .getAttribute("value");
  assert.equal(fixed, "unsaid");
  await page.keyboard.press("Escape");
});

test("by keyboard: Tab to Standard, type, arrows pick Yes, Enter saves", async () => {
  await openProperties();
  await page.keyboard.press("Tab");
  await page.keyboard.type("AD9361 reset");
  await page.keyboard.press("Tab");
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("ArrowUp");
  await saveAndWait();
  assert.deepEqual(standardOnDisk(), {
    standardName: "AD9361 reset",
    fixed: true,
  });
});

test("the document fields save; the window shows them again", async () => {
  await openProperties();
  await field("Number").fill("UG-570");
  await field("Date").fill("2020-01-01");
  await saveAndWait();
  assert.deepEqual(standardOnDisk(), {
    standardName: "AD9361 reset",
    documentNumber: "UG-570",
    date: "2020-01-01",
    fixed: true,
  });
  await openProperties();
  assert.equal(await field("Number").inputValue(), "UG-570");
  assert.equal(await field("Standard").inputValue(), "AD9361 reset");
  await page.keyboard.press("Escape");
});

test("emptied and Not said, it is taken off; undo brings it back", async () => {
  await openProperties();
  for (const label of ["Standard", "Number", "Date"])
    await field(label).fill("");
  await page.locator('dialog[open] .ps-fixed input[value="unsaid"]').check();
  await field("Standard").focus();
  await saveAndWait();
  assert.equal(standardOnDisk(), null);
  await E(page, "undo()");
  await saved(page);
  assert.equal(standardOnDisk().documentNumber, "UG-570");
});

test("a Save that leaves the standard alone sends none", async () => {
  const before = JSON.stringify(portOnDisk().metadata);
  await openProperties();
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  await saved(page);
  assert.equal(JSON.stringify(portOnDisk().metadata), before);
});
