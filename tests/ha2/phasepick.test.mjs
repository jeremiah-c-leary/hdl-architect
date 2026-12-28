// The phase selector on the PROCESS pane's title line (process phases,
// slice 3, 2026-12-27): it starts on All; a phase dims the activities
// outside it and its badges and heading count only the phase's rules, as
// `ha check --phase` does (the agreement test); an activity counting only
// some of its rules says which in its window.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { after, before, test } from "node:test";
import { E, TOP, openPage, startServer, waitFor } from "./harness.mjs";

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

/** `ha check --phase NAME --json`: the phase's activities and badges. */
const PYTHON = `
import json, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.phase_text import phase_json
from hdl_architect.core.process.phases import phase_named
from hdl_architect.core.process.results import Results
from hdl_architect.core.process.steps import PROCESS
phase = phase_named(sys.argv[3])
results = Results(Design(_JsonModel([sys.argv[1]]), sys.argv[2]))
print(json.dumps(phase_json(results.of_phase(PROCESS, phase), phase)))
`;

function corePhase(slug) {
  const out = execFileSync("python3", ["-c", PYTHON, server.dir, TOP, slug]);
  return JSON.parse(out.toString());
}

/** Each activity of the phase by slug, with its badge. */
function badgesOf(activities) {
  return Object.fromEntries(
    activities.flatMap((each) => [
      [each.activity, each.badge],
      ...Object.entries(badgesOf(each.activities)),
    ]),
  );
}

/** What the pane shows: each activity, dimmed or not, and its badge. */
function shownSteps() {
  return E(
    page,
    `Object.fromEntries([...document.querySelectorAll('#process [data-step]')]
      .map((step) => [step.dataset.step, {
        dimmed: step.classList.contains('pr-dimmed'),
        badge: (step.querySelector(':scope > .pr-badge > text') || {}).textContent || '',
      }]))`,
  );
}

async function pickPhase(slug) {
  await page.selectOption("#phasePick", slug);
  await waitFor(
    () => E(page, `document.getElementById('phasePick').value === '${slug}'`),
    `the ${slug} phase picked`,
  );
}

async function clickStep(slug) {
  const box = await page
    .locator(`[data-step="${slug}"] > rect`)
    .first()
    .boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

const phaseNote = () =>
  E(page, `(document.querySelector('#stepBody .sw-phase') || {}).textContent`);

test("the selector starts on All: All and the six phases, nothing dimmed", async () => {
  const options = await E(
    page,
    `[...document.querySelectorAll('#phasePick option')].map((each) => each.textContent)`,
  );
  assert.deepEqual(options, [
    "All",
    "Bid",
    "Architecture",
    "Preliminary design",
    "Simulation",
    "Build",
    "Documentation",
  ]);
  const shown = Object.values(await shownSteps());
  assert.ok(
    shown.every((each) => !each.dimmed),
    "nothing dimmed",
  );
  assert.equal(
    await E(page, `document.getElementById('phaseStatus').textContent`),
    "",
  );
});

test("a phase dims what is outside it, and its badges are ha check --phase's", async () => {
  await pickPhase("architecture");
  const core = corePhase("architecture");
  const inPhase = badgesOf(core.activities);
  const shown = await shownSteps();
  for (const [slug, step] of Object.entries(shown)) {
    assert.equal(step.dimmed, !(slug in inPhase), `${slug} dimmed`);
    if (step.dimmed) assert.equal(step.badge, "", `${slug} has no badge`);
  }
  for (const slug of [
    "define-clocks",
    "define-behaviour",
    "select-fpga-device",
  ])
    assert.equal(shown[slug].badge, inPhase[slug], slug);
  assert.ok(shown["trace-requirements"].dimmed);
  assert.ok(shown.document.dimmed);
});

test("the heading counts the phase's findings", async () => {
  await pickPhase("architecture");
  const core = corePhase("architecture");
  const status = await E(
    page,
    `document.getElementById('phaseStatus').textContent`,
  );
  assert.ok(status.startsWith(`Architecture: ${core.findings} to go`), status);
  const tip = await E(page, `document.getElementById('phaseStatus').title`);
  assert.equal(tip, `Architecture: ${core.status}`);
});

test("an activity counting only some rules in the phase says which", async () => {
  await pickPhase("architecture");
  await clickStep("define-behaviour");
  assert.equal(
    await phaseNote(),
    "In Architecture: scenario_001, scenario_003, scenario_005, scenario_006 " +
      "(a later phase counts the rest).",
  );
  await page.keyboard.press("Escape");
});

test("a dimmed activity still opens its window, which says so", async () => {
  await pickPhase("architecture");
  await clickStep("trace-requirements");
  assert.equal(
    await phaseNote(),
    "Not in Architecture: a later phase counts it.",
  );
  await pickPhase("all");
  assert.equal(await phaseNote(), undefined, "All: no phase line");
  await page.keyboard.press("Escape");
});

test("clicking the list does not fold the pane", async () => {
  await page.click("#phasePick");
  await page.keyboard.press("Escape");
  assert.equal(
    await E(page, `document.getElementById('process').hidden`),
    false,
  );
});

test("back on All, nothing is dimmed and the heading says nothing", async () => {
  await pickPhase("all");
  const shown = Object.values(await shownSteps());
  assert.ok(shown.every((each) => !each.dimmed));
  assert.equal(
    await E(page, `document.getElementById('phaseStatus').textContent`),
    "",
  );
});
