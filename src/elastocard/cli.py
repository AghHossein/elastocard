"""Command line: ``elastocard fit | export | check``."""
from __future__ import annotations

import argparse
import json
import sys

from .fit import fit, fit_and_select
from .io import load_csv


def _curves(args):
    out = []
    for spec in args.data:
        # MODE:path.csv
        if ":" not in spec or spec.split(":", 1)[0] not in ("uniaxial", "equibiaxial", "pure_shear"):
            sys.exit(f"data must be MODE:file.csv with MODE in uniaxial/equibiaxial/pure_shear, got {spec}")
        mode, path = spec.split(":", 1)
        out.append(load_csv(path, mode, x=args.x, stress_scale=args.stress_scale,
                            stress_measure=args.stress, stress_unit=args.stress_unit))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="elastocard")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit", help="fit a hyperelastic model to test curves")
    f.add_argument("data", nargs="+", help="MODE:file.csv (columns: stretch or strain, nominal stress)")
    f.add_argument("-m", "--model", default="all", help="model name or 'all'")
    f.add_argument("--x", default=None, choices=["stretch", "strain", "percent_strain"],
                   help="first column (default: from the CSV header, else stretch)")
    f.add_argument("--stress", default=None, choices=["nominal", "true"],
                   help="stress measure (default: from the header, else nominal); true -> P = sigma/lambda")
    f.add_argument("--stress-unit", default=None, help="e.g. MPa, kPa: enables the modulus plausibility check")
    f.add_argument("--stress-scale", type=float, default=1.0)
    f.add_argument("--error", default="relative", choices=["relative", "absolute"])
    f.add_argument("--json", action="store_true")
    e = sub.add_parser("export", help="write a material card")
    e.add_argument("format", choices=["abaqus", "calculix", "ansys", "comsol", "lsdyna", "febio"])
    src = e.add_mutually_exclusive_group(required=True)
    src.add_argument("--entry", help="library entry id (uses its recommended model unless --model)")
    src.add_argument("--params", help="JSON dict of parameters (with --model)")
    e.add_argument("--model")
    e.add_argument("--subset")
    e.add_argument("--K", type=float, help="bulk modulus (default 1000 mu0)")
    e.add_argument("--units", default=None)
    c = sub.add_parser("check", help="one-element CalculiX check of a card")
    c.add_argument("--entry")
    c.add_argument("--model")
    c.add_argument("--params")
    c.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "export":
        kw = {k: v for k, v in (("K", args.K), ("units", args.units)) if v is not None}
        if args.entry:
            from .library import get_card

            print(get_card(args.entry, args.format, model=args.model, subset=args.subset, **kw), end="")
        else:
            from .export import export_card

            if not args.model:
                sys.exit("--model is required with --params")
            print(export_card(args.model, args.format, json.loads(args.params), **kw), end="")
        return
    if args.cmd == "check":
        from .check import check_card

        if args.entry:
            from .library import load_entry

            cards = load_entry(args.entry)["cards"]
            model = args.model or cards["recommended"]
            params = cards["models"][model]["params"]
        else:
            model, params = args.model, json.loads(args.params)
        res = check_card(model, params)
        if args.json:
            print(json.dumps([r.to_dict() for r in res], indent=2))
        else:
            for r in res:
                print(f"{r.mode:12s} to stretch {r.stretch[-1]:5.3g}: max rel err {r.rel_err:.2e}  "
                      f"{'PASS' if r.passed else 'FAIL'}")
        sys.exit(0 if all(r.passed for r in res) else 1)

    if args.cmd == "fit":
        curves = _curves(args)
        if args.model != "all":
            res = fit(curves, args.model, error=args.error)
            print(json.dumps([res.to_dict()], indent=2) if args.json else res.summary())
            return
        sel = fit_and_select(curves, error=args.error)
        if args.json:
            print(json.dumps({"selection": sel.to_dict(), "fits": [r.to_dict() for r in sel.results]}, indent=2))
            return
        print("\n\n".join(r.summary() for r in sel.results))
        print()
        for m, why in sel.skipped.items():
            print(f"skipped {m}: {why}")
        for m, why in sel.excluded.items():
            print(f"not recommended {m}: {why}")
        print(f"\nrule: {sel.rule}")
        print(f"RECOMMENDED: {sel.recommended}" if sel.recommended else
              "RECOMMENDED: none - no fit meets the rule; get more data or more test modes")


if __name__ == "__main__":  # pragma: no cover
    main()
