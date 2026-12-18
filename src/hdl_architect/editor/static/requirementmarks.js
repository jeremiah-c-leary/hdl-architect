// HA 2: the Requirements mode on the sheet (the user, 2026-12-17,
// section_6-structure.md Round 9). With a requirement selected:
//   - a part it is allocated to (the part usage, or its part def) has a
//     solid outline and the requirement's ID;
//   - a part it reaches through a scenario's steps, or a subsystem with an
//     allocated part inside, has a dashed one ("FC-14 via scenario");
//   - the other parts are dimmed.
// A click on a part takes its allocation off, or, when it has none, opens a
// menu: this part usage, or its part def (every usage).
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as requirements from "./requirements.js";
import * as state from "./state.js";
import * as statusbar from "./statusbar.js";
import * as store from "./store.js";

/** How long a click waits to see whether it is the first of a double-click (which opens the part). */
const DOUBLE_CLICK_WAIT_MS = 300;
let lastDoubleClickAt = 0;

interaction.onPartClick(takePartClick);
document.addEventListener("mousedown", noteDoubleClick, true);

function noteDoubleClick(event) {
  if (event.detail >= 2) lastDoubleClickAt = performance.now();
}

/** The selected requirement, when the Requirements mode is open. */
export function selectedRequirement() {
  if (state.editor.mode !== "requirements") return null;
  return requirements.requirementNamed(requirements.chosen.selected);
}

// ------------------------------------------------------------------ what each part shows

/** "solid", "dashed" or "dim" for a part on the open sheet; "" when no requirement is selected. */
export function markOf(sheet, part) {
  const requirement = selectedRequirement();
  if (!requirement) return "";
  const facts = factsOf(requirement.name);
  if (isAllocated(sheet, part, facts)) return "solid";
  if (isReached(sheet, part, facts)) return "dashed";
  return "dim";
}

/** The requirement's direct part paths, part defs and reached paths. */
function factsOf(requirement) {
  const allocations = requirements.allocationsOf(requirement);
  const targets = (kind) =>
    allocations.filter((each) => each.kind === kind).map((each) => each.target);
  const reached = targets("scenario").flatMap(requirements.scenarioReach);
  return {
    parts: targets("part"),
    partDefs: targets("part def"),
    reached: [...reached, ...targets("part")],
  };
}

function isAllocated(sheet, part, facts) {
  if (facts.partDefs.includes(model.typeKey(part))) return true;
  return pathsOf(sheet, part).some((path) => facts.parts.includes(path));
}

/** Reached by a scenario, or holding an allocated or reached part. */
function isReached(sheet, part, facts) {
  return pathsOf(sheet, part).some((path) =>
    facts.reached.some((each) => each === path || each.startsWith(`${path}.`)),
  );
}

function pathsOf(sheet, part) {
  return requirements
    .sheetPaths(sheet)
    .map((prefix) => requirements.joinPath(prefix, part.name));
}

/** The badge over a marked part: "FC-14" or "FC-14 via scenario". */
export function badgeOf(mark) {
  const requirement = selectedRequirement();
  if (!requirement || !["solid", "dashed"].includes(mark)) return "";
  if (mark === "solid") return requirement.shortName;
  return `${requirement.shortName} via scenario`;
}

// ------------------------------------------------------------------ a click on a part

/** In the mode, with a requirement selected, a click on a part allocates or takes off. */
function takePartClick(partName, event) {
  const requirement = selectedRequirement();
  if (!requirement) return false;
  const sheet = state.editor.sheet;
  const part = (model.partDef(sheet).parts || []).find(
    (each) => each.name === partName,
  );
  if (!part) return false;
  const clickedAt = performance.now();
  setTimeout(() => {
    if (lastDoubleClickAt < clickedAt) actOnClick(sheet, part, event);
  }, DOUBLE_CLICK_WAIT_MS);
  return true;
}

/** Take the allocation off, or offer to make one. */
function actOnClick(sheet, part, event) {
  const requirement = selectedRequirement();
  if (!requirement || state.editor.sheet !== sheet) return;
  const facts = factsOf(requirement.name);
  if (isAllocated(sheet, part, facts)) takeOff(sheet, part, requirement);
  else allocateMenu(event, part, requirement);
}

function takeOff(sheet, part, requirement) {
  const defName = model.typeKey(part);
  const facts = factsOf(requirement.name);
  if (facts.partDefs.includes(defName)) {
    send("remove_requirement_allocation", requirement, { def: defName });
    return;
  }
  const path = pathsOf(sheet, part).find((each) => facts.parts.includes(each));
  send("remove_requirement_allocation", requirement, { to: path });
}

function allocateMenu(event, part, requirement) {
  const entries = [
    { head: `Allocate ${requirement.shortName} to…` },
    partUsageChoice(part, requirement),
    partDefChoice(part, requirement),
  ];
  menus.menu(event.clientX, event.clientY, entries);
}

function partUsageChoice(part, requirement) {
  const paths = pathsOf(state.editor.sheet, part);
  const label = `${part.name} (this part usage)`;
  if (paths.length === 1)
    return {
      label,
      act: () => send("allocate_requirement", requirement, { to: paths[0] }),
    };
  return refusedChoice(label, partUsageRefusal(paths));
}

function partUsageRefusal(paths) {
  if (!paths.length) return "This sheet is not inside the FPGA.";
  return `This sheet's part def is used ${paths.length} times in the FPGA: allocate its part def, or each part usage from a sheet used once.`;
}

function partDefChoice(part, requirement) {
  const defName = model.typeKey(part);
  const label = `${defName} (its part def: every usage)`;
  if (requirements.isInDesignFile(defName))
    return {
      label,
      act: () => send("allocate_requirement", requirement, { def: defName }),
    };
  return refusedChoice(
    label,
    `${defName} is shared with other designs (library or IP): allocate its part usages instead.`,
  );
}

/** A choice that cannot be made here: it says why, and a click shows it in the hint line. */
function refusedChoice(label, why) {
  return { label: `${label} ✕`, note: why, act: () => statusbar.showHint(why) };
}

/** Run the operation for the selected requirement. */
export function send(operation, requirement, target) {
  return store.applyOp(operation, {
    top: requirements.topName(),
    requirement: requirement.name,
    ...target,
  });
}
