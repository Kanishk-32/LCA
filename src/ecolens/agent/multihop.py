"""Multi-Hop DB Exchange Planner & Dynamic Sensitivity-Ranked Question Generator."""
from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from ecolens.agent.dbmatch import rank_db_candidates
from ecolens.agent.intent import IntentResult
from ecolens.agent.schemas import (
    DataMode,
    DbCandidate,
    PipelineStage,
    Question,
    QuestionChoice,
    QuestionDefault,
    ValidRange,
)
from ecolens.agent.semantic import semantic_search_processes
from ecolens.databases import DatabaseStore, DbExchange, DbProcessDetail


class DiscoveredExchange(BaseModel):
    """Normalized technosphere input discovered via multi-hop DB inspection."""

    qid: str
    stage_id: str
    name: str
    role: Literal["material", "electricity", "thermal", "transport", "waste"]
    flow_id: str
    kind: Literal["material", "energy"]
    amount: float
    unit: str
    ghg_scope: Literal["scope_1", "scope_2", "scope_3"]
    db_ref: Optional[DbCandidate] = None


class MultiHopPlanResult(BaseModel):
    """Anchor DB process, exchange-derived stages, and sensitivity-ranked questions."""

    anchor: DbCandidate
    technology_note: str = ""
    stages: list[PipelineStage] = Field(default_factory=list)
    exchanges: list[DiscoveredExchange] = Field(default_factory=list)
    questions: list[Question] = Field(default_factory=list)
    rationale: str = ""


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:36] or "input"


def _classify_exchange(ex: DbExchange) -> tuple[Literal["material", "electricity", "thermal", "transport", "waste"], str, Literal["material", "energy"], Literal["scope_1", "scope_2", "scope_3"]]:
    low = (ex.flow_name or "").lower()
    cat = (ex.category or "").lower()
    unit_low = (ex.unit or "").lower()

    if any(k in low or k in cat for k in ("transport", "lorry", "freight", "rail", "barge", "ship", "sea ")) or unit_low == "tkm":
        return ("transport", "freight_transport", "material", "scope_3")
    if any(k in low for k in ("treatment", "disposal", "incinerat", "landfill", "wastewater", "tailings", "sludge")):
        return ("waste", "solid_waste", "material", "scope_3")
    if "electricity" in low or ("power" in low and unit_low in {"kwh", "mwh"}):
        return ("electricity", "electricity_grid", "energy", "scope_2")
    if any(k in low for k in ("heat", "steam", "natural gas", "heavy fuel", "diesel", "coal", "fuel oil", "kerosene", "lpg")) or unit_low in {"mj", "gj"}:
        return ("thermal", "thermal_energy", "energy", "scope_1")
    if "water" in low:
        return ("material", "process_water" if unit_low == "m3" else "water", "material", "scope_3")
    if "aluminium" in low or "aluminum" in low:
        return ("material", "aluminum_ingot", "material", "scope_3")
    if "cotton" in low:
        return ("material", "cotton_fiber", "material", "scope_3")
    if "glass" in low:
        return ("material", "glass_cullet", "material", "scope_3")
    if "polyethylene" in low:
        return ("material", "polyethylene_resin", "material", "scope_3")
    if "steel" in low or "iron" in low:
        return ("material", "grinding_media_steel", "material", "scope_3")
    if "cardboard" in low or "pulp" in low or "paper" in low:
        return ("material", "cardboard_pulp", "material", "scope_3")
    return ("material", "raw_material", "material", "scope_3")


def _norm_unit(unit: str) -> str:
    low = (unit or "kg").strip()
    if low.lower() == "kwh":
        return "kWh"
    if low.lower() == "mwh":
        return "MWh"
    if low.lower() == "mj":
        return "MJ"
    if low.lower() in {"item", "p", "unit", "pcs", "pcs."}:
        return "item"
    return low or "kg"


_INFRASTRUCTURE_TERMS = (
    "assembly",
    "construction",
    "maintenance",
    "control cabinet",
    "catalytic converter",
    "operation start",
    "building",
    "infrastructure",
    "machine",
    "plant construction",
    "stack",
    "module",
)

_COMPONENTISH_TERMS = (
    "components for",
    "common components",
    "component for",
    "parts for",
    "bill of materials",
    "bom for",
)

