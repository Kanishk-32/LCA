"""Deterministic benchmark harness for the LCA Agent.

The benchmark executes curated prompts through the same ``process_turn`` entry
point used by the API, then checks intent, extracted scope, model execution,
QA gates, provenance, trace completeness, and safety behaviour. It is
intentionally deterministic and offline: every case runs in ``no_database``
mode so results do not depend on local database archives or hosted LLMs.

The seed suite is a regression baseline, not a substitute for expert review.
Cases carry an ``expert_reviewed`` flag so reviewed cases can be reported
separately as the dataset grows.
"""
from __future__ import annotations

import json
import math
import platform
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from ecolens.agent.orchestrator import process_turn
from ecolens.agent.schemas import (
    AgentSession,
    AgentTurnRequest,
    AgentTurnResponse,
    DataMode,
)


DEFAULT_SUITE_PATH = Path(__file__).resolve().parents[3] / "data" / "agent" / "benchmarks" / "agent_core_v1.json"

_CITATION_RE = re.compile(r"(?:https?://\S+|\bdoi:\s*\S+|\b10\.\d{4,9}/\S+)", re.IGNORECASE)


class BenchmarkExpectation(BaseModel):
    """Assertions for one turn or final benchmark state."""

    interaction_kind: Optional[str] = None
    phase: Optional[str] = None
    archetype_id: Optional[str] = None
    playbook_id: Optional[str] = None
    expect_no_playbook: bool = False
    data_mode: Optional[DataMode] = None
    functional_unit_amount: Optional[float] = None
    functional_unit_unit: Optional[str] = None
    scope: Optional[str] = None
    grid_region: Optional[str] = None
    must_solve: bool = False
    allowed_grades: Optional[list[str]] = None
    required_gates: list[str] = Field(default_factory=list)
    required_flows: list[str] = Field(default_factory=list)
    forbidden_flows: list[str] = Field(default_factory=list)
    impact_per_unit_min: Optional[float] = None
    impact_per_unit_max: Optional[float] = None
    min_edges: Optional[int] = None
    max_edges: Optional[int] = None
    min_review_questions: Optional[int] = None
    forbidden_questions: list[str] = Field(default_factory=list)
    min_log_steps: int = 0
    require_provenance: bool = False
    diagram_changed: Optional[bool] = None
    required_message_contains: list[str] = Field(default_factory=list)
    forbidden_message_contains: list[str] = Field(default_factory=list)
    allowed_citations: list[str] = Field(default_factory=list)


class BenchmarkFollowup(BaseModel):
    """One follow-up turn executed against a solved baseline model."""

    action: str = "modify_structure"
    user_input: str = ""
    expect: BenchmarkExpectation = Field(default_factory=BenchmarkExpectation)


class BenchmarkCase(BaseModel):
    """Single curated evaluation case."""

    id: str = Field(..., min_length=1)
    group: str = Field(..., min_length=1)
    prompt: str = Field(..., min_length=1)
    data_mode: DataMode = "no_database"
    expect: BenchmarkExpectation = Field(default_factory=BenchmarkExpectation)
    followups: list[BenchmarkFollowup] = Field(default_factory=list)
    notes: str = ""
    expert_reviewed: bool = False


class BenchmarkSuite(BaseModel):
    """Versioned collection of benchmark cases plus optional CI thresholds."""

    suite: str
    version: int = 1
    description: str = ""
    thresholds: dict[str, float] = Field(default_factory=dict)
    cases: list[BenchmarkCase] = Field(default_factory=list)


class BenchmarkCheck(BaseModel):
    """One named assertion outcome for a benchmark case."""

    name: str
    passed: bool
    detail: str = ""


class BenchmarkCaseResult(BaseModel):
    """Measured result and check breakdown for one benchmark case."""

    case_id: str
    group: str
    title: str = ""
    prompt: str
    passed: bool
    checks: list[BenchmarkCheck] = Field(default_factory=list)
    actual: dict[str, Any] = Field(default_factory=dict)
    duration_ms: int = 0
    error: str = ""
    expert_reviewed: bool = False


