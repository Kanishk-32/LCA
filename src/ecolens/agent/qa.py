from __future__ import annotations

import re
from typing import Any, Optional

from ecolens import config
from ecolens.agent import tools
from ecolens.agent.calc import convert_agent_unit
from ecolens.agent.schemas import AgentSession, PlaybookSpec, QaGateResult, QaSummary
from ecolens.api.schemas import CalculateResponse
from ecolens.data_io.library import load_background_lci, load_methods
from ecolens.databases import DatabaseStore
from ecolens.graph import ValidationReport
from ecolens.models import ProjectDiagram
from ecolens.units import UnitError, convert

_CLIMATE_CATEGORY_ALIASES = {"climate change", "climate change total", "gwp", "gwp100"}


def _normalize_category_name(value: str) -> str:
    return re.sub(r"[\s_\-]+", " ", (value or "").strip().lower())


def _split_band_unit(unit: str) -> Optional[tuple[str, str]]:
    """Split a per-basis band unit such as 'kg CO2e per kg' into (numerator, denominator)."""
    text = (unit or "").strip()
    if not text:
        return None
    parts = re.split(r"\s+per\s+", text, maxsplit=1, flags=re.I)
    if len(parts) == 2:
        numerator, denominator = parts[0].strip(), parts[1].strip()
    elif "/" in text:
        numerator, denominator = (part.strip() for part in text.rsplit("/", 1))
    else:
        return None
    if not numerator or not denominator:
        return None
    return numerator, denominator


def _split_impact_unit(unit: str) -> tuple[str, str]:
    """Split 'kg CO2e' into its physical unit prefix and normalized reference substance."""
    text = (unit or "").strip()
    if not text:
        return "", ""
    parts = text.split(None, 1)
    if len(parts) == 2:
        return parts[0], re.sub(r"\s+", "", parts[1]).lower()
    return text, ""


def _band_per_basis_value(
    total_impact: float,
    impact_unit: str,
    fu_amount: float,
    fu_unit: str,
    band_unit: str,
) -> tuple[Optional[float], str]:
    """Convert an absolute FU-scaled impact total into the band's per-basis unit.

    Returns ``(value, reason)`` where ``value`` is None when the units cannot be
    reconciled (the caller skips and discloses the band instead of guessing).
    """
    split = _split_band_unit(band_unit)
    if split is None:
        return None, f"unrecognized band unit '{band_unit}'"
    band_numerator, band_denominator = split
    impact_prefix, impact_ref = _split_impact_unit(impact_unit)
    band_prefix, band_ref = _split_impact_unit(band_numerator)
    if not impact_prefix or not band_prefix:
        return None, f"unrecognized unit '{impact_unit}' or '{band_numerator}'"
    if impact_ref != band_ref:
        return None, f"impact unit '{impact_unit}' is not comparable with '{band_numerator}'"
    try:
        numerator_factor = convert(1.0, impact_prefix, band_prefix)
        fu_in_band_denominator = convert(fu_amount, fu_unit, band_denominator)
    except UnitError as exc:
        return None, f"unit conversion failed ({exc})"
    if fu_in_band_denominator <= 0.0:
        return None, f"functional-unit amount is zero in '{band_denominator}'"
    return (
        float(total_impact) * float(numerator_factor) / float(fu_in_band_denominator),
        "",
    )


def _resolve_sanity_category(calc_res: CalculateResponse, category: str) -> Any:
    """Find the LCIA category result matching a playbook sanity band's category."""
    normalized = _normalize_category_name(category)
    is_climate = normalized in _CLIMATE_CATEGORY_ALIASES
    impacts = calc_res.result.category_impacts
    primary_method_id = calc_res.result.solution.method_id
    default_method_id = config.default_method_id()
    best: Any = None
    best_key: Optional[tuple[int, int, int, int]] = None
    for idx, ci in enumerate(impacts):
        ci_norm = _normalize_category_name(ci.category)
        method_norm = _normalize_category_name(ci.method_id)
        if normalized and normalized == method_norm:
            rank: Optional[int] = 0
        elif ci_norm == normalized:
            rank = 0
        elif is_climate and (
            ci_norm in _CLIMATE_CATEGORY_ALIASES or "climate" in ci_norm or "gwp" in ci_norm
        ):
            rank = 0 if ci_norm in _CLIMATE_CATEGORY_ALIASES else 1
        elif normalized and normalized in ci_norm:
            rank = 2
        elif ci_norm and ci_norm in normalized:
            rank = 3
        else:
            rank = None
        if rank is None:
            continue
        key = (
            rank,
            0 if ci.method_id == primary_method_id else 1,
            0 if ci.method_id == default_method_id else 1,
            idx,
        )
        if best_key is None or key < best_key:
            best_key = key
            best = ci
    return best


