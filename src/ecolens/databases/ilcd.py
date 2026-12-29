from __future__ import annotations

import logging
from pathlib import Path
from typing import Iterator
import xml.etree.ElementTree as ET
import zipfile

from ecolens.data_io.importers import safe_read_zip_xml
from ecolens.databases.schema import DbExchange, DbProcessDetail

logger = logging.getLogger(__name__)

_NS = {
    "p": "http://lca.jrc.it/ILCD/Process",
    "f": "http://lca.jrc.it/ILCD/Flow",
    "fp": "http://lca.jrc.it/ILCD/FlowProperty",
    "u": "http://lca.jrc.it/ILCD/UnitGroup",
    "common": "http://lca.jrc.it/ILCD/Common",
}
_OLCA_NS = "http://openlca.org/ilcd-extensions"

_UNIT_ALIASES = {
    "Item(s)": "item",
    "Items": "item",
    "Unit(s)": "item",
    "pcs": "item",
    "p": "item",
    "qm": "m2",
    "l": "L",
    "Litre": "L",
    "Liter": "L",
    "Metric ton": "t",
    "t*km": "tkm",
    "m3": "m3",
    "Nm3": "Nm3",
}


def _norm_unit(name: str) -> str:
    clean = (name or "").strip()
    return _UNIT_ALIASES.get(clean, clean) or "kg"


def _local_tag(el: ET.Element) -> str:
    return el.tag.rsplit("}", 1)[-1]


def _text(root: ET.Element, *path_tags: str) -> str:
    cur: list[ET.Element] = [root]
    for tag in path_tags:
        nxt: list[ET.Element] = []
        for node in cur:
            for child in node:
                if _local_tag(child) == tag:
                    nxt.append(child)
        cur = nxt
        if not cur:
            return ""
    for node in cur:
        if node.text and node.text.strip():
            return node.text.strip()
    return ""