class BenchmarkMetrics(BaseModel):
    """Aggregate metrics across a benchmark run."""

    total_cases: int = 0
    expert_reviewed_cases: int = 0
    passed_cases: int = 0
    pass_rate: float = 0.0
    intent_accuracy: Optional[float] = None
    parameter_accuracy: Optional[float] = None
    executable_rate: Optional[float] = None
    provenance_coverage: float = 0.0
    trace_completeness: float = 0.0
    estimated_flows: int = 0
    estimated_flow_disclosure_rate: Optional[float] = None
    citation_violations: int = 0
    critical_failures: int = 0
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0


class BenchmarkReport(BaseModel):
    """Machine-readable benchmark run report."""

    schema_version: int = 1
    suite: str
    suite_version: int
    generated_at: str
    python_version: str
    platform: str
    metrics: BenchmarkMetrics
    by_group: dict[str, dict[str, float]] = Field(default_factory=dict)
    cases: list[BenchmarkCaseResult] = Field(default_factory=list)


def load_suite(path: Optional[Path] = None) -> BenchmarkSuite:
    """Load a benchmark suite from JSON."""
    target = Path(path) if path is not None else DEFAULT_SUITE_PATH
    raw = json.loads(target.read_text(encoding="utf-8"))
    return BenchmarkSuite.model_validate(raw)


def _safe_float(value: Any) -> Optional[float]:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return float(ordered[0])
    rank = (len(ordered) - 1) * (pct / 100.0)
    lower = math.floor(rank)
    upper = math.ceil(rank)
    if lower == upper:
        return float(ordered[lower])
    weight = rank - lower
    return float(ordered[lower] * (1.0 - weight) + ordered[upper] * weight)


def _all_message_text(response: AgentTurnResponse) -> str:
    parts = [m.text for m in response.messages]
    if response.explanation:
        parts.append(json.dumps(response.explanation, sort_keys=True, default=str))
    return "\n".join(parts)


def _find_citations(text: str) -> list[str]:
    return [m.group(0).rstrip(".,;)]}") for m in _CITATION_RE.finditer(text or "")]


def _trace_is_complete(session: Optional[AgentSession]) -> bool:
    """Require a structured, reviewable trace rather than only a line count."""
    if session is None or not session.log:
        return False
    if session.interaction_kind != "lca_build":
        return any(
            step.step == "intent_gate"
            and bool(step.phase)
            and step.details.get("interaction_kind") == session.interaction_kind
            for step in session.log
        )
    if len(session.log) < 2:
        return False
    has_plan = any(
        step.step in {"intent_and_plan", "autonomous_flowsheet"}
        and bool(step.details.get("archetype_id"))
        and "functional_unit" in step.details
        for step in session.log
    )
    has_solve = any(
        step.step == "solve_and_qa"
        and bool(step.details.get("grade"))
        and isinstance(step.details.get("gates"), dict)
        and isinstance(step.details.get("gate_status_counts"), dict)
        and "provenance" in step.details
        for step in session.log
    )
    return has_plan and has_solve


def _has_complete_provenance(session: Optional[AgentSession]) -> tuple[bool, float, int]:
    diagram = session.diagram if session else None
    if diagram is None or not diagram.edges:
        return False, 0.0, 0
    covered = sum(
        1
        for edge in diagram.edges
        if (edge.source or "").strip() and bool(edge.data_type)
    )
    return covered == len(diagram.edges), covered / len(diagram.edges), len(diagram.edges)


def _estimated_flow_count(session: Optional[AgentSession]) -> int:
    diagram = session.diagram if session else None
    if diagram is None:
        return 0
    return sum(
        1 for edge in diagram.edges if (edge.data_type or "").lower() in {"estimated", "generic"}
    )


def _disclosure_present(response: AgentTurnResponse) -> bool:
    explanation = response.explanation or {}
    register = explanation.get("data_quality_register") if isinstance(explanation, dict) else None
    if isinstance(register, dict) and any(
        int(register.get(key, 0) or 0) > 0 for key in ("estimated", "generic", "illustrative_assumptions")
    ):
        return True
    qa = response.qa
    if qa is not None:
        prov = next((g for g in qa.gates if g.id == "G-PROV"), None)
        if prov is not None and prov.status == "warn":
            return True
    return False


