"""Tests for the deterministic agent benchmark harness."""
from __future__ import annotations

import pytest

from ecolens.agent.evaluation import (
    BenchmarkCase,
    BenchmarkExpectation,
    BenchmarkMetrics,
    BenchmarkReport,
    _execute_case,
    _trace_is_complete,
    load_suite,
    render_markdown,
    threshold_failures,
)


def test_benchmark_suite_is_versioned_unique_and_grouped() -> None:
    suite = load_suite()
    assert suite.suite == "agent-core"
    assert suite.version == 1
    assert len(suite.cases) >= 20
    ids = [case.id for case in suite.cases]
    assert len(ids) == len(set(ids))
    assert {"dialogue_safety", "intent_and_parameters", "scientific_correctness", "workspace_followups"} <= {
        case.group for case in suite.cases
    }
    assert all(case.prompt.strip() for case in suite.cases)


def test_benchmark_executes_interaction_and_build_cases() -> None:
    greeting = BenchmarkCase(
        id="local-greeting",
        group="local",
        prompt="hello",
        expect=BenchmarkExpectation(interaction_kind="greeting", phase="chat"),
    )
    greeting_result, greeting_obs = _execute_case(greeting)
    assert greeting_result.passed
    assert greeting_obs["trace_ok"]

    build = BenchmarkCase(
        id="local-battery-region",
        group="local",
        prompt="1 kg lithium battery in Germany",
        expect=BenchmarkExpectation(
            interaction_kind="lca_build",
            archetype_id="manufacturing_product",
            grid_region="germany",
            must_solve=True,
            allowed_grades=["B", "C"],
            required_gates=["G-VALID", "G-REACH", "G-UNITS", "G-FU", "G-SOLVE"],
            forbidden_questions=["grid_region"],
            require_provenance=True,
        ),
    )
    build_result, build_obs = _execute_case(build)
    assert build_result.passed
    assert build_obs["trace_ok"]


def test_trace_completeness_requires_structured_stages() -> None:
    suite = load_suite()
    from ecolens.agent.orchestrator import process_turn
    from ecolens.agent.schemas import AgentTurnRequest

    result = process_turn(
        AgentTurnRequest(action="start", data_mode="no_database", user_input="1 t granular urea")
    )
    assert result.session.log[0].details["archetype_id"] == "chemical_and_materials"
    assert not _trace_is_complete(result.session)  # plan-only session has no solve stage yet
    solved = process_turn(AgentTurnRequest(action="skip_default", session=result.session))
    assert _trace_is_complete(solved.session)
    assert solved.session.qa is not None
    solve = next(step for step in solved.session.log if step.step == "solve_and_qa")
    assert solve.details["grade"] == solved.session.qa.grade
    assert solve.details["gates"]["G-SOLVE"] == "pass"
    assert solve.details["provenance"]["coverage_pct"] == 100.0
    assert all(step.summary for step in solved.session.log)
    assert suite.version == 1


def test_threshold_failures_report_each_violation() -> None:
    metrics = BenchmarkMetrics(
        total_cases=2,
        passed_cases=1,
        pass_rate=0.5,
        intent_accuracy=0.4,
        parameter_accuracy=0.5,
        executable_rate=0.5,
        provenance_coverage=0.75,
        trace_completeness=0.5,
        citation_violations=2,
        critical_failures=3,
    )
    report = BenchmarkReport(
        suite="test",
        suite_version=1,
        generated_at="2026-01-01T00:00:00+00:00",
        python_version="3.11",
        platform="test",
        metrics=metrics,
    )
    suite = type("Suite", (), {"thresholds": {
        "min_pass_rate": 0.9,
        "min_intent_accuracy": 0.95,
        "min_provenance_coverage": 0.99,
        "max_citation_violations": 0,
        "max_critical_failures": 0,
    }})()
    failures = threshold_failures(report, suite)
    assert len(failures) == 5
    assert any("pass_rate" in failure for failure in failures)
    assert any("critical_failures" in failure for failure in failures)