_QUERY_TOKENS_STOP = {
    "the", "and", "for", "with", "from", "into", "per", "unit", "product",
    "manufacturing", "production", "process", "plant", "market", "lca",
    "chemical", "synthesis", "industrial", "generic", "cradle", "gate", "grave",
    "organic", "organics", "material", "materials", "system",
}


def _query_tokens(text: str) -> set[str]:
    return {
        t for t in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(t) > 2 and t not in _QUERY_TOKENS_STOP
    }


def _anchor_relevance(query: str, name: str) -> float:
    q = _query_tokens(query)
    n = _query_tokens(name)
    if not q:
        return 0.0
    return len(q & n) / len(q)


def _infrastructure_penalty(query: str, name: str) -> float:
    q_low = (query or "").lower()
    n_low = (name or "").lower()
    penalty = 0.0
    # "components for X" / "common components for X" describe a bill of materials, not
    # the delivered product X. Penalise these regardless of token overlap.
    for term in _COMPONENTISH_TERMS:
        if term in n_low and term not in q_low:
            penalty += 0.40
    # If the anchor name already contains the product keyword, an "assembly" process is
    # likely the right one (e.g. "smartphone assembly"). Only penalise unrelated infrastructure.
    if _anchor_relevance(query, name) >= 0.5:
        return penalty
    for term in _INFRASTRUCTURE_TERMS:
        if term in n_low and term not in q_low:
            penalty += 0.18
    return penalty


def _est_materiality(ex: DiscoveredExchange) -> float:
    from ecolens.agent.loader import agent_default_value

    amt = max(1e-6, ex.amount)
    if ex.role == "electricity":
        kwh = amt * 1000.0 if ex.unit.lower() == "mwh" else amt
        return kwh * agent_default_value("multihop_weight", "ELECTRICITY", 0.55)
    if ex.role == "thermal":
        mj = amt * 1000.0 if ex.unit.lower() == "gj" else amt
        return mj * agent_default_value("multihop_weight", "THERMAL", 0.07)
    if ex.role == "transport":
        return amt * agent_default_value("multihop_weight", "TRANSPORT", 0.1)
    if ex.role == "waste":
        return amt * agent_default_value("multihop_weight", "WASTE", 0.35)
    return amt * agent_default_value("multihop_weight", "MATERIAL", 1.5)