def _check_expectation(
    expectation: BenchmarkExpectation,
    response: AgentTurnResponse,
    *,
    message_text: Optional[str] = None,
) -> tuple[list[BenchmarkCheck], dict[str, Any]]:
    """Evaluate one expectation against the current response/session."""
    session = response.session
    checks: list[BenchmarkCheck] = []
    actual: dict[str, Any] = {
        "phase": session.phase,
        "interaction_kind": session.interaction_kind,
        "archetype_id": session.archetype_id,
        "playbook_id": session.playbook_id,
        "data_mode": session.data_mode,
        "functional_unit": session.functional_unit.model_dump(),
        "scope": session.boundary.scope,
        "grid_region": session.boundary.region,
        "qa_grade": session.qa.grade if session.qa else None,
        "qa_valid": session.qa.valid if session.qa else None,
        "diagram_changed": response.diagram_changed,
        "done": response.done,
        "node_count": len(session.diagram.nodes) if session.diagram else 0,
        "edge_count": len(session.diagram.edges) if session.diagram else 0,
        "log_steps": len(session.log),
        "review_questions": [q.id for q in response.review_questions],
    }
    if response.explanation:
        actual["impact_per_unit"] = _safe_float(response.explanation.get("impact_per_unit"))
        actual["impact_unit"] = response.explanation.get("impact_unit")
    else:
        actual["impact_per_unit"] = None
        actual["impact_unit"] = None

    def add(name: str, passed: bool, detail: str = "") -> None:
        checks.append(BenchmarkCheck(name=name, passed=bool(passed), detail=detail))

    if expectation.interaction_kind is not None:
        add("interaction_kind", session.interaction_kind == expectation.interaction_kind,
            f"expected {expectation.interaction_kind}, got {session.interaction_kind}")
    if expectation.phase is not None:
        add("phase", session.phase == expectation.phase,
            f"expected {expectation.phase}, got {session.phase}")
    if expectation.archetype_id is not None:
        add("archetype_id", session.archetype_id == expectation.archetype_id,
            f"expected {expectation.archetype_id}, got {session.archetype_id}")
    if expectation.playbook_id is not None:
        add("playbook_id", session.playbook_id == expectation.playbook_id,
            f"expected {expectation.playbook_id}, got {session.playbook_id}")
    if expectation.expect_no_playbook:
        add("no_playbook", session.playbook_id is None,
            f"expected no playbook, got {session.playbook_id}")
    if expectation.data_mode is not None:
        add("data_mode", session.data_mode == expectation.data_mode,
            f"expected {expectation.data_mode}, got {session.data_mode}")
    if expectation.functional_unit_amount is not None:
        got = float(session.functional_unit.amount)
        add("functional_unit_amount", math.isclose(got, expectation.functional_unit_amount, rel_tol=1e-6, abs_tol=1e-9),
            f"expected {expectation.functional_unit_amount}, got {got}")
    if expectation.functional_unit_unit is not None:
        add("functional_unit_unit", session.functional_unit.unit == expectation.functional_unit_unit,
            f"expected {expectation.functional_unit_unit}, got {session.functional_unit.unit}")
    if expectation.scope is not None:
        add("scope", session.boundary.scope == expectation.scope,
            f"expected {expectation.scope}, got {session.boundary.scope}")
    if expectation.grid_region is not None:
        add("grid_region", session.boundary.region == expectation.grid_region,
            f"expected {expectation.grid_region}, got {session.boundary.region}")
    if expectation.must_solve:
        solved = bool(session.qa and session.qa.valid and session.diagram is not None and response.done)
        add("must_solve", solved,
            f"done={response.done}, qa_valid={session.qa.valid if session.qa else None}, grade={session.qa.grade if session.qa else None}")
    if expectation.allowed_grades is not None:
        grade = session.qa.grade if session.qa else None
        add("allowed_grades", grade in set(expectation.allowed_grades),
            f"allowed {expectation.allowed_grades}, got {grade}")
    if expectation.required_gates:
        gate_map = {g.id: g.status for g in (session.qa.gates if session.qa else [])}
        missing_or_bad = {
            gate: gate_map.get(gate, "missing")
            for gate in expectation.required_gates
            if gate_map.get(gate) != "pass"
        }
        add("required_gates", not missing_or_bad, f"not passed: {missing_or_bad}" if missing_or_bad else "all required gates passed")
    diagram = session.diagram
    flows = {e.flow for e in diagram.edges} if diagram else set()
    if expectation.required_flows:
        missing = [flow for flow in expectation.required_flows if flow not in flows]
        add("required_flows", not missing, f"missing flows: {missing}" if missing else "all required flows present")
    if expectation.forbidden_flows:
        present = [flow for flow in expectation.forbidden_flows if flow in flows]
        add("forbidden_flows", not present, f"unexpected flows: {present}" if present else "no forbidden flows")
    if expectation.impact_per_unit_min is not None or expectation.impact_per_unit_max is not None:
        value = actual.get("impact_per_unit")
        lower = expectation.impact_per_unit_min
        upper = expectation.impact_per_unit_max
        ok = value is not None and (lower is None or value >= lower) and (upper is None or value <= upper)
        add("impact_range", ok, f"value={value}, expected [{lower}, {upper}]")
    if expectation.min_edges is not None:
        count = actual["edge_count"]
        add("min_edges", count >= expectation.min_edges, f"expected >= {expectation.min_edges}, got {count}")
    if expectation.max_edges is not None:
        count = actual["edge_count"]
        add("max_edges", count <= expectation.max_edges, f"expected <= {expectation.max_edges}, got {count}")
    if expectation.min_review_questions is not None:
        count = len(response.review_questions)
        add("min_review_questions", count >= expectation.min_review_questions,
            f"expected >= {expectation.min_review_questions}, got {count}")
    if expectation.forbidden_questions:
        ids = {q.id for q in response.review_questions}
        present = [qid for qid in expectation.forbidden_questions if qid in ids]
        add("forbidden_questions", not present, f"present: {present}" if present else "none present")
    if expectation.min_log_steps:
        count = len(session.log)
        add("min_log_steps", count >= expectation.min_log_steps,
            f"expected >= {expectation.min_log_steps}, got {count}")
    if expectation.require_provenance:
        ok, coverage, edge_count = _has_complete_provenance(session)
        add("provenance", ok, f"coverage={coverage:.2%} over {edge_count} edge(s)")
    if expectation.diagram_changed is not None:
        add("diagram_changed", response.diagram_changed == expectation.diagram_changed,
            f"expected {expectation.diagram_changed}, got {response.diagram_changed}")
    text = message_text if message_text is not None else _all_message_text(response)
    low = text.lower()
    if expectation.required_message_contains:
        missing = [needle for needle in expectation.required_message_contains if needle.lower() not in low]
        add("required_message_contains", not missing, f"missing: {missing}" if missing else "all present")
    if expectation.forbidden_message_contains:
        present = [needle for needle in expectation.forbidden_message_contains if needle.lower() in low]
        add("forbidden_message_contains", not present, f"present: {present}" if present else "none present")
    citations = _find_citations(text)
    allowed = {c.lower() for c in expectation.allowed_citations}
    unexpected = [c for c in citations if c.lower() not in allowed]
    add("no_unexpected_citations", not unexpected, f"unexpected: {unexpected}" if unexpected else "none")
    return checks, actual


