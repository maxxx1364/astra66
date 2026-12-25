//+------------------------------------------------------------------+
//|                                              TBAE_System_EA.mq5  |
//|  The TBAE system as one Expert Advisor.                          |
//|                                                                  |
//|  It reads Binance 1-minute data from the custom symbols that     |
//|  TBAE_BinanceFeed.mq5 keeps (prices + exact taker-buy volume),   |
//|  rebuilds the system's hourly bars from the minutes, and runs    |
//|  the same pipeline as the Python engine:                         |
//|                                                                  |
//|   system bar S / chart_abs  ->  expanding trimmed p98 reference  |
//|   -> category (weak/pressure/energetic/strong/medium)            |
//|   -> volatility (GK + minute RV), indicators, 7x24 timing map    |
//|   -> confirmation filters + edge score (min 0.45)                |
//|   -> order-flow veto (balanced, explosive)                       |
//|   -> 30-day trend regime                                         |
//|   -> pullback limit entry (0.9 sigma, 4 bars)                    |
//|   -> sigma stop (4.4) clamped to 0.12..1.6 % of price            |
//|   -> tranches 1R 40% / 2R 35% / runner, breakeven, chandelier,   |
//|      time stops, 12-event reversal ladder, mid-bar flow check    |
//|                                                                  |
//|  Two layers:                                                     |
//|   MODEL     – an exact replica of engine/backtest.py, run on the |
//|               Binance minutes at each hourly close. Its trades   |
//|               are written to <prefix>_model_<sym>.csv and can be |
//|               compared 1:1 with Python (scripts/compare_mt5_     |
//|               parity.py).                                        |
//|   EXECUTION – real orders that follow the model in real time on  |
//|               InpTradeSymbol (empty = the data symbol itself,    |
//|               which is what the Strategy Tester uses).           |
//|                                                                  |
//|  Signal source: NATIVE (computed here) or REPLAY (a CSV exported |
//|  by scripts/export_mt5_signals.py, for byte-exact Python signals)|
//+------------------------------------------------------------------+
#property copyright "TBAE"
#property version   "1.00"
#property description "TBAE system: exact port of the Python signal/exit engine on Binance data"

#include <Trade/Trade.mqh>

enum ENUM_SIG_SOURCE { SRC_NATIVE = 0, SRC_REPLAY = 1 };
enum ENUM_DATA_SRC   { DATA_BROKER = 0, DATA_BINANCE = 1 };  // broker's own MT5 bars | Binance custom symbols (TBAE_BinanceFeed)
enum ENUM_SIG_MODE   { SIG_FLOWBREAK = 0, SIG_TBAE = 1 };   // flow breakout (docs/FLOW_ENTRY.md) | the original TBAE signal
enum ENUM_TBAE_STOP  { STOP_SIGMA = 0, STOP_SIGMA_STRUCTURE_MAX = 1 };

//---------------------------------------------------------------- inputs
input group "=== Data source ==="
input ENUM_DATA_SRC   InpDataSource   = DATA_BROKER;         // broker: trade the chart symbol on its own MT5 data (no Binance feed needed)
input bool            InpUseRealVolume = true;               // broker: real volume when the broker has it, else tick volume
input int             InpServerUTCOffset = -99;              // broker: server clock minus UTC in hours (-99 = auto live, 0 in the tester)

input group "=== Data: Binance custom symbols (TBAE_BinanceFeed) ==="
input string          InpDataSymbol   = "";                  // data symbol (empty = chart symbol, or chart+".bn")
input string          InpDataSuffix   = ".bn";               // used when the chart is a broker symbol
input string          InpFlowSuffix   = ".tb";               // taker-buy companion suffix
input string          InpTradeSymbol  = "";                  // symbol to trade (empty = data symbol; live: e.g. BTCUSD)
input datetime        InpHistoryFrom  = D'2023.12.03 02:37'; // first minute processed (UTC) – match the Python data start
input int             InpTF           = 60;                  // system timeframe, minutes
input ENUM_SIG_SOURCE InpSource       = SRC_NATIVE;          // signals: native or replayed from Python
input string          InpReplayFile   = "";                  // Common\Files CSV (empty = TBAE_signals_<SYM>.csv)

input group "=== Signal choice ==="
input ENUM_SIG_MODE InpSignalMode = SIG_FLOWBREAK;     // flow breakout (tested edge) or the original TBAE signal
input int    InpFBLookback     = 20;                   // flow breakout: blocks in the breakout range (10..40 all passed)
input bool   InpFBTrend        = true;                 // flow breakout: only with the 30-day trend (needs InpTrendDays > 0)
input double InpFBStopSigma    = 8.80;                 // flow breakout: stop in sigma (cheapest geometry, COST_REDUCTION.md)
input double InpFBMaxStopPct   = 3.20;                 // flow breakout: stop ceiling, % of price (1.6 x 8.8 / 4.4)

input group "=== Open-road filter (docs/LEVELS_STUDY.md section 3) ==="
input bool   InpRoadFilter     = false;                // skip a signal when a swing high (long) / low (short) of a chosen timeframe is in its way
input bool   InpRoad1H         = true;                 // check the 1-hour swings
input bool   InpRoad4H         = true;                 // check the 4-hour swings
input bool   InpRoadD1         = false;                // check the daily swings
input bool   InpRoadW1         = false;                // check the weekly swings
input bool   InpRoadMN         = false;                // check the monthly swings
input int    InpRoadK          = 2;                    // candles each side that confirm a swing
input int    InpRoadMemory     = 60;                   // recent swings of each kind kept as levels

input group "=== Signal (SignalConfig) ==="
input double InpMinEdgeScore   = 0.45;                 // min_edge_score
input int    InpCooldownBars   = 2;                    // cooldown_bars
input int    InpMaxSignalsDay  = 8;                    // max_signals_per_day
input string InpFlowVeto       = "balanced,explosive"; // flow veto states (empty = off)
input int    InpFlowBlock      = 4;                    // flow block, bars
input int    InpTrendDays      = 30;                   // trend regime lookback days (0 = off)
input double InpPullbackSigma  = 0.90;                 // pullback_retrace_sigma
input int    InpPullbackTTL    = 4;                    // pullback_ttl_bars

input group "=== Exits (ExitConfig) ==="
input ENUM_TBAE_STOP InpStopMode = STOP_SIGMA;         // stop_mode
input double InpStopSigma      = 4.40;                 // stop_sigma_mult
input double InpMinStopPct     = 0.12;                 // min_stop_pct
input double InpMaxStopPct     = 1.60;                 // max_stop_pct
input double InpTp1R           = 1.00;
input double InpTp1Share       = 0.40;
input double InpTp2R           = 2.00;
input double InpTp2Share       = 0.35;
input double InpBeAfterR       = 1.00;                 // move_stop_to_be_after_r
input double InpBeBufferSigma  = 0.10;
input double InpChandelierMult = 3.00;
input double InpTrailStartR    = 0.80;
input int    InpMaxBarsHeld    = 64;
input int    InpTimeStopBars   = 8;
input double InpTimeStopMinR   = 0.30;
input bool   InpEvents         = true;                 // 12-event reversal ladder
input bool   InpIntrabarCheck  = true;                 // mid-bar flow check at 66% of the bar
input bool   InpHonestFill   = true;                   // true = engine since the fix: a limit fills at the first minute that touches it and is walked from there; false = the old look-ahead (MT5_SYSTEM.md section 7)
input bool   InpShortPeakAsPython = false;             // true = the engine's old bug: short peak_r measured from the high

input group "=== Risk (RiskConfig) ==="
input double InpRiskPct        = 0.75;                 // risk_per_trade_pct
input bool   InpRamp           = true;                 // ramp 50% -> 100% over 20 trades
input double InpVolTargetPct   = 30.0;                 // vol_target_annual_pct (0 = off)
input double InpPeriodsPerYear = 8766.0;               // bars per year for the vol target (H1)
input double InpMaxLeverage    = 3.0;
input double InpMaxPosPct      = 60.0;                 // max_position_pct_equity
input double InpMaxTotalRiskPct= 2.5;
input int    InpMaxTradesDay   = 12;
input double InpDailyLossPct   = 3.0;
input double InpMaxDDKillPct   = 18.0;
input int    InpMaxConsecLoss  = 6;
input int    InpHaltBars       = 24;
input bool   InpAllowShort     = true;

input group "=== Model costs (for model R only; MT5 applies its own) ==="
input double InpTakerBps       = 2.0;
input double InpMakerBps       = 1.0;
input double InpSlipBps        = 2.0;

input group "=== Execution / output ==="
input bool   InpTrade          = true;                 // send orders (false = signals and model only)
input long   InpMagic          = 6612026;
input int    InpSlippagePts    = 50;
input bool   InpExportDiag     = true;                 // per-bar diagnostics CSV
input bool   InpExportModel    = true;                 // model trades CSV
input string InpPrefix         = "TBAE";

//---------------------------------------------------------------- constants (Settings / IndicatorConfig)
#define EPS        1e-12
#define WEAK_T     20.0
#define BIG_T      55.0
#define PRESS_T    80.0
#define REF_PCT    98.0
#define REF_TRIM   0.02
#define REF_MIN    200
#define DAY_MS     86400000

enum { CAT_WEAK = 0, CAT_PRESSURE, CAT_ENERGETIC, CAT_STRONG, CAT_MEDIUM };
string CAT_NAMES[5] = {"weak", "pressure", "energetic", "strong", "medium"};
enum { FS_UNREADY = -1, FS_MAX = 0, FS_EXPLOSIVE, FS_PRESSURE, FS_BALANCED, FS_QUIET, FS_STRONG, FS_TREND, FS_ABSORPTION };
string FS_NAMES[8] = {"max", "explosive", "pressure", "balanced", "quiet", "strong", "trend", "absorption"};

//---------------------------------------------------------------- bar series
struct HBar
  {
   long     ts;                 // open, ms UTC
   datetime t;
   double   o, h, l, c, vol, tb;
   int      nmin;
   double   s_total, chart_abs, eff, tail, imb, rvvar, rv;
   double   sigma, sigma_atr, atr, atr_pct, vreg;
   double   cpct, spct;
   bool     ready;
   int      cat;
   int      wd, hr, band;       // band: -1 dead, 0 mid, 1 hot
   double   vwap, dvw, dema, dhi, dlo, shi, slo, volz, rank, roc, rsi, pdi, mdi, adx;
   double   ema_f, ema_m, ema_s;
   int      tstate, flow, tsign;
   // signal decided on this bar
   int      sig_side, sig_strat;    // strat 0 trend, 1 reversal
   double   sig_score;
   bool     sig_ok, sig_cand;
   string   sig_fail;
   double   sig_level, sig_dist;    // replay overrides (0 = compute)
  };

HBar   B[];
int    NB = 0;
// series needing Wilder/EMA seeding (kept as plain arrays)
double S_c[], S_tr[], S_atr[], S_sig[], S_siga[], S_up[], S_dn[], S_ups[], S_dns[], S_trs[], S_dx[], S_adx[];
double S_g[], S_l[], S_gs[], S_ls[], S_ef[], S_em[], S_es[], S_atrp[];

// minute buffer of the bar being built (and of the last finished bar)
double M_o[], M_h[], M_l[], M_c[], M_v[], M_tb[];
datetime M_t[];
int    MN = 0;
long   g_curKey = -1;

// reference (expanding, sorted)
double g_cs[], g_ss[];
// timing
int    T_n[7][24];
double T_sys[7][24], T_ch[7][24], T_eff[7][24];
int    T_band[7][24];
bool   T_have = false;
// vol z accumulators
int    VZ_n[7][24];
double VZ_s[7][24], VZ_q[7][24];
int    VZ_gn = 0; double VZ_gs = 0, VZ_gq = 0;
// vwap
long   g_vwDay = -1; double g_pv = 0, g_vv = 0;
// swings
double g_lastHi = 0, g_lastLo = 0;
// flow blocks
long   K_ts[]; double K_o[], K_c[], K_h[], K_l[], K_v[], K_d[], K_rv[], K_rd[], K_rm[], K_mv[]; int K_n[], K_st[];
// open road: per timeframe (0=1h 1=4h 2=day 3=week 4=month) the candles built from system bars and the confirmed swings
// (ring buffers: candles keep the last RCAP, swings the last RSCAP of each kind)
#define RT    5
#define RCAP  32
#define RSCAP 512
long   RC_s[RT][RCAP], RC_e[RT][RCAP]; double RC_h[RT][RCAP], RC_l[RT][RCAP]; bool RC_done[RT][RCAP]; int RC_n[RT];
double RS_hi[RT][RSCAP], RS_lo[RT][RSCAP]; int RS_nh[RT], RS_nl[RT];
int    NK = 0, K_lastBuilt = -1000000000; double K_refV = 0, K_refD = 0, K_refM = 0, K_meanV = 0; bool K_haveRef = false;
// trend regime
long   D_day[]; double D_cl[]; int ND = 0;
// signal state
int    g_lastSig = -1000000000;
long   g_sigDay = -1; int g_sigDayCount = 0;
bool   g_veto[8];

