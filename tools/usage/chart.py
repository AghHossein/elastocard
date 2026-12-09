"""Weekly usage chart from usage/usage.csv (written by collect.py).

    python tools/usage/chart.py [--csv usage/usage.csv] [--out usage/weekly.png]

Top panel: weekly sums of daily series (complete weeks only) (PyPI downloads, GitHub views and clones, hosted-server calls).
Bottom panel: latest snapshot per week (GitHub stars and forks, Hugging Face 30-day downloads).
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FLOWS = [("pypi", "downloads", "PyPI downloads"), ("github", "views", "GitHub views"),
         ("github", "clones", "GitHub clones"), ("server", "calls", "hosted server calls")]
STOCKS = [("github", "stargazers_count", "GitHub stars"), ("github", "forks_count", "GitHub forks"),
          ("huggingface", "downloads_30d", "HF downloads (30 d)")]


def week(day: str) -> dt.date:
    d = dt.date.fromisoformat(day)
    return d - dt.timedelta(days=d.weekday())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--csv", default="usage/usage.csv")
    ap.add_argument("--out", default="usage/weekly.png")
    a = ap.parse_args()
    rows = list(csv.DictReader(open(a.csv, newline="", encoding="utf-8")))
    flow, stock = defaultdict(lambda: defaultdict(float)), defaultdict(dict)
    for r in rows:
        key = (r["source"], r["metric"])
        if any(key == (s, m) for s, m, _ in FLOWS):
            flow[key][week(r["date"])] += float(r["value"])
        if any(key == (s, m) for s, m, _ in STOCKS):
            stock[key][r["date"]] = float(r["value"])
    this_week = week(dt.date.today().isoformat())
    for ser in flow.values():
        ser.pop(this_week, None)  # the current week is incomplete
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True)
    for s, m, label in FLOWS:
        ser = flow.get((s, m))
        if ser:
            ws = sorted(ser)
            ax1.plot(ws, [ser[w] for w in ws], marker="o", label=label)
    ax1.set_ylabel("per week")
    ax1.legend(frameon=False)
    for s, m, label in STOCKS:
        ser = stock.get((s, m))
        if ser:
            last = {}
            for day in sorted(ser):
                last[week(day)] = ser[day]
            ws = sorted(last)
            ax2.plot(ws, [last[w] for w in ws], marker="s", label=label)
    ax2.set_ylabel("level (end of week)")
    ax2.legend(frameon=False)
    ax1.set_title("elastocard usage")
    for ax in (ax1, ax2):
        ax.spines[["top", "right"]].set_visible(False)
    fig.autofmt_xdate()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(a.out, dpi=130)
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
