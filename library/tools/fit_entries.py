"""Fit every library entry and write the ``cards`` block of its YAML file.

    python library/tools/fit_entries.py [--only ID ...]

Policy (v0.2):
* incompressible entries: fit the candidate models jointly to all test curves of
  the entry, error normalized by each curve's maximum stress (``error="absolute"``:
  robust to the noisy small-strain points of the measured curves);
  ``recommended``: elastocard.fit.select_model, the rule shared with the CLI and
  the MCP server (stable over 0.1-10 in all modes, not ill-conditioned, at most
  one parameter per 3 points; fewest parameters within 10 % / 0.5 point of the best).
  Other fits stay in ``models`` as alternatives with their stable ranges;
* entries listed in SEPARATE: tension and compression are fitted separately
  (``subsets``), with the small-strain modulus mismatch reported; no joint card;
* compressible entries (foams): hyperfoam N = 1-3 fitted to the loading curves
  (curves labelled "unloading" are skipped); same recommendation rule, with the
  volumetric path added to the Drucker check; with one test mode nu = 0 is assumed;
* entries with relaxation data: a Prony series is fitted to the relaxation
  curve normalized by its first point.
"""
from __future__ import annotations

import argparse
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_entries import dump  # noqa: E402

import elastocard  # noqa: E402
from elastocard import fit, fit_prony  # noqa: E402
from elastocard.fit import ALPHA_MAX, TestCurve, fit_and_select  # noqa: E402

CANDIDATES = ["neo_hookean", "mooney_rivlin2", "yeoh", "ogden1", "ogden2", "ogden3", "arruda_boyce", "gent"]
CANDIDATES_A = CANDIDATES[:2] + ["mooney_rivlin5"] + CANDIDATES[2:]
FOAM = ["hyperfoam1", "hyperfoam2", "hyperfoam3"]
_CLEMENTE = ("tension strain likely inflated (crosshead-based); tension and compression give inconsistent "
             "small-strain moduli (compression 3-9x tension), so no joint card")
# Clemente et al. entries whose tension and compression moduli disagree; Dragon Skin 30 (ratio ~1.5) is
# fitted jointly
SEPARATE = {f"{g}-clemente2024": _CLEMENTE for g in
            ("ecoflex-00-10", "ecoflex-00-20", "ecoflex-00-30", "ecoflex-00-45", "ecoflex-00-50",
             "dragon-skin-10", "dragon-skin-20")}
ERROR = "absolute"
CHECKS = [("small-strain mismatch", "the small-strain stiffness check"),
          ("parameter at its bound", "the parameter-bound check"),
          ("not Drucker-stable", "the Drucker stability check"),
          ("ill-conditioned", "the conditioning check"),
          ("over-parameterised", "the parameters-per-point rule")]


def no_card_status(models: dict) -> str:
    """One sentence: why no fit of a block is recommended, from the models' not_recommended reasons."""
    import re

    reasons = [m.get("not_recommended") or m.get("error") or "" for m in models.values()]
    counts, best = {}, None
    for r in reasons:
        for key, label in CHECKS:
            if r.startswith(key):
                counts[label] = counts.get(label, 0) + 1
                if key == "small-strain mismatch":
                    pct = re.search(r"\(([+-]?\d+) %", r)
                    if pct and (best is None or abs(int(pct.group(1))) < abs(best)):
                        best = int(pct.group(1))
                break
        else:
            counts["other reasons"] = counts.get("other reasons", 0) + 1
    tag = lambda label: (f" (closest: {best:+d} %)" if label == CHECKS[0][1] and best is not None
                         else "")
    if len(counts) == 1:
        (label,) = counts
        return f"no recommended card: every fit fails {label}{tag(label)}"
    parts = [f"{label}{tag(label)}: {n}" for label, n in sorted(counts.items(), key=lambda kv: -kv[1])]
    return "no recommended card: every fit fails a selection check (" + "; ".join(parts) + ")"
NPARAM = {m: len(elastocard.get_model(m).params) for m in CANDIDATES_A + FOAM}


def r(x, n=6):
    return float(f"{x:.{n}g}")


def model_block(res):
    st = res.stability.to_dict()
    return {
        "params": {k: r(v, 8) for k, v in res.params.items()},
        "mu0": r(res.shear_modulus),
        "errors": [{"curve": e.mode, "n": e.n, "rms_rel": r(e.rms_rel, 4), "max_rel": r(e.max_rel, 4),
                    "r2": r(e.r2, 6)} for e in res.errors],
        "drucker": {m: {"stable_range": [r(v["stable_range"][0], 4), r(v["stable_range"][1], 4)],
                        "fully_stable": v["fully_stable"]} for m, v in st["modes"].items()},
        "warnings": res.warnings,
    }


