"""MCP server for elastocard (``pip install 'elastocard[mcp]'``; run ``elastocard-mcp``).

Tools: search_materials, get_card, fit_curves, export_card, check_stability.
The tool functions are plain Python (``elastocard.mcp_server.TOOLS``) so they are
testable without an MCP client; ``main()`` registers them with the MCP SDK
(``mcp`` 2.x ``MCPServer`` or 1.x ``FastMCP``) and serves over stdio.
"""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from . import __version__
from .export import FORMATS, SUPPORT, UnsupportedModel
from .export import export_card as _export
from .fit import TestCurve, fit, fit_and_select
from .models import MODELS, MODES, get_model
from .spread import mode_spread
from .stability import check_stability as _check

INSTRUCTIONS = (
    "elastocard makes material cards for rubber-like materials (rubber, silicone, TPU, foam, gel) for FE solvers: "
    "Abaqus, Ansys MAPDL, COMSOL, LS-DYNA, CalculiX, FEBio. Pick the flow from what the user has: "
    "(1) only a material name (e.g. 'Ecoflex 00-30', 'Dragon Skin', 'natural rubber') -> search_materials, then "
    "get_card(id, format); "
    "(2) their own stress-strain test data -> fit_curves (model='auto'), then export_card(model, params, format) "
    "with the returned model and params; "
    "(3) parameters from a paper or datasheet -> check_stability first, then export_card. "
    "Stress is nominal (force / undeformed area), negative in compression; stretch = 1 + engineering strain; "
    "units are those of the data (library: MPa). Always pass on to the user: the warnings, the Drucker-stable "
    "stretch ranges, the card header's 'format status' line, and for library data the citation and attribution."
)

MODEL_NAMES = sorted(MODELS)


def search_materials(query: str = "", material_class: Optional[str] = None,
                     min_grade: Optional[str] = None) -> List[Dict[str, Any]]:
    """Find a rubber, silicone, TPU, foam or gel in the open material library and see which ready-made cards exist.

    Use when the user names a material or a product ("Ecoflex 00-30", "Dragon Skin 30", "natural rubber",
    "TPU", "PU foam") or wants typical properties, and has NO test data of their own (with data: fit_curves).
    All words of ``query`` must match (case-insensitive); an empty query lists everything.
    ``material_class``: e.g. "silicone", "TPU", "foam", "hydrogel", "natural rubber".
    ``min_grade``: "A" (three deformation modes), "B" (one mode, replicates) or "C" (caveats).
    Examples: {"query": "ecoflex 00-30"}; {"query": "", "material_class": "foam"}.
    Returns per entry: id, name, class, grade, test modes, licence, recommended model, card status. Several labs
    can have the same product (their moduli differ by up to ~1.6x): show the options. Next: get_card(id, format).
    """
    from .library import search

    return search(query, material_class=material_class, min_grade=min_grade)


def get_card(material_id: str, format: str, model: Optional[str] = None, subset: Optional[str] = None,
             bulk_modulus: Optional[float] = None) -> Dict[str, Any]:
    """Get a ready-to-paste FE material card (Abaqus, Ansys, COMSOL, LS-DYNA, CalculiX, FEBio) for a library material.

    Use after search_materials, with the entry ``material_id`` and the user's solver as ``format``
    (abaqus, ansys, comsol, lsdyna, calculix, febio). ``model``: leave empty for the recommended fit, or name
    another fitted one. ``subset``: only for entries fitted separately per subset ("tension" / "compression");
    the error message lists them. ``bulk_modulus``: optional, in the card's stress unit (default 1000 x the
    initial shear modulus).
    Examples: {"material_id": "ecoflex-00-30-roels2025", "format": "abaqus"};
    {"material_id": "ecoflex-00-10-clemente2024", "format": "lsdyna", "subset": "compression"}.
    Returns the card text, fit errors, Drucker-stable ranges, warnings, caveats, citation and licence
    attribution (keep the attribution when the data are reused).
    """
    from .library import density_of as _density_of, get_card as _gc, load_entry, stretch_limit as _stretch_limit

    e = load_entry(material_id)
    kw = {"K": bulk_modulus} if bulk_modulus else {}
    try:
        text = _gc(material_id, format, model=model, subset=subset, **kw)
    except (ValueError, KeyError, UnsupportedModel) as ex:
        return {"error": str(ex), "card_status": (e.get("cards") or {}).get("status")}
    cards = e["cards"]
    block = cards if not subset else cards["subsets"][subset]
    used = model or block["recommended"]
    m = block["models"][used]
    return {
        "material_id": material_id, "format": format, "model": used, "card": text,
        "errors": m["errors"], "drucker_stable_ranges": m["drucker"], "warnings": m.get("warnings", []),
        "notes": cards.get("notes", []), "grade": e["grade"], "caveats": e.get("caveats", []),
        "citation": e["source"]["citation"], "attribution": e["source"]["licence"].get("attribution"),
        "licence": e["source"]["licence"]["spdx"],
        "density_g_cm3": _density_of(e)[0], "failure": _stretch_limit(e)[1],
    }


