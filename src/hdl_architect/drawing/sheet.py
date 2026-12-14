"""One sheet as SVG: a container part def's parts, its own ports on the
edges, and the wires between them, placed as HA 2's layout file says.

What HA 2 works out on screen is worked out here the same way: the columns
and the gutters between them (a gutter grows 12 px per wire through it), and
each wire (straight when level, else one turn just in front of a port that
faces it). Clock, reset and SYSREF nets are not drawn as wires, as in HA 2.
Text widths are not measured: a label that would meet the one across the
part drops its interface, as in HA 2.

Anything the layout does not place (a part never opened in HA 2) is left out
and named in `problems`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from xml.sax.saxutils import escape

from hdl_architect.core.files import layout_file
from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.core.resources import unqualified

STYLE_FILE = Path(__file__).parent.parent / "editor" / "static" / "sheet_style.json"
STYLE = json.loads(STYLE_FILE.read_text(encoding="utf-8"))
G = STYLE["geometry"]
KIND_COLORS = STYLE["kindColors"]
WIRE_COLOR, BIND_COLOR = "#34495e", "#7f8c9d"  # style.css --wire, --bind
NO_KIND_COLOR, PORT_COLOR, EDGE_COLOR = "#888888", "#2b2f36", "#e9edf3"
GLOBAL_TYPES = {
    "ClockIn": "clock",
    "ClockOut": "clock",
    "ResetIn": "reset",
    "ResetOut": "reset",
    "SysrefIn": "sysref",
    "SysrefOut": "sysref",
}
LABEL_CLEARANCE = 14  # labels across a part closer than this would meet
# Text is not measured (no browser): an average character width, generous
# enough that a shortened label still fits.
PORT_CHARACTER = 6.0  # px per character at 10.5 px
TITLE_CHARACTER = 9.0  # px per character at 13 px, bold (capitals)
SUBTITLE_CHARACTER = 6.2  # px per character at 10.5 px
INTERFACE_CHARACTER = 5.2  # px per character at 9 px


@dataclass
class End:
    """A wire's end where HA 2 puts it: x, y and the way the port faces."""

    x: float
    y: float
    side: str


@dataclass
class Wire:
    first: End
    second: End
    bind: bool


@dataclass
class SheetSvg:
    """The drawing and what could not be drawn."""

    svg: str
    problems: list[str] = field(default_factory=list)


def draw_sheet(search_path, sheet: str) -> SheetSvg:
    """The sheet of part def `sheet`, as SVG."""
    model = _JsonModel(search_path)
    return SheetDrawing(model, sheet).drawing()


