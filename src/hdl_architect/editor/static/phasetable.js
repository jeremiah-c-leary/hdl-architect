// HA 2: the [Phases…] window (process phases, slice 4, 2026-12-27; the
// mockup in docs/process-phases-table.md). Rows are the activities,
// indented as the process is (a sub-process's row is its name only);
// columns are the phases. A cell is ✓, a number of findings, ?, NA, · (not
// in the phase) or ◌ (HA has no rules yet), as `ha check --phases` prints
// them; a column goes green when every cell is ✓, NA or ·. The arrow keys
// move between cells, Enter (or a click) opens the activity window on that
// phase's rules; the table steps aside meanwhile and comes back with the
// focus on the same cell. Everything shown is the core's (GET /api/process).
import * as dom from "./dom.js";
import * as phasePick from "./phasepick.js";
import * as stepWindow from "./stepwindow.js";
import * as svg from "./svg.js";

const OUTSIDE = "·";
const NO_CHECKS = "◌";
const MARK_KIND = { "✓": "pt-done", "?": "pt-unknown", NA: "pt-na" };
const QUIET_MARKS = { [OUTSIDE]: "pt-out", [NO_CHECKS]: "pt-none" };
const MOVES = {
  ArrowUp: [-1, 0],
  ArrowDown: [1, 0],
  ArrowLeft: [0, -1],
  ArrowRight: [0, 1],
};

/** The server's last answer (core.process process_json). */
let latest = null;
/** The cell with the focus: { activity, phase } slugs. */
let focus = null;
/** The table stepped aside for the activity window it opened. */
let aside = false;

export function startPhaseTable() {
  svg.$("phasesOpen").addEventListener("click", (event) => {
    event.stopPropagation(); // the heading folds the pane
    openTable();
  });
  svg.$("phasesClose").onclick = closeTable;
  svg.$("phasesBody").addEventListener("keydown", onKey);
  document.addEventListener("keydown", closeOnEscape);
  window.addEventListener(stepWindow.STEP_CLOSED_EVENT, comeBack);
}

/** New results: redraw the table if it is open. */
export function showResults(results) {
  latest = results;
  if (isOpen()) drawTable();
}

const isOpen = () => !svg.$("phasesView").hidden;

export function openTable() {
  if (!latest || latest.error) return;
  svg.$("phasesView").hidden = false;
  focus = firstToDo();
  drawTable();
  focusCell();
}

function closeTable() {
  aside = false;
  svg.$("phasesView").hidden = true;
}

function closeOnEscape(event) {
  if (event.key !== "Escape" || !isOpen()) return;
  if (document.querySelector("dialog[open]")) return;
  closeTable();
}

// ------------------------------------------------------------------ rows and cells

/** Every activity with its depth and the names above it, depth first. */
function rows(steps = latest.activities, above = []) {
  return steps.flatMap((step) => [
    { step, depth: above.length, path: above },
    ...rows(step.activities, [...above, step.name]),
  ]);
}

function taskRows() {
  return rows().filter((row) => !row.step.activities.length);
}

/** A task's mark in a phase: · outside it, ◌ no rules yet, else its badge. */
function markOf(step, phase) {
  const inside = phase.activities[step.activity];
  if (!inside) return OUTSIDE;
  return step.greyed ? NO_CHECKS : inside.badge;
}

function isDoneMark(mark) {
  return mark === "✓" || mark === "NA" || mark === OUTSIDE;
}

/** The first cell to do in the phase picked (Bid on All); else the first. */
function firstToDo() {
  const phases = phasePick.allPhases();
  const phase = phasePick.phaseNamed(phasePick.pickedSlug()) || phases[0];
  const tasks = taskRows();
  const toDo = tasks.find((row) => !isDoneMark(markOf(row.step, phase)));
  return { activity: (toDo || tasks[0]).step.activity, phase: phase.phase };
}

// ------------------------------------------------------------------ the table

function drawTable() {
  const table = dom.element("table", "pt-table");
  table.append(headRow(), ...rows().map(bodyRow), footRow());
  svg.$("phasesBody").replaceChildren(leadLine(), table, legendLine());
  svg.$("phasesBody").append(commandLine());
  if (focus) markFocus();
}

function leadLine() {
  const text =
    "Each activity in each phase. Click a cell (or move with the arrow " +
    "keys and press Enter) to see that activity's rules in that phase.";
  return dom.element("p", "sw-muted", text);
}

function headRow() {
  const row = dom.element("tr");
  row.append(dom.element("th", ""));
  for (const phase of phasePick.allPhases()) row.append(headCell(phase));
  return row;
}

