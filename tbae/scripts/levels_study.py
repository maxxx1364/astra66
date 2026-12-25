#!/usr/bin/env python3
"""Where do market events happen relative to multi-timeframe highs and lows,
and how do the system's signals fare when they run into them?

Two studies on the same data (60-minute system bars, Binance 1m data):

1. **Reaction to levels.**  For every confirmed swing high / low on 1h, 4h,
   day, week and month, take the first later touch of that price.  From the
   touch, which comes first within 72 hours: a close 3 ATR(1h) beyond the
   level (break) or 3 ATR back (rejection)?  The same is measured at
   *pseudo-levels* (the high / low of ordinary, non-swing candles of the same
   timeframe) as the control: a level matters only if it rejects more often
   than a pseudo-level does.

2. **Signals against barriers.**  Every signal in the bank (the original TBAE
   signal, flow breakout FB / FB+T, plain breakout B, effort reversal ER,
   pressure continuation PC, and random entries) is traded through the
   engine.  At each entry we record, per timeframe, the room to the nearest
   level in the trade's direction (in R = stop distances), the room behind,
   and whether the entry already broke that timeframe's last swing.  Then
   win rate and mean net R by bucket.

Everything is causal: a swing counts only after the k candles that confirm it
have closed.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import glob
import json
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from engine.mtf_levels import (
    TIMEFRAMES,
    aggregate,
    levels_for_bars,
    swings,
)

ATR_N = 14
X_ATR = 3.0
HORIZON = 72
ROOM_BUCKETS = ((0.0, 1.0, "<1R"), (1.0, 2.0, "1-2R"), (2.0, 4.0, "2-4R"), (4.0, 1e9, ">=4R"))
SIGNALS = ("TBAE", "FB", "FB+T", "B", "ER", "PC", "RANDOM")


def atr_series(bars: list[Any], n: int = ATR_N) -> list[float]:
    out, prev, a = [], None, 0.0
    for i, b in enumerate(bars):
        tr = b.high - b.low if prev is None else max(b.high - b.low, abs(b.high - prev), abs(b.low - prev))
        a = tr if i == 0 else (a * (n - 1) + tr) / n
        out.append(a)
        prev = b.close
    return out


# ---------------------------------------------------------------------------- study 1
def reactions(bars: list[Any], tf: str, atr: list[float], seed: int) -> list[dict[str, Any]]:
    bar_ms = int(bars[0].tf) * 60_000
    ts = [int(b.ts) for b in bars]
    cand = aggregate(bars, tf)
    sw = swings(cand, 2)
    swing_starts = {(s.formed, s.kind) for s in sw}
    rng = random.Random(seed)
    # pseudo-levels: ordinary candles, known after the same 2-candle delay, as many as real swings
    pseudo = []
    for j in range(2, len(cand) - 2):
        c = cand[j]
        for kind, price in ((1, c.high), (-1, c.low)):
            if (c.start, kind) not in swing_starts:
                pseudo.append((price, kind, cand[j + 2].end))
    rng.shuffle(pseudo)
    pseudo = pseudo[:len(sw)]
    rows = []
    for real, items in ((True, [(s.price, s.kind, s.known) for s in sw]), (False, pseudo)):
        for price, kind, known in items:
            i0 = bisect.bisect_left(ts, known)          # first bar that opens after it is known
            if i0 >= len(bars) or i0 == 0:
                continue
            if (kind > 0 and bars[i0 - 1].close >= price) or (kind < 0 and bars[i0 - 1].close <= price):
                continue                                 # price already beyond it when it became known
            hit = None
            for i in range(i0, len(bars)):
                if (kind > 0 and bars[i].high >= price) or (kind < 0 and bars[i].low <= price):
                    hit = i
                    break
            if hit is None:
                continue
            a = atr[hit - 1] if hit > 0 else atr[hit]
            if a <= 0:
                continue
            up, dn = price + X_ATR * a, price - X_ATR * a
            outcome = "none"
            for i in range(hit, min(len(bars), hit + HORIZON)):
                c = bars[i].close
                brk = c >= up if kind > 0 else c <= dn
                rej = c <= dn if kind > 0 else c >= up
                if brk:
                    outcome = "break"
                    break
                if rej:
                    outcome = "reject"
                    break
            rows.append({"tf": tf, "real": real, "kind": "high" if kind > 0 else "low", "outcome": outcome,
                         "wait_bars": hit - i0, "ts": ts[hit] + bar_ms * 0})
    return rows


# ---------------------------------------------------------------------------- study 2
def _features(bars, lv, idx_for_ts, t) -> dict[str, Any]:
    i = idx_for_ts(t.entry_ts)
    if i < 0:
        return {}
    stop = t.risk_cash / t.qty if t.qty > 0 else 0.0
    if stop <= 0:
        return {}
    e, side, c = t.entry_price, t.side, bars[i].close
    f: dict[str, Any] = {}
    nearest, near_tf = None, ""
    for tf in TIMEFRAMES:
        L = lv[tf][i]
        ahead = L.above if side > 0 else L.below
        behind = L.below if side > 0 else L.above
        room = (ahead - e) * side / stop if ahead is not None else None
        back = (e - behind) * side / stop if behind is not None else None
        if room is not None and room < 0:
            room = 0.0
        f[f"room_{tf}"] = room
        f[f"back_{tf}"] = back
        if L.last_hi is None or L.last_lo is None:
            state = "na"
        elif (side > 0 and c > L.last_hi) or (side < 0 and c < L.last_lo):
            state = "broke"                      # entering with a fresh break of this timeframe's box
        elif (side > 0 and c < L.last_lo) or (side < 0 and c > L.last_hi):
            state = "against"                    # box broken the other way, trade fades it
        else:
            state = "inside"
        f[f"state_{tf}"] = state
        if room is not None and (nearest is None or room < nearest):
            nearest, near_tf = room, tf
    f["room_min"], f["room_min_tf"] = nearest, near_tf
    return f


def _run_symbol(job: tuple[str, str, float, int, int, bool]) -> dict[str, Any]:
    sym, path, stop_sigma, swing_k, memory, do_react = job
    import flow_entry_study as fe

    from app import cli
    from engine import backtest as BT
    from engine.exits import ExitConfig
    from engine.flow_state import blocks_for_bars
    from engine.trend_regime import trend_sign_for_bars

    args = cli.build_parser().parse_args(["backtest", "--feed", f"csv:{path}", "--tf", "60"])
    args.commission_bps, args.maker_bps, args.slippage_bps = 2.0, 1.0, 2.0
    res = cli._build(args, cohort=True)
    curves = res.stats.get("cohort_curves", {})
    rcfg = cli._risk_config(args, res)
    bars = res.bars
    atr = atr_series(bars)
    lv = {tf: levels_for_bars(bars, tf, swing_k, memory) for tf in TIMEFRAMES}
    bar_ms = int(bars[0].tf) * 60_000
    closes = [int(b.ts) + bar_ms for b in bars]

    def idx_for_ts(t_ms: int) -> int:                       # last bar closed at or before t_ms
        return bisect.bisect_right(closes, t_ms) - 1

    xcfg = ExitConfig(stop_mode="sigma", stop_sigma_mult=stop_sigma, max_stop_pct=max(1.6, 1.6 * stop_sigma / 4.4))
    blocks = blocks_for_bars(bars)
    trend = trend_sign_for_bars(bars, 30)
    cands = fe.candidate_entries(bars, blocks, trend, 20)
    decision = [i for i in range(1, len(blocks)) if blocks[i] is not None and blocks[i] is not blocks[i - 1]]
    entries = {"FB": cands["FB"], "FB+T": cands["FB+T"], "B": cands["B"], "ER": cands["ER"], "PC": cands["PC"],
               "RANDOM": fe.control_entries(decision, len(cands["FB"]), 4242)}

    trades: list[dict[str, Any]] = []

    def collect(name: str, r: Any) -> None:
        for t in r.trades:
            if t.risk_cash <= 0:
                continue
            f = _features(bars, lv, idx_for_ts, t)
            if not f:
                continue
            trades.append({"symbol": sym, "signal": name, "entry_ts": t.entry_ts,
                           "side": t.side, "r_net": t.r_multiple, "peak_r": t.peak_r,
                           "exit_reason": t.exit_reason, **f})

    collect("TBAE", BT.run_backtest(res, risk_cfg=rcfg, exit_cfg=xcfg, cohort_curves=curves))
    for name, ent in entries.items():
        collect(name, BT.run_backtest(res, risk_cfg=rcfg, exit_cfg=xcfg, cohort_curves=curves,
                                      bt_cfg=BT.BacktestConfig(entry_mode="external", external_entries=ent)))
    react = []
    for k, tf in enumerate(TIMEFRAMES if do_react else ()):
        react += [{"symbol": sym, **r} for r in reactions(bars, tf, atr, 7 + k)]
    print(f"[{sym}] trades {len(trades)}  touches {len(react)}", flush=True)
    return {"trades": trades, "react": react}


# ---------------------------------------------------------------------------- reporting
def _st(xs: list[float]) -> dict[str, float]:
    n = len(xs)
    if n == 0:
        return {"n": 0, "win": 0.0, "mean": 0.0, "t": 0.0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "win": 100.0 * sum(1 for x in xs if x > 0) / n, "mean": m,
            "t": m / (sd / math.sqrt(n)) if sd > 0 else 0.0}


def summarise(trades: list[dict[str, Any]], react: list[dict[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {"reaction": {}, "signals": {}}
    for tf in TIMEFRAMES:
        for kind in ("high", "low"):
            rec = {}
            for real in (True, False):
                sel = [r for r in react if r["tf"] == tf and r["kind"] == kind and r["real"] == real]
                dec = [r for r in sel if r["outcome"] != "none"]
                rej = sum(1 for r in dec if r["outcome"] == "reject")
                rec["real" if real else "pseudo"] = {"n": len(sel), "decided": len(dec),
                                                     "reject_pct": 100.0 * rej / len(dec) if dec else 0.0}
            out["reaction"][f"{tf}/{kind}"] = rec
    for sig in SIGNALS:
        sel = [t for t in trades if t["signal"] == sig]
        if not sel:
            continue
        s: dict[str, Any] = {"all": _st([t["r_net"] for t in sel]), "room": {}, "state": {}, "nearest_tf": {}}
        for tf in TIMEFRAMES:
            s["room"][tf] = {}
            for lo, hi, lab in ROOM_BUCKETS:
                s["room"][tf][lab] = _st([t["r_net"] for t in sel
                                          if t[f"room_{tf}"] is not None and lo <= t[f"room_{tf}"] < hi])
            s["room"][tf]["none"] = _st([t["r_net"] for t in sel if t[f"room_{tf}"] is None])
            s["state"][tf] = {st: _st([t["r_net"] for t in sel if t[f"state_{tf}"] == st])
                              for st in ("broke", "inside", "against")}
        for lo, hi, lab in ROOM_BUCKETS:
            s.setdefault("room_min", {})[lab] = _st([t["r_net"] for t in sel
                                                     if t["room_min"] is not None and lo <= t["room_min"] < hi])
        for tf in TIMEFRAMES:
            s["nearest_tf"][tf] = _st([t["r_net"] for t in sel if t["room_min_tf"] == tf])
        out["signals"][sig] = s
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--stop", type=float, default=8.8)
    ap.add_argument("--swing-k", type=int, default=2, help="candles each side that confirm a swing")
    ap.add_argument("--memory", type=int, default=60, help="recent swings of each kind kept as live levels")
    ap.add_argument("--no-react", action="store_true", help="skip the reaction study (signals only)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="../reports/levels")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    jobs = []
    for s in [x.strip() for x in a.symbols.split(",") if x.strip()]:
        hits = sorted(glob.glob(os.path.join(a.data_dir, f"{s}_1m_*.csv.gz")))
        if hits:
            jobs.append((s, hits[-1], a.stop, a.swing_k, a.memory, not a.no_react))
    trades: list[dict[str, Any]] = []
    react: list[dict[str, Any]] = []
    with ProcessPoolExecutor(max_workers=a.workers) as ex:
        for r in ex.map(_run_symbol, jobs):
            trades += r["trades"]
            react += r["react"]
    for name, rows in (("trades.csv", trades), ("reactions.csv", react)):
        if rows:
            with open(os.path.join(a.out, name), "w", newline="") as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                w.writeheader()
                w.writerows(rows)
    summ = summarise(trades, react)
    with open(os.path.join(a.out, "summary.json"), "w") as fh:
        json.dump(summ, fh, indent=1)
    print("\nreaction: reject% at real swing levels vs pseudo-levels (first touch, ±3 ATR, 72h)")
    for k, v in summ["reaction"].items():
        print(f"  {k:9s} real {v['real']['reject_pct']:5.1f}% (n {v['real']['decided']:5d})   "
              f"pseudo {v['pseudo']['reject_pct']:5.1f}% (n {v['pseudo']['decided']:5d})")
    for sig, s in summ["signals"].items():
        a_ = s["all"]
        print(f"\n{sig}: n {a_['n']}  win {a_['win']:.1f}%  E[R] {a_['mean']:+.3f}  t {a_['t']:+.1f}")
        print("  room to nearest level ahead (any TF): " + "  ".join(
            f"{lab} n{v['n']} w{v['win']:.0f}% {v['mean']:+.3f}" for lab, v in s["room_min"].items()))
        for tf in TIMEFRAMES:
            st = s["state"][tf]
            print(f"  {tf:3s} state  " + "  ".join(f"{k} n{v['n']} w{v['win']:.0f}% {v['mean']:+.3f}"
                                                 for k, v in st.items()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
