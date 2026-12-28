// HA 2: the right-click menus of the sheet itself: its edge (the sheet's own
// ports) and its columns (new parts).
//
// `place` is where on the sheet the click was: {sheet, side} on an edge,
// {sheet, column, y} in a column (y in the drawing's coordinates).
import * as descriptions from "./descriptions.js";
import * as edits from "./edits.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as generalTab from "./partgeneraltab.js";
import * as portDialogs from "./portdialogs.js";
import * as state from "./state.js";

// ------------------------------------------------------------------ the edge

/** A right-click on the sheet's left or right edge: add a port of the sheet. */
export function edgeMenu(event, side) {
  event.preventDefault();
  const sheet = state.editor.sheet;
  const place = { sheet, side, y: interaction.svgPoint(event).y };
  menus.menu(event.clientX, event.clientY, [
    {
      label: "Add a port",
      submenu: () =>
        portDialogs.addPortEntries((type) =>
          portDialogs.newEdgePort(place, type),
        ),
    },
    sheetPropertiesEntry(sheet),
  ]);
}

/**
 * The sheet's own window: its part def's tabs (the user, 2026-12-06: a way
 * to reach it from the sheet; the top sheet has no parent to right-click).
 */
function sheetPropertiesEntry(sheet) {
  return {
    label: `Properties of this sheet (${sheet})…`,
    act: () => partActionsWindow.openPartDef(sheet, "partDef"),
  };
}

// ------------------------------------------------------------------ a column

/** A right-click in a column: add a part there, or change the columns. */
export function columnMenu(event, column) {
  event.preventDefault();
  const sheet = state.editor.sheet;
  const place = { sheet, column, y: interaction.svgPoint(event).y };
  const position = { x: event.clientX, y: event.clientY };
  menus.menu(position.x, position.y, [
    { head: `Column ${column + 1}` },
    ...newPartEntries(place),
    {
      label: "Add an instance of a library part…",
      act: () => libraryMenu(position, place),
    },
    sheetDescriptionEntry(sheet),
    sheetPropertiesEntry(sheet),
    { sep: true },
    ...columnEntries(place),
  ]);
}

/** "Add Rtl…", "Add Subsystem…", ...: a new part def of that kind, and a part of it. */
function newPartEntries(place) {
  const kinds = generalTab
    .kindsAvailable()
    .filter((kind) => model.sheetMayHold(place.sheet, kind));
  return kinds.map((kind) => ({
    label: `Add ${kind}…`,
    act: () => addNewPart(place, kind),
  }));
}

function sheetDescriptionEntry(sheet) {
  const described = model.partDef(sheet) && model.partDef(sheet).doc;
  return {
    label: `Description of this sheet (${sheet})${described ? " ✓" : ""}…`,
    act: () => descriptions.editDoc(`Description of ${sheet}`, { def: sheet }),
  };
}

function columnEntries(place) {
  const { sheet, column } = place;
  return [
    {
      label: "Add column to the left",
      act: () => edits.insertColumn(sheet, column),
    },
    {
      label: "Add column to the right",
      act: () => edits.insertColumn(sheet, column + 1),
    },
    {
      label: "Remove this column",
      danger: true,
      act: () => edits.removeColumn(sheet, column),
    },
  ];
}

/** Add a part of an existing part def (a library part). */
/**
 * The part defs by level, and an IP's by its group folder (the user,
 * 2026-12-10):
 *   Design ▸ …
 *   IP ▸ Clock_Domain_Crossing ▸ RST_SYNC
 *   Library ▸ …
 */
function libraryMenu(position, place) {
  const byLevel = partDefsByLevel(place.sheet);
  const entries = [{ head: "Add an instance of" }];
  for (const level of LEVELS) {
    const names = byLevel.get(level);
    if (names) entries.push(levelEntry(level, names, place));
  }
  menus.menu(position.x, position.y, entries);
}

const LEVELS = ["Design", "IP", "Library"];

function partDefsByLevel(sheet) {
  const byLevel = new Map();
  for (const name of model.instantiablePartDefNames()) {
    if (name === sheet || !model.sheetMayHold(sheet, name)) continue;
    const level = model.levelOfDefinition(name) || "Design";
    if (!byLevel.has(level)) byLevel.set(level, []);
    byLevel.get(level).push(name);
  }
  return byLevel;
}

function levelEntry(level, names, place) {
  const submenu =
    level === "IP"
      ? () => groupedEntries(names, place)
      : () => instanceEntries(names, place);
  return { label: level, submenu };
}

/** An IP's part defs under its group folder; ungrouped ones after the groups. */
function groupedEntries(names, place) {
  const byGroup = new Map();
  for (const name of names) {
    const group = model.ipGroupOf(model.packageOf(name));
    if (!byGroup.has(group)) byGroup.set(group, []);
    byGroup.get(group).push(name);
  }
  const groups = [...byGroup.keys()].filter(Boolean).sort();
  return [
    ...groups.map((group) => groupEntry(group, byGroup.get(group), place)),
    ...instanceEntries(byGroup.get("") || [], place),
  ];
}

function groupEntry(group, names, place) {
  return { label: group, submenu: () => instanceEntries(names, place) };
}

function instanceEntries(names, place) {
  return [...names].sort().map((name) => ({
    label: `${name}  (${model.kindOf(name) || "part"})`,
    act: () => addInstance(place, name),
  }));
}

// edits.addComponent's last argument says which of the two it is.
function addNewPart(place, kind) {
  edits.addComponent(place.sheet, place.column, place.y, kind, false);
}

function addInstance(place, defName) {
  edits.addComponent(place.sheet, place.column, place.y, defName, true);
}
