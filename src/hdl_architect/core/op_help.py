"""`ha op NAME --help`: what each model operation does, its arguments and
their shapes, and an example (the agent trials, 2026-12-13: every argument
shape was a guess, and `ha op NAME --help` printed the general help).

Written per operation, not generated, so that it can explain. The
operations the trials used have help here; the others print their
arguments and say that no help is written yet (they get it as they are
used). tests/test_op_help.py keeps each entry's arguments the operation's
own.
"""

from __future__ import annotations

from dataclasses import dataclass, field

VALUES_NOTE = (
    "A value is read as JSON when it parses (numbers, true, null, lists,\n"
    "objects), else as text. Quote JSON for the shell: windows='[...]'."
)


@dataclass(frozen=True)
class Argument:
    name: str
    shape: str  # the placeholder in the usage line: SHEET, JSON, ...
    text: str


@dataclass(frozen=True)
class OpHelp:
    summary: str  # one line: ha op --list
    arguments: tuple[Argument, ...]
    example: str
    more: str = ""  # what else to know, after the arguments
    see_also: tuple[str, ...] = field(default_factory=tuple)


def arg(name: str, shape: str, text: str) -> Argument:
    return Argument(name, shape, text)


SHEET = arg("sheet", "SHEET", "the part def whose sheet it is (default: [model] top)")
DEF = arg("def", "DEF", "the part def")
PERFORM_ON_SHEET = arg(
    "perform",
    "PERFORM",
    "the scenario: the sheet's perform usage (e.g. software_tunes_the_DAC)",
)
LEAF_ACTION = arg("action", "ACTION", "the action def")
ESTIMATE_FAMILY = "ZynqUltraScalePlusResources"


