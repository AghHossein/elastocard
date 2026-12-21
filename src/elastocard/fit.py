"""Least-squares fitting of hyperelastic models to homogeneous test curves.

Data: one or several curves of nominal (engineering) stress versus stretch in
uniaxial, equibiaxial or pure-shear (planar) tension/compression, assumed
incompressible.

Method
------
* Residual of point i of curve k: (P_model - P_i) / s_i / sqrt(n_k), with
  s_i = max_k |P| for the default ``error="absolute"`` (error relative to the
  curve's maximum stress) and s_i = max(|P_i|, floor * max_k |P|) for ``error="relative"``. Dividing by sqrt(n_k) gives every curve
  the same total weight regardless of its number of points.
* Models linear in their parameters (Neo-Hookean, Mooney-Rivlin, Yeoh) are
  solved exactly by linear least squares.
* Ogden, Arruda-Boyce and Gent are separable (linear in the moduli for fixed
  shape parameters alpha_i, lambda_m, J_m). They are solved by variable
  projection over the shape parameters from a grid of starts, then polished
  jointly. Ogden exponents keep the sign of their start, 0.2 <= |alpha| <= 30.
  Fits whose moduli cancel (max |mu_i| > 100 mu0) are discarded when others exist.
* Hyperfoam (compressible): separable in mu_i for fixed (alpha_i, nu), solved the
  same way; -0.4 <= nu <= 0.45. With data from one deformation mode only, nu is
  fixed at 0 (typical of open-cell foams) unless ``fixed={"nu": ...}`` is given.
* Among the candidates, the best one that is Drucker-stable over the stretch
  range of each curve (in that curve's mode) is returned when ``prefer_stable``;
  otherwise the best one, with a warning.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Sequence

import numpy as np
from scipy.optimize import least_squares

from .models import MODES, Model, get_model, nominal_stress
from .stability import StabilityReport, check_stability

ALPHA_MIN, ALPHA_MAX = 0.2, 30.0  # bounds on |alpha_i| of Ogden terms
NU_MIN, NU_MAX = -0.4, 0.45  # bounds on the hyperfoam Poisson ratio
MAX_MODULUS_RATIO = 10.0  # fits with max |mu_i| > ratio * mu0 are treated as ill-conditioned
MIN_ALPHA_GAP = 0.01  # Ogden/hyperfoam exponents closer than 1 % (relative) duplicate a term
MAX_PARAM_FRACTION = 1.0 / 3.0  # at most one free parameter per three data points


def ill_conditioning(model: Model, p) -> str | None:
    """Reason why a fit is ill-conditioned (its terms cancel), or None."""
    if model.linear:
        return None
    p = np.asarray(p, dtype=float)
    lin, _ = _split(model)
    mu0 = abs(model.shear_modulus(p))
    if not mu0 > 0:
        return "initial shear modulus is not positive"
    ratio = float(np.max(np.abs(p[lin])) / mu0)
    if ratio > MAX_MODULUS_RATIO:
        return f"moduli cancel each other (max |modulus| = {ratio:.3g} x mu0)"
    if model.kind in ("ogden", "hyperfoam"):
        al = [p[model.params.index(f"alpha{i}")] for i in range(1, len(model.moduli) + 1)]
        for i in range(len(al)):
            for j in range(i + 1, len(al)):
                if abs(al[i] - al[j]) <= MIN_ALPHA_GAP * max(abs(al[i]), abs(al[j])):
                    return f"exponents alpha{i + 1} = {al[i]:.4g} and alpha{j + 1} = {al[j]:.4g} nearly coincide"
    return None


@dataclass
class TestCurve:
    """One measured curve. ``stretch`` = 1 + engineering strain.

    ``stress_measure``: ``"nominal"`` (force / undeformed area, the default) or ``"true"`` (Cauchy);
    true stress is converted to nominal with P = sigma / lambda, exact for an incompressible
    material in all three modes. ``stress_unit`` (optional, e.g. ``"MPa"``) enables a plausibility
    check of the small-strain modulus. Plausibility problems are raised (clear mistakes) or
    collected in ``warnings`` (suspicious data), which :func:`fit` passes on.
    """

    __test__ = False  # not a pytest test class

    mode: str
    stretch: np.ndarray
    stress: np.ndarray  # nominal stress, any consistent unit
    label: str = ""
    stress_measure: str = "nominal"
    stress_unit: str | None = None
    warnings: List[str] = field(default_factory=list, compare=False)

    def __post_init__(self):
        if self.mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}, got '{self.mode}'")
        self.stretch = np.asarray(self.stretch, dtype=float).ravel()
        self.stress = np.asarray(self.stress, dtype=float).ravel()
        name = f"curve '{self.label}'" if self.label else f"{self.mode} curve"
        if self.stretch.shape != self.stress.shape:
            raise ValueError(f"{name}: stretch and stress must have the same length")
        if not (np.all(np.isfinite(self.stretch)) and np.all(np.isfinite(self.stress))):
            raise ValueError(f"{name}: stretch and stress must be finite numbers (NaN or inf found)")
        if np.any(self.stretch <= 0):
            raise ValueError(f"{name}: stretches must be positive (did you pass strain? use TestCurve.from_strain)")
        if np.max(self.stretch) > 20:
            raise ValueError(f"{name}: stretch up to {np.max(self.stretch):g} - is this percent strain? Stretch = "
                             "1 + strain, with strain as a fraction (150 % -> 2.5)")
        if self.stress_measure == "true":
            self.stress = self.stress / self.stretch
            self.warnings.append(f"{name}: true stress converted to nominal, P = sigma / lambda (exact only if "
                                 "incompressible)")
        elif self.stress_measure != "nominal":
            raise ValueError(f"{name}: stress_measure must be 'nominal' or 'true'")
        at1 = np.abs(self.stretch - 1.0) <= 1e-12
        smax = np.max(np.abs(self.stress)) if self.stress.size else 0.0
        if at1.any() and smax > 0 and np.max(np.abs(self.stress[at1])) > 0.05 * smax:
            self.warnings.append(f"{name}: stress {np.max(np.abs(self.stress[at1])):.3g} at stretch 1 (preload or "
                                 "offset?) - the point is ignored; subtract the offset if it is real")
        keep = ~at1  # the origin carries no information
        self.stretch, self.stress = self.stretch[keep], self.stress[keep]
        if self.stress.size == 0:
            raise ValueError(f"{name}: no data points away from stretch 1")
        smax = np.max(np.abs(self.stress))
        if smax == 0:
            raise ValueError(f"{name}: all stresses are zero")
        # sign: nominal stress has the sign of (stretch - 1) in all three modes
        big = np.abs(self.stress) > 0.02 * smax
        wrong = big & (np.sign(self.stress) != np.sign(self.stretch - 1.0))
        if wrong.sum() > 0.5 * big.sum():
            raise ValueError(f"{name}: {wrong.sum()} of {big.sum()} points have stress of the wrong sign (tension "
                             "positive, compression negative, stretch < 1 in compression). Give compression stress "
                             "as a negative number, or strain/stretch below 1")
        if wrong.any():
            self.warnings.append(f"{name}: {wrong.sum()} point(s) with stress of the wrong sign for their stretch "
                                 f"(e.g. stretch {self.stretch[wrong][0]:.4g}, stress {self.stress[wrong][0]:.4g})")
        if self.stress_unit:
            E = self.small_strain_modulus()
            scale = {"pa": 1e-6, "kpa": 1e-3, "mpa": 1.0, "gpa": 1e3, "psi": 6.894757e-3,
                     "ksi": 6.894757}.get(self.stress_unit.lower())
            if scale is None:
                self.warnings.append(f"{name}: unknown stress unit '{self.stress_unit}', modulus not checked")
            elif not 1e-4 <= abs(E) * scale <= 1e3:
                self.warnings.append(f"{name}: small-strain modulus about {abs(E) * scale:.3g} MPa, outside the "
                                     "plausible 1e-4 ... 1e3 MPa for elastomers, gels and foams - check the units")

    def small_strain_modulus(self) -> float:
        """Rough small-strain modulus dP/dlambda from the (up to 3) points closest to stretch 1."""
        k = np.argsort(np.abs(self.stretch - 1.0))[:3]
        e = self.stretch[k] - 1.0
        return float(np.sum(e * self.stress[k]) / np.sum(e**2))

    @classmethod
    def from_strain(cls, mode, strain, stress, label="", **kw):
        return cls(mode, 1.0 + np.asarray(strain, dtype=float), stress, label, **kw)


@dataclass
class ModeError:
    mode: str
    n: int
    rms_rel: float  # root-mean-square error divided by the scale s_i (see error_measure)
    max_rel: float
    r2: float


@dataclass
class FitResult:
    model: str
    params: Dict[str, float]
    errors: List[ModeError]
    stability: StabilityReport
    warnings: List[str] = field(default_factory=list)
    modes_fitted: List[str] = field(default_factory=list)
    stretch_range: Dict[str, List[float]] = field(default_factory=dict)
    error_measure: str = "absolute"
    alternatives: List[Dict] = field(default_factory=list)

    @property
    def p(self) -> np.ndarray:
        return np.array([self.params[k] for k in get_model(self.model).params])

    @property
    def shear_modulus(self) -> float:
        return get_model(self.model).shear_modulus(self.p)

    def predict(self, mode: str, stretch) -> np.ndarray:
        return nominal_stress(get_model(self.model), self.p, mode, stretch)

    def to_dict(self) -> dict:
        return {
            "model": self.model,
            "convention": "Abaqus/CalculiX (see elastocard.models)",
            "params": self.params,
            "initial_shear_modulus": self.shear_modulus,
            "error_measure": self.error_measure,
            "errors": [e.__dict__ for e in self.errors],
            "modes_fitted": self.modes_fitted,
            "stretch_range": self.stretch_range,
            "stability": self.stability.to_dict(),
            "warnings": self.warnings,
        }

    def summary(self) -> str:
        m = get_model(self.model)
        out = [f"{m.label}: " + ", ".join(f"{k} = {v:.6g}" for k, v in self.params.items()),
               f"  initial shear modulus mu0 = {self.shear_modulus:.6g}"]
        for e in self.errors:
            out.append(f"  {e.mode:12s} n={e.n:3d}  rms err {100*e.rms_rel:6.2f} %  max {100*e.max_rel:6.2f} %  R2 {e.r2:.5f}")
        out.insert(2, "  errors relative to each curve's maximum stress" if self.error_measure == "absolute"
                   else "  errors relative to each point's stress (floor %g x max)" % 0.05)
        out.append(self.stability.summary())
        out += [f"  WARNING: {w}" for w in self.warnings]
        return "\n".join(out)


# ------------------------------------------------------------------ helpers
def _scales(curves, error, floor):
    out = []
    for c in curves:
        pmax = np.max(np.abs(c.stress))
        if error == "relative":
            s = np.maximum(np.abs(c.stress), floor * pmax)
        elif error == "absolute":
            s = np.full_like(c.stress, pmax)
        else:
            raise ValueError("error must be 'relative' or 'absolute'")
        out.append(s * np.sqrt(len(c.stress)))
    return out


def _split(model: Model):
    """Indices of linear (moduli) and shape parameters."""
    if model.linear:
        return list(range(len(model.params))), []
    lin = [i for i, k in enumerate(model.params) if k in model.moduli]
    shp = [i for i in range(len(model.params)) if i not in lin]
    return lin, shp


def _design(model, curves, scales, lin, shp, s):
    """Weighted design matrix of the linear parameters for shape params s."""
    p = np.zeros(len(model.params))
    p[shp] = s
    rows = []
    for c, sc in zip(curves, scales):
        cols = []
        for i in lin:
            # nominal stress is linear in the moduli for fixed shape parameters
            q = p.copy()
            q[lin] = 0.0
            q[i] = 1.0
            cols.append(nominal_stress(model, q, c.mode, c.stretch))
        rows.append(np.stack(cols, axis=1) / sc[:, None])
    return np.vstack(rows)


def _rhs(curves, scales):
    return np.concatenate([c.stress / sc for c, sc in zip(curves, scales)])


def _residual_full(model, curves, scales, p):
    return np.concatenate([(nominal_stress(model, p, c.mode, c.stretch) - c.stress) / sc
                           for c, sc in zip(curves, scales)])


def _starts(model: Model, curves) -> List[np.ndarray]:
    if model.kind == "hyperfoam":
        n = len(model.moduli)
        grid = (-8, -4, -2, -1, 1, 2, 4, 8, 12)
        al = [np.array(c, float) for c in itertools.combinations(grid, n)]
        return [np.concatenate([a, [nu]]) for a in al for nu in (0.0, 0.25)]
    if model.kind == "ogden":
        n = len(model.moduli)
        if n == 1:
            return [np.array([a]) for a in (-8, -4, -2, -1, 1, 1.5, 2, 3, 4, 6, 8, 12)]
        grid = (-8, -4, -2, -1, 1, 2, 3, 5, 8)
        out = [np.array(c, float) for c in itertools.combinations(grid, n)]
        if n == 3:
            out.append(np.array([1.3, 5.0, -2.0]))
        return out
    if model.name == "arruda_boyce":
        return [np.array([v]) for v in (1.2, 1.5, 2.0, 3.0, 5.0, 8.0, 15.0, 30.0)]
    if model.name == "gent":
        xmax = max(np.max(_I1(c) - 3.0) for c in curves)
        return [np.array([xmax * f]) for f in (1.02, 1.2, 1.5, 2, 4, 10, 30, 100)]
    raise ValueError(model.name)


def _I1(c: TestCurve):
    from .models import mode_stretches

    L = mode_stretches(c.mode, c.stretch)
    return (L**2).sum(axis=1)


def _shape_bounds(model, s0, curves):
    if model.kind == "hyperfoam":
        a = s0[:-1]
        lo = np.concatenate([np.where(a > 0, ALPHA_MIN, -ALPHA_MAX), [NU_MIN]])
        hi = np.concatenate([np.where(a > 0, ALPHA_MAX, -ALPHA_MIN), [NU_MAX]])
        return lo, hi
    if model.kind == "ogden":
        lo = np.where(s0 > 0, ALPHA_MIN, -ALPHA_MAX)
        hi = np.where(s0 > 0, ALPHA_MAX, -ALPHA_MIN)
        return lo, hi
    if model.name == "arruda_boyce":
        return np.array([1.0001]), np.array([1e3])
    if model.name == "gent":
        xmax = max(np.max(_I1(c) - 3.0) for c in curves)
        return np.array([xmax * (1 + 1e-6)]), np.array([1e6])
    raise ValueError(model.name)


BOUND_TOL = 0.01  # a shape parameter within 1 % of a fit bound is "at the bound"


def params_at_bound(model, params: Dict[str, float], curves=None, fixed=()) -> List[str]:
    """Shape parameters (Ogden/foam exponents, nu, Arruda-Boyce lambda_m, Gent J_m) that sit on, or within
    BOUND_TOL of, the bound the fit imposes: the data do not determine them. ``fixed`` names are skipped;
    the Gent bound needs ``curves``."""
    m = get_model(model) if isinstance(model, str) else model
    if m.linear:
        return []
    names = [k for k in m.params if k not in m.moduli]
    s = np.array([params[k] for k in names], dtype=float)
    if m.name == "gent" and not curves:
        return []
    lo, hi = _shape_bounds(m, s, curves or [])
    out = []
    for k, v, a, b in zip(names, s, lo, hi):
        if k in fixed:
            continue
        for bound in (a, b):
            if abs(v - bound) <= BOUND_TOL * max(abs(bound), 1e-12):
                out.append(f"{k} = {v:.6g} (bound {bound:.6g})")
    return out


def _errors(model, p, curves, error, floor) -> List[ModeError]:
    out = []
    for c in curves:
        pm = nominal_stress(model, p, c.mode, c.stretch)
        pmax = np.max(np.abs(c.stress))
        s = np.maximum(np.abs(c.stress), floor * pmax) if error == "relative" else np.full_like(c.stress, pmax)
        rel = (pm - c.stress) / s
        ss_tot = np.sum((c.stress - c.stress.mean()) ** 2)
        r2 = 1.0 - np.sum((pm - c.stress) ** 2) / ss_tot if ss_tot > 0 else float("nan")
        out.append(ModeError(c.mode + (f" ({c.label})" if c.label else ""), len(c.stress),
                             float(np.sqrt(np.mean(rel**2))), float(np.max(np.abs(rel))), float(r2)))
    return out


def data_warnings(curves) -> List[str]:
    """Plausibility warnings of the data set: each curve's own, plus small-strain moduli of different
    curves that disagree by more than 30x (mixed units, e.g. kPa and MPa)."""
    out = []
    for c in curves:
        out += [w for w in c.warnings if w not in out]
    E = [(c.label or c.mode, abs(c.small_strain_modulus())) for c in curves]
    E = [(n, e) for n, e in E if e > 0]
    if len(E) > 1:
        lo, hi = min(E, key=lambda t: t[1]), max(E, key=lambda t: t[1])
        if hi[1] > 30 * lo[1]:
            out.append(f"small-strain stiffness of '{hi[0]}' is {hi[1] / lo[1]:.0f}x that of '{lo[0]}': mixed "
                       "stress units or strain definitions?")
    return out


def _stable_on_data(model, p, curves) -> bool:
    for c in curves:
        lo, hi = float(np.min(c.stretch)), float(np.max(c.stretch))
        lo, hi = min(lo, 1.0), max(hi, 1.0)
        rep = check_stability(model, p, lam_min=max(lo, 1e-3), lam_max=hi, n=201, modes=(c.mode,))
        if not rep.stable:
            return False
    return True


# ---------------------------------------------------------------------- fit
def fit(curves: Iterable[TestCurve] | TestCurve, model: str, *, error: str = "absolute", floor: float = 0.05,
        prefer_stable: bool = True, lam_check=(0.1, 10.0), fixed: Dict[str, float] | None = None) -> FitResult:
    """Fit ``model`` to one or several test curves. See module docstring.

    ``fixed`` holds shape parameters kept at given values (e.g. ``{"nu": 0.0}`` for hyperfoam).
    """
    if isinstance(curves, TestCurve):
        curves = [curves]
    curves = list(curves)
    if not curves:
        raise ValueError("no data")
    m = get_model(model)
    scales = _scales(curves, error, floor)
    b = _rhs(curves, scales)
    lin, shp = _split(m)
    fixed = dict(fixed or {})
    pre_warnings = []
    if m.compressible and any(c.stress_measure == "true" for c in curves):
        raise ValueError("true stress cannot be converted to nominal for a compressible (foam) fit without the "
                         "lateral strain; give nominal stress (force / undeformed area)")
    if m.compressible and "nu" not in fixed and len({c.mode for c in curves}) < 2:
        fixed["nu"] = 0.0
        pre_warnings.append("data from one deformation mode cannot fix the Poisson ratio: nu = 0 was assumed "
                            "(typical of open-cell foams); give lateral-strain or a second mode, or fix nu yourself")
    for k in fixed:
        if k not in m.params or m.params.index(k) not in shp:
            raise ValueError(f"only shape parameters of {m.name} can be fixed, not '{k}'")
    fix_idx = [m.params.index(k) for k in fixed]
    fix_val = np.array([float(fixed[k]) for k in fixed])
    free_mask = np.array([i not in fix_idx for i in shp], dtype=bool)  # over shp
    shp_fix_pos = [shp.index(i) for i in fix_idx]
    npts = sum(len(c.stress) for c in curves)
    if npts < len(m.params) - len(fixed):
        raise ValueError(f"{npts} data points for {len(m.params) - len(fixed)} parameters")

    def s_full(s_free):
        s = np.zeros(len(shp))
        s[free_mask] = s_free
        s[shp_fix_pos] = fix_val
        return s

    cands = []
    if m.linear:
        A = _design(m, curves, scales, lin, shp, np.array([]))
        p, *_ = np.linalg.lstsq(A, b, rcond=None)
        cands.append(p)
    else:
        def solve_lin(s):
            A = _design(m, curves, scales, lin, shp, s_full(s))
            mu, *_ = np.linalg.lstsq(A, b, rcond=None)
            return A, mu

        def r_vp(s):
            A, mu = solve_lin(s)
            r = A @ mu - b
            return np.where(np.isfinite(r), r, 1e6)

        seen = set()
        for s0 in _starts(m, curves):
            lo, hi = _shape_bounds(m, s0, curves)
            s0, lo, hi = np.clip(s0, lo, hi)[free_mask], lo[free_mask], hi[free_mask]
            if tuple(s0) in seen:
                continue
            seen.add(tuple(s0))
            try:
                rs = least_squares(r_vp, s0, bounds=(lo, hi), x_scale="jac", max_nfev=400)
            except Exception:  # pragma: no cover - defensive, a bad start must not kill the fit
                continue
            _, mu = solve_lin(rs.x)
            p = np.zeros(len(m.params))
            p[lin], p[shp] = mu, s_full(rs.x)
            # joint polish (all free parameters), shape bounds kept
            free = [i for i in range(len(p)) if i not in fix_idx]
            lo_f = np.full(len(p), -np.inf)
            hi_f = np.full(len(p), np.inf)
            shp_free = [i for i, f in zip(shp, free_mask) if f]
            lo_f[shp_free], hi_f[shp_free] = lo, hi
            p = np.clip(p, lo_f, hi_f)

            def r_full(q):
                pp = p.copy()
                pp[free] = q
                r = _residual_full(m, curves, scales, pp)
                return np.where(np.isfinite(r), r, 1e6)

            try:
                rf = least_squares(r_full, p[free], bounds=(lo_f[free], hi_f[free]), x_scale="jac", max_nfev=2000)
                p[free] = rf.x
            except Exception:  # pragma: no cover
                pass
            cands.append(p)

    scored = []
    for p in cands:
        r = _residual_full(m, curves, scales, p)
        if not np.all(np.isfinite(r)):
            continue
        scored.append((float(r @ r), p))
    # drop ill-conditioned fits (moduli that cancel each other, duplicate exponents)
    if not m.linear:
        good = [t for t in scored if ill_conditioning(m, t[1]) is None]
        scored = good or scored
    if not scored:
        raise RuntimeError("no finite fit found")
    scored.sort(key=lambda t: t[0])
    # de-duplicate
    uniq = []
    for c, p in scored:
        if all(abs(c - c2) > 1e-8 * max(c, c2) + 1e-30 for c2, _ in uniq):
            uniq.append((c, p))

    warnings = list(pre_warnings) + data_warnings(curves)
    k_chosen = 0
    if prefer_stable:
        for k, (c, p) in enumerate(uniq):
            if _stable_on_data(m, p, curves):
                k_chosen = k
                break
        else:
            warnings.append("no candidate is Drucker-stable over the stretch range of the data")
        if k_chosen > 0:
            warnings.append(
                f"best unconstrained candidate was Drucker-unstable on the data range; a stable one with "
                f"cost {uniq[k_chosen][0]:.3g} (vs {uniq[0][0]:.3g}) was chosen")
    chosen = uniq[k_chosen]
    p = chosen[1]

    stab = check_stability(m, p, lam_min=lam_check[0], lam_max=lam_check[1])
    modes = sorted({c.mode for c in curves})
    if len(modes) == 1:
        warnings.append(f"fitted to {modes[0]} data only: predictions in other deformation modes are not "
                        "constrained by data; test them before use")
    if not stab.stable:
        warnings.append(f"not Drucker-stable everywhere on {lam_check[0]:g} <= lambda <= {lam_check[1]:g} "
                        "(see stability report); keep simulations inside the stable range")
    why = ill_conditioning(m, p)
    if why:
        warnings.append(f"ill-conditioned fit: {why}; prefer a model with fewer terms")
    at_bound = params_at_bound(m, dict(zip(m.params, p)), curves, fixed=tuple(fixed))
    if at_bound:
        warnings.append("parameter at its bound: " + ", ".join(at_bound) + "; the data do not determine it "
                        "(behaviour beyond the data is an artefact of the bound)")
    npts = sum(len(c.stress) for c in curves)
    nfree = len(m.params) - len(fixed)
    if nfree > npts * MAX_PARAM_FRACTION:
        warnings.append(f"over-parameterised: {nfree} parameters for {npts} data points (rule: at most "
                        f"{int(npts * MAX_PARAM_FRACTION)}, one per {int(round(1 / MAX_PARAM_FRACTION))} points)")
    if m.shear_modulus(p) <= 0:
        warnings.append("initial shear modulus is not positive")
    rng = {}
    for c in curves:
        lo, hi = rng.get(c.mode, [np.inf, -np.inf])
        rng[c.mode] = [float(min(lo, c.stretch.min())), float(max(hi, c.stretch.max()))]
    for mode, (lo, hi) in rng.items():
        if hi < 1.5 and lo > 0.8:
            warnings.append(f"{mode} data only reach stretch {hi:.3g}: large-strain behaviour is extrapolated")

    errs = _errors(m, p, curves, error, floor)
    worst = max(errs, key=lambda e: e.rms_rel)
    if worst.rms_rel > 0.20:
        warnings.append(f"poor fit: rms error {100 * worst.rms_rel:.0f} % on {worst.mode} - wrong model, mixed "
                        "units, or a sign / strain-definition mistake in the data?")
    alts = [{"cost": c, "params": m.as_dict(q)} for c, q in uniq[:5]]
    return FitResult(
        model=m.name,
        params=m.as_dict(p),
        errors=errs,
        stability=stab,
        warnings=warnings,
        modes_fitted=modes,
        stretch_range=rng,
        error_measure=error,
        alternatives=alts,
    )


def mean_rms(r: FitResult) -> float:
    """Score used for ranking: root mean square over curves of each curve's rms error."""
    return float(np.sqrt(np.mean([e.rms_rel**2 for e in r.errors])))


