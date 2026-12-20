"""Which clock each port is synchronous to (the user, 2026-12-10: groundwork
for clock domain crossing).

The part def says, for each of its ports, which of its own clock ports (in or
out) the port's signals are synchronous to, or that they are asynchronous:

    port csr : Axi4LiteSubordinate { @SynchronousTo { clock = "clk"; } }
    port ext_in : BitIn { @Asynchronous; }

A port def cannot say it: the same interface is used in many clock domains.
A clock domain is not stored: it is found once the part is connected, by
following the clock port to its source. Clock ports need nothing; a reset or
SYSREF port says its clock with its `clock_port` setting, as before. Any
other port with neither is unassigned: a problem HA 2 shows.

The FPGA's own ports may also name a clock made inside it, by path from
the FPGA (`@SynchronousTo { clock = "PS.sys_clk_100mhz"; }`): such a clock
never reaches the FPGA's boundary (the user, 2026-12-11). The path follows
renames of its parts and port; deleting one leaves the port unassigned.

A port added to a part def with exactly one clock port is made synchronous
to it at once (a new part is born with a clock and a reset). Renaming a clock
port updates its ports; deleting it leaves them unassigned.

Clock arcs (the user, 2026-12-10, for the CDC window's clock groups): a
clock output of a part def that makes clocks says the clock input it is
derived from, or that a clock starts there:

    port clk_100 : ClockOut { @DerivedFrom { clock = "refclk"; } }
    port sys_clk : ClockOut { @ClockSource; }

The architect must say one or the other for every clock output of a leaf
part def (HA 2 shows a problem until then); nothing is chosen for them.
Renaming a clock input updates its arcs; deleting it leaves them undecided.
"""

from __future__ import annotations

from hdl_architect.core.ops import (
    GLOBAL,
    Model,
    OpError,
    Result,
    ident,
    set_role,
    short,
)

SYNCHRONOUS_TO = "SynchronousTo"
ASYNCHRONOUS = "Asynchronous"
CLOCK_METADATA = (SYNCHRONOUS_TO, ASYNCHRONOUS)
DERIVED_FROM = "DerivedFrom"
CLOCK_SOURCE = "ClockSource"
ARC_METADATA = (DERIVED_FROM, CLOCK_SOURCE)


# ---------------------------------------------------------------- reading


def needs_clock(usage: dict) -> bool:
    """Every port but a clock, reset or SYSREF (those say it otherwise)."""
    return short(usage.get("type")) not in GLOBAL


def clock_ports(owner: dict) -> list[dict]:
    """The part def's clock ports, in or out."""
    return [
        usage
        for usage in owner.get("ports", [])
        if GLOBAL.get(short(usage.get("type")), ("",))[0] == "clock"
    ]


def synchronous_to(usage: dict) -> str | None:
    """The clock it is synchronous to; None if it names none."""
    for applied in usage.get("metadata", []):
        if short(applied["type"]) == SYNCHRONOUS_TO:
            return applied.get("values", {}).get("clock")
    return None


def is_asynchronous(usage: dict) -> bool:
    return any(short(m["type"]) == ASYNCHRONOUS for m in usage.get("metadata", []))


def is_clock_output(usage: dict) -> bool:
    """A ClockOut port (a ClockIn written `conjugated` counts too)."""
    category, direction = GLOBAL.get(short(usage.get("type")), ("", ""))
    if category != "clock":
        return False
    if usage.get("conjugated"):
        return direction == "in"
    return direction == "out"


def clock_inputs(owner: dict) -> list[dict]:
    """The part def's clock inputs: what its clock outputs may derive from."""
    return [usage for usage in clock_ports(owner) if not is_clock_output(usage)]


def derived_from(usage: dict) -> str | None:
    """The clock input a clock output is derived from; None if it names none."""
    for applied in usage.get("metadata", []):
        if short(applied["type"]) == DERIVED_FROM:
            return applied.get("values", {}).get("clock")
    return None


# ---------------------------------------------------------------- the operation


