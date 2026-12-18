// HA 2: the modes (decided with the user, 2026-12-02): one kind of work at a
// time, chosen with the top bar's buttons, the open one lit. Each mode fills
// the mode banner under the resource banner (#modeBanner):
//
//   Scenarios        actionsbanner.js: the scenarios, the walk, the dock
//   Clocks & resets  clocksbanner.js: assigning the sinks of a net
//   Memory map       memorybanner.js: the roots, what is left to set, and
//                    the memory map view (memorymap.js), which it opens
//   IP               ipbanner.js: Load IP and Create IP; the IP's window is
//                    the part def window, on the IP alone (ipdrawing.js)
//
//   Requirements     requirementsbanner.js: the requirements in the left
//                    pane, allocated by clicking parts and ticking scenarios
//
// A mode stays open from sheet to sheet.
import * as actionsBanner from "./actionsbanner.js";
import * as clocksBanner from "./clocksbanner.js";
import * as ipBanner from "./ipbanner.js";
import * as memoryBanner from "./memorybanner.js";
import * as memoryMap from "./memorymap.js";
import * as nets from "./nets.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as render from "./render.js";
import * as requirementsBanner from "./requirementsbanner.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as svg from "./svg.js";

const MODE_BUTTONS = {
  requirements: "requirementsModeBtn",
  scenarios: "scenariosModeBtn",
  clocks: "clocksModeBtn",
  memory: "memoryMapBtn",
  ip: "ipModeBtn",
};

/** Light the open mode's button and fill the banner for it. */
export function refreshModeBanner() {
  for (const [mode, id] of Object.entries(MODE_BUTTONS))
    svg.$(id).classList.toggle("cur", state.editor.mode === mode);
  svg.$("modeBanner").innerHTML = "";
  if (state.editor.mode === "scenarios") actionsBanner.refreshBanner();
  if (state.editor.mode === "clocks") clocksBanner.refreshBanner();
  if (state.editor.mode === "memory") memoryBanner.refreshBanner();
  if (state.editor.mode === "ip") ipBanner.refreshBanner();
  requirementsBanner.refreshBanner();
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
  if (mode === "memory") memoryMap.openMemoryMap();
}

export function closeMode() {
  leaveMode();
  state.editor.mode = null;
  render.render();
}

/** What the open mode leaves behind goes: the scenario, the net being assigned, or the memory map view. */
function leaveMode() {
  if (state.editor.mode === "scenarios") sequenceView.closeAction();
  if (state.editor.mode === "clocks") nets.armNet(null);
  if (state.editor.mode === "memory") memoryMap.closeMemoryMap();
  if (state.editor.mode === "ip" && state.editor.ipDef)
    partActionsWindow.closePartActions();
}

for (const [mode, id] of Object.entries(MODE_BUTTONS))
  svg.$(id).onclick = () => toggleMode(mode);
