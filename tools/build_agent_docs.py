"""Build the agent-facing files from the repository (run before a release; outputs are not hand-edited).

    python tools/build_agent_docs.py            # writes docs/site/llms-full.txt and hf/data/entries.jsonl

- docs/site/llms-full.txt: llms.txt plus the full text of README, examples, library README, datasets
  and the MCP tool docstrings, for agents that want everything in one fetch (llms.txt convention).
- hf/data/entries.jsonl: one JSON object per library entry (all fields, nested), for the Hugging Face
  dataset described in hf/README.md (the Hub viewer reads JSON Lines, not YAML).
"""
from __future__ import annotations

import inspect
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def llms_full() -> str:
    from elastocard import mcp_server

    parts = [(ROOT / "docs/site/llms.txt").read_text(encoding="utf-8"), "\n## MCP tools (docstrings)\n"]
    for f in mcp_server.TOOLS:
        parts.append(f"### {f.__name__}{inspect.signature(f)}\n\n{inspect.getdoc(f)}\n")
    for rel in ("README.md", "examples/README.md", "library/README.md", "docs/datasets.md"):
        text = (ROOT / rel).read_text(encoding="utf-8")
        parts.append(f"\n\n---\n<!-- source: {rel} -->\n\n{text}")
    return "\n".join(parts)


def hf_jsonl() -> list[str]:
    lines = []
    for p in sorted((ROOT / "library").glob("*.yaml")):
        e = yaml.safe_load(p.read_text(encoding="utf-8"))
        rec = {"id": e["id"], "name": e["name"], "material_class": e["material_class"], "grade": e["grade"],
               "compressible": e.get("compressible", False), "licence": e["source"]["licence"]["spdx"],
               "attribution": e["source"]["licence"].get("attribution"), "citation": e["source"]["citation"],
               "doi": e["source"].get("doi"), "modes": sorted({t["mode"] for t in e["tests"]}),
               "entry_json": json.dumps(e, ensure_ascii=False)}
        lines.append(json.dumps(rec, ensure_ascii=False))
    return lines


def main():
    (ROOT / "docs/site/llms-full.txt").write_text(llms_full(), encoding="utf-8", newline="\n")
    out = ROOT / "hf/data"
    out.mkdir(parents=True, exist_ok=True)
    lines = hf_jsonl()
    (out / "entries.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"llms-full.txt written; {len(lines)} entries -> hf/data/entries.jsonl")


if __name__ == "__main__":
    main()
