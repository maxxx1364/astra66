#!/usr/bin/env python3
"""New entry signals built on the order-flow blocks, judged by the engine itself.

    python3 scripts/flow_entry_study.py --out ../reports/flow_entry

Only the entry changes: every candidate goes through ``entry_mode="external"``,
so it gets the engine's pullback limit with the honest fill, its exits, risk
gates and costs.  Decisions are taken only on the bar that closes a flow block
(4 bars), from that block and the blocks before it — nothing later.

Candidates (fixed before any result was seen; FLOW_STATE.md §3 is the source):

``FB``  flow breakout  — the block closes beyond the high (low) of the previous
        20 blocks, its state is ``max`` or ``strong`` and its delta points the
        same way.  Enter with the break.  (max breakouts held 68% vs 54% base.)
``ER``  effort reversal — the block prints a new 20-block extreme, effort
        exceeds result (vol% − move% ≥ 40) and the state is ``absorption``.
        Fade the extreme.  (vol ≫ move marked 45% of peaks vs 22% base.)
``PC``  pressure continuation — the block's state is ``pressure`` or ``max``;
        enter in the direction of the 30-day trend.  (+0.11 / +0.09 R before
        entries in the attribution study.)
``FB+T``, ``ER+T``  the same, only when the side agrees with the 30-day trend.
``B``, ``B+T``  reference only (added for the robustness run): the same block
        breakout with **no** flow condition, to show what the flow adds.

Control: random blocks with a random side, same count as the candidate, same
entry path (three seeds pooled).

Pass rule (also fixed in advance): net E[R] > 0 in **both** halves (split
2025-06-01), beats its random control in the second half, and at least 3 of
the 4 symbols are positive over the whole sample.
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
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

SPLIT_MS = int(dt.datetime(2025, 6, 1, tzinfo=dt.timezone.utc).timestamp() * 1000)
LOOKBACK = 20
CANDIDATES = ("FB", "FB+T", "ER", "ER+T", "PC", "B", "B+T")


@dataclass
class ExtSignal:
    index: int
    side: int
    strategy: str = "trend"
    score: float = 0.5
    category: str = "flow"


def candidate_entries(bars: list[Any], blocks: list[Any], trend: list[int],
                      lookback: int = LOOKBACK) -> dict[str, dict[int, ExtSignal]]:
    """Decision bar index -> signal for each candidate.  Causal by construction:
    at bar i only blocks closed by bar i's close are read."""
    out: dict[str, dict[int, ExtSignal]] = {c: {} for c in CANDIDATES}
    hist: list[Any] = []
    prev = None
    for i, blk in enumerate(blocks):
        if blk is None or blk is prev:
            prev = blk
            continue
        prev = blk
        past = hist[-lookback:]
        hist.append(blk)
        if blk.state == "unready" or len(past) < lookback:
            continue
        hi = max(b.high for b in past)
        lo = min(b.low for b in past)
        dp = blk.delta_pct or 0.0
        tr = trend[i] if i < len(trend) else 0
        # FB: breakout carried by max/strong flow in the break's direction
        brk = 1 if blk.close > hi else (-1 if blk.close < lo else 0)
        if brk:
            out["B"][i] = ExtSignal(i, brk, "trend")
            if tr == brk:
                out["B+T"][i] = ExtSignal(i, brk, "trend")
        side = brk if (brk > 0 and dp > 0) or (brk < 0 and dp < 0) else 0
        if side and blk.state in ("max", "strong"):
            out["FB"][i] = ExtSignal(i, side, "trend")
            if tr == side:
                out["FB+T"][i] = ExtSignal(i, side, "trend")
        # ER: new extreme, effort far above result, aggressor absorbed -> fade
        if blk.state == "absorption" and (blk.vol_pct or 0) - (blk.move_pct or 0) >= 40.0:
            side = -1 if blk.high > hi else (1 if blk.low < lo else 0)
            if side:
                out["ER"][i] = ExtSignal(i, side, "reversal")
                if tr == side:
                    out["ER+T"][i] = ExtSignal(i, side, "reversal")
        # PC: heavy two-sided pressure, ride the 30-day trend
        if blk.state in ("pressure", "max") and tr != 0:
            out["PC"][i] = ExtSignal(i, tr, "trend")
    return out


def control_entries(decision_bars: list[int], n: int, seed: int) -> dict[int, ExtSignal]:
    rng = random.Random(seed)
    picks = sorted(rng.sample(decision_bars, min(n, len(decision_bars))))
    return {i: ExtSignal(i, rng.choice((-1, 1)), "control") for i in picks}


