// HA 2: the part def window (Open TIMESTAMP… on a part; the user,
// 2026-11-29: "a way to collect all the information about timestamp so I
// can set its action defs"). General first (partgeneraltab.js: the part
// def's own settings, moved off the right-click menu, 2026-12-06),
// Estimate (partestimatetab.js: its estimate in every device family), then
// tabs in the order they depend on each other (so the method is learned by
// doing it), each marked ✓ or ⚠N: Items
// (partitemstab.js: the item defs), Port defs (partportdefstab.js: the
// interfaces and the items they carry), Port usages (partportstab.js: each
// port and its port def) and Actions: a part def's actions,
// defined before any step uses them (decided 2026-11-29: define first; the
// walk makes none). The core is core/part_actions.py.
//
//   timestamp : TIMESTAMP (Rtl)                                     [Close]
//   [Items ✓] [Port defs ⚠1] [Port usages ✓] [Actions ✓]         [+ Action]
//   ForwardWrite                                    action def            [✕]
//     forwardWrite_M0   perform action   used by 0 steps                  [✕]
//       Direction  Item def        Port     Item
//       in         RegisterWrite   [s1 ▾]   [write ▾]                     [✕]
//       out        RegisterWrite   [M0 ▾]   [write ▾]                     [✕]
//       [+ Item]
//     forwardWrite_M1   perform action   used by 1 step                   [✕]
//       in         RegisterWrite   [s1 ▾]   [write ▾]
//       out        RegisterWrite   [M1 ▾]   [write ▾]
//     [+ Perform action]
//
// The actions are grouped by action def (the user, 2026-11-29): + Action
// makes the group, + Perform action a perform usage in it. The action def
// owns the items, so + Item and an item's ✕ are on the group's first
// perform only (they change every perform's rows); each perform chooses
// its own ports (the flows, not shown as such).
//
// A row is one item of the action def (its direction, name and item def)
// and the port it travels by on this part def (a flow), as one of the items
// that port carries that way (its own or its interface's: portitems.js).
// The port is chosen first, then its item; with one choice, it is picked.
// One action def performed more than once (on five ports, or a crossbar's
// managers) is a perform usage each (Perform again…), with its own ports.
// Every change is one operation, one undo step.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as interfaces from "./interfaces.js";
import * as portItems from "./portitems.js";
import * as actionDefsTab from "./partactiondefstab.js";
import * as datasheetTab from "./partdatasheettab.js";
import * as estimateTab from "./partestimatetab.js";
import * as generalTab from "./partgeneraltab.js";
import * as itemsTab from "./partitemstab.js";
import * as portDefsTab from "./partportdefstab.js";
import * as portsTab from "./partportstab.js";
import * as ipDrawing from "./ipdrawing.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";

/**
 * What is shown: {part, def, sheet, ip}; null when the window is closed.
 * Three ways (the user, 2026-12-06): a part usage (`part` on `sheet`); an
 * IP in IP mode (`ip`, no part); a part def on its own (no part, not `ip`:
 * the Package window's Open…), where a part def's options are set.
 */
let shown = null;
/** The tab shown: "ports" or "actions". */
let openTab = "actions";
/** A saved row whose port was changed, its item not chosen yet: "perform|item" -> port. */
const pendingPorts = new Map();

const HEADINGS = ["Direction", "Item def", "Port", "Item", ""];

// ------------------------------------------------------------------ open and close

/**
 * Open the window on a part usage of the open sheet and its part def, on
 * `tab` ("general", "estimate", "items", "portDefs", "ports", "actionDefs" or "actions"); else on the first tab with something to
 * fix, else on Actions.
 */
export function openPartActions(part, def, tab) {
  if (part === null)
    return openWindow({ part, def, sheet: null, ip: true }, tab);
  const sheet = sheetOfUsage(part, def);
  if (!sheet) return openPartDef(def, tab);
  return openWindow({ part, def, sheet, ip: false }, tab);
}

