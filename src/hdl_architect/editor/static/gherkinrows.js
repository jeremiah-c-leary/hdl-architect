// HA 2: a scenario's Gherkin rows, in its Properties… window
// (docs/scenario-gherkin.md; the core's rules are core/scenario_gherkin.py
// and core/gherkin.py, this reads them to offer choices):
//
//   Gherkin
//     Context                        Keyword  Statement
//                                    Given    [The FPGA is out of reset   ]
//     [PS.FPD_CSR_2               ▾] When     [Software writes BUZZER_EN  ]
//     [BUZZER                     ▾] Then     [The FPGA drives the buzzer ]
//     [DroneControlFPGA (internal)▾] And      [The buzzer count goes up   ]
//     [+ And] [+ When] [+ Then]
//
// Each row is a `@GherkinStep` on the scenario's action def. A When's list
// offers the ports a stimulus can arrive by, a Then's the ports a result
// can be seen at (the sheet's own, and its hard blocks' turned round), then
// the FPGA itself. A Given has no port; an And under it may have one. The
// rows are saved with the window's OK, with its other fields.
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as portItems from "./portitems.js";

const GHERKIN_STEP = "GherkinStep";
const GHERKIN_KEYWORD = "GherkinKeyword";
const KEYWORDS = ["Given", "When", "Then", "And"];
const HARD_BLOCK = "HardMacro";
const TURNED = { in: "out", out: "in" };
/** A row's context in the list: none chosen yet (◌), none, the FPGA itself. */
const UNSET = "\u0000unset";
const NONE = "\u0000none";
const INTERNAL = "";
const OLD_LIBRARY =
  "Not in this design's copy of the standard library: it is older. Run `ha update-library` in the design's folder, then reload.";
const KEYS_HINT = "Alt+↑ and Alt+↓ move a row; Ctrl+Delete deletes it.";

// ------------------------------------------------------------------ reading

/** The scenario's rows in order: {keyword, statement, context}. */
export function rowsOf(actionDefName) {
  const definition = model.definition(actionDefName);
  const applied = (definition && definition.metadata) || [];
  return applied.filter(isGherkinStep).map(rowOf);
}

function isGherkinStep(applied) {
  return model.unqualifiedName(applied.type || "") === GHERKIN_STEP;
}

function rowOf(applied) {
  const values = applied.values || {};
  return {
    keyword: keywordOf(values.keyword),
    statement: values.statement || "",
    context: "context" in values ? values.context : null,
  };
}

/** `{"expr": "GherkinKeyword::When"}` -> "When". */
function keywordOf(value) {
  const text = value && value.expr ? value.expr : value;
  return String(text || "")
    .split("::")
    .pop();
}

/** The ports a row may name, each with the ways its items go seen from the
 * sheet's logic: [{name, ways: Set}], the sheet's own ports first. */
export function contextsOf(sheet) {
  const found = [];
  for (const port of portsWithGenerals(sheet))
    found.push({ name: model.portId(port), ways: waysOf(port) });
  for (const part of model.partsOf(sheet)) {
    if (!isHardBlock(part)) continue;
    for (const port of portsWithGenerals(model.keyFor(part.type, sheet)))
      found.push(hardBlockContext(part, port));
  }
  return found;
}

function portsWithGenerals(defName) {
  const found = [];
  for (const name of model.partGenerals(defName))
    found.push(...model.portsOfDef(name));
  return found;
}

function isHardBlock(part) {
  return model.partGenerals(part.type).has(HARD_BLOCK);
}

/** A hard block's port is seen from the other side: what the PS sends
 * arrives in the FPGA's logic. */
function hardBlockContext(part, port) {
  const ways = new Set([...waysOf(port)].map((way) => TURNED[way]));
  return { name: `${part.name}.${model.portId(port)}`, ways };
}

function waysOf(port) {
  const ways = new Set();
  for (const item of portItems.portItems(port)) {
    if (item.direction === "inout") {
      ways.add("in");
      ways.add("out");
    } else ways.add(item.direction);
  }
  return ways;
}

/**
 * A scenario's rows counted, for its row in the [Scenarios] window:
 * "Given 1 · When 1 · Then 1 · And 1", then "◌ 1" for each row still
 * waiting for its port; "" when it has none.
 */
export function countsText(actionDefName) {
  const rows = rowsOf(actionDefName);
  const parts = KEYWORDS.map((keyword) => [keyword, countOf(rows, keyword)])
    .filter(([, count]) => count > 0)
    .map(([keyword, count]) => `${keyword} ${count}`);
  const waiting = unsetCount(rows);
  if (waiting) parts.push(`◌ ${waiting}`);
  return parts.join(" · ");
}

