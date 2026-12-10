// HA 2: the Action defs tab of the part def window (partactionswindow.js),
// before Perform actions (the user, 2026-12-01: "I think we need an action
// def and a perform action tab"): what the part def can do, with no ports.
//
//   WriteImuControlRegister   action def · performed here as writeImuControlRegister   [Rename…] [✕]
//      Description  [writes the IMU control subsystem's registers            ]
//      Items     Direction  Item def
//                in         RegisterWrite                                     [✕]
//                in         SpiTransfer  as command                           [✕]
//                in         SpiTransfer  as payload                           [✕]
//                [in ▾]     [choose… ▾]                                       [✕]
//                [+ Item]
//
// An item is named after its item def (RegisterWrite: registerWrite) and
// the name is not shown; a second item of one item def is named by the user
// ("as command"), never `_2` (the user, 2026-12-05: "do not add _2"). A name
// is shown whenever it is not the one its item def gives, or its item def
// has two items here.
//
// + Item's item def is chosen from what this part def's ports carry that
// way, each with its ports ("RegisterWrite  (csr)"), so the choices narrow
// from left to right (the user, 2026-12-05); Other item defs… lists them all
// (an item no port carries yet).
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
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

const DIRECTIONS = [
  ["in", "in"],
  ["out", "out"],
];
const HEADINGS = ["Direction", "Item def", ""];
/** The item def picker's choice that lists every item def. */
const OTHER_ITEM_DEFS = "*other*";
/** A specialization's indent under its general in the item def choices (spaces an <option> keeps). */
const INDENT = "\u00a0\u00a0\u00a0\u00a0";

/** Rows added with + Item, not saved until their item def is picked: action def -> [draft]. */
const drafts = new Map();
/** The window's redraw, given with the tab. */
let redraw = () => {};
/** The window's + Perform action (action def, name): sets each item's only fitting port. */
let performIt = () => {};

export function clearDrafts() {
  drafts.clear();
}

// ------------------------------------------------------------------ which action defs

/**
 * The action defs this part def performs (in its order), then its own unused
 * ones (it owns them, schema 0.13), then the design's unused ones.
 */