/** Open the window on part def `def` itself, not on a part usage of it. */
export function openPartDef(def, tab) {
  openWindow({ part: null, def, sheet: null, ip: false }, tab);
}

/** The sheet part usage `part` (of `def`) is on: the open sheet, if it is there. */
function sheetOfUsage(part, def) {
  const sheets = [state.editor.sheet, ...model.partDefNames()];
  return sheets.find((sheet) => isUsageOn(sheet, part, def)) || null;
}

function isUsageOn(sheet, part, def) {
  if (!sheet || !model.partDef(sheet)) return false;
  return model.partType(sheet, part) === def;
}

function openWindow(view, tab) {
  shown = view;
  state.editor.ipDef = view.ip ? view.def : null;
  pendingPorts.clear();
  portDefsTab.clearPicks();
  actionDefsTab.clearDrafts();
  openTab = isShownTab(tab) ? tab : firstTabToFix();
  svg.$("partActionsView").hidden = false;
  placeBelowBanner(view.ip);
  drawWindow();
  focusFirst();
}

function firstTabToFix() {
  const tab = visibleTabs().find(
    (each) => each.key !== "actions" && each.count(),
  );
  return tab ? tab.key : "actions";
}

export function closePartActions() {
  svg.$("partActionsView").hidden = true;
  shown = null;
  state.editor.ipDef = null;
}

/** IP mode: the IP's window starts under the mode banner, so Load IP,
 * Create IP and Copy IP stay in reach while it is open. */
function placeBelowBanner(isIpWindow) {
  const view = svg.$("partActionsView");
  if (!isIpWindow) return view.style.removeProperty("top");
  const bannerBottom = svg.$("modeBanner").getBoundingClientRect().bottom;
  view.style.top = `${Math.round(bannerBottom) + 6}px`;
}

/** IP mode: an IP's window, on its own (no part on a sheet), on Port usages
 * with its drawing. Every edit saves in the IP's folder (its own files). */
export function openIp(def) {
  openPartActions(null, def, "ports");
}

function isOpen() {
  return !svg.$("partActionsView").hidden;
}

function focusFirst() {
  const first = svg
    .$("paBody")
    .querySelector("tbody select, .pa-add button, .pk-todo button");
  (first || svg.$("paTabs").querySelector(".pk-open")).focus();
}

svg.$("paClose").onclick = closePartActions;
document.addEventListener("keydown", (event) => {
  if (
    event.key === "Escape" &&
    isOpen() &&
    !document.querySelector("dialog[open]")
  ) {
    event.preventDefault(); // the package window, under it, stays open
    closePartActions();
  }
});
window.addEventListener(state.MODEL_SAVED_EVENT, () => {
  if (isOpen()) drawWindow();
});

// ------------------------------------------------------------------ drawing

function drawWindow() {
  const focused = focusedField();
  svg.$("paTitle").textContent = titleText();
  const body = svg.$("paBody");
  body.innerHTML = "";
  if (!model.partDef(shown.def)) return;
  drawTabs();
  svg.$("paAddAction").hidden = true; // each tab has its + at the bottom
  body.append(tabHint());
  drawTab(body);
  restoreFocus(focused);
}

/** The field with the keyboard, by its role: a redraw (each save) must not take it, nor what is typed in it. */
function focusedField() {
  const active = document.activeElement;
  if (!active || !svg.$("paBody").contains(active) || !active.dataset.role)
    return null;
  const typed = hasText(active) ? active.value : null;
  return { role: active.dataset.role, typed, start: active.selectionStart };
}

/** A field you type text in (not a checkbox, a list or a button). */
function hasText(field) {
  return field.tagName === "INPUT" && typeof field.selectionStart === "number";
}

