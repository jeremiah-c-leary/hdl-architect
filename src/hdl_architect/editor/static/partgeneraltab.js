// HA 2: the Part def and Part usage tabs of the part def window
// (partactionswindow.js; the user, 2026-12-06: "maybe we should have a
// [Part def] tab"; "the rule is you can change the part def if it is within
// your scope").
//
// Part def, first: the part def's own settings, for every part usage of it.
// Editable when it is in scope (the design's; an IP's in IP mode), else
// read only, saying where it is changed:
//
//   Name         SPI_MASTER_3WIRE                         [Rename…]
//   Description  [3-wire SPI master for external device registers ]
//   Kind         (•) Rtl  ( ) VendorIp  ( ) HardMacro  ...
//   Development Status  [ New development (default) ▾ ]  (developmentstatus.js)
//   Crossbar     [ ] its manager ports get memory map windows
//   Bus bridge   [ ] the memory map passes through it
//   Package      SpiMaster3wireIp · IP
//
// Part usage, last, only when the window was opened on a part: that part's
// own name (Rename… renames this part only), which part def it is (in SysML
// part of the usage: `part x : Def`; moved here from the right-click menu,
// the user, 2026-12-07) and description.
//
//   Part usage   axi4lite_crossbar_s1_m3_2                [Rename…]
//   Definition   AXI4LITE_CROSSBAR_S1_M3       [Change definition…]
//   Description  [crossbar on FPD_CSR_2                          ]
//
// Every change is one operation, one undo step.
//
// ⚠ on the Description of a part def the SDD describes that has none: a
// container (its block diagram) or a part def used as a part (described
// under the block diagram it is on, in section 4's introduction). The SDD
// warns when it is empty (the user, 2026-12-14: what the SDD warns about,
// HA 2 shows where it is typed).
import * as addresses from "./addresses.js";
import * as development from "./developmentstatus.js";
import * as dialogs from "./dialogs.js";
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as synchronous from "./synchronous.js";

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
 * The Part def tab, `view` = {part, def, sheet, ip}. `context` =
 * {renamed(newName)}: called after Rename…, so the window follows.
 */
export function partDefTable(view, context) {
  return tableOf(partDefRows(view, context));
}

/**
 * The Part usage tab. `context` = {partRenamed(newName),
 * definitionChanged(newDef)}.
 */
export function partUsageTable(view, context) {
  return tableOf(usageRows(view, context));
}

function tableOf(rows) {
  const table = dom.element("table", "pa-table pa-general");
  for (const row of rows) table.append(row);
  return table;
}

function usageRows(view, context) {
  if (!usageOf(view)) return [settingRow("Part usage", gone(view))];
  return [
    settingRow("Part usage", usageNameCell(view, context)),
    settingRow("Definition", usageDefinitionCell(view, context)),
    settingRow("Description", usageDescriptionCell(view)),
  ];
}

function partDefRows(view, context) {
  if (!isInScope(view)) return readOnlyRows(view.def);
  const def = view.def;
  return [
    settingRow("Name", nameCell(def, context)),
    settingRow("Description", markedDescriptionCell(view)),
    settingRow("Kind", kindCell(def)),
    ...editableDevelopmentRows(def).map(([label, cell]) =>
      settingRow(label, cell),
    ),
    ...crossbarRows(def).map(([label, cell]) => settingRow(label, cell)),
    ...busBridgeRows(def).map(([label, cell]) => settingRow(label, cell)),
    ...crossingRows(def).map(([label, cell]) => settingRow(label, cell)),
    settingRow("Package", packageCell(def)),
  ];
}

/**
 * Development Status, except on the board: a system or a HW part is not
 * developed in this design (the user, 2026-12-20).
 */
function editableDevelopmentRows(def) {
  if (model.isOnTheBoard(def)) return [];
  return [[development.LABEL, development.statusCell(def, true)]];
}

