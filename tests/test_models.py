"""Finite-difference checks of the analytical derivatives of every model."""
import numpy as np
import pytest

from elastocard.models import MODELS, MODES, mode_stretches, nominal_stress

PARAMS = {
    "neo_hookean": [0.3],
    "mooney_rivlin2": [0.25, 0.05],
    "mooney_rivlin3": [0.25, 0.05, 0.004],
    "mooney_rivlin5": [0.25, 0.05, 0.01, 0.004, -0.001],
    "yeoh": [0.3, -0.01, 0.002],
    "arruda_boyce": [0.5, 3.0],
    "gent": [0.5, 80.0],
    "ogden1": [0.4, 2.5],
    "ogden2": [0.6, 1.8, -0.02, -3.0],
    "ogden3": [0.63, 1.3, 0.0012, 5.0, -0.01, -2.0],
}

rng = np.random.default_rng(0)
LAM = np.exp(rng.uniform(-0.8, 1.0, size=(20, 3)))  # independent principal stretches


@pytest.mark.parametrize("name", sorted(MODELS))
def test_tau_is_lambda_dW_dlambda(name):
    m, p = MODELS[name], PARAMS[name]
    tau = m.tau_dev(LAM, p)
    for i in range(3):
        h = 1e-6
        e = np.log(LAM)
        ep, em = e.copy(), e.copy()
        ep[:, i] += h
        em[:, i] -= h
        fd = (m.energy(np.exp(ep), p) - m.energy(np.exp(em), p)) / (2 * h)
        np.testing.assert_allclose(tau[:, i], fd, rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize("name", sorted(MODELS))
def test_dtau_deps(name):
    m, p = MODELS[name], PARAMS[name]
    H = m.dtau_deps(LAM, p)
    np.testing.assert_allclose(H, np.transpose(H, (0, 2, 1)), rtol=1e-10, atol=1e-12)
    for j in range(3):
        h = 1e-6
        e = np.log(LAM)
        ep, em = e.copy(), e.copy()
        ep[:, j] += h
        em[:, j] -= h
        fd = (m.tau_dev(np.exp(ep), p) - m.tau_dev(np.exp(em), p)) / (2 * h)
        np.testing.assert_allclose(H[:, :, j], fd, rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize("name", sorted(MODELS))
@pytest.mark.parametrize("mode", MODES)
def test_nominal_stress_is_path_derivative_of_energy(name, mode):
    """Incompressible homogeneous paths: P = dW/dlambda (uniaxial, pure shear) and
    2 P = dW/dlambda (equibiaxial, two loaded directions)."""
    m, p = MODELS[name], PARAMS[name]
    lam = np.linspace(0.5, 3.0, 26)
    h = 1e-6
    dW = (m.energy(mode_stretches(mode, lam + h), p) - m.energy(mode_stretches(mode, lam - h), p)) / (2 * h)
    k = 2.0 if mode == "equibiaxial" else 1.0
    np.testing.assert_allclose(k * nominal_stress(m, p, mode, lam), dW, rtol=1e-6, atol=1e-9)


@pytest.mark.parametrize("name", sorted(MODELS))
def test_reference_state(name):
    m, p = MODELS[name], PARAMS[name]
    for mode in MODES:
        assert abs(nominal_stress(m, p, mode, [1.0])[0]) < 1e-12
    # small-strain uniaxial slope = 3 mu0
    h = 1e-6
    slope = (nominal_stress(m, p, "uniaxial", [1 + h])[0] - nominal_stress(m, p, "uniaxial", [1 - h])[0]) / (2 * h)
    assert slope == pytest.approx(3 * m.shear_modulus(p), rel=1e-6)


def test_arruda_boyce_initial_modulus():
    """mu0 = mu (1 + 3/(5 lm^2) + 99/(175 lm^4) + 513/(875 lm^6) + 42039/(67375 lm^8))."""
    mu, lm = 0.5, 3.0
    ref = mu * (1 + 3 / (5 * lm**2) + 99 / (175 * lm**4) + 513 / (875 * lm**6) + 42039 / (67375 * lm**8))
    assert MODELS["arruda_boyce"].shear_modulus([mu, lm]) == pytest.approx(ref, rel=1e-12)
