#!/usr/bin/env python3
"""Line up TBAE_System_EA output with the Python engine and report the gaps.

    python3 scripts/compare_mt5_parity.py \
        --ea-diag   "<Common>/Files/TBAE_diag_BTCUSDT.csv" \
        --py-diag   ../reports/mt5/TBAE_pydiag_BTCUSDT.csv \
        --ea-model  "<Common>/Files/TBAE_model_BTCUSDT.csv" \
        --py-trades ../reports/trades/BTCUSDT_trades.csv

Per-bar diagnostics are matched on the bar's open time.  For each column the
report gives the share of bars that agree and the first bar that does not, so
a port error shows up as "category agrees 100%, flow 97% from 2024-03-02" and
points straight at the stage to fix.  Numbers agree when they are within a
relative tolerance (``--rtol``).

Trades are matched on the entry bar.  The report counts matched trades, the
ones only one side took, how often side and exit reason agree, and the mean
gross R of each side over the matched set.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import math
import sys
from typing import Any

TEXT = ("category", "flow", "failed")
INT = ("timing_band", "trend_sign", "trend_state", "cand_side", "accepted")
NUM = ("chart_pct", "system_pct", "adx", "rsi", "vol_z", "atr_rank", "vol_regime", "sigma_atr", "score")


def _read(path: str) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _iso(t: int) -> str:
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime("%Y-%m-%d %H:%M")


def _same(col: str, a: str, b: str, rtol: float) -> bool:
    a, b = (a or "").strip(), (b or "").strip()
    if col in TEXT:
        return a.split() == b.split() if col == "failed" else a == b
    if col in INT:
        try:
            return int(float(a or 0)) == int(float(b or 0))
        except ValueError:
            return a == b
    if not a and not b:
        return True
    try:
        x, y = float(a), float(b)
    except ValueError:
        return a == b
    return math.isclose(x, y, rel_tol=rtol, abs_tol=1e-6)


def compare_diag(ea: list[dict[str, str]], py: list[dict[str, str]], rtol: float = 1e-3) -> dict[str, Any]:
    pe = {int(float(r["time"])): r for r in py}
    rows = [(int(float(r["time"])), r) for r in ea]
    common = [(t, r, pe[t]) for t, r in rows if t in pe]
    out: dict[str, Any] = {"ea_bars": len(ea), "py_bars": len(py), "common": len(common),
                           "only_ea": len(rows) - len(common), "only_py": len(pe) - len(common), "columns": {}}
    for col in TEXT + INT + NUM:
        if not common or col not in common[0][1] or col not in common[0][2]:
            continue
        ok, first = 0, None
        for t, a, b in common:
            if _same(col, a[col], b[col], rtol):
                ok += 1
            elif first is None:
                first = {"time": _iso(t), "ea": a[col], "py": b[col]}
        out["columns"][col] = {"agree": ok / len(common), "first_diff": first}
    sig_ea = {t for t, r in rows if r.get("accepted", "0").strip() == "1"}
    sig_py = {int(float(r["time"])) for r in py if r.get("accepted", "0").strip() == "1"}
    out["signals"] = {"ea": len(sig_ea), "py": len(sig_py), "both": len(sig_ea & sig_py),
                      "only_ea": sorted(_iso(t) for t in sig_ea - sig_py)[:10],
                      "only_py": sorted(_iso(t) for t in sig_py - sig_ea)[:10]}
    return out


def compare_trades(ea: list[dict[str, str]], py: list[dict[str, str]]) -> dict[str, Any]:
    pe = {int(float(r["entry_ts"])) // 1000: r for r in py}
    ee = {int(float(r["entry_unix"])): r for r in ea}
    both = sorted(set(pe) & set(ee))
    side = sum(1 for t in both if ee[t]["side"] == pe[t]["side"])
    reason = sum(1 for t in both if ee[t]["exit_reason"].split(":")[0] == pe[t]["exit_reason"].split(":")[0])

    def mean(xs: list[float]) -> float | None:
        return sum(xs) / len(xs) if xs else None
    ea_r = [float(ee[t]["r_gross"]) for t in both]
    py_r = [float(pe[t]["gross_pnl"]) / float(pe[t]["risk_cash"]) for t in both if float(pe[t]["risk_cash"]) > 0]
    return {"ea_trades": len(ee), "py_trades": len(pe), "matched": len(both),
            "side_agree": side / len(both) if both else None,
            "exit_reason_agree": reason / len(both) if both else None,
            "ea_mean_r_gross": mean(ea_r), "py_mean_r_gross": mean(py_r),
            "ea_mean_r_net_all": mean([float(r["r_net"]) for r in ea]),
            "py_mean_r_net_all": mean([float(r["r_multiple"]) for r in py]),
            "only_ea": sorted(_iso(t) for t in set(ee) - set(pe))[:10],
            "only_py": sorted(_iso(t) for t in set(pe) - set(ee))[:10]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--ea-diag")
    ap.add_argument("--py-diag")
    ap.add_argument("--ea-model")
    ap.add_argument("--py-trades")
    ap.add_argument("--rtol", type=float, default=1e-3)
    a = ap.parse_args(argv)
    if a.ea_diag and a.py_diag:
        r = compare_diag(_read(a.ea_diag), _read(a.py_diag), a.rtol)
        print(f"bars: EA {r['ea_bars']}  Python {r['py_bars']}  common {r['common']}  "
              f"only EA {r['only_ea']}  only Python {r['only_py']}")
        print(f"{'column':12s} {'agree':>8s}  first difference")
        for col, v in r["columns"].items():
            fd = v["first_diff"]
            note = "" if fd is None else f"{fd['time']}  EA={fd['ea']!r}  Python={fd['py']!r}"
            print(f"{col:12s} {100 * v['agree']:7.2f}%  {note}")
        s = r["signals"]
        print(f"signals: EA {s['ea']}  Python {s['py']}  both {s['both']}")
        if s["only_ea"]:
            print("  only EA:", ", ".join(s["only_ea"]))
        if s["only_py"]:
            print("  only Python:", ", ".join(s["only_py"]))
    if a.ea_model and a.py_trades:
        r = compare_trades(_read(a.ea_model), _read(a.py_trades))
        print()
        for k, v in r.items():
            print(f"{k:20s} {v}")
    if not ((a.ea_diag and a.py_diag) or (a.ea_model and a.py_trades)):
        ap.error("give --ea-diag with --py-diag, and/or --ea-model with --py-trades")
    return 0


if __name__ == "__main__":
    sys.exit(main())
