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
}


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
    return base(id_, f"{name} (Roels et al. 2025)", cls, desc,
                "B", "Uniaxial tension and compression with replicates; no biaxial or shear data.",
                ROELS_SOURCE, conditions, tests, processing, caveats)


# ----------------------------------------------------------------------------- 3 Clemente & Lippi 2024
def clemente_ecoflex0010(raw):
    w = read_xlsx(Path(raw, "clemente2024/x/Stress-strain.xlsx"))
    a = np.array([r[:2] for r in w["Ecoflex 00-10 avg"][1:] if r and r[0] is not None], float)
    e, s = a[:, 0], a[:, 1] / 1e6  # Pa -> MPa
    comp, ten = a[e <= 0], a[e >= 0]
    ct = np.array(sorted(comp.tolist()))
    gt = strain_grid(ten[:, 0].max(), 30)
    st = np.interp(gt, ten[:, 0], ten[:, 1] / 1e6)
    st[0] = 0.0
    gc = np.linspace(ct[0, 0], 0, 13)[:-1]
    sc = np.interp(gc, ct[:, 0], ct[:, 1] / 1e6)
    tests = [test("uniaxial", "Ecoflex 00-10 uniaxial tension (average of 3)", gt, st, n=3,
                  note="Average curve as published (sheet 'Ecoflex 00-10 avg'); scatter not given."),
             test("uniaxial", "Ecoflex 00-10 uniaxial compression (average of 5)", gc, sc, n=5,
                  note="Compression branch (stretch < 1). ASTM D575 cylinders; platen friction can stiffen.")]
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
    conditions = {"material": "Ecoflex 00-10 (Smooth-On), platinum-cure silicone", "temperature_C": None,
                  "rate": "see dataset description", "machine": "Instron 5965, 1 kN load cell",
                  "specimen": "ISO 37 dumb-bell type 2 (tension); ASTM D575 cylinder (compression)"}
    return base("ecoflex-00-10-clemente2024", "Ecoflex 00-10 (Clemente & Lippi 2024)", "silicone",
                "Extra-soft platinum-cure silicone (Smooth-On), one of the softest common casting silicones.",
                "C", "Single averaged uniaxial curve without scatter; tension strain range looks inflated (see caveats).",
                source, conditions, tests,
                ["Used the published average sheet 'Ecoflex 00-10 avg' (strain m/m, stress Pa), split into "
                 "compression (strain < 0) and tension (strain >= 0).",
                 "Tension re-sampled on a 35-point strain grid (dense below 5 %), compression on 12 points; "
                 "stress converted Pa -> MPa; stress at zero strain set to 0."],
                ["Tension strains reach about 1500 %, roughly twice the elongation usually quoted for this grade. "
                 "Strain was probably computed from crosshead travel over a nominal gauge length (grip "
                 "slip and shoulder deformation inflate it). Treat the large-strain branch with care; the "
                 "small-strain modulus is the more reliable part.",
                 "Stress measure assumed nominal (engineering).",
                 "Uniaxial only: check multi-mode stability of any fit."])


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


# ----------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[1]))
    a = ap.parse_args()
    entries = [treloar(a.raw)] + [roels(a.raw, k) for k in ROELS] + [clemente_ecoflex0010(a.raw),
                                                                     ruf_foam(a.raw), schelkow_pva(a.raw)]
    for e in entries:
        p = dump(e, a.out)
        print(f"{p}  grade {e['grade']}  tests {[t['label'] for t in e['tests']]}")


if __name__ == "__main__":
    main()
