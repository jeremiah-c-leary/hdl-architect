# IP trial log

## 2026-12-04

- Research (before the trial): IP-XACT holds bus interfaces and port maps
  (checked in a Xilinx component.xml), generics as model parameters with
  port widths that depend on them, and clocks per port (timingConstraint
  clockName) or, by Xilinx convention, per interface (ASSOCIATED_BUSIF,
  ASSOCIATED_RESET). FuseSoC cores have none of it; IP-XACT does not
  replace the cores (no dependencies, no tool flows). Editors: Kactus2
  (open source), Vivado's IP Packager (not to be required).
- The user: "I just realized how difficult this part is going to be ...
  It is one thing to draw boxes in a diagram and another to tie it to
  existing designs. Especially ones with generics." Generics left for
  later; the trial starts without them.
- The user, on Kactus2: "I am a little reticent about using Kactus2, but I
  suppose I should give it a chance to see what someone else has already
  done."
- Stand-in SPI master and four bus definitions written (README.md). Found
  while writing them, for later:
  1. A bus needs a name; HA has none for the pair (the bus is named after
     the driver port def: `Spi4WireController`). The abstract family
     (SPI) covers 3-wire and 4-wire, so it is not the bus.
  2. HA has no optional signals: every logical port is `required`, so an
     IP without `awprot` cannot map cleanly.
  3. Widths set by a port def attribute (`addr_width`) are left open in
     the abstraction definition.
  4. Not carried: the port defs' items (SpiTransfer, ...) and settings
     (a reset's `active`, a clock's `frequency_hz`).
- Kactus2 3.14.2 on Linux has to be built from source; the Qt6 packages
  need sudo (the user's call).
- Kactus2 3.14.2 built from source (the user installed the Qt6 packages
  with sudo): `~/tools/kactus2`, started with `~/tools/kactus2/run-kactus2`
  (sets its library path). 0 build errors; the VHDL import plugin is built.
- The user's questions while it built: IP-XACT as the database instead of
  JSON (no: IP-XACT has no actions, scenarios, requirements or estimates;
  it fits as the exchange format at the IP boundary); generate IP-XACT
  for HA's blocks alongside the cores (a good idea, logged); an IP's own
  SysML package (model JSON) in its folder, made from its component.xml
  and completed in HA 2 with actions and estimates (candidate 64).
- 10:27 Kactus2 started (the user). Before using it: "I'm starting to question
  the utility of IP-XACT if the goal is to have the JSON file. We will see
  what happens with kactus2."
- 10:31 Kactus2 crashed (the user): "kactus2 crashed on me. I have no idea how
  to load the file or do anything, really." About 5 minutes in. Its
  settings show the library still at Kactus2's own default, so the run
  did not get as far as HA's bus definitions. A kactus2 process (17828)
  was still running afterwards; left alone. Finding: for a newcomer
  Kactus2 is not usable without training, which is the adoption risk
  the user raised.
- 10:40 The import worked (checked in the file): component
  hdl-architect:flat:SPI:1.0 with all 23 ports, IP-XACT **2022**, saved in
  Kactus2's own library folder (~/tools/kactus2/Library), not the trial's:
  no default location was set. An earlier try (10:33) had made a bus
  definition by mistake (Mine:spi_dsn:SPI), not a component.
- 10:41 The user: "I now have a spi block diagram but no ports are shown."
  Kactus2's block shows bus interfaces only; plain ports are "ad-hoc" and
  hidden until ticked visible. Nothing says so on the screen.
- 10:44 Second crash (the user): Ports ▸ right-click ▸ New bus interface ▸
  Use existing bus definition crashed Kactus2. Suspected: our bus
  definitions are IP-XACT 2014, the component Kactus2 made is 2022.
- 10:44 Bus definitions rewritten as IP-XACT 2022 (Kactus2 writes 2022): the
  namespace, onMaster/onSlave renamed onInitiator/onTarget, the
  description moved after the version. Valid against Accellera's 2022
  schema. To test whether the 2014/2022 mix caused the crash.
- 10:47 The user: "I can't seem to load the SPI again. I will delete it and
  start over." (After the second crash the component would not open.)
- 10:52 Third crash, while trying to set the library's default location (the
  user: "trying to figure out how to set the default and it crashed
  again. How do I set the default location?"). Kactus2's settings now have
  an empty DefaultLocation, and the rtl folder added as a library
  location. In its source, the default is set by clicking a row's cell in
  the "Default" column (a check mark): nothing on screen says so.
- 10:55 Back where we were (the user): the default location set (to the
  trial folder), the component made again as hdl-architect:flat:SPI:2.0,
  23 ports, now saved in examples/ip_trial/hdl-architect/.
- 10:55 Fourth crash: the same step (Ports ▸ New bus interface ▸ Use existing
  bus definition), now with 2022 bus definitions, so the version mix was
  not the cause. Four crashes in about 30 minutes; no bus interface made
  yet. Possible cause: Kactus2 targets Qt 6.6.2, this build used Ubuntu's
  Qt 6.10.2.
- 10:56 Kactus2's terminal output at the crash (pasted by the user):
  `QWizard::setField: Couldn't write to property ''` (twice); help pages
  missing (general2022.html, wirePorts.html); and two failed connections
  in the Bus Interface Wizard: `No such signal
  BusDefinitionEditor::portRenamed(...)` and `No such slot
  BusInterfaceWizardBusDefinitionEditorPage::portRemoved(...)`. Checked in
  its source (3.14.2): the wizard's bus definition page connects to a
  signal and a slot that do not exist, so the wizard is out of step with
  the editor it uses. That is in Kactus2's own code, so its Windows build
  likely has it too; the Qt version is probably not the cause.
- 11:05 Decided by the user: **top down**. "We should define the port usages
  in HA and then map them to the IP. If we need a new port def, then we
  create one." The mapping is read from the model's side (each model
  signal ← an entity port), the table's Part B; filling it in by hand is
  not needed: "mapping is going to be a pain, and probably not an easy
  thing to automate except to have an agent do it." Open: "I'm not sure
  there is a cheap way to get the VHDL ports into HA without using a
  parser." Kactus2 dropped (four crashes on the bus interface step).
