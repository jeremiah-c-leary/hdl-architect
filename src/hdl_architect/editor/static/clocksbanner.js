// HA 2: the Clocks & resets banner (decided with the user, 2026-12-02):
//
//   Assign sinks of [● PS.sys_clk_100mhz · 100 MHz ▾]  6 on it
//     Unassigned on this sheet: 5 clock · 3 reset (+ 9 inside subsystems)
//                                          [Clock tree] [Reset tree] [✕]
//
// Picking a source assigns its sinks: the sheet dims but for the ports that
// can join (render.js), and a click puts a port on the net or takes it off
// again (interaction.js). The count inside subsystems is what a subsystem's
// only clock (or reset) input carries along when it joins (core.ops).
import * as clockTree from "./clocktree.js";
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as modes from "./modes.js";
import * as nets from "./nets.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const NO_SOURCE = "";
const KIND_HEADINGS = { clock: "Clocks", reset: "Resets", sysref: "SYSREF" };

/** Draw the banner again for the open sheet. */
export function refreshBanner() {
  const banner = svg.$("modeBanner");
  banner.innerHTML = "";
  const sheet = state.editor.sheet;
  if (!sheet || !model.partDef(sheet)) return;
  banner.append(...sourcePicker(sheet), onNetText(sheet));
  banner.append(unassignedText(sheet), dom.element("span", "rv-spacer"));
  banner.append(...treeButtons(), closeButton());
}

// ------------------------------------------------------------------ the source

/** "Assign sinks of", the armed net's colour, and the sources by kind. */
function sourcePicker(sheet) {
  const label = dom.element("span", "cb-label", "Assign sinks of");
  const select = dom.element("select", "cb-source");
  select.append(new Option("(pick a source)", NO_SOURCE));
  for (const group of sourceGroups(sheet)) select.append(group);
  select.value = state.editor.armedNet || NO_SOURCE;
  select.onchange = () => nets.armNet(netNamed(sheet, select.value));
  return [label, swatch(sheet), select];
}

/** An <optgroup> per kind (Clocks, Resets, SYSREF) of the nets with a source. */
function sourceGroups(sheet) {
  const groups = [];
  for (const [cat, heading] of Object.entries(KIND_HEADINGS)) {
    const sourced = sourcedNets(sheet).filter((net) => net.cat === cat);
    if (sourced.length) groups.push(optionGroup(heading, sourced));
  }
  return groups;
}

function optionGroup(heading, sourced) {
  const group = dom.element("optgroup");
  group.label = heading;
  for (const net of sourced)
    group.append(new Option(sourceLabel(net), net.name));
  return group;
}

function sourcedNets(sheet) {
  return nets.netsOf(sheet).nets.filter((net) => net.src);
}

/** "PS.sys_clk_100mhz · 100 MHz". */
function sourceLabel(net) {
  if (!net.freq) return net.name;
  return `${net.name} · ${nets.fmtHz(net.freq)}`;
}

function netNamed(sheet, name) {
  return sourcedNets(sheet).find((net) => net.name === name) || null;
}

function swatch(sheet) {
  const mark = dom.element("span", "cb-swatch");
  const net = nets.armedNetOf(sheet);
  if (net) mark.style.background = net.color;
  return mark;
}

/** "6 on it": the sinks on the net being assigned. */
function onNetText(sheet) {
  const net = nets.armedNetOf(sheet);
  if (!net) return dom.element("span", "cb-count", "");
  const sinks = net.members.length - net.sources.length;
  return dom.element("span", "cb-count", `${sinks} on it`);
}

// ------------------------------------------------------------------ the statistics

/** "Unassigned on this sheet: 5 clock · 3 reset (+ 9 inside subsystems)". */
function unassignedText(sheet) {
  const counts = countByKind(unassignedEnds(sheet));
  const inside = insideCount(sheet, new Set([sheet]));
  const text = dom.element("span", "cb-unassigned", unassignedWords(counts));
  if (inside) text.append(` (+ ${inside} inside subsystems)`);
  if (!Object.keys(counts).length && !inside) text.classList.add("cb-done");
  return text;
}

function unassignedWords(counts) {
  const parts = Object.entries(counts).map(([cat, count]) => `${count} ${cat}`);
  if (!parts.length)
    return "Every clock and reset port on this sheet is assigned ✓";
  return `Unassigned on this sheet: ${parts.join(" · ")}`;
}

function countByKind(ends) {
  const counts = {};
  for (const { cat } of ends) counts[cat] = (counts[cat] || 0) + 1;
  return counts;
}

/** The sheet's clock, reset and SYSREF sinks on no net: [{end, cat}]. */
export function unassignedEnds(sheet) {
  const { byEnd } = nets.netsOf(sheet);
  const found = [];
  for (const end of nets.globalEnds(sheet)) {
    const info = nets.globalInfo(sheet, end);
    if (!info.source && !byEnd[model.endStr(end)])
      found.push({ end, cat: info.cat });
  }
  return found;
}

/** The unassigned sinks on the sheets of the subsystems inside, all the way down. */
function insideCount(sheet, seen) {
  let count = 0;
  for (const inner of subsystemsOn(sheet)) {
    if (seen.has(inner)) continue;
    seen.add(inner);
    count += unassignedEnds(inner).length + insideCount(inner, seen);
  }
  return count;
}

function subsystemsOn(sheet) {
  const defNames = model
    .partsOf(sheet)
    .map((part) => model.unqualifiedName(part.type));
  return defNames.filter(
    (name) => model.partDef(name) && model.partsOf(name).length,
  );
}

// ------------------------------------------------------------------ the buttons

function treeButtons() {
  return [
    treeButton("Clock tree", "clock", "The clock tree of this sheet"),
    treeButton("Reset tree", "reset", "The reset tree of this sheet"),
  ];
}

function treeButton(text, kind, title) {
  const button = dom.element("button", "cb-tree", text);
  button.title = title;
  button.onclick = () => clockTree.openClockTree(kind);
  return button;
}

function closeButton() {
  const button = dom.element("button", "ab-close", "✕");
  button.title = "Close Clocks & resets";
  button.onclick = () => modes.closeMode();
  return button;
}
