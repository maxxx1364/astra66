#!/usr/bin/env python3
"""The "open road" filter on every timeframe and their combinations.

Reads the ``trades.csv`` written by ``levels_study.py``.  A trade has an
open road on a timeframe when no confirmed swing of that timeframe stands in
its way (no swing high above a long's entry, no swing low below a short's).

For each signal and each filter: trades, win rate, mean net R, t, both halves
of the data and the four symbols.  The filters:

* ``open:<tf>``          open road on that one timeframe
* ``open:<a>+<b>...``    open on all of the listed timeframes
* ``opencount>=n``       open on at least n of the five timeframes
* ``room:<tf>>=2R``      open, or the level ahead at least 2 stop distances away
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections.abc import Callable
from typing import Any

SPLIT_MS = 1748736000000          # 2025-06-01
TFS = ("1h", "4h", "1d", "1w", "1M")
SYMS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "XRPUSDT")
SIGNALS = ("TBAE", "FB", "FB+T", "B", "PC", "ER", "RANDOM")


def _open(r: dict[str, str], tf: str) -> bool:
    return r[f"room_{tf}"] == ""


def _far(r: dict[str, str], tf: str, x: float) -> bool:
    v = r[f"room_{tf}"]
    return v == "" or float(v) >= x


def filters() -> list[tuple[str, Callable[[dict[str, str]], bool]]]:
    out: list[tuple[str, Callable[[dict[str, str]], bool]]] = [("all", lambda r: True)]
    for tf in TFS:
        out.append((f"open:{tf}", lambda r, tf=tf: _open(r, tf)))
    for combo in (("1h", "4h"), ("4h", "1d"), ("1d", "1w"), ("1h", "4h", "1d"), ("4h", "1d", "1w"),
                  ("1h", "4h", "1d", "1w")):
        out.append(("open:" + "+".join(combo), lambda r, c=combo: all(_open(r, t) for t in c)))
    for n in (1, 2, 3, 4):
        out.append((f"opencount>={n}", lambda r, n=n: sum(_open(r, t) for t in TFS) >= n))
    for tf in ("4h", "1d", "1w"):
        out.append((f"room:{tf}>=2R", lambda r, tf=tf: _far(r, tf, 2.0)))
    return out


def st(xs: list[float]) -> dict[str, float]:
    n = len(xs)
    if n == 0:
        return {"n": 0, "mean": 0.0, "t": 0.0, "win": 0.0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": m, "t": m / (sd / math.sqrt(n)) if sd > 0 else 0.0,
            "win": 100.0 * sum(1 for x in xs if x > 0) / n}


def report(rows: list[dict[str, str]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for sig in SIGNALS:
        sel = [r for r in rows if r["signal"] == sig]
        if not sel:
            continue
        out[sig] = {}
        for name, f in filters():
            k = [r for r in sel if f(r)]
            rec = st([float(r["r_net"]) for r in k])
            rec["h1"] = st([float(r["r_net"]) for r in k if int(r["entry_ts"]) < SPLIT_MS])["mean"]
            rec["h2"] = st([float(r["r_net"]) for r in k if int(r["entry_ts"]) >= SPLIT_MS])["mean"]
            rec["sym"] = {s: st([float(r["r_net"]) for r in k if r["symbol"] == s])["mean"] for s in SYMS}
            rec["sym_pos"] = sum(1 for s in SYMS if rec["sym"][s] > 0)
            rec["robust"] = bool(rec["n"] >= 40 and rec["h1"] > 0 and rec["h2"] > 0 and rec["sym_pos"] >= 3)
            out[sig][name] = rec
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("trades", help="trades.csv from levels_study.py")
    ap.add_argument("--json", default="")
    ap.add_argument("--signals", default=",".join(SIGNALS))
    a = ap.parse_args(argv)
    with open(a.trades, newline="") as fh:
        rows = list(csv.DictReader(fh))
    rep = report(rows)
    want = [s.strip() for s in a.signals.split(",") if s.strip()]
    for sig in want:
        if sig not in rep:
            continue
        print(f"\n== {sig}")
        print(f"  {'filter':22s} {'n':>5s} {'win%':>5s} {'E[R]':>7s} {'t':>5s} {'h1':>7s} {'h2':>7s}  symbols")
        for name, r in rep[sig].items():
            syms = " ".join(f"{s[:3]}{r['sym'][s]:+.2f}" for s in SYMS)
            flag = "  *" if r["robust"] else ""
            print(f"  {name:22s} {r['n']:5d} {r['win']:5.1f} {r['mean']:+7.3f} {r['t']:+5.1f} "
                  f"{r['h1']:+7.3f} {r['h2']:+7.3f}  {syms}{flag}")
    if a.json:
        with open(a.json, "w") as fh:
            json.dump(rep, fh, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
