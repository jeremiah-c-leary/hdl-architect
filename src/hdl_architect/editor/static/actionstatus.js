// HA 2: how far each of the sheet's actions is walked, for the actions
// banner and the Actions window:
// - ○ not walked: no steps yet;
// - ◐ walking: it has steps, and the walk is still somewhere (an exit leads
//   to another part);
// - ● walked: the walk is done (its last exit leads to the sheet's own port,
//   or to no wire);
// and ⚠ with a count: steps no part performs, and items with no wire.
import * as actions from "./actions.js";
import * as actionWalk from "./actionwalk.js";

export const NOT_WALKED = "not walked";
export const WALKING = "walking";
export const WALKED = "walked";

const ICONS = { [NOT_WALKED]: "○", [WALKING]: "◐", [WALKED]: "●" };

const STEP_PROBLEMS = new Set(["not performed", "not allocated"]);

/** {state, problems} of a perform usage of the open sheet; null if the report lacks it. */
export function statusOf(perform) {
  const action = actions.sheetAction(perform);
  if (!action) return null;
  return { state: walkState(action), problems: problemCount(action) };
}

function walkState(action) {
  if (!action.steps.length) return NOT_WALKED;
  if (actionWalk.walkHere(action)) return WALKING;
  return WALKED;
}

function problemCount(action) {
  const unwired = action.flows.filter((flow) => flow.wired === false).length;
  return unwired + stepProblems(action.steps);
}

function stepProblems(steps) {
  let count = 0;
  for (const step of steps) {
    if (STEP_PROBLEMS.has(step.status)) count += 1;
    count += stepProblems(step.steps || []);
  }
  return count;
}

/** "● walked", "◐ walking · ⚠ 2"; "…" while the report is on its way. */
export function statusText(status) {
  if (!status) return "…";
  const text = `${ICONS[status.state]} ${status.state}`;
  if (!status.problems) return text;
  return `${text} · ⚠ ${status.problems}`;
}

/** {walked, total, problems} over a list of perform usages. */
export function summaryOf(performs) {
  const summary = { walked: 0, total: performs.length, problems: 0 };
  for (const perform of performs) addTo(summary, statusOf(perform));
  return summary;
}

function addTo(summary, status) {
  if (!status) return;
  if (status.state === WALKED) summary.walked += 1;
  summary.problems += status.problems;
}

/** "9 of 37 walked · ⚠ 4". */
export function summaryText(summary) {
  const text = `${summary.walked} of ${summary.total} walked`;
  if (!summary.problems) return text;
  return `${text} · ⚠ ${summary.problems}`;
}
