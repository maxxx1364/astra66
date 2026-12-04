"""Recovery lab: resolve a hedge-locked loss with the system's proven edges.

Why a second attempt
--------------------
:mod:`engine.hedge_lock` and :mod:`engine.hedge_cycles` showed two things.
While both legs are open the net position is zero, so the loss is fixed.
Closing one leg is therefore a **new trade** in the direction of the leg that
stays.  The lock can only be worked off if the decision of *which leg to
keep, and when* is itself an edge.  Unlocking at support and resistance
levels was not: real levels did worse than random ones.

This module lets the two signals that *do* carry an edge in this project
make that decision:

* the 30-day trend regime (:mod:`engine.trend_regime`);
* the order-flow state (:mod:`engine.flow_state`).

Policies (declared before any run)
----------------------------------
At each chart-bar close after the lock, for at most ``max_wait_h`` hours:

``trend``        keep the leg that agrees with the 30-day trend, at the first
                 close where the trend sign is known and the last flow block
                 is not ``balanced``/``explosive`` (the flow veto); the other
                 leg is closed.  If the original trade was against the trend,
                 the *hedge* leg is kept.
``flow``         keep the leg in the direction of the last block's delta, at
                 the first close where that block is ``strong``, ``trend`` or
                 ``max`` and the 30-day trend does not disagree.
``flip``         keep the hedge leg at once: stop and reverse.
``trend_trail``  as ``trend``, but the kept leg has no fixed target; it is
                 trailed instead (see below).

The kept leg is traded with the original trade's risk unit ``R``: stop 1 R
from its start.  It is closed at a 2 R target, or, for ``trend_trail``, after
a breakeven move at +1 R, by a chandelier trail of ``trail_atr`` ATR from the
best close.  It is also closed after ``max_hold_h`` hours.  If no decision
comes within ``max_wait_h`` hours, both legs are closed for the cost of the
fills.

Every policy except ``flip`` is paired with a **random-direction control**:
the same decision time and the same exits, but the kept leg is chosen by coin
flip.  A policy is worth something only if it beats its own control.

Accounting is relative to taking the stop.  The kept leg costs two fills,
taker plus slippage to start and maker or taker to finish (as for a re-entry).
A swap on the locked period can be charged with ``swap_bps_day_per_leg``.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import Any, Sequence

POLICIES = ("trend", "flow", "flip", "trend_trail")
VETO = frozenset({"balanced", "explosive"})
GO_FLOW = frozenset({"strong", "trend", "max"})


@dataclass
class LabConfig:
    max_wait_h: float = 168.0
    max_hold_h: float = 168.0
    target_r: float = 2.0
    trail_atr: float = 3.0
    maker_bps: float = 1.0
    taker_bps: float = 2.0
    slippage_bps: float = 2.0
    swap_bps_day_per_leg: float = 0.0


@dataclass
class Market:
    """One symbol: chart bars, minutes, spans, and per-bar causal signals.

    ``trend[i]`` is the 30-day trend sign known at the close of bar ``i``.
    ``flow[i]`` is the state of the last block closed by bar ``i``, and
    ``flow_dir[i]`` is the sign of that block's delta.  ``atr[i]`` is a
    trailing average true range.
    """
    b_ts: list[int]
    b_c: list[float]
    b_h: list[float]
    b_l: list[float]
    m_ts: list[int]
    m_o: list[float]
    m_h: list[float]
    m_l: list[float]
    m_c: list[float]
    span: list[tuple[int, int]]
    trend: list[int]
    flow: list[str]
    flow_dir: list[int]
    atr: list[float]
    tf_ms: int = 3_600_000


def decide(mkt: Market, policy: str, lock_bar: int, side: int, max_bar: int) -> tuple[int, int] | None:
    """(bar, direction to keep) for ``policy``, or None.  Only data known at
    each bar's close is read."""
    for b in range(lock_bar, min(max_bar, len(mkt.b_ts) - 1) + 1):
        if policy == "flip":
            return b, -side
        if policy in ("trend", "trend_trail"):
            if mkt.trend[b] != 0 and mkt.flow[b] not in VETO:
                return b, mkt.trend[b]
        elif policy == "flow":
            d = mkt.flow_dir[b]
            if mkt.flow[b] in GO_FLOW and d != 0 and mkt.trend[b] in (0, d):
                return b, d
        else:
            raise ValueError(f"unknown policy {policy!r}")
    return None


