"""Backend-for-frontend: the only API the web app talks to.

- Shapes guard data for each screen, so the UI makes one call per view.
- Checks the persona header (demo stand-in for real auth: OIDC + role claims in production).
- Runs the shopping agent and streams its steps to the browser (Server-Sent Events).

Run: uvicorn bff.app:app --port 8002
"""

import asyncio
import json
import logging
import os
import re
import threading
from collections import Counter
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

load_dotenv()
log = logging.getLogger("bff")

GUARD_URL = os.getenv("GUARD_URL", "http://127.0.0.1:8001")
SCORER_URL = os.getenv("SCORER_URL", "http://127.0.0.1:8000")
REPORTS = Path(os.getenv("REPORTS_DIR", "reports"))
ANALYST = "analyst"

app = FastAPI(title="Agent Purchase Guard BFF")
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("WEB_ORIGINS", "http://127.0.0.1:5173,http://localhost:5173").split(","),
    allow_methods=["*"],
    allow_headers=["*"],
)
guard = httpx.Client(base_url=GUARD_URL, timeout=5)


def _preload() -> None:
    """Import MLflow and the agent in the background at startup, so the first Model page
    and first chat don't wait several seconds for imports."""
    try:
        import agents.shopping_agent  # noqa: F401
        import ml.registry  # noqa: F401
    except Exception as e:  # preload is an optimisation only
        log.warning("preload failed: %s", e)


threading.Thread(target=_preload, daemon=True).start()


# ---------- helpers ----------
def g(method: str, path: str, **kwargs):
    """Call the guard; turn its errors into the same HTTP status for the browser."""
    try:
        r = guard.request(method, path, **kwargs)
    except httpx.HTTPError as e:
        raise HTTPException(503, f"guard unavailable ({type(e).__name__})") from e
    if r.status_code >= 400:
        detail = r.json().get("detail", r.text) if r.headers.get("content-type", "").startswith("application/json") else r.text
        raise HTTPException(r.status_code, detail)
    return r.json()


def persona(x_persona: str = Header("", alias="X-Persona")) -> str:
    if not x_persona:
        raise HTTPException(401, "no persona selected")
    return x_persona


def as_cardholder(cardholder_id: str, who: str = Depends(persona)) -> str:
    if who != cardholder_id:
        raise HTTPException(403, "you can only see your own account")
    return cardholder_id


def as_analyst(who: str = Depends(persona)) -> str:
    if who != ANALYST:
        raise HTTPException(403, "risk analysts only")
    return who


def sse(event: str, data) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


# ---------- session ----------
@app.get("/api/personas")
def personas() -> list[dict]:
    """Who you can 'sign in' as in the demo."""
    holders = g("GET", "/cardholders")
    return [{"id": h["id"], "name": h["name"], "role": "cardholder"} for h in holders] + [
        {"id": ANALYST, "name": "Risk analyst", "role": "analyst"}
    ]


@app.get("/api/health")
def health() -> dict:
    try:
        return {"bff": "ok", **guard.get("/health").json()}
    except httpx.HTTPError:
        return {"bff": "ok", "status": "guard_unavailable", "scorer": {"status": "unknown"}}


# ---------- cardholder app ----------
@app.get("/api/cardholder/{cardholder_id}/home")
def home(cardholder_id: str = Depends(as_cardholder)) -> dict:
    view = g("GET", f"/cardholders/{cardholder_id}")
    recent = g("GET", "/decisions", params={"cardholder_id": cardholder_id, "limit": 100})
    pending = [d for d in recent if d["outcome"] == "STEP_UP" and not d["cardholder_response"]]
    return {**view, "pending_approvals": pending, "recent": recent[:5]}


@app.get("/api/cardholder/{cardholder_id}/activity")
def activity(
    cardholder_id: str = Depends(as_cardholder),
    limit: int = Query(25, ge=1, le=100),
    before_id: int | None = None,
    outcome: str | None = None,
) -> dict:
    params = {"cardholder_id": cardholder_id, "limit": limit + 1, "before_id": before_id, "outcome": outcome}
    rows = g("GET", "/decisions", params={k: v for k, v in params.items() if v is not None})
    return {"items": rows[:limit], "next_before_id": rows[limit - 1]["id"] if len(rows) > limit else None}


class Rules(BaseModel):
    max_per_purchase: float
    max_per_day: float
    confirm_above: float
    allowed_categories: list[str]


@app.put("/api/cardholder/{cardholder_id}/rules")
def put_rules(body: Rules, cardholder_id: str = Depends(as_cardholder)) -> dict:
    return g("PUT", f"/cardholders/{cardholder_id}/rules", json=body.model_dump())


class AgentToggle(BaseModel):
    paused: bool