@dataclass
class Selection:
    """Outcome of the shared model-selection rule (CLI, library and MCP use the same one)."""

    recommended: str | None
    results: List[FitResult]  # all fitted, best error first
    excluded: Dict[str, str]  # model -> reason it cannot be recommended
    skipped: Dict[str, str]  # model -> reason it was not fitted
    rule: str = ""
    mu0_data: float | None = None  # small-strain shear modulus estimated from the data (None: not checked)
    warnings: List[str] = field(default_factory=list)
    mode_spread: object | None = None  # elastocard.spread.ModeSpread when the data cover one mode only

    def to_dict(self) -> dict:
        return {"recommended": self.recommended, "rule": self.rule, "excluded": self.excluded,
                "skipped": self.skipped, "mu0_data": self.mu0_data, "warnings": self.warnings,
                "mode_spread": self.mode_spread.to_dict() if self.mode_spread else None,
                "ranking": [{"model": r.model, "rms_error": mean_rms(r), "fully_stable": r.stability.stable,
                             "n_params": len(r.params), "eligible": r.model not in self.excluded}
                            for r in self.results]}


SMALL_STRAIN_WINDOW = (0.8, 1.3)
SMALL_STRAIN_MIN_POINTS = 4
SMALL_STRAIN_TOL = 0.15

