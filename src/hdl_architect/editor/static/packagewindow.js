// HA 2: the Package window (the top bar's Package; the user, 2026-11-29,
// made a tree 2026-12-05): every definition, where it is, in a tree on the
// left (packagetree.js); the one selected on the right (packagedetail.js),
// with what can be done to it, Move to… among them.
//
//   Package     [Problems only ☐] [Unused only ☐] Filter [   ]      [Close]
//   ▼ Library (ships with HA)        │ TimeStamp
//   ▼ IP                             │ item def · Design · DroneControlFPGAInterfaces
//   ▼ Design: DroneControlFPGA       │ Used by …
//     ▼ DroneControlFPGAInterfaces ⚠1│ ⚠ used by an IP: …
//       ▼ item defs ⚠1               │ [Move to…] [Rename…] [Delete]
//   ⚠     TimeStamp                  │
//
// It opens on the first definition with something to fix. The tree only
// selects (click, or ↑↓; ←→ close and open); nothing moves by dragging.
// The window redraws after every change.
import * as dom from "./dom.js";
import * as checks from "./packagechecks.js";
import * as detail from "./packagedetail.js";
import * as tree from "./packagetree.js";
import * as standards from "./standards.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const view = {
  report: null,
  rows: new Map(),
  nodes: [],
  closed: new Set(["level:Library"]),
  selected: null,
  problemsOnly: false,
  unusedOnly: false,
  filter: "",
};

// ------------------------------------------------------------------ open and close

/** Open the window on the first definition with something to fix. */
export function openPackageWindow() {
  return openOn(null);
}

/** Open the window on one definition (its qualified name): a part's
 * [Edit part def…] (the user, 2026-12-06). */
export function openPackageWindowOn(qualified) {
  return openOn(qualified);
}

async function openOn(qualified) {
  svg.$("packageView").hidden = false;
  drawTools();
  await refresh();
  view.selected = qualified || firstToFix() || view.selected;
  openUpTo(view.selected);
  drawWindow();
  focusSelected();
}

export function closePackageWindow() {
  svg.$("packageView").hidden = true;
  clearRefusal();
}

function isOpen() {
  return !svg.$("packageView").hidden;
}

svg.$("packageBtn").onclick = () => openPackageWindow();
svg.$("pkClose").onclick = closePackageWindow;
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !isOpen()) return;
  if (document.querySelector("dialog[open]")) return;
  if (!svg.$("partActionsView").hidden || event.defaultPrevented) return;
  closePackageWindow();
});
window.addEventListener(state.MODEL_SAVED_EVENT, redrawIfOpen);
window.addEventListener(state.OP_REFUSED_EVENT, (event) =>
  showRefusal(event.detail),
);

/** A refusal, in the window (the main window's hint line is behind it);
 * the next change that goes through takes it away. */
function showRefusal(message) {
  if (!isOpen()) return;
  const line = svg.$("pkMessage");
  line.textContent = `Not done: ${message}`;
  line.hidden = false;
}

function clearRefusal() {
  svg.$("pkMessage").hidden = true;
}

async function redrawIfOpen() {
  if (!isOpen()) return;
  clearRefusal();
  await refresh();
  drawWindow();
  if (isUncovered()) focusSelected();
}

/** No part def window over it: then the keyboard is the Package window's (a save must not take it from the window on top). */
function isUncovered() {
  return svg.$("partActionsView").hidden;
}

// ------------------------------------------------------------------ the data

/** Ask the server where everything is; join the old tabs' to-dos. */
async function refresh() {
  const answer = await fetch("/api/definitions");
  view.report = await answer.json();
  view.rows = tree.rowsByQualified(view.report, todoRows());
  tree.attachOwned(view.rows);
  view.nodes = tree.buildTree(view.report, view.rows);
}

/** The old tabs' rows, by qualified name. */
function todoRows() {
  const all = Object.values(checks.packageRows()).flat();
  return new Map(all.map((row) => [row.qualified, row]));
}

function firstToFix() {
  const found = tree
    .definitionsInOrder(view.nodes)
    .find((node) => node.row.problems.length);
  return found ? found.row.qualified : null;
}

/** Open the folders above a definition. */
function openUpTo(qualified) {
  const path = qualified && tree.pathTo(view.nodes, `def:${qualified}`);
  for (const id of path || []) view.closed.delete(id);
}

// ------------------------------------------------------------------ the toolbar

function drawTools() {
  const holder = svg.$("pkTools");
  if (holder.childElementCount) return;
  const filter = dom.input("a name, or part of one", "");
  filter.id = "pkFilter";
  filter.oninput = () => setFilter(filter.value);
  holder.append(
    toolCheckbox("pkProblemsOnly", "Problems only", "problemsOnly"),
    toolCheckbox("pkUnusedOnly", "Unused only", "unusedOnly"),
    dom.element("span", "pk-tool", "Filter "),
    filter,
  );
}

/** A checkbox that sets view[setting] and redraws. */
function toolCheckbox(id, text, setting) {
  const box = dom.element("input");
  box.type = "checkbox";
  box.id = id;
  box.onchange = () => {
    view[setting] = box.checked;
    drawWindow();
  };
  const label = dom.element("label", "pk-tool");
  label.append(box, document.createTextNode(` ${text}`));
  return label;
}

function setFilter(text) {
  view.filter = text.trim().toLowerCase();
  drawWindow();
}

