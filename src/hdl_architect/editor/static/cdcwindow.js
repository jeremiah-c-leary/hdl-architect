// HA 2: the CDC window (the top bar's CDC; the user, 2026-12-10): clock
// domain crossings for the whole FPGA, not one sheet. Its header has the
// numbers; its tabs the work: Clock groups, then Crossings (2026-12-11,
// cdccrossingstab.js).
//
//   CDC: DroneControlFPGA                                             [Close]
//   Clocks 3 · ⚠ 3 not in a group · Groups 0 · 0 without a justification · ⚠ Clock arcs 0 of 2 set
//   [Clock groups ⚠5]
//     Not in a group
//        Clock               Frequency  Traces to                Group
//     ⚠  ps_ref_clk          50 MHz     (FPGA pin)               [— choose — ▾]
//     ⚠  PS.sys_clk_100mhz   100 MHz    ⚠ clock arc not set      [— choose — ▾]
//     ps_clocks   3 clocks                                  [Rename…] [✕]
//        Justification [why are these clocks synchronous?            ]
//        ...
//     [+ Clock group]
//
// A clock's Group list moves it from group to group. A group is made with
// its name only; its justification is typed later (a ⚠ until then). A ⚠
// "clock arc not set" opens that part def's Port usages. Each change is one
// operation, one undo step (core/clock_group_ops.py).
import * as clocks from "./cdcclocks.js";
import * as crossings from "./cdccrossings.js";
import * as crossingsTab from "./cdccrossingstab.js";
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";

const NO_GROUP = "";
const GROUPS_TAB = "clockGroups";
const CROSSINGS_TAB = "crossings";

/** The tab the window shows. */
let currentTab = GROUPS_TAB;
const COLUMNS = ["", "Clock", "Frequency", "Traces to", "Group"];

// ------------------------------------------------------------------ open and close

export function openCdcWindow() {
  svg.$("cdcView").hidden = false;
  drawWindow();
}

export function closeCdcWindow() {
  svg.$("cdcView").hidden = true;
}

function isOpen() {
  return !svg.$("cdcView").hidden;
}

svg.$("cdcBtn").onclick = () => openCdcWindow();
svg.$("cdcClose").onclick = closeCdcWindow;
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape" || !isOpen()) return;
  if (document.querySelector("dialog[open]")) return;
  if (!svg.$("partActionsView").hidden || event.defaultPrevented) return;
  closeCdcWindow();
});
window.addEventListener(state.MODEL_SAVED_EVENT, () => {
  if (isOpen()) drawWindow();
});

// ------------------------------------------------------------------ the window

/** The FPGA the window is about; null before there is one. */
function topOf() {
  return model.fpgaSheet() || null;
}

function drawWindow() {
  const top = topOf();
  svg.$("cdcTitle").textContent = top ? `CDC: ${top}` : "CDC";
  const body = svg.$("cdcBody");
  body.innerHTML = "";
  svg.$("cdcStats").innerHTML = "";
  svg.$("cdcTabs").innerHTML = "";
  if (!top) {
    body.append(dom.element("div", "hint-s pa-empty", "No FPGA sheet yet."));
    return;
  }
  const view = viewOf(top);
  drawStatistics(view);
  drawTabs(view);
  body.append(tabBody(view));
}

function viewOf(top) {
  return {
    top,
    rows: clocks.clockRows(top),
    groups: clocks.clockGroups(top),
    crossings: crossings.crossingsOf(top),
    unmarked: crossings.unmarkedParts(top),
  };
}

function tabBody(view) {
  if (currentTab === CROSSINGS_TAB)
    return crossingsTab.crossingsTab(view, drawWindow);
  return groupsTab(view);
}

/** Show a tab: "clockGroups" or "crossings". */
export function showCdcTab(tab) {
  currentTab = tab;
  drawWindow();
}

/** Clocks 3 · ⚠ 3 not in a group · Groups 1 · ⚠ 1 without a justification · Clock arcs 0 of 2 set · Crossings 14 · ⚠ 14 to review · 0 need a fix */
function drawStatistics(view) {
  const numbers = clocks.statistics(view.top);
  const holder = svg.$("cdcStats");
  holder.append(statistic(`Clocks ${numbers.clocks}`, 0));
  holder.append(
    statistic(`${numbers.ungrouped} not in a group`, numbers.ungrouped),
  );
  holder.append(statistic(`Groups ${numbers.groups}`, 0));
  holder.append(
    statistic(
      `${numbers.unjustified} without a justification`,
      numbers.unjustified,
    ),
  );
  const unset = numbers.arcs - numbers.arcsSet;
  holder.append(
    statistic(`Clock arcs ${numbers.arcsSet} of ${numbers.arcs} set`, unset),
  );
  drawCrossingNumbers(holder, crossings.crossingCounts(view.crossings));
}

