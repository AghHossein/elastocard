"""Assemble the Hugging Face Docker Space folder for the hosted elastocard MCP server.

    python deploy/hf-space/stage.py OUT_DIR

OUT_DIR gets: Dockerfile, README.md (the Space card), and the package source (pyproject.toml, LICENSE,
README of the project as PROJECT_README.md, src/, library/*.yaml + library/README.md). Push OUT_DIR to
the Space's git repository to deploy (nothing here pushes or uploads anything).
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def stage(out: Path) -> Path:
    out = Path(out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy(HERE / "Dockerfile", out / "Dockerfile")
    shutil.copy(HERE / "SPACE_README.md", out / "README.md")
    shutil.copy(ROOT / "pyproject.toml", out / "pyproject.toml")
    shutil.copy(ROOT / "LICENSE", out / "LICENSE")
    shutil.copy(ROOT / "README.md", out / "PROJECT_README.md")
    shutil.copytree(ROOT / "src", out / "src", ignore=shutil.ignore_patterns("__pycache__", "*.egg-info"))
    (out / "library").mkdir()
    for f in list((ROOT / "library").glob("*.yaml")) + [ROOT / "library" / "README.md"]:
        shutil.copy(f, out / "library" / f.name)
    # pyproject's readme points at README.md, which in the Space is the Space card: use the project README
    p = out / "pyproject.toml"
    p.write_text(p.read_text(encoding="utf-8").replace('readme = "README.md"', 'readme = "PROJECT_README.md"'),
                 encoding="utf-8")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(stage(Path(sys.argv[1])))
