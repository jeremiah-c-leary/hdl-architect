"""Section 4's Clock groups and Clock domain crossings (the user,
2026-12-14: the clocks, then which are synchronous, then where the
crossings are and how each is mitigated).

Clock groups: a list, each group in bold with its justification (the
architect's own words, from the CDC window's [Clock groups] tab), its
clocks under it; a clock in no group last, under "Not in a clock group".

Clock domain crossings: the reader is the reviewer (no review status, no
counts). A crossing runs from the signal's source to the part that uses
it; a ClockDomainCrossing part on the way is its mitigation (the user:
"The sync exists because of a crossing, so we should show the crossing the
mitigation fixes"). Past such a part, its data outputs are followed to the
leaf inputs they reach; a reset synchronizer's reset output is named with
how many part usages it feeds (the Reset tree shows which). A table of
From and To, then one part per crossing titled by its paths (no IDs: gaps
in a numbering would puzzle the reader, and paths cannot drift).

The crossings themselves are core/cdc.py's, the rules of HA 2's CDC window.
"""

from __future__ import annotations

from dataclasses import dataclass

from hdl_architect.core.cdc import (
    Cdc,
    Claim,
    Clock,
    Crossing,
    End,
    group_problems,
    port_id,
)
from hdl_architect.core.model import ModelError, _JsonModel, _jport
from hdl_architect.core.ops import short
from hdl_architect.sdd.markdown import escaped

GROUPS_LEAD = (
    "A clock group is a set of clocks that are synchronous to each other: "
    "a signal may pass between clocks in one group without a synchronizer. "
    "Between two groups, or from an asynchronous signal, it is a clock "
    "domain crossing (the next part). Each group says why its clocks belong "
    "together."
)
CROSSINGS_LEAD = (
    "Each clock domain crossing runs from where a signal starts to the part "
    "usage that uses it, on another clock. The table lists them; the part "
    "for each crossing says how it is made safe, and why that is enough."
)
NO_GROUP = "Not in a clock group"
NO_JUSTIFICATION = "[no justification yet]"
CDC_WINDOW = "the CDC window's [Crossings] tab"
GROUPS_WINDOW = "the CDC window's [Clock groups] tab"


@dataclass
class Destination:
    """One end of a crossing, as the reader sees it: its path, a note (a
    reset's count) and its clock domain."""

    path: str
    clock: Clock
    note: str = ""

    def text(self) -> str:
        return f"{self.path} ({self.note})" if self.note else self.path


