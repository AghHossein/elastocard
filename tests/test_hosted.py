"""Hosted MCP endpoint (streamable HTTP): protocol round trip, limits, rate limit."""
import json

import numpy as np
import pytest

pytest.importorskip("mcp")
pytest.importorskip("httpx")
pytest.importorskip("yaml")

from starlette.testclient import TestClient  # noqa: E402

from elastocard import hosted, nominal_stress  # noqa: E402

H = {"accept": "application/json, text/event-stream", "content-type": "application/json",
     "mcp-protocol-version": "2025-06-18"}


def rpc(client, method, params=None, id=1, headers=None):
    r = client.post("/mcp", headers={**H, **(headers or {})},
                    content=json.dumps({"jsonrpc": "2.0", "id": id, "method": method, "params": params or {}}))
    return r


INIT = {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "pytest-agent", "version": "1"}}


@pytest.fixture()
def client():
    with TestClient(hosted.build_app()) as c:
        yield c


def test_landing_and_health(client):
    assert client.get("/healthz").text == "ok"
    t = client.get("/").text
    assert "/mcp" in t and "pip install" in t


def test_mcp_roundtrip(client):
    r = rpc(client, "initialize", INIT)
    assert r.status_code == 200 and r.json()["result"]["serverInfo"]["name"] == "elastocard"
    tools = rpc(client, "tools/list", id=2).json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert {"search_materials", "get_card", "fit_curves", "export_card", "check_stability"} <= names
    fit_desc = next(t for t in tools if t["name"] == "fit_curves")["description"]
    assert "hosted server" in fit_desc
    r = rpc(client, "tools/call", {"name": "search_materials", "arguments": {"query": "treloar"}}, id=3)
    text = r.json()["result"]["content"][0]["text"]
    assert "natural-rubber-treloar-1944" in text


def test_hosted_fit_and_limits(client):
    lam = np.linspace(1.05, 3.0, 12)
    P = nominal_stress("neo_hookean", [0.2], "uniaxial", lam)
    args = {"curves": [{"mode": "uniaxial", "stretch": list(lam), "stress": list(P)}], "model": "neo_hookean"}
    r = rpc(client, "tools/call", {"name": "fit_curves", "arguments": args})
    out = json.loads(r.json()["result"]["content"][0]["text"])
    assert out["params"]["C10"] == pytest.approx(0.2, rel=1e-6)
    big = {"curves": [{"mode": "uniaxial", "stretch": [1.1] * 300, "stress": [0.1] * 300}]}
    out = json.loads(rpc(client, "tools/call", {"name": "fit_curves", "arguments": big}).json()
                     ["result"]["content"][0]["text"])
    assert "at most" in out["error"] and "points" in out["error"]


def test_fit_timeout_kills_child():
    lam = np.linspace(1.05, 3.0, 12)
    c = [{"mode": "uniaxial", "stretch": list(lam), "stress": list(nominal_stress("yeoh", [0.2, 0.01, 1e-4],
                                                                                  "uniaxial", lam))}]
    out = hosted.run_fit_limited(c, model="auto", timeout=0.01)
    assert "longer than the hosted limit" in out["error"]


def test_body_limit(client):
    r = client.post("/mcp", headers=H, content=b"x" * (hosted.MAX_BODY + 1))
    assert r.status_code == 413


def test_rate_limiter():
    rl = hosted.RateLimiter(per_client=3, total=5)
    assert all(rl.allow("a", now=0.0) for _ in range(3))
    assert not rl.allow("a", now=1.0)
    assert rl.allow("b", now=1.0) and rl.allow("b", now=1.0)
    assert not rl.allow("c", now=1.0)  # global limit
    assert rl.allow("a", now=61.5)  # window passed
    assert rl.key("10.0.0.1") != "10.0.0.1" and len(rl.key("10.0.0.1")) == 16  # only salted hashes are kept
    assert hosted.RateLimiter().key("10.0.0.1") != rl.key("10.0.0.1")  # per-process salt


