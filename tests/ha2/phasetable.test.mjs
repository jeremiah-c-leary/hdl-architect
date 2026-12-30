// The [Phases…] window (process phases, slice 4, 2026-12-27; the mockup in
// docs/process-phases-table.md): every activity by every phase, its cells
// as `ha check --phases --json` gives them (the agreement test), worked by
// mouse and by keyboard; a cell opens the activity window on that phase's
// rules, and the table comes back when it closes.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { after, before, test } from "node:test";
import { E, TOP, openPage, saved, startServer, waitFor } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
  await page.waitForSelector("svg.process");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** `ha check --phases --json`, and each phase's foot (GET /api/process). */
const PYTHON = `
import json, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.phase_text import process_json, table_json
from hdl_architect.core.process.results import Results
results = Results(Design(_JsonModel([sys.argv[1]]), sys.argv[2]))
feet = [each["footer"] for each in process_json(results)["phases"]]
print(json.dumps({**table_json(results), "feet": feet}))
`;

function coreTable() {
  const out = execFileSync("python3", ["-c", PYTHON, server.dir, TOP]);
  return JSON.parse(out.toString());
}

/** Each task's cells by activity: [mark, ...] in phase order. */
function coreCells(activities) {
  return Object.fromEntries(
    activities.flatMap((each) => [
      ...(each.cells.length
        ? [[each.activity, each.cells.map((cell) => cell.mark)]]
        : []),
      ...Object.entries(coreCells(each.activities)),
    ]),
  );
}

function shownCells() {
  return E(
    page,
    `(() => {
      const found = {};
      for (const cell of document.querySelectorAll('#phasesBody td[data-activity]'))
        (found[cell.dataset.activity] ||= []).push(cell.firstChild.textContent);
      return found;
    })()`,
  );
}

const shownText = (selector) =>
  E(
    page,
    `[...document.querySelectorAll('${selector}')].map((each) => each.textContent)`,
  );

const isShown = (id) => E(page, `!document.getElementById('${id}').hidden`);
const focused = () =>
  E(
    page,
    `(({ activity, phase }) => ({ activity, phase }))(document.activeElement.dataset)`,
  );

async function openTable() {
  if (!(await isShown("phasesView"))) await page.click("#phasesOpen");
  await waitFor(() => isShown("phasesView"), "the Phases window");
}

async function closeAll() {
  for (const id of ["stepView", "phasesView"])
    if (await isShown(id)) {
      await page.keyboard.press("Escape");
      await page.waitForTimeout(50);
    }
}

async function pickPhase(slug) {
  await page.selectOption("#phasePick", slug);
}

async function clickCell(activity, phase) {
  const cell = `#phasesBody td[data-activity="${activity}"][data-phase="${phase}"]`;
  const box = await page.locator(cell).boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await waitFor(() => isShown("stepView"), "the activity window");
}

test("[Phases…] opens the table: its cells are ha check --phases'", async () => {
  await openTable();
  const core = coreTable();
  assert.deepEqual(await shownCells(), coreCells(core.activities));
  const heads = await shownText("#phasesBody th[data-phase]");
  assert.deepEqual(
    heads,
    core.phases.map((each) => (each.green ? `${each.name} ✓` : each.name)),
  );
  const feet = await shownText("#phasesBody .pt-foot td");
  assert.deepEqual(feet.slice(1), core.feet);
  await closeAll();
});

test("rows are indented by sub-process; a sub-process's row has no cells", async () => {
  await openTable();
  const names = await shownText("#phasesBody .pt-sub .pt-name");
  assert.deepEqual(names, [
    "Create Quote",
    "Develop",
    "Detail Architecture",
    "Document",
  ]);
  const inside = await E(
    page,
    `document.querySelector('#phasesBody td[data-activity="define-clocks"]').parentElement.firstChild.className`,
  );
  assert.ok(inside.includes("pt-depth-2"), inside);
  const behaviour = await E(
    page,
    `document.querySelector('#phasesBody td[data-activity="define-behaviour"][data-phase="architecture"]').textContent`,
  );
  assert.match(behaviour, /\(3 of 7 rules\)$/);
  await closeAll();
});

