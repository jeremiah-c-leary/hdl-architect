// HA 2: a port's interface standard, in its Properties… window
// (portdialogs.js; agreed with the user 2026-12-15, the SDD's 4.3 slice 3):
//
//   Interface standard (on ESC: every ESC part):
//   Standard   [DShot600                 ]
//   Fixed      ( ) Yes  ( ) No  (•) Not said
//   Its document:
//   Number     [          ]  Title [                    ]
//   Revision   [   ]  Date [YYYY-MM-DD]  Source [        ]
//
// The fields are the port's @InterfaceStandard (core/interface_standard_ops.py):
// set on the part def's port, so every part of that def has it. Saved with
// the rest of the window, one undo step; sent only when changed.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";

const METADATA = "InterfaceStandard";
const DOCUMENT_FIELDS = [
  ["documentNumber", "Number", "JESD79-4C"],
  ["title", "Title", "DDR4 SDRAM Standard"],
  ["revision", "Revision", "C"],
  ["date", "Date", "YYYY-MM-DD"],
  ["source", "Source", "its publisher or a URL"],
];
const FIXED_CHOICES = [
  ["yes", "Yes", true],
  ["no", "No", false],
  ["unsaid", "Not said", null],
];

/** The port's standard as the window shows it: {values, inputs, fixed}. */
export function standardFields(usage) {
  const values = standardOf(usage);
  const inputs = {
    standardName: dom.input("DShot600, PCIe Gen3", values.standardName || ""),
  };
  for (const [name, , example] of DOCUMENT_FIELDS)
    inputs[name] = dom.input(example, values[name] || "");
  return { values, inputs, fixed: fixedChoice(values.fixed) };
}

/** The port's @InterfaceStandard values ({} when it has none). */
export function standardOf(usage) {
  const applied = (usage.metadata || []).find(
    (each) => each.type.split("::").pop() === METADATA,
  );
  return (applied && applied.values) || {};
}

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

/** The window's rows for the standard: a heading, then the fields. */
export function standardBlock(def, fields) {
  const heading = dom.element(
    "div",
    "hint-s",
    `Interface standard (on ${def}: every ${def} part):`,
  );
  const rows = [
    heading,
    formDialog.labelled("Standard", fields.inputs.standardName),
  ];
  rows.push(fixedRow(fields.fixed));
  rows.push(dom.element("div", "hint-s", "Its document:"));
  for (const [name, label] of DOCUMENT_FIELDS)
    rows.push(formDialog.labelled(label, fields.inputs[name]));
  return rows;
}

/** Not a label, as labelled() makes: the radios have their own labels. */
function fixedRow(group) {
  const row = dom.element("div", "est-field");
  row.append(document.createTextNode("Fixed"), group);
  return row;
}

/** The fields to send, or null when nothing changed. */
export function changedStandard(fields) {
  const now = typedValues(fields);
  return sameValues(now, fields.values) ? null : now;
}

function typedValues(fields) {
  const now = {};
  for (const [name, input] of Object.entries(fields.inputs)) {
    const text = input.value.trim();
    if (text) now[name] = text;
  }
  const fixed = chosenFixed(fields.fixed);
  if (fixed !== null) now.fixed = fixed;
  return now;
}

function chosenFixed(group) {
  const checked = group.querySelector("input:checked");
  const choice = FIXED_CHOICES.find(([id]) => checked && id === checked.value);
  return choice ? choice[2] : null;
}

function sameValues(now, before) {
  const keys = new Set([...Object.keys(now), ...Object.keys(before)]);
  return [...keys].every((key) => now[key] === before[key]);
}
