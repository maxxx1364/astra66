## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.52s)
OK   vision_archive (0.25s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.6B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 370 | -15.83 | -1.01 | 18.02 | 41.9 | -0.0664 | 0.80 |
| random_entry_control | 554 | -18.55 | -1.03 | 18.59 | 40.8 | -0.0556 | 0.82 |
| every_bar_control | 162 | -14.83 | -1.46 | 18.14 | 35.8 | -0.1364 | 0.62 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -7,117 − friction 8,716 = net -15,833 · E[R] -0.0664 · n=370

Entry funnel: 1118 signals → 704 fills → 370 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 370 | -15.83 | -1.01 | 18.02 | -0.0664 |
| 0.6 | 417 | -14.12 | -0.81 | 17.86 | -0.0495 |
| 0.75 | 179 | +3.62 | +0.32 | 5.63 | +0.0333 |
| 0.8 | 100 | +3.22 | +0.37 | 4.04 | +0.0409 |
| 0.85 | 32 | +2.60 | +0.58 | 1.82 | +0.1223 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.45 → out-of-sample -0.18 · overfit gap +0.63
deflated Sharpe: 0.220 (passes 95%: False) · PBO: 0.69 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### BTCUSDT — filter ablation

baseline: n=370 · E[R] -0.0664 · Sharpe -1.01

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 548 | -0.0435 | +0.0229 | +0.27 | harmful |
| volatility | 402 | -0.0733 | -0.0069 | -0.08 | keep |
| volume | 339 | -0.0710 | -0.0046 | -0.02 | review |
| structure | 359 | -0.0679 | -0.0015 | -0.01 | decoration |
| momentum | 383 | -0.0681 | -0.0017 | -0.05 | keep |
| extension | 377 | -0.0639 | +0.0025 | +0.03 | decoration |
| timing | 466 | -0.0528 | +0.0136 | +0.11 | review |
| quality | 340 | -0.0706 | -0.0042 | -0.02 | review |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### ETHUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 972.1M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 553 | -14.94 | -0.70 | 15.25 | 44.3 | -0.0419 | 0.88 |
| random_entry_control | 588 | -15.66 | -0.71 | 18.24 | 44.7 | -0.0402 | 0.88 |
| every_bar_control | 1040 | -11.71 | -0.35 | 18.21 | 45.4 | -0.0227 | 0.95 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -260 − friction 14,682 = net -14,942 · E[R] -0.0419 · n=553

Entry funnel: 999 signals → 630 fills → 553 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### ETHUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 553 | -14.94 | -0.70 | 15.25 | -0.0419 |
| 0.6 | 406 | -1.43 | -0.04 | 10.90 | -0.0043 |
| 0.75 | 185 | -3.39 | -0.25 | 7.76 | -0.0077 |
| 0.8 | 116 | -1.33 | -0.11 | 7.21 | -0.0072 |
| 0.85 | 50 | +4.18 | +0.63 | 3.61 | +0.1498 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.41 → out-of-sample +0.27 · overfit gap +0.14
deflated Sharpe: 0.356 (passes 95%: False) · PBO: 0.45 — elevated: a meaningful share of the ranking is selection noise

#### ETHUSDT — filter ablation

baseline: n=553 · E[R] -0.0419 · Sharpe -0.70

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 800 | -0.0058 | +0.0361 | +0.42 | harmful |
| volatility | 607 | -0.0146 | +0.0273 | +0.43 | harmful |
| volume | 557 | -0.0435 | -0.0016 | -0.01 | decoration |
| structure | 553 | -0.0335 | +0.0084 | +0.16 | review |
| momentum | 538 | -0.0284 | +0.0135 | +0.24 | review |
| extension | 565 | -0.0435 | -0.0016 | -0.03 | decoration |
| timing | 634 | -0.0284 | +0.0136 | +0.20 | review |
| quality | 557 | -0.0431 | -0.0012 | -0.01 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### SOLUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 452.8M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 435 | +6.84 | +0.37 | 6.59 | 51.3 | +0.0528 | 1.07 |
| random_entry_control | 452 | -16.88 | -0.85 | 18.34 | 44.9 | -0.0745 | 0.84 |
| every_bar_control | 419 | -16.93 | -0.98 | 18.11 | 45.1 | -0.1035 | 0.82 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +20,738 − friction 13,896 = net +6,842 · E[R] +0.0528 · n=435

Entry funnel: 831 signals → 496 fills → 435 positions (fill rate 0.60)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### SOLUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 435 | +6.84 | +0.37 | 6.59 | +0.0528 |
| 0.6 | 296 | +12.50 | +0.76 | 5.91 | +0.0976 |
| 0.75 | 118 | +4.04 | +0.43 | 3.26 | +0.0928 |
| 0.8 | 65 | +6.45 | +0.86 | 1.81 | +0.2221 |
| 0.85 | 25 ⚠️ | +6.99 | +1.70 | 1.07 | +0.5101 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +2.03 → out-of-sample +1.45 · overfit gap +0.58
deflated Sharpe: 0.959 (passes 95%: True) · PBO: 0.27 — elevated: a meaningful share of the ranking is selection noise

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.75`** (best single point `0.8`, agrees: False, spikes: [0.8])

#### SOLUSDT — filter ablation

baseline: n=435 · E[R] +0.0528 · Sharpe +0.37

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 670 | +0.0524 | -0.0004 | -0.07 | keep |
| volatility | 491 | +0.0526 | -0.0002 | -0.08 | keep |
| volume | 436 | +0.0502 | -0.0026 | -0.04 | decoration |
| structure | 429 | +0.0599 | +0.0071 | +0.10 | review |
| momentum | 415 | +0.0496 | -0.0032 | -0.06 | keep |
| extension | 442 | +0.0542 | +0.0014 | +0.04 | decoration |
| timing | 534 | +0.0550 | +0.0022 | -0.06 | keep |
| quality | 439 | +0.0510 | -0.0018 | -0.00 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### XRPUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 208.8M (measured) · tick 0.0001

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 530 | +5.70 | +0.30 | 14.33 | 47.7 | +0.0371 | 1.06 |
| random_entry_control | 476 | -18.21 | -0.96 | 18.48 | 42.9 | -0.0817 | 0.83 |
| every_bar_control | 275 | -17.44 | -1.17 | 18.44 | 42.9 | -0.1037 | 0.73 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +23,039 − friction 17,339 = net +5,700 · E[R] +0.0371 · n=530

Entry funnel: 939 signals → 592 fills → 530 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### XRPUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 530 | +5.70 | +0.30 | 14.33 | +0.0371 |
| 0.6 | 367 | +16.56 | +0.90 | 5.68 | +0.0846 |
| 0.75 | 122 | +9.76 | +0.88 | 5.33 | +0.1558 |
| 0.8 | 51 | +0.54 | +0.09 | 5.35 | +0.0880 |
| 0.85 | 17 ⚠️ | +1.17 | +0.37 | 1.60 | +0.1964 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +1.00 → out-of-sample +0.49 · overfit gap +0.50
deflated Sharpe: 0.649 (passes 95%: False) · PBO: 0.61 — high: the configuration search was fitting noise — discard the best-in-sample pick

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.6`** (best single point `0.6`, agrees: True, spikes: [])

#### XRPUSDT — filter ablation

baseline: n=530 · E[R] +0.0371 · Sharpe +0.30

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 757 | +0.0086 | -0.0285 | -0.41 | keep |
| volatility | 566 | +0.0447 | +0.0076 | +0.06 | review |
| volume | 538 | +0.0368 | -0.0002 | +0.02 | decoration |
| structure | 525 | +0.0259 | -0.0111 | -0.16 | keep |
| momentum | 501 | +0.0296 | -0.0074 | -0.08 | keep |
| extension | 540 | +0.0409 | +0.0038 | +0.03 | decoration |
| timing | 624 | +0.0656 | +0.0286 | +0.44 | harmful |
| quality | 540 | +0.0355 | -0.0016 | +0.01 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 370 | -15.83 | 18.02 | 41.9 | -0.0664 | -7,117 | 8,716 | -15,833 |
| ETHUSDT | 553 | -14.94 | 15.25 | 44.3 | -0.0419 | -260 | 14,682 | -14,942 |
| SOLUSDT | 435 | +6.84 | 6.59 | 51.3 | +0.0528 | +20,738 | 13,896 | +6,842 |
| XRPUSDT | 530 | +5.70 | 14.33 | 47.7 | +0.0371 | +23,039 | 17,339 | +5,700 |
| **pooled** | **1888** | — | — | — | **-0.0027** | **+36,399** | **54,632** | **-18,233** |

Signals 3887 → fills 2422 → positions 1888 · accounting errors **0** · friction ÷ gross = 1.50

> ✅ **pooled n = 1888 ≥ 569** — the study now has 80% power to detect a 0.10R per-trade edge, so the pooled E[R] can be read as evidence and not only as description. The individual symbols still cannot.

> positive E[R] in 2 of 4 symbols (SOLUSDT, XRPUSDT). An edge that appears in only one symbol is a symbol-specific story, not an edge.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

