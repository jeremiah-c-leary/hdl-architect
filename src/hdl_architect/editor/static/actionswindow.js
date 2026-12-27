// HA 2: the Scenarios window (Scenarios… on the banner; called Actions until
// 2026-12-01, when a part def got actions of its own; decided with the
// user 2026-11-29): the open sheet's actions, filed in groups the user makes
// (SysML packages inside the file's package: core/action_groups.py), with
// how far each is walked.
//
//   ▼ 1.0  Status and control                         2 of 8 walked · ⚠ 1
//        Software enables buzzer   ● walked   Given 1 · When 1 · Then 1   3
//     ▼ 1.1  External indicators                     0 of 2 walked
//
// In a group its own actions come first, then its groups, like an outline.
// The keyboard does everything: ↑↓ select, ←→ fold, Ctrl+Enter opens an
// action (the window closes; the banner shows it with its steps and
// footprint), Enter makes a group, Tab and Shift+Tab move in and out a level,
// Alt+↑↓ move (an action walks through the outline, into and out of groups),
// F2 opens a group's or an action's Properties…, Delete deletes. A scenario
// without a description says so after its name; hovering a row shows its
// description (slice 3 of SDD 4.2, 2026-12-15).
// Every change is one operation, one undo step.
import * as actionGroupsNote from "./actiongroupsnote.js";
import * as actionProperties from "./actionproperties.js";
import * as actionStatus from "./actionstatus.js";
import * as actionTree from "./actiontree.js";
import * as actions from "./actions.js";
import * as dialogs from "./dialogs.js";
import * as dom from "./dom.js";
import * as gherkinRows from "./gherkinrows.js";
import * as groupPropertiesWindow from "./groupproperties.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";

const GROUP = "group";
const ACTION = "action";

/** The rows folded shut, by their key. */
const folded = new Set();
/** The row selected, by its key ("g:1.0 path", "a:perform"); null for none. */
let selectedKey = null;
/** The tree and rows drawn last. */
let shown = { tree: null, rows: [] };
const treeListeners = [];

// ------------------------------------------------------------------ open and close

export function openActionsWindow() {
  svg.$("actionsView").hidden = false;
  drawWindow();
  focusSelected();
}

export function closeActionsWindow() {
  svg.$("actionsView").hidden = true;
}

function isOpen() {
  return !svg.$("actionsView").hidden;
}

/** Who wants to know when the groups change (the banner, for its numbers). */
export function onTreeChange(listener) {
  treeListeners.push(listener);
}

function tellTreeChange() {
  for (const listener of treeListeners) listener();
}

svg.$("avClose").onclick = closeActionsWindow;
svg.$("avAddGroup").onclick = () => newGroup(selectedRow());
svg.$("avAddAction").onclick = () => newAction(selectedRow());
svg.$("avFilter").oninput = drawWindow;
svg.$("avTree").onkeydown = takeKey;
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && isOpen() && !menus.isInMenu(event.target))
    closeActionsWindow();
});
actions.onActions(() => {
  if (isOpen()) drawWindow();
});

// ------------------------------------------------------------------ the rows

/**
 * A row: {key, kind, depth, node} for a group (node: its tree node), or
 * {key, kind, depth, entry, group} for an action (group: the node it is in).
 */
function rowsOf(tree) {
  const rows = [];
  addContents(rows, tree);
  return rows;
}

function addContents(rows, node) {
  for (const entry of node.actions)
    if (matchesFilter(entry.readable)) rows.push(actionRow(entry, node));
  for (const group of node.groups) addGroup(rows, group);
}

function addGroup(rows, group) {
  if (!groupMatches(group)) return;
  rows.push({
    key: groupKey(group.path),
    kind: GROUP,
    depth: group.depth,
    node: group,
  });
  if (isFolded(group) && !filterText()) return;
  addContents(rows, group);
}

function actionRow(entry, node) {
  const key = actionKey(entry.perform);
  return { key, kind: ACTION, depth: node.depth, entry, group: node };
}

function groupKey(path) {
  return `g:${path.join("::")}`;
}

function actionKey(perform) {
  return `a:${perform}`;
}

function isFolded(group) {
  return folded.has(groupKey(group.path));
}

function filterText() {
  return svg.$("avFilter").value.trim().toLowerCase();
}

function matchesFilter(text) {
  return text.toLowerCase().includes(filterText());
}

/** A group shows while filtering if its name or one of its actions matches. */
function groupMatches(group) {
  if (!filterText() || matchesFilter(group.name)) return true;
  return actionTree
    .allActions(group)
    .some((entry) => matchesFilter(entry.readable));
}