class SheetDrawing:
    """One sheet: its part def, its layout, and the geometry HA 2 derives."""

    def __init__(self, model: _JsonModel, sheet: str):
        self.model = model
        self.definition, file = model.get(sheet, "partDefs", sheet)
        self.layout = sheet_layout(file, sheet)
        self.problems: list[str] = []
        self.layouts: dict[Path, dict] = {}
        self.parts = self.placed_parts()
        self.columns = self.layout.get("columns", 1)
        self.column_x, self.edge_x = self.place_columns(self.gutter_widths())

    # ------------------------------------------------------------ the layout

    def placed_parts(self) -> dict[str, dict]:
        placed = {}
        for part in self.definition.get("parts", []):
            place = self.layout.get("parts", {}).get(part["name"])
            if place is None:
                self.problems.append(
                    f"{self.definition['name']}.{part['name']} has no place in "
                    "the layout (open the sheet in HA 2 to place it): left out"
                )
                continue
            placed[part["name"]] = part
        return placed

    def part_type(self, part: str) -> dict:
        definition, _ = self.model.get(
            self.parts[part]["type"], "partDefs", self.definition["name"]
        )
        return definition

    def port_place(self, part: str, port: str) -> dict:
        """The part usage's own place for a port, else its part def's, else
        HA 2's default (left, at the top)."""
        own = self.layout["parts"][part].get("ports", {})
        if port in own:
            return own[port]
        type_name = self.parts[part]["type"]
        _, file = self.model.get(type_name, "partDefs", self.definition["name"])
        default = {"side": "left", "offset": G["PMT"]}
        ports = self.layout_of(file).get("ports", {})
        return ports.get(unqualified(type_name), {}).get(port, default)

    def layout_of(self, model_file) -> dict:
        path = layout_file(model_file)
        if path not in self.layouts:
            self.layouts[path] = read_layout(path)
        return self.layouts[path]

    # ---------------------------------------------------------- the columns

    def place_columns(self, gutters: list[float]) -> tuple[list[float], dict]:
        """Each column's left x, and the edge bands' inner x (HA 2's build)."""
        x = G["LEFT"] + G["EDGE_W"]
        edge = {"left": x}
        columns = []
        for index in range(self.columns):
            x += gutters[index]
            columns.append(x)
            x += G["COMP_W"]
        edge["right"] = x + gutters[self.columns]
        return columns, edge

    def gutter_widths(self) -> list[float]:
        """Each gutter grows with the wires that cross it (HA 2's rule)."""
        minimum = [G["MIN_GUTTER"]] * (self.columns + 1)
        self.column_x, self.edge_x = self.place_columns(minimum)
        bounds = self.gutter_bounds(minimum)
        counts = [0] * (self.columns + 1)
        for wire in self.wires():
            low = min(wire.first.x, wire.second.x)
            high = max(wire.first.x, wire.second.x)
            for index, (left, right) in enumerate(bounds):
                counts[index] += high > left and low < right
        return [gutter_width(count) for count in counts]

    def gutter_bounds(self, gutters: list[float]) -> list[tuple[float, float]]:
        lefts = [self.edge_x["left"]]
        lefts += [x + G["COMP_W"] for x in self.column_x]
        return [(left, left + width) for left, width in zip(lefts, gutters)]

    # ------------------------------------------------------------ the wires

    def wires(self) -> list[Wire]:
        wires = []
        for kind in ("connections", "bindings"):
            for connection in self.definition.get(kind, []):
                wire = self.wire(connection["ends"], kind == "bindings")
                if wire:
                    wires.append(wire)
        return wires

    def wire(self, ends: list[str], bind: bool) -> Wire | None:
        if self.global_net(ends):
            return None
        first, second = (self.end(reference) for reference in ends)
        if first is None or second is None:
            return None
        return Wire(first, second, bind)

    def end(self, reference: str) -> End | None:
        part, _, port = reference.partition(".")
        if not port:
            return self.edge_end(part)
        if part not in self.parts:
            return None
        place = self.port_place(part, port)
        column = self.column_x[self.layout["parts"][part]["col"]]
        x = column if place["side"] == "left" else column + G["COMP_W"]
        y = self.layout["parts"][part]["y"] + place["offset"]
        return End(x, y, place["side"])

    def edge_end(self, port: str) -> End | None:
        place = self.layout.get("edge", {}).get(port)
        if place is None:
            return None
        faces = "right" if place["side"] == "left" else "left"
        return End(self.edge_x[place["side"]], place["y"], faces)

    def global_net(self, ends: list[str]) -> bool:
        """A clock, reset or SYSREF wire: HA 2 shows it as a net, not a line."""
        categories = {GLOBAL_TYPES.get(self.port_type(end)) for end in ends}
        return len(categories) == 1 and None not in categories

    def port_type(self, reference: str) -> str:
        part, _, port = reference.partition(".")
        owner = self.definition
        if port:
            if part not in self.parts:
                return ""
            owner = self.part_type(part)
        else:
            port = part
        return unqualified(port_usage(owner, port).get("type") or "")

    # ------------------------------------------------------------ the drawing

    def drawing(self) -> SheetSvg:
        shapes = [wire_path(wire) for wire in self.wires()]
        for part in self.parts:
            shapes += self.part_shapes(part)
        shapes += self.edge_shapes()
        return SheetSvg(svg_document(shapes, self.bounds()), self.problems)

    def bounds(self) -> tuple[float, float, float, float]:
        """What is drawn, cropped: edge bands only when a port is on them."""
        edges = self.layout.get("edge", {})
        left = self.edge_x["left"] - G["EDGE_W"] if edges else min(self.column_x)
        right = (
            self.edge_x["right"] + G["EDGE_W"]
            if edges
            else (max(self.column_x) + G["COMP_W"])
        )
        tops = [place["y"] for place in self.layout["parts"].values()]
        bottoms = [p["y"] + p["h"] for p in self.layout["parts"].values()]
        tops += [place["y"] - G["PORT_H"] for place in edges.values()]
        bottoms += [place["y"] + G["PORT_H"] for place in edges.values()]
        return (left - 20, min(tops or [0]) - 20, right + 20, max(bottoms or [0]) + 20)

    def part_shapes(self, part: str) -> list[str]:
        place = self.layout["parts"][part]
        definition = self.part_type(part)
        x, y = self.column_x[place["col"]], place["y"]
        shapes = [box(x, y, place["h"], self.kind_color(definition))]
        shapes += part_titles(x, y, part, definition["name"])
        across = self.port_heights(part, definition)
        for port in definition.get("ports", []):
            shapes += self.port_shapes(part, port, across)
        return shapes

    def port_heights(self, part: str, definition: dict) -> dict[str, list[float]]:
        heights: dict[str, list[float]] = {"left": [], "right": []}
        for port in definition.get("ports", []):
            place = self.port_place(part, port["name"])
            heights[place["side"]].append(place["offset"])
        return heights

    def port_shapes(self, part: str, port: dict, across: dict) -> list[str]:
        place = self.port_place(part, port["name"])
        column = self.column_x[self.layout["parts"][part]["col"]]
        y = self.layout["parts"][part]["y"] + place["offset"]
        other = "left" if place["side"] == "right" else "right"
        crowded = any(abs(place["offset"] - h) < LABEL_CLEARANCE for h in across[other])
        room = (G["COMP_W"] - 20) / 2 if crowded else G["COMP_W"] - 14
        label = fitted(port_label(port, crowded), room, PORT_CHARACTER)
        return part_port(column, y, place["side"], label, bool(port.get("type")))

    def edge_shapes(self) -> list[str]:
        shapes = []
        for port in self.definition.get("ports", []):
            place = self.layout.get("edge", {}).get(port["name"])
            if place:
                x = self.edge_x[place["side"]]
                room = G["EDGE_W"] - G["PORT_W"] - 8
                name = fitted(port["name"], room, PORT_CHARACTER)
                interface = fitted(interface_of(port), room, INTERFACE_CHARACTER)
                shapes += edge_port(x, place["y"], place["side"], name, interface)
        return shapes

    def kind_color(self, definition: dict) -> str:
        return kind_color(self.model, definition)


