"""Requirements in the model (schema 0.19) and the `satisfy` package that
`ha gen sysml` writes for them (SDD section 6, slice 1)."""

from __future__ import annotations

import json

import pytest

from hdl_architect.core.model import ModelError, _JsonModel
from hdl_architect.generators import sysml
from hdl_architect.core.satisfy import satisfy_package

TOP = "DroneFpga"
SATISFIED = f"{TOP}RequirementsSatisfied"
USAGE = "DroneSys::DroneSystem::fpga"


def requirement(identifier: str, text: str | None = None) -> dict:
    found = {"name": identifier.replace("-", "_"), "shortName": identifier}
    if text:
        found["doc"] = text
    return found


def requirements_package() -> dict:
    return {
        "name": "DroneRequirements",
        "packages": [
            {
                "name": "Motor safety",
                "requirements": [
                    requirement("FC-10", "The motors send stopped unless armed."),
                    requirement("FC-11"),
                ],
            },
            {"name": "Inputs", "requirements": [requirement("FC-20")]},
        ],
    }


def design_package(fpga_usages: int = 1) -> dict:
    parts = [{"name": f"fpga{n or ''}", "type": TOP} for n in range(fpga_usages)]
    return {
        "name": "DroneSys",
        "partDefs": [{"name": TOP}, {"name": "DroneSystem", "parts": parts}],
    }


def write(folder, name: str, package: dict) -> None:
    document = {"schemaVersion": "0.19", "package": package}
    (folder / f"{name}.json").write_text(json.dumps(document), encoding="utf-8")


@pytest.fixture
def design(tmp_path):
    folder = tmp_path / "model"
    folder.mkdir()
    write(folder, "drone", design_package())
    write(folder, "drone_requirements", requirements_package())
    return folder


def generate(folder, out, *extra: str) -> int:
    return sysml.main(["--path", str(folder), "--out", str(out), *extra])


# ---------------------------------------------------------------- the model


def test_the_model_reads_requirements_in_nested_packages(design):
    model = _JsonModel([design])
    found = [(entry.qualified, entry.identifier) for entry in model.requirements]
    assert found == [
        ("DroneRequirements::Motor safety::FC_10", "FC-10"),
        ("DroneRequirements::Motor safety::FC_11", "FC-11"),
        ("DroneRequirements::Inputs::FC_20", "FC-20"),
    ]


def test_a_requirement_owns_no_requirements(design):
    package = requirements_package()
    package["packages"][1]["requirements"][0]["requirements"] = [requirement("X-1")]
    write(design, "drone_requirements", package)
    with pytest.raises(ModelError, match="not valid SysML-shaped JSON"):
        _JsonModel([design])


def test_a_requirement_needs_its_id(design):
    package = requirements_package()
    del package["packages"][1]["requirements"][0]["shortName"]
    write(design, "drone_requirements", package)
    with pytest.raises(ModelError, match="shortName"):
        _JsonModel([design])


def test_an_id_used_twice_is_an_error(design):
    package = requirements_package()
    twin = {"name": "FC_10b", "shortName": "FC-10"}
    package["packages"][1]["requirements"].append(twin)
    write(design, "drone_requirements", package)
    with pytest.raises(ModelError, match="requirement ID FC-10 is used twice"):
        _JsonModel([design])


# ---------------------------------------------------------------- the text


def test_a_requirement_is_printed_with_its_id_as_short_name(design, tmp_path):
    assert generate(design, tmp_path / "out", "--top", TOP) == 0
    text = (tmp_path / "out" / "DroneRequirements.sysml").read_text("utf-8")
    assert "    package 'Motor safety' {" in text
    assert "        requirement <'FC-10'> FC_10 {" in text
    assert "            doc /* The motors send stopped unless armed. */" in text
    assert "        requirement <'FC-11'> FC_11;" in text


def test_an_id_with_a_quote_is_escaped():
    lines = sysml.requirement({"name": "R_1", "shortName": "R'1"}, "")
    assert lines == ["requirement <'R\\'1'> R_1;"]


def test_the_fpga_satisfies_every_requirement(design, tmp_path):
    assert generate(design, tmp_path / "out", "--top", TOP) == 0
    text = (tmp_path / "out" / f"{SATISFIED}.sysml").read_text("utf-8")
    assert text.splitlines()[1:] == [
        f"package {SATISFIED} {{",
        f"    satisfy DroneRequirements::'Motor safety'::FC_10 by {USAGE};",
        f"    satisfy DroneRequirements::'Motor safety'::FC_11 by {USAGE};",
        f"    satisfy DroneRequirements::Inputs::FC_20 by {USAGE};",
        "}",
    ]


def test_no_requirements_writes_no_satisfy_and_no_warning(tmp_path, capsys):
    folder = tmp_path / "model"
    folder.mkdir()
    write(folder, "drone", design_package())
    assert generate(folder, tmp_path / "out") == 0
    assert not (tmp_path / "out" / f"{SATISFIED}.sysml").exists()
    assert "warning" not in capsys.readouterr().out


@pytest.mark.parametrize("usages, words", [(0, "is not used"), (2, "2 times")])
def test_no_single_fpga_usage_warns_and_fails(design, tmp_path, capsys, usages, words):
    write(design, "drone", design_package(fpga_usages=usages))
    assert generate(design, tmp_path / "out", "--top", TOP) == 1
    assert words in capsys.readouterr().out
    assert not (tmp_path / "out" / f"{SATISFIED}.sysml").exists()


def test_no_top_warns_when_there_are_requirements():
    result = satisfy_package(None, ["R::A"], [])
    assert result.lines == []
    assert "top part def is not known" in result.problems[0]
