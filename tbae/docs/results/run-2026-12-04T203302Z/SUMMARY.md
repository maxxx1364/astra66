## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.44s)
OK   vision_archive (0.19s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.2B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 52 | -3.24 | -2.31 | 5.77 | 42.3 | -0.0898 | 0.60 |
| random_entry_control | 71 | -3.64 | -2.13 | 6.76 | 38.0 | -0.0426 | 0.75 |
| every_bar_control | 256 | -0.90 | -0.17 | 9.58 | 45.3 | -0.0059 | 0.98 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -2,075 − friction 1,167 = net -3,242 · E[R] -0.0898 · n=52

Entry funnel: 96 signals → 63 fills → 52 positions (fill rate 0.66)

Accounting errors: **0** (net == gross − costs holds on every trade)

> ⚠️ n=52 is far below the ~569 trades needed for 80% power at 0.10R. Treat every number above as descriptive, not as evidence.

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 52 | -3.24 | -2.31 | 5.77 | -0.0898 |
| 0.6 | 40 | -1.31 | -1.03 | 4.32 | -0.0377 |
| 0.75 | 15 ⚠️ | -0.33 | -0.59 | 0.89 | -0.0571 |
| 0.8 | 11 ⚠️ | +0.34 | +0.84 | 0.79 | +0.0435 |
| 0.85 | 7 ⚠️ | +0.47 | +1.74 | 0.47 | +0.1324 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe -0.31 → out-of-sample -1.28 · overfit gap +0.97
deflated Sharpe: 0.050 (passes 95%: False) · PBO: 0.28 — elevated: a meaningful share of the ranking is selection noise

> ⚠️ **3 of 5 grid points have n < 30** (0.75, 0.8, 0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> filtered plateau pick unavailable: only 2 grid point(s) have n ≥ 30, and a plateau needs at least 3.

#### BTCUSDT — filter ablation

baseline: n=52 · E[R] -0.0898 · Sharpe -2.31

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 71 | -0.0543 | +0.0356 | +0.82 | harmful |
| volatility | 55 | -0.1384 | -0.0485 | -1.11 | keep |
| volume | 52 | -0.0898 | +0.0000 | +0.00 | decoration |
| structure | 52 | -0.0898 | +0.0000 | +0.00 | decoration |
| momentum | 52 | -0.0898 | +0.0000 | +0.00 | decoration |
| extension | 54 | -0.0752 | +0.0146 | +0.35 | review |
| timing | 59 | -0.1301 | -0.0403 | -0.91 | keep |
| quality | 52 | -0.0898 | +0.0000 | +0.00 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 52 | -3.24 | 5.77 | 42.3 | -0.0898 | -2,075 | 1,167 | -3,242 |
| **pooled** | **52** | — | — | — | **-0.0898** | **-2,075** | **1,167** | **-3,242** |

Signals 96 → fills 63 → positions 52 · accounting errors **0** · friction ÷ gross = -0.56

> ⚠️ pooled n = 52 is still below the ~569 trades needed for 80% power at 0.10R.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

