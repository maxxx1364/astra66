//+------------------------------------------------------------------+
//|                                            TBAE_BinanceFeed.mq5  |
//|  MQL5 *service*: brings Binance spot 1-minute klines into MT5    |
//|  as custom symbols, with no program outside MetaTrader.          |
//|                                                                  |
//|  For every symbol in InpSymbols it keeps two custom symbols:     |
//|    <SYM><InpSuffix>      e.g. BTCUSDT.bn   – the 1m OHLC prices   |
//|                          tick_volume = trades,                    |
//|                          real_volume = round(base volume),        |
//|                          spread      = cost emulation (bps)       |
//|    <SYM><InpSuffix>.tb   e.g. BTCUSDT.bn.tb – the order flow:     |
//|                          open = high = base volume,               |
//|                          low  = close = taker-buy base volume     |
//|  The .tb symbol carries the exact volumes as prices because the   |
//|  volume fields of MqlRates are integers. TBAE_System_EA reads it  |
//|  to get the weighted delta 2*taker_buy - volume exactly as the    |
//|  Python engine does.                                              |
//|                                                                  |
//|  The .tb symbol only ever receives CLOSED minutes. The EA uses    |
//|  it as the gate: an hour is evaluated only when its last minute   |
//|  exists there, so it can never act on a half-formed candle.       |
//|                                                                  |
//|  Setup (once):                                                    |
//|   1. Tools > Options > Expert Advisors > "Allow WebRequest for     |
//|      listed URL": add https://data-api.binance.vision              |
//|      (and https://api.binance.com as fallback).                   |
//|   2. Copy this file to MQL5/Services, compile, then in Navigator   |
//|      > Services > right click > Add service, set the inputs, Start.|
//|   3. First run back-fills history (about 5 min per symbol per      |
//|      3 years); afterwards it polls every InpPollSec seconds.       |
//+------------------------------------------------------------------+
#property service
#property copyright "TBAE"
#property version   "1.00"
#property description "Binance 1m klines + taker-buy volume -> MT5 custom symbols (no external program)"

input string   InpSymbols      = "BTCUSDT,ETHUSDT,SOLUSDT,XRPUSDT"; // Binance spot symbols
input string   InpSuffix       = ".bn";                  // custom symbol suffix
input string   InpGroup        = "TBAE\\Binance";        // custom symbol folder
input datetime InpFrom         = D'2023.12.01 00:00';    // back-fill start (UTC)
input int      InpPollSec      = 5;                      // live poll interval, seconds
input bool     InpLiveTicks    = true;                   // push bid/ask ticks (live chart + OnTick)
input double   InpSpreadBps    = 0.0;                    // spread written into bars (tester cost emulation)
input string   InpHost         = "https://data-api.binance.vision"; // REST host
input string   InpHostFallback = "https://api.binance.com";
input int      InpTimeoutMs    = 15000;

#define KL_FIELDS 12
#define MIN_MS    60000

struct Kline
  {
   long   open_ms;
   double o, h, l, c, vol, tb;
   long   trades;
   long   close_ms;
  };

string g_syms[];

//+------------------------------------------------------------------+
string Trim(string s) { StringTrimLeft(s); StringTrimRight(s); return s; }

//+------------------------------------------------------------------+
int Http(const string path, string &body)
  {
   string hosts[2]; hosts[0] = InpHost; hosts[1] = InpHostFallback;
   for(int k = 0; k < 2; k++)
     {
      if(hosts[k] == "") continue;
      char data[], res[]; string rh;
      ResetLastError();
      int code = WebRequest("GET", hosts[k] + path, "", InpTimeoutMs, data, res, rh);
      if(code == -1)
        {
         int e = GetLastError();
         if(e == 4014)
            PrintFormat("[FEED] WebRequest not allowed for %s – add it in Tools > Options > Expert Advisors", hosts[k]);
         else
            PrintFormat("[FEED] WebRequest error %d on %s", e, hosts[k]);
         continue;
        }
      body = CharArrayToString(res, 0, WHOLE_ARRAY, CP_UTF8);
      if(code == 200) return 200;
      PrintFormat("[FEED] HTTP %d from %s%s: %s", code, hosts[k], path, StringSubstr(body, 0, 200));
      if(code == 429 || code == 418) Sleep(60000);   // rate limited: back off
     }
   return -1;
  }