HELP: dict[str, OpHelp] = {
    # ------------------------------------------------------------ moving parts
    "move_into": OpHelp(
        "move part usages into a HW assembly or subsystem on the same sheet",
        (
            arg("sheet", "SHEET", "the part def whose sheet they are on now"),
            arg("parts", "PART,...", "the part usages to move (commas between)"),
            arg("into", "PART", "the HW assembly's or subsystem's part usage"),
        ),
        "ha op move_into sheet=SensorHubFpgaSystem parts=ALARM0,ALARM1 " "into=ALARMS",
        "One undo step. The moving parts' wires are deleted and wired again\n"
        "for where the parts are now: across the edge through an edge port\n"
        "of the same interface (<part>_<port>), reusing one already wired to\n"
        "the same outside end (a bus, clock or reset stays one port; the\n"
        "order of moves does not matter). Requirement allocations go with\n"
        "the part. Refused: a container with more than one part usage, a\n"
        "part on the wrong level (part_002), and (not yet supported) a part\n"
        "a scenario step is allocated to or a clock group path goes through.",
        ("move_out",),
    ),
    "move_out": OpHelp(
        "move part usages out of a HW assembly or subsystem, to the sheet above",
        (
            arg("sheet", "SHEET", "the HW assembly's or subsystem's part def"),
            arg("parts", "PART,...", "the part usages to move (commas between)"),
        ),
        "ha op move_out sheet=AlarmInputs parts=ALARM3",
        "One undo step. An edge port only the leaving parts used is removed\n"
        "and its wire made direct again; one another part inside still uses\n"
        "stays. A wire to a part that stays inside goes through an edge port.\n"
        "Requirement allocations go with the part.",
        ("move_into",),
    ),
    # ------------------------------------------------------------ the target
    "set_device": OpHelp(
        "make a device the FPGA's target",
        (
            arg("def", "FPGA", "the FPGA's part def (the top)"),
            arg("device", "DEVICE", "a device in the library (ha new --list-devices)"),
        ),
        "ha op set_device def=SensorHubFpga device=XCZU3EG",
        "If the FPGA has no margins yet, it gets its family's defaults\n"
        "(attribute resourceMargins), with an (automatic: ...) line.",
        ("ha report resources", "ha report devices"),
    ),
    "set_estimate": OpHelp(
        "give a leaf part def its resource estimate",
        (
            arg("def", "DEF", "a leaf part def (a block with parts sums its parts)"),
            arg(
                "family",
                "FAMILY",
                f"the device family's resources def, e.g. {ESTIMATE_FAMILY}",
            ),
            arg(
                "values",
                "JSON",
                'counts by resource, e.g. {"lut": 450, "ff": 400, "bram36": 1};\n'
                "missing ones are 0; none (or all 0) removes the estimate",
            ),
        ),
        f"ha op set_estimate def=UARTBRIDGE family={ESTIMATE_FAMILY} "
        'values=\'{"lut": 450, "ff": 400, "bram36": 1}\'',
        "The resource names are the family's: see the library's\n"
        "fpga_devices.json, or the columns of ha report resources.",
        ("ha report resources",),
    ),
    "set_part_number": OpHelp(
        "give a board part, a vendor IP or the FPGA its vendor's part number",
        (
            arg("def", "DEF", "a HwPart, VendorIp or FpgaPart part def"),
            arg("number", "TEXT", "the part number; empty takes it out"),
        ),
        "ha op set_part_number def=IMU2 number=EX-IMU6",
        "Shown in the part def window's [Datasheet] tab.",
        ("ha gen sdd",),
    ),
    "set_vendor_document": OpHelp(
        "add, change or remove one of a part's vendor documents",
        (
            arg("def", "DEF", "a HwPart, VendorIp or FpgaPart part def"),
            arg(
                "name",
                "NAME",
                "the document to change (document, document_2, ...);\n"
                "none: a new one",
            ),
            arg(
                "values",
                "JSON",
                "the fields to set: documentNumber, title, revision, date,\n"
                "source; a document left with none is removed",
            ),
        ),
        "ha op set_vendor_document def=IMU2 "
        'values=\'{"documentNumber": "EX-IMU6-DS", "title": "EX-IMU6 data sheet", '
        '"revision": "C", "date": "2026-03-01"}\'',
        "The SDD lists every part's documents in 2.3 (ha gen sdd).",
        ("ha gen sdd",),
    ),
    "define_interface_standard": OpHelp(
        "define an interface standard once (its document); edit one by its name",
        (
            arg("top", "TOP", "the FPGA (its interfaces package holds the standard)"),
            arg(
                "name",
                "NAME",
                "what ports pick it by: its document number, as a name "
                "(JEDEC JESD8C.01 -> JESD8C_01)",
            ),
            arg(
                "standardName",
                "TEXT",
                'the short name the SDD shows: "I2C", "DShot600"',
            ),
            arg("documentNumber", "TEXT", "the standard's document number"),
            arg("title", "TEXT", "the document's title"),
            arg("revision", "TEXT", "the document's revision"),
            arg("date", "DATE", "the document's date: YYYY-MM-DD, or YYYY-MM"),
            arg("source", "TEXT", "where it comes from (its publisher or a URL)"),
        ),
        "ha op define_interface_standard top=DroneControlFPGA name=UM10204 "
        "standardName=I2C documentNumber=UM10204 "
        "title='I2C-bus specification and user manual' revision=7.0 "
        "date=2021-10-01 source=NXP",
        "A metadata def specializing ProtocolStandard, in the design's\n"
        "interfaces package. An existing name gets the values given (the\n"
        "others are kept; field='' clears one), and every port that picks it\n"
        "follows. 2.2 lists the document.",
        ("ha op set_interface_standard", "ha gen sdd"),
    ),
    "set_interface_standard": OpHelp(
        "pick a hardware part's port's interface standard, and say if it is fixed",
        (
            arg("def", "DEF", "the part def (a HwPart's port owns the interface)"),
            arg("port", "PORT", "the port"),
            arg("standard", "NAME", "a standard defined once; leave out for none"),
            arg("fixed", "BOOL", "true: the device cannot change the interface"),
        ),
        "ha op set_interface_standard def=Barometer port=FPGA standard=UM10204 "
        "fixed=true",
        "Every part of that part def shares it. Neither given takes it off.\n"
        "The SDD's 4.3 shows the standard's short name and Fixed.",
        ("ha op define_interface_standard", "ha gen sdd"),
    ),
    "delete_interface_standard": OpHelp(
        "delete an interface standard no port picks",
        (arg("name", "NAME", "the standard"),),
        "ha op delete_interface_standard name=AN_1248",
        "Refused while a port picks it; the message says which.",
        ("ha op set_interface_standard",),
    ),
    "migrate_interface_standards": OpHelp(
        "turn ports' own standard fields into standards defined once",
        (arg("top", "TOP", "the FPGA (its interfaces package gets the standards)"),),
        "ha op migrate_interface_standards top=DroneControlFPGA",
        "For designs from before 2026-12-17, when each port carried the\n"
        "standard's fields itself. Identical ones become one standard, named\n"
        "by its document number; each port keeps its pick and Fixed.",
        ("ha gen sdd",),
    ),
    # ------------------------------------------------------------ parts and ports
    "set_doc": OpHelp(
        "set the description (SysML doc) of a definition or one of its ports",
        (
            arg("def", "DEF", "the definition"),
            arg("port", "PORT", "one of its ports (leave out: the definition itself)"),
            arg("text", "TEXT", "the description; leave out to remove it"),
        ),
        'ha op set_doc def=HOSTCONTROL text="The host\'s register-access chain."',
    ),
    "set_port_properties": OpHelp(
        "set a port's settings, its description, its HDL exclusion or standard",
        (
            DEF,
            arg("port", "PORT", "one of its ports"),
            arg(
                "settings",
                "JSON",
                "its interface's settings by name, e.g. "
                '{"frequency_hz": 100e6, "duty_cycle": 0.5};\n'
                "an enum takes its value's name, e.g. "
                '{"active": "low"}; null removes one.\n'
                "Each interface's settings: ha add-port --list",
            ),
            arg("excludeFromHdl", "true|false", "true: not in the VHDL"),
            arg("doc", "TEXT", "its description"),
            arg(
                "standard",
                "JSON",
                "its interface standard: easier with set_interface_standard",
            ),
        ),
        "ha op set_port_properties def=Oscillator port=OUT "
        'settings=\'{"frequency_hz": 100e6, "duty_cycle": 0.5}\'',
        see_also=("ha add-port --list", "ha op set_interface_standard --help"),
    ),
    "assign_net": OpHelp(
        "join a clock, reset or SYSREF port to a net (they are not wired)",
        (
            SHEET,
            arg("end", "PART.PORT|PORT", "the input to join (a sheet port: PORT)"),
            arg(
                "source",
                "PART.PORT|PORT",
                "the net's source: an output (e.g. OSC.OUT), or a sheet input;\n"
                "leave out to take the end off its net",
            ),
            arg("retype", "true|false", "true: a plain port becomes the net's input"),
        ),
        "ha op assign_net sheet=BoardSystem end=FPGA.clk source=OSC.OUT",
        "Clocks, resets and SYSREF are global nets: ha connect refuses them.\n"
        "Each input joins the net of one source; a source drives any number.",
    ),
    "set_interface_items": OpHelp(
        "say what an interface (port def) carries: its items",
        (
            arg("def", "PORTDEF", "the port def (either role of a named pair)"),
            arg(
                "items",
                "JSON",
                'every item, from the driving role\'s side: [{"name": "data",\n'
                '"direction": "out", "type": "ItemDef"}]; type is optional\n'
                "(a new item def is made next to the interface)",
            ),
        ),
        "ha op set_interface_items def=DshotOut "
        """items='[{"name": "throttle", "direction": "out"}]'""",
        "The list replaces the items it had. Given the other role (its\n"
        "conjugateOf), in and out are swapped for you. An item a part's\n"
        "action uses cannot be taken out.",
    ),
    "set_synchronous_to": OpHelp(
        "say which clock a port is synchronous to, or that it is asynchronous",
        (
            DEF,
            arg("port", "PORT", "the port (not a clock, reset or SYSREF)"),
            arg(
                "clock",
                "CLOCK",
                "a clock port of the same part def; leave out (or clock=null)\n"
                "for asynchronous, e.g. a synchronizer's input",
            ),
        ),
        "ha op set_synchronous_to def=ButtonSync port=btn_in",
        "A new port has no clock until this sets one (with --automatic, or\n"
        "in HA 2, it takes its part def's only clock). A reset or SYSREF\n"
        "says its clock with its clock_port setting instead\n"
        "(ha op set_port_properties).",
        ("ha check --activity clock-domain-crossing",),
    ),
    "add_clock_group": OpHelp(
        "a new, empty clock group of the FPGA (put clocks in it next)",
        (
            arg("def", "DEF", "the FPGA's part def"),
            arg("name", "NAME", "the group's name, e.g. SYS_CLK"),
        ),
        "ha op add_clock_group def=ButtonLedFpga name=SYS_CLK",
        "A clock group holds clocks that are synchronous to each other; a\n"
        "connection between two groups is a crossing to review\n"
        "(set_cdc_review). Then: set_clock_group puts each clock in it,\n"
        "set_clock_group_doc says why its clocks are synchronous.",
        ("ha op set_clock_group --help", "ha check --activity clock-domain-crossing"),
    ),
    "set_clock_group": OpHelp(
        "put a clock in a clock group (out of any other), or in none",
        (
            arg("def", "DEF", "the FPGA's part def"),
            arg(
                "clock",
                "CLOCK",
                "the clock: a path from the FPGA, e.g. clk or PLL.clk_out",
            ),
            arg("group", "GROUP", "the group (leave out: in no group)"),
        ),
        "ha op set_clock_group def=ButtonLedFpga clock=clk group=SYS_CLK",
        "The clocks to group are cdc_001's findings\n"
        "(ha check --activity clock-domain-crossing).",
    ),
    "set_clock_group_doc": OpHelp(
        "a clock group's justification: why its clocks are synchronous",
        (
            arg("def", "DEF", "the FPGA's part def"),
            arg("name", "NAME", "the group"),
            arg("doc", "TEXT", 'the justification ("" removes it)'),
        ),
        "ha op set_clock_group_doc def=ButtonLedFpga name=SYS_CLK "
        'doc="One oscillator; no other clock."',
    ),
    "rename_clock_group": OpHelp(
        "rename a clock group",
        (
            arg("def", "DEF", "the FPGA's part def"),
            arg("old", "NAME", "its name"),
            arg("new", "NAME", "the new name"),
        ),
        "ha op rename_clock_group def=ButtonLedFpga old=SYS_CLK new=MAIN_CLK",
    ),
    "delete_clock_group": OpHelp(
        "delete a clock group (its clocks are in no group again)",
        (
            arg("def", "DEF", "the FPGA's part def"),
            arg("name", "NAME", "the group"),
        ),
        "ha op delete_clock_group def=ButtonLedFpga name=SYS_CLK",
    ),
    "set_cdc_review": OpHelp(
        "review a clock domain crossing: its status and why",
        (
            arg("def", "DEF", "the FPGA's part def"),
            arg(
                "launch",
                "PATH",
                "where the crossing starts, a path from the FPGA, e.g. btn0",
            ),
            arg("capture", "PATH", "where it ends, e.g. BTN_SYNC.d"),
            arg(
                "status",
                "STATUS",
                "mitigated, notNeeded or needsFix (null: to review again)",
            ),
            arg("doc", "TEXT", "the justification"),
        ),
        "ha op set_cdc_review def=ButtonLedFpga launch=btn0 capture=BTN_SYNC.d "
        'status=mitigated doc="BTN_SYNC synchronizes it to clk."',
        "The crossings to review are cdc_003's findings, each LAUNCH ->\n"
        "CAPTURE (ha check --activity clock-domain-crossing).",
    ),
    "set_port_mitigation": OpHelp(
        "how a part copes with a crossing into its asynchronous port",
        (
            DEF,
            arg("port", "PORT", "an asynchronous port of it (set_synchronous_to)"),
            arg(
                "mitigation",
                "MITIGATION",
                "synchronizer, handshake, fifo or other (leave out: not said)",
            ),
            arg("reason", "TEXT", 'why, or how ("" removes it)'),
        ),
        "ha op set_port_mitigation def=BitSync port=d mitigation=synchronizer "
        'reason="Two flip-flops on clk."',
        "Said once on the port, for every crossing into it (cdc_004). A\n"
        "ClockDomainCrossing part (set_clock_domain_crossing) says how in\n"
        "its description instead.",
    ),
    "set_clock_domain_crossing": OpHelp(
        "say a part def crosses clock domains on purpose (:> ClockDomainCrossing)",
        (
            DEF,
            arg("crossing", "true|false", "true: it crosses on purpose; false: not"),
        ),
        "ha op set_clock_domain_crossing def=ResetSync crossing=true",
        "For a part that takes clocks of different groups, e.g. a FIFO\n"
        "between two clocks (cdc_005). It says how it copes in its\n"
        "description (set_doc); its ports' mitigations are removed.",
    ),
    "set_crossbar": OpHelp(
        "make a part def a crossbar (:> Crossbar), or not",
        (
            DEF,
            arg("crossbar", "true|false", "true makes it a crossbar; false, not"),
        ),
        "ha op set_crossbar def=REGXBAR crossbar=true",
        "A crossbar takes register access in on its subordinate port (e.g.\n"
        "Axi4LiteSubordinate) and passes it on out of its manager ports (e.g.\n"
        "Axi4LiteManager), one address window per manager port; the windows\n"
        "go on those ports' connections (set_windows).",
        ("ha op set_windows --help", "ha report addresses"),
    ),
    "set_bus_bridge": OpHelp(
        "make a part def a bus bridge (:> BusBridge), or not",
        (
            DEF,
            arg("bridge", "true|false", "true makes it a bus bridge; false, not"),
        ),
        "ha op set_bus_bridge def=AxilClockConverter bridge=true",
        "A bus bridge passes register access from its subordinate port\n"
        "straight out of its one manager port, at the same addresses (a\n"
        "clock-domain, width or protocol converter). The memory map passes\n"
        "through it: what it reaches is in the window that reaches it.",
        ("ha op set_crossbar --help", "ha report addresses"),
    ),
    "add_part_def": OpHelp(
        "add a part def of a kind, used by no part yet",
        (
            arg("top", "TOP", "whose package it goes in (the design's top)"),
            arg("name", "NAME", "its name, e.g. AdcSpi"),
            arg("kind", "KIND", "its kind (ha add-part-def --list)"),
        ),
        "ha op add_part_def top=SensorHubFpga name=AdcSpi kind=Rtl",
        "ha add-part-def NAME --kind KIND does the same; add_part with def=\n"
        "NAME (ha add-part-usage) then makes each part of it.",
        ("ha add-part-def --help", "ha add-part-usage --help"),
    ),
    "new_port": OpHelp(
        "add a port with its interface, settings and description",
        (
            DEF,
            arg("name", "NAME", "the port's name"),
            arg("type", "INTERFACE", "its interface (a port def); leave out: none yet"),
            arg(
                "settings",
                "JSON",
                'the interface\'s settings, e.g. {"bits": 8} for a BitsIn;\n'
                "a name it does not have is refused with the ones it has",
            ),
            arg("excludeFromHdl", "true|false", "true: a port the HDL leaves out"),
            arg("doc", "TEXT", "its description"),
        ),
        "ha op new_port def=SensorHubFpga name=uart type=UartDte",
        "ha add-port DEF.PORT --type INTERFACE does the same for the common case.",
        ("ha add-port --help",),
    ),
    "connect_new": OpHelp(
        "connect two ends, either of which may be a new port",
        (
            SHEET,
            arg(
                "a",
                "END",
                'PART.PORT, a sheet port, or a new one: {"new": PART, "name": NAME}',
            ),
            arg(
                "b", "END", 'the same; {"new": null, "name": NAME} is a new sheet port'
            ),
        ),
        "ha op connect_new sheet=SensorHubFpga a=UART_BRIDGE.regs_m "
        'b=\'{"new": "REG_XBAR", "name": "regs_s"}\'',
        "A new port takes the interface that matches the other end.",
        ("ha connect --help",),
    ),
    # ------------------------------------------------------------ registers
    "set_root": OpHelp(
        "make a manager port the root of a memory map",
        (
            DEF,
            arg("port", "PORT", "its memory-mapped manager port"),
            arg("name", "NAME", "the map's name (leave out: after the part and port)"),
            arg(
                "base",
                "N",
                "the map's base address in bytes, decimal (JSON has no hex)",
            ),
        ),
        "ha op set_root def=UARTBRIDGE port=regs_m base=0",
        "",
        ("ha report addresses",),
    ),
    "set_windows": OpHelp(
        "give connections their address windows",
        (
            arg(
                "sheet",
                "SHEET",
                "the part def that owns the connections: the sheet where the\n"
                "wire is drawn, which may be above the crossbar's own",
            ),
            arg(
                "windows",
                "JSON",
                'a list; each window is {"ends": [A, B], "base": N, "size": N}.\n'
                "A and B are the connection's two ends as written on that sheet\n"
                "(PART.PORT, or a sheet port), either way round. base and size\n"
                "are bytes, in decimal (0x1000 is 4096). No base clears it.",
            ),
        ),
        "ha op set_windows sheet=SensorHubFpga "
        'windows=\'[{"ends": ["HOST_CONTROL.adc0_regs", "ADC_ACQ.adc0_regs"], '
        '"base": 0, "size": 4096}]\'',
        "Connections not named keep their windows. ha report addresses says\n"
        "which connections still need one.",
        ("ha report addresses",),
    ),
    # ------------------------------------------------------------ interfaces and items
    "add_interface": OpHelp(
        "define a new interface (a port def and its mirror role)",
        (
            arg(
                "top",
                "TOP",
                "the design's top (the interface goes in its interfaces package)",
            ),
            arg("family", "FAMILY", "its family, e.g. Discrete (made if new)"),
            arg("driver", "NAME", "the driving role's name, e.g. Bits8Out"),
            arg("mirror", "NAME", "the other role's name, e.g. Bits8In"),
            arg(
                "signals",
                "JSON",
                "the driving role's signals:\n"
                '[{"name": N, "direction": "in"|"out", "width": W?}]',
            ),
            arg("familyDoc", "TEXT", "the new family's description"),
            arg("doc", "TEXT", "the interface's description"),
            arg("settings", "JSON", '[{"name": N, "type": T, "default": V?}]'),
        ),
        "ha op add_interface top=SensorHubFpga family=Discrete driver=Bits8Out "
        'mirror=Bits8In signals=\'[{"name": "val", "direction": "out", "width": 8}]\'',
    ),
    "set_interface_attributes": OpHelp(
        "change the signals and settings of one of the design's interfaces",
        (
            arg("def", "INTERFACE", "the interface (either role)"),
            arg(
                "signals", "JSON", '[{"name": N, "direction": "in"|"out", "width": W?}]'
            ),
            arg("settings", "JSON", '[{"name": N, "type": T, "default": V?}]'),
        ),
        'ha op set_interface_attributes def=Bits8Out signals=\'[{"name": "val", '
        '"direction": "out", "width": 8}]\'',
        "Given the mirror role, the signals are from its side. Not for the\n"
        "library's interfaces.",
    ),
    "add_item_def": OpHelp(
        "define a new item def (what a port or an action carries)",
        (
            arg("top", "TOP", "the design's top, or an IP's part def"),
            arg("name", "NAME", "the item def's name"),
            arg("doc", "TEXT", "its description"),
            arg(
                "specializes", "ITEMDEF", "the item def it is a kind of, e.g. SpiWrite"
            ),
        ),
        "ha op add_item_def top=DacTuneFpga name=DacRegisterWrite specializes=SpiWrite",
    ),
    "delete_item_def": OpHelp(
        "delete one of the design's item defs",
        (arg("name", "ITEMDEF", "the item def"),),
        "ha op delete_item_def name=DacRegisterWrite",
        "Refused while anything is typed by it; those are named.",
    ),
    "add_item_attribute": OpHelp(
        "give one of the design's item defs an attribute (an Integer)",
        (
            arg("def", "ITEMDEF", "the item def"),
            arg("name", "NAME", "the attribute's name"),
            arg("doc", "TEXT", "its description"),
        ),
        "ha op add_item_attribute def=DacRegisterWrite name=register",
        "For a library item def, make a kind of it in your design first:\n"
        "ha op add_item_def top=TOP name=NAME specializes=LIBRARYDEF.",
    ),
    "delete_item_attribute": OpHelp(
        "remove an attribute from one of the design's item defs",
        (
            arg("def", "ITEMDEF", "the item def"),
            arg("name", "NAME", "the attribute"),
        ),
        "ha op delete_item_attribute def=DacRegisterWrite name=register",
        "The values items gave it go too.",
    ),
    "delete_port_item": OpHelp(
        "a port no longer carries an item",
        (
            DEF,
            arg("item", "PORT.ITEM", "the port and its item"),
        ),
        "ha op delete_port_item def=DacTuneFpga item=start_tune.assertion_2",
    ),
    # ------------------------------------------------------------ action defs
    "add_action_def": OpHelp(
        "add an action def to a part def (what the block does)",
        (
            DEF,
            arg("name", "NAME", "the action def's name (new within the part def)"),
            arg("doc", "TEXT", "its description"),
        ),
        "ha op add_action_def def=DACCTRL name=TuneDac",
        "It is performed by nothing yet: ha op add_perform.",
        ("ha op add_perform --help",),
    ),
    "delete_action_def": OpHelp(
        "delete an action def nothing performs or uses",
        (arg("name", "ACTION", "the action def (DEF::Action if two share the name)"),),
        "ha op delete_action_def name=TuneDac",
    ),
    "add_perform": OpHelp(
        "a part def performs an action def",
        (
            DEF,
            arg(
                "action",
                "ACTION",
                "the action def (made in the part def's package if none)",
            ),
            arg(
                "name",
                "NAME",
                "the perform usage's name (leave out: TuneDac -> tuneDac)",
            ),
        ),
        "ha op add_perform def=DACCTRL action=TuneDac",
    ),
    "add_part_action": OpHelp(
        "a part def performs an action def, each of its items by a port",
        (
            DEF,
            arg("action", "ACTION", "the action def (made if new)"),
            arg("name", "NAME", "the perform usage (leave out: TuneDac -> tuneDac)"),
            arg(
                "ports",
                "JSON",
                "which port each of the action def's items travels by:\n"
                '{"item": "port"} (the port\'s item of the same name), or\n'
                '{"item": {"port": PORT, "portItem": NAME}}',
            ),
        ),
        "ha op add_part_action def=ResetSync action=AssertReset "
        'ports=\'{"applied": {"port": "arst_n", "portItem": "assertion"}}\'',
        "Each port must carry its item that way (checked before any change);\n"
        "what a port carries: ha op set_interface_items --help. A leaf\n"
        "action def with Steps (set_action_body) needs no ports: its steps\n"
        "say them; then ha op add_perform is enough.",
        ("ha op add_perform --help", "ha op set_action_body --help"),
    ),
    "delete_perform": OpHelp(
        "a part def no longer performs an action (the action def stays)",
        (
            DEF,
            arg("perform", "PERFORM", "the perform usage"),
        ),
        "ha op delete_perform def=DACCTRL perform=tuneDac",
    ),
    "add_action_item": OpHelp(
        "give an action def an item it takes in or gives out",
        (
            LEAF_ACTION,
            arg("name", "NAME", "the item's name"),
            arg("direction", "in|out", "in: it gets it; out: it gives it"),
            arg(
                "type",
                "ITEMDEF",
                "its item def (made in the action def's package if none)",
            ),
        ),
        "ha op add_action_item action=TuneDac name=prepare direction=in type=Assert",
    ),
    "delete_action_item": OpHelp(
        "delete an action def's item and what refers to it",
        (
            LEAF_ACTION,
            arg("item", "ITEM", "the item"),
        ),
        "ha op delete_action_item action=TuneDac item=prepare",
    ),
    "set_item_port": OpHelp(
        "say which port an item of a performed action uses",
        (
            DEF,
            arg("perform", "PERFORM", "the part def's perform usage"),
            arg("item", "ITEM", "the action's item"),
            arg("port", "PORT", "the part def's port (leave out: no port)"),
            arg(
                "portItem",
                "PORTITEM",
                "the port's item that carries it (leave out: one of the same\n"
                "name and direction, added if the port has none)",
            ),
        ),
        "ha op set_item_port def=DACCTRL perform=tuneDac item=prepare "
        "port=prepare_tune portItem=assertion",
    ),
    "add_action_line": OpHelp(
        "a performed action gets or gives a port's item",
        (
            DEF,
            arg("perform", "PERFORM", "the part def's perform usage"),
            arg("direction", "in|out", "in: the action gets it; out: gives it"),
            arg("port", "PORT", "the port"),
            arg("portItem", "PORTITEM", "the port's item"),
        ),
        "ha op add_action_line def=DACCTRL perform=writeTuneMode direction=in "
        "port=prepare_tune portItem=assertion",
    ),
    # ------------------------------------------------------------ a leaf's body
    "add_body_item": OpHelp(
        "a new internal item of an action def (one its steps send)",
        (
            LEAF_ACTION,
            arg("type", "ITEMDEF", "its item def"),
            arg("name", "NAME", "its name (leave out: the item def's, lower first)"),
        ),
        "ha op add_body_item action=TuneDac type=SpiWrite name=tuneMode",
    ),
    "set_body_item": OpHelp(
        "change an internal item: its name, item def or values",
        (
            LEAF_ACTION,
            arg("item", "ITEM", "the item"),
            arg("name", "NAME", "a new name"),
            arg("type", "ITEMDEF", "another item def"),
            arg(
                "values",
                "JSON",
                'a number per attribute of its item def, e.g. {"register": 3,\n'
                '"data": 255}; null clears one',
            ),
        ),
        "ha op set_body_item action=TuneDac item=tuneMode "
        'values=\'{"register": 3, "data": 255}\'',
    ),
    "delete_body_item": OpHelp(
        "delete an internal item and the steps that send it",
        (
            LEAF_ACTION,
            arg("item", "ITEM", "the item"),
        ),
        "ha op delete_body_item action=TuneDac item=tuneMode",
    ),
    "set_action_body": OpHelp(
        "set a leaf action def's steps, in order (replaces them all)",
        (
            LEAF_ACTION,
            arg(
                "steps",
                "JSON",
                "a list of steps; each is one of\n"
                '  {"accept": ITEMDEF, "via": PORT}   wait for an item on a port\n'
                '  {"send": ITEM, "via": PORT}        send an internal item\n'
                '  {"doc": TEXT}                      do something inside, no port\n'
                '  {"fork": [STEP, STEP, ...]}        sends (or internal) together\n'
                '  {"loop": [STEP, ...]}              repeat these steps\n'
                "[] removes the body",
            ),
        ),
        'ha op set_action_body action=TuneDac steps=\'[{"loop": ['
        '{"accept": "Assert", "via": "prepare_tune"}, '
        '{"send": "tuneMode", "via": "dac_spi"}]}]\'',
        "ITEM is one of the action's internal items (add_body_item); PORT is\n"
        "a port of the part def that performs it.",
        ("ha op add_body_item --help",),
    ),
    # ------------------------------------------------------------ scenarios
    "add_action": OpHelp(
        "a new scenario: the sheet performs a new action def",
        (
            SHEET,
            arg("name", "TEXT", 'readable text: "Software tunes the DAC"'),
            arg("group", "JSON", 'the group it is filed in, e.g. ["Bring-up"]'),
        ),
        'ha op add_action sheet=DacTuneFpga name="Software tunes the DAC"',
        "Its perform usage is named from the text: software_tunes_the_DAC.",
    ),
    "set_action_properties": OpHelp(
        "a scenario's name, description, group or Gherkin rows",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg("name", "TEXT", 'readable text: "Software tunes the DAC"'),
            arg("doc", "TEXT", "its description: free text the rows do not say"),
            arg("group", "JSON", 'the group it is filed in, e.g. ["Bring-up"]'),
            arg("gherkin", "JSON", "its Gherkin rows, as set_gherkin's rows="),
        ),
        "ha op set_action_properties sheet=DacTuneFpga "
        'perform=software_tunes_the_DAC doc="Given ... When ... Then ..."',
        "Only what is given changes. A new name renames the action def\n"
        "(named from the text); its perform usage, which requirements and\n"
        "steps name, keeps its name: perform= stays the same.",
    ),
    "set_gherkin": OpHelp(
        "a scenario's Gherkin: its Given/When/Then rows, in order",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg(
                "rows",
                "JSON",
                'every row, in order: {"keyword", "statement", "context"?};\n'
                "keyword Given, When, Then or And; context a port of the FPGA\n"
                '(BUTTON) or of a hard block on its sheet (PS.FPD_CSR_1), ""\n'
                "for the FPGA itself, left out on a Given",
            ),
        ),
        "ha op set_gherkin sheet=DacTuneFpga perform=software_tunes_the_DAC "
        'rows=\'[{"keyword": "Given", "statement": "The FPGA is out of reset"}, '
        '{"keyword": "When", "statement": "Software starts a tune", '
        '"context": "start_tune"}]\'',
        "The rows replace the scenario's Gherkin (rows=[] removes it). A When,\n"
        "or an And under it, names a port a stimulus arrives by; a Then, or an\n"
        "And under it, a port a result is seen at (ha check --activity\n"
        "define-behaviour says which do not).",
    ),
    "allocate_requirement": OpHelp(
        "trace a requirement to a scenario, a part usage or a part def",
        (
            arg("top", "TOP", "the FPGA (default: [model] top)"),
            arg(
                "requirement",
                "ID",
                "the requirement: its ID (BL-01) or its name (BL_01)",
            ),
            arg(
                "to",
                "PERFORM|PATH",
                "a scenario (its perform usage) or a part usage (a path\n"
                "from the FPGA, e.g. BTN_SYNC)",
            ),
            arg("def", "DEF", "instead of to: a part def (every usage of it)"),
        ),
        "ha op allocate_requirement requirement=BL-03 to=BTN_SYNC",
        "The requirements come from ha import-requirements; the ones not\n"
        "traced yet are requirement_002's findings\n"
        "(ha check --activity trace-requirements).",
        ("ha op remove_requirement_allocation --help",),
    ),
    "remove_requirement_allocation": OpHelp(
        "take a requirement's allocation off",
        (
            arg("top", "TOP", "the FPGA (default: [model] top)"),
            arg("requirement", "ID", "its ID (BL-01) or its name (BL_01)"),
            arg("to", "PERFORM|PATH", "as in allocate_requirement"),
            arg("def", "DEF", "as in allocate_requirement"),
        ),
        "ha op remove_requirement_allocation requirement=BL-03 to=BTN_SYNC",
    ),
    "add_step": OpHelp(
        "add a step, done by one of the sheet's parts, to a scenario",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg("name", "NAME", "the step's name, e.g. writeBandSelect"),
            arg("part", "PART", "the sheet's part that does it"),
            arg("action", "ACTION", "its action def (leave out: named after the step)"),
            arg("performedAs", "PERFORM", "which of the part def's perform usages"),
        ),
        "ha op add_step sheet=DacTuneFpga perform=software_tunes_the_DAC "
        "name=writeBandSelect part=DAC_CTRL action=WriteBandSelect",
    ),
    "delete_step": OpHelp(
        "delete a step from a scenario",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg("step", "STEP", "the step"),
        ),
        "ha op delete_step sheet=DacTuneFpga perform=software_tunes_the_DAC "
        "step=tuneDac",
    ),
    "walk_step": OpHelp(
        "follow a scenario to the next part: add the action it does there",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg(
                "from",
                "JSON",
                '{"step": STEP, "port": PORT}: the step it leaves and its port;\n'
                '{"step": null, "port": PORT} starts at a sheet port',
            ),
            arg("at", "JSON", '{"part": PART, "port": PORT}: where it arrives'),
            arg("action", "ACTION", "the action def the part performs there"),
            arg("exit", "PORT", "the port it leaves by (to the sheet's own port)"),
            arg("performedAs", "PERFORM", "which of the part def's perform usages"),
        ),
        "ha op walk_step sheet=DacTuneFpga perform=software_tunes_the_DAC "
        'from=\'{"step": null, "port": "prepare_tune"}\' '
        'at=\'{"part": "DAC_CTRL", "port": "prepare_tune"}\' action=TuneDac',
    ),
    "set_action_end": OpHelp(
        "set one step's in or out line: its port and that port's item",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg("step", "STEP", "the step"),
            arg("direction", "in|out", "its in or its out line"),
            arg("item", "ITEM", "the action's item"),
            arg("port", "PORT", "the port (leave out: no port)"),
            arg("portItem", "PORTITEM", "the port's item that carries it"),
            arg("newPortItem", "NAME", "a new port item of this name"),
            arg("replaces", "ITEM", "the item this line had before"),
        ),
        "ha op set_action_end sheet=DacTuneFpga perform=software_tunes_the_DAC "
        "step=startTune direction=in item=start port=start_tune portItem=assertion",
    ),
    "link_actions": OpHelp(
        "work out the links of a scenario's lines that have none",
        (SHEET, PERFORM_ON_SHEET),
        "ha op link_actions sheet=DacTuneFpga perform=software_tunes_the_DAC",
        "Run it after wires change.",
    ),
    "set_hop": OpHelp(
        "link two steps of a scenario by an item (making actions if needed)",
        (
            SHEET,
            PERFORM_ON_SHEET,
            arg(
                "source",
                "JSON",
                '{"step": STEP, "port": PORT, "item": ITEM?, "new": {"part": P,\n'
                '"action": A}?}: where the item leaves',
            ),
            arg("target", "JSON", "the same: where it arrives"),
            arg("item", "JSON", '{"name": NAME, "type": ITEMDEF}'),
        ),
        "ha op set_hop sheet=DacTuneFpga perform=software_tunes_the_DAC "
        'source=\'{"step": "decode", "port": "cmd"}\' '
        'target=\'{"step": "tuneDac", "port": "prepare_tune"}\' '
        'item=\'{"name": "prepare", "type": "Assert"}\'',
    ),
}


