# Runbook

## Health
- `GET :8001/health`: guard status plus the scorer's status and model version.
- `GET :8001/stats`: decision counts, latency p50/p95, and how many decisions ran without ML.
- Logs are JSON lines with `trace_id`. Every response carries an `x-trace-id` header to search for.

## Scorer down or slow
Symptom: `/health` shows `scorer: unavailable`, and `ml_unavailable` in `/stats` keeps rising.
Impact: the guard keeps working on rules only. Purchases over `fallback_step_up_amount` go to STEP_UP.
1. `GET :8000/health`. A 503 means no model loaded: check `models:/fraud-scorer@production` exists in MLflow.
2. Restart the scorer: `uvicorn scorer.app:app --port 8000`.
3. If it's slow, check its `latency_ms` in `/score` responses against the guard's 300 ms timeout.

## Bad model in production
1. Find the previous good version in MLflow (tag `gate=passed`).
2. `python -m ml.promote --version <N>` points the alias back to it.
3. `POST :8000/reload` loads it without a restart.

## Drift alert (`ml.drift_report` exits with code 2)
1. Open `reports/drift.html` and see which features moved.
2. Retrain on recent data: `python -m ml.train`, then `python -m ml.evaluate`.
3. Promote only if the gate passes: `python -m ml.promote`, then `POST :8000/reload`.

## Agent compromised or misbehaving
Signs: bursts of DECLINE for "signature is invalid", repeated purchases after a decline, or
purchases at merchants with injected text.
1. Rotate the agent secret (`AGENT_SECRET_<AGENT>` env var) and restart the guard. Old signatures stop working.
2. Remove the agent from `config/policies/<customer>.yaml` to block it entirely.
3. Review its decisions: `GET :8001/decisions?limit=200`.

## Investigator explanations missing
The investigator is best-effort and runs after the decision. Look for `investigator_failed` in the
guard logs (usually a missing `ANTHROPIC_API_KEY` or a rate limit). Decisions aren't affected.
