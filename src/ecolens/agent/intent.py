from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel, Field

from ecolens.agent.bom import match_bom_recipe
from ecolens.config import default_grid_region, default_scope_id
from ecolens.agent.loader import load_archetypes, load_playbooks
from ecolens.agent.schemas import ArchetypeSpec, DataMode, FunctionalUnitDraft, PlaybookSpec
from ecolens.engine.fertilizer_physics import resolve_climate_zone, resolve_fertilizer_form

_NO_DB_PATTERNS = (
    "no database",
    "no db",
    "don't use the database",
    "dont use the database",
    "don't use database",
    "dont use database",
    "do not use the database",
    "do not use database",
    "not from database",
    "not from the database",
    "without database",
    "without the database",
    "from my answers only",
    "from scratch",
    "no external database",
)

_LEAD_PHRASES = (
    r"^(?:can|could|would|will)\s+you\s+(?:please\s+)?",
    r"^please\s+",
    r"^(?:i\s+(?:want|would\s+like|'d\s+like)\s+to\s+)",
    r"^(?:help\s+me\s+)",
    r"^(?:what(?:'s|\s+is)\s+the\s+)(?:carbon\s+|environmental\s+|ghg\s+)?(?:footprint|impact|lca|emissions?)\s+(?:of|for|from)\s+",
    r"^(?:build|create|make|generate|model|calculate|compute|run|assess|do|estimate|evaluate|compare)\s+(?:an?\s+|the\s+)?(?:lca|life\s+cycle\s+assessment|carbon\s+footprint|environmental\s+footprint|footprint|emissions?)\s+(?:of|for|on)\s+",
    r"^(?:lca|life\s+cycle\s+assessment|carbon\s+footprint)\s+(?:of|for|on)\s+",
    r"^(?:build|create|make|generate|model|calculate|compute|run|assess|analyze|analyse|estimate|evaluate|compare)\s+(?:an?\s+|the\s+)?",
)

_OPERATION_KEYWORDS = (
    "extraction",
    "mining",
    "smelting",
    "roasting",
    "leaching",
    "fermentation",
    "distillation",
    "extrusion",
    "injection molding",
    "molding",
    "spinning",
    "weaving",
    "dyeing",
    "baking",
    "welding",
    "casting",
    "machining",
    "forging",
    "coating",
    "annealing",
    "crushing",
    "refining",
    "bottling",
    "pasteurization",
    "calcination",
    "sterilization",
    "incineration",
    "combustion",
    "pyrolysis",
    "recycling",
    "composting",
    "cold storage",
    "refrigeration",
    "packaging",
    "transport",
    "shipping",
    "electrolysis",
    "drying",
    "grinding",
    "assembly",
)


class FertilizerProfile(BaseModel):
    """Structured agronomic metadata parsed from fertilizer prompts."""

    route: str = "N1_UREA"
    h2_feedstock: str = "smr"  # "smr" | "blue_ccs" | "electrolysis" | "coal"
    npk_grade: Optional[tuple[float, float, float]] = None
    fu_basis: str = "product_mass"  # "product_mass" | "nutrient_N" | "nutrient_P2O5" | "nutrient_K2O" | "hectare"
    inhibitor_mode: str = "none"  # "none" | "nbpt_urease" | "dcd_nitrification" | "double_inhibitor"
    climate_zone: str = "temperate_default"  # "wet" | "dry" | "temperate_default"
    # IPCC (2019) FracGASF form key for field emissions; None when the prompt/route leaves the
    # applied N form genuinely ambiguous (e.g. compound NPK with a solver-chosen carrier).
    fertilizer_form: Optional[str] = None  # "urea" | "ammonium_nitrate" | "nitrate" | "ammonium" | "organic"


class IntentResult(BaseModel):
    """Parsed prompt intent selecting archetype/playbook, data_mode, FU, scope, and grid."""

    prompt: str
    data_mode: DataMode = "hybrid"
    explicit_no_db_requested: bool = False
    archetype_id: str = "manufacturing_product"
    playbook_id: Optional[str] = None
    product_name: str = "product"
    functional_unit: FunctionalUnitDraft = Field(default_factory=FunctionalUnitDraft)
    scope: str = Field(default_factory=default_scope_id)
    grid_region: str = Field(default_factory=lambda: default_grid_region() or "global_average")
    keywords: list[str] = Field(default_factory=list)
    operations: list[str] = Field(default_factory=list)
    archetype_trigger_score: int = 0
    bom_id: Optional[str] = None
    fertilizer_profile: Optional[FertilizerProfile] = None


