"""Command line: ``elastocard fit``, ``elastocard export``, ``elastocard check``."""
from __future__ import annotations

import argparse
import json
import sys

from .fit import fit, fit_all
from .io import load_csv


def _curves(args):
    out = []
    for spec in args.data:
        # MODE:path.csv
        if ":" not in spec or spec.split(":", 1)[0] not in ("uniaxial", "equibiaxial", "pure_shear"):
            sys.exit(f"data must be MODE:file.csv with MODE in uniaxial/equibiaxial/pure_shear, got {spec}")
        mode, path = spec.split(":", 1)
        out.append(load_csv(path, mode, x=args.x, stress_scale=args.stress_scale))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="elastocard")
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fit", help="fit a hyperelastic model to test curves")
    f.add_argument("data", nargs="+", help="MODE:file.csv (columns: stretch or strain, nominal stress)")
    f.add_argument("-m", "--model", default="all", help="model name or 'all'")
    f.add_argument("--x", default="stretch", choices=["stretch", "strain"])
    f.add_argument("--stress-scale", type=float, default=1.0)
    f.add_argument("--error", default="relative", choices=["relative", "absolute"])
    f.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    if args.cmd == "fit":
        curves = _curves(args)
        res = fit_all(curves, error=args.error) if args.model == "all" else [fit(curves, args.model, error=args.error)]
        if args.json:
            print(json.dumps([r.to_dict() for r in res], indent=2))
        else:
            print("\n\n".join(r.summary() for r in res))


if __name__ == "__main__":  # pragma: no cover
    main()