- 11:18 The user, after the hdlmap.json mockup ("I am feeling discouraged. I
  just can't see how this is going to be reasonable to work with"): "we
  handle user IP like we handle vendor IP and use a wrapper. So the
  SPI_MASTER is essentially a wrapper. We generate the entity and the
  architecture. The user then instantiates their IP in our architecture."
  (Option C.) It works today with nothing new: on a scratch copy, the
  scaffolder's spi_master.vhd skeleton with its tie-offs replaced by an
  instance of spi_master_axi (rename, invert, slice, open, three unused
  inputs) analyses and elaborates with GHDL. The leaf's .core would also
  list (or depend on) the IP's file.
- After the wrapper (the user, thinking aloud): "it seems we lose something
  by just having a wrapper ... maybe the new wrapper is the new top level
  of the IP ... maybe we need a UserIP part def. It shouldn't generate in
  the block directory. The .core handles all the files." Mockup of an IP
  folder (README, core, SysML package with the part def, the original
  VHDL and the wrapper as the IP's new top). The user: IP lives inside
  the design as a git submodule or svn external ("in the design, but
  outside the design's repo").
- Consequences (Claude): load by `[model] paths`; the scaffolder finds a
  block's core by folder, not by a project-named pattern; editing an IP
  from a design writes into another repo; the IP's port defs must be the
  same in every design, so **the IP question and the library question
  are the same: shared, versioned packages a design pulls in** (with 94a).
  Proposed next: a plain folder ip/spi_master in the drone standing in
  for a submodule, to see what breaks.
- 11:31 Break (the user): "I think I need a break."
- 11:36 Back from the break (the user): "the key with user IP is that it
  exists already and we do not need to generate it, we just need to
  instantiate it. The user IP must present all the information HA
  requires. If that is two or more files, that is fine." So no generated
  wrapper: the IP carries its own description files, and HA instantiates
  its entity directly.
- 12:03 The IP library and the bid (the user: "for a bid I would need to
  somehow pull in all the IP so it could be scanned?"; IP is "scattered
  across svn and git repos"). Proposed: a generated catalog (every IP's
  part def and estimates, no VHDL) for the bid; the IPs pulled in as
  submodules/externals at award; a hand-kept list of where IP lives.
  Checked in FuseSoC 2.4.6's installed source: a *library* syncs only as
  local, git or url (zip) (librarymanager.py), no SVN; but a *core* can
  name a provider, svn among them (url, revision, ignore_externals), and
  FuseSoC checks the core's files out of SVN when the core is used. So a
  git repo of thin .core files, each pointing at its IP by provider, is
  FuseSoC's own form of "the list of where IP lives" (as the public
  fusesoc-cores library does, from memory, not checked). No svn client
  on this machine.
- 12:05 The user: "yes, I think we need some example IP folders to see how
  this could work. We should be able to scaffold them up so they are
  consistent." Then: "start with spi_master only, use a new UserIp kind".
- 12:35 Built and tried on a scratch copy of the user's drone (the user's
  files untouched). What exists now:
  - **UserIp**, a new abstract part def in the library's part kinds
    (`part def UserIp :> ...` like VendorIp; no schema change).
  - **`ha new-ip SPI_MASTER`**: moves the part def drawn in the design into
    its own package (SpiMasterIp) in `ip/spi_master/spi_master.json`, makes
    it a UserIp, adds `import SpiMasterIp::*` to the design, applies the
    `ip` Copier template (README, `spi_master.core`, rtl/), and writes
    `spi_master.hdlmap.json` with every model signal and a blank entity port.
  - **`ha check-map SPI_MASTER`**: the map as a table from the model's
    side, every problem listed, exit 1 if any (a blank, a typo in a signal
    name, an IP output marked unused).
  - **`ha scaffold`**: uses the core in the IP's folder (nothing written in
    components/), adds the folder to the workspace's fusesoc.conf, and the
    container's core depends on `acme:ip:spi_master`. FuseSoC lists it.
  - **The container VHDL** instantiates `spi_master_lib.spi_master_axi`
    directly: renames, `prefix`, `not rst`, `(5 downto 0)`, unused model
    inputs as comments, `irq => open` with its reason. GHDL analyses the
    IP, a sibling and the subsystem.
  The agent's part (filling in the map) was played by Claude from the
  entity; it took one edit, 16 lines. The example folder is kept in
  `ip/spi_master/` here.
  Seen on the way:
  - The IP's package copies all the design's imports, including the
    design's own interfaces package (DroneControlFPGAInterfaces): this IP
    can't leave the drone until its port defs live in a shared library
    (candidate 94, the library question).
  - `ha scaffold`'s status table still warns for the vendor IP and the
    register file (unchanged from the drone trial's step 10).
- 12:44 The user: "it seems that I should do the `ha new-ip SPI_MASTER_NEW`
  and then load it into HA2. Then put all the ports on it." IP first,
  ports second. Changes for it:
  - `ha new-ip` with a name the model lacks makes a new, empty UserIp in
    its folder, importing only PartKinds; each port added in HA 2 imports
    its own port def's package (HA 2's add_port did this already).
  - `ha check-map NAME --fill` adds a blank for every model signal the
    map lacks and keeps the answers; blanks show as "? (to fill in)".
  - HA 2 no longer offers "Add UserIp…" or UserIp as a kind: a UserIp
    made on a sheet would have no folder.
  Tried on a scratch copy (HA 2's steps as `ha op`): the IP's package
  imported only PartKinds and PortDefs, so an IP made this way does not
  depend on the design's package, unlike the moved SPI_MASTER.
  A copy of the user's drone is in drone/ here to try it (not committed).
- (time not noted) The user: "there are two use cases for IP: 1) Bringing an existing
  IP into HA 2) Creating a new one from HA". Proposed IP mode in HA 2 (a
  banner with Load IP and Create IP; a window with the part def's tabs).
  Decided: every edit saves, in the IP's folder (no Save IP button); the
  IP list is `[ip] paths` in ha.toml; folders organise IP (groups); some
  port defs come from a shared library, and an IP may bring its own. Built
  on branch ip-mode: Create IP, the IP's drawing (left ports, block, right
  ports; right-click a side to add a port), Load IP.
