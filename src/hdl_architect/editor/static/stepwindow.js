// HA 2: a process step's window (the process outline, slice 5,
// 2026-12-19). Clicking a step in the PROCESS pane opens it: what the step
// is for; its coverage (how many of its checks pass); To do, each failing
// rule with "n of m", why and how to fix, and its findings with [Go]; and
// Done, the rules that pass. The results are the core's (GET /api/process,
// via processpane.js); [Go] is stepgo.js's. In a phase (the cell's of the
// [Phases…] table, or the one picked in the pane) it counts only that
// phase's rules and lists the others under Later phases (process phases,
// slice 4).
import * as dom from "./dom.js";
import * as phasePick from "./phasepick.js";
import * as stepGo from "./stepgo.js";
import * as svg from "./svg.js";

const SHOWN_FINDINGS = 5; // a rule's findings shown before "▸ n more"
/** The pane redraws on it, to unmark the step. */
export const STEP_CLOSED_EVENT = "ha2:step-closed";

/** The step shown: its result (core.process step_json), its path, and the
 *  phase it was opened in (null: the phase picked in the pane). */
let shown = null;
/** How to find a step in the latest results (processpane.js's findStep). */
let latestFind = null;
/** Watches the window [Go] opened, to bring the step window back. */
let awayWatch = null;
/** Rules whose findings are all shown ("▸ n more" clicked), by id. */
const unfolded = new Set();

// ------------------------------------------------------------------ open and close

/** Open the window on a step: `step` is its result, `path` the steps above
 *  it, `phase` the phase to count (a slug; none: the pane's pick). */
export function openStep(step, path, phase = null) {
  stopWatching();
  shown = { step, path, phase };
  latestFind = null;
  unfolded.clear();
  svg.$("stepView").hidden = false;
  drawWindow();
  focusFirst();
}

/** New results (after a change): show the same step's. While the step
 * window is aside ([Go] opened a window), it catches up when it returns. */
export function refreshStep(findStep) {
  if (!shown) return;
  latestFind = findStep;
  if (!svg.$("stepView").hidden) redraw();
}

function redraw() {
  const step = latestFind(shown.step.activity);
  if (!step) return closeStep();
  shown = { ...shown, step };
  drawWindow();
  if (focusWasLost()) focusFirst();
}

/** A redraw removes the focused [Go] (its finding is fixed): the next one
 * takes the focus, so Enter opens the next finding. */
function focusWasLost() {
  const focused = document.activeElement;
  return !focused || focused === document.body;
}

export function closeStep() {
  shut({ away: false });
}

/** Close it because [Go] went to a sheet or a mode: a window that stepped
 *  aside for this one (the [Phases…] table) stays away. */
function leaveStep() {
  shut({ away: true });
}

function shut(detail) {
  stopWatching();
  svg.$("stepView").hidden = true;
  shown = null;
  window.dispatchEvent(new CustomEvent(STEP_CLOSED_EVENT, { detail }));
}

export function shownStep() {
  return shown ? shown.step.activity : null;
}

svg.$("stepClose").onclick = closeStep;
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !shown || svg.$("stepView").hidden) return;
  if (document.querySelector("dialog[open]")) return;
  closeStep();
});

// ------------------------------------------------------------------ away and back

/** [Go] opened a window: step aside until it closes, then come back. */
function stepAsideFor(windowId) {
  const view = svg.$(windowId);
  if (view.hidden) return;
  svg.$("stepView").hidden = true;
  awayWatch = new MutationObserver(() => {
    if (view.hidden) comeBack();
  });
  awayWatch.observe(view, { attributes: true, attributeFilter: ["hidden"] });
}

/** After the key or click that closed the window has finished (an Escape
 * must not close the step window too). */
function comeBack() {
  stopWatching();
  setTimeout(showAgain, 0);
}

function showAgain() {
  if (!shown) return;
  svg.$("stepView").hidden = false;
  if (latestFind) redraw();
  focusFirst();
}

function stopWatching() {
  if (awayWatch) awayWatch.disconnect();
  awayWatch = null;
}

function focusFirst() {
  const first = svg.$("stepBody").querySelector("button");
  (first || svg.$("stepClose")).focus();
}

// ------------------------------------------------------------------ the window

function drawWindow() {
  svg.$("stepTitle").textContent = titleText();
  const body = svg.$("stepBody");
  body.replaceChildren(purposeLine());
  const note = phasePick.phaseNote(windowPhase(), shown.step.activity);
  if (note) body.append(dom.element("p", "sw-phase", note));
  if (shown.step.greyed) body.append(greyedNote());
  else body.append(...ruleSections());
  body.append(commandLine());
}

/** The phase counted: the one it was opened in, else the pane's pick. */
function windowPhase() {
  return shown.phase || phasePick.pickedSlug();
}

/** "Define Behaviour (task)", and " · Architecture" in a phase. */
function titleText() {
  const title = `${shown.step.name} (${shown.step.kind})`;
  const phase = phasePick.phaseNamed(windowPhase());
  return phase ? `${title} · ${phase.name}` : title;
}

