# BAFU:2026 Cleanup Options & Migration Plan

This document evaluates options for resolving every item inventoried in [`bafu_exposure.md`](bafu_exposure.md) **before minting an immutable Zenodo DOI or submitting to JOSS / *Int. J. LCA***.

> **Status:** **Phase 1 completed** on working tree (open `CC BY 4.0` OWID/Ember rows replace `*_bafu`, `semantic_meta.json` + `semantic_index.npz` filtered `26,134 → 16,873` across `35` DB IDs, BAFU-derived `sector_priors.json` sectors removed, playbook wording updated). **Phase 2 completed locally** via `git filter-repo --invert-paths --path-glob 'data/packs/*.sqlite*'` (backup at `~/lca-pre-purge-backup.git`).

---

## 1. Exposure Summary (Verified in Repo)

| Surface | Files / Commits | Count / Size | Redistribution Risk |
|---|---|---|---|
| **Aggregate grid emission rows (`HEAD`)** | `data/starter/grid_factors.csv` (L17–26) | `10` `*_bafu` rows (`india_bafu` .. `switzerland_bafu`) | **Medium** — single derived IPCC GWP100 scalars citing `BAFU:2026 Clause 2.1 study use` |
| **Semantic metadata index (`HEAD`)** | `data/agent/semantic_meta.json` | `9,261` of `26,134` entries (`db_id: "bafu_2026"`) | **Medium–High** — EcoSpold UUIDs, process names, geographies, units, categories extracted from BAFU archive |
| **Sector lookup anchors (`HEAD`)** | `data/agent/sector_priors.json` | Hardcoded `bafu_2026` UUID/query refs | **Low–Medium** — UUIDs/names without LCI exchange tables |
| **Playbook text anchors (`HEAD`)** | `data/agent/playbooks/combustion_polyethylene.json`, `gold_mining.json` | `2` scalar sanity-band notes (`3.03`, `13,212` kg CO₂e/kg) | **Low** — cited literature benchmark values |
| **Historical SQLite database packs (Git history)** | Commits `52f911ee` .. `6bc0f495` (`data/packs/indorama_pack.sqlite.gz`, `ecolens_pack.sqlite.gz`) | `~8.4 MB` and `~54.8 MB` blobs reachable on `main`, `origin/main`, tags `v0.1.1`..`v2.0.2` | **Critical** — full redistributable database binaries downloadable via Git objects |
| **Code identifiers & synthetic fixtures** | `src/ecolens/config.py`, `src/ecolens/databases/*`, `tests/*` | Default string `"bafu_2026"` & synthetic `synth_bafu.zip` | **None** — no real LCI data |

---

## 2. Option Comparison Matrix

| Criterion | Option A: Keep As-Is + Attribution | Option B: Clean `HEAD` Only (Replace w/ Open Data) | Option C: Clean `HEAD` + Purge History (`filter-repo`) |
|---|---|---|---|
| **Solves `grid_factors.csv` (`*_bafu`)** | No (assumes Clause 2.1 allows public redistribution) | **Yes** — remove `10` rows or swap to `CC BY 4.0` OWID/Ember 2025 | **Yes** |
| **Solves `semantic_meta.json` (`9,261` items)** | No | **Yes** — strip `"db_id": "bafu_2026"` entries (`26,134 → 16,873`) | **Yes** |
| **Solves historical `.sqlite.gz` blobs** | **No** (blobs remain publicly downloadable) | **No** (blobs still reachable on old tags/commits) | **Yes** — completely removed from Git objects |
| **Zenodo DOI / JOSS Review Risk** | High (reviewers routinely audit data redistribution) | Medium (old tags still contain blobs) | **Low** (clean Apache-2.0 tree & history) |
| **Engineering Effort** | `< 30 min` (docs only) | `~2–3 hours` (data + tests + claims register) | `~3–4 hours` (Option B + backup + `filter-repo` + re-tag + force-push) |
| **Repo Disruption** | None | None (normal commit) | **High (one-time)** — rewrites SHAs; requires fresh re-clone for collaborators & re-cutting tags |
| **Functionality Impact** | None | Minimal — `india`, `china`, `europe`, `united_states`, etc. already exist as `CC BY 4.0` OWID/Ember rows! Local users who supply their own BAFU `.zip` still get full DB indexing | Same as Option B |

