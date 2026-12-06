// HA 2: "Belongs to", in the dialogs that make a definition (+ Item def,
// + Port def): which package the new definition goes in (the user,
// 2026-12-05). Moving one that exists is not done here (a window of its
// own, to come).
//
//   Belongs to  (•) this IP: SPI_MASTERInterfaces
//               ( ) the design: DroneFpgaInterfaces
//               ( ) a shared library: not set up yet
//
// A definition goes in <top>Interfaces, made if there is none: `top` is the
// IP's part def or the design's top. "this IP" is offered, and chosen
// first, in an IP's part def window.
import * as dom from "./dom.js";
import * as model from "./model.js";

const HINT =
  "Who uses it? Only this IP (and the designs that use it): the IP. Only this design: the design. Two IPs: a shared library (an IP can't import another IP).";

/** Where it can go, seen from part def `defName`: [{top, text, radio}], the first chosen. */
export function placeChoices(defName) {
  const choices = [];
  if (model.levelOfDefinition(defName) === "IP")
    choices.push(placeChoice(defName, "this IP"));
  choices.push(placeChoice(designTop(), "the design"));
  choices[0].radio.checked = true;
  return choices;
}

/** The `top` of the chosen place. */
export function chosenTop(places) {
  return places.find((place) => place.radio.checked).top;
}

/** "Belongs to", a radio per place, the shared library (shown, not set up), and the hint. */
export function placeSection(places) {
  const shared = placeRadio("");
  shared.disabled = true;
  return [
    dom.element("div", "pa-belongs", "Belongs to"),
    ...places.map((place) => radioLabel(place.radio, place.text)),
    radioLabel(shared, "a shared library: not set up yet"),
    dom.element("div", "hint-s", HINT),
  ];
}

/** The design's top (its interfaces package is named after it). */
function designTop() {
  return model.fpgaSheet() || model.sheetNames()[0];
}

function placeChoice(top, who) {
  return { top, text: `${who}: ${top}Interfaces`, radio: placeRadio(top) };
}

function placeRadio(value) {
  const radio = dom.element("input");
  radio.type = "radio";
  radio.name = "belongsTo";
  radio.value = value;
  return radio;
}

function radioLabel(input, text) {
  const label = dom.element("label", "ip-radio");
  label.append(input, document.createTextNode(` ${text}`));
  return label;
}
