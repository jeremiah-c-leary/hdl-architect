"""User IP (the IP trial, 2026-12-04): core.ip_ops.make_user_ip moves a part
def into its own package. Since 2026-12-09 (the user: one layout for vendor
and user IP) a UserIp is a wrapped IP: `ha new-ip` writes the wrapper (the
entity in gen/rtl/, the architecture in rtl/, the IP's HDL in vendor/), and
its container instantiates the wrapper like any block. No HDL map."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from hdl_architect.core import ops
from hdl_architect.core.files import read_model_files, write_model_file
from hdl_architect.core.model import check_model, load_ir
from hdl_architect.core.new_design import create_design
from hdl_architect.core.ops import OpError
from hdl_architect.flow import user_ip
from hdl_architect.generators.vhdl import structural

TOP = "DroneFpga"
TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
IP_FILE = "ip/spi_master/sysml/spi_master.json"

PORTS = [
    {"name": "clk", "type": "ClockIn"},
    {"name": "rst", "type": "ResetIn"},
    {"name": "imu", "type": "Spi4WireController"},
]


@pytest.fixture
def design(tmp_path):
    """A top with clk, rst and imu, each bound to part `spi : SPI_MASTER`."""
    create_design(tmp_path, TOP)
    path = tmp_path / "sysml/drone_fpga.json"
    doc = json.loads(path.read_text())
    package = doc["package"]
    top = package["partDefs"][0]
    top["ports"] = [dict(p) for p in PORTS]
    top["parts"] = [{"name": "spi", "type": "SPI_MASTER"}]
    top["bindings"] = [{"ends": [p["name"], f"spi.{p['name']}"]} for p in PORTS]
    package["partDefs"].append(
        {
            "name": "SPI_MASTER",
            "specializes": ["Rtl"],
            "ports": [dict(p) for p in PORTS],
        }
    )
    write_model_file(path, doc)
    return tmp_path


def make_ip(folder: Path) -> ops.Result:
    docs = read_model_files([folder])
    model = ops.Model(docs)
    result = ops.run(
        model,
        "make_user_ip",
        {"def": "SPI_MASTER", "file": str(folder / IP_FILE), "package": "SpiMasterIp"},
    )
    (folder / IP_FILE).parent.mkdir(parents=True)
    for fid in result.changed:
        write_model_file(fid, docs[fid])
    return result


# ---------------------------------------------------------------- make_user_ip


def test_part_def_moves_to_its_own_package(design):
    make_ip(design)
    ip_doc = json.loads((design / IP_FILE).read_text())
    assert ip_doc["package"]["name"] == "SpiMasterIp"
    assert ip_doc["package"]["partDefs"][0]["specializes"] == ["UserIp"]
    design_doc = json.loads((design / "sysml/drone_fpga.json").read_text())
    names = [d["name"] for d in design_doc["package"]["partDefs"]]
    assert names == [TOP, TOP + "System"]
    imports = [i["name"] for i in design_doc["package"]["imports"]]
    assert "SpiMasterIp::*" in imports
    check_model([design])


def test_a_container_cannot_become_ip(design):
    docs = read_model_files([design])
    with pytest.raises(OpError):
        ops.run(
            ops.Model(docs),
            "make_user_ip",
            {"def": TOP, "file": str(design / "x.json"), "package": "TopIp"},
        )


# ---------------------------------------------------------------- the wrapper


def test_new_ip_writes_the_wrapper_and_no_map(design):
    pytest.importorskip("copier")
    settings = {"paths": [design], "templates": TEMPLATES}
    folder = design / "ip" / "spi_master"
    assert user_ip.make_ip_folder("SPI_MASTER", folder, settings) == 0
    assert (
        "entity spi_master is"
        in (folder / "gen" / "rtl" / "spi_master_ent.vhd").read_text()
    )
    assert (folder / "rtl" / "spi_master_rtl.vhd").is_file()
    assert (folder / "vendor").is_dir()
    core = (folder / "spi_master.core").read_text()
    files = "gen/rtl/spi_master_ent.vhd, gen/rtl/spi_master_comp_pkg.vhd"
    assert f"[{files}, rtl/spi_master_rtl.vhd]" in core
    assert not list(folder.glob("*.hdlmap.json"))


def test_its_container_instantiates_the_wrapper_by_the_models_names(design):
    make_ip(design)
    lines, problems = structural(load_ir([design], TOP))
    text = " ".join(" ".join(lines).split())  # alignment aside
    assert problems == []
    assert "u_spi : spi_master" in text
    assert "imu_csb => imu_csb" in text


# ---------------------------------------------------------------- IP first


def test_a_new_name_makes_an_empty_user_ip(design):
    docs = read_model_files([design])
    model = ops.Model(docs)
    file_id = str(design / "ip/new_spi/sysml/new_spi.json")
    result = ops.run(
        model,
        "make_user_ip",
        {"def": "NEW_SPI", "file": file_id, "package": "NewSpiIp"},
    )
    assert result.changed == [file_id]
    package = docs[file_id]["package"]
    assert package["partDefs"] == [{"name": "NEW_SPI", "specializes": ["UserIp"]}]
    assert package["imports"] == [{"name": "PartKinds::*"}]


# ---------------------------------------------------------------- HA 2's IP mode


def test_create_ip_makes_a_folder_with_a_clock_and_reset(design):
    docs = read_model_files([design])
    folder = str(design / "ip" / "xbar")
    result = ops.run(
        ops.Model(docs), "create_ip", {"name": "AxiXbar", "folder": folder}
    )
    file_id = f"{folder}/axi_xbar/sysml/axi_xbar.json"
    assert result.data == {"file": file_id, "def": "AxiXbar"}
    package = docs[file_id]["package"]
    assert package["name"] == "AxiXbarIp"
    definition = package["partDefs"][0]
    assert definition["specializes"] == ["Rtl"]
    assert [p["name"] for p in definition["ports"]] == ["clk", "rst"]
    assert {i["name"] for i in package["imports"]} == {"PartKinds::*", "PortDefs::*"}


def test_create_ip_with_existing_hdl_is_a_user_ip(design):
    docs = read_model_files([design])
    args = {"name": "SPI_OLD", "folder": str(design / "ip"), "hasHdl": True}
    result = ops.run(ops.Model(docs), "create_ip", args)
    definition = docs[result.data["file"]]["package"]["partDefs"][0]
    assert definition["specializes"] == ["UserIp"]


def test_create_ip_refuses_a_taken_package_or_bad_name(design):
    """A name another package uses is fine (decision 17); the IP's own
    package must be new."""
    docs = read_model_files([design])
    folder = str(design / "ip")
    ops.run(ops.Model(docs), "create_ip", {"name": TOP, "folder": folder})
    for name in (TOP, "2fast", ""):
        with pytest.raises(OpError):
            ops.run(ops.Model(docs), "create_ip", {"name": name, "folder": folder})


def test_ip_paths_join_the_model_paths(tmp_path):
    from hdl_architect.core import config

    (tmp_path / "ha.toml").write_text(
        '[model]\npaths = ["design"]\n[ip]\npaths = ["design/ip", "../shared_ip"]\n'
    )
    settings, _ = config.load(tmp_path / "ha.toml")
    paths = [Path(p).resolve() for p in settings["model"]["paths"]]
    assert paths == [
        (tmp_path / "design").resolve(),
        (tmp_path.parent / "shared_ip").resolve(),
    ]


def test_server_lists_ip_and_creates_its_folder(design):
    from hdl_architect.editor.server import Store

    ip_root = design / "ip"
    ip_root.mkdir()
    store = Store([design], [ip_root])
    bases = {p["file"]: p["version"] for p in store.scan()}
    code, answer = store.apply_op(
        {
            "op": "create_ip",
            "name": "AxiXbar",
            "folder": f"{ip_root}/xbar",
            "bases": bases,
        }
    )
    assert code == 200, answer
    assert (ip_root / "xbar" / "axi_xbar" / "sysml" / "axi_xbar.json").is_file()
    listed = store.ip_list()
    assert [ip["group"] for ip in listed["ips"]] == ["xbar"]
    assert listed["ips"][0]["folder"].endswith("ip/xbar/axi_xbar")


def xbar_ip(design: Path) -> dict:
    """An IP with an own action def, performed twice, and a flow."""
    docs = read_model_files([design])
    folder = str(design / "ip" / "xbar")
    result = ops.run(
        ops.Model(docs), "create_ip", {"name": "XBAR_S1_M2", "folder": folder}
    )
    package = docs[result.data["file"]]["package"]
    package["actionDefs"] = [{"name": "Forward"}]
    package["partDefs"][0]["performs"] = [
        {"name": "forwardM0", "type": "Forward"},
        {"name": "forwardM1", "type": "Forward"},
    ]
    return docs


def test_copy_ip_keeps_its_action_def_names_owned_by_the_copy(design):
    """Decision 17: each IP's action defs are its own, so a copy keeps their
    names; the package's ones it performs move inside the copy."""
    docs = xbar_ip(design)
    folder = str(design / "ip" / "xbar")
    args = {"def": "XBAR_S1_M2", "name": "XBAR_S1_M3", "folder": folder}
    model = ops.Model(docs)
    result = ops.run(model, "copy_ip", args)
    package = docs[result.data["file"]]["package"]
    copied = package["partDefs"][0]
    assert copied["name"] == "XBAR_S1_M3"
    assert {p["type"] for p in copied["performs"]} == {"Forward"}
    assert copied["actionDefs"] == [{"name": "Forward"}]
    assert "actionDefs" not in package
    assert [p["name"] for p in copied["ports"]] == ["clk", "rst"]
    original = docs[f"{folder}/xbar_s1_m2/sysml/xbar_s1_m2.json"]["package"]
    assert original["partDefs"][0]["performs"][0]["type"] == "Forward"
    model.reindex()
    owned = model.action_defs.get("XBAR_S1_M3::Forward")
    assert owned[2] is copied["actionDefs"][0]


def test_copy_ip_may_still_rename_an_action_def(design):
    docs = xbar_ip(design)
    folder = str(design / "ip" / "xbar")
    args = {"def": "XBAR_S1_M2", "name": "XBAR_S1_M3", "folder": folder}
    args["renames"] = {"Forward": "ForwardM3"}
    result = ops.run(ops.Model(docs), "copy_ip", args)
    copied = docs[result.data["file"]]["package"]["partDefs"][0]
    assert copied["actionDefs"] == [{"name": "ForwardM3"}]
    assert {p["type"] for p in copied["performs"]} == {"ForwardM3"}


def test_copy_ip_refuses_a_bad_rename_or_a_taken_package(design):
    docs = xbar_ip(design)
    base = {"def": "XBAR_S1_M2", "name": "XBAR_S1_M3", "folder": str(design / "ip")}
    for renames in ({"Nope": "X"}, {"Forward": "1bad"}):
        with pytest.raises(OpError):
            ops.run(ops.Model(docs), "copy_ip", {**base, "renames": renames})
    with pytest.raises(OpError, match="exists already"):
        ops.run(ops.Model(docs), "copy_ip", {**base, "name": "XBAR_S1_M2"})
