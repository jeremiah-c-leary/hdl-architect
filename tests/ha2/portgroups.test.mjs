// The Port usages tab, grouped by port def (the user, 2026-12-10): each
// group has a column per setting of its port def, edited in its cell. A
// number is saved on Enter or on leaving the box (Tab keeps going, field to
// field); one that is not a number is not saved, and the box says why.
import assert from "node:assert/strict";
import { readdirSync } from "node:fs";
import { after, before, test } from "node:test";
import { E, TOP, openPage, readModel, saved, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** [part, def, clock]: a part whose def has a ClockIn port. */
function partWithClockIn() {
  return E(
    page,
    `partsOf('${TOP}').map((part) => [part.name, partType('${TOP}', part.name)])
      .map(([part, def]) => [part, def, portsOfDef(def).find((port) => port.type === 'ClockIn')])
      .filter(([, , port]) => port)
      .map(([part, def, port]) => [part, def, port.name])[0]`,
  );
}

async function portOnDisk(def, name) {
  const files = readdirSync(server.dir, { recursive: true }).filter(
    (file) => file.endsWith(".json") && !file.endsWith(".layout.json"),
  );
  for (const file of files) {
    const found = (readModel(server.dir, file).package?.partDefs || []).find(
      (each) => each.name === def,
    );
    if (found) return found.ports.find((port) => port.name === name);
  }
  return null;
}

test("a group per port def, in the order each first appears, with its own columns", async () => {
  const [part, def] = await partWithClockIn();
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const shown = await E(
    page,
    `[...document.querySelectorAll('#paBody [data-port-def]')].map((group) => [
      group.dataset.portDef,
      [...group.querySelectorAll('tr[data-port]')].map((row) => row.dataset.port),
    ])`,
  );
  const expected = await E(
    page,
    `(() => {
      const groups = new Map();
      for (const port of portsOfDef('${def}')) {
        const key = typeKey(port);
        if (!groups.has(key)) groups.set(key, []);
        groups.get(key).push(portId(port));
      }
      return [...groups.entries()];
    })()`,
  );
  assert.deepEqual(shown, expected);
  const clockHeadings = await E(
    page,
    `[...document.querySelectorAll('#paBody [data-port-def="ClockIn"] th')].map((th) => th.textContent)`,
  );
  assert.deepEqual(clockHeadings, [
    "",
    "Port",
    "differential",
    "frequency_hz",
    "duty_cycle",
    "",
  ]);
  await E(page, "closePartActions()");
});

test("a number typed in its cell: Tab saves it and goes on; not a number is not saved", async () => {
  const [part, def, clock] = await partWithClockIn();
  await E(page, `openPartActions('${part}', '${def}', 'ports')`);
  const frequency = `#paBody input[data-setting="${clock}.frequency_hz"]`;
  await page.click(frequency);
  await page.keyboard.press("Control+a");
  await page.keyboard.type("125000000");
  await page.keyboard.press("Tab");
  await saved(page);
  assert.equal((await portOnDisk(def, clock)).redefines.frequency_hz, 125e6);
  await page.waitForFunction(
    `document.activeElement?.dataset.setting === "${clock}.duty_cycle"`,
  );
  await page.keyboard.type("fifty");
  await page.keyboard.press("Enter");
  const duty = `#paBody input[data-setting="${clock}.duty_cycle"]`;
  assert.ok(
    await E(
      page,
      `document.querySelector('${duty}').classList.contains('pa-setting-bad')`,
    ),
  );
  assert.equal((await portOnDisk(def, clock)).redefines.duty_cycle, undefined);
  await page.fill(duty, "");
  await page.click(frequency);
  await page.keyboard.press("Control+a");
  await page.keyboard.press("Delete");
  await page.keyboard.press("Enter");
  await saved(page);
  assert.equal(
    (await portOnDisk(def, clock)).redefines?.frequency_hz,
    undefined,
    "blank: the default applies",
  );
  await E(page, "closePartActions()");
});
