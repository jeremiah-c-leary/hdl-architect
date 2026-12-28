"""The one-way SPI interfaces in HA's library (the P1 trial review,
2026-12-28): a read-only SPI (an ADC: SCLK, CSB, SDO) and a write-only one
(a DAC: SCLK, CSB, SDI), each carrying only the transfers it can make. The
SPI family's items moved from SPI itself onto each kind, so a one-way kind
does not inherit the other way's."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core.port_items import interface_items

LIBRARY = Path(__file__).resolve().parents[1] / "src/hdl_architect/library"


def port_def_of(name):
    document = json.loads((LIBRARY / "port_defs.json").read_text())
    defs = {each["name"]: each for each in document["package"]["portDefs"]}
    return defs.get(name)


def carried(name: str) -> list[tuple[str, str]]:
    return [
        (each["name"], each["direction"]) for each in interface_items(port_def_of, name)
    ]


def signals(name: str) -> list[tuple[str, str]]:
    return [
        (each["name"], each["direction"]) for each in port_def_of(name)["attributes"]
    ]


def test_a_read_only_spi_reads_and_never_writes():
    assert signals("SpiReadOnlyController") == [
        ("sclk", "out"),
        ("csb", "out"),
        ("sdo", "in"),
    ]
    assert carried("SpiReadOnlyController") == [("read", "out"), ("readData", "in")]
    assert carried("SpiReadOnlyTarget") == [("read", "in"), ("readData", "out")]


def test_a_write_only_spi_writes_and_never_reads():
    assert signals("SpiWriteOnlyController") == [
        ("sclk", "out"),
        ("csb", "out"),
        ("sdi", "out"),
    ]
    assert carried("SpiWriteOnlyController") == [("write", "out")]
    assert carried("SpiWriteOnlyTarget") == [("write", "in")]


@pytest.mark.parametrize("kind", ["Spi3WireController", "Spi4WireController"])
def test_the_two_way_kinds_still_carry_every_transfer(kind):
    assert carried(kind) == [("write", "out"), ("read", "out"), ("readData", "in")]


def test_the_family_itself_carries_none():
    assert "items" not in port_def_of("SPI")