def set_synchronous_to(
    model: Model, def_name: str, port: str, clock: str | None
) -> Result:
    """Make `port` synchronous to clock port `clock` of the same part def;
    None: asynchronous."""
    file, pkg, owner = model.part_def(def_name)
    usage = port_usage(owner, def_name, port)
    if not needs_clock(usage):
        raise OpError(
            "not_assignable",
            f"{def_name}.{port} is a clock, reset or SYSREF port: a reset or "
            "SYSREF says its clock with its clock_port setting.",
        )
    if clock is not None and not is_clock_of(model, def_name, clock):
        raise OpError("not_a_clock", f"{def_name} has no clock port {clock}.")
    apply_clock(model, pkg, usage, clock)
    return Result({file})


def is_clock_of(model: Model, def_name: str, clock: str) -> bool:
    """One of the part def's clock ports; for the FPGA, also any clock made
    inside it, by path ("PS.sys_clk_100mhz": the user, 2026-12-11)."""
    from hdl_architect.core.clock_group_ops import is_fpga_clock

    owner = model.part_def(def_name)[2]
    if clock in names_of(clock_ports(owner)):
        return True
    return is_fpga_clock(model, def_name, clock)


def port_usage(owner: dict, def_name: str, port: str) -> dict:
    for usage in owner.get("ports", []):
        if ident(usage) == port:
            return usage
    raise OpError("not_found", f"{def_name} has no port {port}")


def names_of(usages: list[dict]) -> list[str]:
    return [ident(usage) for usage in usages]


def apply_clock(model: Model, pkg: dict, usage: dict, clock: str | None) -> None:
    """Replace its clock metadata with @SynchronousTo (or @Asynchronous; one
    already there stays, with its mitigation)."""
    from hdl_architect.core.interface_ops import ensure_metadata_import

    if clock is None and is_asynchronous(usage):
        return
    applied = synchronous_metadata(clock)
    ensure_metadata_import(model, pkg, short(applied["type"]))
    usage["metadata"] = without_clock(usage) + [applied]


def synchronous_metadata(clock: str | None) -> dict:
    if clock is None:
        return {"type": ASYNCHRONOUS}
    return {"type": SYNCHRONOUS_TO, "values": {"clock": clock}}


def without_clock(usage: dict) -> list[dict]:
    """Its metadata other than the clock's."""
    return [
        m for m in usage.get("metadata", []) if short(m["type"]) not in CLOCK_METADATA
    ]


def clear_clock(usage: dict) -> None:
    """Unassigned: no @SynchronousTo and no @Asynchronous."""
    kept = without_clock(usage)
    if kept:
        usage["metadata"] = kept
    else:
        usage.pop("metadata", None)


def set_clock_arc(model: Model, def_name: str, port: str, source: str | None) -> Result:
    """Say what clock output `port` is derived from: clock input `source` of
    the same part def (@DerivedFrom), or None: a clock starts here
    (@ClockSource)."""
    file, pkg, owner = model.part_def(def_name)
    usage = port_usage(owner, def_name, port)
    if not is_clock_output(usage):
        raise OpError("not_a_clock_output", f"{def_name}.{port} is not a clock output.")
    if source is not None and source not in names_of(clock_inputs(owner)):
        raise OpError("not_a_clock", f"{def_name} has no clock input {source}.")
    applied = arc_metadata(source)
    from hdl_architect.core.interface_ops import ensure_metadata_import

    ensure_metadata_import(model, pkg, short(applied["type"]))
    usage["metadata"] = without(usage, ARC_METADATA) + [applied]
    return Result({file})


def arc_metadata(source: str | None) -> dict:
    if source is None:
        return {"type": CLOCK_SOURCE}
    return {"type": DERIVED_FROM, "values": {"clock": source}}


def without(usage: dict, names: tuple[str, ...]) -> list[dict]:
    """Its metadata other than `names`."""
    return [m for m in usage.get("metadata", []) if short(m["type"]) not in names]


def clear_metadata(usage: dict, names: tuple[str, ...]) -> None:
    kept = without(usage, names)
    if kept:
        usage["metadata"] = kept
    else:
        usage.pop("metadata", None)