// ------------------------------------------------------------------ drawing

/** Redraw; a row that had the keyboard keeps it. */
function drawWindow() {
  const hadFocus = svg.$("avTree").contains(document.activeElement);
  drawTree();
  if (hadFocus) focusSelected();
}

function drawTree() {
  const tree = actionTree.actionTree(state.editor.sheet);
  svg.$("avTitle").textContent = `Scenarios of ${state.editor.sheet}`;
  const body = svg.$("avTree");
  body.innerHTML = "";
  drawNote();
  if (!tree) return;
  shown = { tree, rows: rowsOf(tree) };
  svg.$("avSummary").textContent = summaryOfNode(tree);
  body.append(headingRow(), ...shown.rows.map(rowElement));
  if (!shown.rows.length) body.append(emptyNote());
  markSelected();
}

/** Where the sheet's groups come from: copy another sheet's, or take the file's shared ones. */
function drawNote() {
  const holder = svg.$("avNote");
  holder.innerHTML = "";
  const note = actionGroupsNote.groupsNote(
    state.editor.sheet,
    (operation, args) => change(operation, args),
  );
  if (note) holder.append(note);
}

function summaryOfNode(node) {
  const performs = actionTree.allActions(node).map((entry) => entry.perform);
  return actionStatus.summaryText(actionStatus.summaryOf(performs));
}

function headingRow() {
  const row = dom.element("div", "av-row av-heading");
  row.append(
    dom.element("span", "av-name", "Name"),
    dom.element("span", "av-status", "Status"),
    dom.element("span", "av-gherkin", "Gherkin"),
    dom.element("span", "av-steps", "Steps"),
  );
  return row;
}

function emptyNote() {
  if (filterText())
    return dom.element("div", "hint-s av-empty", "Nothing matches.");
  return dom.element(
    "div",
    "hint-s av-empty",
    "No scenarios yet: + Scenario makes one, + Group a group to file them in.",
  );
}

function rowElement(row) {
  const element = dom.element("div", `av-row av-${row.kind}`);
  element.dataset.key = row.key;
  element.tabIndex = -1;
  element.setAttribute("role", "treeitem");
  element.setAttribute("aria-level", String(row.depth + 1));
  element.append(...cellsOf(row));
  element.title = descriptionOfRow(row);
  element.onclick = () => select(row.key);
  element.ondblclick = () => openRow(row);
  element.oncontextmenu = (event) => rowMenu(event, row);
  addDragging(element, row);
  return element;
}

function cellsOf(row) {
  if (row.kind === GROUP) return groupCells(row);
  return actionCells(row);
}

function groupCells(row) {
  const name = dom.element("span", "av-name");
  name.style.paddingLeft = `${indentOf(row)}px`;
  const arrow = dom.element("span", "av-fold", foldArrow(row.node));
  arrow.onclick = (event) => {
    event.stopPropagation();
    toggleFold(row);
  };
  name.append(arrow, dom.element("span", "av-number", row.node.number));
  name.append(document.createTextNode(row.node.name));
  const status = dom.element("span", "av-status", summaryOfNode(row.node));
  return [
    name,
    status,
    dom.element("span", "av-gherkin", ""),
    dom.element("span", "av-steps", ""),
  ];
}

function foldArrow(group) {
  if (isFolded(group)) return "▶";
  return "▼";
}

function actionCells(row) {
  const name = dom.element("span", "av-name", row.entry.readable);
  name.style.paddingLeft = `${indentOf(row) + 18}px`;
  if (row.entry.fixed)
    name.append(dom.element("small", "av-fixed", " (another file)"));
  if (!actionDescription(row.entry))
    name.append(dom.element("small", "av-undescribed", " ⚠ no description"));
  return [
    name,
    statusCell(row.entry),
    gherkinCell(row.entry),
    dom.element("span", "av-steps", stepCount(row.entry)),
  ];
}

function statusCell(entry) {
  const status = actionStatus.statusOf(entry.perform);
  const cell = dom.element(
    "span",
    "av-status",
    actionStatus.statusText(status),
  );
  if (status && status.problems) cell.classList.add("av-problems");
  return cell;
}

/** "Given 1 · When 1 · Then 1": the scenario's Gherkin rows counted. */
function gherkinCell(entry) {
  const text = gherkinRows.countsText(entry.actionDef);
  return dom.element("span", "av-gherkin", text);
}

/** A scenario's description: its action def's doc ("" when none). */
function actionDescription(entry) {
  const definition = model.definition(entry.actionDef);
  return (definition && definition.doc) || "";
}

