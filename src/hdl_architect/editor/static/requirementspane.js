// HA 2: the Requirements mode's left pane (the user, 2026-12-17,
// section_6-structure.md Round 9, mockup req_tree2.png):
//
//   REQUIREMENTS
//   [filter (ID or words)]
//   DGNC-SYS-001 Revision B - Section 5 Requirements
//   ▸ FC-13 1  From reset until the software…
//   ▾ FC-14 2  The FPGA shall flag "RC lost"…        (selected)
//       The FPGA shall flag "RC lost" and interrupt the software when …
//       [scenario] receiver_Communications_Lost  ◌ no steps   ×
//       [part]     RCVR_UART_RX_SYNC                          ×
//       [+ Scenario…] [+ Part def…]
//
// A click on a requirement selects it (the sheet then shows where it goes);
// ▸ ▾ open and close one without selecting it. Each allocation says what it
// is with a word, not a symbol (the user: ▶ looked like ▸).
import * as dom from "./dom.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as processPane from "./processpane.js";
import * as render from "./render.js";
import * as requirementMarks from "./requirementmarks.js";
import * as requirements from "./requirements.js";
import * as svg from "./svg.js";

const chosen = requirements.chosen;
const NO_REQUIREMENTS = "No requirements yet.";
const IMPORT_STEP = "import-requirements";

/** Show the pane (in the mode) or the usual side panel. */
export function renderPane(open) {
  svg.$("side").classList.toggle("rq-mode", open);
  svg.$("reqPane").hidden = !open;
  if (!open) return;
  svg.$("reqFilter").oninput = renderList;
  renderList();
}

function renderList() {
  const list = svg.$("reqList");
  list.innerHTML = "";
  const specifications = requirements.specifications();
  if (!specifications.length) list.append(noRequirements());
  for (const specification of specifications)
    list.append(...specificationRows(specification));
  list.append(dom.element("div", "rq-legend", LEGEND));
}

/** "No requirements yet." and a button to the step that says how to import
 *  them (the user, 2026-12-20: present the answer, don't make them look). */
function noRequirements() {
  const empty = dom.element("div", "rq-empty", NO_REQUIREMENTS + " ");
  const how = dom.element("button", "rq-how", "How to import…");
  how.addEventListener("click", () => processPane.openStepNamed(IMPORT_STEP));
  empty.append(how);
  return empty;
}

const LEGEND = "▸ ▾ open and close a requirement's allocations.";

function specificationRows(specification) {
  const shown = specification.requirements.filter(matchesFilter);
  if (!shown.length) return [];
  const heading = dom.element("div", "rq-spec", specification.name);
  return [heading, ...shown.flatMap(requirementRows)];
}

function matchesFilter(requirement) {
  const filter = svg.$("reqFilter").value.trim().toLowerCase();
  if (!filter) return true;
  const text = `${requirement.shortName} ${requirement.doc || ""}`;
  return text.toLowerCase().includes(filter);
}

// ------------------------------------------------------------------ a requirement

function requirementRows(requirement) {
  const rows = [headRow(requirement)];
  const isSelected = chosen.selected === requirement.name;
  if (isSelected) rows.push(dom.element("div", "rq-text", requirement.doc));
  if (isSelected || chosen.open.has(requirement.name))
    rows.push(...allocationRows(requirement));
  if (isSelected) rows.push(addRow(requirement));
  return rows;
}

/** "▸ FC-14 2 The FPGA shall flag…": the ID, how many allocations, the text. */
function headRow(requirement) {
  const row = dom.element("div", "rq-row");
  row.classList.toggle("cur", chosen.selected === requirement.name);
  row.dataset.requirement = requirement.name;
  row.append(
    toggle(requirement),
    dom.element("b", "rq-id", requirement.shortName),
  );
  row.append(
    countMark(requirement),
    dom.element("span", "rq-start", requirement.doc || ""),
  );
  row.title = requirement.doc || "";
  row.onclick = () => select(requirement.name);
  return row;
}

function toggle(requirement) {
  const isOpen = isOpenRequirement(requirement.name);
  const arrow = dom.element("span", "rq-toggle", isOpen ? "▾" : "▸");
  arrow.onclick = (event) => {
    event.stopPropagation();
    flipOpen(requirement.name);
  };
  return arrow;
}

