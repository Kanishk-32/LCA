from __future__ import annotations

import os
import uvicorn


def main() -> None:
    """Start EcoLens UI and API together on a single local port."""
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "8000"))
    reload_enabled = os.environ.get("RELOAD", "").strip().lower() in {"1", "true", "yes", "on"}
    print(f"EcoLens running at http://{host}:{port}")
    uvicorn.run("api.index:app", host=host, port=port, reload=reload_enabled)


if __name__ == "__main__":
    main()