# ---------------------------------------------------------------- a mitigation
# (the user, 2026-12-11): an asynchronous port may say how its part copes
# with the crossing into it, once for every crossing into it:
# `@Asynchronous { mitigation = CdcMitigation::synchronizer; reason = "..."; }`.

CDC_MITIGATION = "CdcMitigation"
MITIGATIONS = ("synchronizer", "handshake", "fifo", "other")


def set_port_mitigation(
    model: Model,
    def_name: str,
    port: str,
    mitigation: str | None,
    reason: str | None = None,
) -> Result:
    """How part def `def_name` copes with a crossing into its asynchronous
    port `port`: a CdcMitigation literal (None: it does not say) and, if
    given, why ("" removes it)."""
    file, _, owner = model.part_def(def_name)
    if is_crossing_part(model, def_name):
        raise OpError(
            "crossing_part",
            f"{def_name} is a ClockDomainCrossing part: it says how it copes "
            "with crossings in its description, not on its ports.",
        )
    usage = port_usage(owner, def_name, port)
    applied = asynchronous_metadata(usage, def_name, port)
    check_mitigation(mitigation)
    values = dict(applied.get("values") or {})
    if mitigation is None:
        values.pop("mitigation", None)
    else:
        values["mitigation"] = {"expr": f"{CDC_MITIGATION}::{mitigation}"}
    if reason is not None:
        set_or_drop(values, "reason", reason.strip())
    set_or_drop(applied, "values", values)
    return Result({file})


def is_crossing_part(model: Model, def_name: str, depth: int = 0) -> bool:
    """It specializes ClockDomainCrossing, directly or through others."""
    if short(def_name) == CLOCK_DOMAIN_CROSSING:
        return True
    if depth > 12 or short(def_name) not in model.part_defs:
        return False
    _, _, owner = model.part_def(short(def_name))
    generals = owner.get("specializes", [])
    return any(is_crossing_part(model, general, depth + 1) for general in generals)


def asynchronous_metadata(usage: dict, def_name: str, port: str) -> dict:
    for applied in usage.get("metadata", []):
        if short(applied["type"]) == ASYNCHRONOUS:
            return applied
    raise OpError(
        "not_asynchronous",
        f"{def_name}.{port} is not asynchronous: only an asynchronous port "
        "says how its part copes with a crossing.",
    )


def check_mitigation(mitigation: str | None) -> None:
    if mitigation is not None and mitigation not in MITIGATIONS:
        raise OpError(
            "bad_value",
            f"{mitigation!r} is not a CDC mitigation ({', '.join(MITIGATIONS)})",
        )


def set_or_drop(holder: dict, key: str, value) -> None:
    if value:
        holder[key] = value
    else:
        holder.pop(key, None)


# ---------------------------------------------------------------- with other edits


# Part defs at the FPGA's edge or outside it: their ports meet the board,
# whose signals no FPGA clock times unless the designer says so (the user,
# 2026-12-19: "on the FPGA part adding an interface should not make it
# synchronous to the clock. This is only on part usages inside the FPGA").
OUTSIDE_KINDS = {"SystemPart", "FpgaPart", "Fpga", "HwPart"}


def assign_only_clock(model: Model, pkg: dict, owner: dict, usage: dict) -> None:
    """A new port of a part def inside the FPGA: synchronous to the part
    def's clock if it has just one. A model whose library has no
    SynchronousTo (made before) is left as is."""
    from hdl_architect.core.changes import guesses_allowed

    clocks = clock_ports(owner)
    if not needs_clock(usage) or len(clocks) != 1 or is_outside(model, owner):
        return
    if not guesses_allowed():
        return
    if not has_metadata_def(model, SYNCHRONOUS_TO):
        return
    clock = ident(clocks[0])
    apply_clock(model, pkg, usage, clock)
    tell_clock_chosen(owner["name"], ident(usage), clock)


def is_outside(model: Model, owner: dict) -> bool:
    from hdl_architect.core.choices import kind_of

    return kind_of(model, owner) in OUTSIDE_KINDS


