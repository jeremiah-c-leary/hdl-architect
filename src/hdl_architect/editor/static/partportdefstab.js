// HA 2: the Port defs tab of the part def window (partactionswindow.js),
// after Items (the user, 2026-11-29: "another tab after items called port
// defs... add or remove port defs"): the interfaces [port def] the part's
// ports use, then the design's others; each with the items it carries,
// picked here (a direction and an item def). The library's are listed,
// greyed, and not changed here.
//
//   Port def         Role                        Items it carries               Used by
//   TimeStampSource  driver (Time)               out timeStamp : TimeStamp ✕ [+]  5 ports  ✕
//   TimeStampSink    mirror of TimeStampSource   in timeStamp : TimeStamp        11 ports
//   [+ Port def]
//
// Only this part def's port defs are listed, and the design's that no port
// uses yet (a new one). Items are kept on the driving role and its mirror
// carries them in and out swapped; either row picks them, from its side. An item is named after its item def (TimeStamp: timeStamp).
// + Port def is the New interface… window; ✕ deletes both roles (refused
// while a port uses one).
import * as dom from "./dom.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as portDialogs from "./portdialogs.js";
import * as portItems from "./portitems.js";
import * as store from "./store.js";

const HEADINGS = [
  "",
  "Port def",
  "Role",
  "Items it carries",
  "Used by",
  "To do",
  "",
];
const SWAP = { in: "out", out: "in" };
const DIRECTIONS = [
  ["out", "out"],
  ["in", "in"],
];

/** Port defs with a pick open ([+] pressed): port def name -> direction. */
const picks = new Map();
/** The window's redraw, given with the table. */
let redraw = () => {};

/** Forget open picks (a new part shown). */
export function clearPicks() {
  picks.clear();
}

// ------------------------------------------------------------------ rows

/**
 * The port defs this part def's ports use, then the design's that no port
 * uses yet (a new one, made here, is for this part def: the user,
 * 2026-11-29). Other parts' port defs are left out.
 */
export function portDefRows(defName) {
  const used = usedPortDefs(defName);
  const unused = designPortDefs().filter(
    (name) => !used.includes(name) && isUnused(name),
  );
  return [...new Set([...used, ...unused])].map(portDefRow);
}

/** How many port defs have something to fix. */
export function problemCount(defName) {
  return portDefRows(defName).filter((row) => row.problems.length).length;
}

/** Neither role of the interface types any port (a new interface). */
function isUnused(name) {
  return bothRoles(name).every((role) => !portsTypedBy(role).length);
}

function usedPortDefs(defName) {
  const names = model
    .portsOfDef(defName)
    .filter((port) => port.type)
    .map((port) => model.unqualifiedName(port.type));
  return [...new Set(names)].filter((name) => model.portDef(name));
}

/** The driving role first, then its mirror (if it has one). */
function bothRoles(name) {
  const driver = portItems.drivingRole(name);
  const mirror = mirrorOf(driver);
  return mirror ? [driver, mirror] : [driver];
}

function mirrorOf(driver) {
  return model
    .portDefNames()
    .find(
      (name) =>
        model.unqualifiedName(model.portDef(name).conjugateOf || "") === driver,
    );
}

function designPortDefs() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "portDefs"),
    )
    .filter((definition) => !definition.isAbstract)
    .flatMap((definition) => bothRoles(definition.name));
}

function portDefRow(name) {
  const definition = model.portDef(name);
  const row = {
    name,
    definition,
    isMirror: Boolean(definition.conjugateOf),
    inLibrary: isLibrary(name),
    isNet: interfaces.isGlobalNet(name),
    items: portItems.interfaceItems(name),
    users: portsTypedBy(name),
  };
  row.problems = problems(row);
  return row;
}

function isLibrary(name) {
  return model.isLibraryPackage(model.packageOf(name));
}

/** "TIMESTAMP.timestamp0": every port usage typed by it. */
function portsTypedBy(name) {
  return model.partDefNames().flatMap((defName) =>
    model
      .portsOfDef(defName)
      .filter((port) => model.unqualifiedName(port.type) === name)
      .map((port) => `${defName}.${model.portId(port)}`),
  );
}

/** A design's driving role (not a net) must carry something, each item typed. */
function problems(row) {
  if (row.inLibrary || row.isNet) return [];
  if (!row.items.length)
    return ["carries no items: no action can use its ports"];
  return row.items
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
}

// ------------------------------------------------------------------ the table

/** The Port defs tab: the table and + Port def; `redrawWindow` after a pick. */
export function portDefsTable(defName, redrawWindow) {
  redraw = redrawWindow;
  const holder = dom.element("div");
  const table = dom.element("table", "pk-table pa-portdefs-table");
  table.append(tableHead());
  const body = dom.element("tbody");
  for (const row of portDefRows(defName)) body.append(tableRow(row));
  table.append(body);
  holder.append(table, addPortDefButton());
  return holder;
}

function tableHead() {
  const head = dom.element("thead");
  const row = dom.element("tr");
  for (const text of HEADINGS) row.append(dom.element("th", "", text));
  head.append(row);
  return head;
}

function tableRow(row) {
  const made = dom.element("tr", rowClass(row));
  made.dataset.portDef = row.name;
  made.append(dom.element("td", "pk-mark", row.problems.length ? "⚠" : ""));
  made.append(dom.element("td", "", row.name));
  made.append(dom.element("td", "", roleText(row)));
  made.append(itemsCell(row));
  made.append(usedByCell(row));
  made.append(dom.element("td", "pk-problems", row.problems.join("; ")));
  made.append(deleteCell(row));
  return made;
}

