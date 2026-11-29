// HA 2: a part def's actions, defined before any step uses them (Actions…
// on a part; decided with the user 2026-11-29: define first; the walk makes
// none). The core is core/part_actions.py.
//
//   Actions of timestamp : TIMESTAMP (Rtl)                          [Close]
//   [+ Action]
//   enableCounter : EnableCounter                    used by 0 steps   [✕]
//      in   [csr · write : RegisterWrite                       ▾]     [✕]
//      out  [csr · writeResponse : RegisterWriteResponse       ▾]     [✕]
//      [+ In] [+ Out]
//
// Each item line names the port first, then the item it carries that way
// (its own or its interface's: portitems.js). One action def performed
// more than once (on five ports, or a crossbar's managers) is a perform
// usage each, with its own ports. Every change is one operation, one undo
// step.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as interfaces from "./interfaces.js";
import * as portItems from "./portitems.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";

/** The part shown: {part, def}; null when the window is closed. */
let shown = null;
/** Lines added with + In / + Out, not saved until a port is chosen: perform -> [direction]. */
const drafts = new Map();

const ACTION_DEFS_LIST = "pa-action-defs";

// ------------------------------------------------------------------ open and close

/** Open the window on a part usage of the open sheet and its part def. */
export function openPartActions(part, def) {
  shown = { part, def };
  drafts.clear();
  svg.$("partActionsView").hidden = false;
  drawWindow();
  focusFirst();
}

export function closePartActions() {
  svg.$("partActionsView").hidden = true;
  shown = null;
}

function isOpen() {
  return !svg.$("partActionsView").hidden;
}

function focusFirst() {
  const first = svg.$("paBody").querySelector("select, button");
  (first || svg.$("paAddAction")).focus();
}

svg.$("paClose").onclick = closePartActions;
svg.$("paAddAction").onclick = () => newAction();
document.addEventListener("keydown", (event) => {
  if (
    event.key === "Escape" &&
    isOpen() &&
    !document.querySelector("dialog[open]")
  )
    closePartActions();
});
window.addEventListener(state.MODEL_SAVED_EVENT, () => {
  if (isOpen()) drawWindow();
});

// ------------------------------------------------------------------ drawing

function drawWindow() {
  const definition = model.partDef(shown.def);
  svg.$("paTitle").textContent = titleText();
  const body = svg.$("paBody");
  body.innerHTML = "";
  if (!definition) return;
  const performs = definition.performs || [];
  for (const perform of performs) body.append(actionBlock(perform));
  if (!performs.length)
    body.append(
      dom.element(
        "div",
        "hint-s pa-empty",
        "No actions yet: + Action defines one.",
      ),
    );
  body.append(actionDefsList());
}

function titleText() {
  const kind = model.kindOf(shown.def);
  const kindText = kind ? ` (${kind})` : "";
  return `Actions of ${shown.part} : ${shown.def}${kindText}`;
}

/** An action: its heading, its item lines, and + In / + Out. */
function actionBlock(perform) {
  const block = dom.element("div", "pa-action");
  block.dataset.perform = perform.name;
  block.append(actionHeading(perform));
  const shared = sharedNote(perform);
  if (shared) block.append(shared);
  for (const item of actionItems(perform)) block.append(lineRow(perform, item));
  for (const direction of drafts.get(perform.name) || [])
    block.append(draftRow(perform, direction));
  block.append(addLineButtons(perform));
  return block;
}

function actionHeading(perform) {
  const heading = dom.element("div", "pa-heading");
  const actionDef = model.unqualifiedName(perform.type);
  heading.append(dom.element("b", "", `${perform.name} : ${actionDef}`));
  heading.append(dom.element("span", "pa-used", usedText(perform)));
  heading.append(
    dom.button("✕", `Delete ${perform.name}`, () => deleteAction(perform)),
  );
  return heading;
}

function actionItems(perform) {
  const definition = model.definition(model.unqualifiedName(perform.type));
  return (definition && definition.parameters) || [];
}

// ------------------------------------------------------------------ an item line

/** "in [csr · write : RegisterWrite ▾] [✕]": the port and its item the action's item uses. */
function lineRow(perform, item) {
  const row = dom.element("div", "pa-line");
  row.append(dom.element("span", "pa-direction", item.direction));
  const current = portEnd(perform, item);
  const select = endPicker(item.direction, current, item);
  select.dataset.role = `${perform.name}|${item.name}`;
  select.onchange = () => moveLine(perform, item, select.value);
  row.append(select);
  row.append(dom.element("span", "pa-item", `${item.name}${typeText(item)}`));
  row.append(
    dom.button("✕", `Remove ${item.name} from the action def`, () =>
      removeLine(perform, item),
    ),
  );
  return row;
}

function typeText(item) {
  if (!item.type) return "";
  return ` : ${model.unqualifiedName(item.type)}`;
}

