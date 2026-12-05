// HA 2: the walk. A composite action def is built by following the data
// through the sheet, with the dock open (decided with the user, 2026-11-27):
//
// 1. Click the sheet's own port the request comes in by. Its wire leads to
//    a part: that part is where the walk is now (▶ on the footprint).
// 2. Click that part: a menu of the action defs it performs that come in by
//    that port, one entry per exit ("ReceiveFrame → Interrupt"). Picking one
//    adds the action (walk_step, core/action_walk.py, one undo step),
//    allocated to that perform usage. A part that performs one action def
//    more than once (a crossbar forwards to each manager) shows each perform
//    usage by name ("forwardWriteToM1 → M1").
// 3. The exit's wire leads to the next part: ▶ moves there. Repeat until an
//    exit leads back to a sheet port: the path is done.
//
// A walk can also start at a part (the user, 2026-11-29: the PS starts a
// register write): before the first action, click a part; its menu offers
// each of its actions ("Start: FpdCsr1RegisterWrite → FPD_CSR_1"), and the
// walk goes on from that action's exit.
//
// The walk makes no actions (decided with the user, 2026-11-29: define
// first): a part that needs one has it defined in its Actions window
// ("Define actions of …", last in the menu), and the walk offers it then.
//
// Where the walk is comes from the model (the last action's exit that
// nothing takes yet), so it survives undo and a reload; only the start,
// before the first action, is kept here.
import * as actions from "./actions.js";
import * as actionHops from "./actionhops.js";
import * as footprint from "./footprint.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as render from "./render.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as statusbar from "./statusbar.js";
import * as store from "./store.js";
import * as svg from "./svg.js";
import * as walkNext from "./walknext.js";

/** A walk's start, before its first action: {actionName, port, at}; null if none. */
let start = null;
/** The exit picked last, {step, port}: the walk goes on from it. */
let lastExit = null;
/** A pick was saved: show its new step once the diagram has it. */
let showNewStep = false;

interaction.onPortClick(takeSheetPortClick);
interaction.onPartClick(takePartClick);
footprint.onWalkHere(hereOf);
actions.onActions(showWalkHint);
actions.onActions(scrollToNewStep);
sequenceView.onDockOpen(showWalkHint);

/** The action being walked: the dock's, while it is open; null if none. */
function walkedAction() {
  const name = sequenceView.dockedAction();
  if (!name) return null;
  return actions.sheetAction(name);
}

// ------------------------------------------------------------------ where the walk is

/**
 * Where the walk is: {from, at, fromEnd}. `from` is {step, port}: the last
 * action and its exit, or step null and the sheet's own port; `at` is
 * {part, port}, where it arrives. Null when it is nowhere (not started, or
 * done).
 */
export function walkHere(action) {
  if (start && start.actionName === action.name)
    return {
      from: { step: null, port: start.port },
      at: start.at,
      fromEnd: start.port,
    };
  return walkNext.nextAfter(action, lastExit);
}

/** For the footprint: the part the walk is at, and the wire that leads there. */
function hereOf(action) {
  const here = walkHere(action);
  if (!here) return null;
  const atEnd = `${here.at.part}.${here.at.port}`;
  return { part: here.at.part, wire: footprint.endsKey(here.fromEnd, atEnd) };
}

// ------------------------------------------------------------------ the clicks

/** A click on the sheet's own port, with the dock open: the walk starts there. */
function takeSheetPortClick(end) {
  const action = walkedAction();
  if (!action || end.kind !== "edge") return false;
  const far = walkNext.farEndOf(end);
  if (!far || far.part === null) {
    statusbar.showHint(
      `${end.port} has no one wire to a part: no walk from it.`,
    );
    return true;
  }
  start = { actionName: action.name, port: end.port, at: far };
  render.render();
  showWalkHint();
  return true;
}

