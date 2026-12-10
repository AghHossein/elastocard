"""Material library: one YAML file per material (schema elastocard-library/0.1).

Requires PyYAML (``pip install elastocard[library]``). The library folder is
``$ELASTOCARD_LIBRARY`` if set, else the ``library`` folder next to the package
source (development install).
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from .fit import TestCurve


def _yaml():
    try:
        import yaml
    except ImportError as e:  # pragma: no cover
        raise ImportError("the material library needs PyYAML: pip install 'elastocard[library]'") from e
    return yaml


def library_dir() -> Path:
    env = os.environ.get("ELASTOCARD_LIBRARY")
    if env:
        return Path(env)
    here = Path(__file__).resolve().parent
    cands = [here / "library_data",  # installed package data (wheel / non-editable install)
             here.parents[1] / "library"]  # source checkout (editable install)
    for cand in cands:
        if cand.is_dir() and any(cand.glob("*.yaml")):
            return cand
    raise FileNotFoundError("material library not found (reinstall elastocard, or set ELASTOCARD_LIBRARY to a "
                            "folder of library YAML files)")


@lru_cache(maxsize=None)
def _load(path: str) -> dict:
    return _yaml().safe_load(Path(path).read_text(encoding="utf-8"))


def list_entries() -> List[str]:
    return sorted(p.stem for p in library_dir().glob("*.yaml"))


def load_entry(entry_id: str) -> dict:
    p = library_dir() / f"{entry_id}.yaml"
    if not p.exists():
        raise KeyError(f"no library entry '{entry_id}'. Available: {list_entries()}")
    return _load(str(p))


def curves(entry: dict | str, label_filter: Optional[str] = None) -> List[TestCurve]:
    """Test curves of an entry as :class:`TestCurve` (stress in the entry's unit, MPa)."""
    e = load_entry(entry) if isinstance(entry, str) else entry
    out = []
    for t in e["tests"]:
        if label_filter and label_filter.lower() not in t["label"].lower():
            continue
        out.append(TestCurve(t["mode"], t["stretch"], t["stress"], t["label"]))
    return out


def summary(entry: dict) -> Dict:
    cards = entry.get("cards") or {}
    return {
        "id": entry["id"],
        "name": entry["name"],
        "material_class": entry["material_class"],
        "grade": entry["grade"],
        "modes": sorted({t["mode"] for t in entry["tests"]}),
        "compressible": entry.get("compressible", False),
        "licence": entry["source"]["licence"]["spdx"],
        "recommended_model": cards.get("recommended"),
        "card_status": cards.get("status", "fitted" if cards.get("models") else "not fitted"),
        "description": entry.get("description", ""),
    }


def search(query: str = "", material_class: Optional[str] = None, min_grade: Optional[str] = None) -> List[Dict]:
    """Case-insensitive search over id, name, class, description and conditions.

    Grades: A (three modes) > B (one mode, replicates) > C (caveats).
    """
    words = [w for w in query.lower().split() if w]
    out = []
    for eid in list_entries():
        e = load_entry(eid)
        hay = " ".join(str(x) for x in (e["id"], e["name"], e["material_class"], e.get("description", ""),
                                         e.get("conditions", ""))).lower()
        if words and not all(w in hay for w in words):
            continue
        if material_class and material_class.lower() not in e["material_class"].lower():
            continue
        if min_grade and e["grade"] > min_grade.upper():
            continue
        out.append(summary(e))
    return out


def get_card(entry_id: str, fmt: str, model: Optional[str] = None, subset: Optional[str] = None, **kw) -> str:
    """Material card for a library entry, from its stored fit (``model`` defaults to the recommended one)."""
    from .export import export_card
    from .prony import PronyResult

    e = load_entry(entry_id)
    cards = e.get("cards") or {}
    block = cards
    if subset:
        block = (cards.get("subsets") or {}).get(subset)
        if block is None:
            raise KeyError(f"entry '{entry_id}' has no subset '{subset}'")
    if not block.get("models"):
        raise ValueError(f"entry '{entry_id}' has no fitted card: {cards.get('status', 'not fitted')}")
    model = model or block.get("recommended")
    if model is None:
        raise ValueError(f"entry '{entry_id}' has no recommended model{' for this subset' if subset else ''}: "
                         f"{cards.get('status', '')}. Pick one of {sorted(block['models'])}")
    if model not in block["models"]:
        raise KeyError(f"model '{model}' not fitted for '{entry_id}'. Fitted: {sorted(block['models'])}")
    pr = cards.get("prony")
    if pr is not None and "prony" not in kw:
        kw["prony"] = PronyResult(g=pr["g"], tau=pr["tau"], g_inf=pr["g_inf"], G0=pr.get("G0", 1.0),
                                  rms_rel=pr.get("rms_rel", 0.0), max_rel=pr.get("max_rel", 0.0))
        kw.setdefault("basis", pr.get("basis", "long_term"))
    if "notes" not in kw and block["models"][model].get("drucker"):
        from .export import stability_notes

        kw["notes"] = stability_notes(block["models"][model]["drucker"])
        if model != block.get("recommended"):
            why = block["models"][model].get("not_recommended")
            kw["notes"].insert(0, f"alternative card (recommended for this entry: {block.get('recommended')})"
                               + (f"; not recommended because: {why}" if why else ""))
        from .export import warning_notes

        kw["notes"] += warning_notes(block["models"][model].get("warnings"))
    kw.setdefault("units", "MPa (stress), mm or any consistent length, s")
    kw.setdefault("name", entry_id.upper().replace("-", "_")[:40])
    return export_card(model, fmt, block["models"][model]["params"], **kw)
