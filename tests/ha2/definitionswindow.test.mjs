// The Package window's tree, used to tidy where definitions are (the user,
// 2026-12-05): an IP that uses a design's item def is a ⚠; Move to… offers
// only that IP's packages, and the move takes the references and imports
// with it; Rename… renames only what means it; [Delete] deletes what
// nothing uses, and [Unused only] lists just those (the user, 2026-12-06).
import assert from "node:assert/strict";
import { copyFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  openPage,
  readModel,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const FIXTURE = join(HERE, "fixtures", "ip_mode");
/** HA's library as it ships (the fixture's copy is older). */
const SHIPPED_PORT_DEFS = join(
  HERE,
  "..",
  "..",
  "src",
  "hdl_architect",
  "library",
  "port_defs.json",
);
const TOP = "DroneFpga";
const IP_FILE = join("ip", "spi", "spi_master", "spi_master.json");
let server, page;

/** An SPI IP whose action uses the design's TimeStamp, and its own SpiCommand. */
function spiIp() {
  const command = {
    name: "CommandWrite",
    parameters: [
      { name: "spiCommand", direction: "in", type: "SpiCommand" },
      { name: "timeStamp", direction: "in", type: "TimeStamp" },
    ],
  };
  const master = {
    name: "SPI_MASTER",
    specializes: ["PartKinds::Rtl"],
    actionDefs: [command],
    performs: [{ name: "commandWrite", type: "CommandWrite" }],
  };
  return {
    name: "SpiIp",
    imports: [{ name: "PartKinds::*" }, { name: "DesignItems::*" }],
    itemDefs: [{ name: "SpiCommand" }],
    partDefs: [master],
  };
}

function writePackage(file, sysmlPackage) {
  writeFileSync(
    file,
    JSON.stringify({ schemaVersion: "0.14", package: sysmlPackage }),
  );
}

before(async () => {
  server = await startServer(FIXTURE);
  copyFileSync(
    SHIPPED_PORT_DEFS,
    join(server.dir, "library", "port_defs.json"),
  );
  mkdirSync(join(server.dir, "ip", "spi", "spi_master"), { recursive: true });
  writePackage(join(server.dir, IP_FILE), spiIp());
  writePackage(join(server.dir, "DesignItems.json"), {
    name: "DesignItems",
    imports: [{ name: "PartKinds::*" }],
    itemDefs: [{ name: "TimeStamp" }, { name: "Spare" }],
    actionDefs: [{ name: "Forward" }],
    partDefs: [
      {
        name: "OldXbar",
        specializes: ["Rtl"],
        performs: [{ name: "forward", type: "Forward" }],
      },
    ],
  });
  page = await openPage(server.url, TOP);
  await E(page, "window.confirm = () => true");
  await E(page, "document.getElementById('packageBtn').click()");
  await waitFor(() => shown(), "a definition shown");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const shown = () =>
  E(
    page,
    "document.querySelector('#pkDetail .pk-detail')?.dataset.qualified || ''",
  );

const detailText = () =>
  E(page, "document.getElementById('pkDetail').innerText");

async function select(qualified) {
  await E(
    page,
    `document.querySelector('[data-id="def:${qualified}"]').click()`,
  );
  await waitFor(async () => (await shown()) === qualified, qualified);
}

const pressDetail = (text) =>
  E(
    page,
    `[...document.querySelectorAll('#pkDetail button')].find((b) => b.textContent === ${JSON.stringify(text)}).click()`,
  );

const detailButtons = () =>
  E(
    page,
    "[...document.querySelectorAll('#pkDetail button')].map((b) => b.textContent + (b.disabled ? ' (off)' : ''))",
  );

test("a design's item def an IP uses is a ⚠, and says why", async () => {
  await select("DesignItems::TimeStamp");
  assert.match(await detailText(), /used by an IP/);
  assert.match(
    await detailText(),
    /SpiIp::SPI_MASTER::CommandWrite\.timeStamp/,
  );
});

test("Move to… offers only the IP's package; the move takes references and imports", async () => {
  await pressDetail("Move to…");
  await page.waitForSelector("dialog[open] input[type=radio]");
  const choices = await E(
    page,
    "[...document.querySelectorAll('dialog[open] label')].map((l) => l.textContent.trim())",
  );
  assert.deepEqual(choices, ["SpiIp  (IP)"]);
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(async () => (await shown()) === "SpiIp::TimeStamp", "moved");
  const ip = readModel(server.dir, IP_FILE).package;
  assert.deepEqual(
    ip.itemDefs.map((each) => each.name),
    ["SpiCommand", "TimeStamp"],
  );
  const design = readModel(server.dir, "DesignItems.json").package;
  assert.deepEqual(
    design.itemDefs.map((each) => each.name),
    ["Spare"],
  );
  assert.doesNotMatch(await detailText(), /used by an IP/);
});

test("Rename… renames the item def and the items it types", async () => {
  await select("SpiIp::SpiCommand");
  await pressDetail("Rename…");
  await page.waitForSelector("dialog[open] input");
  await page.keyboard.press("Control+a");
  await page.keyboard.type("SpiOrder");
  await page.keyboard.press("Enter");
  await saved(page);
  await waitFor(async () => (await shown()) === "SpiIp::SpiOrder", "renamed");
  const owned = readModel(server.dir, IP_FILE).package.partDefs[0]
    .actionDefs[0];
  assert.equal(owned.parameters[0].type, "SpiOrder");
});

test("Delete only for what nothing uses; Problems only lists the ⚠ rows", async () => {
  await select("DesignItems::Spare");
  assert.match(await detailText(), /used by nothing/);
  await E(page, "document.getElementById('pkProblemsOnly').click()");
  const rows = await E(
    page,
    "[...document.querySelectorAll('#pkTree .pk-def')].map((row) => row.textContent)",
  );
  assert.ok(rows.length > 0 && rows.every((text) => text.startsWith("⚠")));
  await E(page, "document.getElementById('pkProblemsOnly').click()");
  await pressDetail("Delete");
  await saved(page);
  await waitFor(
    async () =>
      !(await E(
        page,
        "document.querySelector('[data-id=\"def:DesignItems::Spare\"]')",
      )),
    "Spare gone",
  );
  const design = readModel(server.dir, "DesignItems.json").package;
  assert.equal(design.itemDefs, undefined);
});

test("a port def's other role sits under its driving role, under the family", async () => {
  await E(
    page,
    "document.querySelector('[data-id=\"level:Library\"]').click()",
  );
  const rows = await E(
    page,
    `[...document.querySelectorAll('#pkTree .pk-def')].map((row) => [row.dataset.id, parseInt(row.style.paddingLeft)])`,
  );
  const indent = Object.fromEntries(rows);
  const family = indent["def:PortDefs::ClocksAndResets"];
  assert.equal(indent["def:PortDefs::ClockOut"], family + 16);
  assert.equal(indent["def:PortDefs::ClockIn"], family + 32);
  const ids = rows.map(([id]) => id);
  assert.equal(
    ids.indexOf("def:PortDefs::ClockIn"),
    ids.indexOf("def:PortDefs::ClockOut") + 1,
  );
  assert.match(
    await E(
      page,
      "document.querySelector('[data-id=\"def:PortDefs::ClockIn\"]').textContent",
    ),
    /ClockIn +\(other role\)/,
  );
  await E(
    page,
    "document.querySelector('[data-id=\"level:Library\"]').click()",
  );
});

test("the library's: no Rename… or Delete, and Move to… is off, saying why", async () => {
  await E(
    page,
    "document.querySelector('[data-id=\"level:Library\"]').click()",
  );
  await select("PortDefs::SpiTransfer");
  assert.deepEqual(await detailButtons(), ["Move to… (off)"]);
  assert.match(
    await E(page, "document.getElementById('pkMove').title"),
    /the library's/,
  );
});

const treeIds = () =>
  E(
    page,
    "[...document.querySelectorAll('#pkTree .pk-def')].map((row) => row.dataset.id)",
  );

test("Unused only lists what nothing uses, unused part defs among them", async () => {
  await E(page, "document.getElementById('pkUnusedOnly').click()");
  const ids = await treeIds();
  await E(page, "document.getElementById('pkUnusedOnly').click()");
  assert.ok(ids.includes("def:DesignItems::OldXbar"), ids.join(" "));
  assert.ok(!ids.includes("def:DesignItems::Forward"), "OldXbar performs it");
  assert.ok(!ids.includes(`def:DroneFpgaSys::${TOP}`), "never the FPGA");
  assert.ok(
    !ids.some((id) => id.startsWith("def:PartKinds::")),
    "nor the library's",
  );
});

test("Delete is off while something uses it, and says what", async () => {
  await select("DesignItems::Forward");
  assert.ok((await detailButtons()).includes("Delete (off)"));
  assert.match(
    await E(page, "document.getElementById('pkDelete').title"),
    /Used by DesignItems::OldXbar\.forward/,
  );
});

test("Delete deletes an unused part def; what it performed is then unused", async () => {
  await select("DesignItems::OldXbar");
  assert.deepEqual((await detailButtons()).slice(-1), ["Delete"]);
  await pressDetail("Delete");
  await saved(page);
  await waitFor(
    async () => !(await treeIds()).includes("def:DesignItems::OldXbar"),
    "OldXbar gone",
  );
  const design = readModel(server.dir, "DesignItems.json").package;
  assert.equal(design.partDefs, undefined);
  await select("DesignItems::Forward");
  assert.ok((await detailButtons()).includes("Delete"));
});

test("an IP's part def: Kind read only (changed in IP mode), and no Open…", async () => {
  await select("SpiIp::SPI_MASTER");
  assert.match(
    await E(
      page,
      "document.querySelector('#pkDetail [data-option=Kind]').textContent",
    ),
    /Rtl +\(changed in IP mode\)/,
  );
  assert.equal(
    await E(
      page,
      "document.querySelectorAll('#pkDetail [data-option=Kind] input').length",
    ),
    0,
  );
  assert.ok(!(await detailButtons()).includes("Open…"));
});

test("an IP's part def out of IP mode: every tab read only, saying where it changes", async () => {
  await E(page, "openPartDef(keyFor('SpiIp::SPI_MASTER'), 'ports')");
  assert.match(
    await E(page, "document.querySelector('#paBody .pa-locked').textContent"),
    /is an IP: change it in IP mode: read only here/,
  );
  assert.equal(
    await E(
      page,
      "document.querySelectorAll('#paBody :is(button, input, select, textarea):enabled').length",
    ),
    0,
  );
  await E(page, "document.querySelector('#paTabs [data-tab=partDef]').click()");
  assert.equal(
    await E(page, "document.querySelectorAll('#paBody input:enabled').length"),
    0,
  );
  await E(page, "closePartActions()");
});

// The user, 2026-12-06: "I was able to update the estimates for the
// axi4lite_crossbar_s1_m3 from the part usage." The Attributes tab fills in
// when the estimates come back from the server, after the tab is drawn.
test("an IP's estimates are read only too, once they have loaded", async () => {
  await E(page, "openPartDef(keyFor('SpiIp::SPI_MASTER'), 'attributes')");
  await page.waitForFunction(
    "document.querySelectorAll('#paBody .pa-estimates input').length > 0",
  );
  assert.equal(
    await E(
      page,
      "document.querySelectorAll('#paBody .pa-estimates :is(input, button, select):enabled').length",
    ),
    0,
  );
  await E(page, "closePartActions()");
});
