// HA 2: the PROCESS pane (the process outline, slice 4, 2026-12-19). Under
// SHEETS, always in view, it answers "what do I do next": the process's
// steps drawn as BPMN (start event, tasks, end event, sub-processes that
// nest), each with its badge: the number of findings, ✓ when there are
// none, ? when a rule cannot check yet. A greyed step has no rules yet.
//
// The steps, rules and badges are the core's (core/process, GET
// /api/process: the same as `ha check --activity --json`); this module only
// draws them. A sub-process folds (its header, or the ⊞ of a folded one):
// folded, it shows BPMN's ⊞ and the sum of its findings, each counted once.
// Clicking a step opens its window (stepwindow.js, slice 5). The phase
// picked on the title line (phasepick.js) dims the activities outside it.
import * as model from "./model.js";
import * as phasePick from "./phasepick.js";
import * as phaseTable from "./phasetable.js";
import * as state from "./state.js";
import * as stepWindow from "./stepwindow.js";
import * as svg from "./svg.js";

const WIDTH = 224;
const TASK_HEIGHT = 24;
const FOLDED_HEIGHT = 34;
const GAP = 11; // the flow arrow between two steps
const INSET = 9; // a sub-process's border to its steps
const HEADER = 22; // a sub-process's name above its steps
const BADGE_ROOM = 24; // right of a step, for its badge
const EVENT_RADIUS = 6;
const NO_RULES = "–";

/** The server's last answer (core.process process_json, the whole process:
 * BPMN activities, each a task or a sub-process; and the phases),
 * or {error}; null until the first answer. */
let latest = null;
let latestTop = null; // the FPGA it is of
/** The sub-processes folded, by step slug (this page only). */
const folded = new Set();

// ------------------------------------------------------------------ keeping up

/** Fetch the process now, and again whenever model files change on disk. */
export function startProcess() {
  window.addEventListener(state.MODEL_SAVED_EVENT, refreshProcess);
  window.addEventListener(state.SHEET_OPENED_EVENT, refreshOnNewFpga);
  window.addEventListener(stepWindow.STEP_CLOSED_EVENT, drawPane);
  window.addEventListener(phasePick.PHASE_PICKED_EVENT, showPhasePicked);
  phasePick.startPhasePick();
  phaseTable.startPhaseTable();
  return refreshProcess();
}

/** Another phase picked: the pane, and the activity window if open. */
function showPhasePicked() {
  drawPane();
  phaseTable.showResults(latest);
  if (!latest.error) stepWindow.refreshStep(findStep);
}

/** Another sheet: check again only if it belongs to another FPGA. */
function refreshOnNewFpga() {
  if (model.fpgaOf(state.editor.sheet) !== latestTop) refreshProcess();
}

export async function refreshProcess() {
  latest = await fetchProcess();
  phasePick.showPhases(latest.phases);
  phaseTable.showResults(latest);
  drawPane();
  if (!latest.error) stepWindow.refreshStep(findStep);
}

/** The step with this slug in the last results; null if there is none. */
function findStep(slug) {
  const walk = (step) => [step, ...step.activities.flatMap(walk)];
  return walk(latest).find((each) => each.activity === slug) || null;
}

async function fetchProcess() {
  const top = model.fpgaOf(state.editor.sheet);
  latestTop = top;
  if (!top) return { error: "No FPGA yet: the process checks an FPGA." };
  const response = await fetch(`/api/process?top=${encodeURIComponent(top)}`);
  return response.json();
}

// ------------------------------------------------------------------ the pane

function drawPane() {
  const pane = svg.$("process");
  pane.replaceChildren();
  if (latest.error) {
    showError(pane, latest.error);
    return;
  }
  const drawing = svg.el("svg", { class: "process", width: WIDTH }, pane);
  addArrowHead(drawing);
  const area = { left: 0, right: WIDTH, top: 4, depth: 0, path: [] };
  const bottom = drawSequence(drawing, latest.activities, area);
  drawing.setAttribute("height", bottom + 4);
}

