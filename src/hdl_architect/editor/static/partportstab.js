// HA 2: the Port usages tab of the part def window (partactionswindow.js),
// after Port defs (the user, 2026-11-29: "the Ports tab make Port Usage, and
// that is where we will assign port defs to port usages"): each port
// [port usage] of the part def, its port def picked here, and what it
// carries (read only: its port def's items, set on Port defs).
//
//   Port        Port def                  Carries (from its port def)
//   csr         [Axi4LiteSubordinate ▾]   in write : RegisterWrite, …       ✕
//   timestamp0  [TimeStampSource ▾]       out timeStamp : TimeStamp         ✕
//   [+ Port usage]
//
// Picking a port def is Set interface ▸ on the sheet; + Port usage is Add a
// port (with no port def yet: pick it in the table); ✕ deletes the port and
// its wires.
import * as dom from "./dom.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as portDialogs from "./portdialogs.js";
import * as portItems from "./portitems.js";
import * as store from "./store.js";

const HEADINGS = [
  "",
  "Port",
  "Port def",
  "Carries (from its port def)",
  "To do",
  "",
];
const NO_PORT_DEF = "__none__";

/** The part def's ports: {port, name, type, items, note, problems}. */
export function portRows(defName) {
  return model.portsOfDef(defName).map(portRow);
}

/** How many ports have something to fix: no port def yet. */
export function problemCount(defName) {
  return portRows(defName).filter((row) => row.problems.length).length;
}

function portRow(port) {
  const type = model.unqualifiedName(port.type);
  const items = port.type ? portItems.portItems(port) : [];
  return {
    port,
    name: model.portId(port),
    type,
    items,
    note: portNote(port, items),
    problems: port.type ? [] : ["no port def yet"],
  };
}

/** Not a fault here, but worth saying (a port def that carries nothing is fixed on Port defs). */
function portNote(port, items) {
  if (!port.type) return "";
  if (interfaces.isGlobalNet(port.type)) return "a clock or reset: a net";
  if (!items.length) return "its port def carries nothing yet (Port defs)";
  return "";
}

// ------------------------------------------------------------------ the table

/** The Port usages tab: the table and + Port usage. */
export function portsTable(defName) {
  const holder = dom.element("div");
  const rows = portRows(defName);
  if (rows.length) holder.append(table(defName, rows));
  else holder.append(dom.element("div", "hint-s pa-empty", "No ports yet."));
  holder.append(addPortButton(defName));
  return holder;
}

function table(defName, rows) {
  const made = dom.element("table", "pk-table pa-ports-table");
  made.append(tableHead());
  const body = dom.element("tbody");
  for (const row of rows) body.append(tableRow(defName, row));
  made.append(body);
  return made;
}

function tableHead() {
  const head = dom.element("thead");
  const row = dom.element("tr");
  for (const text of HEADINGS) row.append(dom.element("th", "", text));
  head.append(row);
  return head;
}

function tableRow(defName, row) {
  const made = dom.element(
    "tr",
    row.problems.length ? "pk-row pk-todo" : "pk-row",
  );
  made.dataset.port = row.name;
  made.append(dom.element("td", "pk-mark", row.problems.length ? "⚠" : ""));
  made.append(dom.element("td", "", row.name));
  const cell = dom.element("td");
  cell.append(portDefPicker(defName, row));
  made.append(cell);
  made.append(dom.element("td", "pa-carried", carriesText(row)));
  made.append(toDoCell(row));
  const action = dom.element("td");
  action.append(deleteButton(defName, row));
  made.append(action);
  return made;
}

function carriesText(row) {
  return row.items
    .map((item) => `${item.direction} ${model.itemText(item.name, item.type)}`)
    .join(", ");
}

function toDoCell(row) {
  if (row.problems.length)
    return dom.element("td", "pk-problems", row.problems.join("; "));
  return dom.element("td", "pa-type", row.note);
}

// ------------------------------------------------------------------ the port def picker

/** Every port def a port can have, by family: the library's, then the design's. */
function portDefPicker(defName, row) {
  const select = dom.groupedPicker(portDefGroups(row), row.type);
  select.dataset.role = `${row.name}|portDef`;
  select.onchange = () => setPortDef(defName, row, select.value);
  return select;
}

function portDefGroups(row) {
  const families = interfaces.familiesBySource();
  const groups = [...families.library, ...families.design].map((family) => ({
    label: family.name,
    names: family.roles.map((role) => role.name),
  }));
  if (row.type)
    groups.push({
      label: "None",
      names: [],
      extra: [[NO_PORT_DEF, "(no port def)"]],
    });
  return groups;
}

function setPortDef(defName, row, value) {
  const args = { ports: [{ def: defName, port: row.name }] };
  if (value !== NO_PORT_DEF) args.type = value;
  store.applyOp("set_interface", args);
}

// ------------------------------------------------------------------ + Port usage and ✕

function addPortButton(defName) {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Port usage",
    "A new port of this part def; pick its port def in the table",
    () => portDialogs.newComponentPort(defName, null),
  );
  button.id = "paAddPort";
  holder.append(button);
  return holder;
}

function deleteButton(defName, row) {
  return dom.button("✕", `Delete the port ${row.name} and its wires`, () => {
    if (!confirm(`Delete the port ${row.name} of ${defName}, and its wires?`))
      return;
    store.applyOp("delete_port", { def: defName, port: row.name });
  });
}