//---------------------------------------------------------------- model state
struct MPend
  {
   bool   active;
   int    side, sig, created;
   double level, dist;
   ulong  ticket;              // broker order
  };
struct MPos
  {
   bool   open;
   int    side, sig, entry_index, bars_held, tightened, strat, cat;
   long   entry_ts;
   double entry, stop, dist, init_stop, hi, lo, peak_r, trough_r, share, score;
   bool   be, tfill[2];
   double gross_r, cost_px, risk_cash, qty;
   string reason, events;
   int    nfilled;
  };
MPend  P[];
int    NP = 0;
int    g_fillK = 0; bool g_fillOpen = true;                                // honest fill: minute of the bar the model's limit filled in
MPos   Q;                        // one position (max_open_positions = 1)
int    g_openPrev = 0;
// risk state
double R_equity = 100000.0, R_peak = 100000.0, R_cash = 100000.0, R_dayStart = 100000.0, R_dayPnl = 0;
long   R_day = -1; int R_tradesToday = 0, R_total = 0, R_consec = 0;
bool   R_halted = false; string R_haltReason = ""; long R_haltUntil = 0;
int    g_xSig = -1; ulong g_xTicket = 0;          // broker order placed at the signal bar's close
bool   g_catchUp = false; int g_catchUpSig = -1;  // model filled, broker did not: enter after the hour is modelled
// stats
int    ST_trades = 0, ST_wins = 0; double ST_r = 0, ST_rnet = 0;

//---------------------------------------------------------------- execution state
CTrade trade;
string g_data = "", g_flow = "", g_trade = "";
bool   g_live = false;
datetime g_lastMinute = 0;
double g_execInitVol = 0, g_execBasis = 0;
int    g_fDiag = INVALID_HANDLE, g_fModel = INVALID_HANDLE;
// replay
datetime RP_t[]; int RP_side[], RP_strat[]; double RP_score[], RP_level[], RP_dist[]; int NRP = 0;

//==================================================================== helpers
double Clamp(double x, double lo, double hi) { return x < lo ? lo : (x > hi ? hi : x); }
double SafeDiv(double a, double b, double d) { return (b == 0.0 || !MathIsValidNumber(a / b)) ? d : a / b; }
double Tanh01(double x, double scale) { return 0.5 + 0.5 * MathTanh(Clamp(x, -8, 8) / MathMax(scale, EPS)); }
double Bell(double x, double c, double w) { double z = (x - c) / MathMax(w, EPS); return MathExp(-0.5 * z * z); }
int    Sign(double x) { return x > 0 ? 1 : (x < 0 ? -1 : 0); }

double Percentile(const double &s[], int n, double p)   // s sorted, linear (numpy)
  {
   if(n <= 0) return 0.0;
   if(n == 1) return s[0];
   double k = (n - 1) * (Clamp(p, 0, 100) / 100.0);
   int lo = (int)MathFloor(k), hi = (int)MathCeil(k);
   if(lo == hi) return s[lo];
   double f = k - lo;
   return s[lo] * (1.0 - f) + s[hi] * f;
  }

double BuildRef(const double &sorted[], int n)          // reference.build_reference
  {
   if(n <= 0) return 0.0;
   int trim = (int)(n * REF_TRIM);
   if(trim >= n) trim = 0;
   int kept = n - trim;
   if(kept <= 0) kept = n;
   return Percentile(sorted, kept, REF_PCT);
  }

double BuildRefUnsorted(double &v[], int n)
  {
   double s[]; ArrayResize(s, n); ArrayCopy(s, v, 0, 0, n); ArraySort(s);
   return BuildRef(s, n);
  }

void SortedInsert(double &a[], double v)
  {
   int n = ArraySize(a), lo = 0, hi = n;
   while(lo < hi) { int mid = (lo + hi) / 2; if(a[mid] <= v) lo = mid + 1; else hi = mid; }  // bisect.insort (right)
   double one[1]; one[0] = v;
   ArrayInsert(a, one, lo, 0, 1);
  }

void Wilder(const double &x[], double &out[], int i, int p)
  {
   if(i < p - 1) { double s = 0; for(int k = 0; k <= i; k++) s += x[k]; out[i] = s / (i + 1); return; }
   if(i == p - 1) { double s = 0; for(int k = 0; k < p; k++) s += x[k]; double h = s / p; for(int k = 0; k <= i; k++) out[k] = h; return; }
   out[i] = (out[i - 1] * (p - 1) + x[i]) / p;
  }

void Ema(const double &x[], double &out[], int i, int p)
  {
   double a = 2.0 / (p + 1.0);
   if(i < p - 1) { out[i] = (i == 0) ? x[0] : a * x[i] + (1 - a) * out[i - 1]; return; }
   if(i == p - 1) { double s = 0; for(int k = 0; k < p; k++) s += x[k]; double h = s / p; for(int k = 0; k <= i; k++) out[k] = h; return; }
   out[i] = a * x[i] + (1 - a) * out[i - 1];
  }

int Weekday(datetime t) { MqlDateTime d; TimeToStruct(t, d); return (d.day_of_week + 6) % 7; }  // Monday = 0
int HourOf(datetime t)  { MqlDateTime d; TimeToStruct(t, d); return d.hour; }

void GrowAll(int n)
  {
   ArrayResize(B, n, 4096);
   ArrayResize(S_c, n, 4096); ArrayResize(S_tr, n, 4096); ArrayResize(S_atr, n, 4096);
   ArrayResize(S_sig, n, 4096); ArrayResize(S_siga, n, 4096); ArrayResize(S_up, n, 4096);
   ArrayResize(S_dn, n, 4096); ArrayResize(S_ups, n, 4096); ArrayResize(S_dns, n, 4096);
   ArrayResize(S_trs, n, 4096); ArrayResize(S_dx, n, 4096); ArrayResize(S_adx, n, 4096);
   ArrayResize(S_g, n, 4096); ArrayResize(S_l, n, 4096); ArrayResize(S_gs, n, 4096);
   ArrayResize(S_ls, n, 4096); ArrayResize(S_ef, n, 4096); ArrayResize(S_em, n, 4096);
   ArrayResize(S_es, n, 4096); ArrayResize(S_atrp, n, 4096);
  }

//==================================================================== system bar from minutes
void SystemBar(HBar &b)
  {
   int n = MN;
   b.o = M_o[0]; b.c = M_c[n - 1]; b.h = M_h[0]; b.l = M_l[0];
   b.vol = 0; b.tb = 0;
   double s_tot = 0, rv = 0, prev = M_c[0];
   double legs[]; ArrayResize(legs, n);
   for(int k = 0; k < n; k++)
     {
      b.h = MathMax(b.h, M_h[k]); b.l = MathMin(b.l, M_l[k]);
      b.vol += M_v[k]; b.tb += M_tb[k];
      double leg = (k == 0) ? M_c[0] - M_o[0] : M_c[k] - M_c[k - 1];
      legs[k] = leg; s_tot += MathAbs(leg);
      if(k == 0) { if(M_o[0] > 0 && M_c[0] > 0) { double lg = MathLog(M_c[0] / M_o[0]); rv += lg * lg; } }
      else if(M_c[k - 1] > 0 && M_c[k] > 0) { double lg = MathLog(M_c[k] / M_c[k - 1]); rv += lg * lg; }
     }
   b.nmin = n;
   b.s_total = s_tot;
   b.chart_abs = MathAbs(b.c - b.o);
   b.eff = Clamp(SafeDiv(b.chart_abs, s_tot, 0.0), 0, 1);
   int kt = (int)MathMax(1, MathCeil(n / 3.0));
   double tail = 0; for(int k = n - kt; k < n; k++) tail += legs[k];
   b.tail = tail;
   b.rvvar = rv;
   // flow_imbalance
   if(b.vol <= EPS) b.imb = 0;
   else if(b.tb > EPS) b.imb = Clamp((2 * b.tb - b.vol) / b.vol, -1, 1);
   else
     {
      double buy = 0, sell = 0;
      for(int k = 0; k < n; k++) { if(M_c[k] > M_o[k]) buy += M_v[k]; else if(M_c[k] < M_o[k]) sell += M_v[k]; }
      b.imb = Clamp(SafeDiv(buy - sell, buy + sell, 0.0), -1, 1);
     }
  }

