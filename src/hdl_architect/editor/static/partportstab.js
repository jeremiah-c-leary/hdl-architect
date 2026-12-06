// HA 2: the Port usages tab of the part def window (partactionswindow.js):
// each port [port usage] of the part def, in the part's order, and its port
// def (the user, 2026-11-30: a flat list, "keep the order on the part"):
//
//   Port          Port def          Settings
//   clk           ClockIn           frequency_hz = 50000000  a clock (net)  [Rename…] [Change…] [Properties…] [✕]
//   rst           ResetIn           (defaults)               a reset (net)  ...
//   timestamp1    TimeStampSource                                           [Rename…] [Change…] [✕]
//
// Sampled by: for a reset or SYSREF port, which of the part def's clocks
// samples it (a choice; "(asynchronous)" is none).
// Settings: the values the port gives its port def's settings (set with
// Properties…); "(defaults)" when it gives none; blank when its port def
// has no settings. (The user, 2026-12-05: they belong to the port usage,
// not the Port defs tab.)
//   [+ Port usage]
//
// What a port carries is on the Port defs tab. Change… picks its port def
// from a short list to narrow by typing (portdefchooser.js): this part's
// port defs first, then the design's, then the library's. Rename… is the
// sheet's rename: its wires, flows and clock pairings follow. Every change
// is one operation, one undo step.
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as formDialog from "./formdialog.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as chooser from "./portdefchooser.js";
import * as portDefsTab from "./partportdefstab.js";
import * as portDialogs from "./portdialogs.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

const HEADINGS = ["", "Port", "Port def", "Settings", "Sampled by", "", ""];

/** The part def's ports, in its order: {port, name, type, note, problems}. */
export function portRows(defName) {
  return model.portsOfDef(defName).map(portRow);
}

/** How many ports have something to fix: no port def yet. */
export function problemCount(defName) {
  return portRows(defName).filter((row) => row.problems.length).length;
}

function portRow(port) {
  return {
    port,
    name: model.portId(port),
    type: model.typeKey(port),
    settings: settingsText(port),
    note: portNote(port),
    problems: port.type ? [] : ["no port def yet"],
  };
}

// ------------------------------------------------------------------ a port's settings

/** "frequency_hz = 50000000, active_low = false"; "(defaults)"; "" when its port def has no settings. */
function settingsText(port) {
  const names = settingNames(port.type);
  if (!names.length) return "";
  const given = Object.entries(port.redefines || {}).filter(([name]) =>
    names.includes(name),
  );
  if (!given.length) return "(defaults)";
  return given.map(([name, value]) => `${name} = ${value}`).join(", ");
}

/** Its port def's settings (undirected attributes, its generals' too), kept on the driving role. */
function settingNames(type) {
  if (!type) return [];
  const driver = model.portDef(portItems.drivingRole(type));
  if (!driver) return [];
  const all = [
    ...(driver.attributes || []),
    ...portItems.inheritedAttributes(driver),
  ];
  return all
    .filter((attribute) => !attribute.direction)
    .map((attribute) => attribute.name);
}

function portNote(port) {
  if (!port.type) return "";
  if (interfaces.isGlobalNet(port.type)) return "a clock or reset (net)";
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
  const head = dom.element("thead");
  const headRow = dom.element("tr");
  for (const text of HEADINGS) headRow.append(dom.element("th", "", text));
  head.append(headRow);
  const body = dom.element("tbody");
  for (const row of rows) body.append(tableRow(defName, row));
  made.append(head, body);
  return made;
}

function tableRow(defName, row) {
  const made = dom.element(
    "tr",
    row.problems.length ? "pk-row pk-todo" : "pk-row",
  );
  made.dataset.port = row.name;
  made.append(dom.element("td", "pk-mark", row.problems.length ? "⚠" : ""));
  made.append(dom.element("td", "", row.name));
  made.append(dom.element("td", "", row.type || "(no port def yet)"));
  made.append(dom.element("td", "pa-settings", row.settings));
  made.append(sampledByCell(defName, row));
  made.append(dom.element("td", "pa-type", row.note));
  made.append(buttonsCell(defName, row));
  return made;
}

