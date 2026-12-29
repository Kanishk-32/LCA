from __future__ import annotations

from pathlib import Path
import re
from typing import Iterator, Optional
import zipfile

from ecolens.config import ecospold_db_id
from ecolens.data_io.importers import MAX_XML_BYTES, read_zip_member_bounded, safe_xml_fromstring
from ecolens.databases.schema import DbExchange, DbProcessDetail

_PEDIGREE_RE = re.compile(r"\((\d,\d,\d,\d,\d)")


def _parse_float(raw: str | None, default: float = 0.0) -> float:
    if not raw:
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def parse_ecospold1_xml(raw_xml: bytes, fallback_id: str, db_id: Optional[str] = None) -> DbProcessDetail | None:
    """Parse a single EcoSpold v1 XML dataset into DbProcessDetail."""
    root = safe_xml_fromstring(raw_xml)
    dataset = root.find(".//{*}dataset") or root
    rf = dataset.find(".//{*}referenceFunction")
    if rf is None:
        return None

    name = (rf.attrib.get("name") or "").strip()
    if not name:
        return None

    geo_el = dataset.find(".//{*}geography")
    tech_el = dataset.find(".//{*}technology")
    time_el = dataset.find(".//{*}timePeriod")

    geography = (geo_el.attrib.get("location", "") if geo_el is not None else "").strip()
    technology = (tech_el.attrib.get("text", "") if tech_el is not None else "").strip()
    start_el = time_el.find("{*}startDate") if time_el is not None else None
    end_el = time_el.find("{*}endDate") if time_el is not None else None
    time_period = ""
    if start_el is not None and start_el.text:
        end_txt = end_el.text.strip() if (end_el is not None and end_el.text) else ""
        time_period = f"{start_el.text.strip()}–{end_txt}" if end_txt else start_el.text.strip()

    ref_unit = (rf.attrib.get("unit") or "kg").strip()
    ref_amount = _parse_float(rf.attrib.get("amount"), 1.0) or 1.0
    category = (rf.attrib.get("category") or "").strip()
    sub_category = (rf.attrib.get("subCategory") or "").strip()
    included = (rf.attrib.get("includedProcesses") or "").strip()
    comment = (rf.attrib.get("generalComment") or "").strip()

    # Extract UUID from filename or generalComment if present; fallback to dataset stem.
    process_id = fallback_id

    exchanges: list[DbExchange] = []
    for ex in dataset.findall(".//{*}exchange"):
        ex_name = (ex.attrib.get("name") or "").strip()
        if not ex_name:
            continue
        ig_el = ex.find("{*}inputGroup")
        og_el = ex.find("{*}outputGroup")
        in_grp = ig_el.text.strip() if (ig_el is not None and ig_el.text) else None
        out_grp = og_el.text.strip() if (og_el is not None and og_el.text) else None

        # EcoSpold v1 convention:
        #   outputGroup 0 / 2 = reference product / co-product (technosphere output)
        #   outputGroup 4     = emission to air / water / soil (elementary output)
        #   inputGroup 5      = from technosphere (intermediate input)
        #   inputGroup 4      = from nature (elementary resource input)
        if out_grp in {"0", "2"} and ex_name == name:
            # Reference output is already captured on DbProcessDetail.amount / unit.
            continue

        is_input = in_grp is not None
        is_elementary = (in_grp == "4") or (out_grp == "4")
        ex_unit = (ex.attrib.get("unit") or "kg").strip()
        ex_amount = _parse_float(ex.attrib.get("meanValue"), 0.0)
        ex_cat = (ex.attrib.get("category") or "").strip()
        ex_sub = (ex.attrib.get("subCategory") or "").strip()
        ex_loc = (ex.attrib.get("location") or "").strip() or None
        raw_ut = (ex.attrib.get("uncertaintyType") or "").strip()
        unc_type = int(raw_ut) if raw_ut.isdigit() else None
        raw_sd95 = _parse_float(ex.attrib.get("standardDeviation95"), 0.0)
        sd95 = raw_sd95 if raw_sd95 > 0.0 else None
        ped_match = _PEDIGREE_RE.search(ex.attrib.get("generalComment") or "")
        pedigree = ped_match.group(1) if ped_match else None

        exchanges.append(
            DbExchange(
                flow_name=ex_name,
                category=ex_cat,
                sub_category=ex_sub,
                unit=ex_unit,
                amount=ex_amount,
                is_input=is_input,
                is_elementary=is_elementary,
                location=ex_loc,
                uncertainty_type=unc_type,
                sd95=sd95,
                pedigree=pedigree,
            )
        )

    return DbProcessDetail(
        db_id=db_id or ecospold_db_id(),
        process_id=process_id,
        name=name,
        geography=geography,
        category=category,
        sub_category=sub_category,
        unit=ref_unit,
        amount=ref_amount,
        technology=technology,
        included_processes=included,
        general_comment=comment,
        time_period=time_period,
        exchanges=exchanges,
    )


def iter_ecospold1_zip(zip_path: Path, db_id: Optional[str] = None) -> Iterator[DbProcessDetail]:
    """Stream-parse all EcoSpold v1 XML files inside a zip archive."""
    budget = [0]
    with zipfile.ZipFile(zip_path) as archive:
        for entry in archive.namelist():
            if not entry.endswith(".xml"):
                continue
            stem = Path(entry).stem
            proc_id = stem[len("process_") :] if stem.startswith("process_") else stem
            raw = read_zip_member_bounded(archive, entry, max_member_bytes=MAX_XML_BYTES, budget=budget)
            parsed = parse_ecospold1_xml(raw, fallback_id=proc_id, db_id=db_id)
            if parsed is not None:
                yield parsed