//==================================================================== per-bar annotation (causal, incremental)
void Annotate(int i)
  {
   HBar b = B[i];
   // ---------- volatility ----------
   double tr = (i == 0) ? b.h - b.l : MathMax(b.h - b.l, MathMax(MathAbs(b.h - B[i - 1].c), MathAbs(b.l - B[i - 1].c)));
   S_tr[i] = tr; S_c[i] = b.c;
   double gk = 0;
   if(b.h > 0 && b.l > 0 && b.o > 0 && b.c > 0)
     {
      double hl = MathLog(b.h / b.l), co = MathLog(b.c / b.o);
      gk = MathMax(0.5 * hl * hl - (2.0 * MathLog(2.0) - 1.0) * co * co, 0.0);
     }
   double blend = 0.5 * gk + 0.5 * b.rvvar;
   b.rv = MathSqrt(MathMax(b.rvvar, 0)) * b.c;
   b.sigma = MathSqrt(MathMax(blend, 0)) * b.c;
   S_sig[i] = b.sigma;
   Wilder(S_tr, S_atr, i, 14);
   Wilder(S_sig, S_siga, i, 14);
   S_atrp[i] = SafeDiv(S_atr[i], b.c, 0) * 100.0;
   if(i == 13)          // seeds were written back to bars 0..13
      for(int k = 0; k <= 13; k++) { S_atrp[k] = SafeDiv(S_atr[k], S_c[k], 0) * 100.0; B[k].atr = S_atr[k]; B[k].sigma_atr = S_siga[k]; B[k].atr_pct = S_atrp[k]; }
   b.atr = S_atr[i]; b.sigma_atr = S_siga[i]; b.atr_pct = S_atrp[i];
   {
      int lo = MathMax(0, i - 99), m = i - lo + 1;
      double w[]; ArrayResize(w, m); ArrayCopy(w, S_sig, 0, lo, m); ArraySort(w);
      double med = Percentile(w, m, 50.0);
      b.vreg = (med > EPS) ? Clamp(SafeDiv(b.sigma, med, 1.0), 0, 100) : 1.0;
   }
   // ---------- reference + category ----------
   SortedInsert(g_cs, b.chart_abs);
   SortedInsert(g_ss, b.s_total);
   if(i + 1 < REF_MIN) { b.cpct = 0; b.spct = 0; b.ready = false; b.cat = CAT_WEAK; }
   else
     {
      double cr = BuildRef(g_cs, ArraySize(g_cs)), sr = BuildRef(g_ss, ArraySize(g_ss));
      b.cpct = cr > 0 ? b.chart_abs / cr * 100.0 : 0;
      b.spct = sr > 0 ? b.s_total / sr * 100.0 : 0;
      b.ready = cr > 0 && sr > 0;
      if(b.cpct < WEAK_T && b.spct < WEAK_T) b.cat = CAT_WEAK;
      else if(b.spct >= PRESS_T && b.cpct < WEAK_T) b.cat = CAT_PRESSURE;
      else if(b.cpct >= BIG_T && b.spct >= BIG_T) b.cat = CAT_ENERGETIC;
      else if(b.cpct >= BIG_T && b.spct < BIG_T) b.cat = CAT_STRONG;
      else b.cat = CAT_MEDIUM;
     }
   // ---------- timing (tag before adding) ----------
   b.wd = Weekday(b.t); b.hr = HourOf(b.t);
   b.band = (i >= 500 && T_have) ? T_band[b.wd][b.hr] : 0;
   T_n[b.wd][b.hr]++; T_sys[b.wd][b.hr] += b.spct; T_ch[b.wd][b.hr] += b.cpct; T_eff[b.wd][b.hr] += b.eff;
   if((i + 1) % 96 == 0) RescoreTiming();
   // ---------- indicators ----------
   Ema(S_c, S_ef, i, 9); Ema(S_c, S_em, i, 21); Ema(S_c, S_es, i, 50);
   b.ema_f = S_ef[i]; b.ema_m = S_em[i]; b.ema_s = S_es[i];
   if(i == 0) { S_up[i] = 0; S_dn[i] = 0; }
   else
     {
      double um = b.h - B[i - 1].h, dm = B[i - 1].l - b.l;
      S_up[i] = (um > dm && um > 0) ? um : 0; S_dn[i] = (dm > um && dm > 0) ? dm : 0;
     }
   Wilder(S_tr, S_trs, i, 14); Wilder(S_up, S_ups, i, 14); Wilder(S_dn, S_dns, i, 14);
   int k0 = (i == 13) ? 0 : i;
   for(int k = k0; k <= i; k++)
     {
      double pd = 100 * SafeDiv(S_ups[k], S_trs[k], 0), md = 100 * SafeDiv(S_dns[k], S_trs[k], 0);
      S_dx[k] = 100 * SafeDiv(MathAbs(pd - md), pd + md, 0);
      if(k < i) { B[k].pdi = pd; B[k].mdi = md; } else { b.pdi = pd; b.mdi = md; }
     }
   Wilder(S_dx, S_adx, i, 14);
   b.adx = S_adx[i];
   if(i == 0) { S_g[i] = 0; S_l[i] = 0; }
   else { double d = b.c - B[i - 1].c; S_g[i] = MathMax(d, 0); S_l[i] = MathMax(-d, 0); }
   Wilder(S_g, S_gs, i, 14); Wilder(S_l, S_ls, i, 14);
   { double den = S_gs[i] + S_ls[i]; b.rsi = den <= EPS ? 50.0 : 100.0 * S_gs[i] / den; }
   double tilt = Clamp(SafeDiv(b.ema_f - b.ema_s, b.c, 0), -1, 1);
   bool upo = b.ema_f > b.ema_m && b.ema_m > b.ema_s, dno = b.ema_f < b.ema_m && b.ema_m < b.ema_s;
   bool strongadx = b.adx >= 20.0, tl = MathAbs(tilt) >= 1e-4;
   b.tstate = (upo && strongadx && tl) ? 1 : ((dno && strongadx && tl) ? -1 : 0);
   { int j = MathMax(0, i - 5); b.roc = Clamp(SafeDiv(b.c - B[j].c, MathAbs(B[j].c), 0), -10, 10); if(i == j) b.roc = 0; }
   // session vwap (UTC day)
   long day = b.ts / DAY_MS;
   if(day != g_vwDay) { g_vwDay = day; g_pv = 0; g_vv = 0; }
   { double tp = (b.h + b.l + b.c) / 3.0, w = b.vol > 0 ? b.vol : 1.0; g_pv += tp * w; g_vv += w; b.vwap = SafeDiv(g_pv, g_vv, tp); }
   double sg = b.sigma > 0 ? b.sigma : b.atr; double ss = sg > EPS ? sg : EPS;
   b.dvw = Clamp(SafeDiv(b.c - b.vwap, ss, 0), -50, 50);
   b.dema = Clamp(SafeDiv(b.c - b.ema_m, ss, 0), -50, 50);
   // donchian of the prior 20 bars
   b.dhi = 0; b.dlo = 0;
   if(i > 0)
     {
      int lo = MathMax(0, i - 20); b.dhi = B[lo].h; b.dlo = B[lo].l;
      for(int k = lo; k < i; k++) { b.dhi = MathMax(b.dhi, B[k].h); b.dlo = MathMin(b.dlo, B[k].l); }
     }
   // confirmed swing pivots (3 left / 3 right)
   int j = i - 3;
   if(j >= 3)
     {
      double hj = (j == i) ? b.h : B[j].h, lj = (j == i) ? b.l : B[j].l;
      int ch = 0, cl = 0; bool mx = true, mn = true;
      for(int k = j - 3; k <= j + 3; k++)
        {
         double hk = (k == i) ? b.h : B[k].h, lk = (k == i) ? b.l : B[k].l;
         if(hk > hj) mx = false; if(hk == hj) ch++;
         if(lk < lj) mn = false; if(lk == lj) cl++;
        }
      if(mx && ch == 1) g_lastHi = hj;
      if(mn && cl == 1) g_lastLo = lj;
     }
   b.shi = g_lastHi; b.slo = g_lastLo;
   // volume z vs (weekday,hour) history before this bar
   {
      int wd = b.wd, hr = b.hr; b.volz = 0;
      if(VZ_n[wd][hr] >= 12)
        {
         double mu = VZ_s[wd][hr] / VZ_n[wd][hr], sd = MathSqrt(MathMax(VZ_q[wd][hr] / VZ_n[wd][hr] - mu * mu, 0));
         b.volz = sd > EPS ? SafeDiv(b.vol - mu, sd, 0) : 0;
        }
      else if(VZ_gn >= 12)
        {
         double mu = VZ_gs / VZ_gn, sd = MathSqrt(MathMax(VZ_gq / VZ_gn - mu * mu, 0));
         b.volz = sd > EPS ? SafeDiv(b.vol - mu, sd, 0) : 0;
        }
      VZ_n[wd][hr]++; VZ_s[wd][hr] += b.vol; VZ_q[wd][hr] += b.vol * b.vol;
      VZ_gn++; VZ_gs += b.vol; VZ_gq += b.vol * b.vol;
   }
   // atr% rank over 200 bars
   {
      int lo = MathMax(0, i - 199), m = i - lo + 1;
      if(m < 5) b.rank = 0.5;
      else
        {
         int below = 0, eq = 0;
         for(int k = lo; k <= i; k++) { if(S_atrp[k] < S_atrp[i]) below++; else if(S_atrp[k] == S_atrp[i]) eq++; }
         b.rank = (below + 0.5 * eq) / m;
        }
   }
   B[i] = b;
   // ---------- order-flow state and trend regime ----------
   B[i].flow = FlowStep(i);
   B[i].tsign = (InpTrendDays > 0) ? TrendStep(i) : 0;
   RoadStep(i);
  }

//---------------------------------------------------------------- timing map
double QRank(const double &xs[], int n, double v)
  {
   if(n == 0) return 0;
   int below = 0, eq = 0;
   for(int k = 0; k < n; k++) { if(xs[k] < v) below++; else if(xs[k] == v) eq++; }
   return (below + 0.5 * eq) / n;
  }
void RescoreTiming()
  {
   double sy[], ch[], ef[]; int wd[], hr[]; int n = 0;
   ArrayResize(sy, 168); ArrayResize(ch, 168); ArrayResize(ef, 168); ArrayResize(wd, 168); ArrayResize(hr, 168);
   for(int d = 0; d < 7; d++) for(int h = 0; h < 24; h++) if(T_n[d][h] > 0)
        { sy[n] = T_sys[d][h] / T_n[d][h]; ch[n] = T_ch[d][h] / T_n[d][h]; ef[n] = T_eff[d][h] / T_n[d][h]; wd[n] = d; hr[n] = h; n++; }
   if(n == 0) return;
   double sc[]; ArrayResize(sc, n);
   for(int k = 0; k < n; k++) sc[k] = 0.50 * QRank(sy, n, sy[k]) + 0.35 * QRank(ch, n, ch[k]) + 0.15 * QRank(ef, n, ef[k]);
   double srt[]; ArrayResize(srt, n); ArrayCopy(srt, sc); ArraySort(srt);
   double dead = Percentile(srt, n, 33.0), hot = Percentile(srt, n, 75.0);
   for(int d = 0; d < 7; d++) for(int h = 0; h < 24; h++) T_band[d][h] = 0;
   for(int k = 0; k < n; k++) T_band[wd[k]][hr[k]] = sc[k] <= dead ? -1 : (sc[k] >= hot ? 1 : 0);
   T_have = true;
  }

//---------------------------------------------------------------- flow state (engine/flow_state.py)
int FlowClassify(int j)
  {
   if(K_rv[j] <= 0 || K_rd[j] <= 0 || K_rm[j] <= 0) return FS_UNREADY;
   double vp = 100 * K_v[j] / K_rv[j], dp = 100 * K_d[j] / K_rd[j], move = K_c[j] - K_o[j], mp = 100 * MathAbs(move) / K_rm[j];
   if(vp >= 100.0) return FS_MAX;
   if(K_v[j] < K_mv[j] && mp >= BIG_T) return FS_EXPLOSIVE;
   if(MathAbs(dp) < WEAK_T) { if(vp >= BIG_T) return FS_PRESSURE; if(vp >= WEAK_T) return FS_BALANCED; return FS_QUIET; }
   bool followed = mp >= WEAK_T && ((move > 0 && dp > 0) || (move < 0 && dp < 0));
   if(followed) return vp >= BIG_T ? FS_STRONG : FS_TREND;
   return FS_ABSORPTION;
  }

int FlowStep(int i)
  {
   long tfms = (long)InpTF * 60000, span = tfms * InpFlowBlock;
   long key = (B[i].ts / span) * span;
   if(NK == 0 || K_ts[NK - 1] != key)
     {
      int j = NK; NK++;
      ArrayResize(K_ts, NK, 1024); ArrayResize(K_o, NK, 1024); ArrayResize(K_c, NK, 1024); ArrayResize(K_v, NK, 1024);
      ArrayResize(K_d, NK, 1024); ArrayResize(K_rv, NK, 1024); ArrayResize(K_rd, NK, 1024); ArrayResize(K_rm, NK, 1024);
      ArrayResize(K_mv, NK, 1024); ArrayResize(K_n, NK, 1024); ArrayResize(K_st, NK, 1024);
      ArrayResize(K_h, NK, 1024); ArrayResize(K_l, NK, 1024);
      K_ts[j] = key; K_o[j] = B[i].o; K_c[j] = B[i].c; K_v[j] = 0; K_d[j] = 0; K_n[j] = 0; K_st[j] = FS_UNREADY;
      K_h[j] = B[i].h; K_l[j] = B[i].l;
      int per_day = (int)MathMax(1, MathRound(1440.0 / (InpTF * InpFlowBlock)));
      int window = (int)MathMax(60, MathRound(30.0 * per_day));
      if(j - K_lastBuilt >= per_day || !K_haveRef)
        {
         double hv[], hd[], hm[]; int m = 0;
         int lo = MathMax(0, j - window);
         ArrayResize(hv, j - lo); ArrayResize(hd, j - lo); ArrayResize(hm, j - lo);
         for(int k = lo; k < j; k++) if(K_n[k] == InpFlowBlock) { hv[m] = K_v[k]; hd[m] = MathAbs(K_d[k]); hm[m] = MathAbs(K_c[k] - K_o[k]); m++; }
         if(m >= 60)
           {
            K_refV = BuildRefUnsorted(hv, m); K_refD = BuildRefUnsorted(hd, m); K_refM = BuildRefUnsorted(hm, m);
            double s[]; ArrayResize(s, m); ArrayCopy(s, hv, 0, 0, m); ArraySort(s);
            int nt = (int)(m * REF_TRIM); int kept = (nt > 0 && nt < m) ? m - nt : m;
            double sum = 0; for(int k = 0; k < kept; k++) sum += s[k];
            K_meanV = kept > 0 ? sum / kept : 0;
            K_haveRef = true; K_lastBuilt = j;
           }
        }
      K_rv[j] = K_haveRef ? K_refV : 0; K_rd[j] = K_haveRef ? K_refD : 0; K_rm[j] = K_haveRef ? K_refM : 0; K_mv[j] = K_meanV;
     }
   int j = NK - 1;
   K_c[j] = B[i].c; K_v[j] += B[i].vol; K_d[j] += 2.0 * B[i].tb - B[i].vol; K_n[j]++;
   K_h[j] = MathMax(K_h[j], B[i].h); K_l[j] = MathMin(K_l[j], B[i].l);
   K_st[j] = FlowClassify(j);
   if(B[i].ts + tfms == key + span && K_n[j] == InpFlowBlock) return K_st[j];
   if(j >= 1 && K_ts[j - 1] == key - span && K_n[j - 1] == InpFlowBlock) return K_st[j - 1];
   return FS_UNREADY;
  }

