// Item defs that specialize others (schema 0.14; the user, 2026-12-05): an
// SPI IP's action gives out a SpiWrite, and the library's SPI port carries
// it with no port def of its own: since 2026-12-07 (the user) the port says
// which transaction, `write : SpiWrite` and `read : SpiRead`.
import assert from "node:assert/strict";
import { copyFileSync, writeFileSync } from "node:fs";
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
const TOP = "DroneFpga";
let server, page;

/** An SPI controller on the library's port def. */
function spiIp() {
  const master = {
    name: "SPI_MASTER",
    specializes: ["PartKinds::Rtl"],
    ports: [{ name: "spi", type: "Spi4WireController" }],
    actionDefs: [{ name: "CommandWrite" }],
    performs: [{ name: "commandWrite", type: "CommandWrite" }],
  };
  return {
    name: "SpiIp",
    imports: [{ name: "PartKinds::*" }, { name: "PortDefs::*" }],
    partDefs: [master],
  };
}

before(async () => {
  server = await startServer(FIXTURE);
  copyFileSync(
    SHIPPED_PORT_DEFS,
    join(server.dir, "library", "port_defs.json"),
  );
  writeFileSync(
    join(server.dir, "SpiIp.json"),
    JSON.stringify({ schemaVersion: "0.14", package: spiIp() }),
  );
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The texts of + Item's item def choices for CommandWrite. */
function itemDefChoices() {
  return E(
    page,
    "[...document.querySelector('[data-role=\"CommandWrite|newItemDef\"]').options].map((option) => option.textContent)",
  );
}

test("+ Item offers SpiWrite and SpiRead, by the spi port", async () => {
  await E(page, "openPartActions('SPI_MASTER', 'SPI_MASTER', 'actionDefs')");
  await E(
    page,
    "[...document.querySelectorAll('[data-action-def=CommandWrite] .pa-add button')].find((b) => b.textContent === '+ Item').click()",
  );
  await page.selectOption('[data-role="CommandWrite|newDirection"]', "out");
  const choices = await itemDefChoices();
  assert.ok(choices.includes("SpiWrite  (spi)"), choices.join(" | "));
  assert.ok(choices.includes("SpiRead  (spi)"), choices.join(" | "));
  await page.selectOption('[data-role="CommandWrite|newItemDef"]', "SpiWrite");
  await saved(page);
  const master = readModel(server.dir, "SpiIp.json").package.partDefs[0];
  assert.deepEqual(master.actionDefs[0].parameters, [
    { name: "spiWrite", direction: "out", type: "SpiWrite" },
  ]);
});

test("Perform actions sends the SpiWrite by spi's write", async () => {
  await E(page, "document.querySelector('#paTabs [data-tab=actions]').click()");
  const portRole = '[data-role="commandWrite|spiWrite|port"]';
  const ports = await E(
    page,
    `[...document.querySelector('${portRole}').options].map((option) => option.value)`,
  );
  assert.deepEqual(ports, ["", "spi"]);
  await page.selectOption(portRole, "spi");
  await saved(page);
  const master = readModel(server.dir, "SpiIp.json").package.partDefs[0];
  assert.deepEqual(
    master.flows.map((flow) => [flow.from, flow.to]),
    [["commandWrite.spiWrite", "spi.write"]],
  );
  await E(page, "closePartActions()");
});

test("a second SpiRead is named by the user, never _2; every name shown in its own column", async () => {
  await E(page, "openPartActions('SPI_MASTER', 'SPI_MASTER', 'actionDefs')");
  for (const name of ["", "payload"]) {
    await E(
      page,
      "[...document.querySelectorAll('[data-action-def=CommandWrite] .pa-add button')].find((b) => b.textContent === '+ Item').click()",
    );
    await page.selectOption('[data-role="CommandWrite|newDirection"]', "out");
    await page.selectOption('[data-role="CommandWrite|newItemDef"]', "SpiRead");
    if (name) {
      // spiRead is taken: the name is asked for
      await page.waitForSelector("dialog[open] input");
      await page.keyboard.type(name);
      await page.keyboard.press("Enter");
    }
    await saved(page);
  }
  const master = readModel(server.dir, "SpiIp.json").package.partDefs[0];
  assert.deepEqual(
    master.actionDefs[0].parameters.map((item) => item.name),
    ["spiWrite", "spiRead", "payload"],
  );
  // The item def, then the name in its own column (the user, 2026-12-12).
  const column = (number) =>
    E(
      page,
      `[...document.querySelectorAll('[data-action-def=CommandWrite] tbody tr td:nth-child(${number})')].map((cell) => cell.textContent)`,
    );
  assert.deepEqual(await column(2), ["SpiWrite", "SpiRead", "SpiRead"]);
  assert.deepEqual(await column(3), ["spiWrite", "spiRead", "payload"]);
  await E(page, "closePartActions()");
});
