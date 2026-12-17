// HA 2: the Items tab of the part def window (partactionswindow.js), the
// first tab (the user, 2026-11-29: "an item tab to the left of Ports and
// that is where the item will be defined"): every item def [item def] this
// part def's ports carry and its actions use, the library's too, and the
// design's that nothing uses yet (a new one, assumed for this part). Each
// shows its level and package (where it belongs; the user, 2026-12-05), a
// specialization indented under its general:
//
//      Item def         Level    Package                     Description
//      SpiTransfer      Library  PortDefs                    one SPI transfer
//        SpiWrite       Library  PortDefs                    ...
//   ⚠  TimeStamp        Design   DroneControlFPGAInterfaces  [48 bit ...]  [Rename…] [✕]
//   [+ Item def]
//
// The library's are read here, changed in the library. Moving a definition
// to another package is not done here (a window of its own, to come).
// Port defs come next: there a port def is given items by picking a
// direction and an item def (portdefitems.js).
import * as belongsTo from "./belongsto.js";
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

const HEADINGS = [
  "",
  "Item def",
  "Level",
  "Package",
  "Description",
  "To do",
  "",
];

/** How a specialization is indented under its general. */
const INDENT = "\u00a0".repeat(4);

/**
 * The item defs the part def uses (the library's too), then the design's
 * unused ones, and the item defs they specialize, each specialization
 * after its general:
 * [{name, depth, doc, level, packageName, inLibrary, problems}].
 */
export function itemRows(defName) {
  const used = usedItemDefs(defName);
  const unused = designItemDefs().filter(
    (name) => !used.includes(name) && isUnused(name),
  );
  const inIp = model.levelOfDefinition(defName) === "IP";
  return nested(withGenerals([...used, ...unused])).map((each) =>
    itemRow(each, inIp),
  );
}

/** The names and every item def they specialize, so each is shown under its own general. */
function withGenerals(names) {
  return [...new Set(names.flatMap((name) => model.itemDefLine(name)))];
}

// ------------------------------------------------------------------ specializations under their generals

/** The names in order, each specialization after its general: [{name, depth}]. */
function nested(names) {
  return names
    .filter((name) => !listedGeneral(name, names))
    .flatMap((name) => withSpecializations(name, names, 0));
}

function withSpecializations(name, names, depth) {
  const below = names.filter((other) => listedGeneral(other, names) === name);
  const rows = below.flatMap((other) =>
    withSpecializations(other, names, depth + 1),
  );
  return [{ name, depth }, ...rows];
}

/** The nearest item def it specializes that is in the list; undefined if none. */
function listedGeneral(name, names) {
  return model
    .itemDefLine(name)
    .slice(1)
    .find((general) => names.includes(general));
}

/**
 * Nothing uses it yet: no interface a port is typed by carries it, and no
 * action uses it. An interface no port uses yet (new on the Port defs tab)
 * does not count, so its items stay listed here, like the interface stays
 * on the Port defs tab (the user, 2026-12-17: items "gone" once given to a
 * new port def).
 */
function isUnused(name) {
  const inUse = interfacesInUse();
  const carriers = interfacesCarrying(name).filter((carrier) =>
    inUse.has(carrier),
  );
  return !carriers.length && !isUsedByAnAction(name);
}

/** Every interface some port is typed by (either role), and those it specializes. */
function interfacesInUse() {
  const found = new Set();
  for (const defName of model.partDefNames())
    for (const port of model.portsOfDef(defName))
      addWithGenerals(found, portItems.drivingRole(model.typeKey(port) || ""));
  return found;
}

function addWithGenerals(found, name) {
  if (!name || found.has(name)) return;
  found.add(name);
  const definition = model.portDef(name);
  for (const general of (definition && definition.specializes) || [])
    addWithGenerals(found, model.keyFor(general));
}

/** How many item defs have something to fix. */
export function problemCount(defName) {
  return itemRows(defName).filter((row) => row.problems.length).length;
}

/** The item defs (keys) of the part def's ports' items and its actions' items. */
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
  return everyItemOf(model.definition(model.typeKey(perform)));
}

function designItemDefs() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "itemDefs"),
    )
    .map((definition) => model.keyOf(definition));
}

function itemRow({ name, depth }, inIp) {
  const definition = model.definition(name) || {};
  const level = model.levelOfDefinition(name);
  return {
    name,
    depth,
    doc: definition.doc || "",
    level,
    packageName: model.packageNameOf(name),
    inLibrary: level === "Library",
    problems: problemsOf(name, level, inIp),
  };
}

