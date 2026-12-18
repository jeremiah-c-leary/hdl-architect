// The Requirements mode (SDD section 6, slice 3; the user, 2026-12-17,
// section_6-structure.md Round 9): the requirements in the left pane, a
// click on a part allocates the selected one (menu: this part usage, or its
// part def) or takes it off, [+ Scenario…] ticks scenarios, and a
// double-click still opens a part without allocating.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  TOP,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const DESIGN = "wifi_packet_router_fpga.json";
const ROW = '.rq-row[data-requirement="WR_01"]';

let server, page;
before(async () => {
  server = await startServer();
  writeRequirements(server.dir);
  page = await openPage(server.url);
  await page.click("#requirementsModeBtn");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** What `ha import-requirements` would write: one specification, two requirements. */
function writeRequirements(folder) {
  const requirement = (id, doc) => ({
    name: id.replace("-", "_"),
    shortName: id,
    doc,
  });
  const specification = {
    name: "Router spec - Section 3",
    requirements: [
      requirement("WR-01", "The router shall report its temperature."),
      requirement("WR-02", "The router shall forward packets."),
    ],
  };
  const document = {
    schemaVersion: "0.19",
    package: {
      name: "WifiPacketRouterFpgaRequirements",
      packages: [specification],
    },
  };
  writeFileSync(
    join(folder, "wifi_packet_router_fpga_requirements.json"),
    JSON.stringify(document),
  );
}

const topOnDisk = () =>
  readModel(server.dir, DESIGN).package.partDefs.find(
    (each) => each.name === TOP,
  );

const requirementAllocations = (definition) =>
  (definition.allocations || []).filter((each) => each.from.startsWith("WR_"));

const allocationLines = () => page.locator(".rq-alloc").allTextContents();

async function clickPart(name) {
  const box = await page
    .locator(`rect.comp[data-part="${name}"]`)
    .boundingBox();
  await page.mouse.click(box.x + 40, box.y + 30);
}

async function menuChoice(text) {
  await page.waitForSelector("#menu:not([hidden])");
  await page.locator("#menu .mi", { hasText: text }).click();
}

test("the pane lists the requirements, none allocated yet", async () => {
  await page.waitForSelector(ROW);
  const banner = await page.locator("#modeBanner").textContent();
  assert.match(banner, /2 requirements · 0 allocated · 0 traced/);
  assert.equal(await page.locator("#sheets").isVisible(), false);
});

test("a click on a part allocates the part usage, a second takes it off", async () => {
  await page.click(ROW);
  await clickPart("processing");
  await menuChoice("this part usage");
  await saved(page);
  assert.deepEqual(requirementAllocations(topOnDisk()), [
    { from: "WR_01", to: "processing" },
  ]);
  const imports = readModel(server.dir, DESIGN).package.imports;
  assert.ok(
    imports.some(
      (each) => each.name === "WifiPacketRouterFpgaRequirements::**",
    ),
  );
  assert.deepEqual(await allocationLines(), ["partprocessing×"]);
  assert.equal(await page.locator(".rq-mark.rq-solid").count(), 1);
  await clickPart("processing");
  await waitFor(async () => !(await allocationLines()).length, "taken off");
  await saved(page);
  assert.deepEqual(requirementAllocations(topOnDisk()), []);
});

test("a part def in another file is refused; one in the design file takes `self`", async () => {
  await clickPart("ethernet");
  await page.waitForSelector("#menu:not([hidden])");
  const refused = await page
    .locator("#menu .mi", { hasText: "its part def" })
    .textContent();
  assert.match(refused, /✕.*shared with other designs/);
  await page.keyboard.press("Escape");
  await page.mouse.click(5, 5);
  await clickPart("Control");
  await menuChoice("its part def");
  await saved(page);
  const control = readModel(server.dir, DESIGN).package.partDefs.find(
    (each) => each.name === "Control",
  );
  assert.deepEqual(requirementAllocations(control), [
    { from: "WR_01", to: "self" },
  ]);
  assert.match((await allocationLines()).join(), /part defControl/);
});

test("the scenario window ticks a scenario", async () => {
  await page.click(".rq-add-button >> text=+ Scenario…");
  const box = 'input[data-scenario="readTemperature"]';
  await page.waitForSelector(box);
  await page.check(box);
  await saved(page);
  assert.ok(
    requirementAllocations(topOnDisk()).some(
      (each) => each.to === "readTemperature",
    ),
  );
  await page.click(".rs-close");
  assert.equal(await page.locator("#reqScenarios").isHidden(), true);
});

test("the trace table lists each part usage and each requirement", async () => {
  const banner = await page.locator("#modeBanner").textContent();
  assert.match(banner, /2 requirements · 1 allocated · 1 traced/);
  await page.click(".rb-trace");
  const control = page.locator('#reqTrace tr[data-key="Control"]');
  assert.match(await control.textContent(), /WR-01/);
  assert.ok((await page.locator("#reqTrace tr.rt-gap").count()) > 0);
  await page.click('.rt-tab[data-tab="requirements"]');
  const second = page.locator('#reqTrace tr[data-key="WR_02"]');
  assert.match(await second.textContent(), /◌ not allocated/);
  await page.click('#reqTrace tr[data-key="WR_02"] .rt-link');
  assert.equal(
    await page.locator(".rq-row.cur").getAttribute("data-requirement"),
    "WR_02",
  );
  await page.click('.rt-tab[data-tab="units"]');
  await page.click('#reqTrace tr[data-key="Control"] td.rt-path .rt-link');
  assert.equal(await page.locator("#reqTrace").isHidden(), true);
  await page.click('.rq-row[data-requirement="WR_01"]');
});

test("a double-click opens a part and allocates nothing", async () => {
  const before = requirementAllocations(topOnDisk()).length;
  const box = await page.locator('rect.comp[data-part="uart"]').boundingBox();
  await page.mouse.dblclick(box.x + 40, box.y + 30);
  await new Promise((resolve) => setTimeout(resolve, 600));
  assert.equal(await page.locator("#menu").isHidden(), true);
  assert.equal(requirementAllocations(topOnDisk()).length, before);
});
