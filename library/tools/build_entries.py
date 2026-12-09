"""Build the elastocard sample library (library/*.yaml) from the raw open datasets.

Provenance script: it documents exactly how each curve in the library was made
from the published raw data. The raw files are NOT in this repository; download
them from the DOIs listed in docs/datasets.md and pass the folder with --raw:

    <raw>/holthusen2026_treloar/c/CODEs/RUBBER/rubber20_data.py   (Zenodo 21915635, CODEs.zip)
    <raw>/roels2025/tension/Uniaxial tension/*.csv                 (Zenodo 14983287)
    <raw>/roels2025/compression/Uniaxial compression/*.csv         (Zenodo 14983287)
    <raw>/clemente2024/x/Stress-strain.xlsx                        (Zenodo 13829221)
    <raw>/ruf_darus3010_foam/utm_compression.tab                   (DaRUS darus-3010, utm_data_compression_test)
    <raw>/schelkow2026_pva/data.xlsx                               (Zenodo 21333840)

Usage:  python library/tools/build_entries.py --raw <folder> [--out library]
Needs numpy and pyyaml only (xlsx is read with the standard library).
"""
from __future__ import annotations

import argparse
import sys
import ast
import glob
import os
import re
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np
import yaml

RETRIEVED = "2026-12-09"
SCHEMA = "elastocard-library/0.1"

CC_BY = {"spdx": "CC-BY-4.0", "url": "https://creativecommons.org/licenses/by/4.0/"}


# ----------------------------------------------------------------------------- helpers
def r4(a, sig=5):
    """Round to `sig` significant figures and return plain floats (for YAML)."""
    out = []
    for v in np.asarray(a, float):
        out.append(0.0 if v == 0 else float(f"{v:.{sig}g}"))
    return out


def read_xlsx(path):
    """Minimal .xlsx reader (values only) -> {sheet: [[cell, ...], ...]}."""
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    z = zipfile.ZipFile(path)
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
            ss.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    wb = ET.fromstring(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}

    def col(ref):
        n = 0
        for ch in re.match(r"[A-Z]+", ref).group():
            n = n * 26 + ord(ch) - 64
        return n - 1

    out = {}
    for s in wb.find("m:sheets", ns):
        t = rels[s.get("{%s}id" % ns["r"])].lstrip("/")
        t = t if t.startswith("xl/") else "xl/" + t
        rows = []
        for row in ET.fromstring(z.read(t)).iter("{%s}row" % ns["m"]):
            cells = {}
            for c in row.findall("m:c", ns):
                v = c.find("m:v", ns)
                if v is None:
                    continue
                val = v.text
                if c.get("t") == "s":
                    val = ss[int(val)]
                else:
                    try:
                        val = float(val)
                    except (TypeError, ValueError):
                        pass
                cells[col(c.get("r"))] = val
            rows.append([cells.get(i) for i in range(max(cells) + 1)] if cells else [])
        out[s.get("name")] = rows
    return out


def strain_grid(emax, n_main=30, small=(0.01, 0.02, 0.05, 0.1)):
    """Engineering-strain grid from 0 to emax: dense at small strain, uniform after."""
    g = np.unique(np.concatenate([[0.0], [s for s in small if s < emax], np.linspace(0, emax, n_main + 1)[1:]]))
    return g


def loading_branch(e, s):
    """Monotone loading part: points up to the maximum |strain|, strictly increasing strain."""
    i = int(np.argmax(e))
    e, s = e[: i + 1], s[: i + 1]
    keep = [0]
    for k in range(1, len(e)):
        if e[k] > e[keep[-1]]:
            keep.append(k)
    return e[keep], s[keep]


def zero_offset(e, s, window=0.002):
    """Stress offset at zero strain: median stress of points with strain <= window."""
    m = e <= window
    return float(np.median(s[m])) if np.any(m) else float(s[0])


def average_specimens(curves, grid_pts=30):
    """Average replicate curves (strain, stress) on a common strain grid up to the
    smallest maximum strain reached by all specimens. Returns grid, mean, std."""
    emax = min(c[0][-1] for c in curves)
    g = strain_grid(emax, grid_pts)
    S = np.array([np.interp(g, e, s) for e, s in curves])
    return g, S.mean(0), S.std(0, ddof=1) if len(curves) > 1 else np.zeros_like(g)


def dump(entry, out_dir):
    class D(yaml.SafeDumper):
        pass

    def list_rep(dumper, data):
        flow = len(data) > 0 and all(isinstance(x, (int, float)) for x in data)
        return dumper.represent_sequence("tag:yaml.org,2002:seq", data, flow_style=flow)

    def str_rep(dumper, data):
        style = "|" if "\n" in data else None
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)

    D.add_representer(list, list_rep)
    D.add_representer(str, str_rep)
    path = Path(out_dir) / f"{entry['id']}.yaml"
    if path.exists() and not entry.get("cards"):  # keep fitted cards (library/tools/fit_entries.py) on rebuild
        old = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        entry["cards"] = old.get("cards") or {}
    header = (f"# elastocard library entry ({SCHEMA}). Generated by library/tools/build_entries.py.\n"
              f"# Data licence: {entry['source']['licence']['spdx']} - see 'source' below for the required attribution.\n")
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(header)
        yaml.dump(entry, f, Dumper=D, sort_keys=False, allow_unicode=True, width=110)
    return path


def base(id_, name, cls, desc, grade, grade_reason, source, conditions, tests, processing, caveats,
         compressible=False, relaxation=None):
    e = {
        "schema": SCHEMA,
        "id": id_,
        "name": name,
        "material_class": cls,
        "description": desc,
        "grade": grade,
        "grade_reason": grade_reason,
        "compressible": compressible,
        "source": source,
        "conditions": conditions,
        "tests": tests,
    }
    if relaxation:
        e["relaxation"] = relaxation
    e["processing"] = processing
    e["caveats"] = caveats
    e["cards"] = {}  # filled by the fitter (elastocard fit / export); empty = not fitted yet
    return e


