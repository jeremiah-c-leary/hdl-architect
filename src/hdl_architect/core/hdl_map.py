"""A UserIp's HDL map (the IP trial, 2026-12-04): how the model's ports meet
the existing entity's ports. A sidecar next to the IP's model file
(`<stem>.hdlmap.json`), not a model file: the model stays SysML.

    {
      "entity": "spi_master_axi",
      "ports": {
        "clk":     { "clk": "s_axi_aclk" },
        "rst":     { "rst": { "from": "s_axi_aresetn", "invert": true } },
        "IMU_SPI": { "sclk": "sclk", "csb": "cs_n", "sdi": "mosi", "sdo": "miso" },
        "IMU_SEQUENCER": {
          "prefix": "s_axi_",
          "awaddr": { "bits": "5 downto 0" },
          "awprot": { "unused": true, "note": "the IP ignores protection" }
        }
      },
      "open": { "irq": "transfer-done interrupt; the model has no port for it yet" }
    }

Per model signal: a string is the entity port's name; an object can say
`from` (the entity port), `invert` (through a `not`), `bits` (only these
bits of the model's signal connect), `unused` (a model input the IP does
not have) and a `note`. A port's `prefix` names every signal not listed
(`awvalid` -> `s_axi_awvalid`). `open` lists entity outputs left open, each
with its reason. Read by the IR loader (core/model.py) into the instance's
metadata, so generators stay pure functions of the IR.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

DIRECTIONS_INTO_IP = ("in",)


@dataclass
class Row:
    """One model signal and the entity port it meets (None: unused)."""

    port: str  # the model port, e.g. "IMU_SEQUENCER"
    signal: str  # the port def's signal, e.g. "awaddr"
    hdl_name: str  # the model's HDL name for it, e.g. "IMU_SEQUENCER_awaddr"
    direction: str  # seen from the IP: "in" or "out"
    entity_port: str | None
    invert: bool = False
    bits: str | None = None
    note: str = ""
    unused: bool = False  # the map says the IP has no such input


@dataclass
class Resolved:
    entity: str
    rows: list[Row]
    open_outputs: dict[str, str]  # entity port -> reason
    problems: list[str]


def resolve(instance, ports) -> Resolved:
    """The map of `instance` (an IR Instance with metadata HdlMap) over
    `ports` (its HDL ports, core.model.Port)."""
    hdl_map = instance.metadata.get("HdlMap")
    if hdl_map is None:
        return no_map(instance)
    problems: list[str] = []
    entity = hdl_map.get("entity") or ""
    if not entity:
        problems.append(f"{map_name(instance)}: no entity named")
    by_port = hdl_map.get("ports", {})
    problems += unknown_entries(instance, by_port, ports)
    rows = []
    for port in ports:
        rows += rows_of_port(instance, port, by_port.get(port.name), problems)
    open_outputs = dict(hdl_map.get("open", {}))
    return Resolved(entity, rows, open_outputs, problems)


def no_map(instance) -> Resolved:
    source = instance.source_file
    where = source.with_name(source.stem + ".hdlmap.json") if source else "?"
    problem = f"{instance.definition}: UserIp with no HDL map ({where})"
    return Resolved("", [], {}, [problem])


def map_name(instance) -> str:
    """The map's file name, for messages (`spi_master.hdlmap.json`)."""
    file = instance.metadata["HdlMap"].get("file")
    return Path(file).name if file else instance.definition


def unknown_entries(instance, by_port: dict, ports) -> list[str]:
    """A map entry that names no model port or signal is a typo: refused."""
    signals_of = {p.name: {s.name for s in p.signals} for p in ports}
    problems = []
    for port_name, entries in by_port.items():
        if port_name not in signals_of:
            problems.append(f"{map_name(instance)}: no model port '{port_name}'")
            continue
        for key in entries:
            if key != "prefix" and key not in signals_of[port_name]:
                problems.append(
                    f"{map_name(instance)}: port {port_name} has no signal '{key}'"
                )
    return problems


def rows_of_port(instance, port, entries, problems: list[str]) -> list[Row]:
    if entries is None:
        problems.append(f"{map_name(instance)}: model port {port.name} not mapped")
        return []
    prefix = entries.get("prefix")
    rows = []
    for hdl_name, signal in port.hdl_names():
        spec = entries.get(signal.name)
        row = row_of(port.name, signal, hdl_name, spec, prefix)
        problems += row_problems(instance, row, spec, prefix)
        rows.append(row)
    return rows


def row_of(port_name: str, signal, hdl_name: str, spec, prefix) -> Row:
    row = Row(port_name, signal.name, hdl_name, signal.direction, None)
    if isinstance(spec, str):
        row.entity_port = spec or None  # "": not answered yet
        return row
    spec = spec or {}
    row.note = spec.get("note", "")
    if spec.get("unused"):
        row.unused = True
        return row
    row.entity_port = spec.get("from") or (prefix + signal.name if prefix else None)
    row.invert = bool(spec.get("invert"))
    row.bits = spec.get("bits")
    return row


def row_problems(instance, row: Row, spec, prefix) -> list[str]:
    where = f"{map_name(instance)}: {row.port}.{row.signal}"
    unused = isinstance(spec, dict) and spec.get("unused")
    if row.entity_port is None and not unused:
        return [f"{where}: no entity port (give one, a prefix, or unused)"]
    if unused and row.direction not in DIRECTIONS_INTO_IP:
        return [f"{where}: an output the IP must drive cannot be unused"]
    if row.invert and row.direction not in DIRECTIONS_INTO_IP:
        return [f"{where}: invert is supported on the IP's inputs only (yet)"]
    return []