def iter_ilcd_processes(zip_path: Path, db_id: str) -> Iterator[DbProcessDetail]:
    """Stream unit processes from a standard ILCD XML .zip archive."""
    budget = [0]
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        unit_by_olca_id: dict[str, str] = {}
        ref_unit_by_ug_id: dict[str, str] = {}
        ug_by_prop_id: dict[str, str] = {}
        flow_meta_by_id: dict[str, tuple[bool, str, str]] = {}

        # 1. Index unit groups & olca:unitId mappings
        for name in sorted(names):
            if "unitgroups/" not in name or not name.endswith(".xml"):
                continue
            try:
                root = safe_read_zip_xml(zf, name, budget=budget)
            except (ET.ParseError, KeyError) as exc:
                logger.warning("Skipping malformed ILCD unitgroup '%s': %s", name, exc)
                continue
            ug_id = _text(root, "unitGroupInformation", "dataSetInformation", "UUID") or Path(name).stem.split("_")[0]
            ref_internal_id = _text(root, "unitGroupInformation", "quantitativeReference", "referenceToReferenceUnit")
            for u_el in root.iter():
                if _local_tag(u_el) != "unit":
                    continue
                u_name = _norm_unit(_text(u_el, "name"))
                olca_uid = u_el.attrib.get(f"{{{_OLCA_NS}}}unitId")
                if olca_uid and u_name:
                    unit_by_olca_id[olca_uid] = u_name
                if u_el.attrib.get("dataSetInternalID") == ref_internal_id and u_name:
                    ref_unit_by_ug_id[ug_id] = u_name

        # 2. Index flow properties -> reference unit groups
        for name in sorted(names):
            if "flowproperties/" not in name or not name.endswith(".xml"):
                continue
            try:
                root = safe_read_zip_xml(zf, name, budget=budget)
            except (ET.ParseError, KeyError) as exc:
                logger.warning("Skipping malformed ILCD flowproperty '%s': %s", name, exc)
                continue
            prop_id = _text(root, "flowPropertiesInformation", "dataSetInformation", "UUID") or Path(name).stem.split("_")[0]
            for el in root.iter():
                if _local_tag(el) == "referenceToReferenceUnitGroup":
                    ug_ref = el.attrib.get("refObjectId")
                    if ug_ref:
                        ug_by_prop_id[prop_id] = ug_ref
                    break

        # 3. Index flows -> (is_elementary, category_str, default_unit)
        for name in sorted(names):
            if "flows/" not in name or not name.endswith(".xml"):
                continue
            try:
                root = safe_read_zip_xml(zf, name, budget=budget)
            except (ET.ParseError, KeyError) as exc:
                logger.warning("Skipping malformed ILCD flow '%s': %s", name, exc)
                continue
            fid = _text(root, "flowInformation", "dataSetInformation", "UUID") or Path(name).stem.split("_")[0]
            flow_type = _text(root, "modellingAndValidation", "LCIMethod", "typeOfDataSet").lower()
            is_elem = "elementary" in flow_type
            cat_parts = [
                el.text.strip()
                for el in root.iter()
                if _local_tag(el) in {"category", "class"} and el.text and el.text.strip()
            ]
            cat_str = "/".join(cat_parts)
            ref_prop_internal = _text(root, "flowInformation", "quantitativeReference", "referenceToReferenceFlowProperty")
            default_unit = "kg"
            for fp_el in root.iter():
                if _local_tag(fp_el) == "flowProperty" and fp_el.attrib.get("dataSetInternalID") == ref_prop_internal:
                    for ref_el in fp_el.iter():
                        if _local_tag(ref_el) == "referenceToFlowPropertyDataSet":
                            pid = ref_el.attrib.get("refObjectId")
                            ug_id = ug_by_prop_id.get(pid or "")
                            if ug_id and ug_id in ref_unit_by_ug_id:
                                default_unit = ref_unit_by_ug_id[ug_id]
                            break
                    break
            flow_meta_by_id[fid] = (is_elem, cat_str, default_unit)

        # 4. Parse ILCD unit processes
        for name in sorted(names):
            if "processes/" not in name or not name.endswith(".xml"):
                continue
            try:
                root = safe_read_zip_xml(zf, name, budget=budget)
            except (ET.ParseError, KeyError) as exc:
                logger.warning("Skipping malformed ILCD process '%s': %s", name, exc)
                continue
            proc_id = _text(root, "processInformation", "dataSetInformation", "UUID") or Path(name).stem.split("_")[0]
            proc_name = _text(root, "processInformation", "dataSetInformation", "name", "baseName")
            if not proc_name:
                continue

            geo = ""
            for el in root.iter():
                if _local_tag(el) == "locationOfOperationSupplyOrProduction":
                    geo = (el.attrib.get("location") or "").strip()
                    break

            cat_parts = [
                el.text.strip()
                for el in root.iter()
                if _local_tag(el) == "class" and el.text and el.text.strip()
            ]
            category = "/".join(cat_parts[:2]) if cat_parts else ""
            sub_category = "/".join(cat_parts[2:]) if len(cat_parts) > 2 else ""

            ref_flow_ids: set[str] = set()
            for el in root.iter():
                if _local_tag(el) == "referenceToReferenceFlow" and el.text and el.text.strip():
                    ref_flow_ids.add(el.text.strip())

            ref_unit = "kg"
            ref_amount = 1.0
            exchanges: list[DbExchange] = []
            for ex_el in root.iter():
                if _local_tag(ex_el) != "exchange":
                    continue
                internal_id = ex_el.attrib.get("dataSetInternalID") or ""
                flow_name = ""
                flow_ref_id = ""
                for ref_el in ex_el.iter():
                    if _local_tag(ref_el) == "referenceToFlowDataSet":
                        flow_ref_id = ref_el.attrib.get("refObjectId") or ""
                        flow_name = _text(ref_el, "shortDescription")
                        break
                if not flow_name:
                    continue

                direction = _text(ex_el, "exchangeDirection").lower()
                is_input = direction == "input"
                olca_amt = ex_el.attrib.get(f"{{{_OLCA_NS}}}amount")
                amt_str = olca_amt or _text(ex_el, "resultingAmount") or _text(ex_el, "meanAmount") or "0"
                try:
                    amt = float(amt_str)
                except ValueError:
                    amt = 0.0

                olca_uid = ex_el.attrib.get(f"{{{_OLCA_NS}}}unitId")
                prop_id = ex_el.attrib.get(f"{{{_OLCA_NS}}}propertyId")
                is_elem, f_cat, f_default_unit = flow_meta_by_id.get(flow_ref_id, (False, "", "kg"))
                unit_name = (
                    unit_by_olca_id.get(olca_uid or "")
                    or ref_unit_by_ug_id.get(ug_by_prop_id.get(prop_id or "", ""))
                    or f_default_unit
                )
                unit_name = _norm_unit(unit_name)

                if internal_id in ref_flow_ids and not is_input:
                    ref_unit = unit_name
                    ref_amount = amt or 1.0
                    continue

                exchanges.append(
                    DbExchange(
                        flow_name=flow_name,
                        category=f_cat,
                        sub_category="",
                        unit=unit_name,
                        amount=amt,
                        is_input=is_input,
                        is_elementary=is_elem,
                    )
                )

            comment = _text(root, "processInformation", "dataSetInformation", "generalComment")
            tech = _text(root, "processInformation", "technology", "technologyDescriptionAndIncludedProcesses")
            yield DbProcessDetail(
                db_id=db_id,
                process_id=proc_id,
                name=proc_name,
                geography=geo,
                category=category,
                sub_category=sub_category,
                unit=ref_unit,
                amount=ref_amount,
                technology=tech,
                general_comment=comment,
                exchanges=exchanges,
            )
