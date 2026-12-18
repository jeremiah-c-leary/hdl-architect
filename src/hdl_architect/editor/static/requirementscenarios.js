// HA 2: the Requirements mode's scenario window (the user, 2026-12-17,
// section_6-structure.md Round 9, mockup req_scen_window2.png): [+ Scenario…]
// opens it over the block diagram only (the bars and the pane stay):
//
//   Scenarios for FC-14                                          [Close]
//   FC-14 The FPGA shall flag "RC lost" and interrupt the software…
//   [filter]  2 ticked · 38 scenarios · 35 with no steps yet  ☐ only scenarios with steps
//   Scenario                                   Steps        Also allocated to it
//   ▾ Operational
//     ▾ Communication Links
//       ☑ receiver_Communications_Lost         ◌ none yet   FC-12
//
// One column, scrolled. A tick allocates the requirement to the scenario
// (the FPGA's perform usage); an untick takes it off. Selecting another
// requirement in the pane switches the window to it.
import * as dom from "./dom.js";
import * as render from "./render.js";
import * as requirementMarks from "./requirementmarks.js";
import * as requirementsPane from "./requirementspane.js";
import * as requirements from "./requirements.js";
import * as svg from "./svg.js";

const chosen = requirements.chosen;
const settings = { filter: "", onlyWithSteps: false };

requirementsPane.onAddScenario(openWindow);

export function openWindow() {
  chosen.scenarioWindow = true;
  chosen.traceWindow = false;
  settings.filter = "";
  render.render();
}

export function closeWindow() {
  chosen.scenarioWindow = false;
  render.render();
}

/** Draw the window again, or hide it. */
export function renderWindow(open) {
  const box = svg.$("reqScenarios");
  const requirement = requirementMarks.selectedRequirement();
  const shown = open && chosen.scenarioWindow && Boolean(requirement);
  box.hidden = !shown;
  if (!shown) return;
  const scrolled = box.scrollTop;
  box.innerHTML = "";
  box.append(titleBar(requirement), textLine(requirement));
  box.append(controls(requirement), scenarioTable(requirement));
  box.scrollTop = scrolled;
}

function titleBar(requirement) {
  const bar = dom.element("div", "rs-title");
  bar.append(dom.element("b", "", `Scenarios for ${requirement.shortName}`));
  const close = dom.element("button", "rs-close", "Close");
  close.onclick = closeWindow;
  bar.append(close);
  return bar;
}

function textLine(requirement) {
  const line = dom.element("div", "rs-text");
  line.append(dom.element("b", "", `${requirement.shortName} `));
  line.append(requirement.doc || "");
  return line;
}

// ------------------------------------------------------------------ filter and totals

function controls(requirement) {
  const row = dom.element("div", "rs-controls");
  row.append(filterBox(), totals(requirement), stepsSwitch());
  return row;
}

function filterBox() {
  const box = dom.input("filter", settings.filter);
  box.className = "rs-filter";
  box.oninput = () => {
    settings.filter = box.value;
    refreshTable();
  };
  return box;
}

/** Only the table is drawn again while typing, so the filter keeps the focus. */
function refreshTable() {
  const requirement = requirementMarks.selectedRequirement();
  svg
    .$("reqScenarios")
    .querySelector(".rs-table")
    .replaceWith(scenarioTable(requirement));
}

/** "2 ticked · 38 scenarios · 35 with no steps yet". */
function totals(requirement) {
  const entries = allEntries();
  const ticked = entries.filter((entry) => isTicked(requirement, entry)).length;
  const empty = entries.filter(
    (entry) => !requirements.stepCount(entry.actionDef),
  ).length;
  const text = `${ticked} ticked · ${entries.length} scenarios · ${empty} with no steps yet`;
  return dom.element("span", "rs-totals", text);
}

function stepsSwitch() {
  const label = dom.element("label", "rs-switch");
  const box = dom.element("input");
  box.type = "checkbox";
  box.checked = settings.onlyWithSteps;
  box.onchange = () => {
    settings.onlyWithSteps = box.checked;
    refreshTable();
  };
  label.append(box, " only scenarios with steps");
  return label;
}

function allEntries() {
  const tree = requirements.scenarioTree();
  if (!tree) return [];
  return allIn(tree);
}

function allIn(node) {
  return [...node.actions, ...node.groups.flatMap(allIn)];
}

// ------------------------------------------------------------------ the tree

function scenarioTable(requirement) {
  const table = dom.element("table", "rs-table");
  const head = dom.element("tr");
  for (const text of ["Scenario", "Steps", "Also allocated to it"])
    head.append(dom.element("th", "", text));
  table.append(head);
  const tree = requirements.scenarioTree();
  if (tree) table.append(...nodeRows(requirement, tree, 0));
  return table;
}

/** A group's heading, then its scenarios and groups, indented by depth. */
function nodeRows(requirement, node, depth) {
  const scenarios = node.actions.filter(isShown);
  const inner = node.groups.flatMap((group) =>
    nodeRows(requirement, group, depth + 1),
  );
  const rows = scenarios.map((entry) => scenarioRow(requirement, entry, depth));
  if (!rows.length && !inner.length) return [];
  if (depth === 0) return [...rows, ...inner];
  return [groupRow(node, depth), ...rows, ...inner];
}

function isShown(entry) {
  if (settings.onlyWithSteps && !requirements.stepCount(entry.actionDef))
    return false;
  const filter = settings.filter.trim().toLowerCase();
  return !filter || entry.perform.toLowerCase().includes(filter);
}

function groupRow(node, depth) {
  const row = dom.element("tr", "rs-group");
  const cell = dom.element("td", "", `▾ ${node.name}`);
  cell.colSpan = 3;
  cell.style.paddingLeft = indent(depth - 1);
  row.append(cell);
  return row;
}

function indent(depth) {
  return `${8 + depth * 20}px`;
}

/** ☑ name · steps (or ◌ none yet) · the other requirements on it. */
function scenarioRow(requirement, entry, depth) {
  const row = dom.element("tr", "rs-scenario");
  const ticked = isTicked(requirement, entry);
  row.classList.toggle("rs-ticked", ticked);
  const cell = dom.element("td");
  cell.style.paddingLeft = indent(depth);
  cell.append(tickBox(requirement, entry, ticked), ` ${entry.perform}`);
  row.append(cell, stepsCell(entry), othersCell(requirement, entry));
  return row;
}

function tickBox(requirement, entry, ticked) {
  const box = dom.element("input");
  box.type = "checkbox";
  box.checked = ticked;
  box.dataset.scenario = entry.perform;
  box.onchange = () => {
    const operation = box.checked
      ? "allocate_requirement"
      : "remove_requirement_allocation";
    requirementMarks.send(operation, requirement, { to: entry.perform });
  };
  return box;
}

function isTicked(requirement, entry) {
  return requirements
    .requirementsOfScenario(entry.perform)
    .includes(requirement.name);
}

function stepsCell(entry) {
  const count = requirements.stepCount(entry.actionDef);
  const cell = dom.element("td", "", count ? String(count) : "◌ none yet");
  if (!count) cell.className = "rq-none";
  return cell;
}

function othersCell(requirement, entry) {
  const others = requirements
    .requirementsOfScenario(entry.perform)
    .filter((name) => name !== requirement.name)
    .map((name) => requirements.requirementNamed(name).shortName);
  return dom.element("td", "", others.join(", "));
}
