"""Define Clocks, Define Resets and Clock Domain Crossing. HA 2 shows the
same checks live as you edit (its problem line, the [Port usages] tab, the
CDC window): tests/ha2/processagree.test.mjs checks both find the same."""

from __future__ import annotations

from hdl_architect.core.addresses import has_registers
from hdl_architect.core.cdc import (
    TO_REVIEW,
    group_of,
    is_excluded,
    port_id,
    port_named,
)
from hdl_architect.core.clock_nets import Place
from hdl_architect.core.model import literal_name
from hdl_architect.core.ops import GLOBAL, short
from hdl_architect.core.process.design import Design
from hdl_architect.core.process.rules import Checked, Finding, counted, rule
from hdl_architect.core.resources import part_def, part_generals
from hdl_architect.core.synchronous_ops import is_asynchronous, synchronous_to

CDC_WINDOW = "HA 2's [CDC] window"


@rule(
    id="reset_002",
    title="Every reset has a reset style",
    step="define-resets",
    checks="every reset input of a leaf part (the logic that uses the reset) "
    "for its reset style: synchronous or asynchronous. Pins, reset outputs "
    "and subsystems have none: the leaves they feed decide.",
    why="the scaffold's skeletons and the SDD's reset table need it, and "
    "the CDC review reads it.",
    fix="the leaf's part def window, [Port usages] tab, Reset style, or "
    "`ha op set_port_properties def=DEF port=PORT "
    "settings='{\"synchronous\": false}'` (true: synchronous).",
    go="part-def/ports",
)
def resets_have_a_style(design: Design) -> Checked:
    """The user, 2026-12-20: "there could be a mix of asynchronous and
    synchronous resets depending on the leaves" -- so the style is each
    leaf's, where the reset is used, not where it starts."""
    inputs = leaf_reset_inputs(design)
    found = [
        Finding(
            f"{owner}.{port_id(port)}",
            "no reset style yet",
            {"def": owner, "port": port_id(port)},
        )
        for owner, port in inputs
        if not isinstance(reset_style_of(design, port), bool)
    ]
    return counted(found, len(inputs))


WRAPPED_KINDS = ("VendorIp", "UserIp")  # flow/ip_scaffold.is_wrapped


@rule(
    id="reset_003",
    title="Every register block's reset says its polarity",
    step="define-resets",
    checks="the reset input of each leaf part with registers of its own "
    "(a subordinate port on a memory-mapped bus; not a wrapped IP) for its "
    "polarity: active low or high.",
    why="`ha regs` gives PeakRDL the block's reset style from it, and never "
    "guesses one (the user, 2026-12-08: every reset port says its "
    "polarity); without it `ha regs` refuses the block.",
    fix="the leaf's part def window, [Port usages] tab, Active, or "
    "`ha op set_port_properties def=DEF port=PORT "
    'settings=\'{"active": {"expr": "ActiveLevel::high"}}\'` (or low).',
    go="part-def/ports",
)
def register_resets_say_their_polarity(design: Design) -> Checked:
    """Sensor hub trial C1, issue 7: `ha check` was green, then `ha regs`
    refused all five register blocks."""
    inputs = [
        (owner, port)
        for owner, port in leaf_reset_inputs(design)
        if is_register_block(design, owner)
    ]
    found = [
        Finding(
            f"{owner}.{port_id(port)}",
            "no polarity yet (active low or high)",
            {"def": owner, "port": port_id(port)},
        )
        for owner, port in inputs
        if literal_name(polarity_of(design, port)) not in ("low", "high")
    ]
    return counted(found, len(inputs))


@rule(
    id="reset_004",
    title="The resets on one reset tree have the same polarity",
    step="define-resets",
    checks="each reset tree (a reset of the design: an FPGA pin or a leaf's "
    "reset output, and every leaf reset input it reaches): the polarity "
    "its inputs set (the logic that uses a reset sets it), and its "
    "source's when the source sets one. Vendor IP and hard macros (the PS) "
    "count. A reset with no polarity set is left out (reset_003 asks a "
    "register block's). Different trees may differ.",
    why="one reset drives the tree: inputs that wait for opposite levels are "
    "held in reset while the others run, or the other way round.",
    fix="the leaf's part def window, [Port usages] tab, Active: the source's "
    "level (or the others'); or `ha op set_port_properties def=DEF "
    'port=PORT settings=\'{"active": {"expr": "ActiveLevel::low"}}\'`.',
    go="part-def/ports",
)
def reset_trees_share_one_polarity(design: Design) -> Checked:
    """The owner, 2026-12-27: "only the resets on a reset tree are the same
    polarity. So the reset going to the PS is its own tree"."""
    found, checked = [], 0
    nets = design.clock_nets
    for start in nets.starts("reset"):
        inputs = tree_inputs(design, nets, start.place)
        checked += len(inputs)
        found += tree_findings(start, inputs, level_of(design, start.usage))
    return counted(found, checked)


