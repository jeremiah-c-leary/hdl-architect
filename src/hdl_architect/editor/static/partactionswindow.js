// HA 2: the part def window (Open TIMESTAMP… on a part; the user,
// 2026-11-29: "a way to collect all the information about timestamp so I
// can set its action defs"). Four tabs, in the order they depend on each
// other (so the method is learned by doing it), each marked ✓ or ⚠N: Items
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
//       Direction  Port     Item        Item def
//       in         [s1 ▾]   [write ▾]   RegisterWrite                     [✕]
//       out        [M0 ▾]   [write ▾]   RegisterWrite                     [✕]
//       [+ Item]
//     forwardWrite_M1   perform action   used by 1 step                   [✕]
//       in         [s1 ▾]   [write ▾]   RegisterWrite
//       out        [M1 ▾]   [write ▾]   RegisterWrite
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
import * as itemsTab from "./partitemstab.js";
import * as portDefsTab from "./partportdefstab.js";
import * as portsTab from "./partportstab.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";

/** The part shown: {part, def}; null when the window is closed. */
let shown = null;
/** The tab shown: "ports" or "actions". */
let openTab = "actions";
/** Rows added with + Item, not saved until an item is chosen: perform -> [{key, direction, port}]. */
const drafts = new Map();
/** A saved row whose port was changed, its item not chosen yet: "perform|item" -> port. */
const pendingPorts = new Map();
let draftCount = 0;
/** Action defs made with + Action that no perform uses yet (a group with only + Perform action). */
const draftDefs = [];

const HEADINGS = ["Direction", "Port", "Item", "Item def", ""];
const DIRECTIONS = [
  ["in", "in"],
  ["out", "out"],
];

// ------------------------------------------------------------------ open and close

/**
 * Open the window on a part usage of the open sheet and its part def, on
 * `tab` ("ports" or "actions"); else on the first tab with something to
 * fix, else on Actions.
 */
export function openPartActions(part, def, tab) {
  shown = { part, def };
  drafts.clear();
  pendingPorts.clear();
  draftDefs.length = 0;
  portDefsTab.clearPicks();
  openTab = tab || firstTabToFix();
  svg.$("partActionsView").hidden = false;
  drawWindow();
  focusFirst();
}

function firstTabToFix() {
  const tab = TABS.find((each) => each.key !== "actions" && each.count());
  return tab ? tab.key : "actions";
}

export function closePartActions() {
  svg.$("partActionsView").hidden = true;
  shown = null;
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
svg.$("paAddAction").onclick = () => newAction();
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
  svg.$("paTitle").textContent = titleText();
  const body = svg.$("paBody");
  body.innerHTML = "";
  if (!model.partDef(shown.def)) return;
  drawTabs();
  svg.$("paAddAction").hidden = openTab !== "actions";
  body.append(tabHint());
  drawTab(body);
}

function drawTab(body) {
  if (openTab === "actions") drawActions(body);
  else body.append(TAB_TABLES[openTab]());
}

function drawActions(body) {
  const groups = actionGroups();
  for (const group of groups) body.append(groupBlock(group));
  if (!groups.length)
    body.append(
      dom.element(
        "div",
        "hint-s pa-empty",
        "No actions yet: + Action defines one.",
      ),
    );
}

function titleText() {
  const kind = model.kindOf(shown.def);
  const kindText = kind ? ` (${kind})` : "";
  return `${shown.part} : ${shown.def}${kindText}`;
}

// ------------------------------------------------------------------ the tabs

const TABS = [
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
  { key: "actions", label: "Actions", count: () => actionsToFix() },
];

/** The tables of the tabs before Actions. */
const TAB_TABLES = {
  items: () => itemsTab.itemsTable(shown.def),
  portDefs: () => portDefsTab.portDefsTable(shown.def, drawWindow),
  ports: () => portsTab.portsTable(shown.def),
};

