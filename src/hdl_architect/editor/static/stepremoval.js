// HA 2: taking back a pick in the sequence (the user, 2026-12-13). A
// right-click on a step's box, or the menu key on it, offers "Remove this
// step and what follows": the step, every step that follows it, and what the
// sheet took in for them alone go (core/action_walk.py, remove_from_step).
// The arrival the step took has its ◌ again; a step that started a path
// at a sheet port leaves the walk starting there (actionwalk.js). One undo
// step.
import * as actionWalk from "./actionwalk.js";
import * as actions from "./actions.js";
import * as menus from "./menus.js";
import * as scenarioSeq from "./scenarioseq.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as store from "./store.js";

scenarioSeq.onStepMenu(openStepMenu);

function openStepMenu(step, place) {
  const action = actions.sheetAction(sequenceView.dockedAction());
  if (!action) return;
  const entries = stepMenuEntries(action, step);
  setTimeout(() => menus.menu(place.x, place.y, entries));
}

function stepMenuEntries(action, step) {
  const gone = stepAndFollowers(action.tree, step);
  return [
    { head: step },
    {
      label: `Remove this step and what follows (${gone.length})`,
      note: gone.join(", "),
      danger: true,
      act: () => removeFromStep(action, step),
    },
  ];
}

/**
 * The step and the steps that follow it, as the core finds them: those its
 * branches walked to, all the way down, and paths placed after one of them.
 */
export function stepAndFollowers(tree, step) {
  const gone = [step];
  for (const node of treeNodes(tree))
    if (gone.includes(node.step)) addOnce(gone, walkedNext(node));
  const placedAfter = tree.paths.filter(
    (path) => gone.includes(path.after) && path.node,
  );
  addOnce(
    gone,
    placedAfter.map((path) => path.node),
  );
  return gone;
}

/** Each node's step, unless it is there already. */
function addOnce(gone, nodes) {
  for (const node of nodes) if (!gone.includes(node.step)) gone.push(node.step);
}

function walkedNext(node) {
  return node.branches
    .filter((branch) => branch.state === "walked")
    .flatMap((branch) => branch.next);
}

/** Every node of the tree, each before the nodes under it. */
function treeNodes(tree) {
  const nodes = [];
  const visit = (node) => {
    nodes.push(node);
    for (const branch of node.branches) branch.next.forEach(visit);
  };
  for (const path of tree.paths) if (path.node) visit(path.node);
  return nodes;
}

function removeFromStep(action, step) {
  const args = { sheet: state.editor.sheet, perform: action.name, step };
  const port = startPortOf(action.tree, step);
  store.applyOp("remove_from_step", args, () => {
    if (port) actionWalk.startAgainAt(action.name, port);
    else sequenceView.redraw();
  });
}

/** The sheet port a path starts at when `step` starts it; else null. */
function startPortOf(tree, step) {
  const path = tree.paths.find(
    (each) => !each.continues && each.node && each.node.step === step,
  );
  if (!path) return null;
  return path.from;
}