SELECTION_RULE = ("eligible: Drucker-stable in all modes for 0.1 <= stretch <= 10, not ill-conditioned, at most one "
                  "parameter per 3 data points, no shape parameter within 1 % of its fit bound, initial shear modulus within 15 % of the data's small-strain "
                  "modulus (Neo-Hookean fit to the points with 0.8 <= stretch <= 1.3, checked when there are at "
                  "least 4); recommended: the eligible model with the fewest parameters whose error is within "
                  "10 % (or 0.5 percentage points) of the best eligible error")


def small_strain_mu0(curves) -> tuple:
    """Small-strain shear modulus of the data: least-squares Neo-Hookean fit (mu = 2 C10) to all points with
    0.8 <= stretch <= 1.3, all curves together. Returns (mu0, number of points); mu0 is None when fewer than
    SMALL_STRAIN_MIN_POINTS points lie in the window. Incompressible kinematics."""
    if isinstance(curves, TestCurve):
        curves = [curves]
    g, P = [], []
    lo, hi = SMALL_STRAIN_WINDOW
    for c in curves:
        k = (c.stretch >= lo) & (c.stretch <= hi) & (c.stretch != 1.0)
        if k.any():
            g.append(nominal_stress("neo_hookean", [0.5], c.mode, c.stretch[k]))  # mu = 1
            P.append(c.stress[k])
    n = int(sum(len(x) for x in g))
    if n < SMALL_STRAIN_MIN_POINTS:
        return None, n
    g, P = np.concatenate(g), np.concatenate(P)
    return float(np.dot(g, P) / np.dot(g, g)), n