def kind_color(model: _JsonModel, definition: dict) -> str:
    """A part def's colour: its kind's, as HA 2 draws it."""
    return KIND_COLORS.get(kind_of(model, definition, set()), NO_KIND_COLOR)


def kind_of(model: _JsonModel, definition: dict, seen: set[str]) -> str | None:
    """The kind a part def specializes, directly or not (HA 2's kindOf)."""
    for general in definition.get("specializes", []):
        name = unqualified(general)
        if name in KIND_COLORS:
            return name
        if name in seen:
            continue
        seen.add(name)
        entry = model.defs.entry(name, kinds=("partDefs",))
        if entry is not None:
            found = kind_of(model, entry.definition, seen)
            if found:
                return found
    return None


# ------------------------------------------------------------------ files


def sheet_layout(model_file, sheet: str) -> dict:
    layout = read_layout(layout_file(model_file)).get("sheets", {}).get(sheet)
    if layout is None:
        raise ModelError(
            f"{sheet} has no layout yet: open its sheet in HA 2 and arrange it"
        )
    return layout


def read_layout(path: Path) -> dict:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def port_usage(definition: dict, name: str) -> dict:
    for port in definition.get("ports", []):
        if port["name"] == name:
            return port
    return {}


def gutter_width(wires: int) -> float:
    return min(G["MAX_GUTTER"], G["MIN_GUTTER"] + wires * G["GUTTER_PER_WIRE"])


# ------------------------------------------------------------------ shapes


def number(value: float) -> str:
    """A coordinate, the same text every run (no float noise)."""
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


def wire_path(wire: Wire) -> str:
    """HA 2's wirePath: straight when level, else one turn."""
    left, right = sorted((wire.first, wire.second), key=lambda end: end.x)
    if abs(left.y - right.y) < 0.5:
        path = f"M{number(left.x)},{number(left.y)} H{number(right.x)}"
    else:
        turn = turn_point(left, right)
        path = (
            f"M{number(left.x)},{number(left.y)} H{number(turn)} "
            f"V{number(right.y)} H{number(right.x)}"
        )
    color = BIND_COLOR if wire.bind else WIRE_COLOR
    dashes = ' stroke-dasharray="5 3"' if wire.bind else ""
    return (
        f'<path d="{path}" fill="none" stroke="{color}" '
        f'stroke-width="1.6"{dashes}/>'
    )


def turn_point(left: End, right: End) -> float:
    """Just in front of a port that faces the wire, else halfway."""
    if right.side == "left":
        return right.x - G["TURN_OFFSET"]
    if left.side == "right":
        return left.x + G["TURN_OFFSET"]
    return (left.x + right.x) / 2


