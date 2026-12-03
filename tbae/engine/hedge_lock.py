"""Hedge-lock instead of a stop: lock the loss, then unlock on a reversal cue.

The idea being tested
---------------------
When a trade reaches its stop, do not close it.  Open the same size in the
opposite direction instead, so the loss is "locked", and keep both legs.
Later, close the leg that is in profit when either

* **flow cue** — the last closed 4-bar block is a capitulation state
  (``pressure`` or ``max`` by default: the states that sit on swing highs and
  lows, see docs/FLOW_STATE.md) *and* price has gone at least
  ``unlock_min_r`` R further against the original trade, or
* **signal cue** — the strategy itself emits a new entry in the original
  trade's direction on the same symbol.

The original leg is then naked again.  It is closed at the price where the
whole position is back to ``target_r`` R (0 = the loss fully recovered), or
at a protective stop ``stop_buffer_r`` R beyond the extreme reached while
locked, or after ``max_hold_h`` hours.  If no cue comes within
``max_lock_h`` hours, both legs are closed.

What the arithmetic says before any data
----------------------------------------
While both legs are open the net position is **zero**: the locked P&L is
exactly the stopped-out P&L, whatever price does.  Closing one leg at ``Pu``
leaves the other one, so from then on

    hedge result = s * (P_exit - Pu)          (s = +1 long, -1 short)

which is, to the cent, the result of **closing at the stop and re-entering
at Pu** — the same trade with the same exits.  The two differ only in costs:
the hedge pays the same number of fills plus overnight swap/funding on two
legs for the whole lock, and when no cue ever comes it pays two extra fills
for nothing.  :func:`simulate` computes both versions side by side, and the
tests pin the equality, so the study measures the one thing that matters:
whether the unlock cue is a good *re-entry* signal.

Crypto perpetuals: an equal long and short on one account pay and receive
the same funding, so ``swap_bps_day_per_leg`` defaults to 0.  Forex/CFD/gold
swaps usually charge both legs; set it to the broker's rate there.
"""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from typing import Any, Sequence


@dataclass
class HedgeConfig:
    unlock_states: tuple[str, ...] = ("pressure", "max")
    unlock_min_r: float = 0.5           # price must be this far beyond the stop before a flow unlock
    unlock_on_signal: bool = True
    target_r: float = 0.0               # close the original leg when the whole position is back to this R
    stop_buffer_r: float = 0.10         # protective stop beyond the extreme seen while locked
    max_lock_h: float = 168.0           # no cue in 7 days: close both legs
    max_hold_h: float = 168.0           # after unlock: close the original leg at market after this
    taker_bps: float = 2.0
    slippage_bps: float = 2.0
    maker_bps: float = 1.0
    swap_bps_day_per_leg: float = 0.0

    def validate(self) -> "HedgeConfig":
        if self.unlock_min_r < 0 or self.stop_buffer_r < 0:
            raise ValueError("unlock_min_r and stop_buffer_r must be >= 0")
        if self.max_lock_h <= 0 or self.max_hold_h <= 0:
            raise ValueError("max_lock_h and max_hold_h must be > 0")
        return self


@dataclass
class Minute:
    ts: int
    open: float
    high: float
    low: float
    close: float


@dataclass
class LockResult:
    outcome: str                         # "recovered" | "stopped" | "time" | "never_unlocked" | "no_data"
    cue: str | None = None               # "flow" | "signal"
    lock_ts: int = 0
    unlock_ts: int | None = None
    exit_ts: int | None = None
    unlock_price: float | None = None
    exit_price: float | None = None
    gross_r: float = 0.0                 # P&L after the lock, in R (identical for hedge and re-entry)
    hedge_cost_r: float = 0.0
    reentry_cost_r: float = 0.0
    hedge_r: float = 0.0                 # net change vs taking the stop, hedge version
    reentry_r: float = 0.0               # net change vs taking the stop, close-and-re-enter version
    locked_hours: float = 0.0
    meta: dict[str, Any] = field(default_factory=dict)


def _fill_cost_r(bps: float, price: float, risk: float) -> float:
    return bps / 1e4 * price / risk


