"""ha.toml: paths relative to the file; unknown keys rejected; found from below."""

import pytest

from hdl_architect.core import config
from hdl_architect.core.model import ModelError


def test_paths_are_relative_to_the_file(tmp_path):
    (tmp_path / "ha.toml").write_text(
        '[model]\npaths = ["m"]\ntop = "T"\n[scaffold]\nworkspace = "w"\n'
    )
    cfg, f = config.load(tmp_path / "ha.toml")
    assert cfg["model"]["paths"] == [str(tmp_path / "m")]
    assert cfg["scaffold"]["workspace"] == str(tmp_path / "w")
    assert cfg["model"]["top"] == "T"


def test_unknown_key_is_an_error(tmp_path):
    (tmp_path / "ha.toml").write_text('[scaffold]\nworkspce = "w"\n')
    with pytest.raises(ModelError, match="unknown key 'workspce'"):
        config.load(tmp_path / "ha.toml")


def test_found_from_a_subfolder(tmp_path, monkeypatch):
    (tmp_path / "ha.toml").write_text('[model]\ntop = "T"\n')
    (tmp_path / "a" / "b").mkdir(parents=True)
    monkeypatch.chdir(tmp_path / "a" / "b")
    cfg, f = config.load()
    assert f == tmp_path / "ha.toml" and cfg["model"]["top"] == "T"


def test_scaffold_defaults_are_ws_and_ha_s_own_templates(tmp_path):
    """Left out of ha.toml (a design made before ha new wrote them): the
    workspace next to ha.toml, HA's own templates (the user, 2026-12-20)."""
    defaults = config.scaffold_defaults(tmp_path / "ha.toml")
    assert defaults["workspace"] == str(tmp_path / "ws")
    assert defaults["templates"] == str(config.HA_TEMPLATES)
    assert (config.HA_TEMPLATES / "project" / "copier.yml").is_file()


def test_scaffold_needs_no_scaffold_section(tmp_path):
    """`ha scaffold` with only [model]: the defaults fill the rest."""
    from hdl_architect.flow import scaffold

    (tmp_path / "ha.toml").write_text(
        '[model]\npaths = ["."]\ntop = "BoardFpga"\n', encoding="utf-8"
    )
    args = scaffold.parse_args(["--config", str(tmp_path / "ha.toml")])
    settings = scaffold.load_settings(args)
    assert settings.workspace == tmp_path / "ws"
    assert settings.templates == config.HA_TEMPLATES


def test_vip_paths_are_relative_and_not_model_paths(tmp_path):
    """[vip]: verification IP folders (no model file), relative to ha.toml."""
    (tmp_path / "ha.toml").write_text(
        '[model]\npaths = ["m"]\ntop = "T"\n[vip]\npaths = ["../vip"]\n'
    )
    cfg, _ = config.load(tmp_path / "ha.toml")
    assert cfg["vip"]["paths"] == [str(tmp_path / "../vip")]
    assert cfg["model"]["paths"] == [str(tmp_path / "m")]
