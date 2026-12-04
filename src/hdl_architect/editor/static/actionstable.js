// HA 2: the Actions tab of the sequence view: the table that edits a
// performed action (HANDOFF decision 13, like timing arcs). Each action of
// its action def is a row: the part usage that performs it, which of the
// part's perform actions it is (forwardWrite_M2: the user, 2026-11-29, "I
// get three forwardWrite options and I can't tell them apart"; its action
// def follows), and the ports its items come in by (ingress) and go out by
// (egress).
// Between the rows are the hops (actionhops.js): the item that goes from one
// action to the next over a wire, chosen once for both ends. The actions are
// added by walking the sheet (actionwalk.js); [+ Action] adds one by hand.
import * as actionHops from "./actionhops.js";
import * as actions from "./actions.js";
import * as dom from "./dom.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";
import * as walkNext from "./walknext.js";

const INGRESS = "in";
const EGRESS = "out";
const DEFINE_ACTIONS = "(define actions)";
const NOT_PERFORMED = "not performed";
/** Part kinds that bring their own actions (core/action_ops.py, IP_KINDS). */
const IP_KINDS = new Set(["VendorIp", "UserIp", "HardMacro"]);

const COLUMNS = [
  "#",
  "Part usage",
  "Action",
  "Ingress port",
  "Egress port",
  "Status",
];

/** The performed action shown: its perform's name on the open sheet. */
let shownAction = null;
/** Rows added with [+ Action], not saved until their action def is chosen: {part}. */
const drafts = [];

// ------------------------------------------------------------------ drawing

/** Draw the table of a performed action of the open sheet. */
export function renderActionsTable(actionName) {
  actionHops.showHopsOf(actionName, redraw);
  if (actionName !== shownAction) drafts.length = 0;
  shownAction = actionName;
  const holder = svg.$("actionsTable");
  holder.innerHTML = "";
  const action = actions.sheetAction(actionName);
  if (!action) return;
  holder.append(tableOf(action), addActionLine(), ownItemsLine(action));
}

function redraw() {
  renderActionsTable(shownAction);
}

function tableOf(action) {
  const table = dom.element("table", "at-table");
  const body = dom.element("tbody");
  action.steps.forEach((step, index) => {
    body.append(...rowsOf({ action, step, index }));
  });
  for (const draft of drafts) body.append(draftRow(draft));
  table.append(headOf(), body);
  return table;
}

function headOf() {
  const head = dom.element("thead");
  const names = dom.element("tr");
  for (const name of COLUMNS) names.append(dom.element("th", "", name));
  head.append(names);
  return head;
}

/** An action's row, with the hops into it before and those out of it after. */
function rowsOf(place) {
  return [
    ...actionHops.hopRowsBefore(place),
    actionRow(place),
    ...actionHops.hopRowsAfter(place),
  ];
}

function actionRow(place) {
  const row = dom.element("tr", "at-line");
  row.dataset.step = place.step.name;
  row.append(
    numberCell(place),
    partCell(place),
    performCell(place),
    portsCell(place, INGRESS),
    portsCell(place, EGRESS),
    statusCell(place),
  );
  row.oncontextmenu = (event) => rowMenu(event, place);
  return row;
}

// ------------------------------------------------------------------ the action's cells

/** "1", with ↑ ↓ to move the action in the order, and ✕ to delete it. */
function numberCell(place) {
  const cell = dom.element("td", "at-number", `${place.index + 1}`);
  cell.append(
    dom.button("↑", "Move up", () => moveAction(place, -1)),
    dom.button("↓", "Move down", () => moveAction(place, 1)),
    dom.button("✕", "Delete this action", () => deleteAction(place)),
  );
  return cell;
}

function partCell(place) {
  const cell = dom.element("td");
  const options = [["", "—"], ...partOptions()];
  const select = dom.picker(options, place.step.part || "");
  select.dataset.role = `${place.step.name}|part`;
  select.onchange = () => setPart(place, select.value);
  cell.append(select);
  return cell;
}

