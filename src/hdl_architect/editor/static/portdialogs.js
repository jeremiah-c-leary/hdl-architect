// HA 2: the port and interface windows.
//
// - New port: opened by Add a port ▸ family ▸ role (or "No interface
//   yet…"): the port's name, its interface's settings (e.g. a discrete's
//   `active`), "Exclude from the HDL" (@ExcludeFromHdl) and a description.
//   One model operation adds it all (core new_port).
// - Properties…: the same window for a port that exists
//   (set_port_properties).
// - New interface…: a new interface, its two roles, its signals and
//   settings, in the design's own package (add_interface). The New port
//   window then opens with it, or the port being changed takes it.
import * as belongsTo from "./belongsto.js";
import * as dom from "./dom.js";
import * as edits from "./edits.js";
import * as formDialog from "./formdialog.js";
import * as interfaces from "./interfaces.js";
import * as layout from "./layout.js";
import * as model from "./model.js";
import * as portStandard from "./portstandard.js";
import * as state from "./state.js";
import * as store from "./store.js";

// ------------------------------------------------------------------ the Add a port ▸ entries

/**
 * The interfaces to add a port with, by family, then "No interface yet…" and
 * "New interface…". `open(type)` opens the New port window.
 */
export function addPortEntries(open) {
  return interfaces.interfaceEntries({ current: null, pick: open }, [
    { label: "No interface yet…", act: () => open(null) },
    {
      label: "New interface…",
      act: () => newInterface((driver) => open(driver)),
    },
  ]);
}

// ------------------------------------------------------------------ New port

/**
 * The New port window for a port on a sheet's edge; `place` = {sheet, side,
 * y}. `type` is the chosen interface, or null for none yet.
 */
export async function newEdgePort(place, type) {
  const form = portForm({ def: place.sheet, type, usage: null });
  if ((await formDialog.askInDialog(portDialog(form))) !== "ok") return null;
  return store.applyOp("new_port", newPortArgs(form), (res) =>
    placeOnEdge(place, res.data.name, type),
  );
}

/** The New port window for a port of a component's part def `def`. */
/** A new port of part def `def`, of port def `type`; drawn on `side`
 * (IP mode's drawing says which), else where HA 2 places one. */
export async function newComponentPort(def, type, side) {
  const form = portForm({ def, type, usage: null });
  if ((await formDialog.askInDialog(portDialog(form))) !== "ok") return null;
  return store.applyOp("new_port", newPortArgs(form), (res) =>
    edits.placePort(def, res.data.name, side || componentSide(type)),
  );
}

function placeOnEdge(place, name, type) {
  layout.sheetLayout(place.sheet).edge[name] = { side: place.side, y: place.y };
  if (type && interfaces.isGlobalNet(type))
    edits.setPortSide(place.sheet, name, place.side);
}

/** Inputs on the left, outputs on the right: as HA 2 places them. */
function componentSide(type) {
  if (!type) return "left";
  return model.portDef(type).conjugateOf ? "left" : "right";
}

function newPortArgs(form) {
  const args = {
    def: form.def,
    name: form.fields.name.value.trim(),
    settings: settingValues(form),
    excludeFromHdl: form.fields.excluded.checked,
    doc: form.fields.doc.value.trim(),
  };
  if (form.type) args.type = form.type;
  return args;
}

// ------------------------------------------------------------------ Properties…

/** The port's window, to change its settings, exclusion and description. */
export async function portProperties(def, portName) {
  const usage = model.portsOfDef(def).find((port) => port.name === portName);
  if (!usage) return null;
  const form = portForm({ def, type: usage.type || null, usage });
  form.standard = portStandard.standardFields(usage);
  if ((await formDialog.askInDialog(portDialog(form))) !== "ok") return null;
  return store.applyOp("set_port_properties", propertiesArgs(form, portName));
}

