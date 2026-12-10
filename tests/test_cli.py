"""Review M5/M6 and the README CLI example: one-line errors, density note, example data."""
import json
from pathlib import Path

import pytest

from elastocard import export_card
from elastocard.cli import main

ROOT = Path(__file__).resolve().parents[1]


def _err(capsys, argv):
    with pytest.raises(SystemExit) as e:
        main(argv)
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert err.startswith("elastocard: error:") and "Traceback" not in err
    return err


def test_cli_user_errors_are_one_line(capsys, tmp_path):
    _err(capsys, ["fit", f"uniaxial:{tmp_path / 'missing.csv'}"])
    _err(capsys, ["check"])
    _err(capsys, ["export", "lsdyna", "--model", "gent", "--params", '{"mu": 0.3, "Jm": 50}'])
    _err(capsys, ["export", "abaqus", "--model", "ogden1", "--params", "{not json"])
    (tmp_path / "zero.csv").write_text("stretch,stress\n1.1,0\n1.2,0\n", encoding="utf-8")
    _err(capsys, ["fit", f"uniaxial:{tmp_path / 'zero.csv'}"])
    pytest.importorskip("yaml")
    assert "no-such-entry" in _err(capsys, ["export", "abaqus", "--entry", "no-such-entry"])
    assert "--subset" in _err(capsys, ["check", "--entry", "ecoflex-00-10-clemente2024"])


def test_readme_cli_example_runs(capsys):
    """The README's CLI example uses the CSV files shipped in examples/data."""
    t = ROOT / "examples" / "data" / "dragon_skin_30_tension.csv"
    c = ROOT / "examples" / "data" / "dragon_skin_30_compression.csv"
    main(["fit", f"uniaxial:{t}", f"uniaxial:{c}", "-m", "all", "--json"])
    out = json.loads(capsys.readouterr().out)
    assert out["selection"]["recommended"]


def test_lsdyna_density():
    p = {"C10": 0.3}
    assert "RO = 0: set the mass density" in export_card("neo_hookean", "lsdyna", p)
    card = export_card("neo_hookean", "lsdyna", p, density=1.1e-9)
    assert "RO = 0" not in card and "1.1e-9" in card


def test_mcp_tool_errors_are_readable():
    from elastocard import mcp_server as S

    f = S.friendly(S.get_card)
    out = f(material_id="no-such-entry", format="abaqus")
    assert out["error"].startswith("KeyError") or out["error"].startswith("FileNotFoundError")
    out = S.friendly(S.check_stability)(model="ogden1", params={"mu": 1.0})
    assert out["parameter_names"] == ["mu1", "alpha1"]
    out = S.friendly(S.fit_curves)(curves=[{"mode": "biaxial", "stretch": [1.1], "stress": [0.1]}])
    assert "mode must be one of" in out["error"]


def test_readme_python_example_runs_outside_the_repo(tmp_path, monkeypatch):
    """Re-check N10: the README Python example works from an installed package (no repo-relative paths)."""
    import re
    import runpy

    pytest.importorskip("yaml")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    code = re.findall(r"```python\n(.*?)```", readme, re.S)[0]
    assert "library/" not in code
    monkeypatch.chdir(tmp_path)
    (tmp_path / "ex.py").write_text(code, encoding="utf-8")
    runpy.run_path(str(tmp_path / "ex.py"))


def test_version_is_release():
    """Re-check N11: one version everywhere, no dev suffix."""
    import elastocard

    meta = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{elastocard.__version__}"' in meta and "dev" not in elastocard.__version__
    assert f'"version": "{elastocard.__version__}"' in (ROOT / "server.json").read_text(encoding="utf-8")


def test_example_script_uses_the_shared_rule(capsys, monkeypatch, tmp_path):
    """Re-check N12: examples/csv_to_abaqus_ansys.py recommends what `elastocard fit -m all` recommends."""
    import runpy
    import sys

    t = ROOT / "examples" / "data" / "dragon_skin_30_tension.csv"
    c = ROOT / "examples" / "data" / "dragon_skin_30_compression.csv"
    main(["fit", f"uniaxial:{t}", f"uniaxial:{c}", "-m", "all", "--json"])
    rec = json.loads(capsys.readouterr().out)["selection"]["recommended"]
    monkeypatch.setattr(sys, "argv", ["csv_to_abaqus_ansys.py"])
    runpy.run_path(str(ROOT / "examples" / "csv_to_abaqus_ansys.py"), run_name="__main__")
    assert f"Recommended: {rec}" in capsys.readouterr().out


def test_list_command(capsys):
    """Re-check N14: `elastocard list` shows the library ids."""
    pytest.importorskip("yaml")
    main(["list"])
    out = capsys.readouterr().out
    assert "natural-rubber-treloar-1944" in out and "30 entries" in out
    main(["list", "ecoflex", "00-10"])
    out = capsys.readouterr().out
    assert "tension: none" in out and "compression:" in out
    main(["list", "--class", "foam", "--json"])
    assert all(h["material_class"] == "foam" for h in json.loads(capsys.readouterr().out))
    _err(capsys, ["list", "no-such-material-xyz"])
