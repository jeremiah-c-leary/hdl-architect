// HA 2: the Action defs tab of the part def window (partactionswindow.js),
// before Perform actions (the user, 2026-12-01: "I think we need an action
// def and a perform action tab"): what the part def can do.
//
//   TuneDac   action def · performed here as tuneDac          [Copy…] [Rename…] [✕]
//      Description  [Tunes the DAC: set-up writes, then the tune write ]
//      Items it gets and gives
//                Direction  Item def      Item
//                [+ Item]
//      Internal items
//                Item def     Item           Values
//                DacSpiWrite  [tuneMode   ]  address [0x0F] data [0x04]    [✕]
//                Deassert     [transmitOff]                                [✕]
//                [+ Item]
//      Steps     [✓] Repeat … When … Then … And …  (partactionsteps.js)
//
// Two sections, not a "—" direction (the user, 2026-12-12: "setting the
// direction to dash was knowledge I didn't have"): the items it gets and
// gives (in, out: what it is handed, what it hands back), and, on an action
// def this part def owns, its internal items (schema 0.16: its own, with
// values, which its steps send). Each row reads left to right: the item
// def, then the name, then the values (the user, 2026-12-12). Names are
// shown in their own column (a clash of item names was hidden when they
// were not). A new in/out item is named after its item def
// (RegisterWrite: registerWrite); a second of one item def is named by the
// user, never `_2` (the user, 2026-12-05). A new internal item is named
// after its item def too (spiWrite, spiWrite2), its name selected to type
// over. Values show and take hex (0x0F); the file keeps them as numbers.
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
import * as partActionSteps from "./partactionsteps.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";

const DIRECTIONS = [
  ["in", "in"],
  ["out", "out"],
];
/** A draft's direction for an internal item (no direction: `item name : ItemDef;`). */
const OWN = "own";
const GIVEN_HEADINGS = ["Direction", "Item def", "Item", ""];
const INTERNAL_HEADINGS = ["Item def", "Item", "Values", ""];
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
  partActionSteps.clearStepDrafts();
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
  return actionDefNamesOf(defName).filter(
    (name) => problemsOf(defName, name).length,
  ).length;
}

function performsOf(defName) {
  const definition = model.partDef(defName);
  return (definition && definition.performs) || [];
}

/** Whether the part def owns the action def: then it has own items and steps. */
function isOwned(defName, name) {
  return ownedActionDefs(defName).includes(name);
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

/** The items it gets and gives (in, out). */
function itemsOf(name) {
  const definition = model.definition(name);
  return (definition && definition.parameters) || [];
}

/** Its own items (schema 0.16), which its steps send. */
function ownItemsOf(name) {
  const definition = model.definition(name);
  return (definition && definition.items) || [];
}

function problemsOf(defName, name) {
  if (isEmpty(name)) return ["gets and gives nothing yet"];
  const untyped = itemsOf(name)
    .filter((item) => !item.type)
    .map((item) => `${item.name} has no item def`);
  if (!isOwned(defName, name)) return untyped;
  return [...untyped, ...partActionSteps.stepProblems(defName, name)];
}

/** No items of any kind, and no steps. */
function isEmpty(name) {
  const steps = model.definition(name).steps || [];
  return !itemsOf(name).length && !ownItemsOf(name).length && !steps.length;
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
  block.append(givenSection(defName, name));
  if (!isOwned(defName, name)) return block;
  block.append(
    internalSection(defName, name),
    partActionSteps.stepsSection(defName, name, { redraw: () => redraw() }),
  );
  return block;
}

/** The items it gets and gives: in and out (what it is handed, what it hands back). */
function givenSection(defName, name) {
  const section = dom.element("div", "pd-section");
  const rows = itemsOf(name).map((item) => itemRow(name, item));
  const draftRows = draftsOfKind(name, isGivenDraft).map((draft) =>
    draftRow(defName, name, draft),
  );
  section.append(
    dom.element("div", "pd-section-title", "Items it gets and gives"),
    tableOf(GIVEN_HEADINGS, [...rows, ...draftRows]),
    addItemButton(name, {
      direction: "in",
      role: "newDirection",
      button: "addGivenItem",
    }),
  );
  return section;
}

/** Its internal items (schema 0.16): its own, with values, which its steps send. */
function internalSection(defName, name) {
  const section = dom.element("div", "pd-section");
  const rows = ownItemsOf(name).map((item) => ownItemRow(name, item));
  const draftRows = draftsOfKind(name, isInternalDraft).map((draft) =>
    internalDraftRow(defName, name, draft),
  );
  section.append(
    dom.element("div", "pd-section-title", "Internal items"),
    tableOf(INTERNAL_HEADINGS, [...rows, ...draftRows]),
    addItemButton(name, {
      direction: OWN,
      role: "newInternalItemDef",
      button: "addInternalItem",
    }),
  );
  return section;
}

function draftsOfKind(name, isKind) {
  return (drafts.get(name) || []).filter(isKind);
}

function isGivenDraft(draft) {
  return draft.direction !== OWN;
}

function isInternalDraft(draft) {
  return draft.direction === OWN;
}

function groupHeading(defName, name) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  const shownName = model.nameFrom(name, defName);
  heading.append(dom.element("b", "", shownName));
  heading.append(dom.element("span", "pa-kinds", headingText(defName, name)));
  const problems = problemsOf(defName, name);
  if (problems.length)
    heading.append(
      dom.element("span", "pk-problems", `⚠ ${problems.join("; ")}`),
    );
  heading.append(dom.element("span", "pa-used", ""));
  heading.append(...headingButtons(defName, name, shownName));
  return heading;
}

