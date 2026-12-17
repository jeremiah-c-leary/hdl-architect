"""A scenario's sequence diagram, as HA 2 draws one built in the diagram
(editor/static/scenarioseq.js and scenarioframes.js; the user, 2026-12-15:
the SDD's 4.2 shows each scenario's sequence diagram, fully expanded).

The editor imports no generator (decided 2026-12-14), so this is a copy:
tests/ha2/sequenceagree.test.mjs checks that the scene (the lifelines in
order, the rows, the open frames) is HA 2's for the same scenario.

From the scenario's tree (core/scenario_tree.py, as GET /api/actions sends
it): a lifeline for each sheet port something comes in or goes out by and
for each part; each step a box where it first appears; an arrow per item;
a divider where a path starts again ("forwardWriteM0 starts") or a step
waits ("assertArmed waits: Assert on start"; not a looping step waiting
again for its next item, which is how a leaf ends); ◌
where an item arrives and nothing takes it yet, or nothing sends what a
step waits for: the reader sees the gap (the user, 2026-12-15).

Parts inside parts are drawn in frames ("A : SubsysA"): a frame is open
when a step is inside it (HA 2's view before anything is folded by hand),
so the diagram goes down the hierarchy as far as the steps do. The part
lifelines keep the order the user gave them in HA 2 (the layout file's
`sequences`), then the order each was first used.

Left out, being for clicking: the guidance line, ▾ on a frame's title and
the focus and drag handling. A closed frame keeps its "▸" (more inside).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from xml.sax.saxutils import escape

from hdl_architect.core.files import layout_file
from hdl_architect.core.model import _JsonModel
from hdl_architect.core.resources import part_def, unqualified
from hdl_architect.drawing.sheet import kind_color, number, read_layout, svg_document

# HA 2's SIZE (scenarioseq.js), less the guidance line.
LEFT, LANE_W, HEAD_H = 20, 170, 40
BOX_W, BOX_H, BOX_ROW = 150, 30, 40
MESSAGE_ROW, DIVIDER_ROW, SELF_LOOP = 28, 30, 24
OPEN_R, FRAME_H, FRAME_INSET = 7, 22, 4
UNPLACED = 100000  # past any list of placed siblings (scenarioframes.js)

# style.css
INK, MUTED, LINE, ACCENT = "#1d2430", "#6b7686", "#d8dde5", "#2f6fde"
ERR, WIRE, PANEL = "#c0392b", "#34495e", "#ffffff"
PORT_COLOR, STEP_EDGE = "#8a8f98", "#8795a8"


# ---------------------------------------------------------------- the scene


@dataclass
class Lane:
    id: str  # the part's path, or "@port" for the sheet's own port
    kind: str  # "in", "part" or "out"
    first: int  # when it was first used
    inside: int = 0  # steps hidden in it (a closed frame)


@dataclass
class Scene:
    """What is drawn: the lanes in order, the rows, the open frames."""

    lanes: list[Lane]
    rows: list[dict]
    frames: list[dict]


class SceneBuilder:
    """HA 2's authoredSceneOf, for a scenario with a tree."""

    def __init__(self, action: dict):
        self.action = action
        self.tree = action["tree"]
        self.lanes: dict[str, Lane] = {}
        self.rows: list[dict] = []
        self.boxed: set[str] = set()
        self.steps = {step["name"]: index for index, step in enumerate(action["steps"])}
        self.step_parts = [node["part"] for node in nodes_of(self.tree)]

    def build(self) -> None:
        for index, path in enumerate(self.tree["paths"]):
            self.add_path(path, index)
        for node in nodes_of(self.tree):
            if is_open_wait(node.get("wait")):
                self.add_wait(node)

    # ------------------------------------------------------------ lanes

    def use_lane(self, lane_id: str, kind: str) -> str:
        lane = self.lanes.get(lane_id)
        if lane is None:
            self.lanes[lane_id] = Lane(lane_id, kind, len(self.lanes))
        elif kind == "in":
            lane.kind = "in"  # a port both ways is drawn on the left
        return lane_id

    def sheet_lane(self, port: str, kind: str) -> str:
        return self.use_lane(f"@{port}", kind)

    def part_lane(self, part: str) -> str:
        return self.use_lane(shown_part(part, self.step_parts), "part")

    # ------------------------------------------------------------ paths

    def add_path(self, path: dict, index: int) -> None:
        node = path.get("node")
        if not node:
            return
        heading = path_heading(path, index)
        if heading:
            self.rows.append({"divider": heading})
        arrival = self.arrival_of(path)
        if arrival:
            self.rows.append({"message": arrival})
        self.add_node(node)

    def arrival_of(self, path: dict) -> dict | None:
        node = path["node"]
        if path.get("from") and node.get("accept"):
            return {
                "from": self.sheet_lane(path["from"], "in"),
                "to": self.part_lane(node["part"]),
                "label": node["accept"]["item"],
                "crossings": path.get("crossings") or [],
            }
        if path.get("awaits"):
            asked = {"node": node, "port": node["accept"]["port"]}
            return self.back_message(asked, path["awaits"])
        return None

    def back_message(self, asked: dict, back: dict) -> dict:
        """What a step waits for comes from a part nothing has picked an
        action for: the arrow from that part, ◌ where it starts."""
        node = asked["node"]
        start = self.part_lane(back["part"])
        crossings = [
            {**each, "inward": not each["inward"]} for each in back["crossings"]
        ]
        return {
            "from": start,
            "to": self.part_lane(node["part"]),
            "label": back["item"],
            "back": {**back, "step": node["step"], "waitPort": asked["port"]},
            "closedFrame": None if start == back["part"] else start,
            "crossings": crossings,
        }

    def add_node(self, node: dict) -> None:
        self.add_box(node)
        for branch in node["branches"]:
            self.add_branch(node, branch)

    def add_box(self, node: dict) -> None:
        if node["step"] in self.boxed:
            return
        self.boxed.add(node["step"])
        lane = self.part_lane(node["part"])
        if lane != node["part"]:
            self.lanes[lane].inside += 1  # in a closed frame: not drawn
            return
        index = self.steps.get(node["step"])
        step_number = "" if index is None else index + 1
        self.rows.append({"box": {"node": node, "lane": lane, "number": step_number}})

    def add_branch(self, node: dict, branch: dict) -> None:
        start = self.part_lane(node["part"])
        target = self.branch_target(branch)
        if not (target == start and start != node["part"]):
            base = branch_message(node, branch, start, target)
            for item in branch["items"]:
                self.rows.append({"message": {**base, "label": item}})
        for following in branch["next"]:
            self.add_node(following)

    def branch_target(self, branch: dict) -> str | None:
        if branch["state"] == "ends":
            return self.sheet_lane(branch["to"], "out")
        if branch["state"] == "unwired":
            return None
        if branch["next"]:
            return self.part_lane(branch["next"][0]["part"])
        return self.part_lane(branch["at"]["part"])

    def add_wait(self, node: dict) -> None:
        self.rows.append({"divider": wait_text(node)})
        back = node["wait"].get("traceBack")
        if back:
            asked = {"node": node, "port": node["wait"]["port"]}
            self.rows.append({"message": self.back_message(asked, back)})

    # ------------------------------------------------------------ order

    def ordered_lanes(self, placed: dict) -> list[Lane]:
        """What comes in, the parts (each frame's together), what goes out."""

        def of_kind(kind: str) -> list[Lane]:
            found = [lane for lane in self.lanes.values() if lane.kind == kind]
            return sorted(found, key=lambda lane: lane.first)

        parts = framed_order(of_kind("part"), placed)
        return of_kind("in") + parts + of_kind("out")


