// HA 2: the Steps of an action def the part def owns, on the Action defs
// tab (partactiondefstab.js): the mockup the user accepted 2026-12-12.
//
//   Steps      [✓] Repeat: after the last step, wait again from the top
//      When  [prepare_tune ▾] [Assert      ▾]                   ↑ ↓ ✕
//    ▸ Then  [dac_spi      ▾] [tuneMode    ▾]   (the current line) ↑ ↓ ✕
//      And   [transmit     ▾] [transmitOff ▾]                   ↑ ↓ ✕
//      [+ When] [+ Then] [+ And]   (insert after the current line)
//
// The line last focused is the current one (highlighted): + When, + Then,
// + And and Enter insert after it, or at the end when there is none.
// Alt+↑ / Alt+↓ (or ↑ ↓) move a line, as in the Scenarios window; an And
// that no longer follows a Then becomes one (the user, 2026-12-12). A
// Then's or an And's word is a list that swaps the two (the user,
// 2026-12-12); a click in the space at a line's left picks it.
//
// The lines are the Gherkin reading of the SysML steps (actionbody.js); each
// change writes the whole body (set_action_body). The port comes first
// (the user, 2026-12-12: "When prepare_tune Assert"), and narrows the item:
// a When's item def arriving on it, a Then's internal item it can send. A
// new line is kept here until both are chosen; the item fills in when only
// one fits. Enter on a line's item adds another line of the same kind.
//
// A Then's or an And's port list ends with (internal) (the user,
// 2026-12-29): something the part does inside itself, with no port. Its
// item becomes a text field; the text is the step (no name shown).
import * as actionBody from "./actionbody.js";
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as store from "./store.js";

const KIND_LABELS = { when: "When", then: "Then", and: "And" };
const REPEAT_TEXT = "Repeat: after the last step, wait again from the top";

/** New lines, not saved until their item and port are chosen: action def -> [line]. A draft's `at` is the place it will take among the saved lines. */
const drafts = new Map();
/** The current line: action def -> {index} (saved) or {draft}. */
const current = new Map();
/** Repeat for a body that has no steps yet: action def -> boolean (ticked unless unticked). */
const repeatWanted = new Map();
/** The window's redraw, given with the tab. */
let redraw = () => {};

export function clearStepDrafts() {
  drafts.clear();
  repeatWanted.clear();
  current.clear();
}

function draftsOf(name) {
  if (!drafts.has(name)) drafts.set(name, []);
  return drafts.get(name);
}

/** The body as read: {repeat, lines}, or null if it cannot be shown as lines. */
export function readingOfDef(name) {
  const reading = actionBody.readingOf(model.definition(name).steps || []);
  if (reading && !reading.lines.length)
    reading.repeat = repeatWanted.get(name) !== false;
  return reading;
}

/** Every problem of the body, for the heading's ⚠. */
export function stepProblems(defName, name) {
  const action = model.definition(name);
  const reading = readingOfDef(name);
  if (!reading) return [];
  const lines = reading.lines
    .map((each) => actionBody.lineProblem(defName, action, each))
    .filter(Boolean);
  return [...lines, ...actionBody.bodyProblems(action, reading)];
}

// ------------------------------------------------------------------ the section

/** The Steps section of an action def this part def owns. */
export function stepsSection(defName, name, window) {
  redraw = window.redraw;
  const section = dom.element("div", "pd-section ps-steps");
  section.append(dom.element("div", "pd-section-title", "Steps"));
  const reading = readingOfDef(name);
  if (!reading) {
    section.append(unreadableNote());
    return section;
  }
  const where = { defName, name, reading };
  section.append(repeatBox(where), linesTable(where), addButtons(where));
  return section;
}

function unreadableNote() {
  return dom.element(
    "div",
    "hint-s",
    "These steps cannot be shown as When / Then lines (a fork that waits, or a loop inside): they are kept as they are.",
  );
}

