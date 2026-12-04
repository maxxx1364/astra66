"""Trailing N-day momentum regime and its signal filter."""

from __future__ import annotations

import math
from types import SimpleNamespace as B

import pytest

from engine.trend_regime import DAY_MS, trend_sign_for_bars

H = 3_600_000


def hourly(prices: list[float], t0: int = 0) -> list:
    return [B(ts=t0 + i * H, tf=60, close=p) for i, p in enumerate(prices)]


def test_rising_then_falling_prices_flip_the_sign_after_the_lookback():
    up = [100 * math.exp(0.001 * i) for i in range(24 * 40)]
    down = [up[-1] * math.exp(-0.002 * i) for i in range(1, 24 * 40)]
    s = trend_sign_for_bars(hourly(up + down), lookback_days=30)
    assert all(x == 0 for x in s[: 24 * 30])              # not enough history yet
    assert s[24 * 39] == 1
    assert s[-1] == -1


def test_a_day_counts_only_once_it_has_ended():
    # 31 flat days, then day 31 jumps: the 23:00 bar (closing at midnight) sees the jump,
    # every earlier bar of that day does not
    px = [100.0] * (24 * 31) + [110.0] * 24 + [110.0] * 24
    s = trend_sign_for_bars(hourly(px), lookback_days=30)
    day31 = 24 * 31
    assert all(x == 0 for x in s[day31: day31 + 23])
    assert s[day31 + 23] == 1


def test_causal_truncation():
    px = [100 + 10 * math.sin(i / 90) for i in range(24 * 120)]
    full = trend_sign_for_bars(hourly(px), 30)
    for cut in (24 * 45 + 5, 24 * 80, 24 * 110 + 17):
        assert trend_sign_for_bars(hourly(px[:cut]), 30) == full[:cut]


def test_validation():
    with pytest.raises(ValueError):
        trend_sign_for_bars(hourly([1.0, 2.0]), lookback_days=0)
    with pytest.raises(ValueError):
        trend_sign_for_bars([B(ts=0, tf=0, close=1.0)], 30)
    assert DAY_MS == 24 * H


def test_signal_filter_is_off_by_default_and_blocks_counter_trend_entries():
    from engine import pipeline, signals as S
    res = pipeline.run(days=90, seed=7, tf=60)
    base = S.generate(res.bars, res.indicators, res.settings, S.SignalConfig(),
                      warmup_index=res.warmup_index)
    off = S.generate(res.bars, res.indicators, res.settings,
                     S.SignalConfig(f_trend_regime=False, trend_lookback_days=5),
                     warmup_index=res.warmup_index)
    assert [x.index for x in base.signals] == [x.index for x in off.signals]
    on = S.generate(res.bars, res.indicators, res.settings,
                    S.SignalConfig(f_trend_regime=True, trend_lookback_days=30),
                    warmup_index=res.warmup_index)
    signs = trend_sign_for_bars(res.bars, 30)
    assert on.signals, "the filter should leave some signals"
    for x in on.signals:
        assert signs[x.index] in (0, x.side)
    blocked = [x for x in base.signals if signs[x.index] not in (0, x.side)]
    assert blocked, "the synthetic sample should contain counter-trend signals to block"
