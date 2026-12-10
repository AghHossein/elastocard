"""Hosted (remote) MCP endpoint: elastocard over streamable HTTP for agents that connect by URL.

    elastocard-mcp --http [--host 127.0.0.1] [--port 7860]     # serves http://127.0.0.1:7860/mcp

Meant for a small free host (e.g. a Hugging Face Docker Space, 2 vCPU). Kept light:

* request bodies above ``MAX_BODY`` bytes are refused;
* ``fit_curves`` takes at most ``MAX_CURVES`` curves of ``MAX_POINTS`` points, runs in a child process and is
  killed after ``FIT_TIMEOUT`` s (the answer then says how to make the fit cheaper or to run elastocard
  locally); at most ``MAX_PARALLEL_FITS`` fits run at once; ``model="auto"`` tries ``HOSTED_AUTO_MODELS``;
* a per-client rate limit (``RATE_PER_MIN`` MCP requests per minute) and a global one. The client key is a
  salted hash of the address, kept in memory for one minute and never written anywhere.

All limits can be changed with environment variables of the same name prefixed ``ELASTOCARD_``.
The pip package itself sends nothing anywhere: this module only runs when started with ``--http``.
"""
from __future__ import annotations

import hashlib
import multiprocessing as mp
import os
import secrets
import threading
import time
from collections import deque
from typing import Any, Dict

from . import __version__


def _env(name: str, default: float) -> float:
    return type(default)(os.environ.get(f"ELASTOCARD_{name}", default))


MAX_BODY = _env("MAX_BODY", 256_000)  # bytes
MAX_CURVES = _env("MAX_CURVES", 6)
MAX_POINTS = _env("MAX_POINTS", 200)
FIT_TIMEOUT = _env("FIT_TIMEOUT", 10.0)  # s
MAX_PARALLEL_FITS = _env("MAX_PARALLEL_FITS", 2)
RATE_PER_MIN = _env("RATE_PER_MIN", 30)
GLOBAL_RATE_PER_MIN = _env("GLOBAL_RATE_PER_MIN", 600)
# reverse proxies in front of the server that append to X-Forwarded-For (Hugging Face Spaces: 1);
# 0 = ignore the header and use the socket peer (direct exposure)
TRUSTED_PROXIES = _env("TRUSTED_PROXIES", 0)
HOSTED_AUTO_MODELS = ["neo_hookean", "mooney_rivlin2", "yeoh", "ogden1", "ogden2", "ogden3", "arruda_boyce"]

_fit_slots = threading.BoundedSemaphore(MAX_PARALLEL_FITS)


# ------------------------------------------------------------------ fit in a child process
def _fit_child(kwargs: dict, conn) -> None:  # pragma: no cover - runs in the child
    try:
        from .mcp_server import _fit_curves_impl, friendly

        conn.send(friendly(_fit_curves_impl)(**kwargs))
    except Exception as ex:  # noqa: BLE001
        conn.send({"error": f"{type(ex).__name__}: {ex}"})
    finally:
        conn.close()


def _mp_context():
    return mp.get_context("fork" if "fork" in mp.get_all_start_methods() else "spawn")


def run_fit_limited(curves, model: str = "auto", error: str = "absolute", timeout: float | None = None) -> Dict[str, Any]:
    """fit_curves with the hosted limits (size, time, parallelism)."""
    timeout = FIT_TIMEOUT if timeout is None else timeout
    if not isinstance(curves, list) or not curves:
        return {"error": "curves must be a non-empty list"}
    if len(curves) > MAX_CURVES:
        return {"error": f"at most {MAX_CURVES} curves per call on the hosted server (got {len(curves)})"}
    for c in curves:
        n = max(len(c.get(k) or []) for k in ("stretch", "strain", "stress")) if isinstance(c, dict) else 0
        if n > MAX_POINTS:
            return {"error": f"at most {MAX_POINTS} points per curve on the hosted server (got {n}): resample the "
                             "curve (e.g. 30-100 points spread over the stretch range is plenty), or run "
                             "elastocard locally (pip install elastocard)"}
    if not _fit_slots.acquire(timeout=1.0):
        return {"error": "the hosted server is busy with other fits; retry in a few seconds"}
    try:
        kwargs = {"curves": curves, "model": model, "error": error}
        if model == "auto":
            kwargs["candidates"] = HOSTED_AUTO_MODELS
        ctx = _mp_context()
        parent, child = ctx.Pipe(duplex=False)
        p = ctx.Process(target=_fit_child, args=(kwargs, child), daemon=True)
        p.start()
        child.close()
        if parent.poll(timeout):
            out = parent.recv()
            p.join(1.0)
            return out
        p.kill()
        p.join(1.0)
        return {"error": f"the fit took longer than the hosted limit of {timeout:g} s. Pass one model instead of "
                         "'auto' (e.g. model='ogden2' or 'yeoh'), use fewer points, or run elastocard locally "
                         "(pip install elastocard), where there is no limit"}
    finally:
        _fit_slots.release()


