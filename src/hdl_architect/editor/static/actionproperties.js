// HA 2: Properties… of an action, from the Actions window (F2 or its menu):
//
//   Name         [Software enables IMU scheduled reads      ]
//   Identifier    Software_enables_IMU_scheduled_reads   (made from the name)
//   Group        [1.3.1 IMU                                ▾]
//   Description  [Software starts the scheduled IMU reads  ]
//   Gherkin      Context / Keyword / Statement rows (gherkinrows.js)
//
// The name is readable text; the core makes the action def's identifier from
// it. The description is the action def's doc: free text, for what the
// Gherkin rows do not say. One operation (set_action_properties), one undo
// step.
import * as actionTree from "./actiontree.js";
import * as dom from "./dom.js";
import * as formDialog from "./formdialog.js";
import * as gherkinRows from "./gherkinrows.js";
import * as model from "./model.js";
import * as state from "./state.js";
import * as store from "./store.js";

const NOT_GROUPED = "[]";

/** Ask for the action's properties; resolves when they are saved or cancelled. */
export async function openProperties(entry, tree) {
  const form = propertiesForm(entry, tree);
  const pressed = await formDialog.askInDialog(propertiesDialog(form));
  if (pressed !== "ok") return null;
  const args = changedProperties(form);
  if (Object.keys(args).length === 2) return null; // nothing changed
  return store.applyOp("set_action_properties", args);
}

/** The fields, and what they held when the window opened. */
function propertiesForm(entry, tree) {
  const doc = descriptionOf(entry.actionDef);
  const group = groupValue(actionTree.groupOfAction(tree, entry.perform));
  const fields = {
    name: dom.input("Software arms motors", entry.readable),
    group: dom.picker(groupOptions(tree), group),
    doc: descriptionField(doc),
  };
  fields.group.disabled = entry.fixed;
  fields.gherkin = gherkinRows.gherkinSection(
    state.editor.sheet,
    entry.actionDef,
  );
  return { entry, fields, before: { name: entry.readable, group, doc } };
}

function descriptionOf(actionDef) {
  const definition = model.definition(actionDef);
  return (definition && definition.doc) || "";
}

function descriptionField(text) {
  const field = dom.element("textarea", "ap-doc");
  field.rows = 6;
  field.value = text;
  field.placeholder = "anything the Gherkin rows below do not say";
  return field;
}

function groupValue(group) {
  if (!group) return NOT_GROUPED;
  return JSON.stringify(group.path);
}

function groupOptions(tree) {
  const options = [[NOT_GROUPED, "(not grouped)"]];
  for (const group of actionTree.allGroups(tree))
    options.push([groupValue(group), groupLabel(group)]);
  return options;
}

function groupLabel(group) {
  const indent = "  ".repeat(group.depth - 1);
  return `${indent}${group.number} ${group.name}`;
}

function propertiesDialog(form) {
  const { fields, entry } = form;
  return {
    title: "Properties of a scenario",
    hint: `Performed by ${state.editor.sheet} as ${entry.perform}.`,
    body: [
      formDialog.labelled("Name", fields.name),
      identifierLine(entry.actionDef),
      formDialog.labelled("Group", fields.group),
      formDialog.labelled("Description", fields.doc),
      fields.gherkin.element,
    ],
    canSave: () => fields.name.value.trim() !== "",
    focus: fields.name,
    okText: "OK",
    className: "ap-dialog",
  };
}

function identifierLine(actionDef) {
  const line = dom.element("div", "hint-s ap-identifier");
  line.textContent = `Identifier: ${actionDef} (made from the name when it changes)`;
  return line;
}

/** {sheet, perform} and each property that changed. */
function changedProperties(form) {
  const { fields, before, entry } = form;
  const args = { sheet: state.editor.sheet, perform: entry.perform };
  const name = fields.name.value.trim();
  if (name !== before.name) args.name = name;
  if (fields.doc.value !== before.doc) args.doc = fields.doc.value;
  if (fields.group.value !== before.group)
    args.group = JSON.parse(fields.group.value);
  if (fields.gherkin.changed()) args.gherkin = fields.gherkin.rows();
  return args;
}
