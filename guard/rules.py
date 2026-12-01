"""Agent identity and cardholder rules. Pure functions: no I/O."""

import hmac
from dataclasses import dataclass, field

from guard.models import PurchaseRequest, sign
from guard.policy import AgentRules, Policy


@dataclass
class RuleResult:
    declines: list[str] = field(default_factory=list)  # hard violations
    step_ups: list[str] = field(default_factory=list)  # need cardholder confirmation


def verify_agent(policy: Policy, req: PurchaseRequest) -> str | None:
    """Return a reason string if the agent must be rejected, else None."""
    agent = policy.agents.get(req.agent_id)
    if agent is None:
        return f"agent '{req.agent_id}' is not registered"
    if not hmac.compare_digest(sign(req, agent.secret), req.signature):
        return "agent signature is invalid"
    if req.cardholder_id not in agent.allowed_cardholders:
        return f"agent is not authorised for cardholder {req.cardholder_id}"
    return None


def check_rules(
    policy: Policy,
    req: PurchaseRequest,
    spent_today: float,
    rules: AgentRules | None = None,
    pause: dict | None = None,
    blocked_merchant: dict | None = None,
) -> RuleResult:
    """`rules` overrides the YAML rules (cardholder edits), `pause` and `blocked_merchant` come from the audit store."""
    result = RuleResult()
    agent_problem = verify_agent(policy, req)
    if agent_problem:
        result.declines.append(agent_problem)
        return result

    cardholder = policy.cardholders.get(req.cardholder_id)
    if cardholder is None:
        result.declines.append(f"unknown cardholder {req.cardholder_id}")
        return result

    if pause:
        who = "the risk team" if pause["scope"] == "*" else "the cardholder"
        result.declines.append(f"agent paused by {who}")
        return result
    if blocked_merchant:
        result.declines.append(f"merchant blocked by the risk team ({blocked_merchant['reason']})")
        return result

    rules = rules or cardholder.agent_rules
    if req.category not in rules.allowed_categories:
        result.declines.append(f"category '{req.category}' is not allowed for this agent")
    if req.amount > rules.max_per_purchase:
        result.declines.append(f"${req.amount:,.2f} is over the per-purchase limit of ${rules.max_per_purchase:,.2f}")
    if spent_today + req.amount > rules.max_per_day:
        result.declines.append(
            f"daily agent limit ${rules.max_per_day:,.2f} would be exceeded (already spent ${spent_today:,.2f})"
        )
    if req.amount > rules.confirm_above:
        result.step_ups.append(f"cardholder asked to confirm agent purchases over ${rules.confirm_above:,.2f}")
    return result