/**
 * A click on the part the walk is at: what it can do with what comes in.
 * Before the first action, a click on any part: its actions, to start there.
 * Otherwise a click on a part selects it, as without the walk.
 */
function takePartClick(partName, event) {
  const action = walkedAction();
  if (!action) return false;
  const here = walkHere(action);
  if (!takesClickOn(action, here, partName)) return false;
  menuPlace = { x: event.clientX, y: event.clientY };
  const entries = here
    ? menuEntries(action, here)
    : startEntries(action, partName);
  // After this click is done: the page hides menus on a click.
  setTimeout(() => menus.menu(menuPlace.x, menuPlace.y, entries));
  return true;
}

/** The part the walk is at; or, before the first action, any part. */
function takesClickOn(action, here, partName) {
  if (here) return here.at.part === partName;
  return action.steps.length === 0;
}

/** Where the last menu opened. */
let menuPlace = { x: 0, y: 0 };

function menuEntries(action, here) {
  const defName = model.partType(state.editor.sheet, here.at.part);
  const port = actionHops.portLabel(defName, here.at.port);
  const entries = [{ head: `${here.at.part}: in by ${port}` }];
  for (const choice of walkNext.choicesAt(defName, here.at.port, here.arriving))
    entries.push({
      label: walkNext.choiceLabel(defName, choice),
      act: () => walkTo(action, here, choice),
    });
  if (entries.length === 1)
    entries.push({ head: "nothing it performs comes in by this port" });
  entries.push({ sep: true }, defineEntry(here.at.part, defName));
  return entries;
}

/** "Start: FpdCsr1RegisterWrite → FPD_CSR_1": each of the part's actions, to start the walk with. */
function startEntries(action, partName) {
  const defName = model.partType(state.editor.sheet, partName);
  const here = {
    from: { step: null, port: null },
    at: { part: partName, port: null },
  };
  const entries = [{ head: `${partName}: start the walk here` }];
  for (const choice of walkNext.allChoices(defName))
    entries.push({
      label: `Start: ${walkNext.choiceLabel(defName, choice)}`,
      act: () => walkTo(action, here, choice),
    });
  if (entries.length === 1) entries.push({ head: "it performs nothing yet" });
  entries.push({ sep: true }, defineEntry(partName, defName));
  return entries;
}

function defineEntry(partName, defName) {
  return {
    label: `Define actions of ${partName}…`,
    act: () =>
      partActionsWindow.openPartActions(partName, defName, "actionDefs"),
  };
}

/** Add the picked action where the walk is (one undo step). */
function walkTo(action, here, choice) {
  const args = {
    sheet: state.editor.sheet,
    perform: action.name,
    from: here.from,
    at: here.at,
    action: choice.actionDef,
  };
  if (choice.exit) args.exit = choice.exit;
  if (choice.performedAs) args.performedAs = choice.performedAs;
  store.applyOp("walk_step", args, (result) => {
    start = null;
    lastExit = { step: result.data.step, port: choice.exit };
    showNewStep = true;
  });
}

/** The dock shows the end of the diagram, where the new step is. */
function scrollToNewStep() {
  if (!showNewStep) return;
  showNewStep = false;
  const body = svg.$("seqSvg").parentElement;
  body.scrollTop = body.scrollHeight;
}

// ------------------------------------------------------------------ the hint

/** Under the sheet: what to click next. */
function showWalkHint() {
  const action = walkedAction();
  if (!action) return;
  statusbar.showHint(walkHint(action));
}

function walkHint(action) {
  const here = walkHere(action);
  if (here) {
    const defName = model.partType(state.editor.sheet, here.at.part);
    const port = actionHops.portLabel(defName, here.at.port);
    return `▶ ${here.at.part}: click it to choose what it does with what comes in by ${port}.`;
  }
  if (!action.steps.length)
    return "Click the sheet port the request comes in by, or the part that starts it, to start the walk.";
  return "The walk is done (or its last action leaves by no wire). Click a sheet port to start another path.";
}
