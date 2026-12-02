// HA 2: the Action defs tab of the part def window (partactionswindow.js),
// before Perform actions (the user, 2026-12-01: "I think we need an action
// def and a perform action tab"): what the part def can do, with no ports.
//
//   WriteImuControlRegister   action def · performed here as writeImuControlRegister   [Rename…] [✕]
//      Description  [writes the IMU control subsystem's registers            ]
//      Items     Direction  Item     Item def
//                in         write    RegisterWrite                            [✕]
//                [+ Item]
//   [+ Action def]
//
// The action defs this part def performs, and the design's that nothing
// performs or uses yet (a new one, assumed for this part). The header says
// who else performs it and whether it is broken down on a sheet: an action
// def has one breakdown wherever it is performed (candidate 78). Ports are
// chosen on the next tab, Perform actions.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as store from "./store.js";

const DIRECTIONS = [
  ["in", "in"],
  ["out", "out"],
];
const HEADINGS = ["Direction", "Item", "Item def", ""];

/** Rows added with + Item, not saved until their item def is picked: action def -> [draft]. */
const drafts = new Map();
/** The window's redraw, given with the tab. */
let redraw = () => {};

export function clearDrafts() {
  drafts.clear();
}

// ------------------------------------------------------------------ which action defs

/** The action defs this part def performs (in its order), then the design's unused ones. */
export function actionDefNamesOf(defName) {
  const performed = performsOf(defName).map((perform) =>
    model.unqualifiedName(perform.type),
  );
  const unused = designActionDefs().filter(
    (name) => !performed.includes(name) && isUnused(name),
  );
  return [...new Set([...performed, ...unused])];
}

/** How many action defs have something to fix. */
export function problemCount(defName) {
  return actionDefNamesOf(defName).filter((name) => problemsOf(name).length)
    .length;
}

function performsOf(defName) {
  const definition = model.partDef(defName);
  return (definition && definition.performs) || [];
}

function designActionDefs() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "actionDefs"),
    )
    .map((definition) => definition.name);
}

/** Nothing performs it and no action has a step of it. */
function isUnused(name) {
  return !performersOf(name).length && !stepUsers(name).length;
}

/** "PS (fpdCsr1RegisterWrite)": every part def's perform of it. */
function performersOf(actionDef) {
  return model.partDefNames().flatMap((defName) =>
    performsOf(defName)
      .filter((perform) => model.unqualifiedName(perform.type) === actionDef)
      .map((perform) => ({ defName, perform: perform.name })),
  );
}

/** The action defs that have a step of it. */
function stepUsers(actionDef) {
  return model
    .actionDefNames()
    .filter((name) =>
      (model.definition(name).actions || []).some(
        (step) => model.unqualifiedName(step.type) === actionDef,
      ),
    );
}

function itemsOf(name) {
  const definition = model.definition(name);
  return (definition && definition.parameters) || [];
}

function problemsOf(name) {
  const items = itemsOf(name);
  if (!items.length) return ["gets and gives nothing yet"];
  return items
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
}

// ------------------------------------------------------------------ the tab

/** The Action defs tab: a group per action def, then + Action def. */
export function actionDefsTable(defName, redrawWindow) {
  redraw = redrawWindow;
  const holder = dom.element("div");
  for (const name of actionDefNamesOf(defName))
    holder.append(groupBlock(defName, name));
  holder.append(addActionDefButton(defName));
  return holder;
}

function groupBlock(defName, name) {
  const block = dom.element("div", "pa-group pd-group");
  block.dataset.actionDef = name;
  block.append(groupHeading(defName, name), descriptionLine(name));
  const items = dom.element("div", "pd-section");
  items.append(
    dom.element("div", "pd-section-title", "Items"),
    itemsTable(name),
    addItemButton(name),
  );
  block.append(items);
  return block;
}

function groupHeading(defName, name) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(dom.element("b", "", name));
  heading.append(dom.element("span", "pa-kinds", headingText(defName, name)));
  const problems = problemsOf(name);
  if (problems.length)
    heading.append(
      dom.element("span", "pk-problems", `⚠ ${problems.join("; ")}`),
    );
  heading.append(dom.element("span", "pa-used", ""));
  heading.append(
    dom.button("Rename…", `Rename ${name}`, () => renameActionDef(name)),
    dom.button("✕", `Delete ${name} from ${defName}`, () =>
      deleteActionDef(defName, name),
    ),
  );
  return heading;
}

/** "action def · performed here as a, b · also performed by X · broken down: 2 steps". */
function headingText(defName, name) {
  const performers = performersOf(name);
  const here = performers.filter((each) => each.defName === defName);
  const elsewhere = performers.filter((each) => each.defName !== defName);
  const parts = ["action def"];
  if (here.length)
    parts.push(
      `performed here as ${here.map((each) => each.perform).join(", ")}`,
    );
  else parts.push("not performed yet (Perform actions)");
  if (elsewhere.length)
    parts.push(
      `also performed by ${elsewhere.map((each) => each.defName).join(", ")}`,
    );
  const steps = (model.definition(name).actions || []).length;
  if (steps) parts.push(`broken down: ${steps} step(s)`);
  return parts.join(" · ");
}

function descriptionLine(name) {
  const field = dom.input(
    "what it does, in one line",
    model.definition(name).doc || "",
  );
  field.onchange = () =>
    store.applyOp("set_doc", { def: name, text: field.value });
  return formDialog.labelled("Description", field);
}

