from __future__ import annotations

import logging
import uuid
from typing import Any, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ecolens import config
from ecolens.agent import (
    AgentSession,
    AgentStatusResponse,
    AgentSuggestRequest,
    AgentSuggestResponse,
    AgentTurnRequest,
    AgentTurnResponse,
    build_pipeline_plan,
    explain_calculation,
    load_archetypes,
    load_playbooks,
    parse_intent,
    process_turn,
    rank_db_candidates,
    run_qa_gates,
    tools,
)
from ecolens.agent.schemas import AgentCatalogItem
from ecolens.api.limits import get_agent_budget
from ecolens.databases import DatabaseStore
from ecolens.models import ProjectDiagram

router = APIRouter()
logger = logging.getLogger(__name__)


class AgentExplainRequest(BaseModel):
    """Explain and grade any calculated or manual ProjectDiagram."""

    diagram: ProjectDiagram
    session: Optional[AgentSession] = None


def _agent_gate(route: str, *, consume: bool = True) -> None:
    """Enforce the kill switch; charge the daily budget only for modeling work."""
    if not config.agent_enabled():
        raise HTTPException(
            status_code=403,
            detail=(
                "The LCA Agent is disabled on this deployment (ECOLENS_AGENT_ENABLED=0). "
                "Every calculation and export route still works."
            ),
        )
    if not consume:
        return
    limit = config.agent_daily_limit()
    allowed, used = get_agent_budget().consume(limit)
    if not allowed:
        raise HTTPException(
            status_code=429,
            detail=(
                f"The agent's daily budget of {limit} requests is spent ({used} used). "
                "It resets at 00:00 UTC; raise ECOLENS_AGENT_DAILY_LIMIT to allow more."
            ),
        )


@router.get("/api/agent/status", response_model=AgentStatusResponse)
def api_agent_status() -> AgentStatusResponse:
    """Return active LLM configuration and available archetypes/playbooks."""
    _agent_gate("/api/agent/status", consume=False)
    archetypes = load_archetypes()
    playbooks = load_playbooks()
    return AgentStatusResponse(
        llm=config.agent_provider(),
        model=config.agent_model(),
        archetypes=[
            AgentCatalogItem(id=a.id, title=a.title, version=a.version)
            for a in sorted(archetypes.values(), key=lambda x: x.id)
        ],
        playbooks=[
            AgentCatalogItem(id=p.id, title=p.title, version=p.version)
            for p in sorted(playbooks.values(), key=lambda x: x.id)
        ],
    )


@router.post("/api/agent/suggest", response_model=AgentSuggestResponse)
def api_agent_suggest(request: AgentSuggestRequest) -> AgentSuggestResponse:
    """Return domain classification, DB-optional pipeline preview, and optional DB hits."""
    _agent_gate("/api/agent/suggest", consume=False)
    archetypes = load_archetypes()
    playbooks = load_playbooks()
    intent = parse_intent(
        request.prompt,
        explicit_data_mode=request.data_mode,
        archetypes=archetypes,
        playbooks=playbooks,
    )
    arch = archetypes[intent.archetype_id]
    pb = playbooks.get(intent.playbook_id) if intent.playbook_id else None
    plan = build_pipeline_plan(intent, arch, pb)

    db_hits = []
    if intent.data_mode == "hybrid":
        seeds = pb.db_seeds if (pb and pb.db_seeds) else arch.db_seeds
        seed_queries = [q for s in seeds for q in s.queries]
        queries = [intent.product_name] if (pb is None and intent.product_name) else (seed_queries or [intent.product_name])
        try:
            store = DatabaseStore()
            db_hits = rank_db_candidates(
                queries,
                data_mode="hybrid",
                prefer_unit=intent.functional_unit.unit,
                store=store,
                limit=5,
            )
            if not db_hits and pb is None and seed_queries:
                db_hits = rank_db_candidates(
                    seed_queries,
                    data_mode="hybrid",
                    prefer_unit=intent.functional_unit.unit,
                    store=store,
                    limit=5,
                )
        except Exception as exc:
            logger.warning("Agent suggest database candidate lookup failed: %s", exc, exc_info=True)
            db_hits = []

    return AgentSuggestResponse(
        prompt=intent.prompt,
        detected_data_mode=intent.data_mode,
        archetype_id=arch.id,
        archetype_title=arch.title,
        playbook_id=pb.id if pb else None,
        plan_preview=plan,
        db_matches=db_hits,
    )


@router.post("/api/agent/turn", response_model=AgentTurnResponse)
def api_agent_turn(request: AgentTurnRequest) -> AgentTurnResponse:
    """Execute one stateless LCA Agent conversation or modeling turn."""
    _agent_gate("/api/agent/turn")
    try:
        return process_turn(request)
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Agent turn failed: {exc}") from exc


@router.post("/api/agent/explain")
def api_agent_explain(request: AgentExplainRequest) -> dict[str, Any]:
    """Explain the submitted diagram without changing its physical inputs."""
    _agent_gate("/api/agent/explain")
    try:
        repaired = request.diagram
        val_report = tools.validate_project(repaired)
        if not val_report.valid:
            raise HTTPException(
                status_code=422,
                detail={"message": "Diagram failed validation.", "validation": val_report.model_dump()},
            )
        calc = tools.calculate_project(repaired)
        sess = request.session or AgentSession(
            session_id=str(uuid.uuid4()),
            phase="result",
            data_mode="no_database",
            prompt=repaired.project.name,
        )
        archetypes = load_archetypes()
        playbooks = load_playbooks()
        arch = archetypes.get(sess.archetype_id)
        pb = playbooks.get(sess.playbook_id) if sess.playbook_id else None

        qa = run_qa_gates(sess, repaired, playbook=pb, validation=val_report, calculation=calc)
        explanation = explain_calculation(sess, repaired, calc, qa, archetype=arch, playbook=pb)
        return {
            "diagram": repaired.model_dump(by_alias=True),
            "qa": qa.model_dump(),
            "explanation": explanation,
            "repairs": [],
        }
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Could not explain diagram: {exc}") from exc
