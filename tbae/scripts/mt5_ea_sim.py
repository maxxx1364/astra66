#!/usr/bin/env python3
"""Run TBAE_System_EA.mq5 in Python, on real Binance minutes.

    python3 scripts/mt5_ea_sim.py --symbols BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT --out ../reports/mt5_sim

This is a line-by-line transliteration of ``mt5/TBAE_System_EA.mq5``.  The
function names match the MQL5 ones, so a difference found here points at the
same line there.  It plays the role of the MetaTrader Strategy Tester until
the EA can be compiled on a real terminal:

* the **model layer** (what the EA writes to ``TBAE_model_<SYM>.csv``) runs at
  every hourly close exactly as the EA does;
* the **execution layer** is emulated the way the tester runs it in
  "1 minute OHLC" mode on the data symbol itself: a limit order rests from the
  signal bar's close, the stop sits on the server and fills at its price (or
  the open on a gap), tranche partials fire on the minute after a target is
  touched, and everything else follows the model at the hourly close.

It also writes the EA's per-bar diagnostics, so ``compare_mt5_parity.py`` can
line them up with the engine (``export_mt5_signals.py``) the same way it will
for the real EA's files.
"""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import math
import os
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

EPS = 1e-12
WEAK_T, BIG_T, PRESS_T = 20.0, 55.0, 80.0
REF_PCT, REF_TRIM, REF_MIN = 98.0, 0.02, 200
DAY_MS = 86_400_000
CAT_NAMES = ("weak", "pressure", "energetic", "strong", "medium")
CAT_WEAK, CAT_PRESSURE, CAT_ENERGETIC, CAT_STRONG, CAT_MEDIUM = range(5)
FS_NAMES = ("max", "explosive", "pressure", "balanced", "quiet", "strong", "trend", "absorption")
ROAD_TFS = ("1h", "4h", "1d", "1w", "1M")


def road_key(ts: int, tf: str) -> tuple[int, int]:
    """Start and end (ms, UTC) of the timeframe candle holding ts; weeks start Monday."""
    hour, day = 3_600_000, 86_400_000
    if tf in ("1h", "4h"):
        n = hour * (1 if tf == "1h" else 4)
        return ts // n * n, ts // n * n + n
    if tf == "1d":
        return ts // day * day, ts // day * day + day
    if tf == "1w":
        s0 = (ts + 3 * day) // (7 * day) * 7 * day - 3 * day
        return s0, s0 + 7 * day
    d = datetime.fromtimestamp(ts / 1000, tz=timezone.utc)
    a = datetime(d.year, d.month, 1, tzinfo=timezone.utc)
    b = datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=timezone.utc)
    return int(a.timestamp() * 1000), int(b.timestamp() * 1000)


FS_UNREADY, FS_MAX, FS_EXPLOSIVE, FS_PRESSURE, FS_BALANCED, FS_QUIET, FS_STRONG, FS_TREND, FS_ABSORPTION = range(-1, 8)


@dataclass
class Inputs:
    tf: int = 60
    signal_mode: str = "flowbreak"   # EA InpSignalMode: "flowbreak" (docs/FLOW_ENTRY.md) or "tbae"
    fb_lookback: int = 20
    fb_trend: bool = True
    fb_stop_sigma: float = 8.80
    fb_max_stop_pct: float = 3.20
    road_filter: bool = False        # EA InpRoadFilter: skip a signal when a swing of a chosen timeframe stands in its way
    road_tfs: str = "1h,4h"          # EA InpRoad1H..InpRoad1M (docs/LEVELS_STUDY.md section 3)
    road_k: int = 2                  # candles each side that confirm a swing
    road_memory: int = 60            # recent swings of each kind kept as live levels
    min_edge_score: float = 0.45
    honest_fill: bool = True      # engine default since the fix: a limit fills at the first minute that
                                  # touches it and the position is walked from that minute
    cooldown_bars: int = 2
    max_signals_day: int = 8
    flow_veto: str = "balanced,explosive"
    flow_block: int = 4
    trend_days: int = 30
    pullback_sigma: float = 0.90
    pullback_ttl: int = 4
    stop_structure_max: bool = False
    stop_sigma: float = 4.40
    min_stop_pct: float = 0.12
    max_stop_pct: float = 1.60
    tp1_r: float = 1.0
    tp1_share: float = 0.40
    tp2_r: float = 2.0
    tp2_share: float = 0.35
    be_after_r: float = 1.0
    be_buffer_sigma: float = 0.10
    chandelier_mult: float = 3.0
    trail_start_r: float = 0.80
    max_bars_held: int = 64
    time_stop_bars: int = 8
    time_stop_min_r: float = 0.30
    events: bool = True
    intrabar_check: bool = True
    short_peak_as_python: bool = False      # True = the engine's old bug (short peak from the high)
    risk_pct: float = 0.75
    ramp: bool = True
    vol_target_pct: float = 30.0
    periods_per_year: float = 8766.0
    max_leverage: float = 3.0
    max_pos_pct: float = 60.0
    max_total_risk_pct: float = 2.5
    max_trades_day: int = 12
    daily_loss_pct: float = 3.0
    max_dd_kill_pct: float = 18.0
    max_consec_loss: int = 6
    halt_bars: int = 24
    allow_short: bool = True
    taker_bps: float = 2.0
    maker_bps: float = 1.0
    slip_bps: float = 2.0


def clamp(x, lo, hi):
    return lo if x < lo else (min(x, hi))


def safe_div(a, b, d):
    if b == 0.0:
        return d
    q = a / b
    return q if math.isfinite(q) else d


def tanh01(x, scale):
    return 0.5 + 0.5 * math.tanh(clamp(x, -8, 8) / max(scale, EPS))


def bell(x, c, w):
    z = (x - c) / max(w, EPS)
    return math.exp(-0.5 * z * z)


def sign(x):
    return 1 if x > 0 else (-1 if x < 0 else 0)


def percentile(s, n, p):
    if n <= 0:
        return 0.0
    if n == 1:
        return s[0]
    k = (n - 1) * (clamp(p, 0, 100) / 100.0)
    lo, hi = int(math.floor(k)), int(math.ceil(k))
    if lo == hi:
        return s[lo]
    f = k - lo
    return s[lo] * (1.0 - f) + s[hi] * f


def build_ref(sorted_vals, n):
    if n <= 0:
        return 0.0
    trim = int(n * REF_TRIM)
    if trim >= n:
        trim = 0
    kept = n - trim
    if kept <= 0:
        kept = n
    return percentile(sorted_vals, kept, REF_PCT)


def wilder(x, out, i, p):
    if i < p - 1:
        out[i] = sum(x[:i + 1]) / (i + 1)
        return
    if i == p - 1:
        h = sum(x[:p]) / p
        for k in range(i + 1):
            out[k] = h
        return
    out[i] = (out[i - 1] * (p - 1) + x[i]) / p


def ema(x, out, i, p):
    a = 2.0 / (p + 1.0)
    if i < p - 1:
        out[i] = x[0] if i == 0 else a * x[i] + (1 - a) * out[i - 1]
        return
    if i == p - 1:
        h = sum(x[:p]) / p
        for k in range(i + 1):
            out[k] = h
        return
    out[i] = a * x[i] + (1 - a) * out[i - 1]


@dataclass
class HBar:
    ts: int = 0
    o: float = 0.0
    h: float = 0.0
    l: float = 0.0
    c: float = 0.0
    vol: float = 0.0
    tb: float = 0.0
    nmin: int = 0
    s_total: float = 0.0
    chart_abs: float = 0.0
    eff: float = 0.0
    tail: float = 0.0
    imb: float = 0.0
    rvvar: float = 0.0
    rv: float = 0.0
    sigma: float = 0.0
    sigma_atr: float = 0.0
    atr: float = 0.0
    atr_pct: float = 0.0
    vreg: float = 0.0
    cpct: float = 0.0
    spct: float = 0.0
    ready: bool = False
    cat: int = 0
    wd: int = 0
    hr: int = 0
    band: int = 0
    vwap: float = 0.0
    dvw: float = 0.0
    dema: float = 0.0
    dhi: float = 0.0
    dlo: float = 0.0
    shi: float = 0.0
    slo: float = 0.0
    volz: float = 0.0
    rank: float = 0.0
    roc: float = 0.0
    rsi: float = 0.0
    pdi: float = 0.0
    mdi: float = 0.0
    adx: float = 0.0
    ema_f: float = 0.0
    ema_m: float = 0.0
    ema_s: float = 0.0
    tstate: int = 0
    flow: int = FS_UNREADY
    tsign: int = 0
    sig_side: int = 0
    sig_strat: int = 0
    sig_score: float = 0.0
    sig_ok: bool = False
    sig_cand: bool = False
    sig_fail: str = ""
    sig_level: float = 0.0
    sig_dist: float = 0.0