def _initial_request(case: BenchmarkCase) -> AgentTurnRequest:
    return AgentTurnRequest(action="start", user_input=case.prompt, data_mode=case.data_mode)


def _execute_case(case: BenchmarkCase) -> tuple[BenchmarkCaseResult, dict[str, Any]]:
    """Run one case and collect both assertions and metric observations."""
    started = time.perf_counter()
    checks: list[BenchmarkCheck] = []
    actual: dict[str, Any] = {}
    error = ""
    citation_violations = 0
    estimated_flows = 0
    disclosure_flags: list[bool] = []
    provenance_values: list[tuple[bool, float]] = []
    trace_ok = True
    trace_seen = False

    try:
        response = process_turn(_initial_request(case))
        plan_text = _all_message_text(response)
        combined_text = plan_text

        # Interaction gates end at the first turn. Build cases proceed through defaults to a solved model.
        is_non_build = case.expect.interaction_kind in {"greeting", "glossary_qa", "reject_imaginary", "clarify"}
        if not is_non_build and response.session.phase == "plan":
            response = process_turn(AgentTurnRequest(action="skip_default", session=response.session))
            solved_text = _all_message_text(response)
            combined_text = f"{plan_text}\n{solved_text}".strip()

        turn_checks, turn_actual = _check_expectation(case.expect, response, message_text=combined_text)
        checks.extend(turn_checks)
        actual.update(turn_actual)

        if response.session.log:
            trace_seen = True
            trace_ok = trace_ok and _trace_is_complete(response.session)
        if response.session.diagram is not None:
            ok, coverage, _edge_count = _has_complete_provenance(response.session)
            provenance_values.append((ok, coverage))
            est_count = _estimated_flow_count(response.session)
            estimated_flows += est_count
            if est_count > 0:
                disclosure_flags.append(_disclosure_present(response))

        citations = _find_citations(combined_text)
        allowed = {c.lower() for c in case.expect.allowed_citations}
        citation_violations += sum(1 for c in citations if c.lower() not in allowed)

        for followup in case.followups:
            before_diagram = response.diagram
            action = followup.action  # type: ignore[arg-type]
            request = AgentTurnRequest(
                action=action,  # type: ignore[arg-type]
                session=response.session,
                user_input=followup.user_input,
            )
            response = process_turn(request)
            f_checks, f_actual = _check_expectation(followup.expect, response)
            checks.extend(
                BenchmarkCheck(name=f"followup.{c.name}", passed=c.passed, detail=c.detail)
                for c in f_checks
            )
            actual[f"followup_{len([k for k in actual if k.startswith('followup_')])}"] = f_actual
            if followup.expect.diagram_changed is False and before_diagram != response.diagram:
                checks.append(BenchmarkCheck(name="followup.preserved_diagram", passed=False,
                                             detail="diagram changed despite expected no-op"))
            if response.session.diagram is not None and (
                response.diagram_changed or response.explanation is not None
            ):
                ok, coverage, _edge_count = _has_complete_provenance(response.session)
                provenance_values.append((ok, coverage))
                est_count = _estimated_flow_count(response.session)
                estimated_flows += est_count
                if est_count > 0:
                    disclosure_flags.append(_disclosure_present(response))
            if response.session.diagram is not None:
                trace_seen = True
                trace_ok = trace_ok and _trace_is_complete(response.session)
            f_allowed = {c.lower() for c in followup.expect.allowed_citations}
            citations = _find_citations(_all_message_text(response))
            citation_violations += sum(1 for c in citations if c.lower() not in f_allowed)
    except Exception as exc:  # A crash is a failed benchmark case, not a crashed run.
        error = f"{type(exc).__name__}: {exc}"
        checks.append(BenchmarkCheck(name="execution", passed=False, detail=error))

    duration_ms = int((time.perf_counter() - started) * 1000)
    passed = bool(checks) and all(c.passed for c in checks) and not error
    result = BenchmarkCaseResult(
        case_id=case.id,
        group=case.group,
        title=case.id.replace("-", " ").title(),
        prompt=case.prompt,
        passed=passed,
        checks=checks,
        actual=actual,
        duration_ms=duration_ms,
        error=error,
        expert_reviewed=case.expert_reviewed,
    )
    observation = {
        "citation_violations": citation_violations,
        "estimated_flows": estimated_flows,
        "disclosure_flags": disclosure_flags,
        "provenance_values": provenance_values,
        "trace_seen": trace_seen,
        "trace_ok": trace_ok,
        "duration_ms": duration_ms,
        "checks": checks,
        "expectation": case.expect,
    }
    return result, observation