/** A line added with + In / + Out: a port and its item to choose. */
function draftRow(perform, direction) {
  const row = dom.element("div", "pa-line pa-draft");
  row.append(dom.element("span", "pa-direction", direction));
  const select = endPicker(direction, "", null);
  select.dataset.role = `${perform.name}|new-${direction}`;
  select.onchange = () => addLine(perform, direction, select.value);
  row.append(select);
  row.append(
    dom.button("✕", "Discard this line", () =>
      discardDraft(perform, direction),
    ),
  );
  return row;
}

/**
 * The choices for a line: every "port · item : ItemDef" the part's ports
 * carry that way (clocks and resets left out). For an item the action def
 * has already, only the port items of its name. Values are "port.item".
 */
function endPicker(direction, current, item) {
  const select = dom.element("select", "pa-end");
  select.append(
    new Option(current ? "(no port)" : "choose a port and its item…", ""),
  );
  for (const [value, label] of endChoices(direction, item))
    select.append(new Option(label, value));
  select.value = current;
  return select;
}

function endChoices(direction, item) {
  const ports = model.portsOfDef(shown.def).filter((port) => !isNetPort(port));
  return ports.flatMap((port) => portChoices(port, direction, item));
}

function portChoices(port, direction, item) {
  return portItems
    .portItems(port)
    .filter((carried) => fits(carried, direction, item))
    .map((carried) => [
      `${model.portId(port)}.${carried.name}`,
      endLabel(port, carried),
    ]);
}

/** The port's item goes that way, and (for an item the action def has) is of its name. */
function fits(carried, direction, item) {
  if (carried.direction !== direction) return false;
  return !item || carried.name === item.name;
}

function endLabel(port, carried) {
  return `${model.portId(port)} · ${carried.name}${typeText(carried)}`;
}

function isNetPort(port) {
  return Boolean(port.type) && interfaces.isGlobalNet(port.type);
}

/** "csr.write": the port end the action's item uses, from the part def's flows; "" if none. */
function portEnd(perform, item) {
  const ref = `${perform.name}.${item.name}`;
  const ports = new Set(model.portsOfDef(shown.def).map(model.portId));
  for (const flow of model.partDef(shown.def).flows || []) {
    const end = flowPortEnd(flow, ref, item.direction);
    if (end && ports.has(end.split(".")[0])) return end;
  }
  return "";
}

function flowPortEnd(flow, ref, direction) {
  if (direction === "in" && flow.to === ref) return flow.from;
  if (direction === "out" && flow.from === ref) return flow.to;
  return null;
}

function addLineButtons(perform) {
  const buttons = dom.element("div", "pa-add");
  for (const direction of ["in", "out"]) {
    const label = direction === "in" ? "+ In" : "+ Out";
    buttons.append(
      dom.button(
        label,
        `An item ${perform.name} ${direction === "in" ? "gets" : "gives"}`,
        () => addDraft(perform, direction),
      ),
    );
  }
  return buttons;
}

// ------------------------------------------------------------------ uses and sharing

/** "used by 2 steps": allocations to this perform usage on every sheet. */
function usedText(perform) {
  const count = stepsUsing(perform);
  if (count === 1) return "used by 1 step";
  return `used by ${count} steps`;
}

function stepsUsing(perform) {
  let count = 0;
  for (const sheet of model.partDefNames()) {
    const definition = model.partDef(sheet);
    const parts = (definition.parts || []).filter(
      (part) => model.unqualifiedName(part.type) === shown.def,
    );
    const targets = new Set(
      parts.map((part) => `${part.name}.${perform.name}`),
    );
    count += (definition.allocations || []).filter((allocation) =>
      targets.has(allocation.to),
    ).length;
  }
  return count;
}

/** "SendTimestamp is also performed by Watchdog: its items change there too." */
function sharedNote(perform) {
  const actionDef = model.unqualifiedName(perform.type);
  const others = model
    .partDefNames()
    .filter((name) => name !== shown.def && performsDef(name, actionDef));
  if (!others.length) return null;
  return dom.element(
    "div",
    "hint-s pa-shared",
    `${actionDef} is also performed by ${others.join(", ")}: its items change there too.`,
  );
}

function performsDef(defName, actionDef) {
  const performs = model.partDef(defName).performs || [];
  return performs.some(
    (perform) => model.unqualifiedName(perform.type) === actionDef,
  );
}

// ------------------------------------------------------------------ operations

async function change(operation, args) {
  const result = await store.applyOp(operation, args);
  if (result) drawWindow();
  return result;
}

function addDraft(perform, direction) {
  const list = drafts.get(perform.name) || [];
  list.push(direction);
  drafts.set(perform.name, list);
  drawWindow();
  focusRole(`${perform.name}|new-${direction}`);
}

function discardDraft(perform, direction) {
  const list = drafts.get(perform.name) || [];
  list.splice(list.indexOf(direction), 1);
  drawWindow();
}

function focusRole(role) {
  const element = svg
    .$("paBody")
    .querySelector(`[data-role="${CSS.escape(role)}"]`);
  if (element) element.focus();
}

