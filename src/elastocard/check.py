"""One-element solver checks of exported cards.

A unit cube (one 8-node brick, full integration) is stretched homogeneously in
uniaxial, equibiaxial or pure-shear tension/compression with symmetry
boundary conditions; the nominal stress (total reaction force / undeformed
area) is read back at every increment and compared with the fitted model.

Supported solvers: CalculiX (``ccx``). FEBio: see ``run_febio`` (needs a
``febio4`` executable on PATH).

The card is exported with a large bulk modulus (``K = max(k_ratio * mu0, 1e5 * max|P|)``
over the test paths, k_ratio default 1e6): the solver models are compressible, so the
comparison with the incompressible fit carries an O(stress/K) difference.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np

from .export import export_card
from .models import MODES, get_model, nominal_stress

DEFAULT_RANGE = {"uniaxial": (0.5, 3.0), "equibiaxial": (0.7, 2.0), "pure_shear": (0.6, 2.5)}


@dataclass
class CheckResult:
    solver: str
    model: str
    mode: str
    stretch: np.ndarray
    solver_stress: np.ndarray
    model_stress: np.ndarray
    tol: float
    log: str = ""

    @property
    def rel_err(self) -> float:
        scale = np.max(np.abs(self.model_stress))
        return float(np.max(np.abs(self.solver_stress - self.model_stress)) / scale)

    @property
    def passed(self) -> bool:
        return self.rel_err <= self.tol

    def to_dict(self):
        return {"solver": self.solver, "model": self.model, "mode": self.mode, "passed": self.passed,
                "max_rel_err": self.rel_err, "tol": self.tol,
                "stretch": self.stretch.tolist(), "solver_stress": self.solver_stress.tolist(),
                "model_stress": self.model_stress.tolist()}


# ------------------------------------------------------------------ CalculiX
def find_ccx() -> Optional[str]:
    for name in ("ccx", "ccx.exe", "ccx_2.24", "ccx_2.23", "ccx_2.22", "ccx_2.21"):
        p = shutil.which(name)
        if p:
            return p
    env = os.environ.get("CCX")
    return env if env and Path(env).exists() else None


_NODES = [(1, 0, 0, 0), (2, 1, 0, 0), (3, 1, 1, 0), (4, 0, 1, 0),
          (5, 0, 0, 1), (6, 1, 0, 1), (7, 1, 1, 1), (8, 0, 1, 1)]


def _ccx_deck(card: str, mode: str, lam_end: float, n_inc: int) -> str:
    u = lam_end - 1.0
    nodes = "".join(f"{n}, {x}., {y}., {z}.\n" for n, x, y, z in _NODES)
    bc = ["XMIN, 1, 1, 0.", "YMIN, 2, 2, 0.", "ZMIN, 3, 3, 0."]
    load = [f"XMAX, 1, 1, {u!r}"]
    if mode == "equibiaxial":
        load.append(f"YMAX, 2, 2, {u!r}")
    elif mode == "pure_shear":
        bc.append("YMAX, 2, 2, 0.")
    elif mode != "uniaxial":
        raise ValueError(mode)
    dt = 1.0 / n_inc
    return (
        "*HEADING\nelastocard one-element check\n"
        f"*NODE\n{nodes}"
        "*ELEMENT, TYPE=C3D8, ELSET=EALL\n1, 1, 2, 3, 4, 5, 6, 7, 8\n"
        "*NSET, NSET=XMIN\n1, 4, 5, 8\n*NSET, NSET=XMAX\n2, 3, 6, 7\n"
        "*NSET, NSET=YMIN\n1, 2, 5, 6\n*NSET, NSET=YMAX\n3, 4, 7, 8\n"
        "*NSET, NSET=ZMIN\n1, 2, 3, 4\n"
        + card
        + "*SOLID SECTION, ELSET=EALL, MATERIAL=CHECK\n"
        + "*BOUNDARY\n" + "\n".join(bc) + "\n"
        + f"*STEP, NLGEOM, INC=1000\n*STATIC, DIRECT\n{dt!r}, 1.0\n"
        + "*BOUNDARY\n" + "\n".join(load) + "\n"
        + "*NODE PRINT, NSET=XMAX, TOTALS=ONLY\nRF\n"
        + "*END STEP\n"
    )


def _parse_ccx_dat(text: str):
    times, fx = [], []
    pat = re.compile(r"total force \(fx,fy,fz\) for set XMAX and time\s+([-+0-9.Ee]+)\s*\n\s*\n?\s*([-+0-9.Ee]+)")
    for m in pat.finditer(text):
        times.append(float(m.group(1)))
        fx.append(float(m.group(2)))
    return np.array(times), np.array(fx)


def run_calculix(card: str, mode: str, lam_end: float, n_inc: int = 10, ccx: Optional[str] = None,
                 keep: Optional[str] = None):
    """Run the one-element test; returns (stretch, nominal stress, log)."""
    ccx = ccx or find_ccx()
    if not ccx:
        raise FileNotFoundError("CalculiX executable 'ccx' not found (set CCX or add it to PATH)")
    wd = Path(keep) if keep else Path(tempfile.mkdtemp(prefix="elastocard_ccx_"))
    wd.mkdir(parents=True, exist_ok=True)
    job = f"check_{mode}"
    (wd / f"{job}.inp").write_text(_ccx_deck(card, mode, lam_end, n_inc), encoding="utf-8")
    env = dict(os.environ, OMP_NUM_THREADS="1", CCX_NPROC_EQUATION_SOLVER="1", CCX_NPROC_RESULTS="1")
    exe_dir = Path(ccx).resolve().parent
    extra = [exe_dir, exe_dir.parent / "mingw-w64" / "bin"]  # conda-forge (Windows) keeps arpack there
    env["PATH"] = os.pathsep.join(str(d) for d in extra if d.is_dir()) + os.pathsep + env.get("PATH", "")
    pr = subprocess.run([ccx, "-i", job], cwd=wd, env=env, capture_output=True, text=True, timeout=300)
    log = pr.stdout + pr.stderr
    dat = wd / f"{job}.dat"
    if not dat.exists():
        raise RuntimeError(f"CalculiX produced no .dat file:\n{log[-2000:]}")
    t, fx = _parse_ccx_dat(dat.read_text(encoding="utf-8", errors="replace"))
    if len(t) == 0:
        raise RuntimeError(f"no reaction forces in CalculiX output:\n{log[-2000:]}")
    if not keep:
        shutil.rmtree(wd, ignore_errors=True)
    lam = 1.0 + t * (lam_end - 1.0)
    return lam, fx, log  # unit cube: force = nominal stress


# ---------------------------------------------------------------------- FEBio
def find_febio() -> Optional[str]:
    for name in ("febio4", "febio4.exe", "febio3", "febio"):
        p = shutil.which(name)
        if p:
            return p
    return None


# ---------------------------------------------------------------------- check
def check_card(model: str, params: Dict[str, float], solver: str = "calculix", modes=MODES,
               ranges: Optional[Dict] = None, tol: float = 1e-3, k_ratio: float = 1e6, n_inc: int = 10,
               keep: Optional[str] = None) -> List[CheckResult]:
    """Export the card for ``solver``, run one-element tests in tension and
    compression for each mode and compare with the model (max error over the
    path, relative to the largest stress on the path)."""
    m = get_model(model)
    p = [params[k] for k in m.params]
    K = None
    if not m.compressible:
        # the residual compressibility error scales as (stress / K): K also follows the largest stress
        # on the test paths, so stiff extrapolations (e.g. equibiaxial with a strongly negative alpha) are
        # checked as tightly as the small-strain range
        smax = 0.0
        for mode in modes:
            lo, hi = (ranges or DEFAULT_RANGE)[mode]
            P = nominal_stress(m, p, mode, np.linspace(lo, hi, 50))
            smax = max(smax, float(np.nanmax(np.abs(P))))
        K = max(k_ratio * m.shear_modulus(p), 1e5 * smax)
    if solver != "calculix":
        raise ValueError("only solver='calculix' is runnable in v0.1 (FEBio: no executable available)")
    body = export_card(model, "calculix", params, name="CHECK", K=K)
    card = "".join(l + "\n" for l in body.splitlines() if not l.startswith("**"))
    out = []
    for mode in modes:
        lo, hi = (ranges or DEFAULT_RANGE)[mode]
        for lam_end in (hi, lo):
            sub = None if keep is None else str(Path(keep) / f"{mode}_{lam_end:g}")
            lam, ps, log = run_calculix(card, mode, lam_end, n_inc=n_inc, keep=sub)
            ref = nominal_stress(m, p, mode, lam)
            out.append(CheckResult("calculix", model, mode, lam, ps, ref, tol, log[-500:]))
    return out
