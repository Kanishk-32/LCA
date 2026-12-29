from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Iterator
import zipfile

from ecolens.data_io.importers import read_zip_member_bounded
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


def _category_str(val: object, path_list: object = None) -> str:
    """Normalize an openLCA 1.x or 2.x category value (str, dict, or path list) into a slash string."""
    if isinstance(val, str):
        return val.strip()
    if isinstance(val, dict):
        parts = [str(p).strip() for p in (val.get("categoryPath") or []) if str(p).strip()]
        name = str(val.get("name") or "").strip()
        if name and (not parts or parts[-1] != name):
            parts.append(name)
        return "/".join(parts)
    if isinstance(path_list, list):
        return "/".join(str(p).strip() for p in path_list if str(p).strip())
    return ""


def iter_jsonld_lcia_methods(zip_path: Path, db_id: str) -> Iterator[JsonLdLciaMethodBundle]:
    """Stream all LCIA methods, categories, and characterization factors from an openLCA JSON-LD zip."""
    budget = [0]
    with zipfile.ZipFile(zip_path) as archive:
        names = set(archive.namelist())
        cat_cache: dict[str, tuple[DbLciaCategoryInfo, list[JsonLdImpactFactor]]] = {}

        for name in sorted(names):
            if not (name.startswith("lcia_categories/") and name.endswith(".json")):
                continue
            raw_cat = json.loads(read_zip_member_bounded(archive, name, budget=budget))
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
                        flow_category=_category_str(flow.get("category"), flow.get("categoryPath")),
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
            raw_m = json.loads(read_zip_member_bounded(archive, name, budget=budget))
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
    budget = [0]
    with zipfile.ZipFile(zip_path) as archive:
        names = [n for n in sorted(archive.namelist()) if n.startswith("processes/") and n.endswith(".json")]
        for name in names:
            raw = json.loads(read_zip_member_bounded(archive, name, budget=budget))
            proc_id = raw.get("@id") or Path(name).stem
            proc_name = (raw.get("name") or "").strip()
            if not proc_name:
                continue
            loc = (raw.get("location") or {}).get("name") or (raw.get("location") or {}).get("code") or ""
            cat_path = _category_str(raw.get("category"), raw.get("categoryPath"))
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
                is_input = bool(ex.get("isInput") if "isInput" in ex else ex.get("input"))
                is_ref = bool(
                    ex.get("isQuantitativeReference")
                    if "isQuantitativeReference" in ex
                    else ex.get("quantitativeReference")
                )
                if is_ref and not is_input:
                    ref_unit = unit_name
                    ref_amount = amt or 1.0
                    continue
                is_elem = flow.get("flowType") == "ELEMENTARY_FLOW"
                ex_cat = _category_str(flow.get("category"), flow.get("categoryPath"))
                loc_obj = ex.get("location") or {}
                ex_loc = loc_obj.get("code") or loc_obj.get("name") if isinstance(loc_obj, dict) else (loc_obj or None)
                exchanges.append(
                    DbExchange(
                        flow_name=flow_name,
                        category=ex_cat,
                        sub_category="",
                        unit=unit_name,
                        amount=amt,
                        is_input=is_input,
                        is_elementary=is_elem,
                        location=ex_loc,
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
