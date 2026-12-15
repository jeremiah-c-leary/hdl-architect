"""The flat clock tree (or reset tree) of a sheet, for the SDD and HA 2's
clock tree window (the user, 2026-12-14: "I want to know where my clocks
are coming from and how they are generated. Is there a PLL, etc...").

    ps_ref_clk --> PS -- sys_clk_100mhz --> +- 19 part usages -----+
                     |                      | PS (FPD_CSR_1_CLK)   |
                     |                      | timestamp            |
                     |                      | v EXTERNAL_SENSOR_.. |
                     |                      |     MB_CTRL          |
                     +- sys_clk_50mhz ----> +- 6 part usages ...

No subsystem frames. Left to right: the sheet's clock inputs (the FPGA's
pins), then the generators (a leaf with a clock output: PS, a PLL; one
column per step of the chain, a line into each from the clocks it takes),
then the groups. A group is the leaf part usages that take exactly the same
set of clocks, with a line in from each; two or more are a stack listing
them by hierarchy (the top's own, then each subsystem as a heading), one
is its own box. A generator that takes its own clock back in is listed in
that clock's group with the port: "PS (FPD_CSR_1_CLK)". Resets the same,
by reset. Text is not measured: an average character width, as sheet.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from hdl_architect.core.clock_nets import ClockNets, Place, frequency_text
from hdl_architect.core.model import _JsonModel
from hdl_architect.drawing.deployment import Frame, frame_of
from hdl_architect.drawing.sheet import kind_color, number, svg_document

# One colour per clock, in order (HA 2's nets.js NET_COLORS).
LINE_COLORS = (
    "#1f77b4",
    "#d62728",
    "#2ca02c",
    "#9467bd",
    "#ff7f0e",
    "#17becf",
    "#8c564b",
    "#e377c2",
    "#bcbd22",
    "#7f7f7f",
)
PAD = 20
ROW_GAP = 18  # between boxes in a column
LANE_GAP = 14  # between the vertical runs of two lines
LANE_START = 24  # from a column's right edge to its first line's run
PIN_FILL, PIN_STROKE = "#e9edf3", "#9aa3b2"
STACK_STROKE, HEADING_COLOR, TEXT_COLOR = "#7a8494", "#555555", "#222222"
BOLD_CHARACTER = 8.0  # px per character at 12 px, bold
TEXT_CHARACTER = 6.6  # at 11 px
HEADING_CHARACTER = 7.4  # at 10 px, bold capitals
SMALL_CHARACTER = 5.6  # at 9-10 px
LINE_HEIGHT = 15  # a stack's row
STACK_HEAD = 28  # a stack's count line
STACK_DEPTH = 5  # how far each sheet behind a stack shows
INDENT = 16  # a heading level in a stack


@dataclass
class Member:
    """One line of a group: a leaf part usage (or a generator's own input)."""

    part_path: str
    label: str
    definition: dict


@dataclass
class Box:
    """Something drawn: its column, size, and where lines leave or arrive."""

    column: int
    width: float
    height: float
    shapes_of: object  # (x, y) -> list of shapes
    outputs: dict = field(default_factory=dict)  # start index -> y offset
    inputs: list = field(default_factory=list)  # start indexes, in order
    x: float = 0.0
    y: float = 0.0


def clock_tree_svg(model: _JsonModel, sheet: str, category: str) -> str | None:
    """The flat tree of `sheet`'s clocks (or "reset"s), as SVG; None if it
    has none."""
    tree = FlatTree(model, sheet, category)
    if not tree.starts:
        return None
    return tree.svg()


class FlatTree:
    def __init__(self, model: _JsonModel, sheet: str, category: str):
        self.model = model
        self.category = category
        self.nets = ClockNets(model, sheet)
        self.starts = self.nets.starts(category)
        self.order = deployment_order(frame_of(model, sheet, sheet))
        self.generators: dict[str, list[int]] = {}  # part path -> its starts
        self.taken: dict[str, list[int]] = {}  # generator -> starts into it
        self.groups: dict[tuple, list[Member]] = {}
        self.find_generators()
        self.find_consumers()

    # ---------------------------------------------------------- the facts

    def find_generators(self) -> None:
        for index, start in enumerate(self.starts):
            if not start.is_pin:
                outputs = self.generators.setdefault(start.place.part_path(), [])
                outputs.append(index)

    def find_consumers(self) -> None:
        consumed: dict[str, set[int]] = {}
        for index, start in enumerate(self.starts):
            for sink in self.nets.feeds(start.place):
                self.add_sink(index, sink, consumed)
        for part, indexes in consumed.items():
            key = tuple(sorted(indexes))
            definition = self.definition_at(part)
            self.groups.setdefault(key, []).append(
                Member(part, part.rpartition(".")[2], definition)
            )
        for members in self.groups.values():
            members.sort(key=lambda member: self.order.get(member.part_path, 0))

    def add_sink(self, index: int, sink: Place, consumed: dict) -> None:
        part = sink.part_path()
        if part not in self.generators:
            consumed.setdefault(part, set()).add(index)
        elif index in self.generators[part]:  # its own clock, back in
            label = f"{part.rpartition('.')[2]} ({sink.port()})"
            member = Member(part, label, self.definition_at(part))
            self.groups.setdefault((index,), []).append(member)
        elif index not in self.taken.setdefault(part, []):
            self.taken[part].append(index)

    def definition_at(self, part_path: str) -> dict:
        sheet = self.nets.top
        for name in part_path.split("."):
            sheet = self.nets.part_type(sheet, name)
        return self.nets.definition(sheet)

    def columns(self) -> dict[str, int]:
        """Each generator's column: one right of the furthest it takes from."""
        column = {part: 1 for part in self.generators}
        for _ in range(len(self.generators)):
            for part, taken in self.taken.items():
                sources = [self.source_column(index, column) for index in taken]
                column[part] = max([1] + [source + 1 for source in sources])
        return column

    def source_column(self, index: int, column: dict) -> int:
        start = self.starts[index]
        return 0 if start.is_pin else column[start.place.part_path()]

    # ---------------------------------------------------------- the boxes

    def svg(self) -> str:
        columns = self.columns()
        boxes = [self.pin_box(index) for index, start in enumerate(self.starts)]
        boxes = [box for box in boxes if box is not None]
        for part in self.generators:
            boxes.append(self.generator_box(part, columns[part]))
        last = max([0, *columns.values()]) + 1
        for key in sorted(self.groups):
            boxes.append(self.group_box(key, self.groups[key], last))
        width, height = self.place(boxes, last)
        shapes = self.lines(boxes) + [
            shape for box in boxes for shape in box.shapes_of(box.x, box.y)
        ]
        return svg_document(shapes, (0, 0, width, height))

    def pin_box(self, index: int) -> Box | None:
        start = self.starts[index]
        if not start.is_pin:
            return None
        name = start.place.path()
        about = "FPGA pin"
        hertz = start.usage.get("redefines", {}).get("frequency_hz")
        if self.category == "clock" and hertz:
            about += " · " + frequency_text(hertz)
        width = max(130, len(name) * BOLD_CHARACTER + 24, len(about) * 6 + 24)

        def shapes(x, y):
            return [
                rect(x, y, width, 36, PIN_FILL, PIN_STROKE),
                text(x + width / 2, y + 16, name, 12, TEXT_COLOR, "bold", "middle"),
                text(x + width / 2, y + 29, about, 10, HEADING_COLOR, "", "middle"),
            ]

        return Box(0, width, 36, shapes, outputs={index: 18})

    def generator_box(self, part: str, column: int) -> Box:
        name, where = part.rpartition(".")[2], subsystem_of(part)
        outputs = self.generators[part]
        ports = [self.starts[index].place.port() for index in outputs]
        top = 34 if where else 22
        height = top + 18 * len(ports) + 4
        width = max(
            170,
            len(name) * BOLD_CHARACTER + 24,
            len(where) * SMALL_CHARACTER + 30,
            max(len(port) for port in ports) * SMALL_CHARACTER + 30,
        )
        color = kind_color(self.model, self.definition_at(part))

        def shapes(x, y):
            found = [
                rect(x, y, width, height, color),
                text(x + width / 2, y + 16, name, 12, "#ffffff", "bold", "middle"),
            ]
            if where:
                found.append(
                    text(
                        x + width / 2, y + 29, f"in {where}", 9, "#eef2f7", "", "middle"
                    )
                )
            for row, port in enumerate(ports):
                found.append(
                    text(
                        x + width - 6,
                        y + top + 14 + 18 * row,
                        port,
                        10,
                        "#ffffff",
                        "",
                        "end",
                    )
                )
            return found

        offsets = {index: top + 10 + 18 * row for row, index in enumerate(outputs)}
        box = Box(column, width, height, shapes, outputs=offsets)
        box.inputs = list(self.taken.get(part, []))
        return box

    def group_box(self, key: tuple, members: list[Member], column: int) -> Box:
        if len(members) == 1:
            return self.single_box(key, members[0], column)
        lines = stack_lines(members)
        count = f"{len(members)} part usages"
        width = max(
            [200, len(count) * BOLD_CHARACTER]
            + [line_width(depth, label, member) for depth, label, member in lines]
        )
        height = STACK_HEAD + LINE_HEIGHT * len(lines)

        def shapes(x, y):
            found = []
            for depth in (2, 1, 0):
                offset = STACK_DEPTH * depth
                found.append(
                    rect(x + offset, y + offset, width, height, "#ffffff", STACK_STROKE)
                )
            found.append(
                text(
                    x + 8, y + 17, f"{len(members)} part usages", 11, "#444444", "bold"
                )
            )
            for row, (depth, label, member) in enumerate(lines):
                found += self.stack_row(
                    x + 8 + INDENT * depth, y + 33 + LINE_HEIGHT * row, label, member
                )
            return found

        box = Box(column, width + 2 * STACK_DEPTH, height + 2 * STACK_DEPTH, shapes)
        box.inputs = list(key)
        return box

    def stack_row(self, x: float, y: float, label: str, member) -> list[str]:
        if member is None:
            return [text(x, y, "▾ " + label, 10, HEADING_COLOR, "bold")]
        color = kind_color(self.model, member.definition)
        return [
            rect(x, y - 9, 9, 9, color, rx=2),
            text(x + 14, y, label, 11, TEXT_COLOR),
        ]

    def single_box(self, key: tuple, member: Member, column: int) -> Box:
        where = subsystem_of(member.part_path)
        height = max(34 if where else 22, 10 + 6 * len(key))
        width = max(
            200,
            len(member.label) * BOLD_CHARACTER + 20,
            len(where) * SMALL_CHARACTER + 30,
        )
        color = kind_color(self.model, member.definition)

        def shapes(x, y):
            found = [
                rect(x, y, width, height, color),
                text(x + 8, y + 15, member.label, 11, "#ffffff", "bold"),
            ]
            if where:
                found.append(text(x + 8, y + 28, f"in {where}", 9, "#eef2f7"))
            return found

        box = Box(column, width, height, shapes)
        box.inputs = list(key)
        return box

    # ---------------------------------------------------------- placing

    def place(self, boxes: list[Box], last: int) -> tuple[float, float]:
        """Each column's boxes one under another; the columns side by side,
        with room between them for the lines that leave each."""
        x, bottom = PAD, 0.0
        for column in range(last + 1):
            in_column = [box for box in boxes if box.column == column]
            y = PAD
            for box in in_column:
                box.x, box.y = x, y
                y += box.height + ROW_GAP
            bottom = max(bottom, y)
            width = max([0] + [box.width for box in in_column])
            leaving = sum(len(box.outputs) for box in in_column)
            x += width + LANE_START + LANE_GAP * leaving + PAD
        return x - LANE_START, bottom + PAD - ROW_GAP

    def lines(self, boxes: list[Box]) -> list[str]:
        """From each clock's output to each box that takes it: across, down
        its own run, across into the box."""
        leaving = {}
        for box in boxes:
            for index, offset in box.outputs.items():
                leaving[index] = (box, offset)
        lanes = self.lanes(boxes)
        shapes = []
        for box in boxes:
            for slot, index in enumerate(box.inputs):
                source, offset = leaving[index]
                color = LINE_COLORS[index % len(LINE_COLORS)]
                start = (source.x + source.width, source.y + offset)
                end = (box.x, box.y + 14 + 6 * slot)
                shapes += line(start, lanes[index], end, color)
        return shapes

    def lanes(self, boxes: list[Box]) -> dict[int, float]:
        """Each clock's vertical run, in the gap right of its column."""
        lanes = {}
        for column in sorted({box.column for box in boxes}):
            in_column = [box for box in boxes if box.column == column]
            right = max(box.x + box.width for box in in_column)
            indexes = [index for box in in_column for index in box.outputs]
            for slot, index in enumerate(indexes):
                lanes[index] = right + LANE_START + LANE_GAP * slot
        return lanes


# ------------------------------------------------------------------ helpers


def deployment_order(frame: Frame, prefix: str = "", order=None) -> dict:
    """Each part path (and subsystem path) numbered in the deployment
    diagram's order: a frame's leaves, then its frames."""
    order = {} if order is None else order
    for name, _ in frame.leaves:
        order[prefix + name] = len(order)
    for inner in frame.frames:
        order[prefix + inner.title] = len(order)
        deployment_order(inner, f"{prefix}{inner.title}.", order)
    return order


def stack_lines(members: list[Member]) -> list[tuple[int, str, Member | None]]:
    """(depth, text, member): the top's own first, each subsystem as a
    heading (member None) before its own, nested ones deeper."""
    lines, shown = [], set()
    for member in members:
        names = member.part_path.split(".")[:-1]
        for depth in range(1, len(names) + 1):
            heading = ".".join(names[:depth])
            if heading not in shown:
                shown.add(heading)
                lines.append((depth - 1, names[depth - 1], None))
        lines.append((len(names), member.label, member))
    return lines


def line_width(depth: int, label: str, member) -> float:
    """A stack row's width: a heading is bold capitals, wider."""
    character = HEADING_CHARACTER if member is None else TEXT_CHARACTER
    return INDENT * depth + 34 + len(label) * character


def subsystem_of(part_path: str) -> str:
    """The subsystem a part is directly in ("" at the top)."""
    names = part_path.split(".")
    return names[-2] if len(names) > 1 else ""


def rect(x, y, width, height, fill, stroke=None, rx=4) -> str:
    outline = f' stroke="{stroke}" stroke-width="1.5"' if stroke else ""
    return (
        f'<rect x="{number(x)}" y="{number(y)}" width="{number(width)}" '
        f'height="{number(height)}" rx="{rx}" fill="{fill}"{outline}/>'
    )


def text(x, y, words, size, fill, weight="", anchor="start") -> str:
    bold = ' font-weight="bold"' if weight else ""
    align = f' text-anchor="{anchor}"' if anchor != "start" else ""
    return (
        f'<text x="{number(x)}" y="{number(y)}" font-size="{size}" '
        f'fill="{fill}"{bold}{align}>{escape(words)}</text>'
    )


def line(start, lane: float, end, color: str) -> list[str]:
    (x1, y1), (x2, y2) = start, end
    points = [(x1, y1), (lane, y1), (lane, y2), (x2, y2)]
    path = " ".join(f"{number(x)},{number(y)}" for x, y in points)
    head = (
        f"M{number(x2 - 6)},{number(y2 - 4)} L{number(x2)},{number(y2)} "
        f"L{number(x2 - 6)},{number(y2 + 4)}"
    )
    return [
        f'<polyline points="{path}" fill="none" stroke="{color}" stroke-width="1.6"/>',
        f'<path d="{head}" fill="none" stroke="{color}" stroke-width="1.6"/>',
    ]
