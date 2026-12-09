"""Scalar material properties for the library entries (schema block `properties` + `property_refs`).

Two kinds of source:
- dataset:   computed by us from the raw test files (stretch and nominal stress at break);
- datasheet: the maker's public technical data (typical values for the product, not for the tested batch).
Only facts (numbers, units, test standards) are recorded; no datasheet text is reproduced.
Values we were unsure of are left out.
"""
from __future__ import annotations

import glob
import json
import os

import numpy as np

PSI = 0.00689476  # MPa per psi
PLI = 0.175127    # kN/m per lbf/in
RETRIEVED = "2026-12-10"

# ---------------------------------------------------------------- maker datasheets
_SO = "Smooth-On product page, 'Data At-A-Glance' (no test standard printed on the page)"


def _smoothon(slug, title, sg, shore, scale, ts_psi, elong, tear_pli, m100_psi=None):
    ref = f"smoothon-{slug}"
    note = "typical value from the maker's product page; no test standard printed there"
    items = {
        "density": [{"value": sg, "unit": "g/cm3", "standard": None, "source": "datasheet", "ref": ref,
                     "note": "specific gravity as printed; " + note}],
        "shore_hardness": [{"value": shore, "scale": scale, "unit": f"Shore {scale}", "standard": None,
                            "source": "datasheet", "ref": ref, "note": note}],
        "tensile_strength": [{"value": round(ts_psi * PSI, 3), "unit": "MPa", "standard": None, "source": "datasheet",
                              "ref": ref, "note": f"{ts_psi} psi as printed; " + note}],
        "elongation_at_break": [{"value": elong, "unit": "%", "standard": None, "source": "datasheet", "ref": ref,
                                 "note": note}],
        "tear_strength": [{"value": round(tear_pli * PLI, 2), "unit": "kN/m", "standard": None, "source": "datasheet",
                           "ref": ref, "note": f"die B, {tear_pli} pli as printed; " + note}],
    }
    if m100_psi is not None:
        items["modulus_100"] = [{"value": round(m100_psi * PSI, 4), "unit": "MPa", "standard": None,
                                 "source": "datasheet", "ref": ref,
                                 "note": f"stress at 100 % elongation, {m100_psi} psi as printed; " + note}]
    refs = {ref: {"title": f"{title}, product page", "publisher": "Smooth-On, Inc.",
                  "url": f"https://www.smooth-on.com/products/{slug}/", "retrieved": RETRIEVED}}
    return items, refs