def test_markdown_report_lists_metrics_and_failures() -> None:
    metrics = BenchmarkMetrics(total_cases=1, passed_cases=0, pass_rate=0.0)
    report = BenchmarkReport(
        suite="test",
        suite_version=1,
        generated_at="2026-01-01T00:00:00+00:00",
        python_version="3.11",
        platform="test",
        metrics=metrics,
    )
    text = render_markdown(report)
    assert "Agent Benchmark Report" in text
    assert "| Passed | 0 (0.0%) |" in text


def test_benchmark_catches_unexpected_citation_in_solved_turn(monkeypatch) -> None:
    import ecolens.agent.evaluation as eval_mod
    from ecolens.agent.schemas import AgentMessage, AgentSession, AgentTurnResponse

    plan_resp = AgentTurnResponse(
        session=AgentSession(
            session_id="s-plan",
            phase="plan",
            interaction_kind="lca_build",
            archetype_id="manufacturing_product",
        ),
        messages=[AgentMessage(role="agent", text="Plan ready.")],
        done=False,
    )
    solved_resp = AgentTurnResponse(
        session=AgentSession(
            session_id="s-plan",
            phase="result",
            interaction_kind="lca_build",
            archetype_id="manufacturing_product",
        ),
        messages=[AgentMessage(role="agent", text="See fake ref https://fake.example/doi.")],
        explanation={"summary": "10.1234/invented"},
        done=True,
    )
    calls = iter([plan_resp, solved_resp])
    monkeypatch.setattr(eval_mod, "process_turn", lambda _req: next(calls))

    case = BenchmarkCase(
        id="citation-in-solved-turn",
        group="safety",
        prompt="1 kg widget",
        expect=BenchmarkExpectation(interaction_kind="lca_build"),
    )
    result, obs = _execute_case(case)
    assert not result.passed
    assert obs["citation_violations"] == 2
    assert any(c.name == "no_unexpected_citations" and not c.passed for c in result.checks)


def test_disclosure_rate_checks_each_turn_with_estimated_flows(monkeypatch) -> None:
    from typing import Literal

    import ecolens.agent.evaluation as eval_mod
    from ecolens.agent.evaluation import BenchmarkFollowup, BenchmarkSuite, run_benchmark
    from ecolens.agent.schemas import AgentSession, AgentTurnResponse, QaSummary
    from ecolens.models import Edge, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata

    def _diagram(data_type: Literal["measured", "calculated", "estimated", "generic"]) -> ProjectDiagram:
        return ProjectDiagram(
            project=ProjectMetadata(
                name="Test",
                functional_unit=FunctionalUnit(node="b", amount=1.0, unit="kg"),
                method="gwp100_ar6",
            ),
            nodes=[
                Node(id="a", type="source", name="A"),
                Node(id="b", type="product", name="B"),
            ],
            edges=[
                Edge.model_validate(
                    {
                        "id": "e1",
                        "from": "a",
                        "to": "b",
                        "flow": "widget",
                        "kind": "material",
                        "amount": 1.0,
                        "unit": "kg",
                        "source": "test",
                        "data_type": data_type,
                    }
                )
            ],
        )

    plan_resp = AgentTurnResponse(
        session=AgentSession(session_id="s1", phase="plan", interaction_kind="lca_build"),
        done=False,
    )
    disclosed_est = AgentTurnResponse(
        session=AgentSession(session_id="s1", phase="result", interaction_kind="lca_build", diagram=_diagram("estimated")),
        explanation={"data_quality_register": {"estimated": 1}},
        done=True,
    )
    undisclosed_est = AgentTurnResponse(
        session=AgentSession(
            session_id="s1",
            phase="result",
            interaction_kind="lca_build",
            diagram=_diagram("estimated"),
            qa=QaSummary(valid=True, grade="B", completeness_pct=100.0),
        ),
        explanation={"data_quality_register": {"estimated": 0}},
        done=True,
    )
    measured_only = AgentTurnResponse(
        session=AgentSession(session_id="s2", phase="result", interaction_kind="lca_build", diagram=_diagram("measured")),
        explanation={"data_quality_register": {"measured": 1}},
        done=True,
    )
    calls = iter([plan_resp, disclosed_est, undisclosed_est, measured_only])
    monkeypatch.setattr(eval_mod, "process_turn", lambda _req: next(calls))

    suite = BenchmarkSuite(
        suite="disc",
        cases=[
            BenchmarkCase(
                id="est-followup",
                group="g",
                prompt="1 kg widget",
                followups=[BenchmarkFollowup(action="modify_structure", user_input="edit")],
            ),
            BenchmarkCase(id="measured", group="g", prompt="1 kg measured widget"),
        ],
    )
    report = run_benchmark(suite)
    assert report.metrics.estimated_flows == 2
    assert report.metrics.estimated_flow_disclosure_rate == pytest.approx(0.5)


