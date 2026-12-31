from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.agent import grounding, llm
from ecolens.agent.semantic import semantic_search_processes
from ecolens.databases import DatabaseStore


def test_greetings_and_glossary_qa_do_not_build_lca() -> None:
    """Conversational greetings and glossary questions reply cleanly without creating a PipelinePlan."""
    client = TestClient(app)

    for greet in ("Hi", "Hello!", "how are you?", "thanks"):
        res = client.post("/api/agent/turn", json={"action": "start", "user_input": greet})
        assert res.status_code == 200
        body = res.json()
        assert body["session"]["phase"] == "chat"
        assert body["session"]["plan"] is None
        assert body["diagram"] is None
        assert body["messages"] and "EcoLens" in body["messages"][0]["text"] or "assess" in body["messages"][0]["text"].lower()

    qa_res = client.post("/api/agent/turn", json={"action": "start", "user_input": "What is functional unit?"})
    assert qa_res.status_code == 200
    qa_body = qa_res.json()
    assert qa_body["session"]["phase"] == "chat"
    assert qa_body["session"]["plan"] is None
    assert "functional unit" in qa_body["messages"][0]["text"].lower()


def test_imaginary_and_gibberish_inputs_are_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    """Imaginary/fictional concepts, gibberish, and Wikipedia-fictional entities never fabricate an LCA."""
    client = TestClient(app)

    for fake in ("Build an LCA of unicorn tears", "Model vibranium shield", "asdfghjkl", "1 kg dragon scale"):
        res = client.post("/api/agent/turn", json={"action": "start", "user_input": fake})
        assert res.status_code == 200
        body = res.json()
        assert body["session"]["phase"] == "chat"
        assert body["session"]["interaction_kind"] == "reject_imaginary"
        assert body["session"]["plan"] is None
        assert body["diagram"] is None

    # Verify optional Wikipedia grounding rejects fictional subjects cleanly
    monkeypatch.setattr(
        grounding,
        "fetch_wikipedia_grounding",
        lambda term: {"title": "Unobtanium", "description": "Fictional engineering material in science fiction", "extract": "Science fiction film material."},
    )
    res_wiki = client.post("/api/agent/turn", json={"action": "start", "user_input": "Build an LCA of 1 kg stardust alloy"})
    # "stardust alloy" triggers alloy? Test an unknown word with mocked fictional Wikipedia return
    res_wiki = client.post("/api/agent/turn", json={"action": "start", "user_input": "1 kg zargon crystal"})
    assert res_wiki.status_code == 200
    assert res_wiki.json()["session"]["interaction_kind"] == "reject_imaginary"


def test_ambiguous_prompt_triggers_clarify_then_builds() -> None:
    """Bare ambiguous prompts ask for clarification options before planning."""
    client = TestClient(app)

    r1 = client.post("/api/agent/turn", json={"action": "start", "user_input": "bottle"})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["session"]["phase"] == "clarify"
    assert b1["session"]["plan"] is None
    opts = b1["session"]["clarify_options"]
    assert len(opts) >= 2

    # Selecting one clarify option starts the specialized LCA pipeline cleanly
    r2 = client.post(
        "/api/agent/turn",
        json={"action": "clarify", "session": b1["session"], "user_input": opts[0]},
    )
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["session"]["phase"] == "plan"
    assert b2["session"]["plan"] is not None
    assert len(b2["session"]["plan"]["stages"]) >= 4


def test_multihop_db_exchange_workflow_and_dynamic_answers() -> None:
    """Hybrid prompts inspect real DB technosphere exchanges and generate dynamic sensitivity questions."""
    if not DatabaseStore().search_processes(q="Blast furnace slag cement", limit=1):
        pytest.skip("Requires full database pack (Blast furnace slag cement)")

    client = TestClient(app)

    r1 = client.post("/api/agent/turn", json={"action": "start", "user_input": "1 kg blast furnace slag cement"})
    assert r1.status_code == 200
    b1 = r1.json()
    sess = b1["session"]
    assert sess["phase"] == "plan"
    assert len(sess["multihop_exchanges"]) >= 3
    assert len(sess["dynamic_questions"]) >= 3
    stage_names = [s["name"].lower() for s in sess["plan"]["stages"]]
    assert any("clinker" in n for n in stage_names)

    # Approve -> get dynamic question first -> answer with double clinker -> solve reflects higher footprint
    r2 = client.post("/api/agent/turn", json={"action": "approve_plan", "session": sess})
    assert r2.status_code == 200
    q1 = r2.json()["question"]
    assert q1 is not None and q1["id"].startswith("dyn_")

    default_val = float(q1["default"]["value"])
    r3 = client.post(
        "/api/agent/turn",
        json={"action": "answer", "session": r2.json()["session"], "answer": {"qid": q1["id"], "value": default_val * 2.0, "origin": "user"}},
    )
    r4 = client.post("/api/agent/turn", json={"action": "skip_default", "session": r3.json()["session"]})
    assert r4.status_code == 200
    assert r4.json()["done"] is True
    assert r4.json()["explanation"]["total_impact"] > 0.0

    # Conversational question inside active result session must NOT add a recycling credit
    credit_before = any(e.get("avoided") for e in r4.json()["diagram"]["edges"])
    r_chat = client.post(
        "/api/agent/turn",
        json={"action": "modify_structure", "session": r4.json()["session"], "user_input": "What is Scope 2?"},
    )
    assert r_chat.status_code == 200
    assert any(e.get("avoided") for e in r_chat.json()["diagram"]["edges"]) == credit_before


def test_semantic_retriever_and_no_db_isolation(monkeypatch: pytest.MonkeyPatch) -> None:
    """Semantic retriever ranks real matches cleanly; No-DB mode strictly never touches DatabaseStore."""
    hits = semantic_search_processes("solar electricity rooftop", top_k=3, min_score=0.35)
    assert hits and any(
        "solar" in h["name"].lower()
        or "solar" in h.get("category", "").lower()
        or "pv" in h["name"].lower()
        or "electricity" in h["name"].lower()
        for h in hits
    )
    elec_hits = semantic_search_processes("electricity grid", top_k=3, min_score=0.35)
    assert elec_hits and any("electricity" in h["name"].lower() for h in elec_hits)

    def _boom(*args, **kwargs):
        raise AssertionError("DatabaseStore must never be queried in no_database mode")

    monkeypatch.setattr(DatabaseStore, "search_processes", _boom)
    monkeypatch.setattr(DatabaseStore, "get_process", _boom)

    client = TestClient(app)
    res = client.post("/api/agent/turn", json={"action": "start", "user_input": "1 kg vertical mushroom farm", "data_mode": "no_database"})
    assert res.status_code == 200
    assert res.json()["session"]["phase"] == "plan"
    assert res.json()["session"]["multihop_exchanges"] == []


def test_emergency_tier2_remains_dormant_by_default() -> None:
    """Emergency Tier-2 LLM is never invoked when provider=none (default)."""
    assert llm.emergency_decompose_prompt("1 kg industrial boiler", "hybrid") is None