function restoreFocus(focused) {
  if (!focused) return;
  const again = svg
    .$("paBody")
    .querySelector(`[data-role="${CSS.escape(focused.role)}"]`);
  if (!again) return;
  again.focus();
  if (focused.typed === null || !hasText(again)) return;
  again.value = focused.typed;
  again.setSelectionRange(focused.start, focused.start);
}

function isShownTab(key) {
  return visibleTabs().some((tab) => tab.key === key);
}

function drawTab(body) {
  const contents = isLockedTab() ? lockedHolder(body) : body;
  if (openTab === "ports" && isOnItsOwn())
    contents.append(ipDrawing.ipDrawing(shown.def, drawWindow));
  if (openTab === "actions") drawActions(contents);
  else contents.append(TAB_TABLES[openTab]());
}

function isLockedTab() {
  return openTab !== "partUsage" && !generalTab.isInScope(shown);
}

/** Open on the part def itself (an IP in IP mode, or from the Package
 * window): its own drawing on Port usages. */
function isOnItsOwn() {
  return shown.part === null;
}

function drawActions(body) {
  const groups = actionGroups();
  for (const group of groups) body.append(groupBlock(group));
  if (!groups.length)
    body.append(
      dom.element(
        "div",
        "hint-s pa-empty",
        "No action defs yet: + Action def on Action defs.",
      ),
    );
}

/**
 * A part def out of scope (an IP's outside IP mode, the library's): its
 * tabs are read only, and say where it is changed (the user, 2026-12-06:
 * "If it outside your scope then you can not change any defs"). The tab's
 * contents go in a disabled fieldset, which disables every control in it,
 * also those a tab adds later (the Attributes tab fills in when the
 * estimates come back from the server).
 */
function lockedHolder(body) {
  const why = generalTab.whyOutOfScope(shown.def);
  const notice = dom.element(
    "div",
    "pa-locked",
    `${shown.def} ${why}: read only here.`,
  );
  const holder = dom.element("fieldset", "pa-locked-fields");
  holder.disabled = true;
  body.append(notice, holder);
  return holder;
}

function titleText() {
  const kind = model.kindOf(shown.def);
  const kindText = kind ? ` (${kind})` : "";
  if (shown.ip) return `IP ${shown.def}${kindText} · ${ipFolderText()}`;
  if (isOnItsOwn()) return `part def ${shown.def}${kindText}`;
  return `${shown.part} : ${shown.def}${kindText}`;
}

/** The IP's folder: where every edit in this window saves. */
function ipFolderText() {
  const file = model.packageOf(shown.def).file;
  return `saves in ${blockFolderOf(file)}/`;
}

/** The folder above sysml/ (the IP's own), or the file's folder in the
 * layout of before (core/files.py has the same rule). */
function blockFolderOf(file) {
  const folders = file.split("/").slice(0, -1);
  const modelFolder = folders.lastIndexOf("sysml");
  if (modelFolder < 0) return folders.join("/");
  return folders.slice(0, modelFolder).join("/");
}

// ------------------------------------------------------------------ the tabs

// The part def's tabs, left to right in the order they depend on each
// other, then the part usage's own (the user, 2026-12-06: "You kind of
// have everything you need to define a part def and part usage in one
// window with tabs"). A part def's tabs are read only when it is out of
// scope: an IP's outside IP mode, the library's always.
const TABS = [
  {
    key: "partDef",
    label: "Part def",
    count: () => generalTab.problemCount(shown),
  },
  {
    key: "attributes",
    label: "Attributes",
    count: () => estimateTab.problemCount(),
    // its estimate: a board part (HW, the system) uses none of the FPGA's
    shownFor: (def) => !model.isOnTheBoard(def),
  },
  {
    key: "datasheet",
    label: "Datasheet",
    count: () => datasheetTab.problemCount(shown.def),
    shownFor: (def) => datasheetTab.hasDatasheet(def),
  },
  {
    key: "items",
    label: "Items",
    count: () => itemsTab.problemCount(shown.def),
  },
  {
    key: "portDefs",
    label: "Port defs",
    count: () => portDefsTab.problemCount(shown.def),
  },
  {
    key: "ports",
    label: "Port usages",
    count: () => portsTab.problemCount(shown.def),
  },
  {
    key: "actionDefs",
    label: "Action defs",
    count: () => actionDefsTab.problemCount(shown.def),
  },
  { key: "actions", label: "Perform actions", count: () => actionsToFix() },
  {
    key: "partUsage",
    label: "Part usage",
    count: () => 0,
    onlyOnAPart: true,
  },
];

