# BAFU-2026 Exposure Report (Read-Only Inventory)

This read-only inventory lists every tracked file referencing BAFU / `BAFU:2026` / `*_bafu`, plus historical `data/packs/*.sqlite.gz` commits in Git history, so the repository owner can evaluate `BAFU:2026 Terms of Use` redistribution permissions before academic archival or public release promotion.

**Git state verified unchanged:** No `git filter-repo`, BFG, rebase, force-push, or tag deletions were executed.

---

## 1. Tracked Files Containing BAFU-Derived Values or Metadata

| Tracked File | Content Present | Clause / Source Cited in File | Exposure Type |
|---|---|---|---|
| `data/starter/grid_factors.csv` (L17–26) | 10 `*_bafu` regional medium-voltage electricity emission rows (`india_bafu=966.9317`, `nigeria_bafu=470.3428`, `indonesia_bafu=858.7116`, `brazil_bafu=84.2822`, `egypt_bafu=486.1694`, `turkey_bafu=549.5481`, `china_bafu=714.5254`, `united_states_bafu=421.2631`, `europe_bafu=316.2239`, `switzerland_bafu=87.0010` kg CO₂e/MWh, IPCC 2021 GWP100) | `Life Cycle Inventory database of the Swiss Federal Administration, BAFU:2026 (...); BAFU:2026 Terms of Use (Clause 2.1 study use)` | Derived scalar emission factors computed from BAFU-2026 |
| `data/agent/semantic_meta.json` | `9,261` JSON index items (`"db_id": "bafu_2026"`) out of `26,134` total entries, containing EcoSpold process UUIDs, names, geographies, units, categories, and hashed semantic index metadata | None cited directly inside `semantic_meta.json` | Process metadata / names extracted from local `bafu_2026` archive |
| `data/agent/sector_priors.json` | Sector-level candidate process references naming `"db_id": "bafu_2026"` UUIDs/queries | None cited directly inside `sector_priors.json` | Hardcoded BAFU process lookup anchors |
| `data/agent/playbooks/combustion_polyethylene.json` (L95, L177, L252) | Waste moisture (`0.4%`) and sanity-band anchor (`"BAFU CH anchor (3.03 kg CO2e/kg)"`) | `"BAFU polyethylene waste spec (0.4% moisture => 99.6% dry solids)"`, `"BAFU CH anchor (3.03 kg CO2e/kg)"` | Scalar anchor & parameter note |
| `data/agent/playbooks/gold_mining.json` (L248) | Sanity-band anchor (`"BAFU RER anchor ≈ 13,212 kg CO2e/kg"`) | `"BAFU RER anchor ≈ 13,212 kg CO2e/kg"` | Scalar benchmark note |
| `src/ecolens/config.py`, `src/ecolens/databases/*`, `scripts/benchmark_openlca.py`, `tests/*` | Default EcoSpold DB id `"bafu_2026"`, `"BAFU:2026 Terms of Use"` license label string, and synthetic test fixtures (`synth_bafu.zip`) or local-only skipped benchmark tests | `"BAFU:2026 Terms of Use"` (terms label in code, no redistributed LCI data in test/script code) | Code identifiers & synthetic tests |
| `frontend/src/features/*` (`DatabasesModal.tsx`, `NodeInspector.tsx`, `EdgeInspector.tsx`, `ProductShowcase.tsx`), `docs/*`, `README.md`, `THIRD_PARTY_NOTICES.md` | UI placeholder labels (`"BAFU"`), benchmark label (`"BAFU Benchmark"`), and terms documentation | `BAFU:2026 Terms of Use` (`Clause 2.1`, `Clause 2.3`) | UI labels & documentation |

---

## 2. Historical `data/packs/*.sqlite.gz` Commits in Git History

Output from `git log --all --stat -- data/packs`:

| Commit SHA | Date | Author | Action & Size (`data/packs/...`) | Reachability |
|---|---|---|---|---|
| `52f911ee7be7cc832946c9782a352d59504b2adf` | 2026-12-04 15:39 | Kanishk Gupta | Added `data/packs/indorama_pack.sqlite.gz` (`8,412,596` bytes) | Reachable on `main`, `origin/main`, tags `v0.1.1`..`v2.0.2` |
| `1f0d68068a7b4cabbf0ab7e77a16d59f1902b798` | 2026-12-06 15:20 | Kanishk-32 | Deleted `data/packs/indorama_pack.sqlite.gz` (`8,412,596 -> 0` bytes) | Reachable on `main`, `origin/main`, tags `v0.1.1`..`v2.0.2` |
| `b478b4aeb138826fac80f23df5bcbf0d48c9b000` | 2026-12-08 14:09 | Kanishk-32 | Added `data/packs/ecolens_pack.sqlite.gz` (`8,412,606` bytes) | Reachable on `main`, `origin/main`, tags `v0.1.1`..`v2.0.2` |
| `494f7239e360fbf3f2a4396ec0d64bfd54e3ddf4` | 2026-12-09 11:12 | Kanishk-32 | Modified `data/packs/ecolens_pack.sqlite.gz` (`8,412,606 -> 54,788,687` bytes) | Reachable on `main`, `origin/main`, tags `v0.1.1`..`v2.0.2` |
| `6bc0f4956ae9f80bbffc7713e5887d45400755f3` | 2026-12-09 12:52 | Kanishk-32 | Deleted `data/packs/ecolens_pack.sqlite.gz` (`54,788,687 -> 0` bytes) | Reachable on `main`, `origin/main`, tags `v0.1.1`..`v2.0.2` |

*(Confirmed via `git branch -a --contains 52f911ee7be7cc832946c9782a352d59504b2adf` and `git tag --contains 52f911ee7be7cc832946c9782a352d59504b2adf`.)*

---

## 3. Questions the Owner Must Check Against `BAFU:2026 Terms of Use`

Before minting a permanent Zenodo DOI archive or submitting to a peer-reviewed venue:

1. **Derived values in `HEAD` (`grid_factors.csv`, `combustion_polyethylene.json`, `gold_mining.json`):** Confirm whether `BAFU:2026 Terms of Use` (specifically `Clause 2.1` and `Clause 2.3` quoted in `grid_factors.csv`) permit publishing pre-computed aggregate GWP100 grid emission factors and summary anchors inside an `Apache-2.0` public repository, or whether those rows should be replaced with `CC BY 4.0` OWID/Ember or open-licensed alternatives.
2. **Process metadata in `HEAD` (`data/agent/semantic_meta.json`, `data/agent/sector_priors.json`):** Confirm whether publishing `9,261` process names, categories, units, geographies, and UUIDs from `bafu_2026` complies with BAFU distribution restrictions (no LCI exchanges are in `semantic_meta.json`, only process metadata + semantic index vectors).
3. **Historical SQLite packs in Git history (`52f911ee` .. `6bc0f495`):** Because the removed `.sqlite.gz` packs (`~8.4 MB` and `~54.8 MB`) remain downloadable from public Git objects under `main` and existing tags `v0.1.1`–`v2.0.2`, check BAFU terms on database redistribution and decide whether to purge those commits and re-tag prior to archival.
