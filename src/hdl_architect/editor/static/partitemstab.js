// HA 2: the Items tab of the part def window (partactionswindow.js), the
// first tab (the user, 2026-11-29: "an item tab to the left of Ports and
// that is where the item will be defined"): the design's own item defs
// [item def] this part def's ports carry and its actions use, and the
// design's that nothing uses yet (a new one, assumed for this part). Not
// the library's (changed in the library), nor other parts' (the Package
// window lists them all: the user, 2026-11-30).
//
//   Item def       Description
//   TimeStamp      [timestamp used to mark samples ...]         [✕]
//   [+ Item def]
//
// Port defs come next: there a port def is given items by picking a
// direction and an item def (portdefitems.js).
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

const HEADINGS = ["", "Item def", "Description", "To do", ""];

/** The design's item defs the part def uses, then the design's unused ones: [{name, doc, problems}]. */
export function itemRows(defName) {
  const used = usedItemDefs(defName).filter((name) => !isLibraryItemDef(name));
  const unused = designItemDefs().filter(
    (name) => !used.includes(name) && isUnused(name),
  );
  return [...used, ...unused].map(itemRow);
}

function isUnused(name) {
  return !interfacesCarrying(name).length && !isUsedByAnAction(name);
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
    .map((item) => model.typeKey(item))
    .filter(Boolean);
  return [...new Set(names)];
}

function carriedItems(port) {
  return port.type ? portItems.portItems(port) : [];
}

function actionItems(perform) {
  const definition = model.definition(model.typeKey(perform));
  return (definition && definition.parameters) || [];
}

function designItemDefs() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "itemDefs"),
    )
    .map((definition) => model.keyOf(definition));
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
      (definition.items || []).some((item) => model.typeKey(item) === itemDef),
    )
    .map((definition) => definition.name);
}

function isUsedByAnAction(itemDef) {
  return model
    .actionDefNames()
    .some((name) =>
      (model.definition(name).parameters || []).some(
        (item) => model.typeKey(item) === itemDef,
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
  const description = dom.element("td");
  description.append(descriptionField(row));
  made.append(description);
  made.append(dom.element("td", "pk-problems", row.problems.join("; ")));
  const action = dom.element("td");
  action.append(renameButton(row), deleteButton(row));
  made.append(action);
  return made;
}

/** Its description, saved on change. */
function descriptionField(row) {
  const field = dom.input("what it is, in one line", row.doc);
  field.className = "pd-description";
  field.onchange = () =>
    store.applyOp("set_doc", {
      def: model.qualifiedNameOf(row.name),
      text: field.value,
    });
  return field;
}

/** Rename…: the item def and everything typed by it follow (a misspelling fixed, a bid's quick name made right). */
function renameButton(row) {
  return dom.button("Rename…", `Rename the item def ${row.name}`, () =>
    renameItemDef(row),
  );
}

async function renameItemDef(row) {
  const field = dom.input("a new name", row.name);
  const pressed = await formDialog.askInDialog({
    title: `Rename ${row.name}`,
    hint: "Every item typed by it follows (the items keep their own names).",
    body: [formDialog.labelled("Item def", field)],
    canSave: () => canRename(row.name, field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  store.applyOp("rename_def", { old: row.name, new: field.value.trim() });
}

function canRename(old, name) {
  return name === old || canSaveName(name);
}

function deleteButton(row) {
  return dom.button("✕", `Delete the item def ${row.name}`, () =>
    deleteItemDef(row),
  );
}

/** Delete it; refused (and said why) while something is typed by it. */
function deleteItemDef(row) {
  if (!confirm(`Delete the item def ${row.name}?`)) return;
  store.applyOp("delete_item_def", { name: model.qualifiedNameOf(row.name) });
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
