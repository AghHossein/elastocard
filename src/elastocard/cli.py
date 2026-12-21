"""Command line: ``elastocard fit | export | check``."""
from __future__ import annotations

import argparse
import json
import sys

from .fit import fit, fit_and_select
from .io import load_csv
from .spread import mode_spread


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


def _print_spread(spread):
    if spread:
        first, *rest = spread.lines()
        print(f"\nWARNING: {first}")
        for line in rest:
            print(f"  {line}")


def main(argv=None):
    """Entry point: user errors end with a one-line message (exit code 2), not a traceback."""
    from .export import UnsupportedModel

    try:
        _main(argv)
    except (ValueError, KeyError, FileNotFoundError, UnsupportedModel, RuntimeError, json.JSONDecodeError) as ex:
        msg = ex.args[0] if isinstance(ex, KeyError) and ex.args else str(ex)
        print(f"elastocard: error: {msg}", file=sys.stderr)
        sys.exit(2)


def _main(argv=None):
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
    f.add_argument("--error", default="absolute", choices=["relative", "absolute"],
                   help="absolute (default): error relative to each curve's maximum; relative: pointwise")
    f.add_argument("--json", action="store_true")
    e = sub.add_parser("export", help="write a material card")
    e.add_argument("format", choices=["abaqus", "calculix", "ansys", "comsol", "lsdyna", "febio"])
    src = e.add_mutually_exclusive_group(required=True)
    src.add_argument("--entry", help="library entry id (uses its recommended model unless --model)")
    src.add_argument("--params", help="JSON dict of parameters (with --model)")
    e.add_argument("--model")
    e.add_argument("--subset")
    e.add_argument("--K", type=float, help="bulk modulus (default 1000 mu0)")
    e.add_argument("--units", default=None, help="e.g. 'MPa (stress), mm, s' (COMSOL unit tags follow it)")
    e.add_argument("--density", type=float, default=None, help="mass density for LS-DYNA RO")
    c = sub.add_parser("check", help="one-element CalculiX check of a card")
    c.add_argument("--entry")
    c.add_argument("--subset")
    c.add_argument("--model")
    c.add_argument("--params")
    c.add_argument("--json", action="store_true")
    ls = sub.add_parser("list", help="list the material library (ids for export/check --entry)")
    ls.add_argument("query", nargs="*", help="words that must all match, e.g. ecoflex 00-30")
    ls.add_argument("--class", dest="material_class", help="e.g. silicone, TPU, foam, hydrogel")
    ls.add_argument("--grade", help="minimum data grade: A, B or C")
    ls.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "list":
        from .library import search

        hits = search(" ".join(args.query), material_class=args.material_class, min_grade=args.grade)
        if args.json:
            print(json.dumps(hits, indent=2))
            return
        if not hits:
            raise ValueError("no library entry matches; run 'elastocard list' without arguments to see all")
        w = max(len(h["id"]) for h in hits)
        print(f"{'id':{w}s}  grade  class                 recommended card")
        for h in hits:
            sub = h.get("recommended_per_subset")
            rec = h["recommended_model"] or (", ".join(f"{k}: {v or 'none'}" for k, v in sub.items()) if sub else "none")
            print(f"{h['id']:{w}s}  {h['grade']:5s}  {h['material_class'][:20]:20s}  {rec}")
        print(f"\n{len(hits)} entries. Card: elastocard export abaqus --entry ID (formats: abaqus, ansys, comsol, "
              "lsdyna, calculix, febio)")
        return

    if args.cmd == "export":
        kw = {k: v for k, v in (("K", args.K), ("units", args.units), ("density", args.density)) if v is not None}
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
            block = cards if not args.subset else (cards.get("subsets") or {}).get(args.subset)
            if block is None:
                raise ValueError(f"entry '{args.entry}' has no subset '{args.subset}'")
            model = args.model or block.get("recommended")
            if not model:
                raise ValueError(f"entry '{args.entry}' has no recommended model ({cards.get('status')}); give "
                                 f"--model (fitted: {sorted(block.get('models') or {})})"
                                 + (f" or --subset ({sorted(cards['subsets'])})" if cards.get("subsets") else ""))
            if model not in (block.get("models") or {}):
                raise ValueError(f"model '{model}' not fitted for '{args.entry}'; fitted: {sorted(block['models'])}")
            params = block["models"][model]["params"]
        elif args.model and args.params:
            model, params = args.model, json.loads(args.params)
        else:
            raise ValueError("give --entry ID, or --model NAME with --params JSON")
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
            spread = mode_spread(curves, [res], error=args.error)
            if args.json:
                print(json.dumps([{**res.to_dict(), "mode_spread": spread.to_dict() if spread else None}], indent=2))
                return
            print(res.summary())
            _print_spread(spread)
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
        for w in sel.warnings:
            print(f"WARNING: {w}")
        _print_spread(sel.mode_spread)
        print(f"\nrule: {sel.rule}")
        print(f"RECOMMENDED: {sel.recommended}" if sel.recommended else
              "RECOMMENDED: none - no fit meets the rule; get more data or more test modes")


if __name__ == "__main__":  # pragma: no cover
    main()