def test(mode, label, strain, stress_mpa, std_mpa=None, n=1, note=None):
    t = {"mode": mode, "label": label, "stress_measure": "nominal", "stress_unit": "MPa",
         "n_specimens": n, "stretch": r4(1.0 + np.asarray(strain), 6), "stress": r4(stress_mpa)}
    if std_mpa is not None and n > 1:
        t["stress_std"] = r4(std_mpa, 3)
    if note:
        t["note"] = note
    return t


# ----------------------------------------------------------------------------- 1 Treloar
def treloar(raw):
    src = Path(raw, "holthusen2026_treloar/c/CODEs/RUBBER/rubber20_data.py").read_text(encoding="utf-8")
    # parse the literal arrays without importing/executing the file
    block = src[src.index("_RUBBER20 = {"): src.index("def canonical_rubber20_dataset")]
    nums = {}
    for mode in ("UT", "ET", "PS"):
        seg = block[block.index(f'"{mode}"'):]
        arrs = re.findall(r"np\.array\(\s*\[([^\]]*)\]", seg)[:2]
        nums[mode] = [np.array(ast.literal_eval("[" + a + "]"), float) for a in arrs]
    names = {"UT": "uniaxial", "ET": "equibiaxial", "PS": "pure_shear"}
    tests = [{"mode": names[m], "label": f"Treloar 1944 {names[m]}", "stress_measure": "nominal",
              "stress_unit": "MPa", "n_specimens": 1,
              "stretch": r4(nums[m][0], 6), "stress": r4(nums[m][1])} for m in ("UT", "ET", "PS")]
    source = {
        "citation": "Treloar, L.R.G. (1944). Stress-strain data for vulcanised rubber under various types of "
                    "deformation. Trans. Faraday Soc. 40, 59-70. Values as distributed in: Holthusen, H., "
                    "Flaschel, M., Martonova, D., Kuhl, E. (2026). Benchmarking data-driven material models on the "
                    "classic Treloar dataset (source code and results). Zenodo.",
        "doi": "10.5281/zenodo.21915635",
        "url": "https://doi.org/10.5281/zenodo.21915635",
        "paper_doi": "10.1039/tf9444000059",
        "licence": dict(CC_BY, attribution="Data: Treloar (1944), as redistributed by Holthusen, Flaschel, "
                                           "Martonova and Kuhl (2026), Zenodo 10.5281/zenodo.21915635, CC BY 4.0.",
                        note="Measured values only. The 1944 paper text and figures remain under the "
                             "publisher's copyright and are not reproduced."),
        "retrieved": RETRIEVED,
    }
    conditions = {"material": "vulcanised natural rubber, 8 % sulphur (Treloar 1944)",
                  "temperature_C": None, "rate": "quasi-static (equilibrium readings)",
                  "specimen": "uniaxial strips; inflated sheet (equibiaxial); wide strip (pure shear)"}
    return base("natural-rubber-treloar-1944", "Natural rubber (Treloar 1944)", "natural rubber",
                "The classic three-mode rubber benchmark: uniaxial, equibiaxial and pure-shear nominal stress "
                "against stretch for one vulcanised natural rubber.",
                "A", "Three homogeneous test modes on one material.", source, conditions, tests,
                ["Copied the 'Rubber20' arrays (UT, ET, PS) unchanged from RUBBER/rubber20_data.py "
                 "(14 points per mode; stretch and nominal stress in MPa).",
                 "The source notes one NN script variant with 0.063 instead of 0.0625 MPa at the second "
                 "pure-shear point; the canonical 0.0625 is used."],
                ["Single specimen per mode; no scatter information.",
                 "Values are commonly digitised/tabulated versions of the 1944 data; small differences "
                 "between published tabulations exist."])


# ----------------------------------------------------------------------------- 2 Roels et al. 2025
ROELS_SOURCE = {
    "citation": "Roels, E., Costa Cornella, A., Brancart, J. (2025). A standardized elastomer characterization "
                "framework for soft robotics - accompanying dataset. Zenodo. Paper: A Standardized Framework for "
                "Elastomer Characterization in Soft Robotics, Advanced Intelligent Systems (2025).",
    "doi": "10.5281/zenodo.14983287",
    "url": "https://doi.org/10.5281/zenodo.14983287",
    "paper_doi": "10.1002/aisy.202500699",
    "licence": dict(CC_BY, attribution="Data: Roels, Costa Cornella and Brancart (2025), Zenodo "
                                       "10.5281/zenodo.14983287, CC BY 4.0."),
    "retrieved": RETRIEVED,
}

ROELS = {
    "ecoflex-00-30-roels2025": ("Ecoflex 00-30", "silicone", "Ecoflex 00-30",
                                "Very soft platinum-cure silicone (Smooth-On), widely used in soft robotics."),
    "dragon-skin-30-roels2025": ("Dragon Skin 30", "silicone", "Dragon Skin 30",
                                 "Platinum-cure silicone (Smooth-On), Shore 30A class."),
    "mold-star-30-roels2025": ("Mold Star 30", "silicone", "Mold Star 30",
                               "Platinum-cure moulding silicone (Smooth-On), Shore 30A class."),
    "mold-max-14nv-roels2025": ("Mold Max 14NV", "silicone", "Mold Max 14NV",
                                "Tin-cure (condensation) moulding silicone (Smooth-On)."),
    "filaflex-60a-roels2025": ("Filaflex 60A", "TPU", "Filaflex 60A",
                               "Very soft thermoplastic elastomer 3D-printing filament (Recreus), Shore 60A class."),
    "ninjatek-cheetah-roels2025": ("NinjaTek Cheetah", "TPU", "Cheetah",
                                   "Stiff TPU 3D-printing filament (NinjaTek), Shore 95A class."),
    # added in v0.2
    "ecoflex-00-20-roels2025": ("Ecoflex 00-20", "silicone", "Ecoflex 00-20",
                                "Extra-soft platinum-cure silicone (Smooth-On)."),
    "ecoflex-00-50-roels2025": ("Ecoflex 00-50", "silicone", "Ecoflex 00-50",
                                "Soft platinum-cure silicone (Smooth-On), the stiffest Ecoflex grade."),
    "dragon-skin-20-roels2025": ("Dragon Skin 20", "silicone", "Dragon Skin 20",
                                 "Platinum-cure silicone (Smooth-On), Shore 20A class."),
}