def branch_message(node: dict, branch: dict, start: str, target: str | None) -> dict:
    is_open = branch["state"] == "open"
    open_at = branch["at"] if is_open else None
    return {
        "from": start,
        "to": target or start,
        "open": open_at,
        "closedFrame": closed_frame_at(target, open_at),
        "unwired": target is None,
        "crossings": branch.get("crossings") or [],
        "fromEnd": f"{node['part']}.{branch['port']}",
    }


def closed_frame_at(lane: str | None, open_at: dict | None) -> str | None:
    """An open arrival drawn at a closed frame's lifeline: that frame."""
    if not open_at or lane == open_at["part"]:
        return None
    return lane


def path_heading(path: dict, index: int) -> str | None:
    """The divider over a path: what its step waits for there; none for the
    first."""
    node = path["node"]
    if path.get("after"):
        after = path["after"]
        return (
            f"⚠ {node['step']} follows {after}, but nothing {after} sends " "reaches it"
        )
    if path.get("continues"):
        accept = node["accept"]
        return f"{node['step']} waits: {accept['item']} on {accept['port']}"
    if index == 0:
        return None
    return f"{node['step']} starts"


def is_open_wait(wait: dict | None) -> bool:
    """A wait the scenario stops at. Not one a looping step goes back to
    when it is done ("again"): that is how a leaf ends, nothing to do (the
    user, 2026-12-16: five such dashed lines "shouldn't be there")."""
    return bool(wait) and not wait.get("continued") and not wait.get("again")


