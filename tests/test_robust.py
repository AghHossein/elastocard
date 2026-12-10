"""v0.2 robustness: noisy synthetic data, missing modes and few points.

Ground truth: an Ogden N=2 rubber (Treloar-like, mu0 = 0.38). Requirements:
nothing crashes, the recommended card is always Drucker-stable over 0.1-10 and
well-conditioned, mu0 is recovered within a tolerance that grows with the noise,
and the warnings that describe the data's limits fire.
"""
import numpy as np
import pytest

from elastocard import fit, nominal_stress
from elastocard.fit import TestCurve, fit_and_select

TRUE = ("ogden2", [0.37, 1.6, 0.0035, 5.0])
MU0 = 0.37 + 0.0035
RANGES = {"uniaxial": (1.05, 6.0), "equibiaxial": (1.05, 3.5), "pure_shear": (1.05, 4.5)}
FAST = ["neo_hookean", "mooney_rivlin2", "yeoh", "ogden1", "ogden2", "arruda_boyce"]


def curves(modes=("uniaxial", "equibiaxial", "pure_shear"), n=15, noise=0.0, seed=0):
    rng = np.random.default_rng(seed)
    out = []
    for m in modes:
        lam = np.linspace(*RANGES[m], n)
        P = nominal_stress(TRUE[0], TRUE[1], m, lam)
        P = P * (1 + noise * rng.standard_normal(n))  # proportional (load-cell) noise
        out.append(TestCurve(m, lam, P, label=m))
    return out


def check_selection(sel, mu0_tol):
    assert sel.recommended is not None
    r = next(x for x in sel.results if x.model == sel.recommended)
    assert all(v["fully_stable"] for v in r.stability.to_dict()["modes"].values())
    assert not any(w.startswith(("ill-conditioned", "over-parameterised")) for w in r.warnings)
    assert r.shear_modulus == pytest.approx(MU0, rel=mu0_tol)
    return r


@pytest.mark.parametrize("noise", [0.01, 0.03, 0.05])
@pytest.mark.parametrize("seed", [0, 1])
def test_noise_three_modes(noise, seed):
    sel = fit_and_select(curves(noise=noise, seed=seed), FAST)
    r = check_selection(sel, mu0_tol=2 * noise + 0.02)
    assert max(e.rms_rel for e in r.errors) < 2 * noise + 0.01  # fits the signal, not much worse than the noise


@pytest.mark.parametrize("modes", [("equibiaxial",), ("pure_shear",), ("uniaxial", "pure_shear")])
def test_missing_modes(modes):
    sel = fit_and_select(curves(modes, noise=0.02), FAST)
    r = check_selection(sel, mu0_tol=0.15)
    single = any("data only: predictions in other deformation modes" in w for w in r.warnings)
    assert single == (len(modes) == 1)


def test_small_strain_check_uniaxial_only():
    """Uniaxial-only noisy data to stretch 6: without the small-strain check, Arruda-Boyce (mu0 20 % low)
    was recommended. With points near stretch 1 the check excludes it; with too few it says so."""
    rng = np.random.default_rng(0)
    lam = np.r_[np.linspace(1.02, 1.3, 8), np.linspace(1.4, 6.0, 15)]
    P = nominal_stress(TRUE[0], TRUE[1], "uniaxial", lam) * (1 + 0.02 * rng.standard_normal(lam.size))
    sel = fit_and_select([TestCurve("uniaxial", lam, P)], FAST)
    check_selection(sel, mu0_tol=0.15)
    assert sel.mu0_data == pytest.approx(MU0, rel=0.1)
    assert any(why.startswith("small-strain mismatch") for why in sel.excluded.values())
    sparse = fit_and_select(curves(("uniaxial",), noise=0.02), FAST)  # 1 point with stretch <= 1.3
    assert sparse.mu0_data is None
    assert any(w.startswith("small-strain stiffness not checked") for w in sparse.warnings)


