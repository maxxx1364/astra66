## Recovery lab — resolving locked losses with trend and flow

ΔR = change vs taking the stop. Control = same timing and exits, direction by coin flip.

| policy | 1st half ΔR | control | 2nd half ΔR | control | kept original | strategy E[R] → with |
|---|---:|---:|---:|---:|---:|---:|
| trend | -0.107 ±0.093 | -0.044 ±0.054 | -0.076 ±0.124 | -0.107 ±0.071 | 98% | +0.0431 → +0.0082 |
| flow | -0.233 ±0.093 | -0.063 ±0.057 | +0.063 ±0.127 | +0.016 ±0.072 | 88% | +0.0431 → -0.0005 |
| flip | +0.053 ±0.101 | -0.036 ±0.057 | +0.017 ±0.127 | +0.017 ±0.073 | 0% | +0.0431 → +0.0574 |
| trend_trail | -0.028 ±0.131 | -0.113 ±0.073 | +0.260 ±0.191 | +0.138 ±0.097 | 98% | +0.0431 → +0.0734 |

> ❌ no policy beats both the stop and its coin-flip control in both halves