def wait_text(node: dict) -> str:
    wait = node["wait"]
    again = " again (it repeats)" if wait.get("again") else ""
    return f"{node['step']} waits: {wait['item']} on {wait['port']}{again}"


def nodes_of(tree: dict) -> list[dict]:
    """Every node, depth first, path by path."""
    nodes: list[dict] = []

    def visit(node: dict) -> None:
        nodes.append(node)
        for branch in node["branches"]:
            for following in branch["next"]:
                visit(following)

    for path in tree["paths"]:
        if path.get("node"):
            visit(path["node"])
    return nodes


# ---------------------------------------------------------------- frames


def frames_around(path: str) -> list[str]:
    """ "A.B.DAC_SPI" -> ["A", "A.B"]: the frames a part is inside."""
    names = path.split(".")
    return [".".join(names[:length]) for length in range(1, len(names))]


def is_frame_open(frame: str, step_parts: list[str]) -> bool:
    """Open when a step is inside it (nothing is folded by hand here)."""
    return any(part.startswith(f"{frame}.") for part in step_parts)


def shown_part(path: str, step_parts: list[str]) -> str:
    """The outermost closed frame around the part, else the part."""
    for frame in frames_around(path):
        if not is_frame_open(frame, step_parts):
            return frame
    return path


def framed_order(part_lanes: list[Lane], placed: dict) -> list[Lane]:
    """Each frame's parts side by side, outermost first; within the sheet
    and each frame, the user's order (`placed`), then by first use."""
    rank: dict[str, int] = {}
    for lane in part_lanes:
        for prefix in [*frames_around(lane.id), lane.id]:
            rank.setdefault(prefix, len(rank))

    def placed_rank(prefix: str) -> int:
        owner, _, own = prefix.rpartition(".")
        names = placed.get(owner, [])
        if own in names:
            return names.index(own)
        return UNPLACED + rank[prefix]

    def key(lane: Lane) -> list[int]:
        return [placed_rank(prefix) for prefix in [*frames_around(lane.id), lane.id]]

    return sorted(part_lanes, key=key)


def open_frames_over(lanes: list[Lane], step_parts: list[str]) -> list[dict]:
    """{frame, depth, from, to}: the first and last column of its lanes."""
    frames: dict[str, dict] = {}
    for column, lane in enumerate(lanes):
        if lane.kind != "part":
            continue
        for frame in frames_around(lane.id):
            if not is_frame_open(frame, step_parts):
                continue
            if frame in frames:
                frames[frame]["to"] = column
            else:
                depth = len(frame.split("."))
                frames[frame] = {
                    "frame": frame,
                    "depth": depth,
                    "from": column,
                    "to": column,
                }
    return list(frames.values())


def scene_of(action: dict, placed: dict) -> Scene:
    """The scene HA 2 draws for a scenario with a tree."""
    builder = SceneBuilder(action)
    builder.build()
    lanes = builder.ordered_lanes(placed)
    frames = open_frames_over(lanes, builder.step_parts)
    return Scene(lanes, builder.rows, frames)


def placed_order(model: _JsonModel, sheet: str, action_name: str) -> dict:
    """The lane order the user gave in HA 2: {owner: [names]}, "" for the
    sheet (the layout file's sheets.<sheet>.sequences.<action>)."""
    _, model_file = model.get(sheet, "partDefs", sheet)
    layout = read_layout(layout_file(model_file))
    sheet_layout = layout.get("sheets", {}).get(sheet, {})
    return sheet_layout.get("sequences", {}).get(action_name, {})


# ---------------------------------------------------------------- the drawing


@dataclass
class Canvas:
    model: _JsonModel
    sheet: str
    scene: Scene
    column: dict[str, int]
    head_top: float
    top: float
    height: float
    width: float
    shapes: list[str] = field(default_factory=list)