function drawCrossingNumbers(holder, counts) {
  holder.append(statistic(`Crossings ${counts.all}`, 0));
  holder.append(statistic(`${counts.toReview} to review`, counts.toReview));
  holder.append(statistic(`${counts.needsFix} need a fix`, counts.needsFix));
}

/** One number; ⚠ and amber when `problems` is not 0. */
function statistic(text, problems) {
  const made = dom.element("span", problems ? "cdc-stat pk-todo" : "cdc-stat");
  made.textContent = problems ? `⚠ ${text}` : text;
  return made;
}

/** [Clock groups ⚠5] [Crossings ⚠14]: each tab's problems, counted. */
function drawTabs(view) {
  const row = svg.$("cdcTabs");
  row.append(tabButton(GROUPS_TAB, "Clock groups", problemCount(view)));
  const open = crossingsTab.openCount(view);
  row.append(tabButton(CROSSINGS_TAB, "Crossings", open));
}

function tabButton(tab, text, count) {
  const label = `${text} ${count ? `⚠${count}` : "✓"}`;
  const isOn = tab === currentTab;
  const button = dom.element(
    "button",
    isOn ? "pk-tab pk-open" : "pk-tab",
    label,
  );
  button.dataset.tab = tab;
  button.classList.toggle("pk-todo", count > 0);
  button.onclick = () => showCdcTab(tab);
  return button;
}

function problemCount(view) {
  const rows = view.rows.filter(
    (row) => clocks.rowProblems(row, view.groups).length,
  );
  const groups = view.groups.filter(
    (group) => clocks.groupProblems(group, view.rows).length,
  );
  return rows.length + groups.length;
}

// ------------------------------------------------------------------ Clock groups

function groupsTab(view) {
  const holder = dom.element("div", "cdc-groups");
  holder.append(
    dom.element(
      "div",
      "hint-s pa-hint",
      "Every clock of the FPGA belongs in a clock group: clocks the architect says are synchronous to each other [attribute : ClockGroup on the FPGA's part def], and why.",
    ),
  );
  const ungrouped = view.rows.filter(
    (row) => !clocks.groupOf(view.groups, row.path),
  );
  if (ungrouped.length) holder.append(ungroupedBlock(view, ungrouped));
  for (const group of view.groups) holder.append(groupBlock(view, group));
  holder.append(addGroupButton(view));
  return holder;
}

function ungroupedBlock(view, rows) {
  const block = dom.element("div", "pa-group cdc-group");
  block.dataset.group = NO_GROUP;
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(
    dom.element("b", "", "Not in a group"),
    countNote(rows.length),
  );
  block.append(heading, clockTable(view, rows));
  return block;
}

function countNote(count) {
  return dom.element(
    "span",
    "pa-kinds",
    count === 1 ? "1 clock" : `${count} clocks`,
  );
}

function groupBlock(view, group) {
  const block = dom.element("div", "pa-group cdc-group");
  block.dataset.group = group.name;
  block.append(groupHeading(view, group), justificationLine(view, group));
  for (const problem of clocks.groupProblems(group, view.rows))
    block.append(dom.element("div", "pk-problems cdc-problem", `⚠ ${problem}`));
  const rows = view.rows.filter((row) => group.clocks.includes(row.path));
  if (rows.length) block.append(clockTable(view, rows));
  return block;
}

function groupHeading(view, group) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(
    dom.element("b", "", group.name),
    countNote(group.clocks.length),
  );
  heading.append(
    dom.button("Rename…", `Rename the clock group ${group.name}`, () =>
      renameGroup(view, group),
    ),
    dom.button(
      "✕",
      `Delete the clock group ${group.name}; its clocks are in no group`,
      () => deleteGroup(view, group),
    ),
  );
  return heading;
}

/** Its doc: typed here, saved on leaving the box. */
function justificationLine(view, group) {
  const field = dom.growingText(
    "cdc-justification",
    "why are these clocks synchronous? (one source, integer ratios, ...)",
    group.doc,
  );
  field.dataset.groupDoc = group.name;
  field.onchange = () =>
    store.applyOp("set_clock_group_doc", {
      def: view.top,
      name: group.name,
      doc: field.value,
    });
  const line = dom.element("label", "cdc-justification-line");
  line.append(dom.element("span", "", "Justification"), field);
  return line;
}

// ------------------------------------------------------------------ the clocks

