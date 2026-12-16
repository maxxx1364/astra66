## Hedge-lock unwinding between levels

Trades: `../reports/trades` · split `2025-06-01` · ΔR = change vs taking the stop (0 = no better, no worse).

| variant | first half ΔR | second half ΔR | control (random levels), 2nd half | recovered | gross / cost (all) | worst |
|---|---:|---:|---:|---:|---:|---:|
| k3 buf0.25 resistance cyc10 | -0.214 ±0.078 (n=199) | -0.213 ±0.099 (n=130) | -0.061 ±0.077 (n=130) | 45% | -0.092 / 0.121 | -2.96 |
| k3 buf0.25 lock cyc10 | -0.304 ±0.066 (n=199) | -0.234 ±0.077 (n=130) | -0.145 ±0.064 (n=130) | 31% | -0.138 / 0.138 | -2.95 |
| k3 buf0.5 resistance cyc10 | -0.372 ±0.110 (n=199) | -0.074 ±0.117 (n=130) | -0.094 ±0.091 (n=130) | 55% | -0.163 / 0.091 | -5.41 |
| k3 buf0.5 lock cyc10 | -0.284 ±0.088 (n=199) | -0.060 ±0.103 (n=130) | -0.133 ±0.093 (n=130) | 47% | -0.094 / 0.102 | -4.63 |
| k5 buf0.25 resistance cyc10 | -0.328 ±0.078 (n=199) | -0.308 ±0.085 (n=130) | -0.062 ±0.068 (n=130) | 40% | -0.204 / 0.115 | -2.95 |
| k5 buf0.25 lock cyc10 **← chosen on 1st half** | -0.211 ±0.061 (n=199) | -0.333 ±0.072 (n=130) | -0.005 ±0.061 (n=130) | 28% | -0.131 / 0.129 | -2.67 |
| k5 buf0.5 resistance cyc10 | -0.339 ±0.105 (n=199) | -0.157 ±0.112 (n=130) | -0.285 ±0.097 (n=130) | 53% | -0.182 / 0.085 | -5.45 |
| k5 buf0.5 lock cyc10 | -0.311 ±0.084 (n=199) | -0.175 ±0.099 (n=130) | -0.199 ±0.085 (n=130) | 42% | -0.160 / 0.097 | -4.31 |

Chosen variant on the second half: **-0.333 ±0.072 (n=130)** vs its random-level control -0.005 ±0.061 (n=130).

Whole strategy: 900 trades, mean R +0.0439 → with the chosen unwinding on 329 stopped trades: **-0.0508**.

> ❌ no variant beats simply taking the stop on unseen data

