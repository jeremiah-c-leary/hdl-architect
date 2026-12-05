// HA 2: an IP drawn on its own, on the IP window's Port usages tab (IP mode;
// the user, 2026-12-04): its left ports, the block, its right ports.
//
//   ┌ left ───────────────┐  ┌────────────────────┐  ┌ right ──────────────┐
//   │ clk   ClockIn       │  │ AXI4LITE_XBAR_1S2M │  │ s0  Axi4LiteSub…    │
//   │ rst   ResetIn       │  │ Rtl                │  │                     │
//   └─────────────────────┘  └────────────────────┘  └─────────────────────┘
//
// [+ Port] under a side's ports (or right-click the side): family ▸ port def
// (the library's, then the IP's own), or New interface… (made in the IP's
// folder). Right-click a
// port: Move to the other side, Delete. Sides are kept in the IP's layout
// file, as a part's are; every change saves in the IP's folder.
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as interfaces from "./interfaces.js";
import * as layout from "./layout.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as portDialogs from "./portdialogs.js";
import * as store from "./store.js";

const SIDES = ["left", "right"];

/** The drawing of `def`; `redraw` draws the window again after a change. */
export function ipDrawing(def, redraw) {
  const holder = dom.element("div", "ipd");
  const [left, right] = SIDES.map((side) => sideColumn(def, side, redraw));
  holder.append(left, blockBox(def), right);
  return holder;
}

function blockBox(def) {
  const box = dom.element("div", "ipd-block");
  box.append(dom.element("b", "", def));
  box.append(dom.element("div", "hint-s", model.kindOf(def) || ""));
  return box;
}

// ------------------------------------------------------------------ a side

function sideColumn(def, side, redraw) {
  const column = dom.element("div", `ipd-side ipd-${side}`);
  column.append(dom.element("div", "ipd-head", `${side} ports`));
  for (const port of portsOnSide(def, side))
    column.append(portLine(def, port, redraw));
  column.append(addPortButton({ def, side, redraw }));
  column.oncontextmenu = (event) => sideMenu(event, { def, side, redraw });
  return column;
}

/** [+ Port]: the Add a port menu, opened just below the button. */
function addPortButton(place) {
  const button = dom.button(
    "+ Port",
    `Add a port on the ${place.side} side of ${place.def}`,
    () => openAddPortMenu(button, place),
  );
  button.classList.add("ipd-add");
  button.dataset.side = place.side;
  return button;
}

function openAddPortMenu(button, place) {
  const box = button.getBoundingClientRect();
  menus.menu(box.left, box.bottom, [
    { head: `Add a port on the ${place.side} of ${place.def}` },
    ...familyEntries(place),
  ]);
}

/** The ports drawn on `side`, top to bottom. */
function portsOnSide(def, side) {
  const ports = model
    .portsOfDef(def)
    .filter((port) => sideOf(def, port) === side);
  return ports.sort(
    (first, second) => offsetOf(def, first) - offsetOf(def, second),
  );
}

/** A port's side from the IP's layout; one never placed is on the left. */
function sideOf(def, port) {
  if (!layout.hasPortLayout(def, port.name)) return "left";
  return layout.portLayout(def, port.name).side;
}

function offsetOf(def, port) {
  if (!layout.hasPortLayout(def, port.name)) return Number.MAX_SAFE_INTEGER;
  return layout.portLayout(def, port.name).offset;
}

function portLine(def, port, redraw) {
  const line = dom.element("div", "ipd-port");
  line.append(dom.element("span", "ipd-name", port.name));
  line.append(dom.element("span", "ipd-type", port.type || "(no port def)"));
  line.oncontextmenu = (event) =>
    portMenu(event, { def, port: port.name, redraw });
  return line;
}

// ------------------------------------------------------------------ menus

function sideMenu(event, place) {
  event.preventDefault();
  menus.menu(event.clientX, event.clientY, [
    { head: `${place.side} ports of ${place.def}` },
    { label: "Add a port", submenu: () => familyEntries(place) },
  ]);
}

function portMenu(event, target) {
  event.preventDefault();
  event.stopPropagation();
  const other = edits.otherSide(sideOf(target.def, { name: target.port }));
  menus.menu(event.clientX, event.clientY, [
    { head: `${target.port}` },
    {
      label: "Properties…",
      note: "its settings (a reset's active level, ...) and description",
      act: () => portDialogs.portProperties(target.def, target.port),
    },
    {
      label: `Move to the ${other} side`,
      act: () => movePort(target, other),
    },
    { label: "Delete", danger: true, act: () => deletePort(target) },
  ]);
}

function movePort(target, side) {
  store.mutate(() => edits.placePort(target.def, target.port, side));
  target.redraw();
}

function deletePort(target) {
  if (!confirm(`Delete the port ${target.port} of ${target.def}?`)) return;
  store.applyOp("delete_port", { def: target.def, port: target.port });
}

// ------------------------------------------------------------------ Add a port ▸

/** The library's families, then the IP's own port defs, then New interface…. */
function familyEntries(place) {
  const families = interfaces.familiesBySource();
  const entries = families.library.map((family) => familyEntry(place, family));
  const own = ownFamilies(place.def, families.design);
  if (own.length) entries.push({ sep: true }, { head: "This IP's own" });
  entries.push(...own.map((family) => familyEntry(place, family)));
  entries.push({ sep: true }, newInterfaceEntry(place));
  return entries;
}

function familyEntry(place, family) {
  return {
    label: family.name,
    submenu: () => family.roles.map((role) => roleEntry(place, role.name)),
  };
}

function roleEntry(place, portDef) {
  return {
    label: portDef,
    act: () => addPortOnSide(place, portDef),
  };
}

/** The design's families whose port defs live in this IP's folder. */
function ownFamilies(def, designFamilies) {
  const folder = folderOf(model.packageOf(def).file);
  return designFamilies
    .map((family) => ({
      name: family.name,
      roles: family.roles.filter((role) => isInFolder(role.name, folder)),
    }))
    .filter((family) => family.roles.length);
}

function isInFolder(portDef, folder) {
  return folderOf(model.packageOf(portDef).file) === folder;
}

function folderOf(file) {
  return file.split("/").slice(0, -1).join("/");
}

function newInterfaceEntry(place) {
  return {
    label: "New interface…",
    note: "its port defs go in this IP's folder",
    act: () =>
      portDialogs.newInterface((driver) => addPortOnSide(place, driver)),
  };
}

/** The New port window, then the port drawn on the side clicked. The window
 * is drawn again once the port has its side (the save of the model has
 * already drawn it, before its side was set). */
async function addPortOnSide(place, portDef) {
  await portDialogs.newComponentPort(place.def, portDef, place.side);
  place.redraw();
}