function clockTable(view, rows) {
  const made = dom.element("table", "pk-table cdc-clocks");
  const head = dom.element("tr");
  for (const text of COLUMNS) head.append(dom.element("th", "", text));
  const body = dom.element("tbody");
  for (const row of rows) body.append(clockRow(view, row));
  made.append(dom.element("thead"), body);
  made.firstChild.append(head);
  return made;
}

function clockRow(view, row) {
  const problems = clocks.rowProblems(row, view.groups);
  const made = dom.element("tr", problems.length ? "pk-row pk-todo" : "pk-row");
  made.dataset.clock = row.path;
  const mark = dom.element("td", "pk-mark", problems.length ? "⚠" : "");
  mark.title = problems.join("; ");
  made.append(mark, dom.element("td", "cdc-path", row.path));
  made.append(dom.element("td", "", nets.fmtHz(row.freq) || "(not set)"));
  made.append(tracesToCell(row), groupCell(view, row));
  return made;
}

/** "(FPGA pin)", "(source clock)", "PS.ref_clk ← ps_ref_clk", or why it stopped. */
function tracesToCell(row) {
  const cell = dom.element("td", "cdc-trace");
  const trace = row.trace;
  if (trace.arcOf) cell.append(arcLink(trace));
  else if (trace.problem)
    cell.append(dom.element("span", "pk-problems", `⚠ ${trace.problem}`));
  else cell.textContent = traceText(row);
  return cell;
}

function traceText(row) {
  const trace = row.trace;
  if (trace.root === row.path)
    return row.kind === "pin" ? "(FPGA pin)" : "(source clock)";
  return [...trace.hops, trace.root].join(" ← ");
}

/** ⚠ clock arc not set: opens the part def's Port usages, where it is set. */
function arcLink(trace) {
  const link = dom.button(
    "⚠ clock arc not set",
    `${trace.problem}: set its Derived from on ${trace.arcOf}'s Port usages`,
    () => partActionsWindow.openPartDef(trace.arcOf, "ports"),
  );
  link.classList.add("cdc-arc-link");
  return link;
}

/** The group it is in: "— choose —" until it is in one. */
function groupCell(view, row) {
  const cell = dom.element("td", "");
  const current = clocks.groupOf(view.groups, row.path);
  const select = dom.element("select");
  select.dataset.clockGroup = row.path;
  select.append(new Option(current ? "(no group)" : "— choose —", NO_GROUP));
  for (const group of view.groups)
    select.append(new Option(group.name, group.name));
  select.value = current;
  select.onchange = () =>
    store.applyOp("set_clock_group", {
      def: view.top,
      clock: row.path,
      group: select.value || null,
    });
  cell.append(select);
  return cell;
}

// ------------------------------------------------------------------ groups: add, rename, delete

function addGroupButton(view) {
  const holder = dom.element("div", "pa-add");
  const button = dom.button(
    "+ Clock group",
    "A new clock group: its name now, its clocks and justification after",
    () => addGroup(view),
  );
  button.id = "cdcAddGroup";
  holder.append(button);
  return holder;
}

async function addGroup(view) {
  const name = await askName(view, { title: "New clock group", current: "" });
  if (name === null) return;
  store.applyOp("add_clock_group", { def: view.top, name });
}

async function renameGroup(view, group) {
  const title = `Rename the clock group ${group.name}`;
  const name = await askName(view, { title, current: group.name });
  if (name === null || name === group.name) return;
  store.applyOp("rename_clock_group", {
    def: view.top,
    old: group.name,
    new: name,
  });
}

/** A group's name, typed; null when cancelled. */
async function askName(view, spec) {
  const field = dom.input("a name: ps_clocks", spec.current);
  const pressed = await formDialog.askInDialog({
    title: spec.title,
    hint: "A letter, then letters, digits and single underscores.",
    body: [formDialog.labelled("Name", field)],
    canSave: () => isFreeName(view, field.value.trim(), spec.current),
    focus: field,
    okText: "OK",
    className: "pa-dialog",
  });
  return pressed === "ok" ? field.value.trim() : null;
}

function isFreeName(view, name, current) {
  if (name === current) return Boolean(name);
  const attributes = model.partDef(view.top).attributes || [];
  return (
    state.NAME_RE.test(name) && !attributes.some((each) => each.name === name)
  );
}

function deleteGroup(view, group) {
  if (
    !confirm(
      `Delete the clock group ${group.name}? Its clocks will be in no group.`,
    )
  )
    return;
  store.applyOp("delete_clock_group", { def: view.top, name: group.name });
}
