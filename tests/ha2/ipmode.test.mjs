// IP mode (the user, 2026-12-04): the IP button opens the banner; Create IP
// makes an IP in a folder of its own, with a clock and a reset on the left,
// and opens its window on its drawing; a port added from the drawing's menu
// lands on the side clicked, saved in the IP's folder; Load IP opens it
// again; closing the mode closes its window.
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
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
const TOP = "DroneFpga";
const IP_FILE = join("ip", "xbar", "axi_xbar", "sysml", "axi_xbar.json");
const IP_LAYOUT = join("ip", "xbar", "axi_xbar", "ha", "axi_xbar.layout.json");
let server, page;

before(async () => {
  server = await startServer(FIXTURE);
  page = await openPage(server.url, TOP);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const bannerText = () =>
  E(page, "document.getElementById('modeBanner').innerText");
const windowTitle = () =>
  E(page, "document.getElementById('paTitle').textContent");
const windowOpen = () =>
  E(page, "!document.getElementById('partActionsView').hidden");
const sideText = (side) =>
  E(page, `document.querySelector('.ipd-${side}').innerText`);

test("the IP button opens the banner, with the IP folders", async () => {
  await page.click("#ipModeBtn");
  // the folder is shown as the server names files: here, a temporary folder
  await waitFor(
    async () => /IP folders: \S*ip · 0 IP/.test(await bannerText()),
    "banner",
  );
  const text = await bannerText();
  assert.match(text, /Load IP/);
  assert.match(text, /Create IP/);
});

test("Create IP makes the folder, and opens the IP's drawing", async () => {
  await page.click('#modeBanner button:text-is("Create IP")');
  await page.waitForSelector("dialog[open]");
  await page.keyboard.type("AxiXbar");
  await page.fill('dialog[open] input[list="ipGroups"]', "xbar");
  assert.match(
    await E(
      page,
      "document.querySelector('dialog[open] .ip-folder').textContent",
    ),
    /ip\/xbar\/axi_xbar$/,
  );
  await page.keyboard.press("Enter");
  await waitFor(windowOpen, "the IP window");
  await saved(page);
  assert.ok(existsSync(join(server.dir, IP_FILE)), "the IP's model file");
  assert.match(
    await windowTitle(),
    /^IP AxiXbar \(Rtl\) · saves in .*ip\/xbar\/axi_xbar\/$/,
  );
  assert.match(await sideText("left"), /clk\s+ClockIn[\s\S]*rst\s+ResetIn/);
  const sides = readModel(server.dir, IP_LAYOUT).ports.AxiXbar;
  assert.deepEqual([sides.clk.side, sides.rst.side], ["left", "left"]);
});

test("a port added on the right side is drawn and saved there", async () => {
  // near the right side's left edge: menus by the window's edge open their
  // submenus over themselves (retrospective 2, candidate 28)
  await page.click(".ipd-right", { button: "right", position: { x: 5, y: 5 } });
  await page.click('#menu .mi:has-text("Add a port")');
  await page.click('.mi:text-is("AXI4Lite")');
  await page.click('.mi:text-is("Axi4LiteSubordinate")');
  await page.waitForSelector("dialog[open]");
  // the name field suggests one (axi4lite); the user types over it
  await page.fill("dialog[open] input[placeholder='name']", "s0");
  await page.keyboard.press("Enter");
  await waitFor(
    async () => (await sideText("right")).includes("s0"),
    "s0 drawn",
  );
  await saved(page);
  const ports = readModel(server.dir, IP_FILE).package.partDefs[0].ports;
  assert.deepEqual(ports.map((port) => [port.name, port.type]).at(-1), [
    "s0",
    "Axi4LiteSubordinate",
  ]);
  assert.equal(readModel(server.dir, IP_LAYOUT).ports.AxiXbar.s0.side, "right");
  const design = readModel(server.dir, "drone_fpga.json");
  assert.equal(
    JSON.stringify(design).includes("s0"),
    false,
    "nothing in the design's file",
  );
});

test("[+ Port] under the left ports adds one there", async () => {
  await page.click('.ipd-left .ipd-add:text-is("+ Port")');
  await page.click('.mi:text-is("AXI4Lite")');
  await page.click('.mi:text-is("Axi4LiteManager")');
  await page.waitForSelector("dialog[open]");
  await page.fill("dialog[open] input[placeholder='name']", "m0");
  await page.keyboard.press("Enter");
  await waitFor(
    async () => (await sideText("left")).includes("m0"),
    "m0 drawn",
  );
  await saved(page);
  assert.equal(readModel(server.dir, IP_LAYOUT).ports.AxiXbar.m0.side, "left");
  assert.equal(
    await E(page, "document.querySelectorAll('.ipd-add').length"),
    2,
  );
});

test("Properties… on a port of the drawing sets the reset's active level", async () => {
  await page.click('.ipd-left .ipd-port:has-text("rst")', { button: "right" });
  await page.click('#menu .mi:has-text("Properties…")');
  await page.waitForSelector("dialog[open]");
  assert.match(
    await E(page, "document.querySelector('dialog[open]').innerText"),
    /active/,
  );
  await page.keyboard.press("Escape");
});

test("Copy IP: a new version, its own action def kept by name, sides kept", async () => {
  // an action def of the IP's own, performed once (the IP owns it, 0.13)
  await E(
    page,
    "applyOp('add_part_action', {def: 'AxiXbar', action: 'Forward'})",
  );
  await saved(page);
  assert.deepEqual(
    readModel(server.dir, IP_FILE).package.partDefs[0].actionDefs.map(
      (a) => a.name,
    ),
    ["Forward"],
  );
  await page.click('#modeBanner button:text-is("Copy IP")');
  await page.waitForSelector("dialog[open] .pdc-entry");
  await page.keyboard.press("Enter");
  await page.waitForSelector(
    "dialog[open] input[placeholder^='e.g. AxiXbar_v2']",
  );
  await page.keyboard.type("AxiXbarV2");
  assert.match(
    await E(page, "document.querySelector('dialog[open]').innerText"),
    /1 action defs, its own/,
  );
  await page.keyboard.press("Enter");
  await waitFor(
    async () => /^IP AxiXbarV2/.test(await windowTitle()),
    "the copy",
  );
  await saved(page);
  const copyFile = join(
    "ip",
    "xbar",
    "axi_xbar_v2",
    "sysml",
    "axi_xbar_v2.json",
  );
  const copy = readModel(server.dir, copyFile).package;
  // each IP's action defs are its own (decision 17): same name, no clash
  assert.deepEqual(
    copy.partDefs[0].actionDefs.map((a) => a.name),
    ["Forward"],
  );
  assert.deepEqual(
    copy.partDefs[0].performs.map((perform) => perform.type),
    ["Forward"],
  );
  const copyLayout = join(
    "ip",
    "xbar",
    "axi_xbar_v2",
    "ha",
    "axi_xbar_v2.layout.json",
  );
  assert.equal(
    readModel(server.dir, copyLayout).ports.AxiXbarV2.s0.side,
    "right",
  );
  await page.click("#paClose");
});

test("Load IP opens the IP again; closing the mode closes its window", async () => {
  await page.click('#modeBanner button:text-is("Load IP")');
  await page.waitForSelector("dialog[open] .pdc-entry");
  assert.match(
    await E(page, "document.querySelector('dialog[open] .pdc-list').innerText"),
    /xbar[\s\S]*AxiXbar\s+Rtl/,
  );
  await page.keyboard.press("Enter");
  await waitFor(windowOpen, "the IP window again");
  assert.match(await windowTitle(), /^IP AxiXbar/);
  await page.click("#modeBanner .ab-close");
  await waitFor(async () => !(await windowOpen()), "the window closed");
  assert.equal(await bannerText(), "");
});
