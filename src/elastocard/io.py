"""Reading test curves from CSV files.

The reader is strict on purpose: a wrong column, delimiter or strain definition gives a
silently wrong card, so anything ambiguous is an error with a hint.

* Delimiter: comma, semicolon, tab or whitespace (sniffed). With semicolon, tab or
  whitespace delimiters a decimal comma (``1,5``) is accepted.
* Exactly two numeric columns: x (stretch or strain) and stress.
* An optional header row decides what the columns are, unless ``x`` / ``stress_measure``
  are given: ``strain`` / ``stretch`` / ``lambda`` in the first column name, ``%`` for percent
  strain; ``true`` / ``cauchy`` or ``nominal`` / ``engineering`` in the second; a unit in
  brackets or parentheses, e.g. ``stress (MPa)``.
* Comment lines start with ``#``. Any other non-numeric row after the header is an error.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np

from .fit import TestCurve

_UNIT = re.compile(r"(?:^|[\[(_\s/])(GPa|MPa|kPa|Pa|psi|ksi)(?:$|[\])_\s])", re.I)


def _split(line: str, delim: Optional[str]) -> List[str]:
    if delim is None:
        return line.split()
    return [f.strip() for f in line.split(delim)]


def _sniff(lines: List[str]) -> Optional[str]:
    tail = lines[-min(5, len(lines)):]
    for d in (";", "\t", ","):
        if all(d in l for l in tail):
            return d
    return None  # whitespace


def _num(s: str, decimal_comma: bool) -> float:
    s = s.strip()
    if decimal_comma:
        s = s.replace(",", ".")
    return float(s)


def read_columns(path) -> Tuple[np.ndarray, np.ndarray, Optional[List[str]]]:
    """Two numeric columns and the header fields (None if there is no header)."""
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = [(i + 1, l.strip()) for i, l in enumerate(text.splitlines())]
    lines = [(i, l) for i, l in lines if l and not l.startswith("#")]
    if not lines:
        raise ValueError(f"{path}: no data rows")
    delim = _sniff([l for _, l in lines])
    decimal_comma = delim in (";", "\t", None) and any("," in l for _, l in lines[1:])
    header, xs, ys = None, [], []
    for k, (i, l) in enumerate(lines):
        f = _split(l, delim)
        try:
            vals = [_num(v, decimal_comma) for v in f if v != ""]
        except ValueError:
            if k == 0:
                header = f
                continue
            raise ValueError(f"{path}, line {i}: non-numeric row {l!r} (only the first row may be a header)")
        if len(vals) != 2:
            hint = ""
            if delim == "," and len(vals) == 4:
                hint = " - decimal commas with a comma delimiter? Use ';' as the delimiter"
            elif len(vals) == 1:
                hint = " - one column only, or an unrecognised delimiter (use comma, semicolon or tab)"
            raise ValueError(f"{path}, line {i}: expected 2 numeric columns (x, stress), found {len(vals)}{hint}")
        xs.append(vals[0])
        ys.append(vals[1])
    if not xs:
        raise ValueError(f"{path}: no numeric rows")
    return np.array(xs), np.array(ys), header


def load_csv(path, mode: str, *, x: Optional[str] = None, stress_scale: float = 1.0, label: str = "",
             stress_measure: Optional[str] = None, stress_unit: Optional[str] = None) -> TestCurve:
    """Read a two-column CSV: x (stretch or engineering strain), stress (nominal unless stated).

    ``x``: "stretch", "strain" or "percent_strain"; default from the header, else "stretch".
    ``stress_scale`` multiplies the stress column (unit conversion). See the module docstring.
    """
    xs, s, header = read_columns(path)
    hx = header[0].lower() if header else ""
    hs = " ".join(header[1:]).lower() if header else ""
    from_header = None
    if "strain" in hx:
        from_header = "percent_strain" if ("%" in hx or "percent" in hx) else "strain"
    elif "stretch" in hx or "lambda" in hx:
        from_header = "stretch"
    guessed = x is None and from_header is None
    if guessed and np.min(xs) < 1.0 < np.max(xs) and np.all(s >= 0):
        raise ValueError(f"{path}: no header and the first column runs from {np.min(xs):g} to {np.max(xs):g} with "
                         "positive stress throughout: this looks like strain, not stretch. Give x='strain' "
                         "(CLI: --x strain) or a 'strain' / 'stretch' header")
    if x is None:
        x = from_header or "stretch"
    elif x == "strain" and from_header == "percent_strain":
        x = "percent_strain"
    elif from_header and from_header != x:
        raise ValueError(f"{path}: header says the first column is {from_header!r} but x={x!r} was given")
    measure_h = "true" if ("true" in hs or "cauchy" in hs) else "nominal" if (
        "nominal" in hs or "engineering" in hs) else None
    if stress_measure is None:
        stress_measure = measure_h or "nominal"
    elif measure_h and measure_h != stress_measure:
        raise ValueError(f"{path}: header says {measure_h} stress but stress_measure={stress_measure!r}")
    if stress_unit is None and header:
        m = _UNIT.search(" ".join(header[1:]))
        if m:
            stress_unit = m.group(1)
    if x == "strain":
        xs = 1.0 + xs
    elif x == "percent_strain":
        xs = 1.0 + xs / 100.0
    elif x != "stretch":
        raise ValueError("x must be 'stretch', 'strain' or 'percent_strain'")
    elif from_header is None and np.min(xs) < 0.05:
        raise ValueError(f"{path}: first column reaches {np.min(xs):g}: this looks like strain, not stretch. "
                         "Give x='strain' (CLI: --x strain) or a 'strain' header")
    return TestCurve(mode, xs, s * stress_scale, label or Path(path).stem, stress_measure=stress_measure,
                     stress_unit=stress_unit if stress_scale == 1.0 else None)
