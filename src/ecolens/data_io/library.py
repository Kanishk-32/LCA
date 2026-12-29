from __future__ import annotations

from collections import defaultdict
import csv
from pathlib import Path
from typing import Optional, Tuple

from ecolens.data_io.paths import get_data_dir
from ecolens.data_io.project_schema import (
    LibraryProcessItem,
    ScopeItem,
    TemplateEntry,
    UnitItem,
    load_project_json,
)
from ecolens.models import BackgroundLciFactor, FlowDefinition, ImpactMethod, ProjectDiagram

_CSV_CACHE: dict[Tuple[str, int, int], list[dict[str, str]]] = {}
_FLOWS_CACHE: dict[Tuple[Tuple[str, int, int], ...], list[FlowDefinition]] = {}
_FLOW_DENSITIES_CACHE: dict[Tuple[Tuple[str, int, int], ...], dict[str, float]] = {}
_FLOW_AREAL_DENSITIES_CACHE: dict[Tuple[Tuple[str, int, int], ...], dict[str, float]] = {}
_FLOW_BALANCE_ROLES_CACHE: dict[Tuple[Tuple[str, int, int], ...], dict[str, str]] = {}
_FLOW_GHG_CATS_CACHE: dict[Tuple[Tuple[str, int, int], ...], dict[str, str]] = {}
_BG_LCI_CACHE: dict[Tuple[Tuple[str, int, int], ...], dict[str, list[BackgroundLciFactor]]] = {}


def _file_sig(path: Path) -> Tuple[str, int, int]:
    if not path.exists():
        return (str(path), -1, -1)
    st = path.stat()
    return (str(path), st.st_mtime_ns, st.st_size)


def _read_csv_rows(csv_path: Path) -> list[dict[str, str]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"Starter data file not found: {csv_path}")
    sig = _file_sig(csv_path)
    cached = _CSV_CACHE.get(sig)
    if cached is not None:
        return [dict(row) for row in cached]
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        rows = [dict(row) for row in csv.DictReader(handle)]
    _CSV_CACHE[sig] = rows
    return [dict(row) for row in rows]


def load_processes(data_dir: Optional[Path] = None) -> list[LibraryProcessItem]:
    """Load starter process building blocks from data/starter/processes.csv."""
    root = get_data_dir(data_dir)
    rows = _read_csv_rows(root / "starter" / "processes.csv")
    return [LibraryProcessItem.model_validate(row) for row in rows]


def _flows_sig(data_dir: Optional[Path] = None) -> Tuple[Tuple[str, int, int], ...]:
    root = get_data_dir(data_dir)
    return (_file_sig(root / "starter" / "flows.csv"), _file_sig(root / "starter" / "flows_agent.csv"))


def load_flows(data_dir: Optional[Path] = None) -> list[FlowDefinition]:
    """Load starter flow definitions from data/starter/flows.csv plus optional agent supplements."""
    sig = _flows_sig(data_dir)
    cached = _FLOWS_CACHE.get(sig)
    if cached is not None:
        return list(cached)

    root = get_data_dir(data_dir)
    rows = _read_csv_rows(root / "starter" / "flows.csv")
    seen_ids = {row.get("id", "").strip() for row in rows if row.get("id")}
    supplement_path = root / "starter" / "flows_agent.csv"
    if supplement_path.exists():
        for extra in _read_csv_rows(supplement_path):
            fid = extra.get("id", "").strip()
            if fid and fid not in seen_ids:
                rows.append(extra)
                seen_ids.add(fid)

    cleaned_rows: list[dict[str, object]] = []
    for row in rows:
        item: dict[str, object] = dict(row)
        if item.get("density_kg_per_m3", "") == "":
            item["density_kg_per_m3"] = None
        if item.get("areal_density_kg_per_m2", "") == "":
            item["areal_density_kg_per_m2"] = None
        if item.get("ghg_category", "") == "":
            item["ghg_category"] = None
        if item.get("balance_role", "") == "":
            item["balance_role"] = None
        cleaned_rows.append(item)
    parsed = [FlowDefinition.model_validate(row) for row in cleaned_rows]
    _FLOWS_CACHE[sig] = parsed
    return list(parsed)


def load_flow_balance_roles(data_dir: Optional[Path] = None) -> dict[str, str]:
    """Load mass-balance role annotations (e.g. cooling_utility, combustion_emission) from flows.csv."""
    sig = _flows_sig(data_dir)
    cached = _FLOW_BALANCE_ROLES_CACHE.get(sig)
    if cached is not None:
        return dict(cached)
    try:
        flows = load_flows(data_dir)
    except FileNotFoundError:
        return {}
    roles = {f.id: f.balance_role for f in flows if f.balance_role}
    _FLOW_BALANCE_ROLES_CACHE[sig] = roles
    return dict(roles)


