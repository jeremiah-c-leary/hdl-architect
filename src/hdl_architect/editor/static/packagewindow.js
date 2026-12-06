// HA 2: the package window (the top bar's Package; the user's idea,
// 2026-11-29): the design's definitions, a tab per kind, in the order they
// depend on each other, each tab marked ✓ or ⚠N (packagechecks.js):
//
//   Package DroneControlFPGASys · DroneControlFPGAInterfaces          [Close]
//   [Items ✓] [Interfaces ⚠1] [Actions ⚠1] [Parts ⚠1]
//      Port def          Level   Role   Signals  Items  Ports  To do
//   ⚠  TimeStampSource   Design  role   time            5      carries no items…  [Items…]
//
// A row's button fixes it from here: Items… (the interface's items) and
// Open… (the part def window, on top of this one). The window
// redraws after every change.
import * as dom from "./dom.js";
import * as interfaceItems from "./interfaceitems.js";
import * as model from "./model.js";
import * as checks from "./packagechecks.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

let openTab = null;

const COLUMNS = {
  items: [
    ["Item def", (row) => row.name],
    ["Level", (row) => row.level],
    ["Used by", (row) => row.usedBy.join(", ")],
  ],
  interfaces: [
    ["Port def", (row) => row.name],
    ["Level", (row) => row.level],
    ["Role", (row) => row.role],
    ["Signals", (row) => row.signals],
    ["Items", (row) => row.items],
    ["Ports", (row) => String(row.ports)],
  ],
  actions: [
    ["Action def", (row) => row.name],
    ["Items", (row) => row.items],
    ["Performed by", (row) => row.performedBy],
  ],
  parts: [
    ["Part def", (row) => row.name],
    ["Kind", (row) => row.kind],
    ["Actions", (row) => row.actions],
    ["Ports no action uses", (row) => row.unusedPorts],
  ],
};

const EMPTY_TEXT = {
  items:
    "No item defs of the design's own yet: Items of … on a port makes one.",
  interfaces: "No interfaces of the design's own yet.",
  actions:
    "No part def performs an action yet: Open … on a part (right-click it).",
  parts:
    "No part defs yet (sheets are not listed: their actions are the scenarios).",
};

// ------------------------------------------------------------------ open and close

/** Open the window on the first tab with something to fix (else the first). */
export function openPackageWindow() {
  openTab = firstTabToFix();
  svg.$("packageView").hidden = false;
  drawWindow();
  focusOpenTab();
}

export function closePackageWindow() {
  svg.$("packageView").hidden = true;
}

function isOpen() {
  return !svg.$("packageView").hidden;
}

function firstTabToFix() {
  const rows = checks.packageRows();
  const tab = checks.TABS.find((each) => checks.problemCount(rows[each.key]));
  return (tab || checks.TABS[0]).key;
}

svg.$("packageBtn").onclick = openPackageWindow;
svg.$("pkClose").onclick = closePackageWindow;
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !isOpen()) return;
  if (document.querySelector("dialog[open]")) return;
  if (!svg.$("partActionsView").hidden || event.defaultPrevented) return;
  closePackageWindow();
});
window.addEventListener(state.MODEL_SAVED_EVENT, () => {
  if (isOpen()) drawWindow();
});

// ------------------------------------------------------------------ drawing

function drawWindow() {
  const rows = checks.packageRows();
  svg.$("pkTitle").textContent = titleText();
  drawTabs(rows);
  const body = svg.$("pkBody");
  body.innerHTML = "";
  body.append(tabHint(), tabTable(rows[openTab]));
}

function titleText() {
  const names = model.designPackages().map(model.nameOfPackage);
  return `Package ${names.join(" · ")}`;
}

/** [Items ✓] [Interfaces ⚠1] ...: left to right, the order the definitions depend on each other. */
function drawTabs(rows) {
  const holder = svg.$("pkTabs");
  holder.innerHTML = "";
  for (const tab of checks.TABS) holder.append(tabButton(tab, rows[tab.key]));
}

function tabButton(tab, rows) {
  const count = checks.problemCount(rows);
  const mark = count ? `⚠${count}` : "✓";
  const button = dom.element("button", "pk-tab", `${tab.label} ${mark}`);
  button.dataset.tab = tab.key;
  button.title = `${tab.label} [${tab.kind}]: ${count ? `${count} to fix` : "nothing to fix"}`;
  button.classList.toggle("pk-open", tab.key === openTab);
  button.classList.toggle("pk-todo", count > 0);
  button.onclick = () => showTab(tab.key);
  return button;
}

function showTab(key) {
  openTab = key;
  drawWindow();
  focusOpenTab();
}

function focusOpenTab() {
  const button = svg.$("pkTabs").querySelector(".pk-open");
  if (button) button.focus();
}

function tabHint() {
  const tab = checks.TABS.find((each) => each.key === openTab);
  const text = `${tab.label} [${tab.kind}]. The tabs go in the order the definitions depend on each other: when every tab to the left is ✓, this one can be worked on.`;
  return dom.element("div", "hint-s pk-hint", text);
}

function tabTable(rows) {
  if (!rows.length)
    return dom.element("div", "hint-s pk-empty", EMPTY_TEXT[openTab]);
  const table = dom.element("table", "pk-table");
  table.append(tableHead());
  const body = dom.element("tbody");
  for (const row of rows) body.append(tableRow(row));
  table.append(body);
  return table;
}

function tableHead() {
  const head = dom.element("thead");
  const row = dom.element("tr");
  row.append(dom.element("th", "", ""));
  for (const [heading] of COLUMNS[openTab])
    row.append(dom.element("th", "", heading));
  row.append(dom.element("th", "", "To do"), dom.element("th", "", ""));
  head.append(row);
  return head;
}

function tableRow(row) {
  const made = dom.element(
    "tr",
    row.problems.length ? "pk-row pk-todo" : "pk-row",
  );
  made.dataset.name = row.name;
  made.append(dom.element("td", "pk-mark", row.problems.length ? "⚠" : ""));
  for (const [, text] of COLUMNS[openTab])
    made.append(dom.element("td", "", text(row)));
  made.append(dom.element("td", "pk-problems", row.problems.join("; ")));
  const action = dom.element("td");
  const button = fixButton(row);
  if (button) action.append(button);
  made.append(action);
  return made;
}

// ------------------------------------------------------------------ fixing from here

/** The button that fixes a row from here, if its tab has one. */
function fixButton(row) {
  if (openTab === "interfaces" && row.canEditItems) return itemsButton(row);
  if (openTab === "parts") return actionsButton(row);
  return null;
}

function itemsButton(row) {
  return dom.button("Items…", `The items ${row.name} carries`, () =>
    interfaceItems.editInterfaceItems(row.name),
  );
}

function actionsButton(row) {
  return dom.button(
    "Open…",
    `The part def window of ${row.name}: its ports and actions`,
    () => partActionsWindow.openPartActions(partUsageOf(row.name), row.name),
  );
}

/** A part usage of the part def, on the sheet above it; else the part def's name. */
function partUsageOf(defName) {
  const sheet = model.sheetContaining(defName);
  if (!sheet) return defName;
  const part = model
    .partsOf(sheet)
    .find((each) => model.typeKey(each) === defName);
  return part ? part.name : defName;
}
