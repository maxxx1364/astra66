"""Time-series momentum regime: the sign of the trailing N-day return.

Why this exists
---------------
``scripts/edge_screen.py`` tested the best-documented systematic edges with
rules fixed in advance.  Holding the sign of the trailing 30-day return
(time-series momentum, Moskowitz, Ooi & Pedersen 2012) was the only rule
positive in both halves of the 2023-2026 sample.  The TBAE strategy's own
trades that agreed with that sign averaged +0.030R and +0.043R in the two
halves, against +0.002R and -0.004R for trades against it.  This module
turns the sign into a per-bar regime that the signal layer can require
(``SignalConfig.f_trend_regime``).

Definition
----------
Daily closes are UTC-day closes: the close of the last chart bar of each UTC
day.  For chart bar ``i`` ending at ``e = ts + tf``, a day counts only if it
had ended by ``e``.  If ``D`` is the last such day, the regime is
``sign(close[D] / close[D - lookback_days] - 1)``.  A missing day uses the
latest day before it.

The result is ``+1``, ``-1``, or ``0``.  ``0`` means the history is too short
or the return was exactly zero, and in that case the filter does not block
anything.
"""

from __future__ import annotations

import bisect
from typing import Any, Sequence

DAY_MS = 86_400_000


def trend_sign_for_bars(bars: Sequence[Any], lookback_days: int = 30) -> list[int]:
    if lookback_days < 1:
        raise ValueError("lookback_days must be >= 1")
    if not bars:
        return []
    tf = int(getattr(bars[0], "tf", 0) or 0)
    if tf <= 0:
        raise ValueError("bars must carry their timeframe in .tf")
    tf_ms = tf * 60_000
    days: list[int] = []          # UTC day index, ascending
    closes: list[float] = []      # last close seen in that day
    out: list[int] = []
    for b in bars:
        d = b.ts // DAY_MS
        if days and days[-1] == d:
            closes[-1] = float(b.close)
        else:
            days.append(d)
            closes.append(float(b.close))
        last_done = (b.ts + tf_ms) // DAY_MS - 1          # latest day that has ended by this bar's close
        k = bisect.bisect_right(days, last_done) - 1
        if k < 0 or days[k] - days[0] < lookback_days:
            out.append(0)
            continue
        j = bisect.bisect_right(days, days[k] - lookback_days) - 1
        if j < 0:
            out.append(0)
            continue
        r = closes[k] / closes[j] - 1.0
        out.append(1 if r > 0 else -1 if r < 0 else 0)
    return out


__all__ = ["trend_sign_for_bars", "DAY_MS"]