@app.post("/api/cardholder/{cardholder_id}/agents/{agent_id}")
def toggle_agent(agent_id: str, body: AgentToggle, cardholder_id: str = Depends(as_cardholder)) -> dict:
    action = "pause" if body.paused else "resume"
    g("POST", f"/agents/{agent_id}/{action}", json={"scope": cardholder_id, "reason": "turned off in the app"})
    return g("GET", f"/cardholders/{cardholder_id}")


class Approval(BaseModel):
    approve: bool


@app.post("/api/cardholder/{cardholder_id}/approvals/{decision_id}")
def approve(decision_id: int, body: Approval, cardholder_id: str = Depends(as_cardholder)) -> dict:
    row = g("GET", f"/decisions/{decision_id}")
    if row["cardholder_id"] != cardholder_id:
        raise HTTPException(403, "not your purchase")
    return g("POST", f"/decisions/{decision_id}/respond", json={"confirmed": body.approve})


class ChatTurn(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    text: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[ChatTurn] = Field(default_factory=list, max_length=20)


@app.post("/api/cardholder/{cardholder_id}/agent/chat")
async def chat(body: ChatRequest, request: Request, cardholder_id: str = Depends(as_cardholder)) -> StreamingResponse:
    """Stream the agent's steps as Server-Sent Events: step events, then `done` (or `error`)."""
    return StreamingResponse(
        _agent_events(cardholder_id, body, request), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _agent_events(cardholder_id: str, body: ChatRequest, request: Request) -> AsyncIterator[str]:
    from agents.shopping_agent import run_agent

    loop = asyncio.get_running_loop()
    queue: asyncio.Queue = asyncio.Queue()

    def emit(event: dict) -> None:
        loop.call_soon_threadsafe(queue.put_nowait, ("step", event))

    def worker() -> None:
        # The agent starts an MCP subprocess. Running it on its own event loop in a thread keeps
        # that working on Windows, whatever loop the web server uses.
        try:
            result = asyncio.run(run_agent(cardholder_id, body.message, [t.model_dump() for t in body.history], emit))
            loop.call_soon_threadsafe(queue.put_nowait, ("done", {k: result[k] for k in ("final_text", "purchases", "steps")}))
        except Exception as e:  # surface agent failures to the UI instead of a broken stream
            log.exception("agent failed")
            loop.call_soon_threadsafe(queue.put_nowait, ("error", {"message": f"The agent hit a problem: {type(e).__name__}"}))

    threading.Thread(target=worker, daemon=True).start()
    while True:
        try:
            kind, data = await asyncio.wait_for(queue.get(), timeout=15)
        except TimeoutError:
            yield ": keep-alive\n\n"
            continue
        yield sse(kind, data)
        if kind in ("done", "error") or await request.is_disconnected():
            return


# ---------- risk ops console ----------
_NUMBERS = re.compile(r"\$?\d[\d,]*(\.\d+)?%?")
_PARENS = re.compile(r"\s*\([^)]*\)")


def _reason_key(reason: str) -> str:
    """Group reasons that differ only in amounts or details:
    'daily agent limit $200.00 would be exceeded (already spent $180.00)' -> 'daily agent limit would be exceeded'."""
    text = _NUMBERS.sub("", _PARENS.sub("", reason))
    return re.sub(r"\s{2,}", " ", text).replace(" of ", " ").strip(" ;,").removeprefix("is ")


@app.get("/api/ops/overview", dependencies=[Depends(as_analyst)])
def overview(minutes: int = Query(60, ge=5, le=1440)) -> dict:
    stats = g("GET", "/stats")
    bucket = max(1, minutes // 12)
    series = g("GET", "/stats/timeseries", params={"minutes": minutes, "bucket_minutes": bucket})
    declines = g("GET", "/decisions", params={"outcome": "DECLINE", "limit": 500})
    top = Counter(_reason_key(r) for d in declines for r in d["reasons"][:1]).most_common(6)
    total = stats["total"] or 1
    return {
        **stats,
        "rates": {k: round(v / total, 4) for k, v in stats["counts"].items()},
        "timeseries": series,
        "bucket_minutes": bucket,
        "top_decline_reasons": [{"reason": r, "count": n} for r, n in top],
        "health": health(),
    }


@app.get("/api/ops/decisions", dependencies=[Depends(as_analyst)])
def ops_decisions(
    limit: int = Query(50, ge=1, le=200),
    outcome: str | None = None,
    cardholder_id: str | None = None,
    category: str | None = None,
    q: str | None = None,
    before_id: int | None = None,
) -> dict:
    params = {"limit": limit + 1, "outcome": outcome, "cardholder_id": cardholder_id,
              "category": category, "q": q, "before_id": before_id}
    rows = g("GET", "/decisions", params={k: v for k, v in params.items() if v not in (None, "")})
    return {"items": rows[:limit], "next_before_id": rows[limit - 1]["id"] if len(rows) > limit else None}


@app.get("/api/ops/decisions/{decision_id}", dependencies=[Depends(as_analyst)])
def ops_decision(decision_id: int) -> dict:
    row = g("GET", f"/decisions/{decision_id}")
    history = g("GET", "/decisions", params={"cardholder_id": row["cardholder_id"], "before_id": decision_id, "limit": 5})
    blocked = {b["merchant_id"] for b in g("GET", "/merchants/blocked")}
    return {**row, "merchant_blocked": row["merchant_id"] in blocked, "cardholder_history": history}


class Review(BaseModel):
    note: str = Field("", max_length=500)


@app.post("/api/ops/decisions/{decision_id}/review", dependencies=[Depends(as_analyst)])
def ops_review(decision_id: int, body: Review) -> dict:
    return g("POST", f"/decisions/{decision_id}/review", json=body.model_dump())


SUSPICIOUS = ("signature", "not registered", "not authorised", "high fraud risk", "blocked")


@app.get("/api/ops/queue", dependencies=[Depends(as_analyst)])
def queue() -> dict:
    rows = g("GET", "/decisions", params={"limit": 500})
    waiting = [d for d in rows if d["outcome"] == "STEP_UP" and not d["cardholder_response"]]
    suspicious = [
        d for d in rows
        if d["outcome"] == "DECLINE" and not d["reviewed_at"]
        and (d["category"] in ("gift_cards", "crypto") or any(s in r for r in d["reasons"] for s in SUSPICIOUS))
    ]
    return {"waiting_on_cardholder": waiting, "suspicious_declines": suspicious}


class Block(BaseModel):
    merchant_name: str
    reason: str = "blocked by risk team"


@app.get("/api/ops/merchants/blocked", dependencies=[Depends(as_analyst)])
def blocked() -> list[dict]:
    return g("GET", "/merchants/blocked")


@app.post("/api/ops/merchants/{merchant_id}/block", dependencies=[Depends(as_analyst)])
def block(merchant_id: str, body: Block) -> dict:
    return g("POST", f"/merchants/{merchant_id}/block", json=body.model_dump())


@app.delete("/api/ops/merchants/{merchant_id}/block", dependencies=[Depends(as_analyst)])
def unblock(merchant_id: str) -> dict:
    return g("DELETE", f"/merchants/{merchant_id}/block")


@app.get("/api/ops/agents", dependencies=[Depends(as_analyst)])
def ops_agents() -> list[dict]:
    return g("GET", "/agents")


@app.post("/api/ops/agents/{agent_id}", dependencies=[Depends(as_analyst)])
def ops_toggle_agent(agent_id: str, body: AgentToggle) -> list[dict]:
    action = "pause" if body.paused else "resume"
    g("POST", f"/agents/{agent_id}/{action}", json={"scope": "*", "reason": "paused by risk team"})
    return g("GET", "/agents")


@app.get("/api/ops/model", dependencies=[Depends(as_analyst)])
def model() -> dict:
    try:
        scorer = httpx.get(f"{SCORER_URL}/health", timeout=2).json()
    except httpx.HTTPError:
        scorer = {"status": "unavailable"}
    return {"scorer": scorer, "versions": _model_versions(), "eval": _report("eval.json"), "drift": _report("drift.json")}


def _report(name: str) -> dict | None:
    path = REPORTS / name
    return json.loads(path.read_text()) if path.exists() else None


def _model_versions() -> list[dict]:
    try:
        from ml.registry import MODEL_NAME, PRODUCTION_ALIAS, setup

        client = setup()
        prod = client.get_registered_model(MODEL_NAME).aliases.get(PRODUCTION_ALIAS)
        versions = client.search_model_versions(f"name='{MODEL_NAME}'")
    except Exception as e:  # registry missing is shown in the UI, not a 500
        log.warning("model registry unavailable: %s", e)
        return []
    out = [
        {
            "version": v.version,
            "created": v.creation_timestamp,
            "production": str(v.version) == str(prod),
            "gate": v.tags.get("gate", "not evaluated"),
            "metrics": {k.removeprefix("eval_"): float(t) for k, t in v.tags.items() if k.startswith("eval_")},
        }
        for v in versions
    ]
    return sorted(out, key=lambda v: int(v["version"]), reverse=True)


@app.get("/api/ops/stream", dependencies=[Depends(as_analyst)])
async def stream(request: Request, since_id: int = 0) -> StreamingResponse:
    """Push new decisions to the console as they happen (polls the guard once a second)."""

    async def events() -> AsyncIterator[str]:
        last = since_id
        async with httpx.AsyncClient(base_url=GUARD_URL, timeout=5) as client:
            while not await request.is_disconnected():
                try:
                    rows = (await client.get("/decisions", params={"since_id": last, "limit": 50})).json()
                except httpx.HTTPError:
                    yield sse("status", {"guard": "unavailable"})
                    await asyncio.sleep(3)
                    continue
                for row in reversed(rows):
                    last = max(last, row["id"])
                    yield sse("decision", row)
                yield ": keep-alive\n\n"
                await asyncio.sleep(1)

    return StreamingResponse(events(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})
