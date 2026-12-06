from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
from typing import Optional

from pydantic import BaseModel, Field

from ecolens.models import ImpactMethod, ProjectDiagram


class ResultStamp(BaseModel):
    """Reproducibility, data-provenance, and disclaimer stamp attached to LCA results."""

    engine_version: str
    method_id: str
    method_name: str
    method_source: Optional[str] = None
    data_version: str
    grid_region: Optional[str] = None
    grid_source: Optional[str] = None
    project_hash: str
    calculated_at_utc: str
    data_type_breakdown: dict[str, int] = Field(default_factory=dict)
    disclaimer: str = (
        "LCIA results indicate relative, potential environmental impacts and are not automatically "
        "ISO 14040/44 compliant for public comparative assertions without an independent critical review."
    )


def _package_version() -> str:
    try:
        return importlib.metadata.version("ecolens")
    except importlib.metadata.PackageNotFoundError:
        return "0.1.0"


def compute_project_hash(diagram: ProjectDiagram) -> str:
    """Return a deterministic SHA-256 digest of the canonical project JSON."""
    payload = diagram.model_dump(by_alias=True, exclude_none=True)
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def stamp_calculation(
    diagram: ProjectDiagram,
    method: ImpactMethod,
    grid_region: Optional[str] = None,
    grid_source: Optional[str] = None,
    data_version: str = "starter-csv-v1",
) -> ResultStamp:
    """Generate a full reproducibility and provenance stamp for an EcoLens run."""
    counts: Counter[str] = Counter()
    nodes_by_id = {n.id: n for n in diagram.nodes}
    for edge in diagram.edges:
        if edge.data_type:
            counts[edge.data_type] += 1
        else:
            src_node = nodes_by_id.get(edge.source_node)
            if src_node and src_node.data_quality == "site_specific":
                counts["measured_or_site_specific"] += 1
            else:
                counts["generic_or_unspecified"] += 1

    method_source_str = method.source

    return ResultStamp(
        engine_version=_package_version(),
        method_id=method.id,
        method_name=method.name,
        method_source=method_source_str,
        data_version=data_version,
        grid_region=grid_region,
        grid_source=grid_source,
        project_hash=compute_project_hash(diagram),
        calculated_at_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        data_type_breakdown=dict(counts),
    )
