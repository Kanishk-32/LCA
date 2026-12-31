"""Pre-planning Intent Gate: distinguishes greetings, glossary Q&A, clarify prompts, and imaginary inputs."""
from __future__ import annotations

import json
import re
import urllib.parse
import urllib.request
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field

from ecolens.agent.intent import IntentResult
from ecolens.agent.semantic import semantic_search_processes
from ecolens.data_io.paths import get_data_dir

InteractionKind = Literal["greeting", "glossary_qa", "clarify", "reject_imaginary", "lca_build"]

_GREETING_EXACT = {
    "hi",
    "hii",
    "hiii",
    "hello",
    "helo",
    "hey",
    "hola",
    "namaste",
    "yo",
    "sup",
    "ok",
    "okay",
    "k",
    "kk",
    "thanks",
    "thank you",
    "thankyou",
    "thx",
    "ty",
    "bye",
    "goodbye",
    "test",
    "ping",
    "good",
    "great",
    "nice",
    "cool",
    "awesome",
    "perfect",
    "got it",
    "got it thanks",
    "yes",
    "no",
    "hmm",
    "hm",
    "help",
    "menu",
    "options",
    "start",
}

_GREETING_PREFIXES = (
    "hi ",
    "hello ",
    "hey ",
    "good morning",
    "good afternoon",
    "good evening",
    "how are you",
    "who are you",
    "what can you do",
    "help me",
    "what is ecolens",
)

_QA_STARTS = (
    "what is ",
    "what's ",
    "what are ",
    "explain ",
    "define ",
    "meaning of ",
    "how does ",
    "how do ",
    "why does ",
    "difference between ",
    "tell me about ",
)

_LCA_ACTION_VERBS = (
    "build ",
    "create ",
    "make ",
    "model ",
    "calculate ",
    "compute ",
    "run ",
    "assess ",
    "generate ",
    "lca of ",
    "lca for ",
    "footprint of ",
)

_IMAGINARY_TERMS = {
    "unicorn",
    "unicorns",
    "dragon",
    "dragons",
    "mermaid",
    "centaur",
    "phoenix",
    "pegasus",
    "fairy",
    "wizard",
    "magic",
    "potion",
    "kryptonite",
    "vibranium",
    "mithril",
    "adamantium",
    "unobtanium",
    "lightsaber",
    "time machine",
    "warp drive",
    "teleporter",
    "philosopher stone",
    "perpetual motion",
    "ghost",
    "vampire",
    "zombie",
    "goblin",
    "tooth fairy",
    "santa",
    "happiness",
    "sadness",
    "love",
    "soul",
    "dream",
    "nightmare",
    "telepathy",
    "invisibility cloak",
    "flying carpet",
    "starship",
    "pokeball",
    "horcrux",
    "stardust",
    "stardust alloy",
    "warp core",
    "plasma rifle",
    "dark matter",
    "antimatter",
    "time travel",
    "teleportation",
    "immortality",
    "superpower",
    "magic wand",
    "elixir",
    "invisibility",
    "force field",
    "holodeck",
    "replicator",
    "dilithium",
    "midichlorian",
    "nano-magic",
    "zargon",
    "flubber",
    "bolognium",
    "handwavium",
    "technobabble",
    "mcguffin",
}

_AMBIGUOUS_PROMPTS: dict[str, list[str]] = {
    "bottle": ["1 kg PET plastic bottle", "1 kg glass bottle", "1 kg aluminum beverage bottle"],
    "bottles": ["1 kg PET plastic bottle", "1 kg glass bottle", "1 kg aluminum beverage bottle"],
    "packaging": ["1 kg corrugated cardboard box", "1 kg PET plastic bottle", "1 kg packaging film"],
    "bag": ["1 kg polyethylene plastic bag", "1 kg kraft paper bag", "1 item cotton tote bag"],
    "cup": ["1 kg paper coffee cup", "1 kg polypropylene reusable cup", "1 kg ceramic mug"],
    "plastic": ["1 kg HDPE polyethylene bottle", "1 kg combustion of polyethylene", "1 kg polypropylene film"],
    "metal": ["1 kg aluminum can", "1 kg stainless steel beam", "1 kg copper wire"],
    "energy": ["1 MWh solar photovoltaic power", "1 MWh grid electricity", "1 kg hydrogen electrolysis"],
    "power": ["1 MWh solar photovoltaic power", "1 MWh natural gas electricity", "1 MWh wind power"],
    "electricity": ["1 MWh solar photovoltaic power", "1 MWh grid electricity in India", "1 MWh grid electricity in Europe"],
    "transport": ["1000 tkm road freight lorry", "1000 tkm electric rail freight", "1000 tkm ocean container ship"],
    "food": ["1 kg roasted coffee", "1 kg vertical mushroom farm", "1 kg bread bakery"],
    "shirt": ["1 item cotton shirt", "1 item polyester sportswear shirt"],
    "mobile": ["1 item smartphone mobile manufacturing", "1 item mobile app cloud service"],
    "car": ["1 item electric passenger car battery pack", "1000 tkm passenger transport"],
    "battery": ["1 kg lithium-ion EV battery pack", "1 kWh LFP battery storage", "1 kg lead-acid battery"],
    "batteries": ["1 kg lithium-ion EV battery pack", "1 kWh LFP battery storage", "1 kg lead-acid battery"],
}

