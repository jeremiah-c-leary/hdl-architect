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
const IP_FILE = join("ip", "xbar", "axi_xbar", "axi_xbar.json");
const IP_LAYOUT = join("ip", "xbar", "axi_xbar", "axi_xbar.layout.json");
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

test("Load IP opens the IP again; closing the mode closes its window", async () => {
  await page.click("#paClose");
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
