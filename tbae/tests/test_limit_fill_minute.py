"""A resting limit is filled at the minute that trades through it, and the
position never books anything the market printed before that minute."""

from __future__ import annotations

import pytest

from engine import backtest as BT
from engine import pipeline
from engine.backtest import BacktestConfig
from engine.portfolio import Position

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def res():
    return pipeline.run(days=20, seed=7, tf=15)


def _limit_positions(res, **kw):
    out = BT.run_backtest(res, bt_cfg=BacktestConfig(entry_mode="signal", **kw))
    return out, [p for p in out.positions if p.fills and p.fills[0].reason == "entry"]


def test_no_exit_leg_before_the_fill_minute(res):
    _, pos = _limit_positions(res)
    checked = 0
    for p in pos:
        e = p.fills[0]
        if e.minute_index < 0:
            continue
        bar = res.bars[e.bar_index]
        m = bar.minute_path[e.minute_index]
        assert e.ts == m.ts
        assert m.low - 1e-9 <= e.price <= m.high + 1e-9      # a limit fill trades inside its minute
        for f in p.fills[1:]:
            if f.bar_index == e.bar_index and f.minute_index >= 0:
                assert f.minute_index >= e.minute_index
                if f.minute_index == e.minute_index:
                    assert f.reason == "stop"          # only the stop is checked in the fill minute
        checked += 1
    assert checked > 0


def test_old_behaviour_is_still_reachable_and_records_no_fill_minute(res):
    _, pos = _limit_positions(res, limit_fill_at_touch_minute=False)
    assert pos and all(p.fills[0].minute_index == -1 for p in pos)


def test_short_peak_is_measured_from_the_low():
    p = Position(side=-1, strategy="trend", category="strong", signal_score=0.5, entry_index=0,
                 entry_ts=0, entry_price=100.0, qty=1.0, initial_qty=1.0, stop_distance=2.0,
                 initial_stop=102.0, stop=102.0, risk_cash=2.0,
                 highest_since_entry=100.0, lowest_since_entry=100.0)
    p.update_extremes(101.0, 96.0)
    assert p.peak_r == pytest.approx(2.0)
    assert p.trough_r == pytest.approx(-0.5)