//+------------------------------------------------------------------+
//| [[t,"o","h","l","c","v",T,"q",n,"tb","tq","x"], ...]             |
//+------------------------------------------------------------------+
int ParseKlines(const string js, Kline &out[])
  {
   ArrayResize(out, 0);
   int n = StringLen(js), depth = 0, field = 0, cnt = 0;
   string tok = "", f[KL_FIELDS];
   for(int i = 0; i < n; i++)
     {
      ushort ch = StringGetCharacter(js, i);
      if(ch == '[') { depth++; if(depth == 2) { field = 0; tok = ""; } continue; }
      if(ch == '"' || ch == ' ' || ch == '\n' || ch == '\r' || ch == '\t') continue;
      if(ch == ',' || ch == ']')
        {
         if(depth == 2)
           {
            if(field < KL_FIELDS) f[field] = tok;
            field++; tok = "";
           }
         if(ch == ']')
           {
            if(depth == 2 && field >= 11)
              {
               ArrayResize(out, cnt + 1, 1000);
               out[cnt].open_ms  = StringToInteger(f[0]);
               out[cnt].o        = StringToDouble(f[1]);
               out[cnt].h        = StringToDouble(f[2]);
               out[cnt].l        = StringToDouble(f[3]);
               out[cnt].c        = StringToDouble(f[4]);
               out[cnt].vol      = StringToDouble(f[5]);
               out[cnt].close_ms = StringToInteger(f[6]);
               out[cnt].trades   = StringToInteger(f[8]);
               out[cnt].tb       = StringToDouble(f[9]);
               cnt++;
              }
            depth--;
           }
         continue;
        }
      if(depth == 2) tok += ShortToString(ch);
     }
   return cnt;
  }

//+------------------------------------------------------------------+
double JsonNumberAfter(const string js, const string key)
  {
   int p = StringFind(js, "\"" + key + "\"");
   if(p < 0) return 0.0;
   p = StringFind(js, ":", p);
   if(p < 0) return 0.0;
   string s = "";
   for(int i = p + 1; i < StringLen(js); i++)
     {
      ushort ch = StringGetCharacter(js, i);
      if(ch == '"' || ch == ' ') { if(s != "") break; continue; }
      if(ch == ',' || ch == '}') break;
      s += ShortToString(ch);
     }
   return StringToDouble(s);
  }

//+------------------------------------------------------------------+
int DigitsFromTick(double tick)
  {
   if(tick <= 0) return 8;
   int d = 0;
   while(d < 10 && MathAbs(tick * MathPow(10, d) - MathRound(tick * MathPow(10, d))) > 1e-9) d++;
   return d;
  }

