"""Guard API: decides whether an AI agent's purchase is approved, needs confirmation, or is declined.

Run: uvicorn guard.app:app --port 8001
"""

import json
import logging
import os
import time
import uuid
from datetime import datetime

import httpx
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from pydantic import BaseModel

from guard.audit import AuditStore
from guard.decision import MlResult, decide
from guard.models import Decision, Outcome, PurchaseRequest
from guard.policy import load_policy
from guard.rules import check_rules, verify_agent

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("guard")

policy = load_policy()
audit = AuditStore(os.getenv("GUARD_DB", "guard.sqlite"))
SCORER_URL = os.getenv("SCORER_URL", "http://127.0.0.1:8000")
scorer_http = httpx.Client(base_url=SCORER_URL, timeout=policy.decision.scorer_timeout_ms / 1000)

app = FastAPI(title="Agent Purchase Guard")


@app.middleware("http")
async def trace_id(request: Request, call_next):
    tid = request.headers.get("x-trace-id", uuid.uuid4().hex[:16])
    request.state.trace_id = tid
    response = await call_next(request)
    response.headers["x-trace-id"] = tid
    return response


def score(req: PurchaseRequest) -> MlResult | None:
    """Call the ML scorer. Any failure or timeout returns None (rules-only fallback)."""
    cardholder = policy.cardholders[req.cardholder_id]
    payload = {
        "amount": req.amount,
        "amount_ratio": req.amount / cardholder.usual_amount,
        "category": req.category,
        "hour": req.hour if req.hour is not None else int(os.getenv("GUARD_FIXED_HOUR", datetime.now().hour)),
        "is_new_merchant": audit.is_new_merchant(req.cardholder_id, req.merchant_id),
        "txn_last_hour": audit.purchases_last_hour(req.cardholder_id),
        "is_agent": True,
        "is_foreign": req.country != cardholder.home_country,
    }
    try:
        r = scorer_http.post("/score", json=payload)
        r.raise_for_status()
        body = r.json()
        return MlResult(body["score"], [x["text"] for x in body["reasons"]], body["model_version"])
    except (httpx.HTTPError, KeyError, ValueError) as e:
        log.warning(json.dumps({"event": "scorer_unavailable", "error": type(e).__name__}))
        return None


@app.post("/authorize", response_model=Decision)
def authorize(req: PurchaseRequest, request: Request, background: BackgroundTasks) -> Decision:
    existing = audit.find(req.request_id)
    if existing:  # idempotent: an agent retrying the same purchase gets the same answer
        if verify_agent(policy, req):
            raise HTTPException(401, "retry is not signed by the registered agent")
        stored = audit.get_row(existing.decision_id)
        same = (stored["cardholder_id"], stored["merchant_id"], stored["amount"]) == (req.cardholder_id, req.merchant_id, req.amount)
        if not same:
            raise HTTPException(409, "request_id was already used for a different purchase")
        return existing

    start = time.perf_counter()
    rules = check_rules(policy, req, audit.spent_today(req.cardholder_id))
    ml = None if rules.declines else score(req)  # no need to score what rules already declined
    outcome, reasons = decide(rules, ml, req.amount, policy.decision)

    decision = Decision(
        request_id=req.request_id,
        outcome=outcome,
        reasons=reasons,
        risk_score=ml.score if ml else None,
        model_version=ml.model_version if ml else None,
        ml_available=ml is not None or bool(rules.declines),
        latency_ms=round((time.perf_counter() - start) * 1000, 2),
    )
    decision.decision_id = audit.save(req, decision)
    log.info(json.dumps({
        "event": "decision", "trace_id": request.state.trace_id, "request_id": req.request_id,
        "outcome": outcome.value, "score": decision.risk_score, "latency_ms": decision.latency_ms,
    }))

    if outcome != Outcome.APPROVE and os.getenv("GUARD_INVESTIGATOR", "1") == "1":
        background.add_task(run_investigator, decision.decision_id)
    return decision


def run_investigator(decision_id: int) -> None:
    """Runs after the response is sent, so the LLM never adds latency to the authorization."""
    try:
        from agents.investigator import investigate

        row = audit.get_row(decision_id)
        history = audit.recent(limit=20, cardholder_id=row["cardholder_id"])
        audit.set_explanation(decision_id, investigate(row, history, policy))
    except Exception as e:  # the investigator is best-effort; the decision already stands
        log.warning(json.dumps({"event": "investigator_failed", "decision_id": decision_id, "error": str(e)}))


class CardholderResponse(BaseModel):
    confirmed: bool


@app.post("/decisions/{decision_id}/respond")
def respond(decision_id: int, body: CardholderResponse) -> dict:
    row = audit.get_row(decision_id)
    if not row:
        raise HTTPException(404, "decision not found")
    if row["outcome"] != Outcome.STEP_UP.value:
        raise HTTPException(409, "only STEP_UP decisions need a cardholder response")
    audit.set_cardholder_response(decision_id, body.confirmed)
    return audit.get_row(decision_id)


@app.get("/decisions")
def decisions(limit: int = 50, cardholder_id: str | None = None) -> list[dict]:
    return audit.recent(limit, cardholder_id)


@app.get("/decisions/{decision_id}")
def decision(decision_id: int) -> dict:
    row = audit.get_row(decision_id)
    if not row:
        raise HTTPException(404, "decision not found")
    return row


@app.post("/admin/reset")
def reset() -> dict:
    """Clear all decisions. Only for test and eval environments (GUARD_ALLOW_RESET=1)."""
    if os.getenv("GUARD_ALLOW_RESET") != "1":
        raise HTTPException(403, "reset is disabled")
    audit.reset()
    return {"status": "reset"}


@app.get("/stats")
def stats() -> dict:
    return audit.stats()


@app.get("/health")
def health() -> dict:
    try:
        scorer = scorer_http.get("/health").json()
    except httpx.HTTPError:
        scorer = {"status": "unavailable"}
    return {"status": "ok", "customer": policy.customer, "scorer": scorer}
