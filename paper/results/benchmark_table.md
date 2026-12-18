# EcoLens Cross-Check Benchmark Results

Generated automatically by `scripts/crosscheck_brightway.py` (`bw2calc + analytical/NumPy`). Do not edit by hand.

| Case | EcoLens | Reference | Brightway | Brightway Method / Status | RelDiff | Tol | Status | Unit |
|---|---:|---:|---:|---|---:|---:|---|---|
| 1. Urea supply chain | 2.14548 | 2.14548 | 2.14548 | bw2calc.LCA | 2.07e-16 | 1.0e-06 | PASS | kg CO2e |
| 2. Carbamate recycle loop | 700 | 700 | 700 | bw2calc.LCA | 0.00e+00 | 1.0e-06 | PASS | kg CO2e |
| 3a. Refinery mass allocation | 200 | 200 | 200 | Brightway with pre-computed allocation factors | 0.00e+00 | 1.0e-06 | PASS | kg CO2e |
| 3b. Refinery energy allocation | 215 | 215 | 215 | Brightway with pre-computed allocation factors | 0.00e+00 | 1.0e-06 | PASS | kg CO2e |
| 3c. Refinery economic alloc. | 240 | 240 | 240 | Brightway with pre-computed allocation factors | 0.00e+00 | 1.0e-06 | PASS | kg CO2e |
| 4. Avoided substitution credit | -8.5 | -8.5 | -8.5 | bw2calc.LCA | 0.00e+00 | 1.0e-06 | PASS | kg CO2e |
| 5. SI units & Scope 1+2+3 sum | 352 | 352 | 352 | bw2calc.LCA | 0.00e+00 | 1.0e-06 | PASS | kg CO2e |
| 6. Monte Carlo (N=1500, CV=20%) | 100.679 | 100 | n/a | n/a (no Brightway equivalent) | 6.79e-03 | 2.0e-02 | PASS | kg CO2e |
