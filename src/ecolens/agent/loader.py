from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional, TypeVar

from pydantic import BaseModel

from ecolens.agent.schemas import ArchetypeSpec, PlaybookSpec
from ecolens.data_io.paths import get_data_dir
from ecolens.engine.parameters import ParameterFormulaError, safe_eval_formula

_T = TypeVar("_T", bound=BaseModel)


def _agent_root(data_dir: Optional[Path] = None) -> Path:
    root = get_data_dir(data_dir) / "agent"
    if data_dir is None and not root.exists():
        # Fallback to bundled data/agent when ECOLENS_DATA_DIR points to an external workspace/pack folder.
        for parent in Path(__file__).resolve().parents:
            candidate = parent / "data" / "agent"
            if candidate.exists():
                return candidate
    return root


def _resolve_playbook_amounts(spec: PlaybookSpec) -> None:
    """Recompute static edge amounts from their formula and declared parameters.

    Playbook JSON keeps human-readable formula strings. Storing precomputed
    ``amount`` values alongside them lets the two drift silently, so the loader
    treats the formula as the source of truth.
    """
    if not spec.structure.edges:
        return
    env = {param.name: float(param.value) for param in spec.parameters}
    for edge in spec.structure.edges:
        if not edge.formula:
            continue
        try:
            edge.amount = safe_eval_formula(edge.formula, env)
        except ParameterFormulaError as exc:
            raise ValueError(
                f"Playbook '{spec.id}' edge {edge.from_node}->{edge.to_node} "
                f"({edge.flow}) has an invalid formula '{edge.formula}': {exc}"
            ) from exc


def _load_validated_dir(directory: Path, model_cls: type[_T]) -> dict[str, _T]:
    if not directory.exists():
        return {}
    items: dict[str, _T] = {}
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        spec = model_cls.model_validate(raw)
        key = getattr(spec, "id", path.stem)
        items[str(key)] = spec
    return items


def load_archetypes(data_dir: Optional[Path] = None) -> dict[str, ArchetypeSpec]:
    """Load and validate all universal lifecycle archetype files from data/agent/archetypes/."""
    return _load_validated_dir(_agent_root(data_dir) / "archetypes", ArchetypeSpec)


def load_playbooks(data_dir: Optional[Path] = None) -> dict[str, PlaybookSpec]:
    """Load and validate all domain-specific engineering playbooks from data/agent/playbooks/."""
    playbooks = _load_validated_dir(_agent_root(data_dir) / "playbooks", PlaybookSpec)
    for spec in playbooks.values():
        _resolve_playbook_amounts(spec)
    return playbooks


def load_agent_strings(lang: str = "en", data_dir: Optional[Path] = None) -> dict[str, Any]:
    """Load externalized UI and agent template strings for the given language."""
    path = _agent_root(data_dir) / "strings" / f"{lang}.json"
    if not path.exists():
        return {}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def load_agent_system_prompt(data_dir: Optional[Path] = None) -> str:
    """Load the LLM system prompt skeleton from data/agent/prompts/system.md."""
    path = _agent_root(data_dir) / "prompts" / "system.md"
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8").strip()


def load_agent_defaults(data_dir: Optional[Path] = None) -> dict[tuple[str, str], list[dict[str, Any]]]:
    """Load route-question preset parameters from data/starter/agent_defaults.csv.

    Returns ``{(question_id, choice_id): [{param, value, unit, source, data_type, flow}, ...]}``.
    Keeping these presets in a CSV means route choices (transport factors, PV
    efficiency, waste-treatment carbon fraction, ...) carry an explicit source and
    data type instead of being hardcoded literals inside ``resolver.py``.
    """
    import csv

    path = get_data_dir(data_dir) / "starter" / "agent_defaults.csv"
    if not path.exists():
        return {}
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = {}
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            question = (row.get("question") or "").strip()
            choice = (row.get("choice") or "").strip()
            param = (row.get("param") or "").strip()
            if not (question and choice and param):
                continue
            try:
                value = float((row.get("value") or "").strip())
            except ValueError:
                continue
            grouped.setdefault((question, choice), []).append(
                {
                    "param": param,
                    "value": value,
                    "unit": (row.get("unit") or "").strip(),
                    "source": (row.get("source") or "").strip(),
                    "data_type": (row.get("data_type") or "estimated").strip() or "estimated",
                    "flow": (row.get("flow") or "").strip(),
                }
            )
    return grouped


def agent_default_value(
    question: str,
    param: str,
    default: float,
    choice: str = "default",
    data_dir: Optional[Path] = None,
) -> float:
    """Return one preset value from data/starter/agent_defaults.csv, or ``default``."""
    for row in load_agent_defaults(data_dir).get((question, choice), []):
        if row["param"] == param:
            return float(row["value"])
    return default
