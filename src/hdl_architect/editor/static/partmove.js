// HA 2: moving a part usage into a HW assembly or subsystem on its sheet,
// or out of one to the sheet above (core/move_parts.py; the user,
// 2026-12-28, docs/board-level-mockup.md, D2 mockup). The part's menu:
//
//   Move into ▸  ALARMS (Alarms)        the containers on this sheet that
//                                       may hold it, each used once
//   Move out to SensorHubFpgaSystem     on a container's own sheet
//
// One undo step each; the server adds or removes the edge ports and
// rewires, and says what it did on the hint line.
import * as model from "./model.js";
import * as store from "./store.js";
import * as layout from "./layout.js";

const CONTAINER_KINDS = ["HwAssembly", "Subsystem", "ComponentSubsystem"];

/** The part menu's move entries for `component` = {sheet, part, def}. */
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

/** The containers on the part's sheet it may go into. */
function targetsFor(component) {
  const { sheet, part, def } = component;
  return model
    .partsOf(sheet)
    .filter((usage) => usage.name !== part)
    .map((usage) => ({
      name: usage.name,
      def: model.partType(sheet, usage.name),
    }))
    .filter((target) => isMovableContainer(target.def))
    .filter((target) => model.sheetMayHold(target.def, def));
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
  if (!outer || !model.sheetMayHold(outer, component.def)) return [];
  return [{ label: `Move out to ${outer}`, act: () => moveOut(component) }];
}

// ------------------------------------------------------------------ the ops

function moveInto(component, target) {
  const { sheet, part } = component;
  const args = { sheet, parts: [part], into: target };
  return store.applyOp("move_into", args, () => forgetPlace(sheet, part));
}

function moveOut(component) {
  const { sheet, part } = component;
  const args = { sheet, parts: [part] };
  return store.applyOp("move_out", args, () => forgetPlace(sheet, part));
}

/** The part left this sheet: its place on it goes (the other sheet lays it
 * out as a new part). */
function forgetPlace(sheet, part) {
  delete layout.sheetLayout(sheet).parts[part];
}
