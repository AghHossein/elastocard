"""Worked example 1: from a CSV of test data to Abaqus and Ansys material cards.

Scenario: your lab tested a silicone (here: Dragon Skin 30, mean curves from Roels et al. 2025) in uniaxial
tension and compression. You have one CSV per test: engineering strain, nominal stress in MPa. You want a
hyperelastic card for Abaqus and for Ansys MAPDL that
  1. fits both branches,
  2. is Drucker-stable in every homogeneous mode the FE model may reach (not only the tested one), and
  3. has the parameters in each solver's own convention (Abaqus and Ansys define Mooney-Rivlin, Yeoh and
     Ogden coefficients differently; elastocard converts).

Run from the repository root:
    python examples/csv_to_abaqus_ansys.py            # writes examples/out/*.inp and *.mac
    python examples/csv_to_abaqus_ansys.py --check    # also runs a one-element CalculiX check (needs ccx)

The same steps on the command line:
    elastocard fit uniaxial:examples/data/dragon_skin_30_tension.csv \
                   uniaxial:examples/data/dragon_skin_30_compression.csv -m all
"""
from __future__ import annotations

import argparse
from pathlib import Path

import elastocard as ec
from elastocard.io import load_csv

HERE = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true", help="verify the card with a one-element CalculiX run")
    a = ap.parse_args()

    # 1. Read the test data. x="strain": the first column is engineering strain (stretch = 1 + strain).
    #    Compression is the uniaxial mode with stretch < 1 and negative stress.
    tension = load_csv(HERE / "data/dragon_skin_30_tension.csv", "uniaxial", x="strain", label="tension")
    compression = load_csv(HERE / "data/dragon_skin_30_compression.csv", "uniaxial", x="strain",
                           label="compression")
    curves = [tension, compression]

    # 2. Fit candidate models. error="absolute" measures misfit relative to each curve's maximum stress, which
    #    is robust to the noisy small-strain points of real tests.
    candidates = ["neo_hookean", "mooney_rivlin2", "yeoh", "ogden1", "ogden2", "arruda_boyce", "gent"]
    results = ec.fit_all(curves, candidates, error="absolute")
    print("Ranking (rms error over both curves; 'stable' = Drucker-stable in uniaxial, equibiaxial and pure "
          "shear for 0.1 <= stretch <= 10):")
    for r in results:
        rms = max(e.rms_rel for e in r.errors)
        print(f"  {r.model:15s} worst-curve rms {100 * rms:5.2f} %   stable: {r.stability.stable}")

    # 3. Choose: the best fit that is stable everywhere. A fit that is unstable in a mode you did not test
    #    (e.g. equibiaxial) can make an FE run diverge or give a spurious instability.
    stable = [r for r in results if r.stability.stable]
    best = stable[0] if stable else results[0]
    print("\nChosen card:\n" + best.summary())

    # 4. Export. The header of each card records the source data, units, the parameter convention and the
    #    stable stretch ranges, so the card documents itself.
    out = HERE / "out"
    out.mkdir(exist_ok=True)
    for fmt, ext in (("abaqus", "inp"), ("ansys", "mac")):
        text = ec.export_card(best, fmt, name="DRAGONSKIN30", units="MPa (mm, N, s)")
        p = out / f"dragon_skin_30_{best.model}.{ext}"
        p.write_text(text, encoding="utf-8")
        print(f"\n--- {p.relative_to(HERE.parent)} ---\n{text}")

    # 5. Optional: check that a solver reading the card reproduces the model (one 8-node element in
    #    uniaxial, equibiaxial and pure-shear tension and compression; CalculiX reads the Abaqus convention).
    if a.check:
        from elastocard import check
        if check.find_ccx() is None:
            print("\nCalculiX (ccx) not found on PATH: check skipped.")
            return
        print("\nOne-element CalculiX check (max error vs the model along each load path):")
        for r in check.check_card(best.model, best.params):
            lam = f"{r.stretch[0]:.3g}..{r.stretch[-1]:.3g}"
            print(f"  {r.mode:12s} stretch {lam:14s} max rel err {100 * r.rel_err:.3f} %  "
                  f"{'PASS' if r.passed else 'FAIL'}")


if __name__ == "__main__":
    main()
