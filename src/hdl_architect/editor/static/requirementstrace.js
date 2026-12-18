// HA 2: the Requirements mode's Trace table (the user, 2026-12-18; mockups
// trace1.png and trace2.png): the SDD's section 6 tables, over the drawing
// only (the bars and the pane stay):
//
//   Trace table [By part usage (6.a)] [By requirement (6.b)]       [Close]
//   [filter]  24 part usages · 10 with a requirement · 14 with none ◌  ☐ only gaps
//   Part usage                                Requirements
//   EXTERNAL_SENSOR_SUBSYSTEM.GNSS_CTRL       (FC-02)
//   MOTOR_CTRL                                ◌ no requirement
//
// One row per part usage (6.a) or per requirement (6.b), the other side as
// chips. A click on a requirement selects it (the pane and the sheet
// follow); a click on a part usage opens its sheet with the part selected.
import * as dom from "./dom.js";
import * as interaction from "./interaction.js";
import * as render from "./render.js";
import * as requirements from "./requirements.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const chosen = requirements.chosen;
const settings = { tab: "units", filter: "", onlyGaps: false };
const TABS = [
  ["units", "By part usage (6.a)"],
  ["requirements", "By requirement (6.b)"],
];

export function openTrace() {
  chosen.traceWindow = true;
  chosen.scenarioWindow = false;
  render.render();
}

export function closeTrace() {
  chosen.traceWindow = false;
  render.render();
}

/** Draw the window again, or hide it. */
export function renderTrace(open) {
  const box = svg.$("reqTrace");
  const shown = open && chosen.traceWindow;
  box.hidden = !shown;
  if (!shown) return;
  const scrolled = box.scrollTop;
  box.innerHTML = "";
  box.append(titleBar(), controls(), table());
  box.scrollTop = scrolled;
}

function titleBar() {
  const bar = dom.element("div", "rs-title");
  bar.append(dom.element("b", "", "Trace table"));
  for (const [tab, text] of TABS) bar.append(tabButton(tab, text));
  const close = dom.element("button", "rs-close", "Close");
  close.onclick = closeTrace;
  bar.append(dom.element("span", "rv-spacer"), close);
  return bar;
}

function tabButton(tab, text) {
  const button = dom.element("button", "rt-tab", text);
  button.classList.toggle("cur", settings.tab === tab);
  button.dataset.tab = tab;
  button.onclick = () => {
    settings.tab = tab;
    render.render();
  };
  return button;
}

// ------------------------------------------------------------------ filter and totals

function controls() {
  const row = dom.element("div", "rs-controls");
  row.append(filterBox(), totals(), gapsSwitch());
  return row;
}

function filterBox() {
  const box = dom.input("filter", settings.filter);
  box.className = "rs-filter";
  box.oninput = () => {
    settings.filter = box.value;
    svg.$("reqTrace").querySelector(".rs-table").replaceWith(table());
  };
  return box;
}

function gapsSwitch() {
  const label = dom.element("label", "rs-switch");
  const box = dom.element("input");
  box.type = "checkbox";
  box.checked = settings.onlyGaps;
  box.onchange = () => {
    settings.onlyGaps = box.checked;
    render.render();
  };
  label.append(box, " only gaps");
  return label;
}

/** "24 part usages · 10 with a requirement · 14 with none ◌", or the requirements'. */
function totals() {
  const rows = allRows();
  const gaps = rows.filter((each) => each.isGap).length;
  const covered = rows.length - gaps;
  const words =
    settings.tab === "units"
      ? [
          `${rows.length} part usages`,
          `${covered} with a requirement`,
          "with none",
        ]
      : [`${rows.length} requirements`, `${covered} reach a part`, "do not"];
  const text = dom.element("span", "rs-totals", `${words[0]} · ${words[1]}`);
  if (gaps)
    text.append(dom.element("span", "rq-none", ` · ${gaps} ${words[2]} ◌`));
  return text;
}

// ------------------------------------------------------------------ the rows

/** [{key, label, chips, gapText, isGap}] for the open tab. */
function allRows() {
  return settings.tab === "units" ? unitRows() : requirementRows();
}