DATASHEETS = {
    "Ecoflex 00-10": _smoothon("ecoflex-00-10", "Ecoflex 00-10", 1.04, 10, "00", 120, 800, 22, 8),
    "Ecoflex 00-20": _smoothon("ecoflex-00-20", "Ecoflex 00-20", 1.07, 20, "00", 160, 845, 30, 8),
    "Ecoflex 00-30": _smoothon("ecoflex-00-30", "Ecoflex 00-30", 1.07, 30, "00", 200, 900, 38, 10),
    "Ecoflex 00-45": _smoothon("ecoflex-00-45-clear", "Ecoflex 00-45 Near Clear", 1.06, 45, "00", 315, 980, 50, 12),
    "Ecoflex 00-50": _smoothon("ecoflex-00-50", "Ecoflex 00-50", 1.07, 50, "00", 315, 980, 50, 12),
    "Dragon Skin 10": _smoothon("dragon-skin-10-medium", "Dragon Skin 10 Medium (same values printed for the Very "
                                "Fast, Fast and Slow versions)", 1.07, 10, "A", 475, 1000, 102, 22),
    "Dragon Skin 20": _smoothon("dragon-skin-20", "Dragon Skin 20", 1.08, 20, "A", 550, 620, 120, 49),
    "Dragon Skin 30": _smoothon("dragon-skin-30", "Dragon Skin 30", 1.08, 30, "A", 500, 364, 108, 86),
    "Mold Star 15": _smoothon("mold-star-15-slow", "Mold Star 15 Slow", 1.18, 15, "A", 400, 440, 88, 55),
    "Mold Star 30": _smoothon("mold-star-30", "Mold Star 30", 1.12, 30, "A", 420, 339, 88, 96),
    "Mold Max 14NV": _smoothon("mold-max-14nv", "Mold Max 14NV", 1.12, 14, "A", 490, 600, 87, 35),
    "Smooth-Sil 960": _smoothon("smooth-sil-960", "Smooth-Sil 960", 1.25, 60, "A", 650, 270, 110, 280),
    "Cheetah": (
        {"density": [{"value": 1.22, "unit": "g/cm3", "standard": "ASTM D792", "source": "datasheet",
                      "ref": "ninjatek-cheetah-tds", "note": "specific gravity"}],
         "shore_hardness": [{"value": 95, "scale": "A", "unit": "Shore A", "standard": "ASTM D2240",
                             "source": "datasheet", "ref": "ninjatek-cheetah-tds", "note": "solid block"}],
         "tensile_strength": [{"value": 39.0, "unit": "MPa", "standard": "ASTM D638 type IV", "source": "datasheet",
                               "ref": "ninjatek-cheetah-tds",
                               "note": "ultimate; printed specimens (100 % fill); 5650 psi as printed"}],
         "elongation_at_break": [{"value": 580, "unit": "%", "standard": "ASTM D638 type IV", "source": "datasheet",
                                  "ref": "ninjatek-cheetah-tds", "note": "printed specimens"}]},
        {"ninjatek-cheetah-tds": {"title": "Cheetah 3D printing filament, technical specifications (2016_04)",
                                  "publisher": "NinjaTek (Fenner Precision Polymers)",
                                  "url": "https://ninjatek.com/wp-content/uploads/Cheetah-TDS.pdf",
                                  "retrieved": RETRIEVED}}),
    "Filaflex 60A": (
        {"density": [{"value": 1.07, "unit": "g/cm3", "standard": "ISO 1183", "source": "datasheet",
                      "ref": "recreus-filaflex-60a-tds", "note": "1070 kg/m3 as printed"}],
         "shore_hardness": [{"value": 63, "scale": "A", "unit": "Shore A", "standard": "ISO 7619-1 (3 s)",
                             "source": "datasheet", "ref": "recreus-filaflex-60a-tds",
                             "note": "value in the TDS table; the product is sold as 60A"}],
         "tensile_strength": [{"value": 26.0, "unit": "MPa", "standard": "DIN 53504-S2", "source": "datasheet",
                               "ref": "recreus-filaflex-60a-tds"}],
         "elongation_at_break": [{"value": 950, "unit": "%", "standard": "DIN 53504-S2", "source": "datasheet",
                                  "ref": "recreus-filaflex-60a-tds"}],
         "modulus_100": [{"value": 2.5, "unit": "MPa", "standard": "DIN 53504-S2", "source": "datasheet",
                          "ref": "recreus-filaflex-60a-tds", "note": "stress at 100 % elongation"}],
         "tear_strength": [{"value": 40.0, "unit": "kN/m", "standard": "ISO 34-1", "source": "datasheet",
                            "ref": "recreus-filaflex-60a-tds", "note": "40 N/mm as printed"}]},
        {"recreus-filaflex-60a-tds": {"title": "Filaflex 60A technical data sheet (TDS 2025)",
                                      "publisher": "Recreus Industries",
                                      "url": "https://drive.google.com/drive/folders/1FxJYz7wXsoMDsXdjG4lEtX2ZN1MPQXGA",
                                      "note": "linked as 'Download TDS & MSDS' from "
                                              "https://recreus.com/en/products/filaflex-60a",
                                      "retrieved": RETRIEVED}}),
}