/** What the Save sends; the standard only when it changed (an older
 * library has no InterfaceStandard, and a port left alone needs none). */
function propertiesArgs(form, portName) {
  const args = {
    def: form.def,
    port: portName,
    settings: settingValues(form),
    excludeFromHdl: form.fields.excluded.checked,
    doc: form.fields.doc.value.trim(),
  };
  const standard = portStandard.changedStandard(form.standard);
  if (standard) args.standard = standard;
  return args;
}

// ------------------------------------------------------------------ the port window

/** The fields: {def, type, usage, settings, fields: {name, excluded, doc}}. */
function portForm(context) {
  const { def, type, usage } = context;
  const settings = type ? interfaces.settingsOf(type) : [];
  return {
    ...context,
    settings: settings.map((setting) => settingField(setting, usage)),
    fields: {
      name: nameField(def, type, usage),
      excluded: checkbox(usage ? model.isExcludedFromHdl(usage) : false),
      doc: dom.input(
        "what it is, for readers outside FPGA design",
        docOf(usage),
      ),
    },
  };
}

function nameField(def, type, usage) {
  if (usage) {
    const shown = dom.input("", usage.name);
    shown.disabled = true;
    return shown;
  }
  const base = type ? interfaces.familyOf(type).toLowerCase() : "port";
  return dom.input("name", edits.uniquePortName(def, base));
}

function docOf(usage) {
  return usage && usage.doc ? usage.doc : "";
}

function checkbox(checked) {
  const box = dom.element("input");
  box.type = "checkbox";
  box.checked = checked;
  return box;
}

function portDialog(form) {
  const problem = dom.element("div", "mm-dlg-problem");
  return {
    title: form.usage
      ? `Port ${form.def}.${form.usage.name}`
      : `New port on ${form.def}`,
    hint: interfaceLine(form.type),
    body: portBody(form, problem),
    canSave: () => portProblems(form).length === 0,
    focus: form.usage ? form.fields.doc : form.fields.name,
    okText: form.usage ? "Save" : "Add port",
    className: "pd-dialog",
    onInput: () => formDialog.showProblems(problem, portProblems(form)),
  };
}

function portBody(form, problem) {
  return [
    formDialog.labelled("Name", form.fields.name),
    ...settingsBlock(form),
    excludedLine(form.fields.excluded),
    formDialog.labelled("Description", form.fields.doc),
    ...standardRows(form),
    problem,
  ];
}

/** An existing port's interface standard (a new port gets it later). */
function standardRows(form) {
  if (!form.standard) return [];
  return portStandard.standardBlock(form.def, form.standard);
}

function interfaceLine(type) {
  if (!type) return "No interface yet: set one later with Set interface ▸.";
  const note = interfaces.roleNote(type);
  return `Interface ${type} (${interfaces.familyOf(type)})${note ? ": " + note : ""}`;
}

function excludedLine(box) {
  const line = dom.element("label", "pd-check");
  line.append(
    box,
    document.createTextNode(
      " Exclude from the HDL: drawn and documented, but not a port of the " +
        "generated entity (e.g. a Zynq's DDR and boot flash pins)",
    ),
  );
  return line;
}

function portProblems(form) {
  const problems = [];
  if (!form.usage) problems.push(...nameProblems(form));
  for (const field of form.settings) problems.push(...settingProblems(field));
  return problems;
}

function nameProblems(form) {
  const name = form.fields.name.value.trim();
  if (!state.NAME_RE.test(name))
    return ["The name: a letter, then letters, digits and single underscores."];
  if (model.portsOfDef(form.def).some((port) => port.name === name))
    return [`${form.def} already has a port ${name}.`];
  return [];
}

// ------------------------------------------------------------------ settings

function settingsBlock(form) {
  if (!form.settings.length) return [];
  const heading = dom.element(
    "div",
    "hint-s",
    "Settings, from the interface (blank keeps its default):",
  );
  return [heading, ...form.settings.map(settingRow)];
}

