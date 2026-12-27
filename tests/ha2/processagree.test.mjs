// The process rules HA 2 also checks live as you edit (the process
// outline, slice 2b, 2026-12-19): core/process/ has them for `ha check
// --activity` (and later the PROCESS pane), while HA 2's problem line, [Port
// usages] tab, CDC window and Package window keep their own JavaScript
// (the editor imports no generator; the user chose this over the server
// replacing them). This checks the two find the same, on the router with a
// few gaps added: a sheet port wired to nothing, a clock and a reset input
// on no net, a SYSREF with no sampling clock, a clock group with no justification, an item that travels by
// no port.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { after, before, test } from "node:test";
import { E, TOP, openPage, startServer } from "./harness.mjs";

const RULES = [
  "port_003",
  "clock_001",
  "reset_001",
  "clock_002",
  "clock_003",
  "cdc_001",
  "cdc_002",
  "cdc_003",
  "cdc_004",
  "item_001",
];

let server, page, python, shown;
before(async () => {
  server = await startServer();
  addGaps(server.dir);
  page = await openPage(server.url);
  python = pythonFindings();
  const lines = await sheetProblemLines(python.sheets);
  shown = { ...(await shownFindings(python.defs)), ...fromProblemLines(lines) };
});
after(async () => {
  assert.deepEqual(page.errors, [], "no errors in the page");
  await server.stop();
});

function addGaps(dir) {
  edit(dir, "wifi_packet_router_fpga.json", (definitions) => {
    const def = (name) => definitions.find((each) => each.name === name);
    def("CLKRSTCTRL").ports.push({ name: "spare", type: "BitIn" });
    def("RSTSYNC").ports.push(
      { name: "clk2", type: "ClockIn" },
      { name: "rst2", type: "ResetIn" },
      { name: "sync2", type: "SysrefIn" },
    );
    def(TOP).attributes = [
      ...(def(TOP).attributes || []),
      {
        name: "fast",
        type: "ClockGroup",
        redefines: { clocks: ["sys_clock"] },
      },
    ];
    def("CLKGENCTRL").performs = [{ name: "read", type: "ReadTemperature" }];
  });
}

function edit(dir, file, change) {
  const path = join(dir, file);
  const document = JSON.parse(readFileSync(path, "utf-8"));
  document.package.imports.push({ name: "PartMetadata::*" }); // ClockGroup
  change(document.package.partDefs);
  writeFileSync(path, JSON.stringify(document, null, 2));
}

/** The rules' findings, and the sheets and part defs they looked at. */
const PYTHON = `
import json, sys
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import rule_named, run
design = Design(_JsonModel([sys.argv[1]]), sys.argv[2])
found = {}
for rule_id in sys.argv[3].split(","):
    checked = run(rule_named(rule_id), design)
    found[rule_id] = [[f.element, f.detail] for f in checked.findings]
print(json.dumps({
    "sheets": design.sheets,
    "defs": [d["name"] for d in design.part_defs],
    "partTypes": {
        d["name"]: {p["name"]: p["type"] for p in d.get("parts", [])}
        for d in design.part_defs
    },
    "found": found,
}))
`;

function pythonFindings() {
  const args = ["-c", PYTHON, server.dir, TOP, RULES.join(",")];
  return JSON.parse(execFileSync("python3", args).toString());
}

/** Each sheet's problem line, as shown when the sheet is open. */
async function sheetProblemLines(sheets) {
  const lines = {};
  for (const sheet of sheets) {
    await E(page, `openSheet(${JSON.stringify(sheet)})`);
    lines[sheet] = await E(
      page,
      "[...document.querySelectorAll('#problems .p')].map((line) => line.textContent)",
    );
  }
  return lines;
}

function listAfter(line, lead) {
  const at = line.indexOf(lead);
  return at < 0 ? [] : line.slice(at + lead.length).split(", ");
}

/** The problem line's lists, as the rules' [element, detail]. */
function fromProblemLines(lines) {
  const found = { port_003: [], nets: [], clock_003: [] };
  for (const [sheet, texts] of Object.entries(lines))
    for (const text of texts) addLineFindings(found, sheet, text);
  return found;
}

function addLineFindings(found, sheet, text) {
  for (const port of listAfter(
    text,
    `${sheet}: sheet ports not wired inside: `,
  ))
    found.port_003.push([`${sheet}.${port}`, "not wired inside"]);
  for (const end of listAfter(text, "clock/reset ports on no net: "))
    found.nets.push([`${sheet}: ${end}`, "on no net"]);
  for (const end of listAfter(text, "(click them: Sampled by…): "))
    found.clock_003.push([ownPort(sheet, end), "no sampling clock yet"]);
}

/** "RST_SYNC.sync2" on a sheet is part def RSTSYNC's port sync2. */
function ownPort(sheet, end) {
  if (!end.includes(".")) return `${sheet}.${end}`;
  const [part, port] = end.split(".");
  return `${python.partTypes[sheet][part]}.${port}`;
}

