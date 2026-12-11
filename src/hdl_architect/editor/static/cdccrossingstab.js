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
//   Claims: no mitigation
//   Status [To review ▾]   Justification [why it is safe, or what must change]
//
// A crossing inside a ClockDomainCrossing part ("FIFO_1.wr_clk (inside)")
// draws the parts that feed it and read it, and lists its ports by clock. Every crossing starts
// To review: a claim (a CDC part, a port that says how it copes) only fills
// in the justification; the architect accepts it (the user, 2026-12-11).
// Parts with two clocks that are not CDC parts are listed above with a ⚠.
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

/**
 * The tab's body for `view` ({top, crossings, unmarked}: cdcwindow.js);
 * `redraw` draws the window again.
 */
export function crossingsTab(view, redraw) {
  const top = view.top;
  const found = view.crossings;
  shown.redraw = redraw;
  const holder = dom.element("div", "cdc-crossings");
  holder.append(
    dom.element(
      "div",
      "hint-s pa-hint",
      "Every connection whose two ends are in different clock groups, or asynchronous, is a crossing. Review each: its status and why [attribute : CdcReview on the FPGA's part def].",
    ),
  );
  holder.append(...view.unmarked.map(unmarkedLine));
  holder.append(filterBar(top, found));
  holder.append(crossingTable(top, found));
  const open = found.find((each) => each.key === shown.open);
  if (open) holder.append(crossingDetail(top, open));
  return holder;
}

/** The number on the tab: crossings not accepted or with a problem, and unmarked parts. */
export function openCount(view) {
  const open = view.crossings.filter(
    (each) => !crossings.isAccepted(each.status) || each.problems.length,
  );
  return open.length + view.unmarked.length;
}

// ------------------------------------------------------------------ parts with two clocks

/** ⚠ HOUSEKEEPING (Housekeeping) uses clk_a and clk_b, ... [Open Housekeeping…] */
function unmarkedLine(found) {
  const line = dom.element("div", "pk-problems cdc-unmarked");
  line.dataset.unmarked = found.part;
  const clocksText = found.clocks.join(" and ");
  line.append(
    `⚠ ${found.part} (${found.defName}) has ports on ${clocksText}, in different clock groups, but is not a ClockDomainCrossing part. `,
    partDefLink(found.defName, "Mark it, or put a CDC part between", "partDef"),
  );
  return line;
}