function showError(pane, text) {
  const message = document.createElement("p");
  message.className = "pr-error";
  message.textContent = text;
  pane.append(message);
}

function addArrowHead(drawing) {
  const defs = svg.el("defs", {}, drawing);
  const marker = svg.el(
    "marker",
    { id: "prArrow", viewBox: "0 0 10 10", refX: 10, refY: 5 },
    defs,
  );
  for (const [name, value] of Object.entries(ARROW_SIZE))
    marker.setAttribute(name, value);
  svg.el("path", { d: "M0,0 L10,5 L0,10 z", class: "pr-arrow" }, marker);
}

const ARROW_SIZE = { markerWidth: 6, markerHeight: 6, orient: "auto" };

// ------------------------------------------------------------------ a sequence

/**
 * A start event, each step with a flow before it, a flow and an end event,
 * in `area` ({left, right, top, depth}); returns the y below it.
 */
function drawSequence(parent, steps, area) {
  const centre = centreOf(area);
  let top = drawEvent(parent, { centre, top: area.top, kind: "start" });
  for (const step of steps) {
    top = drawFlow(parent, centre, top);
    top = drawStep(parent, step, { ...area, top });
  }
  top = drawFlow(parent, centre, top);
  return drawEvent(parent, { centre, top, kind: "end" });
}

/** The middle of a step's box: its area less the badge's room. */
function centreOf(area) {
  return area.left + (area.right - area.left - BADGE_ROOM) / 2;
}

function drawEvent(parent, event) {
  const radius = event.kind === "end" ? EVENT_RADIUS + 1 : EVENT_RADIUS;
  const circle = { cx: event.centre, cy: event.top + radius, r: radius };
  svg.el("circle", { ...circle, class: `pr-event pr-${event.kind}` }, parent);
  return event.top + 2 * radius;
}

function drawFlow(parent, centre, top) {
  const line = { x1: centre, y1: top, x2: centre, y2: top + GAP - 2 };
  svg.el("line", { ...line, class: "pr-flow" }, parent);
  return top + GAP;
}

// ------------------------------------------------------------------ a step

function drawStep(parent, step, area) {
  if (!step.activities.length) return drawTask(parent, step, area);
  if (folded.has(step.activity)) return drawFolded(parent, step, area);
  return drawOpen(parent, step, area);
}

/** A task: a rounded box with its name, and its badge to the right. */
function drawTask(parent, step, area) {
  const group = stepGroup(parent, step, "pr-task");
  const width = area.right - area.left - BADGE_ROOM;
  const box = { x: area.left, y: area.top, width, height: TASK_HEIGHT };
  svg.el("rect", { ...box, rx: 7 }, group);
  const middle = { x: area.left + width / 2, y: area.top + 16 };
  svg.el("text", { ...middle, class: "pr-name" }, group, step.name);
  drawBadge(group, step, { x: area.left + width + 13, y: area.top + 12 });
  openOnClick(group, step, area.path);
  return area.top + TASK_HEIGHT;
}

/** A folded sub-process: its name, BPMN's ⊞, and the sum of its findings. */
function drawFolded(parent, step, area) {
  const group = stepGroup(parent, step, "pr-sub pr-folded");
  const width = area.right - area.left - BADGE_ROOM;
  const box = { x: area.left, y: area.top, width, height: FOLDED_HEIGHT };
  svg.el("rect", { ...box, rx: 7 }, group);
  const centre = area.left + width / 2;
  const name = { x: centre, y: area.top + 15, class: "pr-name pr-sub-name" };
  svg.el("text", name, group, step.name);
  drawPlus(group, { x: centre, y: area.top + FOLDED_HEIGHT - 13 });
  drawBadge(group, step, { x: area.left + width + 13, y: area.top + 17 });
  foldOnClick(group, step);
  return area.top + FOLDED_HEIGHT;
}

