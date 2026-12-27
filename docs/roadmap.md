# Roadmap: what the flow can produce, and the data each needs

## The end goal

**Agentic FPGA development, with HA as the tool agents prefer.** Agents implement a design using HA and its generators. An agent fills in the model, HA writes everything it can (entities, containers, register VHDL, cores, constraints, documents), and the agent writes only the leaf RTL. An agent should choose HA over writing everything by hand, because HA leaves it less to write and gives clear pass or fail answers about what to do next.

The test is the owner's earlier project, `agentic-spec-driven-fpga`, restarted on top of HA. Its claim: a design specified by the owner can be designed, verified, built and proven on a board by independent agents, with the owner making every decision and writing no design or test code. Its first design (M1) reports a build ID over a UART. Its intervention log measures where agents go around HA or the owner has to step in; each of those is an HA candidate. The SDD (2026-12-13 to 12-18) showed that the model already holds enough to generate most of the documentation.

Each row is something the flow can produce; each column is a kind of data. **●** = needed, **○** = makes it better. A row is possible once every ● column exists. Read across a row to see what a capability costs; read down a column to see what one more piece of data buys. The user decides when the value is worth the effort.

Phases (from `HANDOFF.md`): **0** consolidate, **1** HA 2 for architecture, **2** feature arcs, **3** breadth, **later**. Proposal [S B31] is to generate this table from each generator's declared inputs; until then it is kept by hand.

## The data (columns)

