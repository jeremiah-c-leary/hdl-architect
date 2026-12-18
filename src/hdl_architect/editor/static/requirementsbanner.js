// HA 2: the Requirements mode's bar (the user, 2026-12-17,
// section_6-structure.md Round 9), under the resource banner:
//
//   FC-14 selected   12 requirements · 10 allocated · 3 traced
//                          [Next not allocated] [Trace table] [✕]
//
// Traced: the requirement reaches a part usage (an allocation to a scenario
// with no steps does not; the user, 2026-12-18: the gap shows here too).
//
// The mode also shows the requirements in the left pane
// (requirementspane.js), the scenario window (requirementscenarios.js) and
// the marks on the sheet (requirementmarks.js), and the SDD's section 6
// tables (requirementstrace.js).
import * as dom from "./dom.js";
import * as render from "./render.js";
import * as requirementScenarios from "./requirementscenarios.js";
import * as requirementsPane from "./requirementspane.js";
import * as requirementsTrace from "./requirementstrace.js";
import * as requirements from "./requirements.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const chosen = requirements.chosen;

/** Fill the bar, the pane and the scenario window; or hide the pane and window. */
export function refreshBanner() {
  const open = state.editor.mode === "requirements";
  requirementsPane.renderPane(open);
  requirementScenarios.renderWindow(open);
  requirementsTrace.renderTrace(open);
  if (!open) return;
  const banner = svg.$("modeBanner");
  banner.innerHTML = "";
  banner.append(selectedText(), totalsText(), dom.element("span", "rv-spacer"));
  banner.append(nextButton(), traceButton(), closeButton());
}

function selectedText() {
  const requirement = requirements.requirementNamed(chosen.selected);
  if (!requirement)
    return dom.element(
      "span",
      "rb-selected",
      "Click a requirement on the left",
    );
  return dom.element(
    "span",
    "rb-selected",
    `${requirement.shortName} selected`,
  );
}

/** "12 requirements · 10 allocated · 3 traced", the gaps in orange. */
function totalsText() {
  const total = requirements.allRequirements().length;
  const text = dom.element("span", "rb-totals", `${total} requirements`);
  text.append(countText(requirements.allocatedCount(), total, "allocated"));
  text.append(countText(requirements.tracedCount(), total, "traced"));
  return text;
}

function countText(count, total, word) {
  const part = dom.element("span", "", ` · ${count} ${word}`);
  if (count < total) part.className = "rq-none";
  return part;
}

function traceButton() {
  const button = dom.element("button", "rb-trace", "Trace table");
  button.title =
    "The SDD's section 6: each part usage's requirements, and each requirement's part usages";
  button.classList.toggle("cur", chosen.traceWindow);
  button.onclick = () =>
    chosen.traceWindow
      ? requirementsTrace.closeTrace()
      : requirementsTrace.openTrace();
  return button;
}

/** Select the next requirement with no allocation, after the selected one. */
function nextButton() {
  const button = dom.element("button", "rb-next", "Next not allocated");
  button.disabled = !nextUnallocated();
  button.onclick = () => {
    chosen.selected = nextUnallocated();
    render.render();
  };
  return button;
}

function nextUnallocated() {
  const all = requirements.allRequirements().map((each) => each.name);
  const start = all.indexOf(chosen.selected) + 1;
  const ordered = [...all.slice(start), ...all.slice(0, start)];
  const isFree = (name) => !requirements.allocationsOf(name).length;
  return (
    ordered.find((name) => name !== chosen.selected && isFree(name)) || null
  );
}

function closeButton() {
  const button = dom.element("button", "ab-close", "✕");
  button.title = "Close the Requirements mode";
  button.onclick = () => {
    state.editor.mode = null;
    render.render();
  };
  return button;
}
