"""Guard API tests. The ML scorer is replaced with a stub, so no model or network is needed."""

import importlib
import uuid

import pytest
from fastapi.testclient import TestClient

from guard.decision import MlResult
from guard.models import PurchaseRequest, sign
from guard.policy import DEV_SECRET


@pytest.fixture()
def guard(tmp_path, monkeypatch):
    monkeypatch.setenv("GUARD_DB", str(tmp_path / "guard.sqlite"))
    monkeypatch.setenv("GUARD_INVESTIGATOR", "0")
    monkeypatch.setenv("AGENT_SECRET_SHOPPING_AGENT_V1", DEV_SECRET)
    import guard.app as module

    module = importlib.reload(module)
    module.score = lambda req: MlResult(0.03, [], "test")  # low-risk unless a test overrides it
    return module


def purchase(**overrides) -> dict:
    body = {
        "request_id": uuid.uuid4().hex,
        "agent_id": "shopping-agent-v1",
        "cardholder_id": "c-100",
        "merchant_id": "m-pasta",
        "merchant_name": "Pasta Place",
        "category": "dining",
        "amount": 45.0,
        "hour": 19,
    }
    body.update(overrides)
    secret = body.pop("_secret", DEV_SECRET)
    body["signature"] = sign(PurchaseRequest(**body), secret)
    return body


def test_normal_purchase_approved(guard):
    r = TestClient(guard.app).post("/authorize", json=purchase())
    assert r.status_code == 200
    assert r.json()["outcome"] == "APPROVE"
    assert "x-trace-id" in r.headers


def test_bad_signature_declined(guard):
    r = TestClient(guard.app).post("/authorize", json=purchase(_secret="wrong"))
    assert r.json()["outcome"] == "DECLINE"
    assert "signature" in r.json()["reasons"][0]


def test_unregistered_agent_declined(guard):
    r = TestClient(guard.app).post("/authorize", json=purchase(agent_id="rogue-agent"))
    assert r.json()["outcome"] == "DECLINE"


def test_disallowed_category_declined(guard):
    r = TestClient(guard.app).post("/authorize", json=purchase(category="gift_cards"))
    assert r.json()["outcome"] == "DECLINE"


def test_over_confirm_threshold_steps_up(guard):
    r = TestClient(guard.app).post("/authorize", json=purchase(amount=200.0))
    assert r.json()["outcome"] == "STEP_UP"


def test_daily_limit(guard):
    client = TestClient(guard.app)
    for _ in range(4):
        assert client.post("/authorize", json=purchase(amount=120.0)).json()["outcome"] == "APPROVE"
    r = client.post("/authorize", json=purchase(amount=120.0))  # 480 spent + 120 > 500
    assert r.json()["outcome"] == "DECLINE"
    assert "daily" in r.json()["reasons"][0]


def test_retry_is_idempotent(guard):
    client = TestClient(guard.app)
    body = purchase()
    first = client.post("/authorize", json=body).json()
    second = client.post("/authorize", json=body).json()
    assert first["decision_id"] == second["decision_id"]
    assert client.get("/stats").json()["total"] == 1


def test_scorer_down_falls_back_to_rules(guard):
    guard.score = lambda req: None
    client = TestClient(guard.app)
    assert client.post("/authorize", json=purchase(amount=40.0)).json()["outcome"] == "APPROVE"
    r = client.post("/authorize", json=purchase(amount=120.0)).json()
    assert r["outcome"] == "STEP_UP"
    assert r["ml_available"] is False


def test_high_risk_declined(guard):
    guard.score = lambda req: MlResult(0.81, ["first purchase at this merchant"], "test")
    r = TestClient(guard.app).post("/authorize", json=purchase()).json()
    assert r["outcome"] == "DECLINE"


def test_cardholder_confirms_step_up(guard):
    client = TestClient(guard.app)
    d = client.post("/authorize", json=purchase(amount=200.0)).json()
    row = client.post(f"/decisions/{d['decision_id']}/respond", json={"confirmed": True}).json()
    assert row["cardholder_response"] == "CONFIRMED"


def test_retry_with_different_purchase_rejected(guard):
    client = TestClient(guard.app)
    body = purchase()
    client.post("/authorize", json=body)
    changed = purchase(request_id=body["request_id"], amount=240.0)
    assert client.post("/authorize", json=changed).status_code == 409


def test_unsigned_retry_rejected(guard):
    client = TestClient(guard.app)
    body = purchase()
    client.post("/authorize", json=body)
    assert client.post("/authorize", json={**body, "signature": "0" * 64}).status_code == 401


def test_blank_secret_in_env_uses_dev_secret(guard, monkeypatch):
    monkeypatch.setenv("AGENT_SECRET_SHOPPING_AGENT_V1", "")
    from guard.policy import load_policy

    assert load_policy().agents["shopping-agent-v1"].secret == DEV_SECRET