function rowClass(row) {
  if (row.problems.length) return "pk-row pk-todo";
  if (row.inLibrary) return "pk-row pa-library";
  return "pk-row";
}

function roleText(row) {
  if (row.isNet) return "a clock or reset (a net)";
  if (row.isMirror)
    return `mirror of ${model.unqualifiedName(row.definition.conjugateOf)}`;
  const family = (row.definition.specializes || [])[0];
  const familyText = family ? ` (${model.unqualifiedName(family)})` : "";
  const library = row.inLibrary ? ", library" : "";
  return `driver${familyText}${library}`;
}

function usedByCell(row) {
  const count = row.users.length;
  const cell = dom.element("td", "", count === 1 ? "1 port" : `${count} ports`);
  cell.title = row.users.join("\n");
  return cell;
}

function deleteCell(row) {
  const cell = dom.element("td");
  if (!row.inLibrary)
    cell.append(
      dom.button("✕", `Delete ${row.name} and its other role`, () =>
        deletePortDef(row),
      ),
    );
  return cell;
}

function addPortDefButton() {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Port def",
    "A new interface: its family, its two roles, its signals",
    () => portDialogs.newInterface(),
  );
  button.id = "paAddPortDef";
  holder.append(button);
  return holder;
}

function deletePortDef(row) {
  if (!confirm(`Delete the port def ${row.name} and its other role?`)) return;
  store.applyOp("delete_interface", { name: row.name });
}

// ------------------------------------------------------------------ the items cell

/** The items it carries, each with ✕ on the driver, then [+] or the pick. */
function itemsCell(row) {
  const cell = dom.element("td", "pa-carried");
  for (const item of row.items) cell.append(itemChip(row, item));
  if (showsSwapped(row))
    cell.append(dom.element("span", "pa-type", "(in and out swapped)"));
  if (!isEditable(row)) return cell;
  if (picks.has(row.name)) cell.append(pickRow(row));
  else cell.append(addButton(row));
  return cell;
}

function showsSwapped(row) {
  return row.isMirror && !row.inLibrary && row.items.length > 0;
}

function isEditable(row) {
  return !row.inLibrary && !row.isNet;
}

function itemChip(row, item) {
  const text = `${item.direction} ${model.itemText(item.name, item.type)}`;
  const chip = dom.element("span", "pa-chip", text);
  if (isEditable(row) && isOwnItem(row, item))
    chip.append(
      dom.button("✕", `${row.name} no longer carries ${item.name}`, () =>
        removeItem(row, item),
      ),
    );
  return chip;
}

/** An item it declares itself (not one from its family). */
function isOwnItem(row, item) {
  return ownItems(row).some((own) => own.name === item.name);
}

/** The items the interface declares itself, from this role's side (a mirror's swapped). */
function ownItems(row) {
  const driver = model.portDef(portItems.drivingRole(row.name));
  const items = (driver && driver.items) || [];
  if (!row.isMirror) return items;
  return items.map((item) => ({ ...item, direction: SWAP[item.direction] }));
}

function addButton(row) {
  const button = dom.button("+", `${row.name} carries one more item`, () =>
    openPick(row),
  );
  button.dataset.role = `${row.name}|add`;
  return button;
}

/** [out ▾] [item def ▾]: picking the item def saves it. */
function pickRow(row) {
  const holder = dom.element("div", "pa-pick");
  const direction = dom.picker(DIRECTIONS, picks.get(row.name));
  direction.dataset.role = `${row.name}|direction`;
  direction.onchange = () => picks.set(row.name, direction.value);
  const itemDef = dom.groupedPicker(itemDefGroups(), "");
  itemDef.dataset.role = `${row.name}|itemDef`;
  itemDef.onchange = () => addItem(row, itemDef.value);
  const cancel = dom.button("✕", "Cancel", () => closePick(row));
  holder.append(direction, itemDef, cancel);
  return holder;
}

/** The design's item defs first, then the library's. */
function itemDefGroups() {
  const names = model.itemDefNames();
  const library = names.filter((name) => isLibrary(name));
  const design = names.filter((name) => !library.includes(name));
  return [
    { label: "This design", names: design },
    { label: "Library", names: library },
  ];
}

// ------------------------------------------------------------------ changes

function openPick(row) {
  picks.set(row.name, "out");
  redraw();
  focusRole(`${row.name}|direction`);
}

function closePick(row) {
  picks.delete(row.name);
  redraw();
  focusRole(`${row.name}|add`);
}

/** It carries one more item, of that item def, named after it. */
async function addItem(row, itemDef) {
  if (!itemDef) return;
  const direction = picks.get(row.name);
  picks.delete(row.name);
  const items = [...ownItems(row), newItem(row, itemDef, direction)];
  await saveItems(row, items);
  focusRole(`${row.name}|add`);
}

/** {name: timeStamp, direction, type: TimeStamp}; the name made unique. */
function newItem(row, itemDef, direction) {
  const taken = new Set(row.items.map((item) => item.name));
  const base = itemDef.charAt(0).toLowerCase() + itemDef.slice(1);
  let name = base;
  for (let number = 2; taken.has(name); number += 1) name = `${base}${number}`;
  return { name, direction, type: itemDef };
}

function removeItem(row, item) {
  const items = ownItems(row).filter((own) => own.name !== item.name);
  saveItems(row, items);
}

async function saveItems(row, items) {
  await store.applyOp("set_interface_items", { def: row.name, items });
  redraw();
}

function focusRole(role) {
  const element = document.querySelector(
    `#paBody [data-role="${CSS.escape(role)}"]`,
  );
  if (element) element.focus();
}
