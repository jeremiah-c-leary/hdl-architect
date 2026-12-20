// HA 2: the Port usages tab of the part def window (partactionswindow.js):
// each port [port usage] of the part def, grouped by its port def (the
// user, 2026-12-10, like the Perform actions tab), so each group has the
// columns its port def needs and every setting is changed where it is
// shown:
//
//   ClockIn                    a clock or reset (net) · 1 port
//      Port      frequency_hz   duty_cycle
//      ref_clk   [100000000]    [         ]                [Rename…] [Change…] [Properties…] [✕]
//   ResetOut                   a clock or reset (net) · 1 port
//      Port      active         Synchronous to
//      sys_rst   [high ▾]       [ref_clk ▾]                ...
//   BitOut                     1 port
//      Port      active         Synchronous to
//   ⚠  irq       [(unset) ▾]    [— choose — ▾]             ...
//   [+ Port usage]
//
// The groups come in the order each port def first appears on the part
// (the part's own order is unchanged); ports with no port def yet first.
// Settings: one column for each of the port def's settings, edited in its
// cell (portsettingcells.js; the user, 2026-12-10: "changeable where it
// lives"); blank gives the port def's default. A reset's or SYSREF's
// clock_port is not a column: Synchronous to shows it.
// Synchronous to (the user, 2026-12-10; groundwork for clock domain
// crossing): which of the part def's clock ports (in or out) each port is
// synchronous to, or "(asynchronous)". A port with none chosen is a problem
// (synchronous.js). A reset or SYSREF port chooses its clock_port, as before.
// The FPGA's own ports may also choose a clock made inside it, by path
// ("PS.sys_clk_100mhz"): it never reaches the FPGA's boundary (2026-12-11).
// A port excluded from the HDL needs no clock: "(not in HDL)" (2026-12-11).
// An asynchronous port may say how its part copes with crossings into it:
// a mitigation and its reason (portmitigation.js; 2026-12-11).
// A group of clocks has no Synchronous to column.
// Derived from (the user, 2026-12-10: its own column, not Synchronous to):
// a clock output of a leaf part def chooses its clock arc, one of the part
// def's clock inputs or "Source clock"; a ⚠ until the architect says
// (synchronous.js).
//
// What a port carries is on the Port defs tab. Change… picks its port def
// from a short list to narrow by typing (portdefchooser.js): this part's
// port defs first, then the design's, then the library's. Rename… is the
// sheet's rename: its wires, flows and clock pairings follow. Properties…
// has its description and "Exclude from the HDL" (and its settings again).
// Every change is one operation, one undo step.
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as formDialog from "./formdialog.js";
import * as interfaces from "./interfaces.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as portMitigation from "./portmitigation.js";
import * as chooser from "./portdefchooser.js";
import * as portDefsTab from "./partportdefstab.js";
import * as portDialogs from "./portdialogs.js";
import * as settingCells from "./portsettingcells.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as synchronous from "./synchronous.js";

/** A port excluded from the HDL needs no clock (the user, 2026-12-11). */
const NOT_IN_HDL = "(not in HDL)";

/** A reset's or SYSREF's clock: the Synchronous to column, not a setting column. */
const CLOCK_PORT = "clock_port";

/** The part def's ports, in its order: {port, name, type, problems}. */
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
    problems: portProblems(defName, port),
  };
}

function portProblems(defName, port) {
  const problems = port.type ? [] : ["no port def yet"];
  const clockProblem = synchronous.clockProblem(defName, port);
  if (clockProblem) problems.push(clockProblem);
  const resetProblem = synchronous.resetProblem(defName, port);
  if (resetProblem) problems.push(resetProblem);
  const styleProblem = synchronous.resetStyleProblem(defName, port);
  if (styleProblem) problems.push(styleProblem);
  const arcProblem = synchronous.arcProblem(defName, port);
  if (arcProblem) problems.push(arcProblem);
  return problems;
}

// ------------------------------------------------------------------ groups by port def

/**
 * The ports by port def: {type, settings, synchronous, arcs, rows}, in the order
 * each port def first appears; the ports with no port def yet first.
 */
export function portGroups(defName) {
  const groups = new Map();
  for (const row of portRows(defName)) groupOf(groups, row).rows.push(row);
  const all = [...groups.values()];
  for (const group of all) markColumns(defName, group);
  return [
    ...all.filter((group) => !group.type),
    ...all.filter((group) => group.type),
  ];
}

function groupOf(groups, row) {
  if (!groups.has(row.type)) groups.set(row.type, newGroup(row));
  return groups.get(row.type);
}

function newGroup(row) {
  return { type: row.type, settings: settingsOf(row.port), rows: [] };
}

/** Its port def's settings, but not clock_port. */
function settingsOf(port) {
  if (!port.type) return [];
  return interfaces
    .settingsOf(port.type)
    .filter((setting) => setting.name !== CLOCK_PORT);
}

/** Which of Synchronous to and Derived from the group shows. */
function markColumns(defName, group) {
  group.synchronous = hasSynchronousTo(group);
  group.arcs = group.rows.some((row) =>
    synchronous.needsArc(defName, row.port),
  );
}

/** Not a group of clocks: some port has a clock to choose, or is not in the HDL. */
function hasSynchronousTo(group) {
  return group.rows.some(
    (row) =>
      nets.pairable(row.port) ||
      synchronous.needsClock(row.port) ||
      isDataNotInHdl(row.port),
  );
}

function isDataNotInHdl(port) {
  return !nets.catOfUsage(port) && model.isExcludedFromHdl(port);
}

