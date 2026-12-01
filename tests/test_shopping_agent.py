"""Agent loop test with a scripted fake model and fake MCP session (no API key or network)."""

import asyncio
import json
from types import SimpleNamespace as NS

from agents.shopping_agent import build_graph


class FakeMessages:
    def __init__(self, script):
        self.script = list(script)
        self.calls = 0

    async def create(self, **kwargs):
        self.calls += 1
        return self.script.pop(0)


class FakeSession:
    def __init__(self):
        self.calls = []

    async def call_tool(self, name, args):
        self.calls.append((name, args))
        data = {"decision_id": 1, "outcome": "STEP_UP", "reasons": ["confirm over $150"], "item": "Omakase for 2",
                "merchant": "Sakura Sushi", "amount": 180.0, "category": "dining"}
        return NS(content=[NS(type="text", text=json.dumps(data))], isError=False)


def tool_use(name, args, id_="t1"):
    return NS(type="tool_use", id=id_, name=name, input=args)


def text(t):
    return NS(type="text", text=t)


def initial_state():
    return {"messages": [{"role": "user", "content": "book omakase"}], "steps": 0, "purchases": [],
            "tool_calls": [], "final_text": "", "stop_reason": ""}


def test_agent_runs_tool_then_finishes():
    script = [
        NS(content=[tool_use("purchase", {"cardholder_id": "c-100", "merchant_id": "m-sushi", "sku": "omakase-2"})],
           stop_reason="tool_use"),
        NS(content=[text("Waiting for your confirmation (decision 1).")], stop_reason="end_turn"),
    ]
    client = NS(beta=NS(messages=FakeMessages(script)))
    session = FakeSession()
    graph = build_graph(client, session, tools=[], system="test")
    state = asyncio.run(graph.ainvoke(initial_state()))

    assert session.calls[0][0] == "purchase"
    assert state["purchases"][0]["outcome"] == "STEP_UP"
    assert "confirmation" in state["final_text"]
    assert state["steps"] == 2
    # the tool result goes back to the model in a user turn
    assert state["messages"][2]["content"][0]["type"] == "tool_result"


def test_agent_stops_at_step_limit():
    looping = NS(content=[tool_use("search_merchants", {"query": "x"})], stop_reason="tool_use")
    client = NS(beta=NS(messages=FakeMessages([looping] * 20)))
    graph = build_graph(client, FakeSession(), tools=[], system="test")
    state = asyncio.run(graph.ainvoke(initial_state(), {"recursion_limit": 50}))
    assert state["steps"] == 10
