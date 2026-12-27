# Scenario Gherkin: walkthrough (2026-12-27)

The owner's mockup of a scenario's properties, made concrete: what you click, what HA 2 shows, what the file holds, and what HA checks. Built: #210 (model, `set_gherkin`, scenario_005/006), #211 (the window), #212 (the counts), #213 (SDD 4.2), and scenario_004 (the walk). Where the build differs from this text: the rows save with OK; keys and buttons move and delete a row (no right-click menu); the lists show bare port names (no `I:`). Comments: add `> [owner]` lines anywhere.

## Decided

1. A scenario's Gherkin is rows of keyword (Given, When, Then, And), context (a port of the FPGA, the FPGA itself, or none: a Given has none, an And under a Given may have a port) and statement (2026-12-27).
2. Each row is stored as a metadata usage, `@GherkinStep`, on the scenario's action def (option 1, 2026-12-27). The Gherkin says what the scenario is for; the walked steps say how. A rule compares the two.
3. The FPGA-level Gherkin does not depend on the block diagram: it is an overview of what the FPGA does. The scenario's steps, allocated to the FPGA's parts, show how it is done (for tracing, and for a reader of the sequence diagram) (the owner, 2026-12-27).
4. A context names the port the way the model's connections do: an FPGA port bare (`BUTTON`), a port of a part inside the FPGA as `PART.PORT` (`PS.FPD_CSR_1`) (the owner, 2026-12-27). Offered: only the FPGA's own ports and the hard blocks' (HardMacro parts such as the PS), not other part usages (decided by the owner, 2026-12-27).

## 1. The window

A scenario's Properties… (the [Actions] window, the scenario's row), for the drone's `software_enables_buzzer`:

```
+--------------------------------------------------------------------------------------+
| Properties of a scenario                                                             |
|                                                                                      |
| Name         [software_enables_buzzer                      ]                         |
| Group        [External Indicators / Buzzer              ▾]                           |
| Description  [Software turns the buzzer on through the     ]                         |
|              [DISCRETES register block.                    ]                         |
|                                                                                      |
| Gherkin                                                                              |
|   Context                       Keyword   Statement                                  |
|                                 Given     [The FPGA is out of reset              ]   |
|   [I: PS.FPD_CSR_2          ▾]  When      [Software writes BUZZER_EN = 1         ]   |
|   [I: BUZZER                ▾]  Then      [The FPGA drives the buzzer on         ]   |
|   [DroneControlFPGA (internal)▾] And      [The buzzer-on count increments        ]   |
|   [+ And] [+ When] [+ Then]                                                          |
+--------------------------------------------------------------------------------------+
```

- Given has no context: it is a state, not a stimulus. A new scenario starts with one empty Given row.
- An And under a Given may have a port or not (the owner, 2026-12-27): `[I: csr] And: SW has enabled outputs` says the state was reached through that port. Its list shows every FPGA port, the internal entry and (none).
- Which ports are offered (decided): the FPGA's own ports (`I: BUTTON`), and the ports of the hard blocks on the FPGA's sheet (parts of kind HardMacro, such as the PS: `I: PS.FPD_CSR_1`). A hard block is part of the device, not of the block diagram being designed, so the Gherkin stays independent of the breakdown. For a hard block the direction turns round: software's write starts at a port where the PS sends (When), and an interrupt is observed at a port where the PS takes it in (Then).
- The context list depends on the keyword:
  - When, and an And under a When: the FPGA's ports that carry an `in` item, shown `I: NAME`.
  - Then, and an And under a Then: the ports that carry an `out` item.
  - Both lists end with `DroneControlFPGA (internal)`, for what the FPGA does without a port (a counter increments).
  - A port that carries both ways (SPI, I2C, AXI) is in both lists.
- [+ And] adds a row of the kind of the last When or Then (or a second Given while there is no When yet). [+ When] and [+ Then] add their own rows at the end.
- A row's context starts as ◌ (a decision is needed) until one is picked.
- Right-click on a row: [Move up], [Move down], [Delete row].

## 2. Click by click

