// HA 2: a port's interface standard, in its Properties… window
// (portdialogs.js; agreed with the user 2026-12-17, M1-M3): the port picks
// a standard defined once (standards.js) and says whether it is fixed.
//
//   Interface standard (on Barometer: every Barometer part):
//   Standard   [UM10204: I2C, rev 7.0 (NXP)      ▾]
//              Standards are defined in Package → interface standards.
//   Fixed      (•) Yes  ( ) No  ( ) Not said
//
// Set on the part def's port, so every part of that def has it. The pick
// and Fixed are saved with the rest of the window, one undo step, and sent
// only when changed. Standards are defined, edited and deleted in the
// Package window (standards.js; the user, 2026-12-17). A port from before
// 2026-12-17 that carries the standard's fields itself says so, with the
// command that migrates it.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as standards from "./standards.js";

const NONE = "";
const FIXED_CHOICES = [
  ["yes", "Yes", true],
  ["no", "No", false],
  ["unsaid", "Not said", null],
];
const WHERE_DEFINED =
  "Protocol standards are defined in Package → protocol standards (Unknown: not found out yet).";
const OLD_PORT =
  "This port carries its standard's fields itself (from before standards " +
  "were defined once): run `ha op migrate_interface_standards top=…` to " +
  "turn them into a standard it picks.";

/** The port's pick as the window shows it: {before, list, fixed, old}. */
export function standardFields(usage) {
  const applied = appliedStandard(usage);
  const fixed = fixedOf(applied);
  const name = pickedName(applied);
  return {
    before: { standard: name, fixed: fixedOrNull(fixed) },
    list: standardList(name),
    fixed: fixedChoice(fixed),
    old: Boolean(applied && isOld(applied)),
  };
}

function appliedStandard(usage) {
  return (usage.metadata || []).find((applied) =>
    standards.isStandardName(applied.type),
  );
}

function fixedOf(applied) {
  return applied && applied.values ? applied.values.fixed : undefined;
}

function pickedName(applied) {
  if (!applied) return NONE;
  const name = applied.type.split("::").pop();
  return standards.isBase(name) ? NONE : name;
}

function isOld(applied) {
  const values = applied.values || {};
  return Object.keys(values).some((key) => key !== "fixed");
}

function fixedOrNull(value) {
  return value === true || value === false ? value : null;
}

// ------------------------------------------------------------------ the list

function standardList(current) {
  const list = dom.element("select", "ps-standard");
  fillList(list, current);
  return list;
}

function fillList(list, current) {
  list.replaceChildren(option(NONE, "(none)"));
  for (const name of standards.standardNames())
    list.append(option(name, standards.label(name)));
  list.value = current;
}

function option(value, text) {
  const made = dom.element("option", "", text);
  made.value = value;
  return made;
}

// ------------------------------------------------------------------ Fixed

function fixedChoice(current) {
  const group = dom.element("span", "ps-fixed");
  const name = `fixed-${Math.random().toString(36).slice(2)}`;
  for (const [id, text, value] of FIXED_CHOICES)
    group.append(radio(name, { id, text, checked: sameFixed(current, value) }));
  return group;
}

function sameFixed(current, value) {
  if (value === null) return current !== true && current !== false;
  return current === value;
}

function radio(name, choice) {
  const label = dom.element("label", "ps-choice");
  const input = dom.element("input");
  input.type = "radio";
  input.name = name;
  input.value = choice.id;
  input.checked = choice.checked;
  label.append(input, document.createTextNode(` ${choice.text}`));
  return label;
}

function chosenFixed(group) {
  const checked = group.querySelector("input:checked");
  const choice = FIXED_CHOICES.find(([id]) => checked && id === checked.value);
  return choice ? choice[2] : null;
}

// ------------------------------------------------------------------ the window's rows

/** The window's rows for the standard: a heading, the pick, Fixed. */
export function standardBlock(def, fields) {
  const heading = dom.element(
    "div",
    "hint-s",
    `Protocol standard (on ${def}: every ${def} part):`,
  );
  const rows = [heading, formDialog.labelled("Protocol standard", fields.list)];
  rows.push(dom.element("div", "hint-s ps-where", WHERE_DEFINED));
  rows.push(plainRow("Fixed", fields.fixed));
  if (fields.old) rows.push(dom.element("div", "hint-s ps-old", OLD_PORT));
  return rows;
}

/** Not a label, as labelled() makes: what it holds has its own labels. */
function plainRow(text, content) {
  const row = dom.element("div", "est-field");
  row.append(document.createTextNode(text), content);
  return row;
}

/** {standard, fixed} to send, or null when neither changed. */
export function changedStandard(fields) {
  const now = { standard: fields.list.value, fixed: chosenFixed(fields.fixed) };
  const before = fields.before;
  const same = now.standard === before.standard && now.fixed === before.fixed;
  return same ? null : now;
}
