"""Multi-timeframe swing levels: the nearest previous high and low on each
higher timeframe, known only once the swing is confirmed.

Each timeframe (1h, 4h, day, week, month) is built from the system bars.
A candle is a swing high when its high is above the ``k`` candles before it
and not below the ``k`` candles after it (a swing low mirrors this).  The swing
is only *known* once those ``k`` later candles have closed, so a strategy
deciding at a bar's close sees exactly the swings confirmed by then.

For every system bar and timeframe :func:`levels_for_bars` gives

* ``above`` / ``below`` - the nearest confirmed swing high above the close and
  the nearest confirmed swing low below it (the barrier each way);
* ``last_hi`` / ``last_lo`` - the most recent confirmed swing high and low
  (the range box a breakout trader draws).
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

HOUR = 3_600_000
DAY = 24 * HOUR
TIMEFRAMES = ("1h", "4h", "1d", "1w", "1M")


@dataclass
class HCandle:
    start: int
    end: int          # exclusive: the candle is closed at this time
    open: float
    high: float
    low: float
    close: float


@dataclass
class Swing:
    price: float
    kind: int         # +1 high, -1 low
    known: int        # time it became known (close of the k-th candle after it)
    formed: int       # start time of the swing candle


def _key(ts: int, tf: str) -> tuple[int, int]:
    if tf == "1h":
        s = ts // HOUR * HOUR
        return s, s + HOUR
    if tf == "4h":
        s = ts // (4 * HOUR) * 4 * HOUR
        return s, s + 4 * HOUR
    if tf == "1d":
        s = ts // DAY * DAY
        return s, s + DAY
    if tf == "1w":                       # weeks start Monday 00:00 UTC (1970-01-01 was a Thursday)
        s = (ts + 3 * DAY) // (7 * DAY) * 7 * DAY - 3 * DAY
        return s, s + 7 * DAY
    if tf == "1M":
        d = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
        a = datetime(d.year, d.month, 1, tzinfo=timezone.utc)
        b = datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=timezone.utc)
        return int(a.timestamp() * 1000), int(b.timestamp() * 1000)
    raise ValueError(tf)


def aggregate(bars: Sequence[Any], tf: str) -> list[HCandle]:
    out: list[HCandle] = []
    for b in bars:
        s, e = _key(int(b.ts), tf)
        if out and out[-1].start == s:
            c = out[-1]
            c.high = max(c.high, float(b.high))
            c.low = min(c.low, float(b.low))
            c.close = float(b.close)
        else:
            out.append(HCandle(s, e, float(b.open), float(b.high), float(b.low), float(b.close)))
    return out


def swings(candles: Sequence[HCandle], k: int = 2) -> list[Swing]:
    out: list[Swing] = []
    n = len(candles)
    for j in range(k, n - k):
        c = candles[j]
        before = candles[j - k:j]
        after = candles[j + 1:j + 1 + k]
        known = candles[j + k].end
        if all(c.high > x.high for x in before) and all(c.high >= x.high for x in after):
            out.append(Swing(c.high, 1, known, c.start))
        if all(c.low < x.low for x in before) and all(c.low <= x.low for x in after):
            out.append(Swing(c.low, -1, known, c.start))
    out.sort(key=lambda s: s.known)
    return out


@dataclass
class Levels:
    above: float | None
    below: float | None
    last_hi: float | None
    last_lo: float | None


def levels_for_bars(bars: Sequence[Any], tf: str, k: int = 2, memory: int = 60) -> list[Levels]:
    """Per system bar, the levels known at its close.  ``memory`` caps how many
    recent swings of each kind count as live levels."""
    if not bars:
        return []
    bar_ms = int(getattr(bars[0], "tf", 60) or 60) * 60_000
    sw = swings(aggregate(bars, tf), k)
    known = [s.known for s in sw]
    highs: list[float] = []
    lows: list[float] = []
    out: list[Levels] = []
    p = 0
    for b in bars:
        t_close = int(b.ts) + bar_ms
        q = bisect.bisect_right(known, t_close)
        while p < q:
            s = sw[p]
            (highs if s.kind > 0 else lows).append(s.price)
            p += 1
        c = float(b.close)
        hs, ls = highs[-memory:], lows[-memory:]
        above = min((h for h in hs if h > c), default=None)
        below = max((x for x in ls if x < c), default=None)
        out.append(Levels(above, below, hs[-1] if hs else None, ls[-1] if ls else None))
    return out


def swing_list(bars: Sequence[Any], tf: str, k: int = 2) -> list[Swing]:
    return swings(aggregate(bars, tf), k)
