## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.44s)
OK   vision_archive (0.44s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.2B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 49 | -1.51 | -0.97 | 4.54 | 46.9 | -0.0573 | 0.84 |
| random_entry_control | 69 | -1.82 | -0.86 | 5.53 | 43.5 | -0.0239 | 0.88 |
| every_bar_control | 262 | +4.09 | +1.13 | 4.80 | 47.7 | +0.0316 | 1.08 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -315 − friction 1,197 = net -1,512 · E[R] -0.0573 · n=49

Entry funnel: 87 signals → 57 fills → 49 positions (fill rate 0.66)

Accounting errors: **0** (net == gross − costs holds on every trade)

> ⚠️ n=49 is far below the ~569 trades needed for 80% power at 0.10R. Treat every number above as descriptive, not as evidence.

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 49 | -1.51 | -0.97 | 4.54 | -0.0573 |
| 0.6 | 38 | -0.17 | -0.11 | 2.54 | -0.0040 |
| 0.75 | 15 ⚠️ | +1.22 | +2.01 | 0.87 | +0.1704 |
| 0.8 | 10 ⚠️ | +0.79 | +2.00 | 0.87 | +0.1713 |
| 0.85 | 6 ⚠️ | +0.89 | +3.87 | 0.24 | +0.3354 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +1.25 → out-of-sample +4.25 · overfit gap -3.00
deflated Sharpe: 0.748 (passes 95%: False) · PBO: 0.42 — elevated: a meaningful share of the ranking is selection noise

> ⚠️ **3 of 5 grid points have n < 30** (0.75, 0.8, 0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> filtered plateau pick unavailable: only 2 grid point(s) have n ≥ 30, and a plateau needs at least 3.

#### BTCUSDT — filter ablation

baseline: n=49 · E[R] -0.0573 · Sharpe -0.97

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 66 | +0.0722 | +0.1295 | +2.22 | harmful |
| volatility | 53 | -0.1259 | -0.0686 | -1.46 | keep |
| volume | 48 | -0.0501 | +0.0072 | +0.17 | review |
| structure | 48 | -0.0764 | -0.0191 | -0.47 | keep |
| momentum | 48 | -0.0501 | +0.0072 | +0.17 | review |
| extension | 51 | -0.0444 | +0.0129 | +0.25 | review |
| timing | 62 | -0.0463 | +0.0110 | +0.15 | review |
| quality | 48 | -0.0764 | -0.0191 | -0.47 | keep |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 49 | -1.51 | 4.54 | 46.9 | -0.0573 | -315 | 1,197 | -1,512 |
| **pooled** | **49** | — | — | — | **-0.0573** | **-315** | **1,197** | **-1,512** |

Signals 87 → fills 57 → positions 49 · accounting errors **0** · friction ÷ gross = -3.80

> ⚠️ pooled n = 49 is still below the ~569 trades needed for 80% power at 0.10R.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