# ------------------------------------------------------------------ rate limit (memory only)
class RateLimiter:
    """Sliding one-minute window per client key and in total. Keys are salted hashes, held in memory only."""

    def __init__(self, per_client: int = RATE_PER_MIN, total: int = GLOBAL_RATE_PER_MIN):
        self.per_client, self.total = per_client, total
        self._salt = secrets.token_bytes(16)
        self._hits: Dict[str, deque] = {}
        self._all: deque = deque()
        self._lock = threading.Lock()

    def key(self, address: str) -> str:
        return hashlib.sha256(self._salt + address.encode()).hexdigest()[:16]

    def allow(self, address: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        k = self.key(address)
        with self._lock:
            for q in (self._all, *self._hits.values()):
                while q and now - q[0] > 60.0:
                    q.popleft()
            self._hits = {kk: q for kk, q in self._hits.items() if q}
            q = self._hits.setdefault(k, deque())
            if len(q) >= self.per_client or len(self._all) >= self.total:
                return False
            q.append(now)
            self._all.append(now)
            return True


def _client_address(scope) -> str:
    """The address the rate limit keys on. X-Forwarded-For is client-controlled except for the entries the
    trusted proxies append at its right end: with N trusted proxies the client is the N-th entry from the
    right. With N = 0, or fewer entries than N, the header is ignored and the socket peer is used."""
    client = scope.get("client")
    peer = client[0] if client else "unknown"
    if TRUSTED_PROXIES <= 0:
        return peer
    hops = []
    for name, value in scope.get("headers") or []:
        if name == b"x-forwarded-for":  # several headers are joined in order
            hops += [h.strip() for h in value.decode("latin-1").split(",") if h.strip()]
    return hops[-TRUSTED_PROXIES] if len(hops) >= TRUSTED_PROXIES else peer


class LimitMiddleware:
    """ASGI middleware: body size limit and rate limit on the MCP and REST endpoints."""

    def __init__(self, app, limiter: RateLimiter | None = None, paths=("/mcp", "/api/"), stats=None):
        self.app, self.limiter, self.paths, self.stats = app, limiter or RateLimiter(), tuple(paths), stats

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(self.paths):
            return await self.app(scope, receive, send)
        for name, value in scope.get("headers") or []:
            if name == b"content-length" and int(value or 0) > MAX_BODY:
                return await _plain(send, 413, f"request body above {MAX_BODY} bytes")
        if scope["path"].startswith("/mcp") and scope["method"] != "POST":
            # stateless JSON mode: no server-to-client stream (GET) and no sessions to delete (DELETE)
            return await _plain(send, 405, "use POST for MCP requests on this server", [(b"allow", b"POST")])
        if scope["method"] in ("POST", "GET") and not self.limiter.allow(_client_address(scope)):
            return await _plain(send, 429, "rate limit: too many requests per minute, retry shortly",
                                [(b"retry-after", b"30")])
        if scope["method"] != "POST":
            return await self.app(scope, receive, send)
        # read the whole body first (at most MAX_BODY bytes; chunked bodies included), then replay it
        chunks, seen = [], 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            body = msg.get("body", b"")
            seen += len(body)
            if seen > MAX_BODY:
                return await _plain(send, 413, f"request body above {MAX_BODY} bytes")
            chunks.append(body)
            if not msg.get("more_body"):
                break
        body = b"".join(chunks)
        if self.stats is not None and scope["path"].startswith("/mcp"):
            from .usage import client_name_from_body

            name = client_name_from_body(body)
            if name is not None:  # only the MCP initialize message carries it
                self.stats.count_client(name)
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        return await self.app(scope, replay, send)


async def _plain(send, status: int, text: str, headers=None):
    body = text.encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"text/plain; charset=utf-8"),
                            (b"content-length", str(len(body)).encode())] + list(headers or [])})
    await send({"type": "http.response.body", "body": body})


