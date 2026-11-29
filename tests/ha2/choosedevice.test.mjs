// Choosing a first target device: a new design without one (the Start box
// lets the device be left empty). The banner says so and offers "Choose a
// device…", which opens the device view on every device of the library's
// family; Use (here from the keyboard) makes one the target, and undo takes
// it back.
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

const NEW_DESIGN = join(HERE, "fixtures", "new_design");
const TOP = "DroneFpga";
const FILE = "drone_fpga.json";
let server, page;

before(async () => {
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

test("the view lists every device, with no target, the first Use focused", async () => {
  await E(page, "document.querySelector('.rb-devices').click()");
  await waitFor(
    async () =>
      (await E(
        page,
        "document.querySelectorAll('#dvTable .dv-row').length",
      )) === 25,
    "25 devices",
  );
  assert.match(
    await E(page, "document.getElementById('dvTitle').textContent"),
    /^Choose a target device: DroneFpga on ZynqUltraScalePlusResources/,
  );
  assert.match(
    await E(page, "document.getElementById('dvNote').textContent"),
    /No target device yet/,
  );
  assert.equal(
    await E(page, "document.querySelectorAll('#dvTable .dv-target').length"),
    0,
  );
  assert.equal(await focusedRow(), "XCZU1CG");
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
