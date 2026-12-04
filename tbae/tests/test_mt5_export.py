"""MT5 bridge: the signal export is consistent and the parity report works."""

from __future__ import annotations

import csv
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import compare_mt5_parity as cmp                                   # noqa: E402
import export_mt5_signals as ex                                    # noqa: E402

MT5 = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "mt5")


def _rows(path):
    with open(path, newline="") as fh:
        return list(csv.DictReader(fh))


def test_export_signals_match_accepted_diag_rows(minutes30, tmp_path):
    out = ex.export(minutes30, "TEST", str(tmp_path), tf=60, flow_veto="", trend_days=0, min_score=0.0)
    sig = _rows(out["signals_file"])
    diag = _rows(out["diag_file"])
    assert list(diag[0]) == list(ex.DIAG_COLUMNS)
    assert list(sig[0] if sig else ex.SIGNAL_COLUMNS) == list(ex.SIGNAL_COLUMNS)
    accepted = [r["time"] for r in diag if r["accepted"] == "1"]
    assert [r["time"] for r in sig] == accepted
    times = [int(r["time"]) for r in sig]
    assert times == sorted(times)
    for r in sig:
        side, level, dist = int(r["side"]), float(r["level"]), float(r["stop_distance"])
        assert side in (-1, 1) and level > 0 and dist > 0


def test_parity_report_on_identical_files(minutes30, tmp_path):
    out = ex.export(minutes30, "TEST", str(tmp_path), tf=60, flow_veto="", trend_days=0, min_score=0.0)
    diag = _rows(out["diag_file"])
    r = cmp.compare_diag(diag, diag)
    assert r["common"] == len(diag)
    assert all(v["agree"] == 1.0 for v in r["columns"].values())


def test_parity_report_finds_the_first_difference():
    py = [{"time": "3600", "category": "strong", "score": "0.5", "accepted": "1"},
          {"time": "7200", "category": "weak", "score": "", "accepted": "0"}]
    ea = [dict(py[0]), dict(py[1], category="medium")]
    r = cmp.compare_diag(ea, py)
    assert r["columns"]["category"]["agree"] == 0.5
    assert r["columns"]["category"]["first_diff"]["ea"] == "medium"
    assert r["signals"]["both"] == 1


def test_trade_matching():
    py = [{"entry_ts": "3600000", "side": "long", "exit_reason": "stop", "gross_pnl": "-10",
           "risk_cash": "10", "r_multiple": "-1.05"}]
    ea = [{"entry_unix": "3600", "side": "long", "exit_reason": "stop", "r_gross": "-1.0", "r_net": "-1.04"},
          {"entry_unix": "7200", "side": "short", "exit_reason": "tp1", "r_gross": "0.4", "r_net": "0.39"}]
    r = cmp.compare_trades(ea, py)
    assert r["matched"] == 1 and r["side_agree"] == 1.0 and r["exit_reason_agree"] == 1.0
    assert r["ea_mean_r_gross"] == -1.0 and r["py_mean_r_gross"] == -1.0


def test_mql5_sources_are_balanced():
    """No compiler here, so at least catch unbalanced brackets in the MQL5 files."""
    import re
    for name in ("TBAE_System_EA.mq5", "TBAE_BinanceFeed.mq5"):
        s = open(os.path.join(MT5, name), encoding="utf-8").read()
        s = re.sub(r"'(\\.|[^'\\])'", "''", s)           # char literals such as '['
        s = re.sub(r'"(\\.|[^"\\])*"', '""', s)          # strings
        s = re.sub(r"//[^\n]*", "", s)                   # comments
        for o, c in ("{}", "()", "[]"):
            assert s.count(o) == s.count(c), (name, o)


def test_ea_signal_constants_follow_the_engine():
    """The EA hard-codes the engine's thresholds; fail loudly if the engine moves."""
    from engine.models import Settings
    from engine.signals import SignalConfig
    s, c = Settings(), SignalConfig()
    src = open(os.path.join(MT5, "TBAE_System_EA.mq5"), encoding="utf-8").read()
    assert f"#define WEAK_T     {s.weak_threshold}" in src
    assert f"#define BIG_T      {s.big_threshold}" in src
    assert f"#define PRESS_T    {s.pressure_system_threshold}" in src
    assert f"#define REF_PCT    {s.reference_percentile}" in src
    assert f"#define REF_MIN    {s.reference_min_bars}" in src
    for w, v in (("0.22", c.w_category), ("0.16", c.w_efficiency), ("0.18", c.w_trend), ("0.12", c.w_volume),
                 ("0.10", c.w_flow), ("0.12", c.w_volatility)):
        assert float(w) == v
    assert c.min_edge_score == 0.45 and "InpMinEdgeScore   = 0.45" in src
