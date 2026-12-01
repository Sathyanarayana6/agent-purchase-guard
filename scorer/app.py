"""ML fraud scorer: loads models:/fraud-scorer@production from MLflow and scores purchases.

Run: uvicorn scorer.app:app --port 8000
"""

import logging
import os
import time
from contextlib import asynccontextmanager

import mlflow.sklearn
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ml.explain import score_with_reasons
from ml.features import BASELINE, CATEGORY_INDEX
from ml.registry import MODEL_NAME, PRODUCTION_ALIAS, setup

log = logging.getLogger("scorer")
state: dict = {}


class Transaction(BaseModel):
    amount: float = Field(gt=0)
    amount_ratio: float = Field(gt=0, description="amount / cardholder's usual purchase")
    category: str
    hour: int = Field(ge=0, le=23)
    is_new_merchant: bool
    txn_last_hour: int = Field(ge=0)
    is_agent: bool
    is_foreign: bool


class Reason(BaseModel):
    feature: str
    effect: float
    text: str


class ScoreResponse(BaseModel):
    score: float
    reasons: list[Reason]
    model_version: str
    latency_ms: float


def load_model() -> None:
    client = setup()
    version = client.get_model_version_by_alias(MODEL_NAME, PRODUCTION_ALIAS).version
    model = mlflow.sklearn.load_model(f"models:/{MODEL_NAME}@{PRODUCTION_ALIAS}")
    # Warm-up: the first prediction is slow (lazy imports, caches). Without this, the first real
    # purchase after a restart misses the guard's 300 ms timeout and falls back to rules only.
    score_with_reasons(model, {**BASELINE, "amount": 50.0, "is_agent": 1, "is_new_merchant": 1})
    state["model"] = model
    state["version"] = str(version)
    log.info("loaded %s version %s", MODEL_NAME, version)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if os.getenv("SCORER_SKIP_LOAD") != "1":
        load_model()
    yield


app = FastAPI(title="Fraud Scorer", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    if "model" not in state:
        raise HTTPException(503, "model not loaded")
    return {"status": "ok", "model": MODEL_NAME, "version": state["version"]}


@app.post("/score", response_model=ScoreResponse)
def score(txn: Transaction) -> ScoreResponse:
    if "model" not in state:
        raise HTTPException(503, "model not loaded")
    if txn.category not in CATEGORY_INDEX:
        raise HTTPException(422, f"unknown category '{txn.category}'")

    start = time.perf_counter()
    features = {**txn.model_dump(), "category": CATEGORY_INDEX[txn.category]}
    features = {k: int(v) if isinstance(v, bool) else v for k, v in features.items()}
    value, reasons = score_with_reasons(state["model"], features)
    return ScoreResponse(
        score=round(value, 4),
        reasons=reasons,
        model_version=state["version"],
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
    )


@app.post("/reload")
def reload() -> dict:
    """Pick up a newly promoted model without restarting."""
    load_model()
    return {"version": state["version"]}
