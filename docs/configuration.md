# Configuration

Every runtime default is read from an environment variable, so a deployment can
be tuned without editing source. This page lists them all: what it does, its
default, and the effect of changing it. The authoritative list lives in
`src/ecolens/config.py`.

Copy `.env.example` to `.env` for local runs; a container gets them through
`docker compose` or the host's environment.

## Deployment and hosting

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_ENV` | `production` | `development` relaxes CORS to `*` so the Vite dev server on port 5173 can call the API. Any other value is production. |
| `ECOLENS_HOSTED_MODE` | auto (on for Vercel, Cloud Run, Fly, Render, Heroku; off elsewhere) | `1` marks a public deployment. Disables database upload, remote download, and custom process create/delete (HTTP 403), because those write to a store every visitor shares. Also turns on host defaults below. Set it explicitly to override the platform detection in either direction. |
| `ECOLENS_CORS_ORIGINS` | empty (same-origin only) | Comma-separated browser origins allowed to call the API, e.g. `https://ecolens.app`. Ignored for the bundled frontend, which is same-origin. |
| `ECOLENS_PUBLIC_DIR` | `<repo>/public` | Directory served as the static frontend. |
| `ECOLENS_DATA_DIR` | `<repo>/data` | Starter data, templates, methods, and indexed databases. |
| `PORT` | `8000` | Port uvicorn binds (the container CMD reads it). |

### Rate limiting

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_RATE_LIMIT_ENABLED` | follows `ECOLENS_HOSTED_MODE` | Per-client request limit on calculation and agent routes. Off locally so a laptop behind a shared NAT address is never throttled. |
| `ECOLENS_RATE_LIMIT_REQUESTS` | `120` | Calculation-route requests per client per window (`/api/calculate`, `/api/compare`, `/api/montecarlo`, `/api/sensitivity`, `/api/report`, `/api/databases/calculate`, ...). |
| `ECOLENS_AGENT_RATE_LIMIT_REQUESTS` | `30` | Agent-route requests per client per window. |
| `ECOLENS_RATE_LIMIT_WINDOW_SECONDS` | `60` | Window length. |
| `ECOLENS_TRUST_PROXY` | `0` | Honour `X-Forwarded-For` when deriving the client key. Enable only behind a proxy that rewrites the header, or a caller can choose its own bucket. |

The default counters live in this process's memory: **limits are per instance**.
On a serverless host each instance counts separately, so use the platform's
firewall (for example Vercel WAF) or install a shared limiter with
`ecolens.api.limits.set_rate_limiter(...)` and a shared agent budget with
`set_agent_budget(...)`.

### Request limits

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_MAX_REQUEST_BODY_MB` | `5` | Largest accepted HTTP body, any route. Bigger requests get HTTP 413. |
| `ECOLENS_MAX_DIAGRAM_NODES` | `5000` | Nodes allowed in one project diagram; more is rejected with 422. A secondary bound behind the 5 MB body cap, and below what the dense solver can solve anyway. |
| `ECOLENS_MAX_DIAGRAM_EDGES` | `25000` | Edges allowed in one project diagram. |
| `ECOLENS_MAX_UPLOAD_MB` | `95` | Largest database archive accepted by the upload route (local/desktop only). |
| `ECOLENS_MAX_DOWNLOAD_MB` | `85` | Largest archive fetched from a remote URL. |
| `ECOLENS_DOWNLOAD_TIMEOUT_SECONDS` | `25` | Timeout for that fetch. |
| `ECOLENS_SEARCH_LIMIT` | `40` | Default page size for process search. |
| `ECOLENS_MAX_SEARCH_LIMIT` | `200` | Ceiling for a requested page size. |

