// HA 2: the modes (decided with the user, 2026-12-02): one kind of work at a
// time, chosen with the top bar's buttons, the open one lit. Each mode fills
// the mode banner under the resource banner (#modeBanner):
//
//   Scenarios        actionsbanner.js: the scenarios, the walk, the dock
//   Clocks & resets  clocksbanner.js: assigning the sinks of a net
//
// A mode stays open from sheet to sheet. Memory map is a window of its own;
// its button is lit while the window is open (memorymap.js).
import * as actionsBanner from "./actionsbanner.js";
import * as clocksBanner from "./clocksbanner.js";
import * as nets from "./nets.js";
import * as render from "./render.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const MODE_BUTTONS = {
  scenarios: "scenariosModeBtn",
  clocks: "clocksModeBtn",
};

/** Light the open mode's button and fill the banner for it. */
export function refreshModeBanner() {
  for (const [mode, id] of Object.entries(MODE_BUTTONS))
    svg.$(id).classList.toggle("cur", state.editor.mode === mode);
  svg.$("modeBanner").innerHTML = "";
  if (state.editor.mode === "scenarios") actionsBanner.refreshBanner();
  if (state.editor.mode === "clocks") clocksBanner.refreshBanner();
}

/** The top bar's button: open the mode, or close it if it is open. */
export function toggleMode(mode) {
  if (state.editor.mode === mode) closeMode();
  else openMode(mode);
}

export function openMode(mode) {
  leaveMode();
  state.editor.mode = mode;
  render.render();
}

export function closeMode() {
  leaveMode();
  state.editor.mode = null;
  render.render();
}

/** What the open mode leaves behind goes: the scenario, or the net being assigned. */
function leaveMode() {
  if (state.editor.mode === "scenarios") sequenceView.closeAction();
  if (state.editor.mode === "clocks") nets.armNet(null);
}

for (const [mode, id] of Object.entries(MODE_BUTTONS))
  svg.$(id).onclick = () => toggleMode(mode);
