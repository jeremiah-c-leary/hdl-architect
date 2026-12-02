// HA 2: the scenarios banner (the user, 2026-12-01: "Scenarios", not "Actions",
// now a part def has actions of its own), under the resource banner (decided with the user,
// 2026-11-29):
//
//   [Scenarios…]  1.3.1  Software enables IMU reads  ◐ walking · 9 of 37 walked · ⚠ 1
//                                          [Sequence] [Steps] [Footprint] [✕]
//
// Scenarios… opens the window of the sheet's scenarios, filed in groups
// (actionswindow.js). The open action's views: Sequence and Steps open the
// dock under the sheet on that tab (pressed again, they close it); Footprint
// lights up where it runs on the sheet; ✕ closes the action.
import * as actions from "./actions.js";
import * as actionStatus from "./actionstatus.js";
import * as actionTree from "./actiontree.js";
import * as actionsWindow from "./actionswindow.js";
import * as dom from "./dom.js";
import * as footprint from "./footprint.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

actions.onActions(refreshBanner);
sequenceView.onDockChange(refreshBanner);
actionsWindow.onTreeChange(refreshBanner);

/** Draw the banner again from the model and the latest report. */
export function refreshBanner() {
  if (state.editor.mode !== "scenarios") return;
  const banner = svg.$("modeBanner");
  banner.innerHTML = "";
  const tree = actionTree.actionTree(state.editor.sheet);
  if (!tree) return;
  banner.append(actionsButton(), ...openActionParts(tree), summary(tree));
  banner.append(...viewButtons());
}

function actionsButton() {
  const button = dom.element("button", "ab-actions", "Scenarios…");
  button.title = "The sheet's scenarios, in their groups";
  button.onclick = () => actionsWindow.openActionsWindow();
  return button;
}

/** The open action's group number, name and status; or "No scenario open". */
function openActionParts(tree) {
  const perform = sequenceView.openedAction();
  if (!perform) return [dom.element("span", "ab-none", "No scenario open")];
  const placed = placeOf(tree, perform);
  const status = actionStatus.statusOf(perform);
  return [
    dom.element("span", "ab-number", placed.number),
    dom.element("b", "ab-name", placed.name),
    dom.element("span", "ab-status", actionStatus.statusText(status)),
  ];
}

/** {number, name}: the open action's group number (if any) and its readable name. */
function placeOf(tree, perform) {
  const group = actionTree.groupOfAction(tree, perform);
  if (!group) return { number: "", name: perform };
  const entry = group.actions.find((action) => action.perform === perform);
  return { number: group.number, name: entry.readable };
}

/** "9 of 37 walked · ⚠ 4" over all the sheet's actions. */
function summary(tree) {
  const performs = actionTree.allActions(tree).map((entry) => entry.perform);
  const text = actionStatus.summaryText(actionStatus.summaryOf(performs));
  return dom.element("span", "ab-summary", text);
}

function viewButtons() {
  const perform = sequenceView.openedAction();
  const buttons = [
    tabButton("Sequence", sequenceView.SEQUENCE_TAB),
    tabButton("Steps", sequenceView.ACTIONS_TAB),
    footprintButton(perform),
    closeButton(),
  ];
  for (const button of buttons) button.disabled = !perform;
  return [dom.element("span", "rv-spacer"), ...buttons];
}

/** Sequence or Steps: the dock on that tab; pressed when it shows it. */
function tabButton(label, tab) {
  const button = dom.element("button", "ab-view", label);
  button.dataset.tab = tab;
  if (isShowingTab(tab)) button.classList.add("cur");
  button.onclick = () => toggleTab(tab);
  return button;
}

function isShowingTab(tab) {
  return sequenceView.isDockOpen() && sequenceView.shownDockTab() === tab;
}

function toggleTab(tab) {
  if (isShowingTab(tab)) {
    sequenceView.closeSequence();
    return;
  }
  const perform = sequenceView.openedAction();
  if (tab === sequenceView.SEQUENCE_TAB) sequenceView.openSequence(perform);
  else sequenceView.openActions(perform);
}

function footprintButton(perform) {
  const button = dom.element("button", "ab-view ab-footprint", "Footprint");
  button.title = "Light up where this scenario runs on the sheet, or not";
  if (perform && footprint.isShowing(perform)) button.classList.add("cur");
  button.onclick = () => sequenceView.toggleFootprint();
  return button;
}

function closeButton() {
  const button = dom.element("button", "ab-close", "✕");
  button.title = "Close the scenario";
  button.onclick = () => sequenceView.closeAction();
  return button;
}
