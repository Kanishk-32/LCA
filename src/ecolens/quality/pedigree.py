from __future__ import annotations

import csv
import math
from pathlib import Path
from typing import Optional

from pydantic import BaseModel, Field

from ecolens.data_io.paths import get_data_dir
from ecolens.models import EdgeUncertainty
from ecolens.quality.dqi import DataQualityScore


class PedigreeEntry(BaseModel):
    """Single row of the configurable pedigree variance matrix CSV."""

    indicator: str
    score: int
    label: str
    variance_contribution: float
    source: str


class PedigreeUncertaintyResult(BaseModel):
    """Computed lognormal GSD95 and equivalent SD% derived from DQI scores."""

    reliability: int
    completeness: int
    temporal: int
    geographical: int
    technological: int
    basic_variance: float
    pedigree_variance: float
    total_variance: float
    gsd95: float
    sd_pct: float
    mean_dqi: float
    source: str
    uncertainty: EdgeUncertainty
    indicator_breakdown: dict[str, float] = Field(default_factory=dict)


def load_pedigree_matrix(data_dir: Optional[Path] = None) -> dict[tuple[str, int], PedigreeEntry]:
    """Load Pedigree variance weights dynamically from data/starter/pedigree_matrix.csv."""
    root = get_data_dir(data_dir)
    csv_path = root / "starter" / "pedigree_matrix.csv"
    if not csv_path.exists():
        raise FileNotFoundError(f"Pedigree matrix CSV not found at {csv_path}.")
    table: dict[tuple[str, int], PedigreeEntry] = {}
    with csv_path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            ind = row["indicator"].strip().lower()
            score = int(row["score"])
            table[(ind, score)] = PedigreeEntry(
                indicator=ind,
                score=score,
                label=row["label"].strip(),
                variance_contribution=float(row["variance_contribution"]),
                source=row.get("source", "").strip(),
            )
    return table


def compute_pedigree_uncertainty(
    dqi: DataQualityScore,
    data_dir: Optional[Path] = None,
) -> PedigreeUncertaintyResult:
    """Convert 5 DQI scores + basic GSD95 into lognormal variance & EdgeUncertainty."""
    table = load_pedigree_matrix(data_dir=data_dir)

    # EcoSpold/ecoinvent formula: sigma_b^2 = (ln(GSD95) / 2)^2 -> variance in ln space
    sigma_b = math.log(max(1.0, dqi.basic_uncertainty_sd95)) / 2.0
    basic_var = sigma_b * sigma_b

    scores = {
        "reliability": dqi.reliability,
        "completeness": dqi.completeness,
        "temporal": dqi.temporal,
        "geographical": dqi.geographical,
        "technological": dqi.technological,
    }

    breakdown: dict[str, float] = {}
    sources: set[str] = set()
    pedigree_var = 0.0
    for ind, sc in scores.items():
        entry = table.get((ind, sc))
        if entry is None:
            raise ValueError(f"Missing pedigree entry for indicator='{ind}', score={sc}.")
        breakdown[ind] = entry.variance_contribution
        pedigree_var += entry.variance_contribution
        if entry.source:
            sources.add(entry.source)

    total_var = basic_var + pedigree_var
    sigma_ln = math.sqrt(total_var)
    gsd95 = math.exp(2.0 * sigma_ln)
    rel_cv = math.sqrt(max(0.0, math.exp(total_var) - 1.0))
    sd_pct = round(rel_cv * 100.0, 2)

    return PedigreeUncertaintyResult(
        reliability=dqi.reliability,
        completeness=dqi.completeness,
        temporal=dqi.temporal,
        geographical=dqi.geographical,
        technological=dqi.technological,
        basic_variance=round(basic_var, 6),
        pedigree_variance=round(pedigree_var, 6),
        total_variance=round(total_var, 6),
        gsd95=round(gsd95, 4),
        sd_pct=sd_pct,
        mean_dqi=round(dqi.mean_score, 2),
        source="; ".join(sorted(sources)) or "pedigree_matrix.csv",
        uncertainty=EdgeUncertainty(distribution="lognormal", sd_pct=min(200.0, sd_pct)),
        indicator_breakdown=breakdown,
    )


class QualityAssessmentRequest(BaseModel):
    """Request payload for POST /api/quality."""

    scores: list[DataQualityScore] = Field(default_factory=list)


class QualityAssessmentResponse(BaseModel):
    """Response payload for POST /api/quality."""

    results: list[PedigreeUncertaintyResult] = Field(default_factory=list)
    pedigree_table: list[PedigreeEntry] = Field(default_factory=list)
