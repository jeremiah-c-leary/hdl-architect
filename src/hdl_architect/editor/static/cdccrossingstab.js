// HA 2: the CDC window's [Crossings] tab (the user, 2026-12-11): every
// clock domain crossing of the FPGA (cdccrossings.js finds them), what HA
// sees that may make each safe, and the architect's review of it.
//
//   Show [To review ▾]  [filter: a path or a clock      ]
//      Status       Launch            clock          Capture             clock           Mitigation
//   ⚠  To review    GNSS_PPS          (asynchronous) EXT….GNSS_CTRL.GNSS_PPS  ps_clocks   —
//   ...
//   GNSS_PPS -> EXTERNAL_SENSOR_SUBSYSTEM.GNSS_CTRL.GNSS_PPS
//   [the boxes-in-boxes drawing: cdccrossingview.js]
//   HA sees: no mitigation
//   Status [To review ▾]   Justification [why it is safe, or what must change]
//
// A row opens its crossing below the list; the crossing stays open when the
// filter no longer shows it (its status changed). Each change is one
// operation, one undo step (core/cdc_review_ops.py).
import * as crossings from "./cdccrossings.js";
import * as views from "./cdccrossingview.js";
import * as dom from "./dom.js";
import * as partActionsWindow from "./partactionswindow.js";
import * as store from "./store.js";
import * as synchronous from "./synchronous.js";

const COLUMNS = [
  "",
  "Status",
  "Launch",
  "Its clock",
  "Capture",
  "Its clock",
  "Mitigation",
];
const SHOW = {
  toReview: "To review",
  needsFix: "Needs a fix",
  accepted: "Accepted",
  all: "All",
};

/** What the tab shows: its filter, the open crossing (by key), how to draw it again. */
const shown = { show: "toReview", text: "", open: null, redraw: () => {} };

/** The tab's body for FPGA `top`, with its crossings `found`; `redraw` draws the window again. */
export function crossingsTab(top, found, redraw) {
  shown.redraw = redraw;
  const holder = dom.element("div", "cdc-crossings");
  holder.append(
    dom.element(
      "div",
      "hint-s pa-hint",
      "Every connection whose two ends are in different clock groups, or asynchronous, is a crossing. Review each: its status and why [attribute : CdcReview on the FPGA's part def].",
    ),
  );
  holder.append(filterBar(top, found));
  holder.append(crossingTable(top, found));
  const open = found.find((each) => each.key === shown.open);
  if (open) holder.append(crossingDetail(top, open));
  return holder;
}

/** The number on the tab: crossings not accepted, or with a problem. */
export function openCount(found) {
  return found.filter(
    (each) => !crossings.isAccepted(each.status) || each.problems.length,
  ).length;
}

// ------------------------------------------------------------------ the filter

function filterBar(top, found) {
  const bar = dom.element("div", "cdc-filter");
  const select = dom.element("select");
  select.dataset.crossingShow = "";
  for (const [value, text] of Object.entries(SHOW))
    select.append(new Option(`${text} (${countShown(found, value)})`, value));
  select.value = shown.show;
  select.onchange = () => redrawWith({ show: select.value });
  const field = dom.input("filter: a path or a clock", shown.text);
  field.dataset.crossingFilter = "";
  field.oninput = () => filterRows(field.value);
  const label = dom.element("label", "", "Show ");
  label.append(select);
  bar.append(label, field);
  return bar;
}

function countShown(found, show) {
  return found.filter((each) => isShownBy(each, show)).length;
}

function isShownBy(crossing, show) {
  if (show === "all") return true;
  if (show === "accepted") return crossings.isAccepted(crossing.status);
  return crossing.status === show;
}

/** Typing filters the rows in place: the field keeps its focus. */
function filterRows(text) {
  shown.text = text;
  for (const row of document.querySelectorAll("#cdcBody tr[data-crossing]")) {
    row.hidden = !matchesText(row.dataset.search, text);
  }
}

function matchesText(search, text) {
  return search.toLowerCase().includes(text.trim().toLowerCase());
}

function redrawWith(change) {
  Object.assign(shown, change);
  shown.redraw();
}

// ------------------------------------------------------------------ the list

