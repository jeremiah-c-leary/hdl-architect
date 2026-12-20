"""The FPGA's pins file: ws/constraints/<top>_pins.xdc and its core.

The user, 2026-12-20: "The scaffolder should create an IO constraints file"
and "the scaffolder can just write a file without knowing the standard and
the pin number". So the file is written once, like a leaf's skeleton: one
PACKAGE_PIN and one IOSTANDARD line per FPGA pin, each `TBD` (Vivado stops
on it until it is filled in), under a comment naming what the port is wired
to on the system sheet. From then on the file is the designer's: never
overwritten; a later run only warns about ports added or removed since.

Its own core (written once beside it) holds it: a core may list only files
under its own folder (FuseSoC deprecates `..`), and the top core is in the
FPGA's gen/. The top core's `synth` target depends on it.

Timing constraints (create_clock, I/O delays) are not in it: stacv owns them.
"""

from __future__ import annotations

import re
from pathlib import Path

from hdl_architect.core.model import Instance, Port
from hdl_architect.generators.vhdl import entity_name, hdl_ports

FOLDER = "constraints"
UNKNOWN = "TBD"
GET_PORTS = re.compile(r"get_ports\s+(?:\{([^}]+)\}|([^\s\]]+))")


def base_name(top: str) -> str:
    """ButtonLedFpga -> button_led_fpga_pins"""
    return f"{entity_name(top)}_pins"


def pin_names(port: Port) -> list[str]:
    """The top-level pins of a port: one per bit (led[0], led[1], ...)."""
    names = []
    for name, signal in port.hdl_names():
        if signal.width is None:
            names.append(name)
        else:
            names += [f"{name}[{bit}]" for bit in range(signal.width)]
    return names


def port_reference(pin: str) -> str:
    """A pin as get_ports takes it: braces around a bit's brackets."""
    return f"{{{pin}}}" if "[" in pin else pin


def pin_lines(pin: str) -> list[str]:
    reference = port_reference(pin)
    return [
        f"set_property PACKAGE_PIN {UNKNOWN} [get_ports {reference}]",
        f"set_property IOSTANDARD  {UNKNOWN} [get_ports {reference}]",
    ]


def port_comment(port: Port, wiring: dict[str, str]) -> str:
    far_end = wiring.get(port.name)
    where = f"wired to {far_end}" if far_end else "not wired on the system sheet"
    return f"# {port.name} : {port.declared or port.type} ({where})"


def xdc_text(top: Instance, device: str | None, wiring: dict[str, str]) -> str:
    """The whole file, every pin TBD."""
    on_device = f" ({device})" if device else ""
    lines = [
        f"# Pins of {top.definition}{on_device}: a PACKAGE_PIN and an "
        "IOSTANDARD for each pin.",
        "# Written once by `ha scaffold`; from then on it is yours: fill in "
        f"each {UNKNOWN}.",
        "# HA never overwrites it. Timing constraints are not here (stacv).",
    ]
    for port in hdl_ports(top):
        lines += ["", port_comment(port, wiring)]
        for pin in pin_names(port):
            lines += pin_lines(pin)
    return "\n".join(lines) + "\n"


def core_text(core_name: str, xdc_name: str) -> str:
    return (
        "CAPI=2:\n"
        f"name: {core_name}:0.1.0\n"
        "description: The FPGA's pins. Written once by the scaffolder; yours "
        "from then on.\n"
        "filesets:\n"
        "  pins:\n"
        f"    files: [{xdc_name}]\n"
        "    file_type: xdc\n"
        "targets:\n"
        "  default:\n"
        "    filesets: [pins]\n"
    )


def pins_in(text: str) -> set[str]:
    """The pins a pins file names (in get_ports)."""
    return {braced or bare for braced, bare in GET_PORTS.findall(text)}


def out_of_date(xdc: Path, top: Instance) -> list[str]:
    """Pins added to or removed from the model since the file was written
    (the file named as the workspace shows it: constraints/top_pins.xdc)."""
    shown = f"{FOLDER}/{xdc.name}"
    named = pins_in(xdc.read_text(encoding="utf-8"))
    wanted = [pin for port in hdl_ports(top) for pin in pin_names(port)]
    missing = [pin for pin in wanted if pin not in named]
    extra = sorted(named - set(wanted))
    problems = [f"{shown}: {pin} is not in the pins file" for pin in missing]
    return problems + [f"{shown}: {pin} is no longer a port" for pin in extra]


def write_once(folder: Path, top: Instance, device, wiring, core_name) -> bool:
    """The file and its core, unless the file is there; True if written."""
    xdc = folder / f"{base_name(top.definition)}.xdc"
    if xdc.exists():
        return False
    folder.mkdir(parents=True, exist_ok=True)
    xdc.write_text(xdc_text(top, device, wiring), encoding="utf-8")
    core = folder / f"{base_name(top.definition)}.core"
    if not core.exists():
        core.write_text(core_text(core_name, xdc.name), encoding="utf-8")
    return True


# ---------------------------------------------------------------- the model


def system_wiring(part_defs: list[dict], top: str) -> dict[str, str]:
    """Each FPGA port's far end on the system sheet (the part def holding
    the FPGA): {"clk": "OSC.clk"}. Empty with no system, or more than one."""
    holders = [(each, usage) for each in part_defs for usage in fpga_usages(each, top)]
    if len(holders) != 1:
        return {}
    holder, usage = holders[0]
    return far_ends(holder, usage)


def fpga_usages(definition: dict, top: str) -> list[str]:
    parts = definition.get("parts", [])
    return [part["name"] for part in parts if unqualified(part.get("type")) == top]


def far_ends(holder: dict, usage: str) -> dict[str, str]:
    found = {}
    for wire in holder.get("connections", []) + holder.get("bindings", []):
        first, second = wire["ends"]
        for here, there in ((first, second), (second, first)):
            part, _, port = here.partition(".")
            if part == usage and port:
                found[port] = there
    return found


def unqualified(name: str | None) -> str:
    return (name or "").rsplit("::", 1)[-1]


def device_of(definition: dict) -> str | None:
    """The top part def's `device` attribute's type (XC7A35T)."""
    for attribute in definition.get("attributes", []):
        if attribute.get("name") == "device":
            return unqualified(attribute.get("type"))
    return None
