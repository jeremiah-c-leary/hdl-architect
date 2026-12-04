# SPI_MASTER (user IP)

Existing IP that HA instantiates as it is. Made by `ha new-ip SPI_MASTER`.
Everything HA needs to use it is in this folder:

| File | What it says | Who writes it |
|---|---|---|
| `spi_master.json` | The part def SPI_MASTER: its ports, typed by port defs (SysML) | HA 2 (the part def window) |
| `spi_master.hdlmap.json` | The entity, and which entity port each model signal meets | An agent; check it with `ha check-map SPI_MASTER` |
| `spi_master.core` | The IP's files and VHDL library (FuseSoC) | You (or an agent) |
| `rtl/` | The IP's own HDL, untouched | It exists already |

## To finish it

1. Copy the IP's HDL into `rtl/` and list the files in `spi_master.core`.
2. Fill in `spi_master.hdlmap.json`: the entity's name, and for each model
   signal the entity port it meets. Only what differs needs a line:
   - `"csb": "cs_n"`: a different name
   - `"prefix": "s_axi_"` on a port: every signal not listed is prefix + name
   - `{ "from": "s_axi_aresetn", "invert": true }`: through a `not`
   - `{ "bits": "5 downto 0" }`: only these bits connect
   - `{ "unused": true, "note": "why" }`: a model input the IP does not have
   - `"open": { "irq": "why" }`: an entity output the model does not use
3. `ha check-map SPI_MASTER`: the map as a table, and what is missing.
4. `ha scaffold`: the design's VHDL instantiates the entity directly; then
   compile it (the compiler checks names, directions and widths).