def tree_inputs(design: Design, nets, place: Place) -> list[tuple[str, str, str]]:
    """(part def, port, level) of each leaf reset input the tree reaches
    that sets a polarity, each part def's port once."""
    found = {}
    for sink in nets.feeds(place):
        part, port_name = sink.end.split(".", 1)
        owner = nets.part_type(sink.sheet, part)
        port = port_named(design.cdc.ports_of(owner), port_name) or {}
        level = level_of(design, port)
        if level:
            found[(owner, port_name)] = level
    return [(owner, port, level) for (owner, port), level in found.items()]


def level_of(design: Design, port: dict) -> str | None:
    level = literal_name(polarity_of(design, port))
    return level if level in ("low", "high") else None


def tree_findings(start, inputs: list, source_level: str | None) -> list[Finding]:
    """The inputs that differ from the source's level; with none set, those
    on the less common side (all of them on a tie)."""
    expected = source_level or common_level([level for _, _, level in inputs])
    return [
        Finding(
            f"{owner}.{port}",
            f"active {level}, on the reset tree of {start.place.path()} "
            f"({tree_side(source_level, expected)})",
            {"def": owner, "port": port},
        )
        for owner, port, level in inputs
        if expected and level != expected
    ]


def common_level(levels: list[str]) -> str | None:
    """The level more inputs have: None when they all agree, TIE when as
    many are low as high (then every input is found)."""
    low, high = levels.count("low"), levels.count("high")
    if not low or not high:
        return None
    if low == high:
        return TIE
    return "low" if low > high else "high"


TIE = "tie"


def tree_side(source_level: str | None, expected: str) -> str:
    if source_level:
        return f"its source is active {source_level}"
    if expected == TIE:
        return "as many of its inputs are active low as high"
    return f"its other inputs are active {expected}"


def is_register_block(design: Design, name: str) -> bool:
    definition = part_def(design.model, name)
    if is_wrapped(design, definition):
        return False
    return has_registers(design.model, definition)


def is_wrapped(design: Design, definition: dict) -> bool:
    generals = part_generals(design.model, definition)
    return any(kind in generals for kind in WRAPPED_KINDS)


def polarity_of(design: Design, port: dict):
    """The port's own `active`, else its port def's default."""
    values = port.get("redefines") or {}
    value = values.get("active")
    if value is None:
        value = design.cdc.parameter(port.get("type"), "active")[1]
    return value.get("expr") if isinstance(value, dict) else value


def leaf_reset_inputs(design: Design) -> list[tuple[str, dict]]:
    """Each leaf part def's reset inputs, each part def once, in the order
    the design's leaves come."""
    names = list(dict.fromkeys(name for _, name in design.cdc.leaves))
    return [
        (name, port)
        for name in names
        for port in design.cdc.ports_of(name)
        if is_reset_input(port)
    ]


def is_reset_input(port: dict) -> bool:
    known = GLOBAL.get(short(port.get("type")))
    if not known or known[0] != "reset":
        return False
    direction = known[1]
    if port.get("conjugated"):
        direction = "out" if direction == "in" else "in"
    return direction == "in"


def reset_style_of(design: Design, port: dict):
    """True (synchronous), False (asynchronous) or None (not set): the
    port's own value, else its port def's default."""
    values = port.get("redefines") or {}
    if "synchronous" in values:
        return values["synchronous"]
    return design.cdc.parameter(port.get("type"), "synchronous")[1]


@rule(
    id="cdc_005",
    title="A part taking clocks of different groups is a ClockDomainCrossing part",
    step="clock-domain-crossing",
    checks="each leaf part whose ports are synchronous to clocks of "
    "different clock groups.",
    why="such a part crosses clock domains itself: marking it says it was "
    "designed to, and the CDC review then trusts it.",
    fix="its part def window: make it specialize ClockDomainCrossing (or "
    "split it at the crossing); or `ha op set_clock_domain_crossing def=DEF "
    "crossing=true`.",
    go="part-def/partDef",
)
def crossing_parts_are_marked(design: Design) -> Checked:
    cdc = design.cdc
    found = [
        Finding(
            part["part"],
            f"takes clocks of different groups ({', '.join(part['clocks'])}) but "
            f"{part['def_name']} is not a ClockDomainCrossing part",
            {"def": part["def_name"]},
        )
        for part in cdc.unmarked_parts()
    ]
    leaves = {".".join(chain) for chain, _ in cdc.leaves}
    return counted(found, len(leaves))


# ---------------------------------------------------------------- nets


