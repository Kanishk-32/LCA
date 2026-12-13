from __future__ import annotations

import time
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from ecolens.agent import tools
from ecolens.agent.builder import assign_layout_coordinates
from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.dbmatch import rank_db_candidates
from ecolens.agent.explain import explain_calculation
from ecolens.agent.intent import parse_intent
from ecolens.agent.loader import load_agent_strings, load_archetypes, load_playbooks
from ecolens.agent.planner import apply_plan_edit, build_pipeline_plan
from ecolens.agent.qa import run_qa_gates
from ecolens.agent.questions import check_soft_range, next_pending_question
from ecolens.agent.repair import repair_diagram
from ecolens.agent.resolver import resolve_session_parameters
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
from ecolens.models import ProjectDiagram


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
        raw_diagram = plan_to_diagram(session, session.plan, arch, pb, outcome)
    else:
        raw_diagram = assign_layout_coordinates(session.diagram)

    repaired, val_report, rep_logs = repair_diagram(raw_diagram)
    session.diagram = repaired
    session.log.extend(rep_logs)

    explanation: Optional[dict[str, Any]] = None
    if val_report.valid:
        try:
            calc_res = tools.calculate_project(repaired)
            qa = run_qa_gates(session, repaired, playbook=pb, validation=val_report, calculation=calc_res, store=store)
            session.qa = qa
            session.phase = "result"
            explanation = explain_calculation(session, repaired, calc_res, qa, archetype=arch, playbook=pb)
            messages.append(
                AgentMessage(
                    role="agent",
                    text=explanation["headline"],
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
        )
    )
    return (explanation,)


def process_turn(
    request: AgentTurnRequest,
    *,
    store: Optional[DatabaseStore] = None,
) -> AgentTurnResponse:
    """Stateless turn handler executing one workflow transition and returning updated AgentSession."""
    strings = load_agent_strings("en")
    msg_map = strings.get("messages", {})
    messages: list[AgentMessage] = []

    if request.action == "start" or request.session is None:
        prompt = (request.user_input or (request.session.prompt if request.session else "") or "").strip()
        if not prompt:
            prompt = "Generic manufactured product"

        t0 = time.perf_counter()
        archetypes = load_archetypes()
        playbooks = load_playbooks()
        intent = parse_intent(
            prompt,
            explicit_data_mode=request.data_mode,
            archetypes=archetypes,
            playbooks=playbooks,
        )
        arch = archetypes[intent.archetype_id]
        pb = playbooks.get(intent.playbook_id) if intent.playbook_id else None
        plan = build_pipeline_plan(intent, arch, pb)

        db_cands = []
        if intent.data_mode == "hybrid":
            seeds = pb.db_seeds if (pb and pb.db_seeds) else arch.db_seeds
            queries = [q for s in seeds for q in s.queries] or [intent.product_name]
            db_cands = rank_db_candidates(
                queries,
                data_mode="hybrid",
                prefer_unit=intent.functional_unit.unit,
                store=store,
                limit=5,
            )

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
            log=[
                StepLog(
                    step="intent_and_plan",
                    summary=f"Matched {pb.id if pb else arch.id} ({intent.data_mode}); drafted {len(plan.stages)} stages.",
                    ms=int((time.perf_counter() - t0) * 1000),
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
        return AgentTurnResponse(session=session, messages=messages, question=session.pending_question, diagram=session.diagram, qa=session.qa, done=False)

    if request.action == "edit_plan" and request.plan_edit is not None and session.plan is not None:
        session.plan = apply_plan_edit(session.plan, request.plan_edit)
        session.log.append(StepLog(step="edit_plan", summary=f"Applied {request.plan_edit.operation} ({len(session.plan.stages)} stages)."))
        messages.append(AgentMessage(role="agent", text=f"Updated lifecycle pipeline ({len(session.plan.stages)} stages). Confirm when ready to refine inputs."))
        return AgentTurnResponse(session=session, messages=messages, done=False)

    if request.action in {"approve_plan", "confirm_scope"}:
        if session.plan is not None:
            session.plan.approved = True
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

        all_qs = {q.id: q for q in (pb.questions if pb else arch.questions)}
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
        (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store)
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action in {"change_answer", "rebuild"}:
        if request.answer is not None:
            _upsert_answer(session, request.answer)
        if request.answers_batch:
            for ans in request.answers_batch:
                _upsert_answer(session, ans)
        session.pending_question = None
        (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=False)
        return AgentTurnResponse(
            session=session,
            messages=messages,
            diagram=session.diagram,
            qa=session.qa,
            explanation=explanation,
            done=session.qa.valid if session.qa else False,
        )

    if request.action == "modify_structure":
        if session.diagram is None:
            # Build baseline structure first if user modifies structure early
            outcome = resolve_session_parameters(session, arch, pb, store=store)
            if session.plan is None:
                intent = parse_intent(session.prompt, explicit_data_mode=session.data_mode)
                session.plan = build_pipeline_plan(intent, arch, pb)
            session.diagram = plan_to_diagram(session, session.plan, arch, pb, outcome)

        from ecolens.agent.schemas import StructureEditRequest

        s_edit = request.structure_edit or StructureEditRequest(instruction=request.user_input or "")
        if s_edit.operation == "strip_db_links" or any(
            p in (s_edit.instruction or "").lower() for p in ("no database", "don't use database", "no db")
        ):
            session.data_mode = "no_database"
        updated_diag, changes = apply_structure_edit(session.diagram, s_edit, data_mode=session.data_mode)
        session.diagram = updated_diag
        session.log.append(StepLog(step="modify_structure", summary="; ".join(changes) or "Modified structure."))
        if changes:
            messages.append(AgentMessage(role="agent", text=" ".join(changes)))
        (explanation,) = _finish_build_and_solve(session, arch, pb, messages=messages, store=store, use_existing_diagram=True)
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
