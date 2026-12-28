// HA 2: interface standards defined once (core/interface_standard_ops.py;
// the user, 2026-12-17): each a metadata def specializing the library's
// ProtocolStandard, with its document's values, in the design's
// interfaces package. A hardware part's port picks one by name
// (portstandard.js). They are managed in the Package window (the user,
// 2026-12-17): its [New standard…] row opens the window below, and a
// standard's fields are edited in its detail pane, where Rename… and
// Delete are too. This file reads them and makes both:
//
//   ┌ New interface standard ──────────────────────────────┐
//   │ Name      [UM10204          ]  (what ports pick)     │
//   │ Standard  [I2C              ]  (the SDD's 4.3 Type)  │
//   │ Number    [UM10204          ]                        │
//   │ Title     [I2C-bus specification and user manual ]   │
//   │ Revision  [7.0]  Date [2021-10-01]  Source [NXP]     │
//   └──────────────────────────────────────────────────────┘
//
// Editing one changes it for every port that picks it; the pane's Used by
// says which ports those are.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as store from "./store.js";

export const BASE = "ProtocolStandard";
// its name before 2026-12-28: a design whose library copy is older
const OLD_BASE = "InterfaceStandard";
const FIELDS = [
  ["standardName", "Protocol", "I2C, DShot600, SGMII"],
  ["documentNumber", "Number", "UM10204"],
  ["title", "Title", "I2C-bus specification and user manual"],
  ["revision", "Revision", "7.0"],
  ["date", "Date", "YYYY-MM-DD"],
  ["source", "Source", "its publisher or a URL"],
];
const SHORT_SOURCE = 20;

// ------------------------------------------------------------------ reading

/** Every metadata def in the model, by name. */
function metadataDefs() {
  const found = new Map();
  for (const sysmlPackage of model.allSysmlPackages())
    for (const definition of model.definitionsOfKind(
      sysmlPackage,
      "metadataDefs",
    ))
      found.set(definition.name, definition);
  return found;
}

function shortName(name) {
  return String(name || "")
    .split("::")
    .pop();
}

function isStandard(name, defs, seen = new Set()) {
  if (isBase(name)) return true;
  const definition = defs.get(name);
  if (!definition || seen.has(name)) return false;
  seen.add(name);
  const generals = definition.specializes || [];
  return generals.some((general) => isStandard(shortName(general), defs, seen));
}

/** Whether `name` is the base itself, by either name. */
export function isBase(name) {
  return name === BASE || name === OLD_BASE;
}

/** The design's standards (not ProtocolStandard itself), by name. */
export function standardNames() {
  const defs = metadataDefs();
  return [...defs.keys()]
    .filter((name) => !isBase(name) && isStandard(name, defs))
    .sort();
}

/** Whether `name` is ProtocolStandard or a standard. */
export function isStandardName(name) {
  return isStandard(shortName(name), metadataDefs());
}

/** A standard's values ({} when there is none). */
export function valuesOf(name) {
  const definition = metadataDefs().get(name);
  return (definition && definition.redefines) || {};
}

/** The library's answer when the standard is not found out yet. */
export const UNKNOWN = "UnknownProtocol";

/** How the list shows a standard: Unknown says what it means. */
export function label(name) {
  if (name === UNKNOWN) return "Unknown (not found out yet)";
  return documentLabel(name);
}

/** "UM10204: I2C, rev 7.0 (NXP)". */
function documentLabel(name) {
  const values = valuesOf(name);
  const revision = values.revision ? `, rev ${values.revision}` : "";
  const source = values.source || "";
  const shortSource =
    source && source.length <= SHORT_SOURCE ? ` (${source})` : "";
  return `${name}: ${values.standardName || "?"}${revision}${shortSource}`;
}

// ------------------------------------------------------------------ in the Package window

/**
 * A design standard's fields in the Package window's detail pane, saved
 * together by [Save standard] or Enter in a field (every port that picks
 * it follows: one save, one undo step). Saving each field as it changed
 * made overlapping saves, and the pane's redraw took the focus away
 * between fields. ProtocolStandard and other metadata defs have none.
 */
