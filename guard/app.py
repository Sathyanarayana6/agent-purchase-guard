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
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field

from guard.audit import AuditStore
from guard.decision import MlResult, decide
from guard.models import Decision, Outcome, PurchaseRequest
from guard.policy import AgentRules, load_policy, rules_from_dict, rules_to_dict
from guard.rules import check_rules, verify_agent
from ml.features import CATEGORIES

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
    rules = check_rules(
        policy,
        req,
        audit.spent_today(req.cardholder_id),
        rules=effective_rules(req.cardholder_id),
        pause=audit.agent_pause(req.agent_id, req.cardholder_id),
        blocked_merchant=audit.merchant_block(req.merchant_id),
    )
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
def decisions(
    limit: int = Query(50, ge=1, le=500),
    cardholder_id: str | None = None,
    outcome: Outcome | None = None,
    category: str | None = None,
    agent_id: str | None = None,
    q: str | None = None,
    since_id: int | None = None,
    before_id: int | None = None,
) -> list[dict]:
    return audit.recent(
        limit, cardholder_id, outcome.value if outcome else None, category, agent_id, q, since_id, before_id
    )


class ReviewBody(BaseModel):
    note: str = Field("", max_length=500)


@app.post("/decisions/{decision_id}/review")
def review(decision_id: int, body: ReviewBody) -> dict:
    if not audit.get_row(decision_id):
        raise HTTPException(404, "decision not found")
    audit.mark_reviewed(decision_id, body.note)
    return audit.get_row(decision_id)


# ---- cardholder rules (edited in the cardholder app) ----
def effective_rules(cardholder_id: str) -> AgentRules | None:
    """YAML rules, with the cardholder's own edits on top."""
    holder = policy.cardholders.get(cardholder_id)
    if holder is None:
        return None
    override = audit.get_rule_override(cardholder_id)
    return rules_from_dict({**rules_to_dict(holder.agent_rules), **override}) if override else holder.agent_rules


def _cardholder_or_404(cardholder_id: str):
    holder = policy.cardholders.get(cardholder_id)
    if holder is None:
        raise HTTPException(404, "cardholder not found")
    return holder


def _cardholder_view(cardholder_id: str) -> dict:
    holder = _cardholder_or_404(cardholder_id)
    agents = [a for a in policy.agents.values() if cardholder_id in a.allowed_cardholders]
    return {
        "id": holder.id,
        "name": holder.name,
        "usual_amount": holder.usual_amount,
        "home_country": holder.home_country,
        "rules": rules_to_dict(effective_rules(cardholder_id)),
        "default_rules": rules_to_dict(holder.agent_rules),
        "spent_today": audit.spent_today(cardholder_id),
        "agents": [
            {"id": a.id, "name": a.name, "pause": audit.agent_pause(a.id, cardholder_id)} for a in agents
        ],
    }


@app.get("/cardholders")
def cardholders() -> list[dict]:
    return [_cardholder_view(cid) for cid in policy.cardholders]


@app.get("/cardholders/{cardholder_id}")
def cardholder(cardholder_id: str) -> dict:
    return _cardholder_view(cardholder_id)


class RulesBody(BaseModel):
    max_per_purchase: float = Field(gt=0, le=100_000)
    max_per_day: float = Field(gt=0, le=100_000)
    confirm_above: float = Field(ge=0, le=100_000)
    allowed_categories: list[str]


@app.put("/cardholders/{cardholder_id}/rules")
def update_rules(cardholder_id: str, body: RulesBody) -> dict:
    _cardholder_or_404(cardholder_id)
    unknown = set(body.allowed_categories) - set(CATEGORIES)
    if unknown:
        raise HTTPException(422, f"unknown categories: {sorted(unknown)}")
    if body.max_per_purchase > body.max_per_day:
        raise HTTPException(422, "per-purchase limit cannot be above the daily limit")
    audit.set_rule_override(cardholder_id, body.model_dump())
    log.info(json.dumps({"event": "rules_updated", "cardholder_id": cardholder_id}))
    return _cardholder_view(cardholder_id)


# ---- agents: pause / resume (cardholder kill switch, or risk team for everyone) ----
class PauseBody(BaseModel):
    scope: str = Field("*", description="a cardholder id, or '*' to pause for every cardholder")
    reason: str = Field("", max_length=300)


@app.get("/agents")
def agents() -> list[dict]:
    stats = {s["agent_id"]: s for s in audit.agent_stats()}
    pauses = audit.pauses()
    registered = [
        {"id": a.id, "name": a.name, "registered": True, "cardholders": sorted(a.allowed_cardholders)}
        for a in policy.agents.values()
    ]
    unknown = [
        {"id": aid, "name": aid, "registered": False, "cardholders": []} for aid in stats if aid not in policy.agents
    ]
    empty = {"total": 0, "approve": 0, "step_up": 0, "decline": 0, "bad_signature": 0, "last_seen": None}
    return [
        {**a, **{k: v for k, v in stats.get(a["id"], empty).items() if k != "agent_id"},
         "pauses": [p for p in pauses if p["agent_id"] == a["id"]]}
        for a in registered + unknown
    ]


@app.post("/agents/{agent_id}/pause")
def pause_agent(agent_id: str, body: PauseBody) -> dict:
    if agent_id not in policy.agents:
        raise HTTPException(404, "agent not found")
    if body.scope != "*":
        _cardholder_or_404(body.scope)
    audit.pause_agent(agent_id, body.scope, body.reason or "paused")
    log.info(json.dumps({"event": "agent_paused", "agent_id": agent_id, "scope": body.scope}))
    return {"agent_id": agent_id, "pauses": [p for p in audit.pauses() if p["agent_id"] == agent_id]}


@app.post("/agents/{agent_id}/resume")
def resume_agent(agent_id: str, body: PauseBody) -> dict:
    audit.resume_agent(agent_id, body.scope)
    log.info(json.dumps({"event": "agent_resumed", "agent_id": agent_id, "scope": body.scope}))
    return {"agent_id": agent_id, "pauses": [p for p in audit.pauses() if p["agent_id"] == agent_id]}


# ---- merchant blocklist (risk team) ----
class BlockBody(BaseModel):
    merchant_name: str = Field(min_length=1)
    reason: str = Field("blocked by risk team", max_length=300)


@app.get("/merchants/blocked")
def blocked_merchants() -> list[dict]:
    return audit.blocked_merchants()


@app.post("/merchants/{merchant_id}/block")
def block_merchant(merchant_id: str, body: BlockBody) -> dict:
    audit.block_merchant(merchant_id, body.merchant_name, body.reason)
    log.info(json.dumps({"event": "merchant_blocked", "merchant_id": merchant_id}))
    return audit.merchant_block(merchant_id)


@app.delete("/merchants/{merchant_id}/block")
def unblock_merchant(merchant_id: str) -> dict:
    audit.unblock_merchant(merchant_id)
    return {"merchant_id": merchant_id, "blocked": False}


@app.get("/stats/timeseries")
def timeseries(minutes: int = Query(60, ge=5, le=1440), bucket_minutes: int = Query(5, ge=1, le=60)) -> list[dict]:
    return audit.timeseries(minutes, bucket_minutes)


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