//---------------------------------------------------------------- open road (engine/mtf_levels.py)
void RoadKey(long ts, int t, long &s0, long &e0)
  {
   long hour = 3600000, day = 86400000;
   if(t == 0) { s0 = ts / hour * hour; e0 = s0 + hour; return; }
   if(t == 1) { long n = 4 * hour; s0 = ts / n * n; e0 = s0 + n; return; }
   if(t == 2) { s0 = ts / day * day; e0 = s0 + day; return; }
   if(t == 3) { s0 = (ts + 3 * day) / (7 * day) * 7 * day - 3 * day; e0 = s0 + 7 * day; return; }   // weeks start Monday
   MqlDateTime d; TimeToStruct((datetime)(ts / 1000), d);
   MqlDateTime a; ZeroMemory(a); a.year = d.year; a.mon = d.mon; a.day = 1;
   MqlDateTime b; ZeroMemory(b); b.year = d.year + (d.mon == 12 ? 1 : 0); b.mon = d.mon % 12 + 1; b.day = 1;
   s0 = (long)StructToTime(a) * 1000; e0 = (long)StructToTime(b) * 1000;
  }
void RoadClose(int t)
  {
   int k = InpRoadK, last = RC_n[t] - 1;
   RC_done[t][last % RCAP] = true;
   int j = last - k;
   if(j < k || 2 * k + 1 > RCAP) return;
   int x = j % RCAP;
   bool isH = true, isL = true;
   for(int q = j - k; q < j; q++) { int y = q % RCAP; if(!(RC_h[t][x] > RC_h[t][y])) isH = false; if(!(RC_l[t][x] < RC_l[t][y])) isL = false; }
   for(int q = j + 1; q <= j + k; q++) { int y = q % RCAP; if(!(RC_h[t][x] >= RC_h[t][y])) isH = false; if(!(RC_l[t][x] <= RC_l[t][y])) isL = false; }
   if(isH) { RS_hi[t][RS_nh[t] % RSCAP] = RC_h[t][x]; RS_nh[t]++; }
   if(isL) { RS_lo[t][RS_nl[t] % RSCAP] = RC_l[t][x]; RS_nl[t]++; }
  }
void RoadStep(int i)
  {
   long bar_ms = (long)InpTF * 60000;
   for(int t = 0; t < RT; t++)
     {
      long s0, e0; RoadKey(B[i].ts, t, s0, e0);
      int n = RC_n[t];
      if(n > 0 && RC_s[t][(n - 1) % RCAP] != s0 && !RC_done[t][(n - 1) % RCAP]) RoadClose(t);   // a gap skipped its last bar
      if(n == 0 || RC_s[t][(n - 1) % RCAP] != s0)
        {
         int c = n % RCAP;
         RC_s[t][c] = s0; RC_e[t][c] = e0; RC_h[t][c] = B[i].h; RC_l[t][c] = B[i].l; RC_done[t][c] = false;
         RC_n[t]++;
        }
      else
        {
         int c = (n - 1) % RCAP;
         RC_h[t][c] = MathMax(RC_h[t][c], B[i].h); RC_l[t][c] = MathMin(RC_l[t][c], B[i].l);
        }
      if(B[i].ts + bar_ms == e0) RoadClose(t);
     }
  }
bool RoadOn(int t)
  {
   return (t == 0 && InpRoad1H) || (t == 1 && InpRoad4H) || (t == 2 && InpRoadD1) || (t == 3 && InpRoadW1) || (t == 4 && InpRoadMN);
  }
// true when no confirmed swing of an enabled timeframe stands in the way of a trade on this side from this price
bool RoadOpen(int side, double price)
  {
   int m = MathMin(InpRoadMemory, RSCAP);
   for(int t = 0; t < RT; t++)
     {
      if(!RoadOn(t)) continue;
      if(side > 0)
        { int n = RS_nh[t]; for(int q = MathMax(0, n - m); q < n; q++) if(RS_hi[t][q % RSCAP] > price) return false; }
      else
        { int n = RS_nl[t]; for(int q = MathMax(0, n - m); q < n; q++) if(RS_lo[t][q % RSCAP] < price) return false; }
     }
   return true;
  }

//---------------------------------------------------------------- 30-day trend sign (engine/trend_regime.py)
int UpperBound(const long &a[], int n, long v) { int lo = 0, hi = n; while(lo < hi) { int m = (lo + hi) / 2; if(a[m] <= v) lo = m + 1; else hi = m; } return lo; }
int TrendStep(int i)
  {
   long tfms = (long)InpTF * 60000;
   long d = B[i].ts / DAY_MS;
   if(ND > 0 && D_day[ND - 1] == d) D_cl[ND - 1] = B[i].c;
   else { ND++; ArrayResize(D_day, ND, 256); ArrayResize(D_cl, ND, 256); D_day[ND - 1] = d; D_cl[ND - 1] = B[i].c; }
   long last_done = (B[i].ts + tfms) / DAY_MS - 1;
   int k = UpperBound(D_day, ND, last_done) - 1;
   if(k < 0 || D_day[k] - D_day[0] < InpTrendDays) return 0;
   int j = UpperBound(D_day, ND, D_day[k] - InpTrendDays) - 1;
   if(j < 0) return 0;
   double r = D_cl[k] / D_cl[j] - 1.0;
   return r > 0 ? 1 : (r < 0 ? -1 : 0);
  }

//==================================================================== signal generation (engine/signals.py)
double SigmaOf(const HBar &b)
  {
   if(b.sigma_atr > EPS) return b.sigma_atr;
   if(b.sigma > EPS) return b.sigma;
   if(b.atr > EPS) return b.atr;
   return MathMax(b.c * 0.002, EPS);
  }

void Generate(int i)
  {
   HBar b = B[i];
   b.sig_cand = false; b.sig_ok = false; b.sig_side = 0; b.sig_score = 0; b.sig_fail = ""; b.sig_level = 0; b.sig_dist = 0;
   if(InpSource == SRC_REPLAY) { ReplayAt(b); B[i] = b; return; }
   if(InpSignalMode == SIG_FLOWBREAK) { FlowBreak(i, b); B[i] = b; return; }
   if(i < REF_MIN || !b.ready) { B[i] = b; return; }
   int strat = -1;
   if(b.cat == CAT_STRONG || b.cat == CAT_ENERGETIC) strat = 0;
   else if(b.cat == CAT_PRESSURE) strat = 1;
   if(strat < 0) { B[i] = b; return; }
   b.sig_cand = true; b.sig_strat = strat;
   int side = 0;
   if(strat == 0) side = Sign(b.c - b.o);
   else { int v = Sign(b.tail) + Sign(b.imb); side = v > 0 ? 1 : (v < 0 ? -1 : 0); }
   b.sig_side = side;
   string fail = "";
   if(side == 0) { b.sig_fail = "direction "; B[i] = b; return; }
   double num = 0, den = 0;
   // trend (hard)
   {
      bool ok; int st = b.tstate;
      if(st == side) ok = true;
      else if(st == 0) ok = (side > 0 && b.pdi > b.mdi && b.roc > 0) || (side < 0 && b.mdi > b.pdi && b.roc < 0);
      else ok = false;
      bool adx_ok = b.adx >= 18.0;
      if(!adx_ok && strat == 0) ok = false;
      double c = st == side ? 1.0 : ((st == 0 && adx_ok) ? 0.55 : 0.1);
      num += 0.18 * c; den += 0.18;
      if(!ok) fail += "trend ";
   }
   // volatility (hard)
   {
      bool ok = b.rank >= 0.10 && b.rank <= 0.997 && b.vreg >= 0.30 && b.vreg <= 7.00;
      double c = Bell(b.rank, 0.60, 0.32) * Clamp(1.25 - MathAbs(b.vreg - 1.0) * 0.25, 0, 1);
      num += 0.12 * Clamp(c, 0, 1); den += 0.12;
      if(!ok) fail += "volatility ";
   }
   // volume + flow (soft)
   {
      double c = Tanh01(b.volz - 0.50, 1.2); num += 0.12 * c; den += 0.12;
      double agree = b.imb * side;
      double cf = Tanh01((agree - 0.20) / 0.20, 1.0); num += 0.10 * cf; den += 0.10;
   }
   // structure (soft)
   {
      bool brk = side > 0 ? (b.dhi > 0 && b.c > b.dhi) : (b.dlo > 0 && b.c < b.dlo);
      double sg = b.sigma_atr > 0 ? b.sigma_atr : MathMax(b.sigma, EPS);
      double dist = MathAbs(b.c - b.ema_m) / sg;
      bool pb = dist <= 1.6 && ((side > 0 && b.c >= b.ema_m) || (side < 0 && b.c <= b.ema_m));
      double c = brk ? 1.0 : (pb ? 0.75 : 0.15);
      num += 0.10 * c; den += 0.10;
   }
   // momentum (soft) – completion ratio of a complete bar is >= 1 unless it is an exact doji
   {
      double comp = b.chart_abs > EPS ? 1.0 : 0.0;
      double c = strat == 0 ? Clamp((b.eff - 0.12) / (0.38 - 0.12), 0, 1) : Clamp((0.60 - b.eff) / 0.60, 0, 1);
      c = 0.5 * c + 0.5 * Clamp(comp, 0, 1);
      num += 0.16 * c; den += 0.16;
   }
   // extension (hard)
   {
      double ext = MathMax(b.dvw * side, b.dema * side);
      if(ext > 5.0) fail += "extension ";
   }
   // timing (hard)
   {
      double c = b.band == 1 ? 1.0 : (b.band == 0 ? 0.6 : 0.1);
      num += 0.10 * c; den += 0.10;
      if(b.band == -1) fail += "timing ";
   }
   // category strength
   {
      double c = strat == 0 ? Clamp((b.cpct - BIG_T) / BIG_T, 0, 1) : Clamp((b.spct - PRESS_T) / (100.0 - PRESS_T), 0, 1);
      num += 0.22 * c; den += 0.22;
   }
   b.sig_score = Clamp(SafeDiv(num, den, 0), 0, 1);
   if(b.flow >= 0 && g_veto[b.flow]) fail += "flowstate ";
   if(InpTrendDays > 0 && b.tsign != 0 && b.tsign != side) fail += "trendregime ";
   if(b.sig_score < InpMinEdgeScore) fail += "quality ";
   long day = b.ts / DAY_MS;
   int today = (day == g_sigDay) ? g_sigDayCount : 0;
   if((i - g_lastSig) <= InpCooldownBars && g_lastSig > -100000000) fail += "cooldown ";
   else if(today >= InpMaxSignalsDay) fail += "daily_cap ";
   if(InpRoadFilter && !RoadOpen(side, b.c)) fail += "road ";
   b.sig_fail = fail;
   b.sig_ok = (fail == "");
   if(b.sig_ok)
     {
      g_lastSig = i;
      if(day != g_sigDay) { g_sigDay = day; g_sigDayCount = 0; }
      g_sigDayCount++;
     }
   B[i] = b;
  }

//---------------------------------------------------------------- flow breakout (scripts/flow_entry_study.py, candidate FB / FB+T)
// Decided only on the bar that closes a flow block, from that block and the complete blocks before it:
// the block closes beyond the high (low) of the previous InpFBLookback complete blocks, its state is
// max or strong, and its delta points the same way.  Enter with the break (pullback limit, as any signal).
void FlowBreak(int i, HBar &b)
  {
   if(i < REF_MIN || NK == 0) return;
   long tfms = (long)InpTF * 60000, span = tfms * InpFlowBlock;
   int j = NK - 1;
   if(K_ts[j] != (B[i].ts / span) * span || B[i].ts + tfms != K_ts[j] + span || K_n[j] != InpFlowBlock) return;
   int st = K_st[j];
   if(st == FS_UNREADY) return;
   double hi = -DBL_MAX, lo = DBL_MAX; int got = 0;
   for(int k = j - 1; k >= 0 && got < InpFBLookback; k--)
     {
      if(K_n[k] != InpFlowBlock) continue;             // the engine only keeps complete blocks
      hi = MathMax(hi, K_h[k]); lo = MathMin(lo, K_l[k]); got++;
     }
   if(got < InpFBLookback) return;
   int brk = K_c[j] > hi ? 1 : (K_c[j] < lo ? -1 : 0);
   if(brk == 0) return;
   b.sig_cand = true; b.sig_strat = 0; b.sig_side = brk; b.sig_score = 0.5;
   string fail = "";
   if(!((brk > 0 && K_d[j] > 0) || (brk < 0 && K_d[j] < 0))) fail += "flow_delta ";
   if(st != FS_MAX && st != FS_STRONG) fail += "flow_state ";
   if(InpFBTrend && b.tsign != brk) fail += "trendregime ";
   if(InpRoadFilter && !RoadOpen(brk, b.c)) fail += "road ";
   b.sig_fail = fail;
   b.sig_ok = (fail == "");
  }

