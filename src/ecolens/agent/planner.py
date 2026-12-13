from __future__ import annotations

import re
from typing import Optional

from ecolens.agent.intent import IntentResult
from ecolens.agent.schemas import ArchetypeSpec, PipelinePlan, PipelineStage, PlanEdit, PlaybookSpec


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or "stage"


def _operation_stage(op: str, _product_name: str) -> Optional[PipelineStage]:
    low = op.lower()
    if low in {"cold storage", "refrigeration"}:
        return PipelineStage(
            id="cold_storage",
            name="Cold Storage & Chilling",
            node_type="process",
            stage="use",
            ghg_scope="scope_2",
            default_flows=["electricity_grid", "refrigerant_r134a"],
            notes="Temperature-controlled chilling/cold-chain electricity and refrigerant leakage",
        )
    if low in {"recycling", "composting"}:
        return PipelineStage(
            id="eol_recovery",
            name=f"{op.title()} & Material Recovery",
            node_type="waste",
            stage="grave",
            ghg_scope="scope_3",
            default_flows=["recycled_material"],
            notes=f"Material recovery via {op}",
        )
    if low in {"packaging"}:
        return PipelineStage(
            id="packaging_stage",
            name="Primary & Secondary Packaging",
            node_type="source",
            stage="cradle",
            ghg_scope="scope_3",
            default_flows=["packaging_input"],
            notes="Protective packaging film, board, or containers",
        )
    return None


def build_pipeline_plan(
    intent: IntentResult,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec] = None,
) -> PipelinePlan:
    """Draft a multi-stage lifecycle PipelinePlan without requiring database hits."""
    base_stages = list(playbook.default_stages if (playbook and playbook.default_stages) else archetype.default_stages)
    stages: list[PipelineStage] = []
    seen_ids: set[str] = set()

    for st in base_stages:
        copy = st.model_copy(deep=True)
        # Personalize generic final product label cleanly for novel prompts when no specialized playbook
        if playbook is None and copy.node_type == "product":
            copy.name = f"{intent.product_name} ({intent.functional_unit.amount:g} {intent.functional_unit.unit})"
        stages.append(copy)
        seen_ids.add(copy.id)

    # Inject prompt-specific operational stages (e.g., cold storage, packaging, recycling) before final sinks
    insert_at = max(0, next((i for i, s in enumerate(stages) if s.node_type in {"product", "environment"}), len(stages)))
    for op in intent.operations:
        extra = _operation_stage(op, intent.product_name)
        if extra is None or extra.id in seen_ids:
            continue
        # Skip only if a non-sink process/source stage already models this operation
        if any(
            s.node_type not in {"product", "environment"} and (op in s.name.lower() or op in s.id.lower())
            for s in stages
        ):
            continue
        stages.insert(insert_at, extra)
        seen_ids.add(extra.id)
        insert_at += 1

    # Ensure both functional product sink and environment emission sink exist
    if not any(s.node_type == "product" for s in stages):
        stages.append(
            PipelineStage(
                id="final_product",
                name=f"{intent.product_name} ({intent.functional_unit.amount:g} {intent.functional_unit.unit})",
                node_type="product",
                stage="gate",
                default_flows=["finished_product"],
            )
        )
    if not any(s.node_type == "environment" for s in stages):
        stages.append(
            PipelineStage(
                id="env_sink",
                name="Environment",
                node_type="environment",
                stage="gate",
                default_flows=["co2_fossil"],
            )
        )

    title = playbook.title if playbook else f"{intent.product_name.title()} ({archetype.title})"
    if intent.data_mode == "no_database":
        rationale = (
            f"Planned directly from {archetype.title} engineering stages for '{intent.product_name}' "
            "with database lookup disabled. All quantities will come from your answers, formulas, and starter physics."
        )
    else:
        rationale = (
            f"Planned {len(stages)} lifecycle stages using {playbook.title if playbook else archetype.title} "
            f"structure for '{intent.product_name}' ({intent.scope.replace('_', ' ')})."
        )

    return PipelinePlan(
        title=title,
        product_name=intent.product_name,
        blueprint_id=intent.scope or archetype.blueprint_id,
        stages=stages,
        approved=False,
        rationale=rationale,
    )


def apply_plan_edit(plan: PipelinePlan, edit: PlanEdit) -> PipelinePlan:
    """Apply user stage additions, removals, renames, or full replacements to PipelinePlan."""
    stages = [s.model_copy(deep=True) for s in plan.stages]

    if edit.operation == "replace_stages" and edit.stages is not None:
        stages = [s.model_copy(deep=True) for s in edit.stages]
    elif edit.operation == "add_stage" and edit.stage is not None:
        new_st = edit.stage.model_copy(deep=True)
        existing_ids = {s.id for s in stages}
        if new_st.id in existing_ids:
            new_st.id = f"{_slug(new_st.id)}_{len(stages) + 1}"
        insert_at = max(0, next((i for i, s in enumerate(stages) if s.node_type in {"product", "environment"}), len(stages)))
        stages.insert(insert_at, new_st)
    elif edit.operation == "remove_stage" and edit.stage_id:
        stages = [s for s in stages if s.id != edit.stage_id]
    elif edit.operation == "rename_stage" and edit.stage_id and edit.new_name:
        for s in stages:
            if s.id == edit.stage_id:
                s.name = edit.new_name.strip()

    return plan.model_copy(update={"stages": stages})
