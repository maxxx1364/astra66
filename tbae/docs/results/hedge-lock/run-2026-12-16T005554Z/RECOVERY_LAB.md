## Recovery lab — resolving locked losses with trend and flow

ΔR = change vs taking the stop. Control = same timing and exits, direction by coin flip.

| policy | 1st half ΔR | control | 2nd half ΔR | control | kept original | strategy E[R] → with |
|---|---:|---:|---:|---:|---:|---:|
| trend | -0.176 ±0.094 | +0.016 ±0.057 | -0.076 ±0.124 | -0.107 ±0.071 | 98% | +0.0439 → -0.0059 |
| flow | -0.256 ±0.094 | -0.115 ±0.057 | +0.101 ±0.127 | +0.057 ±0.073 | 88% | +0.0439 → +0.0019 |
| flip ✅ | +0.072 ±0.104 | -0.056 ±0.058 | +0.040 ±0.128 | +0.032 ±0.073 | 0% | +0.0439 → +0.0657 |
| trend_trail | -0.023 ±0.137 | -0.091 ±0.076 | +0.264 ±0.191 | +0.135 ±0.097 | 98% | +0.0439 → +0.0769 |

> ✅ found: flip beats the stop and its control in both halves