def roels_relaxation(raw, prefix):
    """Stress relaxation in compression (Roels et al.): ramp to ~25-30 % then hold ~3 h.
    Returns a relaxation block or None."""
    f = os.path.join(raw, "roels2025", "relaxation", "Stress relaxation", f"{prefix}-relaxation.csv")
    if not os.path.exists(f):
        return None, None
    a = np.genfromtxt(f, delimiter=",", skip_header=1)
    a = a[np.all(np.isfinite(a), axis=1)]
    F, e, s, t = a.T  # N, % (compressive positive), MPa (compressive positive), s
    s = s - s[0]  # zero offset: first reading, before loading
    e_hold = float(np.median(e[t > t[-1] / 2]))  # held strain (the ramp overshoots, then settles)
    i_set = int(np.argmax((t > t[np.argmax(e)]) & (np.abs(e - e_hold) < 0.05)))
    i0 = i_set + int(np.argmax(s[i_set: i_set + 4000]))  # stress lags the strain: start at the stress peak
    tt, ss = t[i0:] - t[i0], s[i0:]
    grid = np.concatenate([[0.0], np.geomspace(0.1, tt[-1], 30)])
    med = []
    for g in grid:
        m = (tt >= g / 1.05) & (tt <= g * 1.05) if g > 0 else (tt == 0)
        med.append(float(np.median(ss[m])) if np.any(m) else float(np.interp(g, tt, ss)))
    med = np.array(med)
    block = {"mode": "uniaxial", "label": f"{prefix} stress relaxation, compression held at {e_hold:.1f} %",
             "strain": float(f"{-e_hold / 100:.4f}"), "time_unit": "s", "stress_measure": "nominal",
             "stress_unit": "MPa", "n_specimens": 1,
             "time": r4(grid, 4), "stress": r4(-med), "normalised": r4(med / med[0], 4),
             "note": "t = 0 at the stress peak after a ~1 s ramp (with a few % strain overshoot) to the hold "
                     "strain; Prony fits should account for the finite ramp."}
    proc = (f"Relaxation: single compression test; stress offset (first reading) removed; t = 0 set at the "
            f"stress peak after the strain settles at {e_hold:.1f} %; stress re-sampled at 31 log-spaced times "
            f"up to {tt[-1]:.0f} s as the median of raw points within +-5 % of each time; 'normalised' = "
            "stress / stress at t = 0.")
    return block, proc


TRANSIENT = 0.01  # strain below which the Roels tension records show a machine start transient


def roels_files(raw, kind, prefix):
    pat = os.path.join(raw, "roels2025", kind, "*", "*.csv")
    key = prefix.replace(" ", "").lower()
    return sorted(f for f in glob.glob(pat)
                  if os.path.basename(f).split(" - ")[0].replace(" ", "").lower() == key)


def roels(raw, id_):
    name, cls, prefix, desc = ROELS[id_]
    # tension: strain in %, stress in MPa
    tcurves, offs, late = [], [], []
    for f in roels_files(raw, "tension", prefix):
        a = np.genfromtxt(f, delimiter=",", skip_header=1)
        a = a[np.all(np.isfinite(a), axis=1)]
        if a[0, 0] > 0.0:  # record starts after loading began (strain > 0): first reading is not a clean zero
            late.append(os.path.basename(f))
            continue
        off = float(a[0, 1])  # first reading, before the machine start transient
        e, s = loading_branch(a[:, 0] / 100.0, a[:, 1] - off)
        keep = e >= TRANSIENT
        e, s = np.concatenate([[0.0], e[keep]]), np.concatenate([[0.0], s[keep]])
        offs.append(off)
        tcurves.append((e, s))
    gt, mt, sdt = average_specimens(tcurves)
    # compression: strain (%) and stress (MPa) positive in compression
    ccurves = []
    for f in roels_files(raw, "compression", prefix):
        a = np.genfromtxt(f, delimiter=",", skip_header=1)
        a = a[np.all(np.isfinite(a), axis=1)]
        e, s = loading_branch(a[:, 0] / 100.0, a[:, 1] - float(a[0, 1]))
        ccurves.append((e, s))
    tests = [test("uniaxial", f"{name} uniaxial tension (mean of {len(tcurves)})", gt, mt, sdt, len(tcurves))]
    if ccurves:
        gc, mc, sdc = average_specimens(ccurves, 15)
        order = np.argsort(-gc)  # stretch ascending
        tests.append(test("uniaxial", f"{name} uniaxial compression (mean of {len(ccurves)})",
                          -gc[order], -mc[order], sdc[order], len(ccurves),
                          note="Compression branch of the uniaxial mode (stretch < 1, negative nominal stress). "
                               "Cylinder test: platen friction can stiffen the response."))
    processing = [
        "Tension: each specimen file (strain %, stress MPa) cut to its monotone loading branch, strain/100.",
        "Zero offset removed per specimen: subtracted the first stress reading, taken before loading "
        f"starts (offsets {min(offs):.4f} to {max(offs):.4f} MPa).",
        f"Points below {100*TRANSIENT:.0f} % strain dropped (a start-up transient of up to about 0.15 MPa "
        "lasts for the first ~0.5 % strain in the raw files); the curve is anchored at (0, 0).",
        ("Excluded specimens whose record starts at a strain above 0 (first reading already inside the start transient): "
         + ", ".join(late) + ".") if late else "No specimen excluded.",
        f"Averaged {len(tcurves)} specimens on a common strain grid up to the smallest failure strain "
        f"({100*gt[-1]:.0f} %); stress_std = sample standard deviation across specimens.",
    ]
    if ccurves:
        processing.append(f"Compression: same treatment for {len(ccurves)} cylinders (loading branch to max strain, "
                          "offset removed, mean on a common grid); converted to stretch = 1 - strain and "
                          "negative nominal stress.")
    relax, rproc = roels_relaxation(raw, prefix)
    if relax:
        processing.append(rproc)
    caveats = ["Stress measure assumed nominal (engineering): force / initial area, as is standard for these "
               "tests; confirm in the paper's methods before high-accuracy use.",
               "Small strains (below about 5 %) carry a slack 'toe' and load-cell resolution limits (most visible "
               "for the softest grades); the initial modulus is better taken from the 5-30 % range or from the "
               "compression branch.",
               "One lab, one batch, one rate (see paper). Cure schedule and post-cure change the stiffness.",
               "Only one deformation mode (uniaxial, tension + compression): multi-mode behaviour is not "
               "constrained; fits should be checked for Drucker stability."]
    if cls == "TPU":
        caveats.append("TPUs yield and show strong hysteresis and set: a hyperelastic card describes the first "
                       "monotonic loading only, not unloading or cyclic behaviour.")
    if id_ == "mold-max-14nv-roels2025":
        caveats.append("Tin-cure silicone: properties drift with age/humidity more than platinum-cure grades.")
    conditions = {"material": f"{name} as supplied, prepared per the paper", "temperature_C": None,
                  "rate": "see paper", "specimen": "dumb-bell (tension); cylinder (compression); see paper"}
    if relax and cls == "TPU":
        caveats.append(f"TPU relaxation is large (stress falls to {100 * relax['normalised'][-1]:.0f} % of its "
                       "start value in 3 h): part of it is plastic flow, not linear viscoelasticity.")
    return base(id_, f"{name} (Roels et al. 2025)", cls, desc,
                "B", "Uniaxial tension and compression with replicates; no biaxial or shear data.",
                ROELS_SOURCE, conditions, tests, processing, caveats,
                relaxation=[relax] if relax else None)


