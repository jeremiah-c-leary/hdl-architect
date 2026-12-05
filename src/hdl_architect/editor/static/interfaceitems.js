// HA 2: the items an interface carries (Items… on a port, and after New
// interface…), from the driving role's side:
//
//   Items TimeStampSource carries (TimeStampSink: the same, in and out swapped)
//     Direction  Item            Item def
//     [out ▾]    [time       ]   [TimeStamp      ]   [✕]
//     [+ Item]
//
// A new item def name makes the item def next to the interface. One
// operation (set_interface_items), one undo step.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as store from "./store.js";

const ITEM_DEFS_LIST = "ii-item-defs";

/** Ask for the items of the interface `portDefName` (either role). */
export async function editInterfaceItems(portDefName) {
  const driver = portItems.drivingRole(portDefName);
  const form = { driver, rows: dom.element("div", "pd-rows ii-rows") };
  for (const item of model.portDef(driver).items || []) addRow(form, item);
  const pressed = await formDialog.askInDialog(itemsDialog(form));
  if (pressed !== "ok") return null;
  return store.applyOp("set_interface_items", {
    def: driver,
    items: itemsOf(form),
  });
}

function itemsDialog(form) {
  return {
    title: `Items ${form.driver} carries`,
    hint: hintText(form.driver),
    body: [columnHeadings(), form.rows, addButton(form), itemDefsList()],
    canSave: () => itemsOf(form).every((item) => item.name !== ""),
    focus: form.rows.querySelector("input") || null,
    okText: "OK",
    className: "ii-dialog",
  };
}

function hintText(driver) {
  const mirror = mirrorOf(driver);
  const swapped = mirror
    ? ` ${mirror} carries the same, in and out swapped.`
    : "";
  return `From ${driver}'s side.${swapped} Inherited items (from its family) are not listed here.`;
}

function mirrorOf(driver) {
  for (const name of model.portDefNames()) {
    const definition = model.portDef(name);
    if (model.unqualifiedName(definition.conjugateOf || "") === driver)
      return name;
  }
  return null;
}

function addButton(form) {
  const button = dom.element("button", "", "+ Item");
  button.type = "button";
  button.onclick = () => {
    addRow(form, { name: "", direction: "out" });
    form.rows.lastElementChild.querySelector("input").focus();
  };
  return button;
}

/** Direction, Item, Item def: over the rows, so each box says what it is for. */
function columnHeadings() {
  const row = dom.element("div", "pd-row ii-grid pd-head");
  for (const text of ["Direction", "Item", "Item def", ""])
    row.append(dom.element("span", "", text));
  return row;
}

/** One item: its direction, its name, and its item def (a list to pick from). */
function addRow(form, item) {
  const row = dom.element("div", "pd-row ii-grid ii-row");
  const direction = dom.picker(
    [
      ["out", "out"],
      ["in", "in"],
    ],
    item.direction,
  );
  const name = dom.input("e.g. time", item.name);
  const type = dom.input(
    "e.g. TimeStamp (a new name makes it)",
    item.type || "",
  );
  type.setAttribute("list", ITEM_DEFS_LIST);
  row.append(direction, name, type);
  row.append(removeButton(row));
  form.rows.append(row);
}

function removeButton(row) {
  const button = dom.element("button", "", "✕");
  button.type = "button";
  button.title = "Remove this item";
  button.onclick = () => row.remove();
  return button;
}

function itemDefsList() {
  const list = dom.element("datalist");
  list.id = ITEM_DEFS_LIST;
  for (const name of model.itemDefNames()) list.append(new Option(name));
  return list;
}

function itemsOf(form) {
  return [...form.rows.querySelectorAll(".ii-row")].map(rowItem);
}

function rowItem(row) {
  const [direction, name, type] = row.querySelectorAll("select, input");
  const item = { name: name.value.trim(), direction: direction.value };
  if (type.value.trim()) item.type = type.value.trim();
  return item;
}
