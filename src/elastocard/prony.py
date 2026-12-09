"""Prony-series fit of a stress-relaxation curve.

Model:  G(t) = G_inf + sum_i G_i exp(-t / tau_i),   G_0 = G_inf + sum_i G_i.
Output in the normalized form used by Abaqus/Ansys/FEBio:
g_i = G_i / G_0, tau_i, g_inf = 1 - sum g_i (all g_i >= 0).

Method: relaxation times on a log grid (``per_decade`` per decade over the data
range), non-negative least squares (NNLS) for G_inf and G_i; terms with g_i below
``drop`` are removed and the remaining tau_i are polished jointly with the
weights (bounded nonlinear least squares in log tau, tau kept inside the
data time range). Works on any relaxation
modulus (shear G, Young's E, or a stress at fixed strain): the normalized
coefficients are the same.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List

import numpy as np
from scipy.optimize import least_squares, nnls


@dataclass
class PronyResult:
    g: List[float]
    tau: List[float]
    g_inf: float
    G0: float
    rms_rel: float
    max_rel: float

    @property
    def n(self) -> int:
        return len(self.g)

    def relax(self, t) -> np.ndarray:
        """Normalized relaxation function g(t) = G(t)/G0."""
        t = np.asarray(t, dtype=float)
        return self.g_inf + sum(gi * np.exp(-t / ti) for gi, ti in zip(self.g, self.tau))

    def to_dict(self) -> dict:
        return {"g": self.g, "tau": self.tau, "g_inf": self.g_inf, "G0": self.G0,
                "rms_rel": self.rms_rel, "max_rel": self.max_rel,
                "convention": "G(t)/G0 = g_inf + sum g_i exp(-t/tau_i)"}

    def summary(self) -> str:
        s = [f"Prony series, {self.n} terms, G0 = {self.G0:.6g}, g_inf = {self.g_inf:.6g}"]
        s += [f"  g{i+1} = {g:.6g}  tau{i+1} = {t:.6g}" for i, (g, t) in enumerate(zip(self.g, self.tau))]
        s.append(f"  rms rel err {100*self.rms_rel:.3f} %, max {100*self.max_rel:.3f} %")
        return "\n".join(s)


def fit_prony(t, G, *, per_decade: float = 1.0, drop: float = 1e-4, polish: bool = True,
              max_terms: int | None = None) -> PronyResult:
    t = np.asarray(t, dtype=float).ravel()
    G = np.asarray(G, dtype=float).ravel()
    if t.shape != G.shape:
        raise ValueError("t and G must have the same length")
    if np.any(t < 0):
        raise ValueError("times must be non-negative")
    tp = t[t > 0]
    if tp.size < 2:
        raise ValueError("need at least two positive times")
    lo, hi = np.log10(tp.min()), np.log10(tp.max())
    n = max(1, int(np.ceil((hi - lo) * per_decade)) + 1)
    taus = np.logspace(lo, hi, n)
    w = 1.0 / np.maximum(np.abs(G), 1e-12 * np.max(np.abs(G)))  # relative error weights

    def design(tt, tau):
        return np.column_stack([np.ones_like(tt)] + [np.exp(-tt / ti) for ti in tau])

    A = design(t, taus) * w[:, None]
    coef, _ = nnls(A, G * w)
    G0 = coef.sum()
    keep = coef[1:] / G0 > drop
    taus, Gi = taus[keep], coef[1:][keep]
    Ginf = coef[0]
    if max_terms is not None and len(taus) > max_terms:
        idx = np.sort(np.argsort(Gi)[::-1][:max_terms])
        taus = taus[idx]
        A = design(t, taus) * w[:, None]
        coef, _ = nnls(A, G * w)
        Ginf, Gi = coef[0], coef[1:]

    if polish and len(taus) > 0:
        k = len(taus)
        x0 = np.concatenate([[Ginf], Gi, np.log(taus)])
        lb = np.concatenate([[0.0], np.zeros(k), np.full(k, np.log(tp.min()))])
        ub = np.concatenate([[np.inf], np.full(k, np.inf), np.full(k, np.log(tp.max()))])

        def r(x):
            return (design(t, np.exp(x[k + 1:])) @ x[: k + 1] - G) * w

        x0 = np.clip(x0, lb, ub)
        res = least_squares(r, x0, bounds=(lb, ub), x_scale="jac")
        if np.sum(res.fun**2) <= np.sum(r(x0) ** 2):
            Ginf, Gi, taus = res.x[0], res.x[1: k + 1], np.exp(res.x[k + 1:])

    if polish and len(taus) > 0:  # drop terms the polish made negligible, then re-solve the weights
        G0p = Ginf + Gi.sum()
        keep = Gi / G0p > drop
        if not keep.all():
            taus = taus[keep]
            coef, _ = nnls(design(t, taus) * w[:, None], G * w)
            Ginf, Gi = coef[0], coef[1:]
    order = np.argsort(taus)
    taus, Gi = taus[order], Gi[order]
    G0 = Ginf + Gi.sum()
    pred = design(t, taus) @ np.concatenate([[Ginf], Gi])
    rel = (pred - G) * w
    return PronyResult(g=[float(x) for x in Gi / G0], tau=[float(x) for x in taus], g_inf=float(Ginf / G0),
                       G0=float(G0), rms_rel=float(np.sqrt(np.mean(rel**2))), max_rel=float(np.max(np.abs(rel))))


def instantaneous_scale(prony: PronyResult | None, basis: str) -> float:
    """Factor that turns hyperelastic moduli of ``basis`` into instantaneous moduli.

    basis = "instantaneous": 1. basis = "long_term": 1/g_inf (the hyperelastic
    curves were measured at equilibrium; mu_0 = mu_inf / g_inf).
    """
    if prony is None or basis == "instantaneous":
        return 1.0
    if basis == "long_term":
        if prony.g_inf <= 0:
            raise ValueError("g_inf = 0: long-term moduli cannot be scaled to instantaneous ones")
        return 1.0 / prony.g_inf
    raise ValueError("basis must be 'instantaneous' or 'long_term'")