/** The row's description, shown when the mouse rests on it. */
function descriptionOfRow(row) {
  if (row.kind === GROUP) return groupPropertiesWindow.descriptionOf(row.node);
  return actionDescription(row.entry);
}

function indentOf(row) {
  return 8 + row.depth * 20;
}

function stepCount(entry) {
  const action = actions.sheetAction(entry.perform);
  if (!action) return "";
  return String(action.steps.length);
}

// ------------------------------------------------------------------ selection

function select(key) {
  selectedKey = key;
  markSelected();
  focusSelected();
}

function markSelected() {
  for (const element of svg.$("avTree").querySelectorAll(".av-row"))
    element.classList.toggle("cur", element.dataset.key === selectedKey);
}

function focusSelected() {
  const element = selectedElement() || firstRowElement();
  if (!element) return;
  selectedKey = element.dataset.key;
  markSelected();
  element.focus();
}

function selectedElement() {
  if (!selectedKey) return null;
  return svg
    .$("avTree")
    .querySelector(`[data-key="${CSS.escape(selectedKey)}"]`);
}

function firstRowElement() {
  return svg.$("avTree").querySelector(".av-row[data-key]");
}

function selectedRow() {
  return shown.rows.find((row) => row.key === selectedKey) || null;
}

function selectNeighbour(step) {
  const index = shown.rows.findIndex((row) => row.key === selectedKey);
  const next = shown.rows[index + step];
  if (next) select(next.key);
}

// ------------------------------------------------------------------ the keyboard

function takeKey(event) {
  const handler = handlerFor(event);
  if (!handler) return;
  event.preventDefault();
  handler(selectedRow());
}

function handlerFor(event) {
  if (event.altKey) return ALT_KEYS[event.key];
  if (event.ctrlKey && event.key === "Enter") return openRow;
  if (event.key === "Tab") return tabHandler(event);
  return PLAIN_KEYS[event.key];
}

function tabHandler(event) {
  if (event.shiftKey) return outOneLevel;
  return inOneLevel;
}

const ALT_KEYS = {
  ArrowUp: (row) => moveRow(row, -1),
  ArrowDown: (row) => moveRow(row, 1),
};

const PLAIN_KEYS = {
  ArrowUp: () => selectNeighbour(-1),
  ArrowDown: () => selectNeighbour(1),
  ArrowLeft: foldOrUp,
  ArrowRight: unfold,
  Enter: newGroup,
  F2: renameOrProperties,
  Delete: deleteRow,
};

// ------------------------------------------------------------------ folding

function toggleFold(row) {
  const key = groupKey(row.node.path);
  if (folded.has(key)) folded.delete(key);
  else folded.add(key);
  drawWindow();
  select(row.key);
}

/** ← folds an open group; on an action or a folded group, goes to its group. */
function foldOrUp(row) {
  if (!row) return;
  if (row.kind === GROUP && !isFolded(row.node)) {
    toggleFold(row);
    return;
  }
  const path = pathOfRow(row);
  const parentPath = row.kind === GROUP ? path.slice(0, -1) : path;
  if (parentPath.length) select(groupKey(parentPath));
}

function unfold(row) {
  if (row && row.kind === GROUP && isFolded(row.node)) toggleFold(row);
}

/** A group's path; for an action, the path of the group it is in. */
function pathOfRow(row) {
  if (row.kind === GROUP) return row.node.path;
  return row.group.path;
}

// ------------------------------------------------------------------ operations

/** Run an operation; on success select `key` (or what `result` names) and redraw. */
async function change(operation, args, keyOf) {
  const result = await store.applyOp(operation, {
    sheet: state.editor.sheet,
    ...args,
  });
  if (!result) return;
  if (keyOf) selectedKey = keyOf(result);
  drawWindow();
  focusSelected();
  tellTreeChange();
}

function openRow(row) {
  if (!row) return;
  if (row.kind === GROUP) {
    toggleFold(row);
    return;
  }
  closeActionsWindow();
  sequenceView.openSequence(row.entry.perform);
}

/** Enter, + Group: a new group after the selected one, or first in the selected action's group. */
function newGroup(row) {
  const name = dialogs.askReadableName("Name of the new group:", "");
  if (!name) return;
  const where = newGroupPlace(row);
  change(
    "add_action_group",
    { parent: where.parent, name, index: where.index },
    (result) => groupKey(result.data.group),
  );
}

