// Where a definition belongs, shown (D3; the user, 2026-12-05): the Items tab
// of a part def window lists every item def its ports and actions use, the
// library's too, with its level (Library, IP, Design) and package, a
// specialization indented under its general; ⚠ when an IP uses a design's
// definition. The Package window and the Port defs tab show the level too.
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
const INDENT = " ".repeat(4);
const TOP = "DroneFpga";
let server, page;

/** An SPI controller IP: its own SpiCommand, the library's SpiWrite, and the design's TimeStamp. */
function spiIp() {
  const command = {
    name: "CommandWrite",
    parameters: [
      { name: "spiWrite", direction: "out", type: "SpiWrite" },
      { name: "spiCommand", direction: "in", type: "SpiCommand" },
      { name: "timeStamp", direction: "in", type: "TimeStamp" },
    ],
  };
  const master = {
    name: "SPI_MASTER",
    specializes: ["PartKinds::Rtl"],
    ports: [
      { name: "clk", type: "ClockIn", redefines: { frequency_hz: 50000000 } },
      { name: "rst", type: "ResetIn" },
      { name: "spi", type: "Spi4WireController" },
    ],
    actionDefs: [command],
    performs: [{ name: "commandWrite", type: "CommandWrite" }],
  };
  return {
    name: "SpiIp",
    imports: [
      { name: "PartKinds::*" },
      { name: "PortDefs::*" },
      { name: "DesignItems::*" },
    ],
    itemDefs: [
      { name: "SpiCommand" },
      // a kind of SpiRead, which nothing here uses: shown under it, not SpiTransfer
      { name: "ReadOnce", specializes: ["SpiRead"] },
    ],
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
  const ipFolder = join(server.dir, "ip", "spi", "spi_master");
  mkdirSync(ipFolder, { recursive: true });
  writePackage(join(ipFolder, "spi_master.json"), spiIp());
  writePackage(join(server.dir, "DesignItems.json"), {
    name: "DesignItems",
    itemDefs: [{ name: "TimeStamp" }],
  });
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The Items tab's rows: [item def as shown, level, package, to do]. */
const itemsTabRows = () =>
  E(
    page,
    `[...document.querySelectorAll('#partActionsView tr[data-item-def]')].map((row) =>
      [...row.cells].slice(1, 4).map((cell) => cell.textContent)
        .concat(row.querySelector('.pk-problems').textContent))`,
  );

test("an IP's Items tab: its own, the library's and the design's, each with its level", async () => {
  await E(page, "openPartActions(null, 'SPI_MASTER', 'items')");
  const rows = await itemsTabRows();
  const shown = rows.map((row) => row.slice(0, 3));
  assert.deepEqual(
    shown.filter((row) => row[1] === "Library").map((row) => row[0]),
    [
      // its rst carries a reset's assertion and deassertion (2026-12-20)
      "Level",
      `${INDENT}Assert`,
      `${INDENT}Deassert`,
      "SpiTransfer",
      `${INDENT}SpiWrite`,
      `${INDENT}SpiRead`,
      "SpiReadData",
    ],
  );
  const readOnce = shown.find((row) => row[0].trim() === "ReadOnce");
  assert.equal(readOnce[0], `${INDENT}${INDENT}ReadOnce`); // under SpiRead
  const order = shown.map((row) => row[0].trim());
  assert.equal(order.indexOf("ReadOnce"), order.indexOf("SpiRead") + 1);
  assert.ok(
    shown.some((row) => row.join("|") === "SpiCommand|IP|SpiIp"),
    rows.join(" / "),
  );
  const stamp = rows.find((row) => row[0] === "TimeStamp");
  assert.deepEqual(stamp.slice(1, 3), ["Design", "DesignItems"]);
  assert.match(stamp[3], /an IP uses a design's definition/);
});

test("the library's rows are read only; the IP's have Rename… and ✕", async () => {
  const buttons = await E(
    page,
    `Object.fromEntries([...document.querySelectorAll('#partActionsView tr[data-item-def]')]
      .map((row) => [row.dataset.itemDef, row.querySelectorAll('button, input').length]))`,
  );
  assert.equal(buttons.SpiTransfer, 0);
  assert.equal(buttons.SpiCommand, 3); // description, Rename…, ✕
  await E(page, "closePartActions()");
});

test("the Package window says each item def's level", async () => {
  await E(page, "document.getElementById('packageBtn').click()");
  await page.waitForSelector("#pkTree .pk-def");
  const placeOf = async (qualified) => {
    await E(
      page,
      `document.querySelector('[data-id="def:${qualified}"]').click()`,
    );
    return E(page, "document.querySelector('#pkDetail .hint-s').textContent");
  };
  assert.equal(await placeOf("SpiIp::SpiCommand"), "item def · IP · SpiIp");
  assert.equal(
    await placeOf("DesignItems::TimeStamp"),
    "item def · Design · DesignItems",
  );
  await E(page, "closePackageWindow()");
});

/** The open dialog's Belongs to choices: [text, checked, disabled]. */
const placeChoices = () =>
  E(
    page,
    `[...document.querySelectorAll('dialog[open] label.ip-radio')].map((label) =>
      [label.textContent.trim(), label.querySelector('input').checked, label.querySelector('input').disabled])`,
  );

test("+ Item def in an IP: a kind of SpiWrite, belonging to the IP", async () => {
  await E(page, "openPartActions(null, 'SPI_MASTER', 'items')");
  await E(page, "document.getElementById('paAddItemDef').click()");
  await page.waitForSelector("dialog[open] input");
  assert.deepEqual(await placeChoices(), [
    ["this IP: SPI_MASTERInterfaces", true, false],
    ["the design: DroneFpgaInterfaces", false, false],
    ["a shared library: not set up yet", false, true],
  ]);
  await page.keyboard.type("SpiBurstWrite");
  await page.selectOption("dialog[open] select", "SpiWrite");
  const note = await E(
    page,
    "document.querySelector('dialog[open]').innerText",
  );
  assert.match(note, /travels wherever a SpiWrite does/);
  await E(page, "document.querySelector('dialog[open] input').focus()");
  await page.keyboard.press("Enter");
  await saved(page);
  const made = readModel(
    server.dir,
    join("ip", "spi", "spi_master", "spi_master_interfaces.json"),
  ).package.itemDefs;
  assert.deepEqual(made, [
    { name: "SpiBurstWrite", specializes: ["SpiWrite"] },
  ]);
});

test("+ Item def in an IP may still put it in the design", async () => {
  await E(page, "document.getElementById('paAddItemDef').click()");
  await page.waitForSelector("dialog[open] input");
  await page.keyboard.type("DesignOnly");
  await E(
    page,
    "[...document.querySelectorAll('dialog[open] input[type=radio]')][1].checked = true",
  );
  await E(page, "document.querySelector('dialog[open] input').focus()");
  await page.keyboard.press("Enter");
  await saved(page);
  const names = readModel(
    server.dir,
    "drone_fpga_interfaces.json",
  ).package.itemDefs.map((each) => each.name);
  assert.ok(names.includes("DesignOnly"), names.join(","));
  await E(page, "closePartActions()");
});

test("+ Item def in a design part def offers only the design", async () => {
  await E(page, `openPartActions('${TOP}', '${TOP}', 'items')`);
  await E(page, "document.getElementById('paAddItemDef').click()");
  await page.waitForSelector("dialog[open] input");
  assert.deepEqual(await placeChoices(), [
    ["the design: DroneFpgaInterfaces", true, false],
    ["a shared library: not set up yet", false, true],
  ]);
  await page.keyboard.press("Escape");
  await E(page, "closePartActions()");
});

/** Open the SPI IP's Port defs tab and press + Port def. */
async function askForPortDef() {
  await E(page, "openPartActions(null, 'SPI_MASTER', 'portDefs')");
  await E(page, "document.getElementById('paAddPortDef').click()");
  await page.waitForSelector("dialog[open] button");
}

/** Press the open dialog's button with this text. */
const press = (text) =>
  E(
    page,
    `[...document.querySelectorAll('dialog[open] button')].find((b) => b.textContent === ${JSON.stringify(text)}).click()`,
  );

/** A page expression: the open dialog says this. */
const dialogSays = (text) =>
  `document.querySelector('dialog[open]')?.innerText.includes(${JSON.stringify(text)})`;

const dialogText = () =>
  E(page, "document.querySelector('dialog[open]')?.innerText || ''");

test("+ Port def asks first: a standard protocol goes to Ports", async () => {
  await askForPortDef();
  const asked = await dialogText();
  assert.match(asked, /1\. Is it a standard protocol\?/);
  assert.match(asked, /2\. Only need to say what crosses/);
  assert.match(asked, /3\. New signals or roles/);
  assert.equal(
    await E(page, "document.activeElement.textContent"),
    "Pick it on Ports",
  );
  await page.keyboard.press("Enter"); // the first answer has the focus
  await page.waitForFunction(
    "document.querySelector('#paTabs .pk-open')?.dataset.tab === 'ports'",
  );
});

test("+ Port def: only what crosses opens New item def", async () => {
  await askForPortDef();
  await press("New item def…");
  await page.waitForFunction(dialogSays("A kind of"));
  await page.keyboard.press("Escape");
});

test("+ Port def: a protocol of its own, belonging to the IP", async () => {
  await askForPortDef();
  await press("New port def…");
  await page.waitForFunction(dialogSays("Driving side"));
  const choices = await placeChoices();
  assert.deepEqual(choices[0], ["this IP: SPI_MASTERInterfaces", true, false]);
  await E(
    page,
    `(() => { const family = document.querySelector('dialog[open] select');
      family.value = family.options[1].value;
      family.dispatchEvent(new Event('change', { bubbles: true })); })()`,
  );
  await page.fill(
    'dialog[open] input[placeholder="e.g. DshotOut"]',
    "DshotOut",
  );
  await page.fill(".pd-rows input >> nth=0", "dshot");
  await press("Create");
  await saved(page);
  const made = readModel(
    server.dir,
    join("ip", "spi", "spi_master", "spi_master_interfaces.json"),
  ).package.portDefs.map((each) => each.name);
  assert.ok(made.includes("DshotOut"), made.join(","));
  await E(page, "closePartActions()");
});

test("the Port defs tab shows the library's port def, read only, with Specialize… and its warning", async () => {
  await E(page, "openPartActions(null, 'SPI_MASTER', 'portDefs')");
  const group = '#partActionsView [data-port-def="Spi4WireController"]';
  const heading = await E(
    page,
    `document.querySelector('${group} .pa-group-heading').innerText`,
  );
  assert.match(heading, /Library, PortDefs/);
  const buttons = await E(
    page,
    `[...document.querySelectorAll('${group} button')].map((b) => b.textContent)`,
  );
  assert.deepEqual(buttons, ["Specialize…"]);
  const editable = await E(
    page,
    `[...document.querySelectorAll('${group} input, ${group} select')].filter((f) => !f.disabled).length`,
  );
  assert.equal(editable, 0);
  await E(
    page,
    `document.querySelector('${group} .pa-group-heading button').click()`,
  );
  await page.waitForFunction(dialogSays("This makes a new bus"));
  await page.keyboard.press("Escape");
  await E(page, "closePartActions()");
});

test("the Ports tab shows the settings each port gives; Port defs no longer does", async () => {
  await E(page, "openPartActions(null, 'SPI_MASTER', 'ports')");
  const settings = await E(
    page,
    `Object.fromEntries([...document.querySelectorAll('#partActionsView [data-setting]')]
      .map((field) => [field.dataset.setting, field.value]))`,
  );
  assert.equal(settings["clk.frequency_hz"], "50000000");
  assert.ok(!Object.keys(settings).some((key) => key.startsWith("spi.")));
  const active = await E(
    page,
    `document.querySelector('#partActionsView select[data-setting="rst.active"]').value`,
  );
  assert.equal(active, "", "active is a list, (unset)");
  await E(page, "openPartActions(null, 'SPI_MASTER', 'portDefs')");
  const headings = await E(
    page,
    "[...document.querySelectorAll('#partActionsView th')].map((th) => th.textContent)",
  );
  assert.ok(!headings.includes("Set on ports"), headings.join(","));
  await E(page, "closePartActions()");
});