function unitRows() {
  const byPath = new Map(requirements.leafPaths().map((path) => [path, []]));
  for (const requirement of requirements.allRequirements())
    addReached(byPath, requirement);
  return [...byPath.keys()]
    .sort(lowerCase)
    .map((path) => unitRow(path, byPath));
}

/** The requirement, under each part usage it reaches. */
function addReached(byPath, requirement) {
  for (const path of requirements.reachedPaths(requirement.name)) {
    if (!byPath.has(path)) byPath.set(path, []);
    byPath.get(path).push(requirement);
  }
}

function unitRow(path, byPath) {
  const found = byPath.get(path);
  return {
    key: path,
    label: path,
    chips: found.map(requirementChip),
    gapText: "no requirement",
    isGap: !found.length,
  };
}

function requirementRows() {
  return requirements.allRequirements().map((requirement) => {
    const paths = requirements.reachedPaths(requirement.name);
    return {
      key: requirement.name,
      label: requirement.shortName,
      chips: paths.map(pathChip),
      gapText: gapOf(requirement),
      isGap: !paths.length,
    };
  });
}

/** "not allocated", or "not traced: S has no steps". */
function gapOf(requirement) {
  const empty = requirements.scenariosWithNoSteps(requirement.name);
  if (!empty.length) return "not allocated";
  return `not traced: ${empty.join(", ")} ${empty.length > 1 ? "have" : "has"} no steps`;
}

function lowerCase(first, second) {
  return first.toLowerCase().localeCompare(second.toLowerCase());
}

// ------------------------------------------------------------------ the table

function table() {
  const made = dom.element("table", "rs-table rt-table");
  const headings =
    settings.tab === "units"
      ? ["Part usage", "Requirements"]
      : ["Requirement", "Part usages"];
  const head = dom.element("tr");
  for (const text of headings) head.append(dom.element("th", "", text));
  made.append(head, ...allRows().filter(isShown).map(tableRow));
  return made;
}

function isShown(row) {
  if (settings.onlyGaps && !row.isGap) return false;
  const filter = settings.filter.trim().toLowerCase();
  if (!filter) return true;
  const text = [row.label, ...row.chips.map((chip) => chip.textContent)].join(
    " ",
  );
  return text.toLowerCase().includes(filter);
}

function tableRow(row) {
  const made = dom.element("tr");
  made.dataset.key = row.key;
  made.classList.toggle("rt-gap", row.isGap);
  made.classList.toggle("cur", row.key === chosen.selected);
  const first = dom.element(
    "td",
    settings.tab === "units" ? "rt-path" : "rt-id",
  );
  first.append(firstCell(row));
  const second = dom.element("td");
  if (row.isGap)
    second.append(dom.element("span", "rq-none", `◌ ${row.gapText}`));
  else second.append(...row.chips);
  made.append(first, second);
  return made;
}

function firstCell(row) {
  if (settings.tab === "units") return pathLink(row.key);
  const link = dom.element("a", "rt-link", row.label);
  link.onclick = () => selectRequirement(row.key);
  return link;
}

/** A requirement as a chip: a click selects it. */
function requirementChip(requirement) {
  const chip = dom.element("button", "rt-chip", requirement.shortName);
  chip.classList.toggle("cur", requirement.name === chosen.selected);
  chip.title = requirement.doc || "";
  chip.onclick = () => selectRequirement(requirement.name);
  return chip;
}

function pathChip(path) {
  const chip = pathLink(path);
  chip.className = "rt-part";
  return chip;
}

/** A part usage's path: a click opens its sheet with the part selected. */
function pathLink(path) {
  const link = dom.element("a", "rt-link", path);
  link.title = "Open its sheet";
  link.onclick = () => openPart(path);
  return link;
}

function selectRequirement(name) {
  chosen.selected = name;
  render.render();
}

function openPart(path) {
  const sheet = requirements.sheetOfPath(path);
  if (!sheet) return;
  chosen.traceWindow = false;
  interaction.openSheet(sheet);
  state.editor.sel = { kind: "part", name: path.split(".").pop() };
  render.render();
}