// ------------------------------------------------------------------ the tree

function drawWindow() {
  drawTree();
  drawDetail();
}

function drawTree() {
  const holder = svg.$("pkTree");
  holder.innerHTML = "";
  for (const [node, depth] of visibleRows())
    holder.append(treeRow(node, depth));
}

/** [node, depth] for each row shown: filtered, closed folders folded. */
function visibleRows() {
  const shown = view.nodes.map(shownLevel).filter(Boolean);
  return flatten(shown, 0);
}

/** A level as filtered; an empty one still shown, unless filtering. */
function shownLevel(node) {
  const kept = tree.filtered(node, matches);
  if (kept || isFiltering()) return kept;
  return { ...node, children: [] };
}

function flatten(nodes, depth) {
  return nodes.flatMap((node) => [
    [node, depth],
    ...(isOpenNode(node) ? flatten(node.children, depth + 1) : []),
  ]);
}

function isOpenNode(node) {
  return isFiltering() || !view.closed.has(node.id);
}

function isFiltering() {
  return view.problemsOnly || view.unusedOnly || Boolean(view.filter);
}

/** Whether a definition's row is shown; null: an action row, shown unless filtering. */
function matches(row) {
  if (!row) return !isFiltering();
  return matchesDefinition(row);
}

function matchesDefinition(row) {
  if (view.problemsOnly && !row.problems.length) return false;
  if (view.unusedOnly && !row.unused) return false;
  return !view.filter || row.name.toLowerCase().includes(view.filter);
}

function treeRow(node, depth) {
  const row = dom.element("button", `pk-node pk-${node.type}`);
  row.dataset.id = node.id;
  row.style.paddingLeft = `${8 + depth * 16}px`;
  row.textContent = rowText(node);
  if (node.row && node.row.qualified === view.selected)
    row.classList.add("pk-selected");
  row.onclick = () => pressRow(node);
  row.onfocus = () => focusRow(node);
  row.onkeydown = (event) => treeKey(event, node);
  return row;
}

/** "▼ item defs   ⚠1", "⚠ TimeStamp", "▷ Shared   not set up yet". */
function rowText(node) {
  if (node.action) return node.label;
  if (node.row) return `${node.row.problems.length ? "⚠ " : ""}${node.label}`;
  const count = tree.problemCount(node);
  const tail = [node.note, count ? `⚠${count}` : ""].filter(Boolean);
  const after = tail.length ? `   ${tail.join("  ")}` : "";
  return `${foldMark(node)}${node.label}${after}`;
}

function foldMark(node) {
  if (!node.children.length) return "▷ ";
  return isOpenNode(node) ? "▼ " : "▶ ";
}

function pressRow(node) {
  if (node.action) newStandard();
  else if (node.row) select(node.row.qualified);
  else toggle(node);
}

/** [New standard…]: its window; the new standard is then selected. */
async function newStandard() {
  const qualified = await standards.askNewStandard();
  if (qualified) selectAfterChange(qualified);
  await refresh();
  drawWindow();
  focusSelected();
}

function focusRow(node) {
  if (node.row && node.row.qualified !== view.selected)
    select(node.row.qualified);
}

function select(qualified) {
  view.selected = qualified;
  for (const row of svg.$("pkTree").querySelectorAll(".pk-node"))
    row.classList.toggle("pk-selected", row.dataset.id === `def:${qualified}`);
  drawDetail();
}

function toggle(node) {
  if (view.closed.has(node.id)) view.closed.delete(node.id);
  else view.closed.add(node.id);
  drawTree();
  focusId(node.id);
}

// ------------------------------------------------------------------ keys in the tree

const TREE_KEYS = {
  ArrowDown: (node) => focusNext(node, 1),
  ArrowUp: (node) => focusNext(node, -1),
  ArrowLeft: (node) => closeFolder(node),
  ArrowRight: (node) => openFolder(node),
};

function treeKey(event, node) {
  const act = TREE_KEYS[event.key];
  if (!act) return;
  event.preventDefault();
  act(node);
}

function focusNext(node, step) {
  const rows = [...svg.$("pkTree").querySelectorAll(".pk-node")];
  const index = rows.findIndex((row) => row.dataset.id === node.id);
  const next = rows[index + step];
  if (next) next.focus();
}

function closeFolder(node) {
  if (isFolder(node) && !view.closed.has(node.id)) toggle(node);
}

function openFolder(node) {
  if (isFolder(node) && view.closed.has(node.id)) toggle(node);
}

function isFolder(node) {
  return !node.row && node.children.length > 0;
}

function focusId(id) {
  const row = svg.$("pkTree").querySelector(`[data-id="${CSS.escape(id)}"]`);
  if (row) row.focus();
}

function focusSelected() {
  if (view.selected) focusId(`def:${view.selected}`);
  else focusId(view.nodes[0].id);
}

// ------------------------------------------------------------------ the detail pane

function drawDetail() {
  const holder = svg.$("pkDetail");
  holder.innerHTML = "";
  const row = view.rows.get(view.selected);
  if (!row) {
    holder.append(dom.element("div", "hint-s", "Select a definition."));
    return;
  }
  holder.append(detail.detailPane(row, detailContext()));
}

function detailContext() {
  return { report: view.report, selectAfter: selectAfterChange };
}

/** After a rename or a move: select the definition by its new name. */
function selectAfterChange(qualified) {
  view.selected = qualified;
  openUpTo(qualified);
}
