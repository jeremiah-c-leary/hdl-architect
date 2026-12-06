// HA 2: the General tab of the part def window (partactionswindow.js; the
// user, 2026-12-06: "General tab first, remove the right-click entries. The
// user should always know they can go to the window to find what they
// want."). The part def's own settings, each for every instance:
//
//   Name         SPI_MASTER_3WIRE                         [Rename…]
//   Description  [3-wire SPI master for external device registers ]
//   Kind         (•) Rtl  ( ) VendorIp  ( ) HardMacro  ...
//   Crossbar     [ ] its manager ports get memory map windows
//   Estimate     [Estimate…]
//   Package      SpiMaster3wireIp · IP
//
// What belongs to one part usage (its name, Change definition…, Delete, a
// crossbar's memory map windows) stays on the part's right-click menu.
// Every change is one operation, one undo step.
import * as addresses from "./addresses.js";
import * as dialogs from "./dialogs.js";
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as estimates from "./estimates.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as store from "./store.js";

/** Kinds that are not offered: a part def is never just one of these, and
 * a UserIp is made by `ha new-ip`, in a folder of its own (the IP trial). */
const HIDDEN_KINDS = new Set(["FpgaComponent", "Container", "UserIp"]);

/** The kinds of part def the model has (Rtl, Subsystem, ...), to choose from. */
export function kindsAvailable() {
  return Object.keys(state.KIND_COLORS).filter(
    (kind) => model.partDef(kind) && !HIDDEN_KINDS.has(kind),
  );
}

/**
 * The tab for part def `def`. `context` = {renamed(newName)}: called after
 * Rename…, so the window follows the part def to its new name.
 */
export function generalTable(def, context) {
  const table = dom.element("table", "pa-table pa-general");
  const rows = [
    ["Name", nameCell(def, context)],
    ["Description", descriptionCell(def)],
    ["Kind", kindCell(def)],
    ...crossbarRows(def),
    ["Estimate", estimateCell(def)],
    ["Package", packageCell(def)],
  ];
  for (const [label, cell] of rows) table.append(settingRow(label, cell));
  return table;
}

/** A General tab has nothing to fix. */
export function problemCount() {
  return 0;
}

function settingRow(label, content) {
  const row = dom.element("tr");
  row.dataset.setting = label;
  const cell = dom.element("td");
  cell.append(content);
  row.append(dom.element("th", "", label), cell);
  return row;
}

// ------------------------------------------------------------------ Name

function nameCell(def, context) {
  const cell = dom.element("span");
  const rename = dom.button("Rename…", `Rename ${def} (every instance)`, () =>
    askAndRename(def, context),
  );
  cell.append(dom.element("b", "", def), " ", rename);
  return cell;
}

async function askAndRename(def, context) {
  const name = dialogs.askName("Definition name", def);
  if (!name || name === def) return;
  if (model.isDefined(name)) {
    alert(`${name} already exists.`);
    return;
  }
  const done = await edits.renameDef(def, name);
  if (done) context.renamed(name);
}

// ------------------------------------------------------------------ Description

function descriptionCell(def) {
  const field = dom.element("textarea", "pa-description");
  field.rows = 2;
  field.placeholder = "what it is, in a line or two";
  field.value = model.partDef(def).doc || "";
  field.onchange = () => saveDescription(def, field.value);
  return field;
}

function saveDescription(def, text) {
  const doc = text.trim();
  if ((model.partDef(def).doc || "") === doc) return;
  store.applyOp("set_doc", { def, port: null, text: doc });
}

// ------------------------------------------------------------------ Kind

function kindCell(def) {
  const cell = dom.element("span", "pa-kinds-choice");
  const current = model.kindOf(def);
  for (const kind of kindsAvailable())
    cell.append(kindChoice(def, kind, kind === current));
  if (!cell.childElementCount)
    cell.append("No kinds in the model (part defs named Rtl, VendorIp, ...)");
  return cell;
}

function kindChoice(def, kind, isCurrent) {
  const radio = dom.element("input");
  Object.assign(radio, { type: "radio", name: "paKind", value: kind });
  radio.checked = isCurrent;
  radio.onchange = () => edits.setKind(def, kind);
  const label = dom.element("label", "pa-choice");
  label.append(radio, ` ${kind}`);
  return label;
}

// ------------------------------------------------------------------ Crossbar

/** [Crossbar] when the model has the Crossbar part def; else nothing. */
function crossbarRows(def) {
  if (!addresses.canMarkCrossbars()) return [];
  return [["Crossbar", crossbarCell(def)]];
}

function crossbarCell(def) {
  const box = dom.element("input");
  box.type = "checkbox";
  box.id = "paCrossbar";
  box.checked = addresses.isCrossbar(def);
  box.onchange = () => edits.setCrossbar(def, box.checked);
  const label = dom.element("label", "pa-choice");
  label.append(
    box,
    " its manager ports get memory map windows (right-click a part of it: Memory map windows…)",
  );
  return label;
}

// ------------------------------------------------------------------ Estimate and Package

/** Estimate… (or why there is none: no device chosen; the sum of its parts). */
function estimateCell(def) {
  const [entry] = estimates.estimateItems({ def });
  if (entry.head) return dom.element("span", "hint-s", entry.head);
  return dom.button(entry.label, `The resource estimate of ${def}`, entry.act);
}

function packageCell(def) {
  const sysmlPackage = model.packageOf(def);
  const name = sysmlPackage ? model.nameOfPackage(sysmlPackage) : "";
  return dom.element(
    "span",
    "",
    `${name} · ${model.levelOfDefinition(model.keyFor(def))}`,
  );
}
