"""Request and response shapes for the Guard API."""

import hashlib
import hmac
import json
from enum import Enum

from pydantic import BaseModel, Field


class Outcome(str, Enum):
    APPROVE = "APPROVE"
    STEP_UP = "STEP_UP"
    DECLINE = "DECLINE"


class PurchaseRequest(BaseModel):
    request_id: str = Field(min_length=1, description="unique per purchase; retries reuse it")
    agent_id: str
    cardholder_id: str
    merchant_id: str
    merchant_name: str
    category: str
    amount: float = Field(gt=0)
    country: str = "US"
    hour: int | None = Field(default=None, ge=0, le=23, description="override local hour (tests, evals)")
    signature: str = ""

    def signing_payload(self) -> bytes:
        body = self.model_dump(exclude={"signature"})
        return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def sign(request: PurchaseRequest, secret: str) -> str:
    return hmac.new(secret.encode(), request.signing_payload(), hashlib.sha256).hexdigest()


class Decision(BaseModel):
    decision_id: int | None = None
    request_id: str
    outcome: Outcome
    reasons: list[str]
    risk_score: float | None = None
    model_version: str | None = None
    ml_available: bool
    latency_ms: float = 0.0
    explanation: str | None = None
