-- spi_master: the wrapper's architecture; the designer's. It joins the
-- existing IP (vendor/spi_master_axi.vhd) to the model's ports: what the
-- HDL map (spi_master.hdlmap.json) said until 2026-12-09, now in VHDL.

library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;

architecture rtl of spi_master is
begin

  u_ip : entity work.spi_master_axi
    port map (
      -- clk, rst: the IP's reset is active low
      s_axi_aclk    => clk,
      s_axi_aresetn => not rst,
      -- IMU_SEQUENCER: the IP decodes 6 address bits; it ignores protection
      -- (awprot, arprot) and writes whole words only (wstrb)
      s_axi_awaddr  => IMU_SEQUENCER_awaddr(5 downto 0),
      s_axi_awvalid => IMU_SEQUENCER_awvalid,
      s_axi_awready => IMU_SEQUENCER_awready,
      s_axi_wdata   => IMU_SEQUENCER_wdata,
      s_axi_wvalid  => IMU_SEQUENCER_wvalid,
      s_axi_wready  => IMU_SEQUENCER_wready,
      s_axi_bresp   => IMU_SEQUENCER_bresp,
      s_axi_bvalid  => IMU_SEQUENCER_bvalid,
      s_axi_bready  => IMU_SEQUENCER_bready,
      s_axi_araddr  => IMU_SEQUENCER_araddr(5 downto 0),
      s_axi_arvalid => IMU_SEQUENCER_arvalid,
      s_axi_arready => IMU_SEQUENCER_arready,
      s_axi_rdata   => IMU_SEQUENCER_rdata,
      s_axi_rresp   => IMU_SEQUENCER_rresp,
      s_axi_rvalid  => IMU_SEQUENCER_rvalid,
      s_axi_rready  => IMU_SEQUENCER_rready,
      -- IMU_SPI
      sclk          => IMU_SPI_sclk,
      cs_n          => IMU_SPI_csb,
      mosi          => IMU_SPI_sdi,
      miso          => IMU_SPI_sdo,
      -- transfer-done interrupt: the model has no port for it yet
      irq           => open
    );

end architecture;
