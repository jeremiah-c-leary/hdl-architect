// HA 2: the Items tab of the part def window (partactionswindow.js), the
// first tab (the user, 2026-11-29: "an item tab to the left of Ports and
// that is where the item will be defined"): the item defs [item def] this
// part def's ports carry and its actions use, then the design's others;
// + Item def makes one. The library's are listed but not edited.
//
//   Item def       Description               Carried by
//   TimeStamp      time since power-up       TimeStampSource
//   RegisterWrite  (library)                 Axi4LiteSubordinate, ...
//
// Ports come next: there a port's interface is given items by picking an
// item def and a direction (partportstab.js).
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

const HEADINGS = ["", "Item def", "Description", "Carried by", "To do", ""];

/** The item defs the part def uses, then the design's others: [{name, doc, inLibrary, carriedBy, problems}]. */
export function itemRows(defName) {
  const used = usedItemDefs(defName);
  const others = designItemDefs().filter((name) => !used.includes(name));
  return [...used, ...others].map(itemRow);
}

/** How many item defs have something to fix. */
export function problemCount(defName) {
  return itemRows(defName).filter((row) => row.problems.length).length;
}

/** The item defs of the part def's ports' items and its actions' items. */
function usedItemDefs(defName) {
  const ports = model.portsOfDef(defName).flatMap(carriedItems);
  const actions = (model.partDef(defName).performs || []).flatMap(actionItems);
  const names = [...ports, ...actions]
    .map((item) => model.unqualifiedName(item.type))
    .filter(Boolean);
  return [...new Set(names)];
}

function carriedItems(port) {
  return port.type ? portItems.portItems(port) : [];
}

function actionItems(perform) {
  const definition = model.definition(model.unqualifiedName(perform.type));
  return (definition && definition.parameters) || [];
}

function designItemDefs() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "itemDefs"),
    )
    .map((definition) => definition.name);
}

function itemRow(name) {
  const definition = model.definition(name) || {};
  const inLibrary = isLibraryItemDef(name);
  const carriedBy = interfacesCarrying(name);
  const problems =
    inLibrary || carriedBy.length || isUsedByAnAction(name)
      ? []
      : ["nothing carries it yet: pick it for a port on Ports"];
  return { name, doc: definition.doc || "", inLibrary, carriedBy, problems };
}

function isLibraryItemDef(name) {
  const sysmlPackage = model.packageOf(name);
  return Boolean(sysmlPackage) && model.isLibraryPackage(sysmlPackage);
}

/** The interfaces (driving roles) that declare an item of this item def. */
function interfacesCarrying(itemDef) {
  return model
    .allSysmlPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "portDefs"),
    )
    .filter((definition) =>
      (definition.items || []).some(
        (item) => model.unqualifiedName(item.type) === itemDef,
      ),
    )
    .map((definition) => definition.name);
}

function isUsedByAnAction(itemDef) {
  return model
    .actionDefNames()
    .some((name) =>
      (model.definition(name).parameters || []).some(
        (item) => model.unqualifiedName(item.type) === itemDef,
      ),
    );
}

// ------------------------------------------------------------------ the table

/** The Items tab's table. */
export function itemsTable(defName) {
  const holder = dom.element("div");
  holder.append(tableOrNote(itemRows(defName)), addItemDefButton());
  return holder;
}

function tableOrNote(rows) {
  if (!rows.length)
    return dom.element(
      "div",
      "hint-s pa-empty",
      "No item defs yet: + Item def makes one.",
    );
  const table = dom.element("table", "pk-table pa-items-table");
  table.append(tableHead());
  const body = dom.element("tbody");
  for (const row of rows) body.append(tableRow(row));
  table.append(body);
  return table;
}

function tableHead() {
  const head = dom.element("thead");
  const row = dom.element("tr");
  for (const text of HEADINGS) row.append(dom.element("th", "", text));
  head.append(row);
  return head;
}

function tableRow(row) {
  const made = dom.element("tr", rowClass(row));
  made.dataset.itemDef = row.name;
  made.append(dom.element("td", "pk-mark", row.problems.length ? "⚠" : ""));
  made.append(dom.element("td", "", row.name));
  made.append(dom.element("td", "", row.inLibrary ? "(library)" : row.doc));
  made.append(dom.element("td", "", row.carriedBy.join(", ")));
  made.append(dom.element("td", "pk-problems", row.problems.join("; ")));
  const action = dom.element("td");
  if (!row.inLibrary) action.append(deleteButton(row));
  made.append(action);
  return made;
}

function deleteButton(row) {
  return dom.button("✕", `Delete the item def ${row.name}`, () =>
    deleteItemDef(row),
  );
}

/** Delete it; refused (and said why) while something is typed by it. */
function deleteItemDef(row) {
  if (!confirm(`Delete the item def ${row.name}?`)) return;
  store.applyOp("delete_item_def", { name: row.name });
}

function addItemDefButton() {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Item def",
    "A new item def: something that travels across ports",
    () => newItemDef(),
  );
  button.id = "paAddItemDef";
  holder.append(button);
  return holder;
}

function rowClass(row) {
  if (row.problems.length) return "pk-row pk-todo";
  if (row.inLibrary) return "pk-row pa-library";
  return "pk-row";
}

// ------------------------------------------------------------------ + Item def

/** + Item def: its name and a description; made with the design's interfaces. */
export async function newItemDef() {
  const fields = {
    name: dom.input("e.g. TimeStamp", ""),
    doc: dom.input("e.g. time since power-up, 64 bits", ""),
  };
  const pressed = await formDialog.askInDialog(itemDefDialog(fields));
  if (pressed !== "ok") return null;
  const args = { top: topSheet(), name: fields.name.value.trim() };
  if (fields.doc.value.trim()) args.doc = fields.doc.value.trim();
  return store.applyOp("add_item_def", args);
}

function itemDefDialog(fields) {
  return {
    title: "New item def",
    hint: "Something that travels across a port. Port defs pick it next.",
    body: [
      formDialog.labelled("Item def", fields.name),
      formDialog.labelled("Description", fields.doc),
    ],
    canSave: () => canSaveName(fields.name.value.trim()),
    focus: fields.name,
    okText: "OK",
    className: "pa-dialog",
  };
}

function canSaveName(name) {
  return state.NAME_RE.test(name) && !model.isDefined(name);
}

/** The design's top (its interfaces package is named after it). */
function topSheet() {
  return model.fpgaSheet() || model.sheetNames()[0];
}
