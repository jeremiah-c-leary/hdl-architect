// Each part usage has its own port layout (the user, 2026-12-06: "When I
// swap the ports on the _2 part usage, the ports swap sides on the first
// part usage. Each part usage needs to be independent."): sides and
// positions are kept with the part in its sheet's layout; the part def's
// layout is only the default a new part usage starts from, and changing it
// leaves existing part usages alone.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { E, TOP, openPage, readModel, saved, startServer } from "./harness.mjs";

let server, page;
const FIRST = "uart";
const SECOND = "uart_2";

before(async () => {
  server = await startServer();
  page = await openPage(server.url);
  const def = await E(page, `partType('${TOP}', '${FIRST}')`);
  const place = await E(page, `sheetLayout('${TOP}').parts['${FIRST}']`);
  await E(
    page,
    `applyOp('add_part', { sheet: '${TOP}', name: '${SECOND}', def: '${def}' }, () => {
      sheetLayout('${TOP}').parts['${SECOND}'] = { col: ${place.col}, y: ${place.y + place.h + 60}, h: 80 };
    })`,
  );
  await saved(page);
  await E(page, "render()");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

const ports = () =>
  E(page, `portsOfDef(partType('${TOP}', '${FIRST}')).map((p) => p.name)`);
const placeOf = (part, port) =>
  E(page, `({ ...partPortLayout('${TOP}', '${part}', '${port}') })`);
const sides = async (part) => {
  const found = {};
  for (const port of await ports())
    found[port] = (await placeOf(part, port)).side;
  return found;
};

test("a second part usage starts from the part def's layout", async () => {
  assert.deepEqual(await sides(SECOND), await sides(FIRST));
});

test("flipping one part usage leaves the other alone", async () => {
  const before = await sides(FIRST);
  await E(page, `flipComponent('${TOP}', '${SECOND}')`);
  await saved(page);
  assert.deepEqual(await sides(FIRST), before, "the first is unchanged");
  const flipped = await sides(SECOND);
  for (const [port, side] of Object.entries(before))
    assert.notEqual(flipped[port], side, `${SECOND}.${port} flipped`);
});

test("moving one port of one part usage leaves the other's alone", async () => {
  const [port] = await ports();
  const firstBefore = await placeOf(FIRST, port);
  await E(
    page,
    `partPortLayout('${TOP}', '${SECOND}', '${port}').offset += 40`,
  );
  assert.deepEqual(await placeOf(FIRST, port), firstBefore);
});

test("the part def's layout changing leaves existing part usages alone", async () => {
  const def = await E(page, `partType('${TOP}', '${FIRST}')`);
  const [port] = await ports();
  const before = await placeOf(FIRST, port);
  await E(
    page,
    `portLayout('${def}', '${port}').side = portLayout('${def}', '${port}').side === 'left' ? 'right' : 'left'`,
  );
  await E(page, "render()");
  assert.deepEqual(await placeOf(FIRST, port), before);
});

test("the layout is saved with the part, in its sheet's layout file", async () => {
  await E(page, "changed()");
  await saved(page);
  const onDisk = readModel(server.dir, "wifi_packet_router_fpga.layout.json");
  const second = onDisk.sheets[TOP].parts[SECOND];
  assert.ok(second.ports, "the part's own ports, in the sheet's layout file");
  assert.deepEqual(
    Object.keys(second.ports).sort(),
    (await ports()).slice().sort(),
  );
});

test("renaming a port moves its place in every part usage", async () => {
  const def = await E(page, `partType('${TOP}', '${FIRST}')`);
  const [port] = await ports();
  const before = await placeOf(SECOND, port);
  await E(page, `renamePort('${def}', '${port}', '${port}_x')`);
  await saved(page);
  const own = await E(page, `sheetLayout('${TOP}').parts['${SECOND}'].ports`);
  assert.deepEqual(own[`${port}_x`], before);
  assert.equal(own[port], undefined);
  await E(page, `renamePort('${def}', '${port}_x', '${port}')`);
  await saved(page);
});