# ---------------------------------------------------------------- printing


def usage_line(name: str, required: list[str], optional: list[str]) -> str:
    shapes = shapes_of(name)
    words = [f"{key}={shapes.get(key, key.upper())}" for key in required]
    words += [f"[{key}={shapes.get(key, key.upper())}]" for key in optional]
    return f"usage: ha op {name} " + " ".join(words)


def shapes_of(name: str) -> dict[str, str]:
    written = HELP.get(name)
    if written is None:
        return {}
    return {argument.name: argument.shape for argument in written.arguments}


def help_text(name: str, required: list[str], optional: list[str]) -> str:
    """What `ha op NAME --help` prints."""
    lines = [usage_line(name, required, optional), ""]
    written = HELP.get(name)
    if written is None:
        lines += unwritten_help(name)
    else:
        lines += written_help(written)
    lines += ["", VALUES_NOTE]
    return "\n".join(lines)


def written_help(written: OpHelp) -> list[str]:
    lines = [sentence(written.summary), ""]
    width = max(len(argument.name) for argument in written.arguments)
    for argument in written.arguments:
        lines += argument_lines(argument, width)
    if written.more:
        lines += ["", *written.more.splitlines()]
    lines += ["", "Example:", f"  {written.example}"]
    if written.see_also:
        lines += ["", "See also: " + "; ".join(written.see_also)]
    return lines


def argument_lines(argument: Argument, width: int) -> list[str]:
    text = argument.text.splitlines()
    indent = " " * (width + 4)
    first = f"  {argument.name.ljust(width)}  {text[0]}"
    return [first, *(indent + line for line in text[1:])]


def unwritten_help(name: str) -> list[str]:
    return [
        f"No help is written for {name} yet: its arguments are in the usage",
        "line above (in [ ] if optional). docs/ha2.md describes what HA 2",
        "does with it.",
    ]


def sentence(summary: str) -> str:
    return summary[0].upper() + summary[1:] + "."


def summary_of(name: str) -> str:
    written = HELP.get(name)
    return written.summary if written else ""


def help_hint(name: str) -> str:
    """The pointer a refused argument ends with."""
    return f"(ha op {name} --help)"
