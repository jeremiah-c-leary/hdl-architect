// The "new port + wire" gestures (core.ops.connect_new, through the server).
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, readModel, saved, startServer } from "./harness.mjs";

const SUBS = "wifi_packet_router_subsystems.json";
const FPGA = "wifi_packet_router_fpga.json";
let server, page;

before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const defOnDisk = (file, name) =>
  readModel(server.dir, file).package.partDefs.find((d) => d.name === name);
const portOnDisk = (file, def, ident) =>
  (defOnDisk(file, def).ports || []).find(
    (p) => (p.shortName || p.name) === ident,
  );
const topOnDisk = () => defOnDisk(FPGA, TOP);
const ends = (list) => (list || []).map((w) => w.ends.join(" "));
const side = (P, port) => E(page, `portLayout('${P}', '${port}').side`);

test("Ctrl+click two components: a new port on each, named after the other, wired", async () => {
  await E(page, "quickConnect('uart', 'adc_if')");
  assert.ok(portOnDisk(SUBS, "Uart", "adc_if"));
  assert.ok(portOnDisk(SUBS, "AdcInterface", "uart"));
  assert.ok(ends(topOnDisk().connections).includes("adc_if.uart uart.adc_if")); // left first
  assert.equal(await side("AdcInterface", "uart"), "right"); // facing each other
  assert.equal(await side("Uart", "adc_if"), "left");
});

test("click a port, then a component: a new port there with the matching interface", async () => {
  await E(page, "newPort('AdcInterface', 'cfg', 'right')");
  await E(page, "setPortType('AdcInterface', 'cfg', 'Axi4LiteManager')");
  await E(page, "editor.armed = { kind: 'part', part: 'adc_if', port: 'cfg' }");
  await E(page, "connectArmed({ part: 'ethernet' })");
  const p = portOnDisk(SUBS, "Ethernet", "adc_if");
  assert.equal(p.type, "Axi4LiteSubordinate");
  assert.ok(
    ends(topOnDisk().connections).includes("adc_if.cfg ethernet.adc_if"),
  );
  assert.equal(await side("Ethernet", "adc_if"), "left");
});

test("click a component's port, then the sheet edge: a new sheet port, bound", async () => {
  await E(page, "newPort('Uart', 'tx_dbg', 'right')");
  await E(page, "setPortType('Uart', 'tx_dbg', 'BitIn')");
  await E(
    page,
    "editor.armed = { kind: 'part', part: 'uart', port: 'tx_dbg' }",
  );
  await E(page, "connectArmed({ edge: 'right', y: 950 })");
  const p = portOnDisk(FPGA, TOP, "tx_dbg");
  assert.equal(p.type, "BitIn");
  assert.ok(ends(topOnDisk().bindings).includes("tx_dbg uart.tx_dbg"));
  assert.equal(
    await E(page, `sheetLayout('${TOP}').edge.tx_dbg.side`),
    "right",
  );
});

test("click a sheet port, then a component: a new port there, bound", async () => {
  await E(page, "editor.armed = { kind: 'edge', port: 'tx_dbg' }");
  await E(page, "connectArmed({ part: 'temp_if' })");
  assert.equal(portOnDisk(SUBS, "TempSensorInterface", "tx_dbg").type, "BitIn");
  assert.ok(ends(topOnDisk().bindings).includes("tx_dbg temp_if.tx_dbg"));
  // the sheet port stays on the right, where it was put (the user,
  // 2026-12-20: wiring moved it); the new port faces it
  assert.equal(
    await E(page, `sheetLayout('${TOP}').edge.tx_dbg.side`),
    "right",
  );
  assert.equal(await side("TempSensorInterface", "tx_dbg"), "right");
});

test("a port put on a part usage's right side opens on the right of its sheet", async () => {
  // the user, 2026-12-20: no wire inside yet, so the side chosen outside
  await E(page, "newPort('Uart', 'spare_r', 'right')");
  await E(page, "ensureLayout('Uart')"); // as opening its sheet does
  assert.equal(await E(page, "sheetLayout('Uart').edge.spare_r.side"), "right");
});

test("two components in one column are refused, and nothing changes", async () => {
  await saved(page).catch(() => {}); // settle any layout save from the last test
  const before = JSON.stringify(topOnDisk());
  await E(page, "quickConnect('adc_if', 'dac_if')");
  assert.match(
    await E(page, "document.getElementById('hint').textContent"),
    /same column/,
  );
  assert.equal(JSON.stringify(topOnDisk()), before);
});

const portY = (part, port) =>
  E(
    page,
    `absPort(editor.sheet, geometry(editor.sheet), {kind: "part", part: "${part}", port: "${port}"}).y`,
  );

async function dragBy(part, distance) {
  const comp = page.locator(`rect.comp[data-part="${part}"]`);
  await comp.scrollIntoViewIfNeeded();
  const box = await comp.boundingBox();
  const x = box.x + box.width / 2;
  const y = box.y + box.height / 2;
  await page.mouse.move(x, y);
  await page.mouse.down();
  await page.mouse.move(x, y + distance / 2);
  await page.mouse.move(x, y + distance);
  await page.mouse.up();
  await saved(page);
}

test("the part you drag leads: its wire partner follows, on either side", async () => {
  // the user, 2026-12-28: dragging the right-hand part moved nothing
  const right = await E(
    page,
    `sheetLayout(editor.sheet).parts.processing.col > sheetLayout(editor.sheet).parts.adc_if.col`,
  );
  assert.ok(right, "processing is right of adc_if (the old rule: left leads)");
  const before = await portY("adc_if", "processing");
  await dragBy("processing", -40);
  const after = await portY("adc_if", "processing");
  assert.ok(
    after < before - 20,
    `adc_if.processing followed: ${before} -> ${after}`,
  );
  assert.equal(
    after,
    await portY("processing", "adc_if"),
    "the wire is straight",
  );
});

const layoutOf = (part) =>
  E(
    page,
    `JSON.parse(JSON.stringify(sheetLayout(editor.sheet).parts.${part}))`,
  );

test("a part dropped onto its neighbour is pushed down, and its partner follows", async () => {
  // the user, 2026-12-29: the part moved down but its wires' ports stayed.
  // temp_if is right of Control (the left end used to win), below ethernet
  const mine = await layoutOf("temp_if");
  const offset = (await portY("temp_if", "temp_read")) - mine.y;
  const above = await layoutOf("ethernet");
  assert.equal(above.col, mine.col, "ethernet shares temp_if's column");
  await dragBy("temp_if", above.y + 5 - mine.y);
  const now = await layoutOf("temp_if");
  assert.ok(now.y >= above.y + above.h, `pushed below ethernet: ${now.y}`);
  const end = await portY("temp_if", "temp_read");
  assert.equal(end - now.y, offset, "its port moved with it");
  assert.equal(await portY("Control", "temp_if"), end, "the wire is straight");
});
