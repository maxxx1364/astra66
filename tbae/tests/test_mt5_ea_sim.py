"""The Python transliteration of TBAE_System_EA agrees with the engine's signal layer,
and its honest-fill mode never credits a target the market reached before the fill."""

from __future__ import annotations

import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import export_mt5_signals as ex
import mt5_ea_sim as sim

KW = {"min_edge_score": 0.0, "flow_veto": "", "trend_days": 0, "signal_mode": "tbae", "road_filter": False}


def _run(minutes, **kw):
    ea = sim.EA(sim.Inputs(**{**KW, **kw}), "TEST")
    for m in minutes:
        ea.add_minute(int(m.ts), float(m.open), float(m.high), float(m.low), float(m.close),
                      float(m.volume or 0.0), float(getattr(m, "taker_buy_volume", 0.0) or 0.0))
    return ea


def test_sim_signals_match_the_engine(minutes30, tmp_path):
    out = ex.export(minutes30, "TEST", str(tmp_path), tf=60, flow_veto="", trend_days=0, min_score=0.0)
    with open(out["signals_file"], newline="") as fh:
        py = [int(r["time"]) for r in csv.DictReader(fh)]
    ea = _run(minutes30)
    mine = [r[0] for r in ea.diag if r[16] == 1]
    assert py and mine == py


def test_honest_fill_walks_from_the_fill_minute(minutes30):
    ea = _run(minutes30, honest_fill=True)
    minutes = {int(m.ts): m for m in minutes30}
    assert ea.model_trades
    for t in ea.model_trades:
        # the entry price traded in the entry bar, and the exec layer only ever books closed positions
        bar0 = t["entry_unix"] * 1000
        lo = min(minutes[k].low for k in range(bar0, bar0 + 3600_000, 60_000) if k in minutes)
        hi = max(minutes[k].high for k in range(bar0, bar0 + 3600_000, 60_000) if k in minutes)
        assert lo - 1e-9 <= t["entry_price"] <= hi + 1e-9
    for r in ea.exec_trades:
        assert r["exit_unix"] >= r["entry_unix"]


def test_honest_fill_leaves_the_signals_alone(minutes30):
    """The fill rule is an exit-side choice: the signal stream must not move."""
    a, b = _run(minutes30), _run(minutes30, honest_fill=True)
    assert [r[0] for r in a.diag if r[16]] == [r[0] for r in b.diag if r[16]]


def test_ea_flow_breakout_matches_the_study():
    """The EA's FlowBreak signal fires on exactly the bars the research study's FB candidate does."""
    import flow_entry_study as fe

    from engine.feeds import SyntheticConfig, SyntheticFeed
    from engine.flow_state import blocks_for_bars
    from engine.resample import resample

    minutes = SyntheticFeed(SyntheticConfig(days=75, seed=7)).load()
    bars = resample(minutes, 60)
    want = fe.candidate_entries(bars, blocks_for_bars(bars), [0] * len(bars), 20)["FB"]
    want_ts = sorted(int(bars[i].ts // 1000) for i in want if i >= sim.REF_MIN)
    ea = sim.EA(sim.Inputs(signal_mode="flowbreak", fb_trend=False, trend_days=0, flow_veto="", road_filter=False), "TEST")
    for m in minutes:
        ea.add_minute(int(m.ts), float(m.open), float(m.high), float(m.low), float(m.close),
                      float(m.volume or 0.0), float(getattr(m, "taker_buy_volume", 0.0) or 0.0))
    got = [int(r[0]) for r in ea.diag if r[16] == 1]
    assert want_ts, "the window must produce flow-breakout signals"
    assert got == want_ts


def test_ea_open_road_matches_the_levels_module():
    """The EA's incremental swing tracking sees, at every bar close, exactly the levels engine.mtf_levels gives."""
    from engine.feeds import SyntheticConfig, SyntheticFeed
    from engine.mtf_levels import levels_for_bars
    from engine.resample import resample

    seen: dict[int, dict[str, tuple]] = {}

    class Probe(sim.EA):
        def road_step(self, i):
            super().road_step(i)
            c = self.B[i].c
            seen[int(self.B[i].ts)] = {
                tf: (min((h for h in self.R[tf]["hi"][-60:] if h > c), default=None),
                     max((x for x in self.R[tf]["lo"][-60:] if x < c), default=None))
                for tf in sim.ROAD_TFS}

    minutes = SyntheticFeed(SyntheticConfig(days=75, seed=7)).load()
    bars = resample(minutes, 60)
    ea = Probe(sim.Inputs(**{**KW, "signal_mode": "flowbreak"}), "TEST")
    for m in minutes:
        ea.add_minute(int(m.ts), float(m.open), float(m.high), float(m.low), float(m.close),
                      float(m.volume or 0.0), float(getattr(m, "taker_buy_volume", 0.0) or 0.0))
    ref = {tf: levels_for_bars(bars, tf) for tf in sim.ROAD_TFS}
    n = 0
    for i, b in enumerate(bars):
        got = seen.get(int(b.ts))
        if got is None:
            continue
        for tf in sim.ROAD_TFS:
            assert got[tf] == (ref[tf][i].above, ref[tf][i].below), (tf, i)
        n += 1
    assert n > 1000