/** "Create Quote › Create System Model: what it is for." */
function purposeLine() {
  const line = dom.element("div", "sw-purpose");
  const above = shown.path.map((each) => `${each} › `).join("");
  line.append(above, dom.element("b", "", shown.step.name));
  line.append(`: ${shown.step.purpose}`);
  return line;
}

function greyedNote() {
  const kind = shown.step.kind;
  return dom.element("p", "sw-greyed", `HA has no rules for this ${kind} yet.`);
}

function ruleSections() {
  const { rules, later } = rulesByPhase();
  const toDo = rules.filter((each) => each.findings.length || each.blocked);
  const done = rules.filter((each) => isDone(each) && !each.notApplicable);
  const notApplicable = rules.filter((each) => each.notApplicable);
  return [
    coverageLine(rules, toDo, done),
    toDoSection(toDo),
    doneSection(done),
    notApplicableSection(notApplicable),
    laterSection(later),
  ].filter(Boolean);
}

/** The rules the window's phase counts, and the ones a later phase does. */
function rulesByPhase() {
  const all = shown.step.rules;
  const ids = phasePick.rulesIn(windowPhase(), shown.step.activity);
  if (!ids) return { rules: all, later: [] };
  const rules = all.filter((each) => ids.includes(each.id));
  return { rules, later: all.filter((each) => !ids.includes(each.id)) };
}

/** The findings to do: each (rule, element) once. */
function toDoCount(rules) {
  return rules.reduce((total, each) => total + each.findings.length, 0);
}

function isDone(rule) {
  return !rule.findings.length && !rule.blocked;
}

// ------------------------------------------------------------------ coverage

/** "62 of 78 checks pass (79%) · 16 to do in 2 rules · 4 rules done". */
function coverageLine(rules, toDo, done) {
  const passed = sum(rules, "passed");
  const checked = sum(rules, "checked");
  const line = dom.element("div", "sw-coverage");
  line.append(dom.element("b", "", "Coverage"), coverageBar(passed, checked));
  line.append(dom.element("b", "", countText(passed, checked)));
  const rest = `· ${toDoCount(rules)} to do in ${toDo.length} rules · ${done.length} rules done`;
  line.append(dom.element("span", "sw-muted", rest));
  return line;
}

function sum(rules, key) {
  return rules.reduce((total, each) => total + each[key], 0);
}

function countText(passed, checked) {
  if (!checked) return "nothing to check yet";
  const percent = Math.round((100 * passed) / checked);
  return `${passed} of ${checked} checks pass (${percent}%)`;
}

function coverageBar(passed, checked) {
  const bar = dom.element("span", "sw-bar");
  const fill = dom.element("span", "sw-bar-fill");
  fill.style.width = `${checked ? (100 * passed) / checked : 0}%`;
  bar.append(fill);
  return bar;
}

// ------------------------------------------------------------------ to do

function toDoSection(rules) {
  const section = dom.element("section", "sw-todo");
  const heading = dom.element("h3", "", "To do ");
  heading.append(dom.element("span", "sw-count", `(${toDoCount(rules)})`));
  section.append(heading, ...rules.map(ruleBlock));
  return section;
}

/** A failing rule: its title, id and "n of m"; why and fix; its findings. */
function ruleBlock(rule) {
  const block = dom.element("div", "sw-rule");
  block.dataset.rule = rule.id;
  block.append(ruleHeading(rule), whyAndFix(rule));
  if (rule.blocked) block.append(blockedLine(rule));
  else block.append(findingsTable(rule));
  return block;
}

function ruleHeading(rule) {
  const heading = dom.element("div", "sw-rule-heading");
  const mark = rule.blocked ? "? " : "⚠ ";
  heading.append(dom.element("b", "", mark + rule.title));
  if (!rule.blocked)
    heading.append(dom.element("span", "sw-pill", rule.findings.length));
  heading.append(ruleCount(rule));
  return heading;
}

/** "standard_001 ▬▬▬ 5 of 20", at the right. */
function ruleCount(rule) {
  const count = dom.element("span", "sw-rule-count");
  count.append(dom.element("code", "", rule.id));
  if (rule.checked) count.append(coverageBar(rule.passed, rule.checked));
  if (rule.checked) count.append(`${rule.passed} of ${rule.checked}`);
  return count;
}

/** Why and Fix on one line; a Fix of several lines (steps, settings to copy)
 *  under it, its lines kept. */
function whyAndFix(rule) {
  if (!rule.fix.includes("\n"))
    return dom.element(
      "div",
      "sw-muted sw-why",
      `Why: ${rule.why}  Fix: ${rule.fix}`,
    );
  const block = dom.element("div", "sw-muted sw-why", `Why: ${rule.why}`);
  block.append(dom.element("pre", "sw-fix-steps", `Fix:\n${rule.fix}`));
  return block;
}

