"""Hedge-lock: the arithmetic, the cues, and causality."""

from __future__ import annotations

import random

import pytest

from engine import hedge_lock as hl

H = 3_600_000
M = 60_000


def path(prices: list[float], t0: int = 0) -> list[hl.Minute]:
    """One minute per price; open = previous close, high/low = the two."""
    out, prev = [], prices[0]
    for i, p in enumerate(prices):
        out.append(hl.Minute(ts=t0 + i * M, open=prev, high=max(prev, p), low=min(prev, p), close=p))
        prev = p
    return out


def drop_then_recover(depth: float = 98.0, top: float = 100.5) -> list[hl.Minute]:
    # 0..59 slide from 99 to depth, 60..179 flat, 180..299 climb to top
    px = [99 - (99 - depth) * i / 59 for i in range(60)] + [depth] * 120 + \
         [depth + (top - depth) * i / 119 for i in range(120)]
    return path(px)


CFG0 = hl.HedgeConfig(taker_bps=0, slippage_bps=0, maker_bps=0)


class TestArithmetic:
    def test_flow_cue_unlocks_and_the_loss_is_recovered(self):
        mins = drop_then_recover()
        states = [(H, "pressure")]                     # known at the close of the first hour
        r = hl.simulate(1, entry=100.0, risk=1.0, lock_ts=-1, lock_price=99.0,
                        minutes=mins, states=states, signals=[], cfg=CFG0)
        assert r.cue == "flow" and r.unlock_ts == H
        assert r.unlock_price == pytest.approx(98.0)
        assert r.outcome == "recovered"
        # the whole position is flat again at 99 = entry - (lock - unlock): +1R after the lock
        assert r.exit_price == pytest.approx(99.0)
        assert r.gross_r == pytest.approx(1.0)

    def test_hedge_equals_close_and_reenter_except_swap(self):
        rng = random.Random(3)
        for _ in range(200):
            px, p = [], 99.0
            for _ in range(600):
                p += rng.gauss(0, 0.08)
                px.append(p)
            mins = path(px)
            states = [(H * h, rng.choice(["pressure", "max", "quiet", "balanced"])) for h in range(1, 11)]
            sigs = [(rng.randrange(1, 600) * M, rng.choice([1, -1])) for _ in range(2)]
            side = rng.choice([1, -1])
            cfg = hl.HedgeConfig(swap_bps_day_per_leg=3.0)
            r = hl.simulate(side, 100.0 if side > 0 else 98.0, 1.0, -1, 99.0, mins, states, sigs, cfg)
            if r.outcome == "never_unlocked":
                assert r.reentry_r == 0.0 and r.hedge_r < 0
                continue
            swap = 2 * 3.0 / 1e4 * 99.0 / 1.0 * r.locked_hours / 24
            assert r.hedge_r == pytest.approx(r.reentry_r - swap, abs=1e-12)

    def test_no_cue_means_both_legs_closed_for_pure_cost(self):
        mins = path([99 - 0.001 * i for i in range(300)])
        cfg = hl.HedgeConfig(max_lock_h=2)
        r = hl.simulate(1, 100.0, 1.0, -1, 99.0, mins, states=[(H, "quiet"), (2 * H, "quiet")],
                        signals=[], cfg=cfg)
        assert r.outcome == "never_unlocked"
        assert r.gross_r == 0.0 and r.reentry_r == 0.0
        # two closing fills (taker 2 bp + slippage 2 bp each), no swap by default
        assert r.hedge_cost_r == pytest.approx(2 * 4.0 / 1e4 * mins[120].close, rel=1e-3)
        assert r.hedge_r == pytest.approx(-r.hedge_cost_r)

    def test_after_unlock_a_new_extreme_stops_the_original(self):
        px = [99 - 1.0 * i / 59 for i in range(60)] + [98 - 2.0 * i / 59 for i in range(60)]
        r = hl.simulate(1, 100.0, 1.0, -1, 99.0, path(px), [(H, "max")], [], CFG0)
        assert r.cue == "flow" and r.outcome == "stopped"
        assert r.exit_price == pytest.approx(98.0 - 0.1)
        assert r.gross_r == pytest.approx(-0.1)


class TestCues:
    def test_signal_in_the_original_direction_unlocks_at_that_minute(self):
        mins = drop_then_recover()
        r = hl.simulate(1, 100.0, 1.0, -1, 99.0, mins, states=[], signals=[(90 * M, 1)], cfg=CFG0)
        assert r.cue == "signal" and r.unlock_ts == 90 * M

    def test_signal_against_the_original_is_ignored(self):
        mins = drop_then_recover()
        r = hl.simulate(1, 100.0, 1.0, -1, 99.0, mins, states=[], signals=[(90 * M, -1)],
                        cfg=hl.HedgeConfig(max_lock_h=4))
        assert r.outcome == "never_unlocked"

    def test_flow_cue_needs_price_beyond_the_stop(self):
        mins = path([99.0 - 0.2 * i / 59 for i in range(60)] + [98.8] * 120)
        r = hl.simulate(1, 100.0, 1.0, -1, 99.0, mins, [(H, "pressure"), (2 * H, "pressure")], [],
                        hl.HedgeConfig(max_lock_h=3))
        assert r.outcome == "never_unlocked", "only 0.2R past the stop: below unlock_min_r"

    def test_a_state_is_not_used_before_its_block_closes(self):
        mins = drop_then_recover()
        r = hl.simulate(1, 100.0, 1.0, -1, 99.0, mins, states=[(2 * H, "pressure")], signals=[], cfg=CFG0)
        assert r.unlock_ts == 2 * H, "the state known at 2h must not unlock at the 1h close"


def test_config_validation():
    with pytest.raises(ValueError):
        hl.HedgeConfig(max_lock_h=0).validate()