# ----------------------------------------------------------------------------- 3 Clemente & Lippi 2024
CLEMENTE = {  # id: (sheet name prefix, display name, description)
    "ecoflex-00-10-clemente2024": ("Ecoflex 00-10", "Ecoflex 00-10",
                                   "Extra-soft platinum-cure silicone (Smooth-On), one of the softest common casting silicones."),
    "ecoflex-00-20-clemente2024": ("Ecoflex 00-20", "Ecoflex 00-20", "Extra-soft platinum-cure silicone (Smooth-On)."),
    "ecoflex-00-30-clemente2024": ("Ecoflex 00-30", "Ecoflex 00-30", "Very soft platinum-cure silicone (Smooth-On)."),
    "ecoflex-00-45-clemente2024": ("Ecoflex 00-45", "Ecoflex 00-45", "Soft platinum-cure silicone (Smooth-On), "
                                   "Ecoflex 00-45 Near Clear grade class."),
    "ecoflex-00-50-clemente2024": ("Ecoflex 00-50", "Ecoflex 00-50", "Soft platinum-cure silicone (Smooth-On)."),
    "dragon-skin-10-clemente2024": ("DragonSkin 10", "Dragon Skin 10", "Platinum-cure silicone (Smooth-On), Shore 10A class."),
    "dragon-skin-20-clemente2024": ("DragonSkin 20", "Dragon Skin 20", "Platinum-cure silicone (Smooth-On), Shore 20A class."),
    "dragon-skin-30-clemente2024": ("DragonSkin 30", "Dragon Skin 30", "Platinum-cure silicone (Smooth-On), Shore 30A class."),
}

_CLEMENTE_BOOK = {}


def clemente(raw, id_):
    sheet, name, desc = CLEMENTE[id_]
    if "w" not in _CLEMENTE_BOOK:
        _CLEMENTE_BOOK["w"] = read_xlsx(Path(raw, "clemente2024/x/Stress-strain.xlsx"))
    w = _CLEMENTE_BOOK["w"]
    a = np.array([r[:2] for r in w[f"{sheet} avg"][1:] if r and r[0] is not None], float)
    a = a[np.argsort(a[:, 0])]
    e = a[:, 0]
    comp, ten = a[e <= 0], a[e >= 0]
    n_t = sum(1 for k in (w.get(f"{sheet} tensile") or [[]])[0] if k and str(k).startswith("Strain"))
    n_c = sum(1 for k in (w.get(f"{sheet} compression") or [[]])[0] if k and str(k).startswith("Strain"))
    tests = []
    if len(ten) > 2:
        gt = strain_grid(ten[:, 0].max(), 30)
        st = np.interp(gt, ten[:, 0], ten[:, 1] / 1e6)
        st[0] = 0.0
        tests.append(test("uniaxial", f"{name} uniaxial tension (average{f' of {n_t}' if n_t else ''})", gt, st, n=n_t or 1,
                          note=f"Average curve as published (sheet '{sheet} avg'); scatter not given."))
    if len(comp) > 2:
        gc = np.linspace(comp[0, 0], 0, 13)[:-1]
        sc = np.interp(gc, comp[:, 0], comp[:, 1] / 1e6)
        tests.append(test("uniaxial", f"{name} uniaxial compression (average{f' of {n_c}' if n_c else ''})", gc, sc, n=n_c or 1,
                          note="Compression branch (stretch < 1). ASTM D575 cylinders; platen friction can stiffen."))
    # tension/compression consistency indicator (small-strain secant moduli)
    Et = np.interp(0.2, ten[:, 0], ten[:, 1]) / 0.2 / 1e6 if len(ten) > 2 else np.nan
    Ec = np.interp(-0.1, comp[:, 0], comp[:, 1]) / -0.1 / 1e6 if len(comp) > 2 else np.nan
    ratio = Ec / Et
    source = {
        "citation": "Clemente, F., Lippi, G. (2024). Stress-strain curves of elastomers with different shore "
                    "hardness. Zenodo. MAGNELIQ project (EU H2020, grant agreement 899285).",
        "doi": "10.5281/zenodo.13829221",
        "url": "https://doi.org/10.5281/zenodo.13829221",
        "licence": dict(CC_BY, attribution="Data: Clemente and Lippi (2024), Zenodo 10.5281/zenodo.13829221, "
                                           "CC BY 4.0. Acknowledgement requested by the authors: MAGNELIQ "
                                           "(H2020, GA #899285)."),
        "retrieved": RETRIEVED,
    }
    conditions = {"material": f"{name} (Smooth-On), platinum-cure silicone", "temperature_C": None,
                  "rate": "see dataset description", "machine": "Instron 5965, 1 kN load cell",
                  "specimen": "ISO 37 dumb-bell type 2 (tension); ASTM D575 cylinder (compression)"}
    inflated = ratio > 2.5
    caveats = []
    if inflated:
        caveats.append(
            f"Tension and compression disagree: the small-strain secant modulus in compression is {ratio:.1f}x the "
            "one in tension, and tension strains reach "
            f"{100 * ten[:, 0].max():.0f} %, well above the elongation usually quoted for this grade. Strain was "
            "probably computed from crosshead travel over a nominal gauge length (grip slip and shoulder "
            "deformation inflate it), while platen friction stiffens compression. Do not fit both branches "
            "together; prefer another source for design values.")
    else:
        caveats.append(f"Tension/compression secant-modulus ratio {ratio:.1f}: consistent within the usual "
                       "friction effect in compression.")
    caveats += ["Stress measure assumed nominal (engineering).",
                "Uniaxial only: check multi-mode stability of any fit."]
    return base(id_, f"{name} (Clemente & Lippi 2024)", "silicone", desc,
                "C", ("Averaged uniaxial curves without scatter; tension strain looks inflated (see caveats)."
                      if inflated else "Averaged uniaxial curves without scatter."),
                source, conditions, tests,
                [f"Used the published average sheet '{sheet} avg' (strain m/m, stress Pa), split into "
                 "compression (strain < 0) and tension (strain >= 0).",
                 "Tension re-sampled on a 35-point strain grid (dense below 10 %), compression on 12 points; "
                 "stress converted Pa -> MPa; stress at zero strain set to 0."],
                caveats)


