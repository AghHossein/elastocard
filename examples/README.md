# Worked examples

| Script | What it shows | Needs |
|---|---|---|
| [`csv_to_abaqus_ansys.py`](csv_to_abaqus_ansys.py) | Two CSV files of test data (uniaxial tension and compression of Dragon Skin 30) → fit several models → pick the best fit that is Drucker-stable in every mode → Abaqus `.inp` and Ansys `.mac` cards in `examples/out/`. With `--check`, the card is also run through one-element CalculiX tests. | `pip install elastocard` (CalculiX `ccx` on PATH for `--check`) |
| [`mcp_agent_session.py`](mcp_agent_session.py) | The agent side of an MCP session over stdio: `search_materials` → `get_card` (skips entries not fitted yet) → `fit_curves` on the user's own data, choosing the simplest stable model → `check_stability` → `export_card`. | `pip install "elastocard[mcp]"` |

Run both from the repository root:

```
python examples/csv_to_abaqus_ansys.py
python examples/mcp_agent_session.py
```

Your own CSV: two columns, either `strain,stress` (engineering strain) or `stretch,stress`, with nominal stress (force / undeformed area) in any consistent unit. Lines starting with `#` and a header row are skipped. Compression has negative strain and negative stress.

To let an assistant use the tools directly:
- **Claude Code:** `claude mcp add elastocard -- elastocard-mcp`
- **Claude Desktop:** add `{"mcpServers": {"elastocard": {"command": "elastocard-mcp"}}}` to `claude_desktop_config.json`

The example data in `data/` are mean curves from Roels, Costa Cornellà and Brancart (2025), Zenodo [10.5281/zenodo.14983287](https://doi.org/10.5281/zenodo.14983287), CC BY 4.0. They were re-sampled from the library entry `dragon-skin-30-roels2025`.