//+------------------------------------------------------------------+
bool EnsureSymbol(const string name, const string base, const int digits, const string desc)
  {
   bool custom = false;
   if(!SymbolExist(name, custom))
     {
      if(!CustomSymbolCreate(name, InpGroup))
        { PrintFormat("[FEED] cannot create %s (err %d)", name, GetLastError()); return false; }
     }
   else if(!custom)
     { PrintFormat("[FEED] %s exists and is not a custom symbol – choose another suffix", name); return false; }
   double point = MathPow(10, -digits);
   CustomSymbolSetInteger(name, SYMBOL_DIGITS, digits);
   CustomSymbolSetDouble(name, SYMBOL_POINT, point);
   CustomSymbolSetDouble(name, SYMBOL_TRADE_TICK_SIZE, point);
   CustomSymbolSetDouble(name, SYMBOL_TRADE_TICK_VALUE, point);      // contract size 1, USD profit
   CustomSymbolSetDouble(name, SYMBOL_TRADE_CONTRACT_SIZE, 1.0);
   CustomSymbolSetDouble(name, SYMBOL_VOLUME_MIN, 0.0001);
   CustomSymbolSetDouble(name, SYMBOL_VOLUME_STEP, 0.0001);
   CustomSymbolSetDouble(name, SYMBOL_VOLUME_MAX, 100000.0);
   CustomSymbolSetInteger(name, SYMBOL_TRADE_CALC_MODE, SYMBOL_CALC_MODE_CFD);
   CustomSymbolSetInteger(name, SYMBOL_TRADE_MODE, SYMBOL_TRADE_MODE_FULL);
   CustomSymbolSetInteger(name, SYMBOL_CHART_MODE, SYMBOL_CHART_MODE_BID);
   CustomSymbolSetInteger(name, SYMBOL_SPREAD_FLOAT, true);
   CustomSymbolSetString(name, SYMBOL_CURRENCY_BASE, base);
   CustomSymbolSetString(name, SYMBOL_CURRENCY_PROFIT, "USD");
   CustomSymbolSetString(name, SYMBOL_CURRENCY_MARGIN, "USD");
   CustomSymbolSetString(name, SYMBOL_DESCRIPTION, desc);
   CustomSymbolSetDouble(name, SYMBOL_MARGIN_INITIAL, 0.0);
   SymbolSelect(name, true);
   return true;
  }

//+------------------------------------------------------------------+
//| last stored minute (open time, seconds) of a custom symbol       |
//+------------------------------------------------------------------+
datetime LastBar(const string name)
  {
   MqlRates r[];
   datetime last = (datetime)SeriesInfoInteger(name, PERIOD_M1, SERIES_LASTBAR_DATE);
   if(last > 0) return last;
   if(CopyRates(name, PERIOD_M1, 0, 1, r) == 1) return r[0].time;
   return 0;
  }

//+------------------------------------------------------------------+
//| write klines that are CLOSED at server time now_ms               |
//+------------------------------------------------------------------+
int Store(const string sym, const Kline &k[], const int n, const long now_ms, const int digits)
  {
   string px = sym + InpSuffix, fl = px + ".tb";
   MqlRates a[], b[];
   ArrayResize(a, n); ArrayResize(b, n);
   int m = 0;
   double point = MathPow(10, -digits);
   for(int i = 0; i < n; i++)
     {
      if(k[i].close_ms >= now_ms) continue;          // still forming
      datetime t = (datetime)(k[i].open_ms / 1000);
      a[m].time = t; a[m].open = k[i].o; a[m].high = k[i].h; a[m].low = k[i].l; a[m].close = k[i].c;
      a[m].tick_volume = k[i].trades;
      a[m].real_volume = (long)MathRound(k[i].vol);
      a[m].spread = (int)MathRound(k[i].c * InpSpreadBps / 10000.0 / point);
      double tb = MathMin(MathMax(k[i].tb, 0.0), k[i].vol);
      b[m].time = t; b[m].open = k[i].vol; b[m].high = k[i].vol; b[m].low = tb; b[m].close = tb;
      b[m].tick_volume = k[i].trades; b[m].real_volume = 0; b[m].spread = 0;
      m++;
     }
   if(m == 0) return 0;
   ArrayResize(a, m); ArrayResize(b, m);
   // prices first, flow second: the EA gates on the flow symbol
   if(CustomRatesUpdate(px, a) < 0) { PrintFormat("[FEED] CustomRatesUpdate %s failed %d", px, GetLastError()); return -1; }
   if(CustomRatesUpdate(fl, b) < 0) { PrintFormat("[FEED] CustomRatesUpdate %s failed %d", fl, GetLastError()); return -1; }
   return m;
  }

//+------------------------------------------------------------------+
long ServerNowMs()
  {
   string js;
   if(Http("/api/v3/time", js) == 200)
     {
      double t = JsonNumberAfter(js, "serverTime");
      if(t > 0) return (long)t;
     }
   return (long)TimeGMT() * 1000;
  }