function settingRow(field) {
  const row = formDialog.labelled(field.setting.name, field.input);
  if (field.setting.doc) row.title = field.setting.doc;
  return row;
}

/** One setting's field: a checkbox for a Boolean, a list for an enum def's values, else a text box. */
export function settingField(setting, usage) {
  const current = currentValue(setting, usage);
  if (setting.type === "Boolean") return booleanField(setting, current);
  if (setting.literals)
    return { setting, input: literalPicker(setting, current) };
  const placeholder = setting.default === null ? "" : String(setting.default);
  return {
    setting,
    input: dom.input(placeholder, current === null ? "" : String(current)),
  };
}

/** A list of three for a Boolean with no default, else a checkbox. */
function booleanField(setting, current) {
  if (isOpenBoolean(setting))
    return { setting, input: booleanPicker(setting, current) };
  return { setting, input: checkbox(Boolean(current ?? setting.default)) };
}

/**
 * A Boolean with no default: a checkbox cannot say "not set" apart from
 * false (the user, 2026-12-20: Reset style could never be saved as
 * asynchronous), so it is a list of three.
 */
function isOpenBoolean(setting) {
  return setting.type === "Boolean" && setting.default == null;
}

const BOOLEAN_WORDS = {
  synchronous: ["synchronous", "asynchronous"],
};

function booleanPicker(setting, current) {
  const [trueWord, falseWord] = BOOLEAN_WORDS[setting.name] || [
    "true",
    "false",
  ];
  const options = [
    ["", "(not set)"],
    ["true", trueWord],
    ["false", falseWord],
  ];
  const chosen = typeof current === "boolean" ? String(current) : "";
  return dom.picker(options, chosen);
}

/**
 * The enum def's values, and blank for its default. A value written before
 * enum defs ("Low") is shown as its literal, whatever its case.
 */
export function literalPicker(setting, current) {
  const blank = setting.default === null ? "(unset)" : `(${setting.default})`;
  const options = [
    ["", blank],
    ...setting.literals.map((name) => [name, name]),
  ];
  const chosen = literalOf(setting.literals, current);
  if (chosen !== null) return dom.picker(options, chosen);
  options.push([KEEP_VALUE, keptLabel(setting, current)]);
  return dom.picker(options, KEEP_VALUE);
}

/**
 * The list's choice for a value that is none of the literals ("rising
 * edge"): it is kept as it is unless another is chosen.
 */
export const KEEP_VALUE = "__keep__";

function keptLabel(setting, current) {
  return `${model.valueText(current)} (not ${setting.literals.join(" or ")})`;
}

/** The literal `current` names; "" for none; null for a value that is none of them. */
function literalOf(literals, current) {
  if (current === null) return "";
  const wanted = model.valueText(current).toLowerCase();
  return literals.find((name) => name.toLowerCase() === wanted) ?? null;
}

function currentValue(setting, usage) {
  const values = (usage && usage.redefines) || {};
  return values[setting.name] === undefined ? null : values[setting.name];
}

/** {setting: value or null}: null where the default applies. */
function settingValues(form) {
  const values = {};
  for (const field of form.settings.filter((each) => !isKept(each)))
    values[field.setting.name] = fieldValue(field);
  return values;
}

/** A value that is none of its enum def's literals, left as it was. */
export function isKept(field) {
  return field.input.value === KEEP_VALUE;
}

/** The field's value to save; null where the default applies. */
export function fieldValue(field) {
  const { setting, input } = field;
  if (setting.type === "Boolean") return booleanValue(setting, input);
  const text = input.value.trim();
  if (!text) return null;
  if (setting.type === "String" || setting.literals) return text;
  return Number(text);
}

/** A list of three: "" is not set; a checkbox: null where it is the default. */
function booleanValue(setting, input) {
  if (isOpenBoolean(setting))
    return input.value === "" ? null : input.value === "true";
  return input.checked === Boolean(setting.default) ? null : input.checked;
}

