"""Resource estimates: the roll-up, the fit against the target device, and
`ha report resources` (on a frozen copy of the Wi-Fi example, and on changed
copies of it)."""

import json
import shutil
from pathlib import Path

import pytest

from hdl_architect.cli import main as ha
from hdl_architect.core.model import ModelError, load_ir
from hdl_architect.core.resources import resource_report

# A frozen copy of the Wi-Fi example with its device, margins and estimates:
# the tests must not depend on the example, which the user edits in HA 2.
WIFI = Path(__file__).resolve().parent / "ha2" / "fixtures" / "wifi_router_estimates"
TOP = "WifiPacketRouterFpga"
SUBSYSTEMS = "wifi_packet_router_subsystems.json"
FPGA = "wifi_packet_router_fpga.json"


@pytest.fixture
def wifi_copy(tmp_path):
    shutil.copytree(WIFI, tmp_path / "wifi")
    return tmp_path / "wifi"


def change_def(model_dir: Path, file: str, name: str, change) -> None:
    """Apply `change(part_def)` to one part def of a copied model file."""
    path = model_dir / file
    doc = json.loads(path.read_text())
    definition = next(d for d in doc["package"]["partDefs"] if d["name"] == name)
    change(definition)
    path.write_text(json.dumps(doc, indent=2))


def estimate_of(definition: dict) -> dict:
    return next(a for a in definition["attributes"] if "Estimate" in a["name"])


def remove_estimate(definition: dict) -> None:
    definition["attributes"].remove(estimate_of(definition))


def test_the_wifi_design_rolls_up_and_fits():
    report = resource_report([WIFI], TOP)
    assert report.target.device == "XCZU9EG"
    assert report.target.capacity["lut"] == 274080
    assert report.top.used == {
        "lut": 960,
        "ff": 812,
        "bram36": 0,
        "uram": 0,
        "dsp48": 0,
        "gth": 0,
        "gty": 0,
    }
    assert report.over_capacity() == []
    assert report.not_estimated() == []
    assert report.problems == []


def test_a_block_with_parts_is_the_sum_of_its_parts():
    report = resource_report([WIFI], TOP)
    clock_reset = next(
        c for c in report.top.children if c.path.endswith("CLK_RST_CTRL")
    )
    assert clock_reset.used["lut"] == clock_reset.children[0].used["lut"] == 10


def test_a_block_without_an_estimate_is_listed_and_counts_zero(wifi_copy):
    change_def(wifi_copy, SUBSYSTEMS, "Uart", remove_estimate)
    report = resource_report([wifi_copy], TOP)
    assert report.not_estimated() == [f"{TOP}.uart"]
    assert report.top.used["lut"] == 960 - 250


def test_a_design_that_does_not_fit(wifi_copy, capsys):
    change_def(
        wifi_copy,
        SUBSYSTEMS,
        "Uart",
        lambda d: estimate_of(d)["redefines"].update(lut=300000),
    )
    assert resource_report([wifi_copy], TOP).over_capacity() == ["lut"]
    exit_code = ha(["report", "resources", "--path", str(wifi_copy), "--top", TOP])
    assert exit_code == 1
    assert "warning: lut: the design needs more than the device has" in (
        capsys.readouterr().out
    )


def test_an_fpga_without_a_target_device(wifi_copy, capsys):
    change_def(wifi_copy, FPGA, TOP, remove_device)
    with pytest.raises(ModelError, match="no target device"):
        resource_report([wifi_copy], TOP)
    assert ha(["report", "resources", "--path", str(wifi_copy), "--top", TOP]) == 1
    assert "no target device" in capsys.readouterr().err


def remove_device(definition: dict) -> None:
    definition["attributes"] = [
        a for a in definition["attributes"] if a["name"] != "device"
    ]


