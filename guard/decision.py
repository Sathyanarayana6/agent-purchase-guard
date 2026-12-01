"""Combine rule results and the ML score into one outcome. Pure function."""

from dataclasses import dataclass

from guard.models import Outcome
from guard.policy import DecisionConfig
from guard.rules import RuleResult


@dataclass
class MlResult:
    score: float
    reasons: list[str]
    model_version: str


def decide(
    rules: RuleResult, ml: MlResult | None, amount: float, config: DecisionConfig
) -> tuple[Outcome, list[str]]:
    """Order matters: hard rules, then ML, then soft rules. Never approve silently when ML is down."""
    if rules.declines:
        return Outcome.DECLINE, rules.declines

    reasons = list(rules.step_ups)
    outcome = Outcome.STEP_UP if reasons else Outcome.APPROVE

    if ml is None:
        if amount > config.fallback_step_up_amount:
            outcome = Outcome.STEP_UP
            reasons.append(f"fraud model unavailable; purchases over ${config.fallback_step_up_amount:,.0f} need confirmation")
        return outcome, reasons

    if ml.score >= config.decline_score:
        return Outcome.DECLINE, [f"high fraud risk ({ml.score:.0%})", *ml.reasons]
    if ml.score >= config.step_up_score:
        return Outcome.STEP_UP, [*reasons, f"elevated fraud risk ({ml.score:.0%})", *ml.reasons]
    return outcome, reasons