_WIKI_FICTION_MARKERS = (
    "mythological",
    "legendary creature",
    "fictional",
    "fantasy",
    "folklore",
    "superhero",
    "comic book",
    "video game",
    "science fiction",
    "fairy tale",
    "mythology",
)


class GroundingDecision(BaseModel):
    """Outcome of the strict pre-planning intent and reality gate."""

    kind: InteractionKind
    reply: str = ""
    glossary_matches: list[dict[str, str]] = Field(default_factory=list)
    clarify_options: list[str] = Field(default_factory=list)
    semantic_hits: list[dict[str, Any]] = Field(default_factory=list)
    wiki_summary: Optional[dict[str, Any]] = None
    confidence: float = 1.0


@lru_cache(maxsize=2)
def _load_glossary_entries() -> list[dict[str, str]]:
    candidates = [
        get_data_dir().parent / "docs" / "glossary.md",
        Path(__file__).resolve().parents[3] / "docs" / "glossary.md",
    ]
    path = next((p for p in candidates if p.exists()), None)
    if path is None:
        return []
    entries: list[dict[str, str]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line.startswith("|") or line.startswith("| Term") or line.startswith("|---"):
            continue
        cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
        if len(cells) >= 3 and cells[0]:
            entries.append({"term": cells[0], "meaning": cells[1], "mapping": cells[2]})
    return entries


def search_glossary(query: str, limit: int = 3) -> list[dict[str, str]]:
    low = (query or "").lower()
    tokens = [t for t in re.findall(r"[a-z0-9]{2,}", low) if t not in {"what", "is", "the", "are", "how", "does", "explain", "define", "mean", "lca"}]
    if not tokens:
        return []
    scored: list[tuple[int, dict[str, str]]] = []
    for entry in _load_glossary_entries():
        hay = f"{entry['term']} {entry['meaning']} {entry['mapping']}".lower()
        term_low = entry["term"].lower()
        hits = sum(2 if t in term_low else 1 for t in tokens if t in hay)
        if hits > 0:
            scored.append((hits, entry))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [item for _sc, item in scored[:limit]]


def _is_gibberish(text: str) -> bool:
    tokens = re.findall(r"[a-zA-Z]+", text or "")
    if not tokens:
        return True
    # Single very odd token lacking vowels (excluding valid acronyms like "h2", "pv", "ev", "pe", "pp")
    valid_abbr = {
        "pv", "ev", "pe", "pp", "ps", "pa", "hdpe", "ldpe", "lldpe", "pet", "pvc", "ptfe",
        "abs", "eps", "xps", "sbr", "pmma", "frp", "grp", "cnc", "pcb", "led", "lcd", "gpu",
        "cpu", "hvac", "bms", "lng", "lpg", "cng", "ai", "ml", "it", "co2", "ch4", "n2o", "h2",
        "nbpt", "dcd", "dmpp", "npk", "dap", "map", "mop", "sop", "ssp", "tsp", "uan", "kcl", "nh3",
    }
    weird = 0
    keyboard_mash = ("asdf", "qwer", "zxcv", "hjkl", "sdfg", "wert", "tyui", "ghjk")
    for t in tokens:
        tl = t.lower()
        if tl in valid_abbr or len(tl) <= 2:
            continue
        vowels = sum(1 for c in tl if c in "aeiouy")
        vowel_ratio = vowels / max(1, len(tl))
        if not vowels or (len(tl) >= 6 and vowel_ratio < 0.2):
            weird += 1
        elif any(mash in tl for mash in keyboard_mash):
            weird += 1
        elif re.search(r"(.)\1{3,}", tl):
            weird += 1
    return weird == len(tokens) and weird > 0


@lru_cache(maxsize=64)
def fetch_wikipedia_grounding(term: str) -> Optional[dict[str, Any]]:
    """Optional zero-key Wikipedia REST summary lookup for unfamiliar entities in hybrid mode."""
    clean = re.sub(r"\s+", "_", (term or "").strip())
    if not clean or len(clean) > 80:
        return None
    url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(clean)}"
    req = urllib.request.Request(url, headers={"User-Agent": "EcoLens-LCA/2.0 (Apache-2.0)"})
    try:
        with urllib.request.urlopen(req, timeout=1.5) as resp:
            if resp.status != 200:
                return None
            data = json.loads(resp.read().decode("utf-8"))
            return {
                "title": str(data.get("title") or ""),
                "description": str(data.get("description") or ""),
                "extract": str(data.get("extract") or "")[:360],
                "type": str(data.get("type") or ""),
            }
    except Exception:
        return None