---

## 3. Recommended Strategy: **Option B + Option C (One Coordinated Pre-Zenodo Window)**

Execute **before** connecting `Kanishk-32/LCA` to Zenodo or cutting `v2.1.0`:

### Phase 1 — Clean `HEAD` (Option B, reversible normal PR)
1. **`data/starter/grid_factors.csv`:**
   - Already carries `CC BY 4.0` OWID/Ember 2025 rows for `global_average`, `india`, `china`, `united_states`, `europe`, `united_kingdom`, `germany`, `france`, `japan`, `australia`, `canada`, `south_korea`, `south_africa`, `nordic`, plus IPCC AR6 `renewable`.
   - Remove the `10` `*_bafu` rows (keeping optional `nigeria`, `indonesia`, `brazil`, `egypt`, `turkey`, `switzerland` filled **only** from open OWID/Ember 2025 `CC BY 4.0` data!).
   - Update any template or test referencing `*_bafu` keys to the matching OWID/Ember region key (or `custom_grid_co2_per_mwh`).
2. **`data/agent/semantic_meta.json` & `data/agent/sector_priors.json`:**
   - Filter out entries where `"db_id": "bafu_2026"` into a local gitignored cache generator (users with a legally licensed local BAFU archive rebuild it locally via CLI on first index).
   - Update `docs/claims_register.md`, `paper/paper.md`, and UI counters to the exact new count (`16,873` entries across `35` catalogued DB IDs, or exact script output).
3. **Playbooks (`combustion_polyethylene.json`, `gold_mining.json`):**
   - Replace `"BAFU CH anchor"` / `"BAFU RER anchor"` wording with peer-reviewed open literature ranges (e.g., IPCC 2006/2019 WtE stoichiometric factor, Norgate & Haque 2012 / WGC gold intensity ranges).
4. **Update `THIRD_PARTY_NOTICES.md` & `README.md`:**
   - Clarify that EcoLens ships **zero** BAFU data/metadata; it merely supports importing a user-supplied, legally licensed EcoSpold v1 `.zip` locally outside Git.

### Phase 2 — Purge Historical Database Packs (Option C, owner-approved maintenance window)
*(Only run after creating a full mirror backup outside GitHub!)*

```bash
# 1. Backup full bare mirror locally (never push backup publicly)
git clone --mirror https://github.com/Kanishk-32/LCA.git ~/lca-pre-purge-backup.git

# 2. Remove historical SQLite pack blobs across all branches and tags
git clone --no-local https://github.com/Kanishk-32/LCA.git /tmp/lca-clean
cd /tmp/lca-clean
git filter-repo --invert-paths --path-glob 'data/packs/*.sqlite*'

# 3. Verify zero pack blobs remain
git log --all --stat -- 'data/packs'   # must print nothing

# 4. Run tests + check_versions before pushing
# 5. Force-push rewritten main & tags (coordinate with GitHub branch protection & collaborators)
git push --force origin main
git push --force --tags origin
```

> **Note on GitHub GC & old releases:** After force-pushing, delete/re-upload any attached GitHub release assets if applicable, verify `git log --all -- 'data/packs'` is empty, and request GitHub Support cache expiry only if old SHA URLs were previously linked publicly. **Only after this completes** should Zenodo archival be enabled.

---

## 4. Open Owner Decision Checklist

- [ ] Confirm against your copy of `BAFU:2026 Terms of Use` whether **Option A** is legally permissible (unlikely for full `.sqlite.gz` packs in Git history).
- [ ] Approve **Phase 1 (`HEAD` cleanup)** PR — safe to run immediately on a feature branch.
- [ ] Schedule **Phase 2 (history purge)** backup + force-push window before enabling Zenodo DOI minting.