/** The tabs shown: Part usage only when the window was opened on a part;
 * Datasheet only for a part def with a vendor (a board part, a vendor IP,
 * the FPGA). */
function visibleTabs() {
  return TABS.filter((tab) => isTabFor(tab, shown));
}

function isTabFor(tab, view) {
  if (tab.onlyOnAPart && !view.part) return false;
  return !tab.shownFor || tab.shownFor(view.def);
}

/** The tables of the tabs before Actions. */
const TAB_TABLES = {
  partDef: () => generalTab.partDefTable(shown, { renamed: followRename }),
  attributes: () => estimateTab.estimateTable(shown.def),
  datasheet: () => datasheetTab.datasheetTable(shown.def),
  partUsage: () =>
    generalTab.partUsageTable(shown, {
      partRenamed: followPartRename,
      definitionChanged: followRename,
    }),
  items: () => itemsTab.itemsTable(shown.def),
  portDefs: () => portDefsTab.portDefsTable(shown.def, drawWindow),
  ports: () => portsTab.portsTable(shown.def),
  actionDefs: () =>
    actionDefsTab.actionDefsTable(shown.def, {
      redraw: drawWindow,
      perform: addPerform,
    }),
};

const TAB_HINTS = {
  attributes:
    "Its attributes [attribute]: the resource estimate in every device family the model has, by vendor; ★ marks the target's family. Type a number and leave the field to save it (all zeros removes the family's estimate). A roll-up block shows the sum of its parts, read only.",
  datasheet:
    "The vendor's facts about this part: its part number, and its documents [attribute: VendorDocument], one row each (a data sheet, an errata sheet, a product guide). The SDD lists the documents in 2.3. Document number: the document's own, as printed on it (the part number when it has none). Each field saves when you leave it; typing in the empty last row adds a document.",
  partDef:
    "This part def [part def]: its name, description, kind and crossbar, for every part usage of it. Changed here when it is yours (the design's; an IP's in IP mode), else read only.",
  items:
    "The item defs [item def] this part uses, and new ones: what travels across ports, and where each belongs (Library, IP, Design). The port defs pick them next. (The library's are read here, changed in the library; the Package window lists them all.)",
  portDefs:
    "Everything about each port def [port def] this part's ports use, and new ones: its description, its items, its signals and its settings. Each change saves as you go.",
  ports:
    "Each port [port usage] of this part def, grouped by its port def: a column for each of the port def's settings, changed in its cell (blank: the default). Change… picks another port def (this part's first, then the design's, then the library's; type to narrow). What it carries is on Port defs.",
  actionDefs:
    "What this part def can do [action def]: each one's items, and, for one it owns, its steps on its ports (When, Then, And). An action def has one breakdown wherever it is performed, so each level gets its own.",
  actions:
    "Where each action's items travel on this part [perform action usage]: a port for each item, of its item def. The walk offers only these. + Perform action under an action def (from Action defs).",
  partUsage:
    "This part [part usage] on its sheet: its own name and description. Everything else here is its part def's.",
};

/** After Rename… on General: show the part def by its new name. */
function followRename(newName) {
  shown = { ...shown, def: newName };
  drawWindow();
}

function followPartRename(newName) {
  shown = { ...shown, part: newName };
  drawWindow();
}