def sanitize_prompt_text(raw: str, max_len: int = 2000) -> str:
    """Strip ASCII control characters and bound user prompt length."""
    cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", " ", (raw or "").strip())
    return re.sub(r"\s+", " ", cleaned)[:max_len].strip()


def _detect_no_db(prompt_low: str) -> bool:
    return any(pat in prompt_low for pat in _NO_DB_PATTERNS)


def _strip_mode_suffixes(text: str) -> str:
    out = text
    for pat in sorted(_NO_DB_PATTERNS, key=len, reverse=True):
        out = re.sub(rf"[,;\-—–\s]*(?:please\s+)?\b{re.escape(pat)}\b[,;\.\s]*", " ", out, flags=re.I)
    return re.sub(r"\s+", " ", out).strip(" ,.;:-")


def _extract_product_name(prompt: str, fallback: str) -> str:
    txt = _strip_mode_suffixes(prompt)
    for _ in range(3):
        prev = txt
        for pat in _LEAD_PHRASES:
            txt = re.sub(pat, "", txt, flags=re.I).strip()
        if txt == prev:
            break
    txt = re.sub(r"^(?:a|an|the)\s+", "", txt, flags=re.I).strip()
    txt = re.sub(
        r"^\d+(?:[.,]\d+)?\s*(?:kg|g|gram|grams|t|tonne|tonnes|ton|kwh|mwh|mj|gj|l|liter|liters|m3|m2|sqm|tkm|km|h|hr|hrs|hour|hours|item|items|unit|units|troy\s*oz|oz)\s+(?:of\s+)?",
        "",
        txt,
        flags=re.I,
    ).strip()
    txt = re.sub(r"\bfor\s+\d+(?:[.,]\d+)?\s*(?:kg|g|t|tonne|tonnes|ton|mwh|kwh|item|items|unit|units|l|m3|m2)\b.*$", "", txt, flags=re.I).strip()
    txt = re.sub(
        r"\s+\bfrom\s+(?:cell\s+|module\s+|battery\s+)?manufacturing\s+to\s+(?:recycling|disposal|end[\s\-]of[\s\-]life)\b.*$",
        "",
        txt,
        flags=re.I,
    ).strip()
    txt = re.sub(r"\s+\b(?:manufactured|produced|made)\s+in\s+(?:(?:\.(?=\w))|[^,.;])+\.?$", "", txt, flags=re.I).strip()
    txt = re.sub(r"\s+\b(?:cradle[\s\-]+to[\s\-]+(?:gate|grave|cradle)|gate[\s\-]+to[\s\-]+(?:gate|grave)|from\s+cradle\s+to\s+(?:gate|grave))\b.*$", "", txt, flags=re.I).strip()
    txt = re.sub(r"\s+\b(?:with|including|using)\b\s+(?:cold\s+storage|refrigeration|packaging|recycling|composting|wet\s+climate|dry\s+climate|humid|monsoon|arid|nbpt|dcd|urease\s+inhibitor|nitrification\s+inhibitor|double\s+inhibitor).*$", "", txt, flags=re.I).strip()
    txt = re.sub(
        r"\s+\bin\s+(?:india|europe|eu|germany|france|uk|united\s+kingdom|great\s+britain|united\s+states|u\.s\.a\.|usa|u\.s\.|china|nordic|norway|sweden|japan|australia|canada|south\s+korea|korea|south\s+africa|switzerland|brazil|indonesia|nigeria|egypt|turkey|turkiye|türkiye)(?!\w)\s*[?.!]*$",
        "",
        txt,
        flags=re.I,
    ).strip()
    txt = txt.strip(" ,;:.?!\"'")
    if len(txt) < 2:
        return fallback
    return txt[:120]


def _is_battery_product_request(prompt_low: str) -> bool:
    """Return True for battery manufacturing/product prompts, not storage-operation prompts.

    A battery pack is a manufactured product. Energy-system prompts describe dispatch,
    charging, discharged energy, or grid storage, and must stay in the energy archetype.
    """
    if not re.search(r"\bbatter(?:y|ies)\b", prompt_low):
        return False
    energy_operation_terms = (
        "storage",
        "discharged",
        "discharge",
        "dispatch",
        "charging",
        "charge cycle",
        "cycle life",
        "grid-scale",
        "grid scale",
        "energy storage",
        "power plant",
    )
    return not any(term in prompt_low for term in energy_operation_terms)


