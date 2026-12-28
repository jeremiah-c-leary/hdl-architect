# Process phases, slice 4: the [Phases…] window (mockup, 2026-12-27)

The picture: `process-phases-table.png` (the numbers are made up: a design with Bid done). Agreed by the owner as drawn (C1-C3 included) and built in PR #223, except that [Phases…] starts the line under the PROCESS title (the pane is too narrow for it on the title line).

## Click by click

1. On the PROCESS title line, beside the phase list, click [Phases…]. The Phases window opens over the drawing (where the activity window opens).
2. Rows are the activities, indented as the process is; a sub-process's row (Create Quote, Develop, Detail Architecture, Document) is its name only, with no cells. Columns are the phases, in order.
3. A cell is ✓, a number of findings, ?, NA, · (not in the phase) or ◌ (HA has no rules yet), as in `ha check --phases`. A cell that counts only some rules says so: "2 (4 of 7 rules)".
4. A column goes green (its heading gets a ✓) when every cell is ✓, NA or ·. The foot of each column says what is left: "done", "10 to go", "24 to go ◌".
5. The phase picked in the pane is underlined in the heading. The window does not change the pick.
6. The focus starts on the first cell that is not done in the picked phase (or in Bid on All). The arrow keys move it, Enter opens the cell and Escape closes the window. A click does the same as Enter.
7. Opening a cell opens the activity window for that phase only (B in the picture):
   - its title says the phase: "Define Behaviour (task) · Architecture";
   - Coverage, To do and Done count only the phase's rules;
   - the other rules are listed, grey, under "Later phases", each with the phase that counts it.
8. The Phases window steps aside while the activity window is open (as for [Go]). Closing the activity window brings it back, up to date, with the focus on the same cell.
9. A · cell opens the activity window too: "Not in Architecture", and every rule under Later phases. A ◌ cell opens it with "HA has no rules for this task yet".
10. The table follows the model: after a change, the cells and footers update while the window is open.

## Choices in the mockup (say if any should change)

- C1. A sub-process's row has no cells. It could instead show the sum, as the pane's folded badge does (the round 1 question, never answered).
- C2. A cell opens the activity window in the cell's phase. Clicking a task in the pane opens it the same way, in the phase picked there. Today (slice 3) the pane lists every rule under the phase line; with this, both agree. On All it lists every rule, as today.
- C3. "Later phases" lists the rules a later phase counts, instead of hiding them.

> Question 1: does the window work as drawn, or should anything change (C1-C3 or anything else)?