def test_rest_api(client):
    r = client.get("/api/v1/search_materials", params={"query": "treloar"})
    assert r.status_code == 200 and r.json()[0]["id"] == "natural-rubber-treloar-1944"
    r = client.get("/api/v1/get_card", params={"material_id": "natural-rubber-treloar-1944", "format": "lsdyna"})
    assert r.status_code == 200 and "*MAT" in r.json()["card"]
    r = client.post("/api/v1/check_stability", json={"model": "mooney_rivlin2", "params": {"C10": 0.3, "C01": -0.1}})
    assert r.status_code == 200 and "modes" in r.json()
    r = client.post("/api/v1/export_card", json={"model": "ogden1", "params": {"mu": 1}, "format": "abaqus"})
    assert r.status_code == 400 and r.json()["parameter_names"] == ["mu1", "alpha1"]
    assert client.post("/api/v1/fit_curves", content=b"[1, 2]").status_code == 400
    assert client.post("/api/v1/fit_curves", json={"nope": 1}).status_code == 400


def test_usage_counters(tmp_path):
    from elastocard.usage import LABELS, UsageStats

    stats = UsageStats(tmp_path / "usage.json", flush_every=0.0)
    with TestClient(hosted.build_app(stats=stats)) as c:
        init = {**INIT, "clientInfo": {"name": "pytest-agent<script>", "version": "1"}}
        rpc(c, "initialize", init)
        rpc(c, "tools/call", {"name": "search_materials", "arguments": {"query": "treloar"}}, id=2)
        rpc(c, "tools/call", {"name": "get_card", "arguments": {"material_id": "nope", "format": "abaqus"}}, id=3)
        c.get("/api/v1/search_materials", params={"query": "secret-material-name"})
        s = c.get("/stats").json()
    assert s["calls_total"] == 3 and s["errors_total"] == 1
    assert s["calls_by_tool"] == {"search_materials": 2, "get_card": 1}
    (day,) = s["days"].values()
    assert day["clients"] == {"other": 1, "http-api": 1}  # unknown client names are never echoed
    text = (tmp_path / "usage.json").read_text(encoding="utf-8")
    for leak in ("treloar", "secret-material-name", "nope", "127.0.0.1", "testclient", "pytest-agent"):
        assert leak not in text  # no inputs and no addresses are stored
    assert UsageStats(tmp_path / "usage.json").snapshot()["calls_total"] == 3  # persisted
    assert set(day["clients"]) <= LABELS


def test_no_telemetry_in_package(tmp_path, monkeypatch):
    """The stdio server and the library functions count nothing and write nothing."""
    import sys

    from elastocard import mcp_server as M

    monkeypatch.chdir(tmp_path)
    sys.modules.pop("elastocard.usage", None)
    M.build_server()
    M.search_materials("ecoflex")
    assert "elastocard.usage" not in sys.modules
    assert list(tmp_path.iterdir()) == []


def test_rate_limit_key_ignores_spoofed_forwarded_for(monkeypatch):
    """N1: the client chooses the left part of X-Forwarded-For; only the hop(s) appended by trusted proxies count."""
    def scope(xff, client="10.9.9.9"):
        return {"headers": [(b"x-forwarded-for", xff.encode())], "client": (client, 1234)}

    monkeypatch.setattr(hosted, "TRUSTED_PROXIES", 1)
    assert hosted._client_address(scope("1.1.1.1, 203.0.113.7")) == "203.0.113.7"
    assert hosted._client_address(scope("6.6.6.6, 7.7.7.7, 203.0.113.7")) == "203.0.113.7"
    monkeypatch.setattr(hosted, "TRUSTED_PROXIES", 2)
    assert hosted._client_address(scope("6.6.6.6, 203.0.113.7, 10.0.0.2")) == "203.0.113.7"
    assert hosted._client_address(scope("203.0.113.7")) == "10.9.9.9"  # fewer hops than proxies: socket peer
    monkeypatch.setattr(hosted, "TRUSTED_PROXIES", 0)
    assert hosted._client_address(scope("1.1.1.1, 203.0.113.7")) == "10.9.9.9"  # header ignored


