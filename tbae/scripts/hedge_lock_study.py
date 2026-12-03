#!/usr/bin/env python3
"""Would hedge-locking stopped trades have helped the TBAE strategy?

    python3 scripts/hedge_lock_study.py --trades-dir ../reports/dec/veto --out ../reports/hedge_lock

Takes the strategy's own trade blotters (``*_trades.csv`` from ``app.cli
backtest --trades-csv``) and, for every trade that hit its **initial stop at a
loss with no target filled** — the case the idea is about — replays the
minutes after the stop with :func:`engine.hedge_lock.simulate`.

Cues come from the same run: the TBAE flow state of each 1h bar (known at its
close) and the strategy's own later entries on the same symbol.

Variants, all declared here before the run:

* ``both`` (default config): flow cue or signal cue, recover to 0 R;
* ``flow`` and ``signal``: one cue at a time;
* ``target+0.5``: recover to +0.5 R instead of 0;
* ``swap2``: as ``both`` with 2 bp/day/leg swap (a forex/CFD/gold broker);
* ``random``: the unlock comes at a **random minute** inside the same lock
  window as the ``both`` cue — the control.  A cue is only worth something
  if it beats unlocking at random.

Every row reports the change in R versus simply taking the stop, for the
hedge and for the equivalent close-and-re-enter.  The two halves of the
sample are split at ``--split``.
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
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import flow_state as fs                                # noqa: E402
from engine import hedge_lock as hl                                # noqa: E402
from engine.feeds import CsvFeed                                   # noqa: E402

H = 3_600_000


def summ(xs: list[float]) -> dict[str, Any]:
    n = len(xs)
    if not n:
        return {"n": 0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": m, "se": sd / math.sqrt(n) if n > 1 else None,
            "pos": sum(1 for x in xs if x > 0) / n, "min": min(xs), "sum": sum(xs)}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--trades-dir", default="../reports/dec/veto")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--split", default="2025-06-01")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="../reports/hedge_lock")
    a = ap.parse_args()
    cut = int(dt.datetime.fromisoformat(a.split).replace(tzinfo=dt.timezone.utc).timestamp() * 1000)
    rng = random.Random(a.seed)
    os.makedirs(a.out, exist_ok=True)
    variants = {
        "both": hl.HedgeConfig(),
        "flow": hl.HedgeConfig(unlock_on_signal=False),
        "signal": hl.HedgeConfig(unlock_states=()),
        "target+0.5": hl.HedgeConfig(target_r=0.5),
        "swap2": hl.HedgeConfig(swap_bps_day_per_leg=2.0),
    }
    rows: list[dict[str, Any]] = []
    all_trades: list[dict[str, Any]] = []
    for path in sorted(glob.glob(os.path.join(a.trades_dir, "*_trades.csv"))):
        sym = os.path.basename(path).split("_")[0]
        trades = list(csv.DictReader(open(path)))
        if not trades:
            continue
        mins = CsvFeed(os.path.join(a.data_dir, f"{sym}_1m.csv.gz")).load()
        mts = [m.ts for m in mins]
        bars = fs.flow_bars(mins, 60)
        ns = [SimpleNamespace(ts=b.ts, tf=60, open=b.open, high=b.high, low=b.low, close=b.close,
                              volume=b.volume, taker_buy_volume=(b.volume + b.delta) / 2) for b in bars]
        states = [(b.ts + H, st) for b, st in zip(bars, fs.states_for_bars(ns))]
        signals = [(int(float(t["entry_ts"])), 1 if t["side"].lower() == "long" else -1) for t in trades]
        n_q = 0
        for t in trades:
            r0 = float(t["r_multiple"])
            all_trades.append({"symbol": sym, "entry_ts": int(float(t["entry_ts"])), "r": r0})
            if not (t["exit_reason"].startswith("stop") and t["tranches_filled"] == "0" and r0 < 0):
                continue
            qty = float(t["qty"])
            if qty <= 0:
                continue
            n_q += 1
            side = 1 if t["side"].lower() == "long" else -1
            base = {"symbol": sym, "side": side, "r0": r0, "lock_ts": int(float(t["exit_ts"])),
                    "half": "IS" if int(float(t["entry_ts"])) < cut else "OOS"}
            kw = dict(side=side, entry=float(t["entry_price"]), risk=float(t["risk_cash"]) / qty,
                      lock_ts=base["lock_ts"], lock_price=float(t["avg_exit_price"]), minutes=mins,
                      minute_ts=mts)
            for name, cfg in variants.items():
                res = hl.simulate(states=states, signals=signals, cfg=cfg, **kw)
                rows.append({**base, "variant": name, "outcome": res.outcome, "cue": res.cue,
                             "gross_r": res.gross_r, "hedge_r": res.hedge_r, "reentry_r": res.reentry_r,
                             "locked_h": res.locked_hours})
                if name == "both" and res.unlock_ts is not None:
                    span = max(60_000, res.unlock_ts - base["lock_ts"])
                    for _ in range(3):
                        fake = base["lock_ts"] + 60_000 + rng.randrange(span)
                        rr = hl.simulate(states=[], signals=[(fake, side)],
                                         cfg=hl.HedgeConfig(unlock_states=()), **kw)
                        rows.append({**base, "variant": "random", "outcome": rr.outcome, "cue": "random",
                                     "gross_r": rr.gross_r, "hedge_r": rr.hedge_r,
                                     "reentry_r": rr.reentry_r, "locked_h": rr.locked_hours})
        print(f"[{sym}] {len(trades)} trades, {n_q} stopped at a full initial loss")
        del mins

    rep: dict[str, Any] = {"args": vars(a), "variants": {}, "strategy": {}}
    for name in list(variants) + ["random"]:
        vr = [r for r in rows if r["variant"] == name]
        out: dict[str, Any] = {}
        for half in ("ALL", "IS", "OOS"):
            sub = [r for r in vr if half == "ALL" or r["half"] == half]
            out[half] = {"hedge": summ([r["hedge_r"] for r in sub]),
                         "reentry": summ([r["reentry_r"] for r in sub])}
        oc: dict[str, int] = {}
        for r in vr:
            oc[r["outcome"]] = oc.get(r["outcome"], 0) + 1
        out["outcomes"] = oc
        out["mean_locked_h"] = sum(r["locked_h"] for r in vr) / len(vr) if vr else None
        out["by_cue"] = {c: summ([r["hedge_r"] for r in vr if r["cue"] == c])
                         for c in sorted({str(r["cue"]) for r in vr})}
        out["recovered_share"] = oc.get("recovered", 0) / len(vr) if vr else None
        rep["variants"][name] = out
    base_sum = sum(t["r"] for t in all_trades)
    both = [r for r in rows if r["variant"] == "both"]
    rep["strategy"] = {"n_trades": len(all_trades), "sum_r": base_sum,
                       "mean_r": base_sum / len(all_trades) if all_trades else None,
                       "n_locked": len(both),
                       "sum_r_with_hedge": base_sum + sum(r["hedge_r"] for r in both),
                       "mean_r_with_hedge": (base_sum + sum(r["hedge_r"] for r in both)) / len(all_trades)}
    with open(os.path.join(a.out, "hedge_lock_study.json"), "w") as fh:
        json.dump(rep, fh, indent=1, default=float)
    with open(os.path.join(a.out, "hedge_lock_rows.json"), "w") as fh:
        json.dump(rows, fh, default=float)

    f = lambda s: (f"n={s['n']:4d} ΔR={s['mean']:+.3f}±{(s['se'] or 0):.3f} >0:{s['pos']*100:4.0f}% "    # noqa: E731
                   f"worst={s['min']:+.2f}") if s.get("n") else "n=0"
    for name, v in rep["variants"].items():
        print(f"\n== {name}   outcomes={v['outcomes']}  recovered={100 * (v['recovered_share'] or 0):.0f}%  "
              f"mean locked={v['mean_locked_h']:.0f}h")
        for half in ("ALL", "IS", "OOS"):
            print(f"   {half:3s} hedge    {f(v[half]['hedge'])}")
            print(f"   {half:3s} re-entry {f(v[half]['reentry'])}")
        print("   by cue: " + "  ".join(f"{c}: {f(s)}" for c, s in v["by_cue"].items()))
    s = rep["strategy"]
    print(f"\nSTRATEGY  {s['n_trades']} trades  mean R {s['mean_r']:+.4f}  ->  with hedge-lock on "
          f"{s['n_locked']} stopped trades: {s['mean_r_with_hedge']:+.4f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
