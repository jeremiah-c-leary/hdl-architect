// HA 2: the Ports tab of the part def window (partactionswindow.js): each
// port of the part def, its interface [port def], and the items it carries,
// picked here: a direction and an item def (the user, 2026-11-29: "on the
// ports I just select the items it carries and the direction"). Ports come
// after Items (where item defs are made) and before Actions (an action's
// item travels by a port, as one of the items the port carries).
//
//   Port        Interface [port def]  Items it carries
//   csr         Axi4LiteSubordinate   in write : RegisterWrite, …  (library)
//   timestamp0  TimeStampSource       out timeStamp : TimeStamp [✕]  [+]
//                                     [out ▾] [TimeStamp ▾]  every TimeStampSource port
//
// Items belong to the interface, not the port: a pick is made on the
// driving role (in and out swapped for a port of the mirror role), and
// every port of that interface carries it. The item is named after its item
// def (TimeStamp: timeStamp). The library's interfaces are not changed
// here. Clocks and resets are nets: they carry no items, and need none.
import * as dom from "./dom.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as store from "./store.js";

const HEADINGS = [
  "",
  "Port",
  "Interface [port def]",
  "Items it carries",
  "To do",
];
const SWAP = { in: "out", out: "in" };
const DIRECTIONS = [
  ["out", "out"],
  ["in", "in"],
];

/** Ports with a pick open ([+] pressed): port name -> direction. */
const picks = new Map();
/** The window's redraw, given with the table. */
let redraw = () => {};

/** Forget open picks (a new part shown). */
export function clearPicks() {
  picks.clear();
}

// ------------------------------------------------------------------ rows

/** The part def's ports: {port, name, type, items, note, problems, editable}. */
export function portRows(defName) {
  return model.portsOfDef(defName).map(portRow);
}

/** How many ports have something to fix. */
export function problemCount(defName) {
  return portRows(defName).filter((row) => row.problems.length).length;
}

function portRow(port) {
  return {
    port,
    name: model.portId(port),
    type: model.unqualifiedName(port.type),
    items: port.type ? portItems.portItems(port) : [],
    note: portNote(port),
    problems: portProblems(port),
    editable: isEditable(port),
  };
}

function isNet(port) {
  return Boolean(port.type) && interfaces.isGlobalNet(port.type);
}

/** Not a fault, but worth saying: a net, no interface yet, or the library's. */
function portNote(port) {
  if (!port.type) return "no interface yet";
  if (isNet(port)) return "a clock or reset: a net, no items";
  if (!isEditable(port)) return "the library's interface";
  return "";
}

function portProblems(port) {
  if (!port.type || isNet(port)) return [];
  const items = portItems.portItems(port);
  if (!items.length) return ["carries no items: no action can use it"];
  return items
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
}

/** A design's own interface (not the library's, not a net). */
function isEditable(port) {
  if (!port.type || isNet(port)) return false;
  const driver = model.portDef(portItems.drivingRole(port.type));
  if (!driver) return false;
  return !model.isLibraryPackage(model.packageOf(driver.name));
}

// ------------------------------------------------------------------ the table

/** The Ports tab's table; `redrawWindow` redraws the window after a pick. */
export function portsTable(defName, redrawWindow) {
  redraw = redrawWindow;
  const rows = portRows(defName);
  if (!rows.length)
    return dom.element(
      "div",
      "hint-s pa-empty",
      "No ports yet: Add a port on the part.",
    );
  const table = dom.element("table", "pk-table pa-ports-table");
  table.append(tableHead());
  const body = dom.element("tbody");
  for (const row of rows) body.append(tableRow(row));
  table.append(body);
  return table;
}

function tableHead() {
  const head = dom.element("thead");
  const row = dom.element("tr");
  for (const text of HEADINGS) row.append(dom.element("th", "", text));
  head.append(row);
  return head;
}

function tableRow(row) {
  const made = dom.element(
    "tr",
    row.problems.length ? "pk-row pk-todo" : "pk-row",
  );
  made.dataset.port = row.name;
  made.append(dom.element("td", "pk-mark", row.problems.length ? "⚠" : ""));
  made.append(dom.element("td", "", row.name));
  made.append(dom.element("td", "", row.type));
  made.append(itemsCell(row));
  made.append(toDoCell(row));
  return made;
}

