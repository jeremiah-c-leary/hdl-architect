# SPI_MASTER (wrapped IP)

HDL we do not write (a vendor IP, a hard macro, or a user IP: the user is
the vendor), behind the model's ports. The scaffolder writes the wrapper's
entity from the model; the IP itself, its hookup and its register
description are yours.

| File | What it says | Who writes it |
|---|---|---|
| `sysml/spi_master.json` | The part def SPI_MASTER: its ports (SysML) | HA 2 |
| `gen/rtl/spi_master_ent.vhd` | The wrapper's entity: one VHDL port per model signal | The scaffolder, every run: do not edit |
| `rtl/spi_master_rtl.vhd` | The wrapper's architecture: instantiates the IP | The scaffolder once (empty); then you |
| `vendor/` | The IP itself: the vendor tool's output, or the user IP's HDL, untouched | You |
| `regs/spi_master.rdl` | Its registers, if it has a bus port: `addrmap spi_master_regs` (SystemRDL) | The scaffolder once (an example); then you, from the IP's documentation |
| `spi_master.core` | The wrapper's files, the IP's and the register description (FuseSoC) | The scaffolder once; then you |

`gen/` is derived output: everything in it can be made again, and nobody
edits it.

## To finish it

1. Put the IP in `vendor/`: generate it in the vendor tool (e.g. its
   `.xci`), or copy the user IP's HDL in.
2. List it in `spi_master.core`, in a `vendor` fileset (the core shows how).
3. In `rtl/spi_master_rtl.vhd`, instantiate the IP and connect its ports
   to the entity's (renames, inversions, unused bits and open outputs are
   written here).
4. If it has a bus port, the scaffolder wrote an example
   `regs/spi_master.rdl` and listed it in the core: replace the example
   register with the registers the IP already has, from its documentation.
   The memory map's `.rdl` files and documents place it. `ha regs`
   never makes VHDL from it: the IP has its own register logic.
5. After changing the ports in HA 2, scaffold again: the entity follows the
   model; the architecture is not touched, and the compiler says what it
   now lacks.