function newGroupPlace(row) {
  if (!row) return { parent: [], index: shown.tree.groups.length };
  if (row.kind === ACTION) return { parent: row.group.path, index: 0 };
  const parent = row.node.path.slice(0, -1);
  return { parent, index: siblingIndex(row.node) + 1 };
}

/** A group's place among its parent's groups. */
function siblingIndex(group) {
  return parentOf(group).groups.indexOf(group);
}

function parentOf(group) {
  return actionTree.groupAt(shown.tree, group.path.slice(0, -1));
}

/** + Action: a new action the sheet performs, in the selected group. */
function newAction(row) {
  const name = dialogs.askReadableName(
    "Name of the new scenario (Software arms motors):",
    "",
  );
  if (!name) return;
  const group = row ? pathOfRow(row) : [];
  change("add_action", { name, group }, (result) =>
    actionKey(result.data.perform),
  );
}

function renameOrProperties(row) {
  if (!row) return;
  if (row.kind === ACTION) {
    actionProperties.openProperties(row.entry, shown.tree);
    return;
  }
  groupProperties(row);
}

async function groupProperties(row) {
  const changed = await groupPropertiesWindow.askGroupProperties(row.node);
  if (!changed) return;
  const args = { group: row.node.path, ...changed };
  change("set_action_group_properties", args, (result) =>
    groupKey(result.data.group),
  );
}

function deleteRow(row) {
  if (!row) return;
  if (row.kind === GROUP) deleteGroup(row);
  else deleteAction(row);
}

/** Delete on a group: it goes with everything under it (the user, 2026-12-12). */
function deleteGroup(row) {
  if (!confirm(deleteGroupQuestion(row.node))) return;
  change("delete_action_group", { group: row.node.path });
}

/** "Delete 1.1 External Indicators, its 4 groups and 8 scenarios?" */
function deleteGroupQuestion(node) {
  const groups = actionTree.allGroups(node).length;
  const scenarios = actionTree.allActions(node).length;
  const parts = [];
  if (groups) parts.push(counted(groups, "group"));
  if (scenarios) parts.push(counted(scenarios, "scenario"));
  const under = parts.length ? `, its ${parts.join(" and ")}` : "";
  return `Delete ${node.number} ${node.name}${under}? A scenario's action def stays if something else uses it.`;
}