# entry id -> datasheet product (only unfilled, as-supplied materials)
PRODUCT = {
    "ecoflex-00-30-roels2025": "Ecoflex 00-30", "ecoflex-00-20-roels2025": "Ecoflex 00-20",
    "ecoflex-00-50-roels2025": "Ecoflex 00-50", "dragon-skin-20-roels2025": "Dragon Skin 20",
    "dragon-skin-30-roels2025": "Dragon Skin 30", "mold-star-30-roels2025": "Mold Star 30",
    "mold-max-14nv-roels2025": "Mold Max 14NV", "ninjatek-cheetah-roels2025": "Cheetah",
    "filaflex-60a-roels2025": "Filaflex 60A",
    "ecoflex-00-10-clemente2024": "Ecoflex 00-10", "ecoflex-00-20-clemente2024": "Ecoflex 00-20",
    "ecoflex-00-30-clemente2024": "Ecoflex 00-30", "ecoflex-00-45-clemente2024": "Ecoflex 00-45",
    "ecoflex-00-50-clemente2024": "Ecoflex 00-50", "dragon-skin-10-clemente2024": "Dragon Skin 10",
    "dragon-skin-20-clemente2024": "Dragon Skin 20", "dragon-skin-30-clemente2024": "Dragon Skin 30",
    "ecoflex-00-30-bernat2026": "Ecoflex 00-30", "ecoflex-00-50-bernat2026": "Ecoflex 00-50",
    "dragon-skin-10m-bernat2026": "Dragon Skin 10", "dragon-skin-30-bernat2026": "Dragon Skin 30",
    "mold-star-15-bernat2026": "Mold Star 15", "mold-star-30-bernat2026": "Mold Star 30",
    "smooth-sil-960-bernat2026": "Smooth-Sil 960",
}

# densities stated in the dataset documentation (supplier values quoted there)
DATASET_DENSITY = {
    "vinyl-nitrile-foam-vn600-nist2022": (0.105, "midpoint of the supplier range 0.09-0.12 g/cm3 quoted in the NIST "
                                                 "dataset notes (VN01_notes)"),
    "pu-foam-ppi10-ruf2023": (0.025, "midpoint of the supplier net density 23-27 kg/m3 quoted in the dataset "
                                     "description"),
}

# ---------------------------------------------------------------- break values from the raw test files
TRAVEL_LIMIT = 6.30  # Roels: records ending at >= 630 % strain reached the machine travel limit without breaking


def _stats(vals):
    v = np.asarray(vals, float)
    return float(v.mean()), (float(v.std(ddof=1)) if len(v) > 1 else 0.0), float(v.min())


def _break_items(points, standard, note, runouts=0, n_total=None):
    lam, P = zip(*points)
    ml, sl, nl = _stats(lam)
    mp, sp, npm = _stats(P)
    extra = note
    if runouts:
        extra += (f" {runouts} of {n_total} specimens reached the machine travel limit without breaking and are "
                  "excluded, so the mean underestimates the true break stretch.")
    return {
        "stretch_at_break": [{"value": round(ml, 3), "std": round(sl, 3), "min": round(nl, 3), "n": len(lam),
                              "unit": "-", "standard": standard, "source": "dataset", "note": extra}],
        "stress_at_break": [{"value": round(mp, 4), "std": round(sp, 4), "min": round(npm, 4), "n": len(P),
                             "unit": "MPa", "measure": "nominal", "standard": standard, "source": "dataset",
                             "note": extra}],
    }


ROELS_PREFIX = {"ecoflex-00-30-roels2025": "Ecoflex 00-30", "dragon-skin-30-roels2025": "Dragon Skin 30",
                "mold-star-30-roels2025": "Mold Star 30", "mold-max-14nv-roels2025": "Mold Max 14NV",
                "filaflex-60a-roels2025": "Filaflex 60A", "ninjatek-cheetah-roels2025": "Cheetah",
                "ecoflex-00-20-roels2025": "Ecoflex 00-20", "ecoflex-00-50-roels2025": "Ecoflex 00-50",
                "dragon-skin-20-roels2025": "Dragon Skin 20"}