def sequence_svg(model: _JsonModel, sheet: str, action: dict) -> str:
    """The scenario `action` (as GET /api/actions sends it) as SVG."""
    scene = scene_of(action, placed_order(model, sheet, action["name"]))
    deepest = max([frame["depth"] for frame in scene.frames], default=0)
    head_top = LEFT + deepest * FRAME_H
    top = head_top + HEAD_H + 12
    height = top + sum(row_height(row) for row in scene.rows) + LEFT
    width = LEFT * 2 + max(len(scene.lanes), 1) * LANE_W
    column = {lane.id: index for index, lane in enumerate(scene.lanes)}
    canvas = Canvas(model, sheet, scene, column, head_top, top, height, width)
    canvas.shapes.append(arrow_heads())
    for frame in scene.frames:
        draw_frame(canvas, frame)
    for lane in scene.lanes:
        draw_lifeline(canvas, lane)
    draw_rows(canvas)
    return svg_document(canvas.shapes, (0, 0, width, height))


def row_height(row: dict) -> int:
    if "box" in row:
        return BOX_ROW
    if "divider" in row:
        return DIVIDER_ROW
    return MESSAGE_ROW


def lane_x(canvas: Canvas, lane_id: str) -> float:
    return LEFT + canvas.column[lane_id] * LANE_W + LANE_W / 2


@dataclass
class Font:
    """How a text is drawn (style.css: 11 px, centred, ink by default)."""

    size: int = 11
    anchor: str = "middle"
    fill: str = INK
    extra: str = ""  # any other attributes, with a leading space


def text(x: float, y: float, content: str, font: Font = Font()) -> str:
    return (
        f'<text x="{number(x)}" y="{number(y)}" font-size="{font.size}" '
        f'text-anchor="{font.anchor}" fill="{font.fill}"{font.extra}>'
        f"{escape(content)}</text>"
    )


def arrow_heads() -> str:
    heads = []
    for name, color in (("seq-head", WIRE), ("seq-head-missing", ERR)):
        heads.append(
            f'<marker id="{name}" viewBox="0 0 10 10" refX="10" refY="5" '
            'markerWidth="7" markerHeight="7" orient="auto">'
            f'<path d="M0,0 L10,5 L0,10 z" fill="{color}"/></marker>'
        )
    return f"<defs>{''.join(heads)}</defs>"


def part_def_at(model: _JsonModel, sheet: str, path: str) -> str:
    """The part def of a part, through its path from the sheet."""
    definition = part_def(model, sheet)
    name = ""
    for own in path.split("."):
        part = next((p for p in definition.get("parts", []) if p["name"] == own), None)
        if part is None:
            return ""
        name = unqualified(part["type"])
        definition = part_def(model, part["type"])
    return name


def is_frame(canvas: Canvas, path: str) -> bool:
    name = part_def_at(canvas.model, canvas.sheet, path)
    return bool(name) and bool(part_def(canvas.model, name).get("parts"))


def part_color(canvas: Canvas, path: str) -> str:
    name = part_def_at(canvas.model, canvas.sheet, path)
    if not name:
        return PORT_COLOR
    return kind_color(canvas.model, part_def(canvas.model, name))


# ---------------------------------------------------------------- frames, lifelines


def frame_edges(frame: dict) -> tuple[float, float]:
    inset = frame["depth"] * FRAME_INSET
    left = LEFT + frame["from"] * LANE_W + inset
    right = LEFT + (frame["to"] + 1) * LANE_W - inset
    return left, right


def draw_frame(canvas: Canvas, frame: dict) -> None:
    """A box around the frame's lifelines, titled "A : SubsysA"."""
    left, right = frame_edges(frame)
    top = LEFT + (frame["depth"] - 1) * FRAME_H
    bottom = canvas.height - 4 - frame["depth"] * FRAME_INSET
    canvas.shapes.append(
        f'<rect x="{number(left)}" y="{number(top)}" '
        f'width="{number(right - left)}" height="{number(bottom - top)}" '
        f'fill="{MUTED}" fill-opacity="0.06" stroke="{MUTED}" stroke-width="1"/>'
    )
    own = frame["frame"].split(".")[-1]
    title = f"{own} : {part_def_at(canvas.model, canvas.sheet, frame['frame'])}"
    bold = Font(anchor="start", extra=' font-weight="600"')
    canvas.shapes.append(text(left + 8, top + 15, title, bold))