def fit_curves(curves: List[Dict[str, Any]], model: str = "auto", error: str = "absolute") -> Dict[str, Any]:
    """Fit a hyperelastic material model to the user's OWN stress-strain test data (uniaxial tension or compression, equibiaxial, pure shear).

    Use when the user has measured curves (a table, CSV or numbers) and needs model parameters or an FE card;
    follow with export_card(model, params, format). Without data, use search_materials instead.
    ``curves``: list of {"mode": "uniaxial" | "equibiaxial" | "pure_shear", "strain": [...] (engineering
    strain) or "stretch": [...], "stress": [...]}, optional "stress_measure": "nominal" (default) | "true"
    (converted with P = sigma / stretch), optional "stress_unit": "MPa" | "kPa" | ... (enables a plausibility
    check). Compression is "uniaxial" with negative strain and negative stress. Strain in percent must be
    divided by 100 first.
    ``model``: "auto" (default: fits all incompressible models and recommends the simplest stable one that
    matches the data, including the initial stiffness) or one of neo_hookean, mooney_rivlin2, mooney_rivlin3,
    mooney_rivlin5, yeoh, ogden1, ogden2, ogden3, arruda_boyce, gent; for compressible foams hyperfoam1-3.
    ``error``: "absolute" (relative to each curve's maximum; default) or "relative" (pointwise).
    Example: {"curves": [{"mode": "uniaxial", "strain": [0.1, 0.5, 1.0, 2.0],
    "stress": [0.05, 0.2, 0.36, 0.7], "stress_unit": "MPa"}]}.
    Returns params (Abaqus convention), per-curve errors, Drucker-stable ranges, warnings, the ranking and
    why other models were not recommended. With data from one mode only, "mode_spread" gives how far models that fit
    about equally well differ in the other modes, and the one extra test to do: tell the user. If no model is recommended, say so and do not export a card.
    """
    return _fit_curves_impl(curves, model, error)


def _with_spread(out: Dict[str, Any], spread) -> Dict[str, Any]:
    """Single-mode data: add the spread of comparable models, also as a warning."""
    if spread:
        out["mode_spread"] = spread.to_dict()
        out["warnings"] = list(out.get("warnings", [])) + ["; ".join(spread.lines())]
    return out


def _fit_curves_impl(curves, model="auto", error="absolute", candidates=None) -> Dict[str, Any]:
    cs = []
    for c in curves:
        extra = {k: c[k] for k in ("stress_measure", "stress_unit") if k in c}
        if "stretch" in c:
            cs.append(TestCurve(c["mode"], c["stretch"], c["stress"], c.get("label", ""), **extra))
        elif "strain" in c:
            cs.append(TestCurve.from_strain(c["mode"], c["strain"], c["stress"], c.get("label", ""), **extra))
        else:
            return {"error": "each curve needs 'stretch' or 'strain'"}
    if model != "auto":
        r = fit(cs, model, error=error)
        return _with_spread(r.to_dict(), mode_spread(cs, [r], error=error))
    sel = fit_and_select(cs, candidates or MODEL_NAMES, error=error)
    if not sel.results:
        return {"error": "no model could be fitted", "skipped": sel.skipped}
    if sel.recommended:
        out = next(r for r in sel.results if r.model == sel.recommended).to_dict()
        out["selection"] = sel.rule
    else:
        out = sel.results[0].to_dict()
        out["selection"] = ("NO model meets the rule (" + sel.rule + "); the lowest-error fit is returned for "
                            "inspection only - do not use it as a card without more data")
    out.update({k: v for k, v in sel.to_dict().items()
                if k in ("excluded", "skipped", "ranking", "recommended", "mu0_data")})
    out["warnings"] = list(out.get("warnings", [])) + sel.warnings
    return _with_spread(out, sel.mode_spread)


