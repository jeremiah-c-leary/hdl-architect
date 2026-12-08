// A design's item def named like the library's (as the drone's SpiRead was,
// made before HA's library had one): the Items tab lists it by its
// qualified name, and its ✕ and description act on it, not on the
// library's. The namesake is one nothing in the library refers to: since
// 2026-12-07 the library's SPI port def has `read : SpiRead`, and a design's
// own SpiRead would make that reference ambiguous (decision 17).
import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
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
const NAMESAKE = "SpiFlush";
const OWN = `DesignItems::${NAMESAKE}`;
let server, page;

/** The design's own package, with its own namesake. */
function designItems() {
  return {
    name: "DesignItems",
    itemDefs: [{ name: NAMESAKE }, { name: "Keep" }],
  };
}

/** The shipped library, with a namesake item def nothing refers to. */
function libraryWithNamesake() {
  const library = JSON.parse(readFileSync(SHIPPED_PORT_DEFS, "utf8"));
  library.package.itemDefs.push({ name: NAMESAKE });
  return JSON.stringify(library);
}

before(async () => {
  server = await startServer(FIXTURE);
  writeFileSync(
    join(server.dir, "library", "port_defs.json"),
    libraryWithNamesake(),
  );
  writeFileSync(
    join(server.dir, "DesignItems.json"),
    JSON.stringify({ schemaVersion: "0.14", package: designItems() }),
  );
  page = await openPage(server.url, TOP);
  await E(page, "window.confirm = () => true");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The Items tab's item def names, as shown. */
const rowNames = () =>
  E(
    page,
    "[...document.querySelectorAll('#partActionsView tr[data-item-def]')].map((row) => row.dataset.itemDef)",
  );

/** The design's item defs, as saved. */
const savedItemDefs = () =>
  readModel(server.dir, "DesignItems.json").package.itemDefs.map(
    (each) => each.name,
  );

test("the design's namesake is listed by its qualified name", async () => {
  await E(page, `openPartActions('${TOP}', '${TOP}', 'items')`);
  const names = await rowNames();
  assert.ok(names.includes(OWN), names.join(","));
  assert.ok(!names.includes(NAMESAKE), names.join(","));
});

test("its description is saved on it, not on the library's", async () => {
  const field = `#partActionsView tr[data-item-def="${OWN}"] input`;
  await page.fill(field, "The drone's own.");
  await page.press(field, "Tab");
  await saved(page);
  const own = readModel(server.dir, "DesignItems.json").package.itemDefs[0];
  assert.equal(own.doc, "The drone's own.");
});

test("its ✕ deletes it; the library's stays", async () => {
  await E(
    page,
    `document.querySelector('#partActionsView tr[data-item-def="${OWN}"] button[title^="Delete"]').click()`,
  );
  await saved(page);
  assert.deepEqual(savedItemDefs(), ["Keep"]);
  assert.ok(existsSync(join(server.dir, "library", "port_defs.json")));
  const library = readModel(server.dir, join("library", "port_defs.json"));
  const names = library.package.itemDefs.map((each) => each.name);
  assert.ok(names.includes(NAMESAKE));
  assert.ok(!(await rowNames()).includes(OWN));
});