# ------------------------------------------------------------------ app
LANDING = """elastocard {v} - remote MCP server

Material cards for rubbers, silicones, foams and gels: fit hyperelastic models to stress-strain data, check
Drucker stability, and export cards for Abaqus, Ansys, COMSOL, LS-DYNA, CalculiX and FEBio; plus a library
of openly licensed test data with fitted cards.

MCP endpoint (streamable HTTP): {base}/mcp
Example client config: {{"mcpServers": {{"elastocard": {{"url": "{base}/mcp"}}}}}}
Plain HTTP (same tools, JSON): {base}/api/v1/search_materials?query=ecoflex, /api/v1/get_card?material_id=...&format=abaqus,
POST /api/v1/fit_curves, /api/v1/export_card, /api/v1/check_stability (bodies = the tool arguments).

Limits on this free server: {curves} curves of {points} points per fit, {timeout:g} s per fit, {rate} requests
per minute. No limits locally: pip install "elastocard[mcp]" and run elastocard-mcp.
Source and documentation: https://github.com/AghHossein/elastocard
"""


def build_app(stats=None):
    """Starlette app: /mcp (MCP over streamable HTTP), /api/v1/<tool> (plain JSON), / (info), /healthz,
    /stats (anonymous aggregate counters, see elastocard.usage; file: $ELASTOCARD_STATS_FILE)."""
    import atexit

    from starlette.requests import Request
    from starlette.responses import JSONResponse, PlainTextResponse

    from .mcp_server import build_server
    from .usage import UsageStats

    if stats is None:
        stats = UsageStats(os.environ.get("ELASTOCARD_STATS_FILE"))
        atexit.register(stats.flush)
    srv = build_server(hosted=True, wrap=stats.wrap)

    @srv.custom_route("/stats", methods=["GET"])
    async def usage(request: Request):
        return JSONResponse(stats.snapshot(), headers={"access-control-allow-origin": "*"})

    @srv.custom_route("/", methods=["GET"])
    async def landing(request: Request):
        base = str(request.base_url).rstrip("/")
        if request.headers.get("x-forwarded-proto") == "https":
            base = base.replace("http://", "https://", 1)
        return PlainTextResponse(LANDING.format(v=__version__, base=base, curves=MAX_CURVES, points=MAX_POINTS,
                                                timeout=FIT_TIMEOUT, rate=RATE_PER_MIN))

    @srv.custom_route("/healthz", methods=["GET"])
    async def healthz(request: Request):
        return PlainTextResponse("ok")

    _rest_routes(srv, stats)

    # stateless + JSON responses: no server-side sessions to keep alive on a small host
    app = srv.streamable_http_app(stateless_http=True, json_response=True, host="0.0.0.0",
                                  max_request_body_size=MAX_BODY)
    return LimitMiddleware(app, stats=stats)


def _rest_routes(srv, stats=None):
    """The same tools as plain JSON over HTTP (/api/v1/<tool>), for clients without MCP (docs/agents/openapi.yaml)."""
    import anyio.to_thread
    from starlette.requests import Request
    from starlette.responses import JSONResponse

    from . import mcp_server as M

    tools = {"search_materials": M.search_materials, "get_card": M.get_card, "fit_curves": M._hosted_fit_curves,
             "export_card": M.export_card, "check_stability": M.check_stability}
    numeric = {"bulk_modulus", "stretch_min", "stretch_max"}

    def make(name, fn):
        safe = M.friendly(fn)
        if stats is not None:
            safe = stats.wrap(name, safe)

        async def handler(request: Request):
            if request.method == "GET":
                args = {k: (float(v) if k in numeric else v) for k, v in request.query_params.items()}
            else:
                try:
                    args = await request.json()
                except ValueError:
                    return JSONResponse({"error": "body must be a JSON object of the tool arguments"}, 400)
                if not isinstance(args, dict):
                    return JSONResponse({"error": "body must be a JSON object of the tool arguments"}, 400)
            if stats is not None:
                stats.count_client("http-api")
            try:
                out = await anyio.to_thread.run_sync(lambda: safe(**args))
            except TypeError as ex:  # unknown or missing arguments
                out = {"error": f"TypeError: {ex}"}
            status = 400 if isinstance(out, dict) and "error" in out else 200
            try:
                return JSONResponse(out, status)
            except ValueError:  # non-finite numbers in a result: never a 500
                if stats is not None:
                    stats.count_call(name, error=True)
                return JSONResponse({"error": "the result contains non-finite numbers; check the inputs"}, 400)

        return handler

    for name, fn in tools.items():
        method = ["GET"] if name in ("search_materials", "get_card") else ["POST"]
        srv.custom_route(f"/api/v1/{name}", methods=method)(make(name, fn))


def serve(host: str = "127.0.0.1", port: int = 7860):  # pragma: no cover
    import uvicorn

    # proxy_headers off: uvicorn would otherwise rewrite the client address from the spoofable header;
    # _client_address applies the trusted-proxy rule itself
    uvicorn.run(build_app(), host=host, port=port, proxy_headers=False, log_level="warning", access_log=False)
