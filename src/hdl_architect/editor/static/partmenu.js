// HA 2: the right-click menu of a part on a sheet (a component).
//
// Each group of entries is made by its own function from `component`:
// {sheet, part, def}: the sheet it is on, its part name, and its part def.
//
// Only what belongs to this part usage, or to the drawing, is here: the
// part def's own settings (its description, name, kind, Crossbar, estimate)
// are on the General tab of its window, Open X… (the user, 2026-12-06:
// "The user should always know they can go to the window to find what
// they want").
//
// Trimmed 2026-12-07 (the user): no "Open its sheet" (double-click opens a
// subsystem's sheet), no Move one column (the mouse does it), no Rename
// instance and no Change definition (both on the Part usage tab); "Open
// X…" is "Properties…".
import * as addressDialogs from "./addressdialogs.js";
import * as addresses from "./addresses.js";
import * as edits from "./edits.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as partMove from "./partmove.js";
import * as selection from "./selection.js";

export function partMenu(event, sheet, part) {
  const component = { sheet, part, def: model.partType(sheet, part) };
  component.parts = selection.partsFor(part);
  const position = { x: event.clientX, y: event.clientY };
  if (component.parts.length > 1) {
    menus.menu(position.x, position.y, severalEntries(component));
    return;
  }
  menus.menu(position.x, position.y, [
    { head: `${component.part} : ${component.def}` },
    propertiesEntry(component),
    flipEntry(component),
    ...windowsEntries(component),
    ...partMove.moveEntries(component),
    { sep: true },
    deleteEntry(component),
  ]);
}

/** The menu of a part in a selection of several: what acts on all. */
function severalEntries(component) {
  const entries = partMove.moveEntries(component);
  const head = { head: `${component.parts.length} parts selected` };
  if (entries.length) return [head, ...entries];
  return [head, { head: "Nothing moves them all (no container takes them)" }];
}

// ------------------------------------------------------------------ the groups

/** Its window: its part def's tabs, then this part usage's. */
function propertiesEntry(component) {
  const { part, def } = component;
  return {
    label: "Properties…",
    act: () => partActionsWindow.openPartActions(part, def),
  };
}

function flipEntry(component) {
  const { sheet, part } = component;
  return {
    label: "Flip: swap its ports' sides  (F)",
    act: () => edits.flipComponent(sheet, part),
  };
}

/** A crossbar's memory map windows: on this part's connections, so here. */
function windowsEntries(component) {
  if (!addresses.canMarkCrossbars()) return [];
  if (!addresses.isCrossbar(component.def)) return [];
  const { sheet, part } = component;
  return [
    {
      label: "Memory map windows…",
      act: () => addressDialogs.editWindows(sheet, part),
    },
  ];
}

function deleteEntry(component) {
  return {
    label: "Delete",
    danger: true,
    act: () => edits.deletePart(component.sheet, component.part),
  };
}

// ------------------------------------------------------------------ double-click

/**
 * Double-click a part: a subsystem (anything drawn as a sheet) opens its
 * sheet; any other part opens its Properties window.
 */
export function openOnDoubleClick(sheet, part) {
  const def = model.partType(sheet, part);
  if (model.isSheet(def)) interaction.openSheet(def);
  else partActionsWindow.openPartActions(part, def);
}

/** What double-clicking part def `def`'s part does, for its tooltip. */
export function doubleClickHint(def) {
  if (model.isSheet(def)) return "Double-click to open its sheet.";
  return "Double-click for its properties.";
}