- Later: "We need to make action defs local to the part def still." With
  global names, a copied IP cannot keep its action defs' names (the user's
  first crossbar already has ForwardWriteResponseX). Kept for now; to fix
  with package-scoped names. "we would have to copy within the IP library
  as that is where I would want to create another version of the xbar":
  built Copy IP (its own action defs renamed). Also: port Properties… in
  the IP window ("I can't seem to change the state of the reset"), and the
  IP window under the banner.
- The user made three IPs in IP mode (axi4lite_xbar_s1_m2, a copy
  axi4lite_xbar_s1_m3 with a third manager, SPI_MASTER_NEW) and placed all
  three in the drone. "If I had the three crossbars in the IP library the
  architecture would have gone quicker."
- 18:56 The user: "I'm thinking we have proven the IP methodology. there
  are some things to fix, but the IP method itself seems to be viable."
  Shown: an IP is a part def in its own package and folder, made top down
  (ports, actions) in HA 2 or from an existing part def (`ha new-ip`);
  existing HDL joins through an HDL map, and the container instantiates
  its entity directly (GHDL analysed it, 12:35); copies make versions; a
  design uses IP like any part def. Not shown yet: scaffolding a new-HDL
  IP into its own folder, and a design with IP-mode IPs compiled end to end.
  To fix: Description and Settings tabs, Resources tab, [Scaffold] for IP,
  check-map reading the entity, global names (action defs, versions),
  shared port def library, IP across designs (list, git/svn, versions).