# ----------------------------------------------------------------------------- 4 Ruf et al. foam
def ruf_foam(raw):
    a = np.genfromtxt(Path(raw, "ruf_darus3010_foam/utm_compression.tab"), delimiter=",", skip_header=1)
    t, u, F = a[:, 0], a[:, 1], a[:, 2]
    D0, L0 = 52.0, 50.0
    A0 = np.pi * D0 ** 2 / 4
    i = int(np.argmax(u))
    ul, Fl = loading_branch(u[: i + 1], F[: i + 1])
    F0 = zero_offset(ul, Fl, 0.01)
    gu = np.unique(np.concatenate([[0, 0.1, 0.25, 0.5, 1.0], np.linspace(0, ul[-1], 31)[1:]]))
    # smooth: median of the raw points within +-0.1 mm of each grid point
    Fs = np.array([np.median(Fl[np.abs(ul - g) <= 0.1]) - F0 if np.any(np.abs(ul - g) <= 0.1)
                   else np.interp(g, ul, Fl) - F0 for g in gu])
    Fs[0] = 0.0
    eps = gu / L0
    sig = Fs / A0  # N/mm^2 = MPa
    # unloading branch
    uu, Fu = u[i:], F[i:]
    gd = np.linspace(ul[-1], 0, 16)
    Fd = np.array([np.median(Fu[np.abs(uu - g) <= 0.1]) - F0 if np.any(np.abs(uu - g) <= 0.1)
                   else np.nan for g in gd])
    ok = np.isfinite(Fd)
    order = np.argsort(1 - eps)
    tests = [test("uniaxial", "PU foam 10 PPI uniaxial compression, loading", -eps[order], -sig[order],
                  note="Compression (stretch < 1). Foam is highly compressible: use a compressible "
                       "foam model (e.g. Ogden-Hill hyperfoam), not an incompressible rubber model.")]
    unl = {"mode": "uniaxial", "label": "PU foam 10 PPI uniaxial compression, unloading",
           "stress_measure": "nominal", "stress_unit": "MPa", "n_specimens": 1,
           "stretch": r4(1 - gd[ok] / L0, 6), "stress": r4(-(Fd[ok]) / A0),
           "note": "Unloading branch, for hysteresis only; do not fit a hyperelastic card to it."}
    tests.append(unl)
    source = {
        "citation": "Ruf, M., Steeb, H. et al. (2023). In situ micro-XRCT data set of an open-cell polyurethane "
                    "foam sample under uniaxial compression load. DaRUS, University of Stuttgart. File "
                    "utm_data_compression_test.",
        "doi": "10.18419/darus-3010",
        "url": "https://doi.org/10.18419/darus-3010",
        "licence": dict(CC_BY, attribution="Data: Ruf, Steeb et al. (2023), DaRUS 10.18419/darus-3010, CC BY 4.0."),
        "retrieved": RETRIEVED,
    }
    conditions = {"material": "open-cell reticulated polyurethane foam, 10 pores per inch, net density "
                              "23-27 kg/m3 (supplier sheet in the dataset)",
                  "temperature_C": None,
                  "rate": f"about {ul[-1] / t[i]:.4f} mm/s from the time column (the record text says 0.5 mm/s)",
                  "specimen": "cylinder D = 52 mm, L = 50 mm, glued to aluminium holders"}
    return base("pu-foam-ppi10-ruf2023", "Open-cell PU foam, 10 PPI (Ruf et al. 2023)", "foam",
                "Very low-density open-cell (reticulated) polyurethane foam: linear, plateau and densification "
                "regimes in compression.",
                "C", "Single specimen, one mode, derived from force-displacement with nominal geometry.",
                source, conditions, tests,
                [f"Nominal stress = (F - F0) / A0 with A0 = pi*52^2/4 mm^2; F0 = {F0:.3f} N (median at u <= 0.01 mm).",
                 "Engineering strain = u / 50 mm; stretch = 1 - strain.",
                 "Loading branch to maximum displacement (30 mm, 60 % strain) re-sampled at 35 points; each "
                 "point is the median force of raw samples within +-0.1 mm (removes load-cell noise).",
                 "Unloading branch re-sampled the same way (16 points)."],
                ["Single specimen; the same sample had been held at several compression steps for micro-CT "
                 "scans before this test (see dataset description), which may have softened it (Mullins-type).",
                 "Glued ends: lateral expansion is constrained at the platens; for a foam with near-zero "
                 "Poisson ratio this effect is small, but not zero.",
                 "Rate stated in the record (0.5 mm/s) does not match the time column; the time column was used.",
                 "Compressible material: incompressible hyperelastic fits are not meaningful."],
                compressible=True)


