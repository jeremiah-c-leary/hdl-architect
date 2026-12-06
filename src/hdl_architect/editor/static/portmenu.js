// HA 2: the right-click menu of a port, on a part or on the sheet's edge.
//
// `port` is {def, name, isEdge, part}: the part def (or sheet) it belongs
// to, its name, whether it is the sheet's own port (drawn on the edge), and
// for a component's port, its part usage (each has its own port sides).
import * as addressDialogs from "./addressdialogs.js";
import * as addresses from "./addresses.js";
import * as descriptions from "./descriptions.js";
import * as dialogs from "./dialogs.js";
import * as edits from "./edits.js";
import * as interfaceItems from "./interfaceitems.js";
import * as interfaces from "./interfaces.js";
import * as menus from "./menus.js";
import * as nets from "./nets.js";
import * as portDialogs from "./portdialogs.js";
import * as portItems from "./portitems.js";
import * as render from "./render.js";
import * as state from "./state.js";
import * as statusbar from "./statusbar.js";
import * as svg from "./svg.js";

/** Longest port name shown in the menu before it is cut short. */
const LABEL_LENGTH = 28;

/** The menu of a port on the sheet's edge. */
export function edgePortMenu(event, sheetName, name) {
  portMenu(event, { def: sheetName, name, isEdge: true });
}

/** The menu of a port of a component. */
export function partPortMenu(event, defName, name) {
  portMenu(event, { def: defName, name, isEdge: false });
}

/** One port's menu; several picked ports (Shift+click) have their own. */
export function portMenu(event, port) {
  const position = { x: event.clientX, y: event.clientY };
  if (isOneOfSeveralPicked(port)) {
    pickedPortsMenu(position);
    return;
  }
  const found = descriptions.portOf(port.def, port.name);
  menus.menu(position.x, position.y, [
    { head: portHeading(port, found) },
    ...interfaceAndPropertyEntries(port, found),
    ...busEntries(event, port, found),
    ...placeEntries(port),
    ...nameEntries(port, found),
    { sep: true },
    deleteEntry(port),
  ]);
}

/** Set interface ▸ and Properties… */
function interfaceAndPropertyEntries(port, found) {
  return [
    {
      label: "Set interface",
      submenu: () => setInterfaceEntries({ ...port, type: found.type }),
    },
    {
      label: "Properties…",
      act: () => portDialogs.portProperties(port.def, port.name),
    },
    ...itemsEntries(found),
  ];
}

/** Items of its interface… (not for clocks and resets: nets, not data). */
function itemsEntries(found) {
  if (!found.type || interfaces.isGlobalNet(found.type)) return [];
  const driver = portItems.drivingRole(found.type);
  return [
    {
      label: `Items of ${driver}…`,
      act: () => interfaceItems.editInterfaceItems(found.type),
    },
  ];
}

function deleteEntry(port) {
  return {
    label: `Delete (from ${port.def}, every instance)`,
    danger: true,
    act: () => edits.deletePort(port.def, port.name),
  };
}

function isOneOfSeveralPicked(port) {
  return (
    state.editor.picked.length > 1 &&
    edits.isPicked(port.def, port.name, port.part)
  );
}

function portHeading(port, found) {
  const typed = found.type ? ` : ${found.type}` : "";
  return `${port.def}.${port.name}${typed}`;
}

/** "Sampled by: clk…", for a port a clock samples (not a clock or reset). */
function clockEntry(event, port, found) {
  if (!nets.pairable(found)) return null;
  return {
    label: `Sampled by: ${nets.pairedClock(found) || "(no clock)"}…`,
    act: () => nets.pairMenu(event, port.def, port.name),
  };
}

/**
 * What the port is on: its memory map; on the sheet's edge, the clock that
 * samples it too (a part's port has Sampled by on the Port usages tab of
 * its window; the sheet's own window has no Open entry yet).
 */
function busEntries(event, port, found) {
  const clock = port.isEdge ? clockEntry(event, port, found) : null;
  return [clock, rootEntry(port, found)];
}

/** "Memory map root…", on a root's port (its port def is :> MemoryMapRoot). */
function rootEntry(port, found) {
  const root = addresses.rootOf(found);
  if (!root) return null;
  const name = root.map_name || "named after its part and port";
  return {
    label: `Memory map root (${name})…  (on ${port.def}, every instance)`,
    act: () => addressDialogs.editRoot(port.def, port.name),
  };
}

/** Move it to the other side, or pick it to move several. */
function placeEntries(port) {
  const { def, name, isEdge, part } = port;
  return [
    {
      label: "Move to the other side",
      act: () => edits.flipPorts([{ P: def, port: name, isEdge, part }]),
    },
    {
      label: "Pick it (Shift+click) to move several",
      act: () => edits.togglePick(def, name, isEdge, part),
    },
  ];
}

/** Its readable name, description and VHDL name. */
function nameEntries(port, found) {
  const { def, name } = port;
  const label = found.label ? `: ${svg.trunc(found.label, LABEL_LENGTH)}` : "";
  const title = `Description of port ${def}.${name}`;
  return [
    {
      label: `Name${label}…`,
      act: () => descriptions.editLabel(def, name),
    },
    {
      label: `Description${found.doc ? " ✓" : ""}…`,
      act: () => descriptions.editDoc(title, { def, port: name }),
    },
    { label: "Rename (VHDL name)…", act: () => askAndRenamePort(port) },
  ];
}

function askAndRenamePort(port) {
  const { def, name } = port;
  const newName = dialogs.askName("Port name", name);
  if (!newName || newName === name) return;
  if (descriptions.portOf(def, newName))
    alert(`${def} already has ${newName}.`);
  else edits.renamePort(def, name, newName);
}

// ------------------------------------------------------------------ its interface

/** Choose the port's interface: by family, then none, or a new one. */
function setInterfaceEntries(port) {
  const setType = (type) => edits.setPortType(port.def, port.name, type);
  const choice = { current: port.type, pick: setType };
  return [
    { head: `Interface of ${port.name}` },
    ...interfaces.interfaceEntries(choice, interfaceExtras(port, setType)),
  ];
}

/** "No interface (untyped)" if it has one, and "New interface…". */
function interfaceExtras(port, setType) {
  const extras = [
    { label: "New interface…", act: () => portDialogs.newInterface(setType) },
  ];
  if (port.type)
    extras.unshift({
      label: "No interface (untyped)",
      act: () => setType(null),
    });
  return extras;
}

// ------------------------------------------------------------------ several ports

/** Several ports picked with Shift+click: move them, or set their interface. */
function pickedPortsMenu(position) {
  const count = state.editor.picked.length;
  menus.menu(position.x, position.y, [
    { head: `${count} ports picked` },
    {
      label: `Move the ${count} ports to the other side  (F)`,
      act: flipPicked,
    },
    {
      label: "Set their interface",
      submenu: () => pickedInterfaceEntries(count),
    },
    { label: "Clear the selection  (Esc)", act: clearPicked },
  ]);
}

function flipPicked() {
  const picked = state.editor.picked;
  state.editor.picked = [];
  edits.flipPorts(picked);
}

function pickedInterfaceEntries(count) {
  const setTypes = (type) => edits.setPortsType(state.editor.picked, type);
  return [
    { head: `Interface of ${count} ports` },
    ...interfaces.interfaceEntries({ current: null, pick: setTypes }, []),
  ];
}

function clearPicked() {
  state.editor.picked = [];
  render.render();
  statusbar.showDefaultHint();
}
