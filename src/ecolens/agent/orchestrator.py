from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from ecolens import config
from ecolens.agent import tools
from ecolens.agent.repair import repair_diagram
from ecolens.agent.dbmatch import rank_db_candidates
from ecolens.agent.explain import explain_calculation
from ecolens.agent.flowsheet import synthesize_flowsheet
from ecolens.agent.followup import (
    answer_result_question,
    format_impact_delta,
    try_parse_followup_edit,
)
from ecolens.agent.grounding import evaluate_interaction, search_glossary
from ecolens.agent.intent import parse_intent
from ecolens.agent.llm import emergency_decompose_prompt
from ecolens.agent.loader import load_agent_strings, load_archetypes, load_playbooks
from ecolens.agent.multihop import discover_multihop_plan
from ecolens.agent.planner import apply_plan_edit, build_pipeline_plan
from ecolens.agent.qa import run_qa_gates
from ecolens.agent.questions import build_question_queue, check_soft_range, next_pending_question
from ecolens.agent.review import measurement_priorities, merge_rebuild
from ecolens.agent.resolver import numeric_value, resolve_session_parameters
from ecolens.agent.schemas import (
    AgentMessage,
    AgentSession,
    AgentTurnRequest,
    AgentTurnResponse,
    Answer,
    ArchetypeSpec,
    BoundaryDraft,
    GoalDraft,
    PlaybookSpec,
    Question,
    StepLog,
)
from ecolens.agent.structure import apply_structure_edit, plan_to_diagram, reingest_user_diagram
from ecolens.databases import DatabaseStore


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_specs(session: AgentSession) -> tuple[ArchetypeSpec, Optional[PlaybookSpec]]:
    archetypes = load_archetypes()
    playbooks = load_playbooks()
    arch = archetypes.get(session.archetype_id) or archetypes.get("manufacturing_product") or next(iter(archetypes.values()))
    pb = playbooks.get(session.playbook_id) if session.playbook_id else None
    return arch, pb


def _upsert_answer(session: AgentSession, ans: Answer) -> None:
    new_ans = ans.model_copy(update={"ts": ans.ts or _now_iso()})
    filtered = [a for a in session.answers if a.qid != new_ans.qid]
    filtered.append(new_ans)
    session.answers = filtered


def _trace_result_details(
    session: AgentSession,
    diagram,
    qa,
    *,
    repair_count: int = 0,
    validation_error_count: int = 0,
) -> dict[str, Any]:
    """Build serializable, reviewable outcome details for the execution trace."""
    gates = {g.id: g.status for g in qa.gates} if qa else {}
    status_counts = {"pass": 0, "warn": 0, "fail": 0, "na": 0}
    for gate_status in gates.values():
        status_counts[gate_status] = status_counts.get(gate_status, 0) + 1
    edge_count = len(diagram.edges) if diagram is not None else 0
    with_source_and_type = sum(
        1
        for e in (diagram.edges if diagram is not None else [])
        if (e.source or "").strip() and bool(e.data_type)
    )
    data_type_counts = {"measured": 0, "calculated": 0, "estimated": 0, "generic": 0}
    for e in (diagram.edges if diagram is not None else []):
        dtype = (e.data_type or "generic").lower()
        data_type_counts[dtype] = data_type_counts.get(dtype, 0) + 1
    solve_details = next((g.details for g in (qa.gates if qa else []) if g.id == "G-SOLVE" and g.details), {})
    return {
        "grade": qa.grade if qa else "Blocked",
        "valid": bool(qa.valid) if qa else False,
        "completeness_pct": float(qa.completeness_pct) if qa else 0.0,
        "gate_status_counts": status_counts,
        "gates": gates,
        "reason_count": len(qa.reasons) if qa else 0,
        "node_count": len(diagram.nodes) if diagram is not None else 0,
        "edge_count": edge_count,
        "assumption_count": len(session.assumptions),
        "resolved_flow_count": len(session.resolved),
        "repair_count": repair_count,
        "validation_error_count": validation_error_count,
        "provenance": {
            "edges_with_source_and_type": with_source_and_type,
            "coverage_pct": round((with_source_and_type / edge_count) * 100.0, 2) if edge_count else 0.0,
            "effective_count": len([e for e in (diagram.edges if diagram is not None else []) if bool(e.formula) or abs(float(e.amount)) > 0.0]),
            **data_type_counts,
        },
        "impact": {
            "total": solve_details.get("total_impact"),
            "per_unit": solve_details.get("impact_per_unit"),
            "unit": solve_details.get("unit"),
        } if solve_details else {},
    }


def _trace_status(qa) -> str:
    if qa is None or not qa.valid:
        return "fail"
    if any(g.status in {"warn", "fail"} for g in qa.gates):
        return "warn"
    return "ok"


