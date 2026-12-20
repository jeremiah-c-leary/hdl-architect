// HA 2: the Start box. When HA 2 opens on a folder with no model yet, the
// sheet area offers to start a new design: the FPGA's name and its device.
// The server writes the files (core.new_design, POST /api/new-design): an
// ha.toml, a copy of the standard library, and the FPGA's empty part def.
// HA 2 then reloads with the system sheet open (the FPGA among the board's
// parts, where a design starts).
import * as dom from "./dom.js";
import * as svg from "./svg.js";

/** A part def name, as the schema allows it. */
const NAME_RE = /^[A-Za-z](_?[A-Za-z0-9])*$/;

/** Show the Start box if the folder has no model yet; true if it is shown. */
export async function offerNewDesign() {
  const offer = await fetchOffer();
  if (!offer.possible) return false;
  showStartBox(startBox(offer));
  return true;
}

async function fetchOffer() {
  const response = await fetch("/api/new-design");
  return response.json();
}

/** The Start box in place of the sheet; the name field takes the focus. */
function showStartBox(box) {
  const holder = svg.$("startBox");
  holder.replaceChildren(box.form);
  holder.hidden = false;
  svg.$("canvas").style.display = "none";
  box.fields.name.focus();
}

// ------------------------------------------------------------------ the box

function startBox(offer) {
  const fields = startFields(offer);
  const problem = dom.element("div", "nd-problem");
  const form = dom.element("form", "nd-box");
  form.append(
    dom.element("b", "nd-title", "Start a new design"),
    folderLine(offer.folder),
    labelled("FPGA name", fields.name),
    labelled("Device", fields.device),
    createsList(offer.library),
    problem,
    createButton(),
  );
  const box = { form, fields, problem };
  form.onsubmit = (event) => submitStartBox(event, box);
  return box;
}

function startFields(offer) {
  const choices = [["", "set it later"]].concat(
    offer.devices.map((device) => [device, device]),
  );
  const name = dom.input("e.g. DroneGncFpga", "");
  name.id = "ndName";
  const device = dom.picker(choices, "");
  device.id = "ndDevice";
  return { name, device };
}

function folderLine(folder) {
  const line = dom.element("div", "hint-s", "This folder has no model yet: ");
  line.append(dom.element("code", "", folder));
  return line;
}

function labelled(text, input) {
  const label = dom.element("label", "nd-field");
  label.append(dom.element("span", "", text), input);
  return label;
}

/** What Create writes, so nothing is a surprise. */
function createsList(library) {
  const list = dom.element("div", "nd-creates");
  list.append(dom.element("div", "hint-s", "Creates:"));
  list.append(createsRow("ha.toml", "the settings: model paths, top"));
  list.append(
    createsRow(
      `sysml/library/ (${library.length} files)`,
      "part kinds, interfaces, devices: your copy",
    ),
  );
  list.append(createsRow("sysml/<name>.json", "the FPGA, empty"));
  return list;
}

function createsRow(file, what) {
  const row = dom.element("div", "nd-row");
  row.append(
    dom.element("code", "", file),
    dom.element("span", "hint-s", what),
  );
  return row;
}

function createButton() {
  const button = dom.element("button", "nd-create", "Create");
  button.type = "submit";
  button.id = "ndCreate";
  return button;
}

// ------------------------------------------------------------------ Create

/** Create pressed (or Enter): check the name, then ask the server. */
async function submitStartBox(event, box) {
  event.preventDefault();
  const name = box.fields.name.value.trim();
  if (!NAME_RE.test(name)) {
    box.problem.textContent =
      "The name: a letter, then letters, digits and single underscores.";
    return;
  }
  box.problem.textContent = "Creating…";
  const reply = await createDesign(name, box.fields.device.value);
  if (reply.error) {
    box.problem.textContent = reply.error.message;
    return;
  }
  openSystemSheet();
}

async function createDesign(name, device) {
  const response = await fetch("/api/new-design", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ top: name, device }),
  });
  return response.json();
}

/** Reload HA 2 with no sheet in the address: it opens the system sheet. */
function openSystemSheet() {
  location.hash = "";
  location.reload();
}
