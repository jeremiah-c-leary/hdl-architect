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
import * as addressDialogs from "./addressdialogs.js";
import * as addresses from "./addresses.js";
import * as dialogs from "./dialogs.js";
import * as edits from "./edits.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";

export function partMenu(event, sheet, part) {
  const component = { sheet, part, def: model.partType(sheet, part) };
  const position = { x: event.clientX, y: event.clientY };
  menus.menu(position.x, position.y, [
    { head: `${component.part} : ${component.def}` },
    ...openEntries(component),
    ...moveEntries(component),
    { sep: true },
    ...usageEntries(component, position),
    ...windowsEntries(component),
    { sep: true },
    deleteEntry(component),
  ]);
}

// ------------------------------------------------------------------ the groups

/** Open its sheet, or its window (its part def's settings, ports and actions). */
function openEntries(component) {
  const { part, def } = component;
  return [
    { label: "Open its sheet", act: () => interaction.openSheet(def) },
    {
      label: `Open ${def}…  (its settings, ports and actions)`,
      act: () => partActionsWindow.openPartActions(part, def),
    },
  ];
}

/** Move it on this sheet. */
function moveEntries(component) {
  const { sheet, part } = component;
  return [
    {
      label: "Flip: swap its ports' sides  (F)",
      act: () => edits.flipComponent(sheet, part),
    },
    {
      label: "Move one column left  (Ctrl+←)",
      act: () => edits.moveColumn(sheet, part, -1),
    },
    {
      label: "Move one column right (Ctrl+→)",
      act: () => edits.moveColumn(sheet, part, +1),
    },
  ];
}

/** This part usage's own: its name and which part def it is. */
function usageEntries(component, position) {
  const { sheet, part } = component;
  return [
    {
      label: "Rename instance…",
      act: () => askAndRenamePart(sheet, part),
    },
    {
      label: "Change definition…",
      act: () => changeDefinitionMenu(component, position),
    },
  ];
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

// ------------------------------------------------------------------ what they ask

function askAndRenamePart(sheet, part) {
  const name = dialogs.askName("Instance name", part);
  if (name && name !== part) edits.renamePart(sheet, part, name);
}

/** Make the part an instance of another part def. */
function changeDefinitionMenu(component, position) {
  const { sheet, part, def } = component;
  const entries = [{ head: `Type of ${part}` }];
  for (const name of model.instantiablePartDefNames()) {
    if (name === sheet) continue;
    entries.push({
      label: ticked(name, name === def),
      act: () => edits.setPartDef(sheet, part, name),
    });
  }
  menus.menu(position.x, position.y, entries);
}

/** "✓ name" for the current choice. */
export function ticked(name, isCurrent) {
  return isCurrent ? `✓ ${name}` : name;
}