/** [Ports ⚠1] [Actions ✓]: left to right, the order they depend on each other. */
function drawTabs() {
  const holder = svg.$("paTabs");
  holder.innerHTML = "";
  for (const tab of visibleTabs()) holder.append(tabButton(tab));
}

function tabButton(tab) {
  const count = tab.count();
  const mark = count ? `⚠${count}` : "✓";
  const button = dom.element("button", "pk-tab", `${tab.label} ${mark}`);
  button.dataset.tab = tab.key;
  button.classList.toggle("pk-open", tab.key === openTab);
  button.classList.toggle("pk-todo", count > 0);
  button.onclick = () => showTab(tab.key);
  return button;
}

function showTab(key) {
  openTab = key;
  drawWindow();
  svg.$("paTabs").querySelector(".pk-open").focus();
}

function tabHint() {
  return dom.element("div", "hint-s pa-hint", TAB_HINTS[openTab]);
}

/** Perform actions with something to fix: an item with no port (no items, or none typed: Action defs). */
function actionsToFix() {
  const performs = model.partDef(shown.def).performs || [];
  return performs.filter(actionNeedsFixing).length;
}

function actionNeedsFixing(perform) {
  return actionItems(perform).some((item) => !portEnd(perform, item));
}

// ------------------------------------------------------------------ groups by action def

/** [{actionDef, performs}]: the Action defs tab's action defs, each with this part's performs of it. */
function actionGroups() {
  const performs = model.partDef(shown.def).performs || [];
  return actionDefsTab.actionDefNamesOf(shown.def).map((actionDef) => ({
    actionDef,
    performs: performs.filter(
      (perform) => model.typeKey(perform) === actionDef,
    ),
  }));
}

/** An action def: its heading, its performs, and + Perform action. */
function groupBlock(group) {
  const block = dom.element("div", "pa-group");
  block.dataset.actionDef = group.actionDef;
  block.append(groupHeading(group));
  const shared = group.performs.length ? sharedNote(group.performs[0]) : null;
  if (shared) block.append(shared);
  for (const perform of group.performs) block.append(actionBlock(perform));
  if (!group.performs.length)
    block.append(
      dom.element(
        "div",
        "hint-s pa-empty",
        "Not performed here yet: + Perform action, then a port for each item.",
      ),
    );
  block.append(addPerformButton(group));
  return block;
}

function groupHeading(group) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(dom.element("b", "", shownName(group.actionDef)));
  heading.append(dom.element("span", "pa-kinds", "action def"));
  heading.append(dom.element("span", "pa-used", ""));
  heading.append(
    dom.button(
      "✕",
      `Delete ${shownName(group.actionDef)} from ${shown.def}`,
      () => deleteGroup(group),
    ),
  );
  return heading;
}

function addPerformButton(group) {
  const holder = dom.element("div", "pa-add pa-add-perform");
  const button = dom.button(
    "+ Perform action",
    `${shown.def} performs ${shownName(group.actionDef)} (once more), by ports of its own`,
    () => addPerformAction(group),
  );
  button.dataset.role = `${group.actionDef}|addPerform`;
  holder.append(button);
  return holder;
}

/** A perform action: its heading and the table of its items, a port for each. */
function actionBlock(perform) {
  const block = dom.element("div", "pa-action");
  block.dataset.perform = perform.name;
  block.append(actionHeading(perform));
  block.append(itemsTable(perform));
  return block;
}

/** "forwardWrite_M0  perform action  used by 0 steps  ✕". */
function actionHeading(perform) {
  const heading = dom.element("div", "pa-heading");
  heading.append(dom.element("b", "", perform.name));
  heading.append(dom.element("span", "pa-kinds", "perform action"));
  heading.append(dom.element("span", "pa-used", usedText(perform)));
  heading.append(
    dom.button("✕", `Delete ${perform.name}`, () => deleteAction(perform)),
  );
  return heading;
}

