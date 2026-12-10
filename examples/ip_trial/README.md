# IP trial: bringing an existing entity into HA

> Since 2026-12-09 a user IP is a wrapped IP, like a vendor IP: the HDL map
> this trial ended with is retired. `ip/spi_master/` was moved over: the
> IP's HDL in `vendor/`, the map's content in the wrapper's architecture
> (`rtl/spi_master_rtl.vhd`). The log below is the record of the trial.

Started 2026-12-04. The question: how does code that already exists (an
IP's VHDL entity, with its own port names) become a part def whose ports
are typed by HA's port defs? Decided so far (the user): IP-XACT carries the
mapping, never written by hand; no guessing; HA reads only what it needs.
The path being tried: HA's port defs as IP-XACT bus definitions, Kactus2 to
map the entity onto them, HA reads the `component.xml`. Log: [log.md](log.md).

- `spi_master_axi/rtl/spi_master_axi.vhd`: a stand-in for an in-house IP
  (written for the trial, no generics). Its own names on purpose:
  `s_axi_*` with an active-low `s_axi_aresetn`, a 6-bit address, no
  `awprot`/`arprot`/`wstrb`; `sclk`, `cs_n`, `mosi`, `miso`; an extra `irq`.
- `ipxact/hdl-architect/interface/`: IP-XACT bus and abstraction
  definitions for four of the drone library's port defs (Axi4LiteManager,
  Spi4WireController, ClockOut, ResetOut), written by Claude with a
  throwaway script, standing in for a future HA generator. Valid against
  the Accellera 1685-2022 schema (first written as 2014; converted at 10:44, after Kactus2 crashed). Conventions used: one bus per driver port
  def; master = the driver port def, slave = its `conjugateOf`; logical
  ports = the port def's signal names; every signal `required` (HA has no
  optional signals).
