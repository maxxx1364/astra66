## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.60s)
OK   vision_archive (0.39s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.2B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 53 | -3.93 | -2.80 | 6.28 | 41.5 | -0.1103 | 0.56 |
| random_entry_control | 75 | -2.69 | -1.51 | 4.81 | 42.7 | -0.0353 | 0.81 |
| every_bar_control | 256 | -4.19 | -1.12 | 10.56 | 44.9 | -0.0263 | 0.91 |

**verdict:** `entry_selection_is_negative`

Decomposition (cash): gross -2,733 − friction 1,199 = net -3,932 · E[R] -0.1103 · n=53

Entry funnel: 94 signals → 63 fills → 53 positions (fill rate 0.67)

Accounting errors: **0** (net == gross − costs holds on every trade)

> ⚠️ n=53 is far below the ~569 trades needed for 80% power at 0.10R. Treat every number above as descriptive, not as evidence.

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 53 | -3.93 | -2.80 | 6.28 | -0.1103 |
| 0.6 | 39 | -1.57 | -1.23 | 4.00 | -0.0495 |
| 0.75 | 15 ⚠️ | -0.33 | -0.59 | 0.89 | -0.0571 |
| 0.8 | 11 ⚠️ | +0.34 | +0.84 | 0.79 | +0.0435 |
| 0.85 | 7 ⚠️ | +0.47 | +1.73 | 0.47 | +0.1324 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe -0.34 → out-of-sample -2.04 · overfit gap +1.70
deflated Sharpe: 0.029 (passes 95%: False) · PBO: 0.20 — elevated: a meaningful share of the ranking is selection noise

> ⚠️ **3 of 5 grid points have n < 30** (0.75, 0.8, 0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> filtered plateau pick unavailable: only 2 grid point(s) have n ≥ 30, and a plateau needs at least 3.

#### BTCUSDT — filter ablation

baseline: n=53 · E[R] -0.1103 · Sharpe -2.80

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 72 | -0.0543 | +0.0560 | +1.13 | harmful |
| volatility | 55 | -0.1404 | -0.0301 | -0.79 | keep |
| volume | 53 | -0.1103 | +0.0000 | +0.00 | decoration |
| structure | 53 | -0.1103 | +0.0000 | +0.00 | decoration |
| momentum | 53 | -0.0862 | +0.0241 | +0.47 | harmful |
| extension | 55 | -0.0952 | +0.0151 | +0.35 | review |
| timing | 59 | -0.1183 | -0.0079 | -0.25 | keep |
| quality | 53 | -0.1103 | +0.0000 | +0.00 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 53 | -3.93 | 6.28 | 41.5 | -0.1103 | -2,733 | 1,199 | -3,932 |
| **pooled** | **53** | — | — | — | **-0.1103** | **-2,733** | **1,199** | **-3,932** |

Signals 94 → fills 63 → positions 53 · accounting errors **0** · friction ÷ gross = -0.44

> ⚠️ pooled n = 53 is still below the ~569 trades needed for 80% power at 0.10R.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

