// HA 2: Properties… of a scenario group, from the Scenarios window (F2 or
// its menu; slice 3 of SDD 4.2, agreed with the user 2026-12-15):
//
//   Name         [Status and control                       ]
//   Description  [The FPGA's status outputs: indicators,   ]
//                [buzzer and arming, each set by software. ]
//
// The description is the group package's doc; the SDD prints it under the
// group's heading in 4.2. Empty is fine: a group needs none.
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";

/** What changed ({name?, doc?}), or null when cancelled or nothing changed. */
export async function askGroupProperties(group) {
  const form = propertiesForm(group);
  const pressed = await formDialog.askInDialog(propertiesDialog(form, group));
  if (pressed !== "ok") return null;
  const changed = changedProperties(form);
  if (Object.keys(changed).length === 0) return null;
  return changed;
}

/** The group's description: its package's doc. */
export function descriptionOf(group) {
  return (group.sysmlPackage && group.sysmlPackage.doc) || "";
}

/** The fields, and what they held when the window opened. */
function propertiesForm(group) {
  const doc = descriptionOf(group);
  const fields = {
    name: dom.input("Status and control", group.name),
    doc: descriptionField(doc),
  };
  return { fields, before: { name: group.name, doc } };
}

function descriptionField(text) {
  const field = dom.element("textarea", "ap-doc");
  field.rows = 6;
  field.value = text;
  field.placeholder = "What the scenarios in this group are for";
  return field;
}

function propertiesDialog(form, group) {
  const { fields } = form;
  return {
    title: "Properties of a group",
    hint: `Group ${group.number}. The SDD prints its description under the group's heading in 4.2.`,
    body: [
      formDialog.labelled("Name", fields.name),
      formDialog.labelled("Description", fields.doc),
    ],
    canSave: () => fields.name.value.trim() !== "",
    focus: fields.name,
    okText: "OK",
    className: "ap-dialog",
  };
}

function changedProperties(form) {
  const { fields, before } = form;
  const changed = {};
  const name = fields.name.value.trim();
  if (name !== before.name) changed.name = name;
  if (fields.doc.value !== before.doc) changed.doc = fields.doc.value;
  return changed;
}