function actionItems(perform) {
  const definition = model.definition(model.typeKey(perform));
  return (definition && definition.parameters) || [];
}

function itemsTable(perform) {
  const table = dom.element("table", "pa-table");
  table.append(tableHead());
  const rows = dom.element("tbody");
  for (const item of actionItems(perform)) rows.append(savedRow(perform, item));
  table.append(rows);
  return table;
}

function tableHead() {
  const head = dom.element("thead");
  const row = dom.element("tr");
  for (const text of HEADINGS) row.append(dom.element("th", "", text));
  head.append(row);
  return head;
}

function cell(content) {
  const made = dom.element("td");
  made.append(content);
  return made;
}

// ------------------------------------------------------------------ a saved row

/** An item of the action def: its direction and item def, then its port and the port's item ("in RegisterWrite by csr's write"). */
function savedRow(perform, item) {
  const key = `${perform.name}|${item.name}`;
  const end = shownEnd(perform, item, key);
  const row = dom.element("tr", "pa-row");
  row.dataset.item = item.name;
  row.append(cell(dom.element("span", "pa-direction", item.direction)));
  row.append(cell(itemDefText(perform, item)));
  const want = { direction: item.direction, type: item.type };
  const port = portSelect(want, end.port, "(no port)");
  port.dataset.role = `${key}|port`;
  port.onchange = () => pickSavedPort(perform, item, port.value);
  row.append(cell(port));
  const carried = itemSelect(want, end);
  carried.dataset.role = `${key}|item`;
  carried.onchange = () => moveLine(perform, item, [end.port, carried.value]);
  row.append(cell(carried));
  row.append(cell(""));
  return row;
}

/** {port, item}: the row's port and port item, a pending port first. */
function shownEnd(perform, item, key) {
  if (pendingPorts.has(key)) return { port: pendingPorts.get(key), item: "" };
  const [port, portItem] = portEnd(perform, item).split(".");
  return { port: port || "", item: portItem || "" };
}

/** The action def's item's item def; "⚠ none" (✕ and + Item again takes the port item's). */
function itemDefText(perform, item) {
  if (item.type) {
    const shown = actionDefsTab.itemDefLabel(item, actionItems(perform));
    return dom.element("span", "pa-type", shown);
  }
  const missing = dom.element("span", "pk-problems", "⚠ none");
  missing.title =
    "This item has no item def: ✕ it and + Item again to take the port item's.";
  return missing;
}

function typeText(item) {
  if (!item.type) return "";
  return model.typeKey(item);
}

/** A new port for a saved row: its item picked if only one fits, else asked for. */
function pickSavedPort(perform, item, port) {
  const key = `${perform.name}|${item.name}`;
  pendingPorts.delete(key);
  if (!port) {
    clearPort(perform, item);
    return;
  }
  const want = { direction: item.direction, type: item.type };
  const only = onlyItem(port, want, item.name);
  if (only) {
    moveLine(perform, item, [port, only]);
    return;
  }
  pendingPorts.set(key, port);
  drawWindow();
  focusRole(`${key}|item`);
}

// ------------------------------------------------------------------ a new row (+ Item)

// ------------------------------------------------------------------ choices

function carryingPorts() {
  return model.portsOfDef(shown.def).filter((port) => !isNetPort(port));
}

function isNetPort(port) {
  return Boolean(port.type) && interfaces.isGlobalNet(port.type);
}

function findPort(portName) {
  return carryingPorts().find((port) => model.portId(port) === portName);
}

/** The items a port carries that way. */
/** The items a port carries that are wanted: {direction, type?} (a saved row's item def). */
function itemsCarried(portName, want) {
  const port = findPort(portName);
  if (!port) return [];
  return portItems.portItems(port).filter((carried) => fits(carried, want));
}

function fits(carried, want) {
  if (carried.direction !== want.direction) return false;
  if (!want.type) return true;
  return model.travelsAs(model.typeKey(want), model.typeKey(carried));
}

