"""Worked example 2: an AI agent using the elastocard MCP tools.

This script plays the agent's side of a conversation over the real MCP protocol (stdio). It starts the
elastocard MCP server as a subprocess, lists its tools and makes the tool calls that an assistant such as
Claude makes when a user asks:

    "I need a hyperelastic card for Dragon Skin 30 in Ansys. Also, here is my own tension test of a
     softer silicone: give me an Abaqus card for it and tell me whether it is safe in biaxial loading."

The calls:
  1. search_materials("dragon skin 30")             -> library entries, grades, sources
  2. get_card(<entry>, "ansys")                     -> ready-to-paste card + errors, stability, caveats, citation
  3. fit_curves([...user data...], model="auto")    -> ranking of all models; the agent picks the simplest
                                                       stable one and refits it
  4. check_stability(model, params, 0.3, 5)         -> stable stretch range per mode
  5. export_card(model, params, "abaqus")           -> the user's card

Run (needs the MCP extra:  pip install "elastocard[mcp]"):
    python examples/mcp_agent_session.py

To use the same tools from a real assistant, register the server once, for example:
    Claude Code:     claude mcp add elastocard -- elastocard-mcp
    Claude Desktop:  add to claude_desktop_config.json
                     {"mcpServers": {"elastocard": {"command": "elastocard-mcp"}}}
Then ask in plain language; the assistant picks the tools itself.
"""
from __future__ import annotations

import json
import sys

import anyio
from mcp import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

# The user's own test: uniaxial tension of a soft silicone, engineering strain vs nominal stress (MPa).
USER_TEST = {
    "mode": "uniaxial",
    "strain": [0.0, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0, 1.5, 2.0, 2.5, 3.0],
    "stress": [0.0, 0.0105, 0.0196, 0.0347, 0.0472, 0.0582, 0.0684, 0.0927, 0.118, 0.146, 0.178],
    "label": "my silicone, tension",
}


N_PARAMS = {"neo_hookean": 1, "mooney_rivlin2": 2, "ogden1": 2, "arruda_boyce": 2, "gent": 2,
            "mooney_rivlin3": 3, "yeoh": 3, "ogden2": 4, "mooney_rivlin5": 5, "ogden3": 6}


def show(title, result):
    """Decode a tool result. A tool returning a list comes back as one JSON text block per element."""
    blocks = []
    for c in result.content:
        t = getattr(c, "text", "")
        try:
            blocks.append(json.loads(t))
        except ValueError:
            blocks.append(t)
    print(f"\n=== {title} ===")
    return blocks[0] if len(blocks) == 1 else blocks


async def agent():
    server = StdioServerParameters(command=sys.executable, args=["-m", "elastocard.mcp_server"])
    async with stdio_client(server) as (read, write):
        async with ClientSession(read, write) as s:
            await s.initialize()
            tools = await s.list_tools()
            print("Tools offered by the server:", ", ".join(t.name for t in tools.tools))

            # 1. find the material
            hits = show("search_materials", await s.call_tool("search_materials", {"query": "dragon skin 30"}))
            hits = hits if isinstance(hits, list) else [hits]
            for h in hits:
                print(f"  {h['id']:32s} grade {h['grade']}  {h.get('tests', '')}")
            # 2. ready-made card from the library: best grade first; skip entries that are not fitted yet
            card = None
            for h in sorted(hits, key=lambda h: (h["grade"], h["id"])):
                c = show(f"get_card({h['id']}, ansys)", await s.call_tool("get_card", {"material_id": h["id"],
                                                                                      "format": "ansys"}))
                if "error" in c:
                    print("  ", c["error"], "-> try the next entry")
                    continue
                card = c
                break
            if card:
                print(f"  model {card['model']}, grade {card['grade']}")
                print(f"  Drucker-stable ranges {card['drucker_stable_ranges']}")
                for c in card["caveats"][:2]:
                    print("  caveat:", c)
                print("  cite:", card["attribution"])
                print(card["card"])

            # 3. fit the user's own data. "auto" fits every model and returns a ranking. A careful agent
            #    prefers the simplest Drucker-stable model within 10 % of the best error: many-term Ogden fits
            #    can reach a slightly lower error with large, cancelling terms that extrapolate badly.
            auto = show("fit_curves (user data, auto)", await s.call_tool("fit_curves", {"curves": [USER_TEST],
                                                                                        "model": "auto"}))
            for r in auto["ranking"]:
                print(f"  {r['model']:15s} rms {100 * r['rms_error']:6.3f} %  stable {r['fully_stable']}")
            ok = [r for r in auto["ranking"] if r["fully_stable"]]
            best = min(r["rms_error"] for r in ok)
            model = min((r for r in ok if r["rms_error"] <= 1.1 * best + 0.002),
                        key=lambda r: (N_PARAMS.get(r["model"], 9), r["rms_error"]))["model"]
            fit = show(f"fit_curves (user data, {model})",
                       await s.call_tool("fit_curves", {"curves": [USER_TEST], "model": model}))
            params = fit["params"]
            print(f"  agent picks {model}: {params}")
            for w in fit.get("warnings", []):
                print("  warning:", w)

            # 4. is it safe beyond the tested range?
            st = show("check_stability", await s.call_tool("check_stability", {
                "model": model, "params": params, "stretch_min": 0.3, "stretch_max": 5.0}))
            print("  ", json.dumps(st, indent=None)[:400])

            # 5. the user's Abaqus card
            out = show("export_card (abaqus)", await s.call_tool("export_card", {
                "model": model, "params": params, "format": "abaqus", "name": "MY_SILICONE", "units": "MPa"}))
            print(out.get("card", out))


if __name__ == "__main__":
    anyio.run(agent)