def _run_symbol(job: tuple[str, str, int, float, str, int, tuple[str, ...]]) -> list[dict[str, Any]]:
    sym, path, tf, stop, tier, lookback, names = job
    from app import cli
    from engine import backtest as BT
    from engine.exits import ExitConfig
    from engine.flow_state import blocks_for_bars
    from engine.trend_regime import trend_sign_for_bars

    args = cli.build_parser().parse_args(["backtest", "--feed", f"csv:{path}", "--tf", str(tf)])
    taker, maker = {"low": (2.0, 1.0), "retail": (5.0, 2.0)}[tier]
    args.commission_bps, args.maker_bps, args.slippage_bps = taker, maker, 2.0
    res = cli._build(args, cohort=True)
    curves = res.stats.get("cohort_curves", {})
    rcfg = cli._risk_config(args, res)
    bars = res.bars
    blocks = blocks_for_bars(bars)
    trend = trend_sign_for_bars(bars, 30)
    cands = candidate_entries(bars, blocks, trend, lookback)
    decision = [i for i in range(1, len(blocks)) if blocks[i] is not None and blocks[i] is not blocks[i - 1]]
    xcfg_kw = {"stop_mode": "sigma", "stop_sigma_mult": stop, "max_stop_pct": max(1.6, 1.6 * stop / 4.4)}

    rows: list[dict[str, Any]] = []

    def run(name: str, entries: dict[int, ExtSignal]) -> None:
        r = BT.run_backtest(res, risk_cfg=rcfg, exit_cfg=ExitConfig(**xcfg_kw),
                            bt_cfg=BT.BacktestConfig(entry_mode="external", external_entries=entries),
                            cohort_curves=curves)
        for t in r.trades:
            if t.risk_cash > 0:
                rows.append({"symbol": sym, "candidate": name, "entry_ts": t.entry_ts,
                             "half": 1 if t.entry_ts < SPLIT_MS else 2,
                             "side": "long" if t.side > 0 else "short", "exit_reason": t.exit_reason,
                             "r_gross": t.gross_pnl / t.risk_cash, "r_net": t.r_multiple})

    for name in names:
        run(name, cands[name])
        for seed in (1, 2, 3):
            run(f"{name}~ctrl", control_entries(decision, len(cands[name]), seed * 1000 + len(name)))
    print(f"[{sym}] " + "  ".join(f"{c}:{len(cands[c])}" for c in names), flush=True)
    return rows


def _stats(xs: list[float]) -> dict[str, float]:
    n = len(xs)
    if n < 2:
        return {"n": n, "mean": xs[0] if xs else 0.0, "t": 0.0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return {"n": n, "mean": m, "t": m / (sd / math.sqrt(n)) if sd > 0 else 0.0}


def summarise(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    syms = sorted({r["symbol"] for r in rows})
    for c in CANDIDATES:
        sel = [r for r in rows if r["candidate"] == c]
        ctl = [r for r in rows if r["candidate"] == f"{c}~ctrl"]
        if not sel:
            continue
        rec: dict[str, Any] = {"candidate": c, "all": _stats([r["r_net"] for r in sel]),
                               "gross": _stats([r["r_gross"] for r in sel])["mean"],
                               "h1": _stats([r["r_net"] for r in sel if r["half"] == 1]),
                               "h2": _stats([r["r_net"] for r in sel if r["half"] == 2]),
                               "ctrl_h2": _stats([r["r_net"] for r in ctl if r["half"] == 2]),
                               "ctrl_all": _stats([r["r_net"] for r in ctl]),
                               "by_symbol": {s: _stats([r["r_net"] for r in sel if r["symbol"] == s])["mean"]
                                             for s in syms}}
        rec["passes"] = bool(rec["h1"]["mean"] > 0 and rec["h2"]["mean"] > 0
                             and rec["h2"]["mean"] > rec["ctrl_h2"]["mean"]
                             and sum(1 for v in rec["by_symbol"].values() if v > 0) >= 3)
        out.append(rec)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--tf", type=int, default=60)
    ap.add_argument("--stop", type=float, default=8.8, help="stop in sigma (8.8 = cheapest in COST_REDUCTION.md)")
    ap.add_argument("--tier", default="low", choices=("low", "retail"))
    ap.add_argument("--lookback", type=int, default=LOOKBACK, help="blocks in the breakout range")
    ap.add_argument("--candidates", default="FB,FB+T,ER,ER+T,PC")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", default="../reports/flow_entry")
    a = ap.parse_args(argv)
    jobs = []
    for s in [x.strip() for x in a.symbols.split(",") if x.strip()]:
        p = os.path.join(a.data_dir, f"{s}_1m.csv.gz")
        if not os.path.exists(p):
            hits = sorted(glob.glob(os.path.join(a.data_dir, f"{s}_1m_*.csv.gz")))
            p = hits[-1] if hits else p
        if os.path.exists(p):
            jobs.append((s, p, a.tf, a.stop, a.tier, a.lookback,
                         tuple(c.strip() for c in a.candidates.split(",") if c.strip())))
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
    print(f"tf {a.tf}  stop {a.stop}σ  fees {a.tier}  lookback {a.lookback}")
    print(f"{'cand':6} {'n':>5} {'gross':>7} {'net':>7} {'t':>5} {'h1':>7} {'h2':>7} {'ctl h2':>7} {'ctl':>7}  pass")
    for r in summ:
        print(f"{r['candidate']:6} {r['all']['n']:5d} {r['gross']:+7.3f} {r['all']['mean']:+7.3f} {r['all']['t']:+5.1f} "
              f"{r['h1']['mean']:+7.3f} {r['h2']['mean']:+7.3f} {r['ctrl_h2']['mean']:+7.3f} {r['ctrl_all']['mean']:+7.3f}  "
              f"{'YES' if r['passes'] else 'no'}   "
              + " ".join(f"{k[:3]}{v:+.3f}" for k, v in r["by_symbol"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
