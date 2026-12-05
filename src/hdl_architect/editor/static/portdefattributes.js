// HA 2: a port def's Signals and Settings tables on the part def window's
// Port defs tab (partportdefstab.js), edited in place (the user,
// 2026-11-30: "I can add and remove signals as needed... change the
// timestamp from 64 to 48 bits").
//
//   Signals   Direction  Name   Type           Width
//             [out ▾]    [time] [LogicVector ▾] [48]     [✕]
//   Settings  Name       Type   Default        Set on ports
//             [rate_hz]  [Integer ▾] [1000]    timestamp0: 500   [✕]
//
// A signal is a directed attribute (a wire: Logic, or LogicVector of a
// width); a setting an undirected one (a parameter a port can give a
// value). Both are kept on the driving role, a mirror's signals swapped.
// One operation per change (set_interface_attributes), one undo step; the
// core refuses dropping a setting a port gives a value.
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";
import * as store from "./store.js";

const SWAP = { in: "out", out: "in", inout: "inout" };
const DIRECTIONS = [
  ["out", "out"],
  ["in", "in"],
  ["inout", "inout"],
];
const SIGNAL_TYPES = [
  ["Logic", "Logic"],
  ["LogicVector", "LogicVector"],
];
const SETTING_TYPES = ["Integer", "Real", "String", "Boolean"].map((type) => [
  type,
  type,
]);

// ------------------------------------------------------------------ what it has

/** Its signals, from this role's side: [{name, direction, width}]. */
export function signalsOf(group) {
  return attributesOf(group)
    .filter((attribute) => attribute.direction)
    .map((attribute) => ({
      name: attribute.name,
      direction: sideOf(group, attribute.direction),
      width: widthOf(attribute),
    }));
}

/** Its settings: [{name, type, default?}]. */
export function settingsOf(group) {
  return attributesOf(group)
    .filter((attribute) => !attribute.direction)
    .map((attribute) => {
      const setting = { name: attribute.name, type: attribute.type };
      if (attribute.default !== undefined) setting.default = attribute.default;
      return setting;
    });
}

function attributesOf(group) {
  return (group.driver && group.driver.attributes) || [];
}

function sideOf(group, direction) {
  return group.isMirror ? SWAP[direction] : direction;
}

function widthOf(attribute) {
  if (attribute.type !== "LogicVector") return 1;
  const width = (attribute.redefines || {}).width;
  return typeof width === "number" ? width : 1;
}

// ------------------------------------------------------------------ the tables

export function signalsTable(group) {
  const table = tableWith(["Direction", "Name", "Type", "Width", ""]);
  const body = table.querySelector("tbody");
  for (const attribute of inheritedSignals(group))
    body.append(inheritedSignalRow(group, attribute));
  signalsOf(group).forEach((signal, index) =>
    body.append(signalRow(group, signal, index)),
  );
  return table;
}

export function settingsTable(group) {
  const table = tableWith(["Name", "Type", "Default", "Set on ports", ""]);
  const body = table.querySelector("tbody");
  for (const attribute of inheritedSettings(group))
    body.append(inheritedSettingRow(group, attribute));
  settingsOf(group).forEach((setting, index) =>
    body.append(settingRow(group, setting, index)),
  );
  return table;
}

/** The signals it gets from the port defs it specializes. */
function inheritedSignals(group) {
  return inheritedOf(group).filter((attribute) => attribute.direction);
}

/** The settings it gets from the port defs it specializes. */
function inheritedSettings(group) {
  return inheritedOf(group).filter((attribute) => !attribute.direction);
}

function inheritedOf(group) {
  if (!group.driver) return [];
  return portItems.inheritedAttributes(group.driver);
}

/** A greyed row: changed on the port def it comes from. */
function inheritedSignalRow(group, attribute) {
  const row = dom.element("tr", "pa-row pa-library");
  const width = widthOf(attribute);
  row.append(dom.element("td", "", sideOf(group, attribute.direction)));
  row.append(dom.element("td", "", attribute.name));
  row.append(dom.element("td", "", width === 1 ? "Logic" : "LogicVector"));
  row.append(dom.element("td", "", width === 1 ? "" : String(width)));
  row.append(dom.element("td", "pa-type", `(from ${attribute.from})`));
  return row;
}

function inheritedSettingRow(group, attribute) {
  const row = dom.element("tr", "pa-row pa-library");
  row.append(dom.element("td", "", attribute.name));
  row.append(dom.element("td", "", attribute.type));
  row.append(dom.element("td", "", defaultText(attribute)));
  row.append(
    dom.element("td", "pa-type", valuesOnPorts(group, attribute.name)),
  );
  row.append(dom.element("td", "pa-type", `(from ${attribute.from})`));
  return row;
}

function tableWith(headings) {
  const table = dom.element("table", "pa-table");
  const head = dom.element("thead");
  const row = dom.element("tr");
  for (const text of headings) row.append(dom.element("th", "", text));
  head.append(row);
  table.append(head, dom.element("tbody"));
  return table;
}

function cell(content) {
  const made = dom.element("td");
  made.append(content);
  return made;
}

