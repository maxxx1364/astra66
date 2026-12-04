#!/usr/bin/env python3
"""Can a hedge-locked loss be unwound by trading between levels?

    python3 scripts/hedge_cycles_study.py --trades-dir ../reports/dec/vt --out ../reports/hedge_cycles

The study takes every trade in the strategy's own blotters (``*_trades.csv``)
that hit its initial stop at a full loss.  It replays the 14 days after the
stop with :func:`engine.hedge_cycles.run` under a small grid of variants,
declared here before any run:

* swing strength ``k`` in {3, 5}: which swings count as levels;
* ``breakdown_buffer_r`` in {0.25, 0.5}: how far a support may break before
  re-hedging;
* ``target_mode`` in {resistance, lock}: where to re-hedge after a bounce.

Each variant also runs as a **random-level control**: the same rules with
every level moved by U(0.5, 1.5) x ATR in a random direction.  The variant is
**chosen on the first half** of the sample, where the trade's lock falls
before ``--split``.  It is then **judged on the second half**, against its own
control and against simply taking the stop (0 R).  Writes JSON and a Markdown
summary for the CI job page.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import datetime as dt
import glob
import itertools
import json
import math
import os
import random
import sys
import zlib
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import flow_state as fs                                # noqa: E402
from engine import hedge_cycles as hc                              # noqa: E402
from engine.feeds import CsvFeed                                   # noqa: E402


def summ(xs: list[float]) -> dict[str, Any]:
    n = len(xs)
    if n == 0:
        return {"n": 0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": m, "se": sd / math.sqrt(n) if n > 1 else None,
            "worst": min(xs), "best": max(xs), "pos": sum(1 for x in xs if x > 0) / n}


def grid() -> list[hc.CycleConfig]:
    return [hc.CycleConfig(swing_k=k, breakdown_buffer_r=b, target_mode=t)
            for k, b, t in itertools.product((3, 5), (0.25, 0.5), ("resistance", "lock"))]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trades-dir", default="../reports/dec/vt")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--split", default="2025-06-01")
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--out", default="../reports/hedge_cycles")
    a = ap.parse_args()
    cut = int(dt.datetime.fromisoformat(a.split).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    os.makedirs(a.out, exist_ok=True)
    configs = grid()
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
        mins = CsvFeed(os.path.join(a.data_dir, f"{sym}_1m.csv.gz")).load()
        bars = fs.flow_bars(mins, 60)
        mts = [m.ts for m in mins]
        span = [(bisect.bisect_left(mts, b.ts), bisect.bisect_left(mts, b.ts + 3_600_000)) for b in bars]
        views = {1: hc.View(bars, mins, span, mirror=False, tf_minutes=60),
                 -1: hc.View(bars, mins, span, mirror=True, tf_minutes=60)}
        del mins, mts
        for t in stopped:
            side = 1 if t["side"].lower() == "long" else -1
            lock_ts = int(float(t["exit_ts"]))
            kw = dict(entry=float(t["entry_price"]), risk=float(t["risk_cash"]) / float(t["qty"]),
                      lock_ts=lock_ts, lock_price=float(t["avg_exit_price"]))
            half = "IS" if lock_ts < cut else "OOS"
            for ci, cfg in enumerate(configs):
                for control in (False, True):
                    c2 = hc.CycleConfig(**{**cfg.__dict__, "level_noise_atr": 1.0 if control else 0.0})
                    rng = random.Random(zlib.crc32(f"{a.seed}|{sym}|{lock_ts}|{ci}".encode()))
                    r = hc.run(views[side], cfg=c2, rng=rng, **kw)
                    rows.append({"symbol": sym, "side": side, "half": half, "config": ci,
                                 "control": control, "r0": float(t["r_multiple"]), **r})
        print(f"[{sym}] {len(trades)} trades, {len(stopped)} stopped at a full initial loss")
        del views

    def pick(ci: int, control: bool, half: str | None = None) -> list[dict[str, Any]]:
        return [r for r in rows if r["config"] == ci and r["control"] == control
                and (half is None or r["half"] == half)]

    table = []
    for ci, cfg in enumerate(configs):
        real, ctrl = pick(ci, False), pick(ci, True)
        oc: dict[str, int] = {}
        for r in real:
            oc[r["outcome"]] = oc.get(r["outcome"], 0) + 1
        table.append({
            "config": ci, "label": cfg.label(),
            "is": summ([r["delta_r"] for r in pick(ci, False, "IS")]),
            "oos": summ([r["delta_r"] for r in pick(ci, False, "OOS")]),
            "all": summ([r["delta_r"] for r in real]),
            "gross_all": summ([r["gross_delta_r"] for r in real]),
            "cost_all": summ([r["cost_r"] for r in real]),
            "control_is": summ([r["delta_r"] for r in pick(ci, True, "IS")]),
            "control_oos": summ([r["delta_r"] for r in pick(ci, True, "OOS")]),
            "control_all": summ([r["delta_r"] for r in ctrl]),
            "outcomes": oc,
            "recovered_share": oc.get("recovered", 0) / len(real) if real else None,
            "mean_cycles": sum(r["cycles"] for r in real) / len(real) if real else None,
            "mean_days": sum(r["days"] for r in real) / len(real) if real else None,
        })
    best = max(table, key=lambda x: x["is"].get("mean", -1e9))
    n_all = len(all_r)
    sel_rows = pick(best["config"], False)
    strategy = {"trades": n_all, "mean_r": sum(all_r) / n_all if n_all else None,
                "mean_r_with_selected": (sum(all_r) + sum(r["delta_r"] for r in sel_rows)) / n_all if n_all else None,
                "locked_trades": len(sel_rows)}
    rep = {"args": vars(a), "grid": [c.__dict__ for c in configs], "table": table,
           "selected_on_first_half": best["label"], "selected": best, "strategy": strategy}
    with open(os.path.join(a.out, "hedge_cycles_rows.json"), "w") as fh:
        json.dump(rows, fh, default=float)
    with open(os.path.join(a.out, "hedge_cycles_study.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=float)

    def f(s: dict[str, Any]) -> str:
        return "—" if not s.get("n") else f"{s['mean']:+.3f} ±{(s['se'] or 0):.3f} (n={s['n']})"
    lines = ["## Hedge-lock unwinding between levels", "",
             f"Trades: `{a.trades_dir}` · split `{a.split}` · ΔR = change vs taking the stop "
             "(0 = no better, no worse).", "",
             "| variant | first half ΔR | second half ΔR | control (random levels), 2nd half | recovered | "
             "gross / cost (all) | worst |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for t in table:
        mark = " **← chosen on 1st half**" if t is best else ""
        lines.append(f"| {t['label']}{mark} | {f(t['is'])} | {f(t['oos'])} | {f(t['control_oos'])} | "
                     f"{100 * (t['recovered_share'] or 0):.0f}% | {t['gross_all'].get('mean', 0):+.3f} / "
                     f"{t['cost_all'].get('mean', 0):.3f} | {t['all'].get('worst', 0):+.2f} |")
    s = strategy
    lines += ["", f"Chosen variant on the second half: **{f(best['oos'])}** vs its random-level control "
              f"{f(best['control_oos'])}.", "",
              f"Whole strategy: {s['trades']} trades, mean R {s['mean_r']:+.4f} → with the chosen "
              f"unwinding on {s['locked_trades']} stopped trades: **{s['mean_r_with_selected']:+.4f}**.", ""]
    verdict = ("✅ the chosen variant beats both the stop and its control on the second half"
               if best["oos"].get("mean", -1) > 0 and best["oos"]["mean"] > best["control_oos"].get("mean", 0)
               else "❌ no variant beats simply taking the stop on unseen data")
    lines += [f"> {verdict}", ""]
    with open(os.path.join(a.out, "SUMMARY.md"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