/** What is wrong with what is typed: a number setting that is not one. */
export function settingProblems(field) {
  const { setting, input } = field;
  if (!isNumberSetting(setting)) return [];
  const text = input.value.trim();
  if (!text || isNumberOfType(text, setting.type)) return [];
  return [
    `${setting.name}: a number${setting.type === "Integer" ? ", whole" : ""}.`,
  ];
}

/** Integer or Real: typed as text, so it can be wrong. */
function isNumberSetting(setting) {
  return setting.type === "Integer" || setting.type === "Real";
}

function isNumberOfType(text, type) {
  const number = Number(text);
  if (!Number.isFinite(number)) return false;
  return type !== "Integer" || Number.isInteger(number);
}

// ------------------------------------------------------------------ New interface…

/**
 * Ask for a new interface and add it; then `then(driverName)`. `places`
 * (belongsto.js): ask where it belongs; else it goes in the IP open in IP
 * mode, or the design.
 */
export async function newInterface(then, places) {
  const form = interfaceForm(places);
  if ((await formDialog.askInDialog(interfaceDialog(form))) !== "ok")
    return null;
  const res = await store.applyOp("add_interface", interfaceArgs(form));
  if (res && then) then(form.fields.driver.value.trim());
  return res;
}

const NEW_FAMILY = "__new__";

function interfaceForm(places) {
  const form = {
    places,
    fields: {
      family: familyPicker(),
      familyName: dom.input("e.g. MotorControl", ""),
      familyDoc: dom.input("what the family is for", ""),
      driver: dom.input("e.g. DshotOut", ""),
      mirror: dom.input("e.g. DshotIn", ""),
      doc: dom.input("what it is, in one line", ""),
    },
    signals: dom.element("div", "pd-rows"),
    settings: dom.element("div", "pd-rows"),
    mirrorTouched: false,
  };
  addSignalRow(form);
  return form;
}

function familyPicker() {
  const families = interfaces.familiesBySource();
  return dom.groupedPicker(
    [
      {
        label: "Standard library",
        names: families.library.map((family) => family.name),
      },
      {
        label: "This design",
        names: families.design.map((family) => family.name),
        extra: [[NEW_FAMILY, "New family…"]],
      },
    ],
    "",
  );
}

function interfaceDialog(form) {
  const problem = dom.element("div", "mm-dlg-problem");
  const check = () => onInterfaceInput(form, problem);
  return {
    title: "New interface",
    hint: interfaceHint(form.places),
    body: interfaceBody(form, problem),
    canSave: () => interfaceProblems(form).length === 0,
    focus: form.fields.family,
    okText: "Create",
    className: "pd-dialog",
    onInput: check,
  };
}

function interfaceBody(form, problem) {
  const { fields } = form;
  const newFamily = newFamilyBlock(fields);
  fields.family.onchange = () =>
    (newFamily.hidden = fields.family.value !== NEW_FAMILY);
  return [
    formDialog.labelled("Family", fields.family),
    newFamily,
    formDialog.labelled("Driving side", fields.driver),
    formDialog.labelled("Other side", fields.mirror),
    formDialog.labelled("Description", fields.doc),
    ...memberBlocks(form),
    ...(form.places ? belongsTo.placeSection(form.places) : []),
    problem,
  ];
}

/** The signal rows and the setting rows, each with its + Add button. */
function memberBlocks(form) {
  return [
    rowsBlock(
      { title: "Signals, seen from the driving side", columns: SIGNAL_COLUMNS },
      form.signals,
      () => focusName(addSignalRow(form)),
    ),
    rowsBlock(
      { title: "Settings (optional)", columns: SETTING_COLUMNS },
      form.settings,
      () => focusName(addSettingRow(form)),
    ),
  ];
}