def simulate(side: int, entry: float, risk: float, lock_ts: int, lock_price: float,
             minutes: Sequence[Minute], states: Sequence[tuple[int, str]],
             signals: Sequence[tuple[int, int]], cfg: HedgeConfig | None = None,
             minute_ts: Sequence[int] | None = None) -> LockResult:
    """One stopped trade, hedge-locked at ``lock_price`` at ``lock_ts``.

    ``minutes`` are 1-minute candles (any span; only those after ``lock_ts``
    are read; pass their timestamps as ``minute_ts`` when calling many times
    over the same series).  ``states`` are ``(known_at_ts, flow_state)`` pairs: the state
    of a block becomes usable at the close of its last bar.  ``signals`` are
    ``(ts, side)`` entries the strategy emitted.  Everything is read in time
    order, so nothing after a decision is used to make it.
    """
    cfg = (cfg or HedgeConfig()).validate()
    s = 1 if side > 0 else -1
    res = LockResult(outcome="no_data", lock_ts=lock_ts)
    mts = minute_ts if minute_ts is not None else [m.ts for m in minutes]
    k0 = bisect.bisect_right(mts, lock_ts)
    if k0 >= len(minutes) or risk <= 0:
        return res
    taker = cfg.taker_bps + cfg.slippage_bps
    st_ts = [x[0] for x in states]
    sig = sorted((t, sd) for t, sd in signals if t > lock_ts and (sd > 0) == (s > 0))
    sig_i = 0
    extreme = lock_price              # worst price for the original leg since the lock
    unlock = None

    def state_at(ts: int) -> str | None:
        j = bisect.bisect_right(st_ts, ts) - 1
        return states[j][1] if j >= 0 else None

    k = k0
    lock_end = lock_ts + int(cfg.max_lock_h * 3_600_000)
    while k < len(minutes):
        m = minutes[k]
        if m.ts > lock_end:
            break
        extreme = min(extreme, m.low) if s > 0 else max(extreme, m.high)
        beyond = s * (lock_price - extreme) / risk            # R travelled past the stop
        while sig_i < len(sig) and sig[sig_i][0] <= m.ts:
            if cfg.unlock_on_signal:
                unlock = (m.ts, m.open, "signal")
                break
            sig_i += 1
        if unlock is None and cfg.unlock_states and m.ts % 3_600_000 == 3_540_000:
            stt = state_at(m.ts + 60_000)                      # this minute closes an hourly bar
            if stt in cfg.unlock_states and beyond >= cfg.unlock_min_r:
                unlock = (m.ts + 60_000, m.close, "flow")
        if unlock is not None:
            break
        k += 1

    locked_until = unlock[0] if unlock else min(lock_end, minutes[min(k, len(minutes) - 1)].ts)
    res.locked_hours = (locked_until - lock_ts) / 3_600_000
    swap = 2 * cfg.swap_bps_day_per_leg / 1e4 * lock_price / risk * res.locked_hours / 24.0
    if unlock is None:
        # both legs closed at market when the lock times out: the hedge leg's opening fill
        # replaced the stop fill, so the extra is the two closing fills plus swap
        last_px = minutes[max(k0, min(k, len(minutes)) - 1)].close
        res.outcome = "never_unlocked"
        res.exit_ts = locked_until
        res.hedge_cost_r = 2 * _fill_cost_r(taker, last_px, risk) + swap
        res.hedge_r = -res.hedge_cost_r
        res.reentry_r = 0.0
        return res

    u_ts, pu, cue = unlock
    res.cue, res.unlock_ts, res.unlock_price = cue, u_ts, pu
    # the whole position is back to target_r at this price (the hedge leg already banked s*(lock - pu))
    target_px = entry + s * target_r_price(cfg.target_r, risk) - (lock_price - pu)
    stop_px = extreme - s * cfg.stop_buffer_r * risk
    hold_end = u_ts + int(cfg.max_hold_h * 3_600_000)
    exit_px = reason = exit_ts = None
    kk = bisect.bisect_left(mts, u_ts)
    while kk < len(minutes):
        m = minutes[kk]
        if m.ts > hold_end:
            break
        if m.ts >= u_ts:
            if (s > 0 and m.low <= stop_px) or (s < 0 and m.high >= stop_px):
                exit_px, reason, exit_ts = (min(m.open, stop_px) if s > 0 else max(m.open, stop_px)), "stopped", m.ts
                break
            if (s > 0 and m.high >= target_px) or (s < 0 and m.low <= target_px):
                exit_px, reason, exit_ts = (max(m.open, target_px) if s > 0 else min(m.open, target_px)), "recovered", m.ts
                break
        kk += 1
    if exit_px is None:
        last = minutes[min(kk, len(minutes)) - 1]
        exit_px, reason, exit_ts = last.close, "time", last.ts
    res.outcome, res.exit_price, res.exit_ts = reason, exit_px, exit_ts
    res.gross_r = s * (exit_px - pu) / risk
    exit_bps = cfg.maker_bps if reason == "recovered" else taker
    # Fills after the stop, relative to simply taking it (one market fill at the stop):
    #   hedge   : open hedge at the stop (replaces the stop fill), close hedge at pu,
    #             close the original at exit                      -> 2 extra fills + swap
    #   re-entry: stop fill as usual, open at pu, close at exit    -> 2 extra fills
    res.reentry_cost_r = _fill_cost_r(taker, pu, risk) + _fill_cost_r(exit_bps, exit_px, risk)
    res.hedge_cost_r = res.reentry_cost_r + swap
    res.hedge_r = res.gross_r - res.hedge_cost_r
    res.reentry_r = res.gross_r - res.reentry_cost_r
    res.meta = {"target_px": target_px, "stop_px": stop_px}
    return res


def target_r_price(target_r: float, risk: float) -> float:
    return target_r * risk


__all__ = ["HedgeConfig", "Minute", "LockResult", "simulate"]
