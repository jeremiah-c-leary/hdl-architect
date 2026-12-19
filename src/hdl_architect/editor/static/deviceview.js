// HA 2: the device view: the design on every device of its target's family,
// smallest first, as the same bars as the banner (resourcebar.js), with the
// FPGA's own margins. The smallest device that fits is marked; "Use" makes a
// device the target (the set_device operation). Every family in the library
// is listed by vendor, the target's open and the others closed, so another
// family can be chosen. The FPGA is the open sheet's, else the first one.
// The comparison is the core's (GET /api/devices).
import * as model from "./model.js";
import * as resourceBar from "./resourcebar.js";
import * as state from "./state.js";
import * as store from "./store.js";
import * as svg from "./svg.js";

let shownFits = null;
const openFamilies = new Set(); // the families shown open

const NO_TARGET_NOTE =
  "No target device yet: open a family and Use one of its devices to make it the target (undo takes it back).";

const VERDICT_CLASSES = {
  fits: "dv-fits",
  "uses margin": "dv-uses-margin",
  "does not fit": "dv-does-not-fit",
};

// ------------------------------------------------------------------ open and close

export async function openDeviceView() {
  svg.$("deviceView").hidden = false;
  openFamilies.clear();
  await refreshDeviceView();
  if (shownFits && !shownFits.error && !shownFits.target)
    focusFirst(".dv-open");
}

/** Choosing a first device from the keyboard: focus a family, or a Use. */
function focusFirst(selector) {
  const first = svg.$("dvTable").querySelector(selector);
  if (first) first.focus();
}

export function closeDeviceView() {
  svg.$("deviceView").hidden = true;
}

function isOpen() {
  return !svg.$("deviceView").hidden;
}

/** Fetch the comparison again and redraw. */
export async function refreshDeviceView() {
  shownFits = await fetchFits();
  openTargetFamily();
  drawDeviceView();
}

/** The target's family is shown open (the others stay as the user left them). */
function openTargetFamily() {
  const target = (shownFits.families || []).find((family) => family.isTarget);
  if (target) openFamilies.add(target.family);
}

async function fetchFits() {
  const top = model.fpgaOf(state.editor.sheet);
  if (!top) return { error: "No FPGA sheet: nothing to compare." };
  const response = await fetch(`/api/devices?top=${encodeURIComponent(top)}`);
  return response.json();
}

svg.$("dvClose").onclick = closeDeviceView;
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && isOpen()) closeDeviceView();
});
window.addEventListener(state.MODEL_SAVED_EVENT, () => {
  if (isOpen()) refreshDeviceView();
});
window.addEventListener(state.SHEET_OPENED_EVENT, () => {
  if (isOpen()) refreshDeviceView();
});

// ------------------------------------------------------------------ the table

function drawDeviceView() {
  const table = svg.$("dvTable");
  table.innerHTML = "";
  svg.$("dvNote").textContent = noteText();
  if (shownFits.error) return;
  svg.$("dvTitle").textContent = titleText();
  table.append(...groupedRows());
}

/** Each vendor, then its families, closed unless opened. */
function groupedRows() {
  const rows = [];
  let vendor = null;
  for (const family of shownFits.families) {
    if (family.vendor !== vendor) rows.push(vendorRow(family.vendor));
    vendor = family.vendor;
    rows.push(familyHeading(family));
    if (openFamilies.has(family.family)) rows.push(...familyRows(family));
  }
  return rows;
}

function vendorRow(vendor) {
  const row = document.createElement("tr");
  row.className = "dv-vendor";
  row.append(spanningCell(vendor));
  return row;
}

/** "▶ Artix7  8 devices, XC7A12T to XC7A200T": opens or closes the family. */
function familyHeading(family) {
  const isOpen = openFamilies.has(family.family);
  const button = document.createElement("button");
  button.className = "dv-open";
  button.textContent = `${isOpen ? "▼" : "▶"} ${family.family}`;
  button.title = `${isOpen ? "Close" : "Open"} the ${family.family} devices`;
  button.onclick = () => toggleFamily(family.family);
  const holder = spanningCell("");
  holder.append(button, tag(rangeText(family), "dv-range"));
  const row = document.createElement("tr");
  row.className = "dv-family";
  row.append(holder);
  return row;
}