def select_model(results: Sequence[FitResult], rel_tol: float = 0.10, abs_tol: float = 0.005,
                 curves=None) -> Selection:
    """The shared rule (see SELECTION_RULE). ``curves``: the fitted data, for the small-strain stiffness
    check (skipped, with a warning, without them, with too few points near stretch 1, or for compressible
    models)."""
    excluded, sel_warn, mu_d = {}, [], None
    compressible = any(get_model(r.model).compressible for r in results)
    if curves is not None and not compressible:
        mu_d, n = small_strain_mu0(curves)
        if mu_d is None:
            sel_warn.append(f"small-strain stiffness not checked: {n} data point(s) with "
                            f"{SMALL_STRAIN_WINDOW[0]:g} <= stretch <= {SMALL_STRAIN_WINDOW[1]:g} "
                            f"(need {SMALL_STRAIN_MIN_POINTS})")
    elif compressible:
        sel_warn.append("small-strain stiffness not checked (compressible models)")
    else:
        sel_warn.append("small-strain stiffness not checked (no data given to the selection)")
    for r in results:
        if not r.stability.stable:
            excluded[r.model] = "not Drucker-stable everywhere on 0.1 <= stretch <= 10"
        elif any(w.startswith("ill-conditioned") for w in r.warnings):
            excluded[r.model] = next(w for w in r.warnings if w.startswith("ill-conditioned"))
        elif any(w.startswith("parameter at its bound") for w in r.warnings):
            excluded[r.model] = next(w for w in r.warnings if w.startswith("parameter at its bound"))
        elif any(w.startswith("over-parameterised") for w in r.warnings):
            excluded[r.model] = next(w for w in r.warnings if w.startswith("over-parameterised"))
        elif mu_d is not None and mu_d > 0 and abs(r.shear_modulus / mu_d - 1) > SMALL_STRAIN_TOL:
            excluded[r.model] = (f"small-strain mismatch: initial shear modulus {r.shear_modulus:.4g} vs "
                                 f"{mu_d:.4g} from the data near stretch 1 ({100 * (r.shear_modulus / mu_d - 1):+.0f} %, "
                                 f"limit {100 * SMALL_STRAIN_TOL:.0f} %)")
    pool = [r for r in results if r.model not in excluded]
    rec = None
    if pool:
        best = min(mean_rms(r) for r in pool)
        ok = [r for r in pool if mean_rms(r) <= max((1 + rel_tol) * best, best + abs_tol)]
        rec = min(ok, key=lambda r: (len(r.params), mean_rms(r))).model
    return Selection(rec, sorted(results, key=mean_rms), excluded, {}, SELECTION_RULE, mu_d, sel_warn)