function repeatBox(where) {
  const label = dom.element("label", "ps-repeat");
  const box = dom.element("input");
  box.type = "checkbox";
  box.checked = where.reading.repeat;
  box.dataset.role = `${where.name}|repeat`;
  box.onchange = () => setRepeat(where, box.checked);
  label.append(box, ` ${REPEAT_TEXT}`);
  return label;
}

function setRepeat(where, repeat) {
  repeatWanted.set(where.name, repeat);
  if (!where.reading.lines.length) return;
  save(where, where.reading.lines, repeat);
}

/** The saved lines, each draft shown at the place it will take. */
function linesTable(where) {
  const table = dom.element("table", "pa-table ps-lines");
  const body = dom.element("tbody");
  const lines = where.reading.lines;
  for (let index = 0; index <= lines.length; index++) {
    for (const draft of draftsAt(where, index))
      body.append(lineRow(where, draft, { draft }));
    if (index < lines.length)
      body.append(lineRow(where, lines[index], { index }));
  }
  table.append(body);
  return table;
}

function draftsAt(where, index) {
  return draftsOf(where.name).filter((draft) => draft.at === index);
}

// ------------------------------------------------------------------ a line

/** One line: When/Then/And, its port, its item, its ⚠, ✕. `place` is {index} (saved) or {draft}. */
function lineRow(where, each, place) {
  const row = dom.element("tr", place.draft ? "pa-row pa-draft" : "pa-row");
  row.dataset.line = place.draft ? "draft" : String(place.index);
  row.classList.toggle("cur", isCurrent(where, place));
  row.addEventListener("focusin", () => makeCurrent(where, place, row));
  row.onkeydown = (event) => moveByKey(where, place, event);
  row.append(gripCell(where, place), kindCell(where, each, place));
  row.append(portCell(where, each, place), itemCell(where, each, place));
  row.append(problemCell(where, each, place));
  row.append(buttonsCell(where, each, place));
  return row;
}

/** The space at the left: a click here makes the line current without opening a list, ready for Alt+↑ / Alt+↓. */
function gripCell(where, place) {
  const cell = dom.element("td", "ps-grip");
  cell.tabIndex = -1;
  cell.dataset.role = roleOf(where, place, "grip");
  cell.title = "Pick this line (Alt+↑ / Alt+↓ move it)";
  return cell;
}

/** When, as text (a When is not turned into a Then: its port's direction differs); Then or And, a list to swap them. */
function kindCell(where, each, place) {
  if (each.kind === actionBody.WHEN) {
    const cell = dom.element("td", "ps-kind", KIND_LABELS[each.kind]);
    cell.tabIndex = -1;
    cell.dataset.role = roleOf(where, place, "kind");
    return cell;
  }
  const cell = dom.element("td", "ps-kind");
  const kindPicker = dom.picker(kindChoices(where, place), each.kind);
  kindPicker.dataset.role = roleOf(where, place, "kind");
  kindPicker.title =
    "Then: on its own, after the line above. And: together with the Then above.";
  kindPicker.onchange = () =>
    changeKind(where, place, { ...each, kind: kindPicker.value });
  cell.append(kindPicker);
  return cell;
}

/** Then, and And only when the line above is a Then or an And. */
function kindChoices(where, place) {
  const choices = [[actionBody.THEN, KIND_LABELS.then]];
  if (actionBody.canFollow(lineAbove(where, place)))
    choices.push([actionBody.AND, KIND_LABELS.and]);
  return choices;
}

function lineAbove(where, place) {
  const index = place.draft ? place.draft.at : place.index;
  return where.reading.lines[index - 1];
}

/** The port, first (the user, 2026-12-12: "When prepare_tune Assert"): what it carries narrows the item. */
function portCell(where, each, place) {
  const cell = dom.element("td", "ps-port");
  const portPicker = withChoose(portChoices(where, each), each.via || "");
  portPicker.dataset.role = roleOf(where, place, "port");
  portPicker.onchange = () =>
    changeLine(where, place, { ...each, via: portPicker.value });
  cell.append(portPicker);
  return cell;
}

