#!/usr/bin/env python3
"""Cost-reduction study on real Binance data: can geometry make the edge pay?

    python3 scripts/cost_reduction_study.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT \
        --out ../reports/cost_reduction

Costs are a fixed number of basis points per leg, so their weight in R is
``bps * price / stop_distance``.  Two levers shrink it without touching the fee
schedule: a wider stop (``--stops``) and a slower bar (``--tfs``), whose sigma
and therefore stop distance is larger.  Both also change the trade itself, so
the study reports gross R next to net R: a lever only helps if net rises
without gross falling by as much.

Every run uses the honest fill (``limit_fill_at_touch_minute``), the flow veto
(balanced, explosive) and the 30-day trend filter, i.e. the best configuration
of docs/ENGINE_FILL_FIX.md.  Three fee tiers are run on every geometry:

* ``low``      taker 2 bp / maker 1 bp (the study default, a high VIP tier)
* ``retail``   taker 5 bp / maker 2 bp (Binance USD-M futures, VIP 0)
* ``zero``     no fee, no slippage, no impact: the ceiling any cost work can reach

One CSV row per trade is written to ``<out>/trades.csv`` and a pooled summary
(mean, t, halves, per symbol) to ``<out>/summary.json``.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

TIERS = {"low": (2.0, 1.0, 2.0, True), "retail": (5.0, 2.0, 2.0, True), "zero": (0.0, 0.0, 0.0, False)}


def _run_symbol(job: tuple[str, str, list[int], list[float], list[str]]) -> list[dict[str, Any]]:
    sym, path, tfs, stops, tiers = job
    from app import cli
    from engine import backtest as BT
    from engine import signals as S
    from engine.exits import ExitConfig

    rows: list[dict[str, Any]] = []
    for tf in tfs:
        argv = ["backtest", "--feed", f"csv:{path}", "--tf", str(tf)]
        args = cli.build_parser().parse_args(argv)
        res = cli._build(args, cohort=True)
        curves = res.stats.get("cohort_curves", {})
        for stop in stops:
            for tier in tiers:
                taker, maker, slip, impact = TIERS[tier]
                args.commission_bps, args.maker_bps, args.slippage_bps = taker, maker, slip
                rcfg = cli._risk_config(args, res)
                if not impact:
                    rcfg.costs.impact_coeff = 0.0
                    rcfg.costs.funding_bps_per_day = 0.0
                scfg = S.SignalConfig(min_edge_score=0.45, f_flow_state=True,
                                      flow_veto_states=("balanced", "explosive"),
                                      f_trend_regime=True, trend_lookback_days=30)
                # a wider stop must not be clamped back to the 1.6% ceiling
                xcfg = ExitConfig(stop_mode="sigma", stop_sigma_mult=stop,
                                  max_stop_pct=max(1.6, 1.6 * stop / 4.4))
                r = BT.run_backtest(res, signal_cfg=scfg, risk_cfg=rcfg, exit_cfg=xcfg,
                                    bt_cfg=BT.BacktestConfig(entry_mode="signal"),
                                    cohort_curves=curves)
                for t in r.trades:
                    if t.risk_cash <= 0:
                        continue
                    rows.append({"symbol": sym, "tf": tf, "stop": stop, "tier": tier,
                                 "entry_ts": t.entry_ts, "side": "long" if t.side > 0 else "short",
                                 "exit_reason": t.exit_reason,
                                 "stop_pct": 100.0 * t.risk_cash / max(t.notional, 1e-12),
                                 "r_gross": t.gross_pnl / t.risk_cash, "r_net": t.r_multiple,
                                 "r_fee": t.commission_cost / t.risk_cash,
                                 "r_slip": t.slippage_cost / t.risk_cash})
        print(f"[{sym}] tf {tf} done", flush=True)
    return rows


def _stats(xs: list[float]) -> dict[str, float]:
    n = len(xs)
    if n < 2:
        return {"n": n}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    h = n // 2
    return {"n": n, "mean": m, "t": m / (sd / math.sqrt(n)) if sd > 0 else 0.0,
            "h1": sum(xs[:h]) / h, "h2": sum(xs[h:]) / (n - h)}


def summarise(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    keys = sorted({(r["tf"], r["stop"], r["tier"]) for r in rows})
    for tf, stop, tier in keys:
        sel = sorted((r for r in rows if (r["tf"], r["stop"], r["tier"]) == (tf, stop, tier)),
                     key=lambda r: r["entry_ts"])
        net = _stats([r["r_net"] for r in sel])
        rec = {"tf": tf, "stop": stop, "tier": tier, **{f"net_{k}": v for k, v in net.items()},
               "gross": sum(r["r_gross"] for r in sel) / len(sel),
               "fee_r": sum(r["r_fee"] for r in sel) / len(sel),
               "slip_r": sum(r["r_slip"] for r in sel) / len(sel),
               "stop_pct": sum(r["stop_pct"] for r in sel) / len(sel),
               "by_symbol": {s: _stats([r["r_net"] for r in sel if r["symbol"] == s]).get("mean")
                             for s in sorted({r["symbol"] for r in sel})}}
        out.append(rec)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--tfs", default="60,120,240")
    ap.add_argument("--stops", default="4.4,6.6,8.8")
    ap.add_argument("--tiers", default="low,retail,zero")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="../reports/cost_reduction")
    a = ap.parse_args(argv)
    tfs = [int(x) for x in a.tfs.split(",")]
    stops = [float(x) for x in a.stops.split(",")]
    tiers = [x.strip() for x in a.tiers.split(",")]
    jobs = []
    for s in a.symbols.split(","):
        p = os.path.join(a.data_dir, f"{s.strip()}_1m.csv.gz")
        if not os.path.exists(p):           # fetch_binance names a ranged download by its dates
            import glob
            hits = sorted(glob.glob(os.path.join(a.data_dir, f"{s.strip()}_1m_*.csv.gz")))
            p = hits[-1] if hits else p
        if os.path.exists(p):
            jobs.append((s.strip(), p, tfs, stops, tiers))
        else:
            print(f"skip {s}: no data")
    rows: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for part in ex.map(_run_symbol, jobs):
            rows.extend(part)
    os.makedirs(a.out, exist_ok=True)
    with open(os.path.join(a.out, "trades.csv"), "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    summ = summarise(rows)
    with open(os.path.join(a.out, "summary.json"), "w") as fh:
        json.dump(summ, fh, indent=1)
    print(f"{'tf':>4} {'stop':>5} {'tier':7} {'n':>5} {'gross':>7} {'net':>7} {'t':>5} {'h1':>7} {'h2':>7} "
          f"{'fee':>6} {'slip':>6} {'stop%':>6}")
    for r in summ:
        print(f"{r['tf']:4d} {r['stop']:5.1f} {r['tier']:7} {r['net_n']:5d} {r['gross']:+7.3f} {r['net_mean']:+7.3f} "
              f"{r['net_t']:+5.1f} {r['net_h1']:+7.3f} {r['net_h2']:+7.3f} {r['fee_r']:6.3f} {r['slip_r']:6.3f} "
              f"{r['stop_pct']:6.2f}  " + " ".join(f"{k[:3]}{v:+.3f}" for k, v in r["by_symbol"].items() if v is not None))
    return 0


if __name__ == "__main__":
    sys.exit(main())