def _extract_functional_unit(prompt_low: str, default_amt: float, default_unit: str, product: str) -> FunctionalUnitDraft:
    m = re.search(
        r"\b(\d+(?:[.,]\d+)?)\s*(kg|g|gram|grams|t|tonne|tonnes|ton|kwh|mwh|mj|gj|l|liter|liters|m3|m2|sqm|tkm|km|h|hr|hrs|hour|hours|item|items|unit|units|troy\s*oz|oz)\b",
        prompt_low,
        flags=re.I,
    )
    if not m:
        return FunctionalUnitDraft(amount=default_amt, unit=default_unit, product=product)

    from ecolens.data_io.importers import parse_locale_float

    try:
        amt = parse_locale_float(m.group(1))
    except ValueError:
        amt = float(m.group(1).replace(",", "."))
    raw_u = m.group(2).lower().strip()
    unit_map = {
        "kg": "kg",
        "g": "g",
        "gram": "g",
        "grams": "g",
        "t": "t",
        "tonne": "t",
        "tonnes": "t",
        "ton": "t",
        "kwh": "kWh",
        "mwh": "MWh",
        "mj": "MJ",
        "gj": "GJ",
        "l": "L",
        "liter": "L",
        "liters": "L",
        "m3": "m3",
        "m2": "m2",
        "sqm": "m2",
        "tkm": "tkm",
        "km": "km",
        "h": "h",
        "hr": "h",
        "hrs": "h",
        "hour": "h",
        "hours": "h",
        "item": "item",
        "items": "item",
        "unit": "item",
        "units": "item",
        "oz": "g",
        "troy oz": "g",
    }
    norm_u = unit_map.get(raw_u, default_unit)
    if "troy" in raw_u:
        norm_u = "g"
        amt = round(amt * 31.1034768, 4)
    elif raw_u == "oz":
        norm_u = "g"
        amt = round(amt * 28.349523125, 4)
    return FunctionalUnitDraft(amount=max(1e-6, amt), unit=norm_u, product=product)


def _detect_scope(prompt_low: str, default_scope: str) -> str:
    if any(k in prompt_low for k in ("factory gate", "ex-works", "at plant", "cradle-to-gate", "cradle to gate")):
        return "cradle_to_gate"
    if any(
        k in prompt_low
        for k in (
            "cradle-to-grave",
            "cradle to grave",
            "end of life",
            "end-of-life",
            "disposal",
            "incineration",
            "combustion",
            "soil application",
            "field application",
            "agronom",
            "per hectare",
            "volatilization",
            "leaching",
            "spreading",
            # Field-only agronomic modifiers imply soil application (cradle-to-grave).
            "nbpt",
            "dcd",
            "dmpp",
            "dimethylpyrazole",
            "urease inhibitor",
            "nitrification inhibitor",
            "double inhibitor",
            "wet climate",
            "dry climate",
            "humid climate",
            "arid",
            "monsoon",
        )
    ):
        return "cradle_to_grave"
    if any(
        k in prompt_low
        for k in ("cradle-to-cradle", "cradle to cradle", "recycling", "circular", "closed loop", "avoided burden")
    ):
        return "cradle_to_cradle"
    if any(k in prompt_low for k in ("gate-to-gate", "gate to gate", "inside factory")):
        return "gate_to_gate"
    if any(k in prompt_low for k in ("cloud", "software", "saas", "service", "consulting", "hospitality")):
        return "cradle_to_gate"
    return default_scope


def fertilizer_profile_from_prompt(prompt: str) -> Optional[FertilizerProfile]:
    """Parse just the agronomic fertilizer metadata (route, grade, form, climate) from a prompt.

    Exposed so the resolver can rebuild the field-emission context for a stored session without
    re-running full intent classification.
    """
    clean = sanitize_prompt_text(prompt)
    return _extract_fertilizer_profile(clean.lower(), raw_prompt=clean)


