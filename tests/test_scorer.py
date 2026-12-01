"""Scorer tests with a tiny model trained in-memory, so they run without MLflow or data files."""

import pytest
from fastapi.testclient import TestClient
from sklearn.ensemble import HistGradientBoostingClassifier

from ml.features import CATEGORICAL_MASK, FEATURES
from ml.generate_data import generate
from scorer import app as scorer_app

NORMAL = {
    "amount": 55.0,
    "amount_ratio": 1.0,
    "category": "grocery",
    "hour": 14,
    "is_new_merchant": False,
    "txn_last_hour": 0,
    "is_agent": False,
    "is_foreign": False,
}
RISKY = {
    "amount": 1900.0,
    "amount_ratio": 9.0,
    "category": "gift_cards",
    "hour": 3,
    "is_new_merchant": True,
    "txn_last_hour": 4,
    "is_agent": True,
    "is_foreign": True,
}


@pytest.fixture(scope="module")
def client(monkeypatch_module):
    df = generate(30_000, seed=1)
    model = HistGradientBoostingClassifier(categorical_features=CATEGORICAL_MASK, random_state=0)
    model.fit(df[FEATURES], df["is_fraud"])
    monkeypatch_module.setenv("SCORER_SKIP_LOAD", "1")
    scorer_app.state.update(model=model, version="test")
    with TestClient(scorer_app.app) as c:
        yield c
    scorer_app.state.clear()


@pytest.fixture(scope="module")
def monkeypatch_module():
    mp = pytest.MonkeyPatch()
    yield mp
    mp.undo()


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"


def test_risky_scores_higher_than_normal(client):
    normal = client.post("/score", json=NORMAL).json()
    risky = client.post("/score", json=RISKY).json()
    assert risky["score"] > normal["score"]
    assert risky["score"] > 0.5


def test_risky_purchase_has_reasons(client):
    reasons = client.post("/score", json=RISKY).json()["reasons"]
    assert 1 <= len(reasons) <= 3
    assert all(r["text"] for r in reasons)


def test_normal_purchase_has_no_reasons(client):
    assert client.post("/score", json=NORMAL).json()["reasons"] == []


def test_unknown_category_rejected(client):
    assert client.post("/score", json={**NORMAL, "category": "yachts"}).status_code == 422