def load_flow_ghg_categories(data_dir: Optional[Path] = None) -> dict[str, str]:
    """Load default GHG Protocol category hints by flow ID from flows.csv."""
    sig = _flows_sig(data_dir)
    cached = _FLOW_GHG_CATS_CACHE.get(sig)
    if cached is not None:
        return dict(cached)
    try:
        flows = load_flows(data_dir)
    except FileNotFoundError:
        return {}
    cats = {f.id: f.ghg_category for f in flows if f.ghg_category}
    _FLOW_GHG_CATS_CACHE[sig] = cats
    return dict(cats)


def load_flow_densities(data_dir: Optional[Path] = None) -> dict[str, float]:
    """Load volumetric-to-mass densities (kg/m3) defined in data/starter/flows.csv."""
    sig = _flows_sig(data_dir)
    cached = _FLOW_DENSITIES_CACHE.get(sig)
    if cached is not None:
        return dict(cached)
    try:
        flows = load_flows(data_dir)
    except FileNotFoundError:
        return {}
    dens = {
        f.id: f.density_kg_per_m3
        for f in flows
        if f.density_kg_per_m3 is not None and f.density_kg_per_m3 > 0
    }
    _FLOW_DENSITIES_CACHE[sig] = dens
    return dict(dens)


def load_flow_areal_densities(data_dir: Optional[Path] = None) -> dict[str, float]:
    """Load area-to-mass densities (kg/m2) defined in data/starter/flows.csv."""
    sig = _flows_sig(data_dir)
    cached = _FLOW_AREAL_DENSITIES_CACHE.get(sig)
    if cached is not None:
        return dict(cached)
    try:
        flows = load_flows(data_dir)
    except FileNotFoundError:
        return {}
    dens = {
        f.id: f.areal_density_kg_per_m2
        for f in flows
        if f.areal_density_kg_per_m2 is not None and f.areal_density_kg_per_m2 > 0
    }
    _FLOW_AREAL_DENSITIES_CACHE[sig] = dens
    return dict(dens)


def load_background_lci(data_dir: Optional[Path] = None) -> dict[str, list[BackgroundLciFactor]]:
    """Load per-unit background LCI emission factors grouped by supply flow_id."""
    root = get_data_dir(data_dir)
    csv_path = root / "starter" / "background_lci.csv"
    if not csv_path.exists():
        return {}
    supplement_path = root / "starter" / "background_lci_agent.csv"
    sig = (_file_sig(csv_path), _file_sig(supplement_path))
    cached = _BG_LCI_CACHE.get(sig)
    if cached is not None:
        return {k: list(v) for k, v in cached.items()}

    rows = _read_csv_rows(csv_path)
    seen_keys = {
        (row.get("flow_id", "").strip(), row.get("flow_unit", "").strip(), row.get("emission_flow", "").strip())
        for row in rows
    }
    if supplement_path.exists():
        for extra in _read_csv_rows(supplement_path):
            key = (
                extra.get("flow_id", "").strip(),
                extra.get("flow_unit", "").strip(),
                extra.get("emission_flow", "").strip(),
            )
            if key[0] and key not in seen_keys:
                rows.append(extra)
                seen_keys.add(key)

    grouped: dict[str, list[BackgroundLciFactor]] = defaultdict(list)
    for row in rows:
        factor = BackgroundLciFactor.model_validate(row)
        grouped[factor.flow_id].append(factor)
    result = dict(grouped)
    _BG_LCI_CACHE[sig] = result
    return {k: list(v) for k, v in result.items()}


def load_units(data_dir: Optional[Path] = None) -> list[UnitItem]:
    """Load unit definitions from data/starter/units.csv."""
    root = get_data_dir(data_dir)
    rows = _read_csv_rows(root / "starter" / "units.csv")
    return [UnitItem.model_validate(row) for row in rows]


def load_scopes(data_dir: Optional[Path] = None) -> list[ScopeItem]:
    """Load lifecycle boundary scopes from data/starter/scopes.csv."""
    root = get_data_dir(data_dir)
    rows = _read_csv_rows(root / "starter" / "scopes.csv")
    items: list[ScopeItem] = []
    for row in rows:
        stages = [s.strip() for s in row["included_stages"].split(",") if s.strip()]
        items.append(
            ScopeItem.model_validate(
                {
                    "id": row["id"],
                    "name": row["name"],
                    "included_stages": stages,
                    "loop_closure": (row.get("loop_closure") or "open").strip().lower(),
                    "description": row.get("description") or None,
                }
            )
        )
    return items


def get_scope(scope_id: str, data_dir: Optional[Path] = None) -> ScopeItem:
    """Return a single ScopeItem by ID or raise KeyError."""
    scopes = {item.id: item for item in load_scopes(data_dir)}
    if scope_id not in scopes:
        available = ", ".join(sorted(scopes.keys())) or "none"
        raise KeyError(
            f"Unknown boundary scope '{scope_id}'. Available scopes: {available}."
        )
    return scopes[scope_id]


