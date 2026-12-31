"""Run the deterministic LCA Agent benchmark suite.

Usage:
    python scripts/benchmark_agent.py
    python scripts/benchmark_agent.py --json docs/agent_benchmark_baseline.json \
        --markdown docs/agent_benchmark_baseline.md
    python scripts/benchmark_agent.py --check-thresholds
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import Iterable, Optional

_ROOT = Path(__file__).resolve().parents[1]
_SRC = _ROOT / "src"
for _candidate in (_SRC, _ROOT):
    if str(_candidate) not in sys.path:
        sys.path.insert(0, str(_candidate))

from ecolens.agent.evaluation import (
    DEFAULT_SUITE_PATH,
    load_suite,
    render_markdown,
    run_benchmark,
    threshold_failures,
)


def _print_summary(report) -> None:
    m = report.metrics
    print(f"Suite: {report.suite} v{report.suite_version}")
    print(f"Cases: {m.passed_cases}/{m.total_cases} passed ({m.pass_rate:.1%})")
    print(f"Expert-reviewed cases: {m.expert_reviewed_cases}/{m.total_cases}")
    if m.intent_accuracy is not None:
        print(f"Intent accuracy: {m.intent_accuracy:.1%}")
    if m.parameter_accuracy is not None:
        print(f"Parameter extraction: {m.parameter_accuracy:.1%}")
    if m.executable_rate is not None:
        print(f"Executable model rate: {m.executable_rate:.1%}")
    print(f"Provenance coverage: {m.provenance_coverage:.1%}")
    print(f"Trace completeness: {m.trace_completeness:.1%}")
    if m.estimated_flow_disclosure_rate is not None:
        print(f"Estimate disclosure rate: {m.estimated_flow_disclosure_rate:.1%}")
    print(f"Critical failures: {m.critical_failures}")
    print(f"Citation violations: {m.citation_violations}")
    print(f"Latency p50/p95: {m.p50_latency_ms:g}/{m.p95_latency_ms:g} ms")
    failed = [case for case in report.cases if not case.passed]
    if failed:
        print("\nFailures:")
        for case in failed:
            bad = [f"{check.name}: {check.detail}" for check in case.checks if not check.passed]
            if case.error:
                bad.insert(0, case.error)
            print(f"  - {case.case_id}: {'; '.join(bad[:4])}")


def main(argv: Optional[Iterable[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--suite", type=Path, default=DEFAULT_SUITE_PATH, help="Benchmark suite JSON path")
    parser.add_argument("--json", dest="json_path", type=Path, default=None, help="Write full JSON report")
    parser.add_argument("--markdown", dest="markdown_path", type=Path, default=None, help="Write Markdown report")
    parser.add_argument(
        "--check-thresholds",
        action="store_true",
        help="Exit non-zero when suite thresholds are not met",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    suite = load_suite(args.suite)
    report = run_benchmark(suite)
    _print_summary(report)

    if args.json_path is not None:
        args.json_path.parent.mkdir(parents=True, exist_ok=True)
        args.json_path.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    if args.markdown_path is not None:
        args.markdown_path.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_path.write_text(render_markdown(report), encoding="utf-8")

    if args.check_thresholds:
        failures = threshold_failures(report, suite)
        if failures:
            print("\nThreshold failures:")
            for failure in failures:
                print(f"  - {failure}")
            return 1
        print("\nAll configured thresholds passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