function counted(count, noun) {
  return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

function deleteAction(row) {
  const question = `Delete ${row.entry.readable}? ${state.editor.sheet} no longer performs it; its action def goes too, unless something else uses it.`;
  if (!confirm(question)) return;
  if (sequenceView.openedAction() === row.entry.perform)
    sequenceView.closeAction();
  change("delete_action", { perform: row.entry.perform });
}

// ------------------------------------------------------------------ moving

/** Alt+↑↓: a group swaps with its neighbour; an action walks through the outline. */
function moveRow(row, step) {
  if (!row) return;
  if (row.kind === GROUP) moveGroup(row.node, step);
  else moveAction(row, step);
}

function moveGroup(group, step) {
  const index = siblingIndex(group) + step;
  if (index < 0 || index >= parentOf(group).groups.length) return;
  const parent = group.path.slice(0, -1);
  change("move_action_group", { group: group.path, parent, index }, (result) =>
    groupKey(result.data.group),
  );
}

/** The places an action can go, in the outline's order: {path, index}. */
function slotsFor(moving) {
  const slots = [];
  addSlots(slots, shown.tree, moving);
  return slots;
}

function addSlots(slots, node, moving) {
  const others = node.actions.filter(
    (entry) => entry !== moving && !entry.fixed,
  );
  for (let index = 0; index <= others.length; index += 1)
    slots.push({ path: node.path, index, before: others[index] || null });
  for (const group of node.groups) addSlots(slots, group, moving);
}

function moveAction(row, step) {
  if (refusedFixed(row)) return;
  const slots = slotsFor(row.entry);
  const here = slots.findIndex((slot) => isWhereItIs(slot, row));
  const target = slots[here + step];
  if (!target) return;
  fileAction(row.entry, target);
}

/** The slot the action is in now: in its group, just before the action after it. */
function isWhereItIs(slot, row) {
  if (!actionTree.samePath(slot.path, row.group.path)) return false;
  const placed = row.group.actions.filter((entry) => !entry.fixed);
  const after = placed[placed.indexOf(row.entry) + 1] || null;
  return slot.before === after;
}

function fileAction(entry, target) {
  folded.delete(groupKey(target.path));
  const args = {
    perform: entry.perform,
    group: target.path,
    index: target.index,
  };
  change("file_action", args, () => actionKey(entry.perform));
}

function refusedFixed(row) {
  if (!row.entry.fixed) return false;
  alert(
    `${row.entry.readable}: its action def is in another file, so it is filed there.`,
  );
  return true;
}

/** Tab: a group goes into the group above it; an action into the first group below it. */
function inOneLevel(row) {
  if (!row) return;
  if (row.kind === GROUP) groupIntoPrevious(row.node);
  else actionIntoFirstGroup(row);
}

function groupIntoPrevious(group) {
  const previous = parentOf(group).groups[siblingIndex(group) - 1];
  if (!previous) return;
  folded.delete(groupKey(previous.path));
  const args = { group: group.path, parent: previous.path };
  change("move_action_group", args, (result) => groupKey(result.data.group));
}

function actionIntoFirstGroup(row) {
  const first = row.group.groups[0];
  if (!first || refusedFixed(row)) return;
  fileAction(row.entry, { path: first.path, index: 0 });
}

/** Shift+Tab: out a level, just after the group it was in. */
function outOneLevel(row) {
  if (!row) return;
  if (row.kind === GROUP) groupOut(row.node);
  else actionOut(row);
}

function groupOut(group) {
  if (group.path.length < 2) return;
  const parent = parentOf(group);
  const args = {
    group: group.path,
    parent: parent.path.slice(0, -1),
    index: siblingIndex(parent) + 1,
  };
  change("move_action_group", args, (result) => groupKey(result.data.group));
}

function actionOut(row) {
  if (!row.group.path.length || refusedFixed(row)) return;
  fileAction(row.entry, { path: row.group.path.slice(0, -1), index: null });
}

// ------------------------------------------------------------------ the menus

function rowMenu(event, row) {
  event.preventDefault();
  select(row.key);
  const entries = row.kind === GROUP ? groupMenu(row) : actionMenu(row);
  menus.menu(event.clientX, event.clientY, entries);
}

function actionMenu(row) {
  return [
    { head: row.entry.readable },
    { label: "Open (Ctrl+Enter)", act: () => openRow(row) },
    { label: "Properties… (F2)", act: () => renameOrProperties(row) },
    { label: "Move to group", submenu: () => moveToEntries(row) },
    { label: "Delete (Delete)", act: () => deleteRow(row) },
  ];
}

function moveToEntries(row) {
  const entries = [{ label: "(not grouped)", act: () => fileTo(row, []) }];
  for (const group of actionTree.allGroups(shown.tree))
    entries.push({
      label: `${"  ".repeat(group.depth - 1)}${group.number} ${group.name}`,
      act: () => fileTo(row, group.path),
    });
  return entries;
}

function fileTo(row, path) {
  if (refusedFixed(row)) return;
  fileAction(row.entry, { path, index: null });
}

function groupMenu(row) {
  return [
    { head: `${row.node.number} ${row.node.name}` },
    { label: "New group after it (Enter)", act: () => newGroup(row) },
    { label: "New scenario in it", act: () => newAction(row) },
    { label: "Properties… (F2)", act: () => groupProperties(row) },
    { label: "Delete group (Delete)", act: () => deleteRow(row) },
  ];
}

// ------------------------------------------------------------------ dragging

/** The row being dragged. */
let dragged = null;

function addDragging(element, row) {
  element.draggable = true;
  element.ondragstart = () => {
    dragged = row;
  };
  element.ondragover = (event) => {
    if (canDrop(row)) event.preventDefault();
  };
  element.ondrop = (event) => {
    event.preventDefault();
    dropOn(row);
  };
}

function canDrop(target) {
  if (!dragged || dragged === target) return false;
  return dragged.kind === ACTION || target.kind === GROUP;
}

/** On a group: into it, last. An action on an action: just before it. */
function dropOn(target) {
  const moving = dragged;
  dragged = null;
  if (!moving || !canDrop(target)) return;
  if (moving.kind === GROUP) dropGroup(moving.node, target.node);
  else dropAction(moving, target);
}

function dropGroup(group, into) {
  const args = { group: group.path, parent: into.path };
  change("move_action_group", args, (result) => groupKey(result.data.group));
}

function dropAction(moving, target) {
  if (refusedFixed(moving)) return;
  if (target.kind === GROUP) {
    fileAction(moving.entry, { path: target.node.path, index: null });
    return;
  }
  const placed = target.group.actions.filter(
    (entry) => entry !== moving.entry && !entry.fixed,
  );
  const index = placed.indexOf(target.entry);
  fileAction(moving.entry, { path: target.group.path, index });
}