# ----------------------------------------------------------------------------- 5 Schelkow et al. PVA
def schelkow_pva(raw):
    w = read_xlsx(Path(raw, "schelkow2026_pva/data.xlsx"))
    geo = {}
    for r in w["Sample Data"][1:]:
        if r and len(r) > 3 and r[1]:
            geo[str(r[1]).strip()] = (float(r[2]), float(r[3]))
    ramps, relax = [], []
    for k in (1, 2, 3):
        L0, D0 = geo[f"S{k}"]
        A0 = np.pi * D0 ** 2 / 4
        rows = w[f"Sample {k}"][3:]
        arr = np.array([[r[2], r[3], r[4]] for r in rows if r and len(r) > 4 and r[2] is not None], float)
        tt, uu, FF = arr.T
        i = int(np.argmax(uu >= uu.max() - 1e-3))  # first point at max displacement
        F0 = FF[0]
        e, s = loading_branch(uu[: i + 1] / L0, (FF[: i + 1] - F0) / A0)
        ramps.append((e, s))
        relax.append((tt[i:] - tt[i], (FF[i:] - F0) / A0, uu[i] / L0))
    g, m, sd = average_specimens(ramps, 20)
    tests = [test("uniaxial", "PVA hydrogel compression ramp (mean of 3, cycle 1)", -g[::-1], -m[::-1],
                  sd[::-1], 3, note="Compression (stretch < 1) at 30 mm/min; rate-dependent material.")]
    tgrid = np.unique(np.concatenate([np.linspace(0, 1, 6), np.geomspace(1, min(r[0][-1] for r in relax), 15)]))
    S = np.array([np.interp(tgrid, r[0], r[1]) for r in relax])
    mean = S.mean(0)
    relaxation = [{"mode": "uniaxial", "label": "PVA hydrogel relaxation at about 20 % compression (mean of 3)",
                   "strain": float(f"{-np.mean([r[2] for r in relax]):.4f}"),
                   "time_unit": "s", "stress_measure": "nominal", "stress_unit": "MPa",
                   "time": r4(tgrid, 4), "stress": r4(-mean), "stress_std": r4(S.std(0, ddof=1), 3),
                   "normalised": r4(mean / mean[0], 4),
                   "note": "Hold starts at the end of a 30 mm/min ramp (not a step): Prony fits from this curve "
                           "need the ramp correction."}]
    source = {
        "citation": "Schelkow, R., Peyrow Hedayati, D., Doss, L.M., Boehm, R. (2026). Stress relaxation test "
                    "dataset of cylindrical PVA gel polymer electrolyte (GPE) samples. Zenodo.",
        "doi": "10.5281/zenodo.21333840",
        "url": "https://doi.org/10.5281/zenodo.21333840",
        "licence": dict(CC_BY, attribution="Data: Schelkow, Peyrow Hedayati, Doss and Boehm (2026), Zenodo "
                                           "10.5281/zenodo.21333840, CC BY 4.0."),
        "retrieved": RETRIEVED,
    }
    conditions = {"material": "freeze-thaw poly(vinyl alcohol) hydrogel used as a gel polymer electrolyte",
                  "temperature_C": None, "rate": "30 mm/min ramp to 3 mm, then 30 s hold",
                  "machine": "Zwick Roell Z010, 1 kN load cell", "preload_N": 0.5,
                  "specimen": "cylinders L = 14.3-16.5 mm, D = 11.2-11.4 mm (per-sample values used)"}
    return base("pva-hydrogel-schelkow2026", "PVA hydrogel, freeze-thaw (Schelkow et al. 2026)", "hydrogel",
                "Physically cross-linked PVA hydrogel in compression, with a short stress-relaxation hold.",
                "C", "One mode, small strain range (about 20 %), derived from force-displacement.",
                source, conditions, tests,
                ["Per sample: nominal stress = (F - F_preload) / (pi D0^2 / 4), strain = displacement / L0, "
                 "using each sample's measured L0 and D0; the displacement column (labelled 'Strain', unit mm) "
                 "is crosshead displacement.",
                 "Ramp: cycle 1 of samples S1-S3, loading branch to maximum displacement, mean on a common grid.",
                 "Relaxation: from the first point at maximum displacement; time re-sampled (linear to 1 s, "
                 "log-spaced after), mean and std over 3 samples; 'normalised' = stress / stress at t = 0.",
                 "Cycles 2 and 3 (repeatability) are not included."],
                ["Stress is relative to the 0.5 N preloaded state (about 5 kPa already applied).",
                 "Hydrogels lose water and are poroelastic: the relaxation mixes viscoelastic and "
                 "poroelastic (drainage) effects.",
                 "Small strain range: the card describes moderate compression only."],
                relaxation=relaxation)