function countOf(rows, keyword) {
  return rows.filter((row) => row.keyword === keyword).length;
}

/** Rows that must name a port (a When, a Then, an And under them) and
 * name none yet. */
function unsetCount(rows) {
  const kinds = rowKinds(rows);
  return rows.filter(
    (row, index) => kinds[index] !== "given" && row.context === null,
  ).length;
}

// ------------------------------------------------------------------ the table

/**
 * The Gherkin part of the window: {element, rows(), changed()}. `rows()`
 * gives what to save (blank rows left out); `changed()` whether it differs
 * from what the window opened with.
 */
export function gherkinSection(sheet, actionDefName) {
  const section = dom.element("div", "gk-section");
  section.append(dom.element("div", "gk-title", "Gherkin"));
  if (!model.attributeDef(GHERKIN_KEYWORD)) {
    section.append(dom.element("div", "pa-empty gk-old-library", OLD_LIBRARY));
    return { element: section, rows: () => [], changed: () => false };
  }
  const before = rowsOf(actionDefName);
  const table = newTable(sheet, before);
  section.append(table.grid, addButtons(table), keysHint());
  drawRows(table);
  const savedRows = () => rowsToSave(table.rows);
  return {
    element: section,
    rows: savedRows,
    changed: () => JSON.stringify(savedRows()) !== JSON.stringify(before),
  };
}

/** The rows being edited (a new scenario starts with one empty Given). */
function newTable(sheet, before) {
  return {
    sheet,
    contexts: contextsOf(sheet),
    rows: before.length ? before.map((row) => ({ ...row })) : [emptyGiven()],
    grid: dom.element("div", "gk-grid"),
  };
}

function emptyGiven() {
  return { keyword: "Given", statement: "", context: null };
}

function keysHint() {
  return dom.element("div", "hint-s gk-keys", KEYS_HINT);
}

/** The rows as saved: a blank row (no statement, no port) is left out. */
function rowsToSave(rows) {
  return rows.filter(isFilledIn).map(savedRow);
}

function isFilledIn(row) {
  return row.statement.trim() !== "" || typeof row.context === "string";
}

function savedRow(row) {
  const saved = { keyword: row.keyword, statement: row.statement.trim() };
  if (typeof row.context === "string") saved.context = row.context;
  return saved;
}

function drawRows(table, focusRow, focusColumn) {
  table.grid.replaceChildren(...headings());
  const kinds = rowKinds(table.rows);
  table.rows.forEach((row, index) => {
    const place = { table, row, index, kind: kinds[index] };
    table.grid.append(...rowCells(place));
  });
  if (focusRow !== undefined) focusCell(table, focusRow, focusColumn);
}

function headings() {
  return ["Context", "Keyword", "Statement", ""].map((text) =>
    dom.element("div", "gk-head", text),
  );
}

/** Each row's kind: what its context must carry. "given" for a Given and
 * the Ands under it, "in" for a When and its Ands, "out" for a Then's. */
function rowKinds(rows) {
  let current = "given";
  return rows.map((row) => {
    if (row.keyword === "Given") current = "given";
    else if (row.keyword === "When") current = "in";
    else if (row.keyword === "Then") current = "out";
    return current;
  });
}

/** A row's cells; `place` is {table, row, index, kind}. */
function rowCells(place) {
  const keyword = dom.element("div", "gk-keyword", place.row.keyword);
  return [
    contextCell(place),
    keyword,
    statementField(place),
    rowButtons(place.table, place.index),
  ];
}

// ------------------------------------------------------------------ cells

function contextCell(place) {
  const { table, row, kind } = place;
  if (row.keyword === "Given") return dom.element("div", "gk-no-context");
  const field = dom.picker(
    contextOptions(table, kind),
    selectedContext(row, kind),
  );
  if (typeof row.context === "string") keepMissing(field, table, row.context);
  field.className = "gk-context";
  field.dataset.row = place.index;
  field.onchange = () => {
    row.context = contextValue(field.value);
    markUnset(field);
  };
  markUnset(field);
  field.onkeydown = (event) => rowKeys(event, place, 0);
  return field;
}

/** ◌ until a port is chosen: a decision is needed. */
function markUnset(field) {
  field.classList.toggle("gk-unset", field.value === UNSET);
}

/** The list for a row of this kind: ◌ or (none) first, the ports that
 * carry its way, then the FPGA itself. */
function contextOptions(table, kind) {
  const first = kind === "given" ? [NONE, "(none)"] : [UNSET, "◌ choose…"];
  const ports = table.contexts.filter(
    (context) => kind === "given" || context.ways.has(kind),
  );
  return [
    first,
    ...ports.map((context) => [context.name, context.name]),
    [INTERNAL, `${model.unqualifiedName(table.sheet)} (internal)`],
  ];
}