// ------------------------------------------------------------------ items

function itemsTable(name) {
  const table = dom.element("table", "pa-table");
  const head = dom.element("thead");
  const headRow = dom.element("tr");
  for (const text of HEADINGS) headRow.append(dom.element("th", "", text));
  head.append(headRow);
  const body = dom.element("tbody");
  for (const item of itemsOf(name)) body.append(itemRow(name, item));
  for (const draft of drafts.get(name) || [])
    body.append(draftRow(name, draft));
  table.append(head, body);
  return table;
}

function itemRow(name, item) {
  const row = dom.element("tr", item.type ? "pa-row" : "pa-row pk-todo");
  row.dataset.item = item.name;
  row.append(dom.element("td", "", item.direction));
  row.append(dom.element("td", "", item.name));
  row.append(
    dom.element("td", "", model.unqualifiedName(item.type || "") || "⚠ none"),
  );
  const action = dom.element("td");
  action.append(
    dom.button("✕", `Remove ${item.name} from ${name}`, () =>
      removeItem(name, item),
    ),
  );
  row.append(action);
  return row;
}

/** + Item's row: the direction, then the item def, which saves it (named after it). */
function draftRow(name, draft) {
  const row = dom.element("tr", "pa-row pa-draft");
  const direction = dom.picker(DIRECTIONS, draft.direction);
  direction.dataset.role = `${name}|newDirection`;
  direction.onchange = () => {
    draft.direction = direction.value;
  };
  const itemDef = itemDefPicker();
  itemDef.dataset.role = `${name}|newItemDef`;
  itemDef.onchange = () => addItem(name, draft, itemDef.value);
  row.append(
    cellOf(direction),
    dom.element("td", "pa-type", "(named after its item def)"),
  );
  row.append(cellOf(itemDef), cellOf(discardButton(name, draft)));
  return row;
}

function cellOf(content) {
  const made = dom.element("td");
  made.append(content);
  return made;
}

function discardButton(name, draft) {
  return dom.button("✕", "Discard this row", () => {
    discardDraft(name, draft);
    redraw();
  });
}

/** The design's item defs, then the library's. */
function itemDefPicker() {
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
    "",
  );
}

function addItemButton(name) {
  const holder = dom.element("div", "pa-add");
  holder.append(
    dom.button("+ Item", `An item ${name} gets or gives`, () => {
      const list = drafts.get(name) || [];
      list.push({ direction: "in" });
      drafts.set(name, list);
      redraw();
      focusRole(`${name}|newDirection`);
    }),
  );
  return holder;
}

function discardDraft(name, draft) {
  const list = drafts.get(name) || [];
  list.splice(list.indexOf(draft), 1);
}

/** The item, named after its item def (RegisterWrite: registerWrite), the name made unique. */
function addItem(name, draft, itemDef) {
  if (!itemDef) return;
  discardDraft(name, draft);
  const taken = new Set(itemsOf(name).map((item) => item.name));
  const base = itemDef.charAt(0).toLowerCase() + itemDef.slice(1);
  let itemName = base;
  for (let number = 2; taken.has(itemName); number += 1)
    itemName = `${base}_${number}`;
  store.applyOp("add_action_item", {
    action: name,
    name: itemName,
    direction: draft.direction,
    type: itemDef,
  });
}

function removeItem(name, item) {
  const question = `Remove ${item.name} from ${name}? Every part def that performs it loses it, and the flows to it go.`;
  if (!confirm(question)) return;
  store.applyOp("delete_action_item", { action: name, item: item.name });
}

function focusRole(role) {
  const element = document.querySelector(
    `#paBody [data-role="${CSS.escape(role)}"]`,
  );
  if (element) element.focus();
}

// ------------------------------------------------------------------ + Action def, Rename…, ✕

function addActionDefButton(defName) {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Action def",
    `Something ${defName} can do: its items here, its ports on Perform actions`,
    () => newActionDef(defName),
  );
  button.id = "paAddActionDef";
  holder.append(button);
  return holder;
}

async function newActionDef(defName) {
  const field = dom.input("e.g. WriteImuControlRegister", "");
  const pressed = await formDialog.askInDialog({
    title: `New action def of ${defName}`,
    hint: "A name of its own: an action def has one breakdown wherever it is performed. Its items next (+ Item), then Perform actions.",
    body: [formDialog.labelled("Action def", field)],
    canSave: () => isFreeName(field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  store.applyOp("add_action_def", { def: defName, name: field.value.trim() });
}

function isFreeName(name) {
  return state.NAME_RE.test(name) && !model.isDefined(name);
}

async function renameActionDef(name) {
  const field = dom.input("a new name", name);
  const pressed = await formDialog.askInDialog({
    title: `Rename ${name}`,
    hint: "Its perform actions and the steps of it follow.",
    body: [formDialog.labelled("Action def", field)],
    canSave: () =>
      field.value.trim() === name || isFreeName(field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok" || field.value.trim() === name) return;
  store.applyOp("rename_def", { old: name, new: field.value.trim() });
}

/** ✕: this part def's performs of it go (and it, unless used elsewhere); not performed: it goes. */
function deleteActionDef(defName, name) {
  const performed = performersOf(name).some((each) => each.defName === defName);
  if (!confirm(`Delete ${name} from ${defName}?`)) return;
  if (performed)
    store.applyOp("delete_part_action_def", { def: defName, action: name });
  else store.applyOp("delete_action_def", { name });
}
