#!/usr/bin/env python3
"""Resolve hedge-locked losses with the system's proven edges (trend, flow).

    python3 scripts/recovery_lab_study.py --trades-dir ../reports/dec/vt --out ../reports/recovery_lab

The study takes every trade in the strategy's blotters that hit its initial
stop at a full loss and resolves the lock with each policy of
:mod:`engine.recovery_lab`: ``trend``, ``flow``, ``flip`` and
``trend_trail``.  Each policy also runs three coin-flip controls, with the
same decision time and exits but a random direction.

For every policy the report gives the change in R versus taking the stop,
for each half of the sample (split at ``--split``) and overall, next to its
control.  It also gives the effect on the whole strategy's mean R.  A policy
counts as found only if it beats both the stop and its control in **both**
halves.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import glob
import json
import math
import os
import random
import sys
import zlib
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import recovery_lab as rl                              # noqa: E402
from engine.feeds import CsvFeed                                   # noqa: E402


def summ(xs: list[float]) -> dict[str, Any]:
    n = len(xs)
    if not n:
        return {"n": 0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": m, "se": sd / math.sqrt(n) if n > 1 else None,
            "pos": sum(1 for x in xs if x > 0) / n, "worst": min(xs), "best": max(xs)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trades-dir", default="../reports/dec/vt")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--split", default="2025-06-01")
    ap.add_argument("--controls", type=int, default=3)
    ap.add_argument("--seed", type=int, default=13)
    ap.add_argument("--out", default="../reports/recovery_lab")
    a = ap.parse_args()
    cut = int(dt.datetime.fromisoformat(a.split).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    os.makedirs(a.out, exist_ok=True)
    cfg = rl.LabConfig()
    rows: list[dict[str, Any]] = []
    all_r: list[float] = []
    for path in sorted(glob.glob(os.path.join(a.trades_dir, "*_trades.csv"))):
        sym = os.path.basename(path).split("_")[0]
        trades = list(csv.DictReader(open(path)))
        all_r += [float(t["r_multiple"]) for t in trades]
        stopped = [t for t in trades if t["exit_reason"].startswith("stop") and t["tranches_filled"] == "0"
                   and float(t["r_multiple"]) < 0 and float(t["qty"]) > 0]
        if not stopped:
            continue
        mkt = rl.build_market(CsvFeed(os.path.join(a.data_dir, f"{sym}_1m.csv.gz")).load())
        for t in stopped:
            side = 1 if t["side"].lower() == "long" else -1
            lock_ts = int(float(t["exit_ts"]))
            kw = dict(side=side, lock_ts=lock_ts, lock_price=float(t["avg_exit_price"]),
                      risk=float(t["risk_cash"]) / float(t["qty"]), cfg=cfg)
            half = "IS" if lock_ts < cut else "OOS"
            for p in rl.POLICIES:
                r = rl.resolve(mkt, p, **kw)
                rows.append({"symbol": sym, "half": half, "policy": p, "control": False, **r})
                for j in range(a.controls):
                    rng = random.Random(zlib.crc32(f"{a.seed}|{sym}|{lock_ts}|{p}|{j}".encode()))
                    c = rl.resolve(mkt, p, rng=rng, **kw)
                    rows.append({"symbol": sym, "half": half, "policy": p, "control": True, **c})
        print(f"[{sym}] {len(trades)} trades, {len(stopped)} stopped at a full initial loss")
        del mkt

    table = []
    for p in rl.POLICIES:
        real = [r for r in rows if r["policy"] == p and not r["control"]]
        ctrl = [r for r in rows if r["policy"] == p and r["control"]]
        row = {"policy": p}
        for half in ("IS", "OOS", "ALL"):
            row[half] = summ([r["delta_r"] for r in real if half == "ALL" or r["half"] == half])
            row["ctrl_" + half] = summ([r["delta_r"] for r in ctrl if half == "ALL" or r["half"] == half])
        dec = [r for r in real if r["decided"]]
        row["decided_share"] = len(dec) / len(real) if real else None
        row["kept_original_share"] = sum(1 for r in dec if r["kept"] == "original") / len(dec) if dec else None
        row["mean_wait_h"] = sum(r["wait_h"] for r in real) / len(real) if real else None
        row["found"] = all(row[h].get("mean", -1) > 0 and row[h]["mean"] > row["ctrl_" + h].get("mean", 0)
                           for h in ("IS", "OOS"))
        n_all = len(all_r)
        row["strategy_mean_r"] = sum(all_r) / n_all if n_all else None
        row["strategy_mean_r_with"] = (sum(all_r) + sum(r["delta_r"] for r in real)) / n_all if n_all else None
        table.append(row)
    rep = {"args": vars(a), "config": cfg.__dict__, "table": table}
    with open(os.path.join(a.out, "recovery_lab_study.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=float)

    def f(s: dict[str, Any]) -> str:
        return "—" if not s.get("n") else f"{s['mean']:+.3f} ±{(s['se'] or 0):.3f}"
    lines = ["## Recovery lab — resolving locked losses with trend and flow", "",
             "ΔR = change vs taking the stop. Control = same timing and exits, direction by coin flip.", "",
             "| policy | 1st half ΔR | control | 2nd half ΔR | control | kept original | strategy E[R] → with |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in table:
        lines.append(f"| {r['policy']}{' ✅' if r['found'] else ''} | {f(r['IS'])} | {f(r['ctrl_IS'])} | "
                     f"{f(r['OOS'])} | {f(r['ctrl_OOS'])} | {100 * (r['kept_original_share'] or 0):.0f}% | "
                     f"{r['strategy_mean_r']:+.4f} → {r['strategy_mean_r_with']:+.4f} |")
    found = [r["policy"] for r in table if r["found"]]
    lines += ["", ("> ✅ found: " + ", ".join(found) + " beats the stop and its control in both halves")
              if found else "> ❌ no policy beats both the stop and its coin-flip control in both halves", ""]
    with open(os.path.join(a.out, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