def _finish_build_and_solve(
    session: AgentSession,
    arch: ArchetypeSpec,
    pb: Optional[PlaybookSpec],
    *,
    messages: list[AgentMessage],
    store: Optional[DatabaseStore] = None,
    use_existing_diagram: bool = False,
) -> tuple[Optional[dict[str, Any]]]:
    t0 = time.perf_counter()
    strings = load_agent_strings("en")
    msg_map = strings.get("messages", {})

    outcome = resolve_session_parameters(session, arch, pb, store=store)
    session.assumptions = outcome.assumptions
    session.resolved = outcome.resolved_flows
    session.boundary.region = outcome.boundary_region
    session.boundary.scope = outcome.boundary_scope
    session.db_candidates = outcome.db_candidates if session.data_mode == "hybrid" else []
    session.selected_db_ref = outcome.selected_db_ref if session.data_mode == "hybrid" else None

    if not use_existing_diagram or session.diagram is None:
        if session.plan is None:
            intent = parse_intent(session.prompt, explicit_data_mode=session.data_mode)
            session.plan = build_pipeline_plan(intent, arch, pb)
        raw_diagram = plan_to_diagram(session, session.plan, arch, pb, outcome, store=store)
    else:
        raw_diagram = session.diagram
        session.boundary.region = raw_diagram.project.grid_region or config.default_grid_region() or "global_average"
        session.boundary.scope = raw_diagram.project.scope or session.boundary.scope
        session.boundary.method = raw_diagram.project.method
        session.functional_unit.amount = raw_diagram.project.functional_unit.amount
        session.functional_unit.unit = raw_diagram.project.functional_unit.unit

    repaired, val_report, rep_logs = repair_diagram(raw_diagram)
    session.diagram = repaired
    session.log.extend(rep_logs)

    explanation: Optional[dict[str, Any]] = None
    if val_report.valid:
        try:
            calc_res = tools.calculate_project(repaired)
            qa = run_qa_gates(session, repaired, playbook=pb, validation=val_report, calculation=calc_res, store=store)
            session.qa = qa
            session.phase = "result" if qa.valid else "verify"
            if not qa.valid:
                messages.append(AgentMessage(role="agent", text="Review required: " + "; ".join(qa.reasons)))
                return (None,)
            explanation = explain_calculation(session, repaired, calc_res, qa, archetype=arch, playbook=pb)
            messages.append(
                AgentMessage(
                    role="agent",
                    text=explanation["headline"],
                )
            )
            if explanation.get("detailed_points"):
                messages.append(
                    AgentMessage(
                        role="agent",
                        text="\n".join(f"• {pt}" for pt in explanation["detailed_points"]),
                    )
                )
        except Exception as exc:
            qa = run_qa_gates(session, repaired, playbook=pb, validation=val_report, calculation=None, store=store, run_mc=False)
            session.qa = qa
            session.phase = "verify"
            messages.append(
                AgentMessage(
                    role="agent",
                    text=msg_map.get("blocked", "Calculation paused: {issues}").format(issues=str(exc)),
                )
            )
    else:
        qa = run_qa_gates(session, repaired, playbook=pb, validation=val_report, calculation=None, store=store, run_mc=False)
        session.qa = qa
        session.phase = "verify"
        err_txt = "; ".join(i.message for i in val_report.issues if i.severity == "error")
        messages.append(
            AgentMessage(
                role="agent",
                text=msg_map.get("blocked", "Model needs fixes before calculation: {issues}").format(issues=err_txt),
            )
        )

    session.log.append(
        StepLog(
            step="solve_and_qa",
            summary=f"Phase={session.phase}, grade={session.qa.grade if session.qa else 'Blocked'}",
            ms=int((time.perf_counter() - t0) * 1000),
            phase=session.phase,
            status=_trace_status(session.qa),  # type: ignore[arg-type]
            details=_trace_result_details(
                session,
                session.diagram,
                session.qa,
                repair_count=len(rep_logs),
                validation_error_count=len([i for i in val_report.issues if i.severity == "error"]),
            ),
        )
    )
    return (explanation,)


