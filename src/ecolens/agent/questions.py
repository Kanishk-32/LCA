from __future__ import annotations

from typing import Any, Optional

from ecolens.agent.intent import GRID_REGION_HINT_RE
from ecolens.agent.schemas import (
    AgentSession,
    Answer,
    ArchetypeSpec,
    PlaybookSpec,
    Question,
)

MAX_REQUIRED_QUESTIONS = 8

_EXPLICIT_SCOPE_HINTS = (
    "cradle-to-grave",
    "cradle to grave",
    "cradle-to-gate",
    "cradle to gate",
    "gate-to-gate",
    "gate to gate",
    "cradle-to-cradle",
    "cradle to cradle",
    "end of life",
    "end-of-life",
    "recycling",
    "circular",
    "disposal",
    "incineration",
    "combustion",
    "soil application",
    "field application",
    "from cradle",
)


def _question_already_satisfied_by_prompt(q: Question, session: AgentSession) -> bool:
    low = (session.prompt or "").lower()
    if q.id == "grid_region":
        # Share the exact matcher used by intent extraction so question-skipping cannot drift.
        return session.boundary.region != "global_average" and bool(GRID_REGION_HINT_RE.search(low))
    if q.id == "boundary_scope":
        return any(k in low for k in _EXPLICIT_SCOPE_HINTS)
    return False


def _is_visible(q: Question, effective_answers: dict[str, Any]) -> bool:
    if not q.visible_if:
        return True
    for dep_qid, allowed in q.visible_if.items():
        val = effective_answers.get(dep_qid)
        if val is None:
            return False
        if str(val) not in [str(x) for x in allowed]:
            return False
    return True


def _effective_answer_map(
    questions: list[Question],
    answers: list[Answer],
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for q in questions:
        if q.default is not None:
            out[q.id] = q.default.value
    for ans in answers:
        out[ans.qid] = ans.value
    return out


def build_question_queue(
    session: AgentSession,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec] = None,
) -> list[Question]:
    """Return materiality-ranked questions (<= 8 required), preferring dynamic multi-hop questions when present."""
    if playbook is not None:
        raw_questions = list(playbook.questions)
    elif session.dynamic_questions:
        raw_questions = list(session.dynamic_questions)
    else:
        raw_questions = list(archetype.questions)
    eff = _effective_answer_map(raw_questions, session.answers)

    filtered: list[Question] = []
    for q in raw_questions:
        if _question_already_satisfied_by_prompt(q, session):
            continue
        if not _is_visible(q, eff):
            continue
        filtered.append(q)

    ranked = sorted(filtered, key=lambda q: (0 if q.required else 1, q.impact_rank, q.id))
    return ranked[:MAX_REQUIRED_QUESTIONS]


def next_pending_question(
    session: AgentSession,
    archetype: ArchetypeSpec,
    playbook: Optional[PlaybookSpec] = None,
) -> Optional[Question]:
    """Return the next unanswered question from the ranked queue, or None when complete."""
    answered_ids = {a.qid for a in session.answers}
    for q in build_question_queue(session, archetype, playbook):
        if q.id not in answered_ids:
            return q
    return None


def check_soft_range(question: Question, value: Any) -> Optional[str]:
    """Return a gentle non-blocking warning if a numeric answer lies outside soft range."""
    if question.valid_range is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    vr = question.valid_range
    if vr.min is not None and num < vr.min:
        return (
            f"Note: {num:g} is below the typical range ({vr.min:g}–{vr.max if vr.max is not None else '∞'}). "
            "Proceeding with your value."
        )
    if vr.max is not None and num > vr.max:
        return (
            f"Note: {num:g} is above the typical range ({vr.min if vr.min is not None else '0'}–{vr.max:g}). "
            "Proceeding with your value."
        )
    return None