/** Copy…, Rename…, ✕. */
function headingButtons(defName, name, shownName) {
  return [
    dom.button("Copy…", `Copy ${shownName} under a new name`, () =>
      copyActionDef(defName, name),
    ),
    dom.button("Rename…", `Rename ${shownName}`, () => renameActionDef(name)),
    dom.button("✕", `Delete ${shownName} from ${defName}`, () =>
      deleteActionDef(defName, name),
    ),
  ];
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

function tableOf(headings, rows) {
  const table = dom.element("table", "pa-table");
  const head = dom.element("thead");
  const headRow = dom.element("tr");
  for (const text of headings) headRow.append(dom.element("th", "", text));
  head.append(headRow);
  const body = dom.element("tbody");
  body.append(...rows);
  table.append(head, body);
  return table;
}

function itemRow(name, item) {
  const row = dom.element("tr", item.type ? "pa-row" : "pa-row pk-todo");
  row.dataset.item = item.name;
  row.append(dom.element("td", "", item.direction));
  row.append(dom.element("td", "", model.typeKey(item) || "⚠ none"));
  row.append(dom.element("td", "pa-item-name", item.name));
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
  row.append(cellOf(direction), cellOf(itemDef), dom.element("td"));
  row.append(cellOf(discardButton(name, draft)));
  return row;
}

/** + Item's row under Internal items: the item def, which saves it (named after it, the name selected to type over). */
function internalDraftRow(defName, name, draft) {
  const row = dom.element("tr", "pa-row pa-draft");
  const itemDef = itemDefPicker(defName, draft);
  itemDef.dataset.role = `${name}|newInternalItemDef`;
  itemDef.onchange = () => pickItemDef(name, draft, itemDef.value);
  row.append(cellOf(itemDef), dom.element("td"), dom.element("td"));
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
  const way = carriedWay(draft.direction);
  const carried = portItems.itemDefsCarried(defName, way);
  if (draft.everyItemDef || !carried.size) return everyItemDefPicker();
  const carriedGroup = {
    label: `Carried ${way} by its ports`,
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

/** The way its ports carry an item: an own item is sent, so out. */
function carriedWay(direction) {
  return direction === OWN ? "out" : direction;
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

/** + Item: a new row of the section's kind (`kind`: {direction, role to focus, the button's own role}). */
function addItemButton(name, kind) {
  const holder = dom.element("div", "pa-add");
  const title =
    kind.direction === OWN
      ? `An item of ${name}'s own, which its steps send`
      : `An item ${name} gets or gives`;
  const made = dom.button("+ Item", title, () => {
    const list = drafts.get(name) || [];
    list.push({ direction: kind.direction });
    drafts.set(name, list);
    redraw();
    focusRole(`${name}|${kind.role}`);
  });
  made.dataset.role = `${name}|${kind.button}`;
  holder.append(made);
  return holder;
}

function discardDraft(name, draft) {
  const list = drafts.get(name) || [];
  list.splice(list.indexOf(draft), 1);
}

/** The item, named after its item def (RegisterWrite: registerWrite); if that name is taken, the user names it. */
async function addItem(name, draft, itemDef) {
  if (!itemDef) return;
  if (draft.direction === OWN) {
    addOwnItem(name, draft, itemDef);
    return;
  }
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

/** An own item, named after its item def; its name selected to type over. */
async function addOwnItem(name, draft, itemDef) {
  discardDraft(name, draft);
  const result = await store.applyOp("add_body_item", {
    action: name,
    type: itemDef,
  });
  if (!result) return;
  redraw();
  const field = roleElement(`${name}|item|${result.data.name}`);
  if (!field) return;
  field.focus();
  field.select();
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
  const element = roleElement(role);
  if (element) element.focus();
}

function roleElement(role) {
  return document.querySelector(`#paBody [data-role="${CSS.escape(role)}"]`);
}

// ------------------------------------------------------------------ own items

/** An internal item: its item def, its name to edit, its values. */
function ownItemRow(name, item) {
  const row = dom.element("tr", "pa-row");
  row.dataset.item = item.name;
  row.append(dom.element("td", "", model.typeKey(item)));
  row.append(cellOf(nameField(name, item)), valuesCell(name, item));
  const remove = dom.button("✕", `Remove ${item.name} from ${name}`, () =>
    removeOwnItem(name, item),
  );
  remove.tabIndex = -1; // Tab goes from the last value to the next row's name (the user, 2026-12-12)
  row.append(cellOf(remove));
  return row;
}

function nameField(name, item) {
  const field = dom.input("name", item.name);
  field.className = "pa-item-field";
  field.dataset.role = `${name}|item|${item.name}`;
  field.onchange = () => renameOwnItem(name, item, field);
  return field;
}

function renameOwnItem(name, item, field) {
  const wanted = field.value.trim();
  if (!state.NAME_RE.test(wanted)) {
    field.value = item.name;
    return;
  }
  store.applyOp("set_body_item", {
    action: name,
    item: item.name,
    name: wanted,
  });
}

/** "address [0x0F] data [0x04]": a field for each attribute of its item def. */
function valuesCell(name, item) {
  const cell = dom.element("td", "pa-values");
  for (const attribute of attributeNames(model.typeKey(item)))
    cell.append(valueField(name, item, attribute));
  return cell;
}

/** The attributes of an item def and of those it specializes. */
function attributeNames(itemDef) {
  return model
    .itemDefLine(itemDef)
    .flatMap((each) => (model.definition(each) || {}).attributes || [])
    .map((attribute) => attribute.name);
}

function valueField(name, item, attribute) {
  const holder = dom.element("label", "pa-value", `${attribute} `);
  const value = (item.values || {})[attribute];
  const field = dom.input("0x…", value === undefined ? "" : asHex(value));
  field.dataset.role = `${name}|value|${item.name}|${attribute}`;
  field.onchange = () => setValue(name, item, { attribute, field });
  holder.append(field);
  return holder;
}

/** 15 -> "0x0F": hex, an even number of digits. */
export function asHex(value) {
  const digits = value.toString(16).toUpperCase();
  return `0x${digits.length % 2 ? "0" + digits : digits}`;
}

/** "0x0F" or "15" -> 15; "" -> null (no value); anything else -> NaN. */
export function fromText(text) {
  const trimmed = text.trim();
  if (!trimmed) return null;
  if (/^0x[0-9a-f]+$/i.test(trimmed)) return parseInt(trimmed.slice(2), 16);
  if (/^[0-9]+$/.test(trimmed)) return parseInt(trimmed, 10);
  return Number.NaN;
}

function setValue(name, item, change) {
  const number = fromText(change.field.value);
  if (Number.isNaN(number)) {
    change.field.classList.add("at-missing");
    change.field.title = "a number: 0x0F or 15";
    return;
  }
  store.applyOp("set_body_item", {
    action: name,
    item: item.name,
    values: { [change.attribute]: number },
  });
}

function removeOwnItem(name, item) {
  const question = `Remove ${item.name} from ${name}? The steps that send it go too.`;
  if (!confirm(question)) return;
  store.applyOp("delete_body_item", { action: name, item: item.name });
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

/**
 * Copy…: the action def again under a new name, owned by this part def, with
 * its items, values and steps (the user, 2026-12-12: a crossbar's
 * ForwardWriteM0 copied for M1, its port changed). It is performed under its
 * own name with no question asked ("there doesn't seem to be a decision I
 * need to make there"): forwardWriteM1 moves to it if it performed the
 * original, else a new perform is made. The name's ending (M0) is selected
 * to type over.
 */
async function copyActionDef(defName, name) {
  const shownName = model.nameFrom(name, defName);
  const field = dom.input("a new name", shownName);
  const asked = formDialog.askInDialog(copyDialog(defName, shownName, field));
  selectEnding(field);
  if ((await asked) !== "ok") return;
  store.applyOp("copy_action_def", {
    def: defName,
    action: name,
    name: field.value.trim(),
  });
}

function copyDialog(defName, shownName, field) {
  return {
    title: `Copy ${shownName}`,
    hint: "It copies the description, the items it gets and gives, its internal items with their values, and its steps. It is performed under its own name (ForwardWriteM1: forwardWriteM1); a perform of this one by that name moves to the copy.",
    body: [formDialog.labelled("New action def", field)],
    canSave: () =>
      field.value.trim() !== shownName &&
      isNewInPartDef(defName, field.value.trim()),
    focus: field,
    okText: "Copy",
    className: "pa-dialog",
  };
}

/** Select a name's ending to type over: ForwardWrite[M0], Step[2]; else put the cursor at the end. */
function selectEnding(field) {
  const ending = /[A-Z]?\d+$/.exec(field.value);
  const start = ending ? ending.index : field.value.length;
  field.setSelectionRange(start, field.value.length);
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
