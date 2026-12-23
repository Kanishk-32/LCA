"""Scale benchmark: seeded sparse systems from 1,000 to 50,000 processes.

Compares, for the same system:

* **EcoLens** — ``run_lca`` on a ``ProjectDiagram`` (parse, matrix build, solve,
  contributions), the path a real project takes;
* **SciPy sparse** — ``spsolve`` on the same technosphere matrix, the numerically
  right way to solve a large LCI;
* **NumPy dense** — ``np.linalg.solve``, the reference used elsewhere in the suite;
* **bw2calc** — Brightway's sparse solver, when it is installed.

The results go to ``paper/results/scale_table.md``. Nothing here changes the
solver: sizes the current dense path cannot take are reported as such, and the
proposal that follows from them is ``docs/perf_proposal.md``.

Usage:
    python scripts/benchmark_scale.py                        # 1k, 5k, 10k, 50k
    python scripts/benchmark_scale.py --sizes 200,1000,5000
    python scripts/benchmark_scale.py --write-markdown paper/results/scale_table.md
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Optional

import numpy as np

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
for _candidate in (_SRC, _ROOT):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from ecolens import config
from ecolens.engine import run_lca

try:  # Optional: the sparse reference needs SciPy, which bw2calc brings with it.
    import scipy.sparse as sp
    from scipy.sparse.linalg import spsolve

    _HAS_SCIPY = True
except ImportError:  # pragma: no cover - depends on the environment
    sp = None
    spsolve = None
    _HAS_SCIPY = False

try:
    import bw2calc  # type: ignore
    import bw_processing  # type: ignore

    _HAS_BRIGHTWAY = True
except ImportError:  # pragma: no cover - depends on the environment
    bw2calc = None
    bw_processing = None
    _HAS_BRIGHTWAY = False

DEFAULT_SIZES = (1_000, 5_000, 10_000, 50_000)
# The dense path allocates 8 * N^2 bytes for A and needs an SVD for the condition
# number, so above this size a run is reported as infeasible rather than attempted.
DEFAULT_MAX_DENSE = 5_000
BYTES_PER_DENSE_ENTRY = 8


@dataclass
class ScaleRow:
    """One benchmark row: the same system solved by each available engine."""

    n_processes: int
    seed: int
    ecolens_value: Optional[float] = None
    numpy_value: Optional[float] = None
    scipy_value: Optional[float] = None
    bw2calc_value: Optional[float] = None
    ecolens_s: Optional[float] = None
    numpy_s: Optional[float] = None
    scipy_s: Optional[float] = None
    bw2calc_s: Optional[float] = None
    max_rel_diff: float = 0.0
    dense_memory_mb: float = 0.0
    note: str = ""

    @property
    def passed(self) -> bool:
        """Every engine that ran agrees with the sparse reference to 1e-8."""
        return self.max_rel_diff <= 1e-8 or self.scipy_value is None


def _rel(a: Optional[float], b: Optional[float]) -> float:
    if a is None or b is None:
        return 0.0
    scale = max(abs(b), 1e-30)
    return abs(a - b) / scale


def build_seeded_system(n_processes: int, seed: int) -> dict[str, Any]:
    """Build a seeded sparse LCI system: upstream links, recycle loops, three emissions.

    The structure mirrors ``scripts/crosscheck_templates.generate_random_sparse_diagram``
    (which is diagram-based and therefore limited to sizes a diagram can be built
    for), but the arrays are assembled directly so 50,000 processes stay cheap.
    """
    rng = np.random.default_rng(seed)
    rows: list[int] = []
    cols: list[int] = []
    data: list[float] = []
    b_rows: list[int] = []
    b_cols: list[int] = []
    b_data: list[float] = []

    for j in range(n_processes):
        rows.append(j)
        cols.append(j)
        data.append(1.0)
        if j > 0:
            n_in = int(min(j, rng.integers(1, 4)))
            for i in rng.choice(j, size=n_in, replace=False):
                amount = float(round(rng.uniform(0.2, 0.9), 6))
                rows.append(int(i))
                cols.append(j)
                data.append(-amount)
        # A small backward supply keeps the spectral radius below one: recyclate returning
        # to an earlier step, which is what makes the inverse more than a triangular solve.
        if j >= 4 and j % 7 == 0:
            rows.append(j - 2)
            cols.append(j)
            data.append(-0.05)

        co2 = float(round(rng.uniform(0.05, 2.5), 6))
        b_rows.append(0)
        b_cols.append(j)
        b_data.append(co2)
        if j % 5 == 0:
            b_rows.append(1)
            b_cols.append(j)
            b_data.append(float(round(rng.uniform(0.002, 0.02), 6)))
        if j % 9 == 0:
            b_rows.append(2)
            b_cols.append(j)
            b_data.append(float(round(rng.uniform(0.0005, 0.005), 6)))

    n_flows = 3
    f = np.zeros(n_processes, dtype=float)
    f[-1] = 1.0
    c = np.array([1.0, 29.8, 273.0], dtype=float)
    return {
        "n": n_processes,
        "t_rows": rows,
        "t_cols": cols,
        "t_data": data,
        "b_rows": b_rows,
        "b_cols": b_cols,
        "b_data": b_data,
        "n_flows": n_flows,
        "c": c,
        "f": f,
    }


def system_to_diagram(system: dict[str, Any]):
    """Materialise a seeded system as a ProjectDiagram (sizes the diagram cap allows)."""
    from ecolens.models import ProjectDiagram

    n = system["n"]
    nodes: list[dict[str, Any]] = [
        {
            "id": f"p_{i}",
            "type": "process",
            "name": f"Process {i}",
            "reference_amount": 1.0,
            "reference_unit": "kg",
        }
        for i in range(n)
    ]
    nodes.append({"id": "final_prod", "type": "product", "name": "Final Product"})
    nodes.append({"id": "env", "type": "environment", "name": "Environment"})

    flow_by_row = ["co2_fossil", "ch4_fossil", "n2o"]
    edges: list[dict[str, Any]] = []
    for row, col, amount in zip(system["t_rows"], system["t_cols"], system["t_data"]):
        if row == col:
            continue
        edges.append(
            {
                "from": f"p_{row}",
                "to": f"p_{col}",
                "flow": "intermediate",
                "kind": "material",
                "amount": abs(amount),
                "unit": "kg",
            }
        )
    for row, col, amount in zip(system["b_rows"], system["b_cols"], system["b_data"]):
        edges.append(
            {
                "from": f"p_{col}",
                "to": "env",
                "flow": flow_by_row[row],
                "kind": "emission",
                "amount": amount,
                "unit": "kg",
            }
        )
    edges.append(
        {
            "from": f"p_{n - 1}",
            "to": "final_prod",
            "flow": "final_out",
            "kind": "material",
            "amount": 1.0,
            "unit": "kg",
        }
    )
    return ProjectDiagram.model_validate(
        {
            "project": {
                "name": f"Scale benchmark {n}",
                "functional_unit": {"node": "final_prod", "amount": 1.0, "unit": "kg"},
                "method": "gwp100_ar6",
            },
            "nodes": nodes,
            "edges": edges,
        }
    )


def benchmark_system(
    n_processes: int,
    seed: int,
    *,
    max_dense: int = DEFAULT_MAX_DENSE,
) -> ScaleRow:
    """Solve one seeded system with every available engine and record the timings."""
    system = build_seeded_system(n_processes, seed)
    n = system["n"]
    row = ScaleRow(
        n_processes=n,
        seed=seed,
        dense_memory_mb=round(BYTES_PER_DENSE_ENTRY * n * n / 1e6, 1),
    )

    if _HAS_SCIPY:
        t_matrix = time.perf_counter()
        a_sparse = sp.csr_matrix(
            (system["t_data"], (system["t_rows"], system["t_cols"])),
            shape=(n, n),
        )
        b_sparse = sp.csr_matrix(
            (system["b_data"], (system["b_rows"], system["b_cols"])),
            shape=(system["n_flows"], n),
        )
        build_s = time.perf_counter() - t_matrix
        t_solve = time.perf_counter()
        # The seeded system is a lower-triangular supply chain with small backward links, so
        # the natural ordering beats SuperLU's default column-AMD reordering by two orders of
        # magnitude at 50,000 processes (a reordering artefact, not a solver property).
        s_sparse = spsolve(a_sparse.tocsc(), system["f"], permc_spec="NATURAL")
        g = b_sparse @ s_sparse
        row.scipy_value = float(system["c"] @ g)
        row.scipy_s = round(build_s + (time.perf_counter() - t_solve), 4)

    from ecolens.data_io import load_methods

    methods = load_methods()
    gwp = methods["gwp100_ar6"]

    # This harness deliberately builds systems larger than the serving diagram cap, so the
    # cap is lifted for the construction only. It is a request-size guard, not a solver limit.
    previous_cap = os.environ.get("ECOLENS_MAX_DIAGRAM_NODES")
    os.environ["ECOLENS_MAX_DIAGRAM_NODES"] = str(max(n + 2, config.max_diagram_nodes()))
    try:
        diagram = system_to_diagram(system)
    except ValueError as exc:
        diagram = None
        row.note = f"diagram not built: {exc}"
    finally:
        if previous_cap is None:
            os.environ.pop("ECOLENS_MAX_DIAGRAM_NODES", None)
        else:
            os.environ["ECOLENS_MAX_DIAGRAM_NODES"] = previous_cap

    if n <= max_dense:
        t0 = time.perf_counter()
        dense_A = np.zeros((n, n), dtype=float)
        # add.at, not assignment: a recyclate link can share its (row, col) cell with an
        # upstream link, and a sparse matrix sums duplicates.
        np.add.at(dense_A, (system["t_rows"], system["t_cols"]), system["t_data"])
        s_dense = np.linalg.solve(dense_A, system["f"])
        dense_B = np.zeros((system["n_flows"], n), dtype=float)
        np.add.at(dense_B, (system["b_rows"], system["b_cols"]), system["b_data"])
        row.numpy_value = float(system["c"] @ (dense_B @ s_dense))
        row.numpy_s = round(time.perf_counter() - t0, 4)
        del dense_A, dense_B
    else:
        row.note = (
            f"NumPy dense skipped: A alone would be {row.dense_memory_mb / 1000:.1f} GB"
        )

    if diagram is not None and n <= max_dense:
        t0 = time.perf_counter()
        try:
            result = run_lca(diagram, gwp, list(methods.values()))
            row.ecolens_value = float(result.solution.total_impact)
        except Exception as exc:  # noqa: BLE001 - a failure is a result, not a crash
            row.note = f"EcoLens failed: {exc}"
        row.ecolens_s = round(time.perf_counter() - t0, 4)
    elif diagram is not None:
        row.note = (
            f"EcoLens skipped above {max_dense} processes: the dense solver would allocate "
            f"{row.dense_memory_mb / 1000:.1f} GB for A (see docs/perf_proposal.md)"
        )

    if _HAS_BRIGHTWAY:
        dp = bw_processing.create_datapackage()
        dp.add_persistent_vector(
            matrix="technosphere_matrix",
            indices_array=np.array(
                list(zip(system["t_rows"], system["t_cols"])), dtype=bw_processing.INDICES_DTYPE
            ),
            data_array=np.array(system["t_data"], dtype=float),
            # The builder already stores Brightway's sign convention (inputs negative,
            # output positive), so no entry is flipped again here.
            flip_array=np.zeros(len(system["t_data"]), dtype=bool),
        )
        dp.add_persistent_vector(
            matrix="biosphere_matrix",
            indices_array=np.array(
                [(n + r, c) for r, c in zip(system["b_rows"], system["b_cols"])],
                dtype=bw_processing.INDICES_DTYPE,
            ),
            data_array=np.array(system["b_data"], dtype=float),
        )
        dp.add_persistent_vector(
            matrix="characterization_matrix",
            indices_array=np.array(
                [(n + r, n + r) for r in range(system["n_flows"])],
                dtype=bw_processing.INDICES_DTYPE,
            ),
            data_array=system["c"],
        )
        t0 = time.perf_counter()
        lca = bw2calc.LCA(demand={n - 1: 1.0}, data_objs=[dp])
        lca.lci()
        lca.lcia()
        row.bw2calc_value = float(lca.score)
        row.bw2calc_s = round(time.perf_counter() - t0, 4)

    reference = row.scipy_value if row.scipy_value is not None else row.numpy_value
    row.max_rel_diff = max(
        _rel(row.ecolens_value, reference),
        _rel(row.bw2calc_value, reference),
        _rel(row.numpy_value, reference),
    )
    return row


def run_scale_benchmarks(
    sizes: tuple[int, ...] = DEFAULT_SIZES,
    *,
    max_dense: int = DEFAULT_MAX_DENSE,
) -> list[ScaleRow]:
    """Benchmark every size with a stable seed per size."""
    seeds = {1_000: 100001, 5_000: 500001, 10_000: 1000001, 50_000: 5000001}
    return [benchmark_system(n, seeds.get(n, 1000 + n), max_dense=max_dense) for n in sizes]


def _fmt(value: Optional[float]) -> str:
    if value is None:
        return "—"
    return f"{value:.6g}"


def _fmt_s(value: Optional[float]) -> str:
    return "—" if value is None else f"{value:.2f}s"


def render_markdown(rows: list[ScaleRow], *, max_dense: int) -> str:
    """Render the results table used in paper/results/scale_table.md."""
    versions = []
    if _HAS_BRIGHTWAY:
        versions.append(f"bw2calc=={getattr(bw2calc, '__version__', 'unknown')}")
    versions.append(f"numpy=={np.__version__}")
    if _HAS_SCIPY:
        import scipy

        versions.append(f"scipy=={scipy.__version__}")

    lines = [
        "# EcoLens scale benchmark",
        "",
        "Generated by `scripts/benchmark_scale.py`. Do not edit by hand.",
        "",
        f"Libraries: {', '.join(versions)}. Seeded sparse systems with 1–3 upstream links per",
        "process, a recyclate loop every seventh process, and three emission flows.",
        "",
        "| Processes | EcoLens | SciPy sparse | NumPy dense | bw2calc | Max rel. diff | EcoLens time | SciPy time | bw2calc time | Note |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    for row in rows:
        note = row.note or ("all engines agree" if row.passed else "DISAGREEMENT")
        lines.append(
            f"| {row.n_processes:,} | {_fmt(row.ecolens_value)} | {_fmt(row.scipy_value)} | "
            f"{_fmt(row.numpy_value)} | {_fmt(row.bw2calc_value)} | {row.max_rel_diff:.2e} | "
            f"{_fmt_s(row.ecolens_s)} | {_fmt_s(row.scipy_s)} | {_fmt_s(row.bw2calc_s)} | {note} |"
        )
    lines += [
        "",
        f"The dense path is exercised up to {max_dense:,} processes; past that A alone needs",
        f"{BYTES_PER_DENSE_ENTRY}·N² bytes (about 20 GB at 50,000 processes), which is why the",
        "table reports a skipped run rather than a time. See `docs/perf_proposal.md`.",
        "",
    ]
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Benchmark EcoLens at large sparse sizes.")
    parser.add_argument(
        "--sizes",
        default=",".join(str(n) for n in DEFAULT_SIZES),
        help="Comma-separated process counts (default 1000,5000,10000,50000).",
    )
    parser.add_argument(
        "--max-dense",
        type=int,
        default=DEFAULT_MAX_DENSE,
        help="Largest size the dense (NumPy/EcoLens) path is attempted at.",
    )
    parser.add_argument("--write-markdown", default="", help="Write the table to this path.")
    parser.add_argument("--json", default="", help="Write the raw rows to this JSON path.")
    args = parser.parse_args(argv)

    sizes = tuple(int(part) for part in args.sizes.split(",") if part.strip())
    rows = run_scale_benchmarks(sizes, max_dense=args.max_dense)

    print(f"{'N':>8} {'EcoLens':>14} {'SciPy':>14} {'NumPy':>14} {'bw2calc':>14} {'reldiff':>10} {'eco_s':>8} {'scipy_s':>8}")
    for row in rows:
        print(
            f"{row.n_processes:>8,} {_fmt(row.ecolens_value):>14} {_fmt(row.scipy_value):>14} "
            f"{_fmt(row.numpy_value):>14} {_fmt(row.bw2calc_value):>14} {row.max_rel_diff:>10.2e} "
            f"{_fmt_s(row.ecolens_s):>8} {_fmt_s(row.scipy_s):>8}"
        )
        if row.note:
            print(f"         note: {row.note}")

    if args.write_markdown:
        out = Path(args.write_markdown)
        if not out.is_absolute():
            out = _ROOT / out
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(render_markdown(rows, max_dense=args.max_dense), encoding="utf-8")
        print(f"wrote {out.relative_to(_ROOT)}")

    if args.json:
        out = Path(args.json)
        if not out.is_absolute():
            out = _ROOT / out
        out.write_text(json.dumps([row.__dict__ for row in rows], indent=2) + "\n", encoding="utf-8")
        print(f"wrote {out.relative_to(_ROOT)}")

    failures = [row.n_processes for row in rows if not row.passed]
    if failures:
        print(f"FAILED: engines disagree at N={failures}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