class CdcSections:
    """The two parts for the FPGA part def `top`, and the problems."""

    def __init__(self, model: _JsonModel, top: str):
        self.model = model
        self.cdc = Cdc(model, top)
        self.problems: list[str] = []

    def markdown(self) -> str:
        return "\n\n".join(self.groups_part() + self.crossings_part())

    # ---------------------------------------------------------- clock groups

    def groups_part(self) -> list[str]:
        rows = self.cdc.clock_rows()
        parts = ["## Clock domain crossing", "### Clock groups", GROUPS_LEAD]
        if not rows:
            return parts + ["No clocks in the model yet."]
        for group in self.cdc.groups:
            parts += self.group_lines(group, rows)
        alone = self.clocks_in_no_group(rows)
        if alone:
            parts += [f"**{NO_GROUP}**", bullets(alone)]
        return parts

    def group_lines(self, group, rows) -> list[str]:
        for problem in group_problems(group, rows):
            self.problems.append(
                f"4.1: clock group {group.name}: {problem} ({GROUPS_WINDOW})"
            )
        doc = " ".join(group.doc.split()) or NO_JUSTIFICATION
        lead = f"**{escaped(group.name)}**: {escaped(doc)}"
        return [lead, bullets(group.clocks) or "No clocks yet."]

    def clocks_in_no_group(self, rows) -> list[str]:
        grouped = {path for group in self.cdc.groups for path in group.clocks}
        alone = [row.path for row in rows if row.path not in grouped]
        for path in alone:
            self.problems.append(
                f"4.1: clock {path} is in no clock group ({GROUPS_WINDOW})"
            )
        return alone

    # ---------------------------------------------------------- crossings

    def crossings_part(self) -> list[str]:
        parts = ["### Crossings", CROSSINGS_LEAD]
        crossings = self.cdc.crossings()
        self.warn_unmarked()
        if not crossings:
            return parts + ["No clock domain crossings in the model."]
        rows = [(self.sources(each), self.destinations(each)) for each in crossings]
        parts.append(crossing_table(rows))
        for crossing, (sources, destinations) in zip(crossings, rows):
            parts += self.crossing_lines(crossing, sources, destinations)
        return parts

    def crossing_lines(self, crossing: Crossing, sources, destinations) -> list[str]:
        title = f"{paths_text(sources)} to {paths_text(destinations)}"
        lines = [
            item("From", sources),
            item("To", destinations),
            f"- Connection: {escaped(self.connection(crossing))}",
            f"- Mitigation: {escaped(self.mitigation(crossing, title))}",
            f"- Justification: {escaped(self.justification(crossing, title))}",
        ]
        return [f"#### {escaped(title)}", "\n".join(lines)]

    def sources(self, crossing: Crossing) -> list[Destination]:
        """Where the crossing starts: the launch; inside a CDC part, the
        ends that feed its inputs."""
        if crossing.inside and crossing.inside["feeds"]:
            return [end_destination(end) for end in crossing.inside["feeds"]]
        return [end_destination(crossing.launch)]

    def destinations(self, crossing: Crossing) -> list[Destination]:
        """Where it ends up: past a CDC part, what its outputs reach (a
        reset synchronizer: its reset output); else the capture."""
        if crossing.inside and crossing.inside["reads"]:
            return [end_destination(end) for end in crossing.inside["reads"]]
        if crossing.synchronized and crossing.synchronized["reads"]:
            clock = crossing.synchronized["clock"].clock
            reads = crossing.synchronized["reads"]
            return [Destination(end.path, clock) for end in reads]
        resets = self.reset_outputs(crossing.capture)
        return resets or [end_destination(crossing.capture)]

    def reset_outputs(self, capture: End) -> list[Destination]:
        """A reset synchronizer's reset outputs, each with how many part
        usages it feeds."""
        if capture.is_pin or self.cdc.category(capture.port) != "reset":
            return []
        if not self.cdc.synchronized_here(capture):
            return []
        found = []
        for port in self.cdc.ports_of(capture.def_name):
            path = ".".join(capture.chain + (port_id(port),))
            end = self.cdc.ends.get(path)
            if end and self.is_reset_output(end):
                found.append(self.reset_destination(end))
        return found

    def is_reset_output(self, end: End) -> bool:
        return self.cdc.category(end.port) == "reset" and self.cdc.drives(end)

    def reset_destination(self, end: End) -> Destination:
        count = len(self.reset_takers(end))
        noun = "part usage" if count == 1 else "part usages"
        note = f"{count} {noun}; see the Reset tree"
        return Destination(end.path, self.cdc.with_clock(end).clock, note)

    def reset_takers(self, end: End) -> set[tuple]:
        members = self.cdc.members_of(end.path)
        takers = [self.cdc.ends.get(member) for member in members]
        return {
            taker.chain
            for taker in takers
            if taker and not taker.is_pin and taker is not end
        }

    # ---------------------------------------------------------- the details

    def connection(self, crossing: Crossing) -> str:
        """The driving side's port def and its size: "BitOut, 1 bit"."""
        if crossing.inside and crossing.inside["feeds"]:
            ends = crossing.inside["feeds"]
        else:
            ends = [crossing.launch]
        texts = dict.fromkeys(self.port_size(end) for end in ends)
        return "; ".join(texts)

    def port_size(self, end: End) -> str:
        name = short(end.port.get("type")) or "no port def"
        try:
            signals = _jport(self.model, end.port, end.def_name).signals
        except ModelError:
            return f"{name}, size not known"
        bits = sum(signal.width or 1 for signal in signals)
        if len(signals) == 1:
            return f"{name}, {bits_text(bits)}"
        return f"{name}, {len(signals)} signals, {bits_text(bits)}"

    def mitigation(self, crossing: Crossing, title: str) -> str:
        claims = useful_claims(crossing.mitigations)
        if claims:
            return "; ".join(self.claim_text(claim) for claim in claims)
        if crossing.status != "notNeeded":
            self.problems.append(
                f"4.1: crossing {title}: nothing mitigates it ({CDC_WINDOW})"
            )
        return "none"

    def claim_text(self, claim: Claim) -> str:
        """ "IMU_DRDY_SYNC, a TWO_DFF_SYNC: <its description>"; "PS.Interrupt_0
        handles it (synchronizer): <the port's reason>"."""
        said = f": {claim.reason}" if claim.reason else ""
        if claim.is_part:
            part = claim.text.split(" is a ", 1)[0]
            return f"{part}, a {claim.def_name}{said}"
        return f"{claim.text}{said}"

    def justification(self, crossing: Crossing, title: str) -> str:
        text = " ".join(crossing.review_doc.split())
        if crossing.status == "needsFix":
            self.problems.append(
                f"4.1: crossing {title}: its review says it needs a fix ({CDC_WINDOW})"
            )
        if text:
            return text
        self.problems.append(
            f"4.1: crossing {title}: no justification yet ({CDC_WINDOW})"
        )
        return NO_JUSTIFICATION

    def warn_unmarked(self) -> None:
        for part in self.cdc.unmarked_parts():
            clocks = ", ".join(part["clocks"])
            self.problems.append(
                f"4.1: {part['part']} takes clocks of different clock groups "
                f"({clocks}) but {part['def_name']} is not a ClockDomainCrossing "
                f"part (its part def window)"
            )