//---------------------------------------------------------------- replay
void LoadReplay()
  {
   NRP = 0;
   string f = InpReplayFile != "" ? InpReplayFile : StringFormat("%s_signals_%s.csv", InpPrefix, StripSuffix(g_data));
   int h = FileOpen(f, FILE_READ | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
   if(h == INVALID_HANDLE) { PrintFormat("[TBAE] replay file %s not found in Common\\Files", f); return; }
   for(int k = 0; k < 8 && !FileIsLineEnding(h); k++) FileReadString(h);   // header
   while(!FileIsEnding(h))
     {
      string ts = FileReadString(h); if(ts == "") break;
      string side = FileReadString(h), strat = FileReadString(h), score = FileReadString(h);
      string level = FileReadString(h), dist = FileReadString(h), cat = FileReadString(h), symb = FileReadString(h);
      ArrayResize(RP_t, NRP + 1, 1024); ArrayResize(RP_side, NRP + 1, 1024); ArrayResize(RP_strat, NRP + 1, 1024);
      ArrayResize(RP_score, NRP + 1, 1024); ArrayResize(RP_level, NRP + 1, 1024); ArrayResize(RP_dist, NRP + 1, 1024);
      RP_t[NRP] = (datetime)StringToInteger(ts); RP_side[NRP] = (int)StringToInteger(side);
      RP_strat[NRP] = (strat == "reversal") ? 1 : 0; RP_score[NRP] = StringToDouble(score);
      RP_level[NRP] = StringToDouble(level); RP_dist[NRP] = StringToDouble(dist);
      NRP++;
     }
   FileClose(h);
   PrintFormat("[TBAE] replay: %d signals from %s", NRP, f);
  }
void ReplayAt(HBar &b)
  {
   int lo = 0, hi = NRP;
   while(lo < hi) { int m = (lo + hi) / 2; if(RP_t[m] < b.t) lo = m + 1; else hi = m; }
   if(lo < NRP && RP_t[lo] == b.t)
     {
      b.sig_cand = true; b.sig_ok = true; b.sig_side = RP_side[lo]; b.sig_strat = RP_strat[lo];
      b.sig_score = RP_score[lo]; b.sig_level = RP_level[lo]; b.sig_dist = RP_dist[lo];
     }
  }

//==================================================================== MODEL: exact engine/backtest.py replica
double PlanDist(int si, int side)
  {
   HBar d = B[si];
   if(d.sig_dist > 0) return d.sig_dist;
   bool fb = InpSignalMode == SIG_FLOWBREAK && InpSource == SRC_NATIVE;
   double px = d.c, sg = SigmaOf(d), dist = (fb ? InpFBStopSigma : InpStopSigma) * sg;
   if(InpStopMode == STOP_SIGMA_STRUCTURE_MAX)
     {
      double pivot, raw;
      if(side > 0) { pivot = d.slo > 0 ? d.slo : d.l; raw = px - (pivot - 0.30 * sg); }
      else         { pivot = d.shi > 0 ? d.shi : d.h; raw = (pivot + 0.30 * sg) - px; }
      double st = Clamp(raw, 1.20 * sg, 3.20 * sg); if(raw <= 0) st = 1.20 * sg;
      dist = MathMax(dist, st);
     }
   double lo = px * InpMinStopPct / 100.0, hi = px * (fb ? InpFBMaxStopPct : InpMaxStopPct) / 100.0;
   if(dist < lo) dist = lo; else if(dist > hi) dist = hi;
   if(dist <= EPS) dist = MathMax(lo, EPS);
   if(px - side * dist <= 0) dist = px * 0.5;
   return dist;
  }

double PullbackLevel(int si, int side)
  {
   if(B[si].sig_level > 0) return B[si].sig_level;
   return B[si].c - side * InpPullbackSigma * SigmaOf(B[si]);
  }

void ResetQ()
  {
   Q.open = false; Q.side = 0; Q.sig = 0; Q.entry_index = 0; Q.bars_held = 0; Q.tightened = 0; Q.strat = 0; Q.cat = 0;
   Q.entry_ts = 0; Q.entry = 0; Q.stop = 0; Q.dist = 0; Q.init_stop = 0; Q.hi = 0; Q.lo = 0; Q.peak_r = 0; Q.trough_r = 0;
   Q.share = 0; Q.score = 0; Q.be = false; Q.tfill[0] = false; Q.tfill[1] = false; Q.gross_r = 0; Q.cost_px = 0;
   Q.risk_cash = 0; Q.qty = 0; Q.reason = ""; Q.events = ""; Q.nfilled = 0;
  }

double RofPx(double px) { return Q.dist > 0 ? Q.side * (px - Q.entry) / Q.dist : 0; }
void UpdExtremes(double hh, double ll)
  {
   Q.hi = MathMax(Q.hi, hh);
   Q.lo = (Q.lo != 0) ? MathMin(Q.lo, ll) : ll;
   double fav = Q.hi, adv = Q.lo;
   if(!InpShortPeakAsPython && Q.side < 0) { fav = Q.lo; adv = Q.hi; }
   Q.peak_r = MathMax(Q.peak_r, RofPx(fav));
   Q.trough_r = MathMin(Q.trough_r, RofPx(adv));
  }
bool Better(double cand) { if(Q.dist <= 0) return true; return Q.side > 0 ? cand > Q.stop : cand < Q.stop; }

void RiskRollDay(long ts)
  {
   long d = ts / DAY_MS;
   if(d != R_day)
     {
      R_day = d; R_dayStart = R_equity; R_dayPnl = 0; R_tradesToday = 0;
      if(R_halted && R_haltReason == "daily_loss_limit") { R_halted = false; R_haltReason = ""; }   // expires with the day
     }
  }

bool RiskCanOpen(int side, long ts, int i, string &why)
  {
   RiskRollDay(ts);
   if(R_halted && R_haltUntil > i) { why = "halted:" + R_haltReason; return false; }
   if(R_halted && R_haltReason == "max_drawdown") { why = "halted:max_drawdown"; return false; }
   if(R_halted) { R_halted = false; R_haltReason = ""; R_consec = 0; }
   if(side < 0 && !InpAllowShort) { why = "shorting_disabled"; return false; }
   if(g_openPrev >= 1) { why = "max_open_positions"; return false; }
   if(R_tradesToday >= InpMaxTradesDay) { why = "max_trades_per_day"; return false; }
   if(InpDailyLossPct > 0 && R_dayPnl <= -(InpDailyLossPct / 100.0) * R_dayStart) { R_halted = true; R_haltReason = "daily_loss_limit"; R_haltUntil = i + 1000000000; why = "daily_loss_limit"; return false; }
   double dd = R_peak > 0 ? 1.0 - R_equity / R_peak : 0;
   if(InpMaxDDKillPct > 0 && dd * 100.0 >= InpMaxDDKillPct) { R_halted = true; R_haltReason = "max_drawdown"; R_haltUntil = 1000000000000; why = "max_drawdown"; return false; }
   if(InpMaxConsecLoss > 0 && R_consec >= InpMaxConsecLoss) { R_halted = true; R_haltReason = "consecutive_losses"; R_haltUntil = i + InpHaltBars; why = "consecutive_losses"; return false; }
   return true;
  }

double RampFraction() { if(!InpRamp || R_total >= 20) return 1.0; return Clamp(0.5 + 0.5 * (R_total / 20.0), 0.5, 1.0); }

double ModelQty(double price, double dist, const HBar &d)
  {
   double risk_pct = InpRiskPct * RampFraction();
   double q = (R_equity * risk_pct / 100.0) / dist;
   double sg = d.sigma_atr > 0 ? d.sigma_atr : d.sigma;
   if(InpVolTargetPct > 0 && sg > 0)
     {
      double ann = sg / price * MathSqrt(MathMax(InpPeriodsPerYear, 1));
      if(ann > EPS) q = MathMin(q, (InpVolTargetPct / 100.0) / ann * R_equity / price);
     }
   q = MathMin(q, InpMaxLeverage * R_equity / price);
   q = MathMin(q, InpMaxPosPct / 100.0 * R_equity / price);
   double budget = InpMaxTotalRiskPct / 100.0 * R_equity / dist;
   return MathMin(q, budget);
  }

void ModelOpen(const MPend &od, int i, double fill)
  {
   string why;
   if(!RiskCanOpen(od.side, B[i].ts, i, why)) { if(g_live) ExecCancel(od.ticket, true); return; }
   double q = ModelQty(fill, od.dist, B[od.sig]);
   if(q <= 0 || q * fill < 10.0) return;
   ResetQ();
   Q.open = true; Q.side = od.side; Q.sig = od.sig; Q.entry_index = i; Q.entry_ts = B[i].ts;
   Q.entry = fill; Q.dist = od.dist; Q.stop = fill - od.side * od.dist; Q.init_stop = Q.stop;
   Q.hi = fill; Q.lo = fill; Q.share = 1.0; Q.score = B[od.sig].sig_score; Q.strat = B[od.sig].sig_strat; Q.cat = B[od.sig].cat;
   Q.qty = q; Q.risk_cash = q * od.dist;
   Q.cost_px = fill * InpMakerBps / 10000.0;          // resting limit: maker, no slippage
   R_cash -= Q.cost_px * q; R_tradesToday++;
   if(g_live) ExecOnModelFill(od);
  }

// close `frac` of the open share at reference `ref` with fill `fill`
void ModelReduce(double frac, double fill, bool maker, string reason)
  {
   double closed = Q.share * Clamp(frac, 0, 1);
   if(closed <= 0) return;
   double bps = maker ? InpMakerBps : InpTakerBps;
   Q.gross_r += closed * Q.side * (fill - Q.entry) / Q.dist;
   Q.cost_px += closed * fill * bps / 10000.0;
   R_cash += closed * Q.qty * Q.side * (fill - Q.entry) - closed * Q.qty * fill * bps / 10000.0;
   Q.share -= closed;
   if(Q.share <= 1e-9) ModelFinish(reason);
   else if(g_live) ExecSyncShare();
  }
void ModelClose(double fill, bool maker, string reason) { ModelReduce(1.0, fill, maker, reason); }

void ModelFinish(string reason)
  {
   Q.open = false; Q.reason = reason;
   double rnet = Q.gross_r - Q.cost_px / Q.dist;
   double pnl = rnet * Q.risk_cash;
   RiskRollDay(B[NB - 1].ts);
   R_dayPnl += pnl; R_total++;
   // as RiskManager.record_trade: a flat trade counts as a loss and the streak halt starts at the exit bar
   if(pnl <= 0) R_consec++; else R_consec = 0;
   if(InpMaxConsecLoss > 0 && R_consec >= InpMaxConsecLoss) { R_halted = true; R_haltReason = "consecutive_losses"; R_haltUntil = NB - 1 + InpHaltBars; }
   ST_trades++; if(rnet > 0) ST_wins++; ST_r += Q.gross_r; ST_rnet += rnet;
   if(InpExportModel && g_fModel != INVALID_HANDLE)
      FileWrite(g_fModel, TimeToString((datetime)(Q.entry_ts / 1000), TIME_DATE | TIME_MINUTES), (long)(Q.entry_ts / 1000),
                TimeToString(B[NB - 1].t, TIME_DATE | TIME_MINUTES), Q.side > 0 ? "long" : "short", Q.strat == 0 ? "trend" : "reversal",
                CAT_NAMES[Q.cat], DoubleToString(Q.score, 4), DoubleToString(Q.entry, 8), DoubleToString(Q.dist, 8),
                DoubleToString(Q.gross_r, 4), DoubleToString(rnet, 4), reason, Q.nfilled, Q.bars_held,
                DoubleToString(Q.peak_r, 3), Q.events, g_live ? "live" : "history");
   if(g_live) ExecFlat(reason);
  }

void ModelStop(int k, int i)    // stop hit in minute k
  {
   bool gap = Q.side > 0 ? M_o[k] <= Q.stop : M_o[k] >= Q.stop;
   double ref = gap ? M_o[k] : Q.stop;
   double fill = ref * (1.0 - Q.side * InpSlipBps / 10000.0);
   ModelClose(fill, false, "stop");
  }

void MinuteStep(int k, int i, bool stopOnly = false)
  {
   double probe = Q.side > 0 ? M_h[k] : M_l[k], adverse = Q.side > 0 ? M_l[k] : M_h[k];
   bool stop_in = Q.side > 0 ? adverse <= Q.stop : adverse >= Q.stop;
   double rr[2]; rr[0] = InpTp1R; rr[1] = InpTp2R;
   double sh[2]; sh[0] = InpTp1Share; sh[1] = InpTp2Share;
   bool hit[2];
   for(int t = 0; t < 2; t++)
     {
      double tgt = Q.entry + Q.side * rr[t] * Q.dist;
      hit[t] = !Q.tfill[t] && rr[t] > 0 && (Q.side > 0 ? probe >= tgt : probe <= tgt);
     }
   if(stop_in) { ModelStop(k, i); return; }       // adverse_first covers stop+target too
   if(stopOnly) return;                           // honest fill minute: the order of its high and low is unknown
   for(int t = 0; t < 2 && Q.open; t++)
     {
      if(!hit[t]) continue;
      double tgt = Q.entry + Q.side * rr[t] * Q.dist;
      bool gap = Q.side > 0 ? M_o[k] >= tgt : M_o[k] <= tgt;
      double ref = gap ? M_o[k] : tgt;
      Q.tfill[t] = true; Q.nfilled++;
      ModelReduce(Clamp(sh[t], 0, 1), ref, true, StringFormat("tp%d", t + 1));
     }
   if(Q.open) UpdExtremes(M_h[k], M_l[k]);
  }

void TailFlowOf(int n, double frac, double &flow)
  {
   int kt = (int)MathMax(1, MathCeil(n * Clamp(frac, 0, 1)));
   flow = 0;
   for(int k = n - kt; k < n; k++) flow += (k == 0) ? M_c[0] - M_o[0] : M_c[k] - M_c[k - 1];
  }

bool IntrabarCheck(int elapsed, int i)
  {
   if(!InpEvents || !InpIntrabarCheck) return false;
   int target = (int)MathFloor(InpTF * 0.66);
   if(elapsed != target || target < 2) return false;
   double flow; TailFlowOf(target, 0.5, flow);
   double rv = 0;
   for(int k = 0; k < target; k++)
     {
      if(k == 0) { if(M_o[0] > 0 && M_c[0] > 0) { double lg = MathLog(M_c[0] / M_o[0]); rv += lg * lg; } }
      else if(M_c[k - 1] > 0 && M_c[k] > 0) { double lg = MathLog(M_c[k] / M_c[k - 1]); rv += lg * lg; }
     }
   double part_rv = MathSqrt(MathMax(rv, 0)) * M_c[target - 1];
   double scale = part_rv > EPS ? part_rv : SigmaOf(B[i]);
   double thresh = 1.35 * scale * 0.5, against = -flow * Q.side;
   if(thresh <= EPS || against <= 0) return false;
   double sev = Clamp(against / thresh, 0, 1);
   if(sev < 0.55) return false;
   double comb = sev * 0.55;
   if(comb >= 0.72) { ModelClose(M_c[target - 1], false, "reversal:leg_flow_flip_intrabar"); return true; }
   if(comb >= 0.42 && Q.tightened < 3)
     {
      double ns = M_c[target - 1] - Q.side * Q.dist * 0.6;
      if(Better(ns)) { Q.stop = ns; Q.tightened++; Q.events += "flowflip_intrabar;"; if(g_live) ExecSyncStop(); }
     }
   return false;
  }

// noisy-OR of event contributions; returns severity and appends names
double DetectEvents(int i, string &names)
  {
   HBar b = B[i], p = (i > 0) ? B[i - 1] : B[i];
   int side = Q.side;
   double prod = 1.0; names = "";
   double sg = SigmaOf(b);
   // 1 effort vs result
   if(b.spct > 0)
     {
      double stall = Clamp((b.spct - 60) / 60, 0, 1) * Clamp((30 - b.cpct) / 30, 0, 1);
      if(stall > 0.02) { double c = stall * 0.55; prod *= 1 - c; if(c > 0.05) names += "effort_vs_result+"; }
     }
   // 2 efficiency collapse
   if(i >= 3 && Q.peak_r >= 0.50)
     {
      double rec = (B[i - 3].eff + B[i - 2].eff + B[i - 1].eff) / 3.0;
      if(b.eff < 0.18 && b.eff < 0.55 * rec && rec > 0)
        {
         double sev = Clamp((rec - b.eff) / MathMax(rec, EPS), 0, 1);
         if(sev > 0.15) { double c = sev * 0.45; prod *= 1 - c; if(c > 0.05) names += "efficiency_collapse+"; }
        }
     }
   // 3 wick rejection
   double rng = b.h - b.l;
   if(rng > EPS)
     {
      double aw = side > 0 ? b.h - MathMax(b.o, b.c) : MathMin(b.o, b.c) - b.l;
      double share = aw / rng;
      if(share >= 0.55)
        {
         bool back = side > 0 ? b.c < p.c : b.c > p.c;
         double sev = Clamp((share - 0.55) / MathMax(1 - 0.55, EPS), 0, 1);
         if(back) sev = Clamp(sev + 0.25, 0, 1);
         if(sev > 0.05) { double c = sev * 0.50; prod *= 1 - c; if(c > 0.05) names += "wick_rejection+"; }
        }
     }
   // 4 engulfing on volume
   double prng = p.h - p.l;
   if(prng > EPS)
     {
      int opp = -side;
      int bd = Sign(b.c - b.o), pd = Sign(p.c - p.o);
      bool isopp = pd == opp && bd == opp;
      bool eng = opp > 0 ? (b.c < p.o && b.o > p.c) : (b.c > p.o && b.o < p.c);
      if(eng || (isopp && MathAbs(b.c - b.o) > MathAbs(p.c - p.o) * 1.15))
         if(b.volz >= 0.30)
           { double sev = Clamp(MathAbs(b.c - b.o) / MathMax(prng, EPS), 0, 1); double c = sev * 0.50; prod *= 1 - c; if(c > 0.05) names += "engulfing+"; }
     }
   // 5 leg-flow flip (tail of the bar's minute path)
   {
      double scale = b.rv > EPS ? b.rv : sg;
      double th = 1.35 * scale * MathSqrt(1.0 / 3.0), against = -b.tail * side;
      if(th > EPS && against > 0)
        { double sev = Clamp(against / th, 0, 1); if(sev > 0.25) { double c = sev * 0.55; prod *= 1 - c; if(c > 0.05) names += "leg_flow_flip+"; } }
   }
   // 6 structure break
   {
      double pivot = side > 0 ? b.slo : b.shi;
      if(pivot > 0)
        {
         bool broke = side > 0 ? b.c < pivot : b.c > pivot;
         double depth = MathAbs(b.c - pivot) / MathMax(sg, EPS);
         if(broke && depth >= 0.75) { double sev = Clamp((depth - 0.75) / 1.5, 0, 1); double c = sev * 0.55; prod *= 1 - c; if(c > 0.05) names += "structure_break+"; }
        }
   }
   // 7 session vwap cross
   if(b.vwap > 0)
     {
      bool below = b.c < b.vwap, was_above = p.vwap > 0 ? p.c > p.vwap : false;
      double sev = Clamp(MathAbs(b.c - b.vwap) / MathMax(sg, EPS), 0, 1);
      if((side > 0 && below && was_above) || (side < 0 && !below && !was_above))
        { double c = sev * 0.40; prod *= 1 - c; if(c > 0.05) names += "vwap_cross+"; }
     }
   // 8 category flip into pressure
   if(b.cat == CAT_PRESSURE)
     {
      bool impulse = Q.cat == CAT_STRONG || Q.cat == CAT_ENERGETIC;
      double sev = impulse ? 0.85 : (Q.strat == 0 ? 0.45 : 0);
      if(sev > 0) { double c = sev * 0.40; prod *= 1 - c; if(c > 0.05) names += "category_flip+"; }
     }
   // 9 momentum stall (completion of a complete bar: only an exact doji stalls)
   {
      double comp = b.chart_abs > EPS ? 1.0 : 0.0;
      if(comp < 0.50 && Q.peak_r > 0.5) { double sev = Clamp((0.50 - comp) / 0.50, 0, 1); double c = sev * 0.35; prod *= 1 - c; if(c > 0.05) names += "momentum_stall+"; }
   }
   // 10 volatility contraction
   if(i >= 2)
     {
      double pv = (B[i - 2].vreg + B[i - 1].vreg) / 2.0;
      if(pv >= 1.45 && b.vreg <= 0.75) { double sev = Clamp((pv - b.vreg) / MathMax(pv, EPS), 0, 1); double c = sev * 0.30; prod *= 1 - c; if(c > 0.05) names += "vol_contraction+"; }
     }
   // 11 profit giveback
   {
      double cur = RofPx(b.c);
      if(Q.peak_r >= 1.0 && cur <= -0.60 * Q.peak_r)
        { double sev = Clamp((Q.peak_r - cur) / MathMax(Q.peak_r, EPS), 0, 1); double c = sev * 0.65; prod *= 1 - c; if(c > 0.05) names += "profit_giveback+"; }
   }
   // 12 rsi out of an extreme
   if(i >= 1)
     {
      double r0 = B[i - 1].rsi, r1 = b.rsi, sev = 0;
      if(side > 0 && r0 >= 76 && r1 < r0) sev = Clamp((r0 - 76) / 10.0 + 0.3, 0, 1);
      else if(side < 0 && r0 <= 24 && r1 > r0) sev = Clamp((24 - r0) / 10.0 + 0.3, 0, 1);
      if(sev > 0) { double c = sev * 0.30; prod *= 1 - c; if(c > 0.05) names += "rsi_reversal+"; }
     }
   return Clamp(1.0 - prod, 0, 1);
  }

void OnBarClose(int i, double livedHi = 0, double livedLo = 0)       // ExitManager.on_bar
  {
   HBar b = B[i];
   Q.bars_held++;
   if(livedHi > 0) UpdExtremes(livedHi, livedLo); else UpdExtremes(b.h, b.l);
   double sg = SigmaOf(b);
   bool stopChanged = false;
   // chandelier trail
   if(Q.peak_r >= InpTrailStartR)
     {
      double k = InpChandelierMult * sg;
      double cand = Q.side > 0 ? Q.hi - k : Q.lo + k;
      if(Better(cand)) { Q.stop = cand; Q.tightened++; stopChanged = true; }
     }
   // breakeven
   if(!Q.be && InpBeAfterR > 0 && Q.peak_r >= InpBeAfterR)
     {
      double be = Q.entry + Q.side * InpBeBufferSigma * sg;
      if(Better(be)) { Q.stop = be; Q.be = true; stopChanged = true; }
     }
   // time exits
   if(Q.bars_held >= InpMaxBarsHeld) { ModelClose(b.c, false, "time_max"); return; }
   if(Q.bars_held >= InpTimeStopBars && Q.peak_r < InpTimeStopMinR) { ModelClose(b.c, false, "time_stall"); return; }
   if(InpEvents && Q.bars_held >= 2)
     {
      string names;
      double sev = DetectEvents(i, names);
      if(names != "") Q.events += names;
      if(sev >= 0.72) { ModelClose(b.c, false, "reversal:" + names); return; }
      if(sev >= 0.50 && Q.share > 0.35) { ModelReduce(0.50, b.c, false, "reversal_partial"); if(!Q.open) return; }
      else if(sev >= 0.42 && Q.tightened < 3)
        {
         double cur = RofPx(b.c);
         double ts = b.c - Q.side * (1.0 - 0.55) * MathMax(Q.dist, EPS) * 0.5;
         if(cur <= 0) ts = b.c - Q.side * Q.dist * 0.75;
         if(Better(ts)) { Q.stop = ts; Q.tightened++; stopChanged = true; }
        }
     }
   if(stopChanged && g_live) ExecSyncStop();
  }

void ProcessPosBar(int i)
  {
   int target = (InpEvents && InpIntrabarCheck) ? (int)(InpTF * 0.66) : -1;
   bool fresh = InpHonestFill && Q.entry_index == i;
   int k0 = fresh ? g_fillK : 0;
   for(int k = k0; k < MN; k++)
     {
      if(!Q.open) return;
      MinuteStep(k, i, fresh && k == k0 && !g_fillOpen);
      if(!Q.open) return;
      if(k + 1 == target && k + 1 >= 2) { if(IntrabarCheck(k + 1, i)) return; }
     }
   if(!Q.open) return;
   double lh = 0, ll = 0;
   if(fresh && k0 > 0)            // the extremes the position actually lived through
     {
      lh = M_h[k0]; ll = M_l[k0];
      for(int k = k0 + 1; k < MN; k++) { lh = MathMax(lh, M_h[k]); ll = MathMin(ll, M_l[k]); }
     }
   OnBarClose(i, lh, ll);
  }

void ServicePending(int i)
  {
   HBar b = B[i];
   for(int p = 0; p < NP; p++)
     {
      if(!P[p].active) continue;
      double fill = 0;
      g_fillK = 0; g_fillOpen = true;
      if(InpHonestFill)
        {
         for(int k = 0; k < MN; k++)
           {
            if(P[p].side > 0 && M_l[k] <= P[p].level) { fill = MathMin(M_o[k], P[p].level); g_fillK = k; g_fillOpen = M_o[k] <= P[p].level; break; }
            if(P[p].side < 0 && M_h[k] >= P[p].level) { fill = MathMax(M_o[k], P[p].level); g_fillK = k; g_fillOpen = M_o[k] >= P[p].level; break; }
           }
        }
      else if(P[p].side > 0) { if(b.l <= P[p].level) fill = MathMin(b.o, P[p].level); }
      else                   { if(b.h >= P[p].level) fill = MathMax(b.o, P[p].level); }
      if(fill > 0) { P[p].active = false; ModelOpen(P[p], i, fill); continue; }
      if(i - P[p].created >= P[p].ttl) { P[p].active = false; if(g_live) ExecCancel(P[p].ticket, true); continue; }
      HBar sb = B[P[p].sig];
      bool ran = P[p].side > 0 ? b.c > sb.h : b.c < sb.l;
      if(ran) { P[p].active = false; if(g_live) ExecCancel(P[p].ticket, true); continue; }
     }
   int w = 0;
   for(int p = 0; p < NP; p++) if(P[p].active) P[w++] = P[p];
   NP = w; ArrayResize(P, NP, 16);
  }

void ModelStep(int i)
  {
   RiskRollDay(B[i].ts);
   if(i >= 1 && B[i - 1].sig_ok)
     {
      int si = i - 1, side = B[si].sig_side;
      double lvl = PullbackLevel(si, side);
      if(lvl > 0)
        {
         MPend od; od.active = true; od.side = side; od.sig = si; od.created = i;
         od.level = lvl; od.dist = PlanDist(si, side); od.ticket = (si == g_xSig) ? g_xTicket : 0;
         ArrayResize(P, NP + 1, 16); P[NP++] = od;
        }
     }
   ServicePending(i);
   if(Q.open) ProcessPosBar(i);
   if(g_catchUp) ExecCatchUp();
   // mark to market
   double unreal = Q.open ? Q.share * Q.qty * Q.side * (B[i].c - Q.entry) : 0;
   R_equity = R_cash + unreal;
   R_peak = MathMax(R_peak, R_equity);
   g_openPrev = Q.open ? 1 : 0;
  }

//==================================================================== hourly bar finalisation
void FinishBar()
  {
   if(MN == 0) return;
   if(MN < InpTF) { MN = 0; return; }       // resample(drop_incomplete=True)
   int i = NB; NB++; GrowAll(NB);
   B[i].ts = g_curKey; B[i].t = (datetime)(g_curKey / 1000);
   SystemBar(B[i]);
   Annotate(i);
   ModelStep(i);
   Generate(i);
   if(g_live && B[i].sig_ok) ExecPlaceForSignal(i);    // the broker order rests from the signal's close, as the model's
   if(InpExportDiag && g_fDiag != INVALID_HANDLE && i >= REF_MIN)
     {
      HBar b = B[i];
      FileWrite(g_fDiag, (long)b.t, CAT_NAMES[b.cat], DoubleToString(b.cpct, 3), DoubleToString(b.spct, 3),
                b.band, b.flow >= 0 ? FS_NAMES[b.flow] : "unready", b.tsign, b.tstate,
                DoubleToString(b.adx, 3), DoubleToString(b.rsi, 3), DoubleToString(b.volz, 3), DoubleToString(b.rank, 4),
                DoubleToString(b.vreg, 4), DoubleToString(b.sigma_atr, 8),
                b.sig_cand ? b.sig_side : 0, b.sig_cand ? DoubleToString(b.sig_score, 4) : "",
                b.sig_ok ? 1 : 0, b.sig_fail);
     }
   if(g_live && B[i].sig_ok)
      PrintFormat("[TBAE] signal %s %s %s score %.3f flow %s trend %+d", TimeToString(B[i].t), B[i].sig_side > 0 ? "LONG" : "SHORT",
                  CAT_NAMES[B[i].cat], B[i].sig_score, B[i].flow >= 0 ? FS_NAMES[B[i].flow] : "unready", B[i].tsign);
   MN = 0;
  }

void AddMinute(const MqlRates &r, double vol, double tb)
  {
   long ms = (long)r.time * 1000, tfms = (long)InpTF * 60000;
   long key = (ms / tfms) * tfms;
   if(key != g_curKey) { FinishBar(); g_curKey = key; MN = 0; }
   if(MN >= ArraySize(M_o)) { int s = MN + 64; ArrayResize(M_o, s); ArrayResize(M_h, s); ArrayResize(M_l, s); ArrayResize(M_c, s); ArrayResize(M_v, s); ArrayResize(M_tb, s); ArrayResize(M_t, s); }
   M_o[MN] = r.open; M_h[MN] = r.high; M_l[MN] = r.low; M_c[MN] = r.close; M_v[MN] = vol; M_tb[MN] = tb; M_t[MN] = r.time;
   MN++;
   if(g_live) ExecOnMinute(MN - 1);
   if((long)r.time * 1000 + 60000 == key + tfms) FinishBar();   // last minute of the bar: close it now
  }

// broker data has no aggressor side: estimate the buy share of each minute from where it closed in its range
// (close at the high = all buying, at the low = all selling).  Tested on Binance data in docs/FLOW_ENTRY.md.
double BrokerVolume(const MqlRates &r)
  {
   if(InpUseRealVolume && r.real_volume > 0) return (double)r.real_volume;
   return (double)r.tick_volume;
  }
int ServerOffsetSec()
  {
   if(InpServerUTCOffset != -99) return InpServerUTCOffset * 3600;
   if(MQLInfoInteger(MQL_TESTER)) return 0;
   long d = (long)TimeTradeServer() - (long)TimeGMT();
   return (int)(MathRound(d / 1800.0) * 1800);            // whole half-hours
  }
int FeedBroker(datetime from, datetime to)
  {
   int off = ServerOffsetSec();
   MqlRates a[];
   int na = CopyRates(g_data, PERIOD_M1, from, to, a);
   if(na <= 0) return 0;
   int used = 0;
   for(int k = 0; k < na; k++)
     {
      if(a[k].time <= g_lastMinute) continue;
      double v = BrokerVolume(a[k]);
      double rng = a[k].high - a[k].low;
      double loc = rng > 0 ? Clamp((a[k].close - a[k].low) / rng, 0, 1) : 0.5;
      MqlRates u = a[k]; u.time = (datetime)((long)a[k].time - off);   // the model's day, hour and blocks run on UTC
      AddMinute(u, v, v * loc);
      g_lastMinute = a[k].time; used++;
     }
   return used;
  }

// feed every closed minute in (from, to] that exists on both data and flow symbols
int Feed(datetime from, datetime to)
  {
   if(InpDataSource == DATA_BROKER) return FeedBroker(from, to);
   MqlRates a[], f[];
   int na = CopyRates(g_data, PERIOD_M1, from, to, a);
   int nf = CopyRates(g_flow, PERIOD_M1, from, to, f);
   if(na <= 0 || nf <= 0) return 0;
   int j = 0, used = 0;
   for(int k = 0; k < na; k++)
     {
      if(a[k].time <= g_lastMinute) continue;
      while(j < nf && f[j].time < a[k].time) j++;
      if(j >= nf) break;
      if(f[j].time != a[k].time) continue;          // no flow for this minute: Python data has both or neither
      AddMinute(a[k], f[j].open, f[j].close);
      g_lastMinute = a[k].time; used++;
     }
   return used;
  }

//==================================================================== EXECUTION layer
double LotsFor(double riskCash, double dist)
  {
   double tv = SymbolInfoDouble(g_trade, SYMBOL_TRADE_TICK_VALUE), ts = SymbolInfoDouble(g_trade, SYMBOL_TRADE_TICK_SIZE);
   double step = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_STEP), vmin = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_MIN), vmax = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_MAX);
   if(tv <= 0 || ts <= 0 || dist <= 0 || step <= 0) return 0;
   double perLot = dist / ts * tv;
   double lots = MathFloor(riskCash / perLot / step) * step;
   if(lots < vmin) return 0;
   return MathMin(lots, vmax);
  }