function readOnlyDevelopmentRows(def) {
  if (model.isOnTheBoard(def)) return [];
  return [[development.LABEL, development.statusCell(def, false)]];
}

/** The part def is in scope (it may be changed here): the design's, or an
 * IP's in IP mode; never the library's. */
export function isInScope(view) {
  if (view.ip) return true;
  return levelOf(view.def) === "Design";
}

/** Where an out-of-scope part def is changed, for its tabs' notice. */
export function whyOutOfScope(def) {
  if (levelOf(def) === "IP") return "is an IP: change it in IP mode";
  return "is in the library";
}

function levelOf(def) {
  return model.levelOfDefinition(model.keyFor(def));
}

/** The part def, read only: its name, description, kind, crossbar, package. */
function readOnlyRows(def) {
  const rows = [
    ["Name", dom.element("b", "", def)],
    ["Description", dom.element("span", "", model.partDef(def).doc || "")],
    ["Kind", dom.element("span", "", model.kindOf(def) || "")],
    ...readOnlyDevelopmentRows(def),
    ...crossbarTextRows(def),
    ...busBridgeTextRows(def),
    ...crossingTextRows(def),
    ["Package", packageCell(def)],
  ];
  return rows.map(([label, cell]) => settingRow(label, cell));
}

/** 1 when the SDD needs a description this part def doesn't have yet. */
export function problemCount(view) {
  return needsDescription(view) ? 1 : 0;
}

/** A part def in scope with no description that the SDD describes: a
 * container, or one used as a part on some sheet. */
function needsDescription(view) {
  if (!view || !isInScope(view) || hasDescription(view.def)) return false;
  return isContainer(view.def) || isUsedAsAPart(view.def);
}

/** Some part def has a part of this one. */
function isUsedAsAPart(def) {
  return model
    .partDefNames()
    .some((owner) =>
      model
        .partsOf(owner)
        .some((part) => model.partType(owner, part.name) === def),
    );
}

function isContainer(def) {
  const definition = model.partDef(def);
  return Boolean(definition) && (definition.parts || []).length > 0;
}

