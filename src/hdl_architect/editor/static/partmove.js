// HA 2: moving part usages into a HW assembly or subsystem on their sheet,
// or out of one to the sheet above (core/move_parts.py; the user,
// 2026-12-28, docs/board-level-mockup.md, D2 mockup). The part's menu:
//
//   Move into ▸  ALARMS (Alarms)        the containers on this sheet that
//                                       may hold them, each used once
//   Move out to SensorHubFpgaSystem     on a container's own sheet
//
// With several parts selected (selection.js, Shift+click) the entries move
// them all: `component.parts`. One undo step each; the server adds or
// removes the edge ports and rewires, and says what it did on the hint line.
import * as layout from "./layout.js";
import * as model from "./model.js";
import * as selection from "./selection.js";
import * as store from "./store.js";

const CONTAINER_KINDS = ["HwAssembly", "Subsystem", "ComponentSubsystem"];

/** The part menu's move entries for `component` = {sheet, part, def,
 * parts}. */
export function moveEntries(component) {
  return [...intoEntries(component), ...outEntries(component)];
}

function intoEntries(component) {
  const targets = targetsFor(component);
  if (!targets.length) return [];
  const submenu = () => targets.map((target) => intoEntry(component, target));
  return [{ label: "Move into", submenu }];
}

function intoEntry(component, target) {
  return {
    label: `${target.name} (${target.def})`,
    act: () => moveInto(component, target.name),
  };
}

/** The containers on the parts' sheet they may all go into. */
function targetsFor(component) {
  const { sheet } = component;
  const moving = partsOf(component);
  return model
    .partsOf(sheet)
    .filter((usage) => !moving.includes(usage.name))
    .map((usage) => targetOf(sheet, usage))
    .filter((target) => isMovableContainer(target.def))
    .filter((target) => holdsAll(target.def, component));
}

function targetOf(sheet, usage) {
  return { name: usage.name, def: model.partType(sheet, usage.name) };
}

/** The parts the entries move: the selection, or the one part. */
function partsOf(component) {
  return component.parts || [component.part];
}

function holdsAll(container, component) {
  return partsOf(component).every((part) =>
    model.sheetMayHold(container, model.partType(component.sheet, part)),
  );
}

function isMovableContainer(def) {
  return CONTAINER_KINDS.includes(model.kindOf(def)) && usageCount(def) === 1;
}

/** How many part usages of `def` the model has. */
function usageCount(def) {
  let count = 0;
  for (const name of model.partDefNames())
    count += model
      .partsOf(name)
      .filter((usage) => model.partType(name, usage.name) === def).length;
  return count;
}

function outEntries(component) {
  const { sheet } = component;
  if (!isMovableContainer(sheet)) return [];
  const outer = model.sheetContaining(sheet);
  if (!outer || !holdsAll(outer, component)) return [];
  return [{ label: `Move out to ${outer}`, act: () => moveOut(component) }];
}

// ------------------------------------------------------------------ the ops

function moveInto(component, target) {
  const { sheet } = component;
  const parts = partsOf(component);
  const args = { sheet, parts, into: target };
  return store.applyOp("move_into", args, () => forgetPlaces(sheet, parts));
}

function moveOut(component) {
  const { sheet } = component;
  const parts = partsOf(component);
  const args = { sheet, parts };
  return store.applyOp("move_out", args, () => forgetPlaces(sheet, parts));
}

/** The parts left this sheet: their places on it go (the other sheet lays
 * them out as new parts), and so does the selection. */
function forgetPlaces(sheet, parts) {
  for (const part of parts) delete layout.sheetLayout(sheet).parts[part];
  selection.clear();
}
