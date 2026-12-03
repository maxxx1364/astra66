"""Unwind a hedge-locked loss by trading between levels, cycle after cycle.

The proposal
------------
A trade that hits its stop is locked with an equal opposite position (see
:mod:`engine.hedge_lock`).  Instead of one unlock, the lock is then worked
between price levels until the locked loss is gone:

1. **locked** -> price reaches a valid *support* (for an original long;
   mirrored for a short) below the hedge's opening price -> close the hedge
   there (a resting limit): its profit is banked and the original leg is
   naked again;
2. **unhedged** ->
   * price returns up to the *target* (the nearest valid resistance, or the
     hedge's last opening price) -> re-hedge there: the bounce is banked and
     the position is locked again, with a smaller locked loss;
   * price reaches the **recovery price** (where the whole position is back
     to ``recover_r`` R after costs) first -> close the original: done;
   * price breaks the support by ``breakdown_buffer_r`` R -> re-hedge at once
     (a stop): the locked loss grows by about the buffer;
3. repeat, at most ``max_cycles`` re-hedges, at most ``max_days`` in total;
   then close everything at market.

Levels are **confirmed, unbroken swing points** of the chart bars: a swing
of strength ``k`` at bar ``c`` is usable from the close of bar ``c + k``,
and stops being a level once a later bar trades through it.  Levels are
re-read at every bar close, so nothing after a decision is used to make it.

Accounting
----------
Everything is relative to simply taking the stop.  The first hedge fill at
the stop replaces the stop fill.  Every later fill is extra: maker cost for
resting orders (unhedge at support, re-hedge at target, recovery exit),
taker plus slippage for market orders (breakdown re-hedge, time or cycle
exits).  ``swap_bps_day_per_leg`` charges each open leg per day.  It is 0 by
default because equal long and short perpetual positions on one account pay
and receive the same funding.

The control
-----------
``level_noise_atr > 0`` moves every level by a random ``U(0.5, 1.5) x ATR``
in a random direction before it is used.  If structure matters, the real
levels must beat the moved ones.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Sequence


@dataclass
class CycleConfig:
    swing_k: int = 3
    level_lookback_bars: int = 240
    min_level_gap_r: float = 0.25
    breakdown_buffer_r: float = 0.25
    target_mode: str = "resistance"          # "resistance" | "lock"
    recover_r: float = 0.0
    max_cycles: int = 10
    max_days: float = 14.0
    maker_bps: float = 1.0
    taker_bps: float = 2.0
    slippage_bps: float = 2.0
    swap_bps_day_per_leg: float = 0.0
    level_noise_atr: float = 0.0             # > 0: the random-level control

    def validate(self) -> "CycleConfig":
        if self.target_mode not in ("resistance", "lock"):
            raise ValueError("target_mode must be 'resistance' or 'lock'")
        if self.swing_k < 1 or self.level_lookback_bars < self.swing_k * 2:
            raise ValueError("bad swing_k / level_lookback_bars")
        if self.breakdown_buffer_r <= 0 or self.min_level_gap_r < 0 or self.max_cycles < 1 or self.max_days <= 0:
            raise ValueError("bad buffer / gap / cycles / days")
        return self

    def label(self) -> str:
        noise = f" noise{self.level_noise_atr:g}" if self.level_noise_atr else ""
        return (f"k{self.swing_k} buf{self.breakdown_buffer_r:g} {self.target_mode}"
                f" cyc{self.max_cycles}{noise}")


class View:
    """One symbol in the frame of an original *long*.

    ``mirror=True`` negates prices so that a short original becomes a long one
    in this frame: highs and lows swap, so supports are the original swing
    highs.  ``bars`` are chart bars (ts/open/high/low/close); ``mins`` the
    1-minute candles; ``span[i]`` the minute index range of bar ``i``.
    """

    def __init__(self, bars: Sequence[Any], mins: Sequence[Any], span: Sequence[tuple[int, int]],
                 mirror: bool, tf_minutes: int) -> None:
        sg = -1.0 if mirror else 1.0
        self.mirror = mirror
        self.tf_ms = tf_minutes * 60_000
        self.b_ts = [b.ts for b in bars]
        if mirror:
            self.b_h = [-b.low for b in bars]
            self.b_l = [-b.high for b in bars]
            self.m_h = [-m.low for m in mins]
            self.m_l = [-m.high for m in mins]
        else:
            self.b_h = [b.high for b in bars]
            self.b_l = [b.low for b in bars]
            self.m_h = [m.high for m in mins]
            self.m_l = [m.low for m in mins]
        self.b_c = [sg * b.close for b in bars]
        self.m_o = [sg * m.open for m in mins]
        self.m_c = [sg * m.close for m in mins]
        self.m_ts = [m.ts for m in mins]
        self.span = list(span)
        n = len(bars)
        tr = [0.0] * n
        for i in range(n):
            pc = self.b_c[i - 1] if i else self.b_c[i]
            tr[i] = max(self.b_h[i], pc) - min(self.b_l[i], pc)
        self.atr: list[float] = []
        s = 0.0
        for i in range(n):
            s += tr[i] - (tr[i - 14] if i >= 14 else 0.0)
            self.atr.append(s / min(i + 1, 14))
        self._swings: dict[int, tuple[list[int], list[int], list[int], list[int]]] = {}

    def swings(self, k: int) -> tuple[list[int], list[int], list[int], list[int]]:
        """(lows, lows_broken_at, highs, highs_broken_at) for strength k."""
        if k in self._swings:
            return self._swings[k]
        h, lo, n = self.b_h, self.b_l, len(self.b_h)
        lows, highs = [], []
        for c in range(k, n - k):
            if all(lo[c + j] > lo[c] for j in range(1, k + 1)) and all(lo[c - j] >= lo[c] for j in range(1, k + 1)):
                lows.append(c)
            if all(h[c + j] < h[c] for j in range(1, k + 1)) and all(h[c - j] <= h[c] for j in range(1, k + 1)):
                highs.append(c)

        def broken(idx: list[int], arr: list[float], below: bool) -> list[int]:
            out = []
            for c in idx:
                j = c + 1
                while j < n and ((arr[j] >= arr[c]) if below else (arr[j] <= arr[c])):
                    j += 1
                out.append(j)
            return out
        res = (lows, broken(lows, lo, True), highs, broken(highs, h, False))
        self._swings[k] = res
        return res


def _bar_of(view: View, ts: int) -> int:
    import bisect
    return max(0, bisect.bisect_right(view.b_ts, ts) - 1)


def run(view: View, entry: float, risk: float, lock_ts: int, lock_price: float,
        cfg: CycleConfig, rng: random.Random | None = None) -> dict[str, Any]:
    """Work one locked trade.  ``entry`` and ``lock_price`` are in real prices;
    the view's frame is applied here.  Returns the change in R versus taking
    the stop, and how it got there."""
    cfg = cfg.validate()
    sg = -1.0 if view.mirror else 1.0
    E, P0 = sg * entry, sg * lock_price
    rng = rng or random.Random(0)
    lows, low_brk, highs, high_brk = view.swings(cfg.swing_k)
    k = cfg.swing_k
    n_bars = len(view.b_ts)
    b = _bar_of(view, lock_ts)
    end_ts = lock_ts + int(cfg.max_days * 86_400_000)
    taker = (cfg.taker_bps + cfg.slippage_bps) / 1e4
    maker = cfg.maker_bps / 1e4
    noise: dict[tuple[str, int], float] = {}

    def lvl(kind: str, c: int, price: float) -> float:
        if cfg.level_noise_atr <= 0:
            return price
        key = (kind, c)
        if key not in noise:
            noise[key] = rng.choice((-1, 1)) * rng.uniform(0.5, 1.5) * cfg.level_noise_atr * view.atr[c]
        return price + noise[key]

    import bisect as _bs

    def window(idx: list[int], bar: int) -> range:
        return range(_bs.bisect_left(idx, bar - cfg.level_lookback_bars), _bs.bisect_right(idx, bar - k))

    def support(bar: int, below: float) -> float | None:
        """Highest unbroken confirmed swing low under ``below``, as known at the close of ``bar``."""
        best = None
        for q in window(lows, bar):
            c, brk = lows[q], low_brk[q]
            if brk <= bar:
                continue
            p = lvl("L", c, view.b_l[c])
            if p <= below and (best is None or p > best):
                best = p
        return best

    def resistance(bar: int, above: float) -> float | None:
        best = None
        for q in window(highs, bar):
            c, brk = highs[q], high_brk[q]
            if brk <= bar:
                continue
            p = lvl("H", c, view.b_h[c])
            if p >= above and (best is None or p < best):
                best = p
        return best

    state = "locked"
    H = P0                    # opening price of the open hedge (short in this frame)
    realized = 0.0            # banked hedge P&L, price units
    costs = 0.0               # extra fills, price units
    swap_leg_ms = 0           # leg-milliseconds of open positions after the lock
    t_prev = lock_ts
    cycles = 0
    S = T = None
    events: list[str] = []
    m_i = view.span[b][0] if b < n_bars else len(view.m_ts)
    while m_i < len(view.m_ts) and view.m_ts[m_i] <= lock_ts:
        m_i += 1
    outcome = None
    exit_px = None
    bar = b
    while bar < n_bars and outcome is None:
        lo_i, hi_i = view.span[bar]
        # levels for this bar come from the close of the previous one
        known = bar - 1
        gap = cfg.min_level_gap_r * risk
        start = max(lo_i, m_i)
        stop_at = None
        for mi in range(start, hi_i):
            ts = view.m_ts[mi]
            if ts > end_ts:
                outcome, stop_at = "time", mi
                break
            if state == "locked" and cycles >= cfg.max_cycles:
                outcome, stop_at = "max_cycles", mi
                break
            o, hgh, low = view.m_o[mi], view.m_h[mi], view.m_l[mi]
            if state == "locked":
                if S is None:
                    S = support(known, min(H, o) - gap)
                if S is not None and low <= S:
                    fill = min(o, S)
                    swap_leg_ms += 2 * (ts - t_prev)
                    t_prev = ts
                    realized += H - fill
                    costs += maker * abs(fill)
                    state = "unhedged"
                    events.append("unhedge")
                    T = H if cfg.target_mode == "lock" else (resistance(known, fill + gap) or H)
                    S_used = fill
                    bd = S_used - cfg.breakdown_buffer_r * risk
                    # the same minute can still break the support
                    if low <= bd:
                        H = bd
                        costs += taker * abs(bd)
                        state, S = "locked", None
                        cycles += 1
                        events.append("breakdown")
                    continue
            else:
                rec = E - realized + costs + (cfg.recover_r * risk) + maker * abs(E)
                bd = S_used - cfg.breakdown_buffer_r * risk
                if low <= bd:                                  # adverse first
                    fill = min(o, bd)
                    swap_leg_ms += ts - t_prev
                    t_prev = ts
                    H = fill
                    costs += taker * abs(fill)
                    state, S = "locked", None
                    cycles += 1
                    events.append("breakdown")
                elif hgh >= min(rec, T):
                    swap_leg_ms += ts - t_prev
                    t_prev = ts
                    if rec <= T:
                        exit_px = max(o, rec)
                        costs += maker * abs(exit_px)
                        outcome, stop_at = "recovered", mi
                        break
                    fill = max(o, T)
                    H = fill
                    costs += maker * abs(fill)
                    state, S = "locked", None
                    cycles += 1
                    events.append("rehedge")
        m_i = (stop_at + 1) if stop_at is not None else hi_i
        if outcome is None and view.b_ts[bar] + view.tf_ms > end_ts:
            outcome = "time"
        if outcome is None:
            bar += 1
            if state == "locked":
                S = None                     # re-read the support at the next bar with new levels
    if outcome is None:
        outcome = "data_end"
    last_i = min(max(m_i, 1), len(view.m_ts)) - 1
    if outcome != "recovered":
        exit_px = view.m_c[min(last_i, len(view.m_c) - 1)]
        legs = 2 if state == "locked" else 1
        costs += taker * abs(exit_px) * legs
        swap_leg_ms += legs * max(0, view.m_ts[last_i] - t_prev)
    open_hedge = (H - exit_px) if state == "locked" and outcome != "recovered" else 0.0
    final_gross = (exit_px - E) + realized + open_hedge
    base_gross = P0 - E
    swap = cfg.swap_bps_day_per_leg / 1e4 * abs(P0) * swap_leg_ms / 86_400_000
    delta_r = (final_gross - base_gross - costs - swap) / risk
    return {"outcome": outcome, "delta_r": delta_r, "gross_delta_r": (final_gross - base_gross) / risk,
            "cost_r": (costs + swap) / risk, "cycles": cycles, "unhedges": events.count("unhedge"),
            "breakdowns": events.count("breakdown"), "rehedges": events.count("rehedge"),
            "days": (min(view.m_ts[last_i], end_ts) - lock_ts) / 86_400_000}


__all__ = ["CycleConfig", "View", "run"]
