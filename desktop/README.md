# ECO Lens Desktop (Electron)

Desktop wrapper for ECO Lens that launches the local Python FastAPI LCA engine (`api.index:app`) on an ephemeral `127.0.0.1` port and renders the full flow workspace cleanly with access to local `data/databases/` and `data/packs/` archives.

## Prerequisites

1. Python dependencies installed in the repository root `.venv` (or active `python` / `python3` / `ECOLENS_PYTHON`):
   ```bash
   cd ..
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
   ```
   On Windows (PowerShell / Command Prompt):
   ```powershell
   cd ..
   python -m venv .venv
   .venv\Scripts\pip install -r requirements.txt
   ```
2. Node.js 18+ and npm.

## Run Locally

```bash
cd desktop
npm install
npm start
```

- Run with DevTools enabled: `npm run dev`
- Syntax check main & preload scripts: `npm run check`

## Package Desktop App (`electron-builder`)

`desktop/backend-dist/` is a generated PyInstaller bundle and is intentionally **not tracked in Git**. Build it on the target OS before packaging:

### macOS (Apple Silicon / Intel)
```bash
cd desktop
../.venv/bin/pip install pyinstaller   # or activate your repo-root virtualenv
npm run build:backend                  # writes desktop/backend-dist/EcoLensBackend/
npm run build:mac                      # writes desktop/dist/EcoLens-0.1.0-arm64.dmg
```

### Windows (x64 NSIS Installer)
Run on Windows (or via the GitHub Actions `.github/workflows/build-desktop.yml` workflow):
```powershell
cd desktop
..\.venv\Scripts\pip install pyinstaller
npm run build:win:full                 # builds EcoLensBackend.exe + EcoLens-0.1.0-win-x64.exe
```

> **Note for packaged builds:** Packaged installers bundle `api/`, `src/`, `public/`, `docs/`, `data/starter/`, `data/templates/`, `data/agent/`, and `data/packs/` (ensure `data/packs/` directory exists before packaging). If distributing to machines without Python preinstalled, always run `npm run build:backend` on the target OS first.
