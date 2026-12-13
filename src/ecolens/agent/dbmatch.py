from __future__ import annotations

import re
from typing import Iterable, Optional

from ecolens.agent.schemas import DataMode, DbCandidate
from ecolens.agent.tools import search_db_processes
from ecolens.databases import DatabaseStore, DbProcessSummary
from ecolens.units.converter import UnitError, are_compatible

_STOP_WORDS = {
    "a",
    "an",
    "and",
    "at",
    "by",
    "for",
    "from",
    "in",
    "lca",
    "model",
    "of",
    "on",
    "or",
    "per",
    "process",
    "production",
    "the",
    "to",
    "using",
    "with",
}

_TRUSTED_DB_PREFIXES = (
    "bafu",
    "national_renewable_energy_laboratory",
    "federal_lca_commons",
    "us_environmental_protection_agency",
    "oekobaudat",
    "agribalyse",
    "greet_",
    "carbonfact",
    "ademe_",
    "uk_desnz",
    "us_epa_",
    "owid_",
)


def _tokenize(text: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [t for t in tokens if len(t) > 1 and t not in _STOP_WORDS]


def _score_candidate(
    proc: DbProcessSummary,
    query: str,
    query_tokens: list[str],
    prefer_geo: list[str],
    prefer_unit: Optional[str],
) -> tuple[float, str]:
    name_low = (proc.name or "").lower()
    cat_low = (proc.category or "").lower()
    proc_tokens = set(_tokenize(f"{proc.name} {proc.category}"))

    reasons: list[str] = []
    score = 0.0

    if query_tokens:
        overlap = sum(1 for t in query_tokens if t in proc_tokens)
        recall = overlap / len(query_tokens)
        score += 0.55 * recall
        if overlap:
            reasons.append(f"{overlap}/{len(query_tokens)} tokens match")

    clean_q = " ".join(_tokenize(query))
    if clean_q and clean_q in name_low:
        score += 0.20
        reasons.append("phrase match")

    geo_up = (proc.geography or "").strip().upper()
    prefer_up = [g.upper() for g in prefer_geo]
    if geo_up and geo_up in prefer_up:
        score += 0.15
        reasons.append(f"geo={geo_up}")
    elif geo_up in {"GLO", "RER", "WORLD", "US", "FR", "DE"}:
        score += 0.07
        reasons.append(f"fallback geo={geo_up}")

    if prefer_unit and proc.unit:
        if proc.unit.strip().lower() == prefer_unit.strip().lower():
            score += 0.10
            reasons.append(f"exact unit={proc.unit}")
        else:
            try:
                if are_compatible(proc.unit, prefer_unit):
                    score += 0.07
                    reasons.append(f"compatible unit={proc.unit}")
            except UnitError:
                pass

    if any((proc.db_id or "").startswith(pref) for pref in _TRUSTED_DB_PREFIXES):
        score += 0.05

    # Penalize unrelated market proxy words if query didn't ask for waste/disposal/market
    if "disposal" in name_low and "disposal" not in query.lower() and "incinerat" not in query.lower() and "waste" not in query.lower():
        score -= 0.10
    if "transport" in cat_low and not any(w in query.lower() for w in ("transport", "freight", "truck", "ship", "rail")):
        score -= 0.05

    bounded = round(max(0.0, min(1.0, score)), 4)
    return bounded, (", ".join(reasons) or "text similarity")


def rank_db_candidates(
    queries: Iterable[str] | str,
    *,
    data_mode: DataMode = "hybrid",
    prefer_geo: Optional[list[str]] = None,
    prefer_unit: Optional[str] = None,
    store: Optional[DatabaseStore] = None,
    limit: int = 8,
) -> list[DbCandidate]:
    """Deterministically rank DatabaseStore unit processes; never searches DB in no_database mode."""
    if data_mode == "no_database":
        return []

    query_list = [queries] if isinstance(queries, str) else [q for q in queries if (q or "").strip()]
    if not query_list:
        return []

    geo_list = list(prefer_geo or ["GLO", "RER", "US", "IN"])
    seen: dict[tuple[str, str], DbCandidate] = {}

    for query in query_list:
        q_tokens = _tokenize(query)
        raw_hits = search_db_processes(
            query.strip(),
            data_mode=data_mode,
            limit=max(20, limit * 4),
            store=store,
        )
        # Also try top-2 keyword query if multi-word query was narrow
        if not raw_hits and len(q_tokens) >= 2:
            raw_hits = search_db_processes(
                " ".join(q_tokens[:2]),
                data_mode=data_mode,
                limit=max(20, limit * 4),
                store=store,
            )

        for hit in raw_hits:
            score, reason = _score_candidate(hit, query, q_tokens, geo_list, prefer_unit)
            key = (hit.db_id, hit.process_id)
            cand = DbCandidate(
                db_id=hit.db_id,
                process_id=hit.process_id,
                name=hit.name,
                geography=hit.geography or "",
                unit=hit.unit or "",
                category=hit.category or "",
                score=score,
                reason=reason,
            )
            if key not in seen or cand.score > seen[key].score:
                seen[key] = cand

    ranked = sorted(seen.values(), key=lambda c: (-c.score, c.name))
    return ranked[:limit]


def needs_user_confirmation(candidates: list[DbCandidate], threshold: float = 0.80) -> bool:
    """Return True if the best database candidate falls below high-confidence threshold."""
    if not candidates:
        return True
    return candidates[0].score < threshold