/** The list's value for the row's context. A port deleted since is kept,
 * so the window shows it and the rule finds it. */
function selectedContext(row, kind) {
  if (typeof row.context === "string") return row.context;
  return kind === "given" ? NONE : UNSET;
}

function contextValue(value) {
  return value === UNSET || value === NONE ? null : value;
}

function statementField(place) {
  const { row } = place;
  const field = dom.input(placeholderOf(row.keyword), row.statement);
  field.className = "gk-statement";
  field.dataset.row = place.index;
  field.oninput = () => {
    row.statement = field.value;
  };
  field.onkeydown = (event) => rowKeys(event, place, 1);
  return field;
}

function placeholderOf(keyword) {
  if (keyword === "Given") return "the state it starts in";
  if (keyword === "When") return "what arrives at the port";
  if (keyword === "Then") return "what is seen at the port";
  return "and also…";
}

/** A port the list does not offer (deleted since, or one that cannot
 * carry this row's way after a move): add it, so the row shows it. */
function keepMissing(field, table, context) {
  if ([...field.options].some((option) => option.value === context)) return;
  const known = table.contexts.some((each) => each.name === context);
  const why = known ? "wrong way" : "not found";
  field.append(new Option(`${context} (${why})`, context));
  field.value = context;
}

// ------------------------------------------------------------------ rows

/** A row's mouse buttons; the keys do the same (KEYS_HINT). */
function rowButtons(table, index) {
  const buttons = dom.element("div", "gk-row-buttons");
  buttons.append(
    rowButton("↑", "Move up (Alt+↑)", () => moveUp(table, index)),
    rowButton("↓", "Move down (Alt+↓)", () => moveDown(table, index)),
    rowButton("✕", "Delete the row (Ctrl+Delete)", () =>
      deleteRow(table, index),
    ),
  );
  return buttons;
}

function rowButton(text, title, act) {
  const made = dom.element("button", "gk-row-button", text);
  Object.assign(made, { type: "button", title, tabIndex: -1 });
  made.onclick = act;
  return made;
}

/** Enter in a row's list goes on to its statement (not OK); Alt+↑/↓ move
 * the row; Ctrl+Delete deletes it. */
function rowKeys(event, place, column) {
  const act = keyAction(event, column);
  if (!act) return;
  event.preventDefault();
  event.stopPropagation();
  act(place.table, place.index);
}

/** The keys a row's fields take: "Enter" only in its list (in the
 * statement, Enter is the window's OK). */
const ROW_KEYS = [
  ["Enter", (event, column) => column === 0, () => goToStatement],
  ["ArrowUp", (event) => event.altKey, () => moveUp],
  ["ArrowDown", (event) => event.altKey, () => moveDown],
  ["Delete", (event) => event.ctrlKey, () => deleteRow],
];

function keyAction(event, column) {
  const found = ROW_KEYS.find(
    ([key, applies]) => key === event.key && applies(event, column),
  );
  return found ? found[2]() : null;
}

function goToStatement(table, index) {
  focusCell(table, index, 1);
}

function moveUp(table, index) {
  moveRow(table, index, -1);
}

function moveDown(table, index) {
  moveRow(table, index, 1);
}

function moveRow(table, index, step) {
  const target = index + step;
  if (target < 0 || target >= table.rows.length) return;
  const [row] = table.rows.splice(index, 1);
  table.rows.splice(target, 0, row);
  drawRows(table, target, 1);
}

function deleteRow(table, index) {
  table.rows.splice(index, 1);
  if (!table.rows.length) table.rows.push(emptyGiven());
  drawRows(table, Math.min(index, table.rows.length - 1), 1);
}

function focusCell(table, index, column) {
  const selector = column === 0 ? ".gk-context" : ".gk-statement";
  const field = table.grid.querySelector(`${selector}[data-row="${index}"]`);
  const fallback = table.grid.querySelector(
    `.gk-statement[data-row="${index}"]`,
  );
  (field || fallback).focus();
}

// ------------------------------------------------------------------ adding

function addButtons(table) {
  const buttons = dom.element("div", "gk-add");
  for (const keyword of ["And", "When", "Then"])
    buttons.append(addButton(table, keyword));
  return buttons;
}

function addButton(table, keyword) {
  const made = dom.element("button", "at-button gk-add-button", `+ ${keyword}`);
  made.type = "button";
  made.onclick = () => addRow(table, keyword);
  return made;
}

/** A new row at the end; the keyboard goes to its port (a When, a Then,
 * an And), or its statement when it has none to choose. */
function addRow(table, keyword) {
  table.rows.push({ keyword, statement: "", context: null });
  drawRows(table, table.rows.length - 1, 0);
}
