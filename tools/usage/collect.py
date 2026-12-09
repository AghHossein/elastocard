"""Collect elastocard usage counters into one long-format CSV (date, source, metric, value).

    python tools/usage/collect.py [--csv usage/usage.csv]

Sources (each is skipped with a message if unavailable):
- PyPI downloads per day (pypistats.org, without mirrors; pypistats keeps 180 days and updates once a day)
- GitHub stars, forks, watchers, open issues (snapshot) and traffic views/clones per day
  (the traffic API keeps only 14 days, so run this daily; needs GITHUB_TOKEN with push access to the repo)
- Official MCP Registry: listed versions (snapshot; the registry publishes no download counts)
- Hugging Face dataset downloads (rolling 30-day count reported by the Hub API; snapshot)
- Hosted server /stats (calls per day and per tool), if ELASTOCARD_STATS_URL is set

Re-running is safe: rows are keyed by (date, source, metric) and the newest value wins, so daily series
already archived are kept when they drop out of the 14-day GitHub window.
Environment: GITHUB_TOKEN, ELASTOCARD_STATS_URL, ELASTOCARD_HF_DATASET (default AghHossein/elastocard-library).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

PACKAGE = "elastocard"
REPO = "AghHossein/elastocard"
UA = {"User-Agent": "elastocard-usage-collector"}


def get(url, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def pypi(pkg):
    d = get(f"https://pypistats.org/api/packages/{pkg}/overall?mirrors=false")
    return [(row["date"], "pypi", "downloads", row["downloads"]) for row in d["data"]
            if row.get("category") == "without_mirrors"]


def github(repo, today):
    tok = os.environ.get("GITHUB_TOKEN")
    h = {"Accept": "application/vnd.github+json", **({"Authorization": f"Bearer {tok}"} if tok else {})}
    r = get(f"https://api.github.com/repos/{repo}", h)
    rows = [(today, "github", k, r[k]) for k in ("stargazers_count", "forks_count", "subscribers_count",
                                                  "open_issues_count")]
    if not tok:
        print("github: no GITHUB_TOKEN, traffic skipped", file=sys.stderr)
        return rows
    for kind in ("views", "clones"):
        t = get(f"https://api.github.com/repos/{repo}/traffic/{kind}?per=day", h)
        for x in t[kind]:
            day = x["timestamp"][:10]
            rows += [(day, "github", f"{kind}", x["count"]), (day, "github", f"{kind}_unique", x["uniques"])]
    return rows


def mcp_registry(today):
    d = get("https://registry.modelcontextprotocol.io/v0/servers?search=elastocard")
    servers = d.get("servers", [])
    return [(today, "mcp_registry", "listed_versions", len(servers))]


def huggingface(today):
    ds = os.environ.get("ELASTOCARD_HF_DATASET", "AghHossein/elastocard-library")
    d = get(f"https://huggingface.co/api/datasets/{ds}?expand[]=downloads&expand[]=likes")
    return [(today, "huggingface", "downloads_30d", d.get("downloads", 0)),
            (today, "huggingface", "likes", d.get("likes", 0))]


def server_stats(today):
    url = os.environ.get("ELASTOCARD_STATS_URL")
    if not url:
        print("server: ELASTOCARD_STATS_URL not set, skipped", file=sys.stderr)
        return []
    d = get(url)
    rows = [(day, "server", "calls", n) for day, n in (d.get("calls_by_day") or {}).items()]
    rows += [(today, "server", f"calls_total_{tool}", n) for tool, n in (d.get("calls_by_tool") or {}).items()]
    rows.append((today, "server", "calls_total", d.get("calls_total", 0)))
    return rows


def merge(csv_path: Path, new_rows):
    rows = {}
    if csv_path.exists():
        with open(csv_path, newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                rows[(r["date"], r["source"], r["metric"])] = r["value"]
    for day, src, metric, val in new_rows:
        rows[(day, src, metric)] = str(val)
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "source", "metric", "value"])
        for (day, src, metric), val in sorted(rows.items()):
            w.writerow([day, src, metric, val])
    return len(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", default="usage/usage.csv")
    ap.add_argument("--package", default=PACKAGE)
    ap.add_argument("--repo", default=REPO)
    a = ap.parse_args()
    today = dt.date.today().isoformat()
    rows = []
    for name, fn in (("pypi", lambda: pypi(a.package)), ("github", lambda: github(a.repo, today)),
                     ("mcp_registry", lambda: mcp_registry(today)), ("huggingface", lambda: huggingface(today)),
                     ("server", lambda: server_stats(today))):
        try:
            got = fn()
            rows += got
            print(f"{name}: {len(got)} rows")
        except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as ex:
            print(f"{name}: skipped ({ex})", file=sys.stderr)
    n = merge(Path(a.csv), rows)
    print(f"{a.csv}: {n} rows in total")


if __name__ == "__main__":
    main()
