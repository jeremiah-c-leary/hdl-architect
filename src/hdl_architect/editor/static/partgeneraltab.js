// HA 2: the General tab of the part def window (partactionswindow.js; the
// user, 2026-12-06: "General tab first, remove the right-click entries. The
// user should always know they can go to the window to find what they
// want.").
//
// Opened on a part usage, it is that part usage's: its own name and
// description; its part def is shown read only below (the user: "I should
// not be able to change the part def from the part usage [General] tab";
// "those are part def properties"):
//
//   Part usage   axi4lite_crossbar_s1_m3_2                [Rename…]
//   Description  [crossbar on FPD_CSR_2                          ]
//   ── Definition ──────────────────────────────────────────────────
//   Part def     axi4lite_crossbar_s1_m3
//   Kind         Rtl
//   Crossbar     yes: its manager ports get memory map windows
//   Package      Axi4liteCrossbarS1M3Ip · IP
//
// Opened on a part def itself (an IP in IP mode; a design's part def from
// the Package window's Open…), it is the part def's, editable:
//
//   Name         SPI_MASTER_3WIRE                         [Rename…]
//   Description  [3-wire SPI master for external device registers ]
//   Kind         (•) Rtl  ( ) VendorIp  ( ) HardMacro  ...
//   Crossbar     [ ] its manager ports get memory map windows
//   Package      SpiMaster3wireIp · IP
//
// An IP's part def is changed only in IP mode; the library's never.
// Its estimate has a tab of its own (partestimatetab.js: one per family).
// Every change is one operation, one undo step.
import * as addresses from "./addresses.js";
import * as dialogs from "./dialogs.js";
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as model from "./model.js";
import * as packageWindow from "./packagewindow.js";
import * as partActionsWindow from "./partactionswindow.js";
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
 * The tab for what the window shows, `view` = {part, def, sheet, ip}.
 * `context` = {renamed(newName), partRenamed(newName)}: called after a
 * Rename…, so the window follows to the new name.
 */
export function generalTable(view, context) {
  const rows = view.part
    ? usageRows(view, context)
    : partDefRows(view, context);
  const table = dom.element("table", "pa-table pa-general");
  for (const row of rows) table.append(row);
  return table;
}

function usageRows(view, context) {
  if (!usageOf(view)) return [settingRow("Part usage", gone(view))];
  return [
    settingRow("Part usage", usageNameCell(view, context)),
    settingRow("Description", usageDescriptionCell(view)),
    sectionRow("Definition"),
    ...readOnlyRows(view.def, editPartDefButton(view.def)),
  ];
}

function partDefRows(view, context) {
  if (!canChangePartDef(view)) return readOnlyRows(view.def);
  const def = view.def;
  return [
    settingRow("Name", nameCell(def, context)),
    settingRow("Description", descriptionCell(def)),
    settingRow("Kind", kindCell(def)),
    ...crossbarRows(def).map(([label, cell]) => settingRow(label, cell)),
    settingRow("Package", packageCell(def)),
  ];
}

/** An IP's part def changes only in IP mode; the library's never. */
function canChangePartDef(view) {
  if (view.ip) return true;
  return model.levelOfDefinition(model.keyFor(view.def)) === "Design";
}

/** The part def, read only: its name, description, kind, crossbar, package;
 * `extra` beside its name (a part usage's [Edit part def…]). */
function readOnlyRows(def, extra) {
  const name = dom.element("span");
  name.append(dom.element("b", "", def));
  if (extra) name.append(" ", extra);
  const rows = [
    ["Part def", name],
    ["Description", dom.element("span", "", model.partDef(def).doc || "")],
    ["Kind", dom.element("span", "", model.kindOf(def) || "")],
    ...crossbarTextRows(def),
    ["Package", packageCell(def)],
  ];
  return rows.map(([label, cell]) => settingRow(label, cell));
}

/** [Edit part def…]: the part def in the Package window, where its own
 * options are set (an IP's: read there, changed in IP mode). */
function editPartDefButton(def) {
  return dom.button(
    "Edit part def…",
    `${def} in the Package window: its name, description, kind and the rest`,
    () => {
      partActionsWindow.closePartActions();
      packageWindow.openPackageWindowOn(model.qualifiedNameOf(def));
    },
  );
}