def box(x: float, y: float, height: float, color: str) -> str:
    return (
        f'<rect x="{number(x)}" y="{number(y)}" width="{G["COMP_W"]}" '
        f'height="{number(height)}" rx="4" fill="{color}" stroke="#00000033"/>'
    )


def part_titles(x: float, y: float, part: str, definition: str) -> list[str]:
    """The part's name; its part def's name under it when they differ."""
    centre = number(x + G["COMP_W"] / 2)
    room = G["COMP_W"] - 12
    title = fitted(part, room, TITLE_CHARACTER)
    titles = [
        f'<text x="{centre}" y="{number(y + 20)}" text-anchor="middle" '
        f'font-size="13" font-weight="600" fill="#ffffff">{escape(title)}</text>'
    ]
    if definition != part:
        subtitle = fitted(definition, room, SUBTITLE_CHARACTER)
        titles.append(
            f'<text x="{centre}" y="{number(y + 35)}" text-anchor="middle" '
            f'font-size="10.5" fill="#ffffffcc">{escape(subtitle)}</text>'
        )
    return titles


def fitted(text: str, room: float, character: float) -> str:
    """`text`, shortened with "…" to about `room` px (HA 2 shortens too)."""
    most = max(1, int(room // character))
    if len(text) <= most:
        return text
    return text[: most - 1] + "…"


def port_label(port: dict, crowded: bool) -> str:
    """name · Interface; the name alone when crowded or with no interface."""
    interface = interface_of(port)
    if interface and not crowded:
        return f"{port['name']} · {interface}"
    return port["name"]


def part_port(column: float, y: float, side: str, label: str, typed: bool) -> list:
    """A port on a part: a square outside the box, its label inside."""
    right = side == "right"
    x = column + G["COMP_W"] if right else column - G["PORT_W"]
    text_x = column + G["COMP_W"] - 6 if right else column + 6
    anchor = "end" if right else "start"
    return [
        port_square(x, y, typed),
        f'<text x="{number(text_x)}" y="{number(y + 4)}" text-anchor="{anchor}" '
        f'font-size="10.5" fill="#ffffff">{escape(label)}</text>',
    ]


def interface_of(port: dict) -> str:
    return unqualified(port.get("type") or "")


def edge_port(x: float, y: float, side: str, name: str, interface: str) -> list:
    """One of the sheet's own ports: a square on its edge band, its name, and
    its interface under it in small grey (as HA 2 draws it)."""
    left = side == "left"
    square_x = x - G["PORT_W"] if left else x
    text_x = x - G["PORT_W"] - 4 if left else x + G["PORT_W"] + 4
    anchor = "end" if left else "start"
    band_x = x - G["EDGE_W"] if left else x
    return [
        f'<rect x="{number(band_x)}" y="{number(y - 10)}" width="{G["EDGE_W"]}" '
        f'height="24" fill="{EDGE_COLOR}"/>',
        port_square(square_x, y, typed=True),
        f'<text x="{number(text_x)}" y="{number(y + 2)}" text-anchor="{anchor}" '
        f'font-size="10.5" fill="#1f2328">{escape(name)}</text>',
        f'<text x="{number(text_x)}" y="{number(y + 11)}" text-anchor="{anchor}" '
        f'font-size="9" fill="#6b7280">{escape(interface)}</text>',
    ]


def port_square(x: float, y: float, typed: bool) -> str:
    fill = PORT_COLOR if typed else "#ffffff"
    return (
        f'<rect x="{number(x)}" y="{number(y - G["PORT_H"] / 2)}" '
        f'width="{G["PORT_W"]}" height="{G["PORT_H"]}" fill="{fill}" '
        f'stroke="{PORT_COLOR}"/>'
    )


def svg_document(shapes: list[str], bounds: tuple) -> str:
    left, top, right, bottom = bounds
    width, height = number(right - left), number(bottom - top)
    view = f"{number(left)} {number(top)} {width} {height}"
    head = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="{view}" '
        'font-family="Segoe UI, system-ui, Helvetica, Arial, sans-serif">'
    )
    background = (
        f'<rect x="{number(left)}" y="{number(top)}" width="{width}" '
        f'height="{height}" fill="#ffffff"/>'
    )
    body = "\n".join([background, *shapes])
    return f'<?xml version="1.0" encoding="UTF-8"?>\n{head}\n{body}\n</svg>\n'
