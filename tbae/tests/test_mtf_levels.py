"""Multi-timeframe swing levels are causal and land on the right calendar."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from engine import pipeline
from engine.mtf_levels import TIMEFRAMES, _key, levels_for_bars

pytestmark = pytest.mark.slow


def _ms(*a):
    return int(datetime(*a, tzinfo=timezone.utc).timestamp() * 1000)


def test_calendar_keys():
    assert _key(_ms(2025, 3, 5, 13), "1w")[0] == _ms(2025, 3, 3)        # Wednesday -> Monday
    assert _key(_ms(2025, 12, 31, 23), "1M") == (_ms(2025, 12, 1), _ms(2026, 1, 1))
    assert _key(_ms(2025, 3, 5, 13), "4h") == (_ms(2025, 3, 5, 12), _ms(2025, 3, 5, 16))


@pytest.fixture(scope="module")
def bars():
    return pipeline.run(days=120, seed=5, tf=60).bars


def test_levels_are_causal(bars):
    k = int(len(bars) * 0.6)
    for tf in TIMEFRAMES:
        full = levels_for_bars(bars, tf)
        part = levels_for_bars(bars[:k], tf)
        assert full[:k] == part, tf


def test_levels_bracket_the_close(bars):
    for tf in ("1h", "4h", "1d"):
        lv = levels_for_bars(bars, tf)
        seen = 0
        for b, L in zip(bars, lv):
            if L.above is not None:
                assert L.above > b.close
                seen += 1
            if L.below is not None:
                assert L.below < b.close
        assert seen > 0, tf