/** Which of its part's perform actions the step is (forwardWrite_M2); its action def follows. */
function performCell(place) {
  const cell = dom.element("td", "at-name");
  const select = dom.groupedPicker(
    performGroups(place.step),
    currentPerform(place.step),
  );
  select.dataset.role = `${place.step.name}|perform`;
  select.title = `step ${place.step.name} : ${place.step.actionDef}`;
  select.onchange = () => setPerform(place, select.value);
  cell.append(select);
  return cell;
}

/** What the part performs (define first: no other action, nor a new one, here). */
function performGroups(step) {
  return [
    {
      label: `Performed by ${step.part || "no part"}`,
      names: performNames(step.partDef),
      extra: [[DEFINE_ACTIONS, `Define actions of ${step.part}…`]],
    },
  ];
}

function performNames(defName) {
  const definition = defName && model.partDef(defName);
  if (!definition) return [];
  return (definition.performs || []).map((perform) => perform.name);
}

/** The perform action it is: the one it is allocated to, else its part's first of its action def. */
function currentPerform(step) {
  if (step.performedAs) return step.performedAs;
  const definition = step.partDef && model.partDef(step.partDef);
  const first = ((definition && definition.performs) || []).find(
    (perform) => model.unqualifiedName(perform.type) === step.actionDef,
  );
  return first ? first.name : "";
}

/** The action def of a perform action of the part. */
function actionDefOf(defName, performName) {
  const perform = (model.partDef(defName).performs || []).find(
    (each) => each.name === performName,
  );
  return model.unqualifiedName(perform.type);
}

function composedName() {
  return actions.sheetAction(shownAction).actionDef;
}

/** The ports of the action's items one way. */
function portsCell(place, direction) {
  const cell = dom.element("td", "at-ports");
  const lines = place.step.items.filter((line) => line.direction === direction);
  for (const line of lines) cell.append(linePort(place, line));
  return cell;
}

/** A port the action uses (right-click: no port, remove the item, ...). */
function linePort(place, line) {
  const tag = dom.element("div", "at-port", portText(place.step, line));
  tag.title = model.itemText(line.item, line.itemType);
  if (!line.port) tag.classList.add("at-muted");
  tag.oncontextmenu = (event) => lineMenu(event, place, line);
  return tag;
}

function portText(step, line) {
  if (!line.port) return `${model.itemText(line.item, line.itemType)}, no port`;
  return actionHops.portLabel(step.partDef, line.port);
}

function statusCell(place) {
  const cell = dom.element("td", "at-status", place.step.status);
  const missing = missingText(place);
  if (missing) dom.markMissing(cell, missing);
  return cell;
}

/** Why the action has ⚠: an item with no wire, or an ingress nothing feeds. */
function missingText(place) {
  const name = place.step.name;
  const unwired = place.action.flows.filter(
    (flow) =>
      flow.wired === false && (flow.source === name || flow.target === name),
  );
  if (unwired.length) return "an item it gets or gives has no wire";
  const unfed = place.step.items.filter(
    (line) => line.direction === INGRESS && line.port && !isFed(place, line),
  );
  if (unfed.length) return "nothing feeds an item it gets";
  return "";
}

function isFed(place, line) {
  return place.action.flows.some(
    (flow) => flow.target === place.step.name && flow.targetItem === line.item,
  );
}

// ------------------------------------------------------------------ a row not saved yet

/** [+ Action], and how to build the table from the sheet instead. */
function addActionLine() {
  const holder = dom.element("div", "at-add");
  const add = dom.button(
    "+ Action",
    "Add a row: its part usage, then which of its perform actions",
    addDraft,
  );
  add.id = "atAddAction";
  const hint =
    "Or walk the sheet above: click the sheet port the request comes in by, " +
    "then each part it reaches.";
  holder.append(add, dom.element("span", "at-muted", hint));
  return holder;
}