function blockedLine(rule) {
  return dom.element("div", "sw-blocked", `Cannot check yet: ${rule.blocked}`);
}

function findingsTable(rule) {
  const table = dom.element("table", "sw-findings");
  const all = unfolded.has(rule.id);
  const shownFindings = all
    ? rule.findings
    : rule.findings.slice(0, SHOWN_FINDINGS);
  for (const finding of shownFindings) table.append(findingRow(rule, finding));
  const hidden = rule.findings.length - shownFindings.length;
  if (hidden > 0) table.append(moreRow(rule, hidden));
  return table;
}

function findingRow(rule, finding) {
  const row = dom.element("tr", "sw-finding");
  row.append(dom.element("td", "sw-element", finding.element));
  row.append(dom.element("td", "sw-muted", finding.detail));
  row.append(dom.element("td", "sw-muted", placeOf(rule, finding)));
  row.append(goCell(rule, finding));
  return row;
}

function placeOf(rule, finding) {
  return rule.go ? stepGo.placeText(rule.go, finding.target) : "";
}

function goCell(rule, finding) {
  const cell = dom.element("td", "sw-go");
  if (!rule.go) return cell;
  const goThere = () => goToFinding(rule.go, finding.target);
  cell.append(dom.button("Go", `Open ${placeOf(rule, finding)}`, goThere));
  return cell;
}

/** A dialog opens on top; a window sets the step window aside until it
 * closes; any other place (a sheet, a mode) closes it. */
function goToFinding(place, target) {
  const windowId = stepGo.windowOf(place);
  if (!windowId && !stepGo.opensOnTop(place)) leaveStep();
  stepGo.goToPlace(place, target);
  if (windowId) stepAsideFor(windowId);
}

function moreRow(rule, hidden) {
  const row = dom.element("tr");
  const cell = dom.element("td", "", "");
  cell.colSpan = 4;
  const more = dom.button(`▸ ${hidden} more`, "Show them all", () => {
    unfolded.add(rule.id);
    drawWindow();
  });
  more.className = "sw-more";
  cell.append(more);
  row.append(cell);
  return row;
}

// ------------------------------------------------------------------ done

function doneSection(rules) {
  const section = dom.element("section", "sw-done");
  const heading = dom.element("h3", "", "Done ");
  heading.append(
    dom.element("span", "sw-done-count", `(${rules.length} rules)`),
  );
  section.append(heading, ...rules.map(doneRow));
  return section;
}

function doneRow(rule) {
  const row = dom.element("div", "sw-done-rule");
  row.dataset.rule = rule.id;
  row.append(dom.element("span", "sw-done-title", `✓ ${rule.title}`));
  const count = dom.element("span", "sw-rule-count");
  count.append(
    dom.element("code", "", rule.id),
    ` ${rule.passed} of ${rule.checked}`,
  );
  row.append(count);
  return row;
}

// ------------------------------------------------------------------ not applicable

/** Rules that do not apply to this design, each with why (the button LED
 *  trial, 2026-12-20: Memory Map with no registers). None: no section. */
function notApplicableSection(rules) {
  if (!rules.length) return null;
  const section = dom.element("section", "sw-na");
  section.append(dom.element("h3", "", "Not applicable"));
  section.append(...rules.map(notApplicableRow));
  return section;
}

function notApplicableRow(rule) {
  const row = dom.element("div", "sw-done-rule");
  row.dataset.rule = rule.id;
  row.append(dom.element("span", "sw-done-title", `– ${rule.title}`));
  const count = dom.element("span", "sw-rule-count");
  count.append(dom.element("code", "", rule.id), ` ${rule.notApplicable}`);
  row.append(count);
  return row;
}

// ------------------------------------------------------------------ later phases

/** The rules a later phase counts, grey, each with that phase. */
function laterSection(rules) {
  if (!rules.length) return null;
  const section = dom.element("section", "sw-later");
  const heading = `Later phases (${rules.length} rules, not counted here)`;
  section.append(dom.element("h3", "", heading), ...rules.map(laterRow));
  return section;
}

function laterRow(rule) {
  const row = dom.element("div", "sw-done-rule");
  row.dataset.rule = rule.id;
  row.append(dom.element("span", "sw-done-title", rule.title));
  const phase = phasePick.phaseCounting(rule.id, shown.step.activity);
  const count = dom.element("span", "sw-rule-count");
  count.append(dom.element("code", "", rule.id), ` · ${phase}`);
  row.append(count);
  return row;
}

function commandLine() {
  const line = dom.element(
    "div",
    "sw-muted sw-command",
    "For agents and scripts: ",
  );
  line.append(dom.element("code", "", commandText()));
  line.append(" (", dom.element("code", "", "--json"), ")");
  return line;
}

/** `ha check --phase architecture` in a phase, else `--activity NAME`. */
function commandText() {
  const phase = phasePick.phaseNamed(windowPhase());
  if (phase) return `ha check --phase ${phase.phase}`;
  return `ha check --activity ${shown.step.activity}`;
}
