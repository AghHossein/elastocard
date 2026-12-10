---
title: elastocard MCP
emoji: 🧪
colorFrom: gray
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
license: apache-2.0
short_description: Remote MCP server - rubber material cards for FE solvers
---

# elastocard - remote MCP server

Connect an MCP client (Claude, Cursor, VS Code, ...) to

    https://<this-space>.hf.space/mcp

and ask for things like *"I have uniaxial test data for a silicone and need an Abaqus card"* or
*"get me a COMSOL card for Ecoflex 00-30"*.

Tools: `search_materials`, `get_card`, `fit_curves`, `export_card`, `check_stability`.
Limits on this free server: 6 curves of 200 points and 10 s per fit, 30 requests per minute.
Locally there are no limits: `pip install "elastocard[mcp]"`, then run `elastocard-mcp`.

**Privacy.** This server counts, per day: calls per tool, errors per tool, and which known MCP client connected
(a fixed label such as "claude"; other names count as "other"). It stores no IP addresses, no request contents and no results.
The counts are public at `/stats`. The pip package sends nothing anywhere.
The counts are kept in `/data/elastocard-usage.json` (`ELASTOCARD_STATS_FILE`); without persistent storage
on the Space they restart from zero when the Space restarts.

Source, documentation and licences: https://github.com/AghHossein/elastocard