/** A phase's heading: its name (✓ when green), underlined when picked. */
function headCell(phase) {
  const name = phase.green ? `${phase.name} ✓` : phase.name;
  const picked = phase.phase === phasePick.pickedSlug() ? " pt-picked" : "";
  const cell = dom.element("th", greenClass(phase) + picked, name);
  cell.dataset.phase = phase.phase;
  return cell;
}

function greenClass(phase) {
  return phase.green ? "pt-green" : "";
}

function bodyRow(row) {
  const kind = row.step.activities.length ? "pt-sub" : "pt-task";
  const line = dom.element("tr", kind);
  const name = dom.element(
    "td",
    `pt-name pt-depth-${row.depth}`,
    row.step.name,
  );
  line.append(name);
  for (const phase of phasePick.allPhases())
    line.append(
      kind === "pt-sub"
        ? dom.element("td", greenClass(phase))
        : cell(row, phase),
    );
  return line;
}

/** A task's cell: its mark, and "(4 of 7 rules)" when the phase counts
 *  only some of them. */
function cell(row, phase) {
  const mark = markOf(row.step, phase);
  const kind = MARK_KIND[mark] || QUIET_MARKS[mark] || "pt-count";
  const box = dom.element("td", `pt-cell ${greenClass(phase)}`);
  box.append(dom.element("span", kind, mark));
  const inside = phase.activities[row.step.activity];
  if (inside && inside.partial) box.append(partNote(inside, row.step));
  box.dataset.activity = row.step.activity;
  box.dataset.phase = phase.phase;
  box.tabIndex = -1;
  box.addEventListener("click", () => openCell(box.dataset));
  return box;
}

function partNote(inside, step) {
  const text = ` (${inside.rules.length} of ${step.rules.length} rules)`;
  return dom.element("span", "pt-part", text);
}

/** Each phase's foot: "done", "10 to go", "24 to go ◌". */
function footRow() {
  const row = dom.element("tr", "pt-foot");
  row.append(dom.element("td", ""));
  for (const phase of phasePick.allPhases())
    row.append(dom.element("td", greenClass(phase), phase.footer));
  return row;
}

function legendLine() {
  const text =
    "✓ done · a number: findings · ? a rule can't check yet · NA no rule " +
    "applies · · not in the phase · ◌ HA has no rules yet. A column goes " +
    "green when every cell is ✓, NA or ·.";
  return dom.element("p", "sw-muted pt-legend", text);
}

function commandLine() {
  const line = dom.element(
    "div",
    "sw-muted sw-command",
    "For agents and scripts: ",
  );
  line.append(dom.element("code", "", "ha check --phases"));
  line.append(" (", dom.element("code", "", "--json"), ")");
  return line;
}

// ------------------------------------------------------------------ the focus

function cellAt(where) {
  const selector = `td[data-activity="${where.activity}"][data-phase="${where.phase}"]`;
  return svg.$("phasesBody").querySelector(selector);
}

/** The focused cell is the one Tab reaches (a roving tab index). */
function markFocus() {
  const found = cellAt(focus);
  if (found) found.tabIndex = 0;
}

function focusCell() {
  const found = cellAt(focus);
  if (found) found.focus();
}

function onKey(event) {
  if (event.key === "Enter" && event.target.dataset.activity) {
    event.preventDefault();
    openCell(event.target.dataset);
    return;
  }
  const move = MOVES[event.key];
  if (!move || !focus) return;
  event.preventDefault();
  moveFocus(move);
}

/** One cell up, down, left or right, stopping at the table's edges. */
function moveFocus([down, right]) {
  const tasks = taskRows().map((row) => row.step.activity);
  const phases = phasePick.allPhases().map((phase) => phase.phase);
  const row = clamp(tasks.indexOf(focus.activity) + down, tasks.length);
  const column = clamp(phases.indexOf(focus.phase) + right, phases.length);
  cellAt(focus).tabIndex = -1;
  focus = { activity: tasks[row], phase: phases[column] };
  markFocus();
  focusCell();
}

function clamp(index, count) {
  return Math.max(0, Math.min(count - 1, index));
}

// ------------------------------------------------------------------ a cell's window

/** The activity window on the cell's phase; the table steps aside. */
function openCell(where) {
  const row = rows().find((each) => each.step.activity === where.activity);
  focus = { activity: where.activity, phase: where.phase };
  aside = true;
  svg.$("phasesView").hidden = true;
  stepWindow.openStep(row.step, row.path, where.phase);
}

/** The activity window closed: back, the focus on the same cell; after the
 *  key that closed it (an Escape must not close this one too). Not when
 *  [Go] went to a sheet or a mode. */
function comeBack(event) {
  if (!aside) return;
  aside = false;
  if (event.detail && event.detail.away) return;
  setTimeout(showAgain, 0);
}

function showAgain() {
  svg.$("phasesView").hidden = false;
  drawTable();
  focusCell();
}