/** BPMN's collapsed sub-process marker: a small box with a plus. */
function drawPlus(group, corner) {
  const box = { x: corner.x - 6, y: corner.y, width: 12, height: 12 };
  svg.el("rect", { ...box, class: "pr-plus" }, group);
  const plus = { x: corner.x, y: corner.y + 10, class: "pr-plus-sign" };
  svg.el("text", plus, group, "+");
}

/** An open sub-process: a frame with its name, around its own sequence. */
function drawOpen(parent, step, area) {
  const group = stepGroup(parent, step, `pr-sub pr-depth-${area.depth % 2}`);
  const frame = svg.el("rect", { x: area.left, y: area.top, rx: 10 }, group);
  frame.setAttribute("width", area.right - area.left);
  const header = { x: area.left + 8, y: area.top + 15, class: "pr-header" };
  foldOnClick(svg.el("text", header, group, `▾ ${step.name}`), step);
  const inside = insideOf(area, step);
  const bottom = drawSequence(group, step.activities, inside) + 8;
  frame.setAttribute("height", bottom - area.top);
  return bottom;
}

function insideOf(area, step) {
  return {
    left: area.left + INSET,
    right: area.right - INSET,
    top: area.top + HEADER,
    depth: area.depth + 1,
    path: [...area.path, step.name],
  };
}

function stepGroup(parent, step, kind) {
  const greyed = step.greyed ? " pr-greyed" : "";
  const dimmed = phasePick.phaseView(step).dimmed ? " pr-dimmed" : "";
  const current = step.activity === stepWindow.shownStep() ? " pr-current" : "";
  const marks = greyed + dimmed + current;
  const group = svg.el("g", { class: kind + marks }, parent);
  group.dataset.step = step.activity;
  return group;
}

function foldOnClick(element, step) {
  element.classList.add("pr-fold");
  element.addEventListener("click", () => toggleFold(step.activity));
}

/** Open the window of the step with this slug, as a click on it would
 *  (the Requirements pane's [How to import…]); nothing before the results. */
export function openStepNamed(slug) {
  const found =
    latest && !latest.error && stepWithPath(latest.activities, slug, []);
  if (!found) return;
  stepWindow.openStep(found.step, found.path);
  drawPane();
}

/** The step with this slug among `steps` (and below), and the names of the
 *  steps above it, as the pane gives them. */
function stepWithPath(steps, slug, path) {
  for (const step of steps) {
    if (step.activity === slug) return { step, path };
    const found = stepWithPath(step.activities, slug, [...path, step.name]);
    if (found) return found;
  }
  return null;
}

/** A task opens its window; the pane marks it while the window is open. */
function openOnClick(group, step, path) {
  group.classList.add("pr-open");
  group.addEventListener("click", () => {
    stepWindow.openStep(step, path);
    drawPane();
  });
}

function toggleFold(slug) {
  if (folded.has(slug)) folded.delete(slug);
  else folded.add(slug);
  drawPane();
}

// ------------------------------------------------------------------ badges

const BADGE_KIND = { "✓": "pr-done", "?": "pr-unknown", NA: "pr-na" };

/** The step's badge in the phase picked: a count of findings, ✓ or ?; none
 *  when greyed or outside the phase. */
function drawBadge(group, step, centre) {
  const view = phasePick.phaseView(step);
  if (step.greyed || view.dimmed || view.badge === NO_RULES) return;
  const kind = BADGE_KIND[view.badge] || "pr-count";
  const badge = svg.el("g", { class: `pr-badge ${kind}` }, group);
  svg.el("circle", { cx: centre.x, cy: centre.y, r: 9.5 }, badge);
  svg.el("text", { x: centre.x, y: centre.y + 4 }, badge, view.badge);
  svg.tip(badge, badgeText(view));
}

function badgeText(view) {
  if (view.badge === "✓") return "Done: no findings";
  if (view.badge === "?") return "A rule cannot check yet";
  if (view.badge === "NA") return "Not applicable to this design";
  return `${view.findings} finding${view.findings === 1 ? "" : "s"}`;
}
