from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from ecolens.data_io.paths import get_data_dir


class BomComponent(BaseModel):
    """Single material or sub-assembly input inside an engineering Bill of Materials."""

    id: str
    name: str
    flow_id: str = "raw_material"
    amount_per_unit: float = 1.0
    unit: str = "kg"
    db_query: str = ""
    ghg_scope: str = "scope_3"
    notes: str = ""
    source: str = ""


class BomProcessStep(BaseModel):
    """Ordered unit operation inside a product-family route (e.g. spinning -> weaving -> dyeing)."""

    id: str
    name: str
    stage: str = "gate"
    ghg_scope: str = "scope_2"
    default_flows: list[str] = Field(default_factory=lambda: ["electricity_grid"])
    notes: str = ""


class BomRecipe(BaseModel):
    """Multi-component lifecycle recipe used to diversify non-playbook LCA models."""

    id: str
    title: str
    triggers: list[str] = Field(default_factory=list)
    exclude: list[str] = Field(default_factory=list)
    archetype_id: str = "manufacturing_product"
    default_unit: str = "kg"
    electricity_kwh: float = 2.0
    thermal_mj: float = 4.0
    direct_co2_kg: float = 0.15
    transport_km: float = 200.0
    process_name: str = "Core Processing & Assembly"
    process_steps: list[BomProcessStep] = Field(default_factory=list)
    components: list[BomComponent] = Field(default_factory=list)
    source: str = "engineering screening estimate"


def _agent_data_file(filename: str, data_dir: Optional[Path] = None) -> Optional[Path]:
    root = get_data_dir(data_dir) / "agent" / filename
    if root.exists():
        return root
    if data_dir is None:
        for parent in Path(__file__).resolve().parents:
            cand = parent / "data" / "agent" / filename
            if cand.exists():
                return cand
    return None


@lru_cache(maxsize=4)
def load_taxonomy(data_dir: Optional[Path] = None) -> dict[str, Any]:
    """Load LCA synonym dictionary and engineering BOM recipes from data/agent/taxonomy.json."""
    path = _agent_data_file("taxonomy.json", data_dir=data_dir)
    if path is None:
        return {"synonyms": {}, "boms": []}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def load_bom_recipes(data_dir: Optional[Path] = None) -> list[BomRecipe]:
    raw = load_taxonomy(data_dir=data_dir).get("boms", [])
    return [BomRecipe.model_validate(item) for item in raw]


def load_synonyms(data_dir: Optional[Path] = None) -> dict[str, list[str]]:
    raw = load_taxonomy(data_dir=data_dir).get("synonyms", {})
    return {str(k).lower(): [str(v) for v in vals] for k, vals in raw.items()}


def load_sector_priors(data_dir: Optional[Path] = None) -> dict[str, Any]:
    """Load empirically mined per-sector DB carbon intensity distributions when available."""
    path = _agent_data_file("sector_priors.json", data_dir=data_dir)
    if path is None:
        return {}
    return dict(json.loads(path.read_text(encoding="utf-8")))


def expand_query_synonyms(query: str, max_variants: int = 3) -> list[str]:
    """Expand an LCA process query with domain synonyms for zero-token DB recall."""
    clean = (query or "").strip()
    if not clean:
        return []
    syns = load_synonyms()
    low = clean.lower()
    variants: list[str] = [clean]
    tokens = re.findall(r"[a-z0-9\-]+", low)
    for key, alts in syns.items():
        if key in tokens or (len(key) > 3 and key in low):
            for alt in alts:
                if alt.lower() != low and alt not in variants:
                    variants.append(alt)
                    if len(variants) >= max_variants:
                        return variants
    return variants


def _trigger_matches(trigger: str, text: str) -> bool:
    """Word-boundary match so 'car' does not match 'cardboard' and hyphen/space variants match."""
    t = trigger.lower().strip()
    if not t:
        return False
    if " " in t or "-" in t:
        norm_t = re.sub(r"[\s\-]+", " ", t)
        norm_text = re.sub(r"[\s\-]+", " ", text)
        return re.search(rf"(?<![a-z0-9]){re.escape(norm_t)}(?![a-z0-9])", norm_text) is not None
    return re.search(rf"(?<![a-z0-9]){re.escape(t)}(?![a-z0-9])", text) is not None


def match_bom_recipe(prompt: str, product_name: str = "") -> Optional[BomRecipe]:
    """Deterministically select the highest-scoring engineering BOM recipe matching prompt text.

    Scoring favours long, specific triggers and rejects recipes with explicit negative triggers
    (for example 'soy milk' should not use the dairy route).
    """
    text = f"{prompt} {product_name}".lower()
    best: Optional[BomRecipe] = None
    best_score = 0
    for recipe in load_bom_recipes():
        if any(_trigger_matches(neg, text) for neg in recipe.exclude):
            continue
        score = 0
        matched: list[str] = []
        for trig in recipe.triggers:
            if _trigger_matches(trig, text):
                matched.append(trig)
                score += 4 + len(trig) // 2
        if not matched:
            continue
        # Prefer the recipe whose trigger covers more of the product phrase.
        score += min(6, len(" ".join(matched).split()) * 1)
        if score > best_score:
            best_score = score
            best = recipe
    return best