def test_without_a_target_the_devices_are_the_library_s_one_family(wifi_copy, capsys):
    """A new design may have no device yet: the comparison still lists the
    family's devices, so HA 2 can offer the first choice."""
    from hdl_architect.core.resources import device_fits, smallest_fit

    change_def(wifi_copy, FPGA, TOP, remove_device)
    report, fits = device_fits([wifi_copy], TOP)
    assert report.target.device == ""
    assert report.target.family == "ZynqUltraScalePlusResources"
    assert len(fits) == 25
    assert smallest_fit(fits) == "XCZU1CG"
    assert ha(["report", "devices", "--path", str(wifi_copy), "--top", TOP]) == 0
    assert "no target device yet" in capsys.readouterr().out


def test_without_a_target_the_server_says_so(wifi_copy):
    from hdl_architect.editor.server import Store

    change_def(wifi_copy, FPGA, TOP, remove_device)
    report = Store([wifi_copy]).resources(TOP)
    assert report["noDevice"] is True
    assert "no target device" in report["error"]


def add_estimate(definition: dict) -> None:
    definition.setdefault("attributes", []).append(
        {
            "name": "zynqUltraScalePlusEstimate",
            "type": "ZynqUltraScalePlusResources",
            "redefines": {"lut": 999},
        }
    )


def test_a_block_with_parts_may_not_have_an_estimate(wifi_copy, capsys):
    change_def(wifi_copy, FPGA, "CLKRSTCTRL", add_estimate)
    report = resource_report([wifi_copy], TOP)
    assert report.top.used["lut"] == 960
    assert len(report.problems) == 1
    assert "CLK_RST_CTRL (CLKRSTCTRL) may not have an estimate" in report.problems[0]
    assert ha(["report", "resources", "--path", str(wifi_copy), "--top", TOP]) == 1
    assert "error: " in capsys.readouterr().out


def test_a_subsystem_without_parts_may_not_have_an_estimate(wifi_copy):
    change_def(wifi_copy, SUBSYSTEMS, "Ethernet", add_estimate)
    report = resource_report([wifi_copy], TOP)
    assert report.top.used["lut"] == 960
    assert "ethernet (Ethernet) may not have an estimate" in report.problems[0]


def test_subsystems_without_parts_are_listed_to_break_down():
    report = resource_report([WIFI], TOP)
    assert report.to_break_down() == [
        f"{TOP}.{name}"
        for name in ["ethernet", "adc_if", "dac_if", "processing", "Control"]
    ]


def test_a_part_s_multiplicity_multiplies_its_estimate(wifi_copy):
    def three_reset_syncs(definition):
        definition["parts"][0]["multiplicity"] = 3

    change_def(wifi_copy, FPGA, "CLKRSTCTRL", three_reset_syncs)
    assert resource_report([wifi_copy], TOP).top.used["lut"] == 960 + 2 * 10


def test_the_report_prints_the_table_and_the_fit(capsys):
    assert ha(["report", "resources", "--path", str(WIFI), "--top", TOP]) == 0
    out = capsys.readouterr().out
    assert "Resources on XCZU9EG (ZynqUltraScalePlusResources)" in out
    assert "  uart : Uart" in out
    assert "to break down (no parts yet): " in out


def test_estimates_and_the_device_are_not_vhdl_generics():
    top = load_ir([WIFI], TOP)
    assert top.generics == {}
    assert all(child.generics == {} for child in top.children)


# ------------------------------------------------------- set_estimate (core.ops)

FAMILY = "ZynqUltraScalePlusResources"


def load_ops_model(model_dir: Path):
    from hdl_architect.core import ops
    from hdl_architect.core.files import read_model_files

    docs = read_model_files([model_dir])
    return docs, ops.Model(docs)


def write_and_check(docs, model_dir: Path) -> None:
    from hdl_architect.core.files import write_model_file
    from hdl_architect.core.model import check_model

    for file, doc in docs.items():
        write_model_file(file, doc)
    check_model([model_dir])


def estimate_on(model, def_name: str) -> dict | None:
    attributes = model.part_def(def_name)[2].get("attributes", [])
    return next((a for a in attributes if a["type"] == FAMILY), None)


