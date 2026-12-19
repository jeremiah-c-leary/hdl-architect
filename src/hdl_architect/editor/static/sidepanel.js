// HA 2: the side panel: the sheets as a tree, each sheet under the sheets
// that have it as a part (the process outline, slice 1, 2026-12-19). A
// branch folds at its ▾, and the whole section at its heading. Library
// parts are added from the sheet's right-click menu, and port defs live in
// the Package window.
import * as interaction from "./interaction.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const INDENT_PER_LEVEL = 14;

/** The folded branches, by their path from a root ("Top/Fpga"). */
const foldedPaths = new Set();

/** Redraw the side panel. */
export function renderSide() {
  const list = svg.$("sheets");
  list.innerHTML = "";
  for (const root of rootSheets()) appendBranch(list, { name: root, path: [] });
}

/** Make a section heading fold its section: "▾ Sheets" / "▸ Sheets". */
export function makeFoldable(heading, body) {
  const marker = document.createElement("span");
  marker.className = "fold-marker";
  heading.prepend(marker);
  heading.classList.add("foldable");
  heading.onclick = () => {
    body.hidden = !body.hidden;
    markFold(marker, body);
  };
  markFold(marker, body);
}

function markFold(marker, body) {
  marker.textContent = body.hidden ? "▸ " : "▾ ";
}

// ------------------------------------------------------------------ the tree

/**
 * The sheets no other sheet has as a part, in alphabetical order; then any
 * sheet no root reaches (sheets that have each other as parts), so none is
 * lost.
 */
export function rootSheets() {
  const used = new Set(model.sheetNames().flatMap(childSheets));
  const roots = model.sheetNames().filter((name) => !used.has(name));
  const reached = reachableFrom(roots);
  const unreached = model.sheetNames().filter((name) => !reached.has(name));
  return [...roots, ...unreached];
}

/** Every sheet in the branches of these sheets, themselves included. */
function reachableFrom(sheets) {
  const reached = new Set();
  const waiting = [...sheets];
  while (waiting.length) {
    const name = waiting.pop();
    if (reached.has(name)) continue;
    reached.add(name);
    waiting.push(...childSheets(name));
  }
  return reached;
}

/** The sheets a sheet has as parts, in part order, each once. */
export function childSheets(sheetName) {
  const types = model
    .partsOf(sheetName)
    .map((part) => model.partType(sheetName, part.name));
  const sheets = types.filter((type) => type && model.isSheet(type));
  return [...new Set(sheets)];
}

/** A sheet's row, then (unless folded) its children's branches. */
function appendBranch(list, branch) {
  list.appendChild(treeRow(branch));
  if (foldedPaths.has(pathKey(branch))) return;
  const path = [...branch.path, branch.name];
  for (const child of childSheets(branch.name))
    if (!path.includes(child)) appendBranch(list, { name: child, path });
}

function pathKey(branch) {
  return [...branch.path, branch.name].join("/");
}

function treeRow(branch) {
  const row = document.createElement("div");
  row.className = "tree-row";
  row.dataset.sheet = branch.name;
  row.style.paddingLeft = `${branch.path.length * INDENT_PER_LEVEL}px`;
  row.append(foldToggle(branch), sheetItem(branch.name));
  return row;
}

/** ▾ or ▸ for a sheet with sheets inside; an empty space for a leaf. */
function foldToggle(branch) {
  const toggle = document.createElement("span");
  toggle.className = "twisty";
  if (!childSheets(branch.name).length) return toggle;
  const key = pathKey(branch);
  toggle.textContent = foldedPaths.has(key) ? "▸" : "▾";
  toggle.title = "Fold or unfold";
  toggle.onclick = () => toggleFold(key);
  return toggle;
}

function toggleFold(key) {
  if (foldedPaths.has(key)) foldedPaths.delete(key);
  else foldedPaths.add(key);
  renderSide();
}

function sheetItem(sheetName) {
  const item = document.createElement("div");
  item.className = "item";
  item.textContent = sheetName;
  item.title = sheetName;
  item.style.borderLeftColor = kindColor(model.kindOf(sheetName));
  if (sheetName === state.editor.sheet) item.classList.add("cur");
  item.onclick = () => interaction.openSheet(sheetName);
  return item;
}

/** A kind's colour, or transparent for a def without a kind. */
function kindColor(kind) {
  return state.KIND_COLORS[kind] || "transparent";
}