function problemsOf(name, level, inIp) {
  if (level === "Library") return [];
  const problems = [];
  if (inIp && level === "Design")
    problems.push(
      "an IP uses a design's definition: other designs using this IP won't have it",
    );
  if (isUnused(name))
    problems.push(
      "nothing uses it yet: give it to a port def (Port defs) or an action def's item (Action defs)",
    );
  return problems;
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
    .map((definition) => model.keyOf(definition));
}

function isUsedByAnAction(itemDef) {
  return model
    .actionDefNames()
    .some((name) =>
      everyItemOf(model.definition(name)).some(
        (item) => model.typeKey(item) === itemDef,
      ),
    );
}

/** An action def's in and out items, and its own (schema 0.16), which its steps send. */
function everyItemOf(definition) {
  if (!definition) return [];
  return [...(definition.parameters || []), ...(definition.items || [])];
}

// ------------------------------------------------------------------ the table

/** The Items tab's table. */
export function itemsTable(defName) {
  const holder = dom.element("div");
  holder.append(tableOrNote(itemRows(defName)), addItemDefButton(defName));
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
  made.append(dom.element("td", "", INDENT.repeat(row.depth) + row.name));
  made.append(dom.element("td", "pa-level", row.level));
  made.append(dom.element("td", "pa-package", row.packageName));
  made.append(descriptionCell(row));
  made.append(dom.element("td", "pk-problems", row.problems.join("; ")));
  made.append(actionCell(row));
  return made;
}

/** The library's description, as text; the design's, a field. */
function descriptionCell(row) {
  const cell = dom.element("td");
  if (row.inLibrary) cell.textContent = row.doc;
  else cell.append(descriptionField(row));
  return cell;
}

/** Rename… and ✕, for the design's (and an IP's) own. */
function actionCell(row) {
  const cell = dom.element("td");
  if (!row.inLibrary) cell.append(renameButton(row), deleteButton(row));
  return cell;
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

function addItemDefButton(defName) {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Item def",
    "A new item def: something that travels across ports",
    () => newItemDef(defName),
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

// The questions in order (the user, 2026-12-05):
//
//   Name        [SpiBurstWrite    ]
//   Description [                 ]
//   A kind of   [SpiWrite        ▾]  (optional)
//               It then travels wherever a SpiWrite does: no new port def needed.
//   Belongs to  (•) this IP: SPI_MASTERInterfaces
//               ( ) the design: DroneFpgaInterfaces
//               ( ) a shared library: not set up yet
//
// "this IP" is offered in an IP's part def window, and chosen first there.

/** No "A kind of": a picker's empty choice. */
const NO_GENERAL = "";

/** + Item def: its name, description, what it is a kind of, and where it belongs. */
export async function newItemDef(defName) {
  const fields = itemDefFields(defName);
  const pressed = await formDialog.askInDialog(itemDefDialog(fields));
  if (pressed !== "ok") return null;
  return store.applyOp("add_item_def", itemDefArgs(fields));
}

function itemDefFields(defName) {
  return {
    name: dom.input("e.g. TimeStamp", ""),
    doc: dom.input("e.g. time since power-up, 64 bits", ""),
    general: generalPicker(),
    generalNote: dom.element("div", "hint-s", generalNote(NO_GENERAL)),
    places: belongsTo.placeChoices(defName),
  };
}

function itemDefArgs(fields) {
  const top = belongsTo.chosenTop(fields.places);
  const args = { top, name: fields.name.value.trim() };
  if (fields.doc.value.trim()) args.doc = fields.doc.value.trim();
  // as the lists show it: bare, or qualified only when two packages have one
  if (fields.general.value) args.specializes = fields.general.value;
  return args;
}

function itemDefDialog(fields) {
  return {
    title: "New item def",
    hint: "Something that travels across a port. Port defs pick it next.",
    body: [
      formDialog.labelled("Item def", fields.name),
      formDialog.labelled("Description", fields.doc),
      formDialog.labelled("A kind of (optional)", fields.general),
      fields.generalNote,
      ...belongsTo.placeSection(fields.places),
    ],
    canSave: () => canSaveName(fields.name.value.trim()),
    onInput: () => showGeneralNote(fields),
    focus: fields.name,
    okText: "OK",
    className: "pa-dialog",
  };
}

// ------------------------------------------------------------------ A kind of

function generalPicker() {
  const names = [...model.itemDefNames()].sort();
  const options = names.map((name) => [name, name]);
  return dom.picker([[NO_GENERAL, "(none)"], ...options], NO_GENERAL);
}

function showGeneralNote(fields) {
  fields.generalNote.textContent = generalNote(fields.general.value);
}

function generalNote(general) {
  if (general === NO_GENERAL)
    return "Pick one if it is a kind of an item def a port already carries.";
  return `It then travels wherever a ${general} does: no new port def needed.`;
}

function canSaveName(name) {
  return state.NAME_RE.test(name) && !model.isDefined(name);
}
