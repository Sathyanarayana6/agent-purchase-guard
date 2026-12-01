# Onboarding a new client (forward-deployed guide)

Goal: a client (a bank, or a platform running shopping agents) is live on the guard in a day,
using their own limits and agents, with no code changes.

## 1. Discovery (with the client)
- Which agents will spend? Get a name and an owner for each.
- Default cardholder limits: per purchase, per day, categories, "confirm above" amount.
- Risk appetite: how many purchases may be stopped (STEP_UP rate) vs. how much fraud they accept.
- Where do they want to see decisions: dashboard, webhook, or their case-management tool?

## 2. Configure
1. Copy `config/policies/default.yaml` to `config/policies/<client>.yaml`.
2. Set `customer`, the agents (`id`, `secret_env`, allowed cardholders) and cardholder rules.
3. Set the thresholds. Start with `step_up_score: 0.1` and `decline_score: 0.5`. `reports/eval.json`
   shows what share of purchases each threshold flags.
4. Generate one secret per agent and give it to the agent's team over a secure channel:
   `python -c "import secrets; print(secrets.token_hex(32))"`

## 3. Deploy
```powershell
$env:GUARD_POLICY = "config/policies/<client>.yaml"
docker compose up --build
```

## 4. Verify with the client
- `python -m scripts.simulate` shows APPROVE, STEP_UP and DECLINE examples with reasons.
- Run `python -m evals.run_evals` against their agent and share the pass rate.
- Walk them through the dashboard (`:8501`) and one investigator explanation.

## 5. Hand-over
- Share `docs/runbook.md` and agree who responds to drift alerts and scorer outages.
- Agree on a review after 2 weeks to tune thresholds on their real STEP_UP and DECLINE rates.