def roels_break(raw, prefix):
    key = prefix.replace(" ", "").lower()
    pts, runouts, n = [], 0, 0
    for f in sorted(glob.glob(os.path.join(raw, "roels2025", "tension", "*", "*.csv"))):
        if os.path.basename(f).split(" - ")[0].replace(" ", "").lower() != key:
            continue
        a = np.genfromtxt(f, delimiter=",", skip_header=1)
        a = a[np.all(np.isfinite(a), axis=1)]
        n += 1
        e_end, s_end = a[-1, 0] / 100.0, a[-1, 1] - a[0, 1]
        if e_end >= TRAVEL_LIMIT:
            runouts += 1
            continue
        pts.append((1.0 + e_end, s_end))
    if not pts:
        return {"stretch_at_break": [{"value": round(1 + TRAVEL_LIMIT, 2), "lower_bound": True, "n": n, "unit": "-",
                                      "source": "dataset", "standard": "see paper",
                                      "note": "no specimen broke before the machine travel limit (~640 % strain); "
                                              "the value is a lower bound"}]}
    return _break_items(pts, "see paper (dumb-bell, tension to failure)",
                        "Last recorded point of each specimen file (the records end at failure); nominal stress "
                        "with the first-reading offset removed.", runouts, n)


BERNAT = {"ecoflex-00-30-bernat2026": ("Ecoflex 00-30", "pure", "0"),
          "ecoflex-00-50-bernat2026": ("Ecoflex 00-50", "pure", "0"),
          "dragon-skin-10m-bernat2026": ("Dragon Skin 10M", "pure", "0"),
          "dragon-skin-30-bernat2026": ("Dragon Skin 30", "pure", "0"),
          "mold-star-15-bernat2026": ("Mold Star 15", "pure", "0"),
          "mold-star-30-bernat2026": ("Mold Star 30", "pure", "0"),
          "smooth-sil-960-bernat2026": ("Smooth Sil 960", "pure", "0"),
          "ecoflex-00-30-cip30-bernat2026": ("Ecoflex 00-30", "CIP", "30"),
          "ecoflex-00-30-cip70-bernat2026": ("Ecoflex 00-30", "CIP", "70")}


def bernat_break(raw, folder, filler, content):
    pts = []
    for f in sorted(glob.glob(os.path.join(raw, "bernat2026", "x", "mechanical", folder,
                                           f"{folder}#{filler}#{content}#try_*.json"))):
        d = json.load(open(f, encoding="utf-8"))
        e = np.asarray(d["StrainEngineering"], float)
        s = np.asarray(d["StressTrue"], float)
        pts.append((1.0 + e[-1], (s[-1] - s[0]) / (1.0 + e[-1])))
    return _break_items(pts, "see dataset/paper (under review)",
                        "Last recorded point of each specimen file (the records end at failure); true stress "
                        "converted to nominal (incompressible), first-reading offset removed.")


# ---------------------------------------------------------------- assemble
def properties_for(entry_id, raw):
    props, refs = {}, {}

    def add(items):
        for k, v in items.items():
            props.setdefault(k, []).extend(v)

    if entry_id in DATASET_DENSITY:
        v, note = DATASET_DENSITY[entry_id]
        add({"density": [{"value": v, "unit": "g/cm3", "standard": None, "source": "dataset", "note": note}]})
    if entry_id in ROELS_PREFIX:
        add(roels_break(raw, ROELS_PREFIX[entry_id]))
    if entry_id in BERNAT:
        add(bernat_break(raw, *BERNAT[entry_id]))
    if entry_id in PRODUCT:
        items, r = DATASHEETS[PRODUCT[entry_id]]
        add({k: [dict(x) for x in v] for k, v in items.items()})
        refs.update(r)
    order = ["density", "shore_hardness", "stretch_at_break", "stress_at_break", "tensile_strength",
             "elongation_at_break", "modulus_100", "tear_strength"]
    props = {k: props[k] for k in order if k in props}
    return props, refs


CAVEAT = ("Datasheet values in 'properties' (source: datasheet) are the maker's typical values for the product, not "
          "measurements on the tested batch; break values from the test data (source: dataset) can differ from them "
          "because of specimen shape, rate and cure.")