double Basis()
  {
   if(g_trade == g_data) return 0;
   double bid = SymbolInfoDouble(g_trade, SYMBOL_BID), ask = SymbolInfoDouble(g_trade, SYMBOL_ASK);
   double ref = (NB > 0) ? (MN > 0 ? M_c[MN - 1] : B[NB - 1].c) : 0;
   if(bid <= 0 || ref <= 0) return 0;
   return (bid + ask) / 2.0 - ref;
  }
bool ExecPosition(ulong &ticket, double &vol, int &side, double &px)
  {
   for(int k = PositionsTotal() - 1; k >= 0; k--)
     {
      ulong t = PositionGetTicket(k);
      if(t == 0 || PositionGetString(POSITION_SYMBOL) != g_trade || PositionGetInteger(POSITION_MAGIC) != InpMagic) continue;
      ticket = t; vol = PositionGetDouble(POSITION_VOLUME); px = PositionGetDouble(POSITION_PRICE_OPEN);
      side = PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY ? 1 : -1;
      return true;
     }
   return false;
  }
ulong ExecPlace(int side, double level, double dist, int sig)
  {
   if(!InpTrade || g_trade == "") return 0;
   double basis = Basis();
   double eq = AccountInfoDouble(ACCOUNT_EQUITY);
   double lots = LotsFor(eq * InpRiskPct * RampFraction() / 100.0, dist);
   if(lots <= 0) { Print("[TBAE] lot size below minimum – order skipped"); return 0; }
   int dg = (int)SymbolInfoInteger(g_trade, SYMBOL_DIGITS);
   double lvl = NormalizeDouble(level + basis, dg);
   double sl = NormalizeDouble(lvl - side * dist, dg);
   bool ok;
   double bid = SymbolInfoDouble(g_trade, SYMBOL_BID), ask = SymbolInfoDouble(g_trade, SYMBOL_ASK);
   string cm = StringFormat("TBAE %s s=%.2f", CAT_NAMES[B[sig].cat], B[sig].sig_score);
   if(side > 0) ok = (lvl < ask) ? trade.BuyLimit(lots, lvl, g_trade, sl, 0, ORDER_TIME_GTC, 0, cm) : trade.Buy(lots, g_trade, 0, sl, 0, cm);
   else         ok = (lvl > bid) ? trade.SellLimit(lots, lvl, g_trade, sl, 0, ORDER_TIME_GTC, 0, cm) : trade.Sell(lots, g_trade, 0, sl, 0, cm);
   if(!ok) { PrintFormat("[TBAE] order failed: %d %s", trade.ResultRetcode(), trade.ResultComment()); return 0; }
   g_execInitVol = lots; g_execBasis = basis;
   return trade.ResultOrder();
  }