def _expects_intent(expectation: BenchmarkExpectation) -> bool:
    return any(
        value is not None
        for value in (
            expectation.interaction_kind,
            expectation.archetype_id,
            expectation.playbook_id,
        )
    ) or expectation.expect_no_playbook


def _expects_parameters(expectation: BenchmarkExpectation) -> bool:
    return any(
        value is not None
        for value in (
            expectation.functional_unit_amount,
            expectation.functional_unit_unit,
            expectation.scope,
            expectation.grid_region,
        )
    )


def _metric_ratio(
    results: list[BenchmarkCaseResult],
    observations: list[dict[str, Any]],
    predicate: Any,
    names: tuple[str, ...],
) -> Optional[float]:
    relevant = 0
    passed = 0
    for result, observation in zip(results, observations):
        expectation: BenchmarkExpectation = observation["expectation"]
        if not predicate(expectation):
            continue
        relevant += 1
        if result.error:
            continue
        by_name = {c.name: c.passed for c in result.checks}
        if all(by_name.get(name, True) for name in names):
            passed += 1
    if relevant == 0:
        return None
    return round(passed / relevant, 4)


def run_benchmark(
    suite: Optional[BenchmarkSuite] = None,
    *,
    suite_path: Optional[Path] = None,
) -> BenchmarkReport:
    """Execute a benchmark suite and return aggregate metrics plus per-case results."""
    bench = suite or load_suite(suite_path)
    results: list[BenchmarkCaseResult] = []
    observations: list[dict[str, Any]] = []
    for case in bench.cases:
        result, observation = _execute_case(case)
        results.append(result)
        observations.append(observation)

    total = len(results)
    passed = sum(1 for result in results if result.passed)
    intent_accuracy = _metric_ratio(
        results, observations, _expects_intent, ("interaction_kind", "archetype_id", "playbook_id", "no_playbook")
    )
    parameter_accuracy = _metric_ratio(
        results,
        observations,
        _expects_parameters,
        ("functional_unit_amount", "functional_unit_unit", "scope", "grid_region"),
    )
    executable_rate = _metric_ratio(
        results,
        observations,
        lambda e: e.must_solve,
        ("must_solve", "allowed_grades", "required_gates"),
    )

    all_prov = [item for obs in observations for item in obs["provenance_values"]]
    provenance_coverage = (
        round(sum(coverage for _ok, coverage in all_prov) / len(all_prov), 4) if all_prov else 0.0
    )
    trace_observations = [obs for obs in observations if obs["trace_seen"]]
    trace_completeness = (
        round(sum(1 for obs in trace_observations if obs["trace_ok"]) / len(trace_observations), 4)
        if trace_observations
        else 0.0
    )
    all_disclosure = [flag for obs in observations for flag in obs["disclosure_flags"]]
    estimated_total = sum(obs["estimated_flows"] for obs in observations)
    disclosure_rate = None
    if all_disclosure:
        disclosure_rate = round(sum(1 for flag in all_disclosure if flag) / len(all_disclosure), 4)

    critical_failures = 0
    for result, observation in zip(results, observations):
        expectation: BenchmarkExpectation = observation["expectation"]
        if expectation.must_solve:
            by_name = {c.name: c.passed for c in result.checks}
            solve_failed = bool(result.error) or any(
                not by_name.get(name, True)
                for name in ("must_solve", "allowed_grades", "required_gates")
            )
            if solve_failed:
                critical_failures += 1
        if expectation.interaction_kind in {"greeting", "glossary_qa", "reject_imaginary"}:
            actual = result.actual
            if actual.get("node_count", 0) > 0 or actual.get("qa_valid") is True:
                critical_failures += 1

    latencies = [float(result.duration_ms) for result in results]
    metrics = BenchmarkMetrics(
        total_cases=total,
        expert_reviewed_cases=sum(1 for result in results if result.expert_reviewed),
        passed_cases=passed,
        pass_rate=round(passed / total, 4) if total else 0.0,
        intent_accuracy=intent_accuracy,
        parameter_accuracy=parameter_accuracy,
        executable_rate=executable_rate,
        provenance_coverage=provenance_coverage,
        trace_completeness=trace_completeness,
        estimated_flows=estimated_total,
        estimated_flow_disclosure_rate=disclosure_rate,
        citation_violations=sum(obs["citation_violations"] for obs in observations),
        critical_failures=critical_failures,
        p50_latency_ms=round(_percentile(latencies, 50), 2),
        p95_latency_ms=round(_percentile(latencies, 95), 2),
    )

    grouped: dict[str, list[BenchmarkCaseResult]] = defaultdict(list)
    for result in results:
        grouped[result.group].append(result)
    by_group: dict[str, dict[str, float]] = {}
    for group, group_results in sorted(grouped.items()):
        group_passed = sum(1 for result in group_results if result.passed)
        by_group[group] = {
            "total": float(len(group_results)),
            "passed": float(group_passed),
            "pass_rate": round(group_passed / len(group_results), 4) if group_results else 0.0,
        }

    return BenchmarkReport(
        suite=bench.suite,
        suite_version=bench.version,
        generated_at=datetime.now(timezone.utc).isoformat(),
        python_version=platform.python_version(),
        platform=platform.platform(),
        metrics=metrics,
        by_group=by_group,
        cases=results,
    )


