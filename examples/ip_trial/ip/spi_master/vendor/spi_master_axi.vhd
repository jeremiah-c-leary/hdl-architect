-- Stand-in for an existing in-house IP, for the IP trial (2026-12-04).
-- Written before, and without, HA: its own names, no generics. The
-- architecture is a placeholder; only the entity matters for the trial.
library ieee;
use ieee.std_logic_1164.all;

entity spi_master_axi is
  port (
    -- AXI4-Lite register interface (no awprot, arprot or wstrb)
    s_axi_aclk    : in    std_logic;
    s_axi_aresetn : in    std_logic;
    s_axi_awaddr  : in    std_logic_vector(5 downto 0);
    s_axi_awvalid : in    std_logic;
    s_axi_awready : out   std_logic;
    s_axi_wdata   : in    std_logic_vector(31 downto 0);
    s_axi_wvalid  : in    std_logic;
    s_axi_wready  : out   std_logic;
    s_axi_bresp   : out   std_logic_vector(1 downto 0);
    s_axi_bvalid  : out   std_logic;
    s_axi_bready  : in    std_logic;
    s_axi_araddr  : in    std_logic_vector(5 downto 0);
    s_axi_arvalid : in    std_logic;
    s_axi_arready : out   std_logic;
    s_axi_rdata   : out   std_logic_vector(31 downto 0);
    s_axi_rresp   : out   std_logic_vector(1 downto 0);
    s_axi_rvalid  : out   std_logic;
    s_axi_rready  : in    std_logic;
    -- SPI
    sclk          : out   std_logic;
    cs_n          : out   std_logic;
    mosi          : out   std_logic;
    miso          : in    std_logic;
    -- Interrupt: transfer done
    irq           : out   std_logic
  );
end entity spi_master_axi;

architecture placeholder of spi_master_axi is
begin
  s_axi_awready <= '0';
  s_axi_wready  <= '0';
  s_axi_bresp   <= "00";
  s_axi_bvalid  <= '0';
  s_axi_arready <= '0';
  s_axi_rdata   <= (others => '0');
  s_axi_rresp   <= "00";
  s_axi_rvalid  <= '0';
  sclk          <= '0';
  cs_n          <= '1';
  mosi          <= '0';
  irq           <= '0';
end architecture placeholder;
