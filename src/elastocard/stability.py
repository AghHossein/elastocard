"""Drucker stability check for hyperelastic models.

Criterion (as in the Abaqus Analysis User's Guide, "Hyperelastic behavior of
rubberlike materials", section on Drucker stability): d tau : d eps > 0 for every
admissible increment, with tau the Kirchhoff stress and eps the logarithmic
strain. For an incompressible material the increments satisfy
d eps_1 + d eps_2 + d eps_3 = 0, so the pressure drops out and the criterion is
positive definiteness of the 2x2 matrix  M = T^T H T,  H_ij = d tau_i / d eps_j,
T = [[1, 0], [0, 1], [-1, -1]], evaluated in the principal frame. For a
compressible model (hyperfoam) every increment is admissible and the criterion is
positive definiteness of H itself; the volumetric path is checked as well.

The material is checked on the uniaxial, equibiaxial and pure-shear paths for
stretches lambda in [0.1, 10] (default), i.e. nominal strain -0.9 ... 9 in
tension and compression. A second, weaker indicator is reported too: the slope
dP/dlambda of the nominal stress along each test path.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple

import numpy as np

from .models import MODES, Model, get_model, mode_stretches, nominal_stress

_T = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, -1.0]])


@dataclass
class ModeStability:
    mode: str
    stable_range: Tuple[float, float]  # contiguous stable stretch interval containing 1
    unstable_stretches: List[float]  # grid points that fail (sorted)
    undefined_stretches: List[float]  # outside model domain (e.g. Gent locking)
    min_eig_at_1: float

    @property
    def fully_stable(self) -> bool:
        return not self.unstable_stretches and not self.undefined_stretches


@dataclass
class StabilityReport:
    model: str
    lam_min: float
    lam_max: float
    modes: Dict[str, ModeStability] = field(default_factory=dict)

    @property
    def stable(self) -> bool:
        return all(m.fully_stable for m in self.modes.values())

    def summary(self) -> str:
        lines = [f"Drucker stability, {self.model}, stretch {self.lam_min:g}-{self.lam_max:g}:"]
        for m in self.modes.values():
            lo, hi = m.stable_range
            state = "stable over the whole range" if m.fully_stable else f"stable for {lo:.4g} <= lambda <= {hi:.4g}"
            extra = ""
            if m.undefined_stretches:
                extra = f" (model undefined beyond lambda={min(m.undefined_stretches, key=lambda v: abs(np.log(v))):.4g})"
            lines.append(f"  {m.mode:12s}: {state}{extra}")
        return "\n".join(lines)

    def to_dict(self) -> dict:
        return {
            "stable": self.stable,
            "lambda_range": [self.lam_min, self.lam_max],
            "modes": {
                k: {
                    "fully_stable": v.fully_stable,
                    "stable_range": list(v.stable_range),
                    "first_unstable_below_1": max([x for x in v.unstable_stretches if x < 1], default=None),
                    "first_unstable_above_1": min([x for x in v.unstable_stretches if x > 1], default=None),
                    "undefined_from": (min(v.undefined_stretches, key=lambda s: abs(np.log(s)))
                                       if v.undefined_stretches else None),
                }
                for k, v in self.modes.items()
            },
        }


def drucker_matrix_min_eig(model: Model, p, lam3: np.ndarray) -> np.ndarray:
    """Smallest eigenvalue of the Drucker matrix. Incompressible: T^T H T (isochoric
    increments only). Compressible: H itself (all increments are admissible)."""
    H = model.dtau_deps(lam3, p)
    H = 0.5 * (H + np.transpose(H, (0, 2, 1)))
    M = H if model.compressible else np.einsum("ia,nij,jb->nab", _T, H, _T)
    with np.errstate(invalid="ignore"):
        ev = np.full(M.shape[0], np.nan)
        ok = np.all(np.isfinite(M), axis=(1, 2))
        if ok.any():
            ev[ok] = np.linalg.eigvalsh(M[ok])[:, 0]
    return ev


def check_stability(model: Model | str, p, lam_min: float = 0.1, lam_max: float = 10.0, n: int = 2001,
                    modes=None) -> StabilityReport:
    """Drucker stability of ``model`` with parameters ``p`` on the test paths.

    Default paths: uniaxial, equibiaxial, pure shear; compressible models also volumetric.
    """
    if isinstance(model, str):
        model = get_model(model)
    if modes is None:
        modes = MODES + ("volumetric",) if model.compressible else MODES
    lam = np.unique(np.concatenate([np.geomspace(lam_min, lam_max, n), [1.0]]))
    rep = StabilityReport(model.name, lam_min, lam_max)
    i1 = int(np.argmin(np.abs(lam - 1.0)))
    for mode in modes:
        L = model.kinematics(mode, lam, p)
        ev = drucker_matrix_min_eig(model, p, L)
        undefined = ~np.isfinite(ev)
        bad = (ev <= 0) & ~undefined
        fail = bad | undefined
        # contiguous interval around lambda = 1
        lo = i1
        while lo > 0 and not fail[lo - 1]:
            lo -= 1
        hi = i1
        while hi < len(lam) - 1 and not fail[hi + 1]:
            hi += 1
        if fail[i1]:
            rng = (float("nan"), float("nan"))
        else:
            rng = (float(lam[lo]), float(lam[hi]))
        rep.modes[mode] = ModeStability(
            mode=mode,
            stable_range=rng,
            unstable_stretches=[float(x) for x in lam[bad]],
            undefined_stretches=[float(x) for x in lam[undefined]],
            min_eig_at_1=float(ev[i1]),
        )
    return rep


def path_slopes(model: Model | str, p, mode: str, lam) -> np.ndarray:
    """dP/dlambda along a test path (central differences of the analytical stress)."""
    if isinstance(model, str):
        model = get_model(model)
    lam = np.asarray(lam, dtype=float)
    h = 1e-6 * np.maximum(1.0, lam)
    return (nominal_stress(model, p, mode, lam + h) - nominal_stress(model, p, mode, lam - h)) / (2 * h)
