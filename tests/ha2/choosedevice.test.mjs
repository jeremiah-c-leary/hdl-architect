// Choosing a first target device: a new design without one (the Start box
// lets the device be left empty). The banner says so and offers "Choose a
// device…", which opens the device view on every family of the library, by
// vendor and closed; Enter opens one, and Use (here from the keyboard) makes
// one of its devices the target, and undo takes it back.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, openPage, readModel, startServer, waitFor } from "./harness.mjs";

// A design as `ha new` makes it, with no device: the standard library, so
// every family HA ships (AMD's Artix-7 and Zynq UltraScale+ today).
const NEW_DESIGN = mkdtempSync(join(tmpdir(), "ha2-no-device-"));
const TOP = "DroneFpga";
const FILE = join("sysml", "drone_fpga.json");
let server, page;

before(async () => {
  execFileSync(process.env.HA_CMD || "ha", ["new", NEW_DESIGN, "--top", TOP]);
  server = await startServer(NEW_DESIGN);
  page = await openPage(server.url, TOP);
  await waitFor(
    async () => (await bannerText()).includes("No target device."),
    "the no-device banner",
  );
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
  rmSync(NEW_DESIGN, { recursive: true, force: true });
});

const bannerText = () =>
  E(page, "document.getElementById('resourceBanner').innerText");
const deviceOnDisk = () => {
  const fpga = readModel(server.dir, FILE).package.partDefs.find(
    (definition) => definition.name === TOP,
  );
  const device = (fpga.attributes || []).find((a) => a.name === "device");
  return device ? device.type : null;
};
const focusedRow = () =>
  E(
    page,
    "document.activeElement.closest('tr') && document.activeElement.closest('tr').dataset.device",
  );

test("the banner offers to choose a device", async () => {
  assert.equal(
    await E(page, "document.querySelector('.rb-devices').textContent"),
    "Choose a device…",
  );
});

const familyHeadings = () =>
  E(
    page,
    "[...document.querySelectorAll('#dvTable .dv-family')].map((row) => row.querySelector('.dv-open').textContent + ' ' + row.querySelector('.dv-range').textContent)",
  );

test("the view lists the families by vendor, closed, the first focused", async () => {
  await E(page, "document.querySelector('.rb-devices').click()");
  await waitFor(
    async () => (await familyHeadings()).length === 2,
    "two families",
  );
  assert.deepEqual(await familyHeadings(), [
    "▶ Artix7 8 devices, XC7A12T to XC7A200T",
    "▶ ZynqUltraScalePlus 25 devices, XCZU1CG to XCZU19EG",
  ]);
  assert.equal(
    await E(page, "document.querySelector('#dvTable .dv-vendor').innerText"),
    "AMD",
  );
  assert.equal(
    await E(page, "document.getElementById('dvTitle').textContent"),
    "Choose a target device: DroneFpga, by family",
  );
  assert.match(
    await E(page, "document.getElementById('dvNote').textContent"),
    /No target device yet/,
  );
  assert.equal(
    await E(page, "document.querySelectorAll('#dvTable .dv-row').length"),
    0,
  );
  assert.equal(await E(page, "document.activeElement.className"), "dv-open");
});

test("Enter opens a family with its own resources, the first Use focused", async () => {
  await page.keyboard.press("Tab"); // the second family: Zynq UltraScale+
  await page.keyboard.press("Enter");
  await waitFor(
    async () =>
      (await E(
        page,
        "document.querySelectorAll('#dvTable .dv-row').length",
      )) === 25,
    "25 devices",
  );
  assert.equal(await focusedRow(), "XCZU1CG");
  assert.match(
    await E(page, "document.querySelector('#dvTable .dv-head').innerText"),
    /uram/,
  );
});

test("Tab then Enter makes the second device the target", async () => {
  await page.keyboard.press("Tab");
  assert.equal(await focusedRow(), "XCZU1EG");
  await page.keyboard.press("Enter");
  await waitFor(async () => deviceOnDisk() === "XCZU1EG", "XCZU1EG on disk");
  await waitFor(async () => (await bannerText()).includes("XCZU1EG"), "banner");
  assert.equal(
    await E(page, "document.querySelector('.rb-devices').textContent"),
    "Devices…",
  );
});

test("undo takes the first device back", async () => {
  await E(page, "undo()");
  await waitFor(async () => deviceOnDisk() === null, "no device on disk");
  await waitFor(
    async () => (await bannerText()).includes("No target device."),
    "the no-device banner again",
  );
});

const openFamilyNames = () =>
  E(
    page,
    "[...document.querySelectorAll('#dvTable .dv-open')].filter((b) => b.textContent.startsWith('▼')).map((b) => b.textContent.slice(2))",
  );
const titleText = () =>
  E(page, "document.getElementById('dvTitle').textContent");
const openView = async () => {
  await E(page, "document.querySelector('.rb-devices').click()");
  await waitFor(
    async () => (await familyHeadings()).length === 2,
    "the device view",
  );
};
const familyButton = (name) =>
  `[...document.querySelectorAll('#dvTable .dv-open')].find((b) => b.textContent.endsWith('${name}'))`;

test("with a target, its family is open and another family can be chosen", async () => {
  await openView();
  await E(page, `${familyButton("Artix7")}.click()`);
  await E(
    page,
    "document.querySelector('tr[data-device=\"XC7A35T\"] .dv-use button').click()",
  );
  await waitFor(async () => deviceOnDisk() === "XC7A35T", "XC7A35T on disk");
  await E(page, "closeDeviceView()");
  await openView();
  await waitFor(
    async () =>
      (await titleText()) === "Devices: DroneFpga on XC7A35T, by family",
    "the target in the title",
  );
  assert.deepEqual(await openFamilyNames(), ["Artix7"]);
  await E(page, `${familyButton("ZynqUltraScalePlus")}.click()`);
  await E(
    page,
    "document.querySelector('tr[data-device=\"XCZU2CG\"] .dv-use button').click()",
  );
  await waitFor(async () => deviceOnDisk() === "XCZU2CG", "XCZU2CG on disk");
  await waitFor(
    async () => (await openFamilyNames()).includes("ZynqUltraScalePlus"),
    "the new target's family open",
  );
  await E(page, "closeDeviceView()");
});

test("the view and the banner follow the open sheet's FPGA", async () => {
  await E(
    page,
    `applyOp("add_part_def", { top: "${TOP}", name: "SecondFpga", kind: "FpgaPart" })`,
  );
  await E(
    page,
    `applyOp("set_device", { def: "SecondFpga", device: "XC7A100T" })`,
  );
  await E(page, "window.confirm = () => true");
  await E(page, "openSheet('SecondFpga')");
  await waitFor(
    async () => (await bannerText()).includes("XC7A100T"),
    "SecondFpga's device",
  );
  await openView();
  await waitFor(
    async () =>
      (await titleText()) === "Devices: SecondFpga on XC7A100T, by family",
    "SecondFpga in the title",
  );
  await E(page, "closeDeviceView()");
  await E(page, `openSheet('${TOP}')`);
  await waitFor(
    async () => (await bannerText()).includes("XCZU2CG"),
    "DroneFpga's device",
  );
});
