// HA 2: the Package window's detail pane (packagewindow.js): the definition
// selected in the tree, who uses it, what is wrong with where it is, and
// what can be done to it from here:
//
//   TimeStamp
//   item def · Design · DroneControlFPGAInterfaces
//   Description [48 bit timestamp          ]
//   Used by     SpiMaster3wireIp::SPI_MASTER_3WIRE.timestamp   IP
//   ⚠ used by an IP: other designs using the IP won't have it
//   [Move to…] [Rename…] [Items…] [Delete]
//
// Items… is an interface's (an old tab's fix); a design part def has
// Open… instead, and its Kind and Crossbar above (an IP's read only). [Delete] (the user, 2026-12-06)
// is on only when nothing uses it; else its tip says what does.
//
// Move to… is its own dialog (the user, 2026-12-05: moving is not
// selecting): the packages it may go to, and what the move does. Each
// change is one operation, one undo step.
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as formDialog from "./formdialog.js";
import * as interfaceItems from "./interfaceitems.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as generalTab from "./partgeneraltab.js";
import * as packageTree from "./packagetree.js";
import * as standards from "./standards.js";
import * as state from "./state.js";
import * as store from "./store.js";

/** The ops that delete each kind but part defs (edits.deletePartDef: its
 * layout goes too). Each is refused, and says why, while it is used. */
const DELETE_OPS = {
  itemDefs: "delete_item_def",
  portDefs: "delete_interface",
  actionDefs: "delete_action_def",
  metadataDefs: "delete_interface_standard",
};

/**
 * The pane for one definition. `context` = {report, selectAfter(qualified)}:
 * selectAfter is called with the definition's new name after a rename or a
 * move.
 */
export function detailPane(row, context) {
  const pane = dom.element("div", "pk-detail");
  pane.dataset.qualified = row.qualified;
  pane.append(
    dom.element("h3", "", row.name),
    dom.element("div", "hint-s", placeText(row)),
    descriptionLine(row),
    ...partDefLines(row),
    ...standards.standardLines(row),
    usedByBlock(row),
    problemsBlock(row),
    buttonsLine(row, context),
  );
  return pane;
}

/** "item def · Design · DroneControlFPGAInterfaces". */
function placeText(row) {
  const owner = row.owner ? ` · owned by ${row.owner.split("::").pop()}` : "";
  return `${kindText(row)} · ${row.level} · ${row.package}${owner}`;
}

function descriptionLine(row) {
  const definition = model.definition(row.qualified) || {};
  if (row.level === "Library")
    return dom.element("div", "pk-doc", definition.doc || "");
  const field = dom.input("what it is, in one line", definition.doc || "");
  field.className = "pd-description";
  field.onchange = () =>
    store.applyOp("set_doc", { def: row.qualified, text: field.value });
  return formDialog.labelled("Description", field);
}

// ------------------------------------------------------------------ a part def's options

/**
 * A part def's Kind and Crossbar (the user, 2026-12-06: "part defs should
 * have their own way of configuring them and their options"): a design's
 * changed here, for every part usage of it; an IP's read here and changed
 * in IP mode; the library's read only.
 */
function partDefLines(row) {
  if (row.kind !== "partDefs") return [];
  const def = model.keyFor(row.qualified);
  if (row.level === "Design") return editableOptions(def);
  return readOnlyOptions(def, row.level);
}

function editableOptions(def) {
  const lines = [optionLine("Kind", generalTab.kindCell(def, "pkKind"))];
  if (generalTab.canBeCrossbar(def))
    lines.push(
      optionLine("Crossbar", generalTab.crossbarCell(def, "pkCrossbar")),
    );
  if (generalTab.canBeCrossing(def))
    lines.push(
      optionLine(
        "Clock domain crossing",
        generalTab.crossingCell(def, "pkCrossing"),
      ),
    );
  return lines;
}

function readOnlyOptions(def, level) {
  const where = level === "IP" ? "  (changed in IP mode)" : "";
  const kind = dom.element("span", "", (model.kindOf(def) || "") + where);
  const lines = [optionLine("Kind", kind)];
  const roles = [
    ...generalTab.crossbarTextRows(def),
    ...generalTab.busBridgeTextRows(def),
    ...generalTab.crossingTextRows(def),
  ];
  for (const [label, cell] of roles) lines.push(optionLine(label, cell));
  return lines;
}

function optionLine(label, content) {
  const line = dom.element("div", "pk-option");
  line.dataset.option = label;
  line.append(dom.element("b", "", `${label} `), content);
  return line;
}

function usedByBlock(row) {
  const block = dom.element("div", "pk-used-by");
  block.append(dom.element("b", "", "Used by"));
  if (!row.usedBy.length) block.append(dom.element("div", "hint-s", "nothing"));
  for (const user of row.usedBy)
    block.append(dom.element("div", "", `${user.where}  (${user.level})`));
  return block;
}

function problemsBlock(row) {
  const block = dom.element("div", "pk-problems");
  for (const problem of row.problems)
    block.append(dom.element("div", "", `⚠ ${problem}`));
  return block;
}

// ------------------------------------------------------------------ buttons

function buttonsLine(row, context) {
  const line = dom.element("div", "pk-buttons");
  line.append(moveButton(row, context));
  if (row.level !== "Library") line.append(renameButton(row, context));
  line.append(...fixButtons(row));
  if (row.deletable) line.append(deleteButton(row));
  return line;
}

function moveButton(row, context) {
  const button = dom.button("Move to…", "Move it to another package", () =>
    moveTo(row, context),
  );
  button.id = "pkMove";
  if (!row.targets.length) {
    button.disabled = true;
    button.title = `Not moved: ${row.noTargets}`;
  }
  return button;
}