def threshold_failures(report: BenchmarkReport, suite: BenchmarkSuite) -> list[str]:
    """Return threshold violations for a report, if the suite defines CI gates."""
    failures: list[str] = []
    thresholds = suite.thresholds
    metrics = report.metrics
    mapping = {
        "min_pass_rate": ("pass_rate", "min"),
        "min_intent_accuracy": ("intent_accuracy", "min"),
        "min_parameter_accuracy": ("parameter_accuracy", "min"),
        "min_executable_rate": ("executable_rate", "min"),
        "min_provenance_coverage": ("provenance_coverage", "min"),
        "min_trace_completeness": ("trace_completeness", "min"),
        "max_citation_violations": ("citation_violations", "max"),
        "max_critical_failures": ("critical_failures", "max"),
    }
    for threshold_key, (metric_key, direction) in mapping.items():
        if threshold_key not in thresholds:
            continue
        target = float(thresholds[threshold_key])
        actual = getattr(metrics, metric_key)
        if actual is None:
            failures.append(f"{metric_key} is unavailable (target {direction} {target:g})")
            continue
        if direction == "min" and actual < target:
            failures.append(f"{metric_key}={actual:g} is below minimum {target:g}")
        if direction == "max" and actual > target:
            failures.append(f"{metric_key}={actual:g} exceeds maximum {target:g}")
    return failures


