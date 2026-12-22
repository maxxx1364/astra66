"""External entries ride the engine's entry path, and the flow-entry candidates
read only blocks that had closed by the decision bar."""

from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))

import flow_entry_study as fe                                      # noqa: E402
from engine import backtest as BT                                  # noqa: E402
from engine import pipeline                                        # noqa: E402
from engine.flow_state import blocks_for_bars, states_for_bars     # noqa: E402
from engine.trend_regime import trend_sign_for_bars                # noqa: E402

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def res():
    return pipeline.run(days=30, seed=11, tf=60)


def test_blocks_and_states_agree(res):
    blocks = blocks_for_bars(res.bars)
    states = states_for_bars(res.bars)
    assert [b.state if b else "unready" for b in blocks] == states


def test_candidates_are_causal(res):
    """Truncating the data after bar k must not change any decision up to k."""
    bars = res.bars
    full = fe.candidate_entries(bars, blocks_for_bars(bars), trend_sign_for_bars(bars, 30))
    k = int(len(bars) * 0.7)
    cut = bars[:k]
    part = fe.candidate_entries(cut, blocks_for_bars(cut), trend_sign_for_bars(cut, 30))
    for name in fe.CANDIDATES:
        a = {i: s.side for i, s in full[name].items() if i < k - 4}
        b = {i: s.side for i, s in part[name].items() if i < k - 4}
        assert a == b, name


def test_external_entries_take_the_engine_path(res):
    blocks = blocks_for_bars(res.bars)
    decision = [i for i in range(1, len(blocks)) if blocks[i] is not None and blocks[i] is not blocks[i - 1]]
    ext = fe.control_entries(decision, 40, seed=5)
    r = BT.run_backtest(res, bt_cfg=BT.BacktestConfig(entry_mode="external", external_entries=ext))
    assert r.trades
    assert len(r.trades) <= len(ext)