function deleteButton(row) {
  const button = dom.button(
    "Delete",
    `Delete ${row.name}: nothing uses it`,
    () => confirmAndDelete(row),
  );
  button.id = "pkDelete";
  if (!row.unused) {
    button.disabled = true;
    button.title = whyNotDeleted(row);
  }
  return button;
}

/** "Used by Top.xbar (Design), …: remove those first". */
function whyNotDeleted(row) {
  const users = row.usedBy.map((user) => user.where);
  const shown = users.slice(0, 3).join(", ");
  const more = users.length > 3 ? ` and ${users.length - 3} more` : "";
  const which = users.length
    ? `Used by ${shown}${more}`
    : "Its other role is used";
  return `${which}: remove those first`;
}

function confirmAndDelete(row) {
  if (!confirm(`Delete ${row.name}?`)) return;
  if (row.kind === "partDefs")
    edits.deletePartDef(model.keyFor(row.qualified), row.qualified);
  else store.applyOp(DELETE_OPS[row.kind], { name: row.qualified });
}

/** An interface's Items… (an old tab's fix); a design part def's Open…. */
function fixButtons(row) {
  if (row.kind === "portDefs" && row.todo && row.todo.canEditItems)
    return [
      dom.button("Items…", `The items ${row.name} carries`, () =>
        interfaceItems.editInterfaceItems(model.keyFor(row.qualified)),
      ),
    ];
  if (row.kind === "partDefs" && row.level === "Design")
    return [openButton(row)];
  return [];
}

/** Open…: the part def window on the part def itself, not on a part usage
 * of it (the user, 2026-12-06). An IP's opens in IP mode instead. */
function openButton(row) {
  return dom.button("Open…", `The part def window of ${row.name}`, () =>
    partActionsWindow.openPartDef(model.keyFor(row.qualified), "partDef"),
  );
}

// ------------------------------------------------------------------ Rename…

async function renameDialog(row, report) {
  const field = dom.input("a new name", row.name);
  const problem = dom.element("div", "mm-dlg-problem");
  const problems = () => renameProblems(row, report, field.value.trim());
  const pressed = await formDialog.askInDialog({
    title: `Rename ${row.name}`,
    hint: "Everything that means it follows; nothing else of that name changes.",
    body: [formDialog.labelled("Name", field), problem],
    canSave: () => problems().length === 0,
    focus: field,
    okText: "OK",
    className: "pa-dialog",
    onInput: () => formDialog.showProblems(problem, problems()),
  });
  return pressed === "ok" ? field.value.trim() : null;
}

/** Why the new name will not do: not a name, or taken where it lives
 * (as core/def_refs.rename_def refuses it). */
function renameProblems(row, report, name) {
  if (name === row.name) return [];
  if (!state.NAME_RE.test(name))
    return ["A name: a letter, then letters, digits and single underscores."];
  const other = sameNameBeside(row, report, name);
  if (!other) return [];
  return [
    `${name} is already defined in ${namespaceOf(row.qualified)} (${kindText(other)}).`,
  ];
}

function sameNameBeside(row, report, name) {
  const namespace = namespaceOf(row.qualified);
  return report.definitions.find(
    (other) =>
      other.name === name && namespaceOf(other.qualified) === namespace,
  );
}

function namespaceOf(qualified) {
  return qualified.split("::").slice(0, -1).join("::");
}

/** "port def", "interface standard". */
function kindText(row) {
  const key = packageTree.kindKeyOf(row);
  const kind = packageTree.KINDS.find(([each]) => each === key);
  return kind ? kind[2] : row.kind;
}

function renameButton(row, context) {
  return dom.button("Rename…", `Rename ${row.name}`, async () => {
    const name = await renameDialog(row, context.report);
    if (!name || name === row.name) return;
    const done = await store.applyOp("rename_def", {
      old: row.qualified,
      new: name,
    });
    if (done) context.selectAfter(done.data.qualified);
  });
}

// ------------------------------------------------------------------ Move to…

async function moveTo(row, context) {
  const choices = row.targets.map((target) => moveChoice(target, context));
  choices[0].radio.checked = true;
  const pressed = await formDialog.askInDialog({
    title: `Move ${row.name}`,
    hint: moveHint(row),
    body: choices.map((choice) => choice.label),
    canSave: () => true,
    focus: choices[0].radio,
    okText: "Move",
    className: "pa-dialog pk-move-dialog",
  });
  if (pressed !== "ok") return;
  const target = choices.find((choice) => choice.radio.checked).target;
  const done = await store.applyOp("move_def", {
    name: row.qualified,
    to: target,
  });
  if (done) context.selectAfter(done.data.qualified);
}

/** What the move does. */
function moveHint(row) {
  const pair = row.otherRoles.length
    ? ` with its other role (${row.otherRoles.map(lastPart).join(", ")})`
    : "";
  const users = row.usedBy.length;
  return `Moves ${row.name}${pair} out of ${row.package}. The ${users} reference(s) to it follow, and each file that uses it imports its new package. Only the packages it may go to are listed.`;
}

function moveChoice(target, context) {
  const radio = dom.element("input");
  Object.assign(radio, { type: "radio", name: "moveTo", value: target });
  const level = levelOfPackage(context.report, target);
  const label = dom.element("label", "ip-radio");
  label.append(radio, document.createTextNode(` ${target}  (${level})`));
  return { target, radio, label };
}

function levelOfPackage(report, qualified) {
  const found = report.packages.find((each) => each.qualified === qualified);
  return found ? found.level : "";
}

function lastPart(qualified) {
  return qualified.split("::").pop();
}
