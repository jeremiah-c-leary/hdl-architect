// Names scoped by package (decision 17) in HA 2: two libraries may each have
// a `uart`, and two IPs may each own a `ForwardRead`. Lists show a name bare
// while it means one definition, else qualified; a name written inside a part
// def means that part def's own definition first.
import assert from "node:assert/strict";
import { writeFileSync } from "node:fs";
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
const TOP = "DroneFpga";
let server, page;

/** One model file of one package. */
function writePackage(dir, sysmlPackage) {
  const file = join(dir, `${sysmlPackage.name}.json`);
  writeFileSync(
    file,
    JSON.stringify({ schemaVersion: "0.13", package: sysmlPackage }),
  );
}

/** A library with an Rtl part def `uart`. */
function uartLibrary(name) {
  return {
    name,
    imports: [{ name: "PartKinds::*" }],
    partDefs: [{ name: "uart", specializes: ["PartKinds::Rtl"] }],
  };
}

/** An IP that owns its ForwardRead and performs it. */
function crossbar(name) {
  const definition = {
    name,
    specializes: ["PartKinds::Rtl"],
    actionDefs: [{ name: "ForwardRead" }],
    performs: [{ name: "fwd", type: "ForwardRead" }],
  };
  return {
    name: `${name}Ip`,
    imports: [{ name: "PartKinds::*" }],
    partDefs: [definition],
  };
}

before(async () => {
  server = await startServer(FIXTURE);
  writePackage(server.dir, uartLibrary("vendor_lib"));
  writePackage(server.dir, uartLibrary("user_lib"));
  writePackage(server.dir, crossbar("XbarM2"));
  writePackage(server.dir, crossbar("XbarM3"));
  writePackage(server.dir, {
    name: "Design",
    actionDefs: [{ name: "ForwardWrite" }],
  });
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

test("two uarts are listed by their qualified names; a unique name stays bare", async () => {
  const names = await E(page, "partDefNames()");
  assert.ok(names.includes("user_lib::uart"), names.join(","));
  assert.ok(names.includes("vendor_lib::uart"), names.join(","));
  assert.ok(!names.includes("uart"));
  assert.ok(names.includes("XbarM2"));
  assert.equal(await E(page, "partDef('uart')"), null); // ambiguous: no guess
});

test("a name written in a part def means its own action def first", async () => {
  const own = await E(
    page,
    "actionDef('ForwardRead', 'XbarM3') === partDef('XbarM3').actionDefs[0]",
  );
  assert.ok(own);
  const keys = await E(
    page,
    "['XbarM2', 'XbarM3'].map((name) => typeKey(partDef(name).performs[0]))",
  );
  assert.deepEqual(keys, ["XbarM2::ForwardRead", "XbarM3::ForwardRead"]);
});

/** The action def headings of the shown part def's Action defs tab. */
const tabHeadings = () =>
  E(
    page,
    "[...document.querySelectorAll('#partActionsView .pa-group-heading b')].map((b) => b.textContent)",
  );

test("each IP's Action defs tab shows its own ForwardRead, by its bare name", async () => {
  await E(page, "openPartActions('XbarM3', 'XbarM3', 'actionDefs')");
  // then the design's unused ones: Design's ForwardWrite, bare while XbarM3 has none
  assert.deepEqual(await tabHeadings(), ["ForwardRead", "ForwardWrite"]);
  const shown = await E(
    page,
    "document.getElementById('partActionsView').innerText",
  );
  assert.doesNotMatch(shown, /XbarM2::ForwardRead/);
  await E(page, "closePartActions()");
});

test("an IP makes its own ForwardWrite though a package has one", async () => {
  await E(page, "openPartActions('XbarM3', 'XbarM3', 'actionDefs')");
  await E(page, "document.getElementById('paAddActionDef').click()");
  await page.keyboard.type("ForwardWrite");
  await page.keyboard.press("Enter");
  await saved(page);
  const owned = readModel(server.dir, "XbarM3Ip.json").package.partDefs[0]
    .actionDefs;
  assert.deepEqual(
    owned.map((each) => each.name),
    ["ForwardRead", "ForwardWrite"],
  );
  await E(page, "closePartActions()");
});

test("in its own window an IP's action defs are all bare, clashing or not", async () => {
  // ForwardWrite: the design's package has one too; ForwardRead: XbarM2 has one
  await E(page, "openPartActions('XbarM3', 'XbarM3', 'actionDefs')");
  // ...and the design's unused ForwardWrite qualified: here the bare name is XbarM3's
  assert.deepEqual(await tabHeadings(), [
    "ForwardRead",
    "ForwardWrite",
    "Design::ForwardWrite",
  ]);
  await E(page, "closePartActions()");
});

test("+ Perform action on its own clashing ForwardWrite suggests forwardWrite", async () => {
  // the key is XbarM3::ForwardWrite (the design has a ForwardWrite too); a
  // name made from the key was never legal, and the page looped for ever
  await E(page, "openPartActions('XbarM3', 'XbarM3', 'actions')");
  await E(
    page,
    "document.querySelector('[data-role=\"XbarM3::ForwardWrite|addPerform\"]').click()",
  );
  await page.waitForSelector("dialog[open] input");
  assert.equal(
    await E(page, "document.querySelector('dialog[open] input').value"),
    "forwardWrite",
  );
  await page.keyboard.press("Enter");
  await saved(page);
  const xbar = readModel(server.dir, "XbarM3Ip.json").package.partDefs[0];
  assert.ok(
    xbar.performs.some(
      (each) => each.name === "forwardWrite" && each.type === "ForwardWrite",
    ),
  );
  await E(page, "closePartActions()");
});