def evaluate_interaction(
    raw_prompt: str,
    intent: IntentResult,
    *,
    db_hits_count: int = 0,
    allow_online_wiki: bool = False,
) -> GroundingDecision:
    """Strictly classify greetings, glossary Q&A, clarify prompts, imaginary inputs, vs real LCAs."""
    clean = (raw_prompt or "").strip()
    low = re.sub(r"^[\W_]+|[\W_]+$", "", clean.lower()).strip()
    low = re.sub(r"\s+", " ", low)

    # 1. Greetings / conversational / help
    has_lca_action = any(v in low for v in _LCA_ACTION_VERBS)
    if (
        low in _GREETING_EXACT
        or any(low.startswith(p) for p in _GREETING_PREFIXES)
        or (len(low) <= 3 and not intent.bom_id and not intent.playbook_id and low not in {"pet", "oil", "tea", "gas"})
    ) and not has_lca_action:
        return GroundingDecision(
            kind="greeting",
            reply=(
                "Hello! I'm the EcoLens LCA Agent. Tell me a real product, material, energy carrier, or industrial process "
                "you want to model (for example: '1 kg CEM I cement', '1 m2 solar PV panel', '1 kg coffee roasting', or "
                "'1 kg gold mining'), or ask any Life Cycle Assessment question (like 'What is functional unit?').\n\n"
                "Tip: Use Hybrid mode to link your 44 indexed databases, or No Database mode to model strictly from your own inputs."
            ),
        )

    # 2. Conceptual / Glossary Q&A (when not requesting a diagram build)
    if any(low.startswith(q) for q in _QA_STARTS) and not has_lca_action:
        matches = search_glossary(clean, limit=3)
        if matches:
            lines = [f"**{m['term']}** — {m['meaning']} (EcoLens: {m['mapping']})" for m in matches]
            return GroundingDecision(
                kind="glossary_qa",
                reply="\n\n".join(lines),
                glossary_matches=matches,
            )
        return GroundingDecision(
            kind="glossary_qa",
            reply=(
                "I can explain EcoLens LCA terms (Functional Unit, System Boundary, Scope 1/2/3, Allocation, Avoided Burden, "
                "Pedigree DQI, Monte Carlo) or build a quantitative LCA model for a physical product—what would you like to explore?"
            ),
        )

    # 3. Fictional / Imaginary / Gibberish Check
    prompt_words = set(re.findall(r"[a-z0-9]+", low))
    prod_low = (intent.product_name or "").lower()
    matched_imag = next(
        (term for term in _IMAGINARY_TERMS if (term in prompt_words or (" " in term and term in low))),
        None,
    )
    if matched_imag or _is_gibberish(intent.product_name or clean):
        why = (
            f"'{matched_imag}' is a fictional, mythological, or non-physical concept rather than a measurable industrial or biological process."
            if matched_imag
            else f"'{clean}' does not describe a recognizable physical product, material, or process."
        )
        return GroundingDecision(
            kind="reject_imaginary",
            reply=(
                f"I can't build a quantitative LCA for '{intent.product_name or clean}' because {why} "
                "EcoLens never invents emissions for imaginary items.\n\n"
                "Please name a real physical product, material, or service (e.g., '1 kg CEM I cement', '1 item cotton shirt', or '1 m2 solar PV panel')."
            ),
            confidence=0.0,
        )

    # 4. Bare / Underspecified Ambiguous Prompts -> Clarify before generating a template
    bare_product_words = re.findall(r"[a-z0-9]+", prod_low)
    bare_key = bare_product_words[0] if len(bare_product_words) == 1 else ""
    has_explicit_fu = bool(
        re.search(r"\b\d+(?:[.,]\d+)?\s*(kg|g|gram|grams|t|tonne|ton|kwh|mwh|mj|gj|l|m3|m2|tkm|km|h|hr|hrs|hour|hours|item|unit)\b", low)
    )
    if low in {"build an lca", "make an lca", "new lca", "start lca", "lca"} or (
        prod_low in {"product", "lca", "generic manufactured product", "finished manufactured unit"} and not intent.playbook_id and not intent.bom_id
    ):
        return GroundingDecision(
            kind="clarify",
            reply="What specific physical product, energy system, or service would you like to assess? Pick an example or describe your product, quantity, and boundary:",
            clarify_options=["1 m2 solar PV panel", "1 kg CEM I cement", "1 item cotton shirt", "1 kg lithium battery pack"],
            confidence=0.4,
        )

    if bare_key in _AMBIGUOUS_PROMPTS and not has_explicit_fu and not intent.operations and not intent.playbook_id and not intent.bom_id:
        opts = _AMBIGUOUS_PROMPTS[bare_key]
        return GroundingDecision(
            kind="clarify",
            reply=(
                f"'{intent.product_name}' can mean very different materials and supply chains. "
                "Which specific variant (and unit) should I model?"
            ),
            clarify_options=opts,
            confidence=0.5,
        )

    # 4b. Fertilizer inhibitor additives mentioned without a host fertilizer or explicit synthesis request:
    # Offer both the scientifically correct host-fertilizer route (urea + inhibitor) and a generic
    # chemical-synthesis screening model instead of fabricating an NBPT/DCD/DMPP LCI or rejecting as unknown.
    has_host_fertilizer = bool(intent.fertilizer_profile is not None or re.search(r"\b(urea|npk|fertilizer|fertiliser|ammonia|ammonium|uan)\b", low))
    has_synthesis_intent = any(k in low for k in ("synthesis", "chemical screening", "manufacturing route", "from raw materials", "made from"))
    if not has_host_fertilizer and not has_synthesis_intent:
        has_nbpt = any(k in low for k in ("nbpt", "urease inhibitor", "volatilization inhibitor", "volatization inhibitor"))
        has_dmpp = any(k in low for k in ("dmpp", "dimethylpyrazole"))
        has_dcd = any(k in low for k in ("dcd", "dicyandiamide"))
        has_ni_generic = "nitrification inhibitor" in low
        if has_nbpt and (has_dmpp or has_dcd or has_ni_generic):
            ni_name = "DMPP" if has_dmpp else "DCD"
            return GroundingDecision(
                kind="clarify",
                reply=(
                    f"**NBPT + {ni_name}** is a dual urease/volatilization + nitrification inhibitor blend applied as a "
                    "low-dose coating on nitrogen fertilizers. EcoLens does not ship dedicated industrial synthesis LCIs "
                    f"for NBPT or {ni_name} (and does not model additive production burden or nitrate-leaching reductions). "
                    "Which model would you like to build?"
                ),
                clarify_options=[
                    f"1 t urea with NBPT and {ni_name} inhibitor cradle-to-grave",
                    f"1 kg NBPT + {ni_name} chemical synthesis cradle-to-gate (no database)",
                    "1 t urea without inhibitor cradle-to-grave",
                ],
                confidence=0.8,
            )
        if has_dmpp:
            return GroundingDecision(
                kind="clarify",
                reply=(
                    "**DMPP** (3,4-dimethylpyrazole phosphate) is a real nitrification inhibitor used to slow soil "
                    "N2O emissions from nitrogen fertilizers. EcoLens does not ship a dedicated industrial DMPP synthesis "
                    "LCI (and won't fabricate one); in treated-urea mode it currently uses the placeholder -35% direct "
                    "N2O nitrification-inhibitor factor (no additive-production burden or NO3- leaching cut). "
                    "Which model would you like to build?"
                ),
                clarify_options=[
                    "1 t urea with DMPP nitrification inhibitor cradle-to-grave",
                    "1 kg DMPP chemical synthesis cradle-to-gate (no database)",
                    "1 t urea without inhibitor cradle-to-grave",
                ],
                confidence=0.8,
            )
        if has_nbpt:
            return GroundingDecision(
                kind="clarify",
                reply=(
                    "**NBPT** (*N*-(*n*-butyl)thiophosphoric triamide) is a real urease / ammonia-volatilization inhibitor "
                    "applied as a low-dose coating on urea fertilizers. EcoLens does not ship a dedicated industrial NBPT "
                    "synthesis LCI (and won't fabricate one). Which model would you like to build?"
                ),
                clarify_options=[
                    "1 t urea with NBPT inhibitor cradle-to-grave",
                    "1 kg NBPT chemical synthesis cradle-to-gate (no database)",
                    "1 t urea without inhibitor cradle-to-grave",
                ],
                confidence=0.8,
            )
        if has_dcd or has_ni_generic:
            return GroundingDecision(
                kind="clarify",
                reply=(
                    "**DCD** (dicyandiamide) is a real nitrification inhibitor used to slow soil N2O "
                    "emissions from nitrogen fertilizers. EcoLens does not ship a dedicated industrial DCD synthesis LCI "
                    "(and won't fabricate one; no additive-production burden or NO3- leaching cut is modeled). "
                    "Which model would you like to build?"
                ),
                clarify_options=[
                    "1 t urea with DCD inhibitor cradle-to-grave",
                    "1 kg DCD chemical synthesis cradle-to-gate (no database)",
                    "1 t urea without inhibitor cradle-to-grave",
                ],
                confidence=0.8,
            )

    # 5. Semantic Grounding + Optional Free Wikipedia Entity Grounding when zero local signals fired
    sem_hits = semantic_search_processes(intent.product_name or clean, top_k=3, min_score=0.35)
    sem_score = float(sem_hits[0]["semantic_score"]) if sem_hits else 0.0

    no_local_grounding = (
        intent.playbook_id is None
        and intent.bom_id is None
        and intent.archetype_trigger_score == 0
        and not intent.operations
        and db_hits_count == 0
    )

    if no_local_grounding:
        wiki = fetch_wikipedia_grounding(intent.product_name) if (allow_online_wiki and intent.data_mode == "hybrid") else None
        if wiki:
            wiki_txt = f"{wiki.get('description', '')} {wiki.get('extract', '')}".lower()
            if any(m in wiki_txt for m in _WIKI_FICTION_MARKERS):
                return GroundingDecision(
                    kind="reject_imaginary",
                    reply=(
                        f"Wikipedia describes '{wiki['title']}' as {wiki.get('description') or 'a fictional/mythological subject'}, "
                        "so it cannot be modeled as a physical Life Cycle Assessment.\n\n"
                        "Please specify a real manufactured, chemical, agricultural, energy, or waste process."
                    ),
                    wiki_summary=wiki,
                    confidence=0.0,
                )
            # If Wikipedia confirms it IS a real physical entity, allow modeling with semantic context
            if any(k in wiki_txt for k in ("chemical", "material", "manufactured", "mineral", "crop", "food", "beverage", "device", "fuel", "metal", "polymer", "plant", "alloy")):
                return GroundingDecision(
                    kind="lca_build",
                    semantic_hits=sem_hits,
                    wiki_summary=wiki,
                    confidence=0.7,
                )

        if sem_score < 0.42:
            # Unknown real-world products should not silently fall into a generic template,
            # and imaginary products must not be modelled at all. Ask for material/process
            # detail instead of guessing (or fabricating) an inventory.
            return GroundingDecision(
                kind="clarify",
                reply=(
                    f"I don't have a verified sector match or engineering recipe for '{intent.product_name or clean}', "
                    "so I won't fabricate a generic inventory. If this is a real product, tell me its main raw materials "
                    "and manufacturing steps (for example: '1 kg extruded seaweed bioplastic film made from seaweed "
                    "pulp, drying and packaging'), or pick a known example below."
                ),
                clarify_options=[
                    "1 m2 solar PV panel",
                    "1 kg CEM I cement",
                    "1 item cotton shirt",
                    "1 kg roasted coffee",
                ],
                semantic_hits=sem_hits,
                confidence=sem_score,
            )

    return GroundingDecision(
        kind="lca_build",
        semantic_hits=sem_hits,
        confidence=max(sem_score, 0.75 if (intent.playbook_id or intent.bom_id or db_hits_count > 0) else 0.6),
    )