/** The ports that carry anything that way (in for a When, out for a Then); the one it names, even if not. */
function portChoices(where, each) {
  const direction = actionBody.directionOf(each.kind);
  const ports = model
    .portsOfDef(where.defName)
    .map(model.portId)
    .filter((port) => carriedBy(where, port, direction).length);
  if (each.via && !ports.includes(each.via)) ports.push(each.via);
  const choices = ports
    .filter((port) => port !== actionBody.INTERNAL)
    .map((port) => [port, port]);
  if (each.kind !== actionBody.WHEN)
    choices.push([actionBody.INTERNAL, actionBody.INTERNAL]);
  return choices;
}

/** The item defs a port carries that way. */
function carriedBy(where, port, direction) {
  return model
    .itemDefNames()
    .filter((name) =>
      actionBody.carryingPorts(where.defName, name, direction).includes(port),
    );
}

/** A When's item def, or a Then's internal item; Enter on it adds another line of the same kind. */
function itemCell(where, each, place) {
  if (each.via === actionBody.INTERNAL) return textCell(where, each, place);
  const cell = dom.element("td", "ps-item");
  const choices = itemChoices(where, each);
  const itemPicker = withChoose(choices, each.item);
  itemPicker.dataset.role = roleOf(where, place, "item");
  itemPicker.onchange = () =>
    changeLine(where, place, { ...each, item: itemPicker.value });
  itemPicker.onkeydown = (event) => {
    if (event.key === "Enter" && itemPicker.value) addLine(where, each.kind);
  };
  cell.append(itemPicker);
  if (each.kind !== actionBody.WHEN && !choices.length)
    cell.append(dom.element("span", "hint-s", " add one under Internal items"));
  return cell;
}

/** An internal step's text: saved when left, or by Enter (which adds another line of the same kind). */
function textCell(where, each, place) {
  const cell = dom.element("td", "ps-item");
  const field = dom.element("input", "ps-text");
  field.type = "text";
  field.value = each.text || "";
  field.placeholder = "what it does inside (store the sample in the buffer)";
  field.dataset.role = roleOf(where, place, "item");
  field.onchange = () => changeText(where, place, field.value);
  field.onkeydown = (event) => {
    if (event.key !== "Enter" || !field.value.trim()) return;
    event.preventDefault();
    enterOnText(where, { place, each }, field.value);
  };
  cell.append(field);
  return cell;
}

function changeText(where, place, text) {
  const each = place.draft || where.reading.lines[place.index];
  if ((each.text || "") === text) return Promise.resolve();
  return changeLine(where, place, { ...lineOfPlace(where, place), text });
}

/** Enter: the text is saved, then a new line of the same kind follows it. */
async function enterOnText(where, entered, text) {
  await changeText(where, entered.place, text);
  const now = { ...where, reading: readingOfDef(where.name) }; // as saved
  addLine(now, entered.each.kind);
}

function lineOfPlace(where, place) {
  return place.draft ? lineOf(place.draft) : where.reading.lines[place.index];
}

/** What the line's port carries: a When's item defs, a Then's internal items (all, while no port is chosen); the one it names, even if not. */
function itemChoices(where, each) {
  const fitting =
    each.kind === actionBody.WHEN
      ? acceptedItemDefs(where, each.via)
      : sendableItems(where, each.via);
  if (each.item && !fitting.some(([value]) => value === each.item))
    fitting.push([each.item, each.item]);
  return fitting;
}

/** The item defs that arrive on the port (or on any port), each with those that specialize it. */
function acceptedItemDefs(where, port) {
  const carried = portItemsCarried(where.defName, "in", port);
  const names = carried.flatMap((name) => [
    name,
    ...model.specializationsOf(name),
  ]);
  return [...new Set(names)].map((name) => [name, name]);
}

