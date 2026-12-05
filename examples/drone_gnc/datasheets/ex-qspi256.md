# EX-QSPI256: QSPI NOR flash, 256 Mbit

*Example Devices. Fictional part, for the HDL Architect worked example.
Interface information only.*

- Serial NOR flash, 256 Mbit (32 MiB), 1.8 V.
- SPI, dual and quad I/O, up to 100 MHz.
- Holds the boot image: the processor's first-stage loader, the
  programmable-logic bitstream, and the software.

On this board it connects only to the processor's dedicated QSPI pins (the
processor boots from it). The FPGA designer selects it in the processor's
configuration; the programmable logic does not see it.