def _normalize_db_climate_unit(score: float, unit: str) -> float:
    low = unit.lower().strip().replace("₂", "2").replace(" ", "")
    if "co2" not in low:
        raise ValueError(f"Unrecognized climate score unit: {unit}")
    for prefix, scale in (("kg", 1.), ("kilogram", 1.), ("g", 0.001), ("metricton", 1000.), ("t", 1000.)):
        if low.startswith(prefix):
            return score * scale
    raise ValueError(f"Unrecognized mass unit: {unit}")


def run_qa_gates(
    session: AgentSession,
    diagram: ProjectDiagram,
    *,
    playbook: Optional[PlaybookSpec] = None,
    validation: Optional[ValidationReport] = None,
    calculation: Optional[CalculateResponse] = None,
    store: Optional[DatabaseStore] = None,
    run_mc: bool = True,
) -> QaSummary:
    """Evaluate core and sector-specific gates and assign A/B/C/Blocked grade."""
    gates: list[QaGateResult] = []
    reasons: list[str] = []

    val_report = validation or tools.validate_project(diagram)

    # 1. G-VALID
    error_issues = [i for i in val_report.issues if i.severity == "error"]
    gates.append(
        QaGateResult(
            id="G-VALID",
            status="pass" if val_report.valid else "fail",
            message="Graph passes structural and validation rules."
            if val_report.valid
            else f"{len(error_issues)} blocking error(s): {error_issues[0].message}",
            details={"errors": [i.code for i in error_issues]},
        )
    )
    if not val_report.valid:
        reasons.append("Critical validation errors block calculation.")

    # 1b. G-REACH (graph reachability from functional unit product node, scoped to active stages)
    from ecolens.data_io import load_scopes

    scope_map = {s.id: set(s.included_stages) for s in load_scopes()}
    active_stages = scope_map.get(diagram.project.scope or "", {"cradle", "gate", "use", "grave"})

    fu_node = diagram.project.functional_unit.node
    rev_adj: dict[str, set[str]] = {}
    fwd_adj: dict[str, set[str]] = {}
    for e in diagram.edges:
        rev_adj.setdefault(e.target_node, set()).add(e.source_node)
        fwd_adj.setdefault(e.source_node, set()).add(e.target_node)

    can_reach_fu: set[str] = {fu_node}
    stack = [fu_node]
    while stack:
        cur = stack.pop()
        for src in rev_adj.get(cur, ()):
            if src not in can_reach_fu:
                can_reach_fu.add(src)
                stack.append(src)

    # Waste sinks are valid downstream branches if fed by a node that reaches the FU.
    reachable_from_core: set[str] = set(can_reach_fu)
    w_stack = list(can_reach_fu)
    while w_stack:
        cur = w_stack.pop()
        for tgt in fwd_adj.get(cur, ()):
            if tgt not in reachable_from_core:
                reachable_from_core.add(tgt)
                w_stack.append(tgt)

    in_scope_nodes = [
        n
        for n in diagram.nodes
        if n.type not in {"environment", "boundary"} and (not n.stage or n.stage in active_stages or n.id == fu_node)
    ]
    unreachable_core = [
        n.id
        for n in in_scope_nodes
        if n.type in {"source", "process", "transport"} and n.id not in can_reach_fu
    ]
    unreachable_waste = [
        n.id
        for n in in_scope_nodes
        if n.type == "waste" and n.id not in reachable_from_core
    ]
    dead_nodes = unreachable_core + unreachable_waste
    gates.append(
        QaGateResult(
            id="G-REACH",
            status="fail" if unreachable_core else ("warn" if unreachable_waste else "pass"),
            message=(
                f"All {len(in_scope_nodes)} active in-scope nodes are connected to the functional unit."
                if not dead_nodes
                else f"Disconnected/unreachable in-scope node(s) detected: {', '.join(dead_nodes[:6])}."
            ),
            details={"unreachable_core": unreachable_core, "unreachable_waste": unreachable_waste},
        )
    )
    if unreachable_core:
        reasons.append(f"Disconnected process/source node(s) cannot reach the functional unit: {', '.join(unreachable_core[:5])}.")
    elif unreachable_waste:
        reasons.append(f"Unconnected waste node(s): {', '.join(unreachable_waste[:5])}.")

    # 2. G-BALANCE (mass, energy, double-counting, renewable-evidence & duplicate-credit checks)
    bal_issues = [
        i
        for i in val_report.issues
        if i.code
        in {
            "mass_balance_mismatch",
            "energy_balance_mismatch",
            "possible_double_counting",
            "duplicate_avoided_credit",
            "recycled_content_plus_eol_credit",
            "unsubstantiated_renewable_claim",
        }
    ]
    gates.append(
        QaGateResult(
            id="G-BALANCE",
            status="pass" if not bal_issues else "warn",
            message="Mass, energy, renewable accounting, and double-counting checks passed."
            if not bal_issues
            else "; ".join(i.message for i in bal_issues[:2]),
        )
    )
    if any(
        i.code in {"possible_double_counting", "duplicate_avoided_credit", "recycled_content_plus_eol_credit"}
        for i in bal_issues
    ):
        reasons.append("Potential double counting or overlapping recycling credit flagged in model checks.")
    if any(i.code == "unsubstantiated_renewable_claim" for i in bal_issues):
        reasons.append("Renewable electricity selected without PPA/contractual verification.")

    # 3. G-UNITS
    unit_issues = [
        i for i in val_report.issues if i.code in {"invalid_unit", "incompatible_flow_units", "incompatible_method_unit", "invalid_functional_unit"}
    ]
    gates.append(
        QaGateResult(
            id="G-UNITS",
            status="pass" if not unit_issues else "fail",
            message="All flow, method, and functional units are compatible." if not unit_issues else unit_issues[0].message,
        )
    )

    # 4. G-FU
    fu_issues = [
        i for i in val_report.issues if i.code in {"no_steps_in_scope", "missing_functional_unit_node", "unlinked_product", "functional_unit_mismatch"}
    ]
    gates.append(
        QaGateResult(
            id="G-FU",
            status="pass" if not fu_issues else "fail",
            message="Functional unit node is connected inside active scope." if not fu_issues else fu_issues[0].message,
        )
    )

    # 5. G-SOLVE
    calc_res = calculation
    solve_err: Optional[str] = None
    if calc_res is None and val_report.valid:
        try:
            calc_res = tools.calculate_project(diagram)
        except Exception as exc:
            solve_err = str(exc)

    if calc_res is not None:
        reconciled = bool(getattr(calc_res.result, "reconciled", True))
        rec_delta = float(getattr(calc_res.result, "reconciliation_delta", 0.0))
        zero_scaled = list(getattr(calc_res.result, "zero_scaling_nodes", []) or [])
        solve_ok = reconciled and not zero_scaled
        gates.append(
            QaGateResult(
                id="G-SOLVE",
                status="pass" if solve_ok else "warn",
                message=(
                    f"Solved & reconciled: {calc_res.result.solution.total_impact:.4g} {calc_res.result.solution.impact_unit}."
                    if solve_ok
                    else (
                        f"Solved with {len(zero_scaled)} zero-scaling node(s) ({', '.join(zero_scaled[:3])})."
                        if zero_scaled
                        else f"Solved with reconciliation delta {rec_delta:.4g}: {calc_res.result.solution.total_impact:.4g} {calc_res.result.solution.impact_unit}."
                    )
                ),
                details={
                    "total_impact": calc_res.result.solution.total_impact,
                    "impact_per_unit": calc_res.result.impact_per_unit,
                    "unit": calc_res.result.solution.impact_unit,
                    "reconciled": reconciled,
                    "reconciliation_delta": rec_delta,
                    "zero_scaling_nodes": zero_scaled,
                },
            )
        )
        if not reconciled:
            reasons.append("Box contribution total did not reconcile within numerical tolerance.")
        if zero_scaled:
            reasons.append("One or more technosphere process nodes solved with zero scaling factor.")
    else:
        gates.append(
            QaGateResult(
                id="G-SOLVE",
                status="fail",
                message=solve_err or "Cannot solve because validation failed.",
            )
        )
        reasons.append(solve_err or "Calculation blocked.")

    # 6. G-COMPLETE (missing characterization factor check via report_missing_factors)
    completeness_pct = 100.0
    non_climate_criteria = {
        "nox", "sox", "pm", "voc", "waste_heat", "hcl_air", "hf_air", "mercury_air", "cyanide_water", "dioxins_air",
        "bottom_ash", "solid_waste", "fly_ash_residue", "mining_waste_rock", "tailings", "co2_biogenic",
    }
    if calc_res is not None:
        mf = tools.check_missing_factors(diagram)
        completeness_pct = round(float(mf.completeness_pct), 1)
        all_missing = [item.flow_id for item in mf.missing_flows]
        relevant_missing = (
            [fid for fid in all_missing if fid not in non_climate_criteria]
            if diagram.project.method == "gwp100_ar6"
            else all_missing
        )
        if not mf.total_biosphere_flows:
            completeness_pct = 0.0
            gates.append(QaGateResult(id="G-COMPLETE", status="na", message="No active emissions. Coverage is unavailable."))
            reasons.append("No active biosphere flows; do not interpret this as a zero footprint.")
        elif relevant_missing:
            gates.append(
                QaGateResult(
                    id="G-COMPLETE",
                    status="warn",
                    message=f"{len(relevant_missing)} emission flow(s) uncharacterized in {diagram.project.method}: {', '.join(relevant_missing[:4])}.",
                    details={"uncharacterized": all_missing, "coverage_pct": completeness_pct},
                )
            )
            reasons.append("Uncharacterized emission flows score 0 under selected LCIA method.")
        elif all_missing:
            gates.append(
                QaGateResult(
                    id="G-COMPLETE",
                    status="pass",
                    message=(
                        f"{mf.characterized_count} GHG flow(s) characterized; non-GHG pollutants "
                        f"({', '.join(all_missing[:4])}) tracked separately (switch method to ef_3_1 to score)."
                    ),
                    details={"uncharacterized": all_missing, "coverage_pct": completeness_pct},
                )
            )
        else:
            gates.append(
                QaGateResult(
                    id="G-COMPLETE",
                    status="pass",
                    message=f"100% of {mf.characterized_count} biosphere flow(s) characterized.",
                    details={"coverage_pct": 100.0},
                )
            )
    else:
        gates.append(QaGateResult(id="G-COMPLETE", status="na", message="Skipped because model did not solve."))
        completeness_pct = 0.0

    # 7. G-BACKGROUND (upstream burden coverage for source nodes)
    bg_keys = set(load_background_lci().keys())
    uncovered_sources: list[str] = []
    for node in diagram.nodes:
        if node.type != "source":
            continue
        if session.data_mode == "hybrid" and node.sub_diagram is not None:
            continue
        out_edges = [e for e in diagram.edges if e.source_node == node.id]
        if any(e.flow in bg_keys for e in out_edges):
            if not all(e.flow in bg_keys for e in out_edges if e.kind != "emission"):
                uncovered_sources.append(node.name)
            continue
        if any(e.kind == "emission" for e in out_edges):
            continue
        # If linked process outputs explicit emissions, note generic feedstock upstream gap clearly
        uncovered_sources.append(node.name)

    if uncovered_sources:
        gates.append(
            QaGateResult(
                id="G-BACKGROUND",
                status="warn",
                message=(
                    "Custom feedstock supply without background LCI upstream factor: "
                    + ", ".join(uncovered_sources[:3])
                    + (" (link a database provider or add upstream emissions)." if session.data_mode == "hybrid" else " (modeled strictly from foreground inputs).")
                ),
                details={"uncovered_sources": uncovered_sources},
            )
        )
        reasons.append("One or more raw material inputs have no upstream background LCI factor.")
    else:
        gates.append(
            QaGateResult(
                id="G-BACKGROUND",
                status="pass",
                message="All energy, transport, and utility inputs carry starter/DB upstream burdens.",
            )
        )

    # 8. G-SANITY (playbook sanity bands when defined)
    if calc_res is not None and playbook is not None and playbook.sanity_bands:
        fu_amt = max(1e-9, float(calc_res.result.functional_unit_amount))
        fu_unit = str(calc_res.result.functional_unit_unit or "")
        evaluated: list[dict[str, object]] = []
        skipped: list[dict[str, str]] = []
        failed_msgs: list[str] = []
        for band in playbook.sanity_bands:
            per_unit: Optional[float]
            skip_reason = ""
            if "gross" in band.basis.lower():
                cat_impact = _resolve_sanity_category(calc_res, band.category)
                if cat_impact is None:
                    per_unit, skip_reason = None, f"no LCIA category matching '{band.category}'"
                else:
                    gross_total: Optional[float] = None
                    gross_unit = ""
                    if cat_impact.method_id == calc_res.result.solution.method_id:
                        gross_total = sum(
                            b.impact for b in calc_res.result.contributions.by_box if b.impact > 0.0
                        )
                        gross_unit = str(
                            calc_res.result.contributions.impact_unit
                            or calc_res.result.solution.impact_unit
                            or ""
                        )
                    else:
                        from ecolens.api.services import resolve_method_and_region
                        from ecolens.engine import run_lca

                        methods_map = load_methods()
                        gross_method = methods_map.get(cat_impact.method_id)
                        if gross_method is None:
                            skip_reason = f"impact method '{cat_impact.method_id}' unavailable"
                        else:
                            try:
                                scoped, _primary, _all, region, _grid = resolve_method_and_region(diagram)
                                gross_res = run_lca(scoped, gross_method, region=region)
                                gross_total = sum(
                                    b.impact for b in gross_res.contributions.by_box if b.impact > 0.0
                                )
                                gross_unit = str(
                                    gross_res.contributions.impact_unit or gross_method.unit or ""
                                )
                            except Exception as exc:
                                skip_reason = f"could not evaluate '{band.category}' gross impact ({exc})"
                    if skip_reason or gross_total is None:
                        per_unit = None
                    else:
                        per_unit, skip_reason = _band_per_basis_value(
                            gross_total, gross_unit, fu_amt, fu_unit, band.unit
                        )
            else:
                cat_impact = _resolve_sanity_category(calc_res, band.category)
                if cat_impact is None:
                    per_unit, skip_reason = None, f"no LCIA category matching '{band.category}'"
                else:
                    per_unit, skip_reason = _band_per_basis_value(
                        float(cat_impact.total_impact),
                        str(cat_impact.impact_unit or ""),
                        fu_amt,
                        fu_unit,
                        band.unit,
                    )
            if per_unit is None:
                skipped.append(
                    {
                        "category": band.category,
                        "unit": band.unit,
                        "basis": band.basis,
                        "reason": skip_reason or "unit mismatch",
                    }
                )
                continue
            in_band = band.min <= per_unit <= band.max
            entry = {
                "category": band.category,
                "basis": band.basis,
                "unit": band.unit,
                "per_unit": per_unit,
                "min": band.min,
                "max": band.max,
                "in_band": in_band,
            }
            evaluated.append(entry)
            if not in_band:
                failed_msgs.append(
                    f"Impact {per_unit:.4g} {band.unit} lies outside reference range [{band.min:g}, {band.max:g}] ({band.basis}); verify inputs."
                )

        skipped_note = ""
        if skipped:
            skipped_note = f" Skipped {len(skipped)} band(s): " + "; ".join(
                f"{item['category']} ({item['reason']})" for item in skipped
            )

        if evaluated:
            primary = next((e for e in evaluated if not e["in_band"]), evaluated[0])
            details: dict[str, object] = {
                "per_unit": primary["per_unit"],
                "min": primary["min"],
                "max": primary["max"],
            }
            if len(evaluated) > 1:
                details["bands"] = evaluated
            if skipped:
                details["skipped"] = skipped
            if failed_msgs:
                gates.append(
                    QaGateResult(
                        id="G-SANITY",
                        status="warn",
                        message="; ".join(failed_msgs) + skipped_note,
                        details=details,
                    )
                )
                reasons.append("Result falls outside documented sanity band.")
            elif skipped:
                gates.append(
                    QaGateResult(
                        id="G-SANITY",
                        status="warn",
                        message=f"All {len(evaluated)} evaluated reference sanity band(s) passed.{skipped_note}",
                        details=details,
                    )
                )
                reasons.append("Some documented reference sanity bands could not be evaluated.")
            else:
                first = evaluated[0]
                msg = (
                    f"Impact {first['per_unit']:.4g} {first['unit']} is within expected range [{first['min']:g}, {first['max']:g}] ({first['basis']})."
                    if len(evaluated) == 1
                    else f"All {len(evaluated)} reference sanity bands passed."
                )
                gates.append(QaGateResult(id="G-SANITY", status="pass", message=msg, details=details))
        else:
            gates.append(
                QaGateResult(
                    id="G-SANITY",
                    status="warn" if skipped else "na",
                    message="No reference sanity band could be evaluated." + skipped_note,
                    details={"skipped": skipped},
                )
            )
            if skipped:
                reasons.append("No documented reference sanity band could be evaluated.")
    else:
        gates.append(
            QaGateResult(
                id="G-SANITY",
                status="na",
                message="No preset literature band defined for custom product model.",
            )
        )

    # 9. G-XCHECK (STRICTLY N/A when data_mode == "no_database")
    if session.data_mode == "no_database":
        gates.append(
            QaGateResult(
                id="G-XCHECK",
                status="na",
                message="Skipped (N/A) because session data_mode is 'no_database'.",
            )
        )
    elif (calc_res is not None and session.selected_db_ref is not None
          and diagram.project.method in {"gwp100_ar6", "ef31_climate_change"}):
        try:
            ref = session.selected_db_ref
            db_store = store or DatabaseStore()
            methods = db_store.list_lcia_methods()
            ef_method = (
                next((m for m in methods if m.name == "EF v3.1"), None)
                or next((m for m in methods if "ipcc 2021" in m.name.lower()), None)
                or (methods[0] if methods else None)
            )
            if ef_method is None:
                gates.append(QaGateResult(id="G-XCHECK", status="na", message="No DB LCIA method available for cross-check."))
            else:
                db_sol = tools.solve_db_reference(
                    ref.db_id,
                    ref.process_id,
                    lcia_method_id=ef_method.id,
                    amount=1.0,
                    data_mode=session.data_mode,
                    store=db_store,
                )
                climate_cat = next(
                    (c for c in db_sol.category_scores if "climate" in c.category_name.lower() or "gwp" in c.category_name.lower()),
                    None,
                )
                if climate_cat is not None and float(climate_cat.total_impact) != 0.0:
                    db_per_unit = _normalize_db_climate_unit(climate_cat.total_impact, climate_cat.unit)
                    tol = playbook.crosscheck.tolerance_pct if (playbook and playbook.crosscheck) else 35.0
                    model_val = float(calc_res.result.impact_per_unit)
                    # The DB solve is per 1 process unit. Convert the model's per-FU value into
                    # the DB process unit before comparing, otherwise kg-vs-item/t comparisons
                    # produce meaningless deltas.
                    db_unit = (ref.unit or "").strip()
                    fu_unit = (session.functional_unit.unit or "").strip()
                    if not db_unit or not fu_unit:
                        raise ValueError("Missing reference unit")
                    # Convert per-fu_unit impact to per-db_unit (e.g., kg CO2e/t × 0.001 t/kg = kg CO2e/kg).
                    model_val *= convert_agent_unit(1.0, db_unit, fu_unit)
                    diff_pct = (abs(model_val - db_per_unit) / max(1e-9, abs(db_per_unit))) * 100.0
                    gates.append(
                        QaGateResult(
                            id="G-XCHECK",
                            status="pass" if diff_pct <= tol else "warn",
                            message=f"Model {model_val:.4g} vs DB '{ref.name}' {db_per_unit:.4g} kg CO2e (delta {diff_pct:.1f}%, tol {tol:g}%).",
                            details={"db_value": db_per_unit, "model_value": model_val, "delta_pct": round(diff_pct, 2), "method": ef_method.name},
                        )
                    )
                else:
                    gates.append(QaGateResult(id="G-XCHECK", status="na", message=f"Linked DB process '{ref.name}' has no non-zero climate score in {ef_method.name}."))
        except Exception as exc:
            gates.append(QaGateResult(id="G-XCHECK", status="na", message=f"DB cross-check skipped ({exc})."))
    else:
        gates.append(QaGateResult(id="G-XCHECK", status="na", message="No confirmed DB anchor linked."))

    # 10. G-UNCERT (Monte Carlo fixed-seed CV)
    cv_pct: Optional[float] = None
    if calc_res is not None and run_mc:
        try:
            mc = tools.project_uncertainty(diagram, iterations=config.default_mc_iterations(), seed=42)
            cv_pct = round(float(mc.cv_pct), 2)
            gates.append(
                QaGateResult(
                    id="G-UNCERT",
                    status="pass" if cv_pct < 35.0 else "warn",
                    message=f"Monte Carlo mean {mc.mean:.4g} (p5={mc.p5:.4g}, p95={mc.p95:.4g}, CV={cv_pct:.1f}%).",
                    details={"mean": mc.mean, "p5": mc.p5, "p95": mc.p95, "cv_pct": cv_pct},
                )
            )
        except Exception as exc:
            gates.append(QaGateResult(id="G-UNCERT", status="warn", message=f"Uncertainty check incomplete: {exc}"))
    else:
        gates.append(QaGateResult(id="G-UNCERT", status="na", message="Monte Carlo uncertainty not executed."))

    # 11. G-PROV (100% provenance source + data_type, plus synthetic/illustrative disclosure)
    missing_prov = [e.flow for e in diagram.edges if not e.source or not e.data_type]
    illustrative_flows = [
        e.flow
        for e in diagram.edges
        if any(tok in (e.source or "").lower() for tok in ("illustrative", "placeholder", "hypothetical"))
    ]
    zero_amt_flows = [e.flow for e in diagram.edges if abs(float(e.amount)) <= 1e-18 and not e.formula]
    if missing_prov or zero_amt_flows:
        prov_msg_parts = []
        if missing_prov:
            prov_msg_parts.append(f"{len(missing_prov)} edge(s) missing source/data_type")
        if zero_amt_flows:
            prov_msg_parts.append(f"{len(zero_amt_flows)} zero-amount flow(s) require verification")
        prov_status = "warn"
        prov_msg = "; ".join(prov_msg_parts) + "."
    elif illustrative_flows or diagram.project.data_status == "synthetic":
        prov_status = "warn"
        prov_msg = f"Includes illustrative/assumed entries ({', '.join(dict.fromkeys(illustrative_flows[:3])) or 'synthetic'}); do not report as measured data."
    else:
        prov_status = "pass"
        prov_msg = "All flows carry provenance source and data_type."
    gates.append(
        QaGateResult(
            id="G-PROV",
            status=prov_status,  # type: ignore[arg-type]
            message=prov_msg,
        )
    )
    if missing_prov:
        reasons.append("Some flows lack explicit provenance metadata.")
    if zero_amt_flows:
        reasons.append("Zero-amount inventory flows detected; confirm verified zero vs missing data.")
    if illustrative_flows or diagram.project.data_status == "synthetic":
        reasons.append("Model contains illustrative assumptions or synthetic benchmark entries.")

    # Optional fertilizer domain checks (F1-F5) when running a fertilizer playbook
    if playbook is not None and playbook.id.startswith("fertilizer_"):
        from ecolens.engine.fertilizer_physics import UREA_HYDROLYSIS_CO2_KG_PER_T

        pb_id = playbook.id
        is_c2g = (diagram.project.scope or "") == "cradle_to_grave"
        has_urea_flow = any(e.flow == "urea" for e in diagram.edges)
        field_nodes = {n.id for n in diagram.nodes if "field" in n.id.lower() or "field" in n.name.lower()}

        # F2: Mandatory urea soil CO2 hydrolysis in cradle-to-grave
        if is_c2g and has_urea_flow:
            field_co2 = sum(
                float(e.amount)
                for e in diagram.edges
                if e.source_node in field_nodes and e.flow in {"co2_fossil", "co2_biogenic"}
            )
            low_b = UREA_HYDROLYSIS_CO2_KG_PER_T * 0.95
            high_b = UREA_HYDROLYSIS_CO2_KG_PER_T * 1.05
            f2_ok = low_b <= field_co2 <= high_b
            gates.append(
                QaGateResult(
                    id="G-FERT-HYDROLYSIS",
                    status="pass" if f2_ok else "warn",
                    message=(
                        f"Urea soil hydrolysis CO2 verified ({field_co2:.1f} kg CO2/t vs IPCC 733.3 kg/t)."
                        if f2_ok
                        else f"Cradle-to-grave urea model expects ~733.3 kg CO2/t hydrolysis in field stage (found {field_co2:.1f})."
                    ),
                )
            )
            if not f2_ok:
                reasons.append("Urea soil hydrolysis CO2 deviates from IPCC Eq. 11.13 (733.3 kg CO2/t).")

        # F5: Multi-impact trade-off alert for NH3 / NO3- / PO43-
        has_reactive_n_or_p = any(
            e.flow in {"nh3_vent", "nitrate_water", "phosphate_water"} for e in diagram.edges
        )
        if has_reactive_n_or_p and diagram.project.method == "gwp100_ar6":
            gates.append(
                QaGateResult(
                    id="G-FERT-TRADEOFF",
                    status="pass",
                    message=(
                        f"Reactive nutrient losses tracked in {pb_id}; inspect EF v3.1 Acidification and "
                        "Eutrophication alongside GWP100 to avoid burden-shifting."
                    ),
                )
            )

    # Assign final confidence grade
    if any(g.status == "fail" for g in gates) or not val_report.valid or calc_res is None:
        grade = "Blocked"
    else:
        high_assumptions = sum(1 for a in session.assumptions if a.effect == "high")
        has_bg_warn = any(g.id == "G-BACKGROUND" and g.status == "warn" for g in gates)
        has_complete_warn = any(g.id == "G-COMPLETE" and g.status == "warn" for g in gates)
        has_sanity_warn = any(g.id == "G-SANITY" and g.status == "warn" for g in gates)
        if (has_complete_warn or has_bg_warn or has_sanity_warn or high_assumptions >= 2
                or illustrative_flows or diagram.project.data_status == "synthetic"
                or not completeness_pct or any(e.flow.startswith("unmapped_") for e in diagram.edges)):
            grade = "C"
        elif high_assumptions >= 1 or (cv_pct is not None and cv_pct >= 15.0) or missing_prov:
            grade = "B"
        else:
            grade = "A"
        # A fully screening/estimated model cannot earn an A grade: no primary measured
        # data means the result is an order-of-magnitude estimate by construction.
        data_types = {(e.data_type or "estimated") for e in diagram.edges}
        if grade == "A" and ("measured" not in data_types or any(g.status == "warn" for g in gates)
                             or any(e.data_type == "measured" and not (e.source or "").strip() for e in diagram.edges)):
            grade = "B"
        if (any(e.flow.startswith("unmapped_") or (e.source or "").startswith("LLM-proposed") for e in diagram.edges)
                or any(n.sub_diagram and n.sub_diagram.get("provider_meta") for n in diagram.nodes)):
            reasons.append("Check unverified flows or limited-depth provider inventories before reporting.")
            grade = "C"
        if grade in {"A", "B"} and data_types and data_types <= {"generic"}:
            grade = "C"

    return QaSummary(
        valid=grade != "Blocked",
        completeness_pct=completeness_pct,
        grade=grade,  # type: ignore[arg-type]
        reasons=reasons,
        gates=gates,
    )
