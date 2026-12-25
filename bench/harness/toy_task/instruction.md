<!-- M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4 -->
# Normal force of one wing section

`/app/input/section.csv` holds the pressure coefficient on the upper and lower surface of a wing section at 41
chordwise positions. Columns: `x_c` (position divided by chord), `cp_upper`, `cp_lower`.

Compute the section normal force coefficient, the integral of `cp_lower - cp_upper` over `x_c` from 0 to 1, with the
trapezoidal rule on the given points.

Write `/app/output/result.json` with one key:

```json
{"cn": 0.0}
```

The answer is accepted if it is within 0.1 % of the trapezoidal value. There is no network. Time limit: 5 minutes.