const TAB_HINTS = {
  items:
    "The design's item defs [item def] this part uses, and new ones: what travels across ports. The port defs pick them next. (The library's are changed in the library; the Package window lists them all.)",
  portDefs:
    "Everything about each port def [port def] this part's ports use, and new ones: its description, its items, its signals and its settings. Each change saves as you go.",
  ports:
    "Each port [port usage] of this part def, in its order, and its port def. Change… picks one (this part's first, then the design's, then the library's; type to narrow). What it carries is on Port defs.",
  actions:
    "What this part def can do, by action def (its items) and perform action (their ports). The walk offers only these. + Item and its ✕ are on the first perform: they change every perform.",
};

/** [Ports ⚠1] [Actions ✓]: left to right, the order they depend on each other. */
function drawTabs() {
  const holder = svg.$("paTabs");
  holder.innerHTML = "";
  for (const tab of TABS) holder.append(tabButton(tab));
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

/** Actions with something to fix: no items yet, or an item with no port or no item def. */
function actionsToFix() {
  const performs = model.partDef(shown.def).performs || [];
  return performs.filter(actionNeedsFixing).length;
}

function actionNeedsFixing(perform) {
  const items = actionItems(perform);
  if (!items.length) return true;
  return items.some((item) => !portEnd(perform, item) || !item.type);
}

// ------------------------------------------------------------------ groups by action def

/** [{actionDef, performs}]: in the order the part def first performs each, then the drafts. */
function actionGroups() {
  const groups = new Map();
  for (const perform of model.partDef(shown.def).performs || []) {
    const actionDef = model.unqualifiedName(perform.type);
    if (!groups.has(actionDef)) groups.set(actionDef, []);
    groups.get(actionDef).push(perform);
  }
  const drafted = draftDefs.filter((name) => !groups.has(name));
  for (const name of drafted) groups.set(name, []);
  return [...groups].map(([actionDef, performs]) => ({ actionDef, performs }));
}

/** An action def: its heading, its performs, and + Perform action. */
function groupBlock(group) {
  const block = dom.element("div", "pa-group");
  block.dataset.actionDef = group.actionDef;
  block.append(groupHeading(group));
  const shared = group.performs.length ? sharedNote(group.performs[0]) : null;
  if (shared) block.append(shared);
  group.performs.forEach((perform, index) =>
    block.append(actionBlock(perform, index === 0)),
  );
  if (!group.performs.length)
    block.append(
      dom.element(
        "div",
        "hint-s pa-empty",
        "No perform action yet: + Perform action, then its items (+ Item).",
      ),
    );
  block.append(addPerformButton(group));
  return block;
}

function groupHeading(group) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(dom.element("b", "", group.actionDef));
  heading.append(dom.element("span", "pa-kinds", "action def"));
  heading.append(dom.element("span", "pa-used", ""));
  heading.append(
    dom.button("✕", `Delete ${group.actionDef} from ${shown.def}`, () =>
      deleteGroup(group),
    ),
  );
  return heading;
}

function addPerformButton(group) {
  const holder = dom.element("div", "pa-add pa-add-perform");
  const button = dom.button(
    "+ Perform action",
    `${shown.def} performs ${group.actionDef} (once more), by ports of its own`,
    () => addPerformAction(group),
  );
  button.dataset.role = `${group.actionDef}|addPerform`;
  holder.append(button);
  return holder;
}

/** A perform action: its heading, the table of its items, and (the first) + Item. */
function actionBlock(perform, isFirst) {
  const block = dom.element("div", "pa-action");
  block.dataset.perform = perform.name;
  block.append(actionHeading(perform));
  block.append(itemsTable(perform, isFirst));
  if (isFirst) block.append(addItemButton(perform));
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
  const definition = model.definition(model.unqualifiedName(perform.type));
  return (definition && definition.parameters) || [];
}

