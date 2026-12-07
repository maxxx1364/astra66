## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.46s)
OK   vision_archive (0.16s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.6B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 378 | -15.14 | -0.95 | 18.08 | 42.1 | -0.0607 | 0.81 |
| random_entry_control | 613 | -15.21 | -0.75 | 18.61 | 42.6 | -0.0423 | 0.87 |
| every_bar_control | 143 | -17.87 | -1.93 | 18.18 | 34.3 | -0.2018 | 0.50 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -6,104 − friction 9,039 = net -15,143 · E[R] -0.0607 · n=378

Entry funnel: 1103 signals → 693 fills → 378 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 378 | -15.14 | -0.95 | 18.08 | -0.0607 |
| 0.6 | 406 | -13.23 | -0.78 | 17.57 | -0.0478 |
| 0.75 | 176 | +4.38 | +0.39 | 5.16 | +0.0404 |
| 0.8 | 97 | +4.72 | +0.54 | 3.71 | +0.0781 |
| 0.85 | 33 | +2.82 | +0.61 | 2.08 | +0.1363 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.56 → out-of-sample +0.15 · overfit gap +0.41
deflated Sharpe: 0.344 (passes 95%: False) · PBO: 0.72 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### BTCUSDT — filter ablation

baseline: n=378 · E[R] -0.0607 · Sharpe -0.95

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 539 | -0.0429 | +0.0179 | +0.24 | review |
| volatility | 397 | -0.0634 | -0.0027 | +0.01 | review |
| volume | 361 | -0.0660 | -0.0053 | -0.06 | keep |
| structure | 382 | -0.0607 | +0.0000 | -0.01 | decoration |
| momentum | 380 | -0.0604 | +0.0004 | -0.01 | decoration |
| extension | 375 | -0.0629 | -0.0022 | -0.01 | decoration |
| timing | 449 | -0.0589 | +0.0019 | +0.00 | review |
| quality | 356 | -0.0654 | -0.0046 | -0.04 | review |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### ETHUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 972.1M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 536 | -10.39 | -0.47 | 17.38 | 45.1 | -0.0309 | 0.92 |
| random_entry_control | 611 | -13.58 | -0.59 | 18.25 | 43.4 | -0.0366 | 0.90 |
| every_bar_control | 1017 | -13.76 | -0.44 | 18.08 | 45.1 | -0.0272 | 0.94 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross +4,679 − friction 15,066 = net -10,388 · E[R] -0.0309 · n=536

Entry funnel: 970 signals → 608 fills → 536 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### ETHUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 536 | -10.39 | -0.47 | 17.38 | -0.0309 |
| 0.6 | 393 | +1.24 | +0.10 | 11.18 | +0.0046 |
| 0.75 | 188 | -1.88 | -0.12 | 6.65 | +0.0003 |
| 0.8 | 115 | -1.61 | -0.14 | 7.47 | -0.0129 |
| 0.85 | 48 | +3.56 | +0.55 | 3.46 | +0.1223 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.70 → out-of-sample +0.01 · overfit gap +0.69
deflated Sharpe: 0.368 (passes 95%: False) · PBO: 0.59 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### ETHUSDT — filter ablation

baseline: n=536 · E[R] -0.0309 · Sharpe -0.47

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 790 | +0.0060 | +0.0369 | +0.45 | harmful |
| volatility | 586 | -0.0106 | +0.0203 | +0.30 | harmful |
| volume | 535 | -0.0445 | -0.0136 | -0.24 | keep |
| structure | 529 | -0.0368 | -0.0059 | -0.10 | keep |
| momentum | 524 | -0.0296 | +0.0013 | +0.05 | review |
| extension | 549 | -0.0296 | +0.0013 | +0.03 | decoration |
| timing | 620 | -0.0250 | +0.0059 | +0.06 | review |
| quality | 528 | -0.0476 | -0.0167 | -0.28 | keep |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### SOLUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 452.7M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 425 | +7.77 | +0.41 | 7.44 | 51.5 | +0.0590 | 1.08 |
| random_entry_control | 347 | -16.97 | -1.02 | 18.08 | 41.8 | -0.0883 | 0.80 |
| every_bar_control | 393 | -18.06 | -1.09 | 18.06 | 44.3 | -0.1204 | 0.80 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +21,340 − friction 13,571 = net +7,769 · E[R] +0.0590 · n=425

Entry funnel: 807 signals → 483 fills → 425 positions (fill rate 0.60)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### SOLUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 425 | +7.77 | +0.41 | 7.44 | +0.0590 |
| 0.6 | 295 | +14.84 | +0.88 | 5.24 | +0.1163 |
| 0.75 | 118 | +4.38 | +0.46 | 4.05 | +0.1113 |
| 0.8 | 68 | +7.10 | +0.92 | 1.81 | +0.2420 |
| 0.85 | 27 ⚠️ | +8.30 | +1.89 | 1.08 | +0.5702 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +2.51 → out-of-sample +1.44 · overfit gap +1.06
deflated Sharpe: 0.904 (passes 95%: False) · PBO: 0.14 — low: in-sample selection mostly carries out-of-sample

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.75`** (best single point `0.8`, agrees: False, spikes: [0.6, 0.8])

#### SOLUSDT — filter ablation

baseline: n=425 · E[R] +0.0590 · Sharpe +0.41

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 651 | +0.0637 | +0.0047 | -0.09 | keep |
| volatility | 485 | +0.0650 | +0.0060 | +0.02 | review |
| volume | 426 | +0.0530 | -0.0060 | -0.08 | keep |
| structure | 421 | +0.0628 | +0.0038 | +0.05 | decoration |
| momentum | 411 | +0.0492 | -0.0098 | -0.16 | keep |
| extension | 432 | +0.0603 | +0.0013 | +0.04 | decoration |
| timing | 519 | +0.0458 | -0.0132 | -0.23 | keep |
| quality | 429 | +0.0538 | -0.0052 | -0.05 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### XRPUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 208.6M (measured) · tick 0.0001

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 523 | +9.28 | +0.46 | 12.21 | 49.1 | +0.0488 | 1.09 |
| random_entry_control | 172 | -18.26 | -1.70 | 18.26 | 34.3 | -0.1967 | 0.59 |
| every_bar_control | 248 | -15.50 | -1.08 | 18.06 | 42.3 | -0.0923 | 0.74 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +26,781 − friction 17,496 = net +9,285 · E[R] +0.0488 · n=523

Entry funnel: 925 signals → 582 fills → 523 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### XRPUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 523 | +9.28 | +0.46 | 12.21 | +0.0488 |
| 0.6 | 360 | +20.09 | +1.08 | 4.56 | +0.1050 |
| 0.75 | 120 | +12.31 | +1.09 | 5.09 | +0.1916 |
| 0.8 | 51 | -0.13 | -0.01 | 5.49 | +0.0443 |
| 0.85 | 16 ⚠️ | +1.57 | +0.50 | 1.58 | +0.2775 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +1.08 → out-of-sample +0.50 · overfit gap +0.58
deflated Sharpe: 0.536 (passes 95%: False) · PBO: 0.39 — elevated: a meaningful share of the ranking is selection noise

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.6`** (best single point `0.75`, agrees: False, spikes: [0.75])

#### XRPUSDT — filter ablation

baseline: n=523 · E[R] +0.0488 · Sharpe +0.46

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 753 | +0.0179 | -0.0308 | -0.46 | keep |
| volatility | 563 | +0.0704 | +0.0216 | +0.24 | harmful |
| volume | 531 | +0.0502 | +0.0015 | +0.03 | decoration |
| structure | 517 | +0.0405 | -0.0083 | -0.14 | keep |
| momentum | 493 | +0.0489 | +0.0001 | +0.01 | review |
| extension | 534 | +0.0506 | +0.0019 | +0.00 | decoration |
| timing | 624 | +0.0697 | +0.0210 | +0.36 | harmful |
| quality | 533 | +0.0488 | +0.0000 | +0.02 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 378 | -15.14 | 18.08 | 42.1 | -0.0607 | -6,104 | 9,039 | -15,143 |
| ETHUSDT | 536 | -10.39 | 17.38 | 45.1 | -0.0309 | +4,679 | 15,066 | -10,388 |
| SOLUSDT | 425 | +7.77 | 7.44 | 51.5 | +0.0590 | +21,340 | 13,571 | +7,769 |
| XRPUSDT | 523 | +9.28 | 12.21 | 49.1 | +0.0488 | +26,781 | 17,496 | +9,285 |
| **pooled** | **1862** | — | — | — | **+0.0059** | **+46,695** | **55,171** | **-8,477** |

Signals 3805 → fills 2366 → positions 1862 · accounting errors **0** · friction ÷ gross = 1.18

> ✅ **pooled n = 1862 ≥ 569** — the study now has 80% power to detect a 0.10R per-trade edge, so the pooled E[R] can be read as evidence and not only as description. The individual symbols still cannot.

> positive E[R] in 2 of 4 symbols (SOLUSDT, XRPUSDT). An edge that appears in only one symbol is a symbol-specific story, not an edge.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

