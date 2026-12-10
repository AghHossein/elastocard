"""Anonymous, aggregate usage counters for the HOSTED server only (elastocard.hosted).

Counted per UTC day: calls and errors per tool, and which known MCP client connected: the
``clientInfo.name`` of the ``initialize`` message is matched against an allowlist (CLIENTS) and only the
fixed label is stored ("claude", "cursor", ...); any other name counts as "other", so no client-chosen
text is ever stored or published. REST calls count as "http-api". Nothing else: no IP addresses, no
request contents, no results, no user identifiers. The counts are served at /stats.

The pip package never imports this module except through ``elastocard-mcp --http``: a local install
sends and stores nothing.
"""
from __future__ import annotations

import datetime as dt
import functools
import json
import os
import re
import threading
import time
from pathlib import Path

_NORM = re.compile(r"[^a-z0-9]")

# label -> name prefixes, matched on the normalized name (lower case, letters and digits only); first match
# wins, so more specific entries come first. Exact matches are marked with a trailing "$".
CLIENTS = [
    ("claude-code", ("claudecode",)),
    ("claude", ("claude", "anthropic")),
    ("chatgpt", ("chatgpt", "openai")),
    ("cursor", ("cursor",)),
    ("windsurf", ("windsurf", "codeium")),
    ("vscode", ("visualstudiocode", "vscode", "githubcopilot", "copilot")),
    ("roo-code", ("roocode", "roocline")),
    ("cline", ("cline",)),
    ("continue", ("continue",)),
    ("zed", ("zed",)),
    ("goose", ("goose",)),
    ("gemini", ("gemini",)),
    ("librechat", ("librechat",)),
    ("mcp-inspector", ("mcpinspector", "inspector")),
    ("python-sdk", ("mcp$", "mcppython", "pythonmcp")),
    ("typescript-sdk", ("mcptypescript", "typescriptmcp", "mcpjs")),
    ("http-api", ("httpapi$",)),
]
LABELS = {label for label, _ in CLIENTS} | {"other"}


def client_label(name) -> str:
    """The allow-listed label for a client name, else "other". Never returns client-chosen text."""
    n = _NORM.sub("", str(name or "").lower())
    for label, prefixes in CLIENTS:
        for p in prefixes:
            if (n == p[:-1]) if p.endswith("$") else n.startswith(p):
                return label
    return "other"


class UsageStats:
    """Thread-safe counters, persisted as one small JSON file (atomic replace, at most every ``flush_every`` s)."""

    def __init__(self, path: str | os.PathLike | None = None, flush_every: float = 30.0):
        self.path = Path(path) if path else None
        self.flush_every = flush_every
        self._lock = threading.Lock()
        self._last_flush = 0.0
        self.data = {"since": dt.date.today().isoformat(), "days": {}}
        if self.path and self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict) and isinstance(loaded.get("days"), dict):
                    self.data = loaded
            except (OSError, ValueError):
                pass  # a damaged file restarts the counts rather than stopping the server

    # ------------------------------------------------------------------ counting
    def _day(self) -> dict:
        d = dt.datetime.now(dt.timezone.utc).date().isoformat()
        return self.data["days"].setdefault(d, {"tools": {}, "clients": {}})

    def count_call(self, tool: str, error: bool = False) -> None:
        with self._lock:
            t = self._day()["tools"].setdefault(tool, {"calls": 0, "errors": 0})
            t["calls"] += 1
            t["errors"] += int(bool(error))
        self._maybe_flush()

    def count_client(self, name) -> None:
        name = client_label(name)
        with self._lock:
            clients = self._day()["clients"]
            clients[name] = clients.get(name, 0) + 1
        self._maybe_flush()

    def wrap(self, name: str, fn):
        """Count every call of a tool function (and whether it returned {"error": ...} or raised)."""

        @functools.wraps(fn)
        def counted(*a, **kw):
            try:
                out = fn(*a, **kw)
            except Exception:
                self.count_call(name, error=True)
                raise
            self.count_call(name, error=isinstance(out, dict) and "error" in out)
            return out

        return counted

    # ------------------------------------------------------------------ output
    def snapshot(self) -> dict:
        """The public /stats document (docs/agents/openapi.yaml): totals plus per-day detail."""
        with self._lock:
            days = json.loads(json.dumps(self.data["days"]))
        by_tool, by_day, errors = {}, {}, 0
        for d, v in sorted(days.items()):
            by_day[d] = sum(t["calls"] for t in v["tools"].values())
            for name, t in v["tools"].items():
                by_tool[name] = by_tool.get(name, 0) + t["calls"]
                errors += t["errors"]
        return {"since": self.data["since"], "calls_total": sum(by_day.values()), "errors_total": errors,
                "calls_by_tool": by_tool, "calls_by_day": by_day, "days": days,
                "privacy": "aggregate counts only: calls and errors per tool and day, and which known MCP client "
                           "connected (fixed labels; anything else is 'other'); no IP addresses, no request "
                           "contents, no results"}

    def flush(self) -> None:
        if not self.path:
            return
        with self._lock:
            text = json.dumps(self.data, indent=1, sort_keys=True)
            self._last_flush = time.monotonic()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(text, encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass  # counting must never break the service

    def _maybe_flush(self) -> None:
        if self.path and time.monotonic() - self._last_flush >= self.flush_every:
            self.flush()


def client_name_from_body(body: bytes):
    """The clientInfo.name of an MCP initialize request (a single JSON-RPC message or a batch), else None."""
    if b'"initialize"' not in body:
        return None
    try:
        msg = json.loads(body)
    except ValueError:
        return None
    for m in msg if isinstance(msg, list) else [msg]:
        if isinstance(m, dict) and m.get("method") == "initialize":
            info = (m.get("params") or {}).get("clientInfo") or {}
            return info.get("name") if isinstance(info, dict) else None
    return None
