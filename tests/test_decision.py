from guard.decision import MlResult, decide
from guard.models import Outcome
from guard.policy import DecisionConfig
from guard.rules import RuleResult

CONFIG = DecisionConfig(decline_score=0.5, step_up_score=0.1, scorer_timeout_ms=300, fallback_step_up_amount=100)
LOW = MlResult(0.02, [], "1")


def test_clean_purchase_approved():
    assert decide(RuleResult(), LOW, 40, CONFIG)[0] == Outcome.APPROVE


def test_hard_rule_declines_even_with_low_score():
    outcome, reasons = decide(RuleResult(declines=["over limit"]), LOW, 40, CONFIG)
    assert outcome == Outcome.DECLINE and reasons == ["over limit"]


def test_high_score_declines():
    outcome, reasons = decide(RuleResult(), MlResult(0.7, ["first purchase at this merchant"], "1"), 40, CONFIG)
    assert outcome == Outcome.DECLINE
    assert "first purchase at this merchant" in reasons


def test_medium_score_steps_up():
    assert decide(RuleResult(), MlResult(0.2, [], "1"), 40, CONFIG)[0] == Outcome.STEP_UP


def test_confirm_above_steps_up():
    assert decide(RuleResult(step_ups=["confirm over $150"]), LOW, 200, CONFIG)[0] == Outcome.STEP_UP


def test_ml_down_small_purchase_approved():
    assert decide(RuleResult(), None, 40, CONFIG)[0] == Outcome.APPROVE


def test_ml_down_large_purchase_never_silently_approved():
    outcome, reasons = decide(RuleResult(), None, 140, CONFIG)
    assert outcome == Outcome.STEP_UP
    assert any("unavailable" in r for r in reasons)
