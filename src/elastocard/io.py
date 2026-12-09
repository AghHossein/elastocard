"""Reading test curves from CSV files."""
from __future__ import annotations

import csv
from pathlib import Path

import numpy as np

from .fit import TestCurve


def load_csv(path, mode: str, *, x: str = "stretch", stress_scale: float = 1.0, label: str = "") -> TestCurve:
    """Read a two-column CSV (header optional): x, nominal stress.

    x = "stretch" (lambda) or "strain" (engineering strain, lambda = 1 + strain).
    ``stress_scale`` multiplies the stress column (unit conversion).
    """
    rows = []
    with open(Path(path), newline="", encoding="utf-8") as f:
        for row in csv.reader(f):
            if not row or row[0].strip().startswith("#"):
                continue
            try:
                rows.append([float(row[0]), float(row[1])])
            except ValueError:
                continue  # header
    a = np.array(rows)
    if a.size == 0:
        raise ValueError(f"no numeric rows in {path}")
    xs, s = a[:, 0], a[:, 1] * stress_scale
    if x == "strain":
        xs = 1.0 + xs
    elif x != "stretch":
        raise ValueError("x must be 'stretch' or 'strain'")
    return TestCurve(mode, xs, s, label or Path(path).stem)