function crossingTable(top, found) {
  const rows = found.filter((each) => isShownBy(each, shown.show));
  if (!rows.length) return dom.element("div", "hint-s pa-empty", emptyText());
  const made = dom.element("table", "pk-table cdc-crossing-list");
  const head = dom.element("tr");
  for (const text of COLUMNS) head.append(dom.element("th", "", text));
  const thead = dom.element("thead");
  thead.append(head);
  const body = dom.element("tbody");
  for (const crossing of rows) body.append(crossingRow(top, crossing));
  made.append(thead, body);
  return made;
}

function emptyText() {
  if (shown.show === "all")
    return "No crossings: every connection is inside one clock group.";
  return `None: ${SHOW[shown.show].toLowerCase()}.`;
}

function crossingRow(top, crossing) {
  const made = dom.element("tr", rowClass(crossing));
  made.dataset.crossing = crossing.key;
  made.dataset.search = searchText(crossing);
  made.hidden = !matchesText(made.dataset.search, shown.text);
  made.tabIndex = 0;
  made.append(markCell(crossing));
  made.append(dom.element("td", "", crossings.statusText(crossing)));
  made.append(...endCells(crossing.launch), ...endCells(crossing.capture));
  made.append(mitigationCell(crossing));
  made.onclick = () => redrawWith({ open: crossing.key });
  made.onkeydown = (event) => {
    if (event.key === "Enter") redrawWith({ open: crossing.key });
  };
  return made;
}

/** "▣ CDC part", "asynchronous port", or "—": the full text on hover. */
function mitigationCell(crossing) {
  const found = crossing.mitigations;
  const shortText = found.map((each) => each.short).join(", ");
  const cell = dom.element("td", "", shortText || "—");
  cell.title = found.map((each) => each.text).join("; ");
  return cell;
}

function rowClass(crossing) {
  const classes = ["pk-row", "cdc-crossing-row"];
  if (crossing.key === shown.open) classes.push("cdc-open");
  if (needsWork(crossing)) classes.push("pk-todo");
  return classes.join(" ");
}

function needsWork(crossing) {
  return !crossings.isAccepted(crossing.status) || crossing.problems.length > 0;
}

function markCell(crossing) {
  const mark = dom.element("td", "pk-mark", needsWork(crossing) ? "⚠" : "");
  mark.title = whyMarked(crossing);
  return mark;
}

function whyMarked(crossing) {
  const reasons = [...crossing.problems];
  if (crossing.status === crossings.TO_REVIEW)
    reasons.unshift("not reviewed yet");
  if (crossing.status === "needsFix") reasons.unshift("needs a fix");
  return reasons.join("; ");
}

function endCells(end) {
  return [
    dom.element("td", "cdc-path", end.isPin ? `${end.path} (pin)` : end.path),
    dom.element("td", "", crossings.clockText(end.clock)),
  ];
}

function searchText(crossing) {
  const ends = [crossing.launch, crossing.capture];
  return ends
    .map((end) => `${end.path} ${crossings.clockText(end.clock)}`)
    .join(" ");
}

// ------------------------------------------------------------------ one crossing

function crossingDetail(top, crossing) {
  const holder = dom.element("div", "pa-group cdc-crossing");
  holder.dataset.openCrossing = crossing.key;
  holder.append(detailHeading(crossing), legend());
  const scroller = dom.element("div", "cdc-drawing-box");
  scroller.append(views.crossingDrawing(top, crossing));
  holder.append(scroller, facts(crossing), reviewLine(top, crossing));
  for (const problem of crossing.problems)
    holder.append(
      dom.element("div", "pk-problems cdc-problem", `⚠ ${problem}`),
    );
  return holder;
}

function detailHeading(crossing) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(
    dom.element(
      "b",
      "cdc-path",
      `${crossing.launch.path} → ${crossing.capture.path}`,
    ),
  );
  heading.append(
    dom.button("Close", "Close this crossing", () =>
      redrawWith({ open: null }),
    ),
  );
  return heading;
}

