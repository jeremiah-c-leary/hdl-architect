// HA 2: the phase selector on the PROCESS pane's title line (process
// phases, slice 3, 2026-12-27). "All" (the default each time HA 2 opens,
// P5) shows the whole process as before; a phase dims the activities
// outside it (Decided 1) and its badges count only the phase's rules. The
// pick is not saved in the design (Decided 5). The phases and their badges
// are the core's (GET /api/process, `ha check --phase`): this module never
// works a phase out for itself (P2).
import * as svg from "./svg.js";

/** The pane and the activity window redraw on it. */
export const PHASE_PICKED_EVENT = "ha2:phase-picked";
const ALL = "all";

/** The core's phases (phase_text.process_json), in order. */
let phases = [];
let picked = ALL;

export function startPhasePick() {
  const pick = svg.$("phasePick");
  // the heading folds the pane: a click on the list must not fold it
  pick.addEventListener("click", (event) => event.stopPropagation());
  pick.addEventListener("change", () => pickPhase(pick.value));
}

/** New results: their phases, for the list, the badges and the status. */
export function showPhases(latest) {
  phases = latest || [];
  fillList();
  showStatus();
}

function fillList() {
  const pick = svg.$("phasePick");
  if (pick.options.length === phases.length + 1) return;
  pick.replaceChildren(phaseOption(ALL, "All"));
  for (const phase of phases) pick.append(phaseOption(phase.phase, phase.name));
  pick.value = picked;
}

function phaseOption(value, text) {
  const option = document.createElement("option");
  option.value = value;
  option.textContent = text;
  return option;
}

function pickPhase(slug) {
  picked = slug;
  showStatus();
  window.dispatchEvent(new Event(PHASE_PICKED_EVENT));
}

/** "Architecture: 10 to go" under the title (the full status as its tip). */
function showStatus() {
  const status = svg.$("phaseStatus");
  const phase = pickedPhase();
  status.textContent = phase ? `${phase.name}: ${phase.footer}` : "";
  status.title = phase ? `${phase.name}: ${phase.status}` : "";
}

function pickedPhase() {
  return phaseNamed(picked);
}

/**
 * How the pane shows an activity in the phase picked: dimmed (outside it),
 * or its badge and findings counting only the phase's rules.
 */
export function phaseView(step) {
  const phase = pickedPhase();
  if (!phase)
    return { dimmed: false, badge: step.badge, findings: step.findings };
  const inside = phase.activities[step.activity];
  if (!inside) return { dimmed: true, badge: "", findings: 0 };
  return { dimmed: false, badge: inside.badge, findings: inside.findings };
}

// ------------------------------------------------------------------ by phase
// For the activity window and the [Phases…] table: a phase by its slug
// ("all" or none: the whole process, every rule).

export function pickedSlug() {
  return picked;
}

export function allPhases() {
  return phases;
}

export function phaseNamed(slug) {
  return phases.find((each) => each.phase === slug) || null;
}

/** The ids of the activity's rules the phase counts; null: every rule. */
export function rulesIn(slug, activity) {
  const phase = phaseNamed(slug);
  if (!phase) return null;
  const inside = phase.activities[activity];
  return inside ? inside.rules : [];
}

/** The first phase counting the activity's rule: its name. */
export function phaseCounting(ruleId, activity) {
  const counts = (phase) =>
    (phase.activities[activity] || { rules: [] }).rules.includes(ruleId);
  const found = phases.find(counts);
  return found ? found.name : "";
}

/** The activity window's line on the phase: "" when there is nothing to say. */
export function phaseNote(slug, activity) {
  const phase = phaseNamed(slug);
  if (!phase) return "";
  const inside = phase.activities[activity];
  if (!inside) return `Not in ${phase.name}: a later phase counts it.`;
  if (!inside.partial) return "";
  const rules = inside.rules.join(", ");
  return `In ${phase.name}: ${rules} (a later phase counts the rest).`;
}