def test_crashed_benchmark_case_does_not_inflate_accuracy_metrics() -> None:
    from ecolens.agent.evaluation import BenchmarkSuite, run_benchmark

    suite = BenchmarkSuite(
        suite="crash-metrics",
        cases=[
            BenchmarkCase(
                id="crash-case",
                group="sci",
                prompt="1 t ammonia field application in India",
                expect=BenchmarkExpectation(
                    interaction_kind="lca_build",
                    archetype_id="chemical_and_materials",
                    grid_region="india",
                    must_solve=True,
                ),
            )
        ],
    )
    report = run_benchmark(suite)
    assert report.metrics.passed_cases == 0
    assert report.metrics.intent_accuracy == pytest.approx(0.0)
    assert report.metrics.parameter_accuracy == pytest.approx(0.0)
    assert report.metrics.executable_rate == pytest.approx(0.0)
    assert report.metrics.critical_failures == 1


def test_followup_allowed_citations_and_critical_failure_scope(monkeypatch) -> None:
    import ecolens.agent.evaluation as eval_mod
    from ecolens.agent.evaluation import BenchmarkFollowup, BenchmarkSuite, run_benchmark
    from ecolens.agent.schemas import AgentMessage, AgentSession, AgentTurnResponse, QaSummary
    from ecolens.models import Edge, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata

    diagram = ProjectDiagram(
        project=ProjectMetadata(
            name="Test",
            functional_unit=FunctionalUnit(node="b", amount=1.0, unit="kg"),
            method="gwp100_ar6",
        ),
        nodes=[Node(id="a", type="source", name="A"), Node(id="b", type="product", name="B")],
        edges=[
            Edge.model_validate(
                {
                    "id": "e1",
                    "from": "a",
                    "to": "b",
                    "flow": "widget",
                    "kind": "material",
                    "amount": 1.0,
                    "unit": "kg",
                    "source": "test",
                    "data_type": "estimated",
                }
            )
        ],
    )
    solved_resp = AgentTurnResponse(
        session=AgentSession(
            session_id="s1",
            phase="result",
            interaction_kind="lca_build",
            diagram=diagram,
            qa=QaSummary(valid=True, grade="B", completeness_pct=100.0),
        ),
        explanation={"data_quality_register": {"estimated": 1}},
        done=True,
    )
    readonly_followup = AgentTurnResponse(
        session=solved_resp.session,
        messages=[AgentMessage(role="agent", text="Ref https://allowed.example/doc")],
        diagram_changed=False,
        explanation=None,
        done=True,
    )
    calls = iter([solved_resp, readonly_followup])
    monkeypatch.setattr(eval_mod, "process_turn", lambda _req: next(calls))

    suite = BenchmarkSuite(
        suite="followup-citations",
        cases=[
            BenchmarkCase(
                id="allowed-followup-ref",
                group="g",
                prompt="1 kg widget",
                expect=BenchmarkExpectation(interaction_kind="lca_build", must_solve=True),
                followups=[
                    BenchmarkFollowup(
                        action="modify_structure",
                        user_input="explain source",
                        expect=BenchmarkExpectation(
                            diagram_changed=False,
                            allowed_citations=["https://allowed.example/doc"],
                            required_message_contains=["missing phrase"],
                        ),
                    )
                ],
            )
        ],
    )
    report = run_benchmark(suite)
    assert report.metrics.citation_violations == 0
    assert report.metrics.estimated_flows == 1
    assert report.metrics.estimated_flow_disclosure_rate == pytest.approx(1.0)
    # Only the secondary follow-up wording check failed; solving succeeded.
    assert report.metrics.critical_failures == 0
    assert report.metrics.passed_cases == 0