/** The action's internal items the port can send (or all of them): "tuneMode  (DacSpiWrite)". */
function sendableItems(where, port) {
  const items = model.definition(where.name).items || [];
  return items
    .filter((item) => !port || canSend(where, item, port))
    .map((item) => [
      item.name,
      `${item.name}  (${model.unqualifiedName(model.typeKey(item))})`,
    ]);
}

function canSend(where, item, port) {
  const ports = actionBody.carryingPorts(
    where.defName,
    model.typeKey(item),
    "out",
  );
  return ports.includes(port);
}

function portItemsCarried(defName, direction, port) {
  const arrives = (name) => arrivesOn(defName, name, [direction, port]);
  return model
    .itemDefNames()
    .filter((name) => arrives(name) && !itemDefGenerals(name).some(arrives));
}

/** Whether the item def arrives that way on `port` (on any port when none
 *  is chosen). A general is looked for on the same port only (the button
 *  LED trial, 2026-12-20: BUTTON carrying Level hid rst's Assert). */
function arrivesOn(defName, name, [direction, port]) {
  const ports = actionBody.carryingPorts(defName, name, direction);
  return port ? ports.includes(port) : ports.length > 0;
}

/** The item defs it specializes, nearest first. */
function itemDefGenerals(name) {
  return model.itemDefLine(name).slice(1);
}

function withChoose(choices, selected) {
  const options = selected ? choices : [["", "choose…"], ...choices];
  return dom.picker(options, selected);
}

function problemCell(where, each, place) {
  const cell = dom.element("td", "ps-problem");
  if (place.draft || !actionBody.isWhole(each)) return cell;
  const action = model.definition(where.name);
  const problem = actionBody.lineProblem(where.defName, action, each);
  if (problem) cell.append(dom.element("span", "pk-problems", `⚠ ${problem}`));
  return cell;
}

/** ↑ ↓ ✕, out of the Tab order (Tab goes from a line's item to the next line's port). */
function buttonsCell(where, each, place) {
  const cell = dom.element("td", "ps-buttons");
  if (!place.draft) cell.append(...moveButtons(where, place));
  const remove = dom.button("✕", `Remove this ${KIND_LABELS[each.kind]}`, () =>
    removeLine(where, place),
  );
  remove.tabIndex = -1;
  cell.append(remove);
  return cell;
}

function moveButtons(where, place) {
  const last = where.reading.lines.length - 1;
  const upward = dom.button("↑", "Move this line up (Alt+↑)", () =>
    moveLine(where, place.index, { step: -1, part: "port" }),
  );
  const down = dom.button("↓", "Move this line down (Alt+↓)", () =>
    moveLine(where, place.index, { step: 1, part: "port" }),
  );
  upward.disabled = place.index === 0;
  down.disabled = place.index === last;
  for (const made of [upward, down]) made.tabIndex = -1;
  return [upward, down];
}

function roleOf(where, place, part) {
  const which = place.draft
    ? `draft${draftsOf(where.name).indexOf(place.draft)}`
    : place.index;
  return `${where.name}|line${which}|${part}`;
}

// ------------------------------------------------------------------ the current line

function isCurrent(where, place) {
  const now = current.get(where.name);
  if (!now) return false;
  if (place.draft) return now.draft === place.draft;
  return now.index === place.index;
}

/** Focus in a line makes it current: highlighted, and + And follows it or not. */
function makeCurrent(where, place, row) {
  current.set(where.name, place);
  for (const other of row.parentElement.children)
    other.classList.toggle("cur", other === row);
  const addAnd = document.querySelector(
    `#paBody [data-role="${CSS.escape(`${where.name}|addAnd`)}"]`,
  );
  if (addAnd) addAnd.disabled = !canAddAnd(where);
}