@pytest.mark.parametrize("n", [3, 4, 6])
def test_few_points(n):
    cs = curves(("uniaxial",), n=n, noise=0.02)
    sel = fit_and_select(cs, FAST)
    allowed = n // 3
    assert all(len(r.params) <= n for r in sel.results)  # more parameters than points: not fitted
    assert all(m in sel.skipped for m in FAST if len(fit_model_params(m)) > n)
    r = next(x for x in sel.results if x.model == sel.recommended)
    assert len(r.params) <= max(allowed, 1)
    assert r.shear_modulus == pytest.approx(MU0, rel=0.3)
    # a direct fit of a big model on few points works but says so
    if n >= 4:
        big = fit(cs, "ogden2")
        assert any(w.startswith("over-parameterised") for w in big.warnings)


def fit_model_params(m):
    from elastocard import get_model

    return get_model(m).params


def test_short_range_extrapolation_warns():
    lam = np.linspace(1.02, 1.3, 12)
    c = TestCurve("uniaxial", lam, nominal_stress(TRUE[0], TRUE[1], "uniaxial", lam))
    r = fit(c, "neo_hookean")
    assert any("large-strain behaviour is extrapolated" in w for w in r.warnings)
    assert r.shear_modulus == pytest.approx(MU0, rel=0.05)


def test_outlier_and_heavy_noise_do_not_crash():
    cs = curves(noise=0.10, seed=3)
    cs[0].stress[5] *= 3.0  # one gross outlier
    sel = fit_and_select(cs, FAST)
    assert sel.recommended is not None
    r = next(x for x in sel.results if x.model == sel.recommended)
    assert r.shear_modulus == pytest.approx(MU0, rel=0.4)


def test_compression_only_and_tension_compression():
    lam_c = np.linspace(0.6, 0.97, 10)
    c = TestCurve("uniaxial", lam_c, nominal_stress(TRUE[0], TRUE[1], "uniaxial", lam_c), label="compression")
    sel = fit_and_select([c], FAST)
    check_selection(sel, mu0_tol=0.1)
    t = curves(("uniaxial",), noise=0.01)[0]
    sel = fit_and_select([c, t], FAST)
    check_selection(sel, mu0_tol=0.05)


def test_parameter_at_bound_not_recommended():
    """N6: a shape parameter on (or within 1 % of) its fit bound is not determined by the data."""
    from elastocard.fit import params_at_bound

    assert params_at_bound("arruda_boyce", {"mu": 0.03, "lambda_m": 1.0001})
    assert params_at_bound("ogden1", {"mu1": 0.1, "alpha1": 29.9})
    assert not params_at_bound("ogden1", {"mu1": 0.1, "alpha1": 2.0})
    # 1 % compression of a gel: the Arruda-Boyce locking stretch runs to its bound
    lam = np.linspace(0.99, 0.9999, 12)
    c = TestCurve("uniaxial", lam, nominal_stress("neo_hookean", [0.017], "uniaxial", lam) * (1 + 0.003 * np.sin(40 * lam)))
    r = fit(c, "arruda_boyce")
    if r.params["lambda_m"] < 1.0101:
        assert any(w.startswith("parameter at its bound") for w in r.warnings)
    sel = fit_and_select([c], ["neo_hookean", "arruda_boyce"])
    rec = next(x for x in sel.results if x.model == sel.recommended)
    assert not params_at_bound(rec.model, rec.params)


def test_overparameterised_candidates_not_fitted():
    """N5: candidates the rule would reject (parameters > points / 3) are skipped before fitting."""
    cs = curves(("uniaxial",), n=6, noise=0.0)
    sel = fit_and_select(cs, ["neo_hookean", "mooney_rivlin2", "yeoh", "ogden3"])
    assert "ogden3" in sel.skipped and "yeoh" in sel.skipped  # 6 and 3 parameters for 6 points
    assert sorted(r.model for r in sel.results) == ["mooney_rivlin2", "neo_hookean"]
