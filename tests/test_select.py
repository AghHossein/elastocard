"""Review H2/H4: one model-selection rule; over-parameterised and cancelling fits are never recommended."""
import numpy as np
import pytest

from elastocard import fit, fit_and_select, nominal_stress, select_model
from elastocard.fit import TestCurve, ill_conditioning
from elastocard.models import get_model

# Treloar uniaxial (nominal stress, MPa), 6 points: strain 0.1 ... 2.0
LAM6 = np.array([1.1, 1.4, 1.8, 2.2, 2.6, 3.0])
P6 = nominal_stress("ogden3", [0.63, 1.3, 0.0012, 5.0, -0.01, -2.0], "uniaxial", LAM6) * (
    1 + 0.01 * np.array([1, -1, 0.5, -0.5, 1, -1]))


def test_six_points_never_recommend_six_parameters():
    sel = fit_and_select(TestCurve("uniaxial", LAM6, P6), error="absolute")
    assert sel.recommended is not None
    assert len(get_model(sel.recommended).params) <= 2
    for m in ("ogden3", "mooney_rivlin5"):
        assert m in sel.excluded or m in sel.skipped


def test_mcp_auto_uses_the_same_rule():
    from elastocard import mcp_server as S

    out = S.fit_curves([{"mode": "uniaxial", "stretch": LAM6.tolist(), "stress": P6.tolist()}])
    sel = fit_and_select(TestCurve("uniaxial", LAM6, P6), error="absolute")
    assert out["recommended"] == sel.recommended == out["model"]


def test_over_parameterised_warning():
    r = fit(TestCurve("uniaxial", LAM6, P6), "ogden3")
    assert any(w.startswith("over-parameterised") for w in r.warnings)


def test_ill_conditioning_flags():
    m = get_model("ogden3")
    assert ill_conditioning(m, [16.78, -7.350, -16.82, -7.344, 0.29, 2.07]) is not None  # review H2 case
    assert "nearly coincide" in ill_conditioning(m, [0.3, 2.0, 0.02, 2.01, 0.01, -2.0])
    assert "cancel" in ill_conditioning(m, [3.0, 2.0, -2.8, 3.0, 0.01, -2.0])
    assert ill_conditioning(m, [0.63, 1.3, 0.0012, 5.0, -0.01, -2.0]) is None


def test_parsimony_prefers_fewer_parameters():
    lam = np.linspace(1.05, 3.0, 30)
    c = TestCurve("uniaxial", lam, nominal_stress("neo_hookean", [0.3], "uniaxial", lam))
    sel = fit_and_select(c, ["neo_hookean", "mooney_rivlin2", "ogden2"])
    assert sel.recommended == "neo_hookean"


@pytest.mark.parametrize("n", [1, 3, 5])
def test_few_points_do_not_crash(n):
    """Review H4: 'all' skips models with more parameters than points, with a reason."""
    lam = np.linspace(1.2, 2.5, n)
    c = TestCurve("uniaxial", lam, nominal_stress("neo_hookean", [0.3], "uniaxial", lam))
    sel = fit_and_select(c)
    assert all(len(r.params) <= n / 3 for r in sel.results)  # re-check N5: skipped before fitting
    assert all("parameters for" in why for m, why in sel.skipped.items())
    assert "ogden3" in sel.skipped
    assert bool(sel.results) == (n >= 3) and (sel.recommended is not None) == (n >= 3)


def test_select_model_empty_pool():
    lam = np.linspace(1.2, 2.5, 3)
    c = TestCurve("uniaxial", lam, nominal_stress("neo_hookean", [0.3], "uniaxial", lam))
    sel = select_model([fit(c, "mooney_rivlin2")])
    assert sel.recommended is None and "mooney_rivlin2" in sel.excluded