def draw_lifeline(canvas: Canvas, lane: Lane) -> None:
    """Its heading (edged in its kind's colour), a dashed line down."""
    x, top = lane_x(canvas, lane.id), canvas.head_top
    color = PORT_COLOR if lane.kind != "part" else part_color(canvas, lane.id)
    dashed = ' stroke-dasharray="3 3"' if lane.kind != "part" else ""
    canvas.shapes.append(
        f'<rect x="{number(x - BOX_W / 2)}" y="{number(top)}" width="{BOX_W}" '
        f'height="{HEAD_H - 6}" fill="{color}" fill-opacity="0.14" '
        f'stroke="{color}"{dashed}/>'
    )
    bold = Font(extra=' font-weight="600"')
    canvas.shapes.append(text(x, top + 14, lane_name(canvas, lane), bold))
    canvas.shapes.append(text(x, top + 28, lane_def(canvas, lane), Font(fill=MUTED)))
    canvas.shapes.append(
        f'<line x1="{number(x)}" y1="{number(top + HEAD_H)}" x2="{number(x)}" '
        f'y2="{number(canvas.height)}" stroke="{LINE}" stroke-dasharray="4 4"/>'
    )


def lane_name(canvas: Canvas, lane: Lane) -> str:
    if lane.kind != "part":
        return lane.id[1:]
    name = lane.id.split(".")[-1]
    return f"{name} ▸" if is_frame(canvas, lane.id) else name


def lane_def(canvas: Canvas, lane: Lane) -> str:
    if lane.kind != "part":
        return f"port of {canvas.sheet}"
    name = part_def_at(canvas.model, canvas.sheet, lane.id)
    if not lane.inside:
        return name
    steps = "1 step" if lane.inside == 1 else f"{lane.inside} steps"
    return f"{name} · {steps} inside"


# ---------------------------------------------------------------- rows


def draw_rows(canvas: Canvas) -> None:
    y = canvas.top
    for row in canvas.scene.rows:
        if "box" in row:
            draw_box(canvas, row["box"], y)
        elif "divider" in row:
            draw_divider(canvas, row["divider"], y)
        else:
            draw_message(canvas, row["message"], y)
        y += row_height(row)


def draw_box(canvas: Canvas, box: dict, y: float) -> None:
    """A step: a box on its part's lifeline, "1 name" over its action def."""
    x, node = lane_x(canvas, box["lane"]), box["node"]
    canvas.shapes.append(
        f'<rect x="{number(x - BOX_W / 2)}" y="{number(y)}" width="{BOX_W}" '
        f'height="{BOX_H}" fill="{part_color(canvas, node["part"])}" '
        f'stroke="{STEP_EDGE}"/>'
    )
    name = trunc(f"{box['number']} {node['step']}", 22)
    detail = trunc(node["actionDef"], 26)
    white = Font(fill="#ffffff", extra=' font-weight="600"')
    canvas.shapes.append(text(x, y + 13, name, white))
    faint = Font(size=10, fill="#ffffff", extra=' fill-opacity="0.85"')
    canvas.shapes.append(text(x, y + 25, detail, faint))


def trunc(content: str, limit: int) -> str:
    return content if len(content) <= limit else content[: limit - 1] + "…"


def draw_divider(canvas: Canvas, content: str, y: float) -> None:
    """A dotted line across the lifelines, and what it says."""
    line_y = y + DIVIDER_ROW / 2
    canvas.shapes.append(
        f'<line x1="{LEFT}" y1="{number(line_y)}" x2="{number(canvas.width - LEFT)}" '
        f'y2="{number(line_y)}" stroke="{MUTED}" stroke-width="3" '
        'stroke-dasharray="1 3"/>'
    )
    extra = (
        f' font-style="italic" paint-order="stroke" stroke="{PANEL}" stroke-width="6"'
    )
    italic = Font(anchor="start", fill=MUTED, extra=extra)
    canvas.shapes.append(text(LEFT + 12, line_y + 4, content, italic))