@dataclass
class MPend:
    active: bool
    side: int
    sig: int
    created: int
    level: float
    dist: float


@dataclass
class MPos:
    open: bool = False
    side: int = 0
    sig: int = 0
    entry_index: int = 0
    bars_held: int = 0
    tightened: int = 0
    strat: int = 0
    cat: int = 0
    entry_ts: int = 0
    entry: float = 0.0
    stop: float = 0.0
    dist: float = 0.0
    hi: float = 0.0
    lo: float = 0.0
    peak_r: float = 0.0
    trough_r: float = 0.0
    share: float = 0.0
    score: float = 0.0
    be: bool = False
    tfill: list = field(default_factory=lambda: [False, False])
    gross_r: float = 0.0
    cost_px: float = 0.0
    risk_cash: float = 0.0
    qty: float = 0.0
    reason: str = ""
    events: str = ""
    nfilled: int = 0


@dataclass
class XPos:
    """Broker position of the execution layer (tester on the data symbol)."""
    side: int
    entry: float
    vol: float              # in units of the initial volume (1.0 = full)
    init_vol: float
    sl: float
    dist: float             # model 1R in price, for R accounting
    entry_ts: int
    sig: int
    gross: float = 0.0      # sum of closed_vol * side * (fill - entry)
    fees: float = 0.0       # price units per unit initial volume
    reasons: list = field(default_factory=list)