# ----------------------------------------------------------------------------- 6 Bernat et al. 2026 (MRE)
BERNAT = {  # id: (folder, filler, content, display name, class, description)
    "ecoflex-00-30-bernat2026": ("Ecoflex 00-30", "pure", "0", "Ecoflex 00-30", "silicone",
                                 "Very soft platinum-cure silicone (Smooth-On), unfilled reference of an MRE study."),
    "ecoflex-00-50-bernat2026": ("Ecoflex 00-50", "pure", "0", "Ecoflex 00-50", "silicone",
                                 "Soft platinum-cure silicone (Smooth-On), unfilled reference of an MRE study."),
    "dragon-skin-10m-bernat2026": ("Dragon Skin 10M", "pure", "0", "Dragon Skin 10 Medium", "silicone",
                                   "Platinum-cure silicone (Smooth-On), Shore 10A class, unfilled."),
    "dragon-skin-30-bernat2026": ("Dragon Skin 30", "pure", "0", "Dragon Skin 30", "silicone",
                                  "Platinum-cure silicone (Smooth-On), Shore 30A class, unfilled."),
    "mold-star-15-bernat2026": ("Mold Star 15", "pure", "0", "Mold Star 15", "silicone",
                                "Platinum-cure moulding silicone (Smooth-On), Shore 15A class, unfilled."),
    "mold-star-30-bernat2026": ("Mold Star 30", "pure", "0", "Mold Star 30", "silicone",
                                "Platinum-cure moulding silicone (Smooth-On), Shore 30A class, unfilled."),
    "smooth-sil-960-bernat2026": ("Smooth Sil 960", "pure", "0", "Smooth-Sil 960", "silicone",
                                  "Stiff platinum-cure silicone (Smooth-On), Shore 60A class, unfilled."),
    "ecoflex-00-30-cip30-bernat2026": ("Ecoflex 00-30", "CIP", "30", "Ecoflex 00-30 + carbonyl iron (content 30)",
                                       "magnetorheological elastomer",
                                       "Ecoflex 00-30 filled with carbonyl iron powder (CIP): a soft magnetoactive elastomer."),
    "ecoflex-00-30-cip70-bernat2026": ("Ecoflex 00-30", "CIP", "70", "Ecoflex 00-30 + carbonyl iron (content 70)",
                                       "magnetorheological elastomer",
                                       "Ecoflex 00-30 highly filled with carbonyl iron powder (CIP)."),
}

BERNAT_SOURCE = {
    "citation": "Bernat, J., Hein, W., Gajewski, P., Marcinkowska, A. (2026). The dataset of mechanical and "
                "magnetic testing of magnetorheological elastomer samples. Zenodo. National Science Centre Poland, "
                "project 2024/53/B/ST7/01540.",
    "doi": "10.5281/zenodo.20043176",
    "url": "https://doi.org/10.5281/zenodo.20043176",
    "licence": dict(CC_BY, attribution="Data: Bernat, Hein, Gajewski and Marcinkowska (2026), Zenodo "
                                       "10.5281/zenodo.20043176, CC BY 4.0."),
    "retrieved": "2026-12-09",
}


def bernat(raw, id_):
    import json
    folder, filler, content, name, cls, desc = BERNAT[id_]
    files = sorted(glob.glob(os.path.join(raw, "bernat2026", "x", "mechanical", folder,
                                          f"{folder}#{filler}#{content}#try_*.json")))
    curves, E, offs = [], [], []
    for f in files:
        d = json.load(open(f, encoding="utf-8"))
        e = np.asarray(d["StrainEngineering"], float)
        sig = np.asarray(d["StressTrue"], float)
        off = float(sig[0])
        P = (sig - off) / (1.0 + e)  # true -> nominal, incompressible: P = sigma / lambda
        e, P = loading_branch(e, P)
        keep = e > 0
        curves.append((np.concatenate([[0.0], e[keep]]), np.concatenate([[0.0], P[keep]])))
        E.append(float(d["YoungModulus"]))
        offs.append(off)
    g, m, sd = average_specimens(curves)
    tests = [test("uniaxial", f"{name} uniaxial tension (mean of {len(curves)})", g, m, sd, len(curves))]
    conditions = {"material": f"{folder} (Smooth-On)" + ("" if filler == "pure" else
                  f", filled with {filler} at content level {content} (units as in the dataset; the paper is under review)"),
                  "temperature_C": None, "rate": "see dataset/paper (under review)", "specimen": "see dataset/paper",
                  "young_modulus_reported_MPa": r4([float(np.mean(E))], 4)[0]}
    processing = [
        f"Each of {len(curves)} specimen files (engineering strain, TRUE stress in MPa) converted to nominal stress "
        "P = (sigma_true - sigma_0) / (1 + strain), i.e. assuming incompressibility; sigma_0 = first reading "
        f"(offsets {min(offs):.4f} to {max(offs):.4f} MPa).",
        "Cut to the monotone loading branch; averaged on a common strain grid up to the smallest failure strain "
        f"({100*g[-1]:.0f} %); stress_std = sample standard deviation across specimens.",
        f"Reported Young's modulus (dataset field 'YoungModulus', mean of specimens) kept in conditions: "
        f"{np.mean(E):.4g} MPa.",
    ]
    caveats = ["The dataset gives true stress; the true-to-nominal conversion assumes incompressibility (exact if "
               "the authors computed true stress the same way; filled MREs may deviate slightly).",
               "Uniaxial tension only: check multi-mode stability of any fit.",
               "Details of specimen geometry, rate and cure are in a paper under review (not yet available)."]
    if filler != "pure":
        caveats.append("Filler content unit (wt % or vol %) is not stated in the dataset record; treat the number as "
                       "a label until the paper is published. Filled elastomers show Mullins softening; this is "
                       "first-loading data.")
    grade = "B" if filler == "pure" else "C"
    return base(id_, f"{name} (Bernat et al. 2026)", cls, desc, grade,
                ("Uniaxial tension with replicates; no compression, biaxial or shear data." if grade == "B" else
                 "Uniaxial tension with replicates, but filler content units not yet documented."),
                BERNAT_SOURCE, conditions, tests, processing, caveats)


