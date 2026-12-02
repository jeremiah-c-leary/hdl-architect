// HA 2: the dialog its own windows share (the memory map's, the port and
// interface windows): a title, a hint, the fields, and the buttons. Enter in
// a field means OK; OK waits until canSave() says the fields are right.
import * as dom from "./dom.js";

export function labelled(text, input) {
  const label = dom.element("label", "est-field");
  label.append(document.createTextNode(text), input);
  return label;
}

export function showProblems(holder, problems) {
  holder.textContent = problems.join(" ");
}

/**
 * Show a dialog {title, hint, body, extraButtons, canSave, focus, okText,
 * onInput, className};
 * resolves to the button pressed: "ok", "cancel", or an extra button's
 * value. The OK button (okText, "Save" by default) does nothing while
 * canSave() is false.
 */
export function askInDialog(spec) {
  const dialog = dom.element("dialog", `mm-dialog ${spec.className || ""}`);
  dialog.append(dialogForm(dialog, spec));
  document.body.append(dialog);
  dialog.showModal();
  if (spec.focus) spec.focus.focus();
  return new Promise((resolve) => {
    dialog.onclose = () => {
      dialog.remove();
      resolve(dialog.returnValue || "cancel");
    };
  });
}

function dialogForm(dialog, spec) {
  const form = dom.element("form");
  form.method = "dialog";
  form.append(
    dom.element("b", "", spec.title),
    dom.element("div", "hint-s", spec.hint),
    ...spec.body,
    dialogButtons(spec),
  );
  form.onsubmit = (event) => refuseUnsavable(event, spec);
  if (spec.onInput) form.oninput = spec.onInput;
  form.onkeydown = (event) => saveOnEnter(event, dialog, spec);
  return form;
}

function refuseUnsavable(event, spec) {
  const pressed = event.submitter && event.submitter.value;
  if (pressed === "ok" && !spec.canSave()) event.preventDefault();
}

/** Enter in a field or a list is OK (never an extra button, such as "Remove root", the first button in the form). */
function saveOnEnter(event, dialog, spec) {
  if (event.key !== "Enter" || !isField(event.target)) return;
  event.preventDefault();
  if (spec.canSave()) dialog.close("ok");
}

function isField(element) {
  return element.tagName === "INPUT" || element.tagName === "SELECT";
}

function dialogButtons(spec) {
  const buttons = dom.element("div", "dlg-buttons");
  for (const [value, text] of spec.extraButtons || [])
    buttons.append(dialogButton(value, text, "mm-danger"));
  buttons.append(
    dialogButton("cancel", "Cancel"),
    dialogButton("ok", spec.okText || "Save", "dlg-primary"),
  );
  return buttons;
}

function dialogButton(value, text, className) {
  const button = dom.element("button", className || "", text);
  Object.assign(button, { value, type: "submit" });
  return button;
}