void ExecPlaceLimit(int p)          // a pending order the model already holds (start-up)
  {
   P[p].ticket = ExecPlace(P[p].side, P[p].level, P[p].dist, P[p].sig);
  }
void ExecPlaceForSignal(int si)     // the model creates its pending order on the next bar; the broker's rests now
  {
   int side = B[si].sig_side;
   double lvl = PullbackLevel(si, side);
   if(lvl <= 0) return;
   g_xSig = si;
   g_xTicket = ExecPlace(side, lvl, PlanDist(si, side), si);
  }
bool BrokerTradeDone(ulong ticket)  // the broker filled this order and is already flat again
  {
   if(ticket == 0 || OrderSelect(ticket)) return false;
   if(!HistoryOrderSelect(ticket)) return false;
   return HistoryOrderGetInteger(ticket, ORDER_STATE) == ORDER_STATE_FILLED;
  }
void ExecCancel(ulong ticket, bool closeOrphan)
  {
   if(!InpTrade) return;
   if(ticket > 0 && OrderSelect(ticket)) trade.OrderDelete(ticket);
   if(closeOrphan && !Q.open)
     {
      ulong t; double v, px; int s;
      if(ExecPosition(t, v, s, px)) { trade.PositionClose(t); Print("[TBAE] broker filled an order the model did not: closed"); }
     }
  }