def export_card(model: str, params: Dict[str, float], format: str, bulk_modulus: Optional[float] = None,
                name: str = "RUBBER", units: str = "consistent units (stress unit of the input data)",
                prony_g: Optional[List[float]] = None, prony_tau: Optional[List[float]] = None,
                basis: str = "long_term") -> Dict[str, Any]:
    """Write an FE material card (Abaqus, Ansys, COMSOL, LS-DYNA, CalculiX, FEBio) from given hyperelastic model parameters.

    Use after fit_curves (pass its ``model`` and ``params``), or for parameters from a paper or datasheet (check
    them first with check_stability). ``params`` use the Abaqus/CalculiX convention; the card is converted to
    the target code and its header states the conversion, units, manual reference and verification status.
    ``format``: abaqus, ansys, comsol, lsdyna, calculix, febio. ``units``: e.g. "MPa, mm, s" (COMSOL unit tags
    follow it). Optional viscoelasticity: normalized Prony terms ``prony_g`` and ``prony_tau`` (g_inf = 1 - sum
    g); ``basis``: "long_term" or "instantaneous" (which response the hyperelastic params describe).
    Example: {"model": "ogden1", "params": {"mu1": 0.03, "alpha1": 2.5}, "format": "abaqus", "units": "MPa, mm, s"}.
    Returns the card text and the Drucker-stable ranges.
    """
    from .prony import PronyResult

    pr = None
    if prony_g:
        if not prony_tau or len(prony_tau) != len(prony_g):
            return {"error": "prony_g and prony_tau must have the same length"}
        pr = PronyResult(g=list(prony_g), tau=list(prony_tau), g_inf=1.0 - sum(prony_g), G0=1.0,
                         rms_rel=0.0, max_rel=0.0)
    m = get_model(model)
    p = _checked_params(model, params)
    if bulk_modulus is not None and not (isinstance(bulk_modulus, (int, float)) and 0 < bulk_modulus < 1e300):
        raise ValueError("bulk_modulus must be a positive number")
    st = _check(m, p).to_dict()["modes"]
    from .export import stability_notes

    try:
        text = _export(model, format, params, K=bulk_modulus, name=name, units=units, prony=pr, basis=basis,
                       notes=stability_notes(st))
    except (ValueError, UnsupportedModel) as ex:
        return {"error": str(ex), "supported_models": sorted(SUPPORT.get(format, []))}
    return {"format": format, "model": m.name, "card": text, "drucker_stable_ranges": st}


def check_stability(model: str, params: Dict[str, float], stretch_min: float = 0.1,
                    stretch_max: float = 10.0) -> Dict[str, Any]:
    """Check whether hyperelastic parameters are physically stable (Drucker) in tension, compression, biaxial and shear.

    Use before trusting a parameter set from a paper, a datasheet or another tool: an unstable Mooney-Rivlin or
    Ogden set makes FE runs fail far from the test data. ``params`` in the Abaqus convention; the answer lists
    ``parameter_names`` if they are wrong. Examples: {"model": "mooney_rivlin2", "params": {"C10": 0.3,
    "C01": -0.05}}; {"model": "ogden1", "params": {"mu1": 0.4, "alpha1": 2.0}, "stretch_max": 5}.
    Returns per mode (uniaxial, equibiaxial, pure_shear) the stable stretch interval around 1 and whether the
    whole range stretch_min..stretch_max is stable, plus the initial shear modulus.
    """
    m = get_model(model)
    p = _checked_params(model, params)
    lo, hi = STRETCH_LIMITS
    if not (lo <= stretch_min < 1.0 < stretch_max <= hi):
        raise ValueError(f"need {lo:g} <= stretch_min < 1 < stretch_max <= {hi:g} (got {stretch_min!r}, "
                         f"{stretch_max!r})")
    rep = _check(m, p, lam_min=stretch_min, lam_max=stretch_max)
    out = rep.to_dict()
    out["initial_shear_modulus"] = m.shear_modulus(p)
    out["parameter_names"] = m.params
    return out


TOOLS = [search_materials, get_card, fit_curves, export_card, check_stability]

STRETCH_LIMITS = (0.01, 100.0)