//+------------------------------------------------------------------+
bool Sync(const string sym, const int digits, const bool verbose)
  {
   string fl = sym + InpSuffix + ".tb";
   datetime last = LastBar(fl);
   long from_ms = (last > 0 ? (long)last * 1000 : (long)InpFrom * 1000);
   long now_ms = ServerNowMs();
   int total = 0;
   while(!IsStopped() && from_ms < now_ms - MIN_MS)
     {
      string js;
      string path = StringFormat("/api/v3/klines?symbol=%s&interval=1m&limit=1000&startTime=%I64d", sym, from_ms);
      if(Http(path, js) != 200) return false;
      Kline k[];
      int n = ParseKlines(js, k);
      if(n <= 0) break;
      int w = Store(sym, k, n, now_ms, digits);
      if(w < 0) return false;
      total += w;
      long next = k[n - 1].open_ms + MIN_MS;
      if(next <= from_ms) break;
      from_ms = next;
      if(n < 1000) break;
      if(verbose && total % 50000 < 1000)
         PrintFormat("[FEED] %s back-fill %s (%d bars)", sym, TimeToString((datetime)(from_ms / 1000)), total);
     }
   if(verbose && total > 0) PrintFormat("[FEED] %s +%d closed minutes, last %s", sym, total,
                                       TimeToString(LastBar(fl)));
   return true;
  }

//+------------------------------------------------------------------+
void PushTick(const string sym)
  {
   string js;
   if(Http("/api/v3/ticker/bookTicker?symbol=" + sym, js) != 200) return;
   double bid = JsonNumberAfter(js, "bidPrice"), ask = JsonNumberAfter(js, "askPrice");
   if(bid <= 0 || ask <= 0) return;
   MqlTick t[1];
   ZeroMemory(t);
   t[0].time_msc = (long)TimeGMT() * 1000;
   t[0].time = (datetime)(t[0].time_msc / 1000);
   t[0].bid = bid; t[0].ask = ask; t[0].last = (bid + ask) / 2.0;
   t[0].flags = TICK_FLAG_BID | TICK_FLAG_ASK | TICK_FLAG_LAST;
   CustomTicksAdd(sym + InpSuffix, t);
  }

//+------------------------------------------------------------------+
void OnStart()
  {
   string parts[];
   int n = StringSplit(InpSymbols, ',', parts);
   int digits[];
   ArrayResize(g_syms, 0); ArrayResize(digits, 0);
   for(int i = 0; i < n; i++)
     {
      string s = Trim(parts[i]);
      StringToUpper(s);
      if(s == "") continue;
      string js; int d = 8;
      if(Http("/api/v3/exchangeInfo?symbol=" + s, js) == 200)
        {
         int p = StringFind(js, "PRICE_FILTER");
         if(p >= 0) d = DigitsFromTick(JsonNumberAfter(StringSubstr(js, p), "tickSize"));
        }
      string base = StringSubstr(s, 0, StringLen(s) - 4);
      if(!EnsureSymbol(s + InpSuffix, base, d, "Binance spot " + s + " 1m (TBAE feed)")) continue;
      if(!EnsureSymbol(s + InpSuffix + ".tb", base, 8, "Binance " + s + " flow: O=H=volume, L=C=taker buy")) continue;
      int k = ArraySize(g_syms);
      ArrayResize(g_syms, k + 1); ArrayResize(digits, k + 1);
      g_syms[k] = s; digits[k] = d;
      PrintFormat("[FEED] %s -> %s%s (digits %d) + %s%s.tb", s, s, InpSuffix, d, s, InpSuffix);
     }
   if(ArraySize(g_syms) == 0) { Print("[FEED] no symbols – stopping"); return; }

   for(int i = 0; i < ArraySize(g_syms) && !IsStopped(); i++) Sync(g_syms[i], digits[i], true);
   Print("[FEED] back-fill done, live polling");

   while(!IsStopped())
     {
      for(int i = 0; i < ArraySize(g_syms) && !IsStopped(); i++)
        {
         Sync(g_syms[i], digits[i], false);
         if(InpLiveTicks) PushTick(g_syms[i]);
        }
      Sleep(MathMax(1, InpPollSec) * 1000);
     }
   Print("[FEED] stopped");
  }
//+------------------------------------------------------------------+
