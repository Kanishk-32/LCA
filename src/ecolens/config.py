"""Central runtime defaults that would otherwise be hardcoded in modules.

Every value here is chosen so that a deployment can override it with an
environment variable without editing source. The defaults keep the starter
project usable out of the box.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

_DEFAULT_GEO_PRIORITY = ("CH", "RER", "GLO", "DE")
_DEFAULT_DB_LICENSES = {"bafu_2026": "BAFU:2026 Terms of Use"}


def get_data_dir(data_dir: Optional[Path] = None) -> Path:
    """Resolve the data directory from argument, ECOLENS_DATA_DIR, package root, or CWD."""
    if data_dir is not None:
        return data_dir
    env_dir = _env("ECOLENS_DATA_DIR")
    if env_dir:
        return Path(env_dir)

    candidates: list[Path] = []
    file_resolved = Path(__file__).resolve()
    for parent in file_resolved.parents:
        candidates.append(parent / "data")
    cwd_resolved = Path.cwd().resolve()
    candidates.append(cwd_resolved / "data")
    for parent in cwd_resolved.parents:
        candidates.append(parent / "data")

    for candidate in candidates:
        if (candidate / "templates").exists() or (candidate / "starter").exists() or (candidate / "packs").exists():
            return candidate

    fallback_idx = min(2, len(file_resolved.parents) - 1)
    return file_resolved.parents[fallback_idx] / "data"


def _env(name: str) -> Optional[str]:
    """Return a stripped environment value, treating blank strings as unset."""
    value = os.environ.get(name)
    if value is None:
        return None
    value = value.strip()
    return value or None


def _env_float(name: str, default: float, *, minimum: Optional[float] = None, maximum: Optional[float] = None) -> float:
    """Read a float environment value, falling back to ``default`` when invalid."""
    raw = _env(name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        return default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _env_int(name: str, default: int, *, minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
    """Read an integer environment value, falling back to ``default`` when invalid."""
    raw = _env(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    if minimum is not None:
        value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def default_method_id() -> str:
    """LCIA method applied to new/imported projects."""
    return _env("ECOLENS_DEFAULT_METHOD") or "gwp100_ar6"


def default_scope_id() -> str:
    """Lifecycle boundary applied to new/imported projects."""
    return _env("ECOLENS_DEFAULT_SCOPE") or "cradle_to_gate"


def default_unit() -> str:
    """Functional-unit unit used when an import does not provide one."""
    return _env("ECOLENS_DEFAULT_UNIT") or "kg"


def default_grid_region() -> Optional[str]:
    """Configured grid region, or None to let the grid module pick from data."""
    return _env("ECOLENS_GRID_REGION")


def geo_priority() -> list[str]:
    """Geography preference used when choosing a provider process.

    Override with a comma-separated list, e.g.
    ``ECOLENS_GEO_PRIORITY=CH,RER,GLO,DE``.
    """
    raw = _env("ECOLENS_GEO_PRIORITY")
    if raw:
        items = [part.strip() for part in raw.split(",") if part.strip()]
        if items:
            return items
    return list(_DEFAULT_GEO_PRIORITY)


def ecospold_db_id() -> str:
    """Canonical database id assigned when indexing an EcoSpold v1 archive."""
    return _env("ECOLENS_ECOSPOLD_DB_ID") or "bafu_2026"


def database_license(db_id: str) -> Optional[str]:
    """Return the license label attached to imported database exchanges.

    Override or extend with ``ECOLENS_DB_LICENSES`` using
    ``db_id=Label;other_db=Other Label``.
    """
    mapping = dict(_DEFAULT_DB_LICENSES)
    raw = _env("ECOLENS_DB_LICENSES")
    if raw:
        for entry in raw.split(";"):
            if "=" not in entry:
                continue
            key, label = entry.split("=", 1)
            key = key.strip()
            label = label.strip()
            if key and label:
                mapping[key] = label
    return mapping.get(db_id)


# --- Validation, quality, and uncertainty defaults -------------------------


def default_mass_balance_tolerance_pct() -> float:
    """Mass-balance warning threshold applied to new projects."""
    return _env_float("ECOLENS_MASS_BALANCE_TOLERANCE_PCT", 5.0, minimum=0.0, maximum=100.0)


def default_energy_balance_tolerance_pct() -> float:
    """Energy-balance warning threshold applied to new projects."""
    return _env_float("ECOLENS_ENERGY_BALANCE_TOLERANCE_PCT", 10.0, minimum=0.0, maximum=100.0)


def default_dqi_score() -> int:
    """Default Pedigree score (1 = best, 5 = poorest) for an unassessed indicator."""
    return _env_int("ECOLENS_DQI_SCORE", 2, minimum=1, maximum=5)


def default_uncertainty_sd95() -> float:
    """Default basic uncertainty (sd95 geometric factor) for pedigree assessment."""
    return _env_float("ECOLENS_UNCERTAINTY_SD95", 1.05, minimum=1.0, maximum=10.0)


def default_uncertainty_sd_pct() -> float:
    """Default relative standard deviation used when an edge has no uncertainty data."""
    return _env_float("ECOLENS_UNCERTAINTY_SD_PCT", 10.0, minimum=0.0, maximum=200.0)


def default_infrastructure_facilities() -> float:
    """Default facility count for the capital-amortization helper."""
    return _env_float("ECOLENS_INFRA_FACILITIES", 1.0, minimum=0.0001)


def default_infrastructure_annual_production() -> float:
    """Default annual output for the capital-amortization helper."""
    return _env_float("ECOLENS_INFRA_ANNUAL_PRODUCTION", 100000.0, minimum=0.0001)


def default_infrastructure_lifetime_years() -> float:
    """Default facility lifetime for the capital-amortization helper."""
    return _env_float("ECOLENS_INFRA_LIFETIME_YEARS", 25.0, minimum=0.1)


def default_mc_iterations() -> int:
    """Default Monte Carlo iteration count."""
    return _env_int("ECOLENS_MC_ITERATIONS", 250, minimum=10, maximum=2000)


def min_mc_iterations() -> int:
    """Hard lower bound for Monte Carlo iterations."""
    return _env_int("ECOLENS_MC_MIN_ITERATIONS", 10, minimum=1, maximum=1000)


def max_mc_iterations() -> int:
    """Hard upper bound for Monte Carlo iterations."""
    return _env_int("ECOLENS_MC_MAX_ITERATIONS", 2000, minimum=10, maximum=100000)


def default_sensitivity_steps() -> int:
    """Default number of points in a one-at-a-time sensitivity sweep."""
    return _env_int("ECOLENS_SENSITIVITY_STEPS", 7, minimum=2, maximum=25)


def default_sensitivity_swing_pct() -> float:
    """Default percentage swing used when a parameter has no min/max bounds."""
    return _env_float("ECOLENS_SENSITIVITY_SWING_PCT", 20.0, minimum=0.0, maximum=100.0)


# --- Search and database traversal limits ----------------------------------


def default_search_limit() -> int:
    """Default page size for unit-process searches."""
    return _env_int("ECOLENS_SEARCH_LIMIT", 40, minimum=1, maximum=200)


def max_upload_mb() -> int:
    """Maximum size of an in-app database archive upload."""
    return _env_int("ECOLENS_MAX_UPLOAD_MB", 95, minimum=1, maximum=2048)


def max_download_mb() -> int:
    """Maximum size of a database archive fetched from a remote URL."""
    return _env_int("ECOLENS_MAX_DOWNLOAD_MB", 85, minimum=1, maximum=4096)


def download_timeout_seconds() -> int:
    """Timeout for a remote database archive download."""
    return _env_int("ECOLENS_DOWNLOAD_TIMEOUT_SECONDS", 25, minimum=1, maximum=600)


def max_search_limit() -> int:
    """Maximum page size accepted by the process-search API."""
    return _env_int("ECOLENS_MAX_SEARCH_LIMIT", 200, minimum=1, maximum=1000)


def default_product_system_depth() -> int:
    """Default recursive upstream depth for a product-system solve."""
    return _env_int("ECOLENS_PRODUCT_SYSTEM_DEPTH", 20, minimum=1, maximum=30)


def default_product_system_max_processes() -> int:
    """Default cap on linked processes in a product-system solve."""
    return _env_int("ECOLENS_PRODUCT_SYSTEM_MAX_PROCESSES", 6000, minimum=1)


def default_pack_max_processes() -> int:
    """Default cap on processes in a compact deployment pack."""
    return _env_int("ECOLENS_PACK_MAX_PROCESSES", 30000, minimum=1)


def default_pack_max_depth() -> int:
    """Default upstream depth in a compact deployment pack."""
    return _env_int("ECOLENS_PACK_MAX_DEPTH", 20, minimum=1, maximum=100)


# --- Compact deployment pack seed selection --------------------------------

_DEFAULT_PACK_SEEDS = (
    "urea",
    "ammonia",
    "nitric acid",
    "ammonium nitrate",
    "diammonium phosphate",
    "monoammonium phosphate",
    "phosphoric acid",
    "potassium chloride",
    "npk",
    "polyethylene",
    "polypropylene",
    "polyethylene terephthalate",
    "natural gas, high pressure",
    "natural gas, burned",
    "electricity, high voltage",
    "electricity, medium voltage",
    "electricity, low voltage",
    "steam, in chemical industry",
    "transport, freight, lorry",
    "transport, freight, sea",
    "transport, freight, rail",
    "methane, 96%",
    "hydrogen",
    "carbon dioxide, liquid",
    "packaging film",
)

_DEFAULT_PACK_GEOS = ("IN", "NG", "ID", "UZ", "EG", "BR", "TR", "US", "AU", "MY", "RER", "GLO", "CH")

_DEFAULT_PACK_METHODS = (
    "EF v3.1",
    "ReCiPe 2016 v1.03, midpoint (H)",
    "IPCC 2021",
    "CML v4.8 2016",
    "TRACI 2.1",
)


def _env_csv(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    """Read a comma-separated environment override, falling back to ``default``."""
    raw = _env(name)
    if raw is None:
        return default
    items = tuple(value.strip() for value in raw.split(",") if value.strip())
    return items or default


def pack_seed_patterns() -> tuple[str, ...]:
    """Unit-process name seeds used when building a compact pack."""
    return _env_csv("ECOLENS_PACK_SEEDS", _DEFAULT_PACK_SEEDS)


def pack_target_geos() -> tuple[str, ...]:
    """Geographies retained when building a compact pack."""
    return _env_csv("ECOLENS_PACK_GEOS", _DEFAULT_PACK_GEOS)


def pack_methods() -> tuple[str, ...]:
    """LCIA method names bundled into a compact pack."""
    return _env_csv("ECOLENS_PACK_METHODS", _DEFAULT_PACK_METHODS)


# --- Physical conversion constants ----------------------------------------


def natural_gas_lhv_mj_per_m3() -> float:
    """Lower heating value used to convert natural-gas volume to energy."""
    return _env_float("ECOLENS_NG_LHV_MJ_PER_M3", 36.0, minimum=0.001)


def natural_gas_lhv_mj_per_kg() -> float:
    """Lower heating value used to convert natural-gas mass to energy."""
    return _env_float("ECOLENS_NG_LHV_MJ_PER_KG", 50.0, minimum=0.001)


def water_density_kg_per_m3() -> float:
    """Density used when a water exchange mixes mass and volume units."""
    return _env_float("ECOLENS_WATER_DENSITY_KG_PER_M3", 1000.0, minimum=0.001)


# --- Desktop installer distribution ---------------------------------------


_DEFAULT_RELEASE_BASE_URL = "https://github.com/Kanishk-32/LCA/releases/latest/download"


def desktop_release_base_url() -> str:
    """Base release URL used when no local installer or explicit asset URL is set."""
    raw = _env("ECOLENS_RELEASE_BASE_URL")
    if raw is not None:
        return "" if raw.lower() in {"none", "off", "disabled"} else raw.rstrip("/")
    return _DEFAULT_RELEASE_BASE_URL


def _desktop_artifact_path(filename: str) -> Optional[Path]:
    """Return local path to a built desktop installer under desktop/dist/ when present."""
    candidates = [
        get_data_dir().parent / "desktop" / "dist" / filename,
        Path(__file__).resolve().parents[2] / "desktop" / "dist" / filename,
        Path.cwd().resolve() / "desktop" / "dist" / filename,
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return None


def _desktop_artifact_url(
    env_var: str,
    local_path: Optional[Path],
    route_path: str,
    filename: str,
) -> str:
    """Resolve download URL from override, local desktop installer route, or GitHub Releases."""
    explicit = _env(env_var)
    if explicit:
        return "" if explicit.lower() in {"none", "off", "disabled"} else explicit
    if local_path is not None:
        return route_path
    base = desktop_release_base_url()
    return f"{base}/{filename}" if base else ""


def desktop_dmg_filename() -> str:
    """Filename shown for the macOS Apple Silicon DMG download."""
    return _env("ECOLENS_DMG_FILENAME") or "EcoLens-2.2.0-arm64.dmg"


def desktop_dmg_path() -> Optional[Path]:
    """Return local path to the built macOS DMG installer when present on disk."""
    return _desktop_artifact_path(desktop_dmg_filename())


def desktop_dmg_url() -> str:
    """Download URL for the standalone macOS DMG installer."""
    return _desktop_artifact_url(
        "ECOLENS_DMG_URL",
        desktop_dmg_path(),
        "/api/downloads/desktop-dmg",
        desktop_dmg_filename(),
    )


def desktop_win_filename() -> str:
    """Filename shown for the Windows x64 NSIS installer download."""
    return _env("ECOLENS_WIN_FILENAME") or "EcoLens-2.2.0-win-x64.exe"


def desktop_win_path() -> Optional[Path]:
    """Return local path to the built Windows EXE installer when present on disk."""
    return _desktop_artifact_path(desktop_win_filename())


def desktop_win_url() -> str:
    """Download URL for the standalone Windows EXE installer."""
    return _desktop_artifact_url(
        "ECOLENS_WIN_URL",
        desktop_win_path(),
        "/api/downloads/desktop-win",
        desktop_win_filename(),
    )


def pack_download_url() -> str:
    """Optional remote HTTPS URL to fetch/cache a compact SQLite pack when none is bundled locally."""
    return _env("ECOLENS_PACK_URL") or ""


# --- LCA Agent configuration ----------------------------------------------


def agent_provider() -> str:
    """Optional LLM provider: none, ollama (free/local), openrouter, groq, openai, gemini, or anthropic."""
    raw = (_env("ECOLENS_AGENT_PROVIDER") or "none").strip().lower()
    allowed = {"none", "ollama", "openrouter", "groq", "anthropic", "openai", "gemini"}
    return raw if raw in allowed else "none"


def agent_model() -> str:
    """Model identifier for optional LLM enhancement when provider != 'none'."""
    return _env("ECOLENS_AGENT_MODEL") or ""


def agent_ollama_base_url() -> str:
    """Local Ollama endpoint used when ECOLENS_AGENT_PROVIDER=ollama (no API key, no cost)."""
    return (_env("ECOLENS_OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")


def allow_online_grounding() -> bool:
    """Explicit opt-in for optional Wikipedia entity grounding during agent turns."""
    raw = (_env("ECOLENS_ALLOW_ONLINE_GROUNDING") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def agent_max_turn_tokens() -> int:
    """Maximum output token cap for optional LLM turn calls."""
    return _env_int("ECOLENS_AGENT_MAX_TURN_TOKENS", 2000, minimum=256, maximum=16000)


def agent_tool_timeout_seconds() -> int:
    """Per-tool wall-clock budget keeping serverless turns well under 30s."""
    return _env_int("ECOLENS_AGENT_TOOL_TIMEOUT_SECONDS", 8, minimum=1, maximum=25)


# --- Deployment mode, abuse protection and observability -------------------


def env_name() -> str:
    """Deployment environment name: ``production`` (default) or ``development``.

    ``ECOLENS_ENV=development`` relaxes CORS to ``*`` so the Vite dev server on
    port 5173 can call the API. Any other value is treated as production.
    """
    raw = (_env("ECOLENS_ENV") or "production").strip().lower()
    return raw or "production"


def _env_flag(name: str, default: bool) -> bool:
    """Read a boolean environment flag (1/true/yes/on or 0/false/no/off)."""
    raw = _env(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


#: Set by managed platforms when the application runs as a hosted service.
_HOSTED_PLATFORM_VARS = ("VERCEL", "K_SERVICE", "FLY_APP_NAME", "RENDER", "DYNO")


def platform_hosts_publicly() -> bool:
    """True when the process looks like it runs on a shared hosting platform."""
    return any(_env(name) for name in _HOSTED_PLATFORM_VARS)


def hosted_mode() -> bool:
    """True when the API runs as a public hosted service.

    Hosted mode disables every route that mutates the shared database store
    (upload, remote download, custom process create/delete) because those write
    to a singleton store that all visitors share.

    ``ECOLENS_HOSTED_MODE`` wins when set; unset, a deployment on a known hosting
    platform (Vercel, Cloud Run, Fly, Render, Heroku) is treated as hosted, so a
    forgotten variable cannot leave a public deployment open. A laptop and the
    desktop app are never hosted.
    """
    raw = _env("ECOLENS_HOSTED_MODE")
    if raw is not None:
        return raw.strip().lower() in {"1", "true", "yes", "on"}
    return platform_hosts_publicly()


def cors_origins() -> list[str]:
    """Browser origins allowed to call the API.

    Explicit list from ``ECOLENS_CORS_ORIGINS``; ``*`` only when
    ``ECOLENS_ENV=development`` and no list is configured. An empty list means
    same-origin only, which is what the bundled frontend needs.
    """
    raw = _env("ECOLENS_CORS_ORIGINS")
    if raw:
        return [origin.strip() for origin in raw.split(",") if origin.strip()]
    if env_name() == "development":
        return ["*"]
    return []


def max_request_body_mb() -> int:
    """Maximum accepted HTTP request body size in MB (all routes)."""
    return _env_int("ECOLENS_MAX_REQUEST_BODY_MB", 5, minimum=1, maximum=512)


def max_diagram_nodes() -> int:
    """Maximum nodes accepted in a single project diagram.

    A secondary bound behind the 5 MB request cap: a 5,000-node diagram is
    already several MB, so raising this only makes sense with
    ``ECOLENS_MAX_REQUEST_BODY_MB`` raised too.
    """
    return _env_int("ECOLENS_MAX_DIAGRAM_NODES", 5000, minimum=1, maximum=100000)


def max_diagram_edges() -> int:
    """Maximum edges accepted in a single project diagram."""
    return _env_int("ECOLENS_MAX_DIAGRAM_EDGES", 25000, minimum=1, maximum=200000)


def max_sensitivity_steps() -> int:
    """Hard ceiling for sensitivity sweep steps (overrides the 25 default cap)."""
    return _env_int("ECOLENS_SENSITIVITY_MAX_STEPS", 25, minimum=2, maximum=25)


def rate_limit_window_seconds() -> int:
    """Window length for per-client API rate limiting."""
    return _env_int("ECOLENS_RATE_LIMIT_WINDOW_SECONDS", 60, minimum=1, maximum=3600)


def rate_limit_requests() -> int:
    """Requests allowed per window per client on calculation routes."""
    return _env_int("ECOLENS_RATE_LIMIT_REQUESTS", 120, minimum=1)


def agent_rate_limit_requests() -> int:
    """Requests allowed per window per client on agent routes."""
    return _env_int("ECOLENS_AGENT_RATE_LIMIT_REQUESTS", 30, minimum=1)


def rate_limit_enabled() -> bool:
    """Enable the per-client rate limiter (in-memory per instance by default).

    On by default in hosted mode, where an anonymous client can otherwise hammer
    the calculation routes; off locally so a laptop or the desktop app behind a
    shared NAT address is never throttled. ``ECOLENS_RATE_LIMIT_ENABLED``
    overrides either way.
    """
    return _env_flag("ECOLENS_RATE_LIMIT_ENABLED", hosted_mode())


def trust_proxy_headers() -> bool:
    """Trust ``X-Forwarded-For`` when deriving a client key for rate limiting.

    Off by default: trusting the header without a proxy in front lets a caller
    pick its own rate-limit bucket. Enable it on hosts that rewrite the header.
    """
    return _env_flag("ECOLENS_TRUST_PROXY", False)


def agent_enabled() -> bool:
    """Kill switch for every ``/api/agent/*`` route."""
    return _env_flag("ECOLENS_AGENT_ENABLED", True)


def agent_daily_limit() -> int:
    """Agent requests allowed per UTC day; 0 means unlimited.

    A hosted deployment defaults to a finite budget so a runaway client cannot
    spend the operator's LLM quota; local runs default to unlimited.
    """
    default = 500 if hosted_mode() else 0
    return _env_int("ECOLENS_AGENT_DAILY_LIMIT", default, minimum=0)


def log_level() -> str:
    """Root log level for the API (DEBUG, INFO, WARNING, ERROR)."""
    raw = (_env("ECOLENS_LOG_LEVEL") or "INFO").strip().upper()
    return raw if raw in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"} else "INFO"


def log_json() -> bool:
    """Emit one-line JSON access logs (default) instead of plain text."""
    return _env_flag("ECOLENS_LOG_JSON", True)


def sentry_dsn() -> Optional[str]:
    """Optional Sentry DSN; error reporting stays off when unset."""
    return _env("SENTRY_DSN")
