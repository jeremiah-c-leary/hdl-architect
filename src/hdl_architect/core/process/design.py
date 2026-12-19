"""What the process rules read from the model, each read once."""

from __future__ import annotations

from functools import cached_property

from hdl_architect.core.cdc import Cdc
from hdl_architect.core.clock_nets import ClockNets
from hdl_architect.core.design_facts import design_facts, used_part_defs
from hdl_architect.core.fpga_interfaces import FpgaInterfaces
from hdl_architect.core.model import _JsonModel


class Design:
    """The model and its top part def (the FPGA: ha.toml's [model] top)."""

    def __init__(self, model: _JsonModel, top: str):
        self.model = model
        self.top = top

    @cached_property
    def facts(self):
        return design_facts(self.model, self.top)

    @cached_property
    def part_defs(self) -> list[dict]:
        """The top part def and every part def used inside it, each once."""
        return used_part_defs(self.model, self.top)

    @cached_property
    def sheets(self) -> list[str]:
        """The part defs drawn as sheets (HA 2's isSheet: with parts, or a
        container kind)."""
        return [d["name"] for d in self.part_defs if self.cdc.is_sheet(d["name"])]

    @cached_property
    def crossings(self) -> list:
        return self.cdc.crossings()

    @cached_property
    def cdc(self) -> Cdc:
        return Cdc(self.model, self.top)

    @cached_property
    def clock_nets(self) -> ClockNets:
        return ClockNets(self.model, self.top)

    @cached_property
    def interfaces(self) -> FpgaInterfaces:
        return FpgaInterfaces(self.model, self.top)

    @cached_property
    def interface_rows(self) -> list:
        return self.interfaces.rows()
