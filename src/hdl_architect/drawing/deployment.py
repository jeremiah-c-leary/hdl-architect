"""The deployment diagram: every part usage in the design and where it is
(the user, 2026-12-14: "it just lists the part usages and where they are
located. Each is a rectangle that is colored to match what it is in the
block diagram").

    +- DroneControlFPGA -------------------------------------------+
    | [PS        ]  +- EXTERNAL_SENSOR_SUBSYSTEM -+  +- CLK_RST_.. |
    | [DISCRETES ]  | [MB_CTRL    ]               |  | [RST_SYNC_ |
    | [watchdog  ]  | +- IMU_CONTROL_SUBSYSTEM -+ |  +----------- |
    |               | : [REG_FILE ]             : |               |
    +--------------------------------------------------------------+

A frame is a container (its part usage's name; the top's part def name);
a rectangle is a leaf part usage, coloured by its part def's kind as on the
sheets. In a frame, the leaves come first, in one column, by kind (hard
macro, register files, crossbars, synchronizers, the rest; otherwise in
the order the parts were added). The top's subsystems stand side by side
to the right of its leaves, starting a new row when the picture would get
wider than ROW_WIDTH; a subsystem's own subsystems go under its leaves. A
component subsystem's frame is dashed, with "(component)" after its name.
Text is not measured: an average character width, as drawing/sheet.py.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from hdl_architect.core.model import _JsonModel
from hdl_architect.core.resources import part_generals
from hdl_architect.drawing.sheet import kind_color, number, svg_document

LEAF_W, LEAF_H = 200, 26  # a leaf's rectangle, at least
GAP = 6  # between leaves
PAD = 12  # inside a frame, and between frames
HEAD = 30  # a frame's title
ROW_WIDTH = 1100  # the top's subsystems start a new row past this
LEAF_CHARACTER = 7.0  # px per character at 12 px
TITLE_CHARACTER = 9.6  # px per character at 13 px, bold (capitals)
KIND_ORDER = ("HardMacro", "RegisterFile", "Crossbar", "ClockDomainCrossing")
FRAME_FILL, TITLE_COLOR = "#f4f6f9", "#2b2f36"


@dataclass
class Frame:
    """A container part usage (or the top): its leaves and its frames."""

    title: str
    definition: dict
    component: bool
    leaves: list[tuple[str, dict]] = field(default_factory=list)  # name, def
    frames: list["Frame"] = field(default_factory=list)


@dataclass
class Placed:
    """A frame's size, and its shapes drawn from (0, 0)."""

    width: float
    height: float
    shapes: list[str]


def deployment_svg(model: _JsonModel, top: str) -> str:
    """The deployment diagram of part def `top`, as SVG."""
    placed = place_top(model, frame_of(model, top, top))
    shapes = translated(placed.shapes, PAD, PAD)
    bounds = (0, 0, placed.width + 2 * PAD, placed.height + 2 * PAD)
    return svg_document(shapes, bounds)


# ------------------------------------------------------------------ the tree


def frame_of(model: _JsonModel, title: str, name: str) -> Frame:
    definition = model.defs.entry(name, kinds=("partDefs",)).definition
    generals = part_generals(model, definition)
    frame = Frame(title, definition, "ComponentSubsystem" in generals)
    for part in definition.get("parts", []):
        entry = model.defs.entry(part["type"], kinds=("partDefs",))
        if entry is None:
            continue
        if entry.definition.get("parts"):
            inner = frame_of(model, part["name"], part["type"])
            frame.frames.append(inner)
        else:
            frame.leaves.append((part["name"], entry.definition))
    frame.leaves.sort(key=lambda leaf: kind_rank(model, leaf[1]))
    return frame


def kind_rank(model: _JsonModel, definition: dict) -> int:
    generals = part_generals(model, definition)
    for rank, kind in enumerate(KIND_ORDER):
        if kind in generals:
            return rank
    return len(KIND_ORDER)


