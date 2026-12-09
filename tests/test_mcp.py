"""MCP server: tool functions directly, and one stdio round trip with the MCP client."""
import json
import sys

import numpy as np
import pytest

from elastocard import nominal_stress
from elastocard import mcp_server as S

pytest.importorskip("yaml")


def test_search_and_get_card():
    hits = S.search_materials("ecoflex 00-30")
    ids = [h["id"] for h in hits]
    assert "ecoflex-00-30-roels2025" in ids and all(i.startswith("ecoflex-00-30") for i in ids)
    out = S.get_card("ecoflex-00-30-roels2025", "abaqus")
    assert "*HYPERELASTIC" in out["card"] and out["attribution"] and out["licence"] == "CC-BY-4.0"
    foam = S.get_card("pu-foam-ppi10-ruf2023", "abaqus")
    assert "*HYPERFOAM" in foam["card"]
    bad = S.get_card("pu-foam-ppi10-ruf2023", "lsdyna")
    assert "error" in bad


def test_fit_then_export():
    lam = np.linspace(1.1, 4.0, 20)
    p = [0.63, 1.3, 0.0012, 5.0, -0.01, -2.0]
    curves = [{"mode": "uniaxial", "stretch": lam.tolist(),
               "stress": nominal_stress("ogden3", p, "uniaxial", lam).tolist()},
              {"mode": "equibiaxial", "strain": (lam[:12] - 1).tolist(),
               "stress": nominal_stress("ogden3", p, "equibiaxial", lam[:12]).tolist()}]
    res = S.fit_curves(curves, model="auto")
    assert res["ranking"] and res["stability"]["stable"]
    card = S.export_card(res["model"], res["params"], "ansys")
    assert card["card"].startswith("!")
    err = S.export_card("gent", {"mu": 0.5, "Jm": 30.0}, "calculix")
    assert "error" in err


def test_check_stability_tool():
    out = S.check_stability("mooney_rivlin2", {"C10": 0.1, "C01": -0.3})
    assert out["stable"] is False


def test_stdio_roundtrip():
    mcp = pytest.importorskip("mcp")
    import anyio
    from mcp import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    async def run():
        params = StdioServerParameters(command=sys.executable, args=["-m", "elastocard.mcp_server"])
        async with stdio_client(params) as (r, w):
            async with ClientSession(r, w) as s:
                await s.initialize()
                tools = await s.list_tools()
                names = sorted(t.name for t in tools.tools)
                res = await s.call_tool("search_materials", {"query": "treloar"})
                return names, res

    names, res = anyio.run(run)
    assert names == sorted(["search_materials", "get_card", "fit_curves", "export_card", "check_stability"])
    text = "".join(getattr(c, "text", "") for c in res.content)
    assert "natural-rubber-treloar-1944" in text