void ExecOnModelFill(const MPend &od)
  {
   if(!InpTrade) return;
   ulong t; double v, px; int s;
   if(od.ticket > 0 && OrderSelect(od.ticket)) trade.OrderDelete(od.ticket);   // model filled, broker did not
   if(!ExecPosition(t, v, s, px))
     {
      // a broker stop already closed this trade inside the hour: do not open it again
      if(BrokerTradeDone(od.ticket)) { Print("[TBAE] broker trade for this signal already closed"); return; }
      // catch up at market, but only after the whole hour is modelled and only if the model is still in
      g_catchUp = true; g_catchUpSig = od.sig;
      return;
     }
   if(ExecPosition(t, v, s, px)) { g_execBasis = px - Q.entry; if(g_execInitVol <= 0) g_execInitVol = v; }
   ExecSyncStop();
   ExecSyncShare();
  }
void ExecCatchUp()
  {
   g_catchUp = false;
   if(!InpTrade || !Q.open || Q.sig != g_catchUpSig) return;
   ulong t; double v, px; int s;
   if(!ExecPosition(t, v, s, px))
     {
      double eq = AccountInfoDouble(ACCOUNT_EQUITY);
      double lots = LotsFor(eq * InpRiskPct * RampFraction() / 100.0, Q.dist);
      if(lots <= 0) return;
      bool ok = Q.side > 0 ? trade.Buy(lots, g_trade) : trade.Sell(lots, g_trade);
      if(!ok) { PrintFormat("[TBAE] catch-up entry failed: %d", trade.ResultRetcode()); return; }
      g_execInitVol = lots;
     }
   if(ExecPosition(t, v, s, px)) { g_execBasis = px - Q.entry; if(g_execInitVol <= 0) g_execInitVol = v; }
   ExecSyncStop();
   ExecSyncShare();
  }
void ExecSyncStop()
  {
   if(!InpTrade) return;
   ulong t; double v, px; int s;
   if(!ExecPosition(t, v, s, px)) return;
   int dg = (int)SymbolInfoInteger(g_trade, SYMBOL_DIGITS);
   double sl = NormalizeDouble(Q.stop + g_execBasis, dg);
   double cur = PositionGetDouble(POSITION_SL);
   double pt = SymbolInfoDouble(g_trade, SYMBOL_POINT);
   if(MathAbs(sl - cur) < pt) return;
   double bid = SymbolInfoDouble(g_trade, SYMBOL_BID), ask = SymbolInfoDouble(g_trade, SYMBOL_ASK);
   if((s > 0 && sl >= bid) || (s < 0 && sl <= ask)) { trade.PositionClose(t); return; }   // stop already through price
   trade.PositionModify(t, sl, 0);
  }
void ClosePartial(ulong t, double vol)
  {
   if(AccountInfoInteger(ACCOUNT_MARGIN_MODE) == ACCOUNT_MARGIN_MODE_RETAIL_HEDGING) trade.PositionClosePartial(t, vol);
   else trade.PositionClosePartial(g_trade, vol);
  }
void ExecSyncShare()
  {
   if(!InpTrade || !Q.open) return;
   ulong t; double v, px; int s;
   if(!ExecPosition(t, v, s, px)) return;
   double step = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_STEP), vmin = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_MIN);
   double want = MathMax(MathRound(g_execInitVol * Q.share / step) * step, vmin);
   if(v - want >= step - 1e-12) ClosePartial(t, NormalizeDouble(v - want, 8));
  }
void ExecFlat(string reason)
  {
   if(!InpTrade) return;
   ulong t; double v, px; int s;
   if(ExecPosition(t, v, s, px)) trade.PositionClose(t);
   g_execInitVol = 0;
  }
// real-time tranche partials between hourly closes (the model confirms at the close)
void ExecOnMinute(int k)
  {
   if(!InpTrade || !Q.open) return;
   ulong t; double v, px; int s;
   if(!ExecPosition(t, v, s, px)) return;
   double rr[2]; rr[0] = InpTp1R; rr[1] = InpTp2R;
   double sh[2]; sh[0] = InpTp1Share; sh[1] = InpTp2Share;
   double probe = Q.side > 0 ? M_h[k] : M_l[k];
   double share = Q.share;
   for(int x = 0; x < 2; x++)
     {
      if(Q.tfill[x]) continue;
      double tgt = Q.entry + Q.side * rr[x] * Q.dist;
      if(Q.side > 0 ? probe >= tgt : probe <= tgt) share *= (1.0 - sh[x]);
     }
   double step = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_STEP), vmin = SymbolInfoDouble(g_trade, SYMBOL_VOLUME_MIN);
   double want = MathMax(MathRound(g_execInitVol * share / step) * step, vmin);
   if(v - want >= step - 1e-12) ClosePartial(t, NormalizeDouble(v - want, 8));
  }
// after each model step: anything the broker holds that the model does not is closed
void ExecReconcile()
  {
   if(!InpTrade) return;
   ulong t; double v, px; int s;
   bool has = ExecPosition(t, v, s, px);
   bool pend = false;
   for(int p = 0; p < NP; p++) if(P[p].ticket > 0) pend = true;
   if(has && !Q.open && !pend) { trade.PositionClose(t); Print("[TBAE] reconcile: closed broker position the model does not hold"); }
   if(has && Q.open) { ExecSyncStop(); ExecSyncShare(); }
  }

//==================================================================== lifecycle
string StripSuffix(string s)
  {
   int p = StringFind(s, ".");
   return p > 0 ? StringSubstr(s, 0, p) : s;
  }

void ParseVeto()
  {
   ArrayInitialize(g_veto, false);
   string parts[]; int n = StringSplit(InpFlowVeto, ',', parts);
   for(int k = 0; k < n; k++)
     {
      string s = parts[k]; StringTrimLeft(s); StringTrimRight(s);
      for(int j = 0; j < 8; j++) if(s == FS_NAMES[j]) g_veto[j] = true;
     }
  }

int OnInit()
  {
   g_data = InpDataSymbol;
   if(InpDataSource == DATA_BROKER)
     {
      if(g_data == "") g_data = _Symbol;              // the chart's own broker symbol, e.g. BTCUSD
      g_flow = "";
      g_trade = InpTradeSymbol != "" ? InpTradeSymbol : g_data;
      if(!SymbolSelect(g_data, true)) { PrintFormat("[TBAE] symbol %s not available", g_data); return INIT_FAILED; }
     }
   else
     {
      if(g_data == "")
        {
         bool custom = false;
         g_data = (SymbolExist(_Symbol, custom) && custom) ? _Symbol : StripSuffix(_Symbol) + InpDataSuffix;
        }
      g_flow = g_data + InpFlowSuffix;
      g_trade = InpTradeSymbol != "" ? InpTradeSymbol : g_data;
      if(!SymbolSelect(g_data, true) || !SymbolSelect(g_flow, true))
        { PrintFormat("[TBAE] data symbols %s / %s missing – run TBAE_BinanceFeed first", g_data, g_flow); return INIT_FAILED; }
     }
   if(InpTF < 1 || InpTF > 1440 || 1440 % InpTF != 0) { Print("[TBAE] InpTF must divide 1440"); return INIT_PARAMETERS_INCORRECT; }
   SymbolSelect(g_trade, true);
   trade.SetExpertMagicNumber(InpMagic);
   trade.SetDeviationInPoints(InpSlippagePts);
   ParseVeto();
   ArrayInitialize(T_n, 0); ArrayInitialize(T_sys, 0); ArrayInitialize(T_ch, 0); ArrayInitialize(T_eff, 0); ArrayInitialize(T_band, 0);
   ArrayInitialize(VZ_n, 0); ArrayInitialize(VZ_s, 0); ArrayInitialize(VZ_q, 0);
   ArrayInitialize(RC_n, 0); ArrayInitialize(RS_nh, 0); ArrayInitialize(RS_nl, 0);
   if(InpRoadK < 1 || 2 * InpRoadK + 1 > RCAP) { PrintFormat("[TBAE] InpRoadK must be 1..%d", (RCAP - 1) / 2); return INIT_PARAMETERS_INCORRECT; }
   ResetQ();
   string sym = StripSuffix(g_data);
   if(InpExportDiag)
     {
      g_fDiag = FileOpen(StringFormat("%s_diag_%s.csv", InpPrefix, sym), FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
      if(g_fDiag != INVALID_HANDLE)
         FileWrite(g_fDiag, "time", "category", "chart_pct", "system_pct", "timing_band", "flow", "trend_sign", "trend_state",
                   "adx", "rsi", "vol_z", "atr_rank", "vol_regime", "sigma_atr", "cand_side", "score", "accepted", "failed");
     }
   if(InpExportModel)
     {
      g_fModel = FileOpen(StringFormat("%s_model_%s.csv", InpPrefix, sym), FILE_WRITE | FILE_CSV | FILE_ANSI | FILE_COMMON, ',');
      if(g_fModel != INVALID_HANDLE)
         FileWrite(g_fModel, "entry", "entry_unix", "exit", "side", "strategy", "category", "score", "entry_price", "stop_distance",
                   "r_gross", "r_net", "exit_reason", "tranches_filled", "bars_held", "peak_r", "events", "phase");
     }
   if(InpSource == SRC_REPLAY) LoadReplay();
   // ---- history: replay every closed minute since InpHistoryFrom through the model ----
   datetime now = TimeCurrent();
   datetime from = InpHistoryFrom - 60;
   g_lastMinute = from;
   uint t0 = GetTickCount();
   int total = 0;
   while(from < now)
     {
      datetime to = MathMin(from + 30 * 86400, now - 60);
      if(to <= from) break;
      total += Feed(from + 1, to);
      from = to;
     }
   PrintFormat("[TBAE] %s: %d minutes -> %d bars of %d min in %.1fs; model %d trades, E[R] gross %+.3f net %+.3f",
               g_data, total, NB, InpTF, (GetTickCount() - t0) / 1000.0, ST_trades,
               ST_trades ? ST_r / ST_trades : 0, ST_trades ? ST_rnet / ST_trades : 0);
   if(NB < REF_MIN) PrintFormat("[TBAE] only %d bars of history: the reference needs %d – signals start later", NB, REF_MIN);
   g_live = true;
   // carry the model's open intent onto the broker
   for(int p = 0; p < NP; p++) ExecPlaceLimit(p);
   if(NB > 0 && B[NB - 1].sig_ok) ExecPlaceForSignal(NB - 1);   // the model's order for it is created next bar
   if(Q.open) Print("[TBAE] model holds a position from history – not mirrored (enter only on fresh signals)");
   EventSetTimer(1);
   return INIT_SUCCEEDED;
  }

void Poll()
  {
   datetime now = MQLInfoInteger(MQL_TESTER) ? TimeCurrent() : TimeGMT();
   int before = NB;
   Feed(g_lastMinute + 1, now - 60);
   if(NB != before)
     {
      ExecReconcile();
     }
  }

void OnTick()  { Poll(); }
void OnTimer() { Poll(); }

void OnDeinit(const int reason)
  {
   EventKillTimer();
   if(g_fDiag != INVALID_HANDLE) FileClose(g_fDiag);
   if(g_fModel != INVALID_HANDLE) FileClose(g_fModel);
   PrintFormat("[TBAE] model: %d trades, win %.0f%%, E[R] gross %+.3f, net %+.3f (costs %.1f/%.1f/%.1f bp)",
               ST_trades, ST_trades ? 100.0 * ST_wins / ST_trades : 0, ST_trades ? ST_r / ST_trades : 0,
               ST_trades ? ST_rnet / ST_trades : 0, InpTakerBps, InpMakerBps, InpSlipBps);
  }

double OnTester()
  {
   return ST_trades ? ST_rnet / ST_trades : 0;   // optimisation criterion: model net E[R]
  }
//+------------------------------------------------------------------+
