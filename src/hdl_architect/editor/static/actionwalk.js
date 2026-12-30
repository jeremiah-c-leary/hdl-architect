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
//
// A scenario whose leaves have Steps of their own is a tree of paths and
// branches (0.17, core/scenario_tree.py; the user, 2026-12-12: "follow
// either branch until the end and then be able to come back and continue the
// next branch"). There the walk is at a branch nothing has walked yet: the
// one whose ◌ was picked in the sequence (scenarioseq.js), else the first of
// the last path. Clicking the sheet's
// port that a waiting step's next When is wired to, then its part, offers
// "↳ tuneDac, continued" first: the sheet takes that item in by the port
// (continue_step), and the step goes on from there.
import * as actions from "./actions.js";
import * as footprint from "./footprint.js";
import * as interaction from "./interaction.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as portItems from "./portitems.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as render from "./render.js";
import * as scenarioFrames from "./scenarioframes.js";
import * as scenarioSeq from "./scenarioseq.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as statusbar from "./statusbar.js";
import * as store from "./store.js";
import * as svg from "./svg.js";
import * as walkFanOut from "./walkfanout.js";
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
scenarioSeq.pendingFrom(() => start);
scenarioSeq.onArrivalPick(openArrivalMenu);
actions.onActions(showWalkHint);
actions.onActions(scrollToNewStep);
sequenceView.onDockOpen(showWalkHint);
store.onUndoRedo(forgetWhereTheWalkIs);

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
      fanOut: start.fanOut || null,
      fromEnd: start.port,
    };
  if (action.tree) return treeHere(action);
  return walkNext.nextAfter(action, lastExit);
}

/** In a tree: the open branch whose ◌ was picked, else the last path's first. */
function treeHere(action) {
  const open = scenarioSeq.openBranches(action.tree);
  const lastPath = action.tree.paths.length - 1;
  const picked =
    open.find((each) => isLastExit(lastExit, each)) ||
    open.find((each) => each.path === lastPath);
  if (!picked) return null;
  const { node, branch } = picked;
  return {
    from: { step: node.step, port: branch.port },
    at: branch.at,
    fanOut: branch.fanOut || null,
    fromEnd: `${node.part}.${branch.port}`,
    arriving: branch.arriving,
  };
}

function isLastExit(exit, open) {
  return (
    exit !== null &&
    exit.step === open.node.step &&
    exit.port === open.branch.port
  );
}

/** For the footprint: the parts the walk is at (▶), and the wires that lead there. */
function hereOf(action) {
  const here = walkHere(action);
  if (!here) return null;
  const ends = walkFanOut.isFanOut(here)
    ? walkFanOut.markedEnds(here)
    : [here.at];
  return {
    parts: ends.map((end) => end.part),
    wires: ends.map((end) => wireTo(here, end)),
  };
}

function wireTo(here, end) {
  return footprint.endsKey(here.fromEnd, `${end.part}.${end.port}`);
}

// ------------------------------------------------------------------ the clicks

/** A click on the sheet's own port, with the dock open: the walk starts there. */
function takeSheetPortClick(end) {
  const action = walkedAction();
  if (!action || !startsAWalk(end)) return false;
  if (!startAt(action.name, end.port)) {
    statusbar.showHint(`${end.port} has no wire to a part: no walk from it.`);
    return true;
  }
  if (scenarioSeq.isAuthored(action)) {
    if (start.at) startInside(start.at);
    startInTheDiagram();
  }
  render.render();
  showWalkHint();
  return true;
}

/**
 * The walk starts at the sheet's own port: at the one part its wire leads
 * to, or at a fan-out when it is
 * bound to more than one (a subsystem's rst; the P1 trial, 2026-12-29).
 * False if it leads to no part.
 */
function startAt(actionName, port) {
  const edge = { kind: "edge", port };
  const ends = walkNext.partEndsOf(edge).flatMap(scenarioFrames.partsInside);
  if (ends.length > 1) {
    start = { actionName, port, at: null, fanOut: ends };
    return true;
  }
  const far = walkNext.farEndOf(edge);
  if (!far || far.part === null) return false;
  start = { actionName, port, at: far };
  return true;
}

/** The sheet's own port, unless it is only a net's. */
function startsAWalk(end) {
  return end.kind === "edge" && !isNetOnly(end);
}

/** A clock (or any clock, reset or SYSREF port carrying no item): its net
 *  menu, not a walk. A reset carries its assertion, so a walk starts there. */
function isNetOnly(end) {
  if (!nets.globalInfo(state.editor.sheet, end)) return false;
  const port = model
    .portsOfDef(state.editor.sheet)
    .find((each) => model.portId(each) === end.port);
  return !port || !portItems.portItems(port).length;
}

/** A sheet port bound into a part with parts of its own: the start is at the part inside that takes it. */
function startInside(far) {
  const inside = scenarioFrames.descendInto(far);
  start.at = inside.at;
  start.crossings = inside.crossings;
}

/** Undo and redo: the start and the last exit are not in the history. */
function forgetWhereTheWalkIs() {
  start = null;
  lastExit = null;
}

/**
 * A removed step started a path at the sheet's `port` (stepremoval.js): the
 * walk starts there again, its ◌ waiting, as after a click on the port.
 */
