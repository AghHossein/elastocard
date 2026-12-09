"""Review H5 / M3 / L4: plausibility checks on the input data and strict CSV reading."""
import numpy as np
import pytest

from elastocard import fit, nominal_stress
from elastocard.fit import TestCurve
from elastocard.io import load_csv

LAM = np.linspace(1.1, 4.0, 20)
P = nominal_stress("ogden1", [0.35, 2.2], "uniaxial", LAM)
LC = np.linspace(0.5, 0.95, 10)
PC = nominal_stress("ogden1", [0.35, 2.2], "uniaxial", LC)


def test_percent_strain_is_refused():
    with pytest.raises(ValueError, match="percent strain"):
        TestCurve.from_strain("uniaxial", 100 * (LAM - 1), P)


def test_positive_compression_stress_is_refused():
    with pytest.raises(ValueError, match="wrong sign"):
        TestCurve("uniaxial", LC, -PC)  # magnitudes given as positive numbers


def test_single_wrong_sign_point_warns():
    s = P.copy()
    s[3] = -s[3]
    c = TestCurve("uniaxial", LAM, s)
    assert any("wrong sign" in w for w in c.warnings)
    assert any("wrong sign" in w for w in fit(c, "neo_hookean").warnings)


def test_true_stress_converted():
    c = TestCurve("uniaxial", LAM, P * LAM, stress_measure="true")
    np.testing.assert_allclose(c.stress, P, rtol=1e-12)
    r = fit(c, "ogden1")
    assert r.params["mu1"] == pytest.approx(0.35, rel=1e-5)
    assert any("true stress converted" in w for w in r.warnings)
    with pytest.raises(ValueError):
        fit(c, "hyperfoam1")


def test_mixed_units_warn():
    lam_e = np.linspace(1.1, 2.0, 10)
    cu = TestCurve("uniaxial", LAM, P * 1000)  # kPa
    ce = TestCurve("equibiaxial", lam_e, nominal_stress("ogden1", [0.35, 2.2], "equibiaxial", lam_e))  # MPa
    r = fit([cu, ce], "ogden1")
    assert any("mixed stress units" in w for w in r.warnings)
    assert any(w.startswith("poor fit") for w in r.warnings)


def test_implausible_modulus_with_unit():
    c = TestCurve("uniaxial", LAM, P * 1e6, stress_unit="MPa")  # Pa values labelled MPa
    assert any("check the units" in w for w in c.warnings)
    assert not TestCurve("uniaxial", LAM, P, stress_unit="MPa").warnings


def test_nan_and_preload():
    with pytest.raises(ValueError, match="finite"):
        TestCurve("uniaxial", [1.1, np.nan], [0.1, 0.2])
    c = TestCurve("uniaxial", np.r_[1.0, LAM], np.r_[0.2 * P.max(), P])
    assert any("preload" in w for w in c.warnings)
    with pytest.raises(ValueError, match="no data points"):
        TestCurve("uniaxial", [1.0], [0.0])
    with pytest.raises(ValueError, match="all stresses are zero"):
        TestCurve("uniaxial", LAM, 0 * P)


# ------------------------------------------------------------------- CSV
def _w(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_csv_strain_header_is_used(tmp_path):
    rows = "".join(f"{l - 1:.6f},{s:.8f}\n" for l, s in zip(LAM, P))
    c = load_csv(_w(tmp_path, "a.csv", "strain,stress\n" + rows), "uniaxial")
    np.testing.assert_allclose(c.stretch, LAM, rtol=1e-6)
    c = load_csv(_w(tmp_path, "b.csv", "strain (%),stress (MPa)\n" + "".join(
        f"{100 * (l - 1):.6f},{s:.8f}\n" for l, s in zip(LAM, P))), "uniaxial")
    np.testing.assert_allclose(c.stretch, LAM, rtol=1e-6)
    assert c.stress_unit == "MPa"


def test_csv_strain_without_header_is_refused(tmp_path):
    rows = "".join(f"{l - 1:.6f},{s:.8f}\n" for l, s in zip(LAM, P))
    with pytest.raises(ValueError, match="looks like strain"):
        load_csv(_w(tmp_path, "c.csv", rows), "uniaxial")
    assert load_csv(_w(tmp_path, "c2.csv", rows), "uniaxial", x="strain").stretch[0] == pytest.approx(LAM[0])


def test_csv_true_stress_header(tmp_path):
    rows = "".join(f"{l:.6f},{s * l:.8f}\n" for l, s in zip(LAM, P))
    c = load_csv(_w(tmp_path, "d.csv", "stretch,true stress\n" + rows), "uniaxial")
    np.testing.assert_allclose(c.stress, P, rtol=1e-6)


def test_csv_decimal_comma_semicolon(tmp_path):
    rows = "".join(f"{l:.6f};{s:.8f}\n".replace(".", ",") for l, s in zip(LAM, P))
    c = load_csv(_w(tmp_path, "e.csv", "stretch;stress\n" + rows), "uniaxial")
    np.testing.assert_allclose(c.stress, P, rtol=1e-6)


def test_csv_decimal_comma_with_comma_delimiter_refused(tmp_path):
    with pytest.raises(ValueError, match="decimal commas"):
        load_csv(_w(tmp_path, "f.csv", "1,5,0,3\n2,0,0,6\n"), "uniaxial")


def test_csv_one_column_and_garbage_rows(tmp_path):
    with pytest.raises(ValueError, match="2 numeric columns"):
        load_csv(_w(tmp_path, "g.csv", "1.1\n1.2\n"), "uniaxial")
    with pytest.raises(ValueError, match="non-numeric row"):
        load_csv(_w(tmp_path, "h.csv", "stretch,stress\n1.1,0.1\nn/a,0.2\n1.3,0.3\n"), "uniaxial")


def test_csv_tab_and_whitespace(tmp_path):
    rows = "".join(f"{l:.6f}\t{s:.8f}\n" for l, s in zip(LAM, P))
    assert len(load_csv(_w(tmp_path, "i.csv", rows), "uniaxial").stress) == len(P)
    rows = "".join(f"{l:.6f}   {s:.8f}\n" for l, s in zip(LAM, P))
    assert len(load_csv(_w(tmp_path, "j.txt", rows), "uniaxial").stress) == len(P)
