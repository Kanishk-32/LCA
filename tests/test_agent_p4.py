from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from api.index import app
from ecolens.data_io import get_template
from ecolens.databases import DatabaseStore


def test_agent_status_and_suggest_endpoints(monkeypatch) -> None:
    """Status returns 8 archetypes/2+ playbooks; suggest respects no_database cleanly."""
    client = TestClient(app)

    status_res = client.get("/api/agent/status")
    assert status_res.status_code == 200
    status = status_res.json()
    assert status["llm"] == "none"
    assert len(status["archetypes"]) == 8
    assert {p["id"] for p in status["playbooks"]} >= {"combustion_polyethylene", "gold_mining"}

    # Ensure no_database never touches DatabaseStore
    def _boom(*args, **kwargs):
        raise AssertionError("DatabaseStore must never be called when no_database is set")

    monkeypatch.setattr(DatabaseStore, "search_processes", _boom)

    sug_res = client.post(
        "/api/agent/suggest",
        json={"prompt": "Build an LCA of kelp bioplastic packaging — don't use the database", "data_mode": "hybrid"},
    )
    assert sug_res.status_code == 200
    sug = sug_res.json()
    assert sug["detected_data_mode"] == "no_database"
    assert sug["db_matches"] == []
    assert len(sug["plan_preview"]["stages"]) >= 4


def test_agent_turn_end_to_end_novel_no_database_lifecycle(monkeypatch) -> None:
    """Full multi-turn flow from start -> edit_plan -> questions -> result -> modify_structure -> clone works without DB."""
    def _boom(*args, **kwargs):
        raise AssertionError("DatabaseStore must never be called in no_database mode")

    monkeypatch.setattr(DatabaseStore, "search_processes", _boom)
    monkeypatch.setattr(DatabaseStore, "get_process", _boom)

    client = TestClient(app)

    # 1. Start session
    r1 = client.post(
        "/api/agent/turn",
        json={"action": "start", "user_input": "Build an LCA of vertical mushroom farm — don't use the database"},
    )
    assert r1.status_code == 200
    body = r1.json()
    sess = body["session"]
    assert sess["data_mode"] == "no_database"
    assert sess["phase"] == "plan"
    assert len(sess["plan"]["stages"]) >= 5

    # 2. Edit pipeline plan (add a stage)
    r2 = client.post(
        "/api/agent/turn",
        json={
            "action": "edit_plan",
            "session": sess,
            "plan_edit": {
                "operation": "add_stage",
                "stage": {
                    "id": "substrate_sterilization",
                    "name": "Substrate Pasteurization",
                    "node_type": "process",
                    "stage": "gate",
                    "ghg_scope": "scope_1",
                },
            },
        },
    )
    assert r2.status_code == 200
    sess = r2.json()["session"]
    assert any(s["id"] == "substrate_sterilization" for s in sess["plan"]["stages"])

    # 3. Approve plan -> enters questions
    r3 = client.post("/api/agent/turn", json={"action": "approve_plan", "session": sess})
    assert r3.status_code == 200
    b3 = r3.json()
    sess = b3["session"]
    assert b3["question"] is not None

    # 4. Answer first question with "__unsure__" (logged assumption), then skip remaining with defaults
    q1 = b3["question"]
    r4 = client.post(
        "/api/agent/turn",
        json={
            "action": "answer",
            "session": sess,
            "answer": {"qid": q1["id"], "value": "__unsure__", "origin": "unsure"},
        },
    )
    assert r4.status_code == 200
    b4 = r4.json()
    sess = b4["session"]

    # Complete remaining questions (if any) via skip_default with no answer to build with defaults
    if not b4["done"]:
        r5 = client.post("/api/agent/turn", json={"action": "skip_default", "session": sess})
        assert r5.status_code == 200
        b_done = r5.json()
    else:
        b_done = b4

    assert b_done["done"] is True
    sess = b_done["session"]
    assert b_done["diagram"] is not None
    assert b_done["qa"]["valid"] is True
    assert b_done["qa"]["grade"] in {"B", "C"}
    assert any(g["id"] == "G-XCHECK" and g["status"] == "na" for g in b_done["qa"]["gates"])
    assert b_done["explanation"]["total_impact"] > 0.0
    assert any(n["id"] == "substrate_sterilization" for n in b_done["diagram"]["nodes"])

    # 5. Modify live structure conversationally ("Add a recycling credit")
    r6 = client.post(
        "/api/agent/turn",
        json={"action": "modify_structure", "session": sess, "user_input": "Add a recycling credit"},
    )
    assert r6.status_code == 200
    b6 = r6.json()
    sess = b6["session"]
    assert any(e.get("avoided") is True for e in b6["diagram"]["edges"])
    assert b6["qa"]["valid"] is True

    # 6. Manual canvas recheck & clone_scenario
    r7 = client.post(
        "/api/agent/turn",
        json={"action": "recheck_user_diagram", "session": sess, "diagram": b6["diagram"]},
    )
    assert r7.status_code == 200
    assert r7.json()["qa"]["valid"] is True

    r8 = client.post(
        "/api/agent/turn",
        json={"action": "clone_scenario", "session": r7.json()["session"], "user_input": "Mushroom + Credit"},
    )
    assert r8.status_code == 200
    assert len(r8.json()["session"]["scenarios"]) == 1


def test_agent_turn_gold_mining_fast_path_and_standalone_explain() -> None:
    """Gold mining reaches sanity-passing Grade B/C result via approve_plan -> skip_default; /explain works on templates."""
    client = TestClient(app)

    r_start = client.post("/api/agent/turn", json={"action": "start", "user_input": "Model LCA of gold mining"})
    assert r_start.status_code == 200
    sess = r_start.json()["session"]
    assert sess["playbook_id"] == "gold_mining"

    r_app = client.post("/api/agent/turn", json={"action": "approve_plan", "session": sess})
    assert r_app.status_code == 200
    sess = r_app.json()["session"]

    r_build = client.post("/api/agent/turn", json={"action": "skip_default", "session": sess})
    assert r_build.status_code == 200
    res = r_build.json()
    assert res["done"] is True
    assert 3000.0 <= res["explanation"]["impact_per_unit"] <= 60000.0

    # Standalone /api/agent/explain on an existing worked template (bakery)
    bakery = get_template("bakery").diagram.model_dump(by_alias=True)
    r_exp = client.post("/api/agent/explain", json={"diagram": bakery})
    assert r_exp.status_code == 200
    exp_body = r_exp.json()
    assert exp_body["qa"]["valid"] is True
    assert exp_body["explanation"]["total_impact"] > 0.0
    assert len(exp_body["explanation"]["hotspots"]) >= 1
