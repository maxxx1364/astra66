## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.44s)
OK   vision_archive (0.58s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.6B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 362 | -16.64 | -1.09 | 18.42 | 41.4 | -0.0713 | 0.78 |
| random_entry_control | 343 | -17.07 | -1.15 | 18.18 | 41.1 | -0.0791 | 0.76 |
| every_bar_control | 179 | -17.37 | -1.60 | 18.22 | 39.7 | -0.1525 | 0.59 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -8,008 − friction 8,633 = net -16,641 · E[R] -0.0713 · n=362

Entry funnel: 1100 signals → 698 fills → 362 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 362 | -16.64 | -1.09 | 18.42 | -0.0713 |
| 0.6 | 405 | -13.41 | -0.79 | 16.10 | -0.0501 |
| 0.75 | 168 | +5.65 | +0.50 | 5.14 | +0.0492 |
| 0.8 | 95 | +5.94 | +0.68 | 3.29 | +0.0959 |
| 0.85 | 34 | +2.84 | +0.60 | 1.70 | +0.1175 |

plateau pick: `0.8` (agrees with the best single point: True)
walk-forward: in-sample Sharpe +0.41 → out-of-sample +0.32 · overfit gap +0.09
deflated Sharpe: 0.388 (passes 95%: False) · PBO: 0.70 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### BTCUSDT — filter ablation

baseline: n=362 · E[R] -0.0713 · Sharpe -1.09

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 569 | -0.0404 | +0.0309 | +0.38 | harmful |
| volatility | 376 | -0.0756 | -0.0043 | +0.02 | decoration |
| volume | 357 | -0.0743 | -0.0030 | -0.04 | decoration |
| structure | 387 | -0.0648 | +0.0065 | +0.04 | review |
| momentum | 375 | -0.0697 | +0.0016 | +0.00 | decoration |
| extension | 367 | -0.0708 | +0.0005 | +0.02 | decoration |
| timing | 445 | -0.0600 | +0.0113 | +0.11 | review |
| quality | 350 | -0.0734 | -0.0020 | -0.01 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### ETHUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 971.9M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 526 | -7.59 | -0.33 | 15.64 | 45.2 | -0.0262 | 0.94 |
| random_entry_control | 188 | -18.38 | -1.59 | 18.38 | 38.8 | -0.1650 | 0.60 |
| every_bar_control | 1047 | -14.59 | -0.46 | 18.47 | 44.5 | -0.0274 | 0.94 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +7,474 − friction 15,065 = net -7,591 · E[R] -0.0262 · n=526

Entry funnel: 958 signals → 598 fills → 526 positions (fill rate 0.62)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### ETHUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 526 | -7.59 | -0.33 | 15.64 | -0.0262 |
| 0.6 | 384 | +4.91 | +0.29 | 9.87 | +0.0176 |
| 0.75 | 179 | +1.08 | +0.11 | 5.69 | +0.0230 |
| 0.8 | 113 | +2.60 | +0.27 | 5.38 | +0.0437 |
| 0.85 | 48 | +4.36 | +0.67 | 3.04 | +0.1527 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.91 → out-of-sample +0.26 · overfit gap +0.64
deflated Sharpe: 0.351 (passes 95%: False) · PBO: 0.78 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### ETHUSDT — filter ablation

baseline: n=526 · E[R] -0.0262 · Sharpe -0.33

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 777 | +0.0190 | +0.0452 | +0.67 | harmful |
| volatility | 580 | -0.0016 | +0.0246 | +0.35 | harmful |
| volume | 533 | -0.0322 | -0.0060 | -0.12 | keep |
| structure | 533 | -0.0261 | +0.0001 | -0.01 | decoration |
| momentum | 515 | -0.0195 | +0.0067 | +0.11 | review |
| extension | 539 | -0.0251 | +0.0011 | +0.02 | decoration |
| timing | 607 | -0.0272 | -0.0010 | -0.09 | keep |
| quality | 536 | -0.0360 | -0.0098 | -0.17 | keep |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### SOLUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 446.9M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 405 | +3.29 | +0.20 | 6.64 | 51.4 | +0.0380 | 1.04 |
| random_entry_control | 532 | -17.14 | -0.82 | 18.66 | 43.6 | -0.0756 | 0.86 |
| every_bar_control | 353 | -17.43 | -1.10 | 18.12 | 44.2 | -0.1299 | 0.78 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +15,750 − friction 12,464 = net +3,286 · E[R] +0.0380 · n=405

Entry funnel: 758 signals → 454 fills → 405 positions (fill rate 0.60)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### SOLUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 405 | +3.29 | +0.20 | 6.64 | +0.0380 |
| 0.6 | 280 | +8.07 | +0.52 | 5.77 | +0.0699 |
| 0.75 | 115 | +4.79 | +0.50 | 4.06 | +0.1207 |
| 0.8 | 63 | +7.37 | +0.99 | 1.71 | +0.2696 |
| 0.85 | 26 ⚠️ | +8.11 | +1.92 | 0.71 | +0.5703 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +2.33 → out-of-sample +1.73 · overfit gap +0.60
deflated Sharpe: 0.992 (passes 95%: True) · PBO: 0.03 — low: in-sample selection mostly carries out-of-sample

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.75`** (best single point `0.8`, agrees: False, spikes: [])

#### SOLUSDT — filter ablation

baseline: n=405 · E[R] +0.0380 · Sharpe +0.20

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 629 | +0.0517 | +0.0137 | +0.06 | review |
| volatility | 461 | +0.0445 | +0.0065 | +0.00 | review |
| volume | 407 | +0.0373 | -0.0007 | -0.00 | decoration |
| structure | 403 | +0.0529 | +0.0149 | +0.16 | review |
| momentum | 390 | +0.0381 | +0.0001 | -0.04 | decoration |
| extension | 412 | +0.0439 | +0.0059 | +0.11 | review |
| timing | 501 | +0.0349 | -0.0031 | -0.10 | keep |
| quality | 412 | +0.0406 | +0.0026 | +0.04 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### XRPUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 206.5M (measured) · tick 0.0001

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 520 | +7.30 | +0.37 | 13.40 | 48.8 | +0.0399 | 1.07 |
| random_entry_control | 205 | -18.12 | -1.57 | 18.12 | 36.6 | -0.1620 | 0.62 |
| every_bar_control | 227 | -18.15 | -1.35 | 18.38 | 39.2 | -0.1330 | 0.67 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +24,833 − friction 17,537 = net +7,296 · E[R] +0.0399 · n=520

Entry funnel: 923 signals → 579 fills → 520 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### XRPUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 520 | +7.30 | +0.37 | 13.40 | +0.0399 |
| 0.6 | 358 | +17.90 | +0.97 | 5.63 | +0.0941 |
| 0.75 | 122 | +13.08 | +1.14 | 5.33 | +0.2010 |
| 0.8 | 52 | +3.38 | +0.48 | 2.96 | +0.1460 |
| 0.85 | 18 ⚠️ | +1.08 | +0.36 | 1.62 | +0.1719 |

plateau pick: `0.6` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +1.12 → out-of-sample +0.69 · overfit gap +0.43
deflated Sharpe: 0.701 (passes 95%: False) · PBO: 0.41 — elevated: a meaningful share of the ranking is selection noise

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.6`** (best single point `0.75`, agrees: False, spikes: [])

#### XRPUSDT — filter ablation

baseline: n=520 · E[R] +0.0399 · Sharpe +0.37

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 748 | +0.0180 | -0.0219 | -0.39 | keep |
| volatility | 566 | +0.0585 | +0.0187 | +0.19 | review |
| volume | 529 | +0.0401 | +0.0002 | +0.01 | decoration |
| structure | 516 | +0.0291 | -0.0108 | -0.18 | keep |
| momentum | 494 | +0.0400 | +0.0001 | -0.01 | decoration |
| extension | 531 | +0.0417 | +0.0018 | +0.02 | decoration |
| timing | 624 | +0.0706 | +0.0308 | +0.46 | harmful |
| quality | 531 | +0.0387 | -0.0012 | +0.00 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 362 | -16.64 | 18.42 | 41.4 | -0.0713 | -8,008 | 8,633 | -16,641 |
| ETHUSDT | 526 | -7.59 | 15.64 | 45.2 | -0.0262 | +7,474 | 15,065 | -7,591 |
| SOLUSDT | 405 | +3.29 | 6.64 | 51.4 | +0.0380 | +15,750 | 12,464 | +3,286 |
| XRPUSDT | 520 | +7.30 | 13.40 | 48.8 | +0.0399 | +24,833 | 17,537 | +7,296 |
| **pooled** | **1813** | — | — | — | **-0.0019** | **+40,049** | **53,699** | **-13,650** |

Signals 3739 → fills 2329 → positions 1813 · accounting errors **0** · friction ÷ gross = 1.34

> ✅ **pooled n = 1813 ≥ 569** — the study now has 80% power to detect a 0.10R per-trade edge, so the pooled E[R] can be read as evidence and not only as description. The individual symbols still cannot.

> positive E[R] in 2 of 4 symbols (SOLUSDT, XRPUSDT). An edge that appears in only one symbol is a symbol-specific story, not an edge.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

