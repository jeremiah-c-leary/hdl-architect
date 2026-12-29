// HA 2: a walk at a port that feeds more than one part (a reset
// synchronizer's rst_out feeds every part; the button LED trial's J3, P1
// 2026-12-29). The walk does not guess: it marks with ▶ the parts that do
// something with what arrives, and the user clicks the one the scenario
// goes to next: its own ◌ arrow in the sequence, or the part on the sheet. One is enough: the branch
// counts as walked once any of them takes it (the user, 2026-12-29).
//
// Where the walk is (actionwalk.js) then has `at` null and `fanOut`, each
// {part, port}: the places the port's wires lead.
import * as model from "./model.js";
import * as state from "./state.js";
import * as walkNext from "./walknext.js";

/** The walk is at a fan-out: no one part yet. */
export function isFanOut(here) {
  return Boolean(here) && !here.at && Boolean(here.fanOut);
}

/** The fan-out's parts that do something with what arrives (▶). */
export function markedEnds(here) {
  return here.fanOut.filter((end) => takesHere(end, here.arriving));
}

function takesHere(end, arriving) {
  const defName = model.partType(state.editor.sheet, end.part);
  return walkNext.choicesAt(defName, end.port, arriving).length > 0;
}

/** The walk at one of the fan-out's parts; null if the port does not lead there. */
export function atPart(here, partName) {
  const end = here.fanOut.find((each) => each.part === partName);
  if (!end) return null;
  return { ...here, at: end, fanOut: null };
}

/** "RST_SYNC.rst_out feeds 16 parts" */
export function feedsText(here) {
  return `${here.fromEnd} feeds ${here.fanOut.length} parts`;
}

/** Under the sheet: what to click. */
export function hintText(here) {
  const marked = markedEnds(here).length;
  const what = here.arriving ? ` with ${here.arriving}` : "";
  return `▶ ${feedsText(here)}; ${marked} do something${what} (▶). Click the ◌ (or the part) of the one this scenario goes to.`;
}