function legend() {
  const line = dom.element("div", "hint-s cdc-legend");
  line.append(
    dom.element("span", "cdc-key-data", "— data"),
    dom.element("span", "cdc-key-launch", "— launch clock"),
    dom.element("span", "cdc-key-capture", "— capture clock"),
    dom.element("span", "", "▣ a ClockDomainCrossing part"),
  );
  return line;
}

/** Its clocks, the subsystem edges it passes, and what HA sees. */
function facts(crossing) {
  const list = dom.element("ul", "cdc-facts");
  list.append(fact("Launch clock", clockLine(crossing.launch.clock)));
  list.append(fact("Capture clock", clockLine(crossing.capture.clock)));
  if (crossing.via.length)
    list.append(fact("Through", crossing.via.join(" → ")));
  list.append(seenFact(crossing));
  return list;
}

/**
 * What HA sees, read only: a part's own mitigation is the part's fact, set
 * on its Port usages (the user, 2026-12-11), so a link opens it there.
 */
function seenFact(crossing) {
  const seen = crossing.mitigations.length
    ? crossing.mitigations.map(seenText).join("; ")
    : "no mitigation";
  const item = fact("HA sees", seen);
  if (copesHere(crossing)) item.append(" ", portUsagesLink(crossing));
  return item;
}

function seenText(mitigation) {
  return mitigation.reason
    ? `${mitigation.text}: ${mitigation.reason}`
    : mitigation.text;
}

/** [Change on PS's Port usages…] or [Say how on PS's Port usages…]. */
function portUsagesLink(crossing) {
  const defName = crossing.capture.defName;
  const said = crossing.mitigations.some((each) => each.byPart);
  const verb = said ? "Change" : "Say how";
  const link = dom.button(
    `${verb} on ${defName}'s Port usages…`,
    `How ${defName} copes with crossings into ${crossing.capture.port.name} is set on its part def`,
    () => partActionsWindow.openPartDef(defName, "ports"),
  );
  link.classList.add("cdc-arc-link");
  return link;
}

function clockLine(clock) {
  if (clock.kind !== "sync") return crossings.clockText(clock);
  const group = clock.group ? `group ${clock.group}` : "in no clock group";
  return `${clock.path} (${group})`;
}

function fact(name, text) {
  const item = dom.element("li");
  item.append(dom.element("b", "", `${name}: `), document.createTextNode(text));
  return item;
}

/** The capture is a part's asynchronous port: it may say how the part copes. */
function copesHere(crossing) {
  const capture = crossing.capture;
  return !capture.isPin && synchronous.isAsynchronous(capture.port);
}

/** Status and justification: saved on a change. */
function reviewLine(top, crossing) {
  const line = dom.element("div", "cdc-review");
  const select = dom.element("select");
  select.dataset.crossingStatus = crossing.key;
  for (const [value, text] of Object.entries(crossings.STATUS_TEXT))
    select.append(new Option(text, value));
  select.value = crossing.status;
  const field = justificationField(crossing);
  const save = () =>
    saveReview(top, crossing, { status: select.value, doc: field.value });
  select.onchange = save;
  field.onchange = save;
  line.append(labelled("Status", select), labelled("Justification", field));
  if (crossing.review.byPart) line.append(overrideHint(crossing));
  return line;
}

/** Its own review's justification: empty when the part's port says it. */
function justificationField(crossing) {
  const field = dom.growingText(
    "cdc-justification",
    "why it is safe (the mitigation, or why none is needed), or what must change",
    crossing.review.byPart ? "" : crossing.review.doc,
  );
  field.dataset.crossingDoc = crossing.key;
  return field;
}

function overrideHint(crossing) {
  return dom.element(
    "div",
    "hint-s",
    `Mitigated by ${crossing.review.byPart}: its port says how, for every crossing into it. A status here overrides it for this crossing only; To review hands it back.`,
  );
}

function labelled(text, control) {
  const label = dom.element("label", "cdc-justification-line");
  label.append(dom.element("span", "", text), control);
  return label;
}

function saveReview(top, crossing, values) {
  const status = values.status === crossings.TO_REVIEW ? null : values.status;
  return store.applyOp("set_cdc_review", {
    def: top,
    launch: crossing.launch.path,
    capture: crossing.capture.path,
    status,
    doc: values.doc,
  });
}
