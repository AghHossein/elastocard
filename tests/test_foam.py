"""Hyperfoam (compressible Ogden-Hill): analytical derivatives, kinematics, fit."""
import numpy as np
import pytest

from elastocard.fit import TestCurve, fit
from elastocard.models import FOAM_MODELS, get_model, nominal_stress
from elastocard.stability import check_stability

PARAMS = {
    "hyperfoam1": [0.05, 6.0, 0.2],
    "hyperfoam2": [0.08, 8.0, 0.002, -4.0, 0.1],
    "hyperfoam3": [0.06, 5.0, 0.01, -3.0, 0.004, 12.0, 0.0],
}
rng = np.random.default_rng(1)
LAM = np.exp(rng.uniform(-0.8, 0.6, size=(20, 3)))  # independent stretches, J != 1


@pytest.mark.parametrize("name", sorted(FOAM_MODELS))
def test_tau_is_lambda_dW_dlambda(name):
    m, p = FOAM_MODELS[name], PARAMS[name]
    tau = m.tau_dev(LAM, p)
    e = np.log(LAM)
    for i in range(3):
        ep, em = e.copy(), e.copy()
        ep[:, i] += 1e-6
        em[:, i] -= 1e-6
        fd = (m.energy(np.exp(ep), p) - m.energy(np.exp(em), p)) / 2e-6
        np.testing.assert_allclose(tau[:, i], fd, rtol=1e-6, atol=1e-10)


@pytest.mark.parametrize("name", sorted(FOAM_MODELS))
def test_dtau_deps(name):
    m, p = FOAM_MODELS[name], PARAMS[name]
    H = m.dtau_deps(LAM, p)
    np.testing.assert_allclose(H, np.transpose(H, (0, 2, 1)), rtol=1e-12)
    e = np.log(LAM)
    for j in range(3):
        ep, em = e.copy(), e.copy()
        ep[:, j] += 1e-6
        em[:, j] -= 1e-6
        fd = (m.tau_dev(np.exp(ep), p) - m.tau_dev(np.exp(em), p)) / 2e-6
        np.testing.assert_allclose(H[:, :, j], fd, rtol=1e-6, atol=1e-10)


def test_beta_zero_limit_of_energy():
    m = FOAM_MODELS["hyperfoam1"]
    W0 = m.energy(LAM, [0.05, 6.0, 0.0])
    W1 = m.energy(LAM, [0.05, 6.0, 1e-7])
    np.testing.assert_allclose(W0, W1, rtol=1e-5)


@pytest.mark.parametrize("name", sorted(FOAM_MODELS))
@pytest.mark.parametrize("mode", ["uniaxial", "equibiaxial", "pure_shear"])
def test_kinematics_free_lateral_stress_and_work(name, mode):
    m, p = FOAM_MODELS[name], PARAMS[name]
    lam = np.linspace(0.3, 2.5, 23)
    L = m.kinematics(mode, lam, p)
    t = m.tau_dev(L, p)
    free = [1, 2] if mode == "uniaxial" else [2]
    np.testing.assert_allclose(t[:, free], 0.0, atol=1e-12)
    h = 1e-6
    dW = (m.energy(m.kinematics(mode, lam + h, p), p) - m.energy(m.kinematics(mode, lam - h, p), p)) / (2 * h)
    k = 2.0 if mode == "equibiaxial" else 1.0
    np.testing.assert_allclose(k * nominal_stress(m, p, mode, lam), dW, rtol=1e-6, atol=1e-10)


@pytest.mark.parametrize("name", sorted(FOAM_MODELS))
def test_small_strain_moduli(name):
    m, p = FOAM_MODELS[name], PARAMS[name]
    mu0, nu = m.shear_modulus(p), p[-1]
    h = 1e-6
    E = (nominal_stress(m, p, "uniaxial", [1 + h])[0] - nominal_stress(m, p, "uniaxial", [1 - h])[0]) / (2 * h)
    assert E == pytest.approx(2 * mu0 * (1 + nu), rel=1e-6)
    # volumetric: d(mean Kirchhoff stress)/d ln J = K0
    lam = np.array([1 - h, 1 + h]) ** (1 / 3)
    tm = m.tau_dev(m.kinematics("volumetric", lam, p), p).mean(axis=1)
    assert (tm[1] - tm[0]) / (np.log(1 + h) - np.log(1 - h)) == pytest.approx(m.bulk_modulus(p), rel=1e-6)
    assert m.bulk_modulus(p) == pytest.approx(2 * mu0 * (1 + nu) / (3 * (1 - 2 * nu)), rel=1e-12)


def test_stability_includes_volumetric_and_uses_full_H():
    m = get_model("hyperfoam1")
    rep = check_stability(m, [0.05, 6.0, 0.2])
    assert set(rep.modes) == {"uniaxial", "equibiaxial", "pure_shear", "volumetric"}
    assert rep.stable
    # a negative modulus makes the reference state unstable
    assert not check_stability(m, [-0.05, 6.0, 0.2]).stable


@pytest.mark.parametrize("nu", [0.0, 0.2])
def test_fit_recovers_two_term_foam(nu):
    true = [0.08, 8.0, 0.002, -4.0, nu]
    m = get_model("hyperfoam2")
    curves = [TestCurve(md, lam, nominal_stress(m, true, md, lam))
              for md, lam in (("uniaxial", np.linspace(0.3, 1.6, 30)), ("equibiaxial", np.linspace(0.6, 1.4, 20)))]
    r = fit(curves, "hyperfoam2")
    assert max(e.rms_rel for e in r.errors) < 1e-4
    assert r.params["nu"] == pytest.approx(nu, abs=1e-3)


def test_single_mode_fixes_nu_with_warning():
    m = get_model("hyperfoam2")
    lam = np.linspace(0.3, 0.99, 30)
    c = TestCurve("uniaxial", lam, nominal_stress(m, [0.08, 8.0, 0.002, -4.0, 0.0], "uniaxial", lam))
    r = fit(c, "hyperfoam2")
    assert r.params["nu"] == 0.0
    assert any("Poisson ratio" in w for w in r.warnings)
    assert max(e.rms_rel for e in r.errors) < 1e-3
    r2 = fit(c, "hyperfoam2", fixed={"nu": 0.1})
    assert r2.params["nu"] == 0.1


def test_fixing_a_modulus_is_rejected():
    c = TestCurve("uniaxial", [0.5, 0.7, 0.9], [-0.1, -0.05, -0.01])
    with pytest.raises(ValueError):
        fit(c, "hyperfoam1", fixed={"mu1": 1.0})