def _checked_params(model: str, params) -> list:
    """The parameter vector of ``model`` from ``params``, refusing missing, extra or non-finite values."""
    import math

    m = get_model(model)
    if not isinstance(params, dict):
        raise ValueError(f"params must be an object, e.g. {dict.fromkeys(m.params, 0.1)}")
    missing = [k for k in m.params if k not in params]
    extra = [k for k in params if k not in m.params]
    if missing or extra:
        raise ValueError(f"{m.name} needs exactly the parameters {m.params}"
                         + (f"; missing {missing}" if missing else "") + (f"; unknown {extra}" if extra else ""))
    out = []
    for k in m.params:
        v = params[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"parameter {k} must be a finite number (got {v!r})")
        out.append(float(v))
    return out

# human titles; every tool only reads the library or computes: read-only, not destructive, closed world
TITLES = {"search_materials": "Search material library", "get_card": "Get material card from library",
          "fit_curves": "Fit model to test data", "export_card": "Export material card",
          "check_stability": "Check material stability"}


def annotations(name: str):
    from mcp.types import ToolAnnotations

    return ToolAnnotations(title=TITLES[name], read_only_hint=True, destructive_hint=False, idempotent_hint=True,
                           open_world_hint=False)


def friendly(f):
    """Wrap a tool so that a user error comes back as {"error": message, ...} the client can read,
    instead of a bare 'Error executing tool'."""
    import functools
    import inspect

    @functools.wraps(f)
    def wrapper(*a, **kw):
        try:
            return f(*a, **kw)
        except Exception as ex:  # noqa: BLE001 - every failure is reported to the client
            msg = ex.args[0] if isinstance(ex, KeyError) and ex.args else str(ex)
            out = {"error": f"{type(ex).__name__}: {msg}"}
            if isinstance(ex, (KeyError, ValueError)) and "params" in kw and "model" in kw:
                try:
                    out["parameter_names"] = get_model(kw["model"]).params
                except KeyError:
                    out["models"] = MODEL_NAMES
            return out

    import typing

    hints = typing.get_type_hints(f)  # resolve the string annotations (from __future__ import annotations)
    sig = inspect.signature(f)
    params = [p.replace(annotation=hints.get(p.name, p.annotation)) for p in sig.parameters.values()]
    wrapper.__signature__ = sig.replace(parameters=params, return_annotation=Any)
    wrapper.__annotations__ = {**{k: v for k, v in hints.items() if k != "return"}, "return": Any}
    return wrapper


def _hosted_fit_curves(curves: List[Dict[str, Any]], model: str = "auto", error: str = "absolute") -> Dict[str, Any]:
    from .hosted import run_fit_limited

    return run_fit_limited(curves, model=model, error=error)


_hosted_fit_curves.__doc__ = fit_curves.__doc__ + (
    "    On the hosted server: at most 6 curves of 200 points and 10 s per fit; 'auto' tries neo_hookean, "
    "mooney_rivlin2, yeoh, ogden1-3 and arruda_boyce.")
_hosted_fit_curves.__name__ = "fit_curves"


def build_server(hosted: bool = False, wrap=None):
    """The MCP server with all tools. ``hosted``: fit_curves runs with the limits of elastocard.hosted.
    ``wrap(name, fn)``: optional wrapper per tool (the hosted server's usage counters)."""
    try:
        from mcp.server.mcpserver import MCPServer as Server  # mcp >= 2
    except ImportError:  # pragma: no cover - mcp 1.x
        from mcp.server.fastmcp import FastMCP as Server
    srv = Server(name="elastocard", instructions=INSTRUCTIONS)
    for f in TOOLS:
        name = f.__name__
        if hosted and f is fit_curves:
            f = _hosted_fit_curves
        f = friendly(f)
        srv.tool(name=name, title=TITLES[name], annotations=annotations(name))(wrap(name, f) if wrap else f)
    return srv


def parse_args(argv=None):
    import argparse

    ap = argparse.ArgumentParser(prog="elastocard-mcp", description="elastocard MCP server (stdio by default)")
    ap.add_argument("--http", action="store_true", help="serve streamable HTTP at /mcp (hosted mode, with limits)")
    ap.add_argument("--host", default="127.0.0.1",
                    help="address to bind with --http (default 127.0.0.1, this machine only; 0.0.0.0 in a container)")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 7860)))
    return ap.parse_args(argv)


def main(argv=None):  # pragma: no cover
    a = parse_args(argv)
    if a.http:
        from .hosted import serve

        serve(a.host, a.port)
    else:
        build_server().run("stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
