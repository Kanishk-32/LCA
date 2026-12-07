"""Print the status of locally available LCA databases and packs.

Usage: python scripts/db_status.py
"""

from __future__ import annotations

import sys
from pathlib import Path

_SRC = Path(__file__).resolve().parents[1] / "src"
if str(_SRC) not in sys.path:
    sys.path.insert(0, str(_SRC))

from ecolens.databases.store import DatabaseStore


def main() -> None:
    store = DatabaseStore()
    databases = store.list_databases()
    if not databases:
        print("No databases found under data/databases or data/packs.")
        return

    width = max(len(d.id) for d in databases)
    print(f"{'database'.ljust(width)}  format        procs   methods  available")
    print(f"{'-' * width}  ------------  ------  -------  ---------")
    for d in databases:
        print(
            f"{d.id.ljust(width)}  {d.format:<12}  {d.process_count:>6}  "
            f"{d.method_count:>7}  {str(d.available):>9}"
        )


if __name__ == "__main__":
    main()