function rangeText(family) {
  const names = family.devices.map((fit) => fit.device);
  const count = `${names.length} device${names.length === 1 ? "" : "s"}`;
  if (names.length < 2) return `${count}, ${names.join("")}`;
  return `${count}, ${names[0]} to ${names[names.length - 1]}`;
}

function toggleFamily(name) {
  if (openFamilies.has(name)) openFamilies.delete(name);
  else openFamilies.add(name);
  drawDeviceView();
  if (openFamilies.has(name))
    focusFirst(`tr[data-family="${name}"] .dv-use button`);
  else focusFirst(".dv-open");
}

/** A family's header row and one row per device. */
function familyRows(family) {
  return [
    headerRow(family),
    ...family.devices.map((fit) => deviceRow(family, fit)),
  ];
}

function headerRow(family) {
  const row = document.createElement("tr");
  row.className = "dv-head";
  const names = family.resourceNames;
  row.append(...["", "Fit", "Device", ...names].map((text) => cell(text)));
  return row;
}

function deviceRow(family, fit) {
  const row = document.createElement("tr");
  row.className = rowClasses(family, fit);
  row.dataset.device = fit.device;
  row.dataset.family = family.family;
  row.append(
    useCell(fit),
    cell(fit.verdict, VERDICT_CLASSES[fit.verdict]),
    deviceCell(family, fit),
    ...family.resourceNames.map((name) => barCell(family, fit, name)),
  );
  return row;
}

function rowClasses(family, fit) {
  const classes = ["dv-row"];
  if (fit.device === shownFits.target) classes.push("dv-target");
  if (fit.device === family.smallestFit) classes.push("dv-smallest");
  return classes.join(" ");
}

function deviceCell(family, fit) {
  const nameCell = cell(fit.device, "dv-device");
  if (fit.device === family.smallestFit)
    nameCell.append(tag("smallest that fits", "dv-tag"));
  return nameCell;
}

function barCell(family, fit, name) {
  const barHolder = cell("", "dv-bar");
  barHolder.append(resourceBar.resourceBar(useOn(family, fit, name)));
  return barHolder;
}

/** What the design uses of one resource on one device. */
function useOn(family, fit, name) {
  return {
    name,
    used: family.used[name],
    capacity: fit.capacity[name],
    margin: family.margins[name],
    budget: fit.budget[name],
    level: fit.levels[name],
  };
}

/** "Use" makes the device the target; the target itself says so. */
function useCell(fit) {
  const holder = cell("", "dv-use");
  if (fit.device === shownFits.target) {
    holder.textContent = "target";
    return holder;
  }
  const button = document.createElement("button");
  button.textContent = "Use";
  button.title = `Make ${fit.device} the target device`;
  button.onclick = () => useDevice(fit.device);
  holder.append(button);
  return holder;
}

export function useDevice(device) {
  return store.applyOp("set_device", { def: shownFits.top, device });
}

function titleText() {
  if (!shownFits.target)
    return `Choose a target device: ${shownFits.top}, by family`;
  return `Devices: ${shownFits.top} on ${shownFits.target}, by family`;
}

/** The error, or what the comparison does not know yet. */
function noteText() {
  if (shownFits.error) return shownFits.error;
  const notes = [];
  if (!shownFits.target) notes.push(NO_TARGET_NOTE);
  const missing = shownFits.toBreakDown.length + shownFits.notEstimated.length;
  if (missing)
    notes.push(
      `⚠ ${missing} blocks to break down or estimate: the design will grow.`,
    );
  return notes.join(" ");
}

function tag(text, className) {
  const label = document.createElement("span");
  label.className = className;
  label.textContent = text;
  return label;
}

/** A cell across the whole table (vendor and family headings). */
function spanningCell(text) {
  const made = cell(text);
  made.colSpan = 12;
  return made;
}

function cell(text, className) {
  const made = document.createElement("td");
  made.textContent = text;
  if (className) made.className = className;
  return made;
}