def load_methods(data_dir: Optional[Path] = None) -> dict[str, ImpactMethod]:
    """Load all impact methods from data/starter/methods/*.csv."""
    root = get_data_dir(data_dir)
    methods_dir = root / "starter" / "methods"
    if not methods_dir.exists():
        raise FileNotFoundError(f"Impact methods directory not found: {methods_dir}")

    methods: dict[str, ImpactMethod] = {}
    for csv_path in sorted(methods_dir.glob("*.csv")):
        rows = _read_csv_rows(csv_path)
        for row in rows:
            mid = row["method_id"]
            if mid not in methods:
                methods[mid] = ImpactMethod(
                    id=mid,
                    name=row["method_name"],
                    category=row["category"],
                    unit=row["impact_unit"],
                    source=row.get("source") or None,
                    factors={},
                    factor_units={},
                )
            flow_id = row["flow_id"]
            methods[mid].factors[flow_id] = float(row["factor"])
            if row.get("factor_unit"):
                methods[mid].factor_units[flow_id] = row["factor_unit"]

    return methods


def get_method(method_id: str, data_dir: Optional[Path] = None) -> ImpactMethod:
    """Load a single ImpactMethod by ID or raise KeyError with available choices."""
    methods = load_methods(data_dir)
    if method_id not in methods:
        available = ", ".join(sorted(methods.keys())) or "none"
        raise KeyError(
            f"Unknown impact method '{method_id}'. Available methods: {available}."
        )
    return methods[method_id]


def _data_status_for_diagram(diagram: ProjectDiagram) -> str:
    """Classify an entry from explicit metadata, falling back to text heuristics."""
    explicit = (diagram.project.data_status or "").strip().lower()
    if explicit in {"published", "derived", "synthetic", "structural"}:
        return explicit
    if explicit == "unknown":
        return "unknown"

    text = " ".join(
        part for part in (diagram.project.name, diagram.project.description) if part
    ).lower()
    if (
        "starting structure" in text
        or "starting skeleton" in text
        or "blueprint" in text
    ):
        return "structural"
    if any(token in text for token in ("synthetic", "placeholder", "demo", "illustrative")):
        return "synthetic"
    if any(token in text for token in ("published", "table 1", "inventory")):
        return "published"
    return "unknown"


def _entry_for(diagram: ProjectDiagram, entry_id: str) -> TemplateEntry:
    status = _data_status_for_diagram(diagram)
    return TemplateEntry(
        id=entry_id,
        name=diagram.project.name,
        description=diagram.project.description,
        data_status=status,
        is_demo=status in {"synthetic", "structural"},
        diagram=diagram,
    )


def _load_diagram_entries(directory: Path) -> list[TemplateEntry]:
    """Load all JSON diagram entries from a starter directory."""
    if not directory.exists():
        return []

    entries: list[TemplateEntry] = []
    for json_path in sorted(directory.glob("*.json")):
        entries.append(_entry_for(load_project_json(json_path), json_path.stem))
    return entries


def _get_diagram_entry(directory: Path, entry_id: str, label: str) -> TemplateEntry:
    """Load a single JSON diagram entry by stem or raise FileNotFoundError."""
    base_dir = directory.resolve()
    json_path = (directory / f"{entry_id}.json").resolve()
    if json_path.parent != base_dir or not json_path.exists():
        raise FileNotFoundError(f"{label} '{entry_id}' not found.")
    return _entry_for(load_project_json(json_path), entry_id)


def load_templates(data_dir: Optional[Path] = None) -> list[TemplateEntry]:
    """Load all JSON project templates from data/templates/."""
    root = get_data_dir(data_dir)
    return _load_diagram_entries(root / "templates")


def get_template(template_id: str, data_dir: Optional[Path] = None) -> TemplateEntry:
    """Load a single project template by filename stem."""
    root = get_data_dir(data_dir)
    return _get_diagram_entry(root / "templates", template_id, "Template")


def load_blueprints(data_dir: Optional[Path] = None) -> list[TemplateEntry]:
    """Load generic lifecycle starting blueprints from data/starter/blueprints/."""
    root = get_data_dir(data_dir)
    return _load_diagram_entries(root / "starter" / "blueprints")


def get_blueprint(blueprint_id: str, data_dir: Optional[Path] = None) -> TemplateEntry:
    """Load a single generic lifecycle blueprint by filename stem."""
    root = get_data_dir(data_dir)
    return _get_diagram_entry(root / "starter" / "blueprints", blueprint_id, "Blueprint")


def data_notice_for_diagram(diagram: ProjectDiagram) -> str:
    """Return a generic vs. site-specific data notice for calculated results."""
    has_generic = any(node.data_quality == "generic" for node in diagram.nodes)
    if has_generic:
        return (
            "Generic data notice: one or more steps use generic starter or placeholder data. "
            "Replace with site-specific values before external reporting."
        )
    return "All steps are marked site-specific."
