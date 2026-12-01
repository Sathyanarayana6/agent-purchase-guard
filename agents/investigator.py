"""Investigator: explains a STEP_UP or DECLINE in plain words and recommends an action.

Uses RAG: retrieves the relevant policy sections, then asks Claude to write a short explanation
grounded in those sections and the cardholder's recent history.
"""

import json
import os

import anthropic

from agents.rag_index import retrieve

MODEL = os.getenv("APG_INVESTIGATOR_MODEL", os.getenv("APG_MODEL", "claude-opus-5-5"))

SYSTEM = """You are a card fraud investigator writing for the cardholder.
Explain why the payment guard stopped an AI agent's purchase and what the cardholder should do.
Use only the decision, the purchase history, and the policy excerpts you are given.
Write at most 80 words in two parts:
"Why:" one or two plain sentences.
"Recommended action:" one sentence.
Do not invent facts. Do not mention scores as decimals; use percentages."""

_client: anthropic.Anthropic | None = None


def investigate(decision: dict, history: list[dict], policy) -> str:
    global _client
    _client = _client or anthropic.Anthropic()

    query = f"{decision['outcome']} {decision['category']} " + " ".join(decision["reasons"])
    excerpts = retrieve(query, k=3)
    holder = policy.cardholders.get(decision["cardholder_id"])

    facts = {
        "decision": {k: decision[k] for k in ("outcome", "merchant_name", "category", "amount", "reasons", "risk_score")},
        "cardholder_usual_purchase": holder.usual_amount if holder else None,
        "recent_agent_purchases": [  # earlier decisions only, so the explanation can't cite the future
            {k: h[k] for k in ("merchant_name", "category", "amount", "outcome")}
            for h in history
            if h["id"] < decision["id"]
        ][:10],
    }
    policy_text = "\n\n".join(f"[{e['source']}]\n{e['text']}" for e in excerpts)

    response = _client.beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[
            {
                "role": "user",
                "content": f"<policy_excerpts>\n{policy_text}\n</policy_excerpts>\n\n"
                f"<case>\n{json.dumps(facts, indent=2)}\n</case>",
            }
        ],
    )
    if response.stop_reason == "refusal":
        return "Automatic explanation unavailable. Reasons: " + "; ".join(decision["reasons"])
    text = "".join(b.text for b in response.content if b.type == "text").strip()
    sources = sorted({e["source"] for e in excerpts})
    return f"{text}\n\nSources: {', '.join(sources)}"
