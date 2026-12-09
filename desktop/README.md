# ECO Lens Desktop (Electron)

Desktop wrapper for ECO Lens that launches the local Python FastAPI LCA engine (`api.index:app`) on an ephemeral `127.0.0.1` port and renders the full flow workspace cleanly with access to local `data/databases/` and `data/packs/` archives.

## Prerequisites

1. Python dependencies installed in the repository root `.venv` (or active `python3` / `ECOLENS_PYTHON`):
   ```bash
   cd ..
   python3 -m venv .venv
   .venv/bin/pip install -r requirements.txt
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

`desktop/backend-dist/` is a generated PyInstaller bundle and is intentionally **not tracked in Git**. Build it before packaging:

```bash
cd desktop
../.venv/bin/pip install pyinstaller   # or activate your repo-root virtualenv
npm run build:backend                  # writes desktop/backend-dist/EcoLensBackend
npm run pack                           # unpacked app directory under desktop/dist/
npm run dist                           # platform installer (.dmg / .exe / .AppImage)
```

> **Note for packaged builds:** Packaged installers bundle `api/`, `src/`, `public/`, `docs/`, `data/starter/`, and `data/templates/`. If distributing to machines without Python preinstalled, bundle the PyInstaller backend with `npm run build:backend`; otherwise set `ECOLENS_PYTHON` to a local interpreter before packaging.