function newFamilyBlock(fields) {
  const block = dom.element("div", "pd-indent");
  block.append(
    formDialog.labelled("Family name", fields.familyName),
    formDialog.labelled("Family description", fields.familyDoc),
  );
  block.hidden = true;
  return block;
}

const SIGNAL_COLUMNS = ["name", "direction", "width (bits)"];
const SETTING_COLUMNS = ["name", "type", "default"];

/** A heading, column headings, the rows, and + Add. */
function rowsBlock(heading, rows, addRow) {
  const block = dom.element("div", "pd-block");
  const add = dom.button("+ Add", `Add a row: ${heading.title}`, addRow);
  add.type = "button";
  block.append(
    dom.element("div", "hint-s", heading.title),
    columnHeadings(heading.columns),
    rows,
    add,
  );
  return block;
}

function columnHeadings(columns) {
  const row = dom.element("div", "pd-row pd-head");
  for (const column of columns) row.append(dom.element("span", "", column));
  return row;
}

/** Typing the driving side suggests the other side, until it is typed itself. */
function onInterfaceInput(form, problem) {
  const { driver, mirror } = form.fields;
  if (document.activeElement === mirror) form.mirrorTouched = true;
  if (!form.mirrorTouched) mirror.value = mirrorName(driver.value.trim());
  formDialog.showProblems(problem, interfaceProblems(form));
}

const ROLE_PAIRS = [
  ["Out", "In"],
  ["Tx", "Rx"],
  ["Controller", "Target"],
  ["Manager", "Subordinate"],
  ["Transmitter", "Receiver"],
];

function mirrorName(driver) {
  const pair = ROLE_PAIRS.find(([ending]) => driver.endsWith(ending));
  if (!pair) return "";
  return driver.slice(0, driver.length - pair[0].length) + pair[1];
}

// ------------------------------------------------------------------ signal and setting rows

function addSignalRow(form) {
  const row = memberRow(form.signals);
  row.fields = {
    name: dom.input("signal name", ""),
    direction: dom.picker(
      [
        ["out", "out"],
        ["in", "in"],
        ["inout", "inout"],
      ],
      "out",
    ),
    width: dom.input("bits", "1"),
  };
  row.prepend(row.fields.name, row.fields.direction, row.fields.width);
  return row;
}

function addSettingRow(form) {
  const row = memberRow(form.settings);
  const types = SETTING_TYPES.map((type) => [type, type]);
  row.fields = {
    name: dom.input("setting name", ""),
    type: dom.picker(types, "String"),
    defaultValue: defaultField("String"),
  };
  row.fields.type.onchange = () => changeDefaultField(row);
  row.prepend(row.fields.name, row.fields.type, row.fields.defaultValue);
  return row;
}

const SETTING_TYPES = ["Boolean", "Integer", "Real", "String"];

/** A setting's default: a picker for a Boolean, a text box for the rest. */
function defaultField(type) {
  if (type === "Boolean")
    return dom.picker(
      [
        ["", "no default"],
        ["true", "true"],
        ["false", "false"],
      ],
      "",
    );
  const hints = {
    Integer: "default: a whole number",
    Real: "default: a number",
    String: "default: text",
  };
  return dom.input(hints[type], "");
}

/** The type changed: the default field changes with it (and is emptied). */
function changeDefaultField(row) {
  const field = defaultField(row.fields.type.value);
  row.fields.defaultValue.replaceWith(field);
  row.fields.defaultValue = field;
}

/** After + Add: the new row's name field, so typing can go on. */
function focusName(row) {
  row.fields.name.focus();
}

/** A row with a ✕ that removes it; its fields go in front. */
function memberRow(rows) {
  const row = dom.element("div", "pd-row");
  const remove = dom.button("✕", "Remove", () => row.remove());
  remove.type = "button";
  row.append(remove);
  rows.append(row);
  return row;
}