def _detect_fertilizer_form(prompt_low: str, route: str) -> Optional[str]:
    """Return the canonical IPCC FracGASF form key, or None when the applied N form is ambiguous.

    The form drives the field-emission volatilization fraction (urea 0.15, AN/CAN 0.05,
    ammonium 0.08, nitrate 0.01, organic 0.21), so it is only asserted when the prompt names it
    or the route pins a single form; compound NPK and ammonia routes stay unset rather than
    inheriting "urea" by accident.
    """
    has_urea_token = bool(re.search(r"\burea\b", prompt_low))
    has_an_token = bool(re.search(r"\b(?:ammonium|calcium ammonium) nitrate\b", prompt_low))
    if route == "N3_UAN" or (has_urea_token and has_an_token):
        # UAN is a urea/AN blend with no single IPCC FracGASF category; leave it unset instead of
        # reporting whichever token happened to be listed first.
        return None
    token_forms = (
        (r"\burea\b", "urea"),
        (r"\bammonium nitrate\b", "ammonium_nitrate"),
        (r"\bcalcium ammonium nitrate\b", "ammonium_nitrate"),
        (r"\bammonium\b", "ammonium"),
        (r"\bnitrate\b", "nitrate"),
        (r"\bdigestate\b|\bcompost\b|\bmanure\b|\bstruvite\b|\bbiofertilizer\b", "organic"),
    )
    for pattern, form in token_forms:
        if re.search(pattern, prompt_low):
            return resolve_fertilizer_form(form)
    # Route fallback only where the route pins one applied-N form; compound NPK stays unset
    # instead of inheriting a misleading FracGASF.
    route_forms = {
        "N1_UREA": "urea",
        "N2_AN_CAN": "ammonium_nitrate",
        "BIO_ORGANIC": "organic",
    }
    form = route_forms.get(route)
    return resolve_fertilizer_form(form) if form is not None else None


def _extract_fertilizer_profile(prompt_low: str, raw_prompt: str = "") -> Optional[FertilizerProfile]:
    fert_tokens = (
        "fertilizer",
        "fertiliser",
        "urea",
        "ammonia",
        "ammonium nitrate",
        "calcium ammonium nitrate",
        "uan",
        "dap",
        "diammonium phosphate",
        "map",
        "monoammonium phosphate",
        "tsp",
        "ssp",
        "superphosphate",
        "potash",
        "mop",
        "kcl",
        "sop",
        "potassium sulfate",
        "npk",
        "digestate",
        "struvite",
        "biofertilizer",
    )
    has_fert_token = any(re.search(rf"\b{re.escape(tok)}\b", prompt_low) for tok in fert_tokens)
    # Match acronym "CAN" case-sensitively (or in explicit fertilizer context) so the English
    # verb "can" in "Can you model 1 tonne of urea?" never triggers Calcium Ammonium Nitrate.
    has_can_acronym = bool(
        re.search(r"\bCAN\b", raw_prompt or "")
        or re.search(r"\bcan\s+(?:fertiliz|fertilis|granul|nitrogen|crop|soil)", prompt_low)
    )
    if not has_fert_token and not has_can_acronym:
        return None

    npk_grade: Optional[tuple[float, float, float]] = None
    m_npk = re.search(r"\b(\d{1,2})\s*[-:/]\s*(\d{1,2})\s*[-:/]\s*(\d{1,2})\b", prompt_low)
    if m_npk:
        npk_grade = (float(m_npk.group(1)), float(m_npk.group(2)), float(m_npk.group(3)))

    if any(k in prompt_low for k in ("digestate", "compost", "struvite", "biofertilizer", "manure")):
        route = "BIO_ORGANIC"
    elif npk_grade is not None or re.search(r"\bnpk\b", prompt_low):
        route = "NPK_BLEND"
    elif any(k in prompt_low for k in ("potash", "mop", "kcl", "sop", "potassium sulfate", "muriate of potash")):
        route = "K_POTASH"
    elif any(k in prompt_low for k in ("dap", "diammonium phosphate", "monoammonium phosphate", "superphosphate", "tsp", "ssp", "phosphate fertilizer")):
        route = "P_PHOSPHATE"
    elif re.search(r"\buan\b", prompt_low):
        route = "N3_UAN"
    elif any(k in prompt_low for k in ("ammonium nitrate", "calcium ammonium nitrate", "nitric acid")) or has_can_acronym:
        route = "N2_AN_CAN"
    elif "ammonia" in prompt_low and "urea" not in prompt_low:
        route = "N4_AMMONIA"
    else:
        route = "N1_UREA"

    if any(k in prompt_low for k in ("green ammonia", "green urea", "electrolytic", "electrolysis", "renewable hydrogen")):
        h2_feedstock = "electrolysis"
    elif any(k in prompt_low for k in ("blue ammonia", "blue urea", "ccs", "carbon capture")):
        h2_feedstock = "blue_ccs"
    elif any(k in prompt_low for k in ("coal gasification", "coal-based", "coal ammonia")):
        h2_feedstock = "coal"
    else:
        h2_feedstock = "smr"

    if re.search(r"\b(?:per\s+)?(?:\d+(?:[.,]\d+)?\s*)?(?:kg|t|tonne|ton)\s+p2o5\b", prompt_low):
        fu_basis = "nutrient_P2O5"
    elif re.search(r"\b(?:per\s+)?(?:\d+(?:[.,]\d+)?\s*)?(?:kg|t|tonne|ton)\s+k2o\b", prompt_low):
        fu_basis = "nutrient_K2O"
    elif re.search(r"\b(?:per\s+)?(?:\d+(?:[.,]\d+)?\s*)?(?:kg|t|tonne|ton)\s+n\b", prompt_low):
        fu_basis = "nutrient_N"
    elif re.search(r"\b(?:per\s+)?(?:\d+(?:[.,]\d+)?\s*)?(?:ha|hectare|hectares)\b", prompt_low):
        fu_basis = "hectare"
    else:
        fu_basis = "product_mass"

    has_ui = any(k in prompt_low for k in ("nbpt", "urease inhibitor", "volatilization inhibitor", "volatization inhibitor"))
    has_ni = any(k in prompt_low for k in ("dcd", "dicyandiamide", "dmpp", "dimethylpyrazole", "nitrification inhibitor"))
    if (has_ui and has_ni) or "double inhibitor" in prompt_low or "dual inhibitor" in prompt_low:
        inhibitor_mode = "double_inhibitor"
    elif has_ui:
        inhibitor_mode = "nbpt_urease"
    elif has_ni:
        inhibitor_mode = "dcd_nitrification"
    else:
        inhibitor_mode = "none"

    if any(k in prompt_low for k in ("dry climate", "arid", "semi-arid")):
        climate_zone = "dry"
    elif any(k in prompt_low for k in ("wet climate", "humid", "monsoon", "tropical")):
        climate_zone = "wet"
    else:
        climate_zone = "temperate_default"

    return FertilizerProfile(
        route=route,
        h2_feedstock=h2_feedstock,
        npk_grade=npk_grade,
        fu_basis=fu_basis,
        inhibitor_mode=inhibitor_mode,
        # Canonical keys only: the strict resolver raises instead of falling back silently.
        climate_zone=resolve_climate_zone(climate_zone),
        fertilizer_form=_detect_fertilizer_form(prompt_low, route),
    )


