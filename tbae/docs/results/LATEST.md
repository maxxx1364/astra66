## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.64s)
OK   vision_archive (0.27s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.2B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 50 | -2.48 | -1.65 | 4.43 | 46.0 | -0.0950 | 0.75 |
| random_entry_control | 72 | -1.10 | -0.53 | 3.23 | 43.1 | -0.0600 | 0.92 |
| every_bar_control | 264 | +4.51 | +1.22 | 6.82 | 48.5 | +0.0354 | 1.09 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -1,284 − friction 1,199 = net -2,483 · E[R] -0.0950 · n=50

Entry funnel: 90 signals → 58 fills → 50 positions (fill rate 0.64)

Accounting errors: **0** (net == gross − costs holds on every trade)

> ⚠️ n=50 is far below the ~569 trades needed for 80% power at 0.10R. Treat every number above as descriptive, not as evidence.

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 50 | -2.48 | -1.65 | 4.43 | -0.0950 |
| 0.6 | 37 | -0.81 | -0.62 | 2.20 | -0.0304 |
| 0.75 | 19 ⚠️ | -0.20 | -0.24 | 1.25 | -0.0073 |
| 0.8 | 9 ⚠️ | +0.36 | +1.02 | 0.87 | +0.0533 |
| 0.85 | 6 ⚠️ | +0.89 | +3.86 | 0.24 | +0.3354 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +1.51 → out-of-sample +4.23 · overfit gap -2.72
deflated Sharpe: 0.787 (passes 95%: False) · PBO: 0.08 — low: in-sample selection mostly carries out-of-sample

> ⚠️ **3 of 5 grid points have n < 30** (0.75, 0.8, 0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> filtered plateau pick unavailable: only 2 grid point(s) have n ≥ 30, and a plateau needs at least 3.

#### BTCUSDT — filter ablation

baseline: n=50 · E[R] -0.0950 · Sharpe -1.65

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 67 | +0.0442 | +0.1392 | +2.18 | harmful |
| volatility | 54 | -0.1537 | -0.0587 | -1.27 | keep |
| volume | 50 | -0.0950 | +0.0000 | +0.00 | decoration |
| structure | 50 | -0.0950 | +0.0000 | +0.00 | decoration |
| momentum | 50 | -0.0950 | +0.0000 | +0.00 | decoration |
| extension | 52 | -0.0809 | +0.0141 | +0.24 | review |
| timing | 62 | -0.0513 | +0.0437 | +0.65 | harmful |
| quality | 50 | -0.0950 | +0.0000 | +0.00 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 50 | -2.48 | 4.43 | 46.0 | -0.0950 | -1,284 | 1,199 | -2,483 |
| **pooled** | **50** | — | — | — | **-0.0950** | **-1,284** | **1,199** | **-2,483** |

Signals 90 → fills 58 → positions 50 · accounting errors **0** · friction ÷ gross = -0.93

> ⚠️ pooled n = 50 is still below the ~569 trades needed for 80% power at 0.10R.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