def _trade(mkt: Market, start_bar: int, d: int, risk: float, cfg: LabConfig, trail: bool) -> dict[str, Any]:
    """A fresh leg in direction ``d`` from the open after ``start_bar``'s close."""
    taker = (cfg.taker_bps + cfg.slippage_bps) / 1e4
    maker = cfg.maker_bps / 1e4
    first = start_bar + 1
    if first >= len(mkt.span):
        return {"r": 0.0, "reason": "no_data", "cost_r": 0.0}
    k0 = mkt.span[first][0]
    entry = mkt.m_o[k0]
    stop = entry - d * risk
    target = entry + d * cfg.target_r * risk if not trail else None
    best = entry
    end_ts = mkt.m_ts[k0] + int(cfg.max_hold_h * 3_600_000)
    exit_px = reason = None
    b = first
    while b < len(mkt.span) and exit_px is None:
        lo_i, hi_i = mkt.span[b]
        bar_lo, bar_hi = mkt.b_l[b], mkt.b_h[b]
        touch = (bar_lo <= stop or (target is not None and bar_hi >= target)) if d > 0 else \
                (bar_hi >= stop or (target is not None and bar_lo <= target))
        if touch or b == first:
            for k in range(max(lo_i, k0), hi_i):
                if mkt.m_ts[k] > end_ts:
                    exit_px, reason = mkt.m_o[k], "time"
                    break
                o, h, lo = mkt.m_o[k], mkt.m_h[k], mkt.m_l[k]
                if d > 0:
                    if lo <= stop:
                        exit_px, reason = min(o, stop), "stop"
                        break
                    if target is not None and h >= target:
                        exit_px, reason = max(o, target), "target"
                        break
                else:
                    if h >= stop:
                        exit_px, reason = max(o, stop), "stop"
                        break
                    if target is not None and lo <= target:
                        exit_px, reason = min(o, target), "target"
                        break
        if exit_px is not None:
            break
        if mkt.b_ts[b] + mkt.tf_ms > end_ts:
            exit_px, reason = mkt.b_c[b], "time"
            break
        # trail update at the bar close (used from the next bar)
        if trail:
            c = mkt.b_c[b]
            best = max(best, c) if d > 0 else min(best, c)
            if d * (best - entry) >= risk:
                stop = max(stop, entry) if d > 0 else min(stop, entry)
            ch = best - d * cfg.trail_atr * mkt.atr[b]
            stop = max(stop, ch) if d > 0 else min(stop, ch)
        b += 1
    if exit_px is None:
        exit_px, reason = mkt.b_c[-1], "data_end"
    fee_out = maker if reason == "target" else taker
    cost = (taker * entry + fee_out * exit_px) / risk
    gross = d * (exit_px - entry) / risk
    return {"r": gross - cost, "gross_r": gross, "cost_r": cost, "reason": reason}