# ----------------------------------------------------------------------------- 7 NIST foam (Landauer et al.)
def nist_vn01(raw):
    import csv
    base_dir = os.path.join(raw, "nist_mds2_2606", "qs")
    H, L, W = 19.0, 32.0, 32.0  # nominal specimen size, mm (VN01_notes_quasistatic.txt)
    A0 = L * W
    load, unload, pre = [], [], []
    for k in ("00", "01", "02"):
        rows = list(csv.reader(open(os.path.join(base_dir, f"QS06_{k}.csv"), encoding="utf-8-sig")))
        dat = np.array([[float(x) for x in r[:3]] for r in rows[8:] if r and r[0].strip()])
        t, u, F = dat.T
        F0 = float(np.median(F[:5]))
        pre.append(F0)
        i = int(np.argmax(-u))
        d, f = loading_branch(-u[: i + 1], -(F[: i + 1] - F0))
        load.append((d / H, f / A0))
        du, fu = -u[i:], -(F[i:] - F0)
        unload.append((du[::-1] / H, fu[::-1] / A0))
    g, m, sd = average_specimens(load)
    order = np.argsort(-g)
    tests = [test("uniaxial", "Vinyl-nitrile foam VN600 compression, loading (mean of 3 runs, 1 specimen)",
                  -g[order], -m[order], sd[order], 3,
                  note="Compression (stretch < 1). Compressible closed-cell foam: use a compressible foam model.")]
    gu = np.linspace(0, min(c[0].max() for c in unload), 16)
    U = np.array([np.interp(gu, np.maximum.accumulate(c[0]), c[1]) for c in unload]).mean(0)
    tests.append({"mode": "uniaxial", "label": "Vinyl-nitrile foam VN600 compression, unloading (mean of 3 runs)",
                  "stress_measure": "nominal", "stress_unit": "MPa", "n_specimens": 3,
                  "stretch": r4(1 - gu, 6), "stress": r4(-U),
                  "note": "Unloading branch, for hysteresis only; do not fit a hyperelastic card to it."})
    source = {
        "citation": "Landauer, A.K., Kafka, O.L., Moser, N.H., Forster, A.M. (2022). A Materials Database for "
                    "Elastomeric Foam Impact Mitigating Materials. National Institute of Standards and Technology. "
                    "Paper: Landauer et al., Sci. Data 10, 356 (2023).",
        "doi": "10.18434/mds2-2606",
        "url": "https://doi.org/10.18434/mds2-2606",
        "paper_doi": "10.1038/s41597-023-02092-4",
        "licence": {"spdx": "LicenseRef-NIST-data", "url": "https://www.nist.gov/open/license",
                    "attribution": "Data: National Institute of Standards and Technology (NIST), Landauer, Kafka, "
                                   "Moser and Forster (2022), doi:10.18434/mds2-2606. Modified by elastocard on "
                                   "2026-12-09: re-sampled and averaged (see 'processing').",
                    "note": "Work of US federal employees: not subject to copyright in the US (17 U.S.C. 105); NIST "
                            "grants a worldwide royalty-free right to publish, modify and distribute, asking for "
                            "acknowledgement of NIST and a notice of changes (license.txt in the dataset)."},
        "retrieved": "2026-12-09",
    }
    conditions = {"material": "closed-cell vinyl-nitrile foam (Dertex Impax VN600 class; probably NBR/PVC blend), "
                              "density 0.09-0.12 g/cm3 (supplier)",
                  "temperature_C": None, "rate": "nominal engineering strain rate 1e-4 1/s",
                  "lubrication": "graphite + grease", "machine": "MTS electromechanical frame, 445 N load cell",
                  "specimen": "bandsaw-cut block, nominal H 19 x L 32 x W 32 mm (batch 1, specimen 3)"}
    return base("vinyl-nitrile-foam-vn600-nist2022", "Vinyl-nitrile closed-cell foam VN600 (NIST, Landauer et al.)",
                "foam",
                "Closed-cell impact-protection foam (helmet-liner type): linear, plateau and densification in "
                "quasi-static compression, with hysteresis.",
                "C", "One specimen tested three times (1.75 h rest), nominal geometry, one mode.",
                source, conditions, tests,
                [f"Nominal stress = -(F - F0) / A0, A0 = 32 x 32 mm (nominal); F0 = median of the first five load "
                 f"readings (preload {min(pre):.2f} to {max(pre):.2f} N, removed); strain = crosshead travel / 19 mm.",
                 "Loading branch of each of the three runs averaged on a common strain grid; stress_std across runs.",
                 "Unloading branch averaged the same way (16 points).",
                 "The DIC strain fields and measured dimensions (in the dataset's .mat files) were not used."],
                ["Nominal dimensions used; the measured ones (stored in the DIC metadata) differ slightly.",
                 "Three runs on the same specimen: scatter reflects repeatability, not specimen-to-specimen variation; "
                 "runs 2-3 may include residual softening.",
                 "Crosshead strain includes machine compliance (small for this soft foam).",
                 "Compressible material: incompressible hyperelastic fits are not meaningful.",
                 "Intermediate-rate tests (1e-2 to 10 1/s) exist in the same dataset and are not yet included."],
                compressible=True)


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1]))
    a = ap.parse_args()
    entries = ([treloar(a.raw)] + [roels(a.raw, k) for k in ROELS] + [clemente(a.raw, k) for k in CLEMENTE]
               + [ruf_foam(a.raw), schelkow_pva(a.raw)] + [bernat(a.raw, k) for k in BERNAT]
               + [nist_vn01(a.raw)])
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from properties import CAVEAT, properties_for
    for e in entries:
        props, refs = properties_for(e["id"], a.raw)
        if props:  # place the scalar properties right after 'conditions'
            if refs:
                e["caveats"].append(CAVEAT)
            items = list(e.items())
            i = [k for k, _ in items].index("conditions") + 1
            extra = [("properties", props)] + ([("property_refs", refs)] if refs else [])
            e = dict(items[:i] + extra + items[i:])
        p = dump(e, a.out)
        print(f"{p}  grade {e['grade']}  tests {[t['label'] for t in e['tests']]}")


if __name__ == "__main__":
    main()
