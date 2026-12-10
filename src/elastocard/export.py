"""Material-card export for Abaqus, Ansys MAPDL, COMSOL, LS-DYNA, CalculiX, FEBio.

Every card starts with a header (comment lines) stating: generator version,
model and parameters in the elastocard (Abaqus) convention, the conversion
applied, units, compressibility, the manual reference used for the format, and
the verification status of that format:

* ``run-checked``   : the card was run in the solver by ``elastocard.check``
                      (one-element tests agree with the fit to 1e-3).
* ``manual-checked``: format and convention read from the cited manual pages;
                      the solver was not run.
* ``unverified``    : the cited manual could not be read for this item; the
                      format follows the vendor documentation as remembered and
                      must be checked by the user before production use.

Compressibility: rubber fits are incompressible. The card gets an initial bulk
modulus K (default ``K = 1000 * mu0``, Poisson's ratio about 0.4995) via the code's
own parameter (Abaqus/CalculiX D1 = 2/K, Ansys d = 2/K, COMSOL kappa = K,
LS-DYNA PR, FEBio k = K). The hyperfoam is compressible by construction; its
bulk modulus follows from (mu_i, alpha_i, nu) and K is not used.

Viscoelasticity: a Prony series (normalized g_i, tau_i) can be attached.
``basis`` says what the fitted hyperelastic curves represent: ``"long_term"``
(equilibrium curves, the usual case) or ``"instantaneous"``. Each exporter
writes the moduli in the form its code expects (stated in the header).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Dict, List, Optional

import numpy as np

from . import __version__
from .models import get_model
from .prony import PronyResult, instantaneous_scale

FORMATS = ("abaqus", "calculix", "ansys", "comsol", "lsdyna", "febio")


@dataclass
class CardInput:
    model: str
    params: Dict[str, float]
    name: str = "RUBBER"
    units: str = "consistent units (stress unit of the input data)"
    K: Optional[float] = None
    prony: Optional[PronyResult] = None
    basis: str = "long_term"
    notes: Optional[List[str]] = None  # extra header lines (e.g. Drucker stable ranges)
    density: Optional[float] = None  # mass density (LS-DYNA RO), in the model's units
    fit_params: Optional[Dict[str, float]] = None  # the stored fit, when ``params`` were converted from it
    fit_basis: Optional[str] = None

    @property
    def m(self):
        return get_model(self.model)

    @property
    def mu0(self) -> float:
        return self.m.shear_modulus([self.params[k] for k in self.m.params])

    @property
    def bulk(self) -> float:
        if self.m.compressible:
            return self.m.bulk_modulus([self.params[k] for k in self.m.params])
        return self.K if self.K is not None else 1000.0 * self.mu0

    def scaled(self, factor: float) -> Dict[str, float]:
        """Parameters with every modulus-type parameter multiplied by ``factor``."""
        return {k: (v * factor if k in self.m.moduli else v) for k, v in self.params.items()}


def _as_long_term(ci: CardInput):
    """For codes whose hyperelastic constants are the long-term response: convert an
    instantaneous-basis fit with a Prony series to long-term moduli (x g_inf)."""
    if ci.prony is None or ci.basis == "long_term":
        return ci, []
    g = ci.prony.g_inf
    lt = CardInput(ci.model, ci.scaled(g), ci.name, ci.units, ci.K, ci.prony, "long_term", ci.notes, ci.density,
                   fit_params=dict(ci.params), fit_basis=ci.basis)
    return lt, [f"fit was on an instantaneous basis; hyperelastic moduli converted to LONG-TERM (x g_inf = {g:.6g})"]


REFS = {
    "calculix": ("CalculiX CrunchiX User's Manual v2.21, sec. 7.73 *HYPERELASTIC, eqs. (866)-(875); sec. 7.74 "
                 "*HYPERFOAM, eqs. (876)-(878)",
                 "run-checked (CalculiX 2.24 one-element tests, uniaxial / equibiaxial / pure shear in tension and "
                 "compression, max relative stress error < 1e-3 at K = 1e6 mu0; elastocard.check)"),
    "abaqus": ("Abaqus Keywords Reference Guide: *HYPERELASTIC, *HYPERFOAM, *VISCOELASTIC; Abaqus Analysis User's Guide: "
               "'Hyperelastic behavior of rubberlike materials'. Keyword syntax and energy forms identical to "
               "CalculiX (which follows Abaqus; the CalculiX card is run-checked); Abaqus manual itself not accessible "
               "to the authors",
               "unverified"),
    "ansys": ("Ansys Mechanical APDL Material Reference 2025 R2, sec. 4.6 Hyperelasticity (TB,HYPER: NEO, MOONEY, "
              "YEOH, OGDEN, BOYCE, GENT, FOAM; TBDATA orders) and sec. 4.8.1 Viscoelastic Formulation (TB,PRONY,,,,"
              "SHEAR data a_i, tau_i relative to the t = 0 moduli; large deformation: S = a_inf S0 + sum a_j S_j, "
              "so TB,HYPER gives the instantaneous response); Theory Reference 2025 R2 sec. 4.6.3 (Neo-Hookean "
              "eq. 4-165, K = 2/d eq. 4-166, Ogden foam eq. 4-167, Ogden W = sum mu_i/alpha_i (...) eq. 4-170, Gent "
              "read from the equation images). Note: Ansys Theory Reference eq. 4-152 gives 19/(7050 lambda_L^6) in its Arruda-Boyce series (Abaqus, "
              "CalculiX, COMSOL: 19/7000); with Ansys's coefficient the stress differs from the fit by < 0.2 % for "
              "lambda_L >= 2, stretch <= 4",
              "manual-checked"),
    "comsol": ("COMSOL Multiphysics 6.3 Structural Mechanics Module User's Guide: 'Hyperelastic Materials' (theory, "
               "incl. Storakers foam) and 'Hyperelastic Material' (solid mechanics node); Ogden normalization from "
               "the COMSOL blog 'Fitting Measured Data to Different Hyperelastic Material Models'; 'Large Strain "
               "Viscoelasticity' (theory: parent hyperelastic material = long-term branch, energy factors "
               "beta_m = G_m/G_inf) and 'Viscoelasticity' (node: Energy factor and Relaxation time columns)",
               "manual-checked"),
    "lsdyna": ("LS-DYNA Keyword User's Manual Vol. II: *MAT_HYPERELASTIC_RUBBER (*MAT_077_H), *MAT_OGDEN_RUBBER "
               "(*MAT_077_O). *MAT_077_H card layout confirmed from the Ansys/LST rubber webinar (2017-09-07); "
               "Ogden normalization and viscoelastic cards not confirmed (manual unreachable)", "unverified"),
    "febio": ("FEBio User's Manual 3.4, sec. 4.1.2.7 Mooney-Rivlin, 4.1.2.9 Ogden, 4.1.2.1 Arruda-Boyce, "
              "4.4.1 Uncoupled viscoelastic (XML tags read; energy formulas not readable online)", "unverified"),
}


def _header(ci: CardInput, fmt: str, cmt: str, notes: List[str]) -> str:
    ref, status = REFS[fmt]
    lines = [
        f"elastocard {__version__} material card, format: {fmt}",
        f"model: {ci.m.label}  ({ci.model})",
        (f"fitted parameters (elastocard/Abaqus convention, {ci.fit_basis} basis): "
         + ", ".join(f"{k}={v:.8g}" for k, v in ci.fit_params.items())) if ci.fit_params else
        ("fitted parameters (elastocard/Abaqus convention): " + ", ".join(f"{k}={v:.8g}" for k, v in ci.params.items())),
        *([("long-term (g_inf-scaled) parameters, as written in this card: "
            + ", ".join(f"{k}={v:.8g}" for k, v in ci.params.items()))] if ci.fit_params else []),
        f"initial shear modulus mu0 = {ci.mu0:.8g}{' (long-term, g_inf-scaled)' if ci.fit_params else ''};  "
        f"bulk modulus K = {ci.bulk:.8g}",
        f"units: {ci.units}",
        f"format reference: {ref}",
        f"format status: {status}",
    ]
    if ci.prony is not None:
        what = ("the fit was on an instantaneous basis; this card holds the long-term (g_inf-scaled) constants"
                if ci.fit_params else f"hyperelastic curves taken as {ci.basis} response")
        lines.append(f"Prony series ({ci.prony.n} terms), {what}; g_inf = {ci.prony.g_inf:.6g}")
    lines += list(ci.notes or []) + notes
    return "\n".join(f"{cmt} {l}" for l in lines) + "\n"


def _fmt(v: float) -> str:
    return f"{v:.15g}"


def _lines(vals: List[float], per_line: int = 8) -> str:
    out = []
    for i in range(0, len(vals), per_line):
        out.append(", ".join(_fmt(v) for v in vals[i:i + per_line]))
    return "\n".join(out) + "\n"


class UnsupportedModel(ValueError):
    pass


# --------------------------------------------------------------- Abaqus-like
def _abaqus_like(ci: CardInput, fmt: str) -> str:
    notes = []
    p = ci.params
    if ci.prony is not None:
        if fmt == "calculix":
            raise UnsupportedModel("CalculiX has no Prony-series viscoelasticity for hyperelastic materials; "
                                   "export without prony")
        f = instantaneous_scale(ci.prony, ci.basis)
        p = ci.scaled(f)
        notes.append(f"hyperelastic moduli written as INSTANTANEOUS moduli (long-term x {f:.6g}); "
                     "no LONG TERM parameter is used")
    if ci.m.compressible:
        N = len(ci.m.moduli)
        vals = []
        for i in range(1, N + 1):
            vals += [p[f"mu{i}"], p[f"alpha{i}"]]
        vals += [p["nu"]] * N
        notes.append(f"hyperfoam: one Poisson ratio nu = {p['nu']:.6g} for all terms; initial bulk modulus "
                     f"K0 = {ci.bulk:.6g}")
        txt = _header(ci, fmt, "**", notes)
        txt += f"*MATERIAL, NAME={ci.name}\n*HYPERFOAM, N={N}\n" + _lines(vals)
        if ci.prony is not None:
            txt += "*VISCOELASTIC, TIME=PRONY\n"
            for g, t in zip(ci.prony.g, ci.prony.tau):
                txt += f"{_fmt(g)}, 0., {_fmt(t)}\n"
        return txt
    D1 = 2.0 / ci.bulk
    # higher-order compressibility terms: Abaqus accepts D_i = 0 (term absent); CalculiX rejects D_i < 1e-30,
    # so it gets D_i = 1e6 D1 (term (J-1)^(2i) / D_i negligible)
    Dh = 0.0 if fmt == "abaqus" else 1e6 * D1
    if fmt == "calculix" and (ci.model in ("mooney_rivlin3", "mooney_rivlin5", "yeoh", "ogden2", "ogden3")):
        notes.append("higher-order D_i (i >= 2) = 1e6 * D1: CalculiX rejects D_i = 0; their terms are negligible")
    n = ci.model
    if n == "neo_hookean":
        kw, vals = "*HYPERELASTIC, NEO HOOKE", [p["C10"], D1]
    elif n == "mooney_rivlin2":
        kw, vals = "*HYPERELASTIC, MOONEY-RIVLIN", [p["C10"], p["C01"], D1]
    elif n in ("mooney_rivlin3", "mooney_rivlin5"):
        kw = "*HYPERELASTIC, POLYNOMIAL, N=2"
        vals = [p["C10"], p["C01"], p.get("C20", 0.0), p["C11"], p.get("C02", 0.0), D1, Dh]
    elif n == "yeoh":
        kw, vals = "*HYPERELASTIC, YEOH", [p["C10"], p["C20"], p["C30"], D1, Dh, Dh]
    elif n.startswith("ogden"):
        N = len(ci.m.moduli)
        kw = f"*HYPERELASTIC, OGDEN, N={N}"
        vals = []
        for i in range(1, N + 1):
            vals += [p[f"mu{i}"], p[f"alpha{i}"]]
        vals += [D1] + [Dh] * (N - 1)
    elif n == "arruda_boyce":
        kw, vals = "*HYPERELASTIC, ARRUDA-BOYCE", [p["mu"], p["lambda_m"], D1]
    else:
        raise UnsupportedModel(f"{ci.m.label} is not a built-in {fmt} hyperelastic model "
                               "(a user subroutine would be needed)")
    txt = _header(ci, fmt, "**", notes)
    txt += f"*MATERIAL, NAME={ci.name}\n{kw}\n" + _lines(vals)
    if ci.prony is not None:
        txt += "*VISCOELASTIC, TIME=PRONY\n"
        for g, t in zip(ci.prony.g, ci.prony.tau):
            txt += f"{_fmt(g)}, 0., {_fmt(t)}\n"
    return txt


def to_abaqus(ci: CardInput) -> str:
    return _abaqus_like(ci, "abaqus")


def to_calculix(ci: CardInput) -> str:
    return _abaqus_like(ci, "calculix")


# --------------------------------------------------------------------- Ansys
def _tbdata(vals: List[float]) -> str:
    out = []
    for i in range(0, len(vals), 6):
        out.append(f"TBDATA,{i + 1}," + ",".join(_fmt(v) for v in vals[i:i + 6]))
    return "\n".join(out) + "\n"


def to_ansys(ci: CardInput, mat: int = 1) -> str:
    notes = ["d = 2/K"]
    p = ci.params
    if ci.prony is not None:
        f = instantaneous_scale(ci.prony, ci.basis)
        p = ci.scaled(f)
        notes.append(f"hyperelastic constants written as INSTANTANEOUS values (long-term x {f:.6g}); TB,PRONY "
                     "relative moduli a_i = g_i (Material Reference 4.8.1.3: S = a_inf S0 + sum a_j S_j)")
    d = 2.0 / ci.bulk
    n = ci.model
    if n == "neo_hookean":
        head, vals = f"TB,HYPER,{mat},,2,NEO", [2.0 * p["C10"], d]
        notes.append("Ansys NEO: mu = 2*C10")
    elif n == "mooney_rivlin2":
        head, vals = f"TB,HYPER,{mat},,2,MOONEY", [p["C10"], p["C01"], d]
    elif n == "mooney_rivlin3":
        head, vals = f"TB,HYPER,{mat},,3,MOONEY", [p["C10"], p["C01"], p["C11"], d]
    elif n == "mooney_rivlin5":
        head, vals = f"TB,HYPER,{mat},,5,MOONEY", [p["C10"], p["C01"], p["C20"], p["C11"], p["C02"], d]
    elif n == "yeoh":
        head, vals = f"TB,HYPER,{mat},,3,YEOH", [p["C10"], p["C20"], p["C30"], d, 0.0, 0.0]
    elif n.startswith("ogden"):
        N = len(ci.m.moduli)
        head, vals = f"TB,HYPER,{mat},,{N},OGDEN", []
        for i in range(1, N + 1):
            a = p[f"alpha{i}"]
            vals += [2.0 * p[f"mu{i}"] / a, a]
        vals += [d] + [0.0] * (N - 1)
        notes.append("Ansys Ogden W = sum mu_i/alpha_i (...): mu_i(Ansys) = 2 mu_i(Abaqus) / alpha_i")
    elif n == "arruda_boyce":
        head, vals = f"TB,HYPER,{mat},,3,BOYCE", [p["mu"], p["lambda_m"], d]
    elif n == "gent":
        head, vals = f"TB,HYPER,{mat},,3,GENT", [p["mu"], p["Jm"], d]
    elif ci.m.compressible:
        N = len(ci.m.moduli)
        notes[0] = "Ogden compressible foam: compressibility from beta_i (no d)"
        head, vals = f"TB,HYPER,{mat},,{N},FOAM", []
        for i in range(1, N + 1):
            a = p[f"alpha{i}"]
            vals += [2.0 * p[f"mu{i}"] / a, a]
        nu = p["nu"]
        beta = nu / (1.0 - 2.0 * nu)
        if abs(beta) < 1e-6:
            # Ansys divides by beta (eq. 4-167). beta = 1e-6 changes the volumetric term by about
            # alpha * beta * |ln J| / 2 (relative); a smaller beta would make (J^(-alpha beta) - 1)/beta
            # lose digits to cancellation.
            notes.append(f"beta = {beta:.3g} written as 1e-6 (Ansys divides by beta, eq. 4-167); the stress "
                         "changes by less than 1e-4 of its maximum for |alpha| <= 30")
            beta = 1e-6
        vals += [beta] * N
        notes.append("Ansys foam W = sum mu_i/alpha_i (...) + sum mu_i/(alpha_i beta_i) (J^(-alpha_i beta_i) - 1): "
                     "mu_i(Ansys) = 2 mu_i(Abaqus)/alpha_i, beta_i = nu/(1 - 2 nu)")
    else:  # pragma: no cover
        raise UnsupportedModel(n)
    txt = _header(ci, "ansys", "!", notes)
    txt += head + "\n" + _tbdata(vals)
    if ci.prony is not None:
        txt += f"TB,PRONY,{mat},,{ci.prony.n},SHEAR\n"
        pv = []
        for g, t in zip(ci.prony.g, ci.prony.tau):
            pv += [g, t]
        txt += _tbdata(pv)
    return txt


# -------------------------------------------------------------------- COMSOL
_STRESS_UNITS = ("GPa", "MPa", "kPa", "Pa", "psi", "ksi", "N/mm^2", "N/m^2")


def stress_unit_of(units: str) -> Optional[str]:
    """The stress unit named at the start of a card's ``units`` text (``"MPa (stress), mm, s"`` -> ``"MPa"``),
    or None if it does not start with a known unit."""
    import re

    m = re.match(r"\s*(GPa|MPa|kPa|Pa|psi|ksi|N/mm\^?2|N/m\^?2)\b", units or "")
    if not m:
        return None
    u = m.group(1).replace("N/mm2", "N/mm^2").replace("N/m2", "N/m^2")
    return u


def to_comsol(ci: CardInput) -> str:
    """COMSOL parameter file (Parameters > Load from File): ``name value description`` per line.

    Moduli carry the unit tag of the card's stress unit (from ``units``); if that unit is not
    known, no tags are written (COMSOL would then read the values in its model unit system)."""
    import re

    stress_unit = stress_unit_of(ci.units)
    time_unit = "s" if re.search(r"(^|[\s,(])(s|seconds?)\b", ci.units or "") else None
    if stress_unit:
        notes = [f"COMSOL parameter file; moduli carry [{stress_unit}] unit tags"
                 + (f", times [{time_unit}]" if time_unit else "")]
    else:
        notes = ["COMSOL parameter file with NO unit tags: the stress unit of the data is not known. COMSOL reads "
                 "untagged values in the model's unit system (SI: Pa); add the right tags, e.g. 0.5[MPa], before use"]
    notes.append("select the matching Hyperelastic Material model and type the parameter names into its fields")
    ci, conv = _as_long_term(ci)
    notes += conv
    p = ci.params
    u = f"[{stress_unit}]" if stress_unit else ""
    tu = f"[{time_unit}]" if time_unit else ""
    rows = []
    n = ci.model
    if n == "neo_hookean":
        rows.append(("mu_nh", p["C10"] * 2, u, "Neo-Hookean shear modulus mu = 2*C10"))
    elif n.startswith("mooney_rivlin"):
        for k in ("C10", "C01", "C20", "C11", "C02"):
            if k in p:
                rows.append((k, p[k], u, f"Mooney-Rivlin {k}"))
        if n == "mooney_rivlin3":
            notes.append("3-parameter MR: use COMSOL's five-parameter Mooney-Rivlin with C20 = C02 = 0")
            rows += [("C20", 0.0, u, "Mooney-Rivlin C20"), ("C02", 0.0, u, "Mooney-Rivlin C02")]
    elif n == "yeoh":
        rows += [("c1", p["C10"], u, "Yeoh c1"), ("c2", p["C20"], u, "Yeoh c2"), ("c3", p["C30"], u, "Yeoh c3")]
    elif n.startswith("ogden"):
        N = len(ci.m.moduli)
        notes.append("COMSOL Ogden W = sum mu_p/alpha_p (...): mu_p(COMSOL) = 2 mu_p(Abaqus) / alpha_p")
        for i in range(1, N + 1):
            a = p[f"alpha{i}"]
            rows.append((f"mu_og{i}", 2 * p[f"mu{i}"] / a, u, f"Ogden shear modulus term {i}"))
            rows.append((f"alpha_og{i}", a, "", f"Ogden alpha term {i}"))
    elif n == "arruda_boyce":
        notes.append("Arruda-Boyce: 'Five terms expansion'; mu0 = mu, N = lambda_m^2")
        rows += [("mu0_ab", p["mu"], u, "Arruda-Boyce macroscopic shear modulus mu0"),
                 ("N_ab", p["lambda_m"] ** 2, "", "Arruda-Boyce number of segments N = lambda_m^2")]
    elif n == "gent":
        rows += [("mu_gent", p["mu"], u, "Gent shear modulus"), ("jm_gent", p["Jm"], "", "Gent jm")]
    elif ci.m.compressible:
        N = len(ci.m.moduli)
        beta = p["nu"] / (1.0 - 2.0 * p["nu"])
        notes.append("Storakers: W = sum 2 mu_k/alpha_k^2 (... - 3 + (J^(-alpha_k beta_k) - 1)/beta_k), the Abaqus "
                     "hyperfoam form: mu_k, alpha_k unchanged, beta_k = nu/(1 - 2 nu). The sign of the J exponent "
                     "is read from a low-resolution equation image; -alpha_k beta_k is the only stress-free choice")
        for i in range(1, N + 1):
            rows.append((f"mu_st{i}", p[f"mu{i}"], u, f"Storakers shear modulus term {i}"))
            rows.append((f"alpha_st{i}", p[f"alpha{i}"], "", f"Storakers alpha term {i}"))
            rows.append((f"beta_st{i}", beta, "", f"Storakers beta term {i}"))
    if not ci.m.compressible:
        rows.append(("kappa", ci.bulk, u, "initial bulk modulus"))
    if ci.prony is not None:
        gi = ci.prony.g_inf
        notes.append("Viscoelasticity subnode, Generalized Maxwell, large strain: the parent hyperelastic material is "
                     "the LONG-TERM branch; each branch takes an Energy factor beta_m = G_m/G_inf = g_m/g_inf and a "
                     "Relaxation time")
        for i, (g, t) in enumerate(zip(ci.prony.g, ci.prony.tau), 1):
            rows.append((f"beta_ve{i}", g / gi, "", f"Maxwell branch {i} energy factor G_m/G_inf"))
            rows.append((f"tau_ve{i}", t, tu, f"Maxwell branch {i} relaxation time"))
    txt = _header(ci, "comsol", "#", notes)
    for name, val, unit, desc in rows:
        txt += f"{name} {_fmt(val)}{unit} \"{desc}\"\n"
    return txt


# ------------------------------------------------------------------- LS-DYNA
def _num10(v: float) -> str:
    """The most precise text of ``v`` that fits a 10-character LS-DYNA field (Fortran reads compact
    exponents such as 1.23456e-5): 9 digits for 924.123457, 6 for -1.23457e-5."""
    if v == 0:
        return "0.0"
    best = None
    for d in range(10, 0, -1):
        s = f"{v:.{d}g}"
        if "e" in s:
            m, e = s.split("e")
            s = f"{m}e{int(e)}"
        elif "." not in s:
            s += "."
        if len(s) <= 10:
            best = s
            break
    if best is None:  # pragma: no cover - |v| beyond 1e+99
        raise ValueError(f"{v} does not fit a 10-character field")
    return best


def _card(vals) -> str:
    """One LS-DYNA data card, 8 fields x 10 characters, each value with as many digits as fit."""
    out = ""
    for v in vals:
        s = v if isinstance(v, str) else str(v) if isinstance(v, int) else _num10(float(v))
        out += s.rjust(10)
    return out + "\n"


LSDYNA_PRECISION_TOL = 1e-4


def _lsdyna_precision_notes(ci: CardInput) -> List[str]:
    """Stress error caused by the 10-character fields: the written (rounded) parameters are read back
    and the nominal stress is compared with the fit on uniaxial 0.5-4, equibiaxial 0.7-2.5, pure shear 0.6-3."""
    from .models import nominal_stress

    r = lambda v: float(_num10(float(v)))
    p = ci.params
    if ci.model.startswith("ogden"):
        q = {}
        for i in range(1, len(ci.m.moduli) + 1):
            a = r(p[f"alpha{i}"])
            q[f"mu{i}"], q[f"alpha{i}"] = r(2 * p[f"mu{i}"] / p[f"alpha{i}"]) * a / 2, a
    else:
        q = {k: r(v) for k, v in p.items()}
    err = 0.0
    for mode, lo, hi in (("uniaxial", 0.5, 4.0), ("equibiaxial", 0.7, 2.5), ("pure_shear", 0.6, 3.0)):
        lam = np.linspace(lo, hi, 60)
        a = nominal_stress(ci.m, [p[k] for k in ci.m.params], mode, lam)
        b = nominal_stress(ci.m, [q[k] for k in ci.m.params], mode, lam)
        ok = np.isfinite(a) & np.isfinite(b)
        if ok.any():
            err = max(err, float(np.max(np.abs(a[ok] - b[ok])) / np.max(np.abs(a[ok]))))
    if err > LSDYNA_PRECISION_TOL:
        return [f"PRECISION WARNING: the 10-character fields change the stress by up to {100 * err:.3g} % of its "
                "maximum (uniaxial 0.5-4, equibiaxial 0.7-2.5, pure shear 0.6-3): the fit's terms cancel; prefer a "
                "card with fewer terms"]
    return [f"rounding to 10-character fields changes the stress by at most {err:.1e} (relative to its maximum)"]


def to_lsdyna(ci: CardInput, mid: int = 1, ro: float = 0.0) -> str:
    notes = ["PR = (3K - 2 mu0) / (2 (3K + mu0)); fixed format, 8 fields x 10 characters, each value with as many "
             "significant digits as fit (6-9)"]
    if ci.density is not None:
        ro = ci.density
    if ro == 0.0:
        notes.append("RO = 0: set the mass density (model units) before an explicit or dynamic run")
    ci, conv = _as_long_term(ci)
    notes += conv
    K, mu0 = ci.bulk, ci.mu0
    pr = (3 * K - 2 * mu0) / (2 * (3 * K + mu0))
    p = ci.params
    n = ci.model
    txt = ""
    if n in ("neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "mooney_rivlin5", "yeoh"):
        c = {k: p.get(k, 0.0) for k in ("C10", "C01", "C11", "C20", "C02", "C30")}
        txt += f"*MAT_HYPERELASTIC_RUBBER_TITLE\n{ci.name}\n"
        txt += "$#     mid        ro        pr         n        nv         g      sigf       ref\n"
        txt += _card([f"{mid:10d}", ro, pr, f"{0:10d}", f"{(ci.prony.n if ci.prony else 0):10d}", 0.0, 0.0, 0.0])
        txt += "$#     c10       c01       c11       c20       c02       c30    therml\n"
        txt += _card([c["C10"], c["C01"], c["C11"], c["C20"], c["C02"], c["C30"], 0.0])
    elif n.startswith("ogden"):
        N = len(ci.m.moduli)
        mus = [2 * p[f"mu{i}"] / p[f"alpha{i}"] for i in range(1, N + 1)] + [0.0] * (8 - N)
        als = [p[f"alpha{i}"] for i in range(1, N + 1)] + [0.0] * (8 - N)
        notes.append("Ogden W = sum mu_j/alpha_j (...): mu_j(LS-DYNA) = 2 mu_j(Abaqus)/alpha_j [unverified]")
        txt += f"*MAT_OGDEN_RUBBER_TITLE\n{ci.name}\n"
        txt += "$#     mid        ro        pr         n        nv         g      sigf       ref\n"
        txt += _card([f"{mid:10d}", ro, pr, f"{0:10d}", f"{(ci.prony.n if ci.prony else 0):10d}", 0.0, 0.0, 0.0])
        txt += "$#     mu1       mu2       mu3       mu4       mu5       mu6       mu7       mu8\n" + _card(mus)
        txt += "$#  alpha1    alpha2    alpha3    alpha4    alpha5    alpha6    alpha7    alpha8\n" + _card(als)
    else:
        raise UnsupportedModel(f"{ci.m.label}: not exported to LS-DYNA in v0.1 (*MAT_077 has no such form)")
    notes += _lsdyna_precision_notes(ci)
    if ci.prony is not None:
        f = instantaneous_scale(ci.prony, ci.basis)
        G0 = mu0 * f
        notes.append("viscoelastic cards: GI = g_i * G0 (absolute), BETAI = 1/tau_i; hyperelastic constants are the "
                     "long-term response [unverified]")
        txt += "$#      gi     betai\n"
        for g, t in zip(ci.prony.g, ci.prony.tau):
            txt += _card([g * G0, 1.0 / t])
    return _header(ci, "lsdyna", "$", notes) + txt


# --------------------------------------------------------------------- FEBio
def to_febio(ci: CardInput, mat_id: int = 1) -> str:
    notes = ["FEBio uncoupled formulation; k = K", "format checked against manual, not run"]
    ci, conv = _as_long_term(ci)
    notes += conv
    p = ci.params
    n = ci.model
    K = ci.bulk
    if n in ("neo_hookean", "mooney_rivlin2"):
        typ = "Mooney-Rivlin"
        tags = {"c1": p["C10"], "c2": p.get("C01", 0.0), "k": K}
    elif n.startswith("ogden"):
        N = len(ci.m.moduli)
        typ = "Ogden"
        tags = {}
        for i in range(1, N + 1):
            tags[f"c{i}"] = 2.0 * p[f"mu{i}"]
            tags[f"m{i}"] = p[f"alpha{i}"]
        tags["k"] = K
        notes.append("Ogden W = sum c_i/m_i^2 (...): c_i = 2 mu_i(Abaqus), m_i = alpha_i [unverified]")
    elif n == "arruda_boyce":
        typ = "Arruda-Boyce"
        tags = {"mu": p["mu"], "N": p["lambda_m"] ** 2, "k": K}
        notes.append("Arruda-Boyce: mu = mu, N = lambda_m^2 [unverified]")
    else:
        raise UnsupportedModel(f"{ci.m.label}: not exported to FEBio in v0.1")
    body = "".join(f"\t\t\t<{k}>{_fmt(v)}</{k}>\n" for k, v in tags.items())
    if ci.prony is None:
        xml = f'\t\t<material id="{mat_id}" name="{ci.name}" type="{typ}">\n{body}\t\t</material>\n'
    else:
        gi = ci.prony.g_inf
        notes.append("uncoupled viscoelastic: elastic = long-term response, g0 = 1, g_i(FEBio) = g_i/g_inf "
                     "[unverified]")
        ve = "".join(f"\t\t\t<g{i}>{_fmt(g / gi)}</g{i}>\n\t\t\t<t{i}>{_fmt(t)}</t{i}>\n"
                     for i, (g, t) in enumerate(zip(ci.prony.g, ci.prony.tau), 1))
        body2 = body.replace("\t\t\t<", "\t\t\t\t<")
        xml = (f'\t\t<material id="{mat_id}" name="{ci.name}" type="uncoupled viscoelastic">\n'
               f"\t\t\t<g0>1</g0>\n{ve}\t\t\t<elastic type=\"{typ}\">\n{body2}\t\t\t</elastic>\n\t\t</material>\n")
    head = _header(ci, "febio", "", notes)
    return "<!--\n" + head + "-->\n" + xml


EXPORTERS: Dict[str, Callable[[CardInput], str]] = {
    "abaqus": to_abaqus, "calculix": to_calculix, "ansys": to_ansys,
    "comsol": to_comsol, "lsdyna": to_lsdyna, "febio": to_febio,
}

_FOAM = {"hyperfoam1", "hyperfoam2", "hyperfoam3"}
SUPPORT = {
    "abaqus": {"neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "mooney_rivlin5", "yeoh", "ogden1", "ogden2",
               "ogden3", "arruda_boyce"} | _FOAM,
    "calculix": {"neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "mooney_rivlin5", "yeoh", "ogden1", "ogden2",
                 "ogden3", "arruda_boyce"} | _FOAM,
    "ansys": {"neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "mooney_rivlin5", "yeoh", "ogden1", "ogden2",
              "ogden3", "arruda_boyce", "gent"} | _FOAM,
    "comsol": {"neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "mooney_rivlin5", "yeoh", "ogden1", "ogden2",
               "ogden3", "arruda_boyce", "gent"} | _FOAM,
    "lsdyna": {"neo_hookean", "mooney_rivlin2", "mooney_rivlin3", "mooney_rivlin5", "yeoh", "ogden1", "ogden2",
               "ogden3"},
    "febio": {"neo_hookean", "mooney_rivlin2", "ogden1", "ogden2", "ogden3", "arruda_boyce"},
}


def stability_notes(modes: Dict) -> List[str]:
    """Header lines with the Drucker-stable stretch range per mode (0.1 <= lambda <= 10 checked)."""
    if all(v.get("fully_stable") for v in modes.values()):
        names = ", ".join(k.replace("_", " ") for k in modes)
        return [f"Drucker stability: stable in {names} for 0.1 <= stretch <= 10"]
    out = ["Drucker stability: NOT stable everywhere on 0.1 <= stretch <= 10; keep the deformation inside:"]
    for k, v in modes.items():
        lo, hi = v["stable_range"]
        out.append(f"  {k}: {lo:.4g} <= stretch <= {hi:.4g}")
    return out


def warning_notes(warnings) -> List[str]:
    """Fit warnings as card-header lines (they must travel with the card)."""
    return [f"FIT WARNING: {w}" for w in (warnings or [])]


def export_card(fit_or_model, fmt: str, params: Optional[Dict[str, float]] = None, **kw) -> str:
    """Export a material card.

    ``fit_or_model``: a :class:`~elastocard.fit.FitResult` or a model name (then
    ``params`` is required). Keywords: name, units, K, prony, basis, density (mass density in the card's
    unit system: *DENSITY for Abaqus/CalculiX, MP,DENS for Ansys, RO for LS-DYNA; not written for COMSOL and
    FEBio).
    """
    fmt = fmt.lower().replace("-", "").replace("_", "")
    if fmt not in EXPORTERS:
        raise ValueError(f"unknown format '{fmt}', expected one of {FORMATS}")
    if isinstance(fit_or_model, str):
        if params is None:
            raise ValueError("params required when a model name is given")
        model = get_model(fit_or_model).name
    else:
        model, params = fit_or_model.model, fit_or_model.params
        if "notes" not in kw:
            kw["notes"] = (stability_notes(fit_or_model.stability.to_dict()["modes"])
                           + warning_notes(fit_or_model.warnings))
    if model not in SUPPORT[fmt]:
        why = ""
        if model in _FOAM and fmt == "lsdyna":
            why = (" (*MAT_HILL_FOAM / *MAT_177 is the matching LS-DYNA model, but its card layout could not be "
                   "checked against the manual)")
        elif model in _FOAM and fmt == "febio":
            why = " (FEBio has no Ogden-Hill hyperfoam material)"
        raise UnsupportedModel(f"{get_model(model).label} cannot be exported to {fmt}{why}; supported: "
                               f"{sorted(SUPPORT[fmt])}")
    text = EXPORTERS[fmt](CardInput(model=model, params=dict(params), **kw))
    rho = kw.get("density")
    if rho is not None:
        if fmt in ("abaqus", "calculix"):  # inside the *MATERIAL block (Abaqus/CalculiX *DENSITY)
            text += f"*DENSITY\n{_fmt(rho)}\n"
        elif fmt == "ansys":
            text += f"MP,DENS,1,{_fmt(rho)}\n"
    return text
