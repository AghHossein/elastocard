"""Isotropic hyperelastic models: incompressible rubber models and the compressible hyperfoam.

Every model is written in the convention of the Abaqus/CalculiX manuals
(the "reference convention"); exporters convert to other codes' conventions.

For each model we provide, as analytical expressions:

* ``energy(lam)``          W(lambda_1, lambda_2, lambda_3)
* ``tau_dev(lam)``         tau_i = lambda_i dW/dlambda_i (principal Kirchhoff stress
                           up to the indeterminate pressure)
* ``dtau_deps(lam)``       H_ij = d tau_i / d ln(lambda_j) (3x3, symmetric)

All functions take an array ``lam`` of shape (n, 3) of principal stretches.
The stretches are treated as independent variables (the incompressibility
constraint is applied by the caller), so W is evaluated with the invariants
I1 = sum lambda_i^2, I2 = sum_{i<j} lambda_i^2 lambda_j^2 of the given stretches.

The derivatives are analytical; ``tests/test_models.py`` checks each of them
against central finite differences.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence

import numpy as np

# 5-term series coefficients of the Arruda-Boyce model as used by Abaqus,
# Ansys MAPDL and CalculiX (series truncation of the inverse Langevin form).
AB_C = np.array([1.0 / 2.0, 1.0 / 20.0, 11.0 / 1050.0, 19.0 / 7000.0, 519.0 / 673750.0])


def invariants(lam: np.ndarray):
    lam = np.atleast_2d(np.asarray(lam, dtype=float))
    l2 = lam**2
    I1 = l2.sum(axis=1)
    I2 = l2[:, 0] * l2[:, 1] + l2[:, 1] * l2[:, 2] + l2[:, 0] * l2[:, 2]
    return lam, l2, I1, I2


@dataclass
class Model:
    """A hyperelastic model family.

    name        : canonical key, e.g. ``"ogden3"``
    params      : ordered parameter names (reference convention)
    linear      : True if the stresses are linear in all parameters
    kind        : ``"invariant"`` (W(I1, I2)) or ``"ogden"``
    """

    name: str
    label: str
    params: List[str]
    linear: bool
    kind: str
    # invariant models: derivs(I1, I2, p) -> (W, W1, W2, W11, W12, W22)
    derivs: Callable | None = None
    # names of parameters that scale the stress (moduli); others are shape params
    moduli: List[str] = field(default_factory=list)
    compressible: bool = False

    # -------------------------------------------- hyperfoam helpers (kind hyperfoam)
    def _foam(self, p):
        p = np.asarray(p, dtype=float)
        mu, al, nu = p[0:-1:2], p[1:-1:2], p[-1]
        return mu, al, nu / (1.0 - 2.0 * nu)

    # ------------------------------------------------------------------ energy
    def energy(self, lam, p) -> np.ndarray:
        p = np.asarray(p, dtype=float)
        if self.kind == "ogden":
            lam = np.atleast_2d(np.asarray(lam, dtype=float))
            mu, al = p[0::2], p[1::2]
            W = np.zeros(lam.shape[0])
            for m, a in zip(mu, al):
                W += 2.0 * m / a**2 * ((lam**a).sum(axis=1) - 3.0)
            return W
        if self.kind == "hyperfoam":
            lam = np.atleast_2d(np.asarray(lam, dtype=float))
            mu, al, beta = self._foam(p)
            lnJ = np.log(lam).sum(axis=1)
            W = np.zeros(lam.shape[0])
            for m, a in zip(mu, al):
                # (J^(-a beta) - 1) / beta, with the limit -a ln J for beta = 0
                vol = np.expm1(-a * beta * lnJ) / beta if beta != 0 else -a * lnJ
                W += 2.0 * m / a**2 * ((lam**a).sum(axis=1) - 3.0 + vol)
            return W
        _, _, I1, I2 = invariants(lam)
        return self.derivs(I1, I2, p)[0]

    # ------------------------------------------------- tau_i = lam_i dW/dlam_i
    def tau_dev(self, lam, p) -> np.ndarray:
        p = np.asarray(p, dtype=float)
        if self.kind == "ogden":
            lam = np.atleast_2d(np.asarray(lam, dtype=float))
            mu, al = p[0::2], p[1::2]
            t = np.zeros_like(lam)
            for m, a in zip(mu, al):
                t += 2.0 * m / a * lam**a
            return t
        if self.kind == "hyperfoam":
            lam = np.atleast_2d(np.asarray(lam, dtype=float))
            mu, al, beta = self._foam(p)
            J = np.prod(lam, axis=1)
            t = np.zeros_like(lam)
            for m, a in zip(mu, al):
                t += 2.0 * m / a * (lam**a - (J ** (-a * beta))[:, None])
            return t
        lam, l2, I1, I2 = invariants(lam)
        _, W1, W2, *_ = self.derivs(I1, I2, p)
        a = l2
        b = l2 * I1[:, None] - l2**2
        return 2.0 * a * W1[:, None] + 2.0 * b * W2[:, None]

    # ------------------------------------------- H_ij = d tau_i / d ln lam_j
    def dtau_deps(self, lam, p) -> np.ndarray:
        p = np.asarray(p, dtype=float)
        if self.kind == "ogden":
            lam = np.atleast_2d(np.asarray(lam, dtype=float))
            mu, al = p[0::2], p[1::2]
            d = np.zeros_like(lam)
            for m, a in zip(mu, al):
                d += 2.0 * m * lam**a
            H = np.zeros((lam.shape[0], 3, 3))
            for i in range(3):
                H[:, i, i] = d[:, i]
            return H
        if self.kind == "hyperfoam":
            lam = np.atleast_2d(np.asarray(lam, dtype=float))
            mu, al, beta = self._foam(p)
            J = np.prod(lam, axis=1)
            H = np.zeros((lam.shape[0], 3, 3))
            for m, a in zip(mu, al):
                H += (2.0 * m * beta * J ** (-a * beta))[:, None, None]
                for i in range(3):
                    H[:, i, i] += 2.0 * m * lam[:, i] ** a
            return H
        lam, l2, I1, I2 = invariants(lam)
        _, W1, W2, W11, W12, W22 = self.derivs(I1, I2, p)
        a = l2
        b = l2 * I1[:, None] - l2**2
        n = lam.shape[0]
        H = np.zeros((n, 3, 3))
        # second-order (curvature of invariants) terms
        H += 4.0 * W2[:, None, None] * a[:, :, None] * a[:, None, :]
        diag = 4.0 * (a * W1[:, None] + (l2 * I1[:, None] - 2.0 * l2**2) * W2[:, None])
        for i in range(3):
            H[:, i, i] += diag[:, i]
        # products of first derivatives of invariants
        H += 4.0 * (
            W11[:, None, None] * a[:, :, None] * a[:, None, :]
            + W12[:, None, None] * (a[:, :, None] * b[:, None, :] + b[:, :, None] * a[:, None, :])
            + W22[:, None, None] * b[:, :, None] * b[:, None, :]
        )
        return H

    # ---------------------------------------------- small-strain shear modulus
    def shear_modulus(self, p) -> float:
        p = np.asarray(p, dtype=float)
        if self.kind == "ogden":
            return float(np.sum(p[0::2]))
        if self.kind == "hyperfoam":
            return float(np.sum(self._foam(p)[0]))
        _, W1, W2, *_ = self.derivs(np.array([3.0]), np.array([3.0]), p)
        return float(2.0 * (W1[0] + W2[0]))

    def bulk_modulus(self, p) -> float:
        """Initial bulk modulus (compressible models): K0 = sum 2 mu_i (1/3 + beta_i)."""
        if not self.compressible:
            return float("inf")
        mu, al, beta = self._foam(p)
        return float(np.sum(2.0 * mu * (1.0 / 3.0 + beta)))

    def kinematics(self, mode: str, lam, p=None) -> np.ndarray:
        """Principal stretches (n,3) of a homogeneous test with stress-free lateral directions.

        Incompressible models: :func:`mode_stretches`. Hyperfoam with one Poisson ratio nu for
        all terms: the lateral stress tau_k = sum 2 mu_i/alpha_i (lam_k^alpha_i - J^(-alpha_i beta))
        vanishes for every term at once when lam_k = J^(-beta), which gives closed forms:
        uniaxial lam_2 = lam_3 = lam^(-nu); equibiaxial lam_3 = lam^(-2 beta/(1+beta));
        pure shear lam_3 = lam^(-beta/(1+beta)); volumetric lam_1 = lam_2 = lam_3 = lam.
        """
        if not self.compressible:
            return mode_stretches(mode, lam)
        lam = np.asarray(lam, dtype=float).ravel()
        nu = float(np.asarray(p, dtype=float)[-1])
        beta = nu / (1.0 - 2.0 * nu)
        one = np.ones_like(lam)
        if mode == "uniaxial":
            s = lam ** (-nu)
            return np.stack([lam, s, s], axis=1)
        if mode == "equibiaxial":
            return np.stack([lam, lam, lam ** (-2.0 * beta / (1.0 + beta))], axis=1)
        if mode == "pure_shear":
            return np.stack([lam, one, lam ** (-beta / (1.0 + beta))], axis=1)
        if mode == "volumetric":
            return np.stack([lam, lam, lam], axis=1)
        raise ValueError(f"unknown mode '{mode}'")

    def as_dict(self, p) -> Dict[str, float]:
        return {k: float(v) for k, v in zip(self.params, p)}


# --------------------------------------------------------------------- models
def _poly_derivs(I1, I2, p):
    """Mooney-Rivlin family, Abaqus polynomial N=2 ordering.

    p = (C10, C01, C20, C11, C02)
    W = C10 x + C01 y + C20 x^2 + C11 x y + C02 y^2, x = I1-3, y = I2-3
    """
    C10, C01, C20, C11, C02 = p
    x, y = I1 - 3.0, I2 - 3.0
    W = C10 * x + C01 * y + C20 * x**2 + C11 * x * y + C02 * y**2
    W1 = C10 + 2.0 * C20 * x + C11 * y
    W2 = C01 + C11 * x + 2.0 * C02 * y
    one = np.ones_like(I1)
    return W, W1, W2, 2.0 * C20 * one, C11 * one, 2.0 * C02 * one


def _embed(idx):
    """Wrap _poly_derivs for a subset of (C10, C01, C20, C11, C02)."""

    def f(I1, I2, p):
        full = np.zeros(5)
        full[list(idx)] = p
        return _poly_derivs(I1, I2, full)

    return f


def _yeoh_derivs(I1, I2, p):
    C10, C20, C30 = p
    x = I1 - 3.0
    W = C10 * x + C20 * x**2 + C30 * x**3
    W1 = C10 + 2 * C20 * x + 3 * C30 * x**2
    W11 = 2 * C20 + 6 * C30 * x
    z = np.zeros_like(I1)
    return W, W1, z, W11, z, z


def _ab_derivs(I1, I2, p):
    """Arruda-Boyce, 5-term series (Abaqus/Ansys/CalculiX form).

    W = mu sum_k C_k / lm^(2k-2) (I1^k - 3^k)
    """
    mu, lm = p
    W = np.zeros_like(I1)
    W1 = np.zeros_like(I1)
    W11 = np.zeros_like(I1)
    for k in range(1, 6):
        c = mu * AB_C[k - 1] / lm ** (2 * k - 2)
        W += c * (I1**k - 3.0**k)
        W1 += c * k * I1 ** (k - 1)
        if k >= 2:
            W11 += c * k * (k - 1) * I1 ** (k - 2)
    z = np.zeros_like(I1)
    return W, W1, z, W11, z, z


def _gent_derivs(I1, I2, p):
    """Gent: W = -mu Jm / 2 ln(1 - (I1-3)/Jm). NaN outside the domain."""
    mu, Jm = p
    x = I1 - 3.0
    with np.errstate(invalid="ignore", divide="ignore"):
        r = 1.0 - x / Jm
        r = np.where(r > 0, r, np.nan)
        W = -0.5 * mu * Jm * np.log(r)
        W1 = 0.5 * mu / r
        W11 = 0.5 * mu / (Jm * r**2)
    z = np.zeros_like(I1)
    return W, W1, z, W11, z, z


def _ogden(n):
    params = []
    for i in range(1, n + 1):
        params += [f"mu{i}", f"alpha{i}"]
    return Model(
        name=f"ogden{n}",
        label=f"Ogden N={n}",
        params=params,
        linear=False,
        kind="ogden",
        moduli=[f"mu{i}" for i in range(1, n + 1)],
    )


def _hyperfoam(n):
    params = []
    for i in range(1, n + 1):
        params += [f"mu{i}", f"alpha{i}"]
    return Model(
        name=f"hyperfoam{n}",
        label=f"Hyperfoam (Ogden-Hill) N={n}",
        params=params + ["nu"],
        linear=False,
        kind="hyperfoam",
        moduli=[f"mu{i}" for i in range(1, n + 1)],
        compressible=True,
    )


# Compressible foam models (Abaqus/CalculiX *HYPERFOAM, one Poisson ratio nu for all terms):
# W = sum 2 mu_i/alpha_i^2 [lam1^a_i + lam2^a_i + lam3^a_i - 3 + (J^(-a_i beta) - 1)/beta],
# beta = nu / (1 - 2 nu). Kept apart from MODELS so that rubber fits never pick a foam model.
FOAM_MODELS: Dict[str, Model] = {f"hyperfoam{n}": _hyperfoam(n) for n in (1, 2, 3)}

MODELS: Dict[str, Model] = {
    "neo_hookean": Model("neo_hookean", "Neo-Hookean", ["C10"], True, "invariant", _embed([0]), ["C10"]),
    "mooney_rivlin2": Model(
        "mooney_rivlin2", "Mooney-Rivlin (2 parameters)", ["C10", "C01"], True, "invariant", _embed([0, 1]), ["C10", "C01"]
    ),
    "mooney_rivlin3": Model(
        "mooney_rivlin3",
        "Mooney-Rivlin (3 parameters)",
        ["C10", "C01", "C11"],
        True,
        "invariant",
        _embed([0, 1, 3]),
        ["C10", "C01", "C11"],
    ),
    "mooney_rivlin5": Model(
        "mooney_rivlin5",
        "Mooney-Rivlin (5 parameters) = polynomial N=2",
        ["C10", "C01", "C20", "C11", "C02"],
        True,
        "invariant",
        _poly_derivs,
        ["C10", "C01", "C20", "C11", "C02"],
    ),
    "yeoh": Model("yeoh", "Yeoh", ["C10", "C20", "C30"], True, "invariant", _yeoh_derivs, ["C10", "C20", "C30"]),
    "arruda_boyce": Model(
        "arruda_boyce", "Arruda-Boyce (5-term series)", ["mu", "lambda_m"], False, "invariant", _ab_derivs, ["mu"]
    ),
    "gent": Model("gent", "Gent", ["mu", "Jm"], False, "invariant", _gent_derivs, ["mu"]),
    "ogden1": _ogden(1),
    "ogden2": _ogden(2),
    "ogden3": _ogden(3),
}


def get_model(name: str) -> Model:
    key = name.lower().replace("-", "_").replace(" ", "_")
    aliases = {"neohookean": "neo_hookean", "nh": "neo_hookean", "mooney_rivlin": "mooney_rivlin2",
               "mr": "mooney_rivlin2", "ab": "arruda_boyce", "ogden": "ogden3", "hyperfoam": "hyperfoam2"}
    key = aliases.get(key, key)
    if key in FOAM_MODELS:
        return FOAM_MODELS[key]
    if key not in MODELS:
        raise KeyError(f"unknown model '{name}'. Available: {sorted(MODELS) + sorted(FOAM_MODELS)}")
    return MODELS[key]


# ------------------------------------------------------ homogeneous test modes
MODES = ("uniaxial", "equibiaxial", "pure_shear")


def mode_stretches(mode: str, lam: Sequence[float]) -> np.ndarray:
    """Principal stretches (n,3) of an incompressible homogeneous test.

    Direction 1 is the loaded direction; direction 3 is always stress-free.
    """
    lam = np.asarray(lam, dtype=float).ravel()
    if mode == "uniaxial":
        return np.stack([lam, lam**-0.5, lam**-0.5], axis=1)
    if mode == "equibiaxial":
        return np.stack([lam, lam, lam**-2.0], axis=1)
    if mode == "pure_shear":
        return np.stack([lam, np.ones_like(lam), 1.0 / lam], axis=1)
    raise ValueError(f"unknown mode '{mode}', expected one of {MODES}")


def nominal_stress(model: Model | str, p, mode: str, lam) -> np.ndarray:
    """Nominal (engineering, 1st Piola-Kirchhoff) stress P_11 for a test mode.

    sigma_1 = tau_1 - tau_3 (sigma_3 = 0 fixes the pressure); P_11 = sigma_1/lambda_1.
    Compressible models: the kinematics make tau_3 = 0, so the same formula gives
    P_11 = tau_1 / lambda_1.
    """
    if isinstance(model, str):
        model = get_model(model)
    L = model.kinematics(mode, lam, p)
    t = model.tau_dev(L, p)
    return (t[:, 0] - t[:, 2]) / L[:, 0]


def nominal_stress_dp(model: Model, p, mode: str, lam) -> np.ndarray:
    """Columns d P_11 / d p_k for linear models (stress = A p)."""
    p = np.asarray(p, dtype=float)
    cols = []
    for k in range(len(p)):
        e = np.zeros_like(p)
        e[k] = 1.0
        cols.append(nominal_stress(model, e, mode, lam))
    return np.stack(cols, axis=1)