def test_set_estimate_changes_a_leaf_s_counts_and_keeps_its_doc(wifi_copy):
    from hdl_architect.core import ops

    docs, model = load_ops_model(wifi_copy)
    ops.set_estimate(model, "Uart", FAMILY, {"lut": 500, "ff": 0, "dsp48": 2})
    estimate = estimate_on(model, "Uart")
    assert estimate["redefines"] == {"lut": 500, "dsp48": 2}  # zeros left out
    assert "illustrative" in estimate["doc"]
    write_and_check(docs, wifi_copy)
    assert resource_report([wifi_copy], TOP).top.used["lut"] == 960 - 250 + 500


def test_set_estimate_refuses_a_hw_part(wifi_copy):
    from hdl_architect.core import ops

    _, model = load_ops_model(wifi_copy)
    with pytest.raises(ops.OpError) as raised:
        ops.set_estimate(model, "Ad9208", FAMILY, {"lut": 10})
    assert raised.value.code == "board_part"
    assert "on the board, not in the FPGA" in str(raised.value)


def test_set_estimate_with_no_counts_removes_it(wifi_copy):
    from hdl_architect.core import ops

    docs, model = load_ops_model(wifi_copy)
    ops.set_estimate(model, "Uart", FAMILY, {"lut": 0})
    assert estimate_on(model, "Uart") is None
    write_and_check(docs, wifi_copy)
    assert resource_report([wifi_copy], TOP).not_estimated() == [f"{TOP}.uart"]


def test_a_new_estimate_adds_the_import_it_needs(wifi_copy):
    from hdl_architect.core import ops

    docs, model = load_ops_model(wifi_copy)
    ops.set_estimate(model, "Uart", FAMILY, {})
    package = model.part_def("Uart")[1]
    package["imports"] = [
        i for i in package["imports"] if i["name"] != "FpgaDevices::*"
    ]
    ops.set_estimate(model, "Uart", FAMILY, {"lut": 300})
    assert estimate_on(model, "Uart")["name"] == "zynqUltraScalePlusEstimate"
    assert {"name": "FpgaDevices::*"} in package["imports"]
    write_and_check(docs, wifi_copy)


@pytest.mark.parametrize("def_name", ["Ethernet", "CLKRSTCTRL"])
def test_set_estimate_refuses_roll_up_blocks(wifi_copy, def_name):
    from hdl_architect.core import ops

    _, model = load_ops_model(wifi_copy)
    with pytest.raises(ops.OpError) as refused:
        ops.set_estimate(model, def_name, FAMILY, {"lut": 1})
    assert refused.value.code == "roll_up"
    assert "Break it down" in refused.value.message


@pytest.mark.parametrize(
    "family, values, message",
    [
        ("NoSuchResources", {"lut": 1}, "no device family resources"),
        ("XCZU9EG", {"lut": 1}, "no device family resources"),
        (FAMILY, {"alm": 1}, "has no resource alm"),
        (FAMILY, {"lut": -1}, "whole number"),
        (FAMILY, {"lut": 1.5}, "whole number"),
        (FAMILY, {"lut": True}, "whole number"),
    ],
)
def test_set_estimate_refuses_bad_input(wifi_copy, family, values, message):
    from hdl_architect.core import ops

    _, model = load_ops_model(wifi_copy)
    with pytest.raises(ops.OpError, match=message):
        ops.set_estimate(model, "Uart", family, values)


def test_the_server_reports_each_definition_s_totals():
    from hdl_architect.editor.server import Store

    store = Store([WIFI])
    report = store.resources(TOP)
    assert report["device"] == "XCZU9EG"
    assert report["definitions"]["Uart"] == {
        "used": {
            "lut": 250,
            "ff": 200,
            "bram36": 0,
            "uram": 0,
            "dsp48": 0,
            "gth": 0,
            "gty": 0,
        },
        "status": "estimated",
    }
    assert report["definitions"]["Ethernet"]["status"] == "to break down"
    assert report["definitions"][TOP]["used"]["lut"] == 960
    assert "no target device" in store.resources("Uart")["error"]