def test_spoofed_forwarded_for_is_rate_limited(monkeypatch):
    monkeypatch.setattr(hosted, "TRUSTED_PROXIES", 1)
    app = hosted.LimitMiddleware(hosted.build_app().app, hosted.RateLimiter(per_client=5, total=1000))
    with TestClient(app) as c:
        codes = [c.get("/api/v1/search_materials", params={"query": "x"},
                       headers={"x-forwarded-for": f"198.51.100.{i}, 203.0.113.7"}).status_code for i in range(8)]
    assert codes.count(429) == 3


def test_stats_client_names_allowlist(tmp_path):
    """N2: /stats never echoes client-chosen text; only known client names, everything else is 'other'."""
    from elastocard.usage import UsageStats, client_label

    assert client_label("claude-ai") == "claude" and client_label("Claude Code") == "claude-code"
    assert client_label("Visual Studio Code") == "vscode" and client_label("cursor-vscode") == "cursor"
    assert client_label("mcp") == "python-sdk" and client_label("MCP Inspector") == "mcp-inspector"
    assert client_label("Visit spam.example/buy SECRETMARKER-4711") == "other"
    assert client_label("claudefan spam") == "other" or client_label("claudefan spam") == "claude"
    stats = UsageStats(tmp_path / "u.json", flush_every=0.0)
    for n in ("Visit spam.example/buy SECRETMARKER-4711", "Jane Doe's client", "claude-ai", "cursor"):
        stats.count_client(n)
    day = next(iter(stats.snapshot()["days"].values()))
    assert day["clients"] == {"other": 2, "claude": 1, "cursor": 1}
    text = (tmp_path / "u.json").read_text(encoding="utf-8")
    assert "SECRETMARKER" not in text and "Jane" not in text


def test_invalid_arguments_give_400_and_count_as_errors(tmp_path):
    """N3: invalid numbers are refused with a message (no NaN, no 500) and counted as errors."""
    from elastocard.usage import UsageStats

    stats = UsageStats(tmp_path / "u.json", flush_every=0.0)
    with TestClient(hosted.build_app(stats=stats), raise_server_exceptions=False) as c:
        bad = [{"model": "neo_hookean", "params": {"C10": 0.3}, "stretch_min": -1, "stretch_max": 1e9},
               {"model": "neo_hookean", "params": {"C10": 0.3}, "stretch_min": 2.0, "stretch_max": 1.5},
               {"model": "neo_hookean", "params": {"C10": float("nan")}}]
        for args in bad:
            r = c.post("/api/v1/check_stability", content=json.dumps(args))
            assert r.status_code == 400 and "error" in r.json(), (args, r.status_code)
        r = c.post("/api/v1/export_card", content=json.dumps({"model": "neo_hookean", "params": {"C10": "x"},
                                                              "format": "abaqus"}))
        assert r.status_code == 400
        s = c.get("/stats").json()
    assert s["errors_total"] == 4


def test_get_mcp_is_405(client):
    """N4: no idle SSE stream on GET /mcp in stateless hosted mode."""
    r = client.get("/mcp", headers={"accept": "text/event-stream"})
    assert r.status_code == 405


def test_chunked_oversize_body_is_413(client):
    """N8: a body over the limit without Content-Length gets 413, not 500 / 400."""
    def gen():
        for _ in range(hosted.MAX_BODY // 10_000 + 2):
            yield b" " * 10_000

    for path in ("/mcp", "/api/v1/fit_curves"):
        r = client.post(path, headers=H, content=gen())
        assert r.status_code == 413, path


def test_http_binds_localhost_by_default():
    """Re-check N9: a local --http run serves this machine only; the container passes --host 0.0.0.0."""
    from pathlib import Path

    from elastocard.mcp_server import parse_args

    assert parse_args(["--http"]).host == "127.0.0.1"
    docker = (Path(__file__).resolve().parents[1] / "deploy" / "hf-space" / "Dockerfile").read_text(encoding="utf-8")
    assert '"--host", "0.0.0.0"' in docker
