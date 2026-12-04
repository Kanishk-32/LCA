from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterator
import zipfile

from ecolens.databases.schema import (
    DbExchange,
    DbLciaCategoryInfo,
    DbLciaMethodInfo,
    DbProcessDetail,
)


@dataclass
class JsonLdImpactFactor:
    category_id: str
    flow_id: str
    flow_name: str
    flow_category: str
    unit: str
    factor: float


@dataclass
class JsonLdLciaMethodBundle:
    method: DbLciaMethodInfo
    categories: list[DbLciaCategoryInfo]
    factors: list[JsonLdImpactFactor]


def iter_jsonld_lcia_methods(zip_path: Path, db_id: str) -> Iterator[JsonLdLciaMethodBundle]:
    """Stream all LCIA methods, categories, and characterization factors from an openLCA JSON-LD zip."""
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        cat_cache: dict[str, tuple[DbLciaCategoryInfo, list[JsonLdImpactFactor]]] = {}

        for name in sorted(names):
            if not (name.startswith("lcia_categories/") and name.endswith(".json")):
                continue
            raw_cat = json.loads(archive.read(name))
            cat_id = raw_cat.get("@id") or Path(name).stem
            cat_name = raw_cat.get("name") or cat_id
            cat_unit = raw_cat.get("refUnit") or ""
            raw_factors = raw_cat.get("impactFactors") or []
            factors: list[JsonLdImpactFactor] = []
            for fac in raw_factors:
                flow = fac.get("flow") or {}
                unit_obj = fac.get("unit") or {}
                val = fac.get("value")
                if val is None or not flow.get("name"):
                    continue
                factors.append(
                    JsonLdImpactFactor(
                        category_id=cat_id,
                        flow_id=flow.get("@id") or flow["name"],
                        flow_name=flow["name"],
                        flow_category=flow.get("category") or "",
                        unit=unit_obj.get("name") or flow.get("refUnit") or "kg",
                        factor=float(val),
                    )
                )
            cat_info = DbLciaCategoryInfo(
                id=cat_id,
                name=cat_name,
                unit=cat_unit,
                factor_count=len(factors),
            )
            cat_cache[cat_id] = (cat_info, factors)

        for name in sorted(names):
            if not (name.startswith("lcia_methods/") and name.endswith(".json")):
                continue
            raw_m = json.loads(archive.read(name))
            m_id = raw_m.get("@id") or Path(name).stem
            m_name = raw_m.get("name") or m_id
            cats: list[DbLciaCategoryInfo] = []
            m_factors: list[JsonLdImpactFactor] = []
            for ref in raw_m.get("impactCategories") or []:
                cid = ref.get("@id")
                if cid and cid in cat_cache:
                    c_info, c_facs = cat_cache[cid]
                    cats.append(c_info)
                    m_factors.extend(c_facs)
            yield JsonLdLciaMethodBundle(
                method=DbLciaMethodInfo(
                    id=m_id,
                    db_id=db_id,
                    name=m_name,
                    categories=cats,
                ),
                categories=cats,
                factors=m_factors,
            )


def iter_jsonld_processes(zip_path: Path, db_id: str) -> Iterator[DbProcessDetail]:
    """Stream unit processes from an openLCA JSON-LD zip if a processes/ directory exists."""
    with zipfile.ZipFile(zip_path) as archive:
        names = [n for n in sorted(archive.namelist()) if n.startswith("processes/") and n.endswith(".json")]
        for name in names:
            raw = json.loads(archive.read(name))
            proc_id = raw.get("@id") or Path(name).stem
            proc_name = (raw.get("name") or "").strip()
            if not proc_name:
                continue
            loc = (raw.get("location") or {}).get("name") or (raw.get("location") or {}).get("code") or ""
            cat_path = raw.get("category") or ""
            exchanges: list[DbExchange] = []
            ref_unit = "kg"
            ref_amount = 1.0

            for ex in raw.get("exchanges") or []:
                flow = ex.get("flow") or {}
                flow_name = (flow.get("name") or "").strip()
                if not flow_name:
                    continue
                unit_name = (ex.get("unit") or {}).get("name") or flow.get("refUnit") or "kg"
                amt = float(ex.get("amount") or 0.0)
                is_input = bool(ex.get("isInput"))
                is_ref = bool(ex.get("isQuantitativeReference"))
                if is_ref and not is_input:
                    ref_unit = unit_name
                    ref_amount = amt or 1.0
                    continue
                is_elem = flow.get("flowType") == "ELEMENTARY_FLOW"
                ex_cat = flow.get("category") or ""
                exchanges.append(
                    DbExchange(
                        flow_name=flow_name,
                        category=ex_cat,
                        sub_category="",
                        unit=unit_name,
                        amount=amt,
                        is_input=is_input,
                        is_elementary=is_elem,
                    )
                )

            yield DbProcessDetail(
                db_id=db_id,
                process_id=proc_id,
                name=proc_name,
                geography=loc,
                category=cat_path,
                sub_category="",
                unit=ref_unit,
                amount=ref_amount,
                general_comment=raw.get("description") or "",
                exchanges=exchanges,
            )
