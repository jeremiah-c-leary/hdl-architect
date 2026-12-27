// A process step's window (stepwindow.js, stepgo.js; the process outline,
// slice 5, 2026-12-19): clicking a step opens it with its coverage, To do
// and Done as the core says, and each [Go] opens the place the finding is
// fixed. Real mouse clicks and keys.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { copyFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import {
  E,
  HERE,
  TOP,
  openPage,
  saved,
  startServer,
  waitFor,
} from "./harness.mjs";

const LIBRARY = join(HERE, "..", "..", "src", "hdl_architect", "library");

let server, page;
before(async () => {
  server = await startServer();
  copyFileSync(
    join(LIBRARY, "part_metadata.json"),
    join(server.dir, "part_metadata.json"),
  );
  defineStandard();
  page = await openPage(server.url);
  await page.waitForSelector("svg.process");
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** One standard to pick in Properties…, defined as `ha op` would. */
function defineStandard() {
  const words = [
    "op",
    "define_interface_standard",
    `top=${TOP}`,
    "name=JESD8C_01",
    "standardName=LVCMOS 3.3 V",
    "documentNumber=JESD8C.01",
    "--path",
    server.dir,
  ];
  execFileSync(process.env.HA_CMD || "ha", words);
}

const PYTHON = `
import json, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.results import Results
from hdl_architect.core.process.steps import step_named
from hdl_architect.core.process.text import step_json
design = Design(_JsonModel([sys.argv[1]]), sys.argv[2])
print(json.dumps(step_json(Results(design).of_step(step_named(sys.argv[3])))))
`;

/** The core's result for one activity (`ha check --activity NAME --json`). */
function coreStep(slug) {
  const out = execFileSync("python3", ["-c", PYTHON, server.dir, TOP, slug]);
  return JSON.parse(out.toString());
}

async function clickAt(selector) {
  const target = page.locator(selector).first();
  await target.scrollIntoViewIfNeeded();
  const box = await target.boundingBox();
  await page.mouse.click(box.x + box.width / 2, box.y + box.height / 2);
}

async function openStep(slug) {
  await clickAt(`#process [data-step="${slug}"] > rect`);
  await page.waitForSelector("#stepView:not([hidden])");
}

const text = (selector) =>
  E(page, `document.querySelector(${JSON.stringify(selector)}).textContent`);

const ruleIds = (selector) =>
  E(
    page,
    `[...document.querySelectorAll(${JSON.stringify(selector)})].map((each) => each.dataset.rule)`,
  );

const isHidden = (id) => E(page, `document.getElementById('${id}').hidden`);

async function closeWindows() {
  for (let tries = 0; tries < 4; tries++) await page.keyboard.press("Escape");
}

test("a step's window says what it is for, its coverage, To do and Done, as the core", async () => {
  const core = coreStep("create-system-model");
  await openStep("create-system-model");
  assert.equal(await text("#stepTitle"), "Create System Model (task)");
  assert.match(
    await text(".sw-purpose"),
    /^Create Quote › Create System Model: the FPGA in its system/,
  );
  const passed = core.rules.reduce((total, rule) => total + rule.passed, 0);
  const checked = core.rules.reduce((total, rule) => total + rule.checked, 0);
  const percent = Math.round((100 * passed) / checked);
  assert.match(
    await text(".sw-coverage"),
    new RegExp(`${passed} of ${checked} checks pass \\(${percent}%\\)`),
  );
  const open = (rule) => rule.findings.length || rule.blocked;
  assert.deepEqual(
    await ruleIds(".sw-rule"),
    core.rules.filter(open).map((rule) => rule.id),
  );
  assert.deepEqual(
    await ruleIds(".sw-done-rule"),
    core.rules.filter((rule) => !open(rule)).map((rule) => rule.id),
  );
  const marked = await E(
    page,
    "document.querySelector('[data-step=\"create-system-model\"]').classList.contains('pr-current')",
  );
  assert.ok(marked, "the pane marks the step");
  await closeWindows();
});

test("a rule's findings: five, then ▸ more shows them all", async () => {
  const core = coreStep("create-system-model");
  const rule = core.rules.find((each) => each.id === "standard_001");
  await openStep("create-system-model");
  const rows = () =>
    E(
      page,
      "document.querySelectorAll('[data-rule=\"standard_001\"] .sw-finding').length",
    );
  assert.equal(await rows(), 5);
  await clickAt('[data-rule="standard_001"] .sw-more');
  assert.equal(await rows(), rule.findings.length);
  await closeWindows();
});

test("the first [Go] has the focus; Enter opens the port's Properties…", async () => {
  const core = coreStep("create-system-model");
  const first = core.rules.find((each) => each.id === "standard_001")
    .findings[0];
  await openStep("create-system-model");
  assert.equal(await E(page, "document.activeElement.textContent"), "Go");
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]");
  assert.match(
    await text("dialog[open]"),
    new RegExp(`Port ${first.target.def}\\.${first.target.port}`),
  );
  assert.equal(
    await isHidden("stepView"),
    false,
    "the step window stays under Properties…",
  );
  await page.keyboard.press("Escape");
  await page.waitForSelector("dialog[open]", { state: "detached" });
  assert.equal(await isHidden("stepView"), false, "Cancel: back on the step");
  await closeWindows();
});

test("Save in Properties… brings you back: the row is gone, the next [Go] has the focus", async () => {
  const findings = coreStep("create-system-model").rules.find(
    (each) => each.id === "standard_001",
  ).findings;
  await openStep("create-system-model");
  const pill = () => text('[data-rule="standard_001"] .sw-pill');
  const before = Number(await pill());
  await page.keyboard.press("Enter");
  await page.waitForSelector("dialog[open]");
  await page.selectOption("dialog[open] select.ps-standard", "JESD8C_01");
  await page.check('dialog[open] .ps-fixed input[value="yes"]');
  await page.click("dialog[open] button.dlg-primary");
  await saved(page);
  await waitFor(
    async () => Number(await pill()) === before - 1,
    "one finding fewer",
  );
  assert.equal(await isHidden("stepView"), false);
  assert.equal(await E(page, "document.activeElement.textContent"), "Go");
  const nextPlace = await E(
    page,
    "document.activeElement.closest('tr').textContent",
  );
  assert.match(nextPlace, new RegExp(findings[1].target.def));
  await closeWindows();
});

test("[Go] to a port's row in the part def window's [Port usages]", async () => {
  const finding = coreStep("define-clocks").rules.find(
    (each) => each.id === "clock_002",
  ).findings[0];
  await openStep("define-clocks");
  await clickAt('[data-rule="clock_002"] .sw-go button');
  assert.equal(await isHidden("partActionsView"), false);
  const row = await E(
    page,
    "document.querySelector('#partActionsView .go-row').dataset.port",
  );
  assert.equal(row, finding.target.port);
  assert.equal(await isHidden("stepView"), true, "the step window steps aside");
  await page.keyboard.press("Escape");
  await waitFor(
    async () => !(await isHidden("stepView")),
    "closing the part def window brings the step window back",
  );
  assert.equal(await isHidden("partActionsView"), true);
  assert.match(await text("#stepTitle"), /Define clocks/i);
  await closeWindows();
});

test("[Go] to a sheet closes the step window; to the Package window and to the CDC window's [Crossings]", async () => {
  const sheet = coreStep("decompose-fpga").rules.find(
    (each) => each.id === "port_003",
  ).findings[0];
  await openStep("decompose-fpga");
  await clickAt('[data-rule="port_003"] .sw-go button');
  assert.equal(await E(page, "editor.sheet"), sheet.target.sheet);
  assert.equal(await isHidden("stepView"), true);
  await openStep("decompose-fpga");
  await clickAt('[data-rule="port_002"] .sw-go button');
  await waitFor(
    async () => !(await isHidden("packageView")),
    "the Package window",
  );
  await page.keyboard.press("Escape");
  await waitFor(
    async () => !(await isHidden("stepView")),
    "closing the Package window brings the step window back",
  );
  assert.match(await text("#stepTitle"), /Decompose FPGA/i);
  await closeWindows();
  await openStep("clock-domain-crossing");
  await clickAt('[data-rule="cdc_003"] .sw-go button');
  assert.equal(await isHidden("cdcView"), false);
  assert.match(await text("#cdcTabs .pk-open"), /Crossings/);
  await closeWindows();
});

test("[Go] on a port on no net opens its sheet and the port's net menu", async () => {
  const unwired = coreStep("define-resets").rules.find(
    (each) => each.id === "reset_001",
  ).findings[0];
  await openStep("define-resets");
  await clickAt('[data-rule="reset_001"] .sw-go button');
  assert.equal(await E(page, "editor.sheet"), unwired.target.sheet);
  await waitFor(async () => !(await isHidden("menu")), "the port's net menu");
  const heading = await text("#menu .hd");
  assert.ok(heading.startsWith(`${unwired.target.port}: reset`), heading);
  await closeWindows();
});

test("a step none of whose rules apply: NA, and why, under Not applicable", async () => {
  const core = coreStep("memory-map");
  assert.equal(core.badge, "NA");
  const badge = await text(
    '#process [data-step="memory-map"] .pr-badge > text',
  );
  assert.equal(badge, "NA");
  await openStep("memory-map");
  assert.deepEqual(
    await ruleIds(".sw-na .sw-done-rule"),
    core.rules.map((rule) => rule.id),
  );
  assert.match(await text(".sw-na"), /no part has registers/);
  assert.deepEqual(await ruleIds(".sw-rule"), [], "nothing to do");
  await closeWindows();
});

test("a greyed step's window says HA has no rules for it yet", async () => {
  await openStep("build");
  assert.match(await text("#stepBody"), /HA has no rules for this task yet/);
  await closeWindows();
  assert.equal(await isHidden("stepView"), true, "Escape closes it");
});

test("an open window follows the model: a new FPGA port is one more check", async () => {
  await openStep("create-system-model");
  const pill = () => text('[data-rule="standard_001"] .sw-pill');
  const before = Number(await pill());
  await E(
    page,
    `applyOp('add_port', { def: '${TOP}', name: 'spare_out', type: 'BitOut' })`,
  );
  await saved(page);
  await waitFor(
    async () => Number(await pill()) === before + 1,
    "the count follows",
  );
  await closeWindows();
});
