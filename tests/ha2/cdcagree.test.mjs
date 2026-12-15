// The clock domain crossings are found twice (the editor imports no
// generator code; the user, 2026-12-14): by HA 2's CDC window
// (cdccrossings.js) and, for the SDD, by core/cdc.py. This checks the two
// find the same crossings, with the same clocks and claims, the same clock
// groups, the same parts on two clocks and the same clock roots, on the
// same model.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { after, before, test } from "node:test";
import { E, openPage, startServer } from "./harness.mjs";

let server, page;
before(async () => {
  server = await startServer();
  page = await openPage(server.url);
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

/** The SDD's findings on the same model, in the shape of shownFindings. */
const PYTHON = `
import json, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.cdc import Cdc
cdc = Cdc(_JsonModel([sys.argv[1]]), sys.argv[2])
def clock(c):
    if c.kind == "async": return "(asynchronous)"
    if c.kind == "unknown": return "(" + c.why + ")"
    return c.group or c.path + " (in no group)"
crossings = sorted(
    ([x.launch.path, clock(x.launch.clock), x.capture.path, clock(x.capture.clock),
      [m.short for m in x.mitigations], x.status] for x in cdc.crossings()),
    key=lambda row: json.dumps(row, separators=(",", ":")))
print(json.dumps({
    "crossings": crossings,
    "groups": [[g.name, g.clocks] for g in cdc.groups],
    "unmarked": [[p["part"], p["clocks"]] for p in cdc.unmarked_parts()],
    "roots": [[row.path, row.root] for row in cdc.clock_rows()],
}))
`;

function sddFindings(top) {
  const out = execFileSync("python3", ["-c", PYTHON, server.dir, top]);
  return JSON.parse(out.toString());
}

/** HA 2's findings: its "▣ " mark is the window's, not the rule's. */
function shownFindings(top) {
  return page.evaluate(async (name) => {
    const crossings = await import("/static/cdccrossings.js");
    const clocks = await import("/static/cdcclocks.js");
    const found = crossings
      .crossingsOf(name)
      .map((each) => [
        each.launch.path,
        crossings.clockText(each.launch.clock),
        each.capture.path,
        crossings.clockText(each.capture.clock),
        each.mitigations.map((claim) => claim.short.replace("▣ ", "")),
        each.status,
      ]);
    found.sort((first, second) =>
      JSON.stringify(first) < JSON.stringify(second) ? -1 : 1,
    );
    return {
      crossings: found,
      groups: clocks.clockGroups(name).map((each) => [each.name, each.clocks]),
      unmarked: crossings
        .unmarkedParts(name)
        .map((each) => [each.part, each.clocks]),
      roots: clocks.clockRows(name).map((row) => [row.path, row.trace.root]),
    };
  }, top);
}

test("HA 2 and the SDD find the same crossings", async () => {
  const top = await E(page, "fpgaSheet()");
  const shown = await shownFindings(top);
  assert.ok(shown.crossings.length > 3, "the model has crossings");
  assert.deepEqual(shown, sddFindings(top));
});