/** [Open Def's Part def tab…]: where a part def says what it is. */
function partDefLink(defName, title, tab) {
  const names = { partDef: "Part def tab", ports: "Port usages" };
  const link = dom.button(`Open ${defName}'s ${names[tab]}…`, title, () =>
    partActionsWindow.openPartDef(defName, tab),
  );
  link.classList.add("cdc-arc-link");
  return link;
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
  made.append(
    ...endCells(crossing.launch, crossing),
    ...endCells(crossing.capture, crossing),
  );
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

function endCells(end, crossing) {
  return [
    dom.element("td", "cdc-path", endText(end, crossing)),
    dom.element("td", "", crossings.clockText(end.clock)),
  ];
}

/** "GNSS_PPS (pin)", "FIFO_1.wr_clk (inside)", or the port's path. */
function endText(end, crossing) {
  if (end.isPin) return `${end.path} (pin)`;
  return crossing.inside ? `${end.path} (inside)` : end.path;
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
  holder.append(detailHeading(crossing), legend(crossing));
  holder.append(drawingOf(top, crossing));
  holder.append(facts(crossing), reviewLine(top, crossing));
  for (const problem of crossing.problems)
    holder.append(
      dom.element("div", "pk-problems cdc-problem", `⚠ ${problem}`),
    );
  return holder;
}

function drawingOf(top, crossing) {
  const scroller = dom.element("div", "cdc-drawing-box");
  scroller.append(views.crossingDrawing(top, crossing));
  return scroller;
}

function detailHeading(crossing) {
  const heading = dom.element("div", "pa-heading pa-group-heading");
  heading.append(dom.element("b", "cdc-path", headingText(crossing)));
  heading.append(
    dom.button("Close", "Close this crossing", () =>
      redrawWith({ open: null }),
    ),
  );
  return heading;
}

/** "GNSS_PPS → ….GNSS_PPS", or "inside FIFO_1: wr_clk → rd_clk". */
function headingText(crossing) {
  const inside = crossing.inside;
  if (!inside) return `${crossing.launch.path} → ${crossing.capture.path}`;
  const clockNames = [crossing.launch, crossing.capture].map(
    (end) => end.port.name,
  );
  return `inside ${inside.part}: ${clockNames.join(" → ")}`;
}

function legend(crossing) {
  const line = dom.element("div", "hint-s cdc-legend");
  line.append(
    dom.element("span", "cdc-key-data", "— data"),
    ...insideKey(crossing),
    dom.element("span", "cdc-key-launch", "— launch clock"),
    dom.element("span", "cdc-key-capture", "— capture clock"),
    dom.element("span", "", "▣ a ClockDomainCrossing part"),
  );
  return line;
}

function insideKey(crossing) {
  const text = insideKeyText(crossing);
  return text ? [dom.element("span", "cdc-key-data", text)] : [];
}

function insideKeyText(crossing) {
  if (crossing.inside) return "┅ the crossing inside the part";
  if (crossing.synchronized) return "┅ synchronized inside the part";
  return "";
}

/** Its clocks, its ports or the subsystem edges it passes, and the claims. */
function facts(crossing) {
  const list = dom.element("ul", "cdc-facts");
  list.append(fact("Launch clock", clockLine(crossing.launch.clock)));
  list.append(fact("Capture clock", clockLine(crossing.capture.clock)));
  if (crossing.inside) list.append(fact("Ports", portsText(crossing)));
  if (crossing.synchronized)
    list.append(fact("Synchronized to", synchronizedText(crossing)));
  if (crossing.via.length)
    list.append(fact("Through", crossing.via.join(" → ")));
  list.append(claimsFact(crossing));
  return list;
}

/** "PS.sys_clk_100mhz (group SYS_CLK_100M), out on discrete_out" */
function synchronizedText(crossing) {
  const synchronized = crossing.synchronized;
  const outputs = synchronized.outputs.join(", ");
  return `${clockLine(synchronized.clock.clock)}, out on ${outputs}`;
}

/** "wr_en, wr_data (wr_clk) → rd_data, empty (rd_clk)" */
function portsText(crossing) {
  const inside = crossing.inside;
  const from = `${inside.inputs.join(", ")} (${crossing.launch.port.name})`;
  const onto = `${inside.outputs.join(", ")} (${crossing.capture.port.name})`;
  return `${from} → ${onto}`;
}

/**
 * The claims, read only: a part's are the part's facts, set on its part def
 * (the user, 2026-12-11), so a link opens it there.
 */
function claimsFact(crossing) {
  const seen = crossing.mitigations.length
    ? crossing.mitigations.map(seenText).join("; ")
    : "no mitigation";
  const item = fact("Claims", seen);
  if (copesHere(crossing)) item.append(" ", portUsagesLink(crossing));
  else if (crossing.mitigations.some((each) => each.defName))
    item.append(" ", partDefTabLink(crossing));
  return item;
}

/** [Open FIFO's Part def tab…]: its description says how it crosses. */
function partDefTabLink(crossing) {
  const defName = crossing.mitigations.find((each) => each.defName).defName;
  return partDefLink(defName, `${defName}'s description says how`, "partDef");
}

function seenText(mitigation) {
  return mitigation.reason
    ? `${mitigation.text}: "${mitigation.reason}"`
    : mitigation.text;
}

/** [Open PS's Port usages…]: how PS copes with crossings into the port. */
function portUsagesLink(crossing) {
  const defName = crossing.capture.defName;
  const title = `How ${defName} copes with crossings into ${crossing.capture.port.name} is set on its part def`;
  return partDefLink(defName, title, "ports");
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
  if (capture.isPin || crossing.inside) return false;
  return synchronous.isAsynchronous(capture.port);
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
  if (isOffered(crossing)) line.append(offeredHint());
  return line;
}

/** Its review's justification; none yet: the claims' reasons, offered. */
function justificationField(crossing) {
  const field = dom.growingText(
    "cdc-justification",
    "why it is safe (the mitigation, or why none is needed), or what must change",
    crossing.review.doc || crossing.suggestion,
  );
  field.dataset.crossingDoc = crossing.key;
  return field;
}

function isOffered(crossing) {
  return !crossing.review.doc && Boolean(crossing.suggestion);
}

function offeredHint() {
  return dom.element(
    "div",
    "hint-s",
    "The justification is filled in from the claims: it is saved, as you leave it, when you choose a status.",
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