# ------------------------------------------------------------------ margins


def test_margins_are_the_family_s_defaults_and_the_design_s_own():
    target = resource_report([WIFI], TOP).target
    assert target.margins == {
        "lut": 30,
        "ff": 30,
        "bram36": 20,
        "uram": 30,
        "dsp48": 30,
        "gth": 0,  # transceivers: no margin by default
        "gty": 0,
    }
    assert target.budget("lut") == 274080 * 70 // 100
    assert target.budget("bram36") == 912 * 80 // 100


def test_a_design_past_its_margin_but_within_the_device(wifi_copy, capsys):
    change_def(
        wifi_copy,
        SUBSYSTEMS,
        "Uart",
        lambda d: estimate_of(d)["redefines"].update(lut=200000),
    )
    report = resource_report([wifi_copy], TOP)
    assert report.over_budget() == ["lut"]
    assert report.over_capacity() == []
    assert ha(["report", "resources", "--path", str(wifi_copy), "--top", TOP]) == 1
    assert "warning: lut: the design uses part of its margin" in (
        capsys.readouterr().out
    )


def test_without_margins_the_budget_is_the_whole_device(wifi_copy):
    def remove_margins(definition):
        definition["attributes"] = [
            a for a in definition["attributes"] if a["name"] != "resourceMargins"
        ]

    change_def(wifi_copy, FPGA, TOP, remove_margins)
    target = resource_report([wifi_copy], TOP).target
    assert target.margins["lut"] == 0
    assert target.budget("lut") == 274080


def test_the_server_sends_the_hierarchy_and_the_margins():
    from hdl_architect.editor.server import Store

    report = Store([WIFI]).resources(TOP)
    assert report["margins"]["bram36"] == 20
    assert report["budget"]["lut"] == 191856
    tree = report["tree"]
    assert tree["definition"] == TOP
    clock_reset = next(c for c in tree["children"] if c["name"] == "CLK_RST_CTRL")
    assert clock_reset["children"][0]["name"] == "RST_SYNC"
    assert f"{TOP}.ethernet" in report["toBreakDown"]


# ------------------------------------------------------------------ other devices

DS891 = {  # AMD DS891 v1.11.1, Tables 1, 3, 5: a few devices, checked again here
    "XCZU1CG": [37440, 74880, 108, 0, 216, 0, 0],
    "XCZU9EG": [274080, 548160, 912, 0, 2520, 24, 0],
    "XCZU11EG": [298560, 597120, 600, 80, 2928, 32, 16],
    "XCZU17EG": [423403, 846806, 796, 102, 1590, 44, 28],
    "XCZU7EV": [230400, 460800, 312, 96, 1728, 24, 0],
}


def test_the_library_has_the_whole_family_smallest_first():
    from hdl_architect.core.resources import device_fits

    _, fits = device_fits([WIFI], TOP)
    names = [fit.device for fit in fits]
    assert len(names) == 25
    assert names[0] == "XCZU1CG" and names[-1] == "XCZU19EG"
    capacity = {fit.device: list(fit.capacity.values()) for fit in fits}
    for device, counts in DS891.items():
        assert capacity[device] == counts, device


@pytest.mark.parametrize(
    "uart_lut, xczu1cg, smallest",
    [
        (250, "fits", "XCZU1CG"),
        (30000, "uses margin", "XCZU2CG"),  # 30710 > 26208, the ZU1's LUT budget
        # 60710 > 37440, the ZU1's LUTs; past the ZU2's and ZU3's budgets too:
        # the ZU4 (budget 61488) is the first that fits
        (60000, "does not fit", "XCZU4CG"),
    ],
)
def test_each_device_s_verdict_and_the_smallest_that_fits(
    wifi_copy, uart_lut, xczu1cg, smallest
):
    from hdl_architect.core.resources import device_fits, smallest_fit

    change_def(
        wifi_copy,
        SUBSYSTEMS,
        "Uart",
        lambda d: estimate_of(d)["redefines"].update(lut=uart_lut),
    )
    _, fits = device_fits([wifi_copy], TOP)
    verdicts = {fit.device: fit.verdict() for fit in fits}
    assert verdicts["XCZU1CG"] == xczu1cg
    assert smallest_fit(fits) == smallest