class EA:
    def __init__(self, inp: Inputs, symbol: str = "SYM") -> None:
        self.I = inp
        self.sym = symbol
        self.B: list[HBar] = []
        n0 = 0
        self.S = {k: [] for k in ("c", "tr", "atr", "sig", "siga", "up", "dn", "ups", "dns", "trs", "dx", "adx",
                                  "g", "l", "gs", "ls", "ef", "em", "es", "atrp")}
        _ = n0
        self.M: list[tuple] = []           # (t, o, h, l, c, v, tb) of the bar being built
        self.cur_key = -1
        self.cs: list[float] = []
        self.ss: list[float] = []
        self.T_n = [[0] * 24 for _ in range(7)]
        self.T_sys = [[0.0] * 24 for _ in range(7)]
        self.T_ch = [[0.0] * 24 for _ in range(7)]
        self.T_eff = [[0.0] * 24 for _ in range(7)]
        self.T_band = [[0] * 24 for _ in range(7)]
        self.T_have = False
        self.VZ_n = [[0] * 24 for _ in range(7)]
        self.VZ_s = [[0.0] * 24 for _ in range(7)]
        self.VZ_q = [[0.0] * 24 for _ in range(7)]
        self.VZ_gn, self.VZ_gs, self.VZ_gq = 0, 0.0, 0.0
        self.vw_day, self.pv, self.vv = -1, 0.0, 0.0
        self.last_hi = self.last_lo = 0.0
        self.K: list[dict] = []
        self.K_last_built = -10**9
        self.K_ref = (0.0, 0.0, 0.0, 0.0)
        self.K_have = False
        self.R = {tf: {"c": [], "hi": [], "lo": []} for tf in ROAD_TFS}
        self.D_day: list[int] = []
        self.D_cl: list[float] = []
        self.last_sig = -10**9
        self.sig_day = -1
        self.sig_day_count = 0
        self.veto = {FS_NAMES.index(s.strip()) for s in inp.flow_veto.split(",") if s.strip() in FS_NAMES}
        self.P: list[MPend] = []
        self.Q = MPos()
        self.fill_k = 0
        self.catchup: tuple | None = None
        self.open_prev = 0
        self.R_equity = self.R_peak = self.R_cash = self.R_day_start = 100_000.0
        self.R_day_pnl = 0.0
        self.R_day = -1
        self.R_trades_today = self.R_total = self.R_consec = 0
        self.R_halted, self.R_halt_reason, self.R_halt_until = False, "", 0
        self.model_trades: list[dict] = []
        self.diag: list[list] = []
        # execution
        self.live_from_ms = 0
        self.X: XPos | None = None
        self.X_orders: dict[int, dict] = {}     # signal index -> resting limit
        self.exec_trades: list[dict] = []
        self.exec_notes: dict[str, int] = {}

    # ------------------------------------------------------------ system bar
    def system_bar(self, b: HBar) -> None:
        M = self.M
        n = len(M)
        b.o, b.c = M[0][1], M[n - 1][4]
        b.h, b.l = M[0][2], M[0][3]
        b.vol = b.tb = 0.0
        s_tot = rv = 0.0
        legs = [0.0] * n
        for k in range(n):
            _, o, h, l, c, v, tb = M[k]
            b.h = max(b.h, h)
            b.l = min(b.l, l)
            b.vol += v
            b.tb += tb
            leg = c - o if k == 0 else c - M[k - 1][4]
            legs[k] = leg
            s_tot += abs(leg)
            if k == 0:
                if o > 0 and c > 0:
                    lg = math.log(c / o)
                    rv += lg * lg
            elif M[k - 1][4] > 0 and c > 0:
                lg = math.log(c / M[k - 1][4])
                rv += lg * lg
        b.nmin = n
        b.s_total = s_tot
        b.chart_abs = abs(b.c - b.o)
        b.eff = clamp(safe_div(b.chart_abs, s_tot, 0.0), 0, 1)
        kt = int(max(1, math.ceil(n / 3.0)))
        b.tail = sum(legs[n - kt:])
        b.rvvar = rv
        if b.vol <= EPS:
            b.imb = 0.0
        elif b.tb > EPS:
            b.imb = clamp((2 * b.tb - b.vol) / b.vol, -1, 1)
        else:
            buy = sum(m[5] for m in M if m[4] > m[1])
            sell = sum(m[5] for m in M if m[4] < m[1])
            b.imb = clamp(safe_div(buy - sell, buy + sell, 0.0), -1, 1)

    # ------------------------------------------------------------ annotate
    def annotate(self, i: int) -> None:
        B, S = self.B, self.S
        b = B[i]
        for arr in S.values():
            arr.append(0.0)
        tr = b.h - b.l if i == 0 else max(b.h - b.l, abs(b.h - B[i - 1].c), abs(b.l - B[i - 1].c))
        S["tr"][i] = tr
        S["c"][i] = b.c
        gk = 0.0
        if b.h > 0 and b.l > 0 and b.o > 0 and b.c > 0:
            hl, co = math.log(b.h / b.l), math.log(b.c / b.o)
            gk = max(0.5 * hl * hl - (2.0 * math.log(2.0) - 1.0) * co * co, 0.0)
        blend = 0.5 * gk + 0.5 * b.rvvar
        b.rv = math.sqrt(max(b.rvvar, 0)) * b.c
        b.sigma = math.sqrt(max(blend, 0)) * b.c
        S["sig"][i] = b.sigma
        wilder(S["tr"], S["atr"], i, 14)
        wilder(S["sig"], S["siga"], i, 14)
        S["atrp"][i] = safe_div(S["atr"][i], b.c, 0) * 100.0
        if i == 13:
            for k in range(14):
                S["atrp"][k] = safe_div(S["atr"][k], S["c"][k], 0) * 100.0
                B[k].atr, B[k].sigma_atr, B[k].atr_pct = S["atr"][k], S["siga"][k], S["atrp"][k]
        b.atr, b.sigma_atr, b.atr_pct = S["atr"][i], S["siga"][i], S["atrp"][i]
        lo = max(0, i - 99)
        w = sorted(S["sig"][lo:i + 1])
        med = percentile(w, len(w), 50.0)
        b.vreg = clamp(safe_div(b.sigma, med, 1.0), 0, 100) if med > EPS else 1.0
        # reference + category
        bisect.insort(self.cs, b.chart_abs)
        bisect.insort(self.ss, b.s_total)
        if i + 1 < REF_MIN:
            b.cpct = b.spct = 0.0
            b.ready = False
            b.cat = CAT_WEAK
        else:
            cr, sr = build_ref(self.cs, len(self.cs)), build_ref(self.ss, len(self.ss))
            b.cpct = b.chart_abs / cr * 100.0 if cr > 0 else 0.0
            b.spct = b.s_total / sr * 100.0 if sr > 0 else 0.0
            b.ready = cr > 0 and sr > 0
            if b.cpct < WEAK_T and b.spct < WEAK_T:
                b.cat = CAT_WEAK
            elif b.spct >= PRESS_T and b.cpct < WEAK_T:
                b.cat = CAT_PRESSURE
            elif b.cpct >= BIG_T and b.spct >= BIG_T:
                b.cat = CAT_ENERGETIC
            elif b.cpct >= BIG_T and b.spct < BIG_T:
                b.cat = CAT_STRONG
            else:
                b.cat = CAT_MEDIUM
        # timing
        dtm = datetime.fromtimestamp(b.ts / 1000, timezone.utc)
        b.wd, b.hr = dtm.weekday(), dtm.hour
        b.band = self.T_band[b.wd][b.hr] if (i >= 500 and self.T_have) else 0
        self.T_n[b.wd][b.hr] += 1
        self.T_sys[b.wd][b.hr] += b.spct
        self.T_ch[b.wd][b.hr] += b.cpct
        self.T_eff[b.wd][b.hr] += b.eff
        if (i + 1) % 96 == 0:
            self.rescore_timing()
        # indicators
        ema(S["c"], S["ef"], i, 9)
        ema(S["c"], S["em"], i, 21)
        ema(S["c"], S["es"], i, 50)
        b.ema_f, b.ema_m, b.ema_s = S["ef"][i], S["em"][i], S["es"][i]
        if i == 0:
            S["up"][i] = S["dn"][i] = 0.0
        else:
            um, dm = b.h - B[i - 1].h, B[i - 1].l - b.l
            S["up"][i] = um if (um > dm and um > 0) else 0.0
            S["dn"][i] = dm if (dm > um and dm > 0) else 0.0
        wilder(S["tr"], S["trs"], i, 14)
        wilder(S["up"], S["ups"], i, 14)
        wilder(S["dn"], S["dns"], i, 14)
        k0 = 0 if i == 13 else i
        for k in range(k0, i + 1):
            pd = 100 * safe_div(S["ups"][k], S["trs"][k], 0)
            md = 100 * safe_div(S["dns"][k], S["trs"][k], 0)
            S["dx"][k] = 100 * safe_div(abs(pd - md), pd + md, 0)
            B[k].pdi, B[k].mdi = pd, md
        wilder(S["dx"], S["adx"], i, 14)
        b.adx = S["adx"][i]
        if i == 0:
            S["g"][i] = S["l"][i] = 0.0
        else:
            d = b.c - B[i - 1].c
            S["g"][i], S["l"][i] = max(d, 0), max(-d, 0)
        wilder(S["g"], S["gs"], i, 14)
        wilder(S["l"], S["ls"], i, 14)
        den = S["gs"][i] + S["ls"][i]
        b.rsi = 50.0 if den <= EPS else 100.0 * S["gs"][i] / den
        tilt = clamp(safe_div(b.ema_f - b.ema_s, b.c, 0), -1, 1)
        upo = b.ema_f > b.ema_m > b.ema_s
        dno = b.ema_f < b.ema_m < b.ema_s
        strong, tl = b.adx >= 20.0, abs(tilt) >= 1e-4
        b.tstate = 1 if (upo and strong and tl) else (-1 if (dno and strong and tl) else 0)
        j = max(0, i - 5)
        b.roc = clamp(safe_div(b.c - B[j].c, abs(B[j].c), 0), -10, 10)
        day = b.ts // DAY_MS
        if day != self.vw_day:
            self.vw_day, self.pv, self.vv = day, 0.0, 0.0
        tp = (b.h + b.l + b.c) / 3.0
        wv = b.vol if b.vol > 0 else 1.0
        self.pv += tp * wv
        self.vv += wv
        b.vwap = safe_div(self.pv, self.vv, tp)
        sg = b.sigma if b.sigma > 0 else b.atr
        ssg = max(EPS, sg)
        b.dvw = clamp(safe_div(b.c - b.vwap, ssg, 0), -50, 50)
        b.dema = clamp(safe_div(b.c - b.ema_m, ssg, 0), -50, 50)
        b.dhi = b.dlo = 0.0
        if i > 0:
            lo = max(0, i - 20)
            b.dhi = max(B[k].h for k in range(lo, i))
            b.dlo = min(B[k].l for k in range(lo, i))
        j = i - 3
        if j >= 3:
            hj, lj = B[j].h, B[j].l
            hs = [B[k].h for k in range(j - 3, j + 4)]
            ls = [B[k].l for k in range(j - 3, j + 4)]
            if hj == max(hs) and hs.count(hj) == 1:
                self.last_hi = hj
            if lj == min(ls) and ls.count(lj) == 1:
                self.last_lo = lj
        b.shi, b.slo = self.last_hi, self.last_lo
        wd, hr = b.wd, b.hr
        b.volz = 0.0
        if self.VZ_n[wd][hr] >= 12:
            mu = self.VZ_s[wd][hr] / self.VZ_n[wd][hr]
            sd = math.sqrt(max(self.VZ_q[wd][hr] / self.VZ_n[wd][hr] - mu * mu, 0))
            b.volz = safe_div(b.vol - mu, sd, 0) if sd > EPS else 0.0
        elif self.VZ_gn >= 12:
            mu = self.VZ_gs / self.VZ_gn
            sd = math.sqrt(max(self.VZ_gq / self.VZ_gn - mu * mu, 0))
            b.volz = safe_div(b.vol - mu, sd, 0) if sd > EPS else 0.0
        self.VZ_n[wd][hr] += 1
        self.VZ_s[wd][hr] += b.vol
        self.VZ_q[wd][hr] += b.vol * b.vol
        self.VZ_gn += 1
        self.VZ_gs += b.vol
        self.VZ_gq += b.vol * b.vol
        lo = max(0, i - 199)
        m = i - lo + 1
        if m < 5:
            b.rank = 0.5
        else:
            a = S["atrp"]
            x = a[i]
            below = sum(1 for k in range(lo, i + 1) if a[k] < x)
            eq = sum(1 for k in range(lo, i + 1) if a[k] == x)
            b.rank = (below + 0.5 * eq) / m
        b.flow = self.flow_step(i)
        b.tsign = self.trend_step(i) if self.I.trend_days > 0 else 0
        self.road_step(i)

    def rescore_timing(self) -> None:
        cells = [(d, h) for d in range(7) for h in range(24) if self.T_n[d][h] > 0]
        if not cells:
            return
        sy = [self.T_sys[d][h] / self.T_n[d][h] for d, h in cells]
        ch = [self.T_ch[d][h] / self.T_n[d][h] for d, h in cells]
        ef = [self.T_eff[d][h] / self.T_n[d][h] for d, h in cells]

        def qr(xs, v):
            return (sum(1 for x in xs if x < v) + 0.5 * sum(1 for x in xs if x == v)) / len(xs)
        sc = [0.50 * qr(sy, sy[k]) + 0.35 * qr(ch, ch[k]) + 0.15 * qr(ef, ef[k]) for k in range(len(cells))]
        srt = sorted(sc)
        dead, hot = percentile(srt, len(srt), 33.0), percentile(srt, len(srt), 75.0)
        self.T_band = [[0] * 24 for _ in range(7)]
        for k, (d, h) in enumerate(cells):
            self.T_band[d][h] = -1 if sc[k] <= dead else (1 if sc[k] >= hot else 0)
        self.T_have = True

    # ------------------------------------------------------------ flow / trend
    def flow_classify(self, k: dict) -> int:
        rv, rd, rm, mv = k["rv"], k["rd"], k["rm"], k["mv"]
        if rv <= 0 or rd <= 0 or rm <= 0:
            return FS_UNREADY
        vp, dp = 100 * k["v"] / rv, 100 * k["d"] / rd
        move = k["c"] - k["o"]
        mp = 100 * abs(move) / rm
        if vp >= 100.0:
            return FS_MAX
        if k["v"] < mv and mp >= BIG_T:
            return FS_EXPLOSIVE
        if abs(dp) < WEAK_T:
            return FS_PRESSURE if vp >= BIG_T else (FS_BALANCED if vp >= WEAK_T else FS_QUIET)
        followed = mp >= WEAK_T and ((move > 0 and dp > 0) or (move < 0 and dp < 0))
        if followed:
            return FS_STRONG if vp >= BIG_T else FS_TREND
        return FS_ABSORPTION

    def flow_step(self, i: int) -> int:
        I, b, K = self.I, self.B[i], self.K
        tfms = I.tf * 60000
        span = tfms * I.flow_block
        key = (b.ts // span) * span
        if not K or K[-1]["ts"] != key:
            j = len(K)
            per_day = int(max(1, round(1440.0 / (I.tf * I.flow_block))))
            window = int(max(60, round(30.0 * per_day)))
            if j - self.K_last_built >= per_day or not self.K_have:
                hist = [K[k] for k in range(max(0, j - window), j) if K[k]["n"] == I.flow_block]
                if len(hist) >= 60:
                    hv = sorted(h["v"] for h in hist)
                    hd = sorted(abs(h["d"]) for h in hist)
                    hm = sorted(abs(h["c"] - h["o"]) for h in hist)
                    m = len(hist)
                    nt = int(m * REF_TRIM)
                    kept = m - nt if 0 < nt < m else m
                    self.K_ref = (build_ref(hv, m), build_ref(hd, m), build_ref(hm, m), sum(hv[:kept]) / kept)
                    self.K_have = True
                    self.K_last_built = j
            rv, rd, rm, mv = self.K_ref if self.K_have else (0.0, 0.0, 0.0, self.K_ref[3])
            K.append({"ts": key, "o": b.o, "c": b.c, "h": b.h, "l": b.l, "v": 0.0, "d": 0.0, "n": 0,
                      "st": FS_UNREADY, "rv": rv, "rd": rd, "rm": rm, "mv": mv})
        k = K[-1]
        k["c"] = b.c
        k["h"] = max(k["h"], b.h)
        k["l"] = min(k["l"], b.l)
        k["v"] += b.vol
        k["d"] += 2.0 * b.tb - b.vol
        k["n"] += 1
        k["st"] = self.flow_classify(k)
        if b.ts + tfms == key + span and k["n"] == I.flow_block:
            return k["st"]
        if len(K) >= 2 and K[-2]["ts"] == key - span and K[-2]["n"] == I.flow_block:
            return K[-2]["st"]
        return FS_UNREADY

    def trend_step(self, i: int) -> int:
        b, I = self.B[i], self.I
        tfms = I.tf * 60000
        d = b.ts // DAY_MS
        if self.D_day and self.D_day[-1] == d:
            self.D_cl[-1] = b.c
        else:
            self.D_day.append(d)
            self.D_cl.append(b.c)
        last_done = (b.ts + tfms) // DAY_MS - 1
        k = bisect.bisect_right(self.D_day, last_done) - 1
        if k < 0 or self.D_day[k] - self.D_day[0] < I.trend_days:
            return 0
        j = bisect.bisect_right(self.D_day, self.D_day[k] - I.trend_days) - 1
        if j < 0:
            return 0
        r = self.D_cl[k] / self.D_cl[j] - 1.0
        return 1 if r > 0 else (-1 if r < 0 else 0)

    # ------------------------------------------------------------ signals
    @staticmethod
    def sigma_of(b: HBar) -> float:
        for v in (b.sigma_atr, b.sigma, b.atr):
            if v > EPS:
                return v
        return max(b.c * 0.002, EPS)

    def generate(self, i: int) -> None:
        I, b = self.I, self.B[i]
        b.sig_cand = b.sig_ok = False
        b.sig_side, b.sig_score, b.sig_fail = 0, 0.0, ""
        if I.signal_mode == "flowbreak":
            self.flow_break(i)
            return
        if i < REF_MIN or not b.ready:
            return
        if b.cat in (CAT_STRONG, CAT_ENERGETIC):
            strat = 0
        elif b.cat == CAT_PRESSURE:
            strat = 1
        else:
            return
        b.sig_cand, b.sig_strat = True, strat
        if strat == 0:
            side = sign(b.c - b.o)
        else:
            v = sign(b.tail) + sign(b.imb)
            side = 1 if v > 0 else (-1 if v < 0 else 0)
        b.sig_side = side
        if side == 0:
            b.sig_fail = "direction "
            return
        fail = ""
        num = den = 0.0
        st = b.tstate
        if st == side:
            ok = True
        elif st == 0:
            ok = (side > 0 and b.pdi > b.mdi and b.roc > 0) or (side < 0 and b.mdi > b.pdi and b.roc < 0)
        else:
            ok = False
        adx_ok = b.adx >= 18.0
        if not adx_ok and strat == 0:
            ok = False
        c = 1.0 if st == side else (0.55 if (st == 0 and adx_ok) else 0.1)
        num += 0.18 * c
        den += 0.18
        if not ok:
            fail += "trend "
        ok = 0.10 <= b.rank <= 0.997 and 0.30 <= b.vreg <= 7.00
        c = bell(b.rank, 0.60, 0.32) * clamp(1.25 - abs(b.vreg - 1.0) * 0.25, 0, 1)
        num += 0.12 * clamp(c, 0, 1)
        den += 0.12
        if not ok:
            fail += "volatility "
        num += 0.12 * tanh01(b.volz - 0.50, 1.2)
        den += 0.12
        agree = b.imb * side
        num += 0.10 * tanh01((agree - 0.20) / 0.20, 1.0)
        den += 0.10
        brk = (b.dhi > 0 and b.c > b.dhi) if side > 0 else (b.dlo > 0 and b.c < b.dlo)
        sg = b.sigma_atr if b.sigma_atr > 0 else max(b.sigma, EPS)
        dist = abs(b.c - b.ema_m) / sg
        pb = dist <= 1.6 and ((side > 0 and b.c >= b.ema_m) or (side < 0 and b.c <= b.ema_m))
        num += 0.10 * (1.0 if brk else (0.75 if pb else 0.15))
        den += 0.10
        comp = 1.0 if b.chart_abs > EPS else 0.0
        c = clamp((b.eff - 0.12) / (0.38 - 0.12), 0, 1) if strat == 0 else clamp((0.60 - b.eff) / 0.60, 0, 1)
        c = 0.5 * c + 0.5 * clamp(comp, 0, 1)
        num += 0.16 * c
        den += 0.16
        if max(b.dvw * side, b.dema * side) > 5.0:
            fail += "extension "
        num += 0.10 * (1.0 if b.band == 1 else (0.6 if b.band == 0 else 0.1))
        den += 0.10
        if b.band == -1:
            fail += "timing "
        c = clamp((b.cpct - BIG_T) / BIG_T, 0, 1) if strat == 0 else clamp((b.spct - PRESS_T) / (100.0 - PRESS_T), 0, 1)
        num += 0.22 * c
        den += 0.22
        b.sig_score = clamp(safe_div(num, den, 0), 0, 1)
        if b.flow >= 0 and b.flow in self.veto:
            fail += "flowstate "
        if I.trend_days > 0 and b.tsign != 0 and b.tsign != side:
            fail += "trendregime "
        if b.sig_score < I.min_edge_score:
            fail += "quality "
        day = b.ts // DAY_MS
        today = self.sig_day_count if day == self.sig_day else 0
        if (i - self.last_sig) <= I.cooldown_bars and self.last_sig > -100000000:
            fail += "cooldown "
        elif today >= I.max_signals_day:
            fail += "daily_cap "
        if I.road_filter and not self.road_open(side, b.c):
            fail += "road "
        b.sig_fail = fail
        b.sig_ok = fail == ""
        if b.sig_ok:
            self.last_sig = i
            if day != self.sig_day:
                self.sig_day, self.sig_day_count = day, 0
            self.sig_day_count += 1

    def flow_break(self, i: int) -> None:
        """EA FlowBreak: decided on the bar that closes a complete flow block (study candidate FB / FB+T)."""
        I, b, K = self.I, self.B[i], self.K
        if i < REF_MIN or not K:
            return
        tfms = I.tf * 60000
        span = tfms * I.flow_block
        k = K[-1]
        if k["ts"] != (b.ts // span) * span or b.ts + tfms != k["ts"] + span or k["n"] != I.flow_block:
            return
        if k["st"] == FS_UNREADY:
            return
        past = [x for x in K[:-1] if x["n"] == I.flow_block][-I.fb_lookback:]
        if len(past) < I.fb_lookback:
            return
        hi, lo = max(x["h"] for x in past), min(x["l"] for x in past)
        brk = 1 if k["c"] > hi else (-1 if k["c"] < lo else 0)
        if not brk:
            return
        b.sig_cand, b.sig_strat, b.sig_side, b.sig_score = True, 0, brk, 0.5
        fail = ""
        if not ((brk > 0 and k["d"] > 0) or (brk < 0 and k["d"] < 0)):
            fail += "flow_delta "
        if k["st"] not in (FS_MAX, FS_STRONG):
            fail += "flow_state "
        if I.fb_trend and b.tsign != brk:
            fail += "trendregime "
        if I.road_filter and not self.road_open(brk, b.c):
            fail += "road "
        b.sig_fail = fail
        b.sig_ok = fail == ""

    # ------------------------------------------------------------ open road (engine/mtf_levels.py)
    def road_step(self, i: int) -> None:
        b = self.B[i]
        bar_ms = self.I.tf * 60000
        for tf in ROAD_TFS:
            st = self.R[tf]
            c = st["c"]
            s0, e0 = road_key(b.ts, tf)
            if c and c[-1]["start"] != s0 and not c[-1]["closed"]:
                self.road_close(tf)                  # a gap skipped this candle's last bar
            if not c or c[-1]["start"] != s0:
                c.append({"start": s0, "end": e0, "h": b.h, "l": b.l, "closed": False})
            else:
                c[-1]["h"] = max(c[-1]["h"], b.h)
                c[-1]["l"] = min(c[-1]["l"], b.l)
            if b.ts + bar_ms == e0:
                self.road_close(tf)

    def road_close(self, tf: str) -> None:
        st, k = self.R[tf], self.I.road_k
        c = st["c"]
        c[-1]["closed"] = True
        j = len(c) - 1 - k
        if j < k:
            return
        x = c[j]
        before, after = c[j - k:j], c[j + 1:j + 1 + k]
        if all(x["h"] > y["h"] for y in before) and all(x["h"] >= y["h"] for y in after):
            st["hi"].append(x["h"])
        if all(x["l"] < y["l"] for y in before) and all(x["l"] <= y["l"] for y in after):
            st["lo"].append(x["l"])

    def road_open(self, side: int, price: float) -> bool:
        m = self.I.road_memory
        for tf in (t.strip() for t in self.I.road_tfs.split(",") if t.strip()):
            st = self.R[tf]
            if side > 0 and any(h > price for h in st["hi"][-m:]):
                return False
            if side < 0 and any(lo < price for lo in st["lo"][-m:]):
                return False
        return True

    # ------------------------------------------------------------ model
    def plan_dist(self, si: int, side: int) -> float:
        I, d = self.I, self.B[si]
        if d.sig_dist > 0:
            return d.sig_dist
        fb = I.signal_mode == "flowbreak"
        px, sg = d.c, self.sigma_of(d)
        dist = (I.fb_stop_sigma if fb else I.stop_sigma) * sg
        if I.stop_structure_max:
            if side > 0:
                pivot = d.slo if d.slo > 0 else d.l
                raw = px - (pivot - 0.30 * sg)
            else:
                pivot = d.shi if d.shi > 0 else d.h
                raw = (pivot + 0.30 * sg) - px
            st = clamp(raw, 1.20 * sg, 3.20 * sg)
            if raw <= 0:
                st = 1.20 * sg
            dist = max(dist, st)
        lo, hi = px * I.min_stop_pct / 100.0, px * (I.fb_max_stop_pct if fb else I.max_stop_pct) / 100.0
        if dist < lo:
            dist = lo
        elif dist > hi:
            dist = hi
        if dist <= EPS:
            dist = max(lo, EPS)
        if px - side * dist <= 0:
            dist = px * 0.5
        return dist

    def pullback_level(self, si: int, side: int) -> float:
        b = self.B[si]
        if b.sig_level > 0:
            return b.sig_level
        return b.c - side * self.I.pullback_sigma * self.sigma_of(b)

    def r_of(self, px: float) -> float:
        Q = self.Q
        return Q.side * (px - Q.entry) / Q.dist if Q.dist > 0 else 0.0

    def upd_extremes(self, hh: float, ll: float) -> None:
        Q = self.Q
        Q.hi = max(Q.hi, hh)
        Q.lo = min(Q.lo, ll) if Q.lo != 0 else ll
        fav, adv = Q.hi, Q.lo
        if not self.I.short_peak_as_python and Q.side < 0:
            fav, adv = Q.lo, Q.hi
        Q.peak_r = max(Q.peak_r, self.r_of(fav))
        Q.trough_r = min(Q.trough_r, self.r_of(adv))

    def better(self, cand: float) -> bool:
        Q = self.Q
        if Q.dist <= 0:
            return True
        return cand > Q.stop if Q.side > 0 else cand < Q.stop

    def risk_roll_day(self, ts: int) -> None:
        d = ts // DAY_MS
        if d != self.R_day:
            self.R_day, self.R_day_start, self.R_day_pnl, self.R_trades_today = d, self.R_equity, 0.0, 0
            if self.R_halted and self.R_halt_reason == "daily_loss_limit":   # expires with the day
                self.R_halted, self.R_halt_reason = False, ""

    def risk_can_open(self, side: int, ts: int, i: int) -> tuple[bool, str]:
        I = self.I
        self.risk_roll_day(ts)
        if self.R_halted and self.R_halt_until > i:
            return False, "halted:" + self.R_halt_reason
        if self.R_halted and self.R_halt_reason == "max_drawdown":
            return False, "halted:max_drawdown"
        if self.R_halted:
            self.R_halted, self.R_halt_reason, self.R_consec = False, "", 0
        if side < 0 and not I.allow_short:
            return False, "shorting_disabled"
        if self.open_prev >= 1:
            return False, "max_open_positions"
        if self.R_trades_today >= I.max_trades_day:
            return False, "max_trades_per_day"
        if I.daily_loss_pct > 0 and self.R_day_pnl <= -(I.daily_loss_pct / 100.0) * self.R_day_start:
            self.R_halted, self.R_halt_reason, self.R_halt_until = True, "daily_loss_limit", i + 10**9
            return False, "daily_loss_limit"
        dd = 1.0 - self.R_equity / self.R_peak if self.R_peak > 0 else 0.0
        if I.max_dd_kill_pct > 0 and dd * 100.0 >= I.max_dd_kill_pct:
            self.R_halted, self.R_halt_reason, self.R_halt_until = True, "max_drawdown", 10**12
            return False, "max_drawdown"
        if I.max_consec_loss > 0 and self.R_consec >= I.max_consec_loss:
            self.R_halted, self.R_halt_reason, self.R_halt_until = True, "consecutive_losses", i + I.halt_bars
            return False, "consecutive_losses"
        return True, ""

    def ramp(self) -> float:
        if not self.I.ramp or self.R_total >= 20:
            return 1.0
        return clamp(0.5 + 0.5 * (self.R_total / 20.0), 0.5, 1.0)

    def model_qty(self, price: float, dist: float, d: HBar) -> float:
        I = self.I
        q = (self.R_equity * I.risk_pct * self.ramp() / 100.0) / dist
        sg = d.sigma_atr if d.sigma_atr > 0 else d.sigma
        if I.vol_target_pct > 0 and sg > 0:
            ann = sg / price * math.sqrt(max(I.periods_per_year, 1))
            if ann > EPS:
                q = min(q, (I.vol_target_pct / 100.0) / ann * self.R_equity / price)
        q = min(q, I.max_leverage * self.R_equity / price, I.max_pos_pct / 100.0 * self.R_equity / price)
        return min(q, I.max_total_risk_pct / 100.0 * self.R_equity / dist)

    def model_open(self, od: MPend, i: int, fill: float) -> None:
        ok, why = self.risk_can_open(od.side, self.B[i].ts, i)
        if not ok:
            self.exec_cancel(od.sig, close_orphan=True, why="model_blocked:" + why)
            return
        q = self.model_qty(fill, od.dist, self.B[od.sig])
        if q <= 0 or q * fill < 10.0:
            self.exec_cancel(od.sig, close_orphan=True, why="model_size")
            return
        d = self.B[od.sig]
        self.Q = Q = MPos(open=True, side=od.side, sig=od.sig, entry_index=i, entry_ts=self.B[i].ts, entry=fill,
                          dist=od.dist, stop=fill - od.side * od.dist, hi=fill, lo=fill, share=1.0,
                          score=d.sig_score, strat=d.sig_strat, cat=d.cat, qty=q, risk_cash=q * od.dist)
        Q.cost_px = fill * self.I.maker_bps / 10000.0
        self.R_cash -= Q.cost_px * q
        self.R_trades_today += 1
        self.exec_on_model_fill(od)

    def model_reduce(self, frac: float, fill: float, maker: bool, reason: str) -> None:
        Q, I = self.Q, self.I
        closed = Q.share * clamp(frac, 0, 1)
        if closed <= 0:
            return
        bps = I.maker_bps if maker else I.taker_bps
        Q.gross_r += closed * Q.side * (fill - Q.entry) / Q.dist
        Q.cost_px += closed * fill * bps / 10000.0
        self.R_cash += closed * Q.qty * Q.side * (fill - Q.entry) - closed * Q.qty * fill * bps / 10000.0
        Q.share -= closed
        if Q.share <= 1e-9:
            self.model_finish(reason)
        else:
            self.exec_sync_share()

    def model_close(self, fill: float, maker: bool, reason: str) -> None:
        self.model_reduce(1.0, fill, maker, reason)

    def model_finish(self, reason: str) -> None:
        Q = self.Q
        Q.open, Q.reason = False, reason
        rnet = Q.gross_r - Q.cost_px / Q.dist
        pnl = rnet * Q.risk_cash
        i = len(self.B) - 1
        self.risk_roll_day(self.B[i].ts)
        self.R_day_pnl += pnl
        self.R_total += 1
        # as RiskManager.record_trade: a flat trade counts as a loss, and the
        # streak halt starts at the exit bar, not at the next entry attempt
        self.R_consec = self.R_consec + 1 if pnl <= 0 else 0
        if self.I.max_consec_loss > 0 and self.R_consec >= self.I.max_consec_loss:
            self.R_halted, self.R_halt_reason, self.R_halt_until = True, "consecutive_losses", i + self.I.halt_bars
        self.model_trades.append({
            "entry_unix": Q.entry_ts // 1000, "exit_unix": self.B[-1].ts // 1000,
            "side": "long" if Q.side > 0 else "short", "strategy": "trend" if Q.strat == 0 else "reversal",
            "category": CAT_NAMES[Q.cat], "score": round(Q.score, 4), "entry_price": Q.entry,
            "stop_distance": Q.dist, "r_gross": Q.gross_r, "r_net": rnet, "exit_reason": reason,
            "tranches_filled": Q.nfilled, "bars_held": Q.bars_held, "peak_r": Q.peak_r, "events": Q.events,
            "phase": "live" if Q.entry_ts >= self.live_from_ms else "history"})
        self.exec_flat("model_" + reason.split(":")[0])

    def model_stop(self, k: int) -> None:
        Q, m = self.Q, self.M[k]
        gap = m[1] <= Q.stop if Q.side > 0 else m[1] >= Q.stop
        ref = m[1] if gap else Q.stop
        self.model_close(ref * (1.0 - Q.side * self.I.slip_bps / 10000.0), False, "stop")

    def minute_step(self, k: int, stop_only: bool = False) -> None:
        Q, I, m = self.Q, self.I, self.M[k]
        probe = m[2] if Q.side > 0 else m[3]
        adverse = m[3] if Q.side > 0 else m[2]
        stop_in = adverse <= Q.stop if Q.side > 0 else adverse >= Q.stop
        rr, sh = (I.tp1_r, I.tp2_r), (I.tp1_share, I.tp2_share)
        hit = []
        for t in range(2):
            tgt = Q.entry + Q.side * rr[t] * Q.dist
            hit.append((not Q.tfill[t]) and rr[t] > 0 and (probe >= tgt if Q.side > 0 else probe <= tgt))
        if stop_in:
            self.model_stop(k)
            return
        if stop_only:            # fill minute: the order of its high and low is unknown
            return
        for t in range(2):
            if not Q.open:
                break
            if not hit[t]:
                continue
            tgt = Q.entry + Q.side * rr[t] * Q.dist
            gap = m[1] >= tgt if Q.side > 0 else m[1] <= tgt
            Q.tfill[t] = True
            Q.nfilled += 1
            self.model_reduce(clamp(sh[t], 0, 1), m[1] if gap else tgt, True, f"tp{t + 1}")
        if Q.open:
            self.upd_extremes(m[2], m[3])

    def intrabar_check(self, elapsed: int, i: int) -> bool:
        I, Q, M = self.I, self.Q, self.M
        if not I.events or not I.intrabar_check:
            return False
        target = int(math.floor(I.tf * 0.66))
        if elapsed != target or target < 2:
            return False
        kt = int(max(1, math.ceil(target * 0.5)))
        flow = sum((M[k][4] - M[k][1]) if k == 0 else (M[k][4] - M[k - 1][4]) for k in range(target - kt, target))
        rv = 0.0
        for k in range(target):
            if k == 0:
                if M[0][1] > 0 and M[0][4] > 0:
                    rv += math.log(M[0][4] / M[0][1]) ** 2
            elif M[k - 1][4] > 0 and M[k][4] > 0:
                rv += math.log(M[k][4] / M[k - 1][4]) ** 2
        part_rv = math.sqrt(max(rv, 0)) * M[target - 1][4]
        scale = part_rv if part_rv > EPS else self.sigma_of(self.B[i])
        thresh, against = 1.35 * scale * 0.5, -flow * Q.side
        if thresh <= EPS or against <= 0:
            return False
        sev = clamp(against / thresh, 0, 1)
        if sev < 0.55:
            return False
        comb = sev * 0.55
        if comb >= 0.72:
            self.model_close(M[target - 1][4], False, "reversal:leg_flow_flip_intrabar")
            return True
        if comb >= 0.42 and Q.tightened < 3:
            ns = M[target - 1][4] - Q.side * Q.dist * 0.6
            if self.better(ns):
                Q.stop = ns
                Q.tightened += 1
                Q.events += "flowflip_intrabar;"
                self.exec_sync_stop()
        return False

    def detect_events(self, i: int) -> tuple[float, str]:
        B, Q = self.B, self.Q
        b = B[i]
        p = B[i - 1] if i > 0 else b
        side = Q.side
        prod, names = 1.0, ""
        sg = self.sigma_of(b)

        def add(c, name):
            nonlocal prod, names
            prod *= 1 - c
            if c > 0.05:
                names += name + "+"
        if b.spct > 0:
            stall = clamp((b.spct - 60) / 60, 0, 1) * clamp((30 - b.cpct) / 30, 0, 1)
            if stall > 0.02:
                add(stall * 0.55, "effort_vs_result")
        if i >= 3 and Q.peak_r >= 0.50:
            rec = (B[i - 3].eff + B[i - 2].eff + B[i - 1].eff) / 3.0
            if b.eff < 0.18 and b.eff < 0.55 * rec and rec > 0:
                sev = clamp((rec - b.eff) / max(rec, EPS), 0, 1)
                if sev > 0.15:
                    add(sev * 0.45, "efficiency_collapse")
        rng = b.h - b.l
        if rng > EPS:
            aw = b.h - max(b.o, b.c) if side > 0 else min(b.o, b.c) - b.l
            share = aw / rng
            if share >= 0.55:
                back = b.c < p.c if side > 0 else b.c > p.c
                sev = clamp((share - 0.55) / max(1 - 0.55, EPS), 0, 1)
                if back:
                    sev = clamp(sev + 0.25, 0, 1)
                if sev > 0.05:
                    add(sev * 0.50, "wick_rejection")
        prng = p.h - p.l
        if prng > EPS:
            opp = -side
            bd, pd = sign(b.c - b.o), sign(p.c - p.o)
            isopp = pd == opp and bd == opp
            eng = (b.c < p.o and b.o > p.c) if opp > 0 else (b.c > p.o and b.o < p.c)
            if (eng or (isopp and abs(b.c - b.o) > abs(p.c - p.o) * 1.15)) and b.volz >= 0.30:
                add(clamp(abs(b.c - b.o) / max(prng, EPS), 0, 1) * 0.50, "engulfing")
        scale = b.rv if b.rv > EPS else sg
        th, against = 1.35 * scale * math.sqrt(1.0 / 3.0), -b.tail * side
        if th > EPS and against > 0:
            sev = clamp(against / th, 0, 1)
            if sev > 0.25:
                add(sev * 0.55, "leg_flow_flip")
        pivot = b.slo if side > 0 else b.shi
        if pivot > 0:
            broke = b.c < pivot if side > 0 else b.c > pivot
            depth = abs(b.c - pivot) / max(sg, EPS)
            if broke and depth >= 0.75:
                add(clamp((depth - 0.75) / 1.5, 0, 1) * 0.55, "structure_break")
        if b.vwap > 0:
            below = b.c < b.vwap
            was_above = p.c > p.vwap if p.vwap > 0 else False
            sev = clamp(abs(b.c - b.vwap) / max(sg, EPS), 0, 1)
            if (side > 0 and below and was_above) or (side < 0 and not below and not was_above):
                add(sev * 0.40, "vwap_cross")
        if b.cat == CAT_PRESSURE:
            impulse = Q.cat in (CAT_STRONG, CAT_ENERGETIC)
            sev = 0.85 if impulse else (0.45 if Q.strat == 0 else 0.0)
            if sev > 0:
                add(sev * 0.40, "category_flip")
        comp = 1.0 if b.chart_abs > EPS else 0.0
        if comp < 0.50 and Q.peak_r > 0.5:
            add(clamp((0.50 - comp) / 0.50, 0, 1) * 0.35, "momentum_stall")
        if i >= 2:
            pv = (B[i - 2].vreg + B[i - 1].vreg) / 2.0
            if pv >= 1.45 and b.vreg <= 0.75:
                add(clamp((pv - b.vreg) / max(pv, EPS), 0, 1) * 0.30, "vol_contraction")
        cur = self.r_of(b.c)
        if Q.peak_r >= 1.0 and cur <= -0.60 * Q.peak_r:
            add(clamp((Q.peak_r - cur) / max(Q.peak_r, EPS), 0, 1) * 0.65, "profit_giveback")
        if i >= 1:
            r0, r1, sev = B[i - 1].rsi, b.rsi, 0.0
            if side > 0 and r0 >= 76 and r1 < r0:
                sev = clamp((r0 - 76) / 10.0 + 0.3, 0, 1)
            elif side < 0 and r0 <= 24 and r1 > r0:
                sev = clamp((24 - r0) / 10.0 + 0.3, 0, 1)
            if sev > 0:
                add(sev * 0.30, "rsi_reversal")
        return clamp(1.0 - prod, 0, 1), names

    def on_bar_close(self, i: int, lived: tuple[float, float] | None = None) -> None:
        I, Q, b = self.I, self.Q, self.B[i]
        Q.bars_held += 1
        self.upd_extremes(*(lived or (b.h, b.l)))
        sg = self.sigma_of(b)
        changed = False
        if Q.peak_r >= I.trail_start_r:
            k = I.chandelier_mult * sg
            cand = Q.hi - k if Q.side > 0 else Q.lo + k
            if self.better(cand):
                Q.stop = cand
                Q.tightened += 1
                changed = True
        if not Q.be and I.be_after_r > 0 and Q.peak_r >= I.be_after_r:
            be = Q.entry + Q.side * I.be_buffer_sigma * sg
            if self.better(be):
                Q.stop, Q.be, changed = be, True, True
        if Q.bars_held >= I.max_bars_held:
            self.model_close(b.c, False, "time_max")
            return
        if Q.bars_held >= I.time_stop_bars and Q.peak_r < I.time_stop_min_r:
            self.model_close(b.c, False, "time_stall")
            return
        if I.events and Q.bars_held >= 2:
            sev, names = self.detect_events(i)
            if names:
                Q.events += names
            if sev >= 0.72:
                self.model_close(b.c, False, "reversal:" + names)
                return
            if sev >= 0.50 and Q.share > 0.35:
                self.model_reduce(0.50, b.c, False, "reversal_partial")
                if not Q.open:
                    return
            elif sev >= 0.42 and Q.tightened < 3:
                cur = self.r_of(b.c)
                ts = b.c - Q.side * (1.0 - 0.55) * max(Q.dist, EPS) * 0.5
                if cur <= 0:
                    ts = b.c - Q.side * Q.dist * 0.75
                if self.better(ts):
                    Q.stop = ts
                    Q.tightened += 1
                    changed = True
        if changed:
            self.exec_sync_stop()

    def process_pos_bar(self, i: int) -> None:
        I = self.I
        target = int(I.tf * 0.66) if (I.events and I.intrabar_check) else -1
        fresh = I.honest_fill and self.Q.entry_index == i
        k0 = self.fill_k if fresh else 0
        for k in range(k0, len(self.M)):
            if not self.Q.open:
                return
            self.minute_step(k, stop_only=(fresh and k == k0 and not self.fill_open))
            if not self.Q.open:
                return
            if k + 1 == target and k + 1 >= 2 and self.intrabar_check(k + 1, i):
                return
        if self.Q.open:
            lived = None
            if fresh and k0 > 0:        # the extremes the position actually lived through
                lived = (max(m[2] for m in self.M[k0:]), min(m[3] for m in self.M[k0:]))
            self.on_bar_close(i, lived)

    def service_pending(self, i: int) -> None:
        b = self.B[i]
        keep = []
        for od in self.P:
            fill, self.fill_k, self.fill_open = 0.0, 0, True
            if self.I.honest_fill:          # BacktestConfig.limit_fill_at_touch_minute
                for k, m in enumerate(self.M):
                    if od.side > 0 and m[3] <= od.level:
                        fill, self.fill_k, self.fill_open = min(m[1], od.level), k, m[1] <= od.level
                        break
                    if od.side < 0 and m[2] >= od.level:
                        fill, self.fill_k, self.fill_open = max(m[1], od.level), k, m[1] >= od.level
                        break
            elif od.side > 0:
                if b.l <= od.level:
                    fill = min(b.o, od.level)
            elif b.h >= od.level:
                fill = max(b.o, od.level)
            if fill > 0:
                self.model_open(od, i, fill)
                continue
            if i - od.created >= self.I.pullback_ttl:
                self.exec_cancel(od.sig, close_orphan=True, why="expired")
                continue
            sb = self.B[od.sig]
            if (b.c > sb.h) if od.side > 0 else (b.c < sb.l):
                self.exec_cancel(od.sig, close_orphan=True, why="invalidated")
                continue
            keep.append(od)
        self.P = keep

    def model_step(self, i: int) -> None:
        self.risk_roll_day(self.B[i].ts)
        if i >= 1 and self.B[i - 1].sig_ok:
            si = i - 1
            side = self.B[si].sig_side
            lvl = self.pullback_level(si, side)
            if lvl > 0:
                self.P.append(MPend(True, side, si, i, lvl, self.plan_dist(si, side)))
        self.service_pending(i)
        if self.Q.open:
            self.process_pos_bar(i)
        if self.catchup is not None:
            self.exec_catch_up()
        Q = self.Q
        unreal = Q.share * Q.qty * Q.side * (self.B[i].c - Q.entry) if Q.open else 0.0
        self.R_equity = self.R_cash + unreal
        self.R_peak = max(self.R_peak, self.R_equity)
        self.open_prev = 1 if Q.open else 0

    # ------------------------------------------------------------ bar / minute plumbing
    def finish_bar(self) -> None:
        I = self.I
        if not self.M:
            return
        if len(self.M) < I.tf:
            self.M = []
            return
        i = len(self.B)
        self.B.append(HBar(ts=self.cur_key))
        self.system_bar(self.B[i])
        self.annotate(i)
        self.model_step(i)
        self.generate(i)
        b = self.B[i]
        if i >= REF_MIN:
            self.diag.append([b.ts // 1000, CAT_NAMES[b.cat], f"{b.cpct:.3f}", f"{b.spct:.3f}", b.band,
                              FS_NAMES[b.flow] if b.flow >= 0 else "unready", b.tsign, b.tstate,
                              f"{b.adx:.3f}", f"{b.rsi:.3f}", f"{b.volz:.3f}", f"{b.rank:.4f}", f"{b.vreg:.4f}",
                              f"{b.sigma_atr:.8f}", b.sig_side if b.sig_cand else 0,
                              f"{b.sig_score:.4f}" if b.sig_cand else "", 1 if b.sig_ok else 0, b.sig_fail])
        if b.sig_ok:
            self.exec_place_for_signal(i)
        self.exec_reconcile()
        self.M = []

    def add_minute(self, t_ms: int, o: float, h: float, l: float, c: float, v: float, tb: float) -> None:
        tfms = self.I.tf * 60000
        key = (t_ms // tfms) * tfms
        if key != self.cur_key:
            self.finish_bar()
            self.cur_key = key
            self.M = []
        self.M.append((t_ms, o, h, l, c, v, tb))
        self.exec_on_minute(len(self.M) - 1)
        if t_ms + 60000 == key + tfms:
            self.finish_bar()

    # ------------------------------------------------------------ execution (tester on the data symbol)
    def _live(self) -> bool:
        return self.cur_key >= self.live_from_ms

    def _x_close(self, vol: float, fill: float, maker: bool, reason: str, ts: int) -> None:
        X, I = self.X, self.I
        vol = min(vol, X.vol)
        if vol <= 1e-12:
            return
        X.gross += vol * X.side * (fill - X.entry)
        X.fees += vol * fill * ((I.maker_bps if maker else I.taker_bps + I.slip_bps) / 10000.0)
        X.vol -= vol
        X.reasons.append(reason)
        if X.vol <= 1e-9:
            self.exec_trades.append({
                "entry_unix": X.entry_ts // 1000, "exit_unix": ts // 1000,
                "side": "long" if X.side > 0 else "short", "entry_price": X.entry,
                "r_gross": X.gross / X.dist, "r_net": (X.gross - X.fees) / X.dist,
                "exit_reason": reason, "path": "|".join(X.reasons)})
            self.X = None

    def _note(self, k: str) -> None:
        self.exec_notes[k] = self.exec_notes.get(k, 0) + 1

    def exec_place_for_signal(self, si: int) -> None:
        if not self._live():
            return
        side = self.B[si].sig_side
        self.X_orders[si] = {"side": side, "level": self.pullback_level(si, side),
                             "dist": self.plan_dist(si, side), "filled": False}

    def exec_cancel(self, si: int, close_orphan: bool, why: str) -> None:
        od = self.X_orders.pop(si, None)
        if od is None:
            return
        if close_orphan and self.X is not None and self.X.sig == si and not self.Q.open:
            self._note("orphan_closed:" + why)
            self._x_close(self.X.vol, self.M[-1][4] if self.M else self.B[-1].c, False, "orphan:" + why, self.cur_key)

    def exec_on_model_fill(self, od: MPend) -> None:
        if not self._live():
            return
        xo = self.X_orders.pop(od.sig, None)
        if self.X is None and xo is not None and xo["filled"]:
            # the broker filled this order and its stop already closed it inside the hour
            self._note("broker_trade_done")
            return
        if self.X is None:
            # the broker limit did not fill (or there was none): catch up at market, but only once
            # the whole hour has been modelled and the model is still in the trade
            self.catchup = (od, xo is not None)
            return
        self.exec_sync_stop()
        self.exec_sync_share()

    def exec_catch_up(self) -> None:
        od, had_order = self.catchup
        self.catchup = None
        if self.X is not None or not self.Q.open or self.Q.sig != od.sig:
            self._note("catch_up_skipped")
            return
        if True:
            px = self.M[-1][4] if self.M else self.B[-1].c
            fee = self.I.taker_bps + self.I.slip_bps
            self.X = XPos(side=od.side, entry=px, vol=1.0, init_vol=1.0, sl=0.0, dist=od.dist,
                          entry_ts=self.cur_key, sig=od.sig, fees=px * fee / 10000.0)
            self._note("catch_up_entry" if had_order else "entry_without_order")
        self.exec_sync_stop()
        self.exec_sync_share()

    def exec_sync_stop(self) -> None:
        if self.X is None or not self.Q.open or self.X.sig != self.Q.sig:
            return
        basis = self.X.entry - self.Q.entry
        sl = self.Q.stop + basis
        px = self.M[-1][4] if self.M else self.B[-1].c
        if (self.X.side > 0 and sl >= px) or (self.X.side < 0 and sl <= px):
            self._note("stop_through_price")
            self._x_close(self.X.vol, px, False, "sl_through", self.cur_key)
            return
        self.X.sl = sl

    def exec_sync_share(self) -> None:
        if self.X is None or not self.Q.open:
            return
        want = self.X.init_vol * self.Q.share
        if self.X.vol - want > 1e-9:
            px = self.M[-1][4] if self.M else self.B[-1].c
            self._x_close(self.X.vol - want, px, False, "sync_share", self.cur_key)

    def exec_flat(self, reason: str) -> None:
        if self.X is not None:
            px = self.M[-1][4] if self.M else self.B[-1].c
            self._x_close(self.X.vol, px, False, reason, self.cur_key)

    def exec_reconcile(self) -> None:
        if self.X is not None and not self.Q.open and not self.X_orders:
            self._note("reconcile_close")
            self._x_close(self.X.vol, self.B[-1].c, False, "reconcile", self.cur_key)

    def exec_on_minute(self, k: int) -> None:
        if not self._live():
            return
        t, o, h, l, c, _v, _tb = self.M[k]
        I = self.I
        # resting limits (only one position at a time)
        for si, od in list(self.X_orders.items()):
            if od["filled"] or self.X is not None:
                continue
            fill = 0.0
            if od["side"] > 0 and l <= od["level"]:
                fill = min(o, od["level"])
            elif od["side"] < 0 and h >= od["level"]:
                fill = max(o, od["level"])
            if fill > 0:
                od["filled"] = True
                self.X = XPos(side=od["side"], entry=fill, vol=1.0, init_vol=1.0,
                              sl=od["level"] - od["side"] * od["dist"], dist=od["dist"], entry_ts=t, sig=si,
                              fees=fill * I.maker_bps / 10000.0)
                return          # the tester fills the order inside the minute; the stop is live from the next one
        X = self.X
        if X is None:
            return
        # server-side stop
        if X.sl > 0 and ((X.side > 0 and l <= X.sl) or (X.side < 0 and h >= X.sl)):
            gap = o <= X.sl if X.side > 0 else o >= X.sl
            self._x_close(X.vol, o if gap else X.sl, False, "sl", t)
            return
        # EA ExecOnMinute: partials when a target is touched, at the minute's close
        if self.Q.open and self.Q.sig == X.sig:
            probe = h if X.side > 0 else l
            share = self.Q.share
            for x, (rr, sh) in enumerate(((I.tp1_r, I.tp1_share), (I.tp2_r, I.tp2_share))):
                if self.Q.tfill[x]:
                    continue
                tgt = self.Q.entry + self.Q.side * rr * self.Q.dist
                if (probe >= tgt) if X.side > 0 else (probe <= tgt):
                    share *= 1.0 - sh
            want = X.init_vol * share
            if X.vol - want > 1e-9:
                self._x_close(X.vol - want, c, False, "tp_minute", t)


# ---------------------------------------------------------------- driver
def run_symbol(path: str, symbol: str, inp: Inputs, live_from_ms: int = 0) -> EA:
    from engine.feeds import CsvFeed
    ea = EA(inp, symbol)
    ea.live_from_ms = live_from_ms
    for m in CsvFeed(path).load():
        ea.add_minute(int(m.ts), float(m.open), float(m.high), float(m.low), float(m.close),
                      float(m.volume or 0.0), float(getattr(m, "taker_buy_volume", 0.0) or 0.0))
    return ea


def summarise(rows: list[dict], key: str = "r_net") -> dict[str, Any]:
    xs = [float(r[key]) for r in rows]
    n = len(xs)
    if not n:
        return {"n": 0}
    m = sum(xs) / n
    sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1)) if n > 1 else 0.0
    eq = peak = dd = 0.0
    for x in xs:
        eq += x
        peak = max(peak, eq)
        dd = max(dd, peak - eq)
    return {"n": n, "mean": m, "se": sd / math.sqrt(n) if n > 1 else 0.0, "sum": sum(xs),
            "win": sum(1 for x in xs if x > 0) / n, "max_dd_r": dd}


DIAG_HEADER = ["time", "category", "chart_pct", "system_pct", "timing_band", "flow", "trend_sign", "trend_state",
               "adx", "rsi", "vol_z", "atr_rank", "vol_regime", "sigma_atr", "cand_side", "score", "accepted", "failed"]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--symbols", default="BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT")
    ap.add_argument("--data-dir", default="data/binance")
    ap.add_argument("--out", default="../reports/mt5_sim")
    ap.add_argument("--live-from", default="", help="YYYY-MM-DD: execution layer starts here (default: all)")
    ap.add_argument("--legacy", action="store_true",
                    help="reproduce the engine before the fix: limit walked from the bar's open, "
                         "short peak measured from the high (engine --legacy-limit-fill + old Position)")
    ap.add_argument("--signal", choices=("flowbreak", "tbae"), default="flowbreak")
    ap.add_argument("--road", default="", help="open-road timeframes, e.g. 1h,4h (empty = filter off)")
    a = ap.parse_args(argv)
    os.makedirs(a.out, exist_ok=True)
    live = 0
    if a.live_from:
        live = int(datetime.fromisoformat(a.live_from).replace(tzinfo=timezone.utc).timestamp() * 1000)
    inp = Inputs(short_peak_as_python=a.legacy, honest_fill=not a.legacy, signal_mode=a.signal,
                 road_filter=bool(a.road.strip()), road_tfs=a.road)
    report: dict[str, Any] = {}
    for sym in [s.strip() for s in a.symbols.split(",") if s.strip()]:
        path = os.path.join(a.data_dir, f"{sym}_1m.csv.gz")
        if not os.path.exists(path):
            print(f"skip {sym}: no data")
            continue
        ea = run_symbol(path, sym, inp, live)
        with open(os.path.join(a.out, f"TBAE_diag_{sym}.csv"), "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(DIAG_HEADER)
            w.writerows(ea.diag)
        for name, rows in (("model", ea.model_trades), ("exec", ea.exec_trades)):
            if rows:
                with open(os.path.join(a.out, f"TBAE_{name}_{sym}.csv"), "w", newline="") as fh:
                    w = csv.DictWriter(fh, fieldnames=list(rows[0]))
                    w.writeheader()
                    w.writerows(rows)
        report[sym] = {"bars": len(ea.B), "signals": sum(1 for r in ea.diag if r[16] == 1),
                       "model": summarise(ea.model_trades), "model_gross": summarise(ea.model_trades, "r_gross"),
                       "exec": summarise(ea.exec_trades), "exec_gross": summarise(ea.exec_trades, "r_gross"),
                       "exec_notes": ea.exec_notes}
        r = report[sym]
        print(f"[{sym}] bars {r['bars']}  signals {r['signals']}  model {r['model'].get('n')} trades "
              f"E[R] {r['model'].get('mean', 0):+.3f}  exec {r['exec'].get('n')} trades "
              f"E[R] {r['exec'].get('mean', 0):+.3f}  notes {ea.exec_notes}")
    with open(os.path.join(a.out, "mt5_sim_report.json"), "w") as fh:
        json.dump(report, fh, indent=1, default=float)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