/** The place a new line takes: after the current line, else at the end. */
function insertionPoint(where) {
  const now = current.get(where.name);
  const lines = where.reading.lines;
  if (now && now.draft && draftsOf(where.name).includes(now.draft))
    return now.draft.at;
  if (now && now.index < lines.length) return now.index + 1;
  return lines.length;
}

/** The line a new one would follow. */
function lineBefore(where) {
  const now = current.get(where.name);
  if (now && now.draft && draftsOf(where.name).includes(now.draft))
    return now.draft;
  const place = insertionPoint(where);
  const waiting = draftsAt(where, place);
  return waiting[waiting.length - 1] || where.reading.lines[place - 1];
}

// ------------------------------------------------------------------ moving

const MOVE_KEYS = { ArrowUp: -1, ArrowDown: 1 };

/** Alt+↑ / Alt+↓ in a saved line moves it, the focus staying in the same field. */
function moveByKey(where, place, event) {
  const step = MOVE_KEYS[event.key];
  if (!event.altKey || !step || place.draft) return;
  event.preventDefault();
  const part = (event.target.dataset.role || "").split("|").pop() || "port";
  moveLine(where, place.index, { step, part });
}

/** Move a saved line one place (`move`: {step, part to focus}); Ands are regrouped. */
function moveLine(where, index, move) {
  const target = index + move.step;
  const lines = [...where.reading.lines];
  if (target < 0 || target >= lines.length) return;
  [lines[index], lines[target]] = [lines[target], lines[index]];
  current.set(where.name, { index: target });
  save(where, actionBody.regrouped(lines), where.reading.repeat).then(() =>
    focusRole(roleOf(where, { index: target }, move.part)),
  );
}

// ------------------------------------------------------------------ changes

/** A line changed: a saved one is saved; a draft fills its item if only one fits, and is saved once whole. */
function changeLine(where, place, changed) {
  if (losesText(where, place, changed)) {
    redraw();
    return Promise.resolve();
  }
  const fitted = withOnlyItem(where, changed);
  if (!place.draft && !actionBody.isWhole(fitted))
    return redraftLine(where, place, fitted);
  if (!place.draft) {
    const lines = [...where.reading.lines];
    lines[place.index] = fitted;
    return save(where, lines, where.reading.repeat);
  }
  Object.assign(place.draft, fitted);
  if (actionBody.isWhole(place.draft)) return saveDraft(where, place.draft);
  refocus(where, place);
  return Promise.resolve();
}

/** A saved line that is no longer whole (a send turned internal, no text yet): it waits as a draft in its place, its text to type. */
function redraftLine(where, place, fitted) {
  for (const other of draftsOf(where.name))
    if (other.at > place.index) other.at -= 1;
  const draft = { ...fitted, at: place.index };
  draftsOf(where.name).unshift(draft);
  current.set(where.name, { draft });
  const lines = where.reading.lines.filter(
    (each, index) => index !== place.index,
  );
  return save(where, actionBody.regrouped(lines), where.reading.repeat).then(
    () => focusRole(roleOf(where, { draft }, "item")),
  );
}

/** An internal step turned into a send loses its text: ask first. */
function losesText(where, place, changed) {
  const before = lineOfPlace(where, place);
  const leaving =
    before.via === actionBody.INTERNAL && changed.via !== actionBody.INTERNAL;
  if (!leaving || !(before.text || "").trim()) return false;
  return !window.confirm(`Drop the text "${before.text}"?`);
}

/** A new port: the item stays if the port carries it, else the only one it does, else none yet. An internal step has no item. */
function withOnlyItem(where, each) {
  if (each.via === actionBody.INTERNAL) return { ...each, item: "" };
  if (!each.via) return each;
  const fitting = itemChoicesFor(where, each);
  if (fitting.includes(each.item)) return each;
  return { ...each, item: fitting.length === 1 ? fitting[0] : "" };
}