1. In the [Actions] window, [+ Scenario], name it `software_enables_buzzer`, Enter. Properties… opens with Name and Group filled in, one empty Given row, and the cursor in the Given's statement.
2. Type `The FPGA is out of reset`. Tab goes to [+ When]; Enter.
3. A When row: the cursor is in its context list, which shows the input ports. Type `FPD` to narrow it, ↓ to `I: PS.FPD_CSR_2`, Enter. Tab goes to the statement: `Software writes BUZZER_EN = 1`. Tab.
4. [+ Then], Enter. Context: `BUZ`, Enter (`I: BUZZER`). Statement: `The FPGA drives the buzzer on`. Tab.
5. [+ And], Enter: an And under the Then, so the list shows output ports and the internal entry. ↓ to the end, `DroneControlFPGA (internal)`, Enter. Statement: `The buzzer-on count increments`.
6. Escape, or click outside. Each row was saved when its field was left (no [Save]). The scenario's row in [Actions] shows `Given 1 · When 1 · Then 1 · And 1`.

## 3. What the file holds

The metadata def, in HA's library (`part_metadata.json`), beside SynchronousTo:

```
enum def GherkinKeyword { enum Given; enum When; enum Then; enum And; }

metadata def GherkinStep {
    doc /* One line of a scenario's Gherkin: the keyword, what happens, and the
           FPGA's port it happens on (empty: the FPGA itself; a Given has none). */
    attribute keyword : GherkinKeyword;
    attribute statement : String;
    attribute context : String;   // an FPGA port (BUTTON) or a hard block's (PS.FPD_CSR_2), as connections name ends
}
```

On the scenario, the rows in order:

```
action def Software_enables_buzzer {
    doc /* Software turns the buzzer on through the DISCRETES register block. */
    @GherkinStep { keyword = GherkinKeyword::Given; statement = "The FPGA is out of reset"; }
    @GherkinStep { keyword = GherkinKeyword::When; statement = "Software writes BUZZER_EN = 1"; context = "PS.FPD_CSR_2"; }
    @GherkinStep { keyword = GherkinKeyword::Then; statement = "The FPGA drives the buzzer on"; context = "BUZZER"; }
    @GherkinStep { keyword = GherkinKeyword::And; statement = "The buzzer-on count increments"; context = ""; }
    ...its actions and steps, once walked
}
```

In the JSON, the same rows in the action def's `metadata` list (as `@SynchronousTo` sits on a port today). The order of the list is the order of the rows: SysON keeps several metadata usages in the order written (checked 2026-12-27). SysML reserves `when`, `then`, `and` and `port`, hence the capitalized literals and `context`.

The Description stays free text, for anything the rows do not say.

## 4. What HA checks

Define Behaviour gets a new rule (proposed id `scenario_004`, "Every scenario's walk matches its Gherkin"), run once the scenario has steps:

- each When's port is where a path of the walk starts: the sheet takes the item in at an FPGA port, or a hard block's step sends it from its port (the PS starts a write);
- each Then's port is where a path ends: the item leaves the FPGA at its port, or a hard block's step takes it in;
- an internal row, a Given and the Ands under it are not checked: they are for the reviewer (a Given's port is a state reached earlier, not part of this walk).

Two smaller rules, run as soon as there are rows:

- `scenario_005`, every scenario has at least one When and one Then;
- `scenario_006`, every row's port is a port of the FPGA, carrying the right way (a port renamed or deleted since shows up here).

Stage 2 of the pair trial would ask only for 005 and 006; 004 waits for the walk.

## 5. Where it shows

- SDD 4.2: each scenario's Gherkin as a table (Keyword, Context, Statement) under its description, before the sequence diagram.
- `ha report actions` and `--json`: the rows with each scenario, so an agent reads the owner's intent without the browser.
- The drone's scenarios keep their Gherkin in the description text until someone moves it into rows. Nothing converts it automatically.

## 6. Later, not in this walkthrough (the owner, 2026-12-27)

The walk gets hard once the block diagram is broken down, and a container's action defs cannot be written by hand: they are its steps. The owner's idea: the same Gherkin rows on each leaf's action defs. A leaf's When on a port is its `accept … via port`, and its Then is its `send … via port`, so HA might generate the leaf's action def body from its rows. With Gherkin at both ends (the scenario at the FPGA's ports, each leaf at its own), HA might then find the walk itself: from a scenario's When port, along the wires, through the leaves whose rows accept there, to its Then port. The leaf's rows would need one more column, the item (the port def's item it accepts or sends, such as `write` or `assertion`), where the port carries more than one.