function rowsOf(rows) {
  return [...rows.children].map((row) => row.fields);
}

// ------------------------------------------------------------------ checks and the request

function interfaceProblems(form) {
  return [
    ...familyProblems(form.fields),
    ...roleProblems(form.fields),
    ...signalProblems(rowsOf(form.signals)),
    ...rowsOf(form.settings).flatMap(settingRowProblems),
  ];
}

function familyProblems(fields) {
  if (!fields.family.value) return ["Choose a family."];
  if (fields.family.value !== NEW_FAMILY) return [];
  return nameProblem("The family name", fields.familyName.value);
}

function roleProblems(fields) {
  const problems = [
    ...nameProblem("The driving side", fields.driver.value),
    ...nameProblem("The other side", fields.mirror.value),
  ];
  if (
    fields.driver.value.trim() &&
    fields.driver.value.trim() === fields.mirror.value.trim()
  )
    problems.push("The two sides need different names.");
  return problems;
}

function nameProblem(what, text) {
  if (state.NAME_RE.test(text.trim())) return [];
  return [`${what}: a letter, then letters, digits and single underscores.`];
}

function signalProblems(signals) {
  if (!signals.length) return ["Add at least one signal."];
  return signals.flatMap((signal) => [
    ...nameProblem("A signal", signal.name.value),
    ...widthProblem(signal.width.value),
  ]);
}

function widthProblem(text) {
  const width = Number(text);
  if (Number.isInteger(width) && width >= 1) return [];
  return ["A width: a whole number, 1 or more."];
}

function settingRowProblems(setting) {
  const problems = nameProblem("A setting", setting.name.value);
  const text = setting.defaultValue.value.trim();
  if (text && defaultOf(setting) === undefined)
    problems.push(
      `${setting.name.value}: the default is not a ${setting.type.value}.`,
    );
  return problems;
}

/** A setting row's default, as its type; undefined if it is not one. */
function defaultOf(setting) {
  const text = setting.defaultValue.value.trim();
  const type = setting.type.value;
  if (type === "String") return text;
  if (type === "Boolean") return { true: true, false: false }[text];
  if (!isNumberOfType(text, type)) return undefined;
  return Number(text);
}

function interfaceArgs(form) {
  const { fields } = form;
  const isNew = fields.family.value === NEW_FAMILY;
  return {
    top: form.places ? belongsTo.chosenTop(form.places) : interfacesOwner(),
    family: isNew ? fields.familyName.value.trim() : fields.family.value,
    familyDoc: isNew ? fields.familyDoc.value.trim() : "",
    driver: fields.driver.value.trim(),
    mirror: fields.mirror.value.trim(),
    doc: fields.doc.value.trim(),
    signals: rowsOf(form.signals).map(signalArgs),
    settings: rowsOf(form.settings).map(settingArgs),
  };
}

const INTERFACE_HINT =
  "Two port defs: the side that drives the signals, and its mirror. Signals are seen from the driving side.";

/** What it is, and where it goes (unless Belongs to asks). */
function interfaceHint(places) {
  if (places) return INTERFACE_HINT;
  const where = state.editor.ipDef
    ? `the IP's own interfaces file, in ${state.editor.ipDef}'s folder`
    : "your design's own interfaces file";
  return `${INTERFACE_HINT} It goes in ${where}.`;
}

/** Whose interfaces file a new interface goes in: the IP open in IP mode
 * (its own folder), else the design's. */
function interfacesOwner() {
  return state.editor.ipDef || model.fpgaSheet() || state.editor.sheet;
}

function signalArgs(signal) {
  return {
    name: signal.name.value.trim(),
    direction: signal.direction.value,
    width: Number(signal.width.value),
  };
}

function settingArgs(setting) {
  const args = { name: setting.name.value.trim(), type: setting.type.value };
  if (setting.defaultValue.value.trim()) args.default = defaultOf(setting);
  return args;
}