function itemsTable(perform, isFirst) {
  const table = dom.element("table", "pa-table");
  table.append(tableHead());
  const rows = dom.element("tbody");
  for (const item of actionItems(perform))
    rows.append(savedRow(perform, item, isFirst));
  const drafted = isFirst ? drafts.get(perform.name) || [] : [];
  for (const draft of drafted) rows.append(draftRow(perform, draft));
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

function addItemButton(perform) {
  const holder = dom.element("div", "pa-add");
  holder.append(
    dom.button(
      "+ Item",
      `An item ${perform.name} gets or gives, by a port`,
      () => addDraft(perform),
    ),
  );
  return holder;
}

// ------------------------------------------------------------------ a saved row

/** An item of the action def: its direction, its port and the port's item, its item def. */
function savedRow(perform, item, isFirst) {
  const key = `${perform.name}|${item.name}`;
  const end = shownEnd(perform, item, key);
  const row = dom.element("tr", "pa-row");
  row.dataset.item = item.name;
  row.append(cell(dom.element("span", "pa-direction", item.direction)));
  const want = { direction: item.direction, type: item.type };
  const port = portSelect(want, end.port, "(no port)");
  port.dataset.role = `${key}|port`;
  port.onchange = () => pickSavedPort(perform, item, port.value);
  row.append(cell(port));
  const carried = itemSelect(want, end);
  carried.dataset.role = `${key}|item`;
  carried.onchange = () => moveLine(perform, item, [end.port, carried.value]);
  row.append(cell(carried));
  row.append(cell(itemDefText(item)));
  row.append(cell(isFirst ? removeItemButton(perform, item) : ""));
  return row;
}

/** {port, item}: the row's port and port item, a pending port first. */
function shownEnd(perform, item, key) {
  if (pendingPorts.has(key)) return { port: pendingPorts.get(key), item: "" };
  const [port, portItem] = portEnd(perform, item).split(".");
  return { port: port || "", item: portItem || "" };
}

/** The action def's item's item def; "⚠ none" (✕ and + Item again takes the port item's). */
function itemDefText(item) {
  if (item.type) return dom.element("span", "pa-type", typeText(item));
  const missing = dom.element("span", "pk-problems", "⚠ none");
  missing.title =
    "This item has no item def: ✕ it and + Item again to take the port item's.";
  return missing;
}

function typeText(item) {
  if (!item.type) return "";
  return model.unqualifiedName(item.type);
}

function removeItemButton(perform, item) {
  return dom.button("✕", `Remove ${item.name} from the action def`, () =>
    removeLine(perform, item),
  );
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

/** A row added with + Item: direction, then port, then its item. */
function draftRow(perform, draft) {
  const key = `${perform.name}|${draft.key}`;
  const row = dom.element("tr", "pa-row pa-draft");
  const direction = dom.picker(DIRECTIONS, draft.direction);
  direction.dataset.role = `${key}|direction`;
  direction.onchange = () =>
    pickDraftDirection(perform, draft, direction.value);
  row.append(cell(direction));
  const want = { direction: draft.direction };
  const port = portSelect(want, draft.port, "choose a port…");
  port.dataset.role = `${key}|port`;
  port.onchange = () => pickDraftPort(perform, draft, port.value);
  row.append(cell(port));
  const carried = itemSelect(want, { port: draft.port, item: "" });
  carried.dataset.role = `${key}|item`;
  carried.onchange = () => addLine(perform, draft, carried.value);
  row.append(cell(carried), cell(""));
  row.append(cell(discardButton(perform, draft)));
  return row;
}

function discardButton(perform, draft) {
  return dom.button("✕", "Discard this row", () => {
    discardDraft(perform, draft);
    drawWindow();
  });
}

function pickDraftDirection(perform, draft, direction) {
  Object.assign(draft, { direction, port: "" });
  drawWindow();
  focusRole(`${perform.name}|${draft.key}|port`);
}

function pickDraftPort(perform, draft, port) {
  draft.port = port;
  const only = port && onlyItem(port, { direction: draft.direction }, "");
  if (only) {
    addLine(perform, draft, only);
    return;
  }
  drawWindow();
  focusRole(`${perform.name}|${draft.key}|item`);
}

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
  return (
    model.unqualifiedName(carried.type) === model.unqualifiedName(want.type)
  );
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
      (part) => model.unqualifiedName(part.type) === shown.def,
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
  const actionDef = model.unqualifiedName(perform.type);
  const others = model
    .partDefNames()
    .filter((name) => name !== shown.def && performsDef(name, actionDef));
  if (!others.length) return null;
  return dom.element(
    "div",
    "hint-s pa-shared",
    `${actionDef} is also performed by ${others.join(", ")}: its items change there too.`,
  );
}

function performsDef(defName, actionDef) {
  const performs = model.partDef(defName).performs || [];
  return performs.some(
    (perform) => model.unqualifiedName(perform.type) === actionDef,
  );
}

// ------------------------------------------------------------------ operations

async function change(operation, args) {
  const result = await store.applyOp(operation, args);
  if (result) drawWindow();
  return result;
}

function addDraft(perform) {
  draftCount += 1;
  const draft = { key: `new${draftCount}`, direction: "in", port: "" };
  const list = drafts.get(perform.name) || [];
  list.push(draft);
  drafts.set(perform.name, list);
  drawWindow();
  focusRole(`${perform.name}|${draft.key}|port`);
}

function discardDraft(perform, draft) {
  const list = drafts.get(perform.name) || [];
  list.splice(list.indexOf(draft), 1);
}

function focusRole(role) {
  const element = svg
    .$("paBody")
    .querySelector(`[data-role="${CSS.escape(role)}"]`);
  if (element) element.focus();
}

async function addLine(perform, draft, portItem) {
  if (!portItem) return;
  discardDraft(perform, draft);
  const args = {
    def: shown.def,
    perform: perform.name,
    direction: draft.direction,
    port: draft.port,
    portItem,
  };
  const result = await change("add_action_line", args);
  if (!result) drawWindow();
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

function removeLine(perform, item) {
  const actionDef = model.unqualifiedName(perform.type);
  const question = `Remove ${item.name} from ${actionDef}? Every part def that performs it loses it, and the flows to it go.`;
  if (!confirm(question)) return;
  change("delete_action_item", { action: actionDef, item: item.name });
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

/** + Action: a new action def, a group with no perform yet (+ Perform action next). */
async function newAction() {
  const field = dom.input("e.g. ForwardWrite", "");
  const pressed = await formDialog.askInDialog({
    title: `New action def of ${shown.def}`,
    hint: "The action def's name. Then + Perform action under it, and its items (+ Item).",
    body: [formDialog.labelled("Action def", field)],
    canSave: () => canSaveNewAction(field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  draftDefs.push(field.value.trim());
  drawWindow();
  focusRole(`${field.value.trim()}|addPerform`);
}

function canSaveNewAction(actionDef) {
  if (!state.NAME_RE.test(actionDef)) return false;
  return !performsDef(shown.def, actionDef) && !draftDefs.includes(actionDef);
}

function usageName(actionDef) {
  return actionDef.charAt(0).toLowerCase() + actionDef.slice(1);
}

/** + Perform action: the action def performed (once more), under a name of its own. */
async function addPerformAction(group) {
  const field = dom.input("e.g. forwardWrite_M1", suggestedName(group));
  const pressed = await formDialog.askInDialog({
    title: `${shown.def} performs ${group.actionDef}`,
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
  const args = { def: shown.def, action: actionDef, name };
  const result = await change("add_part_action", args);
  if (!result) return;
  const index = draftDefs.indexOf(actionDef);
  if (index >= 0) draftDefs.splice(index, 1);
  drawWindow();
  focusNewAction(result.data.name);
}

/** ✕ on a group: every perform of the action def goes, and the action def unless used elsewhere. */
function deleteGroup(group) {
  if (!group.performs.length) {
    draftDefs.splice(draftDefs.indexOf(group.actionDef), 1);
    drawWindow();
    return;
  }
  const count = group.performs.length;
  const question = `Delete ${group.actionDef} from ${shown.def}: its ${count} perform action(s), their ports, and the action def unless something else uses it?`;
  if (!confirm(question)) return;
  change("delete_part_action_def", { def: shown.def, action: group.actionDef });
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
