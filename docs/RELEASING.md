# Releasing & Archiving EcoLens

Step-by-step release checklist for maintaining version consistency, reproducible verification, GitHub releases, and Zenodo DOI archival.

---

## 1. Files Carrying a Version String

Every one of the following files must match `<VERSION>` (verified automatically by `scripts/check_versions.py` in CI):

1. `pyproject.toml` (`[project] version`)
2. `CITATION.cff` (`version:` and `date-released:`)
3. `desktop/package.json` (`"version"`) and `desktop/package-lock.json` (`"version"` and `packages[""].version`)
4. `frontend/package.json` (`"version"`) and `frontend/package-lock.json` (`"version"` and `packages[""].version`)
5. `api/index.py` (`FastAPI(..., version="<VERSION>")`)
6. `src/ecolens/config.py` (`desktop_dmg_filename()` and `desktop_win_filename()`)
7. `src/ecolens/provenance/stamp.py` (`_package_version()` fallback)
8. `src/ecolens/api/services.py` (Report section 14 fallback version string)
9. `frontend/src/features/landing/LandingPage.tsx` (desktop installer fallback filenames)
10. `desktop/README.md` (installer example filenames)
11. `tests/test_config_and_packs.py` and `tests/test_ui_browser.py` (installer filename assertions)
12. `CHANGELOG.md` (dated section `[<VERSION>] - YYYY-MM-DD`)

---

## 2. Pre-Release Checklist

1. **Update versions & changelog:**
   - Bump all files listed in Section 1 to `<VERSION>` and move `[Unreleased]` notes under `## [<VERSION>] - YYYY-MM-DD` in `CHANGELOG.md`.
   - Rebuild the React bundle so compiled `public/app-dist/` matches updated frontend strings:
     ```bash
     npm --prefix frontend ci && npm --prefix frontend run typecheck && npm --prefix frontend run build
     ```
2. **Run consistency, citation & reproducibility gates:**
   ```bash
   .venv/bin/python scripts/check_versions.py
   .venv/bin/python scripts/verify_dois.py
   make paper-tables
   make reproduce
   .venv/bin/python -m pytest tests/test_ui_browser.py -v
   ```
   *(Optional compatibility sweep across oldest/active `bw2calc`: `make reproduce-compat`.)*

---

## 3. Tag & Publish on GitHub

1. Commit verified changes on `main` and push:
   ```bash
   git add -A
   git commit -m "release: prepare v<VERSION>"
   git push origin main
   ```
2. Create an annotated tag and push it:
   ```bash
   git tag -a v<VERSION> -m "Release v<VERSION>"
   git push origin v<VERSION>
   ```
3. Confirm both `.github/workflows/ci.yml` and `.github/workflows/build-desktop.yml` finish green. Verify the GitHub Release page for `v<VERSION>` contains `EcoLens-<VERSION>-arm64.dmg`, `EcoLens-<VERSION>-win-x64.exe`, `SHA256SUMS-mac.txt`, and `SHA256SUMS-win.txt`.

---

## 4. Mint & Record Zenodo DOI (First Academic Archive)

1. Sign in at <https://zenodo.org> using your GitHub account, navigate to **GitHub -> Flip ON `Kanishk-32/LCA`**, then publish GitHub Release `v<VERSION>` so Zenodo archives the tarball and mints a DOI.
2. Copy the minted concept or version DOI into `CITATION.cff`:
   ```yaml
   doi: <MINTED_ZENODO_DOI>  # e.g. Zenodo DOI minted upon release
   identifiers:
     - type: doi
       value: <MINTED_ZENODO_DOI>
   ```
3. Add the Zenodo DOI badge cleanly to the top metadata list in `README.md` (linking `https://doi.org/<MINTED_ZENODO_DOI>`).