def test_the_devices_report(capsys):
    assert ha(["report", "devices", "--path", str(WIFI), "--top", TOP]) == 0
    out = capsys.readouterr().out
    assert "XCZU9EG (target)" in out
    assert "smallest that fits: XCZU1CG" in out
    assert "incomplete: 5 blocks to break down or estimate" in out


def device_of(model) -> str:
    fpga = model.part_def(TOP)[2]
    return next(a["type"] for a in fpga["attributes"] if a["name"] == "device")


def test_set_device_retargets_the_fpga(wifi_copy):
    from hdl_architect.core import ops

    docs, model = load_ops_model(wifi_copy)
    result = ops.set_device(model, TOP, "XCZU3EG")
    assert device_of(model) == "XCZU3EG"
    assert result.notes == [  # the button LED trial (2026-12-20, D6)
        "Estimates on XCZU3EG are counted in ZynqUltraScalePlusResources: "
        "ha op set_estimate def=DEF family=ZynqUltraScalePlusResources "
        "values='{...}'"
    ]
    write_and_check(docs, wifi_copy)
    assert resource_report([wifi_copy], TOP).target.capacity["lut"] == 70560


@pytest.mark.parametrize(
    "def_name, device, code",
    [
        (TOP, "NoSuchDevice", "not_found"),
        (TOP, "ZynqUltraScalePlusDevice", "not_found"),  # abstract: a family
        (TOP, "ZynqUltraScalePlusResources", "not_found"),  # not a device
        ("Uart", "XCZU3EG", "not_an_fpga"),
    ],
)
def test_set_device_refuses(wifi_copy, def_name, device, code):
    from hdl_architect.core import ops

    _, model = load_ops_model(wifi_copy)
    with pytest.raises(ops.OpError) as refused:
        ops.set_device(model, def_name, device)
    assert refused.value.code == code


def test_a_device_of_another_family_says_the_estimates_do_not_carry(wifi_copy):
    from hdl_architect.core import ops

    path = wifi_copy / "fpga_devices.json"
    doc = json.loads(path.read_text())
    doc["package"]["attributeDefs"] += [
        {
            "name": "OtherResources",
            "specializes": ["FpgaResources"],
            "attributes": [{"name": "alm", "type": "Integer"}],
        },
        {
            "name": "OtherDevice",
            "isAbstract": True,
            "specializes": ["FpgaDevice"],
            "attributes": [{"name": "capacity", "type": "OtherResources"}],
        },
        {
            "name": "OtherOne",
            "specializes": ["OtherDevice"],
            "redefines": {"capacity": {"alm": 1000}},
        },
    ]
    path.write_text(json.dumps(doc, indent=2))
    _, model = load_ops_model(wifi_copy)
    notes = ops.set_device(model, TOP, "OtherOne").notes
    assert notes == [
        "OtherOne is a OtherResources device; the estimates are in "
        "ZynqUltraScalePlusResources. Leaves need estimates in OtherResources."
    ]


def test_the_server_compares_the_devices():
    from hdl_architect.editor.server import Store

    report = Store([WIFI]).devices(TOP)
    assert report["target"] == "XCZU9EG"
    (family,) = report["families"]  # the target's family only
    assert family["smallestFit"] == "XCZU1CG"
    assert len(family["devices"]) == 25
    first = family["devices"][0]
    assert first["device"] == "XCZU1CG"
    assert first["verdict"] == "fits"
    assert first["levels"]["lut"] == "ok"
