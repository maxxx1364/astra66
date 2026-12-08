## Hedge-lock unwinding between levels

Trades: `../reports/trades` · split `2025-06-01` · ΔR = change vs taking the stop (0 = no better, no worse).

| variant | first half ΔR | second half ΔR | control (random levels), 2nd half | recovered | gross / cost (all) | worst |
|---|---:|---:|---:|---:|---:|---:|
| k3 buf0.25 resistance cyc10 | -0.263 ±0.080 (n=208) | -0.263 ±0.100 (n=130) | -0.061 ±0.079 (n=130) | 44% | -0.137 / 0.126 | -2.96 |
| k3 buf0.25 lock cyc10 | -0.354 ±0.067 (n=208) | -0.282 ±0.080 (n=130) | -0.146 ±0.066 (n=130) | 30% | -0.183 / 0.143 | -2.95 |
| k3 buf0.5 resistance cyc10 | -0.452 ±0.112 (n=208) | -0.137 ±0.121 (n=130) | -0.106 ±0.094 (n=130) | 54% | -0.235 / 0.095 | -5.45 |
| k3 buf0.5 lock cyc10 | -0.334 ±0.089 (n=208) | -0.110 ±0.108 (n=130) | -0.140 ±0.095 (n=130) | 47% | -0.142 / 0.106 | -4.63 |
| k5 buf0.25 resistance cyc10 | -0.376 ±0.080 (n=208) | -0.356 ±0.086 (n=130) | -0.059 ±0.070 (n=130) | 39% | -0.248 / 0.120 | -2.98 |
| k5 buf0.25 lock cyc10 **← chosen on 1st half** | -0.248 ±0.062 (n=208) | -0.375 ±0.074 (n=130) | -0.006 ±0.062 (n=130) | 28% | -0.164 / 0.133 | -2.81 |
| k5 buf0.5 resistance cyc10 | -0.383 ±0.106 (n=208) | -0.183 ±0.114 (n=130) | -0.300 ±0.100 (n=130) | 53% | -0.218 / 0.088 | -5.48 |
| k5 buf0.5 lock cyc10 | -0.295 ±0.085 (n=208) | -0.222 ±0.103 (n=130) | -0.201 ±0.087 (n=130) | 43% | -0.168 / 0.099 | -4.62 |

Chosen variant on the second half: **-0.375 ±0.074 (n=130)** vs its random-level control -0.006 ±0.062 (n=130).

Whole strategy: 923 trades, mean R +0.0431 → with the chosen unwinding on 338 stopped trades: **-0.0656**.

> ❌ no variant beats simply taking the stop on unseen data

