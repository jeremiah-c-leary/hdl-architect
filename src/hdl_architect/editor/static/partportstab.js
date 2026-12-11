// HA 2: the Port usages tab of the part def window (partactionswindow.js):
// each port [port usage] of the part def, in the part's order, and its port
// def (the user, 2026-11-30: a flat list, "keep the order on the part"):
//
//   Port          Port def          Settings      Synchronous to
//   clk           ClockIn           (defaults)    (a clock)        [Rename…] [Change…] [Properties…] [✕]
//   rst           ResetIn           (defaults)    [clk ▾]          ...
//   csr           Axi4LiteSubordinate             [clk ▾]          [Rename…] [Change…] [✕]
//   ⚠ irq         BitOut                          [— choose — ▾]   ...
//
// Synchronous to (the user, 2026-12-10; groundwork for clock domain
// crossing): which of the part def's clock ports (in or out) each port is
// synchronous to, or "(asynchronous)". A port with none chosen is a problem
// (synchronous.js). A reset or SYSREF port chooses its clock_port, as before.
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
import * as synchronous from "./synchronous.js";

const HEADINGS = ["", "Port", "Port def", "Settings", "Synchronous to", "", ""];

/** The part def's ports, in its order: {port, name, type, note, problems}. */
export function portRows(defName) {
  return model.portsOfDef(defName).map((port) => portRow(defName, port));
}

/** How many ports have something to fix: no port def yet. */
export function problemCount(defName) {
  return portRows(defName).filter((row) => row.problems.length).length;
}

function portRow(defName, port) {
  return {
    port,
    name: model.portId(port),
    type: model.typeKey(port),
    settings: settingsText(port),
    note: portNote(port),
    problems: portProblems(defName, port),
  };
}

function portProblems(defName, port) {
  const problems = port.type ? [] : ["no port def yet"];
  const clockProblem = synchronous.clockProblem(defName, port);
  if (clockProblem) problems.push(clockProblem);
  const resetProblem = synchronous.resetProblem(defName, port);
  if (resetProblem) problems.push(resetProblem);
  return problems;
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
  return given
    .map(([name, value]) => `${name} = ${model.valueText(value)}`)
    .join(", ");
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

/** ⚠, with what is wrong as its tooltip. */
function problemMark(row) {
  const mark = dom.element("td", "pk-mark", row.problems.length ? "⚠" : "");
  if (row.problems.length) mark.title = row.problems.join("; ");
  return mark;
}

function tableRow(defName, row) {
  const made = dom.element(
    "tr",
    row.problems.length ? "pk-row pk-todo" : "pk-row",
  );
  made.dataset.port = row.name;
  made.append(problemMark(row));
  made.append(dom.element("td", "", row.name));
  made.append(dom.element("td", "", row.type || "(no port def yet)"));
  made.append(dom.element("td", "pa-settings", row.settings));
  made.append(synchronousToCell(defName, row));
  made.append(dom.element("td", "pa-type", row.note));
  made.append(buttonsCell(defName, row));
  return made;
}

// ------------------------------------------------------------------ Synchronous to

/**
 * Which of the part def's clocks the port is synchronous to: a clock port
 * is one; a reset or SYSREF port chooses its clock_port (the user,
 * 2026-12-06: moved here from the port's right-click menu); any other port
 * its @SynchronousTo (2026-12-10). "(asynchronous)" is no clock.
 */
function synchronousToCell(defName, row) {
  const cell = dom.element("td", "pa-sampled-by");
  if (nets.catOfUsage(row.port) === "clock") {
    cell.append(dom.element("span", "hint-s", "(a clock)"));
  } else if (nets.pairable(row.port)) {
    cell.append(...sampledBy(defName, row));
  } else if (synchronous.needsClock(row.port)) {
    cell.append(portClockSelect(defName, row));
  }
  return cell;
}

/** A port's clock: "— choose —" until one is chosen. */
function portClockSelect(defName, row) {
  const select = dom.element("select");
  select.dataset.synchronousTo = row.name;
  const choice = synchronous.choiceOf(defName, row.port);
  if (!choice) select.append(new Option("— choose —", ""));
  const asynchronous = synchronous.ASYNCHRONOUS_CHOICE;
  select.append(new Option(asynchronous, asynchronous));
  for (const clock of synchronous.clockNames(defName)) {
    select.append(new Option(clock, clock));
  }
  select.value = choice;
  select.onchange = () =>
    synchronous.setSynchronousTo(defName, row.name, select.value);
  return select;
}

/** A reset or SYSREF port's clock_port. */
function sampledBy(defName, row) {
  const clocks = synchronous.clockNames(defName);
  if (!clocks.length)
    return [dom.element("span", "hint-s", "no clock port yet")];
  return [clockSelect(defName, row, clocks)];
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