def fit_set(curves, models):
    """Fit and apply the shared selection rule (elastocard.fit.select_model)."""
    sel = fit_and_select(curves, models, error=ERROR)
    out = {m: {"error": why} for m, why in sel.skipped.items()}
    for res in sel.results:
        out[res.model] = model_block(res)
        if res.model in sel.excluded:
            out[res.model]["not_recommended"] = sel.excluded[res.model]
    if sel.warnings and sel.recommended:
        out[sel.recommended].setdefault("warnings", []).extend(sel.warnings)
    return {m: out[m] for m in models if m in out}, sel.recommended


def small_strain_modulus(c: TestCurve):
    """E from the points with |strain| <= 5 % (least squares through the origin, nominal stress)."""
    e = c.stretch - 1.0
    k = np.abs(e) <= 0.05
    if k.sum() < 2:
        k = np.argsort(np.abs(e))[:3]
    return float(np.sum(e[k] * c.stress[k]) / np.sum(e[k] ** 2))


def cards_for(entry):
    eid = entry["id"]
    base = {"fitted_with": f"elastocard {elastocard.__version__}", "date": dt.date.today().isoformat(),
            "error_measure": "rms and max of (model - data) / max|data of the curve|; each curve weighted equally",
            "convention": "Abaqus/CalculiX (export converts per code)", "stress_unit": "MPa"}
    curves = [TestCurve(t["mode"], t["stretch"], t["stress"], t["label"]) for t in entry["tests"]
              if "unloading" not in t["label"].lower()]
    if entry.get("compressible"):
        ms, rec = fit_set(curves, FOAM)
        cards = dict(base, status="fitted (compressible: hyperfoam)" if rec else
                     "hyperfoam fits; " + no_card_status(ms), recommended=rec, models=ms)
        notes = []
        if len({c.mode for c in curves}) < 2:
            notes.append("one test mode: the Poisson ratio cannot be identified; nu = 0 assumed (open-cell foam). "
                         "Lateral-strain or volumetric data would fix it")
        if rec and any(abs(v) >= ALPHA_MAX * (1 - 1e-6)
                       for k, v in ms[rec]["params"].items() if k.startswith("alpha")):
            notes.append(f"an exponent of the recommended fit sits at the bound |alpha| = {ALPHA_MAX:g} "
                         "(sharp plateau onset); a larger exponent would fit the knee better but is numerically stiff")
        notes.append("loading curve only; hysteresis (unloading) and Mullins-type softening are not modelled")
        cards["notes"] = notes
        return cards
    models = CANDIDATES_A if entry["grade"] == "A" else CANDIDATES
    cards = dict(base)
    if eid in SEPARATE:
        subsets, notes = {}, []
        Es = {}
        for name, key in (("tension", "tension"), ("compression", "compression")):
            cs = [c for c in curves if key in c.label.lower()]
            ms, rec = fit_set(cs, models)
            subsets[name] = {"curves": [c.label for c in cs], "models": ms, "recommended": rec}
            if rec is None:
                subsets[name]["status"] = no_card_status(ms)
            Es[name] = small_strain_modulus(cs[0])
        ratio = Es["compression"] / Es["tension"]
        notes.append(f"small-strain modulus (|strain| <= 5 %): tension {Es['tension']:.4g} MPa, compression "
                     f"{Es['compression']:.4g} MPa, ratio {ratio:.3g}")
        notes.append(SEPARATE[eid])
        cards.update(status="separate tension / compression fits only; no joint card (inconsistent data)",
                     recommended=None, models={}, subsets=subsets, notes=notes)
        return cards
    ms, rec = fit_set(curves, models)
    cards.update(status="fitted" if rec else no_card_status(ms), recommended=rec, models=ms)
    if entry["grade"] != "A":
        cards["notes"] = ["uniaxial data only: stability in equibiaxial / pure shear is reported but not "
                          "constrained by data"]
    if entry.get("relaxation"):
        rx = entry["relaxation"][0]
        t = np.asarray(rx["time"], float)
        s = np.asarray(rx["stress"], float)
        pr = fit_prony(t, s / s[0], per_decade=1.0)
        cards["prony"] = {"g": [r(g) for g in pr.g], "tau": [r(x) for x in pr.tau], "g_inf": r(pr.g_inf),
                          "G0": 1.0, "rms_rel": r(pr.rms_rel, 4), "max_rel": r(pr.max_rel, 4),
                          "basis": "instantaneous",
                          "source_curve": rx["label"],
                          "note": f"fitted on {t.min():g}-{t.max():g} {rx.get('time_unit', 's')} only; "
                                  "the hyperelastic fit is from the loading ramp and is treated as the "
                                  "instantaneous response (approximation)"}
    return cards


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default=str(HERE.parent))
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    for p in sorted(Path(a.dir).glob("*.yaml")):
        e = yaml.safe_load(p.read_text(encoding="utf-8"))
        if a.only and e["id"] not in a.only:
            continue
        e["cards"] = cards_for(e)
        dump(e, a.dir)
        c = e["cards"]
        print(f"{e['id']:32s} {c['status'][:40]:40s} recommended={c.get('recommended')}")


if __name__ == "__main__":
    main()