# Specific national grids come before broader regional fallbacks so e.g. France
# (41.4 gCO2e/kWh) does not collapse into Europe (209.9 gCO2e/kWh).
GRID_REGION_PATTERNS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("renewable", ("100% solar", "solar ppa", "wind power", "renewable grid", "renewable power", "renewable electricity")),
    ("india", ("india", "indian grid", "cea")),
    ("france", ("france", "french grid")),
    ("germany", ("germany", "german grid")),
    ("united_kingdom", ("united kingdom", "uk", "uk grid", "great britain", "british grid", "britain", "england")),
    ("nordic", ("nordic", "norway", "sweden", "hydro grid", "low-carbon grid")),
    ("japan", ("japan", "japanese grid")),
    ("australia", ("australia", "australian grid")),
    ("canada", ("canada", "canadian grid")),
    ("south_korea", ("south korea", "korea", "korean grid")),
    ("south_africa", ("south africa", "eskom")),
    ("switzerland", ("switzerland", "swiss", "swiss grid")),
    ("brazil", ("brazil", "brazilian grid")),
    ("indonesia", ("indonesia", "indonesian grid")),
    ("nigeria", ("nigeria", "nigerian grid")),
    ("egypt", ("egypt", "egyptian grid")),
    ("turkey", ("turkey", "turkiye", "türkiye", "turkish grid")),
    ("united_states", ("united states", "u.s.a.", "usa", "u.s.", "us grid", "egrid")),
    ("china", ("china", "chinese grid")),
    ("europe", ("europe", "european", "eu grid", "eu-27", "eu27")),
)

_ALL_REGION_TERMS: tuple[str, ...] = tuple(
    sorted((term for _region, terms in GRID_REGION_PATTERNS for term in terms), key=len, reverse=True)
)
GRID_REGION_HINT_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(re.escape(term) for term in _ALL_REGION_TERMS) + r")(?!\w)"
)


def _detect_grid_region(prompt_low: str, default_region: str) -> str:
    for region_id, needles in GRID_REGION_PATTERNS:
        if any(re.search(rf"(?<!\w){re.escape(n)}(?!\w)", prompt_low) for n in needles):
            return region_id
    return default_region


