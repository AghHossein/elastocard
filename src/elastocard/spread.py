"""How far apart are models that fit the same single-mode data about equally well?

A fit to one deformation mode does not fix the response in the others. The spread between comparable
models shows how much is left open, and which extra test would separate them.

Rule: the models in ``COMPARE_MODELS`` are compared. A model counts when its error on the data is at most
twice the best one or within 2 percentage points of it, its terms do not cancel, it has at most one
parameter per 3 data points, and it is Drucker-stable in the mode up to the stretch shown; comparable models that are not
stable there are named instead of being dropped silently. These models
are a sample: the range is not a bound, and the real response can lie outside it.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Dict, List, Optional

import numpy as np

from .models import MODES, get_model, nominal_stress

# the same set for library, CLI, MCP and the hosted server; the 5- and 6-parameter models are left out (slow, rarely determined)
COMPARE_MODELS = ("neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "yeoh", "arruda_boyce", "gent", "ogden1", "ogden2")
REL_TOL, ABS_TOL = 2.0, 0.02
HEADLINE = 1.5  # stretch at which the one-line summary is given (2/3 in compression), clipped to the data range
GRID = (1.1, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 7.0, 10.0)
NAMES = {"uniaxial": "uniaxial", "equibiaxial": "equibiaxial", "pure_shear": "pure shear"}


@dataclass
class ModeRange:
    """Smallest and largest nominal stress (by magnitude) the comparable models predict at one stretch.
    low and high are None when fewer than two of them are stable there."""

    mode: str
    stretch: float
    low: Optional[float]
    high: Optional[float]
    low_model: Optional[str]
    high_model: Optional[str]
    unstable: List[str]  # comparable models that are not Drucker-stable here: no number is given for them

    @property
    def ratio(self) -> float:
        return self.high / self.low if self.low is not None and self.high * self.low > 0 else float("inf")


@dataclass
class ModeSpread:
    fitted_mode: str
    models: Dict[str, float]  # comparable models -> rms error on the data
    headline: List[ModeRange]  # one per mode that was not tested
    table: List[ModeRange]  # the same at more stretches inside the data range
    extra_test: Optional[str]  # the mode whose test separates the models most
    unit: str = ""
    equivalent: str = ""  # another test with the same information

    def lines(self) -> List[str]:
        """The summary as text, one line per untested mode."""
        if not self.headline:
            return [f"only {NAMES[self.fitted_mode]} data, and fewer than two comparable models: how far the other modes "
                    "are off cannot be estimated"]
        out = [f"only {NAMES[self.fitted_mode]} data: {len(self.models)} models fit it about equally well but differ in the other modes "
               "(range of the models compared, not a bound)"]
        for r in self.headline:
            if r.low is None:
                out.append(f"{NAMES[r.mode]} at stretch {r.stretch:.3g}: no range, {', '.join(r.unstable)} unstable there")
                continue
            out.append(f"{NAMES[r.mode]} at stretch {r.stretch:.3g}: {r.low:.2g} to {r.high:.2g}{self.unit and ' ' + self.unit} "
                       f"depending on the model ({r.low_model} to {r.high_model})"
                       + (f"; {', '.join(r.unstable)} unstable there" if r.unstable else ""))
        out.append(f"the one extra test that separates them most: {NAMES[self.extra_test]}{self.equivalent}")
        return out

    def to_dict(self) -> dict:
        row = lambda r: {**asdict(r), "ratio": r.ratio if np.isfinite(r.ratio) else None}  # noqa: E731
        return {"fitted_mode": self.fitted_mode, "models": self.models, "stress_unit": self.unit or None,
                "headline": [row(r) for r in self.headline], "table": [row(r) for r in self.table],
                "extra_test": self.extra_test, "summary": self.lines()}


def _range_at(fits, mode: str, lam: float) -> Optional[ModeRange]:
    vals, unstable = [], []
    for r in fits:
        lo, hi = r.stability.modes[mode].stable_range
        if lo <= lam <= hi:
            vals.append((float(nominal_stress(get_model(r.model), r.p, mode, [lam])[0]), r.model))
        else:
            unstable.append(r.model)
    if len(vals) < 2:
        return ModeRange(mode, float(lam), None, None, None, None, unstable) if unstable else None
    vals.sort(key=lambda t: abs(t[0]))
    return ModeRange(mode, float(lam), vals[0][0], vals[-1][0], vals[0][1], vals[-1][1], unstable)


def mode_spread(curves, results=None, error: str = "absolute") -> Optional[ModeSpread]:
    """Spread of comparable models in the modes that were not tested.

    ``curves``: the fitted data. ``results``: fits already made with the same ``error`` (missing models are
    fitted here). Returns None when the data cover more than one mode, or for foams.
    """
    from .fit import MAX_PARAM_FRACTION, TestCurve, fit, mean_rms

    curves = [curves] if isinstance(curves, TestCurve) else list(curves)
    results = list(results or [])
    if len({c.mode for c in curves}) != 1 or any(get_model(r.model).compressible for r in results):
        return None
    have, npts = {r.model: r for r in results}, sum(len(c.stress) for c in curves)
    fits = []
    for name in COMPARE_MODELS:
        if len(get_model(name).params) > npts * MAX_PARAM_FRACTION:
            continue
        try:
            r = have.get(name) or fit(curves, name, error=error)
        except Exception:  # noqa: BLE001 - a model that cannot be fitted is not comparable
            continue
        if not any(w.startswith("ill-conditioned") for w in r.warnings):
            fits.append(r)
    if fits:
        best = min(mean_rms(r) for r in fits)
        fits = sorted((r for r in fits if mean_rms(r) <= max(REL_TOL * best, best + ABS_TOL)), key=mean_rms)
    fitted = curves[0].mode
    lo, hi = min(float(c.stretch.min()) for c in curves), max(float(c.stretch.max()) for c in curves)
    tension = hi >= 1.0 / lo  # the side of stretch 1 that the data explore further
    side = (lambda x: x) if tension else (lambda x: 1.0 / x)
    reach = hi if tension else 1.0 / lo
    head, table = [], []
    for mode in (m for m in MODES if m != fitted):
        r = _range_at(fits, mode, side(min(HEADLINE, reach)))
        if r:
            head.append(r)
        table += [r for r in (_range_at(fits, mode, side(x)) for x in GRID if x <= reach) if r]
    # a comparable model that is unstable in a mode disagrees more than any number shows, so it counts first
    extra = max(head, key=lambda r: (len(r.unstable), r.ratio)) if head else None
    equivalent = ""
    if extra and fitted == "uniaxial" and extra.mode == "equibiaxial" and tension:
        equivalent = (f" (or lubricated uniaxial compression to stretch {extra.stretch ** -2:.2g}, which is equivalent for an "
                      "incompressible material)")
    units = {c.stress_unit for c in curves}
    return ModeSpread(fitted, {r.model: mean_rms(r) for r in fits}, head, table, extra.mode if extra else None,
                      (units.pop() or "") if len(units) == 1 else "", equivalent)
