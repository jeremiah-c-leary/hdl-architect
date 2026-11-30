// HA 2: the Ports tab of the part def window (partactionswindow.js): each
// port of the part def, its interface [port def], and the items it carries
// that way (its own or its interface's: portitems.js), with what is still
// to do. Ports come before Actions: an action's item travels by a port, as
// one of the items the port carries.
//
//   Port        Interface [port def]  Items it carries                To do
//   csr         Axi4LiteSubordinate   in write, out writeResponse, …
//   timestamp0  TimeStampSource                                       ⚠ carries no items  [Items…]
//
// Items… sets the interface's items (every port of that interface gets
// them). Clocks and resets are nets: they carry no items, and need none.
import * as dom from "./dom.js";
import * as interfaceItems from "./interfaceitems.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";

const HEADINGS = [
  "",
  "Port",
  "Interface [port def]",
  "Items it carries",
  "To do",
  "",
];

/** The part def's ports: {name, type, items, note, problems, canEditItems}. */
export function portRows(defName) {
  return model.portsOfDef(defName).map(portRow);
}

/** How many ports have something to fix. */
export function problemCount(defName) {
  return portRows(defName).filter((row) => row.problems.length).length;
}

function portRow(port) {
  const type = model.unqualifiedName(port.type);
  const items = port.type ? portItems.portItems(port) : [];
  return {
    name: model.portId(port),
    type,
    items: items
      .map(
        (item) => `${item.direction} ${model.itemText(item.name, item.type)}`,
      )
      .join(", "),
    note: portNote(port),
    problems: portProblems(port, items),
    canEditItems: canEditItems(port),
  };
}

function isNet(port) {
  return Boolean(port.type) && interfaces.isGlobalNet(port.type);
}

/** Not a fault, but worth saying: a net, or no interface yet. */
function portNote(port) {
  if (!port.type) return "no interface yet";
  if (isNet(port)) return "a clock or reset: a net, no items";
  return "";
}

function portProblems(port, items) {
  if (!port.type || isNet(port)) return [];
  if (!items.length) return ["carries no items: no action can use it"];
  return items
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
}

function canEditItems(port) {
  if (!port.type || isNet(port)) return false;
  return model.portDef(model.unqualifiedName(port.type)) !== null;
}

// ------------------------------------------------------------------ the table

/** The Ports tab's table. */
export function portsTable(defName) {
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
  made.append(dom.element("td", "", row.items));
  made.append(toDoCell(row));
  const action = dom.element("td");
  if (row.canEditItems) action.append(itemsButton(row));
  made.append(action);
  return made;
}

function toDoCell(row) {
  if (row.problems.length)
    return dom.element("td", "pk-problems", row.problems.join("; "));
  return dom.element("td", "pa-type", row.note);
}

function itemsButton(row) {
  return dom.button(
    "Items…",
    `The items ${row.type} carries (every port of that interface)`,
    () => interfaceItems.editInterfaceItems(row.type),
  );
}