// ------------------------------------------------------------------ the tab

/** The Port usages tab: a group per port def, and + Port usage. */
export function portsTable(defName) {
  const holder = dom.element("div", "pa-ports");
  settingCells.rememberFocus(holder);
  const groups = portGroups(defName);
  for (const group of groups) holder.append(groupBlock(defName, group));
  if (!groups.length)
    holder.append(dom.element("div", "hint-s pa-empty", "No ports yet."));
  holder.append(addPortButton(defName));
  settingCells.focusBack(holder);
  return holder;
}

function groupBlock(defName, group) {
  const block = dom.element("div", "pa-group pa-port-group");
  block.dataset.portDef = group.type;
  block.append(groupHeading(group), groupTable(defName, group));
  return block;
}

/** ClockIn   a clock or reset (net) · 2 ports */
function groupHeading(group) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(dom.element("b", "", group.type || "(no port def yet)"));
  heading.append(dom.element("span", "pa-kinds", headingNote(group)));
  return heading;
}

function headingNote(group) {
  const count = group.rows.length;
  const ports = count === 1 ? "1 port" : `${count} ports`;
  if (group.type && interfaces.isGlobalNet(group.type))
    return `a clock or reset (net) · ${ports}`;
  return ports;
}

function groupTable(defName, group) {
  const made = dom.element("table", "pk-table pa-ports-table");
  const head = dom.element("thead");
  head.append(headingRow(group));
  const body = dom.element("tbody");
  for (const row of group.rows) body.append(tableRow(defName, group, row));
  made.append(head, body);
  return made;
}

/** ⚠, Port, a column per setting (its description as tooltip), Synchronous to, buttons. */
function headingRow(group) {
  const made = dom.element("tr");
  made.append(dom.element("th", "", ""), dom.element("th", "", "Port"));
  for (const setting of group.settings) {
    const cell = dom.element("th", "", headingOf(group, setting));
    cell.title = setting.doc;
    made.append(cell);
  }
  if (group.synchronous) made.append(dom.element("th", "", "Synchronous to"));
  if (group.arcs) made.append(dom.element("th", "", "Derived from"));
  made.append(dom.element("th", "", ""));
  return made;
}

/** A setting's column heading: its name, but a reset's `synchronous` is
 *  its Reset style (the user's word for it). */
function headingOf(group, setting) {
  const isReset = group.rows.some(
    (row) => nets.catOfUsage(row.port) === "reset",
  );
  return isReset && setting.name === "synchronous"
    ? "Reset style"
    : setting.name;
}

/** ⚠, with what is wrong as its tooltip. */
function problemMark(row) {
  const mark = dom.element("td", "pk-mark", row.problems.length ? "⚠" : "");
  if (row.problems.length) mark.title = row.problems.join("; ");
  return mark;
}

function tableRow(defName, group, row) {
  const made = dom.element(
    "tr",
    row.problems.length ? "pk-row pk-todo" : "pk-row",
  );
  made.dataset.port = row.name;
  made.append(problemMark(row), dom.element("td", "pa-port-name", row.name));
  for (const setting of group.settings)
    made.append(settingCells.settingCell(defName, row.port, setting));
  if (group.synchronous) made.append(synchronousToCell(defName, row));
  if (group.arcs) made.append(derivedFromCell(defName, row));
  made.append(buttonsCell(defName, row));
  return made;
}

// ------------------------------------------------------------------ Synchronous to

/**
 * Which of the part def's clocks the port is synchronous to: a reset or SYSREF port chooses its clock_port (the user,
 * 2026-12-06: moved here from the port's right-click menu); any other port
 * its @SynchronousTo (2026-12-10). "(asynchronous)" is no clock.
 */
/**
 * An asynchronous port says how its part copes; not on a ClockDomainCrossing
 * part, which says it once for itself (the user, 2026-12-11).
 */
function saysMitigationHere(defName, port) {
  if (synchronous.isCrossing(defName)) return false;
  return synchronous.isAsynchronous(port);
}

function synchronousToCell(defName, row) {
  const cell = dom.element("td", "pa-sampled-by");
  if (nets.pairable(row.port)) {
    cell.append(...sampledBy(defName, row));
  } else if (synchronous.needsClock(row.port)) {
    cell.append(portClockSelect(defName, row));
    if (saysMitigationHere(defName, row.port))
      cell.append(portMitigation.mitigationFields(defName, row.port));
  } else if (isDataNotInHdl(row.port)) {
    cell.append(dom.element("span", "hint-s", NOT_IN_HDL));
  }
  return cell;
}

// ------------------------------------------------------------------ Derived from

function derivedFromCell(defName, row) {
  const cell = dom.element("td", "pa-derived-from");
  if (synchronous.needsArc(defName, row.port))
    cell.append(arcSelect(defName, row));
  return cell;
}

/** A clock output's arc: "— choose —" until the architect decides. */
function arcSelect(defName, row) {
  const select = dom.element("select");
  select.dataset.clockArc = row.name;
  const choice = synchronous.arcChoiceOf(defName, row.port);
  if (!choice) select.append(new Option("— choose —", ""));
  for (const input of synchronous.clockInputNames(defName))
    select.append(new Option(input, input));
  const source = synchronous.SOURCE_CHOICE;
  select.append(new Option(source, source));
  select.value = choice;
  select.onchange = () =>
    synchronous.setClockArc(defName, row.name, select.value);
  return select;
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
      `${row.name}'s description, "Exclude from the HDL" and settings`,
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
