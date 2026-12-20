"""Section 4's Clock tree and Reset tree: each a picture (drawing/
clock_tree.py: where the clocks come from and what takes them, flat), then
a table (the user, 2026-12-14: the tree is the picture, the details are in
the table).

One row per clock (or reset) of the design, named by its path from the
FPGA, as the CDC window names it (core/clock_nets.py says which are). The
table holds what the picture cannot: each signal's own facts, so a "not
set" stands out (the user, 2026-12-14: where a clock starts and what it
feeds is wiring, the picture's job).

A reset's active level, when its port does not say, is high (the
library's ResetOut: "Unset: high."). A reset's style is that of the leaf
inputs it feeds, which decide it (the user, 2026-12-20): "mixed" when they
differ, "not set" when one has none -- a warning; HA 2 marks that leaf's
port ⚠ in its part def window's [Port usages] tab.
"""

from __future__ import annotations

from pathlib import Path

from hdl_architect.core.clock_nets import ClockNets, Place, Start, frequency_text
from hdl_architect.core.model import _JsonModel
from hdl_architect.drawing.clock_tree import clock_tree_svg
from hdl_architect.sdd.markdown import escaped

CLOCK_LEAD = (
    "The clock tree shows where each clock comes from: the FPGA's clock "
    "pins on the left, then what generates clocks from them, then the part "
    "usages each clock drives, grouped by the clocks they take and listed "
    "by subsystem. The table gives each clock's settings."
)
RESET_LEAD = (
    "The reset tree shows where each reset comes from, the same way: the "
    "FPGA's reset pins, then what makes resets from them (such as a reset "
    "synchronizer), then the part usages each reset drives. The table gives "
    "how each reset is asserted, and the clock it is synchronized to."
)
PICTURES = {"clock": "sdd_clock_tree.svg", "reset": "sdd_reset_tree.svg"}
CLOCK_HEADING = ("Clock", "Frequency", "Duty cycle")
RESET_HEADING = ("Reset", "Active", "Reset style", "Synchronized to")
NOT_SET = "not set"
DEFAULT_ACTIVE = "high"


class ClockTables:
    """The two tables of the design under part def `top`, and the problems."""

    def __init__(self, model: _JsonModel, top: str, out: Path):
        self.model = model
        self.out = out
        self.nets = ClockNets(model, top)
        self.top = top
        self.problems: list[str] = []

    def markdown(self) -> str:
        clocks = [self.clock_row(start) for start in self.nets.starts("clock")]
        resets = [self.reset_row(start) for start in self.nets.starts("reset")]
        parts = ["## Clock tree", CLOCK_LEAD, *self.picture("clock")]
        parts.append(table(CLOCK_HEADING, clocks, "No clocks in the model yet."))
        parts += ["## Reset tree", RESET_LEAD, *self.picture("reset")]
        parts.append(table(RESET_HEADING, resets, "No resets in the model yet."))
        return "\n\n".join(parts)

    def picture(self, category: str) -> list[str]:
        """The tree's picture line, its file written into `out`; none (and
        no file) when there is nothing to draw."""
        picture = self.out / PICTURES[category]
        drawing = clock_tree_svg(self.model, self.top, category)
        if drawing is None:
            picture.unlink(missing_ok=True)
            return []
        picture.write_text(drawing, encoding="utf-8")
        caption = f"{category.capitalize()} tree of {escaped(self.top)}."
        return [f"![{caption}]({picture.name})"]

    # ---------------------------------------------------------- clocks

    def clock_row(self, start: Start) -> list[str]:
        values = start.usage.get("redefines", {})
        return [
            start.place.path(),
            frequency(values.get("frequency_hz")),
            duty_cycle(values.get("duty_cycle")),
        ]

    def driver_of(self, place: Place, port: str) -> str:
        """The clock at `port` of the part (or pin) at `place`: the clock
        that reaches it, or the port itself when it is a clock output."""
        if "." not in place.end:
            return port  # the FPGA's own clock pin
        part = place.end.split(".", 1)[0]
        clock = Place(place.chain, place.sheet, f"{part}.{port}")
        if self.nets.info(place.sheet, clock.end) == ("clock", True):
            return clock.path()  # the part's own clock output
        driver = self.nets.driver(clock)
        if driver is None:
            return f"{port} (not connected)"
        return driver.path()

    # ---------------------------------------------------------- resets

    def reset_row(self, start: Start) -> list[str]:
        values = start.usage.get("redefines", {})
        clock = values.get("clock_port")
        return [
            start.place.path(),
            active_level(values.get("active")),
            self.reset_style(start),
            self.driver_of(start.place, clock) if clock else "",
        ]

    def reset_style(self, start: Start) -> str:
        """The style of the leaf inputs the reset feeds (the user,
        2026-12-20: each leaf decides, so they can differ): "mixed" when
        they do; nothing when it feeds none."""
        styles = {self.style_at(place) for place in self.nets.feeds(start.place)}
        if not styles:
            return ""
        if None in styles:
            return NOT_SET  # the rule reset_002 warns
        if len(styles) > 1:
            return "mixed"
        return "synchronous" if styles.pop() else "asynchronous"

    def style_at(self, place: Place):
        """A leaf input's reset style: True, False or None (not set)."""
        usage = self.nets.usage(place.sheet, place.end) or {}
        value = (usage.get("redefines") or {}).get("synchronous")
        return value if isinstance(value, bool) else None


def clock_tables(model: _JsonModel, top: str, out: Path) -> tuple[str, list[str]]:
    """The Clock tree and Reset tree parts, as Markdown (their pictures
    written into `out`), and the problems."""
    tables = ClockTables(model, top, out)
    return tables.markdown(), tables.problems


def table(heading: tuple[str, ...], rows: list[list[str]], empty: str) -> str:
    if not rows:
        return empty
    lines = [row_line(heading), row_line(["---"] * len(heading))]
    lines += [row_line([escaped(cell) for cell in row]) for row in rows]
    return "\n".join(lines)


def row_line(cells) -> str:
    return "| " + " | ".join(cells) + " |"


def frequency(hertz) -> str:
    return frequency_text(hertz) or NOT_SET


def duty_cycle(value) -> str:
    """ "50 %", whether the model says 0.5 or 50."""
    if not isinstance(value, (int, float)):
        return NOT_SET
    percent = value * 100 if value <= 1 else value
    return f"{round(percent, 3):g} %"


def active_level(value) -> str:
    """ "high" or "low", however the model writes it ("High",
    ActiveLevel::low); high when it is not set."""
    if isinstance(value, dict):
        value = value.get("expr", "")
    if not isinstance(value, str) or not value:
        return DEFAULT_ACTIVE
    return value.rpartition("::")[2].lower()