def unwired_ends(design: Design, categories: tuple[str, ...]) -> Checked:
    """Each sheet's clock (or reset) ends that are on no net: joined to no
    other end of their kind, and not a source (an input of the sheet, an
    output of a part) left feeding nothing, which is only worth a look."""
    nets = design.clock_nets
    checked, found = 0, []
    for sheet in design.sheets:
        for end in nets.global_ends(sheet):
            category, is_source = nets.info(sheet, end)
            if category not in categories:
                continue
            checked += 1
            alone = len(nets.net_of(Place((), sheet, end))) == 1
            if alone and not is_source:
                part, _, port = end.rpartition(".")
                target = {"sheet": sheet, "part": part, "port": port}
                found.append(Finding(f"{sheet}: {end}", "on no net", target))
    return counted(found, checked)


@rule(
    id="clock_001",
    title="Every clock and SYSREF port is on a net",
    step="define-clocks",
    checks="on each sheet, every clock and SYSREF input of a part (and "
    "every clock output of the sheet) for a wire to the net it is on.",
    why="a clock input on no net has no clock: nothing it does is timed.",
    fix="wire it on its sheet (click the port, then its source).",
    go="net-menu",
)
def clock_ports_are_on_a_net(design: Design) -> Checked:
    return unwired_ends(design, ("clock", "sysref"))


@rule(
    id="reset_001",
    title="Every reset port is on a net",
    step="define-resets",
    checks="on each sheet, every reset input of a part (and every reset "
    "output of the sheet) for a wire to the net it is on.",
    why="a reset input on no net never resets its part.",
    fix="wire it on its sheet (click the port, then its source).",
    go="net-menu",
)
def reset_ports_are_on_a_net(design: Design) -> Checked:
    return unwired_ends(design, ("reset",))


# ---------------------------------------------------------------- port clocks


@rule(
    id="clock_002",
    title="Every port says the clock it is synchronous to",
    step="define-clocks",
    checks="every port but a clock, reset or SYSREF (and one not in the "
    "HDL) for Synchronous to: one of its part def's clocks, or asynchronous.",
    why="the clocks of the ports are what the CDC review finds crossings " "from.",
    fix="the part def window's [Port usages] tab, Synchronous to.",
    go="part-def/ports",
)
def ports_name_their_clock(design: Design) -> Checked:
    checked, found = 0, []
    for definition in design.part_defs:
        clocks = clock_names(design, definition)
        for port in definition.get("ports", []):
            if design.cdc.category(port) or is_excluded(port):
                continue
            checked += 1
            problem = clock_problem(port, clocks)
            if problem:
                element = f"{definition['name']}.{port_id(port)}"
                target = {"def": definition["name"], "port": port_id(port)}
                found.append(Finding(element, problem, target))
    return counted(found, checked)


def clock_names(design: Design, definition: dict) -> set[str]:
    """The clocks its ports may name: its clock ports; for the FPGA, also
    every clock made inside it, by path."""
    own = {
        port_id(port)
        for port in definition.get("ports", [])
        if design.cdc.category(port) == "clock"
    }
    if definition["name"] != design.top:
        return own
    starts = design.clock_nets.starts("clock")
    return own | {start.place.path() for start in starts if not start.is_pin}


def clock_problem(port: dict, clocks: set[str]) -> str:
    if is_asynchronous(port):
        return ""
    clock = synchronous_to(port)
    if not clock:
        return "not synchronous to a clock yet"
    if clock not in clocks:
        return f"synchronous to {clock}, which is not a clock here"
    return ""


@rule(
    id="clock_003",
    title="Every SYSREF and synchronous reset input has its sampling clock",
    step="define-clocks",
    checks="every SYSREF port, and every leaf's reset input whose reset style "
    "is synchronous, for the clock that samples it.",
    why="a synchronous reset or a SYSREF means nothing without the clock "
    "it is timed by; the CDC review and the reset tree read it.",
    fix="the part def window's [Port usages] tab: Synchronous to (the clock "
    "that samples it), or for a reset, Reset style asynchronous; or click "
    "the port on its sheet: Sampled by…",
    go="part-def/ports",
)
def sampled_ports_name_their_clock(design: Design) -> Checked:
    ports = [
        (definition["name"], port)
        for definition in design.part_defs
        for port in definition.get("ports", [])
        if needs_pair(design, definition["name"], port)
    ]
    found = [
        Finding(f"{owner}.{port_id(port)}", unsampled(design, port), target)
        for owner, port in ports
        if not isinstance((port.get("redefines") or {}).get("clock_port"), str)
        for target in [{"def": owner, "port": port_id(port)}]
    ]
    return counted(found, len(ports))


def unsampled(design: Design, port: dict) -> str:
    """What is wrong, in the tab's words (the user, 2026-12-20: the Fix
    named a "Sampled by" column the tab does not have)."""
    if design.cdc.category(port) == "sysref":
        return "no sampling clock yet"
    return (
        "Reset style is synchronous but Synchronous to is (asynchronous): "
        "choose its clock, or make its Reset style asynchronous"
    )


