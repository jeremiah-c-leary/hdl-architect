// The PROCESS pane (processpane.js; the process outline, slice 4,
// 2026-12-19): the core's steps drawn as BPMN under SHEETS, each with its
// badge, sub-processes that fold with a real click, and badges that follow
// the model as it changes.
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

/** `ha check --activity --json`: the core's activities and badges. */
const PYTHON = `
import json, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.results import Results
from hdl_architect.core.process.steps import PROCESS
from hdl_architect.core.process.text import step_json
result = Results(Design(_JsonModel([sys.argv[1]]), sys.argv[2])).of_step(PROCESS)
print(json.dumps(step_json(result)))
`;

function coreProcess() {
  const out = execFileSync("python3", ["-c", PYTHON, server.dir, TOP]);
  return JSON.parse(out.toString());
}

/** Every step under `step`, depth first. */
function walk(step) {
  return step.activities.flatMap((inner) => [inner, ...walk(inner)]);
}

/** What the pane shows: each step's badge ("" when it has none). */
function shownBadges() {
  return E(
    page,
    `Object.fromEntries([...document.querySelectorAll('#process [data-step]')]
      .map((step) => [step.dataset.step,
        (step.querySelector(':scope > .pr-badge > text') || {}).textContent || '']))`,
  );
}

function expectedBadge(step) {
  return step.greyed || step.badge === "–" ? "" : step.badge;
}

const isOpen = (step) =>
  E(page, `!!document.querySelector('[data-step="${step}"] .pr-header')`);

async function clickStep(selector) {
  const box = await page.locator(selector).boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

test("the pane draws every step of the core's process, with its badge", async () => {
  const steps = walk(coreProcess());
  const shown = await shownBadges();
  const opens = await Promise.all(
    steps.map((step) =>
      step.activities.length ? isOpen(step.activity) : true,
    ),
  );
  assert.ok(opens.every(Boolean), "every sub-process starts open");
  for (const step of steps.filter((each) => !each.activities.length))
    assert.equal(shown[step.activity], expectedBadge(step), step.activity);
});

test("a greyed step has no badge", async () => {
  const shown = await shownBadges();
  for (const slug of ["scaffold-design", "implement", "build", "sdd"])
    assert.equal(shown[slug], "", slug);
  const greyed = await E(
    page,
    "document.querySelector('[data-step=\"build\"]').classList.contains('pr-greyed')",
  );
  assert.ok(greyed);
});

test("clicking a sub-process's header folds it: ⊞ and the sum of its findings", async () => {
  const detail = walk(coreProcess()).find(
    (step) => step.activity === "detail-architecture",
  );
  await clickStep('[data-step="detail-architecture"] .pr-header');
  assert.equal(await isOpen("detail-architecture"), false);
  const folded = await E(
    page,
    `(() => { const step = document.querySelector('[data-step="detail-architecture"]');
      return { plus: !!step.querySelector('.pr-plus'),
               badge: step.querySelector('.pr-badge > text').textContent,
               inner: !!document.querySelector('[data-step="define-clocks"]') }; })()`,
  );
  assert.deepEqual(folded, {
    plus: true,
    badge: detail.badge,
    inner: false,
  });
  await clickStep('[data-step="detail-architecture"]');
  assert.equal(await isOpen("detail-architecture"), true);
});

test("the badges follow the model: a new FPGA port no hardware is wired to", async () => {
  const badge = async () => (await shownBadges())["create-system-model"];
  const before = await badge();
  await E(
    page,
    `applyOp('add_port', { def: '${TOP}', name: 'spare_out', type: 'BitOut' })`,
  );
  await saved(page);
  await waitFor(async () => (await badge()) !== before, "the badge changes");
  assert.equal(
    await badge(),
    expectedBadge(
      walk(coreProcess()).find(
        (step) => step.activity === "create-system-model",
      ),
    ),
  );
});

// the word Process: the heading's middle is the phase list (phasepick.js)
const ON_THE_WORD = { position: { x: 20, y: 6 } };

test("the PROCESS heading folds the pane", async () => {
  await page.click("#processHeading", ON_THE_WORD);
  assert.equal(
    await E(page, "document.getElementById('process').hidden"),
    true,
  );
  await page.click("#processHeading", ON_THE_WORD);
  assert.equal(
    await E(page, "document.getElementById('process').hidden"),
    false,
  );
});
