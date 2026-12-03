"""Recovery lab: decisions are causal and the kept leg is priced correctly."""

from __future__ import annotations

import random

import pytest

from engine import recovery_lab as rl

H = 3_600_000
M = 60_000


def market(prices: list[float], trend: list[int], flow: list[str], flow_dir: list[int]) -> rl.Market:
    """One bar per price, each bar one minute wide inside an hourly slot."""
    n = len(prices)
    m_ts = [i * H for i in range(n)]
    opens = [prices[0]] + prices[:-1]
    return rl.Market(b_ts=list(m_ts), b_c=list(prices), b_h=[max(o, c) for o, c in zip(opens, prices)],
                     b_l=[min(o, c) for o, c in zip(opens, prices)], m_ts=m_ts, m_o=opens,
                     m_h=[max(o, c) for o, c in zip(opens, prices)], m_l=[min(o, c) for o, c in zip(opens, prices)],
                     m_c=list(prices), span=[(i, i + 1) for i in range(n)], trend=trend, flow=flow,
                     flow_dir=flow_dir, atr=[1.0] * n, tf_ms=H)


FREE = rl.LabConfig(maker_bps=0, taker_bps=0, slippage_bps=0)


def test_flip_keeps_the_hedge_at_once():
    mk = market([100.0] * 10, [0] * 10, ["quiet"] * 10, [0] * 10)
    assert rl.decide(mk, "flip", 3, side=1, max_bar=9) == (3, -1)


def test_trend_waits_for_a_known_sign_and_no_veto():
    trend = [0, 0, 0, 0, 1, 1, 1, 1]
    flow = ["quiet", "quiet", "quiet", "quiet", "balanced", "explosive", "trend", "trend"]
    mk = market([100.0] * 8, trend, flow, [0] * 8)
    assert rl.decide(mk, "trend", 1, side=-1, max_bar=7) == (6, 1)


def test_flow_needs_a_go_state_and_no_trend_disagreement():
    flow = ["quiet", "strong", "strong", "max"]
    fdir = [0, -1, 1, 1]
    trend = [1, 1, 1, 1]
    mk = market([100.0] * 4, trend, flow, fdir)
    assert rl.decide(mk, "flow", 0, side=-1, max_bar=3) == (2, 1)    # bar 1 disagrees with the trend


def test_kept_leg_hits_its_2r_target():
    # decided at bar 0 (flip, short original -> keep long), entry at bar 1 open = 100, R = 1
    prices = [100.0, 100.0, 101.0, 102.5]
    mk = market(prices, [0] * 4, ["quiet"] * 4, [0] * 4)
    r = rl.resolve(mk, "flip", side=-1, lock_ts=0, lock_price=100.0, risk=1.0, cfg=FREE)
    assert r["kept"] == "hedge" and r["reason"] == "target"
    assert r["delta_r"] == pytest.approx(2.0)


def test_kept_leg_stops_at_one_r():
    prices = [100.0, 100.0, 99.5, 98.0]
    mk = market(prices, [0] * 4, ["quiet"] * 4, [0] * 4)
    r = rl.resolve(mk, "flip", side=-1, lock_ts=0, lock_price=100.0, risk=1.0, cfg=FREE)
    assert r["reason"] == "stop" and r["delta_r"] == pytest.approx(-1.0)


def test_no_decision_costs_two_fills():
    mk = market([100.0] * 5, [0] * 5, ["quiet"] * 5, [0] * 5)
    r = rl.resolve(mk, "trend", side=1, lock_ts=0, lock_price=100.0, risk=1.0,
                   cfg=rl.LabConfig(max_wait_h=3))
    assert not r["decided"] and r["delta_r"] == pytest.approx(-2 * 4e-4 * 100.0)


def test_control_keeps_the_timing_and_only_changes_direction():
    prices = [100.0, 100.0, 101.0, 102.5]
    mk = market(prices, [0] * 4, ["quiet"] * 4, [0] * 4)
    real = rl.resolve(mk, "flip", side=-1, lock_ts=0, lock_price=100.0, risk=1.0, cfg=FREE)
    dirs = set()
    for s in range(20):
        c = rl.resolve(mk, "flip", side=-1, lock_ts=0, lock_price=100.0, risk=1.0, cfg=FREE,
                       rng=random.Random(s))
        assert c["wait_h"] == real["wait_h"]
        dirs.add(c["kept"])
    assert dirs == {"original", "hedge"}