def process_turn(
    request: AgentTurnRequest, *, store: Optional[DatabaseStore] = None,
) -> AgentTurnResponse:
    """Bind questions, edits and analysis to the supplied working copy."""
    current = request.session
    if current and request.user_input and request.action == "modify_structure" and request.user_input.lower().startswith(("what if ", "if we ", "if i ")):
        import re
        if re.search(r"\band\s+(?:switch|change|reduce|increase|scale|add|remove|set|use|replace|cut|double|halve)\b", request.user_input.lower()):
            return AgentTurnResponse(session=current, messages=[AgentMessage(role="agent", text="Please preview one change at a time. Nothing was applied.")], question=current.pending_question)
    if current and request.action == "modify_structure" and current.pending_question and request.user_input:
        import re
        pending = current.pending_question
        value = request.user_input.strip()
        if pending.type in {"number", "range"}:
            match = re.fullmatch(r"([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+))\s*([a-zA-Z0-9%/²³]*)", value)
            if match:
                from ecolens.data_io.importers import parse_locale_float

                typed = match[2]
                unit = next((u for u in pending.unit_options if u.lower() == typed.lower()), typed or None)
                request = request.model_copy(
                    update={
                        "action": "answer",
                        "answer": Answer(qid=pending.id, value=parse_locale_float(match[1]), unit=unit),
                    }
                )
        elif pending.type == "choice":
            choice = next((c for c in pending.choices if value.lower() in {c.id.lower(), c.label.lower()}), None)
            if choice:
                request = request.model_copy(update={"action": "answer", "answer": Answer(qid=pending.id, value=choice.id)})
    if current and request.action == "answer" and current.pending_question:
        # The question id is the authoritative key; a client cannot answer a
        # different hidden question by changing the payload id.
        pending = current.pending_question
        if request.answer and request.answer.qid != pending.id:
            raise ValueError("This question changed. Review the current input and try again.")
    if current and request.action == "modify_structure" and request.user_input and current.diagram:
        text = request.user_input.lower()
        if "measure next" in text or "measure first" in text:
            request = request.model_copy(update={"action": "measure_next"})
    if current and request.diagram is not None and current.phase in {"result", "verify"}:
        current = current.model_copy(deep=True)
        if current.diagram != request.diagram:
            current.diagram = request.diagram.model_copy(deep=True)
            current.qa = None
            if request.action in {"modify_structure", "chat", "measure_next"}:
                _, pb = _load_specs(current)
                current.qa = run_qa_gates(current, current.diagram, playbook=pb, run_mc=False, store=store)
        request = request.model_copy(update={"session": current})
    before = current.diagram if current else None
    if current and request.action == "measure_next":
        if before is None or not current.qa or not current.qa.valid:
            raise ValueError("Resolve blocking model checks before ranking measurements.")
        priorities = measurement_priorities(current)
        text = ("Ranked by the change in your result when varying one input at a time. These are sensitivity tests, not probabilities."
                if priorities else "No sensitive inputs with usable ranges found. Check missing inventory or add parameter bounds.")
        arch, pb = _load_specs(current)
        return AgentTurnResponse(session=current, measurements=priorities, messages=[AgentMessage(role="agent", text=text)],
                                 review_questions=build_question_queue(current, arch, pb),
                                 explanation=explain_calculation(current, before, tools.calculate_project(before), current.qa, archetype=arch, playbook=pb))
    if current:
        arch, pb = _load_specs(current)
        available = {q.id: q for q in (pb.questions if pb else current.dynamic_questions or arch.questions)}
        for answer in ([request.answer] if request.answer else []) + request.answers_batch:
            question = available.get(answer.qid)
            if not question:
                raise ValueError(f"Unknown question: {answer.qid}")
            if answer.value == "__unsure__" and question.default:
                continue
            if question.type in {"number", "range"}:
                numeric_value(question, answer)
            elif question.type == "choice" and answer.value not in [c.id for c in question.choices]:
                raise ValueError(f"Choose a listed option: {question.text}")
    result = _dispatch_turn(request, store=store)
    session = result.session
    if session.plan and not any(s.step == "autonomous_flowsheet" for s in session.log):
        arch, pb = _load_specs(session)
        result.review_questions = build_question_queue(session, arch, pb)
    after = session.diagram
    changed = (
        result.diagram is not None and result.qa is not None
        and (after != before or (current is not None and current.phase in {"plan", "questions"}))
        and request.action not in {"chat", "clone_scenario", "measure_next", "recheck_user_diagram"}
    )
    result.diagram_changed = changed
    if current and request.diagram is not None and request.session and result.qa and not changed and result.qa.valid and not result.explanation:
        arch, pb = _load_specs(current)
        result.explanation = explain_calculation(current, request.diagram, tools.calculate_project(request.diagram), result.qa,
                                                 archetype=arch, playbook=pb)
    return result


