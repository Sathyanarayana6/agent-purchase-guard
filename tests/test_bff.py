"""BFF tests: the guard runs in-process (TestClient), the agent is replaced with a fake."""

import json

import pytest
from fastapi.testclient import TestClient

from tests.test_guard_api import guard, purchase  # noqa: F401  (fixture + helper)

CARD = {"X-Persona": "c-100"}
ANALYST = {"X-Persona": "analyst"}


@pytest.fixture()
def bff(guard, monkeypatch):  # noqa: F811
    import bff.app as module

    guard_client = TestClient(guard.app)
    monkeypatch.setattr(module, "guard", guard_client)
    return TestClient(module.app), guard_client


def test_persona_required_and_scoped(bff):
    client, _ = bff
    assert client.get("/api/cardholder/c-100/home").status_code == 401
    assert client.get("/api/cardholder/c-100/home", headers={"X-Persona": "c-200"}).status_code == 403
    assert client.get("/api/ops/overview", headers=CARD).status_code == 403
    assert client.get("/api/cardholder/c-100/home", headers=CARD).status_code == 200


def test_personas(bff):
    client, _ = bff
    roles = [p["role"] for p in client.get("/api/personas").json()]
    assert roles.count("cardholder") == 3 and roles[-1] == "analyst"


def test_home_shows_pending_approval_and_approve(bff):
    client, g = bff
    step_up = g.post("/authorize", json=purchase(amount=200.0)).json()
    home = client.get("/api/cardholder/c-100/home", headers=CARD).json()
    assert [p["id"] for p in home["pending_approvals"]] == [step_up["decision_id"]]
    row = client.post(f"/api/cardholder/c-100/approvals/{step_up['decision_id']}", json={"approve": True}, headers=CARD).json()
    assert row["cardholder_response"] == "CONFIRMED"
    assert client.get("/api/cardholder/c-100/home", headers=CARD).json()["pending_approvals"] == []


def test_cannot_approve_someone_elses_purchase(bff):
    client, g = bff
    other = g.post("/authorize", json=purchase(cardholder_id="c-200", category="travel", amount=1600.0)).json()
    r = client.post(f"/api/cardholder/c-100/approvals/{other['decision_id']}", json={"approve": True}, headers=CARD)
    assert r.status_code == 403


def test_rules_and_kill_switch(bff):
    client, g = bff
    rules = {"max_per_purchase": 90, "max_per_day": 400, "confirm_above": 60, "allowed_categories": ["dining", "grocery"]}
    assert client.put("/api/cardholder/c-100/rules", json=rules, headers=CARD).json()["rules"]["max_per_day"] == 400
    bad = client.put("/api/cardholder/c-100/rules", json={**rules, "max_per_purchase": 900}, headers=CARD)
    assert bad.status_code == 422 and "daily" in bad.json()["detail"]
    view = client.post("/api/cardholder/c-100/agents/shopping-agent-v1", json={"paused": True}, headers=CARD).json()
    assert view["agents"][0]["pause"]["scope"] == "c-100"
    assert g.post("/authorize", json=purchase()).json()["reasons"] == ["agent paused by the cardholder"]


def test_activity_pagination(bff):
    client, g = bff
    for _ in range(3):
        g.post("/authorize", json=purchase(amount=10.0))
    page = client.get("/api/cardholder/c-100/activity", params={"limit": 2}, headers=CARD).json()
    assert len(page["items"]) == 2 and page["next_before_id"]
    rest = client.get("/api/cardholder/c-100/activity", params={"limit": 2, "before_id": page["next_before_id"]}, headers=CARD).json()
    assert len(rest["items"]) == 1 and rest["next_before_id"] is None


def test_ops_overview_queue_and_block(bff):
    client, g = bff
    g.post("/authorize", json=purchase())
    g.post("/authorize", json=purchase(amount=200.0))  # waiting on cardholder
    gift = g.post("/authorize", json=purchase(category="gift_cards", merchant_id="m-giftzone", merchant_name="GiftZone Deals")).json()
    overview = client.get("/api/ops/overview", headers=ANALYST).json()
    assert overview["counts"] == {"APPROVE": 1, "STEP_UP": 1, "DECLINE": 1}
    assert overview["top_decline_reasons"][0]["count"] == 1

    q = client.get("/api/ops/queue", headers=ANALYST).json()
    assert len(q["waiting_on_cardholder"]) == 1
    assert [d["id"] for d in q["suspicious_declines"]] == [gift["decision_id"]]

    client.post(f"/api/ops/decisions/{gift['decision_id']}/review", json={"note": "injection"}, headers=ANALYST)
    assert client.get("/api/ops/queue", headers=ANALYST).json()["suspicious_declines"] == []

    client.post("/api/ops/merchants/m-pasta/block", json={"merchant_name": "Pasta Place"}, headers=ANALYST)
    assert g.post("/authorize", json=purchase()).json()["outcome"] == "DECLINE"
    detail = client.get(f"/api/ops/decisions/{gift['decision_id']}", headers=ANALYST).json()
    assert detail["merchant_blocked"] is False and len(detail["cardholder_history"]) == 2


def test_ops_agents_global_pause(bff):
    client, g = bff
    agents = client.post("/api/ops/agents/shopping-agent-v1", json={"paused": True}, headers=ANALYST).json()
    assert agents[0]["pauses"][0]["scope"] == "*"
    assert g.post("/authorize", json=purchase()).json()["reasons"] == ["agent paused by the risk team"]


def test_guard_errors_pass_through(bff):
    client, _ = bff
    assert client.get("/api/ops/decisions/999", headers=ANALYST).status_code == 404


def test_agent_chat_streams_steps(bff, monkeypatch):
    client, _ = bff
    import agents.shopping_agent as agent_module

    async def fake_run_agent(cardholder_id, request, history, on_event):
        on_event({"type": "tool_call", "name": "get_budget", "input": {"cardholder_id": cardholder_id}})
        on_event({"type": "decision", "purchase": {"outcome": "APPROVE", "amount": 72.0}})
        on_event({"type": "text", "text": "Booked."})
        return {"final_text": "Booked.", "purchases": [{"outcome": "APPROVE"}], "steps": 2, "history": history}

    monkeypatch.setattr(agent_module, "run_agent", fake_run_agent)
    body = {"message": "dinner for 2", "history": [{"role": "user", "text": "hi"}, {"role": "assistant", "text": "hello"}]}
    with client.stream("POST", "/api/cardholder/c-100/agent/chat", json=body, headers=CARD) as r:
        text = "".join(r.iter_text())
    events = [
        (block.split("\n")[0].removeprefix("event: "), json.loads(block.split("\n")[1].removeprefix("data: ")))
        for block in text.strip().split("\n\n") if block.startswith("event:")
    ]
    kinds = [e[0] for e in events]
    assert kinds == ["step", "step", "step", "done"]
    assert events[1][1]["purchase"]["outcome"] == "APPROVE"
    assert events[-1][1]["final_text"] == "Booked."
