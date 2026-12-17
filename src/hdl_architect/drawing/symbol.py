"""A part def's Symbol: the block alone with its ports, for the SDD's 5.x
(the user, 2026-12-17; the drone trial's doc/sdd/section_5-structure.md,
Decided 4). Drawn in the block diagrams' style (drawing/sheet.py: the box
coloured by kind, the port squares), with each port's name outside the box
on a short line; nothing else: no port types ("that is what the table is
for") and no kind.

                 ┌──────────────────┐
         clk ───■│    TIMESTAMP     │■─── csr
         rst ───■│                  │
                 │                  │
  timestamp0 ───■│                  │
                 └──────────────────┘

Both sides are as wide as the wider one, so the box is in the middle of
the picture (the user, 2026-12-17: "center the symbol"); the SDD centres
the picture on the page (sdd/word.py). Each port is on the side the part
def's layout gives it (as on its sheet;
HA 2's default, the left, when it has none). On each side the clocks,
resets and sysrefs come first, then a gap, then the other ports, each in
the part def's port order.
"""

from __future__ import annotations

from xml.sax.saxutils import escape

from hdl_architect.core.files import layout_file
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.resources import unqualified
from hdl_architect.drawing.sheet import (
    G,
    GLOBAL_TYPES,
    WIRE_COLOR,
    kind_color,
    number,
    port_square,
    read_layout,
)

BOX_WIDTH = 170  # the least; a long name widens it
TITLE_CHARACTER = 9.0  # px per character at 13 px, bold
NAME_CHARACTER = 7.4  # px per character at 11 px (capitals are wide)
PITCH = 20  # px between ports
FIRST_PORT = 46  # px from the box's top to its first port
GAP = 10  # px between the clocks and resets and the other ports
BOTTOM = 16  # px under the last port
STUB = 26  # the line from a port square to its name
MARGIN = 8  # around the whole drawing
TEXT_GAP = 4  # between a line's end and the name


def symbol_svg(model: _JsonModel, definition: dict, model_file) -> str:
    """The Symbol of `definition`, read from `model_file` (its layout is
    next to it), as an SVG document."""
    sides = port_sides(definition, read_layout(layout_file(model_file)))
    rows = {side: port_rows(definition, sides, side) for side in ("left", "right")}
    width = box_width(definition["name"])
    room = max(name_room(rows["left"]), name_room(rows["right"]))
    box_x = MARGIN + room
    height = box_height(rows)
    shapes = [box(box_x, width, height, kind_color(model, definition))]
    shapes.append(title(box_x, width, definition["name"]))
    for side, placed in rows.items():
        for port, y in placed:
            shapes += port_shapes(box_x, width, side, port, y)
    total_width = box_x + width + room + MARGIN
    return document(shapes, total_width, height + 2 * MARGIN)


def port_sides(definition: dict, layout: dict) -> dict[str, str]:
    """{port name: "left" or "right"}, from the part def's layout."""
    placed = layout.get("ports", {}).get(definition["name"], {})
    return {
        port["name"]: placed.get(port["name"], {}).get("side", "left")
        for port in definition.get("ports", [])
    }


def port_rows(definition: dict, sides: dict, side: str) -> list[tuple[dict, float]]:
    """(port, y) for each port on `side`: clocks and resets first."""
    mine = [port for port in definition.get("ports", []) if sides[port["name"]] == side]
    first = [port for port in mine if is_global(port)]
    rest = [port for port in mine if not is_global(port)]
    rows, y = [], MARGIN + FIRST_PORT
    for port in first:
        rows.append((port, y))
        y += PITCH
    if first and rest:
        y += GAP
    for port in rest:
        rows.append((port, y))
        y += PITCH
    return rows


def is_global(port: dict) -> bool:
    return unqualified(port.get("type") or "") in GLOBAL_TYPES


def box_width(name: str) -> float:
    return max(BOX_WIDTH, len(name) * TITLE_CHARACTER + 24)


def name_room(rows: list) -> float:
    """The width a side needs for its squares, lines and names."""
    longest = max((len(port["name"]) for port, _ in rows), default=0)
    return G["PORT_W"] + STUB + TEXT_GAP + longest * NAME_CHARACTER


def box_height(rows: dict) -> float:
    last = max((y for placed in rows.values() for _, y in placed), default=0)
    return max(last - MARGIN + BOTTOM, FIRST_PORT + BOTTOM)


def box(x: float, width: float, height: float, color: str) -> str:
    return (
        f'<rect x="{number(x)}" y="{MARGIN}" width="{number(width)}" '
        f'height="{number(height)}" rx="4" fill="{color}" stroke="#00000033"/>'
    )


def title(x: float, width: float, name: str) -> str:
    return (
        f'<text x="{number(x + width / 2)}" y="{MARGIN + 22}" '
        'text-anchor="middle" font-size="13" font-weight="600" '
        f'fill="#ffffff">{escape(name)}</text>'
    )


def port_shapes(box_x: float, width: float, side: str, port: dict, y: float):
    """The square on the box's edge, the line out, the name at its end."""
    left = side == "left"
    square_x = box_x - G["PORT_W"] if left else box_x + width
    line_start = square_x if left else square_x + G["PORT_W"]
    line_end = line_start - STUB if left else line_start + STUB
    text_x = line_end - TEXT_GAP if left else line_end + TEXT_GAP
    anchor = "end" if left else "start"
    return [
        f'<line x1="{number(line_start)}" y1="{number(y)}" '
        f'x2="{number(line_end)}" y2="{number(y)}" stroke="{WIRE_COLOR}" '
        'stroke-width="1.5"/>',
        port_square(square_x, y, bool(port.get("type"))),
        f'<text x="{number(text_x)}" y="{number(y + 4)}" text-anchor="{anchor}" '
        f'font-size="11" fill="#1f2328">{escape(port["name"])}</text>',
    ]


def document(shapes: list[str], width: float, height: float) -> str:
    size = f'width="{number(width)}" height="{number(height)}"'
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" {size} '
        f'viewBox="0 0 {number(width)} {number(height)}" '
        'font-family="Segoe UI, system-ui, Helvetica, Arial, sans-serif">'
        f'<rect {size} fill="#ffffff"/>' + "".join(shapes) + "</svg>\n"
    )