/** The part def's ports that carry something that way. */
function portSelect(want, current, emptyText) {
  const choices = carryingPorts()
    .map(model.portId)
    .filter((name) => itemsCarried(name, want).length);
  const options = [["", emptyText], ...choices.map((name) => [name, name])];
  return dom.picker(options, current);
}

/** The items the chosen port carries that way; none until a port is chosen. */
function itemSelect(want, end) {
  if (!end.port) {
    const select = dom.picker([["", "choose a port first"]], "");
    select.disabled = true;
    return select;
  }
  const carried = itemsCarried(end.port, want);
  const options = carried.map((item) => [item.name, item.name]);
  const select = dom.picker([["", "choose an item…"], ...options], end.item);
  select.title = carried.map(itemLabel).join("\n");
  return select;
}

function itemLabel(item) {
  const type = typeText(item);
  return type ? `${item.name} : ${type}` : item.name;
}

/** The port's item to use without asking: the one of that name, else the only one; "" if a choice is needed. */
function onlyItem(portName, want, name) {
  const carried = itemsCarried(portName, want);
  if (carried.some((item) => item.name === name)) return name;
  if (carried.length === 1) return carried[0].name;
  return "";
}

/** "csr.write": the port end the action's item uses on the part shown; "" if none. */
function portEnd(perform, item) {
  return portItems.itemPortEnd(shown.def, perform, item);
}

// ------------------------------------------------------------------ uses and sharing

/** "used by 2 steps": allocations to this perform usage on every sheet. */
function usedText(perform) {
  const count = stepsUsing(perform);
  if (count === 1) return "used by 1 step";
  return `used by ${count} steps`;
}

function stepsUsing(perform) {
  let count = 0;
  for (const sheet of model.partDefNames()) {
    const definition = model.partDef(sheet);
    const parts = (definition.parts || []).filter(
      (part) => model.typeKey(part) === shown.def,
    );
    const targets = new Set(
      parts.map((part) => `${part.name}.${perform.name}`),
    );
    count += (definition.allocations || []).filter((allocation) =>
      targets.has(allocation.to),
    ).length;
  }
  return count;
}

/** "SendTimestamp is also performed by Watchdog: its items change there too." */
function sharedNote(perform) {
  const actionDef = model.typeKey(perform);
  const others = model
    .partDefNames()
    .filter((name) => name !== shown.def && performsDef(name, actionDef));
  if (!others.length) return null;
  return dom.element(
    "div",
    "hint-s pa-shared",
    `${shownName(actionDef)} is also performed by ${others.join(", ")}: its items change there too.`,
  );
}

function performsDef(defName, actionDef) {
  const performs = model.partDef(defName).performs || [];
  return performs.some((perform) => model.typeKey(perform) === actionDef);
}

// ------------------------------------------------------------------ operations

async function change(operation, args) {
  const result = await store.applyOp(operation, args);
  if (result) drawWindow();
  return result;
}

function focusRole(role) {
  const element = svg
    .$("paBody")
    .querySelector(`[data-role="${CSS.escape(role)}"]`);
  if (element) element.focus();
}

function clearPort(perform, item) {
  change("set_item_port", {
    def: shown.def,
    perform: perform.name,
    item: item.name,
  });
}

/** The action's item travels by `end` ([port, portItem]) from now on. */
function moveLine(perform, item, end) {
  const [port, portItem] = end;
  if (!portItem) return;
  pendingPorts.delete(`${perform.name}|${item.name}`);
  change("move_action_line", {
    def: shown.def,
    perform: perform.name,
    item: item.name,
    port,
    portItem,
  });
}

function deleteAction(perform) {
  const used = stepsUsing(perform);
  const steps = used
    ? ` It is used by ${used} step(s): they lose their performer.`
    : "";
  if (
    !confirm(
      `Delete ${perform.name}: ${shown.def} no longer performs it?${steps}`,
    )
  )
    return;
  change("delete_perform", { def: shown.def, perform: perform.name });
}