export function standardLines(row) {
  if (!isEditable(row)) return [];
  const inputs = {};
  const values = valuesOf(row.name);
  for (const [field, , example] of FIELDS)
    inputs[field] = dom.input(example, values[field] || "");
  const save = () => saveValues(row.name, inputs);
  for (const input of Object.values(inputs))
    input.onkeydown = (event) => saveOnEnter(event, save);
  const lines = FIELDS.map(([field, text]) =>
    formDialog.labelled(text, inputs[field]),
  );
  return [...lines, saveLine(row.name, save)];
}

function isEditable(row) {
  return row.standard && row.level !== "Library" && !isBase(row.name);
}

function saveOnEnter(event, save) {
  if (event.key !== "Enter") return;
  event.preventDefault();
  save();
}

function saveLine(name, save) {
  const line = dom.element("div", "pk-buttons");
  const button = dom.button(
    "Save standard",
    `Save ${name}: every port that picks it follows`,
    save,
  );
  button.id = "pkSaveStandard";
  line.append(button);
  return line;
}

function saveValues(name, inputs) {
  const args = { top: designTop(), name };
  for (const [field] of FIELDS) args[field] = inputs[field].value.trim();
  if (!args.standardName) return;
  store.applyOp("define_interface_standard", args);
}

// ------------------------------------------------------------------ New standard…

/** Define a new standard; resolves to its qualified name, or null. */
export async function askNewStandard() {
  const form = standardForm();
  if ((await formDialog.askInDialog(standardDialog(form))) !== "ok")
    return null;
  return saveStandard(form);
}

function standardForm() {
  const inputs = {};
  for (const [field, , example] of FIELDS)
    inputs[field] = dom.input(example, "");
  const nameInput = dom.input("UM10204", "");
  const form = { nameInput, inputs, nameTyped: false };
  nameInput.oninput = () => (form.nameTyped = true);
  inputs.documentNumber.addEventListener("input", () => suggestName(form));
  return form;
}

/** The name follows the document number until it is typed (M2). */
function suggestName(form) {
  if (form.nameTyped) return;
  form.nameInput.value = suggestedName(form.inputs.documentNumber.value);
}

/** JESD8C.01 -> JESD8C_01, as core/interface_standard_ops.py does. */
export function suggestedName(text) {
  const name = text.replace(/[^A-Za-z0-9]+/g, "_").replace(/^_+|_+$/g, "");
  if (name && !/^[A-Za-z]/.test(name)) return `S_${name}`;
  return name;
}

function standardDialog(form) {
  const problem = dom.element("div", "mm-dlg-problem");
  return {
    title: "New protocol standard",
    hint: "Defined once; ports pick it by its name in their Properties….",
    body: [...standardRows(form), problem],
    canSave: () => problemsOf(form).length === 0,
    focus: form.inputs.standardName,
    okText: "Add standard",
    className: "pd-dialog",
    onInput: () => formDialog.showProblems(problem, problemsOf(form)),
  };
}

function standardRows(form) {
  const rows = [formDialog.labelled("Name", form.nameInput)];
  for (const [field, text] of FIELDS)
    rows.push(formDialog.labelled(text, form.inputs[field]));
  return rows;
}

function problemsOf(form) {
  const problems = [];
  const name = form.nameInput.value.trim();
  if (!state.NAME_RE.test(name))
    problems.push(
      "The name: a letter, then letters, digits and single underscores.",
    );
  else if (model.isDefined(name)) problems.push(`${name} is already defined.`);
  if (!form.inputs.standardName.value.trim())
    problems.push("Standard: the short name the SDD shows (I2C).");
  return problems;
}

async function saveStandard(form) {
  const name = form.nameInput.value.trim();
  const args = { top: designTop(), name };
  for (const [field] of FIELDS) args[field] = form.inputs[field].value.trim();
  const done = await store.applyOp("define_interface_standard", args);
  return done ? done.data.qualified : null;
}

function designTop() {
  return model.fpgaSheet() || state.editor.sheet;
}