/**
 * A row of [+ Action], not saved yet. It follows the walk (the user,
 * 2026-11-29: "filter the part usage to match what is possible"): after the
 * last action's open exit, the part is the one its wire leads to, filled
 * in, and the Action list offers what that part does with what comes in
 * there; before the first action, any part, and its actions to start with.
 * Picking one is a walk step: linked to the action before. Once the walk is
 * done (no open exit), any part and any of its perform actions.
 */
function draftRow(draft) {
  const place = draftPlace();
  if (place.kind === "next") draft.part = place.here.at.part;
  const row = dom.element("tr", "at-line at-draft");
  const index = drafts.indexOf(draft);
  const number = dom.element("td", "at-number", `${draftNumber(index)}`);
  number.append(dom.button("✕", "Discard this row", () => discardDraft(draft)));
  const hint = dom.element("td", "at-muted", draftHint(draft, place));
  hint.colSpan = 3;
  row.append(number, draftPartCell(draft, place));
  row.append(draftPerformCell(draft, place), hint);
  return row;
}

/** {kind: "next", here} after an open exit; "start" before any action; "free" after the walk. */
function draftPlace() {
  const action = actions.sheetAction(shownAction);
  const next = walkNext.nextAfter(action, null);
  if (next) return { kind: "next", here: next };
  if (!action.steps.length) return { kind: "start" };
  return { kind: "free" };
}

function draftNumber(index) {
  return actions.sheetAction(shownAction).steps.length + index + 1;
}

function draftHint(draft, place) {
  if (place.kind === "next") {
    const defName = draftPerformer(draft).partDef;
    const port = actionHops.portLabel(defName, place.here.at.port);
    return `Next: ${draft.part}, in by ${port}. Choose what it does.`;
  }
  if (!draft.part) return "Choose the part usage that performs it.";
  return `Choose which of ${draft.part}'s perform actions it is.`;
}

/** The part: the one the walk leads to (the only choice), else any part of the sheet. */
function draftPartCell(draft, place) {
  const cell = dom.element("td");
  const options =
    place.kind === "next"
      ? [[draft.part, partText(draft.part)]]
      : [["", "choose…"], ...partOptions()];
  const select = dom.picker(options, draft.part);
  select.dataset.role = `draft${drafts.indexOf(draft)}|part`;
  select.onchange = () => {
    draft.part = select.value;
    redraw();
  };
  cell.append(select);
  return cell;
}

function draftPerformCell(draft, place) {
  const cell = dom.element("td");
  if (!draft.part) return cell;
  const select =
    place.kind === "free"
      ? freePerformPicker(draft)
      : walkPerformPicker(draft, place);
  select.dataset.role = `draft${drafts.indexOf(draft)}|perform`;
  cell.append(select);
  return cell;
}

/** After the walk: any of the part's perform actions (add_step, not linked). */
function freePerformPicker(draft) {
  const select = dom.groupedPicker(performGroups(draftPerformer(draft)), "");
  select.onchange = () => chooseDraftPerform(draft, select.value);
  return select;
}

/** On the walk: what the part does with what comes in ("forwardWrite_M2 → M2"). */
function walkPerformPicker(draft, place) {
  const defName = draftPerformer(draft).partDef;
  const choices =
    place.kind === "next"
      ? walkNext.choicesAt(defName, place.here.at.port, place.here.arriving)
      : walkNext.allChoices(defName);
  const options = choices.map((choice, index) => [
    String(index),
    walkNext.choiceLabel(defName, choice),
  ]);
  const select = dom.groupedPicker(
    [{ label: `Performed by ${draft.part}`, names: [], extra: options }],
    "",
  );
  select.append(new Option(`Define actions of ${draft.part}…`, DEFINE_ACTIONS));
  select.onchange = () => walkDraft(draft, place, choices[select.value]);
  return select;
}