export function actionDefNamesOf(defName) {
  const performed = performsOf(defName).map((perform) =>
    model.typeKey(perform),
  );
  const candidates = [...ownedActionDefs(defName), ...designActionDefs()];
  const unused = candidates.filter(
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

/** The action defs the part def owns, by the names lists show them under. */
function ownedActionDefs(defName) {
  const definition = model.partDef(defName);
  const owned = (definition && definition.actionDefs) || [];
  return owned.map((each) => model.keyOf(each));
}

function designActionDefs() {
  return model
    .designPackages()
    .flatMap((sysmlPackage) =>
      model.definitionsOfKind(sysmlPackage, "actionDefs"),
    )
    .map((definition) => model.keyOf(definition));
}

/** Nothing performs it and no action has a step of it. */
function isUnused(name) {
  return !performersOf(name).length && !stepUsers(name).length;
}

/** "PS (fpdCsr1RegisterWrite)": every part def's perform of it. */
function performersOf(actionDef) {
  return model.partDefNames().flatMap((defName) =>
    performsOf(defName)
      .filter((perform) => model.typeKey(perform) === actionDef)
      .map((perform) => ({ defName, perform: perform.name })),
  );
}

/** The action defs that have a step of it. */
function stepUsers(actionDef) {
  return model
    .actionDefNames()
    .filter((name) =>
      (model.definition(name).actions || []).some(
        (step) => model.typeKey(step) === actionDef,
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
export function actionDefsTable(defName, window) {
  redraw = window.redraw;
  performIt = window.perform;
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
    itemsTable(defName, name),
    addItemButton(name),
  );
  block.append(items);
  return block;
}

function groupHeading(defName, name) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  const shownName = model.nameFrom(name, defName);
  heading.append(dom.element("b", "", shownName));
  heading.append(dom.element("span", "pa-kinds", headingText(defName, name)));
  const problems = problemsOf(name);
  if (problems.length)
    heading.append(
      dom.element("span", "pk-problems", `⚠ ${problems.join("; ")}`),
    );
  heading.append(dom.element("span", "pa-used", ""));
  heading.append(
    dom.button("Rename…", `Rename ${shownName}`, () => renameActionDef(name)),
    dom.button("✕", `Delete ${shownName} from ${defName}`, () =>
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
  const field = dom.growingText(
    "pa-description",
    "what it does, in a line or two",
    model.definition(name).doc || "",
  );
  field.onchange = () =>
    store.applyOp("set_doc", { def: name, text: field.value });
  return formDialog.labelled("Description", field);
}

// ------------------------------------------------------------------ items

function itemsTable(defName, name) {
  const table = dom.element("table", "pa-table");
  const head = dom.element("thead");
  const headRow = dom.element("tr");
  for (const text of HEADINGS) headRow.append(dom.element("th", "", text));
  head.append(headRow);
  const body = dom.element("tbody");
  for (const item of itemsOf(name)) body.append(itemRow(name, item));
  for (const draft of drafts.get(name) || [])
    body.append(draftRow(defName, name, draft));
  table.append(head, body);
  return table;
}

function itemRow(name, item) {
  const row = dom.element("tr", item.type ? "pa-row" : "pa-row pk-todo");
  row.dataset.item = item.name;
  row.append(dom.element("td", "", item.direction));
  row.append(dom.element("td", "", itemDefLabel(item, itemsOf(name))));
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
function draftRow(defName, name, draft) {
  const row = dom.element("tr", "pa-row pa-draft");
  const direction = dom.picker(DIRECTIONS, draft.direction);
  direction.dataset.role = `${name}|newDirection`;
  direction.onchange = () => {
    draft.direction = direction.value;
    redraw();
    focusRole(`${name}|newDirection`);
  };
  const itemDef = itemDefPicker(defName, draft);
  itemDef.dataset.role = `${name}|newItemDef`;
  itemDef.onchange = () => pickItemDef(name, draft, itemDef.value);
  row.append(cellOf(direction), cellOf(itemDef));
  row.append(cellOf(discardButton(name, draft)));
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

/** What the part def's ports carry that way, then Other item defs…; every item def once asked for, or if they carry nothing. */
function itemDefPicker(defName, draft) {
  const carried = portItems.itemDefsCarried(defName, draft.direction);
  if (draft.everyItemDef || !carried.size) return everyItemDefPicker();
  const carriedGroup = {
    label: `Carried ${draft.direction} by its ports`,
    names: [],
    extra: carriedChoices(carried),
  };
  const otherGroup = {
    label: "Not carried",
    names: [],
    extra: [[OTHER_ITEM_DEFS, "Other item defs…"]],
  };
  return dom.groupedPicker([carriedGroup, otherGroup], "");
}

/** [item def, "RegisterWrite  (csr, s1)"]: each with the ports that carry it, then, indented, those that specialize it (SpiWrite under SpiTransfer). */
function carriedChoices(carried) {
  const choices = new Map();
  for (const [itemDef, ports] of carried) {
    choices.set(itemDef, choiceLabel(itemDef, ports));
    for (const special of uncarriedSpecializations(itemDef, carried))
      choices.set(special, INDENT + choiceLabel(special, ports));
  }
  return [...choices];
}

/** The item defs that specialize this one and no port carries itself. */
function uncarriedSpecializations(itemDef, carried) {
  return model
    .specializationsOf(itemDef)
    .filter((special) => !carried.has(special));
}

function choiceLabel(itemDef, ports) {
  return `${itemDef}  (${ports.join(", ")})`;
}

/** An item def picked: the item saved, or Other item defs… lists them all. */
function pickItemDef(name, draft, value) {
  if (value !== OTHER_ITEM_DEFS) {
    addItem(name, draft, value);
    return;
  }
  draft.everyItemDef = true;
  redraw();
  focusRole(`${name}|newItemDef`);
}

/** The design's item defs, then the library's. */
function everyItemDefPicker() {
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

/** The item, named after its item def (RegisterWrite: registerWrite); if that name is taken, the user names it. */
async function addItem(name, draft, itemDef) {
  if (!itemDef) return;
  let itemName = defaultItemName(itemDef);
  if (isTakenItemName(name, itemName))
    itemName = await askItemName(name, itemDef);
  if (!itemName) return;
  discardDraft(name, draft);
  store.applyOp("add_action_item", {
    action: name,
    name: itemName,
    direction: draft.direction,
    type: itemDef,
  });
}

/** registerWrite for RegisterWrite. */
function defaultItemName(itemDef) {
  const bare = model.unqualifiedName(itemDef);
  return bare.charAt(0).toLowerCase() + bare.slice(1);
}

function isTakenItemName(name, itemName) {
  return itemsOf(name).some((item) => item.name === itemName);
}

/** The second item of an item def: its name, asked for ("" if cancelled). */
async function askItemName(name, itemDef) {
  const field = dom.input("e.g. command, payload", "");
  const others = itemsOf(name)
    .filter((item) => model.typeKey(item) === itemDef)
    .map((item) => item.name);
  const pressed = await formDialog.askInDialog({
    title: `Another ${model.unqualifiedName(itemDef)} for ${name}`,
    hint: `${name} has ${others.join(", ") || defaultItemName(itemDef)} already: name this one by what it is for.`,
    body: [formDialog.labelled("Item", field)],
    canSave: () => isFreeItemName(name, field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return "";
  return field.value.trim();
}

function isFreeItemName(name, itemName) {
  return state.NAME_RE.test(itemName) && !isTakenItemName(name, itemName);
}

/**
 * "SpiTransfer", or "SpiTransfer  as command" when the name says something:
 * it is not the one its item def gives, or the item def has two items here.
 */
export function itemDefLabel(item, items) {
  const itemDef = model.typeKey(item);
  if (!itemDef) return "⚠ none";
  const twice = items.filter((each) => model.typeKey(each) === itemDef);
  if (twice.length < 2 && item.name === defaultItemName(itemDef))
    return itemDef;
  return `${itemDef}  as ${item.name}`;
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
  const existing = dom.button(
    "+ Existing action def…",
    `An action def of the design (another part's, or one nothing performs) that ${defName} performs too`,
    () => performExisting(defName),
  );
  existing.id = "paAddExistingActionDef";
  holder.append(button, existing);
  return holder;
}

/**
 * + Existing action def…: one of the design's part action defs (not a
 * scenario) that this part does not perform yet, performed here under a
 * name of its own (a second crossbar's ForwardWrite).
 */
async function performExisting(defName) {
  const fields = {
    picker: dom.groupedPicker(existingChoices(defName), ""),
    name: dom.input("e.g. forwardWrite_M0", ""),
    nameTyped: false,
  };
  fields.name.oninput = () => {
    fields.nameTyped = true;
  };
  fields.picker.onchange = () => {
    if (!fields.nameTyped)
      fields.name.value = suggestedName(defName, fields.picker.value);
  };
  const pressed = await formDialog.askInDialog(existingDialog(defName, fields));
  if (pressed !== "ok") return;
  performIt(fields.picker.value, fields.name.value.trim());
}

function existingDialog(defName, fields) {
  return {
    title: `${defName} performs an existing action def`,
    hint: "Its items come with it; each item's only fitting port is set (Perform actions).",
    body: [
      formDialog.labelled("Action def", fields.picker),
      formDialog.labelled("Perform action", fields.name),
    ],
    canSave: () =>
      Boolean(fields.picker.value) &&
      isFreePerformName(defName, fields.name.value.trim()),
    focus: fields.picker,
    okText: "OK",
    className: "pa-dialog",
  };
}

/** [{label, names}]: the design's part action defs not on this part: other parts', then unused. */
function existingChoices(defName) {
  const onPart = new Set(
    performsOf(defName).map((perform) => model.typeKey(perform)),
  );
  const candidates = partActionDefs().filter((name) => !onPart.has(name));
  const performedElsewhere = candidates.filter(
    (name) => performersOf(name).length,
  );
  const notPerformed = candidates.filter((name) => !performersOf(name).length);
  return [
    choiceGroup("Performed by other parts", performedElsewhere, defName),
    choiceGroup("Not performed by any part", notPerformed, defName),
  ];
}

/** A picker group: each action def sent by its key, shown as written from this part def. */
function choiceGroup(label, names, defName) {
  const extra = names.map((name) => [name, model.nameFrom(name, defName)]);
  return { label, names: [], extra };
}

/**
 * The design's action defs that are not scenarios (a sheet performs those,
 * filed in groups): its packages', and the ones its part defs own.
 */
function partActionDefs() {
  const inPackages = model
    .designPackages()
    .flatMap((sysmlPackage) => sysmlPackage.model.package.actionDefs || []);
  return [...inPackages, ...ownedByParts()]
    .map((definition) => model.keyOf(definition))
    .filter(
      (name) => !performersOf(name).some((each) => model.isSheet(each.defName)),
    );
}

function ownedByParts() {
  return model
    .partDefNames()
    .filter((name) => !model.isSheet(name))
    .flatMap((name) => model.partDef(name).actionDefs || []);
}

/** forwardWrite, then forwardWrite_2, ... (a name this part does not use). */
function suggestedName(defName, actionDef) {
  if (!actionDef) return "";
  const bare = model.unqualifiedName(actionDef); // Tmp117::ShareMe -> shareMe
  const base = bare.charAt(0).toLowerCase() + bare.slice(1);
  if (!state.NAME_RE.test(base)) return ""; // never legal: no suggestion (no endless loop)
  let name = base;
  for (let number = 2; !isFreePerformName(defName, name); number += 1)
    name = `${base}_${number}`;
  return name;
}

function isFreePerformName(defName, name) {
  const taken = performsOf(defName).some((perform) => perform.name === name);
  return state.NAME_RE.test(name) && !taken;
}

async function newActionDef(defName) {
  const field = dom.input("e.g. WriteImuControlRegister", "");
  const pressed = await formDialog.askInDialog({
    title: `New action def of ${defName}`,
    hint: "A name of its own: an action def has one breakdown wherever it is performed. Its items next (+ Item), then Perform actions.",
    body: [formDialog.labelled("Action def", field)],
    canSave: () => isNewInPartDef(defName, field.value.trim()),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  if (pressed !== "ok") return;
  store.applyOp("add_action_def", { def: defName, name: field.value.trim() });
}

/**
 * A new action def is owned by the part def (schema 0.13), so its name need
 * be new only there (decision 17): another package's ForwardWrite is fine.
 */
function isNewInPartDef(defName, name) {
  if (!state.NAME_RE.test(name)) return false;
  const owned = model.partDef(defName).actionDefs || [];
  return !owned.some((each) => each.name === name);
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