export function startAgainAt(actionName, port) {
  if (!startAt(actionName, port)) return;
  if (start.at) startInside(start.at);
  render.render();
  showWalkHint();
  sequenceView.redraw();
}

/** The sequence takes over: it widens, and the start's menu opens at its ◌
 *  (at a fan-out, the user picks the ◌ first). */
function startInTheDiagram() {
  if (start.at) scenarioSeq.openMenuOnNextDraw();
  sequenceView.widenDock();
  sequenceView.redraw();
}

/** ◌ clicked in the sequence: what the part can do with what arrives there. */
function openArrivalMenu(here, place) {
  const action = walkedAction();
  if (!action) return;
  if (here.from.step !== null) lastExit = { ...here.from };
  menuPlace = place;
  const entries = menuEntries(action, here);
  setTimeout(() => menus.menu(menuPlace.x, menuPlace.y, entries));
}

/**
 * A click on the part the walk is at: what it can do with what comes in.
 * Before the first action, a click on any part: its actions, to start there.
 * Otherwise a click on a part selects it, as without the walk.
 */
function takePartClick(partName, event) {
  const action = walkedAction();
  if (!action) return false;
  const here = partHere(walkHere(action), partName);
  if (!takesClickOn(action, here, partName)) return false;
  menuPlace = { x: event.clientX, y: event.clientY };
  const entries = here
    ? menuEntries(action, here)
    : startEntries(action, partName);
  // After this click is done: the page hides menus on a click.
  setTimeout(() => menus.menu(menuPlace.x, menuPlace.y, entries));
  return true;
}

/** At a fan-out: the walk at the clicked part, if the port leads there. */
function partHere(here, partName) {
  if (!walkFanOut.isFanOut(here)) return here;
  return walkFanOut.atPart(here, partName);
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
  const port = walkNext.portLabel(defName, here.at.port);
  const entries = [{ head: `${here.at.part}: in by ${port}` }];
  entries.push(...continuedEntries(action, here));
  for (const choice of walkNext.choicesAt(defName, here.at.port, here.arriving))
    entries.push({
      label: walkNext.choiceLabel(defName, choice),
      act: () => walkTo(action, here, choice),
    });
  if (entries.length === 1) entries.push(...nothingHere(defName, here));
  entries.push({ sep: true }, defineEntry(here.at.part, defName));
  return entries;
}

/** Why nothing it performs comes in here: an action that waits here only later. */
function nothingHere(defName, here) {
  const later = walkNext.laterWhensAt(defName, here.at.port);
  if (!later.length)
    return [{ head: "nothing it performs comes in by this port" }];
  return [
    ...later.map((text) => ({ head: `${text}:` })),
    { head: "start the walk at that port" },
  ];
}

/**
 * "↳ tuneDac, continued": the steps of this part that wait for something on
 * this port, when the walk comes from the sheet's own port; then a line.
 */
function continuedEntries(action, here) {
  if (!action.tree || here.from.step !== null) return [];
  const waiting = scenarioSeq
    .openWaits(action.tree)
    .filter((each) => isWaitingHere(each, here));
  if (!waiting.length) return [];
  const entries = waiting.map((each) => ({
    label: `↳ ${each.node.step}, continued (it waits for ${each.wait.item} here)`,
    act: () => continueStep(action, here, each.wait),
  }));
  return [...entries, { sep: true }];
}

function isWaitingHere(waiting, here) {
  return (
    waiting.node.part === here.at.part && waiting.wait.port === here.at.port
  );
}

/** The sheet takes the item in by its port: the waiting step goes on (one undo step). */
function continueStep(action, here, wait) {
  const args = {
    sheet: state.editor.sheet,
    perform: action.name,
    port: here.from.port,
    item: wait.item,
  };
  store.applyOp("continue_step", args, () => {
    start = null;
    lastExit = null;
  });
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

/** The part's window, on the sheet its usage is on (a path's last name: DAC_SPI in A.B). */
function defineEntry(partName, defName) {
  const ownName = partName.split(".").at(-1);
  return {
    label: `Define actions of ${ownName}…`,
    act: () =>
      partActionsWindow.openPartActions(ownName, defName, "actionDefs"),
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
  if (walkFanOut.isFanOut(here)) return walkFanOut.hintText(here);
  if (here) {
    const defName = model.partType(state.editor.sheet, here.at.part);
    const port = walkNext.portLabel(defName, here.at.port);
    return `▶ ${here.at.part}: click it to choose what it does with what comes in by ${port}.`;
  }
  if (!action.steps.length)
    return "Click the sheet port the request comes in by, or the part that starts it, to start the walk.";
  if (action.tree) return treeDoneHint(action.tree);
  return "The walk is done (or its last action leaves by no wire). Click a sheet port to start another path.";
}

/** "The walk is done here. tuneDac waits for Assert on start_tune. 1 branch not walked yet: its ◌ in the sequence." */
function treeDoneHint(tree) {
  const waits = scenarioSeq
    .openWaits(tree)
    .map(
      (each) =>
        `${each.node.step} waits for ${each.wait.item} on ${each.wait.port}.`,
    );
  const open = scenarioSeq.openBranches(tree).length;
  const branches = open
    ? ` ${open} branch${open > 1 ? "es" : ""} not walked yet: its ◌ in the sequence.`
    : "";
  return `The walk is done here. ${waits.join(" ")}${branches} Click a sheet port to start or continue a path.`;
}