function itemChoicesFor(where, each) {
  const fitting =
    each.kind === actionBody.WHEN
      ? acceptedItemDefs(where, each.via)
      : sendableItems(where, each.via);
  return fitting.map(([value]) => value);
}

/** Then <-> And: a saved line is saved (its fork made or undone), a draft keeps waiting; the focus stays on the word. */
function changeKind(where, place, changed) {
  if (place.draft) {
    place.draft.kind = changed.kind;
    redraw();
    focusRole(roleOf(where, place, "kind"));
    return;
  }
  const lines = [...where.reading.lines];
  lines[place.index] = changed;
  save(where, actionBody.regrouped(lines), where.reading.repeat).then(() =>
    focusRole(roleOf(where, place, "kind")),
  );
}

/** A whole draft takes its place among the saved lines; drafts after it move down one. */
function saveDraft(where, draft) {
  const list = draftsOf(where.name);
  list.splice(list.indexOf(draft), 1);
  for (const other of list) if (other.at > draft.at) other.at += 1;
  const lines = [...where.reading.lines];
  lines.splice(draft.at, 0, lineOf(draft));
  current.set(where.name, { index: draft.at });
  return save(where, actionBody.regrouped(lines), where.reading.repeat).then(
    () => focusRole(roleOf(where, { index: draft.at }, "item")),
  );
}

function lineOf(draft) {
  const made = { kind: draft.kind, item: draft.item, via: draft.via };
  if (draft.via === actionBody.INTERNAL) made.text = draft.text || "";
  return made;
}

function refocus(where, place) {
  redraw();
  const part = place.draft.via ? "item" : "port";
  focusRole(roleOf(where, place, part));
}

function removeLine(where, place) {
  if (place.draft) {
    const list = draftsOf(where.name);
    list.splice(list.indexOf(place.draft), 1);
    redraw();
    return;
  }
  for (const other of draftsOf(where.name))
    if (other.at > place.index) other.at -= 1;
  current.delete(where.name);
  const lines = where.reading.lines.filter(
    (each, index) => index !== place.index,
  );
  save(where, actionBody.regrouped(lines), where.reading.repeat);
}

/** + When, + Then, + And (or Enter on an item): a new line after the current one, its port to choose first. */
function addLine(where, kind) {
  const draft = { kind, item: "", via: "", at: insertionPoint(where) };
  const list = draftsOf(where.name);
  const now = current.get(where.name);
  const after = now && now.draft ? list.indexOf(now.draft) : -1;
  if (after >= 0) list.splice(after + 1, 0, draft);
  else list.push(draft);
  current.set(where.name, { draft });
  redraw();
  focusRole(roleOf(where, { draft }, "port"));
}

function addButtons(where) {
  const holder = dom.element("div", "pa-add");
  for (const kind of [actionBody.WHEN, actionBody.THEN, actionBody.AND]) {
    const made = dom.button(`+ ${KIND_LABELS[kind]}`, addTitle(kind), () =>
      addLine(where, kind),
    );
    made.dataset.role = `${where.name}|add${KIND_LABELS[kind]}`;
    made.disabled = kind === actionBody.AND && !canAddAnd(where);
    holder.append(made);
  }
  return holder;
}

function addTitle(kind) {
  if (kind === actionBody.WHEN) return "Wait until an item arrives on a port";
  if (kind === actionBody.THEN)
    return "Send one of its items on a port, or do something inside: (internal)";
  return "Together with the Then before: send an item, or do something inside";
}

function canAddAnd(where) {
  return actionBody.canFollow(lineBefore(where));
}

async function save(where, lines, repeat) {
  const steps = actionBody.stepsOf(lines, repeat);
  const result = await store.applyOp("set_action_body", {
    action: where.name,
    steps,
  });
  if (result) redraw();
}

function focusRole(role) {
  const found = document.querySelector(
    `#paBody [data-role="${CSS.escape(role)}"]`,
  );
  if (found) found.focus();
}