function hasDescription(def) {
  return Boolean((model.partDef(def).doc || "").trim());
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

function usageDefinitionCell(view, context) {
  const cell = dom.element("span");
  const change = dom.button(
    "Change definition…",
    `Make ${view.part} a part of another part def; its wires stay where the port names match`,
    () => changeDefinitionMenu(view, context, change),
  );
  cell.append(dom.element("b", "", view.def), " ", change);
  return cell;
}

/** The part defs it could be, under the button; the current one ticked. */
function changeDefinitionMenu(view, context, button) {
  const entries = [{ head: `Type of ${view.part}` }];
  for (const name of model.instantiablePartDefNames()) {
    if (name === view.sheet) continue;
    entries.push({
      label: ticked(name, name === view.def),
      act: () => changeDefinition(view, context, name),
    });
  }
  const place = button.getBoundingClientRect();
  menus.menu(place.left, place.bottom, entries);
}

async function changeDefinition(view, context, def) {
  if (def === view.def) return;
  const done = await edits.setPartDef(view.sheet, view.part, def);
  if (done) context.definitionChanged(def);
}

/** "✓ name" for the current choice. */
function ticked(name, isCurrent) {
  return isCurrent ? `✓ ${name}` : name;
}

function usageDescriptionCell(view) {
  const field = dom.growingText(
    "pa-description",
    "what this part does here, in a line or two",
    usageOf(view).doc || "",
  );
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

const DESCRIPTION_NEEDED =
  "The SDD shows this description with the block diagrams (section 4): " +
  "write what it is and what it does";

/** The Description field, marked ⚠ when the SDD needs it. */
function markedDescriptionCell(view) {
  const cell = dom.element("span", "pa-description-cell");
  cell.append(descriptionCell(view.def));
  if (needsDescription(view)) dom.markMissing(cell, DESCRIPTION_NEEDED);
  return cell;
}

function descriptionCell(def) {
  const field = dom.growingText(
    "pa-description",
    "what it is, in a line or two",
    model.partDef(def).doc || "",
  );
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
  if (!canBeCrossbar(def)) return [];
  const text = addresses.isCrossbar(def)
    ? "yes: its manager ports get memory map windows"
    : "no";
  return [["Crossbar", dom.element("span", "", text)]];
}

/** Crossbar can be shown: the model has the Crossbar part def, and `def`
 * is inside the FPGA. */
export function canBeCrossbar(def) {
  return addresses.canMarkCrossbars() && model.isInsideFpga(def);
}

/** [Crossbar] when it can be one; else nothing. */
function crossbarRows(def) {
  if (!canBeCrossbar(def)) return [];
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

// ------------------------------------------------------------------ Bus bridge

const BRIDGE = "Bus bridge";

/** Bus bridge, read only: "yes: …" or "no". */
export function busBridgeTextRows(def) {
  if (!canBeBusBridge(def)) return [];
  const text = addresses.isBusBridge(def)
    ? "yes: the memory map passes through it"
    : "no";
  return [[BRIDGE, dom.element("span", "", text)]];
}

/** Bus bridge can be shown: the model has the BusBridge part def, and `def`
 * is inside the FPGA. */
export function canBeBusBridge(def) {
  return addresses.canMarkBusBridges() && model.isInsideFpga(def);
}

/** [Bus bridge] when it can be one; else nothing. */
function busBridgeRows(def) {
  if (!canBeBusBridge(def)) return [];
  return [[BRIDGE, busBridgeCell(def)]];
}

function busBridgeCell(def) {
  const box = dom.element("input");
  box.type = "checkbox";
  box.id = "paBusBridge";
  box.checked = addresses.isBusBridge(def);
  box.onchange = () => edits.setBusBridge(def, box.checked);
  const label = dom.element("label", "pa-choice");
  label.append(
    box,
    " the memory map passes through it: what its manager port reaches is in the window that reaches it",
  );
  return label;
}

// ------------------------------------------------------------------ Clock domain crossing

const CROSSING = "Clock domain crossing";

/** Clock domain crossing, read only: "yes" or "no", and its ports by clock. */
export function crossingTextRows(def) {
  if (!canBeCrossing(def)) return [];
  const holder = dom.element("span");
  holder.append(synchronous.isCrossing(def) ? "yes" : "no", crossingPorts(def));
  return [[CROSSING, holder]];
}

/** Clock domain crossing can be shown: the model has the part def, and
 * `def` is inside the FPGA. */
export function canBeCrossing(def) {
  return synchronous.canMarkCrossing() && model.isInsideFpga(def);
}

/** [Clock domain crossing] when it can be one; else nothing. */
function crossingRows(def) {
  if (!canBeCrossing(def)) return [];
  return [[CROSSING, crossingCell(def)]];
}

/**
 * ☑ it crosses clock domains on purpose (the user, 2026-12-10), and its
 * ports by clock, worked out from their own settings, so you see what it
 * crosses: "(asynchronous): rst · clk: rst_out".
 */
export function crossingCell(def, id = "paCrossing") {
  const box = dom.element("input");
  box.type = "checkbox";
  box.id = id;
  box.checked = synchronous.isCrossing(def);
  box.onchange = () => synchronous.setCrossing(def, box.checked);
  const label = dom.element("label", "pa-choice");
  label.append(box, " it crosses clock domains on purpose", crossingPorts(def));
  return label;
}

/** Its ports by clock; a ⚠ when it is marked but its ports are in one domain. */
function crossingPorts(def) {
  const text = synchronous.crossingText(def);
  const line = dom.element("div", "hint-s", text ? `ports: ${text}` : "");
  if (synchronous.isCrossing(def) && synchronous.domainCount(def) < 2)
    line.append(dom.element("span", "", "  ⚠ its ports are all in one domain"));
  return line;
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
