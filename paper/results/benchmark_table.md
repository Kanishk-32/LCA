# EcoLens Cross-Check Benchmark Results

Generated automatically by `scripts/crosscheck_brightway.py` (`bw2calc + analytical/NumPy`). Do not edit by hand.

Tested dependency versions: `bw2calc==3.1.0`, `bw_processing==1.6`, `bw2data==not installed`, `matrix_utils==0.9`, `numpy==2.0.2`.

| Case | EcoLens | Reference | Brightway | Method / Notes | RelDiff | Tol | Wall-Clock Timing | Status | Unit |
|---|---:|---:|---:|---|---:|---:|---|---|---|
| 1. Urea supply chain | 2.14548 | 2.14548 | 2.14548 | bw2calc.LCA | 2.07e-16 | 1.00e-06 | - | PASS | kg CO2e |
| 2. Carbamate recycle loop | 700 | 700 | 700 | bw2calc.LCA | 0.00e+00 | 1.00e-06 | - | PASS | kg CO2e |
| 3a. Refinery mass allocation | 200 | 200 | 200 | Brightway with pre-computed allocation factors | 0.00e+00 | 1.00e-06 | - | PASS | kg CO2e |
| 3b. Refinery energy allocation | 215 | 215 | 215 | Brightway with pre-computed allocation factors | 0.00e+00 | 1.00e-06 | - | PASS | kg CO2e |
| 3c. Refinery economic alloc. | 240 | 240 | 240 | Brightway with pre-computed allocation factors | 0.00e+00 | 1.00e-06 | - | PASS | kg CO2e |
| 4. Avoided substitution credit | -8.5 | -8.5 | -8.5 | bw2calc.LCA | 0.00e+00 | 1.00e-06 | - | PASS | kg CO2e |
| 5. SI units & Scope 1+2+3 sum | 352 | 352 | 352 | bw2calc.LCA | 0.00e+00 | 1.00e-06 | - | PASS | kg CO2e |
| 6a. Monte Carlo moments (N=20000, seed=202612) | 99.9689 | 100 | n/a | n/a (no Brightway equivalent); std=20.034/20.00, p2.5=66.73, p50=97.94, p97.5=144.78 | 3.11e-04 | 5.66e-03 | eco=16.47s | PASS | kg CO2e |
| 6b. 2-exchange MC vs Brightway (N=5000, seed=202612) | 100.063 | 100 | 100.206 | bw2calc.LCA(use_distributions=True); std=13.426 vs bw=13.956 | 1.42e-03 | 1.08e-02 | eco=4.73s, bw=1.99s | PASS | kg CO2e |
| Template: ammonia_urea (24 LCIA) | 1004.64 | 1004.64 | 1004.64 | bw2calc (gwp100_ar6 + 23 others) | 0.00e+00 | 1.00e-09 | eco=0.006s, bw=0.001s | PASS | kg CO2e |
| Template: bakery (24 LCIA) | 81.1936 | 81.1936 | 81.1936 | bw2calc (gwp100_ar6 + 23 others) | 1.48e-16 | 1.00e-09 | eco=0.005s, bw=0.001s | PASS | kg CO2e |
| Template: granular_urea_boundaries (24 LCIA) | 1.37116e+09 | 1.37116e+09 | 1.37116e+09 | bw2calc (gwp100_ar6 + 23 others) | 4.95e-16 | 1.00e-09 | eco=0.022s, bw=0.001s | PASS | kg CO2e |
| Template: packaging (24 LCIA) | 665.091 | 665.091 | 665.091 | bw2calc (gwp100_ar6 + 23 others) | 1.81e-16 | 1.00e-09 | eco=0.004s, bw=0.001s | PASS | kg CO2e |
| Template: solar_pv_india_2024 (24 LCIA) | 233.255 | 233.255 | 233.255 | bw2calc (gwp100_ar6 + 23 others) | 0.00e+00 | 1.00e-09 | eco=0.006s, bw=0.001s | PASS | kg CO2e |
| Template: urea_cradle_to_grave (24 LCIA) | 3673.32 | 3673.32 | 3673.32 | bw2calc (gwp100_ar6 + 23 others) | 2.16e-16 | 1.00e-09 | eco=0.007s, bw=0.001s | PASS | kg CO2e |
| Random sparse N=50 (seed=5001) | 10.2099 | 10.2099 | 10.2099 | bw2calc.LCA + NumPy | 1.74e-16 | 1.00e-09 | eco=0.031s, np=0.0000s, bw=0.001s | PASS | kg CO2e |
| Random sparse N=200 (seed=20001) | 12622.5 | 12622.5 | 12622.5 | bw2calc.LCA + NumPy | 2.74e-15 | 1.00e-09 | eco=0.112s, np=0.0001s, bw=0.002s | PASS | kg CO2e |
| Random sparse N=1000 (seed=100001) | 957573 | 957573 | 957573 | bw2calc.LCA + NumPy | 8.56e-14 | 1.00e-09 | eco=0.607s, np=0.0037s, bw=0.007s | PASS | kg CO2e |