def draw_message(canvas: Canvas, message: dict, y: float) -> None:
    """An item: an arrow between lifelines; ◌ where nothing takes it yet,
    or nothing sends it yet."""
    line_y = y + MESSAGE_ROW - 8
    start, end = lane_x(canvas, message["from"]), lane_x(canvas, message["to"])
    color, head = (
        (ERR, "seq-head-missing") if message.get("unwired") else (WIRE, "seq-head")
    )
    dash = ' stroke-dasharray="6 4"' if message.get("unwired") else ""
    path = arrow_path(
        arrow_start(start, end, message), arrow_end(start, end, message), line_y
    )
    canvas.shapes.append(
        f'<path d="{path}" fill="none" stroke="{color}" stroke-width="1.6"{dash} '
        f'marker-end="url(#{head})"/>'
    )
    edges = crossed_edges(canvas, message, start, end)
    label = message["label"]
    if message.get("unwired"):
        label = f"{label}  ⚠ no wire"
    font = Font(fill=ERR) if message.get("unwired") else Font()
    canvas.shapes.append(text(label_x(start, end, edges), line_y - 5, label, font))
    for edge in edges:
        draw_crossing(canvas, edge, start <= end, line_y)
    if message.get("open"):
        draw_open(canvas, end, line_y)
    if message.get("back"):
        draw_open(canvas, start, line_y)


def arrow_start(start: float, end: float, message: dict) -> float:
    if not message.get("back"):
        return start
    return start + OPEN_R + 2 if end > start else start - OPEN_R - 2


def arrow_end(start: float, end: float, message: dict) -> float:
    if not message.get("open"):
        return end
    return end - OPEN_R - 2 if end > start else end + OPEN_R + 2


def arrow_path(start: float, end: float, y: float) -> str:
    if start != end:
        return f"M{number(start)},{number(y)} H{number(end)}"
    out = start + SELF_LOOP
    return (
        f"M{number(start)},{number(y - 8)} H{number(out)} V{number(y)} H{number(start)}"
    )


def label_x(start: float, end: float, edges: list[dict]) -> float:
    if start == end:
        return start + SELF_LOOP + 40
    if edges:
        return (start + edges[0]["x"]) / 2
    return (start + end) / 2


def crossed_edges(
    canvas: Canvas, message: dict, start: float, end: float
) -> list[dict]:
    """The open frames' edges the arrow crosses: {x, port}."""
    edges = []
    rightward = end >= start
    for crossing in message.get("crossings") or []:
        frame = next(
            (f for f in canvas.scene.frames if f["frame"] == crossing["frame"]), None
        )
        if frame is None:
            continue
        left, right = frame_edges(frame)
        x = left if crossing["inward"] == rightward else right
        edges.append({"x": x, "port": crossing["port"]})
    return edges


def draw_crossing(canvas: Canvas, edge: dict, rightward: bool, y: float) -> None:
    """A dot on the frame's edge, the boundary port's name just past it."""
    canvas.shapes.append(
        f'<circle cx="{number(edge["x"])}" cy="{number(y)}" r="3" fill="{MUTED}"/>'
    )
    x = edge["x"] + 5 if rightward else edge["x"] - 5
    anchor = "start" if rightward else "end"
    small = Font(size=9, anchor=anchor, fill=MUTED)
    canvas.shapes.append(text(x, y - 5, edge["port"], small))


def draw_open(canvas: Canvas, x: float, y: float) -> None:
    """◌: the gap the reader should see."""
    canvas.shapes.append(
        f'<circle cx="{number(x)}" cy="{number(y)}" r="{OPEN_R}" fill="{PANEL}" '
        f'stroke="{ACCENT}" stroke-width="2" stroke-dasharray="2 2"/>'
    )


# ---------------------------------------------------------------- gaps


def gaps_of(scene: Scene) -> list[str]:
    """What the scenario still leaves open, for the SDD's warnings."""
    found = []
    for row in scene.rows:
        message = row.get("message")
        if message and message.get("open"):
            at = message["open"]["part"]
            found.append(f"nothing takes {message['label']} at {at} yet")
        if message and message.get("back"):
            back = message["back"]
            found.append(f"nothing sends {back['item']} from {back['part']} yet")
        if message and message.get("unwired"):
            found.append(f"{message['label']} from {message['fromEnd']} has no wire")
        divider = row.get("divider", "")
        if divider.startswith("⚠ "):
            found.append(divider[2:])
    return found