def parse_intent(
    prompt: str,
    *,
    explicit_data_mode: Optional[DataMode] = None,
    archetypes: Optional[dict[str, ArchetypeSpec]] = None,
    playbooks: Optional[dict[str, PlaybookSpec]] = None,
) -> IntentResult:
    """Classify any user prompt into data_mode, archetype/playbook, FU, scope, grid & operations."""
    clean = sanitize_prompt_text(prompt)
    low = clean.lower()

    explicit_no_db = _detect_no_db(low)
    mode: DataMode = "no_database" if explicit_no_db else (explicit_data_mode or "hybrid")

    arch_map = archetypes if archetypes is not None else load_archetypes()
    pb_map = playbooks if playbooks is not None else load_playbooks()

    fert_profile = _extract_fertilizer_profile(low, raw_prompt=clean)
    matched_playbook: Optional[PlaybookSpec] = None
    best_pb_score = 0
    for pb in pb_map.values():
        score = sum(
            len(trig)
            for trig in pb.triggers
            if re.search(rf"\b{re.escape(trig.lower())}\b", low)
        )
        if score > best_pb_score:
            best_pb_score = score
            matched_playbook = pb

    if matched_playbook is None and fert_profile is not None:
        preferred_pb = (
            "fertilizer_organic_bio"
            if fert_profile.route == "BIO_ORGANIC"
            else (
                "fertilizer_phosphate_potash_npk"
                if fert_profile.route in {"P_PHOSPHATE", "K_POTASH", "NPK_BLEND"}
                else "fertilizer_nitrogen"
            )
        )
        if preferred_pb in pb_map:
            matched_playbook = pb_map[preferred_pb]
            best_pb_score = 12

    best_arch_score = 0
    matched_arch: Optional[ArchetypeSpec] = None
    if matched_playbook is not None and matched_playbook.archetype_id in arch_map:
        matched_arch = arch_map[matched_playbook.archetype_id]
        best_arch_score = max(10, best_pb_score)
    else:
        for arch in arch_map.values():
            score = 0
            for trig in arch.triggers:
                t_low = trig.lower()
                if " " in t_low and t_low in low:
                    score += 3 + len(t_low) // 4
                elif re.search(rf"\b{re.escape(t_low)}\b", low):
                    score += 3
            if score > best_arch_score:
                best_arch_score = score
                matched_arch = arch

    if matched_arch is not None and (
        (matched_arch.id == "energy_and_electricity" and _is_battery_product_request(low))
        or (
            matched_arch.id == "chemical_and_materials"
            and re.search(r"\blead[\s\-]?acid\s+batter(?:y|ies)\b", low)
        )
    ):
        matched_arch = arch_map.get("manufacturing_product") or matched_arch

    if matched_arch is None:
        matched_arch = arch_map.get("manufacturing_product") or next(iter(arch_map.values()))

    product_name = _extract_product_name(clean, matched_arch.defaults.functional_unit_product)
    bom_recipe = match_bom_recipe(clean, product_name) if matched_playbook is None else None
    if bom_recipe is not None and bom_recipe.archetype_id in arch_map:
        matched_arch = arch_map[bom_recipe.archetype_id]

    defaults = matched_playbook.defaults if matched_playbook is not None else matched_arch.defaults
    product_name = _extract_product_name(clean, defaults.functional_unit_product)
    fu = _extract_functional_unit(low, defaults.functional_unit_amount, defaults.functional_unit_unit, product_name)
    scope = _detect_scope(low, defaults.scope)
    grid_region = _detect_grid_region(low, defaults.grid_region)

    tokens = re.findall(r"[a-z0-9]+", low)
    stop = {"a", "an", "and", "build", "do", "for", "from", "in", "lca", "make", "model", "no", "of", "the", "to", "use"}
    keywords = list(dict.fromkeys(t for t in tokens if len(t) > 2 and t not in stop))[:12]
    operations = [op for op in _OPERATION_KEYWORDS if op in low]

    return IntentResult(
        prompt=clean,
        data_mode=mode,
        explicit_no_db_requested=explicit_no_db,
        archetype_id=matched_arch.id,
        playbook_id=matched_playbook.id if matched_playbook is not None else None,
        product_name=product_name,
        functional_unit=fu,
        scope=scope,
        grid_region=grid_region,
        keywords=keywords,
        operations=operations,
        archetype_trigger_score=best_arch_score,
        bom_id=bom_recipe.id if bom_recipe is not None else None,
        fertilizer_profile=fert_profile,
    )