# ------------------------------------------------------------------ helpers


def cdc_sections(model: _JsonModel, top: str) -> tuple[str, list[str]]:
    """The Clock groups and Clock domain crossings parts, and the problems."""
    sections = CdcSections(model, top)
    return sections.markdown(), sections.problems


def end_destination(end: End) -> Destination:
    return Destination(end.path, end.clock)


def domain_text(clock: Clock) -> str:
    """A clock domain, named by its clock (not its group: the list above
    gives each clock's group)."""
    if clock.kind == "async":
        return "asynchronous"
    if clock.kind == "unknown":
        return f"clock not known ({clock.why})"
    return f"on {clock.path}"


def item(label: str, destinations: list[Destination]) -> str:
    texts = [
        f"{escaped(each.text())}, {escaped(domain_text(each.clock))}"
        for each in destinations
    ]
    return f"- {label}: " + "; ".join(texts)


def ends_text(destinations: list[Destination]) -> str:
    return ", ".join(each.text() for each in destinations)


def paths_text(destinations: list[Destination]) -> str:
    return ", ".join(each.path for each in destinations)


def crossing_table(rows) -> str:
    lines = ["| From | To |", "| --- | --- |"]
    for sources, destinations in rows:
        cells = [escaped(ends_text(sources)), escaped(ends_text(destinations))]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def bullets(texts: list[str]) -> str:
    return "\n".join(f"- {escaped(text)}" for text in texts)


def bits_text(bits: int) -> str:
    return "1 bit" if bits == 1 else f"{bits} bits"


def useful_claims(claims: list[Claim]) -> list[Claim]:
    """The claims that say how the crossing is made safe: a CDC part, or a
    port that says how it copes (not "asynchronous, but does not say how
    it copes")."""
    return [claim for claim in claims if claim.is_part or claim.def_name]