function isOpenRequirement(name) {
  return chosen.selected === name || chosen.open.has(name);
}

function flipOpen(name) {
  if (chosen.open.has(name)) chosen.open.delete(name);
  else chosen.open.add(name);
  if (chosen.selected === name && !chosen.open.has(name))
    chosen.selected = null;
  render.render();
}

function countMark(requirement) {
  const count = requirements.allocationsOf(requirement.name).length;
  const mark = dom.element("span", "rq-count", count ? String(count) : "◌");
  if (!count) mark.classList.add("rq-none");
  mark.title = count ? `${count} allocation(s)` : "Not allocated yet";
  return mark;
}

/** Select a requirement (the sheet shows where it goes); clicked again, unselect it. */
export function select(name) {
  chosen.selected = chosen.selected === name ? null : name;
  render.render();
}

// ------------------------------------------------------------------ its allocations

function allocationRows(requirement) {
  return requirements
    .allocationsOf(requirement.name)
    .map((allocation) => allocationRow(requirement, allocation));
}

/** "[scenario] receiver_Communications_Lost ◌ no steps ×". */
function allocationRow(requirement, allocation) {
  const row = dom.element("div", "rq-alloc");
  row.append(dom.element("span", "rq-kind", allocation.kind));
  const name = dom.element("span", "rq-target", allocation.target);
  name.title = allocation.target;
  row.append(name, noteOf(allocation), removeButton(requirement, allocation));
  return row;
}

function noteOf(allocation) {
  const note = dom.element("span", "rq-note", noteText(allocation));
  if (note.textContent.startsWith("◌")) note.classList.add("rq-none");
  return note;
}

function noteText(allocation) {
  if (allocation.kind === "part def")
    return `every usage (${requirements.sheetPaths(allocation.target).length})`;
  if (allocation.kind !== "scenario") return "";
  const reached = requirements.scenarioReach(allocation.target).length;
  return reached ? `${reached} parts` : "◌ no steps";
}

function removeButton(requirement, allocation) {
  const button = dom.element("button", "rq-remove", "×");
  button.title = "Take this allocation off";
  button.onclick = (event) => {
    event.stopPropagation();
    requirementMarks.send(
      "remove_requirement_allocation",
      requirement,
      targetOf(allocation),
    );
  };
  return button;
}

function targetOf(allocation) {
  if (allocation.kind === "part def") return { def: allocation.target };
  return { to: allocation.target };
}

// ------------------------------------------------------------------ adding

function addRow(requirement) {
  const row = dom.element("div", "rq-add");
  const scenarios = addButton(
    "+ Scenario…",
    "Pick scenarios from the FPGA's tree",
  );
  scenarios.onclick = () => openScenarios();
  const partDefs = addButton(
    "+ Part def…",
    "Allocate to a part def: every usage of it",
  );
  partDefs.onclick = (event) => partDefMenu(event, requirement);
  row.append(scenarios, partDefs);
  return row;
}

function addButton(text, title) {
  const made = dom.element("button", "rq-add-button", text);
  made.title = title;
  return made;
}

let openScenarios = () => {};

/** The scenario window (requirementscenarios.js) says how to open it. */
export function onAddScenario(opener) {
  openScenarios = opener;
}

/** The design's own part defs (not the FPGA): a part def's allocation is written in it. */
function partDefMenu(event, requirement) {
  const names = model
    .partDefNames()
    .filter((name) => requirements.isInDesignFile(name))
    .filter((name) => name !== requirements.topName())
    .filter((name) => requirements.sheetPaths(name).length);
  event.stopPropagation();
  menus.menu(event.clientX, event.clientY, [
    { head: `Allocate ${requirement.shortName} to a part def (every usage)` },
    ...names.sort().map((name) => partDefChoice(requirement, name)),
  ]);
}

function partDefChoice(requirement, name) {
  const usages = requirements.sheetPaths(name).length;
  return {
    label: name,
    note: usages > 1 ? `${usages} usages in the FPGA` : "",
    act: () =>
      requirementMarks.send("allocate_requirement", requirement, { def: name }),
  };
}