# ------------------------------------------------------------------ placing


def place_top(model: _JsonModel, frame: Frame) -> Placed:
    """The top: its leaves, then its frames side by side, in rows."""
    shapes, leaves_width, leaves_bottom = leaf_column(model, frame)
    x, y = PAD + (leaves_width + PAD if frame.leaves else 0), HEAD + PAD
    row_start, row_height, right = x, 0.0, x
    for inner in frame.frames:
        placed = place_inner(model, inner)
        if x > row_start and x + placed.width > ROW_WIDTH:
            x, y = row_start, y + row_height + PAD
            row_height = 0.0
        shapes += translated(placed.shapes, x, y)
        right = max(right, x + placed.width)
        x += placed.width + PAD
        row_height = max(row_height, placed.height)
    bottom = max(leaves_bottom, y + row_height + PAD)
    return framed(model, frame, shapes, right, bottom)


def place_inner(model: _JsonModel, frame: Frame) -> Placed:
    """A subsystem: its leaves, then its frames under them."""
    shapes, leaves_width, y = leaf_column(model, frame)
    right = PAD + leaves_width
    for inner in frame.frames:
        placed = place_inner(model, inner)
        shapes += translated(placed.shapes, PAD, y)
        right = max(right, PAD + placed.width)
        y += placed.height + PAD
    return framed(model, frame, shapes, right, y)


def leaf_column(model: _JsonModel, frame: Frame) -> tuple[list, float, float]:
    """The leaves one under the other: shapes, width, and the y under them."""
    width = max([LEAF_W] + [leaf_width(name) for name, _ in frame.leaves])
    shapes, y = [], HEAD + PAD
    for name, definition in frame.leaves:
        shapes += leaf_shapes(name, kind_color(model, definition), PAD, y, width)
        y += LEAF_H + GAP
    return shapes, width, y + (PAD - GAP if frame.leaves else 0)


def framed(model, frame: Frame, shapes: list, right: float, bottom: float) -> Placed:
    """The frame around `shapes`, wide enough for its title."""
    width = max(right + PAD, title_width(frame_title(frame)))
    height = max(bottom, HEAD + PAD)
    border = frame_shapes(frame, kind_color(model, frame.definition), width, height)
    return Placed(width, height, border + shapes)


# ------------------------------------------------------------------ shapes


def leaf_shapes(name: str, color: str, x: float, y: float, width: float) -> list:
    return [
        f'<rect x="{number(x)}" y="{number(y)}" width="{number(width)}" '
        f'height="{LEAF_H}" rx="3" fill="{color}"/>',
        f'<text x="{number(x + 8)}" y="{number(y + 17)}" font-size="12" '
        f'fill="#ffffff">{escape(name)}</text>',
    ]


def frame_shapes(frame: Frame, color: str, width: float, height: float) -> list:
    dashed = ' stroke-dasharray="5 3"' if frame.component else ""
    return [
        f'<rect x="0" y="0" width="{number(width)}" height="{number(height)}" '
        f'rx="5" fill="{FRAME_FILL}" stroke="{color}" stroke-width="2"{dashed}/>',
        f'<text x="10" y="20" font-size="13" font-weight="600" '
        f'fill="{TITLE_COLOR}">{escape(frame_title(frame))}</text>',
    ]


def frame_title(frame: Frame) -> str:
    return frame.title + (" (component)" if frame.component else "")


def leaf_width(name: str) -> float:
    return len(name) * LEAF_CHARACTER + 16


def title_width(title: str) -> float:
    return len(title) * TITLE_CHARACTER + 20


def translated(shapes: list[str], x: float, y: float) -> list[str]:
    """`shapes` moved by (x, y), as one group."""
    if not shapes:
        return []
    move = f'<g transform="translate({number(x)},{number(y)})">'
    return [move, *shapes, "</g>"]