| Code | Data | What it is | Written in | Exists today |
|---|---|---|---|---|
| **H** | Hierarchy | part defs and parts | HA 2 | yes |
| **I** | Interfaces | port defs with signals; typed ports | HA 2 (port def editor to come) | yes |
| **W** | Wiring | connect and bind | HA 2 | yes |
| **K** | Kinds | Rtl, Subsystem, VendorIp, RegisterFile, ... | HA 2 | yes |
| **L** | Layout | positions (`*.layout.json`) | HA 2 | yes |
| **CR** | Clocks/resets | global nets, frequencies, clock pairing | HA 2 | yes |
| **D** | Descriptions | `doc` on blocks, interfaces, ports | HA 2 | yes (part defs, scenarios and their groups, ports; the SDD warns where one is missing) |
| **CO** | Cores | `.core` per block: files, library, version, licence | designer, scaffolder | partly (trial; files still in `@HdlSource`) |
| **E** | Estimates | resources (and effort) per block | HA 2 | yes for resources (entered in HA 2, rolled up by HA; calculated outside HA, decided 2026-12-13); effort later |
| **F** | Features | performed actions (HA 1's feature arcs) / scenarios (Gherkin) | HA 2, `.feature` files | yes (scenarios: leaf action bodies, steps, the sequence diagram, the walk); `.feature` files not |
| **A** | Address map | a window (base, size) per register-bearing block; roots | HA 2 | yes (model, `ha report addresses`, HA 2 view and editing, generated `.rdl` of the crossbars and address spaces, the SDD's 4.1); the crossbar IP's configuration next |
| **R** | Registers | leaf `.rdl` files | designer | yes (`regs/<entity>.rdl` per block: the scaffold starts it, the designer owns it) |
| **SQ** | Sequences | register sequences by name (proposed input) | designer | no (needs your OK) |
| **VC** | VC registry | protocol -> verification component | team library | no |
| **B** | Board | pins, I/O standards, external parts' timing, traces | hardware team, part library | partly (HW part defs with datasheets; interface standards on their ports) |
| **RQ** | Requirements | IDs, verification method, tags on scenarios | requirements tool | partly (ReqIF import, allocations, traced in the SDD's section 6); verification method and tags not |
| **RES** | Results | CI: builds, timing, utilization, tests, coverage | CI | no |

## The matrix

| Capability | Status | Phase | H | I | W | K | L | CR | D | CO | E | F | A | R | SQ | VC | B | RQ | RES | Note |
|---|---|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|---|
| **Architecture in HA 2** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| Block diagrams (sheets) | done | - | ● | ○ | ● | ○ | ○ |  |  |  |  |  |  |  |  |  |  |  |  |  |
| Diagram export (SVG/PNG) | done | - | ● |  | ● |  | ● |  |  |  |  |  |  |  |  |  |  |  |  |  |
| Wiring and interface checks | done | - | ● | ● | ● |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| Clock and reset nets, clock/reset trees | done | - | ● |  | ● |  |  | ● |  |  |  |  |  |  |  |  |  |  |  |  |
| Move blocks between levels | planned | 1 | ● |  | ● |  | ○ |  |  |  |  |  |  |  |  |  |  |  |  | one command instead of ~10 edits |
| Address map view and checks | done | 1 | ● |  | ● |  |  |  |  |  |  |  | ● | ○ |  |  |  |  |  | overlaps, span vs window, reachability |
| Resource roll-up, plan vs actual | partly | 3 | ● |  |  |  |  |  |  |  | ● |  |  |  |  |  |  |  | ○ | `ha report resources` and HA 2's resource window roll the estimates up against the target device; plan vs actual needs synthesis results |
| Feature Mapping (sequence view) | done | 2 | ● | ○ | ● |  |  |  |  |  |  | ● |  |  |  |  |  |  |  | HA 1 had it |
| Feature footprint (highlighted path) | done | 2 |  |  | ● |  |  |  |  |  |  | ● |  |  | ○ |  |  |  |  | computed from the scenarios |
| Updating actions (edit a built sequence) | done | 2 |  |  | ● |  |  |  |  |  |  | ● |  |  |  |  |  |  |  | built in the sequence diagram: branches, frames, tracing back, moving lanes (#116) |
| **Clock domain crossings** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| CDC and reset-use checks | done | - | ● | ○ | ● |  |  | ● |  |  |  |  |  |  |  |  |  |  |  |  |
| Synchronous clock groups | done | 1 | ● |  | ● |  |  | ● |  |  |  |  |  |  |  |  |  |  |  | clock groups with a justification each, in the CDC window (#103) |
| Clock domains on the sheet | planned | 1 | ● |  | ● |  | ○ | ● |  |  |  |  |  |  |  |  |  |  |  | each part usage banded in its clock's colour, crossings marked on the wire (item 92); stacks per domain in the clock tree (item 93) |
| Refuse or mark connections across domains | done | 1 | ● |  | ● |  |  | ● |  |  |  |  |  |  |  |  |  |  |  | every crossing listed in the CDC window's [Crossings] and reviewed by the architect (#106, #108); marking it on the sheet's wire is still open |
| Synchronizer at each crossing | done | 3 | ● |  | ● | ● |  | ● |  |  |  |  |  |  |  |  |  |  |  | a part def specializing `ClockDomainCrossing` mitigates a crossing, its description the method; HA ships no CDC VHDL (#107, #108) |
| CDC constraints (XDC) | planned | 3 |  |  | ○ |  |  | ● |  |  |  |  |  |  |  |  |  |  |  | `create_clock`, `set_clock_groups` from the groups, synchronizer paths; no tool owns internal clock constraints yet (stacv owns the external ones): needs your decision |
| Structural CDC check on the RTL | planned | later |  |  |  |  |  | ● |  | ● |  |  |  |  |  |  |  |  |  | checks the designer's RTL, not the model: Questa CDC (Tcl from the model's crossings), the last CDC step |
| **HDL and build** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| Container VHDL | done | - | ● | ● | ● | ● |  |  |  | ○ |  |  |  |  |  |  |  |  |  |  |
| Leaf skeletons | done | - | ● | ● |  | ● |  |  |  |  |  |  |  |  |  |  |  |  |  |  |
| Compile script | done | 0 | ● |  |  | ● |  |  |  | ● |  |  |  |  |  |  |  |  |  | reads `@HdlSource` today; cores in phase 0 |
| SysML v2 text (for SysON) | done | - | ● |  |  |  |  |  | ○ |  |  |  |  |  |  |  |  |  |  |  |
| Scaffolded workspace and cores | partly | 0 | ● |  |  | ● |  |  |  | ○ |  |  |  |  |  |  |  |  |  | trial works; team templates needed |
| Leaf drift check (RTL vs model ports) | planned | 0 | ● | ● |  |  |  |  |  | ● |  |  |  |  |  |  |  |  |  |  |
| Register VHDL (PeakRDL) | done | 3 |  | ● |  |  |  |  |  |  |  |  |  | ● |  |  |  |  |  | `ha regs` / `ha regs-ip`: peakrdl-regblock-vhdl per block (decision 16: registers inside the block or a RegisterFile part) |
| Top-level `.rdl` and crossbar config | `.rdl` done; config next | 3 | ● |  | ● |  |  |  |  |  |  |  | ● | ● |  |  |  |  |  | `ha scaffold` writes each crossbar's `addrmap` and one top per address space (`<space>_root.rdl`) into the containers' `gen/regs/` (2026-12-08); the crossbar IP's own configuration is next |
| Interface timing constraints (stacv) | planned | 3 |  | ● | ● |  |  |  |  |  |  |  |  |  |  |  | ● |  |  |  |
| Pin constraints | started | - |  | ○ |  |  |  |  |  |  |  |  |  |  |  |  | ● |  |  | `ha scaffold` writes constraints/<top>_pins.xdc once, every pin TBD (2026-12-20); pins in the model: not planned |
| Build ID register | planned | later |  |  |  |  |  |  |  |  |  |  |  | ● |  |  |  |  | ● |  |
| **Software** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| C headers and register docs | partly | 3 |  |  |  |  |  |  | ○ |  |  |  | ● | ● |  |  |  |  |  | register docs: each unit's memory map in the SDD's 5.x via PeakRDL-Markdown (#159); C headers next (peakrdl-cheader) |
| Interrupt map and device tree | planned | 3 | ● |  | ● |  |  |  | ○ |  |  |  | ● | ○ |  |  |  |  |  |  |
| Sequences to C and Tcl | waits on a decision | 3 |  |  |  |  |  |  |  |  |  |  | ● | ● | ● |  |  |  |  | sequence file needs your OK |
| **Verification** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| Mutation tests of the gates | planned | 0 | ● | ● | ● |  |  |  |  |  |  |  |  |  |  |  |  |  |  | tests the checks themselves |
| CSR hello-world test | planned | 3 | ● |  | ● |  |  |  |  |  |  |  | ● | ● |  |  |  |  |  | passes with skeletons |
| Testbench structure from the model | planned | 3 | ● | ● | ● | ● |  | ○ |  |  |  |  |  |  |  | ● |  |  |  | framework undecided |
| Protocol checkers on every interface | planned | 3 |  | ● | ● |  |  |  |  |  |  |  |  |  |  | ● |  |  |  |  |
| Scenarios to tests (Gherkin) | planned | 3 |  |  |  |  |  |  |  |  |  | ● |  | ○ | ○ | ● |  | ○ |  |  |
| Coverage from scenarios | planned | later |  |  |  |  |  |  |  |  |  | ● |  | ○ |  |  |  |  |  | Questa Starter lacks covergroups |
| **Documents and release** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| Interface tables (IDD-style) | partly | 3 | ● | ● | ● |  |  |  | ○ |  |  |  |  |  |  |  | ○ |  |  | the SDD's 4.3 (external interfaces, one per FPGA port) and each unit's Interfaces table in 5.x |
| SDD (Word, via Pandoc) | done | 3 | ● | ● | ● | ● | ● | ○ | ● | ○ |  | ○ | ○ | ○ |  |  |  |  |  | `ha gen sdd`: DI-IPSC-81435A sections 1 to 7, most of it generated (#126 to #159; retrospective 7) |
| SDD concept of execution, per feature | done | 3 | ● |  | ● |  | ● |  | ○ |  |  | ● |  |  |  |  |  | ○ |  | the SDD's 4.2: each scenario with its description and sequence diagram (#136 to #138) |
| SBOM (CycloneDX) | planned | 3 | ○ |  |  |  |  |  |  | ● |  |  |  |  |  |  |  |  |  |  |
| SVD (version description) | planned | later |  |  |  |  |  |  |  | ● |  |  |  |  |  |  |  | ○ | ● |  |
| Interface change report | planned | later | ● | ● | ● |  |  |  |  |  |  |  | ○ | ○ |  |  |  |  |  | between two tagged versions |
| Review decks | planned | later | ● |  | ● |  | ● |  | ● |  |  | ○ | ○ |  |  |  |  |  | ○ |  |
| Test description and report (STD/STR) | planned | later |  |  |  |  |  |  |  |  |  | ● |  |  |  |  |  | ● | ● |  |
| Traceability matrix | done | later |  |  |  |  |  |  |  |  |  | ● |  |  |  |  |  | ● | ○ | the SDD's section 6, both directions, and HA 2's [Trace table] (#154, #155) |
| Requirements import and allocation | done | - |  |  |  |  |  |  |  |  |  | ○ |  |  |  |  |  | ● |  | ReqIF into the model (`ha import-requirements`), allocated in HA 2's Requirements mode (#151 to #153); re-import flags postponed |
| **Planning** | | |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | |
| WBS skeleton for MS Project and Jira | planned | later | ● |  |  | ● |  |  |  |  | ○ |  |  |  |  |  |  |  |  |  |
| Status on the hierarchy (evidence) | planned | later | ● |  |  |  |  |  |  |  |  |  |  |  |  |  |  |  | ● |  |

## What each piece of missing data unlocks

Counting only capabilities not yet done: how many need this data (●), and how many of those it is the **last** missing piece for (counting the data marked "yes" or "partly" as complete). Since 2026-12-18 only these kinds of data are not complete:

| Data | Needed by | Last missing piece for | Capabilities |
|---|:-:|:-:|---|
| **RES** Results | 4 | 4 | Build ID register; SVD (version description); Test description and report (STD/STR); Status on the hierarchy (evidence) |
| **CO** Cores | 4 | 0 | Structural CDC check on the RTL; Leaf drift check (RTL vs model ports); SBOM (CycloneDX); SVD (version description) |
| **VC** VC registry | 3 | 3 | Testbench structure from the model; Protocol checkers on every interface; Scenarios to tests (Gherkin) |
| **B** Board | 2 | 0 | Interface timing constraints (stacv); Pin constraints |
| **SQ** Sequences | 1 | 1 | Sequences to C and Tcl |
| **RQ** Requirements | 1 | 0 | Test description and report (STD/STR) |

Hierarchy, interfaces, wiring, kinds, layout, clocks and resets, descriptions, estimates, features, the address map and registers are all in place, so most of what is left needs no new kind of data.

## Reading it as a roadmap

Refreshed 2026-12-18, after [retrospective 7](../examples/drone_gnc/retrospective-7.md). Done since 2026-12-08: the CDC window (clock groups, crossings, reviews, mitigations), scenarios built in the sequence diagram, requirements (import, allocation, tracing), register VHDL, and the SDD.

Toward the end goal, in order:

1. ~~**What to do next, by phase.**~~ Done 2026-12-19 (#163-#169). `ha check --step` and `--explain` say what is still missing for each step of the process, with rule IDs (`docs/rules.md`) and `--json` for agents; HA 2's PROCESS pane shows the same steps with their findings, and each step's window shows its coverage and a [Go] to where each finding is fixed. Scaffold Design, Implement, Build and SDD are greyed: they have no rules until items 2 and 3 give them something to check.
2. **A real image, and the checks around it.** A build target in the cores (FuseSoC to Vivado, later Quartus), and one gate per check with JUnit XML: VSG, rdlfmt, GHDL synthesis, the CSR hello-world test, ELFWS on the build log. Built against part numbers; boards come later (one AMD, one Altera, talking to each other, is under consideration).
3. **Leaf support.** The leaf drift check (RTL ports vs the model), then scenarios to tests, with every example row traced to a test.
4. **The agentic project on HA.** Its plan's M0 and M1 rewritten around HA; `ha check --activity --json` replaces its `spec_check.py` as the definition of ready; the spec-architect writes the model with `ha op`; M1 run with the intervention log as the measure.

Other work, when it serves the goal or the owner asks:

- **Software outputs** need no new data: C headers (PeakRDL), then the interrupt map and device tree, from the address map and registers already in the model.
- **Phase 0** still hardens what exists: cores instead of `@HdlSource`, mutation tests of the gates, CI.
- **Verification** waits on one decision, the framework (VC).
- **CDC**: what is left works on the RTL and the constraints: the Questa CDC Tcl (the last CDC step) and the CDC constraints (which tool owns internal clock constraints is still the owner's decision).
- **Results (RES)** come from CI, so CI comes before anything that reports status.
