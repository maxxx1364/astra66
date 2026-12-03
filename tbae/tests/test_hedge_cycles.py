"""Hedge-lock unwinding between levels: hand-computed scenarios."""

from __future__ import annotations

import bisect
import random
from types import SimpleNamespace as NS

import pytest

from engine import flow_state as fs
from engine import hedge_cycles as hc

H = 3_600_000
M = 60_000


def build(hourly_targets: list[float], dip: dict[int, float] | None = None):
    """Minute path that walks linearly between hourly targets; ``dip`` forces
    one hour's low (a swing).  Returns (bars, minutes, span)."""
    mins = []
    prev = hourly_targets[0]
    for hr, tgt in enumerate(hourly_targets):
        for k in range(60):
            p = prev + (tgt - prev) * (k + 1) / 60
            lo = min(prev if k == 0 else mins[-1].close, p)
            hi = max(prev if k == 0 else mins[-1].close, p)
            if dip and hr in dip and k == 30:
                lo = dip[hr]
            mins.append(NS(ts=hr * H + k * M, open=mins[-1].close if mins else prev, high=hi, low=lo,
                           close=p, volume=1.0, taker_buy_volume=0.5))
        prev = tgt
    bars = fs.flow_bars(mins, 60)
    ts = [m.ts for m in mins]
    span = [(bisect.bisect_left(ts, b.ts), bisect.bisect_left(ts, b.ts + H)) for b in bars]
    return bars, mins, span


def scenario(after: list[float]):
    # 0..25: flat at 102 with a confirmed swing low of 98 at hour 10;
    # 26: slide to the stop at 100 (entry 101, 1R = 1.0); lock at the end of hour 26
    path = [102.0] * 26 + [100.0] + after
    bars, mins, span = build(path, dip={10: 98.0})
    return bars, mins, span, 27 * H - M


CFG = hc.CycleConfig(target_mode="lock", maker_bps=0, taker_bps=0, slippage_bps=0)


def test_one_cycle_recovers_the_whole_loss():
    # locked at 100, falls to the 98 support, then climbs back to 100.5
    bars, mins, span, lock = scenario([99.0, 98.0, 98.5, 99.5, 100.5, 100.5])
    v = hc.View(bars, mins, span, mirror=False, tf_minutes=60)
    r = hc.run(v, entry=101.0, risk=1.0, lock_ts=lock, lock_price=100.0, cfg=CFG)
    assert r["outcome"] == "recovered"
    assert r["unhedges"] == 1
    # banked 100 - 98 = 2; whole position flat at 99 -> total 0 vs -1 at the stop: +1R
    assert r["delta_r"] == pytest.approx(1.0, abs=1e-6)


def test_a_broken_support_relocks_and_costs_the_buffer():
    # falls to 98 (unhedge), keeps falling to 96: re-hedge at 97.75, then nothing below
    bars, mins, span, lock = scenario([99.0, 98.0, 97.0, 96.0] + [96.0] * 30)
    v = hc.View(bars, mins, span, mirror=False, tf_minutes=60)
    cfg = hc.CycleConfig(target_mode="lock", maker_bps=0, taker_bps=0, slippage_bps=0, max_days=1)
    r = hc.run(v, entry=101.0, risk=1.0, lock_ts=lock, lock_price=100.0, cfg=cfg)
    assert r["breakdowns"] == 1 and r["outcome"] == "time"
    assert r["gross_delta_r"] == pytest.approx(-0.25, abs=1e-6)


def test_a_short_is_the_mirror_image():
    bars, mins, span, lock = scenario([99.0, 98.0, 98.5, 99.5, 100.5, 100.5])
    mirrored = [NS(ts=m.ts, open=-m.open + 400, high=-m.low + 400, low=-m.high + 400, close=-m.close + 400,
                   volume=1.0, taker_buy_volume=0.5) for m in mins]
    mb = fs.flow_bars(mirrored, 60)
    v = hc.View(mb, mirrored, span, mirror=True, tf_minutes=60)
    r = hc.run(v, entry=299.0, risk=1.0, lock_ts=lock, lock_price=300.0, cfg=CFG)
    assert r["outcome"] == "recovered"
    assert r["delta_r"] == pytest.approx(1.0, abs=1e-6)


def test_an_unconfirmed_swing_is_not_a_level():
    # no support exists below the lock except the bottom being made now
    path = [102.0] * 26 + [100.0, 99.0, 98.0, 98.5, 99.5, 100.5, 100.5]
    bars, mins, span = build(path)
    v = hc.View(bars, mins, span, mirror=False, tf_minutes=60)
    r = hc.run(v, entry=101.0, risk=1.0, lock_ts=27 * H - M, lock_price=100.0,
               cfg=hc.CycleConfig(target_mode="lock", max_days=0.25))
    assert r["unhedges"] == 0


def test_costs_are_charged_and_noise_control_runs():
    bars, mins, span, lock = scenario([99.0, 98.0, 98.5, 99.5, 100.5, 100.5])
    v = hc.View(bars, mins, span, mirror=False, tf_minutes=60)
    paid = hc.run(v, 101.0, 1.0, lock, 100.0, hc.CycleConfig(target_mode="lock"))
    assert paid["outcome"] == "recovered" and paid["cost_r"] > 0
    # "recovered" means flat after costs: the exit is placed high enough to pay for them
    assert paid["delta_r"] == pytest.approx(1.0, abs=0.01)
    assert paid["gross_delta_r"] > paid["delta_r"]
    noisy = hc.run(v, 101.0, 1.0, lock, 100.0, hc.CycleConfig(target_mode="lock", level_noise_atr=1.0),
                   rng=random.Random(1))
    assert noisy["outcome"] in ("recovered", "time", "max_cycles", "data_end")


def test_config_validation():
    with pytest.raises(ValueError):
        hc.CycleConfig(target_mode="moon").validate()
