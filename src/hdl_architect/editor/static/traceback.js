// HA 2: tracing back in the sequence (slice 3, 2026-12-13; the user,
// 2026-12-12: "DAC_CTRL requires someone else to do something... it is
// reaching back into the design asking for an action"). A step waits for
// an item from a part nothing has picked an action for: the arrow from that
// part starts in ◌. Its menu lists the part's action defs that send the item
// there; picking one adds it (core/action_walk.py, trace_back), and the
// sequence grows back from the step.
import * as actions from "./actions.js";
import * as menus from "./menus.js";
import * as model from "./model.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as scenarioSeq from "./scenarioseq.js";
import * as sequenceView from "./sequenceview.js";
import * as state from "./state.js";
import * as store from "./store.js";

scenarioSeq.onTraceBack(openTraceBackMenu);

function openTraceBackMenu(asked, place) {
  const action = actions.sheetAction(sequenceView.dockedAction());
  if (!action) return;
  const entries = traceBackEntries(action, asked);
  setTimeout(() => menus.menu(place.x, place.y, entries));
}

/** "SEQ: sends Assert to tuneDac": its action defs that do; else how to define one. */
function traceBackEntries(action, asked) {
  const ownName = asked.part.split(".").at(-1);
  const head = `${ownName}: sends ${asked.item} to ${asked.step}`;
  const entries = [{ head }];
  for (const choice of asked.choices)
    entries.push({
      label: choice.actionDef,
      act: () => traceBack(action, asked, choice),
    });
  if (!asked.choices.length)
    entries.push({ head: `nothing it performs sends ${asked.item} there` });
  entries.push({ sep: true }, defineActionsEntry(asked.part));
  return entries;
}

/** The part's window, on the sheet its usage is on. */
function defineActionsEntry(partPath) {
  const ownName = partPath.split(".").at(-1);
  const defName = model.partType(state.editor.sheet, partPath);
  return {
    label: `Define actions of ${ownName}…`,
    act: () =>
      partActionsWindow.openPartActions(ownName, defName, "actionDefs"),
  };
}

/** Add the sender's action (one undo step). */
function traceBack(action, asked, choice) {
  const args = {
    sheet: state.editor.sheet,
    perform: action.name,
    step: asked.step,
    port: asked.waitPort,
    part: asked.part,
    action: choice.actionDef,
  };
  store.applyOp("trace_back", args, () => sequenceView.redraw());
}
