# Owner Pre-Submission TODO Checklist (`paper/paper.md` & Release)

Items that only the repository owner can verify or supply before academic submission (JOSS / *Int. J. LCA*):

1. **Author Metadata (`paper/paper.md` & `CITATION.cff`):**
   - [ ] Replace placeholder ORCID (`0000-0000-0000-0000`) in `paper/paper.md` with your real ORCID.
   - [ ] Add institution / independent affiliation in `paper/paper.md` (`affiliations`).
2. **AI Usage Disclosure (`paper/paper.md` & `ACKNOWLEDGEMENTS`):**
   - [ ] Fill `# AI usage disclosure` in `paper/paper.md` detailing which AI coding/assistant tools were used across implementation, tests, documentation, visual assets, and manuscript drafting.
   - [ ] Fill `# Acknowledgements` in `paper/paper.md`.
3. **Manual Full-Text Literature Table Checks (`docs/citation_audit.md`):**
   - [ ] Inspect paywalled publisher PDFs (`Masjedi et al., 2024` Table 1; `Singh, Dhar & Powar, 2024` Tables 3/4/9; `Espinoza-Orias et al., 2011`; `FEFCO & Cepi, 2022`) to confirm copied numbers before promoting any `derived` template back to `published`.
   - [ ] Decide whether proxy flows in `solar_pv_india_2024.json` (`silver_paste`, `junction_box_cables`) stay clearly tagged as IEA PVPS supplements or get replaced.
4. **External openLCA 2.x Execution (`docs/openlca_benchmark.md`):**
   - [ ] Import the six `.jsonld.zip` files from `paper/openlca_exports/` into desktop openLCA 2.x, fill `openlca_value` inside `paper/openlca_exports/expected_results.csv`, run `python scripts/compare_openlca_results.py --strict`, and paste verified results into `docs/openlca_benchmark.md` and `paper/paper.md`.
5. **Licensing & BAFU / Asset Decisions (`docs/bafu_exposure.md`, `docs/assets_licences.md`):**
   - [ ] Review `BAFU:2026 Terms of Use` regarding public redistribution of `*_bafu` rows in `grid_factors.csv`, `9,261` process metadata entries in `data/agent/semantic_meta.json`, and historical `data/packs/*.sqlite.gz` blobs (`52f911ee`..`6bc0f495`).
   - [ ] Confirm redistribution / commercial rights for all raster images & logo plates marked `unknown, owner must confirm` in `docs/assets_licences.md` (or replace with documented CC0/CC-BY assets).
6. **Zenodo Archival & Empirical Study (JOSS Timeline):**
   - [ ] Connect `Kanishk-32/LCA` to Zenodo on GitHub, cut release (`docs/RELEASING.md`), mint DOI, and add it to `CITATION.cff` (`# TODO: add Zenodo DOI`).
   - [ ] Complete at least one empirical study (user usability study vs openLCA, missing-factor error-catch audit, or agent expert evaluation) + preprint/adoption evidence and update `paper/paper.md` `# Summary` / `# Validation` + architecture figure.