### Monte Carlo and sensitivity

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_MC_ITERATIONS` | `250` | Default iterations per Monte Carlo run. |
| `ECOLENS_MC_MIN_ITERATIONS` | `10` | Lower bound accepted. |
| `ECOLENS_MC_MAX_ITERATIONS` | `2000` | Hard ceiling; a request above it gets 422. |
| `ECOLENS_SENSITIVITY_STEPS` | `7` | Default one-at-a-time sweep points. |
| `ECOLENS_SENSITIVITY_MAX_STEPS` | `25` | Hard ceiling for requested steps. |
| `ECOLENS_SENSITIVITY_SWING_PCT` | `20` | Swing used when a parameter has no min/max. |

### Logging and error reporting

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL`. |
| `ECOLENS_LOG_JSON` | `1` | One-line JSON access logs (request id, method, path, status, duration). `0` for plain text. |
| `SENTRY_DSN` | unset | Enables Sentry error reporting when `sentry-sdk` is installed. Leave unset to keep it off. |

## LCA Agent

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_AGENT_ENABLED` | `1` | Kill switch for every `/api/agent/*` route (HTTP 403 when `0`). Calculations and exports keep working. |
| `ECOLENS_AGENT_DAILY_LIMIT` | `500` hosted, `0` (unlimited) local | Agent requests per UTC day; the budget stops runaway LLM spend. |
| `ECOLENS_AGENT_PROVIDER` | `none` | LLM provider: `none`, `ollama`, `openrouter`, `groq`, `anthropic`, `openai`, `gemini`. **The default is no LLM**: the agent plans and builds diagrams deterministically. |
| `ECOLENS_AGENT_MODEL` | empty | Model id used when a provider is set. |
| `ECOLENS_AGENT_API_KEY` | empty | Provider key. Server-side only; never sent to the browser. |
| `ECOLENS_OLLAMA_BASE_URL` | `http://127.0.0.1:11434` | Local ollama endpoint when the provider is `ollama` (no key, no cost). |
| `ECOLENS_AGENT_MAX_TURN_TOKENS` | `2000` | Output-token cap per optional LLM turn. |
| `ECOLENS_AGENT_TOOL_TIMEOUT_SECONDS` | `8` | Per-tool wall-clock budget, so a turn fits a serverless timeout. |
| `ECOLENS_ALLOW_ONLINE_GROUNDING` | `0` | Opt-in Wikipedia entity grounding during agent turns. |

## Study defaults

These seed a new or imported project; a project's own JSON always wins.

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_DEFAULT_METHOD` | `gwp100_ar6` | LCIA method applied to new projects. |
| `ECOLENS_DEFAULT_SCOPE` | `cradle_to_gate` | Lifecycle boundary applied to new projects. |
| `ECOLENS_DEFAULT_UNIT` | `kg` | Functional unit used when an import has none. |
| `ECOLENS_GRID_REGION` | unset | Grid region; unset lets the data pick one. |
| `ECOLENS_GEO_PRIORITY` | `CH,RER,GLO,DE` | Geography preference when choosing a provider process. |
| `ECOLENS_MASS_BALANCE_TOLERANCE_PCT` | `5` | Mass-balance warning threshold. |
| `ECOLENS_ENERGY_BALANCE_TOLERANCE_PCT` | `10` | Energy-balance warning threshold. |
| `ECOLENS_DQI_SCORE` | `2` | Default Pedigree score (1 best, 5 poorest). |
| `ECOLENS_UNCERTAINTY_SD95` | `1.05` | Default basic uncertainty (sd95 geometric factor). |
| `ECOLENS_UNCERTAINTY_SD_PCT` | `10` | Relative SD when an edge carries no uncertainty. |
| `ECOLENS_INFRA_FACILITIES` | `1` | Default facility count for capital amortization. |
| `ECOLENS_INFRA_ANNUAL_PRODUCTION` | `100000` | Default annual output for capital amortization. |
| `ECOLENS_INFRA_LIFETIME_YEARS` | `25` | Default facility lifetime. |

## Databases, packs and imports

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_ECOSPOLD_DB_ID` | `bafu_2026` | Database id assigned to an indexed EcoSpold v1 archive. |
| `ECOLENS_DB_LICENSES` | `bafu_2026=BAFU:2026 Terms of Use` | Extra licence labels for indexed exchanges, as `db_id=Label;other=Label`. |
| `ECOLENS_PACK_NAME` | `ecolens_pack.sqlite` | Filename of the compact SQLite pack under `data/packs`. |
| `ECOLENS_PACK_PATH` | unset | Explicit path to a pack file. |
| `ECOLENS_PACK_URL` | unset | HTTPS URL of a remote pack to fetch and cache when none is bundled. Redirect-safe and public-IP only. |
| `ECOLENS_PACK_SEEDS` | 25 fertilizer/energy/material seeds | Comma-separated unit-process name seeds for `python -m ecolens.databases.pack_builder`. |
| `ECOLENS_PACK_GEOS` | 13 geographies | Geographies retained when building a pack. |
| `ECOLENS_PACK_METHODS` | EF v3.1, ReCiPe 2016, IPCC 2021, CML, TRACI | LCIA methods bundled into a pack. |
| `ECOLENS_PACK_MAX_PROCESSES` | `30000` | Cap on processes in a compact pack. |
| `ECOLENS_PACK_MAX_DEPTH` | `20` | Upstream depth in a compact pack. |
| `ECOLENS_PRODUCT_SYSTEM_DEPTH` | `20` | Default recursion depth for a product-system solve. |
| `ECOLENS_PRODUCT_SYSTEM_MAX_PROCESSES` | `6000` | Cap on linked processes in a product-system solve. |
| `ECOLENS_DERBY_JAR` | unset | Path to an Apache Derby jar, needed only to read `.zolca` directly. |
| `ECOLENS_EMBED_MODEL` | unset | Local ONNX embedding model for optional semantic matching. |

## Physical constants

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_NG_LHV_MJ_PER_M3` | `36` | Natural-gas lower heating value per m3. |
| `ECOLENS_NG_LHV_MJ_PER_KG` | `50` | Natural-gas lower heating value per kg. |
| `ECOLENS_WATER_DENSITY_KG_PER_M3` | `1000` | Density used when a water exchange mixes mass and volume. |

## Desktop distribution

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_RELEASE_BASE_URL` | `https://github.com/Kanishk-32/LCA/releases/latest/download` | Where installer links point; `none` disables them. |
| `ECOLENS_DMG_FILENAME` / `ECOLENS_WIN_FILENAME` | `EcoLens-2.2.0-*` | Installer filenames. |
| `ECOLENS_DMG_URL` / `ECOLENS_WIN_URL` | derived | Explicit installer URLs; `none` hides the download. |

The Electron shell (`desktop/main.js`) reads three more, meant for development
and smoke tests rather than a deployment:

| Variable | Default | Effect |
|---|---|---|
| `ECOLENS_DESKTOP_DEV` | unset | `1` loads the frontend from the Vite dev server instead of the bundled build. |
| `ECOLENS_DESKTOP_SMOKE` | unset | `1` starts the shell, waits for the API to answer, then exits (used by the packaging check). |
| `ECOLENS_PYTHON` | unset | Path to a Python interpreter the shell should use for the backend instead of the bundled binary. |

## Production checklist

```bash
ECOLENS_ENV=production
ECOLENS_HOSTED_MODE=1
ECOLENS_CORS_ORIGINS=https://your-domain.example
ECOLENS_AGENT_PROVIDER=none            # or a provider with ECOLENS_AGENT_DAILY_LIMIT set
ECOLENS_AGENT_DAILY_LIMIT=500
ECOLENS_LOG_JSON=1
SENTRY_DSN=https://...                 # optional
```

Then verify: `curl -fsS https://your-domain.example/api/ready` returns
`{"status":"ready",...}`, a POST to `/api/databases/upload` returns 403, and
`/api/calculate` still answers.
