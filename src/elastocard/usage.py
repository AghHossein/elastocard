"""Anonymous, aggregate usage counters for the HOSTED server only (elastocard.hosted).

Counted per UTC day: calls and errors per tool, and the client name an MCP client sends in its
``initialize`` message (e.g. "claude-ai", "cursor"; REST calls count as "http-api"). Nothing else:
no IP addresses, no request contents, no results, no user identifiers. The counts are served at /stats.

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

MAX_CLIENT_NAMES_PER_DAY = 50
_NAME = re.compile(r"[^A-Za-z0-9 ._+/-]")


def clean_client_name(name) -> str:
    """Client names are free text chosen by the client software: keep a short, plain form only."""
    s = _NAME.sub("", str(name or "")).strip()[:48]
    return s or "unknown"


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
        name = clean_client_name(name)
        with self._lock:
            clients = self._day()["clients"]
            if name not in clients and len(clients) >= MAX_CLIENT_NAMES_PER_DAY:
                name = "other"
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
                "privacy": "aggregate counts only: calls and errors per tool and day, and MCP client names; "
                           "no IP addresses, no request contents, no results"}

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
