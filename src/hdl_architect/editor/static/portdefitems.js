// HA 2: a port def's Items table on the part def window's Port defs tab
// (partportdefstab.js): each item it carries, from the role's side
// (a mirror's in and out swapped), edited in place: direction, name, item
// def. + Item adds a row: its item def picked saves it, named after it
// (TimeStamp: timeStamp). The items it gets from its family are shown,
// greyed, and changed on the family. One operation per change
// (set_interface_items), one undo step.
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as store from "./store.js";

const SWAP = { in: "out", out: "in", inout: "inout" };
const DIRECTIONS = [
  ["out", "out"],
  ["in", "in"],
];
const HEADINGS = ["Direction", "Item", "Item def", ""];

/** Rows added with + Item, not saved until their item def is picked: port def -> [direction]. */
const drafts = new Map();

export function clearDrafts() {
  drafts.clear();
}

/** The items the interface declares itself, from this role's side. */
export function ownItems(group) {
  const items = (group.driver && group.driver.items) || [];
  if (!group.isMirror) return items;
  return items.map((item) => ({ ...item, direction: SWAP[item.direction] }));
}

/** The items it carries from its family (not changed here). */
function familyItems(group) {
  const own = new Set(ownItems(group).map((item) => item.name));
  return portItems
    .interfaceItems(group.name)
    .filter((item) => !own.has(item.name));
}

/** The Items table of a port def; `redraw` after a change made only here. */
export function itemsTable(group, redraw) {
  const table = dom.element("table", "pa-table pd-items");
  table.append(headOf());
  const body = dom.element("tbody");
  ownItems(group).forEach((item, index) =>
    body.append(itemRow(group, item, index)),
  );
  for (const item of familyItems(group)) body.append(familyRow(item, group));
  for (const draft of drafts.get(group.name) || [])
    body.append(draftRow(group, draft, redraw));
  table.append(body);
  return table;
}

function headOf() {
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

// ------------------------------------------------------------------ rows

/** An item it declares: each field saves on change. */
function itemRow(group, item, index) {
  const row = dom.element("tr", "pa-row");
  row.dataset.item = item.name;
  const direction = dom.picker(DIRECTIONS, item.direction);
  direction.onchange = () =>
    changeItem(group, index, { direction: direction.value });
  const name = dom.input("e.g. timeStamp", item.name);
  name.onchange = () => changeItem(group, index, { name: name.value.trim() });
  const itemDef = itemDefPicker(model.typeKey(item));
  itemDef.onchange = () => changeItem(group, index, { type: itemDef.value });
  row.append(cell(direction), cell(name), cell(itemDef));
  row.append(cell(removeButton(group, item)));
  if (!item.type) row.classList.add("pk-todo");
  return row;
}

function familyRow(item, group) {
  const row = dom.element("tr", "pa-row pa-library");
  const family = (group.driver.specializes || []).map((general) =>
    model.keyFor(general),
  );
  row.append(dom.element("td", "", item.direction));
  row.append(dom.element("td", "", item.name));
  row.append(dom.element("td", "", model.typeKey(item)));
  row.append(dom.element("td", "pa-type", `(from ${family.join(", ")})`));
  return row;
}

/** + Item's row: the direction, then the item def, which saves it. */
function draftRow(group, draft, redraw) {
  const row = dom.element("tr", "pa-row pa-draft");
  const direction = dom.picker(DIRECTIONS, draft.direction);
  direction.dataset.role = `${group.name}|newDirection`;
  direction.onchange = () => {
    draft.direction = direction.value;
  };
  const itemDef = itemDefPicker("");
  itemDef.dataset.role = `${group.name}|newItemDef`;
  itemDef.onchange = () => addItem(group, draft, itemDef.value);
  row.append(
    cell(direction),
    dom.element("td", "pa-type", "(named after its item def)"),
  );
  row.append(cell(itemDef), cell(discardButton(group, draft, redraw)));
  return row;
}

function discardButton(group, draft, redraw) {
  return dom.button("✕", "Discard this row", () => {
    discardDraft(group, draft);
    redraw();
  });
}

/** The design's item defs, then the library's. */
function itemDefPicker(current) {
  const names = model.itemDefNames();
  const library = names.filter((name) =>
    model.isLibraryPackage(model.packageOf(name)),
  );
  const design = names.filter((name) => !library.includes(name));
  return dom.groupedPicker(
    [
      { label: "This design", names: design },
      { label: "Library", names: library },
    ],
    current,
  );
}

function removeButton(group, item) {
  return dom.button("✕", `${group.name} no longer carries ${item.name}`, () =>
    save(
      group,
      ownItems(group).filter((own) => own.name !== item.name),
    ),
  );
}

// ------------------------------------------------------------------ changes

/** + Item: a row to fill; focus on its direction. */
export function addDraft(group) {
  const list = drafts.get(group.name) || [];
  const draft = { direction: "out" };
  list.push(draft);
  drafts.set(group.name, list);
  return `${group.name}|newDirection`;
}

function discardDraft(group, draft) {
  const list = drafts.get(group.name) || [];
  list.splice(list.indexOf(draft), 1);
}

function changeItem(group, index, change) {
  const items = ownItems(group).map((item, position) =>
    position === index ? { ...item, ...change } : item,
  );
  save(group, items);
}

function addItem(group, draft, itemDef) {
  if (!itemDef) return;
  discardDraft(group, draft);
  const items = [...ownItems(group), newItem(group, itemDef, draft.direction)];
  save(group, items);
}

/** {name: timeStamp, direction, type: TimeStamp}; the name made unique. */
function newItem(group, itemDef, direction) {
  const taken = new Set(
    portItems.interfaceItems(group.name).map((item) => item.name),
  );
  const bare = model.unqualifiedName(itemDef);
  const base = bare.charAt(0).toLowerCase() + bare.slice(1);
  let name = base;
  for (let number = 2; taken.has(name); number += 1) name = `${base}${number}`;
  return { name, direction, type: itemDef };
}

/** One operation, from this role's side (the core swaps a mirror's). */
function save(group, items) {
  const cleaned = items.map((item) => {
    const kept = { name: item.name, direction: item.direction };
    if (item.type) kept.type = model.typeKey(item);
    return kept;
  });
  store.applyOp("set_interface_items", { def: group.name, items: cleaned });
}