/** The pick as a walk step: fed by the action before (or starting at the part). */
function walkDraft(draft, place, choice) {
  if (!choice) {
    askedPerform(DEFINE_ACTIONS, draftPerformer(draft));
    redraw();
    return;
  }
  const here =
    place.kind === "next"
      ? place.here
      : {
          from: { step: null, port: null },
          at: { part: draft.part, port: null },
        };
  store.applyOp("walk_step", walkArgs(here, choice), () =>
    drafts.splice(drafts.indexOf(draft), 1),
  );
}

function walkArgs(here, choice) {
  const args = {
    sheet: state.editor.sheet,
    perform: shownAction,
    from: here.from,
    at: here.at,
    action: choice.actionDef,
    performedAs: choice.performedAs,
  };
  if (choice.exit) args.exit = choice.exit;
  return args;
}

function partOptions() {
  return model
    .partsOf(state.editor.sheet)
    .map((part) => [part.name, partText(part.name)]);
}

function partText(partName) {
  const type = model.partType(state.editor.sheet, partName);
  return `${partName} : ${model.unqualifiedName(type || "")}`;
}

// ------------------------------------------------------------------ the action's own items

/** "ReadTemperature's own items": what it gets and gives as a whole, with ✕ on those nothing uses. */
function ownItemsLine(action) {
  const line = dom.element("div", "at-own");
  if (!action.items.length) return line;
  line.append(
    dom.element("span", "at-muted", `${action.actionDef}'s own items: `),
  );
  for (const item of action.items) line.append(ownItem(action, item));
  return line;
}

function ownItem(action, item) {
  const tag = dom.element("span", "at-own-item", ownItemText(item));
  if (isOwnItemUsed(action, item)) return tag;
  tag.classList.add("at-muted");
  tag.title = "Nothing uses it";
  tag.append(
    dom.button("✕", "Remove it from the action def", () =>
      removeOwnItem(action, item),
    ),
  );
  return tag;
}

function ownItemText(item) {
  const way = item.direction === INGRESS ? "gets" : "gives";
  return `${way} ${model.itemText(item.item, item.itemType)}`;
}

function isOwnItemUsed(action, item) {
  return action.flows.some(
    (flow) =>
      (flow.source === null && flow.sourceItem === item.item) ||
      (flow.target === null && flow.targetItem === item.item),
  );
}

// ------------------------------------------------------------------ menus

function rowMenu(event, place) {
  event.preventDefault();
  const items = [
    { head: `${place.step.name} : ${place.step.actionDef}` },
    { label: "Move up", act: () => moveAction(place, -1) },
    { label: "Move down", act: () => moveAction(place, 1) },
    { label: "Delete action", act: () => deleteAction(place) },
  ];
  if (place.step.partDef && model.isSheet(place.step.partDef))
    items.push({
      label: `Open ${place.step.partDef} (to break it down)`,
      act: () => openPerformer(place),
    });
  menus.menu(event.clientX, event.clientY, items);
}

function lineMenu(event, place, line) {
  event.preventDefault();
  event.stopPropagation();
  if (!canChangeItems(place.step)) return;
  const items = [
    ...itemEntries(place, line),
    ...unusedPortItemEntries(place, line),
  ];
  menus.menu(event.clientX, event.clientY, items);
}

function itemEntries(place, line) {
  const entries = [{ head: model.itemText(line.item, line.itemType) }];
  if (line.port)
    entries.push({ label: "No port", act: () => clearLine(place, line) });
  entries.push({
    label: `Remove ${line.item} from ${place.step.actionDef}`,
    act: () => removeItem(place, line),
  });
  return entries;
}

/** The line's port's items that no flow of the performer uses: to remove. */
function unusedPortItemEntries(place, line) {
  const port = model
    .portsOfDef(place.step.partDef)
    .find((usage) => model.portId(usage) === line.port);
  if (!port) return [];
  const unused = (port.items || []).filter(
    (item) => !isPortItemUsed(place.step.partDef, portItemRef(port, item)),
  );
  return unused.map((item) => ({
    label: `Remove unused ${model.itemText(item.name, item.type)} from port ${model.shown(port)}`,
    act: () => removePortItem(place, portItemRef(port, item)),
  }));
}