def needs_pair(design: Design, owner: str, port: dict) -> bool:
    """A SYSREF always; a reset only as a leaf's input whose reset style is
    synchronous (HA 2's nets.js)."""
    cdc = design.cdc
    if not cdc.pairable(port):
        return False
    if cdc.category(port) == "sysref":
        return True
    if not cdc.is_leaf(owner) or not is_reset_input(port):
        return False
    return reset_style_of(design, port) is True


# ---------------------------------------------------------------- the CDC window


@rule(
    id="cdc_001",
    title="Every clock is in a clock group",
    step="clock-domain-crossing",
    checks="each clock of the FPGA (a pin, or a leaf's clock output) for "
    "the clock group it is in.",
    why="the groups say which clocks are synchronous to each other: a "
    "crossing is between groups.",
    fix=CDC_WINDOW + ", [Clock groups]; or `ha op add_clock_group` and "
    "`ha op set_clock_group`.",
    go="cdc/clockGroups",
)
def clocks_are_grouped(design: Design) -> Checked:
    rows = design.cdc.clock_rows()
    found = [
        Finding(row.path, "not in a clock group", {"name": row.path})
        for row in rows
        if not group_of(design.cdc.groups, row.path)
    ]
    return counted(found, len(rows))


@rule(
    id="cdc_002",
    title="Every clock group has a justification",
    step="clock-domain-crossing",
    checks="each clock group for its description: why its clocks are " "synchronous.",
    why="a group is a claim the clocks never cross: the review needs the " "reason.",
    fix=CDC_WINDOW + ", [Clock groups]: the group's justification; or "
    "`ha op set_clock_group_doc`.",
    go="cdc/clockGroups",
)
def groups_are_justified(design: Design) -> Checked:
    groups = design.cdc.groups
    found = [
        Finding(group.name, "no justification yet", {"name": group.name})
        for group in groups
        if not group.doc.strip()
    ]
    return counted(found, len(groups))


@rule(
    id="cdc_003",
    title="Every crossing is reviewed",
    step="clock-domain-crossing",
    checks="each clock domain crossing for a review that accepts it, with "
    "a justification.",
    why="each crossing is a place data can be lost or corrupted: someone "
    "must say why it is safe.",
    fix=CDC_WINDOW + ", [Crossings]: review it; or `ha op set_cdc_review "
    "def=TOP launch=LAUNCH capture=CAPTURE status=mitigated doc=WHY`.",
    go="cdc/crossings",
)
def crossings_are_reviewed(design: Design) -> Checked:
    crossings = design.crossings
    found = [
        Finding(crossing.key, problem, {"name": crossing.key})
        for crossing in crossings
        if (problem := review_problem(crossing))
    ]
    return counted(found, len(crossings))


def review_problem(crossing) -> str:
    if crossing.status == TO_REVIEW:
        return "not reviewed yet"
    if crossing.status == "needsFix":
        return "its review says it needs a fix"
    if not crossing.review_doc.strip():
        return "accepted without a justification"
    return ""


@rule(
    id="cdc_004",
    title="Every asynchronous port says how it copes",
    step="clock-domain-crossing",
    checks="each asynchronous port a crossing captures on (but a "
    "ClockDomainCrossing part's) for how its part copes: its mitigation.",
    why="an asynchronous input needs a synchronizer or a handshake; the "
    "review needs to know which.",
    fix="the part def window's [Port usages] tab: how it copes; or "
    "`ha op set_port_mitigation def=DEF port=PORT mitigation=synchronizer`.",
    go="part-def/ports",
)
def asynchronous_ports_cope(design: Design) -> Checked:
    cdc = design.cdc
    claims: dict[str, str] = {}
    for crossing in design.crossings:
        if cdc.is_crossing_part(crossing.capture.def_name):
            continue  # a ClockDomainCrossing part copes: that is what it is
        for claim in crossing.mitigations:
            if claim.short == "asynchronous port":
                port = claim.text.split(" is asynchronous", 1)[0]
                claims.setdefault(port, "does not say how it copes")
    found = [Finding(port, text, def_port(port)) for port, text in claims.items()]
    captured = {
        f"{crossing.capture.def_name}.{port_id(crossing.capture.port)}"
        for crossing in design.crossings
        if is_asynchronous(crossing.capture.port)
        and not cdc.is_crossing_part(crossing.capture.def_name)
    }
    return counted(found, len(captured | claims.keys()))


def def_port(text: str) -> dict:
    """ "Def.port" as a [Port usages] row."""
    owner, port = text.split(".", 1)
    return {"def": owner, "port": port}