async function addLine(perform, direction, value) {
  if (!value) return;
  const [port, portItem] = value.split(".");
  discardDraft(perform, direction);
  const args = {
    def: shown.def,
    perform: perform.name,
    direction,
    port,
    portItem,
  };
  await change("add_action_line", args);
}

function moveLine(perform, item, value) {
  if (!value) {
    change("set_item_port", {
      def: shown.def,
      perform: perform.name,
      item: item.name,
    });
    return;
  }
  const [port, portItem] = value.split(".");
  change("move_action_line", {
    def: shown.def,
    perform: perform.name,
    item: item.name,
    port,
    portItem,
  });
}

function removeLine(perform, item) {
  const actionDef = model.unqualifiedName(perform.type);
  const question = `Remove ${item.name} from ${actionDef}? Every part def that performs it loses it, and the flows to it go.`;
  if (!confirm(question)) return;
  change("delete_action_item", { action: actionDef, item: item.name });
}

function deleteAction(perform) {
  const used = stepsUsing(perform);
  const steps = used
    ? ` It is used by ${used} step(s): they lose their performer.`
    : "";
  if (
    !confirm(
      `Delete ${perform.name}: ${shown.def} no longer performs it?${steps}`,
    )
  )
    return;
  change("delete_perform", { def: shown.def, perform: perform.name });
}

// ------------------------------------------------------------------ + Action

/** + Action: an action def (new or existing), its name, and for an existing one, its items' ports. */
async function newAction() {
  const form = actionForm();
  const pressed = await formDialog.askInDialog(actionDialog(form));
  if (pressed !== "ok") return;
  const args = { def: shown.def, action: form.fields.actionDef.value.trim() };
  args.name = form.fields.name.value.trim();
  const ports = chosenPorts(form);
  if (Object.keys(ports).length) args.ports = ports;
  const result = await change("add_part_action", args);
  if (result) focusRole(firstRoleOf(result.data.name));
}

function firstRoleOf(perform) {
  const definition = model.partDef(shown.def);
  const found = (definition.performs || []).find(
    (candidate) => candidate.name === perform,
  );
  const first = found ? actionItems(found)[0] : null;
  if (!first) return `${perform}|new-in`;
  return `${perform}|${first.name}`;
}

function actionForm() {
  const fields = {
    actionDef: dom.input("e.g. SendTimestamp", ""),
    name: dom.input("made from the action def", ""),
  };
  fields.actionDef.setAttribute("list", ACTION_DEFS_LIST);
  return {
    fields,
    ports: dom.element("div", "pd-rows pa-ports"),
    nameTouched: false,
  };
}

function actionDialog(form) {
  const { fields } = form;
  fields.name.oninput = () => {
    form.nameTouched = true;
  };
  return {
    title: `New action of ${shown.def}`,
    hint: "A new action def name makes it; an existing one brings its items: say which port each uses.",
    body: [
      formDialog.labelled("Action def", fields.actionDef),
      formDialog.labelled("Action", fields.name),
      form.ports,
    ],
    canSave: () => canSaveAction(form),
    focus: fields.actionDef,
    okText: "OK",
    className: "pa-dialog",
    onInput: (event) => refreshActionForm(form, event),
  };
}

function canSaveAction(form) {
  const actionDef = form.fields.actionDef.value.trim();
  if (!state.NAME_RE.test(actionDef)) return false;
  if (!state.NAME_RE.test(form.fields.name.value.trim())) return false;
  return [...form.ports.querySelectorAll("select")].every(
    (select) => select.value,
  );
}

/** The action def typed: its items' port pickers, and a suggested name. */
function refreshActionForm(form, event) {
  if (event.target === form.fields.actionDef) drawPortPickers(form);
  if (!form.nameTouched) form.fields.name.value = suggestedName(form);
}

function drawPortPickers(form) {
  form.ports.innerHTML = "";
  const definition = model.definition(form.fields.actionDef.value.trim());
  for (const item of (definition && definition.parameters) || []) {
    const select = endPicker(item.direction, "", item);
    select.dataset.item = item.name;
    form.ports.append(
      formDialog.labelled(`${item.direction} ${item.name} by`, select),
    );
  }
}

/** sendTimestamp; a second of the same action def: sendTimestampToTimestamp1 (from its first item's port). */
function suggestedName(form) {
  const actionDef = form.fields.actionDef.value.trim();
  const base = actionDef.charAt(0).toLowerCase() + actionDef.slice(1);
  if (!performsDef(shown.def, actionDef)) return base;
  const first = form.ports.querySelector("select");
  if (!first || !first.value) return `${base}_2`;
  const port = first.value.split(".")[0];
  return `${base}To${port.charAt(0).toUpperCase()}${port.slice(1)}`;
}

function chosenPorts(form) {
  const ports = {};
  for (const select of form.ports.querySelectorAll("select"))
    ports[select.dataset.item] = select.value.split(".")[0];
  return ports;
}

function actionDefsList() {
  const list = dom.element("datalist");
  list.id = ACTION_DEFS_LIST;
  for (const name of model.actionDefNames()) list.append(new Option(name));
  return list;
}
