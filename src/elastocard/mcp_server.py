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
from .stability import check_stability as _check

INSTRUCTIONS = (
    "elastocard fits hyperelastic material models (rubber, silicone, TPU, gels) to test data and writes material "
    "cards for FE solvers (Abaqus, Ansys MAPDL, COMSOL, LS-DYNA, CalculiX, FEBio). Typical flows: (1) find a "
    "material with search_materials, then get_card for the user's solver; (2) the user has stress-strain test "
    "data: fit_curves, then export_card with the returned model and params. Always pass on the warnings, the "
    "Drucker stable ranges and the card header's 'format status' to the user. Stresses are nominal "
    "(force / undeformed area); stretch = 1 + engineering strain; units are whatever the data used (library: MPa)."
)

MODEL_NAMES = sorted(MODELS)


def search_materials(query: str = "", material_class: Optional[str] = None,
                     min_grade: Optional[str] = None) -> List[Dict[str, Any]]:
    """Search the elastocard material library (openly licensed test data with fitted, solver-checked cards).

    Use this when the user names a material (e.g. "Ecoflex 00-30", "natural rubber", "TPU", "silicone",
    "hydrogel") or asks for typical rubber properties. Returns one summary per entry: id, name, class, data
    grade (A = three deformation modes, B = uniaxial with replicates, C = see caveats), test modes, licence,
    recommended model and card status. All words of ``query`` must match (case-insensitive). Pass an empty
    query to list everything. Follow up with get_card(id, format).
    """
    from .library import search

    return search(query, material_class=material_class, min_grade=min_grade)


def get_card(material_id: str, format: str, model: Optional[str] = None, subset: Optional[str] = None,
             bulk_modulus: Optional[float] = None) -> Dict[str, Any]:
    """Get a ready-to-paste material card for a library material in one FE solver's input format.

    ``material_id``: an id from search_materials. ``format``: one of abaqus, ansys, comsol, lsdyna, calculix,
    febio. ``model``: leave empty for the recommended (Drucker-stable) fit; or name another fitted model.
    ``subset``: only for entries fitted per subset (e.g. "tension" / "compression"). ``bulk_modulus``:
    optional, same stress unit as the card (default 1000 x initial shear modulus).
    Returns the card text plus the fit errors, stability ranges, source citation and licence attribution
    (the attribution must be kept when the data are reused).
    """
    from .library import get_card as _gc, load_entry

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
    }


def fit_curves(curves: List[Dict[str, Any]], model: str = "auto", error: str = "absolute") -> Dict[str, Any]:
    """Fit a hyperelastic model to the user's stress-strain test curves.

    ``curves``: list of {"mode": "uniaxial" | "equibiaxial" | "pure_shear", "stretch": [...] or
    "strain": [...] (engineering strain), "stress": [...] (nominal stress, any unit; negative in compression), optional "stress_measure": "nominal" |
    "true" (true is converted with P = sigma/lambda), optional "stress_unit": "MPa" etc. (plausibility check)}.
    Compression is "uniaxial" with stretch < 1. ``model``: one of neo_hookean, mooney_rivlin2, mooney_rivlin3,
    mooney_rivlin5, yeoh, ogden1, ogden2, ogden3, arruda_boyce, gent, or "auto" to fit all and return the
    best Drucker-stable one plus a ranking. ``error``: "absolute" (relative to each curve's maximum; robust)
    or "relative" (pointwise). Returns params (Abaqus convention), per-curve errors, Drucker stable ranges and
    warnings. Then call export_card(model, params, format).
    """
    return _fit_curves_impl(curves, model, error)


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
        return fit(cs, model, error=error).to_dict()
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
    return out


def export_card(model: str, params: Dict[str, float], format: str, bulk_modulus: Optional[float] = None,
                name: str = "RUBBER", units: str = "consistent units (stress unit of the input data)",
                prony_g: Optional[List[float]] = None, prony_tau: Optional[List[float]] = None,
                basis: str = "long_term") -> Dict[str, Any]:
    """Write a material card for given model parameters (e.g. the output of fit_curves).

    ``params`` are in the Abaqus/CalculiX convention (as fit_curves returns them); the card is converted to
    the target code's convention and states the conversion, units, manual reference and verification status
    in its header. ``format``: abaqus, ansys, comsol, lsdyna, calculix, febio. Optional Prony series:
    normalized ``prony_g`` and ``prony_tau`` (g_inf = 1 - sum g); ``basis`` says whether the hyperelastic
    params describe the long-term (equilibrium) or the instantaneous response.
    """
    from .prony import PronyResult

    pr = None
    if prony_g:
        if not prony_tau or len(prony_tau) != len(prony_g):
            return {"error": "prony_g and prony_tau must have the same length"}
        pr = PronyResult(g=list(prony_g), tau=list(prony_tau), g_inf=1.0 - sum(prony_g), G0=1.0,
                         rms_rel=0.0, max_rel=0.0)
    m = get_model(model)
    p = [params[k] for k in m.params]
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
    """Drucker stability of a hyperelastic model in uniaxial, equibiaxial and pure-shear tension/compression.

    Use before trusting any parameter set (e.g. from a datasheet or a paper). ``params`` in the Abaqus
    convention, e.g. {"C10": 0.3, "C01": 0.05} for mooney_rivlin2 or {"mu1":..,"alpha1":..} for ogden1.
    Returns, per mode, the stable stretch interval around 1 and whether the whole range is stable.
    """
    m = get_model(model)
    rep = _check(m, [params[k] for k in m.params], lam_min=stretch_min, lam_max=stretch_max)
    out = rep.to_dict()
    out["initial_shear_modulus"] = m.shear_modulus([params[k] for k in m.params])
    out["parameter_names"] = m.params
    return out


TOOLS = [search_materials, get_card, fit_curves, export_card, check_stability]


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
            if isinstance(ex, KeyError) and "params" in kw and "model" in kw:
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
        srv.tool()(wrap(name, f) if wrap else f)
    return srv


def main(argv=None):  # pragma: no cover
    import argparse

    ap = argparse.ArgumentParser(prog="elastocard-mcp", description="elastocard MCP server (stdio by default)")
    ap.add_argument("--http", action="store_true", help="serve streamable HTTP at /mcp (hosted mode, with limits)")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 7860)))
    a = ap.parse_args(argv)
    if a.http:
        from .hosted import serve

        serve(a.host, a.port)
    else:
        build_server().run("stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
