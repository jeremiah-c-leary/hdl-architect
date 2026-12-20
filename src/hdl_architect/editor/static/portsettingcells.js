// HA 2: a port usage's setting, edited in its cell on the Port usages tab
// (partportstab.js): one cell per setting of its port def (the user,
// 2026-12-10: "all settings of a port def can be configured in one
// place"). The same fields as the Properties… window (portdialogs.js):
//
//   a list for an enum def's values     active [low ▾]   saved when chosen
//   a checkbox for a Boolean            [✓]              saved when clicked
//   a text box for a number or String   [50000000]       saved on Enter or on leaving it
//
// A blank text box (or "(unset)") gives no value: its port def's default
// applies, shown greyed in the box. A number that is not one is not saved:
// the box turns red and says why. Each save is one operation, one undo step.
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as nets from "./nets.js";
import * as portDialogs from "./portdialogs.js";
import * as resetStyle from "./resetstyle.js";
import * as store from "./store.js";

/** The field that had the focus ("port.setting"), to give it back after a
 * save redraws the tab (Tab from field to field saves each one). */
let focusedKey = null;

/** Remember which setting field has the focus, for focusBack. */
export function rememberFocus(holder) {
  holder.addEventListener("focusin", (event) => {
    focusedKey = event.target.dataset.setting || null;
  });
}

/** Give the focus back to the field that had it, once `holder` is shown. */
export function focusBack(holder) {
  if (!focusedKey) return;
  requestAnimationFrame(() => {
    const field = holder.querySelector(`[data-setting="${focusedKey}"]`);
    if (field) field.focus();
  });
}

/** The cell of `setting` (interfaces.settingsOf) for the port usage `port` of `defName`. */
export function settingCell(defName, port, setting) {
  if (isLeavesStyle(defName, port, setting))
    return leavesStyleCell(defName, port);
  const cell = dom.element("td", "pa-setting");
  const field = portDialogs.settingField(setting, port);
  field.input.dataset.setting = `${model.portId(port)}.${setting.name}`;
  field.input.title = setting.doc || "";
  field.input.onchange = () => saveField(defName, port, field);
  cell.append(field.input);
  return cell;
}

function saveField(defName, port, field) {
  if (portDialogs.isKept(field)) return null;
  const problems = portDialogs.settingProblems(field);
  showProblems(field, problems);
  if (problems.length) return null;
  return store.applyOp("set_port_properties", {
    def: defName,
    port: port.name,
    settings: { [field.setting.name]: portDialogs.fieldValue(field) },
  });
}

/** Red, with why as its tooltip; else its setting's description. */
function showProblems(field, problems) {
  field.input.classList.toggle("pa-setting-bad", problems.length > 0);
  field.input.title = problems.length
    ? problems.join(" ")
    : field.setting.doc || "";
}

/** A reset's style where its leaves decide it: a pin, a subsystem's reset
 *  input, a reset output (the user, 2026-12-20). */
function isLeavesStyle(defName, port, setting) {
  if (setting.name !== RESET_STYLE) return false;
  if (nets.catOfUsage(port) !== "reset") return false;
  return !resetStyle.takesResetStyle(defName, port);
}

const RESET_STYLE = "synchronous";

/** Read only: what the leaves it feeds say, or nothing for an output. */
function leavesStyleCell(defName, port) {
  const cell = dom.element("td", "pa-setting pa-derived");
  if (!resetStyle.isResetInput(port)) {
    cell.title =
      "A reset output has no reset style: the leaves it feeds decide.";
    return cell;
  }
  const text = resetStyle.leavesStyleText(defName, port.name);
  cell.textContent = text ? `${text} (its leaves)` : "";
  cell.title =
    "Set by the leaves this reset feeds, in their own [Port usages].";
  return cell;
}
