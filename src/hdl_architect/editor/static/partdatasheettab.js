// HA 2: the Datasheet tab of the part def window (partactionswindow.js; the
// user, 2026-12-14: "We could add datasheet information to the HW parts
// which could then be extracted for the vendor table"). Only on a board
// part (HwPart), a vendor IP (VendorIp, HardMacro) and the FPGA (for its
// device): its part number, and the vendor's documents about it, one row
// each, which the SDD lists in 2.3 (core/vendor_document_ops.py):
//
//   Part number  [EX-IMU6        ]
//
//   Document number  Title                         Revision  Date        Source
//   [EX-IMU6-DS    ] [EX-IMU6 6-axis IMU data s…] [C     ]  [2026-03-01] [Example Devices]  [✕]
//   [              ] [                          ] [      ]  [          ] [               ]
//
// Each field saves when it is left (one undo step); typing in the empty
// last row makes a new document, and a new empty row under it. ✕ removes a
// document. ⚠ counts a part with no documents, and each document without
// its number, title, revision or date (a source may be blank).
import * as dom from "./dom.js";
import * as model from "./model.js";
import * as store from "./store.js";

/** The kinds that have vendor documents (a HardMacro is a VendorIp). */
const VENDOR_KINDS = ["HwPart", "VendorIp", "HardMacro", "FpgaPart"];

/** A document's fields, in the table's order: [name, heading, placeholder]. */
const FIELDS = [
  ["documentNumber", "Document number", "as printed on it"],
  ["title", "Title", ""],
  ["revision", "Revision", ""],
  ["date", "Date", "YYYY-MM-DD"],
  ["source", "Source", "vendor, web address"],
];

/** The fields a document must have (a Government one needs no source). */
const REQUIRED = ["documentNumber", "title", "revision", "date"];

const DOCUMENT_TYPE = "VendorDocument";
const NEW_ROW = "new";
const OLD_LIBRARY =
  "This design's copy of the standard library is older than the Datasheet tab: it has no VendorDocument (library/part_metadata.json) and its kinds declare no partNumber (library/part_kinds.json). Copy those two files from HA's standard library into the design's library folder, then reload.";

/** Whether part def `def` has the tab: a board part, a vendor IP or the FPGA. */
export function hasDatasheet(def) {
  return VENDOR_KINDS.includes(model.kindOf(def));
}

/** What to fix: no documents yet, or a document missing a required field. */
export function problemCount(def) {
  if (!libraryHasDatasheets()) return 1;
  const documents = documentsOf(def);
  if (!documents.length) return 1;
  return documents.filter((document) => missingFields(document).length).length;
}

/** The tab for part def `def`; a notice instead when the design's copy of
 * the library is older than the tab (no VendorDocument, no partNumber). */
export function datasheetTable(def) {
  const holder = dom.element("div", "pd-datasheet");
  if (!libraryHasDatasheets()) {
    holder.append(dom.element("div", "pa-empty pd-old-library", OLD_LIBRARY));
    return holder;
  }
  holder.append(partNumberLine(def), documentsTable(def));
  return holder;
}

/** Whether the design's library has what the tab saves into. */
function libraryHasDatasheets() {
  const boardPart = model.partDef("HwPart");
  const declared = ((boardPart && boardPart.attributes) || []).map(
    (attribute) => attribute.name,
  );
  return (
    Boolean(model.attributeDef(DOCUMENT_TYPE)) &&
    declared.includes("partNumber")
  );
}

// ------------------------------------------------------------------ reading

function documentsOf(def) {
  const definition = model.partDef(def);
  const attributes = (definition && definition.attributes) || [];
  return attributes.filter((attribute) => isDocument(attribute));
}

function isDocument(attribute) {
  return (attribute.type || "").split("::").pop() === DOCUMENT_TYPE;
}

function valuesOf(document) {
  return document.redefines || {};
}

function missingFields(document) {
  return REQUIRED.filter((field) => !valuesOf(document)[field]);
}

function partNumberOf(def) {
  const definition = model.partDef(def);
  const values = (definition && definition.redefines) || {};
  return values.partNumber || "";
}

/** The name the server gives the next new document (core free_name). */
function nextDocumentName(def) {
  const definition = model.partDef(def);
  const taken = new Set(
    ((definition && definition.attributes) || []).map((each) => each.name),
  );
  if (!taken.has("document")) return "document";
  let number = 2;
  while (taken.has(`document_${number}`)) number += 1;
  return `document_${number}`;
}

// ------------------------------------------------------------------ the part number

function partNumberLine(def) {
  const line = dom.element("div", "pd-part-number");
  const label = dom.element("label", "", "Part number ");
  const field = dom.input("the vendor's, e.g. EX-IMU6", partNumberOf(def));
  field.dataset.role = "datasheet|partNumber";
  field.onchange = () =>
    store.applyOp("set_part_number", { def, number: field.value });
  label.append(field);
  line.append(label);
  return line;
}

// ------------------------------------------------------------------ the documents

function documentsTable(def) {
  const table = dom.element("table", "pa-table pd-documents");
  table.append(headingRow());
  for (const document of documentsOf(def))
    table.append(documentRow(def, document));
  table.append(newRow(def));
  return table;
}

function headingRow() {
  const row = dom.element("tr");
  for (const [, heading] of FIELDS) row.append(dom.element("th", "", heading));
  row.append(dom.element("th"));
  return row;
}

function documentRow(def, document) {
  const row = dom.element("tr");
  const missing = missingFields(document);
  for (const [field, , placeholder] of FIELDS) {
    const cell = dom.element("td");
    cell.append(
      documentField({ def, name: document.name }, field, placeholder),
    );
    cell.firstChild.value = valuesOf(document)[field] || "";
    if (missing.includes(field))
      dom.markMissing(cell, `It needs its ${field}.`);
    row.append(cell);
  }
  row.append(removeCell(def, document.name));
  return row;
}

/** The empty last row: typing in it makes a new document. */
function newRow(def) {
  const row = dom.element("tr", "pd-new");
  for (const [field, , placeholder] of FIELDS) {
    const cell = dom.element("td");
    cell.append(documentField({ def, name: NEW_ROW }, field, placeholder));
    row.append(cell);
  }
  row.append(dom.element("td"));
  return row;
}

/** A field of document `where.name` ("new": the empty last row) of part
 * def `where.def`. */
function documentField(where, field, placeholder) {
  const input = dom.input(placeholder, "");
  input.className = `pd-${field}`;
  input.dataset.role = `datasheet|${where.name}|${field}`;
  input.onchange = () => saveField(where, field, input);
  return input;
}

/** Save one field. A new row's document gets its name now, so the field
 * the keyboard moved to stays with that document when the tab redraws. */
function saveField(where, field, input) {
  const values = { [field]: input.value };
  const def = where.def;
  if (where.name !== NEW_ROW)
    return store.applyOp("set_vendor_document", {
      def,
      name: where.name,
      values,
    });
  if (!input.value.trim()) return null;
  nameTheNewRow(input.closest("tr"), nextDocumentName(def));
  return store.applyOp("set_vendor_document", { def, values });
}

function nameTheNewRow(row, name) {
  for (const input of row.querySelectorAll("input")) {
    const field = input.dataset.role.split("|").pop();
    input.dataset.role = `datasheet|${name}|${field}`;
  }
}

function removeCell(def, name) {
  const cell = dom.element("td");
  const values = Object.fromEntries(FIELDS.map(([field]) => [field, ""]));
  cell.append(
    dom.button("✕", "Remove this document", () =>
      store.applyOp("set_vendor_document", { def, name, values }),
    ),
  );
  return cell;
}
