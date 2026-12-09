import numpy as np
import pytest

from elastocard import TestCurve, check_stability, fit, fit_prony
from elastocard.models import MODELS, nominal_stress

TRUE = {
    "neo_hookean": [0.3],
    "mooney_rivlin2": [0.25, 0.05],
    "mooney_rivlin3": [0.25, 0.05, 0.004],
    "mooney_rivlin5": [0.25, 0.05, 0.002, 0.004, 0.0005],
    "yeoh": [0.3, -0.01, 0.002],
    "arruda_boyce": [0.5, 3.0],
    "gent": [0.5, 40.0],
    "ogden1": [0.4, 2.5],
    "ogden2": [0.6, 1.8, 0.003, 6.0],
    "ogden3": [0.63, 1.3, 0.0012, 5.0, -0.01, -2.0],
}


def synth(name, p, modes=("uniaxial", "equibiaxial", "pure_shear"), lam_max=(5.0, 3.0, 3.5)):
    out = []
    for mode, lm in zip(modes, lam_max):
        lam = np.linspace(1.05, lm, 25)
        out.append(TestCurve(mode, lam, nominal_stress(MODELS[name], p, mode, lam)))
    return out


@pytest.mark.parametrize("name", sorted(TRUE))
def test_recovers_synthetic_data(name):
    curves = synth(name, TRUE[name])
    r = fit(curves, name)
    for e in r.errors:
        assert e.rms_rel < 1e-5, (name, r.summary())
    # the curves are reproduced; the stress-based identifiability of parameters is
    # tested where it holds (linear models, single-term families)
    if MODELS[name].linear or name in ("arruda_boyce", "gent", "ogden1"):
        np.testing.assert_allclose(r.p, TRUE[name], rtol=1e-4, atol=1e-7)


def test_single_mode_warning():
    r = fit(synth("ogden3", TRUE["ogden3"], modes=("uniaxial",), lam_max=(6.0,)), "mooney_rivlin2")
    assert any("uniaxial data only" in w for w in r.warnings)


def test_compression_data_accepted():
    lam = np.linspace(0.6, 3.0, 30)
    c = TestCurve("uniaxial", lam, nominal_stress(MODELS["yeoh"], TRUE["yeoh"], "uniaxial", lam))
    r = fit(c, "yeoh")
    np.testing.assert_allclose(r.p, TRUE["yeoh"], rtol=1e-6)


def test_stability_neo_hookean_everywhere():
    rep = check_stability("neo_hookean", [0.3])
    assert rep.stable


def test_stability_detects_unstable_mooney_rivlin():
    # strongly negative C01 is unstable in equibiaxial tension / uniaxial compression
    rep = check_stability("mooney_rivlin2", [0.1, -0.3])
    assert not rep.stable


def test_stability_reports_range_ogden():
    # Ogden with a negative modulus on the large exponent loses stability at large stretch
    rep = check_stability("ogden2", [0.6, 2.0, -0.001, 6.0])
    u = rep.modes["uniaxial"]
    assert not u.fully_stable
    assert 1.0 < u.stable_range[1] < 10.0


def test_gent_undefined_beyond_lock():
    rep = check_stability("gent", [0.5, 20.0])
    assert rep.modes["uniaxial"].undefined_stretches
    lo, hi = rep.modes["uniaxial"].stable_range
    assert hi ** 2 + 2 / hi - 3 < 20.0


def test_prony_recovers_series():
    t = np.logspace(-3, 3, 80)
    g, tau, ginf, G0 = [0.3, 0.2, 0.1], [0.01, 1.0, 100.0], 0.4, 2.0
    G = G0 * (ginf + sum(gi * np.exp(-t / ti) for gi, ti in zip(g, tau)))
    r = fit_prony(t, G, per_decade=1.0)
    assert r.rms_rel < 1e-4
    np.testing.assert_allclose(r.relax(t) * r.G0, G, rtol=1e-3)
    assert r.G0 == pytest.approx(G0, rel=1e-3)
    assert r.g_inf == pytest.approx(ginf, rel=1e-2)