def resolve(mkt: Market, policy: str, side: int, lock_ts: int, lock_price: float, risk: float,
            cfg: LabConfig | None = None, rng: random.Random | None = None) -> dict[str, Any]:
    """Change in R versus taking the stop, for one locked trade.

    With ``rng`` set, the direction is a coin flip: the control.
    """
    import bisect
    cfg = cfg or LabConfig()
    lock_bar = max(0, bisect.bisect_right(mkt.b_ts, lock_ts) - 1)
    max_bar = lock_bar + int(cfg.max_wait_h * 3_600_000 // mkt.tf_ms)
    dec = decide(mkt, policy, lock_bar, side, max_bar)
    if dec is None:
        taker = (cfg.taker_bps + cfg.slippage_bps) / 1e4
        cost = 2 * taker * abs(lock_price) / risk
        swap = 2 * cfg.swap_bps_day_per_leg / 1e4 * abs(lock_price) / risk * cfg.max_wait_h / 24
        return {"delta_r": -(cost + swap), "decided": False, "kept": 0, "reason": "never", "wait_h": cfg.max_wait_h}
    b, d = dec
    if rng is not None:
        d = rng.choice((-1, 1))
    wait_h = max(0.0, (mkt.b_ts[b] + mkt.tf_ms - lock_ts) / 3_600_000)
    swap = 2 * cfg.swap_bps_day_per_leg / 1e4 * abs(lock_price) / risk * wait_h / 24
    t = _trade(mkt, b, d, risk, cfg, trail=(policy == "trend_trail"))
    return {"delta_r": t["r"] - swap, "decided": True, "kept": "original" if d == side else "hedge",
            "reason": t["reason"], "gross_r": t.get("gross_r", 0.0), "cost_r": t["cost_r"] + swap,
            "wait_h": wait_h}


def build_market(mins: Sequence[Any], tf: int = 60, trend_days: int = 30) -> Market:
    """Chart bars, spans and causal per-bar signals from 1-minute candles."""
    import bisect
    from types import SimpleNamespace

    from . import flow_state as fs
    from .trend_regime import trend_sign_for_bars

    bars = fs.flow_bars(mins, tf)
    ns = [SimpleNamespace(ts=b.ts, tf=tf, open=b.open, high=b.high, low=b.low, close=b.close,
                          volume=b.volume, taker_buy_volume=(b.volume + b.delta) / 2) for b in bars]
    trend = trend_sign_for_bars(ns, trend_days)
    cfg = fs.FlowConfig()
    blocks = fs.annotate(fs.flow_blocks(bars, tf, cfg.block), tf, cfg)
    span_ms = tf * 60_000 * cfg.block
    by_ts = {blk.ts: blk for blk in blocks}
    flow, flow_dir = [], []
    for b in bars:
        key = (b.ts // span_ms) * span_ms
        blk = by_ts.get(key)
        if not (blk is not None and b.ts + tf * 60_000 == key + span_ms and blk.n_bars == cfg.block):
            blk = by_ts.get(key - span_ms)
            if blk is not None and blk.n_bars != cfg.block:
                blk = None
        flow.append(blk.state if blk is not None else "unready")
        flow_dir.append(0 if blk is None or blk.delta == 0 else (1 if blk.delta > 0 else -1))
    mts = [m.ts for m in mins]
    span = [(bisect.bisect_left(mts, b.ts), bisect.bisect_left(mts, b.ts + tf * 60_000)) for b in bars]
    atr, s_, tr_prev = [], 0.0, []
    for i, b in enumerate(bars):
        pc = bars[i - 1].close if i else b.close
        tr = max(b.high, pc) - min(b.low, pc)
        tr_prev.append(tr)
        s_ += tr - (tr_prev[i - 14] if i >= 14 else 0.0)
        atr.append(s_ / min(i + 1, 14))
    return Market(b_ts=[b.ts for b in bars], b_c=[b.close for b in bars], b_h=[b.high for b in bars],
                  b_l=[b.low for b in bars], m_ts=mts, m_o=[m.open for m in mins], m_h=[m.high for m in mins],
                  m_l=[m.low for m in mins], m_c=[m.close for m in mins], span=span, trend=trend,
                  flow=flow, flow_dir=flow_dir, atr=atr, tf_ms=tf * 60_000)


__all__ = ["POLICIES", "LabConfig", "Market", "decide", "resolve", "build_market"]