/** [out ▾] [time] [LogicVector ▾] [48] [✕]: each field saves on change. */
function signalRow(group, signal, index) {
  const row = dom.element("tr", "pa-row");
  row.dataset.signal = signal.name;
  const change = (field) => changeSignal(group, index, field);
  const direction = dom.picker(DIRECTIONS, signal.direction);
  direction.onchange = () => change({ direction: direction.value });
  const name = dom.input("e.g. valid", signal.name);
  name.onchange = () => change({ name: name.value.trim() });
  row.append(cell(direction), cell(name), ...widthCells(signal, change));
  row.append(cell(removeButton("signal", group, signal.name)));
  return row;
}

/** Type and Width: a Logic is one bit; a LogicVector has a width. */
function widthCells(signal, change) {
  const type = dom.picker(SIGNAL_TYPES, vectorType(signal));
  type.onchange = () => change({ width: type.value === "Logic" ? 1 : 2 });
  const width = dom.input("bits", String(signal.width));
  width.className = "pd-width";
  width.disabled = signal.width === 1;
  width.onchange = () => change({ width: Number(width.value) });
  return [cell(type), cell(width)];
}

function vectorType(signal) {
  return signal.width === 1 ? "Logic" : "LogicVector";
}

/** [rate_hz] [Integer ▾] [1000] timestamp0: 500 [✕]. */
function settingRow(group, setting, index) {
  const row = dom.element("tr", "pa-row");
  row.dataset.setting = setting.name;
  const change = (field) => changeSetting(group, index, field);
  const name = dom.input("e.g. rate_hz", setting.name);
  name.onchange = () => change({ name: name.value.trim() });
  const type = dom.picker(SETTING_TYPES, setting.type);
  type.onchange = () => change({ type: type.value, default: undefined });
  const fallback = dom.input("none", defaultText(setting));
  fallback.onchange = () =>
    change({ default: typedValue(fallback.value, setting.type) });
  row.append(cell(name), cell(type), cell(fallback));
  row.append(dom.element("td", "pa-type", valuesOnPorts(group, setting.name)));
  row.append(cell(removeButton("setting", group, setting.name)));
  return row;
}

function defaultText(setting) {
  return setting.default === undefined ? "" : String(setting.default);
}

/** "1000" as an Integer is 1000; "" is no default. */
function typedValue(text, type) {
  const trimmed = text.trim();
  if (trimmed === "") return undefined;
  if (type === "Integer" || type === "Real") return Number(trimmed);
  if (type === "Boolean") return trimmed.toLowerCase() === "true";
  return trimmed;
}

/** "TIMESTAMP.timestamp0: 500": the ports, of either role, that give it a value. */
function valuesOnPorts(group, settingName) {
  const roles = new Set([group.name, group.otherRole].filter(Boolean));
  return model
    .partDefNames()
    .flatMap((defName) =>
      model
        .portsOfDef(defName)
        .filter((port) => roles.has(model.unqualifiedName(port.type)))
        .flatMap((port) => portValue(defName, port, settingName)),
    )
    .join(", ");
}

function portValue(defName, port, settingName) {
  const value = (port.redefines || {})[settingName];
  if (value === undefined) return [];
  return [`${defName}.${model.portId(port)}: ${value}`];
}

function removeButton(kind, group, name) {
  return dom.button(
    "✕",
    `${group.name} no longer has the ${kind} ${name}`,
    () =>
      kind === "signal"
        ? save(group, {
            signals: signalsOf(group).filter((signal) => signal.name !== name),
          })
        : save(group, {
            settings: settingsOf(group).filter(
              (setting) => setting.name !== name,
            ),
          }),
  );
}

// ------------------------------------------------------------------ changes

function changeSignal(group, index, field) {
  const signals = signalsOf(group).map((signal, position) =>
    position === index ? { ...signal, ...field } : signal,
  );
  save(group, { signals });
}

function changeSetting(group, index, field) {
  const settings = settingsOf(group).map((setting, position) =>
    position === index ? withoutUndefined({ ...setting, ...field }) : setting,
  );
  save(group, { settings });
}

function withoutUndefined(setting) {
  const kept = { name: setting.name, type: setting.type };
  if (setting.default !== undefined) kept.default = setting.default;
  return kept;
}

/** + Signal: one more, out, one bit, named signal (then signal_2, ...): rename it in place. */
export async function addSignal(group) {
  const name = freeName(group, "signal");
  const signals = [...signalsOf(group), { name, direction: "out", width: 1 }];
  await save(group, { signals });
  return name;
}

/** + Setting: one more, an Integer with no default, named setting: rename it in place. */
export async function addSetting(group) {
  const name = freeName(group, "setting");
  const settings = [...settingsOf(group), { name, type: "Integer" }];
  await save(group, { settings });
  return name;
}

function freeName(group, base) {
  const taken = new Set(attributesOf(group).map((attribute) => attribute.name));
  let name = base;
  for (let number = 2; taken.has(name); number += 1) name = `${base}_${number}`;
  return name;
}

/** One operation: both lists, the one not given as it is. */
function save(group, change) {
  const args = {
    def: group.name,
    signals: change.signals || signalsOf(group),
    settings: change.settings || settingsOf(group),
  };
  return store.applyOp("set_interface_attributes", args);
}