function toDoCell(row) {
  if (row.problems.length)
    return dom.element("td", "pk-problems", row.problems.join("; "));
  return dom.element("td", "pa-type", row.note);
}

// ------------------------------------------------------------------ the items cell

/** The items the port carries, each with ✕ where it can go, then [+] or the pick. */
function itemsCell(row) {
  const cell = dom.element("td", "pa-carried");
  for (const item of row.items) cell.append(itemChip(row, item));
  if (!row.editable) return cell;
  if (picks.has(row.name)) cell.append(pickRow(row));
  else cell.append(addButton(row));
  return cell;
}

function itemChip(row, item) {
  const chip = dom.element("span", "pa-chip", itemText(item));
  if (row.editable && isDriverItem(row, item))
    chip.append(
      dom.button("✕", `${row.type} no longer carries ${item.name}`, () =>
        removeItem(row, item),
      ),
    );
  return chip;
}

function itemText(item) {
  return `${item.direction} ${model.itemText(item.name, item.type)}`;
}

/** An item the interface's driving role declares itself (not one from its family or the port). */
function isDriverItem(row, item) {
  return driverItems(row).some((own) => own.name === item.name);
}

function driverItems(row) {
  const driver = model.portDef(portItems.drivingRole(row.type));
  return (driver && driver.items) || [];
}

function addButton(row) {
  const button = dom.button("+", `${row.type} carries one more item`, () =>
    openPick(row),
  );
  button.dataset.role = `${row.name}|add`;
  return button;
}

/** [out ▾] [item def ▾]  every TimeStampSource port: picking the item def saves it. */
function pickRow(row) {
  const holder = dom.element("div", "pa-pick");
  const direction = dom.picker(DIRECTIONS, picks.get(row.name));
  direction.dataset.role = `${row.name}|direction`;
  direction.onchange = () => picks.set(row.name, direction.value);
  const itemDef = dom.groupedPicker(itemDefGroups(), "");
  itemDef.dataset.role = `${row.name}|itemDef`;
  itemDef.onchange = () => addItem(row, itemDef.value);
  const cancel = dom.button("✕", "Cancel", () => closePick(row));
  const note = dom.element("span", "pa-type", `every ${row.type} port`);
  holder.append(direction, itemDef, cancel, note);
  return holder;
}

/** The design's item defs first, then the library's. */
function itemDefGroups() {
  const names = model.itemDefNames();
  const library = names.filter((name) =>
    model.isLibraryPackage(model.packageOf(name)),
  );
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

/** The interface carries one more item, of that item def, named after it. */
async function addItem(row, itemDef) {
  if (!itemDef) return;
  const direction = picks.get(row.name);
  picks.delete(row.name);
  const items = [...driverItems(row), newItem(row, itemDef, direction)];
  await saveItems(row, items);
  focusRole(`${row.name}|add`);
}

/** {name: timeStamp, direction (the driving role's), type: TimeStamp}. */
function newItem(row, itemDef, direction) {
  const taken = new Set(row.items.map((item) => item.name));
  const base = itemDef.charAt(0).toLowerCase() + itemDef.slice(1);
  let name = base;
  for (let number = 2; taken.has(name); number += 1) name = `${base}${number}`;
  const onDriver = isMirror(row) ? SWAP[direction] : direction;
  return { name, direction: onDriver, type: itemDef };
}

function isMirror(row) {
  const definition = model.portDef(row.type);
  return Boolean(definition && definition.conjugateOf);
}

function removeItem(row, item) {
  const items = driverItems(row).filter((own) => own.name !== item.name);
  saveItems(row, items);
}

async function saveItems(row, items) {
  await store.applyOp("set_interface_items", {
    def: portItems.drivingRole(row.type),
    items,
  });
  redraw();
}

function focusRole(role) {
  const element = document.querySelector(
    `#paBody [data-role="${CSS.escape(role)}"]`,
  );
  if (element) element.focus();
}
