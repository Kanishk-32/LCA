"""Autonomous multi-step LCA flowsheet synthesis powered by a local/free LLM (e.g. Ollama).

Design principle — *LLM proposes the process graph; EcoLens grounds the numbers*:
- The configured LLM (defaulting to local Ollama, zero API key) proposes the real
  multi-step unit operations, material/energy/waste flows, and stoichiometric amounts.
- Every emission factor is grounded in ``DatabaseStore`` (when in ``hybrid`` mode) or
  EcoLens starter LCI tables (``background_lci.csv`` / ``grid_factors.csv``). Any input
  without a database match is kept explicitly labeled as a screening proxy (``estimated``).
- The synthesized ``ProjectDiagram`` runs through ``repair_diagram()``, ``validate_project()``,
  and a reachability check; if invalid or disconnected, one self-repair retry is issued with
  the exact error message before falling back to the deterministic pipeline.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Optional

from ecolens import config
from ecolens.agent import tools
from ecolens.agent.builder import assign_layout_coordinates
from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.dbmatch import rank_db_candidates, usable_inventory
from ecolens.agent.llm import call_llm_json
from ecolens.agent.repair import repair_diagram
from ecolens.agent.schemas import DataMode, PipelinePlan, PipelineStage
from ecolens.data_io import load_background_lci, load_flows, load_methods
from ecolens.databases import DatabaseStore
from ecolens.models import Edge, FunctionalUnit, Node, ProjectDiagram, ProjectMetadata

_VALID_NODE_TYPES = frozenset({"source", "process", "transport", "waste", "product", "environment"})
_VALID_STAGES = frozenset({"cradle", "gate", "use", "grave"})
_VALID_SCOPES = frozenset({"scope_1", "scope_2", "scope_3"})
_VALID_KINDS = frozenset({"material", "energy", "emission"})


@dataclass
class FlowsheetSynthesisResult:
    """Validated, DB-grounded multi-step LCA diagram and plan synthesized autonomously."""

    title: str
    diagram: ProjectDiagram
    plan: PipelinePlan
    usage: dict[str, Any] = field(default_factory=dict)
    db_links: int = 0
    proxy_inputs: list[str] = field(default_factory=list)


def _slug(text: str, fallback: str = "step") -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")[:48] or fallback


def _has_name_overlap(query: str, name: str) -> bool:
    stop = {"with", "from", "production", "process", "plant", "supply", "market", "average", "other", "chemical"}
    q = {t for t in re.findall(r"[a-z0-9]+", (query or "").lower()) if len(t) > 3 and t not in stop}
    if not q:
        return False
    n = {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if len(t) > 3}
    return bool(q & n)


def _convert_qty(amount: float, from_unit: str, to_unit: str) -> Optional[float]:
    if not from_unit or not to_unit or from_unit.lower() == to_unit.lower():
        return float(amount)
    try:
        return float(convert_agent_unit(float(amount), from_unit, to_unit))
    except Exception:
        return None


def _build_instruction(
    prompt: str,
    *,
    product_name: str,
    fu_amount: float,
    fu_unit: str,
    scope: str,
    grid_region: str,
    repair_feedback: str = "",
) -> str:
    feedback_block = (
        f"\nPREVIOUS DRAFT FAILED VALIDATION. FIX THESE EXACT ISSUES:\n{repair_feedback}\n"
        if repair_feedback
        else ""
    )
    return (
        "You are a senior process chemical & LCA engineer.\n"
        f"Design the REAL multi-step synthesis/manufacturing flowsheet for: {product_name}\n"
        f"User request: {prompt}\n"
        f"Functional unit: {fu_amount:g} {fu_unit} | Scope: {scope} | Grid: {grid_region}\n\n"
        "Instructions (keep JSON compact — omit empty fields):\n"
        "1. Identify the ACTUAL industrial raw materials/reactants for THIS specific product (not generic placeholders!).\n"
        "2. Create 3-5 upstream 'source' nodes (real reactants + electricity + steam/heat).\n"
        "3. Create 3-4 sequential 'process' nodes naming the REAL unit operations (e.g., reactor steps, filtration/separation, distillation/solvent recovery, drying/formulation).\n"
        "4. Include exactly one product node ('product_out', type='product') and one environment node ('env_sink', type='environment').\n"
        "5. Chain the process steps sequentially with 'intermediate_material' edges and connect every source into the step where it enters.\n"
        f"6. Final edge into 'product_out' MUST have amount={fu_amount:g} and unit='{fu_unit}'.\n"
        "7. Estimate realistic stoichiometric/engineering quantities scaled to the functional unit (include energy in kWh/MJ and any direct stoichiometric CO2/waste).\n"
        "8. Set 'db_query' on each source to the exact common/IUPAC name of that specific reactant or utility (no generic placeholders).\n"
        "9. For 'flow', use one of: raw_material, ammonia, phosphoric_acid, nitrogen_gaseous, lime_caco3, electricity_grid, thermal_energy, natural_gas, process_water, packaging_input, intermediate_material, finished_product, co2_fossil, n2o, ch4_fossil, nh3_vent, solid_waste.\n"
        "10. Allowed units: kg, g, t, kWh, MWh, MJ, GJ, m3, L, tkm, item, m2.\n"
        "11. Allowed ghg_scope values: scope_1, scope_2, scope_3.\n"
        f"{feedback_block}\n"
        'Output ONLY valid JSON:\n'
        '{"valid_lca":true,"title":"...","nodes":[{"id":"snake_id","type":"source|process|product|environment","name":"Real Step Name","stage":"cradle|gate","ghg_scope":"scope_1|scope_2|scope_3","db_query":"chemical name if source"}],"edges":[{"from":"id","to":"id","flow":"flow_id","kind":"material|energy|emission","amount":1.0,"unit":"kg"}]}'
    )


def _ground_diagram(
    raw: dict[str, Any],
    *,
    prompt: str,
    product_name: str,
    fu_amount: float,
    fu_unit: str,
    scope: str,
    grid_region: str,
    data_mode: DataMode,
    store: Optional[DatabaseStore] = None,
) -> Optional[tuple[str, ProjectDiagram, PipelinePlan, int, list[str]]]:
    raw_nodes = raw.get("nodes")
    raw_edges = raw.get("edges")
    if not isinstance(raw_nodes, list) or not isinstance(raw_edges, list) or not raw_nodes or not raw_edges:
        return None

    known_flows = {f.id: (f.kind, f.default_unit) for f in load_flows()}
    bg_lci = load_background_lci()

    nodes: list[Node] = []
    node_db_queries: dict[str, str] = {}
    seen_ids: set[str] = set()
    for item in raw_nodes[:18]:
        if not isinstance(item, dict):
            continue
        ntype = str(item.get("type") or "process").lower()
        if ntype not in _VALID_NODE_TYPES:
            ntype = "process"
        nid = _slug(str(item.get("id") or item.get("name") or "step"))
        if nid in seen_ids:
            nid = f"{nid}_{len(nodes) + 1}"
        seen_ids.add(nid)
        stage = str(item.get("stage") or ("cradle" if ntype == "source" else "gate")).lower()
        if stage not in _VALID_STAGES:
            stage = "cradle" if ntype == "source" else "gate"
        ghg_scope = str(item.get("ghg_scope") or ("scope_3" if ntype == "source" else "scope_1")).lower()
        if ghg_scope not in _VALID_SCOPES:
            ghg_scope = "scope_3" if ntype == "source" else "scope_1"
        name = str(item.get("name") or nid.replace("_", " ").title()).strip()[:120]
        notes = str(item.get("notes") or "").strip()[:240]
        q_txt = str(item.get("db_query") or name).strip()
        if ntype == "source" and q_txt:
            node_db_queries[nid] = q_txt
        nodes.append(
            Node(
                id=nid,
                type=ntype,  # type: ignore[arg-type]
                name=name,
                stage=stage,  # type: ignore[arg-type]
                ghg_scope=ghg_scope,  # type: ignore[arg-type]
                notes=notes or None,
                source="autonomous flowsheet planner (LLM-proposed structure)",
            )
        )

    # Guarantee product_out and env_sink exist
    prod_node = next((n for n in nodes if n.type == "product"), None)
    if prod_node is None:
        prod_node = Node(id="product_out", type="product", name=f"{product_name} ({fu_amount:g} {fu_unit})", stage="gate")
        nodes.append(prod_node)
        seen_ids.add(prod_node.id)
    env_node = next((n for n in nodes if n.type == "environment"), None)
    if env_node is None:
        env_node = Node(id="env_sink", type="environment", name="Environment", stage="gate")
        nodes.append(env_node)
        seen_ids.add(env_node.id)

    edges: list[Edge] = []
    db_store = store
    if data_mode == "hybrid" and db_store is None:
        try:
            db_store = DatabaseStore()
        except Exception:
            db_store = None

    methods = load_methods()
    gwp_method = methods.get(config.default_method_id()) or methods.get("gwp100_ar6") or next(iter(methods.values()), None)
    db_links = 0
    proxy_inputs: list[str] = []
    grounded_sources: set[str] = set()

    for idx, item in enumerate(raw_edges[:40]):
        if not isinstance(item, dict) or "amount" not in item:
            return None
        src_id = _slug(str(item.get("from") or ""))
        tgt_id = _slug(str(item.get("to") or ""))
        if src_id not in seen_ids or tgt_id not in seen_ids or src_id == tgt_id:
            return None
        try:
            amt = float(item["amount"])
        except (TypeError, ValueError):
            return None
        if not math.isfinite(amt) or amt < 0 or not item.get("unit") or not item.get("flow"):
            return None

        raw_flow = _slug(str(item["flow"]), "unknown")
        raw_kind = str(item.get("kind") or "").lower()
        if raw_kind not in _VALID_KINDS:
            return None
        unit = str(item["unit"]).strip()
        if raw_flow == "electricity_grid" and unit.lower() == "kwh":
            amt = amt / 1000.0
            unit = "MWh"

        # Preserve unmapped substances. A missing factor is a visible gap, not CO2.
        flow_id = raw_flow if raw_flow in known_flows else f"unmapped_{raw_flow}"
        if raw_flow not in known_flows:
            proxy_inputs.append(raw_flow)
        notes = str(item.get("notes") or "").strip()[:200]
        db_query = str(item.get("db_query") or node_db_queries.get(src_id) or "").strip()
        data_type = "estimated"
        source_txt = f"LLM-proposed stoichiometry ({notes or raw_flow}; replace with supplier data)"

        # Ground material/energy inputs in real DatabaseStore when in hybrid mode.
        src_node = next((n for n in nodes if n.id == src_id), None)
        if (
            data_mode == "hybrid"
            and db_store is not None
            and gwp_method is not None
            and src_node is not None
            and src_node.type == "source"
            and src_id not in grounded_sources
            and flow_id not in {"electricity_grid", "thermal_energy"}
            and db_query
        ):
            try:
                cands = rank_db_candidates([db_query], data_mode="hybrid", prefer_unit=unit, store=db_store, limit=3)
                matched = next((c for c in cands if _has_name_overlap(db_query, c.name)), None)
                if matched is not None:
                    db_amt = _convert_qty(amt, unit, matched.unit)
                    # Only a physical inventory can be expanded into this graph. An LCIA
                    # category score (even kg CO2e) is not an elementary flow.
                    if db_amt is not None and db_amt > 0 and matched.score >= 0.8:
                        sub = tools.db_provider_subdiagram(
                            matched.db_id, matched.process_id, data_mode=data_mode, store=db_store,
                        )
                        if usable_inventory(sub, unit):
                            src_node.sub_diagram = sub
                            src_node.source = f"db:{matched.db_id}/{matched.process_id} ({matched.name})"
                            grounded_sources.add(src_id)
                            db_links += 1
                            source_txt += f"; inventory: {src_node.source}"
            except Exception:
                pass

        if flow_id in bg_lci and src_id not in grounded_sources and src_node is not None and src_node.type == "source":
            source_txt = f"{source_txt}; starter background_lci ({flow_id}) proxy — verify with supplier data"
            if flow_id == "raw_material":
                label = db_query or src_node.name
                if label not in proxy_inputs:
                    proxy_inputs.append(label)
        elif raw_flow not in known_flows and raw_kind == "material" and src_id not in grounded_sources:
            label = db_query or raw_flow
            if raw_flow not in proxy_inputs and label not in proxy_inputs:
                proxy_inputs.append(label)

        edges.append(
            Edge(
                id=f"e_auto_{idx}",
                **{"from": src_id, "to": tgt_id},
                flow=flow_id,
                kind=raw_kind,  # type: ignore[arg-type]
                amount=round(amt, 6),
                unit=unit,
                source=source_txt,
                data_type=data_type,  # type: ignore[arg-type]
                notes=notes or None,
            )
        )

    title = str(raw.get("title") or f"{product_name} ({fu_amount:g} {fu_unit})").strip()[:120]
    meta = ProjectMetadata(
        name=title,
        functional_unit=FunctionalUnit(node=prod_node.id, amount=float(fu_amount), unit=fu_unit),
        method=gwp_method.id if gwp_method is not None else config.default_method_id(),
        scope=scope,  # type: ignore[arg-type]
        grid_region=grid_region,
        data_status="derived" if db_links > 0 else "structural",
        description=(
            f"Autonomously synthesized multi-step flowsheet ({db_links} DB link(s), "
            f"{len(proxy_inputs)} screening proxy input(s)). Review and replace proxy factors with plant data."
        ),
    )
    diagram = ProjectDiagram(project=meta, nodes=nodes, edges=edges, parameters=[])
    repaired, _vr, _logs = repair_diagram(assign_layout_coordinates(diagram))

    plan_stages = [
        PipelineStage(
            id=n.id,
            name=n.name,
            node_type=n.type,  # type: ignore[arg-type]
            stage=n.stage or "gate",  # type: ignore[arg-type]
            ghg_scope=n.ghg_scope or "scope_1",  # type: ignore[arg-type]
            notes=n.notes or "",
        )
        for n in repaired.nodes
        if n.type in {"source", "process", "transport", "waste", "product", "environment"}
    ]
    plan = PipelinePlan(
        title=title,
        product_name=product_name,
        blueprint_id=scope,
        stages=plan_stages,
        approved=False,
        rationale=(
            f"Autonomously generated via {config.agent_provider()} "
            f"({db_links} DB-linked precursor(s), {len(proxy_inputs)} proxy input(s))."
        ),
    )
    return title, repaired, plan, db_links, list(dict.fromkeys(proxy_inputs))


def _reachability_errors(diagram: ProjectDiagram) -> list[str]:
    fu_node = diagram.project.functional_unit.node
    rev: dict[str, set[str]] = {}
    for e in diagram.edges:
        rev.setdefault(e.target_node, set()).add(e.source_node)
    seen = {fu_node}
    stack = [fu_node]
    while stack:
        cur = stack.pop()
        for src in rev.get(cur, ()):
            if src not in seen:
                seen.add(src)
                stack.append(src)
    dead = [n.id for n in diagram.nodes if n.type in {"source", "process", "transport"} and n.id not in seen]
    return [f"Unreachable node(s) cannot reach '{fu_node}': {', '.join(dead)}"] if dead else []


def synthesize_flowsheet(
    prompt: str,
    *,
    product_name: str,
    fu_amount: float,
    fu_unit: str,
    scope: str,
    grid_region: str,
    data_mode: DataMode,
    store: Optional[DatabaseStore] = None,
) -> Optional[FlowsheetSynthesisResult]:
    """Ask the configured LLM (e.g. local Ollama, no API key) to build a multi-step flowsheet,
    ground every precursor in DatabaseStore/starter LCI, validate, and retry once if needed.
    """
    if config.agent_provider() == "none":
        return None

    repair_feedback = ""
    total_usage: dict[str, Any] = {}
    for _attempt in range(2):
        instruction = _build_instruction(
            prompt,
            product_name=product_name,
            fu_amount=fu_amount,
            fu_unit=fu_unit,
            scope=scope,
            grid_region=grid_region,
            repair_feedback=repair_feedback,
        )
        call_res = call_llm_json(instruction, max_tokens=2000)
        if call_res is None:
            return None
        parsed, usage = call_res
        total_usage = {
            "provider": usage.get("provider"),
            "model": usage.get("model"),
            "input_tokens": int(total_usage.get("input_tokens", 0)) + int(usage.get("input_tokens", 0)),
            "output_tokens": int(total_usage.get("output_tokens", 0)) + int(usage.get("output_tokens", 0)),
            "total_tokens": int(total_usage.get("total_tokens", 0)) + int(usage.get("total_tokens", 0)),
        }
        if parsed.get("valid_lca") is False:
            return None

        grounded = _ground_diagram(
            parsed,
            prompt=prompt,
            product_name=product_name,
            fu_amount=fu_amount,
            fu_unit=fu_unit,
            scope=scope,
            grid_region=grid_region,
            data_mode=data_mode,
            store=store,
        )
        if grounded is None:
            repair_feedback = "Response must include non-empty 'nodes' and 'edges' arrays."
            continue

        title, diagram, plan, db_links, proxy_inputs = grounded
        vr = tools.validate_project(diagram)
        proc_count = sum(1 for n in diagram.nodes if n.type == "process")
        errs = [i.message for i in vr.issues if i.severity == "error"] + _reachability_errors(diagram)
        if proc_count < 2:
            errs.append(f"Need at least 2 sequential process unit-operation nodes (got {proc_count}).")
        if not errs:
            return FlowsheetSynthesisResult(
                title=title,
                diagram=diagram,
                plan=plan,
                usage=total_usage,
                db_links=db_links,
                proxy_inputs=proxy_inputs,
            )
        repair_feedback = "; ".join(errs[:6])

    return None
