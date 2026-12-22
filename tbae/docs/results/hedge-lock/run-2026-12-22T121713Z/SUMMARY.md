## Hedge-lock unwinding between levels

Trades: `../reports/trades` · split `2025-06-01` · ΔR = change vs taking the stop (0 = no better, no worse).

| variant | first half ΔR | second half ΔR | control (random levels), 2nd half | recovered | gross / cost (all) | worst |
|---|---:|---:|---:|---:|---:|---:|
| k3 buf0.25 resistance cyc10 **← chosen on 1st half** | -0.168 ±0.078 (n=195) | -0.272 ±0.099 (n=133) | -0.043 ±0.075 (n=133) | 45% | -0.090 / 0.120 | -2.96 |
| k3 buf0.25 lock cyc10 | -0.295 ±0.067 (n=195) | -0.284 ±0.079 (n=133) | -0.141 ±0.065 (n=133) | 30% | -0.151 / 0.140 | -2.95 |
| k3 buf0.5 resistance cyc10 | -0.324 ±0.110 (n=195) | -0.137 ±0.119 (n=133) | -0.126 ±0.093 (n=133) | 55% | -0.158 / 0.091 | -5.41 |
| k3 buf0.5 lock cyc10 | -0.288 ±0.089 (n=195) | -0.111 ±0.106 (n=133) | -0.096 ±0.090 (n=133) | 47% | -0.113 / 0.103 | -4.63 |
| k5 buf0.25 resistance cyc10 | -0.323 ±0.078 (n=195) | -0.352 ±0.085 (n=133) | -0.098 ±0.068 (n=133) | 38% | -0.219 / 0.116 | -2.95 |
| k5 buf0.25 lock cyc10 | -0.214 ±0.061 (n=195) | -0.350 ±0.072 (n=133) | -0.006 ±0.061 (n=133) | 27% | -0.140 / 0.129 | -2.67 |
| k5 buf0.5 resistance cyc10 | -0.294 ±0.103 (n=195) | -0.182 ±0.112 (n=133) | -0.267 ±0.094 (n=133) | 52% | -0.164 / 0.085 | -5.45 |
| k5 buf0.5 lock cyc10 | -0.307 ±0.084 (n=195) | -0.221 ±0.101 (n=133) | -0.205 ±0.085 (n=133) | 41% | -0.174 / 0.098 | -4.31 |

Chosen variant on the second half: **-0.272 ±0.099 (n=133)** vs its random-level control -0.043 ±0.075 (n=133).

Whole strategy: 891 trades, mean R +0.0534 → with the chosen unwinding on 328 stopped trades: **-0.0240**.

> ❌ no variant beats simply taking the stop on unseen data