def _dispatch_turn(
    request: AgentTurnRequest,
    *,
    store: Optional[DatabaseStore] = None,
) -> AgentTurnResponse:
    """Stateless turn handler executing one workflow transition and returning updated AgentSession."""
    strings = load_agent_strings("en")
    msg_map = strings.get("messages", {})
    messages: list[AgentMessage] = []

    if request.action in {"start", "clarify"} or request.session is None:
        prompt = (request.user_input or (request.session.prompt if request.session else "") or "").strip()
        explicit_mode = request.data_mode or (request.session.data_mode if request.session else None)
        t0 = time.perf_counter()
        archetypes = load_archetypes()
        playbooks = load_playbooks()
        intent = parse_intent(
            prompt or "hi",
            explicit_data_mode=explicit_mode,
            archetypes=archetypes,
            playbooks=playbooks,
        )
        arch = archetypes[intent.archetype_id]
        pb = playbooks.get(intent.playbook_id) if intent.playbook_id else None

        db_cands = []
        if intent.data_mode == "hybrid" and prompt:
            seeds = pb.db_seeds if (pb and pb.db_seeds) else arch.db_seeds
            seed_queries = [q for s in seeds for q in s.queries]
            queries = [intent.product_name] if (pb is None and intent.product_name) else (seed_queries or [intent.product_name])
            db_cands = rank_db_candidates(
                queries,
                data_mode="hybrid",
                prefer_unit=intent.functional_unit.unit,
                store=store,
                limit=5,
            )
            if not db_cands and pb is None and seed_queries and (intent.archetype_trigger_score > 0 or intent.bom_id):
                db_cands = rank_db_candidates(
                    seed_queries,
                    data_mode="hybrid",
                    prefer_unit=intent.functional_unit.unit,
                    store=store,
                    limit=5,
                )

        # Layer 1: Strict Intent & Grounding Gate (greetings, glossary Q&A, clarify, imaginary rejection)
        gate = evaluate_interaction(
            prompt,
            intent,
            db_hits_count=len(db_cands),
            allow_online_wiki=config.allow_online_grounding(),
        )
        if gate.kind in {"greeting", "glossary_qa", "reject_imaginary"}:
            session = AgentSession(
                session_id=request.session.session_id if request.session else str(uuid.uuid4()),
                phase="chat",
                data_mode=intent.data_mode,
                prompt=intent.prompt,
                archetype_id=arch.id,
                interaction_kind=gate.kind,
                clarify_options=["1 m2 solar PV panel", "1 kg CEM I cement", "1 kg gold mining", "1 item cotton shirt"],
                log=[
                    StepLog(
                        step="intent_gate",
                        summary=f"Handled as {gate.kind} (no LCA fabricated).",
                        ms=int((time.perf_counter() - t0) * 1000),
                        phase="chat",
                        status="info",
                        details={
                            "interaction_kind": gate.kind,
                            "prompt_length": len(prompt),
                            "clarify_option_count": 4,
                        },
                    )
                ],
            )
            messages.append(AgentMessage(role="agent", text=gate.reply))
            return AgentTurnResponse(session=session, messages=messages, done=False)

        if gate.kind == "clarify":
            session = AgentSession(
                session_id=request.session.session_id if request.session else str(uuid.uuid4()),
                phase="clarify",
                data_mode=intent.data_mode,
                prompt=intent.prompt,
                archetype_id=arch.id,
                interaction_kind="clarify",
                clarify_options=gate.clarify_options,
                log=[
                    StepLog(
                        step="intent_gate",
                        summary=f"Requested clarification ({len(gate.clarify_options)} options).",
                        ms=int((time.perf_counter() - t0) * 1000),
                        phase="clarify",
                        status="info",
                        details={
                            "interaction_kind": "clarify",
                            "prompt_length": len(prompt),
                            "clarify_option_count": len(gate.clarify_options),
                            "clarify_options": list(gate.clarify_options),
                        },
                    )
                ],
            )
            messages.append(AgentMessage(role="agent", text=gate.reply))
            return AgentTurnResponse(session=session, messages=messages, done=False)

        # Layer 2: Multi-Hop DB Exchange Planner (when Hybrid and no specialized playbook)
        dynamic_questions: list[Question] = []
        multihop_exchanges: list[dict[str, Any]] = []
        selected_db_ref = None
        mh_plan = None
        llm_usage: dict[str, Any] = {}
        db_variant = any(
            k in prompt.lower()
            for k in ("slag", "blast furnace", "fly ash", "cem ii", "cem iii", "portland", "pozzolan")
        )
        if pb is None and (intent.bom_id is None or db_variant) and intent.data_mode == "hybrid":
            mh_plan = discover_multihop_plan(intent, data_mode="hybrid", store=store)

        auto_diagram = None
        if mh_plan is not None:
            from ecolens.agent.schemas import PipelinePlan

            plan = PipelinePlan(
                title=f"{intent.product_name.title()} ({mh_plan.anchor.db_id})",
                product_name=intent.product_name,
                blueprint_id=intent.scope or arch.blueprint_id,
                stages=mh_plan.stages,
                approved=False,
                rationale=mh_plan.rationale,
            )
            dynamic_questions = mh_plan.questions
            multihop_exchanges = [ex.model_dump() for ex in mh_plan.exchanges]
            selected_db_ref = mh_plan.anchor
            plan_summary = f"Multi-hop DB exchange plan from '{mh_plan.anchor.name}' ({len(mh_plan.exchanges)} exchanges, {len(dynamic_questions)} dynamic Qs)."
        else:
            fs_res = None
            if (
                pb is None
                and intent.bom_id is None
                and gate.kind == "lca_build"
                and config.agent_provider() != "none"
            ):
                fs_res = synthesize_flowsheet(
                    prompt,
                    product_name=intent.product_name,
                    fu_amount=float(intent.functional_unit.amount),
                    fu_unit=intent.functional_unit.unit,
                    scope=intent.scope,
                    grid_region=intent.grid_region,
                    data_mode=intent.data_mode,
                    store=store,
                )
            if fs_res is not None:
                plan = fs_res.plan
                auto_diagram = fs_res.diagram
                llm_usage = fs_res.usage
                plan_summary = (
                    f"Autonomous flowsheet ({len(fs_res.diagram.nodes)} nodes, "
                    f"{fs_res.db_links} DB link(s), {len(fs_res.proxy_inputs)} proxy input(s))."
                )
            else:
                plan = build_pipeline_plan(intent, arch, pb)
                plan_summary = f"Matched {pb.id if pb else arch.id} ({intent.data_mode}); drafted {len(plan.stages)} stages."
                # Emergency Tier-2 LLM escalation ONLY when nothing deterministic had specialized stages,
                # the prompt is not a greeting/glossary/imaginary question, and a provider is configured.
                if (
                    pb is None
                    and intent.bom_id is None
                    and not intent.operations
                    and intent.archetype_trigger_score == 0
                    and gate.kind == "lca_build"
                ):
                    tier2 = emergency_decompose_prompt(prompt, data_mode=intent.data_mode)
                    if tier2 and tier2.get("valid_lca") is False:
                        reason = tier2.get("rejection_reason") or "does not represent a verifiable physical product."
                        session = AgentSession(
                            session_id=str(uuid.uuid4()),
                            phase="chat",
                            data_mode=intent.data_mode,
                            prompt=intent.prompt,
                            archetype_id=arch.id,
                            interaction_kind="reject_imaginary",
                            llm_usage=tier2.get("usage") or {},
                        )
                        messages.append(AgentMessage(role="agent", text=f"I cannot model '{intent.product_name}': {reason}"))
                        return AgentTurnResponse(session=session, messages=messages, done=False)
                    if tier2 and tier2.get("valid_lca") is True and tier2.get("stages"):
                        llm_usage = tier2.get("usage") or {}
                        sinks = [s for s in plan.stages if s.node_type in {"product", "environment"}]
                        plan = plan.model_copy(
                            update={
                                "title": tier2["title"],
                                "stages": list(tier2["stages"]) + sinks,
                                "rationale": (
                                    "Decomposed via emergency Tier-2 LCA planner "
                                    f"({llm_usage.get('provider', 'llm')}/{llm_usage.get('model', 'model')}, "
                                    f"{llm_usage.get('total_tokens', 0)} tokens)."
                                ),
                            }
                        )
                        plan_summary = f"Emergency Tier-2 plan ({len(plan.stages)} stages)."

        step_name = "autonomous_flowsheet" if auto_diagram is not None else "intent_and_plan"
        session = AgentSession(
            session_id=str(uuid.uuid4()),
            phase="plan",
            data_mode=intent.data_mode,
            prompt=intent.prompt,
            archetype_id=arch.id,
            playbook_id=pb.id if pb else None,
            playbook_version=pb.version if pb else None,
            goal=GoalDraft(reasons_for_study=f"Model LCA of {intent.product_name}"),
            functional_unit=intent.functional_unit,
            boundary=BoundaryDraft(
                scope=intent.scope,
                region=intent.grid_region,
                method=pb.defaults.method if pb else arch.defaults.method,
                headline_category=pb.defaults.headline_category if pb else arch.defaults.headline_category,
            ),
            plan=plan,
            db_candidates=db_cands,
            selected_db_ref=selected_db_ref,
            diagram=auto_diagram,
            dynamic_questions=dynamic_questions,
            multihop_exchanges=multihop_exchanges,
            interaction_kind="lca_build",
            llm_usage=llm_usage,
            log=[
                StepLog(
                    step=step_name,
                    summary=plan_summary,
                    ms=int((time.perf_counter() - t0) * 1000),
                    phase="plan",
                    status="ok",
                    details={
                        "archetype_id": arch.id,
                        "archetype_title": arch.title,
                        "playbook_id": pb.id if pb else None,
                        "playbook_version": pb.version if pb else None,
                        "data_mode": intent.data_mode,
                        "product_name": intent.product_name,
                        "functional_unit": intent.functional_unit.model_dump(),
                        "scope": intent.scope,
                        "grid_region": intent.grid_region,
                        "stage_count": len(plan.stages),
                        "db_candidate_count": len(db_cands),
                        "dynamic_question_count": len(dynamic_questions),
                        "multihop_exchange_count": len(multihop_exchanges),
                        "llm_provider": llm_usage.get("provider") if llm_usage else None,
                    },
                )
            ],
        )

        messages.append(
            AgentMessage(
                role="agent",
                text=msg_map.get("understood", "I understood: {product} ({archetype_title}).").format(
                    product=intent.product_name,
                    archetype_title=arch.title,
                ),
            )
        )
        if session.data_mode == "no_database":
            messages.append(
                AgentMessage(
                    role="agent",
                    text=msg_map.get("no_db_honored", "Database lookup is disabled for this session."),
                )
            )
        elif not db_cands:
            messages.append(
                AgentMessage(
                    role="agent",
                    text=msg_map.get("not_in_db_fallback", "No exact DB match found; planned a custom pipeline."),
                )
            )
        if auto_diagram is not None:
            messages.append(
                AgentMessage(
                    role="agent",
                    text=(
                        f"I synthesized a custom multi-step flowsheet ({len(plan.stages)} stages) "
                        f"via {llm_usage.get('provider', 'llm')}/{llm_usage.get('model', 'model')}. "
                        "Click 'Build Now' or 'Refine Inputs & Parameters' to solve and QA-check it."
                    ),
                )
            )
        else:
            messages.append(
                AgentMessage(
                    role="agent",
                    text=msg_map.get("plan_intro", "Here is the pipeline ({stage_count} stages):").format(
                        stage_count=len(plan.stages)
                    ),
                )
            )
        return AgentTurnResponse(session=session, messages=messages, done=False)

    # Continuing existing session
    session = request.session.model_copy(deep=True)
    arch, pb = _load_specs(session)

    if request.action == "set_data_mode":
        new_mode = request.data_mode or ("no_database" if session.data_mode == "hybrid" else "hybrid")
        session.data_mode = new_mode
        if new_mode == "no_database":
            if session.multihop_exchanges:
                messages.append(AgentMessage(role="agent", text="This plan uses database exchange quantities. Start a new study without database lookup to replace them; the original is unchanged."))
                return AgentTurnResponse(session=request.session, messages=messages, question=session.pending_question)
            session.db_candidates = []
            session.selected_db_ref = None
            if session.diagram is not None:
                from ecolens.agent.schemas import StructureEditRequest

                stripped, _ch = apply_structure_edit(
                    session.diagram,
                    StructureEditRequest(operation="strip_db_links"),
                    data_mode="no_database",
                )
                session.diagram = stripped
            messages.append(
                AgentMessage(
                    role="agent",
                    text=msg_map.get("no_db_honored", "Switched to No Database mode."),
                )
            )
        else:
            messages.append(AgentMessage(role="agent", text="Switched to Hybrid (DB + Guided) mode."))
        if session.diagram is not None and session.phase in {"verify", "result"}:
            (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=True)
            return AgentTurnResponse(session=session, messages=messages, diagram=session.diagram, qa=session.qa,
                                     explanation=explanation, done=bool(session.qa and session.qa.valid))
        return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, done=False)

    if request.action == "edit_plan" and request.plan_edit is not None and session.plan is not None:
        if (request.plan_edit.operation in {"remove_stage", "replace_stages", "rename_stage"} and pb and pb.structure.nodes
                and (request.plan_edit.operation == "replace_stages" or any(s.id == request.plan_edit.stage_id for s in pb.default_stages))):
            raise ValueError("This stage is linked to playbook formulas. Build the model and edit its flows on the canvas instead.")
        if session.diagram and any(s.step == "autonomous_flowsheet" for s in session.log):
            from ecolens.agent.schemas import StructureEditRequest
            if request.plan_edit.operation == "replace_stages":
                raise ValueError("Edit stages individually on the canvas.")
            edit = StructureEditRequest.model_validate(request.plan_edit.model_dump())
            session.diagram, changes = apply_structure_edit(session.diagram, edit, data_mode=session.data_mode)
            if not changes:
                raise ValueError("Could not apply this stage edit to the proposed diagram.")
        session.plan = apply_plan_edit(session.plan, request.plan_edit)
        session.log.append(StepLog(step="edit_plan", summary=f"Applied {request.plan_edit.operation} ({len(session.plan.stages)} stages)."))
        messages.append(AgentMessage(role="agent", text=f"Updated lifecycle pipeline ({len(session.plan.stages)} stages). Confirm when ready to refine inputs."))
        return AgentTurnResponse(session=session, messages=messages, done=False)

    if request.action in {"approve_plan", "confirm_scope"}:
        if session.plan is not None:
            session.plan.approved = True
        # An autonomously synthesized flowsheet already has grounded nodes, edges & quantities:
        # solve it directly instead of replacing it with the generic 1-box archetype.
        if session.diagram is not None and any(step.step == "autonomous_flowsheet" for step in session.log):
            (explanation,) = _finish_build_and_solve(
                session, arch, pb, messages=messages, store=store, use_existing_diagram=True
            )
            return AgentTurnResponse(
                session=session,
                messages=messages,
                diagram=session.diagram,
                qa=session.qa,
                explanation=explanation,
                done=session.qa.valid if session.qa else False,
            )
        next_q = next_pending_question(session, arch, pb)
        if next_q is None:
            (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store)
            return AgentTurnResponse(
                session=session,
                messages=messages,
                diagram=session.diagram,
                qa=session.qa,
                explanation=explanation,
                done=session.qa.valid if session.qa else False,
            )
        session.phase = "questions"
        session.pending_question = next_q
        messages.append(AgentMessage(role="agent", text=next_q.text))
        return AgentTurnResponse(session=session, messages=messages, question=next_q, done=False)

    if request.action in {"answer", "skip_default", "answer_batch"}:
        incoming: list[Answer] = []
        skip_all_remaining = request.action == "skip_default" and request.answer is None and not request.answers_batch
        if request.answers_batch:
            incoming.extend(request.answers_batch)
        elif request.answer is not None:
            incoming.append(request.answer)

        all_qs = {q.id: q for q in (pb.questions if pb else (session.dynamic_questions or arch.questions))}
        for ans in incoming:
            q_obj = all_qs.get(ans.qid)
            if ans.value == "__unsure__" and q_obj and q_obj.default is not None:
                norm_ans = Answer(qid=ans.qid, value=q_obj.default.value, unit=q_obj.default.unit, origin="unsure")
                messages.append(
                    AgentMessage(
                        role="agent",
                        text=msg_map.get("assumption_logged", "Using documented default ({value}{unit_suffix}).").format(
                            value=norm_ans.value,
                            unit_suffix=f" {norm_ans.unit}" if norm_ans.unit else "",
                            assumption_id=f"A{len(session.assumptions) + 1}",
                            effect="high" if (q_obj.impact_rank <= 2) else "medium",
                        ),
                    )
                )
                _upsert_answer(session, norm_ans)
            else:
                if q_obj and q_obj.type in {"number", "range"}:
                    warn_txt = check_soft_range(q_obj, ans.value)
                    if warn_txt:
                        messages.append(AgentMessage(role="system", text=warn_txt))
                _upsert_answer(session, ans)

        if skip_all_remaining:
            while (rem_q := next_pending_question(session, arch, pb)) is not None:
                val = rem_q.default.value if rem_q.default is not None else ""
                unit_val = rem_q.default.unit if rem_q.default is not None else None
                _upsert_answer(session, Answer(qid=rem_q.id, value=val, unit=unit_val, origin="default"))
            next_q = None
        else:
            next_q = next_pending_question(session, arch, pb)

        if next_q is not None:
            session.phase = "questions"
            session.pending_question = next_q
            messages.append(AgentMessage(role="agent", text=next_q.text))
            return AgentTurnResponse(session=session, messages=messages, question=next_q, done=False)

        session.pending_question = None
        is_auto_flowsheet = session.diagram is not None and any(
            step.step == "autonomous_flowsheet" for step in session.log
        )
        (explanation,) = _finish_build_and_solve(
            session, arch, pb, messages=messages, store=store, use_existing_diagram=is_auto_flowsheet
        )
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action in {"change_answer", "rebuild"}:
        old = None
        if session.diagram and session.plan and not any(s.step == "autonomous_flowsheet" for s in session.log):
            previous = resolve_session_parameters(session, arch, pb, store=store)
            old, _, _ = repair_diagram(plan_to_diagram(session, session.plan, arch, pb, previous, store=store))
        if request.answer is not None:
            _upsert_answer(session, request.answer)
        if request.answers_batch:
            for ans in request.answers_batch:
                _upsert_answer(session, ans)
        session.log.append(StepLog(step="input_review", summary="Reviewed inputs: " + ", ".join(
            a.qid for a in ([request.answer] if request.answer else request.answers_batch))))
        session.pending_question = None
        is_auto_flowsheet = session.diagram is not None and any(
            step.step == "autonomous_flowsheet" for step in session.log
        )
        if old is not None and session.diagram and session.plan:
            revised = resolve_session_parameters(session, arch, pb, store=store)
            draft, _, _ = repair_diagram(plan_to_diagram(session, session.plan, arch, pb, revised, store=store))
            session.diagram = merge_rebuild(old, session.diagram, draft)
        (explanation,) = _finish_build_and_solve(
            session, arch, pb, messages=messages, store=store, use_existing_diagram=is_auto_flowsheet or old is not None
        )
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action == "chat":
        txt = (request.user_input or "").strip()
        if session.diagram is not None and txt:
            smart_reply = answer_result_question(session, session.diagram, txt, archetype=arch, playbook=pb)
            if smart_reply:
                messages.append(AgentMessage(role="agent", text=smart_reply))
                return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, diagram=session.diagram, qa=session.qa, done=False)
        gloss = search_glossary(txt, limit=2)
        if gloss:
            reply = "\n\n".join(f"**{m['term']}** — {m['meaning']} (EcoLens: {m['mapping']})" for m in gloss)
        elif session.qa and session.diagram:
            reply = (
                f"Active model: '{session.plan.product_name if session.plan else session.prompt}' "
                f"(Grade {session.qa.grade}, {len(session.diagram.nodes)} nodes). "
                "Ask about hotspots, Scope 1/2/3, assumptions, 'what if I switch to France grid?', "
                "or edit directly ('reduce electricity by 30%', 'switch to ReCiPe', 'add recycling credit')."
            )
        else:
            reply = "Tell me which product, material, or process you'd like to assess, or ask any LCA concept question."
        messages.append(AgentMessage(role="agent", text=reply))
        return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, diagram=session.diagram, qa=session.qa, done=False)

    if request.action == "modify_structure":
        raw_txt = (request.user_input or "").strip()
        txt_low = raw_txt.lower()

        # Capture baseline impact before any mutation so we can report an exact delta.
        before_calc = None
        if session.diagram is not None:
            try:
                before_calc = tools.calculate_project(session.diagram)
            except Exception:
                before_calc = None

        # 1. Direct natural-language parameter/model edits (grid, method, FU, flow %, credit removal)
        # Check edits before Q&A so imperative commands like "Reduce electricity by 50%" execute
        # rather than being answered as "How can I reduce emissions?".
        if request.structure_edit is None and raw_txt and session.diagram is not None:
            followup_edit = try_parse_followup_edit(session.diagram, raw_txt)
            if followup_edit is not None:
                session.diagram = followup_edit.diagram
                session.boundary.region = followup_edit.diagram.project.grid_region
                session.boundary.scope = followup_edit.diagram.project.scope
                session.boundary.method = followup_edit.diagram.project.method
                session.functional_unit = session.functional_unit.model_copy(
                    update={
                        "amount": followup_edit.diagram.project.functional_unit.amount,
                        "unit": followup_edit.diagram.project.functional_unit.unit,
                    }
                )
                session.log.append(StepLog(step="modify_structure", summary=followup_edit.summary))
                messages.append(AgentMessage(role="agent", text=followup_edit.summary))
                (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=True)
                if before_calc is not None and session.diagram is not None:
                    try:
                        after_calc = tools.calculate_project(session.diagram)
                        if before_calc.result.solution.impact_unit == after_calc.result.solution.impact_unit:
                            messages.append(AgentMessage(role="agent", text=f"Impact change: {format_impact_delta(before_calc, after_calc)}"))
                    except Exception:
                        pass
                return AgentTurnResponse(
                    session=session,
                    messages=messages,
                    diagram=session.diagram,
                    qa=session.qa,
                    explanation=explanation,
                    done=session.qa.valid if session.qa else False,
                )

        # 2. Free-text follow-up: non-destructive what-if simulations & result-aware Q&A
        if request.structure_edit is None and raw_txt and session.diagram is not None:
            smart_reply = answer_result_question(session, session.diagram, raw_txt, archetype=arch, playbook=pb)
            if smart_reply:
                messages.append(AgentMessage(role="agent", text=smart_reply))
                return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, diagram=session.diagram, qa=session.qa, done=False)

        if request.structure_edit is None and (raw_txt.endswith("?") or txt_low.startswith(("what if ", "how ", "why ", "can i ", "would ", "should ", "compare "))):
            return _dispatch_turn(request.model_copy(update={"action": "chat"}), store=store)
        edit_verbs = (
            "add ", "include ", "insert ", "remove ", "delete ", "drop ", "rename ",
            "credit", "avoided", "no database", "no db", "strip db",
            "cradle to grave", "cradle-to-grave", "cradle to gate", "cradle-to-gate",
            "gate to gate", "gate-to-gate", "circular",
        )
        if request.structure_edit is None and txt_low and not any(v in txt_low for v in edit_verbs):
            # Answer conceptual follow-up messages cleanly without mutating the diagram
            gloss = search_glossary(txt_low, limit=2)
            if gloss:
                reply = "\n\n".join(f"**{m['term']}** — {m['meaning']}" for m in gloss)
            elif session.qa:
                reply = (
                    f"Current model is verified at Grade {session.qa.grade} ({session.qa.completeness_pct}% completeness). "
                    "Try asking *'what is my biggest hotspot?'*, *'what if I switch to France grid?'*, "
                    "or editing directly (*'switch grid to India'*, *'reduce electricity by 30%'*, *'scale to 10 t'*, *'add recycling credit'*)."
                )
            else:
                reply = "Please specify a structure edit command (e.g. 'add recycling credit' or 'add painting step') or click New to assess a new product."
            messages.append(AgentMessage(role="agent", text=reply))
            return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, diagram=session.diagram, qa=session.qa, done=False)

        if session.diagram is None:
            # Build baseline structure first if user modifies structure early
            outcome = resolve_session_parameters(session, arch, pb, store=store)
            if session.plan is None:
                intent = parse_intent(session.prompt, explicit_data_mode=session.data_mode)
                session.plan = build_pipeline_plan(intent, arch, pb)
            session.diagram = plan_to_diagram(session, session.plan, arch, pb, outcome, store=store)

        from ecolens.agent.schemas import StructureEditRequest

        s_edit = request.structure_edit or StructureEditRequest(instruction=raw_txt)
        if session.multihop_exchanges and (s_edit.operation == "strip_db_links" or "no database" in txt_low or "no db" in txt_low):
            raise ValueError("Start a new study without database lookup to replace database exchange quantities.")
        if s_edit.operation == "strip_db_links" or any(
            p in (s_edit.instruction or "").lower() for p in ("no database", "don't use database", "no db")
        ):
            session.data_mode = "no_database"
        updated_diag, changes = apply_structure_edit(session.diagram, s_edit, data_mode=session.data_mode)
        if not changes and request.structure_edit is None:
            gloss = search_glossary(txt_low, limit=2)
            reply = (
                "\n\n".join(f"**{m['term']}** — {m['meaning']}" for m in gloss)
                if gloss
                else "I didn't recognize that edit. Try 'add recycling credit', 'switch grid to France', 'reduce electricity by 30%', 'scale to 10 t', or 'what is my biggest hotspot?'."
            )
            messages.append(AgentMessage(role="agent", text=reply))
            return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, diagram=session.diagram, qa=session.qa, done=False)
        session.diagram = updated_diag
        session.log.append(StepLog(step="modify_structure", summary="; ".join(changes) or "Modified structure."))
        if changes:
            messages.append(AgentMessage(role="agent", text=" ".join(changes)))
        (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=True)
        if before_calc is not None and session.diagram is not None:
            try:
                after_calc = tools.calculate_project(session.diagram)
                if before_calc.result.solution.impact_unit == after_calc.result.solution.impact_unit:
                    delta_str = format_impact_delta(before_calc, after_calc)
                    if abs(after_calc.result.solution.total_impact - before_calc.result.solution.total_impact) > 1e-9:
                        messages.append(AgentMessage(role="agent", text=f"Impact change: {delta_str}"))
            except Exception:
                pass
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action == "recheck_user_diagram":
        diag_in = request.diagram or session.diagram
        if diag_in is None:
            messages.append(AgentMessage(role="system", text="No diagram supplied to re-check."))
            return AgentTurnResponse(session=session, messages=messages, done=False)
        session.diagram = reingest_user_diagram(session, diag_in)
        session.log.append(StepLog(step="reingest_canvas", summary=f"Re-checked canvas diagram ({len(session.diagram.nodes)} nodes, {len(session.diagram.edges)} edges)."))
        (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=True)
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action == "calculate":
        if request.diagram is not None:
            session.diagram = request.diagram
        (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=session.diagram is not None)
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action == "accept_candidate":
        if session.data_mode == "no_database":
            messages.append(AgentMessage(role="system", text="Cannot accept a database candidate while data_mode is 'no_database'."))
            return AgentTurnResponse(session=session, messages=messages, diagram=session.diagram, qa=session.qa, done=False)
        if request.candidate is not None:
            session.selected_db_ref = request.candidate
            messages.append(AgentMessage(role="agent", text=f"Linked optional DB reference: {request.candidate.name} ({request.candidate.db_id})."))
        return AgentTurnResponse(session=session, messages=messages, diagram=session.diagram, qa=session.qa, done=False)

    if request.action == "clone_scenario":
        if session.diagram is not None:
            snap: dict[str, Any] = {
                "name": (request.user_input or f"Scenario {len(session.scenarios) + 1}").strip(),
                "data_mode": session.data_mode,
                "method": session.diagram.project.method,
                "scope": session.diagram.project.scope,
                "grid_region": session.diagram.project.grid_region,
                "functional_unit": session.diagram.project.functional_unit.model_dump(),
                "diagram": session.diagram.model_dump(by_alias=True),
                "qa_grade": session.qa.grade if session.qa else "Blocked",
            }
            session.scenarios.append(snap)
            messages.append(AgentMessage(role="agent", text=f"Saved baseline scenario snapshot '{snap['name']}' for /api/compare."))
        return AgentTurnResponse(session=session, messages=messages, diagram=session.diagram, qa=session.qa, done=False)

    messages.append(AgentMessage(role="system", text=f"Unhandled action '{request.action}'."))
    return AgentTurnResponse(session=session, messages=messages, diagram=session.diagram, qa=session.qa, done=False)
