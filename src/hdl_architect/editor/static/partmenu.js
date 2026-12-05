// HA 2: the right-click menu of a part on a sheet (a component).
//
// Each group of entries is made by its own function from `component`:
// {sheet, part, def}: the sheet it is on, its part name, and its part def.
import * as addressDialogs from "./addressdialogs.js";
import * as addresses from "./addresses.js";
import * as descriptions from "./descriptions.js";
import * as dialogs from "./dialogs.js";
import * as edits from "./edits.js";
import * as estimates from "./estimates.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as portDialogs from "./portdialogs.js";
import * as state from "./state.js";

/** Kinds that are not offered: a part def is never just one of these, and
 * a UserIp is made by `ha new-ip`, in a folder of its own (the IP trial). */
const HIDDEN_KINDS = new Set(["FpgaComponent", "Container", "UserIp"]);

export function partMenu(event, sheet, part) {
  const component = { sheet, part, def: model.partType(sheet, part) };
  const position = { x: event.clientX, y: event.clientY };
  menus.menu(position.x, position.y, [
    { head: `${component.part} : ${component.def}` },
    ...arrangeEntries(component),
    ...addPortEntries(component),
    { sep: true },
    ...definitionEntries(component, position),
    ...estimates.estimateItems(component),
    ...addressEntries(component),
    { sep: true },
    deleteEntry(component),
  ]);
}

/** The kinds of part def the model has (Rtl, Subsystem, ...), to choose from. */
export function kindsAvailable() {
  return Object.keys(state.KIND_COLORS).filter(
    (kind) => model.partDef(kind) && !HIDDEN_KINDS.has(kind),
  );
}

// ------------------------------------------------------------------ the groups

/** Open its sheet, and move it on this one. */
function arrangeEntries(component) {
  const { sheet, part, def } = component;
  return [
    { label: "Open its sheet", act: () => interaction.openSheet(def) },
    {
      label: `Open ${def}…`,
      act: () => partActionsWindow.openPartActions(component.part, def),
    },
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

/** Add a port to its part def: by family ▸ interface, as on the sheet's edge. */
function addPortEntries(component) {
  const def = component.def;
  return [
    {
      label: "Add a port",
      submenu: () =>
        portDialogs.addPortEntries((type) =>
          portDialogs.newComponentPort(def, type),
        ),
    },
  ];
}

/** Its description, names, kind and definition. */
function definitionEntries(component, position) {
  const def = component.def;
  return [
    descriptionEntry(def),
    ...renameEntries(component),
    {
      label: `Kind: ${model.kindOf(def) || "none"}…`,
      act: () => kindMenu(def, position),
    },
    {
      label: "Change definition…",
      act: () => changeDefinitionMenu(component, position),
    },
  ];
}

/** Mark its part def as a crossbar or not; a crossbar's windows. */
function addressEntries(component) {
  if (!addresses.canMarkCrossbars()) return [];
  const { sheet, part, def } = component;
  const isCrossbar = addresses.isCrossbar(def);
  const entries = [
    {
      label: `Crossbar${isCrossbar ? " ✓" : ""}  (${def}, every instance)`,
      act: () => edits.setCrossbar(def, !isCrossbar),
    },
  ];
  if (isCrossbar)
    entries.push({
      label: "Memory map windows…",
      act: () => addressDialogs.editWindows(sheet, part),
    });
  return entries;
}

function renameEntries(component) {
  const { sheet, part, def } = component;
  return [
    {
      label: "Rename instance…",
      act: () => askAndRenamePart(sheet, part),
    },
    {
      label: `Rename definition ${def}…`,
      act: () => askAndRenameDef(def),
    },
  ];
}

function descriptionEntry(def) {
  const described = model.partDef(def) && model.partDef(def).doc;
  const title = `Description of ${def} (every instance)`;
  return {
    label: `Description of ${def}${described ? " ✓" : ""}…`,
    act: () => descriptions.editDoc(title, { def }),
  };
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

function askAndRenameDef(def) {
  const name = dialogs.askName("Definition name", def);
  if (!name || name === def) return;
  if (model.isDefined(name)) alert(`${name} already exists.`);
  else edits.renameDef(def, name);
}

/** Choose the part def's kind (Rtl, Subsystem, ...). */
function kindMenu(def, position) {
  const entries = [{ head: `${def} is a…` }];
  for (const kind of kindsAvailable())
    entries.push({
      label: ticked(kind, kind === model.kindOf(def)),
      act: () => edits.setKind(def, kind),
    });
  if (entries.length === 1)
    entries.push({
      head: "No kinds in the model (part defs named Rtl, VendorIp, ...)",
    });
  menus.menu(position.x, position.y, entries);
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