/** HA 2's findings, in the rules' shape: [element, detail]. */
function shownFindings(defs) {
  return page.evaluate(
    async ({ defs, top }) => {
      return {
        ...(await fromPortUsages(defs)),
        ...(await fromCdcWindow(top)),
        ...(await fromPackageWindow(defs)),
      };

      async function fromPortUsages(names) {
        const synchronous = await import("/static/synchronous.js");
        const model = await import("/static/model.js");
        const found = [];
        for (const name of names)
          for (const port of model.portsOfDef(name)) {
            const problem = synchronous.clockProblem(name, port);
            if (problem) found.push([`${name}.${model.portId(port)}`, problem]);
          }
        return { clock_002: found };
      }

      async function fromCdcWindow(fpga) {
        const clocks = await import("/static/cdcclocks.js");
        const crossings = await import("/static/cdccrossings.js");
        const synchronous = await import("/static/synchronous.js");
        const groups = clocks.clockGroups(fpga);
        const rows = clocks.clockRows(fpga);
        const all = crossings.crossingsOf(fpga);
        return {
          cdc_001: rows
            .filter((row) => !clocks.groupOf(groups, row.path))
            .map((row) => [row.path, "not in a clock group"]),
          cdc_002: groups
            .filter((group) => !group.doc.trim())
            .map((group) => [group.name, "no justification yet"]),
          cdc_003: all
            .map((each) => [each.key, reviewProblem(crossings, each)])
            .filter(([, problem]) => problem),
          cdc_004: [
            ...new Set(
              all
                .filter((each) => !synchronous.isCrossing(each.capture.defName))
                .flatMap((each) => each.mitigations)
                .filter((claim) => claim.short === "asynchronous port")
                .map((claim) => claim.text.split(" is asynchronous")[0]),
            ),
          ].map((port) => [port, "does not say how it copes"]),
        };
      }

      function reviewProblem(crossings, each) {
        if (each.status === "toReview") return "not reviewed yet";
        if (each.status === "needsFix") return "its review says it needs a fix";
        if (crossings.isAccepted(each.status) && !each.review.doc.trim())
          return "accepted without a justification";
        return "";
      }

      async function fromPackageWindow(names) {
        const model = await import("/static/model.js");
        const portItems = await import("/static/portitems.js");
        const found = [];
        for (const name of names) {
          const definition = model.partDef(name);
          if (definition.isAbstract || model.isSheet(name)) continue;
          for (const perform of definition.performs || []) {
            const action = model.definition(model.typeKey(perform));
            for (const item of (action && action.parameters) || [])
              if (!portItems.itemPortEnd(name, perform, item))
                found.push([
                  `${name}.${perform.name}.${item.name}`,
                  "travels by no port",
                ]);
          }
        }
        return { item_001: found };
      }
    },
    { defs, top: TOP },
  );
}

const sorted = (pairs) =>
  pairs.map((pair) => pair.join(" | ")).sort((a, b) => (a < b ? -1 : 1));

function agree(rule, shownPairs) {
  const found = python.found[rule];
  assert.deepEqual(sorted(found), sorted(shownPairs), rule);
  return found.length;
}

test("the gaps added are found (the agreement means something)", () => {
  for (const rule of [
    "port_003",
    "clock_001",
    "reset_001",
    "clock_003",
    "cdc_002",
    "item_001",
  ])
    assert.ok(python.found[rule].length > 0, rule);
});

test("sheet ports wired inside: the problem line and port_003 agree", () => {
  agree("port_003", shown.port_003);
});

test("ports on no net: the problem line and clock_001 + reset_001 agree", () => {
  const nets = [...python.found.clock_001, ...python.found.reset_001];
  assert.deepEqual(sorted(nets), sorted(shown.nets));
});

test("sampling clocks: the problem line and clock_003 agree", () => {
  // the ports only: the rule says more of a reset (its Reset style)
  const ports = (pairs) => sorted(pairs.map(([element]) => [element]));
  assert.deepEqual(ports(python.found.clock_003), ports(shown.clock_003));
});

test("Synchronous to: the [Port usages] tab and clock_002 agree", () => {
  assert.ok(agree("clock_002", shown.clock_002) > 0);
});

test("clock groups and justifications: the CDC window and cdc_001, cdc_002 agree", () => {
  agree("cdc_001", shown.cdc_001);
  agree("cdc_002", shown.cdc_002);
});

test("crossing reviews: the CDC window and cdc_003, cdc_004 agree", () => {
  assert.ok(agree("cdc_003", shown.cdc_003) > 0);
  agree("cdc_004", shown.cdc_004);
});

test("items by a port: the Package window and item_001 agree", () => {
  agree("item_001", shown.item_001);
});
