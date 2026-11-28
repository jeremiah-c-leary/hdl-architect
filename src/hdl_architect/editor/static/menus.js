// HA 2: the context menu: one at a time, shown where the user clicked.
// Each menu's entries are made where it is used (partmenu.js, portmenu.js,
// sheetmenus.js, the actions table, ...). An entry is one of:
// - {label, act, danger?, note?}: a choice; a click hides the menu and does
//   `act`; `note` is a second, quieter line under it;
// - {head}: a heading;
// - {sep: true}: a line between groups;
// - {label, submenu}: opens a further menu beside it (on hover or click);
//   `submenu` is a function that returns its entries;
// - null: nothing (a choice that does not apply here).
import * as svg from "./svg.js";

/** Room kept between the menu and the window's edges, in pixels. */
const MARGIN = 8;

/** The open submenus, outermost first (the menu itself is level 0). */
const submenus = [];

/** Show `entries` at (left, top), kept inside the window. */
export function menu(left, top, entries) {
  closeSubmenusFrom(1);
  const box = svg.$("menu");
  fillBox(box, entries, 0);
  box.hidden = false;
  placeInWindow(box, { left, top });
}

export function hideMenu() {
  closeSubmenusFrom(1);
  svg.$("menu").hidden = true;
}

/** True if `target` is in the menu or one of its submenus. */
export function isInMenu(target) {
  if (svg.$("menu").contains(target)) return true;
  return submenus.some((box) => box.contains(target));
}

function fillBox(box, entries, level) {
  box.innerHTML = "";
  for (const entry of entries) {
    if (entry) box.appendChild(entryRow(entry, level));
  }
}

function entryRow(entry, level) {
  const row = document.createElement("div");
  if (entry.sep) row.className = "sep";
  else if (entry.head) headingRow(row, entry.head);
  else if (entry.submenu) submenuRow(row, entry, level);
  else choiceRow(row, entry, level);
  return row;
}

// ------------------------------------------------------------------ submenus

/** A row that opens a further menu beside it, on hover or on a click. */
function submenuRow(row, entry, level) {
  row.className = "mi sub";
  row.textContent = entry.label;
  row.append(subArrow());
  const open = () => openSubmenu(row, entry.submenu(), level + 1);
  row.onmouseenter = open;
  row.onclick = (event) => {
    event.stopPropagation();
    open();
  };
}

function subArrow() {
  const arrow = document.createElement("span");
  arrow.className = "sub-arrow";
  arrow.textContent = "▸";
  return arrow;
}

function openSubmenu(row, entries, level) {
  closeSubmenusFrom(level);
  const box = document.createElement("div");
  box.className = "menu-box";
  fillBox(box, entries, level);
  document.body.append(box);
  submenus.push(box);
  const place = row.getBoundingClientRect();
  placeInWindow(box, { left: place.right - 2, top: place.top - 4 });
}

/** Close the submenus at `level` and deeper (level 1 is the first). */
function closeSubmenusFrom(level) {
  while (submenus.length >= level) submenus.pop().remove();
}

function headingRow(row, text) {
  row.className = "hd";
  row.textContent = text;
}

// The click stops here: `act` may open the next menu (Kind…, Set
// interface…), and the page hides menus on a click that reaches it.
function choiceRow(row, entry, level) {
  row.className = entry.danger ? "mi danger" : "mi";
  row.textContent = entry.label;
  if (entry.note) row.append(noteLine(entry.note));
  row.onmouseenter = () => closeSubmenusFrom(level + 1);
  row.onclick = (event) => {
    event.stopPropagation();
    hideMenu();
    entry.act();
  };
}

/** A second, quieter line under a choice: what it is (a port def's doc). */
function noteLine(text) {
  const note = document.createElement("div");
  note.className = "mi-note";
  note.textContent = text;
  return note;
}

/** At the place asked for, moved in if it would stick out of the window. */
function placeInWindow(box, place) {
  const size = box.getBoundingClientRect();
  const left = Math.min(place.left, innerWidth - size.width - MARGIN);
  const top = Math.min(place.top, innerHeight - size.height - MARGIN);
  box.style.left = `${left}px`;
  box.style.top = `${top}px`;
  box.style.maxHeight = `${innerHeight - 2 * MARGIN}px`;
  box.style.overflow = "auto";
}
