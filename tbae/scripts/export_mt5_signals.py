#!/usr/bin/env python3
"""Export the engine's signals (and per-bar diagnostics) for TBAE_System_EA.

    python3 scripts/export_mt5_signals.py --csv data/binance/BTCUSDT_1m.csv.gz \
        --flow-veto balanced,explosive --trend-filter 30 --out-dir ../reports/mt5

Writes, for symbol SYM (taken from the file name unless ``--symbol`` is given):

``TBAE_signals_SYM.csv``
    The accepted signals, one row per signal bar, sorted by time.  Copy it to
    the terminal's ``Common\\Files`` folder and run the EA with
    ``InpSource = SRC_REPLAY``: the EA then trades exactly the Python signals,
    with the Python pullback level and stop distance.

``TBAE_pydiag_SYM.csv``
    One row per tradable bar with the same columns as the EA's
    ``TBAE_diag_SYM.csv`` (category, flow state, trend sign, timing band,
    candidate side, score, accepted, failed filters).
    ``scripts/compare_mt5_parity.py`` lines the two up and reports where the
    native MQL5 port and the engine disagree.

The signal configuration matches ``app.cli backtest`` with the same flags.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine import pipeline, signals as S                      # noqa: E402
from engine.backtest import Backtester                         # noqa: E402,F401  (documents the source of the rules)
from engine.exits import ExitConfig, ExitManager               # noqa: E402
from engine.feeds import CsvFeed                               # noqa: E402
from engine.models import Settings                             # noqa: E402

DIAG_COLUMNS = ("time", "category", "chart_pct", "system_pct", "timing_band", "flow", "trend_sign",
                "trend_state", "adx", "rsi", "vol_z", "atr_rank", "vol_regime", "sigma_atr",
                "cand_side", "score", "accepted", "failed")
SIGNAL_COLUMNS = ("time", "side", "strategy", "score", "level", "stop_distance", "category", "symbol")
BAND = {"dead": -1, "mid": 0, "hot": 1}


def signal_config(min_score: float, cooldown: int, flow_veto: str, trend_days: int) -> S.SignalConfig:
    kw: dict = {}
    veto = tuple(x.strip() for x in (flow_veto or "").split(",") if x.strip())
    if veto:
        kw.update(f_flow_state=True, flow_veto_states=veto)
    if trend_days > 0:
        kw.update(f_trend_regime=True, trend_lookback_days=trend_days)
    return S.SignalConfig(min_edge_score=min_score, cooldown_bars=cooldown, **kw)


def export(minutes, symbol: str, out_dir: str, *, tf: int = 60, min_score: float = 0.45, cooldown: int = 2,
           flow_veto: str = "balanced,explosive", trend_days: int = 30, stop_mode: str = "sigma",
           stop_sigma: float = 4.4) -> dict:
    """Run the engine on ``minutes`` and write both files.  Returns a summary."""
    res = pipeline.run(minutes, settings=Settings(keep_minute_path=True), tf=tf, with_cohort_curves=True)
    cfg = signal_config(min_score, cooldown, flow_veto, trend_days)
    curves = res.stats.get("cohort_curves", {})
    ss = S.generate(res.bars, res.indicators, res.settings, cfg, warmup_index=res.warmup_index,
                    cohort_curves=curves)
    xm = ExitManager(ExitConfig(stop_mode=stop_mode, stop_sigma_mult=stop_sigma), res.settings)
    flow = None
    if cfg.f_flow_state:
        from engine.flow_state import FlowConfig, states_for_bars
        flow = states_for_bars(res.bars, FlowConfig(block=cfg.flow_block))
    tsign = None
    if cfg.f_trend_regime:
        from engine.trend_regime import trend_sign_for_bars
        tsign = trend_sign_for_bars(res.bars, cfg.trend_lookback_days)
    by_index = {c.index: c for c in ss.candidates}
    os.makedirs(out_dir, exist_ok=True)
    sig_path = os.path.join(out_dir, f"TBAE_signals_{symbol}.csv")
    diag_path = os.path.join(out_dir, f"TBAE_pydiag_{symbol}.csv")
    n_sig = 0
    with open(sig_path, "w", newline="") as fs, open(diag_path, "w", newline="") as fd:
        ws, wd = csv.writer(fs), csv.writer(fd)
        ws.writerow(SIGNAL_COLUMNS)
        wd.writerow(DIAG_COLUMNS)
        ind = res.indicators
        for i in range(len(res.bars)):
            b = res.bars[i]
            if i < res.warmup_index or i >= len(res.bars) - 1:
                continue
            c = by_index.get(i)
            hard = [k for k in (c.failed if c else [])]
            wd.writerow([
                b.ts // 1000, b.category.value, f"{b.chart_pct:.3f}", f"{b.system_pct:.3f}",
                BAND.get(b.timing_band, 0), flow[i] if flow else "", tsign[i] if tsign else 0,
                ind.trend_state[i], f"{ind.adx[i]:.3f}", f"{ind.rsi[i]:.3f}", f"{ind.vol_z[i]:.3f}",
                f"{ind.atr_pct_rank[i]:.4f}", f"{b.vol_regime:.4f}", f"{b.sigma_atr:.8f}",
                c.side if c else 0, f"{c.score:.4f}" if c else "", 1 if (c and c.accepted) else 0,
                " ".join(hard) + (" " if hard else ""),
            ])
            if c and c.accepted:
                sigma = xm._sigma(b)
                level = b.close - c.side * cfg.pullback_retrace_sigma * sigma
                plan = xm.plan(b, c.side, ind, i)
                ws.writerow([b.ts // 1000, c.side, c.strategy, f"{c.score:.4f}", f"{level:.10g}",
                             f"{plan.stop_distance:.10g}", b.category.value, symbol])
                n_sig += 1
    return {"bars": len(res.bars), "warmup_index": res.warmup_index, "candidates": len(ss.candidates),
            "signals": n_sig, "signals_file": sig_path, "diag_file": diag_path}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv", required=True, help="1-minute CSV (engine format, .csv or .csv.gz)")
    ap.add_argument("--symbol", default="")
    ap.add_argument("--tf", type=int, default=60)
    ap.add_argument("--min-score", type=float, default=0.45)
    ap.add_argument("--cooldown", type=int, default=2)
    ap.add_argument("--flow-veto", default="balanced,explosive")
    ap.add_argument("--trend-filter", type=int, default=30)
    ap.add_argument("--stop-mode", default="sigma")
    ap.add_argument("--stop-sigma", type=float, default=4.4)
    ap.add_argument("--out-dir", default="../reports/mt5")
    a = ap.parse_args(argv)
    sym = a.symbol or os.path.basename(a.csv).split("_")[0]
    out = export(CsvFeed(a.csv).load(), sym, a.out_dir, tf=a.tf, min_score=a.min_score, cooldown=a.cooldown,
                 flow_veto=a.flow_veto, trend_days=a.trend_filter, stop_mode=a.stop_mode, stop_sigma=a.stop_sigma)
    for k, v in out.items():
        print(f"{k:14s} {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
