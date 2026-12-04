## Hedge-lock unwinding between levels

Trades: `../reports/dec/vt` · split `2025-06-01` · ΔR = change vs taking the stop (0 = no better, no worse).

| variant | first half ΔR | second half ΔR | control (random levels), 2nd half | recovered | gross / cost (all) | worst |
|---|---:|---:|---:|---:|---:|---:|
| k3 buf0.25 resistance cyc10 **← chosen on 1st half** | -0.182 ±0.078 (n=200) | -0.240 ±0.100 (n=129) | -0.074 ±0.079 (n=129) | 46% | -0.084 / 0.121 | -2.96 |
| k3 buf0.25 lock cyc10 | -0.269 ±0.065 (n=200) | -0.261 ±0.078 (n=129) | -0.126 ±0.066 (n=129) | 31% | -0.127 / 0.139 | -2.95 |
| k3 buf0.5 resistance cyc10 | -0.365 ±0.109 (n=200) | -0.115 ±0.121 (n=129) | -0.086 ±0.092 (n=129) | 55% | -0.175 / 0.092 | -5.41 |
| k3 buf0.5 lock cyc10 | -0.290 ±0.088 (n=200) | -0.102 ±0.108 (n=129) | -0.162 ±0.095 (n=129) | 47% | -0.112 / 0.104 | -4.63 |
| k5 buf0.25 resistance cyc10 | -0.300 ±0.078 (n=200) | -0.334 ±0.085 (n=129) | -0.041 ±0.070 (n=129) | 40% | -0.198 / 0.115 | -2.95 |
| k5 buf0.25 lock cyc10 | -0.184 ±0.060 (n=200) | -0.359 ±0.072 (n=129) | -0.008 ±0.061 (n=129) | 29% | -0.124 / 0.129 | -2.67 |
| k5 buf0.5 resistance cyc10 | -0.282 ±0.102 (n=200) | -0.194 ±0.115 (n=129) | -0.280 ±0.098 (n=129) | 54% | -0.163 / 0.084 | -5.45 |
| k5 buf0.5 lock cyc10 | -0.265 ±0.083 (n=200) | -0.213 ±0.102 (n=129) | -0.212 ±0.087 (n=129) | 43% | -0.148 / 0.097 | -4.31 |

Chosen variant on the second half: **-0.240 ±0.100 (n=129)** vs its random-level control -0.074 ±0.079 (n=129).

Whole strategy: 918 trades, mean R +0.0544 → with the chosen unwinding on 329 stopped trades: **-0.0190**.

> ❌ no variant beats simply taking the stop on unseen data

