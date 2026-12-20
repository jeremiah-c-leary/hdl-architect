// HA 2: where a process finding's [Go] takes you (the process outline,
// slice 5, 2026-12-19). Each rule names its place in the core
// (core/process/rules.py GO_PLACES); each finding says what to open there
// (its target: def, port, sheet, part or name). This module only opens it.
import * as actionsWindow from "./actionswindow.js";
import * as cdcWindow from "./cdcwindow.js";
import * as memoryMap from "./memorymap.js";
import * as model from "./model.js";
import * as modes from "./modes.js";
import * as nets from "./nets.js";
import * as packageWindow from "./packagewindow.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as portDialogs from "./portdialogs.js";
import * as requirementsPane from "./requirementspane.js";
import * as svg from "./svg.js";

const PART_DEF_PLACE = "part-def/";
const CDC_PLACE = "cdc/";

/** What [Go] opens, said in the finding's row: "BUZZER › Properties…". */
export function placeText(place, target) {
  if (place === "properties") return `${target.def} › Properties…`;
  if (place.startsWith(PART_DEF_PLACE))
    return `${target.def} › [${TAB_LABELS[tabOf(place)]}]`;
  return (PLACE_TEXTS[place] || (() => ""))(target);
}

const TAB_LABELS = {
  partDef: "Part def",
  attributes: "Attributes",
  datasheet: "Datasheet",
  ports: "Port usages",
  actions: "Perform actions",
};

const PLACE_TEXTS = {
  sheet: (target) => `sheet ${target.sheet}`,
  "net-menu": (target) => `${endName(target)}'s net menu`,
  package: () => "Package window",
  "cdc/clockGroups": () => "CDC › [Clock groups]",
  "cdc/crossings": () => "CDC › [Crossings]",
  "memory-map": () => "Memory map",
  actions: () => "Actions window",
  requirements: () => "Requirements mode",
};

function tabOf(place) {
  return place.slice(PART_DEF_PLACE.length);
}

/** Places that open in a dialog on top: the step window stays under them,
 * so a Save brings you back to it (refreshed, the finding gone). */
const ON_TOP_PLACES = new Set(["properties"]);

export function opensOnTop(place) {
  return ON_TOP_PLACES.has(place);
}

/** Places that open a window: the step window steps aside and comes back
 * when the window closes. */
const PLACE_WINDOWS = {
  package: "packageView",
  "memory-map": "memoryMapView",
  actions: "actionsView",
};

/** The id of the window a place opens; null for a sheet, a mode, a dialog. */
export function windowOf(place) {
  if (place.startsWith(PART_DEF_PLACE)) return "partActionsView";
  if (place.startsWith(CDC_PLACE)) return "cdcView";
  return PLACE_WINDOWS[place] || null;
}

/** Open the place where the finding is fixed. */
export function goToPlace(place, target) {
  if (place.startsWith(PART_DEF_PLACE)) return openPartDef(place, target);
  if (place.startsWith(CDC_PLACE)) return openCdc(place);
  const open = OPENERS[place];
  if (open) open(target);
}

const OPENERS = {
  properties: openProperties,
  sheet: (target) => memoryMap.goTo(target.sheet, target.part || null),
  "net-menu": openNetMenu,
  package: (target) =>
    packageWindow.openPackageWindowOn(model.qualifiedNameOf(target.name)),
  "memory-map": () => memoryMap.openMemoryMap(),
  actions: () => actionsWindow.openActionsWindow(),
  requirements: openRequirement,
};

/** The part def window at a tab; a port's row there, if it names one. */
function openPartDef(place, target) {
  partActionsWindow.openPartDef(target.def, tabOf(place));
  if (target.port) showPortRow(target.port);
}

function showPortRow(port) {
  const rows = svg.$("partActionsView").querySelectorAll("[data-port]");
  const row = [...rows].find((each) => each.dataset.port === port);
  if (!row) return;
  row.classList.add("go-row");
  row.scrollIntoView({ block: "center" });
}

function openCdc(place) {
  cdcWindow.openCdcWindow();
  cdcWindow.showCdcTab(place.slice(CDC_PLACE.length));
}

/** The port's Properties…: the target names the port by its identifier. */
function openProperties(target) {
  const port = model
    .portsOfDef(target.def)
    .find((each) => model.portId(each) === target.port);
  if (port) portDialogs.portProperties(target.def, port.name);
}

/** "RST_SYNC.rst", or the sheet's own "rst". */
function endName(target) {
  return target.part ? `${target.part}.${target.port}` : target.port;
}

/** The sheet, and the port's net menu open at it (the button LED trial,
 *  2026-12-20: [Go] on "on no net" seemed to do nothing when the sheet was
 *  already open). After the click that asked for it, so that click does not
 *  close the menu. */
function openNetMenu(target) {
  memoryMap.goTo(target.sheet, target.part || null);
  setTimeout(() => netMenuAt(target));
}

function netMenuAt(target) {
  const box = portBox(target);
  if (!box) return;
  const bounds = box.getBoundingClientRect();
  const corner = { clientX: bounds.right, clientY: bounds.bottom };
  nets.netMenu(corner, target.sheet, endOf(target));
}

/** The port's box on the sheet. */
function portBox(target) {
  const canvas = svg.$("canvas");
  if (!target.part) return canvas.querySelector(`[data-edge="${target.port}"]`);
  return canvas.querySelector(
    `[data-part="${target.part}"][data-port="${target.port}"]`,
  );
}

function endOf(target) {
  if (!target.part) return { kind: "edge", port: target.port };
  return { kind: "part", part: target.part, port: target.port };
}

function openRequirement(target) {
  modes.openMode("requirements");
  requirementsPane.select(target.name);
}
