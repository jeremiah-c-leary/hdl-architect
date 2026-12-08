// HA 2: a definition's or port's description (SysML `doc`): a model
// operation (core.ops set_doc, through the server).
import * as dialogs from "./dialogs.js";
import * as model from "./model.js";
import * as store from "./store.js";

/**
 * Ask for the description of `target`: {def} (a definition) or {def, port}
 * (a port of it), in a dialog headed `title`, and save it if it changed.
 */
export async function editDoc(title, target, hintText) {
  const described = describedElement(target);
  if (!described) return;
  const text = await dialogs.askText(title, described.doc, hintText);
  if (text === null) return;
  const doc = tidyLines(text);
  if ((described.doc || "") === doc) return;
  const port = target.port || null;
  return store.applyOp("set_doc", { def: target.def, port, text: doc });
}

function describedElement(target) {
  if (target.port) return portOf(target.def, target.port);
  return model.definition(target.def);
}

/** Each line trimmed, and the whole. */
function tidyLines(text) {
  const lines = text.split("\n").map((line) => line.trim());
  return lines.join("\n").trim();
}

export function portOf(defName, name) {
  return model.portsOfDef(defName).find((port) => port.name === name);
}