def discover_multihop_plan(
    intent: IntentResult,
    *,
    data_mode: DataMode,
    store: Optional[DatabaseStore] = None,
) -> Optional[MultiHopPlanResult]:
    """Perform 4-hop DB process discovery -> exchange unpacking -> upstream linking -> dynamic questions."""
    if data_mode == "no_database":
        return None

    # Delivered energy carriers are better handled by the deterministic energy route
    # (fuel/equipment -> conversion -> grid delivery). DB exchange unpacking frequently
    # anchors on component bills of materials (cogeneration parts, switchgear, SF6) that
    # are not the delivered energy product.
    if intent.archetype_id == "energy_and_electricity":
        return None

    db_store = store or DatabaseStore()
    query = intent.product_name or intent.prompt

    # Hop 1: Gather lexical + semantic candidate pool
    lex_cands = rank_db_candidates(
        [query],
        data_mode="hybrid",
        prefer_unit=intent.functional_unit.unit,
        store=db_store,
        limit=6,
    )
    sem_hits = semantic_search_processes(query, top_k=4, min_score=0.45)

    merged: list[DbCandidate] = list(lex_cands)
    seen = {(c.db_id, c.process_id) for c in merged}
    for sh in sem_hits:
        key = (sh["db_id"], sh["process_id"])
        if key not in seen:
            seen.add(key)
            merged.append(
                DbCandidate(
                    db_id=sh["db_id"],
                    process_id=sh["process_id"],
                    name=sh["name"],
                    geography=sh.get("geography", ""),
                    unit=sh.get("unit", ""),
                    category=sh.get("category", ""),
                    score=float(sh["semantic_score"]) * 0.9,
                    reason="semantic match",
                )
            )

    if not merged:
        return None

    # For delivered energy carriers, require an actual energy-supply process. Without this
    # guard, a query like "1 kWh electricity" can anchor on a cogeneration-unit bill of
    # materials (catalytic converter, control cabinet, maintenance) instead of grid supply.
    if intent.archetype_id == "energy_and_electricity" and any(
        k in query.lower() for k in ("electricity", "power", "kwh", "mwh", "grid")
    ):
        energy_candidates = [
            c for c in merged
            if any(k in (c.name or "").lower() for k in ("electricity", "power", "grid", "energy"))
        ]
        if not energy_candidates:
            return None
        merged = energy_candidates

    # Prefer anchors whose name actually describes the requested product/process, not an
    # unrelated upstream component (e.g. a cogeneration unit for a grid-electricity request).
    candidates: list[tuple[float, DbCandidate, DbProcessDetail, list[DbExchange]]] = []
    for cand in merged[:10]:
        if cand.score < 0.46:
            continue
        relevance = _anchor_relevance(query, cand.name)
        # Never anchor on a generic facility/unrelated record that shares zero product-specific tokens
        # (e.g. "NBPT chemical synthesis" must not match "Chemical plant, organics").
        if _query_tokens(query) and relevance <= 0.0:
            continue
        quality = cand.score + 0.30 * relevance - _infrastructure_penalty(query, cand.name)
        if intent.archetype_id == "energy_and_electricity" and any(
            k in query.lower() for k in ("electricity", "power", "kwh", "mwh", "grid")
        ):
            name_low = (cand.name or "").lower()
            if any(k in name_low for k in ("at grid", "supply", "market for", "medium voltage", "high voltage")):
                quality += 0.18
        if quality < 0.48:
            continue
        try:
            detail = db_store.get_process(cand.db_id, cand.process_id)
        except Exception:
            continue
        tech_inputs = [
            ex
            for ex in detail.exchanges
            if ex.is_input and not ex.is_elementary and ex.amount > 1e-7
            and not ((ex.unit or "").lower() == "p" and ex.amount < 1e-4)
        ]
        if len(tech_inputs) < 2:
            continue
        # Reward multi-exchange processes modestly, but never let a component-heavy
        # infrastructure process outrank a directly relevant product process.
        quality += min(0.12, 0.02 * len(tech_inputs))
        candidates.append((quality, cand, detail, tech_inputs))

    if not candidates:
        return None
    candidates.sort(key=lambda item: (-item[0], item[1].name))
    _, best_anchor, best_detail, best_tech_inputs = candidates[0]

    # Hop 2: Normalize exchanges per 1 anchor unit & assign physical roles
    anchor_amt = max(1e-9, float(best_detail.amount or 1.0))
    discovered: list[DiscoveredExchange] = []
    used_ids: set[str] = set()

    for idx, ex in enumerate(best_tech_inputs):
        role, flow_id, kind, ghg_scope = _classify_exchange(ex)
        base_id = f"mh_{_slug(ex.flow_name)}"
        sid = base_id if base_id not in used_ids else f"{base_id}_{idx}"
        used_ids.add(sid)
        norm_amt = round(float(ex.amount) / anchor_amt, 6)
        unit_clean = _norm_unit(ex.unit)

        # Hop 3: Resolve upstream DB reference for material/waste/transport inputs cleanly
        up_ref: Optional[DbCandidate] = None
        if role in {"material", "waste"} and len(discovered) < 6:
            up_hits = rank_db_candidates(
                [ex.flow_name],
                data_mode="hybrid",
                prefer_unit=unit_clean,
                store=db_store,
                limit=1,
            )
            if up_hits and up_hits[0].score >= 0.62 and (up_hits[0].db_id, up_hits[0].process_id) != (best_anchor.db_id, best_anchor.process_id):
                up_ref = up_hits[0]

        discovered.append(
            DiscoveredExchange(
                qid=f"dyn_{idx}_{_slug(ex.flow_name)[:18]}",
                stage_id=sid,
                name=ex.flow_name,
                role=role,
                flow_id=flow_id,
                kind=kind,
                amount=norm_amt,
                unit=unit_clean,
                ghg_scope=ghg_scope,
                db_ref=up_ref,
            )
        )

    # Sort by estimated materiality & cap displayed technosphere stages cleanly at 7 so UI stays crisp
    discovered.sort(key=_est_materiality, reverse=True)
    kept = discovered[:7]

    stages: list[PipelineStage] = []
    for dex in kept:
        node_type = "transport" if dex.role == "transport" else ("waste" if dex.role == "waste" else "source")
        stage_pos = "grave" if dex.role == "waste" else ("gate" if dex.role in {"electricity", "thermal"} else "cradle")
        up_note = f"Linked upstream: {dex.db_ref.name} ({dex.db_ref.db_id})" if dex.db_ref else f"From {best_anchor.db_id} exchange"
        stages.append(
            PipelineStage(
                id=dex.stage_id,
                name=dex.name,
                node_type=node_type,  # type: ignore[arg-type]
                stage=stage_pos,  # type: ignore[arg-type]
                ghg_scope=dex.ghg_scope,
                default_flows=[dex.flow_id],
                notes=f"Baseline: {dex.amount:g} {dex.unit} per {best_anchor.unit or 'unit'} · {up_note}",
            )
        )

    core_id = "mh_core_process"
    tech_desc = (best_detail.technology or best_detail.included_processes or best_detail.general_comment or "").strip()
    core_note = tech_desc[:180] if tech_desc else f"Core conversion from {best_anchor.db_id} ({best_anchor.name})"
    # Insert core process right before waste/sinks
    waste_idx = next((i for i, s in enumerate(stages) if s.node_type == "waste"), len(stages))
    stages.insert(
        waste_idx,
        PipelineStage(
            id=core_id,
            name=f"{intent.product_name.title()}: {best_anchor.name}",
            node_type="process",
            stage="gate",
            ghg_scope="scope_1",
            default_flows=["finished_product"],
            notes=core_note,
        ),
    )
    stages.append(
        PipelineStage(
            id="final_product",
            name=f"{intent.product_name} ({intent.functional_unit.amount:g} {intent.functional_unit.unit})",
            node_type="product",
            stage="gate",
            default_flows=["finished_product"],
            notes="Functional unit output",
        )
    )
    stages.append(
        PipelineStage(
            id="env_sink",
            name="Environment",
            node_type="environment",
            stage="gate",
            default_flows=["co2_fossil"],
            notes="Biosphere emissions sink",
        )
    )

    # Hop 4: Dynamic sensitivity-ranked questions tailored directly to discovered top exchanges
    questions: list[Question] = []
    for rank_idx, dex in enumerate(kept[:4], start=1):
        max_hi = max(10.0, dex.amount * 20.0)
        questions.append(
            Question(
                id=dex.qid,
                text=f"What is your site's {dex.name} input per {intent.functional_unit.unit} of {intent.product_name}?",
                why=f"High-impact driver from '{best_anchor.name}' ({best_anchor.db_id}); DB baseline is {dex.amount:g} {dex.unit}.",
                type="number",
                unit_options=[dex.unit],
                default=QuestionDefault(
                    value=round(dex.amount, 5),
                    unit=dex.unit,
                    source=f"db:{best_anchor.db_id}/{best_anchor.process_id}",
                ),
                valid_range=ValidRange(min=0.0, max=round(max_hi, 3), soft=True),
                required=rank_idx <= 2,
                impact_rank=rank_idx,
                affects=[dex.stage_id],
            )
        )

    if any(d.role == "electricity" for d in kept):
        questions.append(
            Question(
                id="grid_region",
                text="Which regional electricity grid powers the production facility?",
                why="Grid carbon intensity strongly scales Scope 2 electricity impacts.",
                type="choice",
                default=QuestionDefault(value=intent.grid_region, source="intent default"),
                choices=[
                    QuestionChoice(id="global_average", label="Global average grid"),
                    QuestionChoice(id="india", label="India grid"),
                    QuestionChoice(id="europe", label="Europe grid"),
                    QuestionChoice(id="nordic", label="Nordic / Hydro-rich grid"),
                    QuestionChoice(id="renewable", label="On-site Solar / Wind PPA"),
                ],
                required=True,
                impact_rank=5,
                affects=["grid_region"],
            )
        )

    rationale = (
        f"Discovered {len(kept)} real technosphere flows directly from '{best_anchor.name}' "
        f"({best_anchor.db_id}, {best_anchor.geography or 'GLO'}) and traced upstream providers."
    )
    return MultiHopPlanResult(
        anchor=best_anchor,
        technology_note=core_note,
        stages=stages,
        exchanges=kept,
        questions=questions,
        rationale=rationale,
    )
