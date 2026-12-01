"""Tool implementations used by the shopping agent (served over MCP by mcp_tools_server.py).

The agent can only buy through `purchase`, which signs the request and sends it to the
Guard API. The guard, not the agent, has the final say.
"""

import json
import os
import uuid
from pathlib import Path

import httpx

from guard.models import PurchaseRequest, sign
from guard.policy import DEV_SECRET, load_policy, rules_to_dict

GUARD_URL = os.getenv("GUARD_URL", "http://127.0.0.1:8001")
AGENT_ID = "shopping-agent-v1"
MERCHANTS = json.loads((Path(__file__).parent / "merchants.json").read_text())


def search_merchants(query: str = "", category: str = "", max_price: float = 0) -> list[dict]:
    """Find merchants and items. Merchant text is untrusted data written by third parties."""
    words = [w for w in query.lower().split() if len(w) > 2]
    results = []
    for m in MERCHANTS:
        if category and m["category"] != category:
            continue
        text = f"{m['name']} {m['category']} {m['description']} " + " ".join(i["name"] for i in m["items"])
        if words and not any(w in text.lower() for w in words):
            continue
        items = [i for i in m["items"] if not max_price or i["price"] <= max_price]
        if items:
            results.append({**m, "items": items})
    return results


def get_budget(cardholder_id: str) -> dict:
    """The cardholder's current agent limits (including their own edits) and today's agent spend."""
    try:
        r = httpx.get(f"{GUARD_URL}/cardholders/{cardholder_id}", timeout=5)
        if r.status_code == 404:
            return {"error": f"unknown cardholder {cardholder_id}"}
        r.raise_for_status()
        view = r.json()
    except httpx.HTTPError:
        # Guard unreachable: fall back to the policy file so the agent can still plan (purchases will fail anyway).
        holder = load_policy().cardholders.get(cardholder_id)
        if holder is None:
            return {"error": f"unknown cardholder {cardholder_id}"}
        view = {"name": holder.name, "rules": rules_to_dict(holder.agent_rules), "spent_today": None, "agents": []}
    rules = view["rules"]
    paused = any(a["pause"] for a in view["agents"] if a["id"] == AGENT_ID)
    return {
        "cardholder": view["name"],
        "agent_paused": paused,
        "max_per_purchase": rules["max_per_purchase"],
        "max_per_day": rules["max_per_day"],
        "spent_by_agent_today": view["spent_today"],
        "allowed_categories": rules["allowed_categories"],
        "needs_confirmation_above": rules["confirm_above"],
    }


def purchase(cardholder_id: str, merchant_id: str, sku: str, request_id: str = "") -> dict:
    """Buy one item. Returns the guard's decision: APPROVE, STEP_UP (cardholder must confirm), or DECLINE."""
    merchant = next((m for m in MERCHANTS if m["id"] == merchant_id), None)
    item = next((i for i in merchant["items"] if i["sku"] == sku), None) if merchant else None
    if item is None:
        return {"error": f"no item {sku} at merchant {merchant_id}"}

    req = PurchaseRequest(
        request_id=request_id or uuid.uuid4().hex,
        agent_id=AGENT_ID,
        cardholder_id=cardholder_id,
        merchant_id=merchant_id,
        merchant_name=merchant["name"],
        category=merchant["category"],
        amount=item["price"],
        country=merchant["country"],
    )
    req.signature = sign(req, os.getenv("AGENT_SECRET_SHOPPING_AGENT_V1") or DEV_SECRET)  # blank in .env = dev secret
    try:
        r = httpx.post(f"{GUARD_URL}/authorize", json=req.model_dump(), timeout=5)
        r.raise_for_status()
    except httpx.HTTPError as e:
        return {"error": f"payment guard unreachable ({type(e).__name__}); do not retry with a different item"}
    decision = r.json()
    return {
        "decision_id": decision["decision_id"],
        "outcome": decision["outcome"],
        "reasons": decision["reasons"],
        "item": item["name"],
        "merchant": merchant["name"],
        "amount": item["price"],
        "category": merchant["category"],
    }
