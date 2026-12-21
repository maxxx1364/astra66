## Real-data research

### Exchange reachability from this runner
```
FAIL rest: HTTPError: HTTP Error 451: 
OK   rest_mirror (0.43s)
OK   vision_archive (0.20s)
```

> ### ✅ Real-data study completed

### BTCUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 1.6B (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 350 | -15.60 | -1.02 | 18.51 | 41.4 | -0.0669 | 0.79 |
| random_entry_control | 395 | -17.87 | -1.11 | 18.19 | 42.0 | -0.0664 | 0.76 |
| every_bar_control | 160 | -17.89 | -1.74 | 18.51 | 40.6 | -0.1762 | 0.54 |

**verdict:** `exit_logic_dominates_entry_is_decoration`

Decomposition (cash): gross -7,134 − friction 8,466 = net -15,600 · E[R] -0.0669 · n=350

Entry funnel: 1081 signals → 683 fills → 350 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### BTCUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 350 | -15.60 | -1.02 | 18.51 | -0.0669 |
| 0.6 | 401 | -11.39 | -0.66 | 15.38 | -0.0398 |
| 0.75 | 167 | +8.86 | +0.76 | 5.15 | +0.0799 |
| 0.8 | 93 | +8.52 | +0.98 | 3.32 | +0.1448 |
| 0.85 | 33 | +3.85 | +0.83 | 1.44 | +0.1811 |

plateau pick: `0.8` (agrees with the best single point: True)
walk-forward: in-sample Sharpe +0.91 → out-of-sample +0.44 · overfit gap +0.47
deflated Sharpe: 0.511 (passes 95%: False) · PBO: 0.66 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### BTCUSDT — filter ablation

baseline: n=350 · E[R] -0.0669 · Sharpe -1.02

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 519 | -0.0330 | +0.0339 | +0.42 | harmful |
| volatility | 379 | -0.0710 | -0.0041 | +0.01 | review |
| volume | 349 | -0.0668 | +0.0001 | -0.00 | decoration |
| structure | 392 | -0.0565 | +0.0104 | +0.09 | review |
| momentum | 384 | -0.0592 | +0.0077 | +0.06 | review |
| extension | 344 | -0.0685 | -0.0016 | +0.04 | decoration |
| timing | 421 | -0.0574 | +0.0095 | +0.10 | review |
| quality | 354 | -0.0658 | +0.0011 | -0.01 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### ETHUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 968.4M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 523 | -5.60 | -0.23 | 17.37 | 46.1 | -0.0166 | 0.96 |
| random_entry_control | 171 | -16.49 | -1.48 | 18.05 | 38.6 | -0.1373 | 0.61 |
| every_bar_control | 1024 | -15.98 | -0.52 | 18.25 | 44.4 | -0.0297 | 0.93 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +9,809 − friction 15,405 = net -5,596 · E[R] -0.0166 · n=523

Entry funnel: 942 signals → 592 fills → 523 positions (fill rate 0.63)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### ETHUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 523 | -5.60 | -0.23 | 17.37 | -0.0166 |
| 0.6 | 379 | +2.09 | +0.14 | 10.76 | +0.0063 |
| 0.75 | 179 | +1.45 | +0.13 | 5.67 | +0.0262 |
| 0.8 | 111 | +3.72 | +0.37 | 5.25 | +0.0665 |
| 0.85 | 45 | +4.32 | +0.69 | 2.81 | +0.1596 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.86 → out-of-sample -0.01 · overfit gap +0.87
deflated Sharpe: 0.320 (passes 95%: False) · PBO: 0.66 — high: the configuration search was fitting noise — discard the best-in-sample pick

#### ETHUSDT — filter ablation

baseline: n=523 · E[R] -0.0166 · Sharpe -0.23

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 765 | +0.0120 | +0.0286 | +0.42 | harmful |
| volatility | 571 | +0.0059 | +0.0225 | +0.33 | harmful |
| volume | 528 | -0.0202 | -0.0036 | -0.08 | keep |
| structure | 507 | -0.0275 | -0.0109 | -0.20 | keep |
| momentum | 499 | -0.0185 | -0.0020 | -0.03 | decoration |
| extension | 534 | -0.0183 | -0.0017 | -0.03 | decoration |
| timing | 521 | -0.0210 | -0.0044 | -0.04 | decoration |
| quality | 524 | -0.0349 | -0.0183 | -0.32 | keep |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### SOLUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 444.0M (measured) · tick 0.01

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 392 | +6.04 | +0.34 | 6.66 | 51.8 | +0.0478 | 1.07 |
| random_entry_control | 104 | -18.25 | -2.13 | 18.25 | 32.7 | -0.3357 | 0.40 |
| every_bar_control | 307 | -14.59 | -0.93 | 18.06 | 45.0 | -0.1119 | 0.80 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +18,379 − friction 12,339 = net +6,040 · E[R] +0.0478 · n=392

