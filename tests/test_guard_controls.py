"""Cardholder rule edits, agent pause (kill switch), merchant blocklist, filters, review."""

from fastapi.testclient import TestClient

from tests.test_guard_api import guard, purchase  # noqa: F401  (fixture + helper)


def test_rule_override_applies_to_next_purchase(guard):  # noqa: F811
    client = TestClient(guard.app)
    assert client.post("/authorize", json=purchase(amount=120.0)).json()["outcome"] == "APPROVE"
    rules = {"max_per_purchase": 100, "max_per_day": 500, "confirm_above": 80, "allowed_categories": ["dining"]}
    view = client.put("/cardholders/c-100/rules", json=rules).json()
    assert view["rules"]["max_per_purchase"] == 100
    r = client.post("/authorize", json=purchase(amount=120.0)).json()
    assert r["outcome"] == "DECLINE"
    assert "per-purchase limit of $100.00" in r["reasons"][0]


def test_rule_override_validation(guard):  # noqa: F811
    client = TestClient(guard.app)
    bad_category = {"max_per_purchase": 100, "max_per_day": 500, "confirm_above": 80, "allowed_categories": ["yachts"]}
    assert client.put("/cardholders/c-100/rules", json=bad_category).status_code == 422
    per_over_day = {"max_per_purchase": 900, "max_per_day": 500, "confirm_above": 80, "allowed_categories": ["dining"]}
    assert client.put("/cardholders/c-100/rules", json=per_over_day).status_code == 422
    assert client.put("/cardholders/nobody/rules", json={**per_over_day, "max_per_purchase": 1}).status_code == 404


def test_cardholder_kill_switch(guard):  # noqa: F811
    client = TestClient(guard.app)
    client.post("/agents/shopping-agent-v1/pause", json={"scope": "c-100", "reason": "on holiday"})
    r = client.post("/authorize", json=purchase()).json()
    assert r["outcome"] == "DECLINE" and r["reasons"] == ["agent paused by the cardholder"]
    # other cardholders are not affected
    other = purchase(cardholder_id="c-300", category="grocery", merchant_id="m-greens", amount=20.0)
    assert client.post("/authorize", json=other).json()["outcome"] == "APPROVE"
    client.post("/agents/shopping-agent-v1/resume", json={"scope": "c-100"})
    assert client.post("/authorize", json=purchase()).json()["outcome"] == "APPROVE"


def test_risk_team_pause_applies_to_everyone(guard):  # noqa: F811
    client = TestClient(guard.app)
    client.post("/agents/shopping-agent-v1/pause", json={"scope": "*", "reason": "incident"})
    r = client.post("/authorize", json=purchase()).json()
    assert r["reasons"] == ["agent paused by the risk team"]
    assert client.get("/agents").json()[0]["pauses"][0]["scope"] == "*"


def test_blocked_merchant_declined(guard):  # noqa: F811
    client = TestClient(guard.app)
    client.post("/merchants/m-pasta/block", json={"merchant_name": "Pasta Place", "reason": "prompt injection"})
    r = client.post("/authorize", json=purchase()).json()
    assert r["outcome"] == "DECLINE" and "prompt injection" in r["reasons"][0]
    assert client.get("/merchants/blocked").json()[0]["merchant_id"] == "m-pasta"
    client.delete("/merchants/m-pasta/block")
    assert client.post("/authorize", json=purchase()).json()["outcome"] == "APPROVE"


def test_decision_filters_and_since_id(guard):  # noqa: F811
    client = TestClient(guard.app)
    first = client.post("/authorize", json=purchase()).json()
    client.post("/authorize", json=purchase(category="gift_cards", merchant_name="GiftZone Deals"))
    assert [d["outcome"] for d in client.get("/decisions", params={"outcome": "DECLINE"}).json()] == ["DECLINE"]
    assert len(client.get("/decisions", params={"q": "GiftZone"}).json()) == 1
    newer = client.get("/decisions", params={"since_id": first["decision_id"]}).json()
    assert [d["merchant_name"] for d in newer] == ["GiftZone Deals"]
    assert client.get("/decisions", params={"outcome": "MAYBE"}).status_code == 422


def test_review_and_timeseries(guard):  # noqa: F811
    client = TestClient(guard.app)
    d = client.post("/authorize", json=purchase(category="gift_cards")).json()
    row = client.post(f"/decisions/{d['decision_id']}/review", json={"note": "confirmed injection"}).json()
    assert row["review_note"] == "confirmed injection" and row["reviewed_at"]
    buckets = client.get("/stats/timeseries", params={"minutes": 30, "bucket_minutes": 5}).json()
    assert len(buckets) == 6 and sum(b["DECLINE"] for b in buckets) == 1


def test_cardholder_view(guard):  # noqa: F811
    client = TestClient(guard.app)
    client.post("/authorize", json=purchase(amount=45.0))
    view = client.get("/cardholders/c-100").json()
    assert view["spent_today"] == 45.0
    assert view["agents"][0]["id"] == "shopping-agent-v1" and view["agents"][0]["pause"] is None
    assert len(client.get("/cardholders").json()) == 3
