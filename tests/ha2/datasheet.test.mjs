// The Datasheet tab of the part def window (partdatasheettab.js; the user,
// 2026-12-14): a board part's part number and vendor documents, typed by
// keyboard (each field saves when it is left; typing in the empty last row
// adds a document), saved as core.vendor_document_ops says.
import assert from "node:assert/strict";
import { copyFileSync } from "node:fs";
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
const BOARD_PART = "Ad9208";
let server, page;

before(async () => {
  server = await startServer(join(HERE, "fixtures", "wifi_router_estimates"));
  for (const file of [
    "part_kinds.json",
    "part_metadata.json",
    "fpga_devices.json",
  ])
    copyFileSync(join(LIBRARY, file), join(server.dir, file));
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const boardPart = () =>
  readModel(server.dir, "ad9208.json").package.partDefs.find(
    (definition) => definition.name === BOARD_PART,
  );
const tabLabels = () =>
  E(
    page,
    "[...document.querySelectorAll('#paTabs button')].map((b) => b.textContent)",
  );
const focusedRole = () => E(page, "document.activeElement.dataset.role");

async function openDatasheet(def) {
  await E(page, `openPartDef('${def}', 'datasheet')`);
  await waitFor(
    () => E(page, "document.querySelector('#paBody .pd-datasheet') !== null"),
    "the Datasheet tab",
  );
}

async function typeAndTab(role, text) {
  await page.focus(`[data-role="${role}"]`);
  await page.keyboard.type(text);
  await page.keyboard.press("Tab");
  await saved(page);
}

test("a board part has the tab, marked ⚠ until it has a document", async () => {
  await openDatasheet(BOARD_PART);
  const labels = await tabLabels();
  assert.ok(
    labels.some((label) => /^Datasheet.*⚠1/.test(label)),
    labels,
  );
});

test("a board part has no Attributes tab: it uses none of the FPGA's resources", async () => {
  await openDatasheet(BOARD_PART);
  const labels = await tabLabels();
  assert.ok(!labels.some((label) => label.startsWith("Attributes")), labels);
});

test("the part number saves when the field is left", async () => {
  await typeAndTab("datasheet|partNumber", "AD9208BBPZ-3G");
  assert.equal(boardPart().redefines.partNumber, "AD9208BBPZ-3G");
});

test("a document typed into the empty row, field by field, by keyboard", async () => {
  await typeAndTab("datasheet|new|documentNumber", "D16218-0-2/18(A)");
  assert.equal(await focusedRole(), "datasheet|document|title");
  await page.keyboard.type("AD9208 data sheet");
  await page.keyboard.press("Tab");
  await saved(page);
  await page.keyboard.type("A");
  await page.keyboard.press("Tab");
  await saved(page);
  await page.keyboard.type("2018-02-01");
  await page.keyboard.press("Tab");
  await saved(page);
  const document = boardPart().attributes.find((a) => a.name === "document");
  assert.equal(document.type, "VendorDocument");
  assert.deepEqual(document.redefines, {
    documentNumber: "D16218-0-2/18(A)",
    title: "AD9208 data sheet",
    revision: "A",
    date: "2018-02-01",
  });
  const labels = await tabLabels();
  assert.ok(
    labels.some((label) => /^Datasheet.*✓/.test(label)),
    labels,
  );
});

test("✕ removes a document", async () => {
  await E(
    page,
    "document.querySelector('#paBody .pd-documents button').click()",
  );
  await saved(page);
  const documents = (boardPart().attributes || []).filter(
    (a) => a.type === "VendorDocument",
  );
  assert.deepEqual(documents, []);
});

test("an Rtl part def has no Datasheet tab", async () => {
  await E(page, "closePartActions()");
  await E(page, "openPartDef('Uart', 'partDef')");
  const labels = await tabLabels();
  assert.ok(!labels.some((label) => label.startsWith("Datasheet")), labels);
});

test("the FPGA: its part number, and its device's documents read only", async () => {
  await E(page, "closePartActions()");
  await openDatasheet(TOP);
  const text = await E(
    page,
    "document.querySelector('#paBody .pd-device').innerText",
  );
  assert.match(
    text,
    /From the device library: XCZU\w+ \(ZynqUltraScalePlusDevice\)/,
  );
  assert.match(text, /DS891/);
  assert.match(text, /DS925/);
  assert.match(text, /UG1085/);
  const documentFields = await E(
    page,
    "document.querySelectorAll('#paBody .pd-device input').length",
  );
  assert.equal(documentFields, 0);
});

test("a design whose library is older than the tab is told so, with no fields", async () => {
  const old = await startServer();
  const oldPage = await openPage(old.url);
  await E(oldPage, `openPartDef('${BOARD_PART}', 'datasheet')`);
  await waitFor(
    () =>
      E(oldPage, "document.querySelector('#paBody .pd-old-library') !== null"),
    "the old-library notice",
  );
  const fields = await E(
    oldPage,
    "document.querySelectorAll('#paBody .pd-datasheet input').length",
  );
  assert.equal(fields, 0);
  assert.deepEqual(oldPage.errors, []);
  await old.stop();
});
