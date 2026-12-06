// HA 2: the Estimate tab of the part def window (partactionswindow.js; the
// user, 2026-12-06: "We could have multiple vendor estimates and having it
// in its own tab allows us to display the data in a more efficient
// manner"). The part def's estimate in every device family the model has,
// grouped by vendor (core/estimate_table.py, GET /api/estimates):
//
//   Target: XCZU9EG (ZynqUltraScalePlus)
//   ▼ AMD
//     ▼ ZynqUltraScalePlus  ★ target
//         lut     [  200]  of 274080
//         ff      [  400]  of 548160
//         ...
//   ▼ Altera
//     ▶ Max10   (no estimate)
//
// A leaf's numbers are typed in place and saved when the field is left
// (set_estimate: one undo step; all zeros removes the family's estimate).
// A roll-up block (a Subsystem, the FPGA) shows the sum of its parts in each
// family, read only. A family with no estimate starts folded.
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as store from "./store.js";

/** The field that had the focus ("family|resource"), to give it back after
 * a save redraws the tab (Tab from field to field saves each one). */
let focusedKey = null;

/** The tab for part def `def`: filled in when the server answers. */
export function estimateTable(def) {
  const holder = dom.element("div", "pa-estimates");
  holder.addEventListener("focusin", rememberFocus);
  fillWhenFetched(holder, def);
  return holder;
}

/** An Estimate tab has nothing to fix (the banner counts what is not estimated). */
export function problemCount() {
  return 0;
}

async function fillWhenFetched(holder, def) {
  const top = model.fpgaSheet() || "";
  const query = `def=${encodeURIComponent(def)}&top=${encodeURIComponent(top)}`;
  const answer = await fetch(`/api/estimates?${query}`);
  const table = await answer.json();
  if (table.error) {
    holder.append(dom.element("div", "pa-empty", table.error));
    return;
  }
  holder.append(targetLine(table), ...vendorBlocks(table));
  giveFocusBack(holder);
}

function rememberFocus(event) {
  focusedKey = event.target.dataset.key || null;
}

function giveFocusBack(holder) {
  if (!focusedKey) return;
  const field = holder.querySelector(`[data-key="${focusedKey}"]`);
  if (field) field.focus();
}

/** "Target: XCZU9EG (ZynqUltraScalePlus)", and how a roll-up's numbers are. */
function targetLine(table) {
  const target = table.target;
  const where = target
    ? `Target: ${target.device} (${labelOf(target.family)})`
    : "No target device yet (Choose a device… above).";
  const rollUp = table.rollUp
    ? "  The sum of its parts in each family: estimate the parts."
    : "";
  return dom.element("div", "hint-s pe-target", where + rollUp);
}

function labelOf(family) {
  return family.replace(/Resources$/, "");
}

// ------------------------------------------------------------------ vendors and families

/** One folding block per vendor, in name order; families with no vendor last. */
function vendorBlocks(table) {
  const vendors = [...new Set(table.families.map((row) => row.vendor))].sort(
    byNameWithBlankLast,
  );
  return vendors.map((vendor) => vendorBlock(vendor, table));
}

function byNameWithBlankLast(one, other) {
  if (!one) return 1;
  if (!other) return -1;
  return one.localeCompare(other);
}

function vendorBlock(vendor, table) {
  const block = dom.element("details", "pe-vendor");
  block.open = true;
  block.append(dom.element("summary", "", vendor || "Other"));
  for (const row of table.families.filter((each) => each.vendor === vendor))
    block.append(familyBlock(row, table));
  return block;
}

function familyBlock(row, table) {
  const isTarget = Boolean(table.target) && table.target.family === row.family;
  const block = dom.element("details", "pe-family");
  block.dataset.family = row.family;
  block.open = isTarget || Boolean(row.estimate) || table.rollUp;
  block.append(
    dom.element("summary", "", familyHeading(row, table, isTarget)),
    resourcesTable(row, table, isTarget),
  );
  return block;
}

function familyHeading(row, table, isTarget) {
  const notes = [];
  if (isTarget) notes.push("★ target");
  if (!table.rollUp && !row.estimate) notes.push("(no estimate)");
  return [row.label, ...notes].join("   ");
}

// ------------------------------------------------------------------ the numbers

function resourcesTable(row, table, isTarget) {
  const holder = dom.element("table", "pa-table pe-table");
  const capacity = isTarget ? table.target.capacity : {};
  for (const resource of row.resources)
    holder.append(resourceRow(row, resource, { table, capacity }));
  return holder;
}

/** `context` = {table, capacity}: the tab's data, and the target's capacity. */
function resourceRow(row, resource, context) {
  const line = dom.element("tr");
  line.title = resource.doc;
  const value = context.table.rollUp
    ? dom.element("span", "pe-sum", String(row.used[resource.name]))
    : countField(row, resource.name, context.table.def);
  const capacity = context.capacity[resource.name];
  line.append(
    cellOf(dom.element("span", "", resource.name)),
    cellOf(value),
    cellOf(dom.element("span", "hint-s", capacity ? `of ${capacity}` : "")),
  );
  return line;
}

function cellOf(content) {
  const cell = dom.element("td");
  cell.append(content);
  return cell;
}

function countField(row, name, def) {
  const field = dom.element("input", "pe-count");
  Object.assign(field, { type: "number", min: "0", step: "1" });
  field.dataset.key = `${row.family}|${name}`;
  field.dataset.resource = name;
  field.value = row.estimate ? String(row.estimate[name] || 0) : "";
  field.placeholder = "0";
  field.onchange = () => saveFamily(def, row.family, field);
  return field;
}

/** Save the family's numbers as the fields have them now (one operation). */
function saveFamily(def, family, field) {
  const table = field.closest("table");
  const values = {};
  for (const each of table.querySelectorAll("input"))
    values[each.dataset.resource] = countOf(each.value);
  store.applyOp("set_estimate", { def, family, values });
}

function countOf(text) {
  return Math.max(0, Math.round(Number(text) || 0));
}