function sectionRow(title) {
  const row = dom.element("tr", "pa-section");
  const cell = dom.element("th", "", `── ${title} ──`);
  cell.colSpan = 2;
  row.append(cell);
  return row;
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

// ------------------------------------------------------------------ the part usage

function usageNameCell(view, context) {
  const cell = dom.element("span");
  const rename = dom.button(
    "Rename…",
    `Rename this part (${view.part}) only; its wires follow`,
    () => askAndRenamePart(view, context),
  );
  cell.append(dom.element("b", "", view.part), " ", rename);
  return cell;
}

async function askAndRenamePart(view, context) {
  const name = dialogs.askName("Part name", view.part);
  if (!name || name === view.part) return;
  if (model.partsOf(view.sheet).some((part) => part.name === name)) {
    alert(`${view.sheet} already has a part called ${name}.`);
    return;
  }
  const done = await edits.renamePart(view.sheet, view.part, name);
  if (done) context.partRenamed(name);
}

function usageDescriptionCell(view) {
  const field = dom.element("textarea", "pa-description");
  field.rows = 2;
  field.placeholder = "what this part does here, in a line or two";
  field.value = usageOf(view).doc || "";
  field.onchange = () => saveUsageDescription(view, field.value);
  return field;
}

function usageOf(view) {
  return model.partsOf(view.sheet).find((part) => part.name === view.part);
}

/** The part was renamed or deleted elsewhere (undo, the right-click menu). */
function gone(view) {
  return dom.element(
    "span",
    "hint-s",
    `${view.part} is no longer on ${view.sheet}: close this window and open the part again.`,
  );
}

function saveUsageDescription(view, text) {
  const doc = text.trim();
  if ((usageOf(view).doc || "") === doc) return;
  store.applyOp("set_part_doc", {
    sheet: view.sheet,
    part: view.part,
    text: doc,
  });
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

/** Kind as a choice of the model's kinds; `group` names the radio group
 * (each window has its own). */
export function kindCell(def, group = "paKind") {
  const cell = dom.element("span", "pa-kinds-choice");
  const current = model.kindOf(def);
  for (const kind of kindsAvailable())
    cell.append(kindChoice(def, kind, { group, isCurrent: kind === current }));
  if (!cell.childElementCount)
    cell.append("No kinds in the model (part defs named Rtl, VendorIp, ...)");
  return cell;
}

function kindChoice(def, kind, choice) {
  const radio = dom.element("input");
  Object.assign(radio, { type: "radio", name: choice.group, value: kind });
  radio.checked = choice.isCurrent;
  radio.onchange = () => edits.setKind(def, kind);
  const label = dom.element("label", "pa-choice");
  label.append(radio, ` ${kind}`);
  return label;
}

// ------------------------------------------------------------------ Crossbar

/** Crossbar, read only: "yes: …" or "no". */
export function crossbarTextRows(def) {
  if (!addresses.canMarkCrossbars()) return [];
  const text = addresses.isCrossbar(def)
    ? "yes: its manager ports get memory map windows"
    : "no";
  return [["Crossbar", dom.element("span", "", text)]];
}

/** True when the model has the Crossbar part def (Crossbar can be shown). */
export function hasCrossbars() {
  return addresses.canMarkCrossbars();
}

/** [Crossbar] when the model has the Crossbar part def; else nothing. */
function crossbarRows(def) {
  if (!addresses.canMarkCrossbars()) return [];
  return [["Crossbar", crossbarCell(def)]];
}

export function crossbarCell(def, id = "paCrossbar") {
  const box = dom.element("input");
  box.type = "checkbox";
  box.id = id;
  box.checked = addresses.isCrossbar(def);
  box.onchange = () => edits.setCrossbar(def, box.checked);
  const label = dom.element("label", "pa-choice");
  label.append(
    box,
    " its manager ports get memory map windows (right-click a part of it: Memory map windows…)",
  );
  return label;
}

// ------------------------------------------------------------------ Package

function packageCell(def) {
  const sysmlPackage = model.packageOf(def);
  const name = sysmlPackage ? model.nameOfPackage(sysmlPackage) : "";
  return dom.element(
    "span",
    "",
    `${name} · ${model.levelOfDefinition(model.keyFor(def))}`,
  );
}
