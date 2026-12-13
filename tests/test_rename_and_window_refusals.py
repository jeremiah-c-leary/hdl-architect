"""Two crashes the bid agent trial found (2026-12-13): rename-def gave a
part def the name of a library port def, and the model no longer loaded;
set_windows gave a traceback for an argument of the wrong shape."""

from hdl_architect.cli import main as ha
from hdl_architect.core.model import check_model
from hdl_architect.core.new_design import create_design


def new_design(tmp_path):
    create_design(tmp_path, "RnFpga")
    sysml = str(tmp_path / "sysml")
    assert (
        ha(
            [
                "add-part-def",
                "I2CCTRL",
                "--kind",
                "Rtl",
                "--top",
                "RnFpga",
                "--path",
                sysml,
            ]
        )
        == 0
    )
    usage = ["add-part-usage", "RnFpga.I2CCTRL", "--def", "I2CCTRL"]
    assert ha(usage + ["--path", sysml]) == 0
    return sysml


def test_rename_def_refuses_a_port_def_name_a_conjugate_of_names(tmp_path, capsys):
    """I2cTarget's conjugateOf names I2cController and cannot be qualified
    (the schema's Name), so the shared name would leave it ambiguous."""
    sysml = new_design(tmp_path)
    capsys.readouterr()
    assert ha(["rename-def", "I2CCTRL", "I2cController", "--path", sysml]) == 1
    error = capsys.readouterr().err
    assert "port def I2cController, which I2cTarget names as its conjugateOf" in error
    check_model([tmp_path])


def test_rename_def_to_a_library_name_qualifies_every_reference(tmp_path):
    """Decision 17 allows a shared name: a port typed by the library's
    Axi4LiteManagerRoot keeps meaning it, qualified, and the model loads."""
    sysml = new_design(tmp_path)
    port = ["add-port", "I2CCTRL.mmr", "--type", "Axi4LiteManagerRoot", "--path", sysml]
    assert ha(port) == 0
    assert ha(["rename-def", "I2CCTRL", "Axi4LiteManagerRoot", "--path", sysml]) == 0
    check_model([tmp_path])


def test_rename_def_still_takes_a_free_name(tmp_path):
    sysml = new_design(tmp_path)
    assert ha(["rename-def", "I2CCTRL", "I2cBusController", "--path", sysml]) == 0
    check_model([tmp_path])


def test_set_windows_refuses_a_value_that_is_not_a_list(tmp_path, capsys):
    sysml = new_design(tmp_path)
    capsys.readouterr()
    argv = ["op", "set_windows", "sheet=RnFpga", "windows=x", "--path", sysml]
    assert ha(argv) == 1
    assert "refused (bad_request): windows is a list" in capsys.readouterr().err


def test_set_windows_refuses_a_window_that_is_not_an_object(tmp_path, capsys):
    sysml = new_design(tmp_path)
    capsys.readouterr()
    argv = ["op", "set_windows", "sheet=RnFpga", 'windows=["a"]', "--path", sysml]
    assert ha(argv) == 1
    assert "each window is an object" in capsys.readouterr().err