// ------------------------------------------------------------------ Sampled by

/**
 * Which of the part def's clocks samples a reset or SYSREF port (the user,
 * 2026-12-06: moved here from the port's right-click menu); blank for any
 * other port. "(asynchronous)" is no clock.
 */
function sampledByCell(defName, row) {
  const cell = dom.element("td", "pa-sampled-by");
  if (!nets.pairable(row.port)) return cell;
  const clocks = nets.clockPortsOf(defName).map((clock) => clock.name);
  if (!clocks.length) {
    cell.append(dom.element("span", "hint-s", "no clock port yet"));
    return cell;
  }
  cell.append(clockSelect(defName, row, clocks));
  return cell;
}

function clockSelect(defName, row, clocks) {
  const select = dom.element("select");
  select.dataset.sampledBy = row.name;
  select.append(new Option("(asynchronous)", ""));
  for (const clock of clocks) select.append(new Option(clock, clock));
  select.value = nets.pairedClock(row.port) || "";
  select.onchange = () => nets.setPairing(defName, row.name, select.value);
  return select;
}

// ------------------------------------------------------------------ buttons

function buttonsCell(defName, row) {
  const cell = dom.element("td", "pa-buttons");
  cell.append(
    dom.button("Rename…", `Rename the port ${row.name}`, () =>
      renamePort(defName, row),
    ),
    dom.button("Change…", `The port def of ${row.name}`, () =>
      changePortDef(defName, row),
    ),
    dom.button(
      "Properties…",
      `${row.name}'s settings (a reset's active level, ...) and description`,
      () => portDialogs.portProperties(defName, row.name),
    ),
    dom.button("✕", `Delete the port ${row.name} and its wires`, () =>
      deletePort(defName, row),
    ),
  );
  return cell;
}

function addPortButton(defName) {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Port usage",
    "A new port of this part def: its port def, then its name",
    () => addPort(defName),
  );
  button.id = "paAddPort";
  holder.append(button);
  return holder;
}

// ------------------------------------------------------------------ changes

/** The port defs of this part's Port defs tab, offered first. */
function onPart(defName) {
  return portDefsTab.portDefGroups(defName).map((group) => group.name);
}

async function changePortDef(defName, row) {
  const picked = await chooser.choosePortDef({
    title: `Port def of ${row.name}`,
    current: row.type,
    onPart: onPart(defName),
  });
  if (picked === null || picked === row.type) return;
  const args = { ports: [{ def: defName, port: row.name }] };
  if (picked !== chooser.NO_PORT_DEF) args.type = picked;
  store.applyOp("set_interface", args);
}

async function renamePort(defName, row) {
  const field = dom.input("a new name", row.name);
  const pressed = await formDialog.askInDialog({
    title: `Rename the port ${row.name}`,
    hint: "Its wires, flows and clock pairings follow.",
    body: [formDialog.labelled("Port", field)],
    canSave: () => canRename(defName, row.name, field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  edits.renamePort(defName, row.name, field.value.trim());
}

function canRename(defName, old, name) {
  if (name === old) return true;
  const taken = model.portsOfDef(defName).map(model.portId);
  return state.NAME_RE.test(name) && !taken.includes(name);
}

function deletePort(defName, row) {
  if (!confirm(`Delete the port ${row.name} of ${defName}, and its wires?`))
    return;
  store.applyOp("delete_port", { def: defName, port: row.name });
}

/** + Port usage: its port def first (the short list), then the New port window (its name, its settings). */
async function addPort(defName) {
  const picked = await chooser.choosePortDef({
    title: `New port of ${defName}: its port def`,
    current: "",
    onPart: onPart(defName),
  });
  if (picked === null) return;
  const type = picked === chooser.NO_PORT_DEF ? null : picked;
  portDialogs.newComponentPort(defName, type);
}