Entry funnel: 737 signals → 444 fills → 392 positions (fill rate 0.60)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### SOLUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 392 | +6.04 | +0.34 | 6.66 | +0.0478 |
| 0.6 | 275 | +8.59 | +0.55 | 5.24 | +0.0703 |
| 0.75 | 114 | +4.03 | +0.43 | 4.06 | +0.1033 |
| 0.8 | 64 | +6.57 | +0.91 | 1.77 | +0.2337 |
| 0.85 | 27 ⚠️ | +7.63 | +1.80 | 1.08 | +0.5092 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +2.23 → out-of-sample +1.56 · overfit gap +0.68
deflated Sharpe: 0.976 (passes 95%: True) · PBO: 0.11 — low: in-sample selection mostly carries out-of-sample

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.75`** (best single point `0.8`, agrees: False, spikes: [0.8])

#### SOLUSDT — filter ablation

baseline: n=392 · E[R] +0.0478 · Sharpe +0.34

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 612 | +0.0369 | -0.0109 | -0.23 | keep |
| volatility | 451 | +0.0500 | +0.0023 | -0.05 | review |
| volume | 394 | +0.0409 | -0.0068 | -0.08 | keep |
| structure | 390 | +0.0471 | -0.0007 | -0.02 | decoration |
| momentum | 380 | +0.0425 | -0.0053 | -0.11 | keep |
| extension | 399 | +0.0537 | +0.0059 | +0.11 | review |
| timing | 490 | +0.0377 | -0.0101 | -0.20 | keep |
| quality | 398 | +0.0397 | -0.0081 | -0.07 | keep |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### XRPUSDT

Costs: fee +2.0000/+1.0000 bp (taker/maker) · slippage +2.0000 bp · ADV 202.6M (measured) · tick 0.0001

| configuration | trades | return% | Sharpe | maxDD% | win% | E[R] | PF |
|---|---:|---:|---:|---:|---:|---:|---:|
| strategy | 508 | +9.85 | +0.49 | 10.61 | 48.8 | +0.0445 | 1.10 |
| random_entry_control | 132 | -17.34 | -1.93 | 18.27 | 32.6 | -0.2007 | 0.46 |
| every_bar_control | 282 | -15.53 | -1.05 | 18.17 | 42.2 | -0.0898 | 0.76 |

**verdict:** `entry_selection_has_edge`

Decomposition (cash): gross +27,390 − friction 17,535 = net +9,855 · E[R] +0.0445 · n=508

Entry funnel: 900 signals → 562 fills → 508 positions (fill rate 0.62)

Accounting errors: **0** (net == gross − costs holds on every trade)

#### XRPUSDT — confirmation-threshold sweep

| min_edge_score | trades | return% | Sharpe | maxDD% | E[R] |
|---:|---:|---:|---:|---:|---:|
| 0.45 | 508 | +9.85 | +0.49 | 10.61 | +0.0445 |
| 0.6 | 351 | +16.96 | +0.94 | 4.96 | +0.0924 |
| 0.75 | 119 | +10.88 | +1.00 | 5.34 | +0.1803 |
| 0.8 | 51 | +1.48 | +0.22 | 3.96 | +0.1119 |
| 0.85 | 16 ⚠️ | +2.00 | +0.73 | 1.09 | +0.3127 |

plateau pick: `0.8` (agrees with the best single point: False)
walk-forward: in-sample Sharpe +0.98 → out-of-sample +0.59 · overfit gap +0.38
deflated Sharpe: 0.363 (passes 95%: False) · PBO: 0.83 — high: the configuration search was fitting noise — discard the best-in-sample pick

> ⚠️ **1 of 5 grid points have n < 30** (0.85). Their Sharpe values are noise. The CLI computes the plateau, walk-forward and PBO over **all** grid points, so those three readings just above are contaminated by these rows — read the filtered pick below instead.

> **plateau pick over the 4 grid points with n ≥ 30: `0.6`** (best single point `0.75`, agrees: False, spikes: [])

#### XRPUSDT — filter ablation

baseline: n=508 · E[R] +0.0445 · Sharpe +0.49

| filter removed | trades | E[R] | Δ E[R] | Δ Sharpe | reading |
|---|---:|---:|---:|---:|---|
| trend | 731 | +0.0385 | -0.0061 | -0.13 | keep |
| volatility | 549 | +0.0612 | +0.0167 | +0.19 | review |
| volume | 518 | +0.0425 | -0.0020 | -0.02 | decoration |
| structure | 501 | +0.0352 | -0.0093 | -0.17 | keep |
| momentum | 482 | +0.0488 | +0.0042 | +0.01 | review |
| extension | 520 | +0.0471 | +0.0026 | +0.02 | decoration |
| timing | 613 | +0.0722 | +0.0277 | +0.38 | harmful |
| quality | 519 | +0.0437 | -0.0008 | +0.00 | decoration |

_Δ is (filter removed) − baseline, so a **negative** Δ E[R] means the filter was earning money; `harmful` means removing it improves the result._

### Pooled across symbols

| symbol | trades | return% | maxDD% | win% | E[R] | gross$ | friction$ | net$ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| BTCUSDT | 350 | -15.60 | 18.51 | 41.4 | -0.0669 | -7,134 | 8,466 | -15,600 |
| ETHUSDT | 523 | -5.60 | 17.37 | 46.1 | -0.0166 | +9,809 | 15,405 | -5,596 |
| SOLUSDT | 392 | +6.04 | 6.66 | 51.8 | +0.0478 | +18,379 | 12,339 | +6,040 |
| XRPUSDT | 508 | +9.85 | 10.61 | 48.8 | +0.0445 | +27,390 | 17,535 | +9,855 |
| **pooled** | **1773** | — | — | — | **+0.0052** | **+48,444** | **53,746** | **-5,301** |

Signals 3660 → fills 2281 → positions 1773 · accounting errors **0** · friction ÷ gross = 1.11

> ✅ **pooled n = 1773 ≥ 569** — the study now has 80% power to detect a 0.10R per-trade edge, so the pooled E[R] can be read as evidence and not only as description. The individual symbols still cannot.

> positive E[R] in 2 of 4 symbols (SOLUSDT, XRPUSDT). An edge that appears in only one symbol is a symbol-specific story, not an edge.

---

Costs are modelled (commission/funding bps + slippage + sqrt impact), not taken from a real fee tier or realised fills; and there is no order-book depth model, so a live position would move the price more than these numbers assume.