def tell_clock_chosen(def_name: str, port: str, clock: str) -> None:
    """The command's output says the clock was chosen for it, and how to
    choose another (the user, 2026-12-13: "The agent shouldn't be surprised")."""
    from hdl_architect.core.changes import note_automatic

    note_automatic(
        f"{def_name}.{port}@{SYNCHRONOUS_TO}",
        f"{clock} is {def_name}'s only clock",
        f"ha op set_synchronous_to def={def_name} port={port} clock=null "
        "(asynchronous), or clock=<another clock port>",
    )


def has_metadata_def(model: Model, name: str) -> bool:
    from hdl_architect.core.interface_ops import metadata_package

    return metadata_package(model, name) is not None


def rename_clock(owner: dict, old: str, new: str) -> None:
    """A clock port renamed: its ports and its clock arcs follow."""
    for usage in owner.get("ports", []):
        for applied in usage.get("metadata", []):
            values = applied.get("values", {})
            if short(applied["type"]) in NAMES_A_CLOCK and values.get("clock") == old:
                values["clock"] = new


NAMES_A_CLOCK = (SYNCHRONOUS_TO, DERIVED_FROM)


def forget_clock(owner: dict, clock: str) -> list[str]:
    """A clock port deleted: its ports become unassigned. Notes saying so."""
    notes = []
    for usage in owner.get("ports", []):
        if synchronous_to(usage) == clock:
            clear_clock(usage)
            notes.append(f"{ident(usage)} is no longer synchronous to a clock.")
        if derived_from(usage) == clock:
            clear_metadata(usage, ARC_METADATA)
            notes.append(f"{ident(usage)}: its clock arc is no longer defined.")
    return notes


CLOCK_DOMAIN_CROSSING = "ClockDomainCrossing"


def set_clock_domain_crossing(model: Model, def_name: str, is_crossing: bool) -> Result:
    """Say a part def crosses clock domains on purpose (the user, 2026-12-10):
    `part def RSTSYNC :> Rtl, ClockDomainCrossing`. Which ports cross is
    what their clocks already say. The part now says how it copes, with its
    description, so its ports' mitigations go (the user, 2026-12-11: one
    place); a note names each."""
    result = set_role(model, def_name, CLOCK_DOMAIN_CROSSING, is_crossing)
    if not is_crossing:
        return result
    _, _, owner = model.part_def(def_name)
    for usage in owner.get("ports", []):
        if drop_mitigation(usage):
            result.notes.append(
                f"{def_name}.{ident(usage)}: its CDC mitigation is removed; "
                "the part (a ClockDomainCrossing part) says how, in its description."
            )
    return result


def drop_mitigation(usage: dict) -> bool:
    """Take the mitigation and reason out of its @Asynchronous: True if it had any."""
    for applied in usage.get("metadata", []):
        if short(applied["type"]) != ASYNCHRONOUS or not applied.get("values"):
            continue
        applied.pop("values")
        return True
    return False


def fit_to_type(usage: dict) -> None:
    """A port now typed as a clock, reset or SYSREF needs no clock metadata;
    only a clock output has a clock arc."""
    if not needs_clock(usage):
        clear_clock(usage)
    if not is_clock_output(usage):
        clear_metadata(usage, ARC_METADATA)


SYNCHRONOUS_OPERATIONS = {
    "set_synchronous_to": (
        lambda m, a: set_synchronous_to(m, a["def"], a["port"], a.get("clock")),
        ["def", "port"],
        ["clock"],
    ),
    "set_clock_arc": (
        lambda m, a: set_clock_arc(m, a["def"], a["port"], a.get("source")),
        ["def", "port"],
        ["source"],
    ),
    "set_port_mitigation": (
        lambda m, a: set_port_mitigation(
            m, a["def"], a["port"], a.get("mitigation"), a.get("reason")
        ),
        ["def", "port"],
        ["mitigation", "reason"],
    ),
    "set_clock_domain_crossing": (
        lambda m, a: set_clock_domain_crossing(m, a["def"], bool(a["crossing"])),
        ["def", "crossing"],
        [],
    ),
}
