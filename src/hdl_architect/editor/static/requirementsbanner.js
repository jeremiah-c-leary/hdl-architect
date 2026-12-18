// HA 2: the Requirements mode's bar (the user, 2026-12-17,
// section_6-structure.md Round 9), under the resource banner:
//
//   FC-14 selected   12 requirements · 11 allocated · 1 not yet ◌
//                                        [Next not allocated] [✕]
//
// The mode also shows the requirements in the left pane
// (requirementspane.js), the scenario window (requirementscenarios.js) and
// the marks on the sheet (requirementmarks.js). The two section 6 tables
// ([Trace table]) come with slice 4.
import * as dom from "./dom.js";
import * as render from "./render.js";
import * as requirementScenarios from "./requirementscenarios.js";
import * as requirementsPane from "./requirementspane.js";
import * as requirements from "./requirements.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const chosen = requirements.chosen;

/** Fill the bar, the pane and the scenario window; or hide the pane and window. */
export function refreshBanner() {
  const open = state.editor.mode === "requirements";
  requirementsPane.renderPane(open);
  requirementScenarios.renderWindow(open);
  if (!open) return;
  const banner = svg.$("modeBanner");
  banner.innerHTML = "";
  banner.append(selectedText(), totalsText(), dom.element("span", "rv-spacer"));
  banner.append(nextButton(), closeButton());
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

/** "12 requirements · 11 allocated · 1 not yet ◌". */
function totalsText() {
  const total = requirements.allRequirements().length;
  const allocated = requirements.allocatedCount();
  const text = dom.element(
    "span",
    "rb-totals",
    `${total} requirements · ${allocated} allocated`,
  );
  if (total > allocated) {
    const left = dom.element(
      "span",
      "rq-none",
      ` · ${total - allocated} not yet ◌`,
    );
    text.append(left);
  }
  return text;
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
