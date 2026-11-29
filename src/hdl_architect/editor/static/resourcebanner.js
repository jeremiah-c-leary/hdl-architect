// HA 2: the resource banner under the toolbar: the target device, and one bar
// per resource that fills as estimates are added (resourcebar.js); a
// resource the device does not have is a grey bar.
// "Devices…" compares the design with every device of the family;
// "Hierarchy…" shows what uses each resource.
import * as deviceView from "./deviceview.js";
import * as resourceBar from "./resourcebar.js";
import * as resourceView from "./resourceview.js";
import * as svg from "./svg.js";

/** Draw the banner from a roll-up (core.resources.report_as_dict), or {error}. */
export function showBanner(report) {
  const banner = svg.$("resourceBanner");
  banner.innerHTML = "";
  banner.append(...bannerContents(report));
}

function bannerContents(report) {
  if (report.noDevice) return noDeviceContents();
  if (report.error) return [element("span", report.error, "rb-error")];
  return [
    devicesButton("Devices…"),
    element("b", report.device, "rb-device"),
    ...report.resourceNames.map((name) => namedBar(resourceUse(report, name))),
    ...incompleteNote(report),
    hierarchyButton(report),
  ];
}

function resourceUse(report, name) {
  return {
    name,
    used: report.tree.used[name],
    capacity: report.capacity[name],
    margin: report.margins[name],
    budget: report.budget[name],
    level: report.levels[name],
  };
}

/** A resource's name, then its bar. */
function namedBar(use) {
  const item = element("span", "", "rb-resource");
  item.dataset.resource = use.name;
  item.append(
    element("span", use.name, "rb-name"),
    resourceBar.resourceBar(use),
  );
  return item;
}

/** "⚠ 5 to break down · 1 not estimated": the bars are not the whole design. */
function incompleteNote(report) {
  const parts = [];
  if (report.toBreakDown.length)
    parts.push(`${report.toBreakDown.length} to break down`);
  if (report.notEstimated.length)
    parts.push(`${report.notEstimated.length} not estimated`);
  if (!parts.length) return [];
  const note = element("button", `⚠ ${parts.join(" · ")}`, "rb-incomplete");
  note.title = "The bars leave these blocks out. Click for the hierarchy.";
  note.onclick = () => resourceView.openView(report);
  return [note];
}

/** No device yet: say so, and offer the device view to choose the first one. */
function noDeviceContents() {
  return [
    element("span", "No target device.", "rb-error"),
    devicesButton("Choose a device…"),
  ];
}

function devicesButton(label) {
  const button = element("button", label, "rb-devices");
  button.title = "The design on every device of this family; choose one";
  button.onclick = () => deviceView.openDeviceView();
  return button;
}

function hierarchyButton(report) {
  const button = element("button", "Hierarchy…", "rb-hierarchy");
  button.title = "Resource utilization by block";
  button.onclick = () => resourceView.openView(report);
  return button;
}

function element(tag, text, className) {
  const made = document.createElement(tag);
  made.className = className;
  made.textContent = text;
  return made;
}