function portItemRef(port, item) {
  return `${model.portId(port)}.${item.name}`;
}

function isPortItemUsed(defName, ref) {
  const flows = model.partDef(defName).flows || [];
  return flows.some((flow) => flow.from === ref || flow.to === ref);
}

// ------------------------------------------------------------------ edits

function where(place) {
  return {
    sheet: state.editor.sheet,
    perform: shownAction,
    step: place.step.name,
  };
}

function moveAction(place, offset) {
  const index = place.index + offset;
  if (index < 0 || index >= place.action.steps.length) return;
  store.applyOp("move_step", { ...where(place), index });
}

function setPart(place, part) {
  if (!part) return;
  store.applyOp("set_step_part", { ...where(place), part });
}

function setPerform(place, value) {
  const performedAs = askedPerform(value, place.step);
  if (!performedAs) {
    redraw();
    return;
  }
  store.applyOp("set_step_perform", { ...where(place), performedAs });
}

/** The perform action chosen; "Define actions of …" opens the part's window instead. */
function askedPerform(value, performer) {
  if (value !== DEFINE_ACTIONS) return value;
  partActionsWindow.openPartActions(
    performer.part,
    performer.partDef,
    "actionDefs",
  );
  return null;
}

/** No port: the line's item no longer says which port it uses, and loses its links. */
function clearLine(place, line) {
  const args = { ...where(place), direction: line.direction, item: line.item };
  store.applyOp("set_action_end", args);
}

function removeItem(place, line) {
  const question =
    `Remove ${line.item} from ${place.step.actionDef}? Every use of ` +
    `${place.step.actionDef} loses it, with its links.`;
  if (!confirm(question)) return;
  store.applyOp("delete_action_item", {
    action: place.step.actionDef,
    item: line.item,
  });
}

function deleteAction(place) {
  if (!confirm(`Delete ${place.step.name} from ${composedName()}?`)) return;
  store.applyOp("delete_step", where(place));
}

function openPerformer(place) {
  sequenceView.closeSequence();
  interaction.openSheet(place.step.partDef);
}

function addDraft() {
  drafts.push({ part: "" });
  redraw();
}

function discardDraft(draft) {
  drafts.splice(drafts.indexOf(draft), 1);
  redraw();
}

function draftPerformer(draft) {
  return {
    part: draft.part,
    partDef: model.partType(state.editor.sheet, draft.part),
  };
}

/** The draft's perform action makes the step, named after it (forwardWrite_M2). */
function chooseDraftPerform(draft, value) {
  const performer = draftPerformer(draft);
  const performedAs = askedPerform(value, performer);
  if (!performedAs) {
    redraw();
    return;
  }
  const args = {
    sheet: state.editor.sheet,
    perform: shownAction,
    name: uniqueActionName(performedAs),
    part: draft.part,
    action: actionDefOf(performer.partDef, performedAs),
    performedAs,
  };
  store.applyOp("add_step", args, () =>
    drafts.splice(drafts.indexOf(draft), 1),
  );
}

/** `base`, or base_2, base_3, ... if an action of that name exists. */
function uniqueActionName(base) {
  const taken = new Set(
    actions.sheetAction(shownAction).steps.map((step) => step.name),
  );
  let name = base;
  for (let number = 2; taken.has(name); number++) name = `${base}_${number}`;
  return name;
}

function removePortItem(place, ref) {
  store.applyOp("delete_port_item", { def: place.step.partDef, item: ref });
}

function removeOwnItem(action, item) {
  const question = `Remove ${item.item} from ${action.actionDef}?`;
  if (!confirm(question)) return;
  store.applyOp("delete_action_item", {
    action: action.actionDef,
    item: item.item,
  });
}

// ------------------------------------------------------------------ helpers

function canChangeItems(step) {
  if (!step.part || step.status === NOT_PERFORMED) return false;
  return !isIp(step.partDef);
}

function isIp(defName) {
  return IP_KINDS.has(model.kindOf(defName || ""));
}
