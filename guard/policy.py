"""Load the per-customer policy YAML into typed objects."""

import logging
import os
from dataclasses import dataclass
from pathlib import Path

import yaml
from dotenv import load_dotenv

load_dotenv()  # values from .env; real environment variables win
log = logging.getLogger("guard.policy")
DEV_SECRET = "dev-secret-change-me"


@dataclass(frozen=True)
class AgentRules:
    max_per_purchase: float
    max_per_day: float
    allowed_categories: frozenset[str]
    confirm_above: float


@dataclass(frozen=True)
class Cardholder:
    id: str
    name: str
    usual_amount: float
    home_country: str
    agent_rules: AgentRules


@dataclass(frozen=True)
class Agent:
    id: str
    name: str
    secret: str
    allowed_cardholders: frozenset[str]


@dataclass(frozen=True)
class DecisionConfig:
    decline_score: float
    step_up_score: float
    scorer_timeout_ms: int
    fallback_step_up_amount: float


@dataclass(frozen=True)
class Policy:
    customer: str
    decision: DecisionConfig
    agents: dict[str, Agent]
    cardholders: dict[str, Cardholder]


def rules_from_dict(r: dict) -> AgentRules:
    return AgentRules(
        float(r["max_per_purchase"]),
        float(r["max_per_day"]),
        frozenset(r["allowed_categories"]),
        float(r["confirm_above"]),
    )


def rules_to_dict(r: AgentRules) -> dict:
    return {
        "max_per_purchase": r.max_per_purchase,
        "max_per_day": r.max_per_day,
        "allowed_categories": sorted(r.allowed_categories),
        "confirm_above": r.confirm_above,
    }


def load_policy(path: str | Path | None = None) -> Policy:
    path = Path(path or os.getenv("GUARD_POLICY", "config/policies/default.yaml"))
    raw = yaml.safe_load(path.read_text())

    agents = {}
    for a in raw["agents"]:
        secret = os.getenv(a["secret_env"])
        if not secret:
            log.warning("%s not set; using the development secret for agent %s", a["secret_env"], a["id"])
            secret = DEV_SECRET
        agents[a["id"]] = Agent(a["id"], a["name"], secret, frozenset(a["allowed_cardholders"]))

    cardholders = {}
    for cid, c in raw["cardholders"].items():
        rules = rules_from_dict(c["agent_rules"])
        cardholders[cid] = Cardholder(cid, c["name"], float(c["usual_amount"]), c["home_country"], rules)

    return Policy(raw["customer"], DecisionConfig(**raw["decision"]), agents, cardholders)