test("the focus starts on the picked phase's first cell to do; arrows move it", async () => {
  await pickPhase("architecture");
  await openTable();
  assert.deepEqual(await focused(), {
    activity: "create-system-model",
    phase: "architecture",
  });
  await page.keyboard.press("ArrowDown");
  await page.keyboard.press("ArrowRight");
  assert.deepEqual(await focused(), {
    activity: "decompose-fpga",
    phase: "preliminary-design",
  });
  await page.keyboard.press("ArrowUp");
  await page.keyboard.press("ArrowUp");
  assert.equal((await focused()).activity, "create-system-model", "stops");
  const underlined = await shownText("#phasesBody th.pt-picked");
  assert.deepEqual(underlined, ["Architecture"]);
  await closeAll();
  await pickPhase("all");
});

test("Enter opens the activity window on that phase; Escape brings the table back", async () => {
  await pickPhase("all");
  await openTable();
  for (let index = 0; index < 4; index++)
    await page.keyboard.press("ArrowDown");
  assert.deepEqual(await focused(), {
    activity: "import-requirements",
    phase: "bid",
  });
  await page.keyboard.press("ArrowRight");
  await page.keyboard.press("Enter");
  await waitFor(() => isShown("stepView"), "the activity window");
  assert.equal(await isShown("phasesView"), false, "the table steps aside");
  const title = await E(
    page,
    `document.getElementById('stepTitle').textContent`,
  );
  assert.equal(title, "Import Requirements (task) · Architecture");
  await page.keyboard.press("Escape");
  await waitFor(() => isShown("phasesView"), "the table back");
  assert.deepEqual(await focused(), {
    activity: "import-requirements",
    phase: "architecture",
  });
  await page.keyboard.press("Escape");
  assert.equal(await isShown("phasesView"), false, "Escape closes the table");
});

test("a cell's window counts only that phase's rules; the rest are under Later phases", async () => {
  await openTable();
  await clickCell("define-behaviour", "architecture");
  const counted = await shownText(
    "#stepBody .sw-rule code, #stepBody .sw-done .sw-rule-count code",
  );
  assert.deepEqual([...counted].sort(), [
    "scenario_003",
    "scenario_005",
    "scenario_006",
  ]);
  const later = await shownText("#stepBody .sw-later .sw-rule-count");
  assert.deepEqual([...later].sort(), [
    "item_001 · Preliminary design",
    "scenario_001 · Preliminary design",
    "scenario_002 · Preliminary design",
    "scenario_004 · Preliminary design",
  ]);
  const command = await shownText("#stepBody .sw-command code");
  assert.equal(command[0], "ha check --phase architecture");
  await closeAll();
});

test("a · cell's window says the activity is not in the phase", async () => {
  await openTable();
  await clickCell("trace-requirements", "bid");
  const note = await shownText("#stepBody .sw-phase");
  assert.deepEqual(note, ["Not in Bid: a later phase counts it."]);
  const later = await shownText("#stepBody .sw-later .sw-rule-count");
  assert.deepEqual(later, [
    "requirement_002 · Preliminary design",
    "requirement_003 · Preliminary design",
  ]);
  await closeAll();
});

test("a task clicked in the pane counts the pane's phase the same way", async () => {
  await pickPhase("architecture");
  const box = await page
    .locator('#process [data-step="define-behaviour"] > rect')
    .boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
  await waitFor(() => isShown("stepView"), "the activity window");
  assert.equal(
    (await shownText("#stepBody .sw-later .sw-rule-count")).length,
    4,
  );
  await pickPhase("all");
  assert.equal(
    (await shownText("#stepBody .sw-later")).length,
    0,
    "All: every rule counts",
  );
  await closeAll();
});

test("the table follows the model while it is open", async () => {
  await openTable();
  const cell = async () => (await shownCells())["create-system-model"][0];
  const before = await cell();
  await E(
    page,
    `applyOp('add_port', { def: '${TOP}', name: 'spare_out', type: 'BitOut' })`,
  );
  await saved(page);
  await waitFor(async () => (await cell()) !== before, "the cell changes");
  assert.deepEqual(await shownCells(), coreCells(coreTable().activities));
  await closeAll();
});