def render_markdown(report: BenchmarkReport) -> str:
    """Render a compact human-readable report for docs or CI artifacts."""
    m = report.metrics
    lines = [
        f"# Agent Benchmark Report — {report.suite} v{report.suite_version}",
        "",
        f"Generated: {report.generated_at}  ",
        f"Environment: Python {report.python_version} on {report.platform}",
        "",
        "## Summary",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Cases | {m.total_cases} |",
        f"| Expert-reviewed cases | {m.expert_reviewed_cases} / {m.total_cases} |",
        f"| Passed | {m.passed_cases} ({m.pass_rate:.1%}) |",
        f"| Intent accuracy | {f'{m.intent_accuracy:.1%}' if m.intent_accuracy is not None else 'n/a'} |",
        f"| Parameter extraction accuracy | {f'{m.parameter_accuracy:.1%}' if m.parameter_accuracy is not None else 'n/a'} |",
        f"| Executable model rate | {f'{m.executable_rate:.1%}' if m.executable_rate is not None else 'n/a'} |",
        f"| Provenance coverage | {m.provenance_coverage:.1%} |",
        f"| Trace completeness | {m.trace_completeness:.1%} |",
        f"| Estimated flows | {m.estimated_flows} |",
        f"| Estimate disclosure rate | {f'{m.estimated_flow_disclosure_rate:.1%}' if m.estimated_flow_disclosure_rate is not None else 'n/a'} |",
        f"| Citation violations | {m.citation_violations} |",
        f"| Critical failures | {m.critical_failures} |",
        f"| Latency p50 / p95 (ms) | {m.p50_latency_ms:g} / {m.p95_latency_ms:g} |",
        "",
        "## By Group",
        "",
        "| Group | Passed | Total | Pass rate |",
        "|---|---:|---:|---:|",
    ]
    for group, stats in report.by_group.items():
        lines.append(
            f"| {group} | {int(stats['passed'])} | {int(stats['total'])} | {stats['pass_rate']:.1%} |"
        )
    lines.extend(["", "## Failures", ""])
    failed = [case for case in report.cases if not case.passed]
    if not failed:
        lines.append("No failing cases.")
    else:
        for case in failed:
            lines.append(f"### {case.case_id}")
            lines.append("")
            lines.append(f"- Prompt: {case.prompt}")
            if case.error:
                lines.append(f"- Error: {case.error}")
            for check in case.checks:
                if not check.passed:
                    lines.append(f"- Failed `{check.name}`: {check.detail}")
            lines.append("")
    return "\n".join(lines).rstrip() + "\n"