def fit_and_select(curves, models: Sequence[str] | None = None, **kw) -> Selection:
    """Fit several models (default: all incompressible ones), skip those with more parameters than the
    data can determine, and apply :func:`select_model`."""
    from .models import MODELS

    if isinstance(curves, TestCurve):
        curves = [curves]
    curves = list(curves)
    npts = sum(len(c.stress) for c in curves)
    res, skipped = [], {}
    for name in list(models or MODELS):
        n = len(get_model(name).params) - len(kw.get("fixed") or {})
        if n > npts * MAX_PARAM_FRACTION:  # the rule would reject it anyway: don't spend the time
            skipped[name] = (f"{n} parameters for {npts} data points (rule: at most one parameter per "
                             f"{int(round(1 / MAX_PARAM_FRACTION))} points)")
            continue
        try:
            res.append(fit(curves, name, **kw))
        except Exception as ex:  # noqa: BLE001 - one failing model must not stop the others
            skipped[name] = f"fit failed: {ex}"
    sel = select_model(res, curves=curves)
    sel.skipped = skipped
    if res and not kw.get("fixed"):
        from .spread import mode_spread

        sel.mode_spread = mode_spread(curves, res, error=kw.get("error", "absolute"))
    return sel


def fit_all(curves, models: Sequence[str] | None = None, **kw) -> List[FitResult]:
    """Fit several models (skipping those with more parameters than points) and rank them by error."""
    return fit_and_select(curves, models, **kw).results
