from __future__ import annotations

import ast
import math
import operator
from typing import Callable, Optional

from pydantic import BaseModel, Field

from ecolens.models import ImpactMethod, ProjectDiagram

_BINARY_OPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
}

_UNARY_OPS: dict[type[ast.unaryop], Callable[[float], float]] = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS: dict[str, Callable[..., float]] = {
    "min": min,
    "max": max,
    "abs": abs,
}


class ParameterFormulaError(ValueError):
    """Raised when an edge formula uses invalid syntax or unknown parameter names."""


def safe_eval_formula(expr: str, env: dict[str, float]) -> float:
    """Evaluate an arithmetic formula string using only declared parameter names."""
    try:
        tree = ast.parse(expr.strip(), mode="eval")
    except SyntaxError as exc:
        raise ParameterFormulaError(f"Invalid formula syntax '{expr}': {exc.msg}") from exc

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
            val = float(node.value)
            if not math.isfinite(val):
                raise ParameterFormulaError(f"Non-finite literal in formula '{expr}'.")
            return val
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise ParameterFormulaError(f"Unknown parameter '{node.id}' in formula '{expr}'.")
            return float(env[node.id])
        if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
            return _UNARY_OPS[type(node.op)](_eval_node(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _BINARY_OPS:
            left = _eval_node(node.left)
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Div) and abs(right) < 1e-18:
                raise ParameterFormulaError(f"Division by zero in formula '{expr}'.")
            try:
                res = _BINARY_OPS[type(node.op)](left, right)
            except (OverflowError, ZeroDivisionError, ValueError, TypeError) as exc:
                raise ParameterFormulaError(f"Invalid arithmetic in formula '{expr}': {exc}") from exc
            if isinstance(res, complex) or not math.isfinite(float(res)):
                raise ParameterFormulaError(f"Formula '{expr}' produced a non-real or non-finite result.")
            return float(res)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _SAFE_FUNCS and not node.keywords:
            args = [_eval_node(a) for a in node.args]
            try:
                res = float(_SAFE_FUNCS[node.func.id](*args))
            except (ValueError, TypeError) as exc:
                raise ParameterFormulaError(f"Invalid function call in formula '{expr}': {exc}") from exc
            if not math.isfinite(res):
                raise ParameterFormulaError(f"Formula '{expr}' produced a non-finite result.")
            return res
        raise ParameterFormulaError(f"Unsupported expression element in formula '{expr}'.")

    result = _eval_node(tree)
    if not math.isfinite(result):
        raise ParameterFormulaError(f"Formula '{expr}' evaluated to a non-finite amount.")
    if result < 0.0:
        raise ParameterFormulaError(f"Formula '{expr}' evaluated to negative flow amount ({result}).")
    return result


def resolve_diagram_parameters(
    diagram: ProjectDiagram,
    overrides: Optional[dict[str, float]] = None,
) -> ProjectDiagram:
    """Return a copy of diagram whose edge formulas are evaluated using project parameters."""
    if not diagram.parameters and not overrides and not any(e.formula for e in diagram.edges):
        return diagram

    env = {p.name: float(p.value) for p in diagram.parameters}
    if overrides:
        for k, v in overrides.items():
            env[k] = float(v)

    new_params = [
        p.model_copy(update={"value": env[p.name]})
        for p in diagram.parameters
    ]
    new_edges = []
    for edge in diagram.edges:
        if edge.formula and edge.formula.strip():
            val = safe_eval_formula(edge.formula, env)
            new_edges.append(edge.model_copy(update={"amount": val}))
        else:
            new_edges.append(edge)

    return diagram.model_copy(update={"parameters": new_params, "edges": new_edges})


class SensitivitySweepPoint(BaseModel):
    """Single point on a one-at-a-time parameter sweep."""

    parameter_value: float
    total_impact: float
    impact_per_unit: float


class SensitivityParamResult(BaseModel):
    """Tornado and curve sensitivity summary for one model parameter."""

    name: str
    unit: Optional[str] = None
    baseline_value: float
    min_value: float
    max_value: float
    impact_at_min: float
    impact_at_max: float
    swing_abs: float
    swing_pct: float
    sweep: list[SensitivitySweepPoint] = Field(default_factory=list)


class SensitivityResult(BaseModel):
    """Full one-at-a-time parameter sensitivity report."""

    method_id: str
    method_name: str
    impact_unit: str
    baseline_impact: float
    baseline_per_unit: float
    parameters: list[SensitivityParamResult] = Field(default_factory=list)


def run_sensitivity(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    all_methods: Optional[list[ImpactMethod]] = None,
    param_names: Optional[list[str]] = None,
    steps: Optional[int] = None,
    region: Optional[str] = None,
) -> SensitivityResult:
    """Evaluate baseline impact and sweep each active parameter across [min_value, max_value]."""
    from ecolens.config import (
        default_sensitivity_steps,
        default_sensitivity_swing_pct,
        max_sensitivity_steps,
    )
    from ecolens.engine.contributions import run_lca

    if steps is None:
        steps = default_sensitivity_steps()
    steps = max(2, min(steps, max_sensitivity_steps()))
    swing = default_sensitivity_swing_pct() / 100.0
    base_res = run_lca(diagram, method, all_methods, region=region)
    baseline_impact = base_res.solution.total_impact
    baseline_pu = base_res.impact_per_unit

    target_params = [
        p
        for p in diagram.parameters
        if not param_names or p.name in param_names
    ]

    results: list[SensitivityParamResult] = []
    for p in target_params:
        p_min = (
            p.min_value
            if p.min_value is not None
            else (max(0.0, (1.0 - swing) * p.value) if p.value != 0 else 0.0)
        )
        p_max = (
            p.max_value
            if p.max_value is not None
            else ((1.0 + swing) * p.value if p.value != 0 else 1.0)
        )
        if p_max < p_min:
            p_min, p_max = p_max, p_min

        sweep: list[SensitivitySweepPoint] = []
        for idx in range(steps):
            frac = idx / (steps - 1)
            val = p_min + frac * (p_max - p_min)
            varied = resolve_diagram_parameters(diagram, overrides={p.name: val})
            var_res = run_lca(varied, method, None, region=region)
            sweep.append(
                SensitivitySweepPoint(
                    parameter_value=val,
                    total_impact=var_res.solution.total_impact,
                    impact_per_unit=var_res.impact_per_unit,
                )
            )

        imp_min = sweep[0].total_impact
        imp_max = sweep[-1].total_impact
        swing_abs = abs(imp_max - imp_min)
        swing_pct = (swing_abs / abs(baseline_impact) * 100.0) if abs(baseline_impact) > 1e-18 else 0.0
        results.append(
            SensitivityParamResult(
                name=p.name,
                unit=p.unit,
                baseline_value=p.value,
                min_value=p_min,
                max_value=p_max,
                impact_at_min=imp_min,
                impact_at_max=imp_max,
                swing_abs=swing_abs,
                swing_pct=swing_pct,
                sweep=sweep,
            )
        )

    results.sort(key=lambda r: r.swing_abs, reverse=True)
    return SensitivityResult(
        method_id=method.id,
        method_name=method.name,
        impact_unit=method.unit,
        baseline_impact=baseline_impact,
        baseline_per_unit=baseline_pu,
        parameters=results,
    )