// ------------------------------------------------------------------ + Action and + Perform action

/** ForwardWrite (or Owner::ForwardWrite, a key) -> forwardWrite. */
function usageName(actionDef) {
  return model.usageNameOf(actionDef);
}

/** + Perform action: the action def performed (once more), under a name of its own. */
async function addPerformAction(group) {
  const field = dom.input("e.g. forwardWrite_M1", suggestedName(group));
  const pressed = await formDialog.askInDialog({
    title: `${shown.def} performs ${shownName(group.actionDef)}`,
    hint: "The perform action's name. Its items are the action def's; choose their ports in the table.",
    body: [formDialog.labelled("Perform action", field)],
    canSave: () => canSaveName(field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  await addPerform(group.actionDef, field.value.trim());
}

/** forwardWrite for the first; then forwardWrite_2, _3, ... */
function suggestedName(group) {
  const base = usageName(group.actionDef);
  if (!group.performs.length && canSaveName(base)) return base;
  return nextName(group.performs.length ? group.performs[0].name : base);
}

/** enableCounter -> enableCounter_2; enableCounter_2 -> enableCounter_3; never a name taken. */
function nextName(name) {
  const base = name.replace(/_\d+$/, "");
  if (!state.NAME_RE.test(base)) return ""; // never legal: no suggestion (no endless loop)
  let number = 2;
  while (!canSaveName(`${base}_${number}`)) number += 1;
  return `${base}_${number}`;
}

function canSaveName(name) {
  const performs = model.partDef(shown.def).performs || [];
  const taken = performs.some((perform) => perform.name === name);
  return state.NAME_RE.test(name) && !taken;
}

async function addPerform(actionDef, name) {
  // qualified: another part's own action def is shared, not made anew here
  const action = model.qualifiedNameOf(actionDef);
  const args = { def: shown.def, action, name };
  const ports = onlyPorts(actionDef);
  if (Object.keys(ports).length) args.ports = ports;
  const result = await change("add_part_action", args);
  if (!result) return;
  drawWindow();
  focusNewAction(result.data.name);
}

/** ✕ on a group: every perform of the action def goes, and the action def unless used elsewhere. */
function deleteGroup(group) {
  if (!group.performs.length) return;
  const count = group.performs.length;
  const question = `Delete ${shownName(group.actionDef)} from ${shown.def}: its ${count} perform action(s), their ports, and the action def unless something else uses it?`;
  if (!confirm(question)) return;
  change("delete_part_action_def", { def: shown.def, action: group.actionDef });
}

/**
 * {item: {port, portItem}} for each of the action def's items that exactly
 * one port fits (of its item def, that way): set with the perform, one
 * undo step; the others are chosen in the table.
 */
function onlyPorts(actionDef) {
  const definition = model.definition(actionDef);
  const ports = {};
  for (const item of (definition && definition.parameters) || []) {
    const fitting = fittingEnds({ direction: item.direction, type: item.type });
    if (fitting.length === 1) ports[item.name] = fitting[0];
  }
  return ports;
}

/** Every {port, portItem} of this part that carries an item of that kind that way. */
function fittingEnds(want) {
  return carryingPorts().flatMap((port) =>
    itemsCarried(model.portId(port), want).map((carried) => ({
      port: model.portId(port),
      portItem: carried.name,
    })),
  );
}

/** The new action's first port to choose, else its + Item. */
function focusNewAction(name) {
  const block = svg
    .$("paBody")
    .querySelector(`[data-perform="${CSS.escape(name)}"]`);
  if (!block) return;
  const first = block.querySelector("tbody select, .pa-add button");
  if (first) first.focus();
}

/** An action def's name as written from inside the shown part def: its own bare. */
function shownName(actionDef) {
  return model.nameFrom(actionDef, shown.def);
}
